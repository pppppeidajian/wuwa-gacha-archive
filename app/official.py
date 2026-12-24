"""官方抽卡链接解析与库洛抽卡记录接口调用。"""
from __future__ import annotations

import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from .constants import POOLS, POOL_ORDER

CN_API_URL = "https://gmserver-api.aki-game2.com/gacha/record/query"
GLOBAL_API_URL = "https://gmserver-api.aki-game2.net/gacha/record/query"

# 云鸣潮（云·鸣潮）抽卡凭证只提供 playerId 和 recordId，官方抽卡接口还需要
# 固定的国服卡池 ID 与区服 ID。以下常量来自云鸣潮客户端实际请求参数。
CLOUD_CARD_POOL_ID = "5c13a63f85465e9fcc0f24d6efb15083"
CLOUD_SERVER_ID = "76402e5b20be2c39f095a152090afddc"

DEFAULT_HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "Accept": "application/json, text/plain, */*",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 WuwaGachaArchive/1.4"
    ),
}


class OfficialImportError(Exception):
    """导入官方链接失败（可直接展示给用户的错误）。"""

    def __init__(self, message: str, code: str = "official_import_failed", detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.detail = detail


def _first(params: dict[str, str], *keys: str) -> str:
    for key in keys:
        val = params.get(key)
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return ""


def _parse_query(query: str, params: dict[str, str]) -> None:
    for key, values in urllib.parse.parse_qs(query, keep_blank_values=True).items():
        if values:
            params[key.lower()] = values[-1]


def extract_url(text: str) -> str:
    """从粘贴内容中取出链接（也允许只粘贴查询参数）。"""
    if not isinstance(text, str):
        raise OfficialImportError("请粘贴官方抽卡链接或云鸣潮抽卡 JSON。", "invalid_url")
    cleaned = html.unescape(text.strip()).strip("'\"<> \r\n\t")
    if not cleaned:
        raise OfficialImportError("请粘贴官方抽卡链接或云鸣潮抽卡 JSON。", "invalid_url")
    match = re.search(r"https?://[^\s'\"<>]+", cleaned)
    if match:
        url = match.group(0).rstrip("),.;，。；）")
        return url
    # 容错：只粘贴了 ? 后面的参数（例如 player_id=...&record_id=...）
    if re.search(r"(?:player_id|playerId|record_id|recordId)=", cleaned):
        return "https://aki-gm-resources.aki-game.com/aki/gacha/index.html#/record?" + cleaned.lstrip("?&#")
    raise OfficialImportError(
        "没有找到官方抽卡链接或云鸣潮 JSON。官方链接应包含 player_id、record_id、resources_id、svr_id 等参数；"
        "云鸣潮 JSON 应包含 playerId、recordId。",
        "invalid_url",
    )


def _clean_json_text(text: str) -> str:
    """去掉 BOM、Markdown 代码块围栏与首尾空白。"""
    raw = text.lstrip("\ufeff").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw).strip().lstrip("\ufeff").strip()
    return raw


def _parse_cloud_json(raw: str) -> dict[str, str]:
    """解析云鸣潮抽卡凭证 JSON：{"playerId": 123456789, "recordId": "..."}。"""
    candidate = raw
    # 容错：整个 JSON 被再次作为字符串复制（\" 转义）的情况
    if candidate.startswith('"') and candidate.endswith('"'):
        try:
            inner = json.loads(candidate)
            if isinstance(inner, str) and inner.strip().startswith("{"):
                candidate = inner.strip()
        except json.JSONDecodeError:
            pass
    try:
        obj = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise OfficialImportError(
            "云鸣潮抽卡凭证 JSON 格式不正确，请完整复制 {...} 内容后重试。",
            "invalid_url",
            detail=str(exc)[:160],
        ) from exc
    if not isinstance(obj, dict):
        raise OfficialImportError("云鸣潮抽卡凭证格式不正确，应为包含 playerId、recordId 的 JSON 对象。", "invalid_url")
    lower_keys = {str(k).lower() for k in obj}
    if not ({"playerid", "player_id", "recordid", "record_id"} & lower_keys):
        # 兼容被外层对象包裹的情况，例如 {"data": {"playerId": ..., "recordId": ...}}
        for wrapper_key in ("data", "Data", "result", "Result"):
            inner_obj = obj.get(wrapper_key)
            if isinstance(inner_obj, dict):
                inner_keys = {str(k).lower() for k in inner_obj}
                if {"playerid", "player_id", "recordid", "record_id"} & inner_keys:
                    obj = inner_obj
                    break
    params: dict[str, str] = {}
    for key, value in obj.items():
        if isinstance(value, (dict, list)) or value is None:
            continue
        text = str(value).strip()
        if text:
            params[str(key).lower()] = text
    return params


