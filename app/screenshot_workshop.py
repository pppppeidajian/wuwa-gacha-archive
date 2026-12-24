"""新版鸣潮工坊「抽卡总结」长截图解析。

新版页面把全部五星先按卡池分页签（角色唤取 / 武器唤取 / 常驻角色 / 常驻武器 /
联动角色…），每个页签下用“已垫 N 抽”加一列五星卡片展示完整顺序。卡片使用
FormationRoleCard 立绘和官方武器图标，不再使用旧版 Q 群面板的 RoleHead 头像。

这个模块只负责解析；不访问数据库。它复用旧版解析器的 OCR、SIFT 匹配与去重
辅助函数，但：
- 使用 FormationRoleCard 参考图集（角色）+ 武器图标参考集；
- 通过页签的黄色下划线识别当前页签；
- 通过左侧图标列和文字检测联合定位每一行，支持不同的截图高度与宽度；
- 没有日期范围，因此时间终点按截图识别时间估算（或调用方传入的时间）。
"""
from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime
from pathlib import Path

from .constants import POOLS
from .screenshot import (
    ScreenshotError,
    _PARSE_LOCK,
    _assign_order,
    _attach_dates,
    _compact,
    _extract_code_from_text,
    _extract_feature_code,
    _load_reference_set,
    _make_card,
    _match_card,
    _nfkc,
    _outcome_for,
    _parse_count_text,
    _text_detect,
    _text_rec,
)

log = logging.getLogger("wuwa_archive.screenshot_workshop")

WORKSHOP_WIDTH = 720
HEADER_WINDOW = 900
HEADER_STEP = 800
LIST_WINDOW = 900
LIST_STEP = 800
MIN_SCAN_CHUNKS = 24
ICON_X0_FRAC = 0.055
ICON_X1_FRAC = 0.146
ICON_DARK_THRESHOLD = 55
GOLD_TEXT_MIN_RATIO = 0.015


class _LayoutNotRecognized(Exception):
    """内部标记：这张图不是新版鸣潮工坊总结页，供上层决定是否回退旧版解析。"""


# ----------------------------------------------------------------- OCR helpers
def _line_center(line: dict) -> tuple[float, float]:
    return ((float(line["x0"]) + float(line["x1"])) / 2, (float(line["y0"]) + float(line["y1"])) / 2)


def _dedupe_lines(lines: list[dict], y_tol: float = 14.0, x_tol: float = 24.0) -> list[dict]:
    """去掉分块 OCR 重叠区产生的重复行。"""
    out: list[dict] = []
    for line in sorted(lines, key=lambda l: (-float(l.get("score") or 0), float(l["y0"]), float(l["x0"]))):
        text = _compact(line.get("text"))
        if not text:
            continue
        cx, cy = _line_center(line)
        duplicate = False
        for old in out:
            if _compact(old.get("text")) != text:
                continue
            ocx, ocy = _line_center(old)
            if abs(cx - ocx) <= x_tol and abs(cy - ocy) <= y_tol:
                duplicate = True
                break
        if not duplicate:
            out.append(line)
    out.sort(key=lambda l: (float(l["y0"]), float(l["x0"])))
    return out


def _decode_workshop_image(image_bytes: bytes):
    try:
        import cv2
        import numpy as np
    except Exception as exc:  # noqa: BLE001
        raise ScreenshotError(
            "截图识别组件没有正确安装，请重新安装或升级到完整版本。",
            "ocr_dependency_missing",
            str(exc),
        ) from exc
    if not image_bytes:
        raise ScreenshotError("没有收到截图数据。", "empty_image")
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None or img.size == 0:
        raise ScreenshotError("无法读取图片，请选择 PNG 或 JPG 格式的完整长截图。", "invalid_image")
    original_height, original_width = img.shape[:2]
    if original_width != WORKSHOP_WIDTH:
        height = max(1, int(round(original_height * WORKSHOP_WIDTH / original_width)))
        img = cv2.resize(
            img,
            (WORKSHOP_WIDTH, height),
            interpolation=cv2.INTER_AREA if original_width > WORKSHOP_WIDTH else cv2.INTER_CUBIC,
        )
    return img, int(original_width), int(original_height)


def _scan_lines(img, start_y: int, window: int, step: int, max_chunks: int = 80) -> list[dict]:
    lines: list[dict] = []
    height = img.shape[0]
    y = max(0, int(start_y))
    for _ in range(max_chunks):
        if y >= height:
            break
        y1 = min(height, y + window)
        crop = img[y:y1]
        for line in _text_detect(crop):
            item = dict(line)
            item["y0"] = float(item["y0"]) + y
            item["y1"] = float(item["y1"]) + y
            if _compact(item.get("text")):
                lines.append(item)
        if y1 >= height:
            break
        y += step
    return lines


