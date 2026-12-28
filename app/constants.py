"""卡池、角色与规则常量。"""
from __future__ import annotations

# 官方抽卡记录接口的 cardPoolType（1-13）。名称依据当前游戏内唤取分类整理。
POOLS: dict[int, dict] = {
    1: {
        "name": "角色活动唤取",
        "short": "限定角色",
        "group": "limited",
        "kind": "character",
        "up_policy": "fifty",
        "has_5050": True,
        "hard_pity": 80,
        "badge": "限定角色池",
        "description": "所有限定角色活动唤取共享保底。80 抽内必出五星角色，小保底 50% 为当期 UP；歪常驻后，下一位五星必为 UP。",
    },
    2: {
        "name": "武器活动唤取",
        "short": "限定武器",
        "group": "limited",
        "kind": "weapon",
        "up_policy": "weapon_up",
        "has_5050": False,
        "hard_pity": 80,
        "badge": "限定武器池",
        "description": "所有限定武器活动唤取共享保底。80 抽内必出五星武器，出金必为当期 UP 武器，没有 50/50。",
    },
    3: {
        "name": "角色常驻唤取",
        "short": "常驻角色",
        "group": "other",
        "kind": "character",
        "up_policy": "standard",
        "has_5050": False,
        "hard_pity": 80,
        "badge": "常驻池",
        "description": "常驻角色池，五星角色为维里奈、安可、卡卡罗、鉴心、凌阳之一。没有 UP 与歪的概念。",
    },
    4: {
        "name": "武器常驻唤取",
        "short": "常驻武器",
        "group": "other",
        "kind": "weapon",
        "up_policy": "standard",
        "has_5050": False,
        "hard_pity": 80,
        "badge": "常驻武器池",
        "description": "常驻武器池，80 抽内必出五星武器。没有 UP 与歪的概念。",
    },
    5: {
        "name": "新手唤取",
        "short": "新手池",
        "group": "other",
        "kind": "character",
        "up_policy": "newcomer",
        "has_5050": False,
        "hard_pity": 50,
        "badge": "新手池",
        "one_time": True,
        "description": "新手专属唤取，最多 50 抽，获得首位五星角色后卡池关闭。五星为常驻角色，没有 UP 与歪的概念。",
    },
    6: {
        "name": "新手自选唤取",
        "short": "新手自选",
        "group": "other",
        "kind": "character",
        "up_policy": "selected",
        "has_5050": False,
        "hard_pity": 80,
        "badge": "新手自选",
        "one_time": True,
        "description": "新手自选常驻五星角色，至多 80 抽必得所选目标，获得五星后卡池关闭。",
    },
    7: {
        "name": "新手自选唤取（感恩定向）",
        "short": "感恩定向",
        "group": "other",
        "kind": "character",
        "up_policy": "selected",
        "has_5050": False,
        "hard_pity": 1,
        "badge": "感恩定向",
        "one_time": True,
        "description": "使用潮声答谢券进行的单次定向唤取，自选一位常驻五星角色，必定获得所选角色。",
    },
    8: {
        "name": "角色新旅唤取",
        "short": "角色新旅",
        "group": "other",
        "kind": "character",
        "up_policy": "fifty",
        "has_5050": True,
        "hard_pity": 80,
        "badge": "新旅角色池",
        "description": "可自选 1.0–1.4 版本限定角色作为 UP 目标。80 抽保底、50/50 大小保底，最多 160 抽，获得选定角色后关闭。",
    },
    9: {
        "name": "武器新旅唤取",
        "short": "武器新旅",
        "group": "other",
        "kind": "weapon",
        "up_policy": "weapon_up",
        "has_5050": False,
        "hard_pity": 80,
        "badge": "新旅武器池",
        "description": "自选 1.0–1.4 版本限定五星武器作为目标，80 抽内必得，出金必为所选 UP 武器。",
    },
    10: {
        "name": "角色联动唤取",
        "short": "角色联动",
        "group": "other",
        "kind": "character",
        "up_policy": "fifty",
        "has_5050": True,
        "hard_pity": 80,
        "badge": "联动角色池",
        "description": "同联动主题的角色联动唤取共享保底。80 抽保底、50/50 大小保底；联动五星角色为 UP，歪到的常驻五星标注为「歪」。",
    },
    11: {
        "name": "武器联动唤取",
        "short": "武器联动",
        "group": "other",
        "kind": "weapon",
        "up_policy": "weapon_up",
        "has_5050": False,
        "hard_pity": 80,
        "badge": "联动武器池",
        "description": "同联动主题的武器联动唤取共享保底。80 抽内必出五星武器，出金必为 UP 武器。",
    },
    12: {
        "name": "角色忆旅唤取",
        "short": "角色忆旅",
        "group": "other",
        "kind": "character",
        "up_policy": "fifty",
        "has_5050": True,
        "hard_pity": 80,
        "badge": "忆旅角色池",
        "description": "可自选往期限定角色作为 UP 目标，所有角色忆旅唤取共享保底。80 抽保底、50/50 大小保底；歪到的常驻五星标注为「歪」。",
    },
    13: {
        "name": "武器忆旅唤取",
        "short": "武器忆旅",
        "group": "other",
        "kind": "weapon",
        "up_policy": "weapon_up",
        "has_5050": False,
        "hard_pity": 80,
        "badge": "忆旅武器池",
        "description": "可自选往期限定五星武器作为目标，80 抽内必得，出金必为所选 UP 武器。",
    },
}