def parse_gacha_url(text: str) -> dict:
    """解析抽卡凭证，支持官方长链接与云鸣潮 JSON。

    - 官方长链接：包含 player_id、record_id、resources_id、svr_id 等参数，
      兼容顶层 query、hash 内 query 以及国服/国际服域名。
    - 云鸣潮 JSON：{"playerId": 123456789, "recordId": "..."}。此时自动补全
      官方接口所需的固定国服卡池 ID 与区服 ID。
    """
    if not isinstance(text, str) or not text.strip():
        raise OfficialImportError("请粘贴官方抽卡链接或云鸣潮抽卡 JSON。", "invalid_url")
    raw = _clean_json_text(html.unescape(text.strip()))
    if not raw:
        raise OfficialImportError("请粘贴官方抽卡链接或云鸣潮抽卡 JSON。", "invalid_url")

    params: dict[str, str] = {}
    url = ""
    host = ""
    input_format = "url"
    looks_like_json = raw.startswith("{")
    if not looks_like_json and raw.startswith('"') and raw.endswith('"'):
        try:
            inner = json.loads(raw)
            looks_like_json = isinstance(inner, str) and inner.strip().startswith("{")
        except json.JSONDecodeError:
            looks_like_json = False
    if looks_like_json:
        input_format = "json"
        params = _parse_cloud_json(raw)
    else:
        url = extract_url(raw)
        parsed = urllib.parse.urlsplit(url)
        _parse_query(parsed.query, params)
        fragment = parsed.fragment or ""
        if "?" in fragment:
            _parse_query(fragment.split("?", 1)[1], params)
        host = (parsed.hostname or "").lower()

    player_id = _first(params, "player_id", "playerid", "uid")
    record_id = _first(params, "record_id", "recordid")
    resources_id = _first(params, "resources_id", "resourcesid", "cardpoolid", "card_pool_id")
    svr_id = _first(params, "svr_id", "svrid", "serverid", "server_id")
    lang = _first(params, "lang", "languagecode", "language_code", "language") or "zh-Hans"
    gacha_type = _first(params, "gacha_type", "gachatype", "cardpooltype", "card_pool_type")
    svr_area = _first(params, "svr_area", "svrarea", "area", "region")

    if input_format == "json":
        missing_json = []
        if not player_id:
            missing_json.append("playerId")
        if not record_id:
            missing_json.append("recordId")
        if missing_json:
            raise OfficialImportError(
                "云鸣潮抽卡凭证缺少：" + "、".join(missing_json) + "。请完整复制云鸣潮提供的 {...} 内容后重试。",
                "invalid_url",
            )
        # 云鸣潮只返回 playerId / recordId；未显式给出时补齐国服固定参数。
        if not resources_id:
            resources_id = CLOUD_CARD_POOL_ID
        if not svr_id:
            svr_id = CLOUD_SERVER_ID
        if not svr_area:
            svr_area = "cn"
        cloud = True
        region = detect_region(host, player_id, svr_area, url)
    else:
        missing = []
        if not player_id:
            missing.append("player_id")
        if not record_id:
            missing.append("record_id")
        if not resources_id:
            missing.append("resources_id（或 cardPoolId）")
        if not svr_id:
            missing.append("svr_id（或 serverId）")
        if missing:
            raise OfficialImportError(
                "链接参数不完整，缺少：" + "、".join(missing) + "。请在游戏内重新打开「唤取记录」后复制最新链接；"
                "也可以直接粘贴云鸣潮复制的 JSON。",
                "invalid_url",
            )
        cloud = False
        region = detect_region(host, player_id, svr_area, url)

    return {
        "url": url,
        "host": host,
        "player_id": player_id,
        "record_id": record_id,
        "resources_id": resources_id,
        "svr_id": svr_id,
        "lang": lang,
        "gacha_type": gacha_type,
        "svr_area": svr_area,
        "region": region,
        "cloud": cloud,
        "input_format": input_format,
    }