# ------------------------------------------------------------- summary overview
def _first_int(patterns: tuple[str, ...], texts: list[str]) -> int | None:
    for pattern in patterns:
        for text in texts:
            match = re.search(pattern, text)
            if match:
                digits = re.sub(r"[^0-9]", "", match.group(1))
                if digits:
                    return int(digits)
    return None


def _extract_overview(lines: list[dict]) -> dict:
    texts = [_compact(line.get("text")) for line in lines if _compact(line.get("text"))]
    joined = "|".join(texts)
    plain = "".join(texts)
    sources = [joined, plain]
    total = _first_int((r"总抽卡数[：:]?([0-9,，]+)",), sources)
    limited = _first_int((r"限定五星([0-9]+)个",), sources)
    standard = _first_int((r"常驻五星([0-9]+)个",), sources)
    average = None
    for source in sources:
        match = re.search(r"平均出金[：:]?([0-9]+(?:\.[0-9]+)?)", source)
        if match:
            try:
                average = float(match.group(1))
            except ValueError:
                average = None
            break
    overview: dict = {}
    if total is not None:
        overview["total_pulls"] = total
    if limited is not None:
        overview["limited_five_stars"] = limited
    if standard is not None:
        overview["standard_five_stars"] = standard
    if limited is not None and standard is not None:
        overview["five_stars"] = limited + standard
    if average is not None:
        overview["average_pity"] = average
    return overview


# ------------------------------------------------------------------- tab parser
def _tab_mapping(text: str) -> dict | None:
    """把新版页面页签文字映射到本地卡池 id。

    新版页签较短（角色唤取、武器唤取、常驻角色、常驻武器、联动角…），
    但仍兼容 OCR 带出的旧式长称呼。
    """
    s = _compact(text)
    if not s or len(s) > 8:
        return None
    if re.search(r"[0-9A-Za-z%]", s):
        return None
    if any(word in s for word in ("总结", "显示", "UP", "每UP", "连歪", "连UP", "十连", "共获得", "具体", "平均", "特征")):
        return None
    if not any(word in s for word in ("角色", "武器", "唤取", "调谐", "精准")) and not s.endswith(("角", "武")):
        return None
    # 顶部“欧气”说明文字也会被 OCR 成“感恩唤取角色”，它不是页签。
    if s == "感恩唤取角色":
        return None

    category = ""
    for word in ("常驻", "联动", "新旅", "忆旅", "新手", "感恩"):
        if word in s:
            category = word
            break
    char = ("角色" in s) or s.endswith("角")
    weapon = ("武器" in s) or s.endswith("武") or (s.endswith("枪") and "武" in s)
    if not char and not weapon:
        # “新手”页签本身不写角色/武器。它在新版里可能合并多个新手池，
        # 不能安全地当作某一个本地新手池导入。
        if s in {"新手", "新手唤取", "新手自选", "新手自选唤取"}:
            if s == "新手自选" or "自选" in s:
                return {"pool_id": 6, "label": s, "ambiguous": True}
            if category == "新手":
                return {"pool_id": 5, "label": s, "ambiguous": True}
        return None

    if category == "感恩":
        base = 7
    elif category == "新手":
        if "自选" in s:
            return {"pool_id": 6 if "感恩" not in s and "定向" not in s else 7, "label": s, "ambiguous": True}
        base = 5
    elif category == "常驻":
        base = 3
    elif category == "联动":
        base = 10
    elif category == "新旅":
        base = 8
    elif category == "忆旅":
        base = 12
    else:
        base = 1

    if base == 7:
        return {"pool_id": 7, "label": s, "ambiguous": True}
    if base in (5, 6):
        return {"pool_id": base, "label": s, "ambiguous": True}
    pid = base + (0 if char else 1)
    return {"pool_id": pid, "label": s, "ambiguous": False}


def _tab_candidates(lines: list[dict]) -> list[dict]:
    out = []
    for line in _dedupe_lines(lines):
        mapping = _tab_mapping(line.get("text") or "")
        if mapping:
            item = dict(line)
            item["_tab"] = mapping
            out.append(item)
    return out


def _cluster_lines(lines: list[dict], y_tol: float = 24.0) -> list[list[dict]]:
    if not lines:
        return []
    ordered = sorted(lines, key=lambda l: (float(l["y0"]) + float(l["y1"])) / 2)
    groups: list[list[dict]] = []
    for line in ordered:
        cy = (float(line["y0"]) + float(line["y1"])) / 2
        if not groups:
            groups.append([line])
            continue
        group = groups[-1]
        gcy = sum((float(x["y0"]) + float(x["y1"])) / 2 for x in group) / len(group)
        if abs(cy - gcy) <= y_tol:
            group.append(line)
        else:
            groups.append([line])
    return groups