POOL_ORDER = list(range(1, 14))

LIMITED_POOLS = [1, 2]
OTHER_POOLS = [p for p in POOL_ORDER if p not in LIMITED_POOLS]

# 常驻五星角色（用于判断 50/50 角色池是否「歪」）
STANDARD_CHARACTERS = [
    {"id": "1503", "name": "维里奈"},
    {"id": "1203", "name": "安可"},
    {"id": "1301", "name": "卡卡罗"},
    {"id": "1405", "name": "鉴心"},
    {"id": "1104", "name": "凌阳"},
]
STANDARD_CHARACTER_IDS = {c["id"] for c in STANDARD_CHARACTERS}
STANDARD_CHARACTER_NAMES = {c["name"] for c in STANDARD_CHARACTERS}

# 常驻武器池 / 常驻武器自选箱中的五星武器。3.0 起加入「共生武装」系列
# （镭射切变、源能机锋、相位涟漪、脉冲协臂、玻色星仪），使常驻五星武器
# 从开服的 5 把增加到 10 把。只用于限制常驻武器池的识别候选集；如果后续
# 版本再往常驻池加入新的五星武器，需要同步补充这个集合。
STANDARD_WEAPON_NAMES = {
    "千古洑流", "停驻之烟", "浩境粼光", "擎渊怒涛", "漪澜浮录",
    "镭射切变", "源能机锋", "相位涟漪", "脉冲协臂", "玻色星仪",
}

# 官方 API 返回的 cardPoolType 名称 / 第三方导入文件中的别名 -> 1..13
POOL_ALIASES: dict[str, int] = {
    # 1 角色活动
    "1": 1, "角色精准调谐": 1, "角色活动唤取": 1, "角色活动": 1, "角色活动调谐": 1,
    "角色精准调谐(UP角色)": 1, "角色精准调谐（UP角色）": 1,
    # 2 武器活动
    "2": 2, "武器精准调谐": 2, "武器活动唤取": 2, "武器活动": 2, "武器活动调谐": 2,
    "武器精准调谐(UP武器)": 2, "武器精准调谐（UP武器）": 2,
    # 3 角色常驻
    "3": 3, "角色调谐（常驻池）": 3, "角色调谐(常驻池)": 3, "角色常驻唤取": 3,
    "角色常驻": 3, "角色常驻调谐": 3, "角色常驻唤取（常驻池）": 3,
    # 4 武器常驻
    "4": 4, "武器调谐（常驻池）": 4, "武器调谐(常驻池)": 4, "武器常驻唤取": 4,
    "武器常驻": 4, "武器常驻调谐": 4,
    # 5 新手
    "5": 5, "新手调谐": 5, "新手唤取": 5, "新手池": 5,
    # 6 新手自选
    "6": 6, "新手自选唤取": 6, "新手自选调谐": 6, "新手自选": 6,
    # 7 感恩定向
    "7": 7, "新手自选唤取（感恩定向唤取）": 7, "新手自选唤取(感恩定向唤取)": 7,
    "新手自选唤取（感恩定向调谐）": 7, "新手自选唤取(感恩定向调谐)": 7,
    "感恩定向唤取": 7, "感恩定向调谐": 7, "感恩定向": 7, "新手自选（感恩定向）": 7,
    # 8 / 9 新旅
    "8": 8, "角色新旅唤取": 8, "角色新旅调谐": 8, "角色新旅": 8,
    "9": 9, "武器新旅唤取": 9, "武器新旅调谐": 9, "武器新旅": 9,
    # 10 / 11 联动
    "10": 10, "角色联动唤取": 10, "角色联动调谐": 10, "角色联动": 10,
    "11": 11, "武器联动唤取": 11, "武器联动调谐": 11, "武器联动": 11,
    # 12 / 13 忆旅
    "12": 12, "角色忆旅唤取": 12, "角色忆旅调谐": 12, "角色忆旅": 12,
    "13": 13, "武器忆旅唤取": 13, "武器忆旅调谐": 13, "武器忆旅": 13,
}


def canonical_pool(value) -> int | None:
    """把 cardPoolType 的数字或中文名称规范成 1..13。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value in POOLS else None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        num = int(text)
        return num if num in POOLS else None
    if text in POOL_ALIASES:
        return POOL_ALIASES[text]
    normalized = text.replace(" ", "")
    if normalized in POOL_ALIASES:
        return POOL_ALIASES[normalized]
    return None


def pool_public_meta(pool_id: int) -> dict:
    meta = POOLS[pool_id]
    return {
        "id": pool_id,
        "name": meta["name"],
        "short": meta["short"],
        "group": meta["group"],
        "kind": meta["kind"],
        "badge": meta["badge"],
        "description": meta["description"],
        "up_policy": meta["up_policy"],
        "has_5050": bool(meta["has_5050"]),
        "hard_pity": int(meta["hard_pity"]),
        "one_time": bool(meta.get("one_time", False)),
    }
