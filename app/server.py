"""本地 HTTP 服务：静态页面 + 本机数据 API。只监听 127.0.0.1。"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import mimetypes
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import APP_NAME, APP_VERSION
from .auto_update import AutoUpdateController
from .banners import BannerError, BannerService
from .official import OfficialImportError, fetch_official_records
from .screenshot import ScreenshotError, parse_screenshot
from .store import Store, StoreError
from .updater import UpdateError, UpdateManager

log = logging.getLogger("wuwa_archive")

MAX_BODY_BYTES = 64 * 1024 * 1024
MAX_POSTER_BYTES = 48 * 1024 * 1024
CLIENT_SHUTDOWN_GRACE_SECONDS = 2.5
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".txt": "text/plain; charset=utf-8",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str, code: str = "api_error", detail: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
        self.detail = detail


class AppContext:
    def __init__(
        self,
        store: Store,
        web_dir: Path,
        assets_dir: Path,
        data_dir: Path,
        *,
        desktop_mode: str = "browser",
        can_shutdown: bool = True,
        update_manager: UpdateManager | None = None,
    ):
        self.store = store
        self.web_dir = web_dir.resolve()
        self.assets_dir = assets_dir.resolve()
        self.data_dir = data_dir.resolve()
        self.desktop_mode = desktop_mode
        # 使用独立应用窗口时关闭窗口即退出；普通浏览器回退模式下关闭页面也会自动退出。
        # can_shutdown 决定页面中是否显示「退出程序」按钮。
        self.can_shutdown = can_shutdown
        self.shutdown_event = threading.Event()
        # 更新安装时由服务端标记原因，主进程据此关闭旧的应用窗口再退出。
        self.shutdown_reason = ""
        # 更新管理器只保存待安装版本与下载状态；检查由启动自动调度或用户点击触发。
        self.update_manager = update_manager or UpdateManager(
            base_dir=self.web_dir.parent,
            data_dir=self.data_dir,
        )
        self.auto_update = AutoUpdateController(self.update_manager, self.data_dir)
        self.banners = BannerService(self.data_dir)
        self._background_lock = threading.Lock()
        self._background_started = False
        # 页面关闭后的自动退出：每个打开的界面页登记一个临时令牌，最后一个页面关闭后
        # 留一段极短宽限时间给刷新/跳转后的新页面重新登记，然后通知主进程退出。
        self.client_shutdown_grace = CLIENT_SHUTDOWN_GRACE_SECONDS
        self._client_lock = threading.Lock()
        self._active_clients: set[str] = set()
        # 单调递增的界面页登记次数，用于判断启动的浏览器是否真正打开了应用页面。
        self._client_registrations = 0
        self._client_shutdown_timer: threading.Timer | None = None
        # 本次运行中由 /api/poster/save 保存的长图，仅允许打开这些文件。
        self.saved_posters: set[str] = set()
        # 截图识别预览只在本次运行内缓存，避免前后端来回传整张图片做两次识别。
        self._screenshot_preview_lock = threading.Lock()
        self._screenshot_previews: dict[str, dict] = {}

    def put_screenshot_preview(self, uid: str, parsed: dict, source_name: str) -> str:
        token = secrets.token_urlsafe(18)
        now = time.time()
        with self._screenshot_preview_lock:
            # 清理过期/过多的预览，避免长时间运行时占用内存。
            cutoff = now - 30 * 60
            for key in [k for k, v in self._screenshot_previews.items() if float(v.get("created") or 0) < cutoff]:
                self._screenshot_previews.pop(key, None)
            while len(self._screenshot_previews) >= 8:
                oldest = min(self._screenshot_previews.items(), key=lambda kv: kv[1].get("created") or 0)
                self._screenshot_previews.pop(oldest[0], None)
            self._screenshot_previews[token] = {
                "uid": uid,
                "parsed": parsed,
                "source_name": source_name,
                "created": now,
            }
        return token

    def get_screenshot_preview(self, token: str) -> dict | None:
        token = str(token or "").strip()
        if not token:
            return None
        with self._screenshot_preview_lock:
            item = self._screenshot_previews.get(token)
            if not item:
                return None
            if time.time() - float(item.get("created") or 0) > 30 * 60:
                self._screenshot_previews.pop(token, None)
                return None
            return item

    def drop_screenshot_preview(self, token: str) -> None:
        with self._screenshot_preview_lock:
            self._screenshot_previews.pop(str(token or ""), None)

    def register_client(self, token: str) -> None:
        """登记一个已打开的界面页面；页面加载或从 bfcache 恢复时调用。"""
        token = str(token or "").strip()
        if not token:
            return
        with self._client_lock:
            if self.shutdown_event.is_set():
                return
            if token not in self._active_clients:
                self._client_registrations += 1
            self._active_clients.add(token)
            self._cancel_client_shutdown_locked()
            log.debug(
                "界面页面已连接：active=%s registrations=%s",
                len(self._active_clients),
                self._client_registrations,
            )

    def active_client_count(self) -> int:
        with self._client_lock:
            return len(self._active_clients)

    def client_registration_count(self) -> int:
        with self._client_lock:
            return self._client_registrations

    def client_closed(self, token: str) -> None:
        """页面关闭/跳转时注销；最后一个页面消失后异步退出本地服务。"""
        token = str(token or "").strip()
        if not token:
            return
        with self._client_lock:
            self._active_clients.discard(token)
            if self.shutdown_event.is_set():
                return
            if self._active_clients:
                self._cancel_client_shutdown_locked()
                return
            self._schedule_client_shutdown_locked()

    def _cancel_client_shutdown_locked(self) -> None:
        timer = self._client_shutdown_timer
        if timer is not None:
            timer.cancel()
            self._client_shutdown_timer = None

    def _schedule_client_shutdown_locked(self) -> None:
        self._cancel_client_shutdown_locked()
        timer = threading.Timer(self.client_shutdown_grace, self._shutdown_if_no_clients)
        timer.daemon = True
        self._client_shutdown_timer = timer
        timer.start()

    def _shutdown_if_no_clients(self) -> None:
        with self._client_lock:
            self._client_shutdown_timer = None
            if self._active_clients or self.shutdown_event.is_set():
                return
            log.info("界面页面已全部关闭，本地服务即将退出。")
            self.shutdown_event.set()

    def start_background_tasks(self) -> None:
        """启动时预热卡池缓存，并按三天间隔启动自动更新检查。

        只在本进程内执行一次；卡池读取与更新检查都在后台线程中完成，
        不会阻塞本地服务启动或首页渲染。界面侧也会调用幂等接口作为兜底。
        """
        with self._background_lock:
            if self._background_started:
                return
            self._background_started = True
        self.banners.prefetch()
        self.auto_update.start_if_due()

    def build_state(self, uid: str | None = None) -> dict:
        state = self.store.get_state(uid)
        state.update(
            {
                "app": APP_NAME,
                "version": APP_VERSION,
                "desktop_mode": self.desktop_mode,
                "data_dir": str(self.data_dir),
                "can_shutdown": bool(self.can_shutdown),
                "update": {
                    "release_page": self.update_manager.releases_url,
                    "release_pages": dict(self.update_manager.release_pages),
                    "default_source": self.update_manager.default_source,
                    "source_preference": self.update_manager.preferred_source,
                    "sources": self.update_manager.sources(),
                    "fallback_video_url": self.update_manager.fallback_video_url,
                    "install_supported": self.update_manager.install_supported(),
                },
            }
        )
        return state


def _json_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _decode_image_payload(body: dict) -> bytes:
    raw = body.get("data")
    if not isinstance(raw, str) or not raw.strip():
        raw = body.get("image_base64")
    if not isinstance(raw, str) or not raw.strip():
        raw = body.get("image")
    if not isinstance(raw, str) or not raw.strip():
        raise ApiError(400, "没有收到截图数据。", "empty_image")
    text = raw.strip()
    if text.startswith("data:"):
        if "," not in text:
            raise ApiError(400, "截图数据格式不正确。", "invalid_image")
        text = text.split(",", 1)[1]
    text = re.sub(r"\s+", "", text)
    try:
        data = base64.b64decode(text.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError, binascii.Error):
        raise ApiError(400, "截图数据格式不正确。", "invalid_image")
    if not data:
        raise ApiError(400, "没有收到截图数据。", "empty_image")
    return data


def _screenshot_error_status(exc: ScreenshotError) -> int:
    if exc.code in {
        "empty_image",
        "invalid_image",
        "feature_code_missing",
        "layout_not_recognized",
        "section_title_unrecognized",
        "no_pools",
        "no_cards",
        "card_crop_invalid",
        "card_features_missing",
        "card_no_reference",
        "card_unrecognized",
        "pity_unrecognized",
    }:
        return 400
    if exc.code in {"ocr_dependency_missing", "catalog_missing", "catalog_no_icons"}:
        return 500
    return 400


def default_desktop_dir() -> Path:
    """返回系统桌面文件夹（支持 Windows 已知文件夹重定向，例如桌面已移动）。"""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as key:
                raw, _ = winreg.QueryValueEx(key, "Desktop")
            expanded = os.path.expandvars(str(raw)).strip()
            if expanded:
                return Path(expanded)
        except OSError:
            pass
    fallback = Path.home() / "Desktop"
    return fallback if fallback.is_dir() else Path.home()


def safe_poster_filename(filename: str) -> str:
    """把前端传来的文件名清理成安全的单层 PNG 文件名。"""
    name = Path(str(filename or "")).name.strip()
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name)
    name = name.strip(" .")
    if not name:
        name = "抽卡统计_" + datetime.now().strftime("%Y-%m-%d") + ".png"
    if not name.lower().endswith(".png"):
        name += ".png"
    stem = name[:-4]
    if len(stem) > 120:
        stem = stem[:120]
    return stem + ".png"


def write_png_unique(directory: Path, filename: str, data: bytes) -> Path:
    """在目标目录写入 PNG；同名时自动加序号，绝不覆盖已有文件。"""
    directory.mkdir(parents=True, exist_ok=True)
    stem = filename[:-4]
    for n in range(1, 1000):
        name = filename if n == 1 else f"{stem} ({n}).png"
        candidate = directory / name
        try:
            with open(candidate, "xb") as fh:
                fh.write(data)
        except FileExistsError:
            continue
        return candidate
    raise OSError("同一目录下同名长图过多")


def make_handler(ctx: AppContext):
    web_root = ctx.web_dir
    assets_root = ctx.assets_dir

    class Handler(BaseHTTPRequestHandler):
        server_version = "WuwaGachaArchive/1.0"
        protocol_version = "HTTP/1.1"

        # ------------------------------------------------------------ utils
        def log_message(self, fmt, *args):  # noqa: A003
            log.debug("%s - %s", self.address_string(), fmt % args)

        def _send(
            self,
            status: int,
            body: bytes,
            content_type: str,
            *,
            cache: str = "no-store",
            extra_headers: dict[str, str] | None = None,
            head_only: bool = False,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; connect-src 'self'; font-src 'self' data:; base-uri 'none'; "
                "form-action 'self'; frame-ancestors 'none'",
            )
            if extra_headers:
                for key, value in extra_headers.items():
                    self.send_header(key, value)
            self.end_headers()
            if not head_only:
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def _send_json(self, status: int, obj, head_only: bool = False) -> None:
            self._send(status, _json_bytes(obj), "application/json; charset=utf-8", cache="no-store", head_only=head_only)

        def _error(self, status: int, message: str, code: str = "api_error", detail: str | None = None) -> None:
            payload = {"ok": False, "error": {"code": code, "message": message}}
            if detail:
                payload["error"]["detail"] = detail
            self._send_json(status, payload)

        def _read_json(self):
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ApiError(400, "请求格式不正确。", "bad_request")
            if length <= 0:
                raise ApiError(400, "请求内容为空。", "bad_request")
            if length > MAX_BODY_BYTES:
                raise ApiError(413, "上传内容过大。", "payload_too_large")
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "请求内容不是有效的 JSON。", "bad_request")

        def _query(self):
            parsed = urllib.parse.urlsplit(self.path)
            params: dict[str, str] = {}
            for key, values in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items():
                if values:
                    params[key] = values[-1]
            return parsed.path, params

        def _int_param(self, params: dict, key: str) -> int | None:
            raw = (params.get(key) or "").strip()
            if not raw:
                return None
            try:
                return int(raw)
            except ValueError:
                return None

        # ------------------------------------------------------------ routes
        def do_HEAD(self):  # noqa: N802
            self._handle("GET", head_only=True)

        def do_GET(self):  # noqa: N802
            self._handle("GET")

        def do_POST(self):  # noqa: N802
            self._handle("POST")

        def do_OPTIONS(self):  # noqa: N802
            # 仅本机同源使用；不提供跨域写入。
            self._send(204, b"", "text/plain", extra_headers={"Allow": "GET, POST, HEAD"})

        def _handle(self, method: str, head_only: bool = False) -> None:
            path, params = self._query()
            # 仅接受通过本机环回地址访问，防止 DNS rebinding 等跨站读取本机接口。
            host_header = (self.headers.get("Host") or "").strip().lower()
            host_name = host_header.rsplit(":", 1)[0] if host_header.count(":") == 1 else host_header
            if host_name not in ("127.0.0.1", "localhost"):
                log.warning("Rejected request with unexpected Host header: %s", host_header[:120])
                self._error(403, "仅允许通过本机地址访问。", "forbidden_host")
                return
            log.debug("%s %s (Host=%s)", method, path, host_header)
            try:
                if path.startswith("/api/"):
                    self._handle_api(method, path, params)
                elif method == "GET":
                    self._serve_static(path, params, head_only=head_only)
                else:
                    self._error(404, "接口不存在。", "not_found")
            except ApiError as exc:
                self._error(exc.status, exc.message, exc.code, exc.detail)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:  # noqa: BLE001
                log.exception("Unhandled error for %s %s", method, path)
                try:
                    self._error(500, "程序处理请求时出现异常，请查看 data/logs/app.log。", "internal_error")
                except Exception:  # noqa: BLE001
                    pass

        def _handle_api(self, method: str, path: str, params: dict) -> None:
            if path == "/api/state" and method == "GET":
                uid = (params.get("uid") or "").strip() or None
                state = ctx.build_state(uid)
                self._send_json(200, {"ok": True, "state": state})
                return

            if path == "/api/update/status" and method == "GET":
                self._send_json(200, {"ok": True, "update": ctx.update_manager.status()})
                return

            if path == "/api/update/auto/start" and method == "POST":
                self._read_json()
                started = ctx.auto_update.start_if_due()
                self._send_json(200, {"ok": True, "started": started, "auto": ctx.auto_update.status()})
                return

            if path == "/api/update/auto/status" and method == "GET":
                self._send_json(200, {"ok": True, "auto": ctx.auto_update.status()})
                return

            if path == "/api/update/auto/ack" and method == "POST":
                self._read_json()
                cleared = ctx.auto_update.acknowledge_notice()
                self._send_json(200, {"ok": True, "cleared": cleared, "auto": ctx.auto_update.status()})
                return

            if path == "/api/update/check" and method == "POST":
                body = self._read_json()
                source = body.get("source") if isinstance(body, dict) else None
                try:
                    result = ctx.update_manager.check(source)
                except UpdateError as exc:
                    raise ApiError(exc.status_code, exc.message, exc.code, exc.detail)
                # 手动检查也已经确认了最新版本，刷新三天计时并撤销待展示的自动提示。
                ctx.auto_update.record_check_success(result)
                self._send_json(200, {"ok": True, "update": result})
                return

            if path == "/api/update/download" and method == "POST":
                self._read_json()
                try:
                    update = ctx.update_manager.start_download()
                except UpdateError as exc:
                    raise ApiError(exc.status_code, exc.message, exc.code, exc.detail)
                self._send_json(200, {"ok": True, "update": update})
                return

            if path == "/api/update/apply" and method == "POST":
                self._read_json()
                try:
                    result = ctx.update_manager.apply()
                except UpdateError as exc:
                    raise ApiError(exc.status_code, exc.message, exc.code, exc.detail)
                ctx.shutdown_reason = "update"
                self._send_json(200, {"ok": True, "result": result, "update": ctx.update_manager.status()})

                def _shutdown_after_update() -> None:
                    # 先让浏览器收到接口响应，再退出服务并由独立安装脚本替换文件。
                    time.sleep(0.8)
                    ctx.shutdown_event.set()

                threading.Thread(target=_shutdown_after_update, daemon=True).start()
                return

            if path == "/api/client/active" and method == "POST":
                body = self._read_json()
                token = str(body.get("token") or "").strip() if isinstance(body, dict) else ""
                if not token or len(token) > 128:
                    raise ApiError(400, "页面会话令牌无效。", "bad_request")
                ctx.register_client(token)
                self._send_json(200, {"ok": True})
                return

            if path == "/api/client/closed" and method == "POST":
                token = (params.get("token") or "").strip()
                if not token or len(token) > 128:
                    raise ApiError(400, "页面会话令牌无效。", "bad_request")
                ctx.client_closed(token)
                self._send_json(200, {"ok": True})
                return

            if path == "/api/banners" and method == "GET":
                force = str(params.get("refresh") or "").strip().lower() in {"1", "true", "yes", "force"}
                try:
                    result = ctx.banners.snapshot(force=force)
                except BannerError as exc:
                    raise ApiError(502, exc.message, exc.code, exc.detail)
                self._send_json(200, {"ok": True, **result})
                return

            if path == "/api/records" and method == "GET":
                uid = (params.get("uid") or "").strip() or None
                if not uid:
                    # 未指定则使用当前账号
                    uid = ctx.store.active_uid()
                result = ctx.store.get_records_page(
                    uid,
                    pool=self._int_param(params, "pool"),
                    rarity=self._int_param(params, "rarity"),
                    q=(params.get("q") or "").strip() or None,
                    page=self._int_param(params, "page") or 1,
                    page_size=self._int_param(params, "page_size") or 50,
                )
                self._send_json(200, {"ok": True, **result})
                return

            if path == "/api/screenshots" and method == "GET":
                uid = (params.get("uid") or "").strip()
                if not uid:
                    uid = ctx.store.active_uid() or ""
                if not uid:
                    self._send_json(200, {"ok": True, "uid": None, "items": [], "total": 0, "pools": [], "imports": []})
                    return
                self._send_json(200, {"ok": True, **ctx.store.get_screenshot_records(uid)})
                return

            if path == "/api/export" and method == "GET":
                uid = (params.get("uid") or "").strip()
                scope = None if uid in ("", "all") else uid
                payload = ctx.store.export_payload(scope)
                body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
                stamp = datetime.now().strftime("%Y%m%d-%H%M")
                if scope:
                    cn_name = f"鸣潮抽卡存档_{scope}_{stamp}.json"
                    ascii_name = f"wuwa-gacha-{scope}-{stamp}.json"
                else:
                    cn_name = f"鸣潮抽卡存档_全部账号_{stamp}.json"
                    ascii_name = f"wuwa-gacha-all-{stamp}.json"
                disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{urllib.parse.quote(cn_name)}"
                self._send(
                    200,
                    body,
                    "application/json; charset=utf-8",
                    cache="no-store",
                    extra_headers={"Content-Disposition": disposition},
                )
                return

            if method != "POST":
                raise ApiError(404, "接口不存在。", "not_found")

            if path == "/api/poster/save":
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ApiError(400, "请求内容格式不正确。", "bad_request")
                filename = safe_poster_filename(str(body.get("filename") or ""))
                raw_data = body.get("data")
                if not isinstance(raw_data, str) or not raw_data.strip():
                    raise ApiError(400, "缺少长图数据。", "bad_request")
                if raw_data.startswith("data:"):
                    raw_data = raw_data.split(",", 1)[-1]
                try:
                    image_bytes = base64.b64decode(raw_data.encode("ascii"), validate=True)
                except (ValueError, UnicodeEncodeError, binascii.Error):
                    raise ApiError(400, "长图数据格式不正确。", "bad_request")
                if len(image_bytes) > MAX_POSTER_BYTES:
                    raise ApiError(413, "长图文件过大，无法保存。", "payload_too_large")
                if len(image_bytes) < 64 or not image_bytes.startswith(PNG_SIGNATURE):
                    raise ApiError(400, "长图数据不是有效的 PNG 图片。", "bad_request")
                primary_override = os.environ.get("WUWA_POSTER_DIR", "").strip()
                primary = Path(primary_override).expanduser() if primary_override else default_desktop_dir()
                saved: Path | None = None
                fallback = False
                errors: list[str] = []
                for idx, target in enumerate([primary, ctx.data_dir / "exports"]):
                    try:
                        saved = write_png_unique(target, filename, image_bytes)
                        fallback = idx > 0
                        break
                    except OSError as exc:
                        errors.append(f"{target}: {exc}")
                        log.warning("poster save failed: target=%s error=%s", target, exc)
                if saved is None:
                    raise ApiError(
                        500,
                        "无法保存长图：没有写入权限。已尝试保存到系统下载文件夹和程序 data/exports 文件夹，均失败；请检查文件夹权限后重试。",
                        "poster_save_failed",
                        "; ".join(errors)[:300] or None,
                    )
                saved_path = str(saved.resolve())
                ctx.saved_posters.add(saved_path)
                log.info("poster saved: path=%s bytes=%s fallback=%s", saved_path, len(image_bytes), fallback)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "path": saved_path,
                        "directory": str(saved.parent),
                        "file_name": saved.name,
                        "size": len(image_bytes),
                        "fallback": fallback,
                    },
                )
                return

            if path in ("/api/poster/open", "/api/poster/reveal"):
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ApiError(400, "请求内容格式不正确。", "bad_request")
                raw_path = str(body.get("path") or "").strip()
                if not raw_path:
                    raise ApiError(400, "缺少长图路径。", "bad_request")
                try:
                    target = Path(raw_path).resolve()
                except OSError:
                    raise ApiError(400, "长图路径不正确。", "bad_request")
                if str(target) not in ctx.saved_posters:
                    raise ApiError(403, "只能打开本次导出的长图。", "forbidden")
                if not target.is_file():
                    raise ApiError(404, "长图文件不存在，可能已被移动或删除。", "not_found")
                try:
                    if path == "/api/poster/reveal":
                        folder = str(target.parent)
                        if os.name == "nt":
                            subprocess.Popen(
                                ["explorer.exe", "/select,", str(target)],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL,
                            )
                        elif os.name == "posix":
                            subprocess.Popen(["xdg-open", folder], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        else:
                            raise OSError("不支持的系统")
                    else:
                        if os.name == "nt":
                            os.startfile(str(target))  # type: ignore[attr-defined]
                        elif os.name == "posix":
                            subprocess.Popen(["xdg-open", str(target)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        else:
                            raise OSError("不支持的系统")
                except Exception as exc:  # noqa: BLE001
                    raise ApiError(500, "无法打开长图，请手动打开：" + str(target), "open_failed", str(exc)[:160])
                self._send_json(200, {"ok": True})
                return

            if path == "/api/import/link":
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ApiError(400, "请求内容格式不正确。", "bad_request")
                url = body.get("url") or body.get("link") or ""
                if not isinstance(url, str) or not url.strip():
                    raise ApiError(400, "请先粘贴官方抽卡链接。", "empty_url")
                try:
                    fetched = fetch_official_records(url)
                except OfficialImportError as exc:
                    status = 400 if exc.code == "invalid_url" else 502
                    raise ApiError(status, exc.message, exc.code, exc.detail)
                except Exception as exc:  # noqa: BLE001
                    log.exception("fetch_official_records crashed")
                    raise ApiError(502, "读取官方抽卡记录时发生未知错误，请稍后重试。", "official_error", str(exc)[:200])

                result = ctx.store.merge_pools(
                    fetched["uid"],
                    fetched["records_by_pool"],
                    "link",
                    message="官方抽卡链接导入",
                )
                result["region"] = fetched["region"]
                result["cloud"] = bool(fetched.get("cloud"))
                result["input_format"] = fetched.get("input_format", "url")
                result["warnings"] = fetched.get("warnings", [])
                state = ctx.build_state(result["uid"])
                log.info(
                    "link import uid=%s incoming=%s added=%s duplicates=%s",
                    result["uid"], result["incoming"], result["added"], result["duplicates"],
                )
                self._send_json(200, {"ok": True, "result": result, "state": state})
                return

            if path == "/api/import/screenshot/preview":
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ApiError(400, "请求内容格式不正确。", "bad_request")
                uid = str(body.get("uid") or "").strip()
                if not uid:
                    uid = ctx.store.active_uid() or ""
                accounts = ctx.store.get_accounts()
                by_uid = {a["uid"]: a for a in accounts}
                filename = Path(str(body.get("filename") or "截图")).name[:200]
                manual_raw = body.get("manual_cards")
                manual_cards: dict[str, str] = {}
                if manual_raw is not None:
                    if not isinstance(manual_raw, dict):
                        raise ApiError(400, "手动确认数据格式不正确。", "bad_request")
                    if len(manual_raw) > 200:
                        raise ApiError(400, "手动确认的卡片数量过多。", "bad_request")
                    for raw_key, raw_name in manual_raw.items():
                        key = str(raw_key or "").strip()
                        if not key or not isinstance(raw_name, str):
                            raise ApiError(400, "手动确认数据格式不正确。", "bad_request")
                        name = raw_name.strip()
                        if not name:
                            continue
                        if len(key) > 80 or len(name) > 80:
                            raise ApiError(400, "手动填写的名称过长。", "bad_request")
                        manual_cards[key] = name
                try:
                    image_bytes = _decode_image_payload(body)
                except ApiError:
                    raise
                started = time.time()
                try:
                    parsed = parse_screenshot(
                        image_bytes,
                        ctx.assets_dir,
                        manual_cards=manual_cards,
                        collect_unresolved=True,
                    )
                except ScreenshotError as exc:
                    raise ApiError(
                        _screenshot_error_status(exc),
                        exc.message,
                        exc.code,
                        exc.detail or None,
                    )
                except ImportError as exc:
                    log.exception("screenshot dependency import failed")
                    raise ApiError(
                        500,
                        "截图识别组件没有正确安装，请重新安装或升级到完整版本。",
                        "ocr_dependency_missing",
                        str(exc)[:200],
                    )
                feature_code = str(parsed.get("feature_code") or "")
                if not feature_code:
                    raise ApiError(
                        409,
                        "截图中没有可用的特征码，无法确认账号身份，本次未导入。",
                        "feature_code_missing",
                        f"当前账号 UID：{uid or '未选择'}",
                    )
                matched_account = by_uid.get(feature_code)
                if uid and feature_code != uid and matched_account is not None:
                    raise ApiError(
                        409,
                        (
                            f"截图特征码 {feature_code} 与当前账号 UID {uid} 不一致。"
                            f"这张截图属于本地账号 {feature_code}，请先切换到该账号后再补充。"
                        ),
                        "feature_code_mismatch",
                        f"截图特征码：{feature_code}；当前账号 UID：{uid}",
                    )
                target_uid = feature_code
                new_account = feature_code not in by_uid
                unresolved = parsed.get("unresolved") or []
                if unresolved:
                    review_pools = [
                        {
                            "pool_id": pool.get("pool_id"),
                            "name": pool.get("name"),
                            "title": pool.get("title"),
                            "total": pool.get("total"),
                            "total_pulls": pool.get("total_pulls"),
                            "current_pity": pool.get("current_pity"),
                            "compact": bool(pool.get("compact")),
                        }
                        for pool in parsed.get("pools") or []
                    ]
                    review = {
                        "feature_code": feature_code,
                        "feature_raw": parsed.get("feature_raw") or "",
                        "target_uid": target_uid,
                        "new_account": bool(new_account),
                        "source_name": filename,
                        "total_cards": parsed.get("total_cards"),
                        "unresolved": unresolved,
                        "pools": review_pools,
                        "warnings": parsed.get("warnings") or [],
                        "manual_cards": manual_cards,
                    }
                    log.info(
                        "screenshot review uid=%s feature=%s new_account=%s unresolved=%s elapsed=%.1fs",
                        target_uid,
                        feature_code,
                        new_account,
                        len(unresolved),
                        time.time() - started,
                    )
                    self._send_json(200, {"ok": True, "needs_review": True, "review": review})
                    return
                try:
                    preview = ctx.store.screenshot_preview(
                        target_uid,
                        parsed,
                        filename,
                        allow_missing=new_account,
                    )
                except StoreError as exc:
                    raise ApiError(400, exc.message, exc.code)
                token = ctx.put_screenshot_preview(target_uid, parsed, filename)
                preview["preview_id"] = token
                preview["feature_code_matches"] = True
                preview["target_uid"] = target_uid
                preview["new_account"] = bool(new_account)
                log.info(
                    "screenshot preview uid=%s feature=%s new_account=%s cards=%s new=%s duplicates=%s elapsed=%.1fs",
                    target_uid,
                    feature_code,
                    new_account,
                    preview.get("total_cards"),
                    preview.get("new_count"),
                    preview.get("duplicate_count"),
                    time.time() - started,
                )
                self._send_json(200, {"ok": True, "preview_id": token, "preview": preview})
                return

            if path == "/api/import/screenshot/commit":
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ApiError(400, "请求内容格式不正确。", "bad_request")
                token = str(body.get("preview_id") or body.get("previewId") or "").strip()
                item = ctx.get_screenshot_preview(token)
                if item is None:
                    raise ApiError(410, "截图识别结果已过期，请重新选择截图上传。", "preview_expired")
                uid = str(item.get("uid") or "")
                parsed = item.get("parsed") or {}
                try:
                    result = ctx.store.screenshot_commit(
                        uid,
                        parsed,
                        str(item.get("source_name") or ""),
                    )
                except StoreError as exc:
                    status = 409 if exc.code in {"feature_code_mismatch"} else 400
                    raise ApiError(status, exc.message, exc.code)
                ctx.drop_screenshot_preview(token)
                state = ctx.build_state(uid)
                log.info(
                    "screenshot commit uid=%s added=%s duplicates=%s total_supplements=%s",
                    uid,
                    result.get("added"),
                    result.get("duplicates"),
                    result.get("total_screenshot_records"),
                )
                self._send_json(200, {"ok": True, "result": result, "state": state})
                return

            if path == "/api/import/backup":
                body = self._read_json()
                if isinstance(body, dict) and "payload_text" in body:
                    payload = body["payload_text"]
                elif isinstance(body, dict) and "payload" in body:
                    payload = body["payload"]
                else:
                    payload = body
                try:
                    result = ctx.store.merge_backup(payload)
                except StoreError as exc:
                    raise ApiError(400, exc.message, exc.code)
                state = ctx.build_state()
                log.info(
                    "backup import accounts=%s added=%s duplicates=%s",
                    len(result["accounts"]), result["added"], result["duplicates"],
                )
                self._send_json(200, {"ok": True, "result": result, "state": state})
                return

            if path == "/api/wipe":
                body = self._read_json()
                if not isinstance(body, dict):
                    raise ApiError(400, "请求内容格式不正确。", "bad_request")
                try:
                    result = ctx.store.wipe_account(str(body.get("uid") or ""), str(body.get("confirmation") or ""))
                except StoreError as exc:
                    raise ApiError(400, exc.message, exc.code)
                state = ctx.build_state()
                self._send_json(200, {"ok": True, "result": result, "state": state})
                return

            if path == "/api/open-data-dir":
                if not ctx.data_dir.exists():
                    ctx.data_dir.mkdir(parents=True, exist_ok=True)
                try:
                    if os.name == "nt":
                        os.startfile(str(ctx.data_dir))  # type: ignore[attr-defined]
                    elif os.name == "posix":
                        subprocess.Popen(["xdg-open", str(ctx.data_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        raise OSError("不支持的系统")
                except Exception as exc:  # noqa: BLE001
                    raise ApiError(500, "无法打开数据目录，请手动打开：" + str(ctx.data_dir), "open_failed", str(exc)[:160])
                self._send_json(200, {"ok": True, "data_dir": str(ctx.data_dir)})
                return

            if path == "/api/shutdown":
                # 供普通浏览器回退模式使用：关闭本地服务
                self._send_json(200, {"ok": True})
                ctx.shutdown_event.set()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return

            raise ApiError(404, "接口不存在。", "not_found")

        # ------------------------------------------------------------ static
        def _resolve_static(self, raw_path: str) -> tuple[Path, str] | None:
            decoded = urllib.parse.unquote(raw_path)
            if decoded in ("", "/"):
                file_path = web_root / "index.html"
                return (file_path, ".html") if file_path.is_file() else None
            if decoded == "/favicon.ico":
                file_path = assets_root / "logo.ico"
                return (file_path, ".ico") if file_path.is_file() else None
            if decoded.startswith("/assets/"):
                rel = decoded[len("/assets/"):]
                base = assets_root
            elif decoded.startswith("/static/"):
                rel = decoded[len("/static/"):]
                base = web_root / "static"
            else:
                # 允许 /app.js /style.css 这类根路径静态文件（仅 web 目录内）
                rel = decoded.lstrip("/")
                base = web_root
            if not rel or rel.endswith("/"):
                return None
            try:
                target = (base / rel).resolve()
            except OSError:
                return None
            if not target.is_relative_to(base.resolve()) or not target.is_file():
                return None
            return target, target.suffix.lower()

        def _serve_static(self, path: str, params: dict, head_only: bool = False) -> None:
            resolved = self._resolve_static(path)
            if resolved is None:
                # SPA 回退：未知的非资源路径都返回 index.html
                if "." not in Path(path).name and not path.startswith("/api/"):
                    resolved = (web_root / "index.html", ".html")
                else:
                    self._send(404, b"Not Found", "text/plain; charset=utf-8", head_only=head_only)
                    return
            target, suffix = resolved
            try:
                body = target.read_bytes()
            except OSError:
                self._send(404, b"Not Found", "text/plain; charset=utf-8", head_only=head_only)
                return
            content_type = STATIC_TYPES.get(suffix) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if suffix in (".webp", ".png", ".jpg", ".jpeg", ".svg", ".ico", ".woff2", ".woff"):
                cache = "public, max-age=604800"
            else:
                cache = "no-cache"
            self._send(200, body, content_type, cache=cache, head_only=head_only)

    return Handler


def create_server(ctx: AppContext, port: int = 0) -> ThreadingHTTPServer:
    handler = make_handler(ctx)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    return server