def _gold_mask(region):
    import cv2

    b, g, r = cv2.split(region)
    return (r > 150) & (g > 100) & (b < 120) & (r > g) & (g > b + 20)


def _underline_score(img, line: dict) -> int:
    import numpy as np

    height, width = img.shape[:2]
    y0 = max(0, int(round(float(line["y1"]) + 2)))
    y1 = min(height, y0 + int(round(width * 0.055)))
    x0 = max(0, int(round(float(line["x0"] - width * 0.028))))
    x1 = min(width, int(round(float(line["x1"] + width * 0.028))))
    if y1 <= y0 or x1 <= x0:
        return 0
    mask = _gold_mask(img[y0:y1, x0:x1])
    return int(mask.sum())


def _gold_text_ratio(img, line: dict) -> float:
    height, width = img.shape[:2]
    x0 = max(0, int(round(float(line["x0"]))))
    x1 = min(width, int(round(float(line["x1"]))))
    y0 = max(0, int(round(float(line["y0"]))))
    y1 = min(height, int(round(float(line["y1"]))))
    if x1 <= x0 or y1 <= y0:
        return 0.0
    mask = _gold_mask(img[y0:y1, x0:x1])
    return float(mask.sum()) / float(max(1, mask.size))


def _find_page_mode(img, lines: list[dict]) -> tuple[str, float]:
    page_lines = []
    for line in _dedupe_lines(lines):
        text = _compact(line.get("text"))
        if "抽卡总结" in text or "近期版本总结" in text:
            page_lines.append(line)
    summary = [l for l in page_lines if "抽卡总结" in _compact(l.get("text"))]
    recent = [l for l in page_lines if "近期版本总结" in _compact(l.get("text"))]
    summary_score = max((_gold_text_ratio(img, l) for l in summary), default=0.0)
    recent_score = max((_gold_text_ratio(img, l) for l in recent), default=0.0)
    if recent_score >= GOLD_TEXT_MIN_RATIO and recent_score > summary_score * 1.3:
        return "recent", recent_score
    if summary_score >= GOLD_TEXT_MIN_RATIO and summary_score >= recent_score:
        return "summary", summary_score
    if summary:
        return "unknown", summary_score
    if recent:
        return "unknown", recent_score
    return "absent", 0.0


def _find_tab_row(img, lines: list[dict]) -> tuple[dict, list[dict]]:
    """定位包含当前选中卡池页签的行，返回 (当前页签, 整行页签列表)。"""
    candidates = _tab_candidates(lines)
    if not candidates:
        raise _LayoutNotRecognized("no tab candidates")
    scored = []
    for line in candidates:
        scored.append((_underline_score(img, line), line))
    scored.sort(key=lambda item: (-item[0], float(item[1]["y0"]), float(item[1]["x0"])))
    top_score, active = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0
    min_score = max(28, int(round(img.shape[1] * 0.055)))
    if top_score < min_score or (second_score and top_score < second_score * 1.6):
        # 尚未到真正的页签栏时，顶部可能偶尔出现一个带下划线/高亮的标签，
        # 让它返回 None，继续向下扫描。
        return {}, []
    groups = _cluster_lines(candidates)
    active_center = (float(active["y0"]) + float(active["y1"])) / 2
    row = next(
        (g for g in groups if abs(sum((float(x["y0"]) + float(x["y1"])) / 2 for x in g) / len(g) - active_center) <= 24.0),
        [active],
    )
    row = _dedupe_lines(row)
    return active, row


def _scan_header_and_tabs(img):
    height = img.shape[0]
    lines: list[dict] = []
    y = 0
    for _ in range(MIN_SCAN_CHUNKS):
        if y >= height:
            break
        y1 = min(height, y + HEADER_WINDOW)
        crop = img[y:y1]
        for line in _text_detect(crop):
            item = dict(line)
            item["y0"] = float(item["y0"]) + y
            item["y1"] = float(item["y1"]) + y
            if _compact(item.get("text")):
                lines.append(item)
        candidates = _tab_candidates(lines)
        if candidates:
            groups = _cluster_lines(candidates)
            if any(len(g) >= 2 for g in groups):
                active, row = _find_tab_row(img, lines)
                if active:
                    return _dedupe_lines(lines), active, row
        if y1 >= height:
            break
        y += HEADER_STEP
    # 即使只有一个页签可见（例如横向截得很窄），也再尝试识别一次。
    candidates = _tab_candidates(lines)
    if candidates:
        active, row = _find_tab_row(img, lines)
        if active:
            return _dedupe_lines(lines), active, row
    raise _LayoutNotRecognized("no highlighted pool tab row")


