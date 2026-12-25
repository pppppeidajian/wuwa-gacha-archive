"""鸣潮工坊 / Q 群机器人长截图解析与截图补充去重。

截图只包含五星历史、每张五星的抽数和顶部特征码，不包含单条五星的精确时间，
也没有三/四星记录。因此这里只生成“截图补充五星”数据，不伪装成逐抽记录。
"""
from __future__ import annotations

import base64
import hashlib
import logging
import math
import re
import threading
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .constants import POOLS, POOL_ALIASES, STANDARD_CHARACTER_NAMES

log = logging.getLogger("wuwa_archive.screenshot")

# 截图按 787px 宽排版时使用的固定几何。若图片宽度不同，先等比缩放到 787。
NORMAL_WIDTH = 787
HEADER_STRIP_X0 = 64
HEADER_STRIP_X1 = 77
HEADER_BRIGHTNESS = 30
HEADER_BLUE_GREEN = 10
HEADER_MIN_HEIGHT = 20
HEADER_MERGE_GAP = 12
HEADER_TITLE_CROP = (60, 5, 720, 75)       # x0, y0, x1, y1（相对面板顶部）
HEADER_DATE_CROP = (80, 55, 700, 92)
HEADER_STATS_CROP = (55, 85, 725, 160)      # x0, y0, x1, y1（相对面板顶部）
CARD_X0 = 78
CARD_COL_STEP = 106
CARD_ROW_STEP = 118
CARD_PANEL_TO_TOP = 189
CARD_WIDTH = 100
CARD_ICON_HEIGHT = 86
CARD_LABEL_Y0 = 88
CARD_LABEL_Y1 = 118
SIFT_MIN_MATCHES = 15
SIFT_MIN_MARGIN = 5

FEATURE_CROPS = (
    (250, 160, 750, 260),
    (200, 130, 780, 230),
    (200, 190, 780, 290),
    (180, 100, 780, 250),
)

# 卡池标题在前端/截图中常见的两种叫法都列出来。OCR 经常在标题末尾多带“已 X 抽未出金”。
TITLE_KEYWORDS = (
    ("感恩定向", 7),
    ("新手自选唤取", 6),
    ("新手唤取", 5),
    ("角色精准调谐", 1),
    ("武器精准调谐", 2),
    ("角色活动唤取", 1),
    ("武器活动唤取", 2),
    ("角色常驻调谐", 3),
    ("武器常驻调谐", 4),
    ("角色常驻唤取", 3),
    ("武器常驻唤取", 4),
    ("角色新旅唤取", 8),
    ("武器新旅唤取", 9),
    ("角色联动唤取", 10),
    ("武器联动唤取", 11),
    ("角色忆旅唤取", 12),
    ("武器忆旅唤取", 13),
)

_DATE_RE = re.compile(
    r"(?P<year>20\d{2})[-/.](?P<month>\d{1,2})[-/.](?P<day>\d{1,2})"
    r"[ T]?(?P<hour>\d{1,2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?"
)


