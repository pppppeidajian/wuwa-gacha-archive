"""鸣潮抽卡记录器入口：启动本机服务，并用 Edge/Chrome 应用窗口打开界面。

用法：
    python main.py                正常启动（独立应用窗口）
    python main.py --no-window    只启动本机服务并打印地址（开发/测试）
    python main.py --allow-multiple  忽略单实例限制
"""
from __future__ import annotations

import argparse
import ctypes
import json
import logging
import logging.handlers
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path

from app import APP_NAME, APP_VERSION
from app.server import AppContext, create_server
from app.store import Store

log = logging.getLogger("wuwa_archive")
_MUTEX_HANDLE = None
# Edge/Chrome 的启动进程可能在把启动参数交接给已有浏览器进程后立即退出；
# 因此启动成功与否要看应用页面是否真的连接到了本机服务，而不是只看进程是否存活。
APP_WINDOW_CONNECT_TIMEOUT = 15.0
APP_WINDOW_CONNECT_POLL = 0.1


def base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def setup_logging(data_dir: Path, console: bool = True) -> None:
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if os.environ.get("WUWA_DEBUG") == "1" else logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)
    if console and sys.stdout is not None:
        try:
            stream_handler = logging.StreamHandler(sys.stdout)
            stream_handler.setFormatter(fmt)
            root.addHandler(stream_handler)
        except Exception:  # noqa: BLE001
            pass


def show_error_box(message: str, title: str = APP_NAME) -> None:
    if os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
            return
        except Exception:  # noqa: BLE001
            pass
    print(message, file=sys.stderr)


def acquire_single_instance() -> bool:
    """同一用户会话内只允许一个带窗口的实例。返回 True 表示可继续。"""
    global _MUTEX_HANDLE
    if os.name != "nt":
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, "Local\\WuwaGachaArchive_SingleInstance_v1")
        if not handle:
            return True
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        _MUTEX_HANDLE = handle
        return True
    except Exception:  # noqa: BLE001
        return True