# --------------------------------------------------------------- list scanning
def _find_icon_bands(img, start_y: int) -> list[dict]:
    import cv2
    import numpy as np

    height, width = img.shape[:2]
    icon_x0 = max(0, int(round(width * ICON_X0_FRAC)))
    icon_x1 = min(width, int(round(width * ICON_X1_FRAC)))
    if icon_x1 - icon_x0 < 16:
        return []
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    y_start = max(0, int(start_y))
    profile = gray[y_start:, icon_x0:icon_x1].mean(axis=1)
    if profile.size == 0:
        return []
    mask = profile > ICON_DARK_THRESHOLD
    bands: list[dict] = []
    run_start: int | None = None
    min_h = max(18, int(round(width * 0.03)))
    max_h = max(min_h + 20, int(round(width * 0.20)))
    for i, flag in enumerate(mask):
        if flag and run_start is None:
            run_start = i
        elif not flag and run_start is not None:
            end = i
            _maybe_add_band(bands, img, gray, y_start, run_start, end, icon_x0, icon_x1, width, min_h, max_h)
            run_start = None
    if run_start is not None:
        _maybe_add_band(bands, img, gray, y_start, run_start, len(mask), icon_x0, icon_x1, width, min_h, max_h)
    return bands


def _maybe_add_band(
    bands: list[dict],
    img,
    gray,
    y_start: int,
    run_start: int,
    run_end: int,
    icon_x0: int,
    icon_x1: int,
    width: int,
    min_h: int,
    max_h: int,
) -> None:
    import numpy as np

    y0 = y_start + run_start
    y1 = y_start + run_end
    height = y1 - y0
    if height < min_h or height > max_h:
        return
    mean = float(gray[y0:y1, icon_x0:icon_x1].mean())
    if mean > 235.0:
        return
    bands.append(
        {
            "y0": y0,
            "y1": y1,
            "cy": (y0 + y1) / 2,
            "mean": mean,
        }
    )