class ScreenshotError(Exception):
    def __init__(self, message: str, code: str = "screenshot_error", detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.detail = detail or ""


# --------------------------------------------------------------------- OCR
_OCR_REC = None
_OCR_DET = None
_OCR_LOCK = threading.RLock()
_ENGINE_LOCK = threading.Lock()
_PARSE_LOCK = threading.RLock()
_REF_LOCK = threading.RLock()
_REF_CACHE: dict[str, dict] = {}


def _get_engine(detect: bool):
    """按需初始化 RapidOCR。识别与检测模型分开缓存，普通截图只加载识别模型。"""
    global _OCR_REC, _OCR_DET
    with _ENGINE_LOCK:
        try:
            if detect:
                if _OCR_DET is None:
                    from rapidocr_onnxruntime import RapidOCR
                    # 固定少量线程：默认把所有逻辑核都交给 ONNX，在小批量卡片裁剪上反而明显变慢。
                    _OCR_DET = RapidOCR(use_cls=False, intra_op_num_threads=4, inter_op_num_threads=1)
                return _OCR_DET
            if _OCR_REC is None:
                from rapidocr_onnxruntime import RapidOCR
                _OCR_REC = RapidOCR(
                    use_det=False,
                    use_cls=False,
                    intra_op_num_threads=4,
                    inter_op_num_threads=1,
                )
            return _OCR_REC
        except Exception as exc:  # noqa: BLE001
            raise ScreenshotError(
                "本地 OCR 组件初始化失败，请重新安装或升级到完整版本。",
                "ocr_dependency_missing",
                str(exc)[:300],
            ) from exc


def _text_rec(crops):
    if not crops:
        return []
    engine = _get_engine(False)
    with _OCR_LOCK:
        result, _ = engine.text_rec(list(crops))
    if not result:
        return [("", 0.0)] * len(crops)
    out = []
    for item in result:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            out.append((str(item[0] or ""), float(item[1] or 0.0)))
        else:
            out.append(("", 0.0))
    while len(out) < len(crops):
        out.append(("", 0.0))
    return out[: len(crops)]


def _text_detect(img):
    engine = _get_engine(True)
    with _OCR_LOCK:
        result, _ = engine(img)
    lines = []
    for item in result or []:
        try:
            box, text, score = item[0], item[1], item[2]
        except Exception:  # noqa: BLE001
            continue
        try:
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
        except Exception:  # noqa: BLE001
            continue
        lines.append(
            {
                "text": str(text or ""),
                "score": float(score or 0.0),
                "x0": min(xs),
                "y0": min(ys),
                "x1": max(xs),
                "y1": max(ys),
            }
        )
    return lines


# ----------------------------------------------------------------- helpers
def _nfkc(text) -> str:
    return unicodedata.normalize("NFKC", str(text or ""))


def _compact(text) -> str:
    return re.sub(r"\s+", "", _nfkc(text))


def _parse_dates(text: str) -> tuple[str | None, str | None]:
    """从 OCR 文本里提取日期时间；返回截图中的第一个和最后一个时间点。"""
    normalized = _nfkc(text)
    found: list[str] = []
    for m in _DATE_RE.finditer(normalized):
        try:
            dt = datetime(
                int(m.group("year")),
                int(m.group("month")),
                int(m.group("day")),
                int(m.group("hour")),
                int(m.group("minute")),
                int(m.group("second") or 0),
            )
        except ValueError:
            continue
        found.append(dt.strftime("%Y-%m-%d %H:%M:%S"))
    if not found:
        return None, None
    if len(found) == 1:
        return found[0], found[0]
    return found[0], found[-1]


def _pool_from_title(text: str) -> int | None:
    compact = _compact(text)
    if not compact:
        return None
    for keyword, pool_id in TITLE_KEYWORDS:
        if keyword in compact:
            return pool_id
    # 兜底：OCR 可能漏掉“角色/武器”前面的少量文字，但卡池后缀仍在。
    if "新手" in compact:
        if "感恩" in compact:
            return 7
        return 6 if "自选" in compact else 5
    kind = 1 if "角色" in compact else (2 if "武器" in compact else None)
    if kind is None:
        return None
    suffix_map = (
        (("精准",), 1),
        (("常驻",), 3),
        (("新旅",), 8),
        (("联动",), 10),
        (("忆旅",), 12),
    )
    for suffixes, base in suffix_map:
        if any(s in compact for s in suffixes):
            return base + (kind - 1)
    # 直接查程序内置别名，处理更少见的写法。
    for alias, pid in sorted(POOL_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if alias.isdigit() or len(alias) < 4:
            continue
        if alias in compact:
            return pid
    return None


def _extract_code_from_text(text: str) -> str | None:
    raw = _compact(text)
    if not raw:
        return None
    m = re.search(r"特征码[:：]?([0-9OoIl]{6,12})", raw)
    if not m:
        # 某些 OCR 会把冒号/空格吞掉；只在明确出现特征码字样时再找一遍纯数字。
        if "特征码" in raw or "特征" in raw:
            m = re.search(r"([0-9]{6,12})", raw)
    if not m:
        return None
    code = m.group(1)
    code = code.translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"}))
    return code if code.isdigit() else None


def _parse_count_text(text: str, confidence: float, hard_pity: int) -> int | None:
    raw = _compact(text)
    if not raw:
        return None
    # OCR 偶把 0/1 认成 O/o/I/l；先做保守纠正，再匹配“NN抽”。
    raw = raw.translate(str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1"}))
    m = re.search(r"(\d{1,2})抽", raw)
    if not m:
        m = re.search(r"^([0-9]{1,2})$", raw)
        if m and confidence < 0.6:
            m = None
    if not m:
        return None
    digits = m.group(1)
    if not digits.isdigit():
        return None
    value = int(digits)
    if value < 1 or value > int(hard_pity):
        return None
    return value


def _outcome_for(pool_id: int, name: str) -> tuple[str, bool, bool]:
    meta = POOLS[pool_id]
    if meta["has_5050"]:
        off = name in STANDARD_CHARACTER_NAMES
        if off:
            return "off_banner", True, False
        # 截图只显示“UP/未标记”，无法判断是小保底不歪还是大保底；
        # 用 screenshot_up 表达“截图上标为 UP”，不伪造大小保底结论。
        return "screenshot_up", False, True
    policy = meta["up_policy"]
    if policy == "weapon_up":
        return "up", False, True
    if policy == "selected":
        return "selected", False, True
    if policy == "standard":
        return "standard", False, False
    return "five_star", False, False


def _decode_image(image_bytes: bytes):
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
    if original_width != NORMAL_WIDTH:
        height = max(1, int(round(original_height * NORMAL_WIDTH / original_width)))
        img = cv2.resize(
            img,
            (NORMAL_WIDTH, height),
            interpolation=cv2.INTER_AREA if original_width > NORMAL_WIDTH else cv2.INTER_CUBIC,
        )
    return img, original_width, original_height


def _find_header_bands(img) -> list[tuple[int, int]]:
    import numpy as np

    strip = img[:, HEADER_STRIP_X0:HEADER_STRIP_X1, :]
    med = np.median(strip, axis=1).astype(float)
    brightness = med.mean(axis=1)
    blue_green = med[:, 0] - med[:, 1]
    mask = (brightness > HEADER_BRIGHTNESS) & (blue_green > HEADER_BLUE_GREEN)
    bands: list[tuple[int, int]] = []
    start: int | None = None
    for y, flag in enumerate(mask):
        if flag and start is None:
            start = y
        elif not flag and start is not None:
            if y - start > HEADER_MIN_HEIGHT:
                bands.append((start, y - 1))
            start = None
    if start is not None and len(mask) - start > HEADER_MIN_HEIGHT:
        bands.append((start, len(mask) - 1))
    merged: list[tuple[int, int]] = []
    for top, bottom in bands:
        if merged and top - merged[-1][1] <= HEADER_MERGE_GAP:
            merged[-1] = (merged[-1][0], bottom)
        else:
            merged.append((top, bottom))
    return merged


def _extract_feature_code(img) -> tuple[str, str]:
    crops = []
    height, width = img.shape[:2]
    for x0, y0, x1, y1 in FEATURE_CROPS:
        crops.append(img[max(0, y0):min(height, y1), max(0, x0):min(width, x1)])
    # 识别模型对整行文字足够准确；只有失败时才触发较慢的检测模型。
    for text, _score in _text_rec(crops):
        code = _extract_code_from_text(text)
        if code:
            return code, text
    lines = _text_detect(img[: min(height, 330), :])
    for line in lines:
        code = _extract_code_from_text(line["text"])
        if code:
            return code, line["text"]
    raise ScreenshotError(
        "没有识别到特征码。请使用包含顶部资料区的完整长截图（Q群机器人 / 鸣潮工坊）。",
        "feature_code_missing",
        "顶部区域未找到“特征码：…”或数字无法读取。",
    )


# ------------------------------------------------------------- card matching
def _icon_group_hash(processed_bgr) -> str:
    import cv2

    small = cv2.resize(processed_bgr, (64, 64))
    return hashlib.sha1(small.tobytes()).hexdigest()[:16]


def _load_reference_set(assets_dir: Path, character_source: str = "avatar") -> dict:
    """加载五星参考图。

    character_source="rolecard" 时，角色改用游戏内 FormationRoleCard 立绘参考，
    对应新版鸣潮工坊“抽卡总结”页的卡片样式；武器仍用官方武器图标。视觉组仍
    采用头像图的 hash，保证与旧版截图和官方记录去重时分组一致。
    """
    cache_key = f"{assets_dir.resolve()}|{character_source}"
    with _REF_LOCK:
        cached = _REF_CACHE.get(cache_key)
        if cached is not None:
            return cached

    try:
        import cv2
        import json
        import numpy as np
    except Exception as exc:  # noqa: BLE001
        raise ScreenshotError(
            "截图识别组件没有正确安装，请重新安装或升级到完整版本。",
            "ocr_dependency_missing",
            str(exc),
        ) from exc

    catalog_path = assets_dir / "data" / "catalog.json"
    if not catalog_path.is_file():
        raise ScreenshotError("缺少角色资料文件，无法识别截图中的五星卡片。", "catalog_missing", str(catalog_path))
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    sift = cv2.SIFT_create(nfeatures=250)
    refs_by_kind: dict[str, list[dict]] = {"character": [], "weapon": []}
    map_by_id: dict[str, str] = {}
    map_by_name: dict[str, str] = {}
    # 新版总结页的武器页脚注分辨率较低，只用 SIFT 容易把不同武器互相认错。
    # 这里保留武器图标的灰度原图，供总结页做轮廓模板匹配。
    weapon_icons: list[dict] = []
    # 手动确认时按正式名称回填资源图片：每个名称只保留图鉴中的第一个五星条目。
    manual_entries: dict[str, dict[str, dict]] = {"character": {}, "weapon": {}}

    for kind, catalog_key, kind_label in (
        ("character", "characters", "角色"),
        ("weapon", "weapons", "武器"),
    ):
        for item in catalog.get(catalog_key, []):
            if int(item.get("quality") or 0) != 5:
                continue
            rid = str(item.get("id") or "")
            icon_rel = str(item.get("icon") or "")
            icon_path = assets_dir / icon_rel
            if not icon_rel or not icon_path.is_file():
                log.warning("screenshot reference icon missing: %s (%s)", item.get("name"), icon_rel)
                continue
            try:
                # OpenCV 的 imread 在 Windows 上不能可靠打开含中文的路径，先读取字节再解码。
                image_bytes = np.fromfile(str(icon_path), dtype=np.uint8)
                raw = cv2.imdecode(image_bytes, cv2.IMREAD_UNCHANGED)
                if raw is None:
                    continue
                if raw.shape[2] == 4:
                    alpha = raw[:, :, 3]
                    bgr = raw[:, :, :3].copy()
                    bgr[alpha < 100] = (0, 0, 0)
                    processed = bgr
                else:
                    processed = raw.copy()
                group = _icon_group_hash(processed)
                variants = [processed]
                if character_source == "rolecard" and kind == "character" and rid:
                    card_path = assets_dir / "role_cards" / f"{rid}.webp"
                    if card_path.is_file():
                        card_raw = cv2.imdecode(
                            np.fromfile(str(card_path), dtype=np.uint8), cv2.IMREAD_UNCHANGED
                        )
                        if card_raw is not None:
                            if card_raw.shape[2] == 4:
                                alpha = card_raw[:, :, 3]
                                card_bgr = card_raw[:, :, :3].copy()
                                card_bgr[alpha < 100] = (0, 0, 0)
                                variants.append(card_bgr)
                            else:
                                variants.append(card_raw.copy())
                descriptors = []
                for variant in variants:
                    gray = cv2.cvtColor(variant, cv2.COLOR_BGR2GRAY)
                    _kp, des = sift.detectAndCompute(gray, None)
                    if des is not None and len(des):
                        descriptors.append(des)
                # 武器图标同时保留轮廓模板来源；即使 SIFT 提不出特征，轮廓仍可能识别。
                weapon_name = str(item.get("name") or "").strip()
                if kind == "weapon" and weapon_name:
                    weapon_icons.append(
                        {
                            "id": rid,
                            "name": weapon_name,
                            "group": group,
                            "gray": cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY),
                        }
                    )
                official_name = str(item.get("name") or "").strip()
                if official_name:
                    manual_entries[kind].setdefault(
                        official_name,
                        {"id": rid, "name": official_name, "group": group},
                    )
                if not descriptors:
                    continue
            except Exception as exc:  # noqa: BLE001
                log.warning("screenshot reference load failed: %s (%s)", item.get("name"), exc)
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            for des in descriptors:
                refs_by_kind[kind].append(
                    {
                        "id": rid,
                        "name": name,
                        "resource_type": kind_label,
                        "kind": kind,
                        "group": group,
                        "des": des,
                    }
                )
            if rid:
                map_by_id[rid] = group
            if name:
                map_by_name[name] = group

    # 有些武器在总结页会显示武器投影/外观变体的图标（例如带白色卡片的和光回唱），
    # 与图鉴默认图标不同。额外参考图按武器 ID 存放，但仍沿用本体名称与视觉组，
    # 这样不会把同一把武器拆成两个不同条目。
    variants_dir = assets_dir / "weapon_variants"
    if variants_dir.is_dir():
        variant_icons: list[dict] = []
        for base_icon in list(weapon_icons):
            rid = str(base_icon.get("id") or "")
            if not rid:
                continue
            candidates = [variants_dir / f"{rid}.webp"]
            candidates.extend(sorted(variants_dir.glob(f"{rid}_*.webp")))
            for variant_path in candidates:
                if not variant_path.is_file():
                    continue
                try:
                    raw = cv2.imdecode(
                        np.fromfile(str(variant_path), dtype=np.uint8), cv2.IMREAD_UNCHANGED
                    )
                    if raw is None:
                        continue
                    if raw.shape[2] == 4:
                        alpha = raw[:, :, 3]
                        processed = raw[:, :, :3].copy()
                        processed[alpha < 100] = (0, 0, 0)
                    else:
                        processed = raw.copy()
                    variant_icons.append(
                        {
                            "id": rid,
                            "name": base_icon["name"],
                            "group": base_icon["group"],
                            "gray": cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY),
                        }
                    )
                except Exception as exc:  # noqa: BLE001
                    log.warning(
                        "screenshot weapon variant load failed: %s (%s)",
                        base_icon.get("name"),
                        exc,
                    )
        weapon_icons.extend(variant_icons)

    if not refs_by_kind["character"] and not refs_by_kind["weapon"]:
        raise ScreenshotError("角色资料里没有可用的五星图标，无法识别截图。", "catalog_no_icons")
    result = {
        "refs": refs_by_kind,
        "sift": sift,
        "groups": {"by_id": map_by_id, "by_name": map_by_name},
        "character_source": character_source,
        "weapon_icons": weapon_icons,
        "manual": manual_entries,
    }
    with _REF_LOCK:
        _REF_CACHE[cache_key] = result
    return result


def _match_card(patch, kind: str, reference: dict) -> dict:
    """用局部特征匹配识别一张卡片，返回最高分视觉组及其候选名称。"""
    import cv2
    import numpy as np

    if patch is None or patch.size == 0 or patch.shape[0] < 24 or patch.shape[1] < 24:
        raise ScreenshotError("五星卡片图像读取失败，无法识别名称。", "card_crop_invalid")
    sift = reference["sift"]
    upscaled = cv2.resize(patch, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY)
    _kp, des1 = sift.detectAndCompute(gray, None)
    if des1 is None or not len(des1):
        raise ScreenshotError("五星卡片图像过于模糊，无法识别名称。", "card_features_missing")
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    group_scores: dict[str, int] = defaultdict(int)
    group_refs: dict[str, list[dict]] = defaultdict(list)
    for ref in reference["refs"].get(kind, []):
        des2 = ref.get("des")
        if des2 is None or not len(des2):
            continue
        try:
            matches = matcher.knnMatch(des2, des1, k=2)
        except cv2.error:
            continue
        good = [m for m, n in matches if m.distance < 0.75 * n.distance]
        group_scores[ref["group"]] = max(group_scores[ref["group"]], len(good))
        group_refs[ref["group"]].append(ref)
    if not group_scores:
        raise ScreenshotError("五星卡片图像没有匹配到任何角色或武器。", "card_no_reference")
    ranked = sorted(group_scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_group, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0
    if top_score < SIFT_MIN_MATCHES or top_score - second_score < SIFT_MIN_MARGIN:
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
        # 四个漂泊者属性用同一张头像，图标本身无法区分属性。
        display_name = "漂泊者"
        display_id = ""
    else:
        # 极少数同图多名称：把分数最高的参考图作为主名称，同时记录候选。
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


def _manual_card_match(name: str, kind: str, reference: dict) -> dict:
    """按用户填写的正式名称匹配五星图鉴素材。

    手动确认不是模糊搜索：必须能在五星图鉴中找到同名条目；匹配后用该条目的
    官方 ID/视觉组生成普通卡片，后续预览、去重与素材显示走原有流程。
    """
    target = _compact(name)
    kind_label = "武器" if kind == "weapon" else "角色"
    if not target:
        raise ScreenshotError("手动填写的五星名称不能为空。", "manual_name_invalid")
    entries = (reference.get("manual") or {}).get(kind, {})
    found = None
    for official_name, info in entries.items():
        if _compact(official_name) == target:
            found = info
            break
    if found is None:
        other_kind = "character" if kind == "weapon" else "weapon"
        other_label = "角色" if other_kind == "character" else "武器"
        other_entries = (reference.get("manual") or {}).get(other_kind, {})
        if any(_compact(official_name) == target for official_name in other_entries):
            message = f"「{name}」是五星{other_label}名称，不能用于{kind_label}卡片。"
        else:
            message = f"「{name}」不是官方五星{kind_label}名称，请从候选列表中选择正式名称。"
        raise ScreenshotError(message, "manual_name_invalid")
    return {
        "name": found["name"],
        "resource_id": str(found.get("id") or ""),
        "visual_group": found.get("group") or "",
        "alternatives": [],
        "ambiguous": False,
        "image_score": 0,
        "image_margin": 0,
        "reference_kind": kind,
        "manual": True,
    }


def _review_image_data_url(crop) -> str:
    """把待确认的卡片图像编码为 data URL，供审核弹窗显示。"""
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


# --------------------------------------------------------------- main parser
def _read_titles(img, bands, reference_unused=None):
    crops = [
        img[max(0, top + HEADER_TITLE_CROP[1]):min(img.shape[0], top + HEADER_TITLE_CROP[3]),
            HEADER_TITLE_CROP[0]:HEADER_TITLE_CROP[2]]
        for top, _bottom in bands
    ]
    texts = _text_rec(crops)
    return [text for text, _score in texts]


def _extract_totals(img, sections) -> dict[int, int | None]:
    """读取普通卡池面板中的“总抽数”。

    统计行与标签行使用固定版式，但字段数量会随卡池不同而变化，所以这里做一次
    小范围文字检测，再按“总抽数”标签与上方数字的横向位置配对，避免把小数、
    百分比或最多连歪误认为总抽数。
    """
    import numpy as np

    if not sections:
        return {}
    crops: list = []
    layout: list[tuple[int, int, int, int, int]] = []
    offset = 0
    gap = 6
    for sec in sections:
        top = int(sec["top"])
        y0 = max(0, top + HEADER_STATS_CROP[1])
        y1 = min(img.shape[0], top + HEADER_STATS_CROP[3])
        crop = img[y0:y1, HEADER_STATS_CROP[0]:HEADER_STATS_CROP[2]]
        if crop.size == 0:
            continue
        crops.append(crop)
        layout.append((int(sec["pool_id"]), offset, offset + int(crop.shape[0]), top))
        offset += int(crop.shape[0]) + gap

    totals: dict[int, int | None] = {}
    if not crops:
        return totals
    montage_parts = []
    for idx, crop in enumerate(crops):
        montage_parts.append(crop)
        if idx != len(crops) - 1:
            montage_parts.append(np.zeros((gap, crop.shape[1], 3), dtype=np.uint8))
    montage = np.vstack(montage_parts)
    lines = _text_detect(montage)

    for pool_id, y0, y1, _top in layout:
        local = [line for line in lines if y0 <= (line["y0"] + line["y1"]) / 2 < y1]
        if not local:
            totals[pool_id] = None
            continue
        label = None
        for line in local:
            text = _compact(line["text"]).replace("數", "数")
            if "总抽数" in text or "总抽數" in text:
                label = line
                break
        if label is None:
            totals[pool_id] = None
            continue
        label_cx = (label["x0"] + label["x1"]) / 2
        candidates = []
        for line in local:
            if not (line["y1"] <= label["y0"] + 1):
                continue
            text = _compact(line["text"]).replace(",", "").replace("，", "")
            if not re.fullmatch(r"\d+", text):
                continue
            # 总抽数总是位于“平均出金 / 平均UP”之后，一般紧贴标签上方；
            # 按横向中心距离与纵向距离排序，避免附近其他数字干扰。
            cx = (line["x0"] + line["x1"]) / 2
            dx = abs(cx - label_cx)
            dy = label["y0"] - line["y1"]
            candidates.append((dx, abs(dy), line, text))
        if not candidates:
            totals[pool_id] = None
            continue
        candidates.sort(key=lambda item: (item[0], item[1]))
        dx, dy, line, text = candidates[0]
        if dx > 95 or dy > 80:
            totals[pool_id] = None
            continue
        try:
            totals[pool_id] = int(text)
        except ValueError:
            totals[pool_id] = None
    return totals


def _fallback_title_detect(img, band) -> str:
    top, bottom = band
    y0 = max(0, top)
    y1 = min(img.shape[0], min(bottom, top + 95))
    crop = img[y0:y1, 60:720]
    for line in _text_detect(crop):
        if _pool_from_title(line["text"]):
            return line["text"]
    return ""


def _extract_normal_section(
    img,
    band,
    next_top,
    pool_id,
    date_start,
    date_end,
    reference,
    *,
    manual_cards: dict[str, str] | None = None,
    collect_unresolved: bool = False,
    unresolved_out: list[dict] | None = None,
):
    import cv2
    import numpy as np

    top, _bottom = band
    meta = POOLS[pool_id]
    hard = int(meta["hard_pity"])
    base_y = int(round(top + CARD_PANEL_TO_TOP))
    max_rows = int(max(0, math.floor((int(next_top) - base_y) / CARD_ROW_STEP)))
    # 极端长图里最多不需要处理这么多行；这里只是防止异常页面导致无界分配。
    max_rows = min(max_rows, 80)
    candidates = []
    label_crops = []
    content_scores = {}
    for row in range(max_rows):
        for col in range(6):
            x = CARD_X0 + CARD_COL_STEP * col
            y = int(round(base_y + CARD_ROW_STEP * row))
            cell = (row, col, x, y)
            candidates.append(cell)
            if y + CARD_LABEL_Y1 <= img.shape[0] and x + CARD_WIDTH <= img.shape[1]:
                label_crops.append(img[y + CARD_LABEL_Y0:y + CARD_LABEL_Y1, x:x + CARD_WIDTH])
            else:
                label_crops.append(np.zeros((10, CARD_WIDTH, 3), dtype=np.uint8))
            if y + CARD_ICON_HEIGHT <= img.shape[0] and x + CARD_WIDTH <= img.shape[1]:
                gray = cv2.cvtColor(img[y:y + CARD_ICON_HEIGHT, x:x + CARD_WIDTH], cv2.COLOR_BGR2GRAY)
                std = float(gray.std())
                bright = float((gray > 80).mean())
            else:
                std, bright = 0.0, 0.0
            content_scores[(row, col)] = (std, bright)

    label_results = _text_rec(label_crops)
    labels: dict[tuple[int, int], tuple[int | None, float, str]] = {}
    for cell, (text, score) in zip(candidates, label_results):
        labels[cell[:2]] = (_parse_count_text(text, score, hard), float(score), text)

    def retry_cell(cell) -> int | None:
        row, col, x, y = cell
        variants = []
        for y0, y1 in ((84, 118), (92, 122), (80, 114)):
            if y + y1 <= img.shape[0]:
                variants.append(img[y + y0:y + y1, x:x + CARD_WIDTH])
        if not variants:
            return None
        for text, score in _text_rec(variants):
            value = _parse_count_text(text, score, hard)
            if value:
                return value
        return None

    ordered: list[dict] = []
    for row in range(max_rows):
        row_has_missing = False
        for col in range(6):
            cell = (row, col, CARD_X0 + CARD_COL_STEP * col, int(round(base_y + CARD_ROW_STEP * row)))
            value, score, raw = labels.get(cell[:2], (None, 0.0, ""))
            std, bright = content_scores.get((row, col), (0.0, 0.0))
            if value is None:
                # OCR 有时会在数字上漏读；只有图像明显像一张已填充的卡片时才重试。
                if std > 12 and bright > 0.005:
                    value = retry_cell(cell)
                    score = max(score, 0.5)
                if value is None:
                    if std > 30 and bright > 0.10:
                        raise ScreenshotError(
                            f"卡池“{meta['name']}”中有一张五星的抽数无法识别，已停止导入，未写入任何数据。",
                            "pity_unrecognized",
                            f"截图 y={cell[3]} x={cell[2]}，识别文本：{raw!r}",
                        )
                    if row_has_missing:
                        continue
                    # 遇到空白单元格，按行优先顺序认为后面不再有卡片。
                    break
            if value is None:
                break
            row_has_missing = True
            ordered.append(
                {
                    "row": row,
                    "col": col,
                    "x": cell[2],
                    "y": cell[3],
                    "pity": int(value),
                    "count_confidence": float(score),
                }
            )
        if row_has_missing and not any(c["row"] == row for c in ordered):
            break

    cards: list[dict] = []
    slots: list[dict] = []
    kind = meta["kind"]
    kind_label = "武器" if kind == "weapon" else "角色"
    manual_cards = manual_cards if isinstance(manual_cards, dict) else {}
    for ordinal, item in enumerate(ordered, 1):
        x, y = item["x"], item["y"]
        patch = img[y:y + 100, x:x + 100]
        key = f"{pool_id}:{ordinal}"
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
                        f"{meta['name']} · 第 {ordinal} 个{kind_label}",
                    ) from exc
                raise
        else:
            try:
                match = _match_card(patch, kind, reference)
            except ScreenshotError as exc:
                if not collect_unresolved or unresolved_out is None:
                    raise
                pending = {
                    "key": key,
                    "kind": kind,
                    "kind_label": kind_label,
                    "pool_id": pool_id,
                    "pool_title": meta["name"],
                    "ordinal": ordinal,
                    "pity": int(item["pity"]),
                    "image": _review_image_data_url(patch),
                    "error_code": exc.code,
                    "error_detail": exc.detail or exc.message,
                }
        if match is not None:
            outcome, is_off, is_up = _outcome_for(pool_id, match["name"])
            cards.append(
                _make_card(
                    match,
                    outcome,
                    is_off,
                    is_up,
                    int(item["pity"]),
                    float(item["count_confidence"]),
                )
            )
            slots.append({"ordinal": ordinal, "name": match["name"], "pity": int(item["pity"])})
        else:
            # 审核期间保留占位卡片，让总抽数/保底计算仍把这张待确认五星算进去。
            # 服务端看到 unresolved 时不会写入；补全名称重解析后占位会被真实卡片替换。
            cards.append(
                {
                    "name": "",
                    "resource_id": "",
                    "quality": 5,
                    "resource_type": "角色" if kind == "character" else "武器",
                    "pity": int(item["pity"]),
                    "outcome": "pending",
                    "is_off_banner": False,
                    "is_up": False,
                    "image_score": 0,
                    "image_margin": 0,
                    "ambiguous": False,
                    "alternatives": [],
                    "visual_group": "",
                    "count_confidence": float(item["count_confidence"]),
                    "pending_review": True,
                    "review_key": key,
                }
            )
            slots.append({"ordinal": ordinal, "name": None, "pity": int(item["pity"]), "pending": pending})

    if unresolved_out is not None:
        for position, slot in enumerate(slots):
            pending = slot.get("pending")
            if pending is None:
                continue
            before = next((s for s in reversed(slots[:position]) if s.get("name")), None)
            after = next((s for s in slots[position + 1:] if s.get("name")), None)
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

    _assign_order(cards)
    return cards


def _compact_section(
    img,
    band,
    next_top,
    pool_id,
    reference,
    *,
    manual_cards: dict[str, str] | None = None,
    collect_unresolved: bool = False,
    unresolved_out: list[dict] | None = None,
):
    """处理新手自选/感恩定向这类只有一张小卡片的紧凑面板。

    先按已知版式做快速识别；版式不符时才触发较慢的完整检测。
    """
    import cv2
    import numpy as np

    top, bottom = band
    meta = POOLS[pool_id]
    hard = int(meta["hard_pity"])
    kind = meta["kind"]
    kind_label = "武器" if kind == "weapon" else "角色"
    key = f"{pool_id}:1"
    manual_cards = manual_cards if isinstance(manual_cards, dict) else {}
    manual_raw = manual_cards.get(key)
    manual_name = manual_raw.strip() if isinstance(manual_raw, str) else ""

    def resolve_manual() -> dict:
        try:
            return _manual_card_match(manual_name, kind, reference)
        except ScreenshotError as exc:
            if exc.code == "manual_name_invalid":
                raise ScreenshotError(
                    exc.message,
                    exc.code,
                    f"{meta['name']} · 第 1 个{kind_label}",
                ) from exc
            raise

    # 固定版式（鸣潮工坊当前长图）：日期在面板顶部偏下，小卡在上，抽数在小卡底部。
    date_crop = img[max(0, top + 75):min(img.shape[0], top + 115), 60:400]
    count_crop = img[max(0, top + 188):min(img.shape[0], top + 222), 100:220]
    recs = _text_rec([date_crop, count_crop])
    date_text = recs[0][0] if len(recs) > 0 else ""
    count_text = recs[1][0] if len(recs) > 1 else ""
    count_conf = recs[1][1] if len(recs) > 1 else 0.0
    count = _parse_count_text(count_text, count_conf, hard)
    start, end = _parse_dates(date_text)

    # 空卡池：日期位置会出现“暂未抽过卡”。
    if count is None and ("暂未" in _compact(date_text)):
        return [], start, end

    cards: list[dict] = []

    def add_pending(pity_value, crop, error, confidence):
        if unresolved_out is None:
            return [], start, end
        pending = {
            "key": key,
            "kind": kind,
            "kind_label": kind_label,
            "pool_id": pool_id,
            "pool_title": meta["name"],
            "ordinal": 1,
            "pity": int(pity_value),
            "image": _review_image_data_url(crop),
            "error_code": error.code if error is not None else "card_unrecognized",
            "error_detail": (error.detail or error.message) if error is not None else "",
        }
        pending["before"] = None
        pending["after"] = None
        pending["description"] = (
            f"{meta['name']} · 第 1 个{kind_label}（{int(pity_value)} 抽），"
            "该卡池只有这一张五星，无法用相邻卡片定位。"
        )
        unresolved_out.append(pending)
        cards.append(
            {
                "name": "",
                "resource_id": "",
                "quality": 5,
                "resource_type": "角色" if kind == "character" else "武器",
                "pity": int(pity_value),
                "outcome": "pending",
                "is_off_banner": False,
                "is_up": False,
                "image_score": 0,
                "image_margin": 0,
                "ambiguous": False,
                "alternatives": [],
                "visual_group": "",
                "count_confidence": float(confidence),
                "pending_review": True,
                "review_key": key,
            }
        )
        _assign_order(cards)
        return cards, start, end

    fixed_error: ScreenshotError | None = None
    icon_crop = img[max(0, top + 101):min(img.shape[0], top + 196), 95:min(img.shape[1], 215)]
    if count is not None:
        match = None
        if manual_name:
            match = resolve_manual()
        else:
            try:
                match = _match_card(icon_crop, kind, reference)
            except ScreenshotError as exc:
                fixed_error = exc
        if match is not None:
            outcome, is_off, is_up = _outcome_for(pool_id, match["name"])
            cards.append(_make_card(match, outcome, is_off, is_up, count, count_conf))
            _assign_order(cards)
            return cards, start, end

    # 固定版式没有拿到抽数/名称，或抽数缺失但看起来不是占位：用检测模型兜底。
    lines = _text_detect(img[max(0, top):min(img.shape[0], bottom + 1), 60:700])
    offset_x, offset_y = 60, top
    count_lines = []
    for line in lines:
        value = _parse_count_text(line["text"], line["score"], hard)
        if value is not None and re.fullmatch(r"\d{1,2}抽", _compact(line["text"])):
            count_lines.append((line, value))
    if not count_lines:
        if count is not None and fixed_error is not None and collect_unresolved:
            return add_pending(count, icon_crop, fixed_error, count_conf)
        return [], start, end

    # 检测到计数标签后，用其中心定位上方的小卡；只处理第一个（这些卡池最多一个五星）。
    label, value = count_lines[0]
    label_top = label["y0"] + offset_y
    center_x = (label["x0"] + label["x1"]) / 2 + offset_x
    x0 = max(0, int(round(center_x - 60)))
    x1 = min(img.shape[1], int(round(center_x + 60)))
    y0 = max(0, int(round(label_top - 100)))
    y1 = min(img.shape[0], int(round(label_top + 5)))
    patch = img[y0:y1, x0:x1]
    if not date_text:
        for line in lines:
            s, e = _parse_dates(line["text"])
            if s:
                start, end = s, e
                break
    match = None
    match_error: ScreenshotError | None = None
    if manual_name:
        match = resolve_manual()
    else:
        try:
            match = _match_card(patch, kind, reference)
        except ScreenshotError as exc:
            match_error = exc
    if match is None:
        if collect_unresolved:
            return add_pending(value, patch, match_error, label["score"])
        if match_error is not None:
            raise match_error
        raise ScreenshotError("五星卡片图像读取失败，无法识别名称。", "card_crop_invalid")
    outcome, is_off, is_up = _outcome_for(pool_id, match["name"])
    cards.append(_make_card(match, outcome, is_off, is_up, value, label["score"]))
    _assign_order(cards)
    return cards, start, end


def _make_card(match: dict, outcome: str, is_off: bool, is_up: bool, pity: int, confidence: float) -> dict:
    return {
        "name": match["name"],
        "resource_id": match["resource_id"],
        "quality": 5,
        "resource_type": "角色" if match["reference_kind"] == "character" else "武器",
        "pity": int(pity),
        "outcome": outcome,
        "is_off_banner": bool(is_off),
        "is_up": bool(is_up),
        "image_score": match["image_score"],
        "image_margin": match["image_margin"],
        "ambiguous": bool(match["ambiguous"]),
        "alternatives": match["alternatives"],
        "visual_group": match["visual_group"],
        "count_confidence": float(confidence),
    }


def _assign_order(cards: list[dict]) -> None:
    """按截图从旧到新分配顺序与累计抽数（cards 本身保持最新在前）。"""
    cumulative = 0
    for order, card in enumerate(reversed(cards), 1):
        cumulative += int(card["pity"])
        card["order_no"] = order
        card["cum_pulls"] = cumulative


def _attach_dates(cards: list[dict], start: str | None, end: str | None) -> None:
    for card in cards:
        card["pool_start"] = start
        card["pool_end"] = end


# ------------------------------------------------------------ public parser
def _parse_legacy_screenshot(
    image_bytes: bytes,
    assets_dir: str | Path,
    *,
    manual_cards: dict[str, str] | None = None,
    collect_unresolved: bool = False,
) -> dict:
    """解析一张完整长截图，返回纯 JSON 可序列化的结构。

    返回的 pools[].cards 按截图顺序（最新在前）。不访问数据库，也不做去重。
    """
    with _PARSE_LOCK:
        import cv2
        import numpy as np

        image_sha = hashlib.sha256(image_bytes).hexdigest()
        img, original_width, original_height = _decode_image(image_bytes)
        reference = _load_reference_set(Path(assets_dir))

        feature_code, feature_raw = _extract_feature_code(img)
        bands = _find_header_bands(img)
        if not bands:
            raise ScreenshotError(
                "没有找到卡池面板，请确认截图来自鸣潮工坊或 Q 群机器人生成的完整长图。",
                "layout_not_recognized",
            )
        titles = _read_titles(img, bands)
        mapped: list[dict] = []
        seen_pools: set[int] = set()
        unmapped_section_bands: list[tuple[int, int]] = []
        for idx, ((top, bottom), title_text) in enumerate(zip(bands, titles)):
            pool_id = _pool_from_title(title_text)
            if pool_id is None and top >= 250:
                # 识别失败时再用检测模型读标题，避免漏掉一个真实卡池。
                detected_text = _fallback_title_detect(img, (top, bottom))
                if detected_text:
                    pool_id = _pool_from_title(detected_text)
                    title_text = detected_text
            if pool_id is None:
                if top >= 250:
                    unmapped_section_bands.append((top, bottom))
                continue
            if pool_id in seen_pools:
                log.warning("screenshot has duplicate pool band for %s at y=%s", pool_id, top)
                continue
            seen_pools.add(pool_id)
            mapped.append(
                {
                    "band_index": idx,
                    "pool_id": pool_id,
                    "title": title_text.strip(),
                    "top": top,
                    "bottom": bottom,
                }
            )

        if unmapped_section_bands:
            detail = ", ".join(f"y={top}–{bottom}" for top, bottom in unmapped_section_bands)
            raise ScreenshotError(
                "截图中有卡池面板无法识别标题，为避免漏记已停止导入，未写入任何数据。",
                "section_title_unrecognized",
                detail,
            )
        if not mapped:
            raise ScreenshotError(
                "没有识别到鸣潮卡池（角色精准调谐 / 武器精准调谐等）。",
                "no_pools",
            )

        # 先对所有普通面板读取日期；紧凑面板后面单独处理。
        date_crops = []
        normal_mapped = []
        for sec in mapped:
            if POOLS[sec["pool_id"]].get("one_time"):
                continue
            normal_mapped.append(sec)
            top = sec["top"]
            date_crops.append(
                img[max(0, top + HEADER_DATE_CROP[1]):min(img.shape[0], top + HEADER_DATE_CROP[3]),
                    HEADER_DATE_CROP[0]:HEADER_DATE_CROP[2]]
            )
        date_texts = [text for text, _score in _text_rec(date_crops)]
        for sec, text in zip(normal_mapped, date_texts):
            sec["date_text"] = text
            sec["start"], sec["end"] = _parse_dates(text)
        totals_by_pool = _extract_totals(img, normal_mapped)

        pools_result: list[dict] = []
        warnings: list[str] = []
        unresolved: list[dict] = []
        for sec in mapped:
            idx = sec["band_index"]
            top, bottom = sec["top"], sec["bottom"]
            next_top = bands[idx + 1][0] if idx + 1 < len(bands) else img.shape[0]
            pid = sec["pool_id"]
            meta = POOLS[pid]
            hard = int(meta["hard_pity"])
            total_pulls: int | None = None
            current_pity: int | None = None
            if meta.get("one_time"):
                cards, start, end = _compact_section(
                    img,
                    (top, bottom),
                    next_top,
                    pid,
                    reference,
                    manual_cards=manual_cards,
                    collect_unresolved=collect_unresolved,
                    unresolved_out=unresolved,
                )
                date_text = ""
                total_pulls = sum(int(card.get("pity") or 0) for card in cards)
                current_pity = 0
            else:
                cards = _extract_normal_section(
                    img,
                    (top, bottom),
                    next_top,
                    pid,
                    sec.get("start"),
                    sec.get("end"),
                    reference,
                    manual_cards=manual_cards,
                    collect_unresolved=collect_unresolved,
                    unresolved_out=unresolved,
                )
                start, end = sec.get("start"), sec.get("end")
                date_text = sec.get("date_text", "")
                total_pulls = totals_by_pool.get(pid)
                pity_sum = sum(int(card.get("pity") or 0) for card in cards)
                if cards:
                    if total_pulls is None:
                        raise ScreenshotError(
                            f"卡池“{meta['name']}”的总抽数无法识别，已停止导入，未写入任何数据。",
                            "total_pulls_unrecognized",
                            f"截图面板 y={top}，识别到 {len(cards)} 张五星。",
                        )
                    current_pity = total_pulls - pity_sum
                    if current_pity < 0 or current_pity > hard:
                        raise ScreenshotError(
                            f"卡池“{meta['name']}”的总抽数与五星抽数不一致，已停止导入，未写入任何数据。",
                            "total_pulls_unrecognized",
                            f"总抽数 {total_pulls}，五星保底合计 {pity_sum}，当前保底推算为 {current_pity}。",
                        )
                else:
                    current_pity = 0 if total_pulls == 0 else None
            _attach_dates(cards, start, end)
            if cards and (not start or not end):
                warnings.append(f"卡池“{meta['name']}”的日期范围未完整识别；去重时不会按时间过滤本地记录。")
            if not cards and not meta.get("one_time"):
                # 普通面板确实可能是空的；不主动根据总览数据判断，避免误报。
                pass
            if any(card.get("ambiguous") for card in cards):
                alternatives = sorted({name for card in cards for name in card.get("alternatives", [])})
                if alternatives:
                    warnings.append(
                        f"卡池“{meta['name']}”含同图多角色素材（如漂泊者属性）："
                        f"{' / '.join(alternatives)}。历史补充按通用名称记录。"
                    )
            pools_result.append(
                {
                    "pool_id": pid,
                    "name": meta["name"],
                    "title": sec.get("title") or meta["name"],
                    "start": start,
                    "end": end,
                    "date_text": date_text,
                    "compact": bool(meta.get("one_time")),
                    "total_pulls": total_pulls,
                    "current_pity": current_pity,
                    "cards": cards,
                    "total": len(cards),
                }
            )

        total_cards = sum(pool["total"] for pool in pools_result)
        if total_cards == 0:
            raise ScreenshotError(
                "截图中没有识别到五星卡片。请确认上传的是完整五星历史长图。",
                "no_cards",
            )
        if unresolved:
            warnings.append(
                f"识别到 {len(unresolved)} 张无法确定的五星，需要手动填写名称并核对后才会写入。"
            )

        result = {
            "feature_code": feature_code,
            "feature_raw": feature_raw,
            "image_sha256": image_sha,
            "width": NORMAL_WIDTH,
            "height": int(img.shape[0]),
            "original_width": int(original_width),
            "original_height": int(original_height),
            "pools": pools_result,
            "total_cards": total_cards,
            "warnings": warnings,
            "visual_groups": reference["groups"],
        }
        if unresolved:
            result["unresolved"] = unresolved
        return result


# ------------------------------------------------------------ public parser
def parse_screenshot(
    image_bytes: bytes,
    assets_dir: str | Path,
    captured_at: str | None = None,
    *,
    manual_cards: dict[str, str] | None = None,
    collect_unresolved: bool = False,
) -> dict:
    """识别鸣潮工坊 / Q 群机器人截图。

    优先判断新版鸣潮工坊“抽卡总结”长截图；如果顶部没有新版页面标记，则先按
    旧版面板长图解析，失败时再尝试新版页签式截图。这样两代格式都能继续使用。
    """
    from .screenshot_workshop import is_workshop_summary_image, parse_workshop_summary

    if is_workshop_summary_image(image_bytes):
        return parse_workshop_summary(
            image_bytes,
            assets_dir,
            captured_at=captured_at,
            manual_cards=manual_cards,
            collect_unresolved=collect_unresolved,
        )
    try:
        return _parse_legacy_screenshot(
            image_bytes,
            assets_dir,
            manual_cards=manual_cards,
            collect_unresolved=collect_unresolved,
        )
    except ScreenshotError as legacy_exc:
        # 旧版解析器只有在版面结构对不上时才回退；真正识别到卡片但抽数/名称
        # 有误时不要静默改用另一种格式。
        if legacy_exc.code not in {
            "layout_not_recognized",
            "no_pools",
            "section_title_unrecognized",
            "feature_code_missing",
            "no_cards",
        }:
            raise
        legacy_error = legacy_exc
    try:
        return parse_workshop_summary(
            image_bytes,
            assets_dir,
            captured_at=captured_at,
            manual_cards=manual_cards,
            collect_unresolved=collect_unresolved,
        )
    except ScreenshotError as new_exc:
        if new_exc.code != "layout_not_recognized":
            raise
        raise legacy_error


# --------------------------------------------------------------- reconcile
def _card_visual_group(card: dict) -> str:
    group = str(card.get("visual_group") or "")
    if group:
        return group
    return "name:" + str(card.get("name") or "")


def _same_visual(s_card: dict, local_card: dict, visual_groups: dict) -> bool:
    s_group = s_card.get("visual_group") or ""
    l_id = str(local_card.get("resource_id") or "")
    l_name = str(local_card.get("name") or "")
    by_id = visual_groups.get("by_id") or {}
    by_name = visual_groups.get("by_name") or {}
    l_group = by_id.get(l_id) or by_name.get(l_name) or ""
    if s_group and l_group:
        if s_group == l_group:
            return True
    s_candidates = [s_card.get("name")] + list(s_card.get("alternatives") or [])
    if l_name and l_name in s_candidates:
        return True
    return s_group and l_group and s_group == l_group


def _match_official_sequence_pairs(
    pool_id: int,
    s_cards: list[dict],
    official_cards: list[dict],
    visual_groups: dict,
    screenshot_end: str | None,
) -> dict[int, dict]:
    """把截图五星序列与本地官方五星序列做保序对齐并返回对应关系。

    返回 {截图下标: 对应的本地官方五星记录}。本地最早一条五星的保底可能因
    官方 180 天窗口而从中间开始，计算值不可靠，因此只对最旧一条允许保底数
    不同；其余官方记录都要求名称（或视觉组）与保底数完全一致。
    """
    meta = POOLS[pool_id]
    fifty = bool(meta["has_5050"])
    local = list(official_cards or [])
    if screenshot_end:
        local = [r for r in local if str(r.get("time") or "") <= str(screenshot_end)]
    if not s_cards or not local:
        return {}

    def local_off(rec: dict) -> bool:
        return bool(rec.get("is_off_banner")) if fifty else False

    def s_off(card: dict) -> bool:
        return bool(card.get("is_off_banner")) if fifty else False

    n, m = len(s_cards), len(local)
    oldest_index = m - 1
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    # choice: 1=match, 2=skip S, 3=skip L
    choice = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best = dp[i - 1][j]
            c = 2
            if dp[i][j - 1] > best:
                best = dp[i][j - 1]
                c = 3
            sc = s_cards[i - 1]
            lc = local[j - 1]
            if _same_visual(sc, lc, visual_groups) and (not fifty or s_off(sc) == local_off(lc)):
                if int(sc.get("pity") or 0) == int(lc.get("pity") or 0):
                    value = dp[i - 1][j - 1] + 100
                    if value > best:
                        best = value
                        c = 1
                elif j - 1 == oldest_index:
                    value = dp[i - 1][j - 1] + 40
                    if value > best:
                        best = value
                        c = 1
            dp[i][j] = best
            choice[i][j] = c

    matched: dict[int, dict] = {}
    i, j = n, m
    while i > 0 and j > 0:
        c = choice[i][j]
        if c == 1:
            matched[i - 1] = local[j - 1]
            i -= 1
            j -= 1
        elif c == 2:
            i -= 1
        elif c == 3:
            j -= 1
        else:
            break
    return matched


def _match_official_sequence(
    pool_id: int,
    s_cards: list[dict],
    official_cards: list[dict],
    visual_groups: dict,
    screenshot_end: str | None,
) -> set[int]:
    """把截图五星序列与本地官方五星序列做保序对齐，返回与官方记录重复的截图下标。"""
    return set(
        _match_official_sequence_pairs(
            pool_id, s_cards, official_cards, visual_groups, screenshot_end
        ).keys()
    )


def _supplement_count_key(card: dict) -> tuple[str, int, bool]:
    return (
        _card_visual_group(card),
        int(card.get("pity") or 0),
        bool(card.get("is_off_banner")),
    )


def reconcile_screenshot(
    parsed: dict,
    official_by_pool: dict[int, list[dict]],
    supplements_by_pool: dict[int, list[dict]],
) -> dict:
    """根据本地官方记录与以往截图补充记录计算本次新增/重复。

    返回的结构用于导入预览；不修改任何数据。
    """
    visual_groups = parsed.get("visual_groups") or {}
    pools_out = []
    total_new = 0
    total_cards = 0
    total_official_dup = 0
    total_supplement_dup = 0
    warnings = list(parsed.get("warnings") or [])
    for pool in parsed.get("pools") or []:
        pid = int(pool["pool_id"])
        cards = list(pool.get("cards") or [])
        total_cards += len(cards)
        official_dups = _match_official_sequence(
            pid,
            cards,
            official_by_pool.get(pid) or [],
            visual_groups,
            pool.get("end"),
        )
        supp_counter = Counter(_supplement_count_key(item) for item in (supplements_by_pool.get(pid) or []))
        duplicate_supplement_idx: set[int] = set()
        for i, card in enumerate(cards):
            if i in official_dups:
                continue
            key = _supplement_count_key(card)
            if supp_counter.get(key):
                supp_counter[key] -= 1
                duplicate_supplement_idx.add(i)
        new_cards = []
        for i, card in enumerate(cards):
            if i in official_dups or i in duplicate_supplement_idx:
                continue
            new_cards.append(card)
        dup_official = len(official_dups)
        dup_supp = len(duplicate_supplement_idx)
        total_new += len(new_cards)
        total_official_dup += dup_official
        total_supplement_dup += dup_supp
        pools_out.append(
            {
                "pool_id": pid,
                "name": pool.get("name") or POOLS[pid]["name"],
                "title": pool.get("title") or POOLS[pid]["name"],
                "start": pool.get("start"),
                "end": pool.get("end"),
                "screenshot_total_pulls": pool.get("total_pulls"),
                "current_pity": pool.get("current_pity"),
                "total": len(cards),
                "new": len(new_cards),
                "duplicate_official": dup_official,
                "duplicate_screenshot": dup_supp,
                "duplicates": dup_official + dup_supp,
                "new_cards": new_cards,
            }
        )
    if total_cards and total_new == 0:
        warnings.append("本次识别到的五星在本地官方记录或以往截图补充中都已存在，没有需要新增的内容。")
    return {
        "pools": pools_out,
        "total_cards": total_cards,
        "new_count": total_new,
        "duplicate_count": total_official_dup + total_supplement_dup,
        "duplicate_official": total_official_dup,
        "duplicate_screenshot": total_supplement_dup,
        "warnings": warnings,
    }
