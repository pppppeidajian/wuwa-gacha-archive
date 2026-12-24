"""把完整截图快照并入五星历史与总抽数。

截图快照包含从卡池开始到截图时间的完整五星序列和总抽数；本地官方逐抽记录
可能只覆盖最近 180 天，但能提供精确记录，以及截图之后新抽到的记录。这里把
两者拼成一份“完整历史”送进现有统计逻辑：

- 五星序列 = 截图快照中的全部五星 + 截图结束时间之后的官方五星；
- 总抽数 / 当前保底 = 截图总抽数与截图当前保底，再继续计算之后的官方抽数；
- 四星 / 三星数量与四星保底仍只来自官方逐抽记录（截图没有这些信息）；
- 官方原始记录、截图补充记录都不会被修改或删除。

送进统计逻辑的记录中，截图中未记录的抽数用三星占位补齐，仅用于让现有逻辑
正确计算五星保底、总抽数和大小保底；四星/三星结果随后用官方逐抽统计覆盖。
"""
from __future__ import annotations

import logging

from .analytics import analyze_pool
from .constants import POOLS
from .screenshot import _match_official_sequence_pairs

log = logging.getLogger("wuwa_archive.screenshot_history")

_FILLER_NAME = "（截图未记录的三星）"


def _filler(pos: int, draw_order: int) -> dict:
    return {
        "name": _FILLER_NAME,
        "resource_id": "",
        "quality": 3,
        "resource_type": "",
        "count": 1,
        "time": "",
        "draw_order": draw_order,
        "id": 0,
        "history_source": "screenshot_filler",
    }


def _display_time(record: dict) -> str:
    return str(record.get("display_time") or record.get("time") or "")


def _align_snapshot_cards(pool: dict, cards: list[dict], end: str) -> dict[int, dict]:
    """返回 {截图下标: 对应官方五星}；仅用于给截图中的官方五星显示原时间。"""
    official = list(pool.get("five_star_records") or [])
    if not official:
        return {}
    try:
        return _match_official_sequence_pairs(
            int(pool["id"]), cards, official, {}, end
        )
    except Exception:  # noqa: BLE001
        log.exception("screenshot history: align official times failed for pool %s", pool.get("id"))
        return {}


def _refresh_group_times(stats: dict) -> None:
    """尽量用官方精确时间刷新角色/武器汇总的首次与最近时间。"""
    groups = stats.get("char_summary") or []
    if not groups:
        return
    by_name = {}
    for group in groups:
        key = str(group.get("name") or "未知")
        if key not in by_name:
            by_name[key] = group
    for cycle in stats.get("five_star_records") or []:
        group = by_name.get(str(cycle.get("name") or "未知"))
        ts = _display_time(cycle)
        if group is None or not ts:
            continue
        if not group.get("first_time") or ts < str(group.get("first_time")):
            group["first_time"] = ts
        if not group.get("last_time") or ts > str(group.get("last_time")):
            group["last_time"] = ts
    for key in (
        "luckiest_character",
        "unluckiest_character",
        "luckiest_weapon",
        "unluckiest_weapon",
        "most_off_banner_character",
    ):
        item = stats.get(key)
        if not isinstance(item, dict):
            continue
        group = by_name.get(str(item.get("name") or "未知"))
        if group is None:
            continue
        if group.get("first_time"):
            item["first_time"] = group["first_time"]
        if group.get("last_time"):
            item["last_time"] = group["last_time"]