def _estimate_pitch(rows: list[dict], width: int) -> float:
    if len(rows) >= 2:
        centers = [float(r["cy"]) for r in rows]
        diffs = [b - a for a, b in zip(centers, centers[1:]) if b - a > 0]
        if diffs:
            diffs.sort()
            return float(diffs[len(diffs) // 2])
    return float(width) * 0.097


def _list_text_groups(img, start_y: int, pitch: float):
    """对列表区域做文字检测，返回按行合并的文本组。"""
    lines = _scan_lines(img, start_y, LIST_WINDOW, LIST_STEP)
    height, width = img.shape[:2]
    row_lines = []
    footer_seen = False
    for line in lines:
        text = _compact(line.get("text"))
        if not text:
            continue
        if "关注" in text and ("公众号" in text or "查询" in text or "鸣潮工坊" in text):
            footer_seen = True
        cy = (float(line["y0"]) + float(line["y1"])) / 2
        if cy < start_y:
            continue
        if "抽" not in text:
            continue
        if not (width * 0.05 <= float(line["x0"]) <= width * 0.55):
            continue
        row_lines.append(line)
    row_lines = _dedupe_lines(row_lines, y_tol=18.0, x_tol=36.0)
    groups: list[dict] = []
    for line in sorted(row_lines, key=lambda l: (float(l["y0"]) + float(l["y1"])) / 2):
        cy = (float(line["y0"]) + float(line["y1"])) / 2
        placed = False
        for group in groups:
            if abs(cy - group["cy"]) <= max(16.0, pitch * 0.35):
                group["lines"].append(line)
                group["cy"] = sum((float(x["y0"]) + float(x["y1"])) / 2 for x in group["lines"]) / len(group["lines"])
                placed = True
                break
        if not placed:
            groups.append({"cy": cy, "lines": [line]})
    for group in groups:
        ordered = sorted(group["lines"], key=lambda l: float(l["x0"]))
        group["text"] = "".join(_compact(l["text"]) for l in ordered)
        group["score"] = max(float(l.get("score") or 0) for l in ordered)
        group["lines"] = ordered
    return groups, footer_seen


def _merge_rows(bands: list[dict], groups: list[dict], pitch: float, width: int) -> list[dict]:
    rows: list[dict] = []
    tolerance = max(16.0, pitch * 0.38)
    used_group_indices: set[int] = set()
    for band in bands:
        row = {
            "cy": float(band["cy"]),
            "y0": int(band["y0"]),
            "y1": int(band["y1"]),
            "band": band,
            "text": "",
            "ocr_score": 0.0,
            "group_cy": None,
        }
        nearest_idx = None
        nearest_dist = None
        for idx, group in enumerate(groups):
            dist = abs(float(group["cy"]) - float(band["cy"]))
            if dist <= tolerance and (nearest_dist is None or dist < nearest_dist):
                nearest_idx = idx
                nearest_dist = dist
        if nearest_idx is not None:
            row["text"] = groups[nearest_idx]["text"]
            row["ocr_score"] = groups[nearest_idx]["score"]
            row["group_cy"] = groups[nearest_idx]["cy"]
            used_group_indices.add(nearest_idx)
        rows.append(row)
    icon_h = max(20, int(round(pitch * 0.85)))
    for idx, group in enumerate(groups):
        if idx in used_group_indices:
            continue
        cy = float(group["cy"])
        rows.append(
            {
                "cy": cy,
                "y0": max(0, int(round(cy - icon_h / 2))),
                "y1": int(round(cy + icon_h / 2)),
                "band": None,
                "text": group["text"],
                "ocr_score": group["score"],
                "group_cy": cy,
            }
        )
    rows.sort(key=lambda r: float(r["cy"]))
    return rows


def _row_crops(img, row: dict, icon_x0: int, icon_x1: int, pitch: float):
    import cv2

    height, width = img.shape[:2]
    y0, y1 = int(row["y0"]), int(row["y1"])
    if row.get("band") is None:
        icon_h = max(20, int(round(pitch * 0.85)))
        y0 = max(0, int(round(float(row["cy"]) - icon_h / 2)))
        y1 = min(height, y0 + icon_h)
    else:
        icon_h = y1 - y0
    text_y0 = max(0, y0)
    text_y1 = min(height, y1)
    text_x0 = max(0, icon_x1 - 2)
    text_x1 = min(width, max(text_x0 + 80, int(round(width * 0.34))))
    base = img[text_y0:text_y1, text_x0:text_x1]
    cy = int(round(float(row["cy"])))
    shift = max(8, int(round(width * 0.032)))
    crops = [base]
    crop2 = img[max(0, cy - shift):min(height, cy + shift), max(0, int(round(width * 0.13))):min(width, int(round(width * 0.34)))]
    crops.append(crop2)
    crop3 = img[max(0, cy - shift):min(height, cy + shift), max(0, icon_x1):min(width, max(icon_x1 + 80, int(round(width * 0.30))))]
    crops.append(crop3)
    # 1.5 倍放大后的裁剪往往能救回数字被吞掉的 OCR 结果。
    out = []
    for crop in crops:
        if crop is None or crop.size == 0:
            continue
        out.append(crop)
        out.append(cv2.resize(crop, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC))
    return out


def _parse_star_count(text: str, score: float, hard: int) -> int | None:
    return _parse_count_text(text, float(score), int(hard))


def _parse_current_pity(text: str, hard: int) -> int | None:
    raw = _compact(text)
    raw = raw.translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"}))
    # “已垫 7 抽” / “已垫7抽” / “垫7抽” 都接受。
    match = re.search(r"垫\s*([0-9]{1,3})\s*抽", raw)
    if match:
        value = int(match.group(1))
        if 0 <= value <= hard:
            return value
    if "垫" in raw:
        match = re.search(r"([0-9]{1,3})", raw)
        if match:
            value = int(match.group(1))
            if 0 <= value <= hard:
                return value
    return None


def _fill_row_pities(img, rows: list[dict], hard: int, icon_x0: int, icon_x1: int, pitch: float):
    """给每一行填上抽数。返回 (current_pity, star_pities, row_texts)。"""
    # 先做一次主裁剪识别，再对失败的行补做多种裁剪/检测文本兜底。
    primary_crops = []
    all_crops = []
    for row in rows:
        crops = _row_crops(img, row, icon_x0, icon_x1, pitch)
        all_crops.append(crops)
        primary_crops.append(crops[0] if crops else None)
    primary_results = _text_rec(primary_crops)
    values: list[tuple[int | None, str, float]] = []
    retry_indices: list[int] = []
    for idx, (text, score) in enumerate(primary_results):
        row = rows[idx]
        raw = _compact(text)
        if idx == 0:
            value = _parse_current_pity(raw, hard)
            if value is None:
                value = _parse_current_pity(row.get("text") or "", hard)
            if value is None:
                retry_indices.append(idx)
        else:
            value = _parse_star_count(raw, score, hard)
            if value is None:
                value = _parse_star_count(row.get("text") or "", row.get("ocr_score") or 0.0, hard)
            if value is None:
                retry_indices.append(idx)
        values.append((value, raw, float(score)))
    if retry_indices:
        retry_crops = []
        retry_meta = []
        for idx in retry_indices:
            for crop in all_crops[idx][1:]:
                retry_crops.append(crop)
                retry_meta.append(idx)
        retry_results = _text_rec(retry_crops) if retry_crops else []
        best_retry: dict[int, tuple[int, str, float]] = {}
        for (idx, crop_idx), (text, score) in zip(retry_meta, retry_results):
            raw = _compact(text)
            if idx == 0:
                value = _parse_current_pity(raw, hard)
            else:
                value = _parse_star_count(raw, score, hard)
            if value is not None and idx not in best_retry:
                best_retry[idx] = (value, raw, float(score))
        for idx, (value, raw, score) in best_retry.items():
            values[idx] = (value, raw, score)
        for idx in retry_indices:
            if values[idx][0] is not None:
                continue
            row = rows[idx]
            fallback_text = row.get("text") or ""
            if idx == 0:
                value = _parse_current_pity(fallback_text, hard)
            else:
                value = _parse_star_count(fallback_text, row.get("ocr_score") or 0.0, hard)
            if value is None:
                # 文字检测只读出了“抽”时，再用检测模型对整行识别一次。
                try:
                    lines = _text_detect(img[max(0, int(row["y0"]) - 6):min(img.shape[0], int(row["y1"]) + 6), :])
                except Exception:  # noqa: BLE001
                    lines = []
                for line in lines:
                    t = _compact(line.get("text"))
                    v = _parse_current_pity(t, hard) if idx == 0 else _parse_star_count(t, line.get("score") or 0.0, hard)
                    if v is not None:
                        value = v
                        break
            if value is None:
                raise ScreenshotError(
                    "鸣潮工坊列表中有一行的抽数无法识别，已停止导入，未写入任何数据。",
                    "pity_unrecognized",
                    f"第 {idx} 行，文本：{row.get('text') or values[idx][1]!r}",
                )
            values[idx] = (value, values[idx][1], values[idx][2])
    if not values or values[0][0] is None:
        raise ScreenshotError(
            "没有识别到“已垫 N 抽”的当前保底，已停止导入。",
            "current_pity_unrecognized",
        )
    current = int(values[0][0])
    star_pities = [int(v[0]) for v in values[1:]]
    return current, star_pities, values


# ------------------------------------------------------------ card recognition
def _match_card_multiscale(patch, kind: str, reference: dict) -> dict:
    """新版小尺寸卡片在 2/3/5 倍放大下联合计分，避免低分辨率立绘被误判。"""
    import cv2

    if patch is None or patch.size == 0 or patch.shape[0] < 24 or patch.shape[1] < 24:
        raise ScreenshotError("五星卡片图像读取失败，无法识别名称。", "card_crop_invalid")
    sift = reference["sift"]
    descriptors = []
    for up in (2, 3, 5):
        upscaled = cv2.resize(patch, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
        _kp, des = sift.detectAndCompute(cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY), None)
        if des is not None and len(des):
            descriptors.append(des)
    if not descriptors:
        raise ScreenshotError("五星卡片图像过于模糊，无法识别名称。", "card_features_missing")
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    refs = [r for r in reference["refs"].get(kind, []) if r.get("des") is not None and len(r.get("des"))]
    if not refs:
        raise ScreenshotError("五星卡片图像没有匹配到任何角色或武器。", "card_no_reference")
    group_scores: dict[str, int] = {}
    group_refs: dict[str, list[dict]] = {}
    for ref in refs:
        group_refs.setdefault(ref["group"], []).append(ref)
    for des1 in descriptors:
        scale_scores: dict[str, int] = {}
        for ref in refs:
            try:
                matches = matcher.knnMatch(ref["des"], des1, k=2)
            except cv2.error:
                continue
            good = [m for m, n in matches if m.distance < 0.75 * n.distance]
            group = ref["group"]
            if len(good) > scale_scores.get(group, 0):
                scale_scores[group] = len(good)
        for group, score in scale_scores.items():
            group_scores[group] = group_scores.get(group, 0) + int(score)
    if not group_scores:
        raise ScreenshotError("五星卡片图像没有匹配到任何角色或武器。", "card_no_reference")
    ranked = sorted(group_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_group, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0
    # 单倍阈值在 10 倍放大等效分数下大约放大 3 倍；使用稍保守的联合阈值。
    if top_score < 30 or top_score - second_score < 8:
        raise ScreenshotError(
            "有一张五星卡片无法可靠识别，为避免写入错误角色/武器，已停止导入。",
            "card_unrecognized",
            f"最佳匹配分数不足（{top_score}，次优 {second_score}）。",
        )
    candidates = group_refs[top_group]
    names = sorted({r["name"] for r in candidates})
    ids = sorted({r["id"] for r in candidates if r.get("id")})
    ambiguous = len(names) > 1 or len(ids) > 1
    if len(names) == 1:
        display_name = names[0]
        display_id = ids[0] if len(ids) == 1 else ""
    elif all(name.startswith("漂泊者") for name in names):
        display_name = "漂泊者"
        display_id = ""
    else:
        display_name = candidates[0]["name"]
        display_id = candidates[0].get("id") or ""
    return {
        "name": display_name,
        "resource_id": display_id,
        "visual_group": top_group,
        "alternatives": names if ambiguous else [],
        "ambiguous": ambiguous,
        "image_score": int(top_score),
        "image_margin": int(top_score - second_score),
        "reference_kind": kind,
    }


def _card_kind(pid: int) -> str:
    return str(POOLS[pid].get("kind") or "character")


def _match_cards(img, star_rows: list[dict], pid: int, reference: dict, icon_x0: int, icon_x1: int, pitch: float) -> list[dict]:
    import cv2

    meta = POOLS[pid]
    kind = _card_kind(pid)
    cards = []
    for row in star_rows:
        y0 = int(row["y0"])
        y1 = int(row["y1"])
        if row.get("band") is None:
            icon_h = max(20, int(round(pitch * 0.85)))
            y0 = max(0, int(round(float(row["cy"]) - icon_h / 2)))
            y1 = min(img.shape[0], y0 + icon_h)
        patch = img[y0:y1, icon_x0:icon_x1]
        match = _match_card_multiscale(patch, kind, reference)
        name = match["name"]
        outcome, is_off, is_up = _outcome_for(pid, name)
        card = _make_card(match, outcome, is_off, is_up, int(row["pity"]), float(row.get("count_confidence") or 0.0))
        card["count_confidence"] = float(row.get("count_confidence") or 0.0)
        cards.append(card)
    return cards


# ------------------------------------------------------------------- public API
def is_workshop_summary_image(image_bytes: bytes) -> bool:
    img, _ow, _oh = _decode_workshop_image(image_bytes)
    top = img[: min(img.shape[0], 1150)]
    lines = _text_detect(top)
    joined = "".join(_compact(line.get("text")) for line in lines)
    return any(marker in joined for marker in ("抽卡总结", "近期版本总结", "共获得限定五星"))


def parse_workshop_summary(
    image_bytes: bytes,
    assets_dir: str | Path,
    captured_at: str | None = None,
) -> dict:
    with _PARSE_LOCK:
        img, original_width, original_height = _decode_workshop_image(image_bytes)
        width = img.shape[1]
        now = captured_at or datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        try:
            header_lines, active, row_tabs = _scan_header_and_tabs(img)
        except _LayoutNotRecognized as exc:
            raise ScreenshotError(
                "没有识别到新版鸣潮工坊的卡池页签。请使用包含“抽卡总结”卡片区和卡池页签的长截图。",
                "layout_not_recognized",
                str(exc),
            ) from exc

        # 顶部“抽卡总结 / 近期版本总结”视图检查：近期视图是部分历史，不能当完整快照。
        mode, mode_score = _find_page_mode(img, header_lines)
        if mode == "recent":
            raise ScreenshotError(
                "这张截图停留在“近期版本总结”视图，只包含近期数据，不能作为完整五星历史。请切换到“抽卡总结”后重新截图。",
                "unsupported_summary_view",
                f"近期版本总结高亮分数 {mode_score:.3f}",
            )

        feature_code = ""
        feature_raw = ""
        for line in header_lines:
            code = _extract_code_from_text(line.get("text") or "")
            if code:
                feature_code = code
                feature_raw = str(line.get("text") or "")
                break
        if not feature_code:
            try:
                feature_code, feature_raw = _extract_feature_code(img)
            except ScreenshotError:
                feature_code = ""

        if not feature_code:
            raise ScreenshotError(
                "没有识别到特征码。请上传包含鸣潮工坊顶部特征码和“抽卡总结”页签的完整长截图。",
                "feature_code_missing",
            )

        mapping = active.get("_tab") or {}
        pid = mapping.get("pool_id")
        label = str(mapping.get("label") or _compact(active.get("text") or ""))
        if not pid or pid not in POOLS:
            raise ScreenshotError(
                f"识别到页签“{label or '未知'}”，但无法对应到本地卡池，已停止导入。",
                "pool_tab_unrecognized",
                f"页签：{label or active.get('text') or ''}",
            )
        if mapping.get("ambiguous"):
            raise ScreenshotError(
                f"鸣潮工坊的“{label}”页签可能合并了多个新手卡池，无法自动分配，已停止导入。",
                "pool_tab_ambiguous",
                "请使用官方逐抽导入区分新手唤取 / 新手自选 / 感恩定向。",
            )

        overview = _extract_overview(header_lines)
        meta = POOLS[pid]
        hard = int(meta["hard_pity"])
        tab_bottom = max(float(x["y1"]) for x in row_tabs) if row_tabs else float(active["y1"])

        # 先找左侧图标列的行，再对列表做一次文字检测用于补齐漏检行。
        start_y = max(0, int(round(tab_bottom + 8)))
        icon_x0 = max(0, int(round(width * ICON_X0_FRAC)))
        icon_x1 = min(width, int(round(width * ICON_X1_FRAC)))
        bands = _find_icon_bands(img, start_y)
        if not bands:
            raise ScreenshotError(
                f"卡池“{meta['name']}”的五星列表没有识别到卡片行，已停止导入。",
                "card_list_unrecognized",
            )
        pitch = _estimate_pitch(bands, width)
        groups, footer_seen = _list_text_groups(img, start_y, pitch)
        rows = _merge_rows(bands, groups, pitch, width)
        pitch = _estimate_pitch(rows, width)
        # 列表第一行应是“已垫 N 抽”；如果文字检测完全没看见它，仍让第一行按当前保底尝试。
        current, star_pities, row_values = _fill_row_pities(img, rows, hard, icon_x0, icon_x1, pitch)
        star_rows = rows[1:]
        if len(star_rows) != len(star_pities) or not star_rows:
            raise ScreenshotError(
                f"卡池“{meta['name']}”没有识别到五星卡片，已停止导入。",
                "no_cards",
            )

        reference = _load_reference_set(Path(assets_dir), character_source="rolecard")
        for idx, (row, pity) in enumerate(zip(star_rows, star_pities)):
            row["pity"] = int(pity)
            value_idx = idx + 1
            confidence = row_values[value_idx][2] if value_idx < len(row_values) else 0.0
            row["count_confidence"] = float(confidence or 0.0)
        cards = _match_cards(img, star_rows, pid, reference, icon_x0, icon_x1, pitch)
        _assign_order(cards)
        _attach_dates(cards, None, now)

        total_pulls = int(sum(int(c.get("pity") or 0) for c in cards) + current)
        if current < 0 or current > hard:
            raise ScreenshotError(
                f"卡池“{meta['name']}”的当前保底数值异常，已停止导入。",
                "current_pity_unrecognized",
                f"当前保底：{current}",
            )

        warnings: list[str] = []
        warnings.append(
            f"鸣潮工坊总结页没有显示卡池日期范围；时间终点按截图识别时间估算（{now}）。"
        )
        if mode == "absent":
            warnings.append("没有识别到“抽卡总结 / 近期版本总结”切换栏；无法确认截图是否处于完整总结视图。")
        if not footer_seen:
            warnings.append("没有识别到鸣潮工坊页面底部说明，当前五星列表可能不完整；请确认截图已截到页面底部。")
        tab_labels = [
            str((l.get("_tab") or {}).get("label") or _compact(l.get("text") or ""))
            for l in row_tabs
        ]
        other_labels = [x for x in tab_labels if x and x != label]
        if other_labels or len(row_tabs) > 1:
            parts = [f"当前识别的是“{label}”页签（{len(cards)} 张五星，{total_pulls} 抽）"]
            top_bits = []
            if overview.get("total_pulls") is not None:
                top_bits.append(f"总抽卡数 {overview['total_pulls']} 抽")
            if overview.get("limited_five_stars") is not None and overview.get("standard_five_stars") is not None:
                top_bits.append(
                    f"限定五星 {overview['limited_five_stars']} 个 / 常驻五星 {overview['standard_five_stars']} 个"
                )
            if overview.get("five_stars") is not None:
                top_bits.append(f"五星共 {overview['five_stars']} 金")
            if top_bits:
                parts.append("顶部统计的是全部卡池（" + "，".join(top_bits) + "）")
            parts.append("武器 / 常驻等其他页签需要分别上传截图后才会补全")
            warnings.append("；".join(parts) + "。")

        if any(card.get("ambiguous") for card in cards):
            alternatives = sorted({name for card in cards for name in card.get("alternatives", [])})
            if alternatives:
                warnings.append(
                    f"卡池“{meta['name']}”含同图多角色素材（如漂泊者属性）：{' / '.join(alternatives)}。历史补充按通用名称记录。"
                )

        result = {
            "feature_code": feature_code,
            "feature_raw": feature_raw,
            "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
            "width": width,
            "height": int(img.shape[0]),
            "original_width": int(original_width),
            "original_height": int(original_height),
            "pools": [
                {
                    "pool_id": pid,
                    "name": meta["name"],
                    "title": label,
                    "start": None,
                    "end": now,
                    "date_text": "",
                    "compact": False,
                    "total_pulls": total_pulls,
                    "current_pity": current,
                    "cards": cards,
                    "total": len(cards),
                    "source_layout": "workshop_summary",
                    "date_estimated": True,
                    "tab_labels": [
                        str((l.get("_tab") or {}).get("label") or _compact(l.get("text") or ""))
                        for l in row_tabs
                    ],
                }
            ],
            "total_cards": len(cards),
            "warnings": warnings,
            "visual_groups": reference["groups"],
            "overview": overview,
            "layout": "workshop_summary",
            "view_mode": mode,
        }
        return result