def detect_region(host: str, player_id: str, svr_area: str, url: str = "") -> str:
    lowered_host = host.lower()
    area = (svr_area or "").lower()
    if "oversea" in lowered_host or lowered_host.endswith("aki-game.net") or "aki-gm-resources-oversea" in url:
        return "global"
    if area in {"cn", "china", "mainland"}:
        return "cn"
    if lowered_host.endswith("aki-game.com"):
        return "cn"
    # 国服 UID 为 1xxxxxxxx；国际服通常为 6/7/8/9 开头
    return "cn" if str(player_id).startswith("1") else "global"


def api_url_for_region(region: str) -> str:
    return CN_API_URL if region == "cn" else GLOBAL_API_URL


def normalize_time(value) -> str | None:
    """规范为 YYYY-MM-DD HH:MM:SS（本地时间语义）。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})[ T](\d{1,2}):(\d{1,2})(?::(\d{1,2}))?", text)
    if match:
        y, mo, d, h, mi, s = match.groups()
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d} {int(h):02d}:{int(mi):02d}:{int(s or 0):02d}"
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def normalize_api_record(item: dict, pool_id: int, draw_order: int) -> dict | None:
    if not isinstance(item, dict):
        return None
    name = str(item.get("name") or "").strip()
    if not name:
        return None
    try:
        quality = int(item.get("qualityLevel", item.get("quality", 0)))
    except (TypeError, ValueError):
        return None
    if quality not in (3, 4, 5):
        return None
    timestamp = normalize_time(item.get("time"))
    if not timestamp:
        return None
    resource_id = item.get("resourceId", item.get("resource_id", ""))
    resource_id = "" if resource_id is None else str(resource_id).strip()
    if resource_id == "None":
        resource_id = ""
    resource_type = str(item.get("resourceType") or item.get("resource_type") or "").strip()
    if not resource_type:
        resource_type = "角色" if POOLS[pool_id]["kind"] == "character" else "武器"
    try:
        count = int(item.get("count") or 1)
    except (TypeError, ValueError):
        count = 1
    return {
        "pool_type": int(pool_id),
        "resource_id": resource_id,
        "quality": quality,
        "resource_type": resource_type,
        "name": name,
        "count": max(1, count),
        "time": timestamp,
        "draw_order": int(draw_order),
    }


def normalize_api_pool_data(data: list, pool_id: int) -> tuple[list[dict], int]:
    """把 API 返回的「新 -> 旧」列表规范成记录，并生成同一秒内的 draw_order。"""
    records: list[dict] = []
    dropped = 0
    per_time_counts: dict[str, int] = {}
    for item in data or []:
        raw_time = normalize_time(item.get("time")) if isinstance(item, dict) else None
        order = per_time_counts.get(raw_time or "", 0)
        if raw_time:
            per_time_counts[raw_time] = order + 1
        rec = normalize_api_record(item, pool_id, order)
        if rec is None:
            dropped += 1
        else:
            records.append(rec)
    return records, dropped


class _FetchFailure(Exception):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.message = message
        self.code = code


def _post_json(url: str, payload: dict, timeout: float) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=DEFAULT_HEADERS, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        raw = b""
        try:
            raw = exc.read()
        except Exception:  # noqa: BLE001
            pass
        parsed = None
        try:
            parsed = json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            parsed = None
        if isinstance(parsed, dict) and "code" in parsed:
            return parsed
        raise _FetchFailure(f"HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise _FetchFailure(f"网络连接失败：{getattr(exc, 'reason', exc)}") from exc
    except TimeoutError as exc:
        raise _FetchFailure("请求超时") from exc
    try:
        parsed = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception as exc:  # noqa: BLE001
        raise _FetchFailure("官方接口返回了无法解析的内容") from exc
    if not isinstance(parsed, dict):
        raise _FetchFailure("官方接口返回格式异常")
    return parsed


def _fetch_one_pool(
    api_url: str,
    params: dict,
    pool_id: int,
    language: str,
    timeout: float,
) -> tuple[int, dict | None, dict | None]:
    payload = {
        "playerId": params["player_id"],
        "recordId": params["record_id"],
        "cardPoolId": params["resources_id"],
        "serverId": params["svr_id"],
        "languageCode": language,
        "cardPoolType": str(pool_id),
    }
    try:
        response = _post_json(api_url, payload, timeout)
    except _FetchFailure as exc:
        return pool_id, None, {"code": exc.code, "message": exc.message}
    try:
        code = int(response.get("code", -999))
    except (TypeError, ValueError):
        code = -999
    message = str(response.get("message") or "").strip()
    data = response.get("data")
    if code != 0:
        return pool_id, None, {"code": code, "message": message or "接口返回错误"}
    if data is None:
        data = []
    if not isinstance(data, list):
        return pool_id, None, {"code": -2, "message": "接口 data 字段不是列表"}
    return pool_id, {"records": data}, None


def _attempt_endpoint(
    api_url: str,
    params: dict,
    language: str,
    timeout: float,
    max_workers: int = 4,
) -> tuple[dict[int, list], dict[int, dict], dict[int, _FetchFailure]]:
    successes: dict[int, list] = {}
    api_failures: dict[int, dict] = {}
    transport_failures: dict[int, _FetchFailure] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [
            pool.submit(_fetch_one_pool, api_url, params, pid, language, timeout)
            for pid in POOL_ORDER
        ]
        for fut in as_completed(futures):
            try:
                pid, ok, err = fut.result()
            except Exception as exc:  # noqa: BLE001
                continue
            if ok is not None:
                successes[pid] = ok["records"]
            elif err is not None:
                if err.get("code") is None:
                    transport_failures[pid] = _FetchFailure(str(err.get("message") or "网络错误"))
                else:
                    api_failures[pid] = err
    return successes, api_failures, transport_failures


def fetch_official_records(
    text_or_params: str | dict,
    *,
    api_url: str | None = None,
    timeout: float = 20.0,
    language: str = "zh-Hans",
) -> dict:
    """读取全部卡池记录。

    - text_or_params 可以是用户粘贴的官方链接 / 云鸣潮 JSON，也可以是 parse_gacha_url 的结果。
    - api_url 可覆盖接口地址（测试用）。默认按凭证区域选国服/国际服，并在全部失败时尝试另一个区域。
    """
    params = parse_gacha_url(text_or_params) if isinstance(text_or_params, str) else dict(text_or_params)
    env_override = os.environ.get("WUWA_API_URL_OVERRIDE", "").strip()
    override = api_url or env_override or None

    if override:
        endpoints = [override]
        region = params.get("region", "cn")
    else:
        primary_region = params.get("region", "cn")
        fallback_region = "global" if primary_region == "cn" else "cn"
        endpoints = [api_url_for_region(primary_region), api_url_for_region(fallback_region)]
        region = primary_region
        # 有明确区域提示时仍保留回退（避免个别链接域名/UID 规则变化导致误判）
        if params.get("svr_area") and str(params["svr_area"]).lower() in {"cn", "china", "mainland"}:
            region = "cn"

    all_api_failures: list[dict] = []
    all_transport_failures: list[_FetchFailure] = []
    last_endpoint_errors: dict[int, dict] = {}
    last_successes: dict[int, list] | None = None
    used_endpoint = endpoints[0]
    # 有些情况下（如区域不匹配 / 过期链接）接口会返回 code=0 但全部 data 为空。
    # 此时先尝试另一个区域；若两个区域都没有任何数据，则按「读取成功但无记录」返回。
    empty_candidate: tuple[str, dict[int, list], dict[int, dict]] | None = None

    for idx, endpoint in enumerate(endpoints):
        if idx > 0:
            time.sleep(0.15)
        successes, api_failures, transport_failures = _attempt_endpoint(endpoint, params, language, timeout)
        all_api_failures.extend(api_failures.values())
        all_transport_failures.extend(transport_failures.values())
        if successes:
            has_data = any(len(v or []) > 0 for v in successes.values())
            if has_data:
                last_successes = successes
                last_endpoint_errors = api_failures
                used_endpoint = endpoint
                region = "cn" if endpoint == CN_API_URL else ("global" if endpoint == GLOBAL_API_URL else region)
                break
            if empty_candidate is None:
                empty_candidate = (endpoint, successes, api_failures)

    if last_successes is None and empty_candidate is not None:
        used_endpoint, last_successes, last_endpoint_errors = empty_candidate

    if last_successes is None:
        codes = [e.get("code") for e in all_api_failures]
        raw_messages = [str(e.get("message") or "") for e in all_api_failures]
        unique_messages: list[str] = []
        for msg in raw_messages:
            if msg and msg not in unique_messages:
                unique_messages.append(msg)
        if any(c == -1 for c in codes):
            if params.get("cloud"):
                expired_message = (
                    "云鸣潮抽卡凭证已失效或已过期。请重新在云鸣潮打开「唤取记录」并复制最新的抽卡 JSON 后导入，"
                    "也可以重新在游戏内打开「唤取记录」获取最新链接。"
                )
            else:
                expired_message = "抽卡链接已失效或登录凭证已过期。请在游戏内重新打开「唤取记录」，再复制最新链接导入。"
            raise OfficialImportError(
                expired_message,
                "link_expired",
                detail="; ".join(unique_messages[:3])[:300] or None,
            )
        if all_transport_failures and not all_api_failures:
            unique_transport: list[str] = []
            for fail in all_transport_failures:
                text = str(fail)
                if text not in unique_transport:
                    unique_transport.append(text)
            raise OfficialImportError(
                "无法连接库洛官方抽卡记录接口，请检查网络连接后重试。",
                "network_error",
                detail="; ".join(unique_transport[:3])[:300],
            )
        detail_parts = unique_messages or []
        if not detail_parts:
            for fail in all_transport_failures:
                text = str(fail)
                if text not in detail_parts:
                    detail_parts.append(text)
        raise OfficialImportError(
            "读取抽卡记录失败，官方接口没有返回可用数据。" + (f"（{detail_parts[0][:160]}）" if detail_parts else ""),
            "official_error",
            detail="; ".join(detail_parts[:3])[:300] or None,
        )

    records_by_pool: dict[int, list[dict]] = {}
    warnings: list[str] = []
    dropped_total = 0
    for pid in POOL_ORDER:
        if pid in last_successes:
            recs, dropped = normalize_api_pool_data(last_successes[pid], pid)
            records_by_pool[pid] = recs
            dropped_total += dropped
        else:
            records_by_pool[pid] = []
        if pid in last_endpoint_errors:
            err = last_endpoint_errors[pid]
            warnings.append(f"{POOLS[pid]['name']} 读取失败：{err.get('message') or '未知错误'}")
    if dropped_total:
        warnings.append(f"有 {dropped_total} 条官方记录格式异常，已跳过。")

    return {
        "uid": params["player_id"],
        "region": region,
        "cloud": bool(params.get("cloud")),
        "input_format": params.get("input_format", "url"),
        "api_url": used_endpoint,
        "records_by_pool": records_by_pool,
        "warnings": warnings,
    }