def find_browsers() -> list[str]:
    """按优先级返回可用于独立应用窗口的浏览器路径（Edge → Chrome）。"""
    override = os.environ.get("WUWA_BROWSER_PATH", "").strip()
    if override and Path(override).is_file():
        return [override]
    candidates: list[str] = []
    if os.name == "nt":
        env = os.environ
        roots = [
            env.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            env.get("ProgramFiles", r"C:\Program Files"),
            env.get("LOCALAPPDATA", ""),
        ]
        rels = [
            r"Microsoft\Edge\Application\msedge.exe",
            r"Google\Chrome\Application\chrome.exe",
        ]
        for rel in rels:
            for root in roots:
                if root:
                    candidates.append(str(Path(root) / rel))
        candidates.append(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
    else:
        for name in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
            found = shutil.which(name)
            if found:
                candidates.append(found)
    seen: set[str] = set()
    result: list[str] = []
    for cand in candidates:
        key = os.path.normcase(os.path.abspath(cand))
        if key not in seen and Path(cand).is_file():
            seen.add(key)
            result.append(cand)
    return result


def window_geometry() -> tuple[int, int, int, int]:
    sw, sh = 1920, 1080
    if os.name == "nt":
        try:
            sw = ctypes.windll.user32.GetSystemMetrics(0)
            sh = ctypes.windll.user32.GetSystemMetrics(1)
        except Exception:  # noqa: BLE001
            pass
    # 常见 1920 屏约为 1380×990；带鱼屏 / 4K 屏最大 1900×1040；小屏自动收缩。
    width = max(900, min(sw - 80, 1900, max(1280, int(sw * 0.72))))
    height = max(640, min(sh - 90, 1040))
    x = max(0, (sw - width) // 2)
    y = max(0, (sh - height) // 2 - 10)
    return width, height, x, y


def write_runtime(ctx: AppContext, runtime_path: Path, port: int) -> None:
    try:
        runtime_path.write_text(
            json.dumps(
                {
                    "pid": os.getpid(),
                    "port": port,
                    "url": f"http://127.0.0.1:{port}/",
                    "mode": ctx.desktop_mode,
                    "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "data_dir": str(ctx.data_dir),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except OSError:
        log.debug("无法写入 runtime.json", exc_info=True)


def remove_tree_retry(path: Path, attempts: int = 6) -> bool:
    """删除临时浏览器配置目录；Edge 退出时可能短暂占用文件，失败时重试几次。"""
    for attempt in range(attempts):
        try:
            if not path.exists():
                return True
            shutil.rmtree(path, ignore_errors=False)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            if attempt == attempts - 1:
                return False
            time.sleep(0.35 + attempt * 0.25)
    return False


def launch_app_window(ctx: AppContext, url: str) -> tuple[str, subprocess.Popen | None]:
    """优先用 Edge/Chrome 的 --app 模式打开独立窗口。返回 (mode, process)。"""
    width, height, x, y = window_geometry()
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    # 页面会在启动时立刻读取 /api/state，因此在打开浏览器前就应设置正确的模式，
    # 避免页面短暂拿到浏览器回退模式的退出按钮。
    ctx.desktop_mode = "app-window"
    ctx.can_shutdown = False
    for browser in find_browsers():
        # 把独立窗口的临时浏览器配置放在 data/.browser_profile 内：
        # 不污染系统 Temp（受限环境下可能无法创建），退出时清理；若上次异常退出残留，
        # 下次启动会先清掉，不会累计占用空间。
        profile_dir = ctx.data_dir / ".browser_profile"
        remove_tree_retry(profile_dir)
        try:
            profile_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            profile_dir = Path(tempfile.mkdtemp(prefix="wuwa_gacha_ui_"))
        args = [
            browser,
            f"--app={url}",
            f"--user-data-dir={profile_dir}",
            f"--window-size={width},{height}",
            f"--window-position={x},{y}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-mode",
            "--disable-extensions",
            "--disable-sync",
            "--disable-features=Translate,msEdgeSidebarV2,msEdgeStartupBoost",
            "--disable-component-update",
            "--disable-default-apps",
            # 应用窗口使用独立临时配置，并且只加载本机 127.0.0.1 提供的页面；
            # 禁用浏览器沙箱可避免某些系统/受限环境下从打包程序启动 Chromium 时
            # 渲染进程无法创建的问题。若需要强制启用沙箱，可设置环境变量
            # WUWA_BROWSER_SANDBOX=1。
            "--no-sandbox",
        ]
        if os.environ.get("WUWA_BROWSER_SANDBOX") == "1":
            args.remove("--no-sandbox")
        client_baseline = ctx.client_registration_count()
        try:
            proc = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=creationflags,
            )
        except OSError as exc:
            log.warning("启动应用窗口失败（%s）：%s", browser, exc)
            remove_tree_retry(Path(profile_dir))
            continue
        # Chromium 可能把窗口交给已有浏览器进程后让本次启动进程提前退出。
        # 以应用页面真正登记到本地服务作为成功标准，确认后再停止尝试其他浏览器，
        # 避免同一次启动打开多个应用窗口或额外打开默认浏览器页面。
        started = time.time()
        deadline = started + APP_WINDOW_CONNECT_TIMEOUT
        while time.time() < deadline:
            if ctx.client_registration_count() > client_baseline:
                break
            time.sleep(APP_WINDOW_CONNECT_POLL)
        if ctx.client_registration_count() > client_baseline:
            log.info(
                "应用窗口已启动并连接界面：browser=%s profile=%s，用时 %.1fs",
                browser,
                profile_dir,
                time.time() - started,
            )
            ctx.desktop_mode = "app-window"
            ctx.can_shutdown = False
            ctx.browser_profile_dir = str(profile_dir)  # type: ignore[attr-defined]
            return "app-window", proc
        log.warning(
            "应用窗口未在 %.1f 秒内连接界面（%s，进程退出码=%s），尝试下一个方式",
            APP_WINDOW_CONNECT_TIMEOUT,
            browser,
            proc.poll(),
        )
        remove_tree_retry(Path(profile_dir))
    # 先切回浏览器模式，再打开页面，避免页面首次读取状态时拿到应用窗口模式的设置。
    ctx.desktop_mode = "browser"
    ctx.can_shutdown = True
    webbrowser.open(url)
    return "browser", None


def close_update_browser(ctx: AppContext, proc: subprocess.Popen | None) -> None:
    """更新安装前关闭应用窗口，避免旧页面与重启后的新窗口同时存在。

    正常关闭时页面由用户/浏览器自行退出；只有程序主动触发更新时才需要这里兜底。
    """
    if proc is not None and proc.poll() is None:
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    timeout=8,
                    check=False,
                )
            else:
                proc.terminate()
            proc.wait(timeout=2)
        except Exception:  # noqa: BLE001
            log.debug("关闭应用窗口启动进程失败", exc_info=True)
    profile_dir = getattr(ctx, "browser_profile_dir", None)
    if os.name == "nt" and profile_dir:
        # 浏览器可能把 --app 窗口交给已有进程后让启动进程提前退出，仅靠 proc 无法关闭窗口。
        # 使用本次运行专用的临时配置目录匹配，只结束使用该目录的 Edge / Chrome 进程。
        env = os.environ.copy()
        env["WUWA_CLOSE_PROFILE"] = str(profile_dir)
        script = (
            "$profile = $env:WUWA_CLOSE_PROFILE; "
            "if ($profile) { "
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -match '^(msedge|chrome|chromium)\\.exe$' -and $_.CommandLine -and "
            "$_.CommandLine.IndexOf($profile, [System.StringComparison]::OrdinalIgnoreCase) -ge 0 } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } }"
        )
        powershell = shutil.which("powershell.exe")
        if not powershell:
            system_root = os.environ.get("SystemRoot", r"C:\Windows")
            candidate = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
            powershell = str(candidate) if candidate.is_file() else ""
        if powershell:
            try:
                subprocess.run(
                    [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    timeout=15,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except Exception:  # noqa: BLE001
                log.debug("按临时浏览器配置关闭窗口失败", exc_info=True)
    try:
        log.info("更新安装前已请求关闭应用窗口")
    except Exception:  # noqa: BLE001
        pass


def wait_for_ui_exit(ctx: AppContext, proc: subprocess.Popen | None) -> None:
    """等待界面页面关闭。启动进程可能在页面连接前已交接退出，不能据此结束程序。"""
    while not ctx.shutdown_event.is_set():
        time.sleep(0.25)
    if getattr(ctx, "shutdown_reason", "") == "update":
        close_update_browser(ctx, proc)
    elif proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass
        try:
            proc.wait(timeout=4)
        except Exception:  # noqa: BLE001
            pass
    log.info("界面页面已关闭，程序退出")


def parse_args(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--no-window", action="store_true", help="只启动本地服务，不打开窗口")
    parser.add_argument("--allow-multiple", action="store_true", help="允许运行多个实例")
    parser.add_argument("--port", type=int, default=0, help="本机服务端口，0 为自动选择")
    parser.add_argument("--data-dir", default="", help="自定义数据目录（默认：程序目录/data）")
    return parser.parse_args(argv)


def run(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    base = base_dir()
    web_dir = base / "web"
    assets_dir = base / "assets"
    data_dir = Path(args.data_dir).expanduser().resolve() if args.data_dir else (base / "data").resolve()
    if os.environ.get("WUWA_DATA_DIR"):
        data_dir = Path(os.environ["WUWA_DATA_DIR"]).expanduser().resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(data_dir, console=(args.no_window or sys.stdout is not None))

    if not (web_dir / "index.html").is_file():
        raise RuntimeError(f"缺少界面文件：{web_dir / 'index.html'}")
    if not (assets_dir / "data" / "catalog.json").is_file():
        raise RuntimeError(f"缺少角色资料：{assets_dir / 'data' / 'catalog.json'}")

    if not args.no_window and not args.allow_multiple:
        if not acquire_single_instance():
            show_error_box("鸣潮抽卡记录器已经在运行。\n\n请切换到已打开的窗口；如果找不到窗口，请在任务管理器中结束旧的「鸣潮抽卡记录器」进程后重试。")
            return 0

    store = Store(data_dir)
    ctx = AppContext(
        store=store,
        web_dir=web_dir,
        assets_dir=assets_dir,
        data_dir=data_dir,
        desktop_mode="browser",
        can_shutdown=True,
    )
    server = create_server(ctx, port=args.port)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    runtime_path = data_dir / "runtime.json"
    write_runtime(ctx, runtime_path, port)
    log.info("%s v%s 启动，数据目录：%s", APP_NAME, APP_VERSION, data_dir)
    log.info("本机服务：%s", url)

    server_thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    server_thread.start()
    ctx.start_background_tasks()

    profile_dir_holder: dict[str, str] = {}
    try:
        if args.no_window:
            # 打包后的 windowed 程序没有控制台，stdout 可能为空或不可写。
            try:
                if sys.stdout is not None:
                    print(url, flush=True)
            except OSError:
                pass
            while not ctx.shutdown_event.is_set():
                time.sleep(0.2)
            return 0

        mode, proc = launch_app_window(ctx, url)
        write_runtime(ctx, runtime_path, port)
        if mode == "browser":
            log.info("已使用默认浏览器打开；关闭页面或点击页面中的「退出程序」可结束服务")
        wait_for_ui_exit(ctx, proc)
        return 0
    finally:
        try:
            server.shutdown()
            server.server_close()
        except Exception:  # noqa: BLE001
            pass
        try:
            runtime_path.unlink(missing_ok=True)
        except OSError:
            pass
        profile_dir = getattr(ctx, "browser_profile_dir", None)
        if profile_dir:
            remove_tree_retry(Path(profile_dir))
        log.info("程序已退出")


def _fatal(message: str) -> None:
    base = base_dir()
    data_dir = Path(os.environ.get("WUWA_DATA_DIR") or (base / "data"))
    try:
        log_dir = data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "startup_error.log").open("a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.now().isoformat(timespec='seconds')}]\n{traceback.format_exc()}\n")
    except Exception:  # noqa: BLE001
        pass
    try:
        setup_logging(data_dir, console=False)
        log.exception("启动失败")
    except Exception:  # noqa: BLE001
        pass
    show_error_box(f"启动失败：{message}\n\n详细信息已写入 data\\logs\\startup_error.log")


def main() -> int:
    try:
        return run()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        _fatal(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