def apply_screenshot_history(
    pool: dict,
    official_records: list[dict],
    snapshot: dict | None,
) -> dict:
    """返回带完整五星历史的卡池统计；无法安全合并时原样返回。"""
    if not snapshot or not snapshot.get("cards") or pool.get("screenshot_history"):
        return pool
    cards = list(snapshot.get("cards") or [])  # 最新在前
    end = str(snapshot.get("end") or "")
    try:
        total_pulls = int(snapshot.get("total_pulls"))
    except (TypeError, ValueError):
        return pool
    pool_id = int(pool["id"])
    hard = int(POOLS[pool_id]["hard_pity"])
    pity_sum = sum(int(card.get("pity") or 0) for card in cards)
    current_pity = total_pulls - pity_sum
    if not end or total_pulls <= 0 or not cards or current_pity < 0 or current_pity > hard:
        log.warning(
            "screenshot history: skip invalid snapshot for pool %s (total=%s, current=%s, end=%s)",
            pool_id,
            total_pulls,
            current_pity,
            end,
        )
        return pool

    post_records = [
        dict(rec)
        for rec in (official_records or [])
        if str(rec.get("time") or "") > end
    ]
    matching = _align_snapshot_cards(pool, cards, end)

    seq: list[dict] = []
    pos = 0

    def add(record: dict) -> None:
        nonlocal pos
        record["draw_order"] = -pos
        record.setdefault("time", "")
        record.setdefault("count", 1)
        record.setdefault("id", 0)
        seq.append(record)
        pos += 1

    for original_idx in range(len(cards) - 1, -1, -1):
        card = cards[original_idx]
        pity = int(card.get("pity") or 0)
        for _ in range(max(0, pity - 1)):
            add(_filler(pos, -pos))
        official_match = matching.get(original_idx)
        rec = {
            "name": str(card.get("name") or "未知"),
            "resource_id": str(card.get("resource_id") or ""),
            "quality": 5,
            "resource_type": str(card.get("resource_type") or ""),
            "time": "",
            "id": 0,
            "history_source": "screenshot",
            "screenshot_index": original_idx,
            "display_time": str(official_match.get("time") or "") if official_match else "",
            "official_match": bool(official_match),
            "ambiguous": bool(card.get("ambiguous")),
            "alternatives": list(card.get("alternatives") or []),
            "visual_group": str(card.get("visual_group") or ""),
        }
        add(rec)

    for _ in range(max(0, current_pity)):
        add(_filler(pos, -pos))

    for raw in post_records:
        rec = dict(raw)
        rec["history_source"] = "official"
        rec["display_time"] = str(rec.get("time") or "")
        seq.append(rec)

    stats = analyze_pool(pool_id, seq)

    # 检查完整历史是否至少覆盖本地官方数据，否则宁可不合并，避免把当前统计变小。
    official_five = int(pool.get("five_stars") or 0)
    if int(stats.get("total_pulls") or 0) < int(pool.get("total_pulls") or 0) or int(
        stats.get("five_stars") or 0
    ) < official_five:
        log.warning(
            "screenshot history: snapshot for pool %s is smaller than local history; skipped",
            pool_id,
        )
        return pool

    for cycle in stats.get("five_star_records") or []:
        source = "screenshot" if cycle.get("screenshot_index") is not None else "official"
        cycle["history_source"] = source
        cycle["display_time"] = str(cycle.get("display_time") or cycle.get("time") or "")
    _refresh_group_times(stats)

    # 截图没有四星/三星明细，相关字段继续沿用官方逐抽记录，并在元数据中标记口径。
    stats["four_stars"] = int(pool.get("four_stars") or 0)
    stats["three_stars"] = int(pool.get("three_stars") or 0)
    stats["four_star_pity"] = int(pool.get("four_star_pity") or 0)
    stats["remaining_four_star"] = int(pool.get("remaining_four_star") or 0)

    post_five = sum(1 for rec in post_records if int(rec.get("quality") or 0) == 5)
    first_time = str(snapshot.get("start") or pool.get("first_time") or stats.get("first_time") or "")
    last_time = end or str(pool.get("last_time") or stats.get("last_time") or "")
    if post_records:
        latest = max(str(rec.get("time") or "") for rec in post_records)
        if latest > last_time:
            last_time = latest
    stats["first_time"] = first_time or None
    stats["last_time"] = last_time or None

    history = {
        "start": snapshot.get("start"),
        "end": end,
        "total_pulls": total_pulls,
        "five_stars": len(cards),
        "current_pity": current_pity,
        "official_total_pulls": int(pool.get("total_pulls") or 0),
        "official_five_stars": official_five,
        "post_official_pulls": len(post_records),
        "post_official_five_stars": post_five,
        "source_name": str(snapshot.get("source_name") or ""),
        "imported_at": snapshot.get("imported_at"),
        "image_sha256": str(snapshot.get("image_sha256") or ""),
        "four_star_scope": "official",
    }
    stats["screenshot_history"] = history

    result = dict(pool)
    result.update(stats)
    return result
