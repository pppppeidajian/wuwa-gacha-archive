"""应用内手动更新：优先检查 Gitee 发布页，也可手动切换到 GitHub。

更新检查只会在用户点击「检查更新」时发生，不会在启动或运行过程中自动联网检查。
下载前会校验 SHA-256，随后交由本机安装脚本替换程序文件。
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import APP_NAME, APP_VERSION

log = logging.getLogger("wuwa_archive")

GITHUB_OWNER = "pppppeidajian"
GITHUB_REPO = "wuwa-gacha-archive"
GITEE_OWNER = "pppppeidajian"
GITEE_REPO = "wuwa-gacha-archive"
DEFAULT_API_BASE = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}"
DEFAULT_WEB_BASE = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
DEFAULT_GITEE_API_BASE = f"https://gitee.com/api/v5/repos/{GITEE_OWNER}/{GITEE_REPO}"
DEFAULT_GITEE_WEB_BASE = f"https://gitee.com/{GITEE_OWNER}/{GITEE_REPO}"
UPDATE_SOURCES = ("gitee", "github")
DEFAULT_UPDATE_SOURCE = "gitee"
UPDATE_SOURCE_LABELS = {"gitee": "Gitee", "github": "GitHub"}
# 当两个更新源都无法检查和下载时，引导用户到 B 站视频获取蓝奏云下载链接。
BILIBILI_FALLBACK_URL = "https://www.bilibili.com/video/BV1UsS8z3ELr"
UPDATE_USER_AGENT = f"WuwaGachaArchive-Updater/{APP_VERSION}"
CHECK_TIMEOUT = 15
DOWNLOAD_TIMEOUT = 60
MAX_UPDATE_ZIP_BYTES = 512 * 1024 * 1024
MAX_EXTRACTED_BYTES = 1536 * 1024 * 1024
MAX_ZIP_ENTRIES = 6000
CHECKSUM_MAX_BYTES = 128 * 1024
RELEASE_NOTES_LIMIT = 6000
ACTIVE_PHASES = {"checking", "downloading", "verifying", "extracting", "applying"}


class UpdateError(Exception):
    """更新流程中可以直接展示给用户的错误。"""

    def __init__(self, message: str, code: str = "update_error", status_code: int = 502, detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.detail = detail


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


_VERSION_RE = re.compile(r"(\d+(?:\.\d+){0,3})")


def version_key(raw: object) -> tuple[int, int, int, int] | None:
    """把 v2.1.0 / 2.1 / 鸣潮抽卡记录器 v2.1.0 这样的文本转成可比较的版本元组。"""
    match = _VERSION_RE.search(str(raw or ""))
    if not match:
        return None
    parts = [int(part) for part in match.group(1).split(".")]
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts[:4])  # type: ignore[return-value]


def normalize_version(raw: object) -> str | None:
    match = _VERSION_RE.search(str(raw or ""))
    if not match:
        return None
    parts = [int(part) for part in match.group(1).split(".")]
    while len(parts) < 3:
        parts.append(0)
    return ".".join(str(part) for part in parts[:4])


def is_newer_version(candidate: object, current: object) -> bool:
    candidate_key = version_key(candidate)
    current_key = version_key(current)
    return bool(candidate_key and current_key and candidate_key > current_key)


def normalize_update_source(raw: object, *, default: str | None = None) -> str | None:
    """把界面或环境变量中的更新源名称规范为 gitee / github。"""
    value = str(raw or "").strip().lower()
    if not value:
        return default
    if value in UPDATE_SOURCES:
        return value
    if "gitee" in value or "码云" in value:
        return "gitee"
    if "github" in value:
        return "github"
    return None


def _truncate(text: object, limit: int) -> str:
    value = str(text or "").strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def _sha256_from_digest(asset: dict) -> str | None:
    digest = str(asset.get("digest") or "").strip().lower()
    if digest.startswith("sha256:"):
        digest = digest.split(":", 1)[1].strip()
    if re.fullmatch(r"[0-9a-f]{64}", digest):
        return digest
    return None


def _pick_zip_asset(assets: list[dict], version: str) -> dict | None:
    candidates: list[tuple[dict, str]] = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        if not name.lower().endswith(".zip"):
            continue
        if not str(asset.get("browser_download_url") or "").strip():
            continue
        candidates.append((asset, name))
    if not candidates:
        return None
    expected = f"wuwa-gacha-recorder-v{version}-win64.zip".lower()
    for asset, name in candidates:
        if name.lower() == expected:
            return asset
    for asset, name in candidates:
        if "win64" in name.lower():
            return asset
    if len(candidates) == 1:
        asset, name = candidates[0]
        lowered = name.lower()
        is_source_archive = (
            lowered in {f"v{version}.zip", f"{version}.zip", "source.zip", "source-code.zip"}
            or lowered.startswith(("source-", "source_"))
        )
        if not is_source_archive:
            return asset
    return None


def _find_checksum_asset(assets: list[dict]) -> dict | None:
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").lower()
        if name in {"sha256sums.txt", "sha256sums", "checksums.txt"}:
            if str(asset.get("browser_download_url") or "").strip():
                return asset
    return None


def parse_checksum_text(text: str, zip_name: str) -> str | None:
    """从 SHA256SUMS.txt 中读取指定 zip 的 SHA-256，兼容 hash 在前或在后两种写法。"""
    wanted = Path(zip_name).name.lower()
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip().lstrip("\ufeff")
        if not line or line.startswith("#"):
            continue
        hash_match = re.search(r"(?<![0-9a-fA-F])([0-9a-fA-F]{64})(?![0-9a-fA-F])", line)
        if not hash_match:
            continue
        remainder = (line[: hash_match.start()] + " " + line[hash_match.end():]).strip()
        files = [part.strip().lstrip("*").lower() for part in remainder.replace("\t", " ").split(" ") if part.strip()]
        names = {Path(part.replace("\\", "/")).name for part in files}
        if wanted in names or not files:
            return hash_match.group(1).lower()
    return None


_PS_HELPER = r"""param(
    [Parameter(Mandatory = $true)][int]$ParentPid,
    [Parameter(Mandatory = $true)][string]$AppDir,
    [Parameter(Mandatory = $true)][string]$PayloadDir,
    [Parameter(Mandatory = $true)][string]$UpdateRoot,
    [Parameter(Mandatory = $true)][string]$ExeName,
    [Parameter(Mandatory = $true)][string]$LogPath,
    [Parameter(Mandatory = $true)][string]$Version
)

