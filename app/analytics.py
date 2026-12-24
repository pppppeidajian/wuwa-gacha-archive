"""纯函数统计逻辑：保底、大小保底、歪、中位数、平均每 UP 等。"""
from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict

from .constants import (
    POOL_ORDER,
    POOLS,
    STANDARD_CHARACTER_IDS,
    STANDARD_CHARACTER_NAMES,
    pool_public_meta,
)


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def record_identity(record: dict) -> str:
    """同一时间点内区分物品的键：优先 resourceId，其次名称。"""
    rid = str(record.get("resource_id") or record.get("resourceId") or "").strip()
    name = str(record.get("name") or "").strip()
    quality = _int(record.get("quality", record.get("qualityLevel")), 0)
    if rid and rid != "0":
        # resourceId 是游戏内唯一资源编号；即使名称因语言变化，也应视为同一物品。
        return f"id:{rid}"
    return f"name:{name}|q:{quality}"


def chronological_key(record: dict):
    # 官方接口按「新 -> 旧」返回；同一秒内 draw_order 越小越新。
    # 从旧到新计算时：时间升序，draw_order 降序，id 升序。
    return (
        str(record.get("time") or ""),
        -_int(record.get("draw_order", record.get("drawOrder")), 0),
        _int(record.get("id"), 0),
    )


def sort_chronological(records: list[dict]) -> list[dict]:
    return sorted(records, key=chronological_key)


def sort_newest_first(records: list[dict]) -> list[dict]:
    return list(reversed(sort_chronological(records)))


def is_standard_character(record: dict) -> bool:
    rid = str(record.get("resource_id") or record.get("resourceId") or "").strip()
    name = str(record.get("name") or "").strip()
    return rid in STANDARD_CHARACTER_IDS or name in STANDARD_CHARACTER_NAMES


def _normalize_quality(record: dict) -> int:
    return _int(record.get("quality", record.get("qualityLevel")), 0)


def _histogram(pities: list[int], hard_pity: int) -> list[dict]:
    if hard_pity <= 10:
        buckets = [(1, hard_pity)]
    else:
        buckets = [(i + 1, min(i + 10, hard_pity)) for i in range(0, hard_pity, 10)]
    counts = Counter()
    for pity in pities:
        if pity <= 0:
            continue
        for start, end in buckets:
            if start <= pity <= end or (pity > buckets[-1][1] and end == buckets[-1][1]):
                counts[(start, end)] += 1
                break
    label_end = "\u2013"
    return [
        {
            "start": start,
            "end": end,
            "label": f"{start}{label_end}{end}" if start != end else f"{start}",
            "count": counts[(start, end)],
        }
        for start, end in buckets
    ]


def _empty_analysis(pool_id: int) -> dict:
    meta = POOLS[pool_id]
    hard = int(meta["hard_pity"])
    fifty = bool(meta["has_5050"])
    return {
        "total_pulls": 0,
        "five_stars": 0,
        "four_stars": 0,
        "three_stars": 0,
        "up_count": None if not (fifty or meta["up_policy"] == "weapon_up") else 0,
        "off_banner_count": 0,
        "fifty_attempts": 0,
        "loss_rate": None,
        "avg_pulls_per_up": None,
        "avg_pity_5": None,
        "median_pity_5": None,
        "min_pity_5": None,
        "max_pity_5": None,
        "avg_total_per_five_star": None,
        "luckiest_character": None,
        "unluckiest_character": None,
        "luckiest_weapon": None,
        "unluckiest_weapon": None,
        "most_off_banner_character": None,
        "most_expensive_character": None,
        "current_pity": 0,
        "four_star_pity": 0,
        "remaining_four_star": 10,
        "remaining_next": hard,
        "remaining_small": hard,
        "remaining_big": (hard * 2) if fifty else None,
        "guaranteed": False,
        "guarantee_state": "none" if fifty else "not_applicable",
        "closed": False,
        "pity_histogram": _histogram([], hard),
        "five_star_records": [],
        "char_summary": [],
        "off_banner_summary": [],
        "first_time": None,
        "last_time": None,
    }


