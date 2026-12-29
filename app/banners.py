"""当前 UP 卡池：读取《鸣潮》国服官方游戏内公告并本地缓存。

数据来自库洛官方游戏公告接口的推荐区（tag=7，唤取类公告），直接包含
池名、类型、5 星 UP 名称以及活动时间的绝对日期。与新闻页相比，游戏内公告
更新更及时，并且能同时覆盖普通角色/武器池与联动返场池。
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import APP_VERSION

log = logging.getLogger("wuwa_archive")

# 国服《鸣潮》游戏内公告入口；入口文件里带有当前内容目录，目录变更时会自动跟随。
BANNER_NOTICE_ENTRY_URL = (
    "https://aki-gm-resources-back.aki-game.com/gamenotice/G152/"
    "76402e5b20be2c39f095a152090afddc/entrypoint.json"
)
BANNER_NOTICE_FALLBACK_URL = (
    "https://aki-gm-resources-back.aki-game.com/gamenotice/G152/"
    "76402e5b20be2c39f095a152090afddc/zh-Hans.json"
)
BANNER_SOURCE_LABEL = "鸣潮官方游戏内公告（国服）"
BANNER_SOURCE_URL = "https://mc.kurogames.com/main"
BANNER_CACHE_FILENAME = "banner_cache.json"
BANNER_CACHE_VERSION = 1
# 卡池通常数周才更换一次；30 分钟缓存既能避免重复请求，也能在阶段切换后较快更新。
BANNER_CACHE_TTL_SECONDS = 30 * 60
BANNER_FETCH_TIMEOUT = 12
BANNER_MAX_JSON_BYTES = 4 * 1024 * 1024
BANNER_QUEUE_LIMIT = 80
BANNER_RETRY_COOLDOWN_SECONDS = 30
BANNER_USER_AGENT = f"WuwaGachaArchive/{APP_VERSION}"
SERVER_TZ = timezone(timedelta(hours=8))

_CN_DATETIME_RE = re.compile(
    r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*(\d{1,2})\s*[:：]\s*(\d{2})"
)
_ISO_DATETIME_RE = re.compile(
    r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})[ T](\d{1,2}):(\d{2})"
)
_TITLE_BRACKET_RE = re.compile(r"^[\[【「『]\s*(.+?)\s*[\]】」』]\s*(.*)$")
_UP_RE = re.compile(r"5星\s*(角色|武器)\s*[「『“\"]([^」』”\"]{1,80})[」』”\"]")


class BannerError(Exception):
    """当前卡池读取失败，可直接展示给用户。"""

    def __init__(self, message: str, code: str = "banner_error", detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.detail = detail


def _clean_text(value: object, limit: int = 120) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def _localized_title(raw: object) -> str:
    if isinstance(raw, dict):
        value = raw.get("zh-Hans") or raw.get("zh-CN") or raw.get("zh-Hant") or ""
    elif isinstance(raw, list):
        value = " ".join(str(part) for part in raw)
    else:
        value = raw
    return _clean_text(value)


def _json_from_url(url: str, *, timeout: float = BANNER_FETCH_TIMEOUT) -> object:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": BANNER_USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", None) or response.getcode()
            if status and int(status) != 200:
                raise BannerError(f"官方卡池接口返回了 HTTP {status}。", "banner_http")
            raw = response.read(BANNER_MAX_JSON_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise BannerError(
            f"读取官方卡池公告失败（HTTP {exc.code}）。",
            "banner_http",
            str(exc)[:200],
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BannerError("无法连接鸣潮官方卡池公告接口。", "banner_network", str(exc)[:240]) from exc
    if len(raw) > BANNER_MAX_JSON_BYTES:
        raise BannerError("官方卡池公告内容异常过大。", "banner_too_large")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BannerError("官方卡池公告返回了无法解析的内容。", "banner_bad_json", str(exc)[:200]) from exc


def _notice_content_urls(*, timeout: float = BANNER_FETCH_TIMEOUT) -> list[str]:
    urls: list[str] = []
    entry_error: BannerError | None = None
    try:
        entry = _json_from_url(BANNER_NOTICE_ENTRY_URL, timeout=timeout)
        content_urls = entry.get("contentUrl") if isinstance(entry, dict) else None
        if isinstance(content_urls, list):
            for raw_url in content_urls:
                if not isinstance(raw_url, str) or not raw_url.startswith(("http://", "https://")):
                    continue
                base = raw_url.rsplit("/", 1)[0]
                # 优先读取简体中文完整公告；同目录的 notice.json 作为兼容回退。
                urls.append(base + "/zh-Hans.json")
                if raw_url not in urls:
                    urls.append(raw_url)
    except BannerError as exc:
        entry_error = exc
    urls.append(BANNER_NOTICE_FALLBACK_URL)
    # 去重并保持顺序。
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    if not unique and entry_error:
        raise entry_error
    return unique


def fetch_official_notice_data(*, timeout: float = BANNER_FETCH_TIMEOUT) -> object:
    errors: list[str] = []
    for url in _notice_content_urls(timeout=timeout):
        try:
            return _json_from_url(url, timeout=timeout)
        except BannerError as exc:
            errors.append(f"{url}: {exc.message}")
    raise BannerError(
        "暂时无法读取鸣潮官方游戏内公告。",
        "banner_fetch_failed",
        "; ".join(errors)[:500] or None,
    )


def _html_to_lines(raw: str) -> list[str]:
    text = re.sub(r"<br\s*/?>", "\n", str(raw or ""), flags=re.I)
    text = re.sub(r"</(?:div|p|li|h[1-6]|tr|td|th)>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    lines: list[str] = []
    for line in text.splitlines():
        cleaned = re.sub(r"[ \t\r\f\v]+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def _datetime_matches(text: str) -> list[re.Match]:
    matches = list(_CN_DATETIME_RE.finditer(text))
    if not matches:
        matches = list(_ISO_DATETIME_RE.finditer(text))
    return matches


def _match_to_ts(match: re.Match) -> float | None:
    try:
        year, month, day, hour, minute = (int(part) for part in match.groups()[:5])
        return datetime(year, month, day, hour, minute, tzinfo=SERVER_TZ).timestamp()
    except ValueError:
        return None


def _activity_end_ts(lines: list[str], fallback: float) -> float:
    for index, line in enumerate(lines):
        if "活动时间" not in line and "活動時間" not in line:
            continue
        window = " ".join(lines[index : index + 4])
        matches = _datetime_matches(window)
        for match in reversed(matches):
            ts = _match_to_ts(match)
            if ts is not None:
                return ts
        break
    return fallback


def _extract_banner_name(title: str, up_name: str) -> tuple[str, str]:
    match = _TITLE_BRACKET_RE.match(title)
    if match:
        banner_name = _clean_text(match.group(1), 80) or up_name
        kind_label = _clean_text(match.group(2), 60)
    else:
        banner_name = up_name
        kind_label = title
    if not kind_label:
        kind_label = "唤取"
    return banner_name, kind_label


def parse_banner_notices(data: object) -> list[dict]:
    """把官方游戏内公告 JSON 解析为卡池字典列表。"""
    if not isinstance(data, dict):
        raise BannerError("官方卡池公告格式不正确。", "banner_bad_format")
    groups = [data.get(name) for name in ("recommend", "game", "activity")]
    seen: set[str] = set()
    banners: list[dict] = []
    for group in groups:
        if not isinstance(group, list):
            continue
        for notice in group:
            if not isinstance(notice, dict):
                continue
            try:
                tag = int(notice.get("tag") or 0)
            except (TypeError, ValueError):
                continue
            if tag != 7:
                continue
            title = _localized_title(notice.get("tabTitle"))
            if "唤取" not in title:
                continue
            notice_id = str(notice.get("id") or "").strip()
            if not notice_id or notice_id in seen:
                continue
            content = str(notice.get("content") or "")
            lines = _html_to_lines(content)
            text = "\n".join(lines)
            up_match = _UP_RE.search(text)
            if not up_match:
                log.debug("banner notice %s has no 5-star target; skipping", notice_id)
                continue
            up_type = up_match.group(1)  # 角色 / 武器
            up_name = _clean_text(up_match.group(2), 80)
            if not up_name:
                continue
            banner_name, kind_label = _extract_banner_name(title, up_name)
            try:
                starts_ts = float(notice.get("startTimeMs")) / 1000.0
            except (TypeError, ValueError):
                starts_ts = 0.0
            try:
                fallback_end = float(notice.get("endTimeMs")) / 1000.0
            except (TypeError, ValueError):
                fallback_end = 0.0
            ends_ts = _activity_end_ts(lines, fallback_end)
            if ends_ts <= 0 or ends_ts <= starts_ts:
                log.debug("banner notice %s has invalid time window (%s..%s); skipping", notice_id, starts_ts, ends_ts)
                continue
            is_collab = "联动" in kind_label
            if up_type == "角色":
                kind = "collab_character" if is_collab else "character"
            else:
                kind = "collab_weapon" if is_collab else "weapon"
            end_dt = datetime.fromtimestamp(ends_ts, SERVER_TZ)
            banners.append(
                {
                    "id": notice_id,
                    "kind": kind,
                    "kind_label": kind_label,
                    "banner_name": banner_name,
                    "up_name": up_name,
                    "up_type": up_type,
                    "quality": 5,
                    "starts_ts": starts_ts,
                    "ends_ts": ends_ts,
                    "ends_at": end_dt.isoformat(timespec="seconds"),
                    "ends_text": end_dt.strftime("%Y-%m-%d %H:%M"),
                    "official_title": title,
                }
            )
            seen.add(notice_id)
    banners.sort(key=lambda item: (item["starts_ts"], item["id"]))
    return banners


def fetch_official_banners(*, timeout: float = BANNER_FETCH_TIMEOUT) -> list[dict]:
    # 这里仍由给定时钟判断是否过期，解析器本身不依赖当前时间。
    data = fetch_official_notice_data(timeout=timeout)
    return parse_banner_notices(data)


class BannerService:
    """带本地缓存的当前卡池读取器。"""

    def __init__(
        self,
        data_dir: Path,
        *,
        fetcher=None,
        now=None,
        ttl_seconds: int = BANNER_CACHE_TTL_SECONDS,
        cache_filename: str = BANNER_CACHE_FILENAME,
    ):
        self.data_dir = Path(data_dir)
        self._fetcher = fetcher or fetch_official_banners
        self._now = now or time.time
        self.ttl_seconds = int(ttl_seconds)
        self._cache_path = self.data_dir / cache_filename
        self._lock = threading.RLock()
        self._cache = self._load_cache()
        self._last_error: BannerError | None = None
        self._last_attempt_ts = 0.0

    # ------------------------------------------------------------ cache
    def _load_cache(self) -> dict | None:
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or int(data.get("schema") or 0) != BANNER_CACHE_VERSION:
                return None
            banners = data.get("banners")
            if not isinstance(banners, list):
                return None
            # 仅保留结构完整的条目，避免手工损坏缓存导致界面异常。
            clean = [item for item in banners if isinstance(item, dict) and item.get("up_name") and item.get("ends_ts")]
            data["banners"] = clean
            return data
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None

    def _save_cache(self, banners: list[dict], fetched_ts: float) -> None:
        payload = {
            "schema": BANNER_CACHE_VERSION,
            "fetched_ts": int(fetched_ts),
            "fetched_at": datetime.fromtimestamp(fetched_ts).astimezone().isoformat(timespec="seconds"),
            "source": {"label": BANNER_SOURCE_LABEL, "url": BANNER_SOURCE_URL},
            "banners": banners[:BANNER_QUEUE_LIMIT],
        }
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            temp = self._cache_path.with_suffix(self._cache_path.suffix + ".tmp")
            temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, self._cache_path)
        except OSError:
            log.warning("无法写入卡池缓存", exc_info=True)

    def _cache_due_locked(self, cache: dict | None, now: float, force: bool) -> bool:
        if force:
            return True
        if not cache:
            return True
        try:
            fetched_ts = float(cache.get("fetched_ts") or 0)
        except (TypeError, ValueError):
            fetched_ts = 0.0
        if fetched_ts <= 0 or now - fetched_ts >= self.ttl_seconds or now < fetched_ts:
            return True
        # 旧缓存里已有卡池结束，说明数据跨越了阶段切换，应立刻取新公告。
        for item in cache.get("banners") or []:
            try:
                if float(item.get("ends_ts") or 0) <= now:
                    return True
            except (TypeError, ValueError):
                return True
        return False

    # ------------------------------------------------------------ fetch/prefetch
    def prefetch(self) -> None:
        """启动时在后台预热缓存；已有新鲜缓存时不会发请求。"""
        def worker() -> None:
            try:
                self.snapshot()
            except BannerError as exc:
                log.info("banner prefetch failed: %s (%s)", exc.message, exc.code)

        threading.Thread(target=worker, name="wuwa-banner-prefetch", daemon=True).start()

    def snapshot(self, *, force: bool = False) -> dict:
        with self._lock:
            now = float(self._now())
            cache = self._cache
            needs_fetch = self._cache_due_locked(cache, now, force)
            error: BannerError | None = None
            # 刚失败过时短暂冷却，避免启动预热与页面加载同时超时等待。
            if needs_fetch and not force:
                if self._last_error is not None and now - self._last_attempt_ts < BANNER_RETRY_COOLDOWN_SECONDS:
                    needs_fetch = False
                    error = self._last_error
            if needs_fetch:
                self._last_attempt_ts = now
                try:
                    fetched = self._fetcher()
                    if not isinstance(fetched, list) or not fetched:
                        raise BannerError("官方公告中暂未解析到当期唤取卡池。", "banner_empty")
                    banners = [
                        dict(item)
                        for item in fetched
                        if isinstance(item, dict) and float(item.get("ends_ts") or 0) > now
                    ]
                    if not banners:
                        raise BannerError("官方公告里的卡池均已结束。", "banner_empty")
                    fetched_cache = {
                        "schema": BANNER_CACHE_VERSION,
                        "fetched_ts": now,
                        "fetched_at": datetime.fromtimestamp(now).astimezone().isoformat(timespec="seconds"),
                        "source": {"label": BANNER_SOURCE_LABEL, "url": BANNER_SOURCE_URL},
                        "banners": banners,
                    }
                    self._cache = fetched_cache
                    cache = fetched_cache
                    self._last_error = None
                    self._save_cache(banners, now)
                except BannerError as exc:
                    error = exc
                    self._last_error = exc
                    log.info("banner fetch failed: %s (%s)", exc.message, exc.code)
                except Exception as exc:  # noqa: BLE001
                    error = BannerError("读取官方卡池时出现内部错误。", "banner_internal", str(exc)[:200])
                    self._last_error = error
                    log.exception("banner fetch crashed")
            if cache is None:
                if error is None:
                    error = self._last_error or BannerError("还没有可用的官方卡池数据。", "banner_empty")
                raise error

            active = []
            for item in cache.get("banners") or []:
                try:
                    starts_ts = float(item.get("starts_ts") or 0)
                    ends_ts = float(item.get("ends_ts") or 0)
                except (TypeError, ValueError):
                    continue
                if starts_ts <= now < ends_ts:
                    active.append(dict(item))
            source = cache.get("source") if isinstance(cache.get("source"), dict) else {}
            try:
                fetched_ts = float(cache.get("fetched_ts") or 0)
            except (TypeError, ValueError):
                fetched_ts = 0.0
            stale = bool(error) or any(
                float(item.get("ends_ts") or 0) <= now for item in (cache.get("banners") or []) if isinstance(item, dict)
            )
            return {
                "banners": active,
                "fetched_ts": fetched_ts,
                "fetched_at": cache.get("fetched_at") or None,
                "stale": stale,
                "warning": error.message if error else None,
                "error_code": error.code if error else None,
                "source": {
                    "label": source.get("label") or BANNER_SOURCE_LABEL,
                    "url": source.get("url") or BANNER_SOURCE_URL,
                },
            }