$ErrorActionPreference = 'Stop'

function Write-UpdateLog {
    param([string]$Text)
    try {
        $line = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + ' ' + $Text
        Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
    } catch { }
}

function Show-UpdateError {
    param([string]$Text)
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show(
            $Text,
            '鸣潮抽卡记录器更新',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning
        ) | Out-Null
    } catch { }
}

$BackupDir = Join-Path $UpdateRoot 'backup'
$touched = New-Object 'System.Collections.Generic.List[string]'
$moved = New-Object 'System.Collections.Generic.List[string]'
$failureMessage = ''

try {
    Write-UpdateLog ("开始安装 v" + $Version + "；等待主程序退出（PID " + $ParentPid + "）。")
    $deadline = (Get-Date).AddSeconds(120)
    while (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) {
        if ((Get-Date) -gt $deadline) {
            throw '等待旧版本退出超时，已取消更新。'
        }
        Start-Sleep -Milliseconds 400
    }
    Start-Sleep -Milliseconds 700

    $appRoot = [System.IO.Path]::GetFullPath($AppDir).TrimEnd('\')
    $payloadRoot = [System.IO.Path]::GetFullPath($PayloadDir).TrimEnd('\')
    if ($appRoot -ieq $payloadRoot) {
        throw '更新包目录与程序目录相同，已取消更新。'
    }
    if (-not (Test-Path -LiteralPath $PayloadDir -PathType Container)) {
        throw '找不到已解压的更新包目录。'
    }

    if (Test-Path -LiteralPath $BackupDir) {
        Remove-Item -LiteralPath $BackupDir -Recurse -Force
    }
    New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null

    $payloadItems = @(Get-ChildItem -LiteralPath $PayloadDir -Force)
    if ($payloadItems.Count -eq 0) {
        throw '更新包内容为空。'
    }
    foreach ($item in $payloadItems) {
        if ($item.Name -ieq 'data') {
            Write-UpdateLog '跳过更新包中的 data 目录（保留本地数据）。'
            continue
        }
        $target = Join-Path $AppDir $item.Name
        $touched.Add($item.Name)
        if (Test-Path -LiteralPath $target) {
            Move-Item -LiteralPath $target -Destination (Join-Path $BackupDir $item.Name) -Force
            $moved.Add($item.Name)
        }
        Copy-Item -LiteralPath $item.FullName -Destination $target -Recurse -Force
    }

    $newExe = Join-Path $AppDir $ExeName
    if (-not (Test-Path -LiteralPath $newExe -PathType Leaf)) {
        throw ("更新包中没有找到 " + $ExeName + "。")
    }
    if (-not (Test-Path -LiteralPath (Join-Path $AppDir 'web\index.html') -PathType Leaf)) {
        throw '更新包结构不正确：缺少 web\index.html。'
    }

    Write-UpdateLog '文件替换完成，正在启动新版本。'
    $newProc = Start-Process -FilePath $newExe -WorkingDirectory $AppDir -PassThru
    Start-Sleep -Seconds 2
    if ($newProc.HasExited) {
        throw ("新版本启动后立即退出（退出码 " + $newProc.ExitCode + "）。")
    }

    Write-UpdateLog ("更新完成，新版本已启动（PID " + $newProc.Id + "）。")
    Remove-Item -LiteralPath $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $UpdateRoot 'stage') -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $UpdateRoot 'package.zip') -Force -ErrorAction SilentlyContinue
    exit 0
}
catch {
    $failureMessage = $_.Exception.Message
    Write-UpdateLog ("更新失败：" + $failureMessage)
    foreach ($name in $touched) {
        try {
            $target = Join-Path $AppDir $name
            if (Test-Path -LiteralPath $target) {
                Remove-Item -LiteralPath $target -Recurse -Force
            }
        } catch {
            Write-UpdateLog ("回滚时无法清理 " + $name + "：" + $_.Exception.Message)
        }
    }
    foreach ($name in $moved) {
        try {
            $source = Join-Path $BackupDir $name
            $target = Join-Path $AppDir $name
            if (Test-Path -LiteralPath $source) {
                Move-Item -LiteralPath $source -Destination $target -Force
            }
        } catch {
            Write-UpdateLog ("回滚时无法恢复 " + $name + "：" + $_.Exception.Message)
        }
    }
    Remove-Item -LiteralPath $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
    Show-UpdateError ("自动更新没有完成：" + $failureMessage + "`n`n程序已尽量保留原版本。更新日志位于：`n" + $LogPath)
    $oldAlive = [bool](Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)
    $oldExe = Join-Path $AppDir $ExeName
    if ((-not $oldAlive) -and (Test-Path -LiteralPath $oldExe -PathType Leaf)) {
        try {
            Start-Process -FilePath $oldExe -WorkingDirectory $AppDir | Out-Null
        } catch {
            Write-UpdateLog ("无法重新启动原版本：" + $_.Exception.Message)
        }
    }
    exit 1
}
"""


class UpdateManager:
    """一次只处理一个更新任务的轻量状态机。"""

    def __init__(
        self,
        base_dir: Path,
        data_dir: Path,
        *,
        current_version: str = APP_VERSION,
        can_install: bool | None = None,
        api_base: str | None = None,
        web_base: str | None = None,
        gitee_api_base: str | None = None,
        gitee_web_base: str | None = None,
        source: str | None = None,
        fallback_video_url: str | None = None,
        exe_name: str | None = None,
    ):
        self.base_dir = Path(base_dir).resolve()
        self.data_dir = Path(data_dir).resolve()
        self.current_version = str(current_version or APP_VERSION)
        self.api_base = (
            api_base
            or os.environ.get("WUWA_UPDATE_API_BASE", "").strip()
            or DEFAULT_API_BASE
        ).rstrip("/")
        self.web_base = (
            web_base
            or os.environ.get("WUWA_UPDATE_WEB_BASE", "").strip()
            or DEFAULT_WEB_BASE
        ).rstrip("/")
        self.github_api_base = self.api_base
        self.github_web_base = self.web_base
        self.gitee_api_base = (
            gitee_api_base
            or os.environ.get("WUWA_UPDATE_GITEE_API_BASE", "").strip()
            or DEFAULT_GITEE_API_BASE
        ).rstrip("/")
        self.gitee_web_base = (
            gitee_web_base
            or os.environ.get("WUWA_UPDATE_GITEE_WEB_BASE", "").strip()
            or DEFAULT_GITEE_WEB_BASE
        ).rstrip("/")
        self.default_source = DEFAULT_UPDATE_SOURCE
        configured_source = source if source is not None else os.environ.get("WUWA_UPDATE_SOURCE", "").strip()
        normalized_source = normalize_update_source(configured_source, default=self.default_source)
        if normalized_source is None:
            log.warning("invalid update source %r, using %s", configured_source, self.default_source)
            normalized_source = self.default_source
        self._preferred_source = normalized_source
        self.release_pages = {
            "gitee": f"{self.gitee_web_base}/releases",
            "github": f"{self.web_base}/releases",
        }
        self.fallback_video_url = (
            fallback_video_url
            or os.environ.get("WUWA_UPDATE_FALLBACK_VIDEO_URL", "").strip()
            or BILIBILI_FALLBACK_URL
        )
        self._can_install = can_install
        if exe_name:
            self.exe_name = exe_name
        elif getattr(sys, "frozen", False):
            self.exe_name = Path(sys.executable).name
        else:
            self.exe_name = f"{APP_NAME}.exe"
        self._lock = threading.RLock()
        self._phase = "idle"
        self._release: dict | None = None
        self._has_update = False
        self._checked_at: str | None = None
        self._error: dict | None = None
        self._progress = {"downloaded": 0, "total": 0, "percent": None}
        self._payload_dir: Path | None = None
        self._download_thread: threading.Thread | None = None
        self._last_message = ""
        self._updates_dir = self.data_dir / "updates"

    @property
    def preferred_source(self) -> str:
        return self._preferred_source

    @property
    def releases_url(self) -> str:
        return self.release_pages.get(self._preferred_source, self.release_pages[self.default_source])

    def sources(self) -> list[dict]:
        return [
            {
                "id": "gitee",
                "label": UPDATE_SOURCE_LABELS["gitee"],
                "recommended": True,
                "releases_url": self.release_pages["gitee"],
            },
            {
                "id": "github",
                "label": UPDATE_SOURCE_LABELS["github"],
                "recommended": False,
                "releases_url": self.release_pages["github"],
            },
        ]

    # ------------------------------------------------------------ public API
    def install_supported(self) -> bool:
        if self._can_install is not None:
            return bool(self._can_install)
        return bool(getattr(sys, "frozen", False) and os.name == "nt")

    def check(self, source: str | None = None) -> dict:
        """检查 Gitee 或 GitHub 的最新稳定版；默认优先检查 Gitee。"""
        requested_source = self._preferred_source
        if source not in (None, ""):
            normalized = normalize_update_source(source)
            if normalized is None:
                raise UpdateError("更新来源无效，仅支持 Gitee 或 GitHub。", "bad_source", 400)
            requested_source = normalized
        with self._lock:
            if self._phase in ACTIVE_PHASES:
                raise UpdateError("正在处理更新，请稍候完成后再检查。", "busy", 409)
            previous_phase = self._phase
        with self._lock:
            self._preferred_source = requested_source
            self._phase = "checking"
            self._error = None
            self._last_message = f"正在检查 {UPDATE_SOURCE_LABELS[requested_source]} 发布页…"
        try:
            release = self._fetch_latest_release(requested_source)
            has_update = is_newer_version(release["version"], self.current_version)
            checked_at = _now_iso()
            with self._lock:
                self._release = release
                self._has_update = has_update
                self._checked_at = checked_at
                self._phase = "available" if has_update else "idle"
                self._error = None
                self._progress = {"downloaded": 0, "total": 0, "percent": None}
                self._payload_dir = None
                self._last_message = (
                    f"发现新版本 v{release['version']}" if has_update else f"当前已是最新版本 v{self.current_version}"
                )
            log.info(
                "update check current=%s latest=%s has_update=%s provider=%s method=%s source_preference=%s",
                self.current_version,
                release["version"],
                has_update,
                release.get("provider"),
                release.get("source"),
                requested_source,
            )
            return self._check_result_locked()
        except UpdateError as exc:
            with self._lock:
                self._phase = previous_phase if previous_phase in ("idle", "available") else "idle"
                self._last_message = "检查更新失败"
            log.warning("update check failed: %s (%s)", exc.message, exc.detail or exc.code)
            raise
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                self._phase = previous_phase if previous_phase in ("idle", "available") else "idle"
                self._last_message = "检查更新失败"
            log.exception("update check crashed")
            raise UpdateError(
                "检查更新时出现内部错误，请稍后重试或打开发布页手动下载。",
                "check_internal",
                500,
                str(exc)[:240],
            ) from exc

    def start_download(self) -> dict:
        """开始后台下载、校验、解压。下载完成后会停在 ready，等待用户确认安装。"""
        with self._lock:
            if self._phase in ("downloading", "verifying", "extracting", "checking"):
                return self.status()
            if self._phase == "applying":
                raise UpdateError("正在安装更新，程序即将重启。", "busy", 409)
            if self._phase == "ready":
                return self.status()
            if not self._release or not self._has_update:
                raise UpdateError("请先检查更新源上是否有新版本。", "not_checked", 400)
            if not self.install_supported():
                raise UpdateError(
                    "当前运行方式不支持一键自动安装。请打开发布页下载 Windows 发布包，解压后手动替换程序文件（保留 data 文件夹）。",
                    "install_unsupported",
                    400,
                )
            if not self._release.get("downloadable"):
                raise UpdateError(
                    self._release.get("download_note") or "这个版本没有可自动安装的 Windows 更新包，请前往发布页手动下载。",
                    "not_downloadable",
                    400,
                )
            self._phase = "downloading"
            self._error = None
            self._progress = {"downloaded": 0, "total": 0, "percent": None}
            self._payload_dir = None
            self._last_message = "正在准备下载更新包…"
            release = dict(self._release)
            thread = threading.Thread(target=self._download_worker, args=(release,), daemon=True)
            self._download_thread = thread
        thread.start()
        return self.status()

    def status(self) -> dict:
        with self._lock:
            return self._status_locked()

    def apply(self) -> dict:
        """启动独立安装脚本；调用方随后应安排主程序退出。"""
        with self._lock:
            retry_ready = (
                self._phase == "error"
                and self._release is not None
                and self._has_update
                and self._payload_dir is not None
                and self._payload_dir.is_dir()
            )
            if self._phase != "ready" and not retry_ready:
                raise UpdateError("更新包还没有下载并校验完成。", "not_ready", 409)
            if not self.install_supported():
                raise UpdateError(
                    "当前运行方式不支持一键自动安装，请打开发布页手动下载。",
                    "install_unsupported",
                    400,
                )
            release = dict(self._release or {})
            payload_dir = self._payload_dir
            if not payload_dir or not payload_dir.is_dir():
                raise UpdateError("更新包目录已不存在，请重新下载。", "package_missing", 409)
            self._phase = "applying"
            self._error = None
            self._last_message = "正在退出并安装更新…"
            self._progress = {"downloaded": 0, "total": 0, "percent": 100}
        try:
            self._launch_helper(release, payload_dir)
        except Exception as exc:  # noqa: BLE001
            message = "无法启动自动安装程序。请关闭杀毒软件拦截后重试，或打开发布页手动下载。"
            with self._lock:
                self._phase = "error"
                self._error = {"code": "apply_failed", "message": message, "detail": str(exc)[:240]}
                self._last_message = message
            log.exception("update apply failed to start helper")
            raise UpdateError(message, "apply_failed", 500, str(exc)[:240]) from exc
        log.info("update apply helper started version=%s", release.get("version"))
        return {
            "ok": True,
            "version": release.get("version"),
            "message": "正在退出并安装更新，程序完成后会自动重新启动。",
        }

    # ------------------------------------------------------------ checking
    def _source_metadata_locked(self) -> dict:
        provider = str(self._release.get("provider") or "") if self._release else ""
        used = provider or None
        return {
            "source_preference": self._preferred_source,
            "source_used": used,
            "source_fallback": bool(used and used != self._preferred_source),
            "default_source": self.default_source,
            "release_pages": dict(self.release_pages),
            "sources": self.sources(),
        }

    def _effective_releases_url_locked(self) -> str:
        provider = self._release.get("provider") if self._release else None
        if provider in self.release_pages:
            return self.release_pages[provider]
        return self.releases_url

    def _check_result_locked(self) -> dict:
        return {
            "current_version": self.current_version,
            "latest_version": self._release["version"] if self._release else None,
            "has_update": bool(self._has_update),
            "install_supported": self.install_supported(),
            "release": dict(self._release) if self._release else None,
            "checked_at": self._checked_at,
            "releases_url": self._effective_releases_url_locked(),
            "fallback_video_url": self.fallback_video_url,
            "message": self._last_message,
            **self._source_metadata_locked(),
        }

    def _status_locked(self) -> dict:
        return {
            "phase": self._phase,
            "current_version": self.current_version,
            "target_version": self._release.get("version") if (self._release and self._has_update) else None,
            "has_update": bool(self._has_update),
            "install_supported": self.install_supported(),
            "release": dict(self._release) if self._release else None,
            "checked_at": self._checked_at,
            "progress": dict(self._progress),
            "error": dict(self._error) if self._error else None,
            "message": self._last_message,
            "releases_url": self._effective_releases_url_locked(),
            "fallback_video_url": self.fallback_video_url,
            **self._source_metadata_locked(),
        }

    def _fetch_latest_release(self, preferred_source: str) -> dict:
        failures: list[str] = []
        for provider in (preferred_source, *[s for s in UPDATE_SOURCES if s != preferred_source]):
            label = UPDATE_SOURCE_LABELS.get(provider, provider)
            try:
                release = self._fetch_provider_release(provider)
            except UpdateError as exc:
                failures.append(f"{label}: {exc.message}")
                log.warning("%s update check failed: %s", label, exc.message)
                continue
            if provider != preferred_source:
                log.info("update source fallback preferred=%s used=%s", preferred_source, provider)
            return release
        raise UpdateError(
            "无法检查更新：暂时连不上 Gitee 和 GitHub 发布页。请检查网络后重试，或点击「打开发布页」手动下载。",
            "check_failed",
            502,
            "; ".join(failures)[:500],
        )

    def _fetch_provider_release(self, provider: str) -> dict:
        if provider == "gitee":
            api_error: UpdateError | None = None
            try:
                payload = self._get_json(f"{self.gitee_api_base}/releases/latest", provider="gitee")
                return self._release_from_api(payload, provider="gitee")
            except UpdateError as exc:
                api_error = exc
                log.warning("Gitee API update check failed, trying release atom feed: %s", exc.message)
            try:
                return self._release_from_gitee_atom()
            except UpdateError as exc:
                detail = f"API: {api_error.message if api_error else 'unknown'}; 发布页: {exc.message}"
                raise UpdateError(
                    "无法检查更新：暂时连不上 Gitee 发布页。请检查网络后重试，或点击「打开发布页」手动下载。",
                    "gitee_check_failed",
                    502,
                    detail,
                ) from exc

        api_error = None
        try:
            payload = self._get_json(f"{self.api_base}/releases/latest", provider="github")
            return self._release_from_api(payload, provider="github")
        except UpdateError as exc:
            api_error = exc
            log.warning("GitHub API update check failed, trying release atom feed: %s", exc.message)
        try:
            return self._release_from_atom()
        except UpdateError as exc:
            detail = f"API: {api_error.message if api_error else 'unknown'}; 发布页: {exc.message}"
            raise UpdateError(
                "无法检查更新：暂时连不上 GitHub 发布页。请检查网络后重试，或点击「打开发布页」手动下载。",
                "github_check_failed",
                502,
                detail,
            ) from exc

    def _release_from_api(self, payload: object, provider: str = "github") -> dict:
        label = UPDATE_SOURCE_LABELS.get(provider, "更新源")
        web_base = self.gitee_web_base if provider == "gitee" else self.web_base
        if not isinstance(payload, dict):
            raise UpdateError(f"{label} 返回了无法识别的版本信息。", "bad_release", 502)
        if payload.get("draft") or payload.get("prerelease"):
            raise UpdateError(f"{label} 当前没有可用的稳定版本。", "not_stable", 502)
        tag = str(payload.get("tag_name") or "").strip()
        version = normalize_version(tag)
        if not version:
            raise UpdateError(f"{label} 返回的版本号格式无法识别。", "bad_version", 502)
        title = str(payload.get("name") or f"鸣潮抽卡记录器 v{version}").strip()
        assets = payload.get("assets")
        assets = assets if isinstance(assets, list) else []
        zip_asset = _pick_zip_asset(assets, version)
        checksum_asset = _find_checksum_asset(assets)
        zip_name = str(zip_asset.get("name") or "") if zip_asset else ""
        zip_url = str(zip_asset.get("browser_download_url") or "") if zip_asset else ""
        zip_size_raw = zip_asset.get("size") if zip_asset else None
        try:
            zip_size = int(zip_size_raw) if zip_size_raw is not None else None
        except (TypeError, ValueError):
            zip_size = None
        sha256 = _sha256_from_digest(zip_asset) if zip_asset else None
        checksum_url = (
            str(checksum_asset.get("browser_download_url") or "").strip()
            if checksum_asset
            else ""
        ) or None
        if zip_asset and sha256 and checksum_asset and checksum_asset.get("digest"):
            payload_checksum = _sha256_from_digest(checksum_asset)
            if payload_checksum:
                log.debug("release checksum file digest=%s", payload_checksum)
        if not zip_asset:
            download_note = "这个版本没有附带 Windows 更新包，请打开发布页手动下载。"
        elif not (sha256 or checksum_url):
            download_note = "这个版本缺少 SHA-256 校验文件，无法安全地自动更新，请打开发布页手动下载。"
        else:
            download_note = ""
        html_url = str(payload.get("html_url") or "").strip()
        if not html_url:
            html_url = f"{web_base}/releases/tag/{urllib.parse.quote(tag, safe='')}"
        return {
            "version": version,
            "tag": tag,
            "name": title,
            "notes": _truncate(payload.get("body") or "", RELEASE_NOTES_LIMIT),
            "published_at": str(payload.get("published_at") or payload.get("created_at") or ""),
            "html_url": html_url,
            "zip_name": zip_name,
            "zip_url": zip_url,
            "zip_size": zip_size,
            "sha256": sha256,
            "checksum_url": checksum_url,
            "downloadable": bool(zip_asset and (sha256 or checksum_url)),
            "download_note": download_note,
            "source": "api",
            "provider": provider,
        }

    def _release_from_atom(self) -> dict:
        """GitHub API 被限流或不可用时，退回到 releases.atom 发布页。"""
        url = f"{self.web_base}/releases.atom"
        text = self._get_text(
            url,
            timeout=CHECK_TIMEOUT,
            accept="application/atom+xml, application/xml;q=0.9, */*;q=0.5",
            provider="github",
        )
        try:
            root = ET.fromstring(text.encode("utf-8"))
        except ET.ParseError as exc:
            raise UpdateError("GitHub 发布页内容无法解析。", "bad_atom", 502, str(exc)[:200]) from exc
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns)
        if not entries:
            raise UpdateError("GitHub 发布页还没有发布版本。", "no_release", 502)
        for entry in entries:
            href = ""
            for link in entry.findall("atom:link", ns):
                candidate = str(link.get("href") or "")
                if "/releases/tag/" in candidate or link.get("rel") == "alternate":
                    href = candidate
                    break
            if "/releases/tag/" in href:
                tag = urllib.parse.unquote(href.rsplit("/releases/tag/", 1)[-1].strip("/"))
            else:
                entry_id = str(entry.findtext("atom:id", default="", namespaces=ns))
                tag = entry_id.rsplit("/", 1)[-1].strip()
            title = str(entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            version = normalize_version(tag) or normalize_version(title)
            if not version or re.search(r"(?:^|[-_.])(alpha|beta|rc|pre)(?:[-_.]|$)", tag, re.I):
                continue
            content_el = entry.find("atom:content", ns)
            content_raw = ""
            if content_el is not None:
                content_raw = "".join(content_el.itertext())
            notes = self._atom_html_to_text(content_raw)
            asset_name = f"wuwa-gacha-recorder-v{version}-win64.zip"
            encoded_tag = urllib.parse.quote(tag, safe="")
            zip_url = f"{self.web_base}/releases/download/{encoded_tag}/{urllib.parse.quote(asset_name)}"
            checksum_url = f"{self.web_base}/releases/download/{encoded_tag}/SHA256SUMS.txt"
            return {
                "version": version,
                "tag": tag,
                "name": title or f"鸣潮抽卡记录器 v{version}",
                "notes": _truncate(notes, RELEASE_NOTES_LIMIT),
                "published_at": str(
                    entry.findtext("atom:updated", default="", namespaces=ns)
                    or entry.findtext("atom:published", default="", namespaces=ns)
                    or ""
                ),
                "html_url": href or f"{self.web_base}/releases/tag/{encoded_tag}",
                "zip_name": asset_name,
                "zip_url": zip_url,
                "zip_size": None,
                "sha256": None,
                "checksum_url": checksum_url,
                "downloadable": True,
                "download_note": "",
                "source": "atom",
                "provider": "github",
            }
        raise UpdateError("发布页中没有找到带版本号的稳定版本。", "no_release", 502)

    def _release_from_gitee_atom(self) -> dict:
        """Gitee API 不可用时，退回到 releases?format=atom。"""
        url = f"{self.gitee_web_base}/releases?format=atom"
        text = self._get_text(
            url,
            timeout=CHECK_TIMEOUT,
            accept="application/atom+xml, application/xml;q=0.9, */*;q=0.5",
            provider="gitee",
        )
        try:
            root = ET.fromstring(text.encode("utf-8"))
        except ET.ParseError as exc:
            raise UpdateError("Gitee 发布页内容无法解析。", "bad_atom", 502, str(exc)[:200]) from exc
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns)
        if not entries:
            raise UpdateError("Gitee 发布页还没有发布版本。", "no_release", 502)
        for entry in entries:
            href = ""
            for link in entry.findall("atom:link", ns):
                candidate = str(link.get("href") or "")
                if "/releases/" in candidate and "/tree/" not in candidate:
                    href = candidate
                    break
            if not href:
                continue
            path = urllib.parse.urlsplit(href).path
            tail = path.split("/releases/", 1)[-1].strip("/")
            if tail.startswith("tag/"):
                tail = tail[4:]
            tag = urllib.parse.unquote(tail.rsplit("/", 1)[-1]) if tail else ""
            title = str(entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            version = normalize_version(tag) or normalize_version(title)
            if not tag or not version or re.search(r"(?:^|[-_.])(alpha|beta|rc|pre)(?:[-_.]|$)", tag, re.I):
                continue
            content_el = entry.find("atom:content", ns)
            content_raw = ""
            if content_el is not None:
                content_raw = "".join(content_el.itertext())
            notes = self._atom_html_to_text(content_raw)
            asset_name = f"wuwa-gacha-recorder-v{version}-win64.zip"
            encoded_tag = urllib.parse.quote(tag, safe="")
            zip_url = f"{self.gitee_web_base}/releases/download/{encoded_tag}/{urllib.parse.quote(asset_name)}"
            checksum_url = f"{self.gitee_web_base}/releases/download/{encoded_tag}/SHA256SUMS.txt"
            return {
                "version": version,
                "tag": tag,
                "name": f"鸣潮抽卡记录器 v{version}",
                "notes": _truncate(notes, RELEASE_NOTES_LIMIT),
                "published_at": str(
                    entry.findtext("atom:update", default="", namespaces=ns)
                    or entry.findtext("atom:updated", default="", namespaces=ns)
                    or entry.findtext("atom:published", default="", namespaces=ns)
                    or ""
                ),
                "html_url": f"{self.gitee_web_base}/releases/tag/{encoded_tag}",
                "zip_name": asset_name,
                "zip_url": zip_url,
                "zip_size": None,
                "sha256": None,
                "checksum_url": checksum_url,
                "downloadable": True,
                "download_note": "",
                "source": "atom",
                "provider": "gitee",
            }
        raise UpdateError("Gitee 发布页中没有找到带版本号的稳定版本。", "no_release", 502)

    @staticmethod
    def _atom_html_to_text(raw: str) -> str:
        text = str(raw or "")
        if not text:
            return ""
        text = re.sub(r"(?i)<br\s*/?>", "\n", text)
        text = re.sub(r"(?i)</(p|div|li|h[1-6])>", "\n", text)
        text = re.sub(r"(?i)<li[^>]*>", "• ", text)
        text = re.sub(r"<[^>]+>", "", text)
        text = html.unescape(text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    # ------------------------------------------------------------ downloading
    def _download_worker(self, release: dict) -> None:
        try:
            provider = str(release.get("provider") or self._preferred_source or "gitee")
            label = UPDATE_SOURCE_LABELS.get(provider, "更新源")
            expected_sha = str(release.get("sha256") or "").strip().lower()
            if not expected_sha:
                self._set_phase("downloading", "正在读取更新包校验信息…")
                expected_sha = self._fetch_checksum(release)
            if not expected_sha:
                raise UpdateError(
                    "这个版本缺少 SHA-256 校验信息，无法安全地自动更新。请打开发布页手动下载。",
                    "missing_checksum",
                    502,
                )
            self._updates_dir.mkdir(parents=True, exist_ok=True)
            self._clean_workdirs()
            zip_path = self._updates_dir / "package.zip"
            self._set_phase("downloading", f"正在从 {label} 下载更新包…")
            self._download_zip(release, zip_path, expected_sha)
            self._set_phase("verifying", "正在校验更新包…")
            verify_hash = self._sha256_file(zip_path)
            if verify_hash != expected_sha:
                raise UpdateError(
                    "更新包 SHA-256 校验失败，下载文件已丢弃。请重试或打开发布页手动下载。",
                    "checksum_mismatch",
                    502,
                )
            self._set_phase("extracting", "正在解压并检查更新包…")
            payload_dir = self._extract_payload(zip_path)
            with self._lock:
                self._payload_dir = payload_dir
                self._phase = "ready"
                self._error = None
                self._progress = {"downloaded": self._progress.get("downloaded") or 0, "total": self._progress.get("total") or 0, "percent": 100}
                self._last_message = "更新包已下载并通过校验，可以安装。"
            log.info(
                "update package ready version=%s bytes=%s payload=%s sha256=%s",
                release.get("version"),
                zip_path.stat().st_size if zip_path.exists() else 0,
                payload_dir,
                expected_sha,
            )
        except UpdateError as exc:
            with self._lock:
                self._phase = "error"
                self._error = {"code": exc.code, "message": exc.message, "detail": exc.detail}
                self._last_message = exc.message
            log.warning("update download failed: %s (%s)", exc.message, exc.detail or exc.code)
        except Exception as exc:  # noqa: BLE001
            message = "下载或解压更新包时出现未知错误，请重试或打开发布页手动下载。"
            with self._lock:
                self._phase = "error"
                self._error = {"code": "download_internal", "message": message, "detail": str(exc)[:240]}
                self._last_message = message
            log.exception("update download crashed")

    def _set_phase(self, phase: str, message: str) -> None:
        with self._lock:
            self._phase = phase
            self._last_message = message

    def _set_progress(self, downloaded: int, total: int) -> None:
        percent = None
        if total and total > 0:
            percent = round(min(100.0, downloaded * 100.0 / total), 1)
        with self._lock:
            self._progress = {"downloaded": int(downloaded), "total": int(total or 0), "percent": percent}

    def _clean_workdirs(self) -> None:
        for name in ("stage", "stage.tmp", "package.zip", "package.zip.part", "backup"):
            target = self._updates_dir / name
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            else:
                try:
                    target.unlink(missing_ok=True)
                except OSError:
                    log.debug("cannot remove old update artifact: %s", target, exc_info=True)

    def _fetch_checksum(self, release: dict) -> str:
        url = str(release.get("checksum_url") or "").strip()
        if not url:
            return ""
        try:
            text = self._get_text(
                url,
                timeout=CHECK_TIMEOUT,
                accept="text/plain, */*;q=0.5",
                provider=str(release.get("provider") or self._preferred_source or "gitee"),
            )
        except UpdateError as exc:
            raise UpdateError(
                "无法读取更新包的 SHA-256 校验文件，请稍后重试或打开发布页手动下载。",
                "checksum_fetch_failed",
                502,
                exc.detail or exc.message,
            ) from exc
        expected = parse_checksum_text(text, str(release.get("zip_name") or ""))
        if not expected:
            raise UpdateError(
                "校验文件中没有找到当前更新包，无法安全地自动更新。请打开发布页手动下载。",
                "checksum_missing",
                502,
            )
        return expected

    def _download_zip(self, release: dict, dest: Path, expected_sha: str) -> None:
        url = str(release.get("zip_url") or "").strip()
        if not url:
            raise UpdateError("这个版本没有可下载的更新包。", "missing_asset", 502)
        provider = str(release.get("provider") or self._preferred_source or "gitee")
        label = UPDATE_SOURCE_LABELS.get(provider, "更新源")
        part = dest.with_name(dest.name + ".part")
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": UPDATE_USER_AGENT,
                "Accept": "application/octet-stream, application/zip, */*;q=0.5",
                "Cache-Control": "no-cache",
            },
        )
        total = int(release.get("zip_size") or 0)
        if total > MAX_UPDATE_ZIP_BYTES:
            raise UpdateError("更新包体积超过安全上限，已取消下载。", "package_too_large", 502)
        try:
            with _open_url(req, timeout=DOWNLOAD_TIMEOUT) as response:
                status = getattr(response, "status", None) or response.getcode()
                if status and int(status) != 200:
                    raise UpdateError(f"下载更新包失败（HTTP {status}）。", "download_http", 502)
                header_size = response.headers.get("Content-Length") if getattr(response, "headers", None) else None
                if header_size:
                    try:
                        header_total = int(header_size)
                    except (TypeError, ValueError):
                        header_total = 0
                    if header_total > MAX_UPDATE_ZIP_BYTES:
                        raise UpdateError("更新包体积超过安全上限，已取消下载。", "package_too_large", 502)
                    total = total or header_total
                hasher = hashlib.sha256()
                downloaded = 0
                last_report = 0.0
                with part.open("wb") as fh:
                    while True:
                        chunk = response.read(256 * 1024)
                        if not chunk:
                            break
                        downloaded += len(chunk)
                        if downloaded > MAX_UPDATE_ZIP_BYTES:
                            raise UpdateError("更新包体积超过安全上限，已取消下载。", "package_too_large", 502)
                        fh.write(chunk)
                        hasher.update(chunk)
                        now = time.monotonic()
                        if now - last_report >= 0.25:
                            self._set_progress(downloaded, total)
                            last_report = now
                    fh.flush()
                    try:
                        os.fsync(fh.fileno())
                    except OSError:
                        pass
            self._set_progress(downloaded, total)
            if total and downloaded != total:
                raise UpdateError(
                    f"更新包下载不完整（{downloaded}/{total} 字节）。请重试。",
                    "download_incomplete",
                    502,
                )
            if hasher.hexdigest().lower() != expected_sha.lower():
                raise UpdateError(
                    "更新包 SHA-256 校验失败，下载文件已丢弃。请重试或打开发布页手动下载。",
                    "checksum_mismatch",
                    502,
                )
            part.replace(dest)
        except urllib.error.HTTPError as exc:
            self._unlink_quiet(part)
            if exc.code == 404:
                raise UpdateError(
                    f"{label} 上没有找到当前版本的 Windows 更新包，请打开发布页手动下载。",
                    "asset_not_found",
                    502,
                ) from exc
            raise UpdateError(f"下载更新包失败（HTTP {exc.code}）。", "download_http", 502) from exc
        except UpdateError:
            self._unlink_quiet(part)
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            self._unlink_quiet(part)
            raise UpdateError(
                f"下载更新包失败：网络连接中断或 {label} 无法访问。请检查网络后重试。",
                "download_failed",
                502,
                str(exc)[:240],
            ) from exc

    @staticmethod
    def _unlink_quiet(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    @staticmethod
    def _sha256_file(path: Path) -> str:
        hasher = hashlib.sha256()
        with path.open("rb") as fh:
            while True:
                chunk = fh.read(1024 * 1024)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()

    # ------------------------------------------------------------ extraction
    def _extract_payload(self, zip_path: Path) -> Path:
        stage_tmp = self._updates_dir / "stage.tmp"
        stage = self._updates_dir / "stage"
        with self._lock:
            self._payload_dir = None
        for target in (stage_tmp, stage):
            if target.exists():
                shutil.rmtree(target, ignore_errors=True)
        if not zipfile.is_zipfile(zip_path):
            raise UpdateError("下载的更新包不是有效的 ZIP 文件。请重试。", "bad_zip", 502)
        try:
            with zipfile.ZipFile(zip_path) as archive:
                infos = archive.infolist()
                if len(infos) > MAX_ZIP_ENTRIES:
                    raise UpdateError("更新包包含的文件数量异常，已取消解压。", "zip_too_many_entries", 502)
                total_size = 0
                for info in infos:
                    total_size += max(0, int(info.file_size or 0))
                    if total_size > MAX_EXTRACTED_BYTES:
                        raise UpdateError("更新包解压后体积超过安全上限，已取消解压。", "zip_too_large", 502)
                    self._validate_zip_entry(info)
                stage_tmp.mkdir(parents=True, exist_ok=True)
                archive.extractall(stage_tmp)
        except UpdateError:
            shutil.rmtree(stage_tmp, ignore_errors=True)
            raise
        except (zipfile.BadZipFile, RuntimeError, OSError, ValueError) as exc:
            shutil.rmtree(stage_tmp, ignore_errors=True)
            raise UpdateError(
                "更新包解压失败：文件可能损坏或没有写入权限。请重试。",
                "extract_failed",
                502,
                str(exc)[:240],
            ) from exc
        stage_tmp.replace(stage)
        payload_root = self._find_payload_root(stage)
        if payload_root is None:
            raise UpdateError(
                f"更新包结构不正确：没有找到 {self.exe_name} 和完整的 web 文件。请打开发布页手动下载。",
                "bad_package_layout",
                502,
            )
        return payload_root

    @staticmethod
    def _validate_zip_entry(info: zipfile.ZipInfo) -> None:
        name = info.filename
        if not name or "\x00" in name:
            raise UpdateError("更新包包含非法文件名，已取消解压。", "unsafe_zip", 502)
        if "\\" in name:
            raise UpdateError("更新包含有不兼容的路径分隔符，已取消解压。", "unsafe_zip", 502)
        if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
            raise UpdateError("更新包包含绝对路径，已取消解压。", "unsafe_zip", 502)
        parts = PurePosixPath(name).parts
        if any(part in ("..", "") for part in parts):
            raise UpdateError("更新包包含越界路径，已取消解压。", "unsafe_zip", 502)
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            raise UpdateError("更新包包含符号链接，已取消解压。", "unsafe_zip", 502)

    def _find_payload_root(self, stage: Path) -> Path | None:
        required_web = Path("web") / "index.html"
        candidates: list[Path] = []
        possible_roots = [stage] + [p for p in stage.iterdir() if p.is_dir()]
        for root in possible_roots:
            if (root / self.exe_name).is_file() and (root / required_web).is_file():
                candidates.append(root)
        if not candidates:
            for exe_path in stage.rglob(self.exe_name):
                root = exe_path.parent
                if root not in candidates and (root / required_web).is_file():
                    candidates.append(root)
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            # 极少数压缩包可能同时带有旧目录；优先包含 _internal 的运行目录。
            runtime = [root for root in candidates if (root / "_internal").is_dir()]
            if len(runtime) == 1:
                return runtime[0]
        return None

    # ------------------------------------------------------------ applying
    def _launch_helper(self, release: dict, payload_dir: Path) -> None:
        app_dir = self.base_dir
        if not app_dir.is_dir():
            raise OSError(f"程序目录不存在：{app_dir}")
        if not payload_dir.is_dir():
            raise OSError("更新包目录不存在")
        probe_name = f".wuwa-update-write-test-{os.getpid()}"
        probe_path = app_dir / probe_name
        try:
            probe_path.write_text("ok", encoding="utf-8")
            probe_path.unlink(missing_ok=True)
        except OSError as exc:
            raise OSError(f"程序目录不可写：{exc}") from exc
        if not self.exe_name or not (app_dir / self.exe_name).is_file():
            raise OSError(f"找不到当前程序文件：{app_dir / self.exe_name}")
        powershell = self._find_powershell()
        if not powershell:
            raise OSError("系统没有可用的 Windows PowerShell")
        self._updates_dir.mkdir(parents=True, exist_ok=True)
        log_path = self._updates_dir / "update.log"
        self._rotate_update_log(log_path)
        script_path = self._updates_dir / "updater.ps1"
        script_path.write_text(_PS_HELPER, encoding="utf-8-sig")
        args = [
            powershell,
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-File",
            str(script_path),
            "-ParentPid",
            str(os.getpid()),
            "-AppDir",
            str(app_dir),
            "-PayloadDir",
            str(payload_dir),
            "-UpdateRoot",
            str(self._updates_dir),
            "-ExeName",
            self.exe_name,
            "-LogPath",
            str(log_path),
            "-Version",
            str(release.get("version") or ""),
        ]
        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
        try:
            subprocess.Popen(
                args,
                cwd=str(self._updates_dir),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise OSError(f"启动 PowerShell 安装脚本失败：{exc}") from exc

    @staticmethod
    def _find_powershell() -> str | None:
        candidate = shutil.which("powershell.exe")
        if candidate:
            return candidate
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        fallback = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        return str(fallback) if fallback.is_file() else None

    def _rotate_update_log(self, log_path: Path) -> None:
        try:
            if log_path.is_file() and log_path.stat().st_size > 512 * 1024:
                rotated = log_path.with_name("update.log.1")
                rotated.unlink(missing_ok=True)
                log_path.replace(rotated)
        except OSError:
            log.debug("cannot rotate update log", exc_info=True)

    # ------------------------------------------------------------ HTTP helpers
    def _get_json(self, url: str, *, provider: str = "github") -> object:
        label = UPDATE_SOURCE_LABELS.get(provider, "更新源")
        accept = "application/vnd.github+json" if provider == "github" else "application/json"
        text = self._get_text(url, timeout=CHECK_TIMEOUT, accept=accept, provider=provider)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise UpdateError(f"{label} 返回的版本信息不是有效 JSON。", "bad_response", 502, str(exc)[:200]) from exc

    def _get_text(self, url: str, *, timeout: int, accept: str, provider: str = "github") -> str:
        if not url.lower().startswith(("https://", "http://")):
            raise UpdateError("更新地址格式不正确。", "bad_url", 502)
        label = UPDATE_SOURCE_LABELS.get(provider, "更新源")
        slug = provider if provider in UPDATE_SOURCES else "github"
        headers = {
            "User-Agent": UPDATE_USER_AGENT,
            "Accept": accept,
            "Cache-Control": "no-cache",
        }
        if provider == "github":
            headers["X-GitHub-Api-Version"] = "2022-11-28"
        req = urllib.request.Request(url, headers=headers)
        try:
            with _open_url(req, timeout=timeout) as response:
                status = getattr(response, "status", None) or response.getcode()
                if status and int(status) != 200:
                    raise UpdateError(f"{label} 返回了 HTTP {status}。", f"{slug}_http", 502)
                raw = response.read(2 * 1024 * 1024)
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:400]
            except Exception:  # noqa: BLE001
                pass
            if exc.code == 403:
                message = f"{label} 暂时限制了访问频率（HTTP 403），请稍后重试或打开发布页手动下载。"
            elif exc.code == 429:
                message = f"{label} 请求过于频繁（HTTP 429），请稍后重试或打开发布页手动下载。"
            elif exc.code == 404:
                message = f"{label} 上还没有找到这个发布页信息。"
            else:
                message = f"访问 {label} 失败（HTTP {exc.code}）。"
            raise UpdateError(message, f"{slug}_http", 502, detail) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise UpdateError(
                f"无法连接 {label}，请检查网络连接或代理设置。",
                f"{slug}_network",
                502,
                str(exc)[:240],
            ) from exc
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("utf-8", errors="replace")


def _open_url(request: urllib.request.Request, timeout: float = CHECK_TIMEOUT):
    """集中封装 urlopen，便于测试替换，也自动使用系统/环境变量代理。"""
    return urllib.request.urlopen(request, timeout=timeout)