def analyze_pool(pool_id: int, records: list[dict] | None) -> dict:
    """计算单个卡池的全部统计。records 为原始记录（含 id / draw_order）。"""
    meta = POOLS[pool_id]
    hard = int(meta["hard_pity"])
    fifty = bool(meta["has_5050"])
    up_policy = meta["up_policy"]
    one_time = bool(meta.get("one_time", False))
    records = list(records or [])
    if not records:
        result = _empty_analysis(pool_id)
        result["four_star_pity"] = 0
        return result

    ordered = sort_chronological(records)
    counter = 0
    four_counter = 0
    guaranteed = False
    cycles: list[dict] = []

    four_count = 0
    three_count = 0
    five_count = 0

    for raw in ordered:
        rec = dict(raw)
        quality = _normalize_quality(rec)
        counter += 1
        four_counter += 1
        if quality >= 4:
            four_counter = 0
        if quality == 4:
            four_count += 1
        elif quality == 3:
            three_count += 1

        if quality != 5:
            continue

        five_count += 1
        rec["pity"] = counter
        if fifty:
            if guaranteed:
                outcome = "guaranteed_up"
                guaranteed = False
            elif is_standard_character(rec):
                outcome = "off_banner"
                guaranteed = True
            else:
                outcome = "up_win"
            rec["outcome"] = outcome
            rec["is_off_banner"] = outcome == "off_banner"
            rec["is_up"] = outcome != "off_banner"
            rec["is_guaranteed"] = outcome == "guaranteed_up"
            rec["is_fifty"] = outcome in ("up_win", "off_banner")
        else:
            if up_policy == "weapon_up":
                outcome = "up"
                rec["is_up"] = True
            elif up_policy == "selected":
                outcome = "selected"
                rec["is_up"] = True
            elif up_policy == "standard":
                outcome = "standard"
                rec["is_up"] = False
            else:
                outcome = "five_star"
                rec["is_up"] = False
            rec["outcome"] = outcome
            rec["is_off_banner"] = False
            rec["is_guaranteed"] = False
            rec["is_fifty"] = False
        cycles.append(rec)
        counter = 0

    # 角色池：把一次歪到常驻的抽数计入随后保底得到的 UP 角色。
    # 例如 80 抽歪常驻 + 80 抽大保底得到目标角色，则这份 UP 的花费是 160 抽。
    # 抽卡记录只包含最终获得的角色，不包含当时的抽取目标，因此把歪出后的
    # 保底 UP 视为这次歪出的归属目标。武器池没有歪机制，花费就是自身保底抽数。
    for idx, cycle in enumerate(cycles):
        cost = int(cycle["pity"])
        attributed_loss = 0
        if (
            fifty
            and cycle.get("outcome") == "guaranteed_up"
            and idx > 0
            and cycles[idx - 1].get("outcome") == "off_banner"
        ):
            attributed_loss = int(cycles[idx - 1]["pity"])
            cost += attributed_loss
        cycle["cost"] = cost
        cycle["attributed_loss"] = attributed_loss

    total_pulls = len(ordered)
    current_pity = counter
    closed = bool(one_time and five_count > 0)

    pities = [int(c["pity"]) for c in cycles]
    off_cycles = [c for c in cycles if c["is_off_banner"]]
    fifty_cycles = [c for c in cycles if c["is_fifty"]]

    up_count: int | None
    if fifty:
        up_count = sum(1 for c in cycles if c["is_up"])
        avg_pulls_per_up = (total_pulls / up_count) if up_count else None
    elif up_policy == "weapon_up":
        up_count = five_count
        avg_pulls_per_up = (total_pulls / up_count) if up_count else None
    else:
        up_count = None
        avg_pulls_per_up = None

    loss_rate = (len(off_cycles) / len(fifty_cycles)) if (fifty and fifty_cycles) else None

    if closed:
        remaining_next = 0
        remaining_small = 0
        remaining_big = None
        guarantee_state = "closed"
        guaranteed_display = False
        four_counter_display = 0
        remaining_four_star = 0
    else:
        remaining_next = max(0, hard - current_pity)
        remaining_small = remaining_next
        remaining_big = (remaining_small if guaranteed else remaining_small + hard) if fifty else None
        guarantee_state = ("guaranteed" if guaranteed else "none") if fifty else "not_applicable"
        guaranteed_display = guaranteed
        four_counter_display = four_counter
        remaining_four_star = max(0, 10 - four_counter)

    # 从旧到新编号，最新在前输出
    for idx, cycle in enumerate(cycles, 1):
        cycle["order_no"] = idx
    five_star_records = list(reversed(cycles))

    # 按角色 / 武器聚合
    groups: dict[str, dict] = {}
    for cycle in cycles:
        name = str(cycle.get("name") or "未知")
        group = groups.get(name)
        if group is None:
            group = {
                "name": name,
                "resource_id": str(cycle.get("resource_id") or ""),
                "quality": 5,
                "resource_type": str(cycle.get("resource_type") or ""),
                "count": 0,
                "total_pity": 0,
                "total_cost": 0,
                "lost_pulls": 0,
                "min_pity": None,
                "max_pity": None,
                "off_banner_count": 0,
                "up_count": 0,
                "first_time": cycle.get("time"),
                "last_time": cycle.get("time"),
                "first_outcome": cycle.get("outcome"),
            }
            groups[name] = group
        group["count"] += 1
        group["total_pity"] += int(cycle["pity"])
        group["total_cost"] += int(cycle.get("cost", cycle["pity"]))
        group["lost_pulls"] += int(cycle.get("attributed_loss") or 0)
        group["min_pity"] = int(cycle["pity"]) if group["min_pity"] is None else min(group["min_pity"], int(cycle["pity"]))
        group["max_pity"] = int(cycle["pity"]) if group["max_pity"] is None else max(group["max_pity"], int(cycle["pity"]))
        if cycle["is_off_banner"]:
            group["off_banner_count"] += 1
        if cycle.get("is_up"):
            group["up_count"] += 1
        if cycle.get("time"):
            if not group["first_time"] or str(cycle["time"]) < str(group["first_time"]):
                group["first_time"] = cycle["time"]
            if not group["last_time"] or str(cycle["time"]) > str(group["last_time"]):
                group["last_time"] = cycle["time"]

    char_summary = []
    for group in groups.values():
        group["avg_pity"] = round(group["total_pity"] / group["count"], 2) if group["count"] else None
        group["avg_cost"] = round(group["total_cost"] / group["count"], 2) if group["count"] else None
        char_summary.append(group)
    char_summary.sort(key=lambda g: (-g["count"], -(g["avg_pity"] or 0), g["name"]))

    off_counter = Counter(str(c.get("name") or "未知") for c in off_cycles)
    off_banner_summary = [{"name": name, "count": count} for name, count in off_counter.most_common()]

    # 欧非统计：
    # - 最欧 / 最非角色只统计限定角色池（up_policy=fifty）中的 UP 角色，不含歪出的常驻五星；
    #   同一角色的所有出货抽数相加后比较。
    # - 最欧 / 最非武器的口径相同，只统计限定武器池（up_policy=weapon_up）。
    luckiest_character = None
    unluckiest_character = None
    luckiest_weapon = None
    unluckiest_weapon = None
    most_off_banner_character = None
    most_expensive_character = None

    def _luck_payload(group: dict) -> dict:
        outcome = group.get("first_outcome")
        if group["off_banner_count"] > 0:
            outcome = "off_banner"
        elif group["up_count"] > 0:
            outcome = "up"
        total_cost = int(group.get("total_cost", group["total_pity"]))
        copies = int(group["count"])
        avg_cost = round(total_cost / copies, 2) if copies else None
        return {
            "name": str(group.get("name") or "未知"),
            "resource_id": str(group.get("resource_id") or ""),
            "resource_type": str(group.get("resource_type") or "角色"),
            "quality": 5,
            # cumulative_pulls / avg_pity 保持为对外展示值：包含为获得该角色
            # 所消耗的歪常驻与大保底抽数；武器池没有歪机制，数值不变。
            "cumulative_pulls": total_cost,
            "total_cost": total_cost,
            "copies": copies,
            "avg_pity": avg_cost,
            "avg_cost": avg_cost,
            # 保留不含歪常驻的原始五星平均，便于核对和后续统计。
            "direct_total_pity": int(group["total_pity"]),
            "direct_avg_pity": group.get("avg_pity"),
            "lost_pulls": int(group.get("lost_pulls") or 0),
            "min_pity": group.get("min_pity"),
            "max_pity": group.get("max_pity"),
            "first_time": group.get("first_time"),
            "last_time": group.get("last_time"),
            "off_banner_count": int(group.get("off_banner_count") or 0),
            "up_count": int(group.get("up_count") or 0),
            "outcome": outcome,
            "is_off_banner": bool(group.get("off_banner_count")),
            "is_up": bool(group.get("up_count")),
        }

    def _cost_key(group: dict) -> tuple[float, int]:
        # 最非 / 最欧按「同名角色每个 UP 的平均花费」比较；并列时再比较累计花费，
        # 仍并列则保留首次出货更早的那一项（由 Python 稳定的 min/max 行为保证）。
        count = int(group.get("count") or 0)
        total_cost = int(group.get("total_cost", group.get("total_pity", 0)))
        return (total_cost / count if count else float("inf"), total_cost)

    if meta["kind"] == "character" and meta.get("up_policy") == "fifty":
        limited_character_groups = [
            g for g in groups.values()
            if g["count"] > 0 and g["off_banner_count"] == 0 and g["up_count"] == g["count"]
        ]
        if limited_character_groups:
            luckiest_character = _luck_payload(min(limited_character_groups, key=_cost_key))
            unluckiest_character = _luck_payload(max(limited_character_groups, key=_cost_key))
            # 新统计：花费总抽数最多的角色（同名角色全部获得的累计花费，包含歪常驻与大保底）。
            most_expensive_character = _luck_payload(
                max(limited_character_groups, key=lambda g: (int(g["total_cost"]), int(g["count"])))
            )

    if meta["kind"] == "weapon" and meta.get("up_policy") == "weapon_up":
        weapon_groups = [g for g in groups.values() if g["count"] > 0]
        if weapon_groups:
            # 同名武器按每个 UP（每把）的平均花费比较；并列时比较累计花费。
            luckiest_weapon = _luck_payload(min(weapon_groups, key=_cost_key))
            unluckiest_weapon = _luck_payload(max(weapon_groups, key=_cost_key))

    # 歪得最多的常驻角色：只统计本池歪出的常驻五星，按次数排序；次数并列取较早歪到的。
    if off_cycles:
        off_by_name: dict[str, dict] = {}
        for cycle in off_cycles:
            name = str(cycle.get("name") or "未知")
            group = off_by_name.get(name)
            if group is None:
                group = {
                    "name": name,
                    "resource_id": str(cycle.get("resource_id") or ""),
                    "resource_type": str(cycle.get("resource_type") or "角色"),
                    "count": 0,
                    "total_pity": 0,
                    "first_time": cycle.get("time"),
                    "last_time": cycle.get("time"),
                }
                off_by_name[name] = group
            group["count"] += 1
            group["total_pity"] += int(cycle["pity"])
            if cycle.get("time"):
                if not group["first_time"] or str(cycle["time"]) < str(group["first_time"]):
                    group["first_time"] = cycle["time"]
                if not group["last_time"] or str(cycle["time"]) > str(group["last_time"]):
                    group["last_time"] = cycle["time"]
        top_off = None
        for group in off_by_name.values():
            if top_off is None or group["count"] > top_off["count"]:
                top_off = group
        if top_off is not None:
            most_off_banner_character = {
                "name": top_off["name"],
                "resource_id": top_off["resource_id"],
                "resource_type": top_off["resource_type"],
                "quality": 5,
                "count": int(top_off["count"]),
                "copies": int(top_off["count"]),
                "cumulative_pulls": int(top_off["total_pity"]),
                "avg_pity": round(top_off["total_pity"] / top_off["count"], 2) if top_off["count"] else None,
                "first_time": top_off["first_time"],
                "last_time": top_off["last_time"],
                "outcome": "off_banner",
                "is_off_banner": True,
            }

    return {
        "total_pulls": total_pulls,
        "five_stars": five_count,
        "four_stars": four_count,
        "three_stars": three_count,
        "up_count": up_count,
        "off_banner_count": len(off_cycles),
        "fifty_attempts": len(fifty_cycles),
        "loss_rate": loss_rate,
        "avg_pulls_per_up": avg_pulls_per_up,
        "avg_pity_5": round(statistics.fmean(pities), 2) if pities else None,
        "median_pity_5": round(float(statistics.median(pities)), 2) if pities else None,
        "min_pity_5": min(pities) if pities else None,
        "max_pity_5": max(pities) if pities else None,
        "avg_total_per_five_star": round(total_pulls / five_count, 2) if five_count else None,
        "luckiest_character": luckiest_character,
        "unluckiest_character": unluckiest_character,
        "luckiest_weapon": luckiest_weapon,
        "unluckiest_weapon": unluckiest_weapon,
        "most_off_banner_character": most_off_banner_character,
        "most_expensive_character": most_expensive_character,
        "current_pity": 0 if closed else current_pity,
        "four_star_pity": four_counter_display,
        "remaining_four_star": remaining_four_star,
        "remaining_next": remaining_next,
        "remaining_small": remaining_small,
        "remaining_big": remaining_big,
        "guaranteed": guaranteed_display,
        "guarantee_state": guarantee_state,
        "closed": closed,
        "pity_histogram": _histogram(pities, hard),
        "five_star_records": five_star_records,
        "char_summary": char_summary,
        "off_banner_summary": off_banner_summary,
        "first_time": ordered[0].get("time"),
        "last_time": ordered[-1].get("time"),
    }


