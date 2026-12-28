"""新版鸣潮工坊「抽卡总结」长截图解析。

新版页面把全部五星先按卡池分页签（角色唤取 / 武器唤取 / 常驻角色 / 常驻武器 /
联动角色 / 新手唤取 / 新手自选…），每个页签下用“已垫 N 抽”（当前垫抽为 0 时
可能省略）加一列五星卡片展示完整顺序。卡片使用 FormationRoleCard 立绘和官方
武器图标，不再使用旧版 Q 群面板的 RoleHead 头像。

这个模块只负责解析；不访问数据库。它复用旧版解析器的 OCR、SIFT 匹配与去重
辅助函数，但：
- 使用 FormationRoleCard 参考图集（角色）+ 武器图标参考集；
- 通过页签的黄色下划线识别当前页签；
- 通过左侧图标列和文字检测联合定位每一行，支持不同的截图高度与宽度；
- 没有日期范围，因此时间终点按截图识别时间估算（或调用方传入的时间）。
"""
from __future__ import annotations

import base64
import hashlib
import logging
import re
from datetime import datetime
from pathlib import Path

from .constants import POOLS, STANDARD_CHARACTER_NAMES, STANDARD_WEAPON_NAMES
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
    _manual_card_match,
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

# 武器页图标匹配：徽章模板经过轻度缩放/裁切后再与页面行区域做轮廓相关。
# 页面统一缩放到 720 宽，以下尺寸以 720 宽为准。
WEAPON_EDGE_TEMPLATE_CONFIGS = (
    (0.85, 50),
    (0.95, 55),
    (0.75, 45),
    (1.0, 55),
    (0.9, 50),
    (0.8, 45),
    (0.7, 45),
    (1.0, 45),
    (0.75, 50),
)
WEAPON_EDGE_MIN_SCORE = 0.25
WEAPON_EDGE_MIN_MARGIN = 0.025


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

    新版页面有两类容易踩坑的变化：
    - 页签栏可以横向滚动，截图里最左 / 最右的标签可能被裁掉一两个字；
    - 新手区从旧版单个“新手”拆成了“新手唤取 / 新手自选”等页签。

    因此这里先按完整 / 常见别名判断，再做只匹配唯一卡池的片段兜底；
    旧版只有“新手”时仍保留歧义标记，避免把合并池误分配到某一个小池。
    """
    s = _compact(text)
    if not s or len(s) > 20:
        return None
    if re.search(r"[0-9A-Za-z%]", s):
        return None
    if any(
        word in s
        for word in (
            "抽卡总结", "近期版本总结", "卡片显示", "共获得", "具体如下",
            "总抽卡数", "平均出金", "五星数", "限定五星", "常驻五星",
            "小保底", "每UP", "连UP", "连歪", "十连", "特征码", "欧皇",
            "欧气", "感恩唤取角色", "微信公众号", "关注", "鸣潮工坊", "已垫",
        )
    ):
        return None
    if not any(word in s for word in ("角色", "武器", "唤取", "调谐", "精准", "新手", "自选", "定向", "联动", "新旅", "忆旅", "常驻")) and not s.endswith(("角", "武")):
        return None

    def item(pid: int, *, ambiguous: bool = False, candidates: list[int] | None = None) -> dict:
        result = {"pool_id": int(pid), "label": s, "ambiguous": ambiguous}
        if candidates:
            result["candidates"] = candidates
        return result

    # 旧版合并页签：仍无法安全拆分，保留歧义并告诉调用方可能有哪些卡池。
    if s in {"新手", "新手池"}:
        return item(5, ambiguous=True, candidates=[5, 6, 7])

    # 完整页签 / 旧式长称呼。
    exact = {
        "角色唤取": 1,
        "角色活动唤取": 1,
        "角色活动": 1,
        "角色精准调谐": 1,
        "限定角色": 1,
        "武器唤取": 2,
        "武器活动唤取": 2,
        "武器活动": 2,
        "武器精准调谐": 2,
        "限定武器": 2,
        "常驻角色": 3,
        "角色常驻": 3,
        "角色常驻唤取": 3,
        "常驻武器": 4,
        "武器常驻": 4,
        "武器常驻唤取": 4,
        # 横向滚动后常见的裁切：常驻武器 → 注武器 / 驻武器。
        "注武器": 4,
        "驻武器": 4,
        "注角色": 3,
        "驻角色": 3,
        "新手唤取": 5,
        "万象新声": 5,
        "新手自选": 6,
        "新手自选唤取": 6,
        "感恩定向": 7,
        "感恩定向唤取": 7,
        "感恩唤取": 7,
        "新手自选唤取(感恩定向唤取)": 7,
        "新手自选唤取(感恩定向)": 7,
        "新旅角色": 8,
        "角色新旅": 8,
        "角色新旅唤取": 8,
        "新旅武器": 9,
        "武器新旅": 9,
        "武器新旅唤取": 9,
        "联动角色": 10,
        "角色联动": 10,
        "角色联动唤取": 10,
        "联动武器": 11,
        "武器联动": 11,
        "武器联动唤取": 11,
        "忆旅角色": 12,
        "角色忆旅": 12,
        "角色忆旅唤取": 12,
        "忆旅武器": 13,
        "武器忆旅": 13,
        "武器忆旅唤取": 13,
    }
    if s in exact:
        return item(exact[s])

    if "感恩" in s and ("定向" in s or "自选" in s):
        return item(7)

    canonical = (
        ("角色唤取", 1),
        ("角色活动唤取", 1),
        ("角色精准调谐", 1),
        ("武器唤取", 2),
        ("武器活动唤取", 2),
        ("武器精准调谐", 2),
        ("常驻角色", 3),
        ("角色常驻唤取", 3),
        ("常驻武器", 4),
        ("武器常驻唤取", 4),
        ("新手唤取", 5),
        ("万象新声", 5),
        ("新手自选", 6),
        ("新手自选唤取", 6),
        ("感恩定向", 7),
        ("感恩定向唤取", 7),
        ("新旅角色", 8),
        ("角色新旅唤取", 8),
        ("新旅武器", 9),
        ("武器新旅唤取", 9),
        ("联动角色", 10),
        ("角色联动唤取", 10),
        ("联动武器", 11),
        ("武器联动唤取", 11),
        ("忆旅角色", 12),
        ("角色忆旅唤取", 12),
        ("忆旅武器", 13),
        ("武器忆旅唤取", 13),
    )
    # 页签被裁切时，剩余片段通常仍能唯一确定一个标签。例如“联动角”
    # 只能匹配“联动角色”，“注武器”只能匹配“常驻武器”。
    if len(s) >= 3:
        pids = sorted({pid for label, pid in canonical if s in label or label in s})
        if len(pids) == 1:
            return item(pids[0])
        if len(pids) > 1:
            return item(pids[0], ambiguous=True, candidates=pids)

    # 兼容旧式长称呼和 OCR 漏字的通用兜底。
    # 只有“角色”“武器”两字时可能来自任一页签的横向裁切，不能猜成限定池。
    if s == "角色":
        return item(1, ambiguous=True, candidates=[1, 3, 8, 10, 12])
    if s == "武器":
        return item(2, ambiguous=True, candidates=[2, 4, 9, 11, 13])
    category = ""
    for word in ("常驻", "联动", "新旅", "忆旅", "新手", "感恩"):
        if word in s:
            category = word
            break
    char = ("角色" in s) or s.endswith("角")
    weapon = ("武器" in s) or s.endswith("武") or (s.endswith("枪") and "武" in s)
    if not char and not weapon:
        if "新手" in s and "自选" in s:
            return item(7 if "感恩" in s or "定向" in s else 6, ambiguous="感恩" not in s and "定向" not in s)
        if "新手" in s:
            return item(5, ambiguous=True, candidates=[5, 6, 7])
        return None

    if category == "感恩":
        base = 7
    elif category == "新手":
        if "自选" in s:
            base = 7 if ("感恩" in s or "定向" in s) else 6
        else:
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
        return item(7, ambiguous=True)
    if base in (5, 6):
        return item(base, ambiguous=True, candidates=[5, 6, 7])
    pid = base + (0 if char else 1)
    return item(pid)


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
    return _split_merged_icon_bands(bands)


def _split_merged_icon_bands(bands: list[dict]) -> list[dict]:
    """相邻两行的图标有时会粘连成一个高亮长条，需要再拆回两行。

    正常的角色图标高度比较一致；若某个亮带明显高于中位高度，按高度拆成
    若干行。仅依赖图标带几何，不依赖 OCR，避免因为某两行之间的暗缝不够黑
    而把两个角色合成一个。
    """
    if len(bands) < 3:
        return bands
    heights = sorted(int(band["y1"]) - int(band["y0"]) for band in bands)
    typical = heights[len(heights) // 2]
    if typical <= 0:
        return bands
    split: list[dict] = []
    for band in bands:
        height = int(band["y1"]) - int(band["y0"])
        if height <= typical * 1.5:
            split.append(band)
            continue
        parts = max(2, int(round(height / typical)))
        for part in range(parts):
            y0 = int(band["y0"]) + int(round(height * part / parts))
            y1 = int(band["y0"]) + int(round(height * (part + 1) / parts))
            if y1 - y0 < 8:
                continue
            item = dict(band)
            item.update({"y0": y0, "y1": y1, "cy": (y0 + y1) / 2})
            split.append(item)
    return split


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
    """给每一行填上抽数。返回 (current_pity, star_pities, row_texts)。

    鸣潮工坊在“已垫 0 抽”（或者当前没有垫抽）时不会显示第一行的“已垫 N 抽”
    占位行，列表直接从第一张五星开始。此时把 current_pity 记为 0，并把全部
    行都当作五星行，不能把第一张五星误当成当前垫抽。
    """
    # 先做一次主裁剪识别，再对失败的行补做多种裁剪/检测文本兜底。
    primary_crops = []
    all_crops = []
    for row in rows:
        crops = _row_crops(img, row, icon_x0, icon_x1, pitch)
        all_crops.append(crops)
        primary_crops.append(crops[0] if crops else None)
    primary_results = _text_rec(primary_crops)
    first_primary = _compact(primary_results[0][0]) if primary_results else ""
    first_row_text = _compact(rows[0].get("text") or "") if rows else ""
    has_current_row = "垫" in first_primary or "垫" in first_row_text
    values: list[tuple[int | None, str, float]] = []
    retry_indices: list[int] = []
    for idx, (text, score) in enumerate(primary_results):
        row = rows[idx]
        raw = _compact(text)
        if has_current_row and idx == 0:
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
        for idx, (text, score) in zip(retry_meta, retry_results):
            raw = _compact(text)
            if has_current_row and idx == 0:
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
            if has_current_row and idx == 0:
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
                    v = (
                        _parse_current_pity(t, hard)
                        if (has_current_row and idx == 0)
                        else _parse_star_count(t, line.get("score") or 0.0, hard)
                    )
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
    if has_current_row:
        if not values or values[0][0] is None:
            raise ScreenshotError(
                "没有识别到“已垫 N 抽”的当前保底，已停止导入。",
                "current_pity_unrecognized",
            )
        current = int(values[0][0])
        star_pities = [int(v[0]) for v in values[1:]]
    else:
        # 没有“已垫”占位行时，当前垫抽按 0 处理。
        current = 0
        star_pities = [int(v[0]) for v in values]
    return current, star_pities, values


# ------------------------------------------------------------ card recognition
def _pool_candidate_names(pid: int, kind: str) -> set[str] | None:
    """返回强制限定候选名的卡池集合，None 表示不限制。

    常驻角色池 / 新手角色池只会出现常驻五星角色；常驻武器池只会出现
    常驻五星武器。把这些卡池的候选集从全部五星缩小到卡池真实可能产出的
    集合，可以避免常驻武器被外形相近的限定武器以极小分差抢走匹配。
    """
    if kind == "character" and pid in {3, 5, 6, 7}:
        return set(STANDARD_CHARACTER_NAMES)
    if kind == "weapon" and pid == 4:
        return set(STANDARD_WEAPON_NAMES)
    return None


def _match_card_multiscale(
    patch,
    kind: str,
    reference: dict,
    allowed_names: set[str] | None = None,
) -> dict:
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
    if allowed_names is not None:
        refs = [r for r in refs if r.get("name") in allowed_names]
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


def _weapon_edge_templates(reference: dict) -> list[dict]:
    """构建武器图标的轮廓模板，并缓存到参考集对象上。"""
    cached = reference.get("_weapon_edge_templates")
    if cached is not None:
        return cached

    import cv2

    templates: list[dict] = []
    for icon in reference.get("weapon_icons") or []:
        gray = icon.get("gray")
        if gray is None or gray.size == 0:
            continue
        # 目录中的图标通常是 256x256；统一尺寸后中心裁剪，以适配页面上的放大裁切。
        if gray.shape[:2] != (256, 256):
            gray = cv2.resize(gray, (256, 256), interpolation=cv2.INTER_AREA)
        side = gray.shape[0]
        for frac, size in WEAPON_EDGE_TEMPLATE_CONFIGS:
            margin = int(round(side * (1.0 - frac) / 2.0))
            crop = gray[margin:side - margin, margin:side - margin]
            scaled = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)
            edge = cv2.Canny(scaled, 60, 140)
            templates.append(
                {
                    "name": icon["name"],
                    "id": str(icon.get("id") or ""),
                    "group": icon.get("group") or "",
                    "edge": edge,
                }
            )
    reference["_weapon_edge_templates"] = templates
    return templates


def _match_weapon_edge(
    target,
    reference: dict,
    allowed_names: set[str] | None = None,
) -> dict:
    """用轮廓模板匹配武器页的一张五星卡片。

    武器页的图标非常小，且会被页面放大裁切；只用 SIFT 时，相近色系/形状的
    武器容易互认。轮廓模板在同一组缩放/裁切候选上直接与当前行区域做相关，
    对这批三行/多行小卡片明显更稳定。

    allowed_names 用于常驻武器池：只在常驻五星武器中比较，避免限定武器
    在极小的分差下被误认成外观相近的常驻武器。
    """
    import cv2

    if target is None or target.size == 0 or target.shape[0] < 28 or target.shape[1] < 28:
        raise ScreenshotError("五星武器图像读取失败，无法识别名称。", "card_crop_invalid")
    templates = _weapon_edge_templates(reference)
    if not templates:
        raise ScreenshotError("五星武器图像没有匹配到任何武器。", "card_no_reference")
    target_edge = cv2.Canny(cv2.cvtColor(target, cv2.COLOR_BGR2GRAY), 60, 140)
    if not target_edge.any():
        raise ScreenshotError("五星武器图像过于模糊，无法识别名称。", "card_features_missing")

    best: dict[str, float] = {}
    for template in templates:
        if allowed_names is not None and template["name"] not in allowed_names:
            continue
        edge = template["edge"]
        if edge.shape[0] > target_edge.shape[0] or edge.shape[1] > target_edge.shape[1]:
            continue
        try:
            result = cv2.matchTemplate(target_edge, edge, cv2.TM_CCOEFF_NORMED)
        except cv2.error:
            continue
        _min_val, max_val, _min_loc, _max_loc = cv2.minMaxLoc(result)
        name = template["name"]
        if max_val > best.get(name, -1.0):
            best[name] = float(max_val)
    if not best:
        raise ScreenshotError("五星武器图像没有匹配到任何武器。", "card_no_reference")

    ranked = sorted(best.items(), key=lambda item: (-item[1], item[0]))
    top_name, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    if (
        top_score < WEAPON_EDGE_MIN_SCORE
        or top_score - second_score < WEAPON_EDGE_MIN_MARGIN
    ):
        raise ScreenshotError(
            "有一张五星武器无法可靠识别，为避免写入错误武器，已停止导入。",
            "card_unrecognized",
            f"轮廓匹配分数不足（{top_score:.3f}，次优 {second_score:.3f}）。",
        )

    entries = [icon for icon in reference.get("weapon_icons") or [] if icon.get("name") == top_name]
    ids = sorted({str(icon.get("id") or "") for icon in entries if icon.get("id")})
    display_id = ids[0] if len(ids) == 1 else ""
    entry = entries[0]
    return {
        "name": top_name,
        "resource_id": display_id,
        "visual_group": entry.get("group") or "",
        "alternatives": [],
        "ambiguous": len(ids) > 1,
        "image_score": int(round(top_score * 1000)),
        "image_margin": int(round((top_score - second_score) * 1000)),
        "reference_kind": "weapon",
    }


def _card_kind(pid: int) -> str:
    return str(POOLS[pid].get("kind") or "character")


def _review_crop_data_url(crop) -> str:
    """把待确认的卡片图标编码成 data URL，供前端弹窗展示。"""
    import cv2

    if crop is None or crop.size == 0:
        return ""
    try:
        enlarged = cv2.resize(crop, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        ok, buffer = cv2.imencode(".png", enlarged)
        if not ok:
            return ""
        return "data:image/png;base64," + base64.b64encode(buffer.tobytes()).decode("ascii")
    except Exception:  # noqa: BLE001
        return ""


def _match_cards(
    img,
    star_rows: list[dict],
    pid: int,
    reference: dict,
    icon_x0: int,
    icon_x1: int,
    pitch: float,
    *,
    pool_label: str = "",
    manual_cards: dict[str, str] | None = None,
    collect_unresolved: bool = False,
    unresolved_out: list[dict] | None = None,
) -> list[dict]:
    import cv2

    meta = POOLS[pid]
    kind = _card_kind(pid)
    kind_label = "武器" if kind == "weapon" else "角色"
    width = img.shape[1]
    cards = []
    slots: list[dict] = []
    allowed_names = _pool_candidate_names(pid, kind)
    manual_cards = manual_cards if isinstance(manual_cards, dict) else {}
    for ordinal, row in enumerate(star_rows, 1):
        y0 = int(row["y0"])
        y1 = int(row["y1"])
        cy = float(row.get("cy") or ((y0 + y1) / 2.0))
        if row.get("band") is None:
            icon_h = max(20, int(round(pitch * 0.85)))
            y0 = max(0, int(round(cy - icon_h / 2)))
            y1 = min(img.shape[0], y0 + icon_h)
        icon_crop = img[y0:y1, icon_x0:icon_x1]
        pity = int(row["pity"])
        key = f"{pid}:{ordinal}"
        manual_raw = manual_cards.get(key)
        manual_name = manual_raw.strip() if isinstance(manual_raw, str) else ""
        match: dict | None = None
        pending: dict | None = None
        if manual_name:
            try:
                match = _manual_card_match(manual_name, kind, reference)
            except ScreenshotError as exc:
                if exc.code == "manual_name_invalid":
                    raise ScreenshotError(
                        exc.message,
                        exc.code,
                        f"{pool_label or meta['name']} · 第 {ordinal} 个{kind_label}",
                    ) from exc
                raise
        else:
            try:
                if kind == "weapon" and reference.get("weapon_icons"):
                    # 轮廓匹配需要留出图标周围的背景和裁切余量，不能只截窄立柱。
                    left_pad = max(8, int(round(width * 20 / 720)))
                    right_pad = max(4, int(round(width * 10 / 720)))
                    half = max(20, int(round(max(pitch, 40.0) * 0.5)))
                    target = img[
                        max(0, int(round(cy)) - half):min(img.shape[0], int(round(cy)) + half),
                        max(0, icon_x0 - left_pad):min(width, icon_x1 + right_pad),
                    ]
                    if allowed_names is None:
                        match = _match_weapon_edge(target, reference)
                    else:
                        match = _match_weapon_edge(target, reference, allowed_names=allowed_names)
                else:
                    patch = img[y0:y1, icon_x0:icon_x1]
                    if allowed_names is None:
                        match = _match_card_multiscale(patch, kind, reference)
                    else:
                        match = _match_card_multiscale(patch, kind, reference, allowed_names=allowed_names)
            except ScreenshotError as exc:
                if not collect_unresolved or unresolved_out is None:
                    raise
                pending = {
                    "key": key,
                    "kind": kind,
                    "kind_label": kind_label,
                    "pool_id": pid,
                    "pool_title": pool_label or meta["name"],
                    "ordinal": ordinal,
                    "pity": pity,
                    "image": _review_crop_data_url(icon_crop),
                    "error_code": exc.code,
                    "error_detail": exc.detail or exc.message,
                }
        if match is not None:
            outcome, is_off, is_up = _outcome_for(pid, match["name"])
            card = _make_card(match, outcome, is_off, is_up, pity, float(row.get("count_confidence") or 0.0))
            card["count_confidence"] = float(row.get("count_confidence") or 0.0)
            cards.append(card)
            slots.append({"ordinal": ordinal, "pity": pity, "name": match["name"]})
        else:
            slots.append({"ordinal": ordinal, "pity": pity, "name": None, "pending": pending})

    if unresolved_out is not None:
        for position, slot in enumerate(slots):
            pending = slot.get("pending")
            if pending is None:
                continue
            before = next(
                (s for s in reversed(slots[:position]) if s.get("name")),
                None,
            )
            after = next(
                (s for s in slots[position + 1:] if s.get("name")),
                None,
            )
            before = (
                {"ordinal": before["ordinal"], "name": before["name"], "pity": before["pity"]}
                if before else None
            )
            after = (
                {"ordinal": after["ordinal"], "name": after["name"], "pity": after["pity"]}
                if after else None
            )
            if before and after:
                between = (
                    f"位于「{before['name']}」（{before['pity']} 抽）与"
                    f"「{after['name']}」（{after['pity']} 抽）之间"
                )
            elif before:
                between = f"位于「{before['name']}」（{before['pity']} 抽）之后，其后没有已识别的五星"
            elif after:
                between = f"位于「{after['name']}」（{after['pity']} 抽）之前，其前没有已识别的五星"
            else:
                between = "当前列表中没有其他已识别的五星可用于定位"
            pending["before"] = before
            pending["after"] = after
            pending["description"] = (
                f"{pending['pool_title']} · 第 {pending['ordinal']} 个{kind_label}"
                f"（{pending['pity']} 抽），{between}。"
            )
            unresolved_out.append(pending)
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
    *,
    manual_cards: dict[str, str] | None = None,
    collect_unresolved: bool = False,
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
            candidate_ids = mapping.get("candidates") or []
            candidate_names = " / ".join(
                str(POOLS[cid]["name"]) for cid in candidate_ids if cid in POOLS
            )
            detail = f"可能对应：{candidate_names}" if candidate_names else "页签可能合并了多个卡池。"
            raise ScreenshotError(
                f"鸣潮工坊的“{label}”页签无法自动分配到唯一的本地卡池，已停止导入。",
                "pool_tab_ambiguous",
                detail + " 请使用官方逐抽导入，或切换到明确的页签后重新截图。",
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
        # 列表第一行可能是“已垫 N 抽”占位行，也可能因为当前垫抽为 0 而直接省略。
        current, star_pities, row_values = _fill_row_pities(img, rows, hard, icon_x0, icon_x1, pitch)
        has_current_row = len(row_values) == len(star_pities) + 1
        star_rows = rows[1:] if has_current_row else rows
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
        unresolved: list[dict] = []
        cards = _match_cards(
            img,
            star_rows,
            pid,
            reference,
            icon_x0,
            icon_x1,
            pitch,
            pool_label=label,
            manual_cards=manual_cards,
            collect_unresolved=collect_unresolved,
            unresolved_out=unresolved,
        )
        _assign_order(cards)
        _attach_dates(cards, None, now)

        total_count = len(cards) + len(unresolved)
        total_pulls = int(sum(int(row.get("pity") or 0) for row in star_rows) + current)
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
        if not has_current_row:
            warnings.append(
                "没有出现“已垫 N 抽”占位行，已按当前垫抽 0 抽计入该页签总抽数；如实际有垫抽，请确认截图是否完整。"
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
            parts = [f"当前识别的是“{label}”页签（{total_count} 张五星，{total_pulls} 抽）"]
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
        if unresolved:
            warnings.append(
                f"识别到 {len(unresolved)} 张无法确定的五星，需要手动填写名称并核对后才会写入。"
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
                    "current_pity_row_present": has_current_row,
                    "cards": cards,
                    "total": total_count,
                    "source_layout": "workshop_summary",
                    "date_estimated": True,
                    "tab_labels": [
                        str((l.get("_tab") or {}).get("label") or _compact(l.get("text") or ""))
                        for l in row_tabs
                    ],
                }
            ],
            "total_cards": total_count,
            "warnings": warnings,
            "visual_groups": reference["groups"],
            "overview": overview,
            "layout": "workshop_summary",
            "view_mode": mode,
        }
        if unresolved:
            result["unresolved"] = unresolved
        return result
