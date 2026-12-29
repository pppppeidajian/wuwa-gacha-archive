"""启动时的更新自动检查调度。

规则：最近一次成功检查距今满 3 天后，在下一次启动时自动检查一次。
手动检查成功同样会刷新计时；自动检查失败不会刷新计时。若自动检查发现新版本，
在用户真正看到更新提示前不写回计时，避免界面还没来得及弹出就错过更新。
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from .updater import UpdateError

log = logging.getLogger("wuwa_archive")

AUTO_UPDATE_INTERVAL_SECONDS = 3 * 24 * 60 * 60
AUTO_UPDATE_STATE_VERSION = 1
AUTO_UPDATE_STATE_FILENAME = "update_auto_check.json"


def _iso(ts: float | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(float(ts)).astimezone().isoformat(timespec="seconds")


class AutoUpdateController:
    """管理自动更新检查的计时与一次后台检查。

    该类不直接访问网络，所有检查都委托给 UpdateManager.check()，
    因此测试可以注入假的 manager 和时钟。
    """

    def __init__(
        self,
        manager,
        data_dir: Path,
        *,
        interval_seconds: int = AUTO_UPDATE_INTERVAL_SECONDS,
        now=None,
    ):
        self.manager = manager
        self.data_dir = Path(data_dir)
        self.interval_seconds = int(interval_seconds)
        self._now = now or time.time
        self._state_path = self.data_dir / AUTO_UPDATE_STATE_FILENAME
        self._lock = threading.RLock()
        self._started = False
        self._in_progress = False
        self._thread: threading.Thread | None = None
        self._pending_notice: dict | None = None
        self._pending_at: float | None = None
        self._last_error: dict | None = None
        self._last_checked_ts = self._load_last_checked()

    # ------------------------------------------------------------ schedule
    def _load_last_checked(self) -> float | None:
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or int(raw.get("schema") or 0) != AUTO_UPDATE_STATE_VERSION:
                return None
            ts = float(raw.get("last_checked_ts"))
            if ts <= 0 or ts > 4102444800:  # 2100-01-01 safety guard
                return None
            return ts
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None

    def _save_last_checked(self, ts: float) -> None:
        payload = {
            "schema": AUTO_UPDATE_STATE_VERSION,
            "last_checked_ts": int(ts),
            "last_checked_at": _iso(ts),
            "interval_days": max(1, int(round(self.interval_seconds / 86400))),
        }
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            temp = self._state_path.with_suffix(self._state_path.suffix + ".tmp")
            temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, self._state_path)
        except OSError:
            log.warning("无法保存自动更新检查计时", exc_info=True)

    def _is_due_locked(self, now: float) -> bool:
        last = self._last_checked_ts
        if not last:
            return True
        age = now - last
        # 系统时钟被大幅回拨时也视为到期，避免一直无法自动检查。
        return age >= self.interval_seconds or age < 0

    # ------------------------------------------------------------ public API
    def start_if_due(self, *, force: bool = False) -> bool:
        """启动一次后台自动检查。每个进程生命周期内最多启动一次。"""
        with self._lock:
            if self._started:
                return False
            self._started = True
            now = float(self._now())
            if not force and not self._is_due_locked(now):
                return False
            if self._in_progress:
                return False
            self._in_progress = True
            self._pending_notice = None
            self._pending_at = None
            self._last_error = None
            thread = threading.Thread(
                target=self._run_check,
                name="wuwa-auto-update-check",
                daemon=True,
            )
            self._thread = thread
        thread.start()
        return True

    def record_check_success(self, result: dict | None = None) -> None:
        """手动检查成功后刷新自动检查计时，并清除尚未展示的自动提示。"""
        with self._lock:
            now = float(self._now())
            self._last_checked_ts = now
            self._pending_notice = None
            self._pending_at = None
            self._last_error = None
            self._save_last_checked(now)
        latest = result.get("latest_version") if isinstance(result, dict) else None
        log.info("successful update check recorded for auto schedule (latest=%s)", latest)

    def acknowledge_notice(self) -> bool:
        """用户已看到自动检查结果，开始下一次三天计时。"""
        with self._lock:
            if not self._pending_notice:
                return False
            ts = self._pending_at or float(self._now())
            self._last_checked_ts = ts
            self._pending_notice = None
            self._pending_at = None
            self._save_last_checked(ts)
        log.info("auto update notice acknowledged; next check in %s seconds", self.interval_seconds)
        return True

    def status(self) -> dict:
        with self._lock:
            now = float(self._now())
            pending = self._pending_notice
            return {
                "interval_seconds": self.interval_seconds,
                "interval_days": max(1, int(round(self.interval_seconds / 86400))),
                "started": self._started,
                "due": self._is_due_locked(now),
                "in_progress": self._in_progress,
                "pending_notice": bool(pending),
                "last_checked_at": _iso(self._last_checked_ts),
                "last_checked_ts": self._last_checked_ts,
                "next_due_at": _iso(self._last_checked_ts + self.interval_seconds) if self._last_checked_ts else None,
                "error": dict(self._last_error) if self._last_error else None,
                "check": dict(pending) if pending else None,
            }

    def wait_for_idle(self, timeout: float = 30.0) -> bool:
        """测试/调试辅助：等待后台自动检查结束。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                if not self._in_progress:
                    return True
            time.sleep(0.01)
        with self._lock:
            return not self._in_progress

    # ------------------------------------------------------------ worker
    def _run_check(self) -> None:
        result: dict | None = None
        error: dict | None = None
        try:
            with self._lock:
                # 在真正发起请求前再次判断，避免手动检查刚好完成时重复检查。
                if not self._is_due_locked(float(self._now())):
                    self._in_progress = False
                    return
            result = self.manager.check()
        except UpdateError as exc:
            if exc.code != "busy":
                error = {"code": exc.code, "message": exc.message, "detail": exc.detail or ""}
            log.info("auto update check skipped/failed: %s (%s)", exc.message, exc.code)
        except Exception as exc:  # noqa: BLE001
            error = {"code": "auto_check_internal", "message": "自动检查更新时出现内部错误。", "detail": str(exc)[:240]}
            log.exception("auto update check crashed")
        with self._lock:
            self._in_progress = False
            self._last_error = error
            if result is None:
                return
            now = float(self._now())
            if result.get("has_update"):
                # 等用户真正看到提示后再开始计时，防止启动瞬间关闭程序导致提示丢失。
                self._pending_notice = dict(result)
                self._pending_at = now
                self._last_error = None
                log.info(
                    "auto update found newer version %s (current=%s)",
                    result.get("latest_version"),
                    self.manager.current_version if hasattr(self.manager, "current_version") else "?",
                )
            else:
                self._last_checked_ts = now
                self._last_error = None
                self._save_last_checked(now)
                log.info("auto update check found no newer version (current=%s)", result.get("current_version"))