def analyze_all(records_by_pool: dict[int, list[dict]]) -> list[dict]:
    """返回按固定顺序排列的卡池统计列表（包含空卡池）。"""
    result = []
    for pool_id in POOL_ORDER:
        meta = pool_public_meta(pool_id)
        stats = analyze_pool(pool_id, records_by_pool.get(pool_id, []))
        pool = dict(meta)
        pool.update(stats)
        result.append(pool)
    return result


def build_overall(pools: list[dict]) -> dict:
    by_id = {p["id"]: p for p in pools}
    total_pulls = sum(p["total_pulls"] for p in pools)
    total_five = sum(p["five_stars"] for p in pools)
    total_four = sum(p["four_stars"] for p in pools)
    character_pulls = sum(p["total_pulls"] for p in pools if p["kind"] == "character")
    weapon_pulls = sum(p["total_pulls"] for p in pools if p["kind"] == "weapon")
    up_count = sum(p["up_count"] or 0 for p in pools if p["has_5050"])
    off_count = sum(p["off_banner_count"] for p in pools if p["has_5050"])
    attempts = sum(p["fifty_attempts"] for p in pools if p["has_5050"])
    limited_char = by_id.get(1, {})
    limited_weapon = by_id.get(2, {})
    off_by_character = Counter()
    for pool in pools:
        if not pool["has_5050"]:
            continue
        for cycle in pool.get("five_star_records", []):
            if cycle.get("is_off_banner"):
                off_by_character[str(cycle.get("name") or "未知")] += 1
    limited_char_off = limited_char.get("off_banner_count", 0)
    return {
        "total_pulls": total_pulls,
        "five_stars": total_five,
        "four_stars": total_four,
        "character_pulls": character_pulls,
        "weapon_pulls": weapon_pulls,
        "up_count_all_fifty": up_count,
        "off_banner_count_all_fifty": off_count,
        "off_banner_total": off_count,
        "off_banner_limited_character": limited_char_off,
        "off_banner_other": max(0, off_count - limited_char_off),
        "off_banner_character_counts": [
            {"name": name, "count": count} for name, count in off_by_character.most_common()
        ],
        "fifty_attempts_all": attempts,
        "loss_rate_all": (off_count / attempts) if attempts else None,
        "limited_character": {
            "total_pulls": limited_char.get("total_pulls", 0),
            "five_stars": limited_char.get("five_stars", 0),
            "up_count": limited_char.get("up_count") or 0,
            "off_banner_count": limited_char.get("off_banner_count", 0),
            "loss_rate": limited_char.get("loss_rate"),
            "avg_pulls_per_up": limited_char.get("avg_pulls_per_up"),
            "median_pity_5": limited_char.get("median_pity_5"),
            "avg_pity_5": limited_char.get("avg_pity_5"),
            "avg_total_per_five_star": limited_char.get("avg_total_per_five_star"),
            "luckiest_character": limited_char.get("luckiest_character"),
            "unluckiest_character": limited_char.get("unluckiest_character"),
            "most_off_banner_character": limited_char.get("most_off_banner_character"),
            "most_expensive_character": limited_char.get("most_expensive_character"),
            "current_pity": limited_char.get("current_pity", 0),
            "remaining_small": limited_char.get("remaining_small", 80),
            "remaining_big": limited_char.get("remaining_big", 160),
            "guaranteed": limited_char.get("guaranteed", False),
            "guarantee_state": limited_char.get("guarantee_state", "none"),
        },
        "limited_weapon": {
            "total_pulls": limited_weapon.get("total_pulls", 0),
            "five_stars": limited_weapon.get("five_stars", 0),
            "median_pity_5": limited_weapon.get("median_pity_5"),
            "avg_pity_5": limited_weapon.get("avg_pity_5"),
            "avg_total_per_five_star": limited_weapon.get("avg_total_per_five_star"),
            "luckiest_weapon": limited_weapon.get("luckiest_weapon"),
            "unluckiest_weapon": limited_weapon.get("unluckiest_weapon"),
            "current_pity": limited_weapon.get("current_pity", 0),
            "remaining_next": limited_weapon.get("remaining_next", 80),
        },
    }


def initial_guarantee_state(pool_id: int) -> str:
    meta = POOLS[pool_id]
    return "none" if meta["has_5050"] else "not_applicable"


def ceil_div(a: int, b: int) -> int:
    return int(math.ceil(a / b)) if b else 0
