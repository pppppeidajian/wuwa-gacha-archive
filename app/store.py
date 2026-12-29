"""SQLite 本地存档：增量合并、备份、导出与查询。"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from . import APP_NAME, APP_VERSION, BACKUP_SCHEMA, SCHEMA_VERSION
from .analytics import analyze_all, analyze_pool, build_overall, record_identity, sort_chronological, sort_newest_first
from .constants import POOLS, POOL_ORDER, canonical_pool
from .official import normalize_time
from .screenshot import ScreenshotError, reconcile_screenshot
from .screenshot_history import apply_screenshot_history

MAX_BACKUPS_PER_UID = 20

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS accounts (
    uid TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    last_import_at TEXT,
    last_source TEXT
);
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL,
    pool_type INTEGER NOT NULL,
    resource_id TEXT NOT NULL DEFAULT '',
    quality INTEGER NOT NULL,
    resource_type TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    time TEXT NOT NULL,
    draw_order INTEGER NOT NULL DEFAULT 0,
    imported_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_records_lookup ON records(uid, pool_type, time, draw_order);
CREATE INDEX IF NOT EXISTS idx_records_time ON records(uid, time);
CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    source TEXT NOT NULL,
    new_count INTEGER NOT NULL DEFAULT 0,
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    incoming_count INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    detail_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS screenshot_imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    feature_code TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    image_sha256 TEXT NOT NULL DEFAULT '',
    screenshot_count INTEGER NOT NULL DEFAULT 0,
    added_count INTEGER NOT NULL DEFAULT 0,
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    detail_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS screenshot_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL,
    import_id INTEGER,
    pool_type INTEGER NOT NULL,
    resource_id TEXT NOT NULL DEFAULT '',
    quality INTEGER NOT NULL DEFAULT 5,
    resource_type TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    pity INTEGER NOT NULL,
    outcome TEXT NOT NULL DEFAULT '',
    is_off_banner INTEGER NOT NULL DEFAULT 0,
    is_up INTEGER NOT NULL DEFAULT 0,
    order_no INTEGER NOT NULL DEFAULT 0,
    cum_pulls INTEGER NOT NULL DEFAULT 0,
    visual_group TEXT NOT NULL DEFAULT '',
    ambiguous INTEGER NOT NULL DEFAULT 0,
    alternatives_json TEXT NOT NULL DEFAULT '[]',
    pool_start TEXT,
    pool_end TEXT,
    feature_code TEXT NOT NULL DEFAULT '',
    image_sha256 TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    imported_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_screenshot_records_lookup
    ON screenshot_records(uid, pool_type, cum_pulls, id);
CREATE TABLE IF NOT EXISTS screenshot_pools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL,
    import_id INTEGER,
    pool_type INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    start TEXT,
    end TEXT,
    total_pulls INTEGER,
    five_stars INTEGER NOT NULL DEFAULT 0,
    current_pity INTEGER,
    cards_json TEXT NOT NULL DEFAULT '[]',
    feature_code TEXT NOT NULL DEFAULT '',
    source_name TEXT NOT NULL DEFAULT '',
    image_sha256 TEXT NOT NULL DEFAULT '',
    imported_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_screenshot_pools_lookup
    ON screenshot_pools(uid, pool_type, end, id);
"""


class StoreError(Exception):
    def __init__(self, message: str, code: str = "store_error"):
        super().__init__(message)
        self.message = message
        self.code = code


class _ClosingConnection(sqlite3.Connection):
    """像 sqlite3.Connection 一样支持 with 事务，但退出最外层 with 时真正关闭连接。"""

    def __enter__(self):
        self._ctx_depth = getattr(self, "_ctx_depth", 0) + 1
        return super().__enter__()

    def __exit__(self, exc_type, exc, tb):
        self._ctx_depth = getattr(self, "_ctx_depth", 1) - 1
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            if self._ctx_depth <= 0:
                self.close()


def local_now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _safe_uid(uid: str) -> str:
    return re.sub(r"[^0-9A-Za-z_-]", "_", str(uid))[:64] or "uid"


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize_import_record(item: dict, source_pool: int | None = None) -> dict | None:
    """把备份文件/通用记录规范成内部结构。"""
    if not isinstance(item, dict):
        return None
    pool = canonical_pool(item.get("poolType", item.get("pool_type", item.get("cardPoolType", source_pool))))
    if pool is None:
        return None
    name = str(item.get("name") or "").strip()
    if not name:
        return None
    quality = _int(item.get("qualityLevel", item.get("quality", 0)), 0)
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
        resource_type = "角色" if POOLS[pool]["kind"] == "character" else "武器"
    return {
        "pool_type": int(pool),
        "resource_id": resource_id,
        "quality": quality,
        "resource_type": resource_type,
        "name": name,
        "count": max(1, _int(item.get("count"), 1)),
        "time": timestamp,
        "draw_order": max(0, _int(item.get("drawOrder", item.get("draw_order")), 0)),
    }


class Store:
    def __init__(self, data_dir: str | os.PathLike):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir = self.data_dir / "backups"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "gacha.db"
        self._write_lock = threading.RLock()
        self._init_db()

    # ------------------------------------------------------------------ db
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, factory=_ClosingConnection)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            self._set_meta(conn, "schema_version", str(SCHEMA_VERSION))
            conn.commit()

    def _get_meta(self, conn: sqlite3.Connection, key: str) -> str | None:
        row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def _set_meta(self, conn: sqlite3.Connection, key: str, value: str) -> None:
        conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    # ------------------------------------------------------------- accounts
    def _account_rows(self, conn: sqlite3.Connection) -> list[dict]:
        rows = conn.execute(
            """
            SELECT a.uid, a.created_at, a.last_import_at, a.last_source,
                   COALESCE(r.record_count, 0) AS record_count,
                   r.first_time, r.last_time,
                   COALESCE(s.screenshot_count, 0) AS screenshot_count
            FROM accounts a
            LEFT JOIN (
                SELECT uid, COUNT(*) AS record_count, MIN(time) AS first_time, MAX(time) AS last_time
                FROM records GROUP BY uid
            ) r ON r.uid = a.uid
            LEFT JOIN (
                SELECT uid, COUNT(*) AS screenshot_count
                FROM screenshot_records GROUP BY uid
            ) s ON s.uid = a.uid
            ORDER BY COALESCE(a.last_import_at, a.created_at) DESC, a.uid ASC
            """
        ).fetchall()
        accounts = []
        for row in rows:
            uid = row["uid"]
            pool_rows = conn.execute(
                "SELECT pool_type, COUNT(*) AS c FROM records WHERE uid=? GROUP BY pool_type", (uid,)
            ).fetchall()
            pool_counts = {str(pr["pool_type"]): pr["c"] for pr in pool_rows}
            accounts.append(
                {
                    "uid": uid,
                    "created_at": row["created_at"],
                    "last_import_at": row["last_import_at"],
                    "last_source": row["last_source"],
                    "record_count": row["record_count"],
                    "screenshot_count": row["screenshot_count"],
                    "first_time": row["first_time"],
                    "last_time": row["last_time"],
                    "pool_counts": pool_counts,
                }
            )
        return accounts

    def get_accounts(self) -> list[dict]:
        with self._connect() as conn:
            return self._account_rows(conn)

    def resolve_active_uid(self, conn: sqlite3.Connection, uid: str | None = None) -> str | None:
        known = {row["uid"] for row in conn.execute("SELECT uid FROM accounts").fetchall()}
        if uid and uid in known:
            return uid
        meta_uid = self._get_meta(conn, "active_uid")
        if meta_uid and meta_uid in known:
            return meta_uid
        if not known:
            return None
        row = conn.execute(
            "SELECT uid FROM accounts ORDER BY COALESCE(last_import_at, created_at) DESC, uid ASC LIMIT 1"
        ).fetchone()
        return row["uid"] if row else None

    def active_uid(self, uid: str | None = None) -> str | None:
        """只解析当前账号，不触发完整的状态/统计计算。"""
        with self._connect() as conn:
            return self.resolve_active_uid(conn, uid)

    # -------------------------------------------------------------- records
    def load_records_by_pool(self, uid: str) -> dict[int, list[dict]]:
        result: dict[int, list[dict]] = {pid: [] for pid in POOL_ORDER}
        if not uid:
            return result
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, uid, pool_type, resource_id, quality, resource_type, name, count, time,
                       draw_order, imported_at, source
                FROM records WHERE uid=?
                """,
                (uid,),
            ).fetchall()
        for row in rows:
            rec = dict(row)
            result.setdefault(int(rec["pool_type"]), []).append(rec)
        return result

    def _purge_superseded_screenshots_tx(self, conn: sqlite3.Connection, uid: str) -> int:
        """官方数据补回后，删除与官方五星重复的截图补充记录。

        只匹配截图时间范围内的官方五星，避免把截图之后才抽到、但同名同抽数的
        新五星误判成旧截图里的同一条记录。
        """
        rows = conn.execute(
            """
            SELECT id, pool_type, name, pity, is_off_banner, alternatives_json, pool_start, pool_end
            FROM screenshot_records WHERE uid=?
            """,
            (uid,),
        ).fetchall()
        if not rows:
            return 0
        official_by_pool = self._official_five_stars_by_pool_conn(conn, uid)
        available: dict[int, list[dict]] = {
            pid: list(records or []) for pid, records in official_by_pool.items()
        }
        remove: list[int] = []
        # 较早结束的截图范围先匹配，减少多个截图范围互相抢同一条官方记录的情况。
        for row in sorted(rows, key=lambda r: (str(r["pool_end"] or ""), str(r["pool_start"] or ""))):
            upper = str(row["pool_end"] or "")
            if not upper:
                continue
            lower = str(row["pool_start"] or "")
            pid = int(row["pool_type"])
            candidates = available.get(pid, [])
            try:
                alternatives = json.loads(row["alternatives_json"] or "[]")
            except (TypeError, json.JSONDecodeError):
                alternatives = []
            names = {str(row["name"] or "")}
            names.update(str(x) for x in (alternatives or []) if x is not None)
            chosen_index = None
            chosen_time = ""
            for idx, rec in enumerate(candidates):
                if str(rec.get("name") or "") not in names:
                    continue
                if int(rec.get("pity") or 0) != int(row["pity"] or 0):
                    continue
                if bool(rec.get("is_off_banner")) != bool(row["is_off_banner"]):
                    continue
                timestamp = str(rec.get("time") or "")
                if lower and timestamp < lower:
                    continue
                if timestamp > upper:
                    continue
                if chosen_index is None or timestamp > chosen_time:
                    chosen_index = idx
                    chosen_time = timestamp
            if chosen_index is not None:
                candidates.pop(chosen_index)
                remove.append(int(row["id"]))
        if remove:
            conn.executemany("DELETE FROM screenshot_records WHERE id=?", [(rid,) for rid in remove])
        return len(remove)

    def load_all_records(self, uid: str) -> list[dict]:
        if not uid:
            return []
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, uid, pool_type, resource_id, quality, resource_type, name, count, time,
                       draw_order, imported_at, source
                FROM records WHERE uid=?
                """,
                (uid,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ----------------------------------------------------------- screenshots
    def _official_five_stars_by_pool_conn(self, conn: sqlite3.Connection, uid: str) -> dict[int, list[dict]]:
        rows = conn.execute(
            """
            SELECT id, uid, pool_type, resource_id, quality, resource_type, name, count, time,
                   draw_order, imported_at, source
            FROM records WHERE uid=?
            """,
            (uid,),
        ).fetchall()
        by_pool: dict[int, list[dict]] = defaultdict(list)
        for row in rows:
            by_pool[int(row["pool_type"])].append(dict(row))
        return {
            pid: analyze_pool(pid, by_pool.get(pid, []))["five_star_records"]
            for pid in POOL_ORDER
        }

    def _supplements_by_pool_conn(self, conn: sqlite3.Connection, uid: str) -> dict[int, list[dict]]:
        rows = conn.execute(
            "SELECT * FROM screenshot_records WHERE uid=? ORDER BY pool_type ASC, cum_pulls ASC, id ASC",
            (uid,),
        ).fetchall()
        result: dict[int, list[dict]] = defaultdict(list)
        for row in rows:
            item = dict(row)
            try:
                item["alternatives"] = json.loads(item.pop("alternatives_json", "") or "[]")
            except (TypeError, json.JSONDecodeError):
                item["alternatives"] = []
            result[int(item["pool_type"])].append(item)
        return result

    def _latest_screenshot_snapshots_conn(self, conn: sqlite3.Connection, uid: str) -> dict[int, dict]:
        """每个卡池取日期范围最新的一份完整截图快照；没有快照时返回空字典。"""
        rows = conn.execute(
            "SELECT * FROM screenshot_pools WHERE uid=? ORDER BY pool_type ASC, id ASC",
            (uid,),
        ).fetchall()
        latest: dict[int, dict] = {}
        keys: dict[int, tuple[str, str, int]] = {}
        for row in rows:
            item = dict(row)
            pid = int(item["pool_type"])
            try:
                item["cards"] = json.loads(item.get("cards_json") or "[]")
            except (TypeError, json.JSONDecodeError):
                item["cards"] = []
            if not item["cards"]:
                continue
            key = (str(item.get("end") or ""), str(item.get("imported_at") or ""), int(item["id"]))
            if pid not in latest or key > keys[pid]:
                latest[pid] = item
                keys[pid] = key
        return latest

    def _screenshot_plan_conn(self, conn: sqlite3.Connection, uid: str, parsed: dict) -> dict:
        official = self._official_five_stars_by_pool_conn(conn, uid)
        supplements = self._supplements_by_pool_conn(conn, uid)
        return reconcile_screenshot(parsed, official, supplements)

    def screenshot_preview(
        self,
        uid: str,
        parsed: dict,
        source_name: str = "",
        allow_missing: bool = False,
    ) -> dict:
        uid = str(uid or "").strip()
        if not uid:
            raise StoreError("缺少账号 UID。", "invalid_uid")
        with self._connect() as conn:
            account = conn.execute("SELECT uid FROM accounts WHERE uid=?", (uid,)).fetchone()
            if account is None and not allow_missing:
                raise StoreError("本地没有找到该账号，无法补充截图记录。", "not_found")
            if account is None:
                # 截图自带特征码即可成为独立账号的起点（例如新 UID 尚无官方逐抽数据）。
                plan = reconcile_screenshot(parsed, {}, {})
                plan["new_account"] = True
            else:
                plan = self._screenshot_plan_conn(conn, uid, parsed)
        plan.update(
            {
                "uid": uid,
                "feature_code": parsed.get("feature_code", ""),
                "feature_raw": parsed.get("feature_raw", ""),
                "image_sha256": parsed.get("image_sha256", ""),
                "width": parsed.get("width"),
                "height": parsed.get("height"),
                "source_name": source_name,
            }
        )
        return plan

    def screenshot_commit(self, uid: str, parsed: dict, source_name: str = "") -> dict:
        """把截图里缺失的五星作为独立补充记录写入，不触碰官方逐抽记录。"""
        uid = str(uid or "").strip()
        if not uid:
            raise StoreError("缺少账号 UID。", "invalid_uid")
        feature_code = str(parsed.get("feature_code") or "")
        if feature_code and feature_code != uid:
            raise StoreError("截图特征码与目标账号不一致，未写入任何数据。", "feature_code_mismatch")
        image_sha = str(parsed.get("image_sha256") or "")
        with self._write_lock:
            now = local_now_iso()
            with self._connect() as conn:
                account = conn.execute("SELECT uid FROM accounts WHERE uid=?", (uid,)).fetchone()
                creating_account = account is None
                has_data = conn.execute(
                    """
                    SELECT (SELECT COUNT(*) FROM records WHERE uid=?) +
                           (SELECT COUNT(*) FROM screenshot_records WHERE uid=?) AS c
                    """,
                    (uid, uid),
                ).fetchone()["c"]
                backup = None
                if has_data:
                    backup = self.write_backup(uid, "before_screenshot")
                plan = self._screenshot_plan_conn(conn, uid, parsed)
                by_pool = []
                total_cards = 0
                total_added = 0
                total_duplicates = 0
                with conn:
                    conn.execute(
                        """
                        INSERT INTO screenshot_imports(uid, imported_at, feature_code, source_name, image_sha256,
                                                       screenshot_count, added_count, duplicate_count, message, detail_json)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            uid,
                            now,
                            feature_code,
                            str(source_name or "")[:300],
                            image_sha,
                            int(plan.get("total_cards") or 0),
                            int(plan.get("new_count") or 0),
                            int(plan.get("duplicate_count") or 0),
                            "截图补充五星",
                            json.dumps(
                                [
                                    {
                                        "id": p.get("pool_id"),
                                        "name": p.get("name"),
                                        "incoming": p.get("total"),
                                        "added": p.get("new"),
                                        "duplicates": p.get("duplicates"),
                                    }
                                    for p in plan.get("pools") or []
                                ],
                                ensure_ascii=False,
                            ),
                        ),
                    )
                    import_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
                    # 保存完整截图快照（全部五星 + 总抽数），用于后续合并完整五星历史；
                    # 没有新增五星的重复导入也更新快照，便于补录总抽数和旧版本存档升级。
                    for parsed_pool in parsed.get("pools") or []:
                        parsed_cards = list(parsed_pool.get("cards") or [])
                        if not parsed_cards:
                            continue
                        conn.execute(
                            """
                            INSERT INTO screenshot_pools(
                                uid, import_id, pool_type, title, start, end, total_pulls,
                                five_stars, current_pity, cards_json, feature_code, source_name,
                                image_sha256, imported_at
                            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                uid,
                                import_id,
                                int(parsed_pool["pool_id"]),
                                str(parsed_pool.get("title") or ""),
                                parsed_pool.get("start"),
                                parsed_pool.get("end"),
                                int(parsed_pool["total_pulls"]),
                                len(parsed_cards),
                                parsed_pool.get("current_pity"),
                                json.dumps(parsed_cards, ensure_ascii=False),
                                feature_code,
                                str(source_name or "")[:300],
                                image_sha,
                                now,
                            ),
                        )
                    for pool_plan in plan.get("pools") or []:
                        total_cards += int(pool_plan.get("total") or 0)
                        total_added += int(pool_plan.get("new") or 0)
                        total_duplicates += int(pool_plan.get("duplicates") or 0)
                        for card in pool_plan.get("new_cards") or []:
                            conn.execute(
                                """
                                INSERT INTO screenshot_records(
                                    uid, import_id, pool_type, resource_id, quality, resource_type, name,
                                    pity, outcome, is_off_banner, is_up, order_no, cum_pulls,
                                    visual_group, ambiguous, alternatives_json, pool_start, pool_end,
                                    feature_code, image_sha256, source_name, imported_at
                                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    uid,
                                    import_id,
                                    int(pool_plan["pool_id"]),
                                    str(card.get("resource_id") or ""),
                                    5,
                                    str(card.get("resource_type") or ""),
                                    str(card.get("name") or ""),
                                    int(card.get("pity") or 0),
                                    str(card.get("outcome") or ""),
                                    1 if card.get("is_off_banner") else 0,
                                    1 if card.get("is_up") else 0,
                                    int(card.get("order_no") or 0),
                                    int(card.get("cum_pulls") or 0),
                                    str(card.get("visual_group") or ""),
                                    1 if card.get("ambiguous") else 0,
                                    json.dumps(card.get("alternatives") or [], ensure_ascii=False),
                                    card.get("pool_start") or pool_plan.get("start"),
                                    card.get("pool_end") or pool_plan.get("end"),
                                    feature_code,
                                    image_sha,
                                    str(source_name or "")[:300],
                                    now,
                                ),
                            )
                        by_pool.append(
                            {
                                "id": int(pool_plan["pool_id"]),
                                "name": pool_plan.get("name") or POOLS[int(pool_plan["pool_id"])]["name"],
                                "incoming": int(pool_plan.get("total") or 0),
                                "added": int(pool_plan.get("new") or 0),
                                "duplicates": int(pool_plan.get("duplicates") or 0),
                                "duplicate_official": int(pool_plan.get("duplicate_official") or 0),
                                "duplicate_screenshot": int(pool_plan.get("duplicate_screenshot") or 0),
                                "screenshot_total_pulls": int(pool_plan.get("screenshot_total_pulls") or 0),
                                "current_pity": pool_plan.get("current_pity"),
                            }
                        )
                    self._ensure_account(conn, uid, now, "screenshot")
                    self._set_meta(conn, "active_uid", uid)
                    official_total = conn.execute(
                        "SELECT COUNT(*) AS c FROM records WHERE uid=?", (uid,)
                    ).fetchone()["c"]
                    screenshot_total = conn.execute(
                        "SELECT COUNT(*) AS c FROM screenshot_records WHERE uid=?", (uid,)
                    ).fetchone()["c"]
            return {
                "uid": uid,
                "feature_code": feature_code,
                "source_name": source_name,
                "new_account": bool(creating_account),
                "incoming": total_cards,
                "added": total_added,
                "duplicates": total_duplicates,
                "duplicate_official": int(plan.get("duplicate_official") or 0),
                "duplicate_screenshot": int(plan.get("duplicate_screenshot") or 0),
                "total_records": int(official_total),
                "total_screenshot_records": int(screenshot_total),
                "by_pool": by_pool,
                "warnings": plan.get("warnings") or [],
                "backup": backup,
            }

    def list_screenshot_imports(self, uid: str, limit: int = 12) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM screenshot_imports WHERE uid=? ORDER BY id DESC LIMIT ?",
                (uid, int(limit)),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            try:
                item["by_pool"] = json.loads(item.pop("detail_json") or "[]")
            except json.JSONDecodeError:
                item["by_pool"] = []
            out.append(item)
        return out

    def get_screenshot_records(self, uid: str) -> dict:
        if not uid:
            return {"uid": None, "items": [], "total": 0, "pools": [], "imports": []}
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM screenshot_records WHERE uid=?
                ORDER BY pool_type ASC, cum_pulls DESC, id DESC
                """,
                (uid,),
            ).fetchall()
        items = []
        pool_counts: dict[int, int] = defaultdict(int)
        for row in rows:
            item = dict(row)
            try:
                item["alternatives"] = json.loads(item.pop("alternatives_json", "") or "[]")
            except (TypeError, json.JSONDecodeError):
                item["alternatives"] = []
            pid = int(item["pool_type"])
            pool_counts[pid] += 1
            item["pool_name"] = POOLS.get(pid, {}).get("name", "未知卡池")
            items.append(item)
        pools = [
            {"id": pid, "name": POOLS[pid]["name"], "count": pool_counts[pid]}
            for pid in POOL_ORDER
            if pool_counts.get(pid)
        ]
        return {
            "uid": uid,
            "items": items,
            "total": len(items),
            "pools": pools,
            "imports": self.list_screenshot_imports(uid, limit=12),
        }

    # --------------------------------------------------------------- backups
    def export_payload(self, uid: str | None = None) -> dict:
        with self._connect() as conn:
            accounts = self._account_rows(conn)
            if uid is not None and uid != "all":
                accounts = [a for a in accounts if a["uid"] == uid]
            output_accounts = []
            for acc in accounts:
                rows = conn.execute(
                    """
                    SELECT pool_type, resource_id, quality, resource_type, name, count, time, draw_order
                    FROM records WHERE uid=?
                    """,
                    (acc["uid"],),
                ).fetchall()
                recs = []
                for row in sort_chronological([dict(r) for r in rows]):
                    recs.append(
                        {
                            "poolType": row["pool_type"],
                            "resourceId": row["resource_id"],
                            "qualityLevel": row["quality"],
                            "resourceType": row["resource_type"],
                            "name": row["name"],
                            "count": row["count"],
                            "time": row["time"],
                            "drawOrder": row["draw_order"],
                        }
                    )
                shot_rows = conn.execute(
                    """
                    SELECT pool_type, resource_id, quality, resource_type, name, pity, outcome,
                           is_off_banner, is_up, order_no, cum_pulls, visual_group, ambiguous,
                           alternatives_json, pool_start, pool_end, feature_code, image_sha256,
                           source_name, imported_at
                    FROM screenshot_records WHERE uid=?
                    ORDER BY pool_type ASC, cum_pulls ASC, id ASC
                    """,
                    (acc["uid"],),
                ).fetchall()
                shots = []
                for row in shot_rows:
                    item = dict(row)
                    try:
                        alternatives = json.loads(item.pop("alternatives_json") or "[]")
                    except json.JSONDecodeError:
                        alternatives = []
                    shots.append(
                        {
                            "poolType": item["pool_type"],
                            "resourceId": item["resource_id"],
                            "qualityLevel": item["quality"],
                            "resourceType": item["resource_type"],
                            "name": item["name"],
                            "pity": item["pity"],
                            "outcome": item["outcome"],
                            "isOffBanner": bool(item["is_off_banner"]),
                            "isUp": bool(item["is_up"]),
                            "orderNo": item["order_no"],
                            "cumPulls": item["cum_pulls"],
                            "visualGroup": item["visual_group"],
                            "ambiguous": bool(item["ambiguous"]),
                            "alternatives": alternatives,
                            "poolStart": item["pool_start"],
                            "poolEnd": item["pool_end"],
                            "featureCode": item["feature_code"],
                            "imageSha256": item["image_sha256"],
                            "sourceName": item["source_name"],
                            "importedAt": item["imported_at"],
                        }
                    )
                snapshot_rows = conn.execute(
                    """
                    SELECT pool_type, title, start, end, total_pulls, five_stars, current_pity,
                           cards_json, feature_code, source_name, image_sha256, imported_at
                    FROM screenshot_pools WHERE uid=? ORDER BY id ASC
                    """,
                    (acc["uid"],),
                ).fetchall()
                snapshots = []
                for row in snapshot_rows:
                    item = dict(row)
                    try:
                        cards = json.loads(item.pop("cards_json") or "[]")
                    except json.JSONDecodeError:
                        cards = []
                    if not isinstance(cards, list) or not cards:
                        continue
                    snapshots.append(
                        {
                            "poolType": item["pool_type"],
                            "title": item["title"],
                            "start": item["start"],
                            "end": item["end"],
                            "totalPulls": item["total_pulls"],
                            "fiveStars": item["five_stars"],
                            "currentPity": item["current_pity"],
                            "cards": cards,
                            "featureCode": item["feature_code"],
                            "sourceName": item["source_name"],
                            "imageSha256": item["image_sha256"],
                            "importedAt": item["imported_at"],
                        }
                    )
                output_accounts.append(
                    {
                        "uid": acc["uid"],
                        "first_time": acc["first_time"],
                        "last_time": acc["last_time"],
                        "last_import_at": acc["last_import_at"],
                        "records": recs,
                        "screenshot_records": shots,
                        "screenshot_snapshots": snapshots,
                    }
                )
        return {
            "schema": BACKUP_SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "app": APP_NAME,
            "app_version": APP_VERSION,
            "exported_at": local_now_iso(),
            "accounts": output_accounts,
        }

    def write_backup(self, uid: str, reason: str = "auto") -> str | None:
        """把当前账号存档写入 data/backups，仅保留最近若干份。调用方需持有写锁或能接受并发读。"""
        payload = self.export_payload(uid)
        if not payload["accounts"]:
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        reason_clean = re.sub(r"[^0-9A-Za-z_-]", "_", reason)[:20] or "auto"
        base = f"{_safe_uid(uid)}_{stamp}_{reason_clean}"
        path = self.backup_dir / f"{base}.json"
        suffix = 1
        while path.exists():
            path = self.backup_dir / f"{base}_{suffix}.json"
            suffix += 1
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        # prune old backups of this uid only
        files = sorted(
            self.backup_dir.glob(f"{_safe_uid(uid)}_*.json"),
            key=lambda p: (p.stat().st_mtime, p.name),
            reverse=True,
        )
        for old in files[MAX_BACKUPS_PER_UID:]:
            try:
                old.unlink()
            except OSError:
                pass
        return str(path)

    def backup_count(self) -> int:
        try:
            return len(list(self.backup_dir.glob("*.json")))
        except OSError:
            return 0

    # ---------------------------------------------------------------- merge
    def _ensure_account(self, conn: sqlite3.Connection, uid: str, now: str, source: str) -> None:
        conn.execute(
            "INSERT OR IGNORE INTO accounts(uid, created_at, last_import_at, last_source) VALUES(?, ?, ?, ?)",
            (uid, now, now, source),
        )
        conn.execute(
            "UPDATE accounts SET last_import_at=?, last_source=? WHERE uid=?",
            (now, source, uid),
        )

    def _merge_uid_tx(
        self,
        conn: sqlite3.Connection,
        uid: str,
        incoming_by_pool: dict[int, list[dict]],
        source: str,
        now: str,
        message: str = "",
    ) -> dict:
        """在已有事务内合并一个 UID。旧记录绝不删除/覆盖，重复项只按数量补齐。"""
        self._ensure_account(conn, uid, now, source)
        total_incoming = 0
        total_added = 0
        by_pool: list[dict] = []
        for pid in POOL_ORDER:
            items = incoming_by_pool.get(pid) or []
            if not items:
                continue
            total_incoming += len(items)
            existing_rows = conn.execute(
                """
                SELECT id, resource_id, quality, resource_type, name, count, time, draw_order
                FROM records WHERE uid=? AND pool_type=?
                """,
                (uid, pid),
            ).fetchall()
            old_groups: dict[tuple, list[dict]] = defaultdict(list)
            for row in existing_rows:
                rec = dict(row)
                old_groups[(rec["time"], record_identity(rec))].append(rec)

            incoming_groups: dict[tuple, list[dict]] = defaultdict(list)
            for rec in items:
                incoming_groups[(rec["time"], record_identity(rec))].append(rec)

            added_here = 0
            for key, inc_list in incoming_groups.items():
                old_list = old_groups.get(key, [])
                if len(inc_list) <= len(old_list):
                    continue
                need = len(inc_list) - len(old_list)
                inc_sorted = sorted(inc_list, key=lambda r: int(r.get("draw_order", 0)), reverse=True)  # 旧的在前
                used_orders = {int(r.get("draw_order", 0)) for r in old_list}
                candidates = [r for r in inc_sorted if int(r.get("draw_order", 0)) not in used_orders]
                if len(candidates) >= need:
                    chosen = candidates[:need]
                else:
                    chosen = list(candidates)
                    chosen_ids = {id(r) for r in chosen}
                    for r in inc_sorted:
                        if len(chosen) >= need:
                            break
                        if id(r) not in chosen_ids:
                            chosen.append(r)
                            chosen_ids.add(id(r))
                for rec in sorted(chosen, key=lambda r: int(r.get("draw_order", 0)), reverse=True):
                    conn.execute(
                        """
                        INSERT INTO records(uid, pool_type, resource_id, quality, resource_type, name, count, time,
                                            draw_order, imported_at, source)
                        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            uid,
                            pid,
                            rec.get("resource_id", ""),
                            int(rec.get("quality", 0)),
                            rec.get("resource_type", ""),
                            rec.get("name", ""),
                            int(rec.get("count", 1)),
                            rec.get("time", ""),
                            int(rec.get("draw_order", 0)),
                            now,
                            source,
                        ),
                    )
                    added_here += 1
            total_added += added_here
            by_pool.append(
                {
                    "id": pid,
                    "name": POOLS[pid]["name"],
                    "incoming": len(items),
                    "added": added_here,
                    "duplicates": len(items) - added_here,
                }
            )

        screenshot_removed = self._purge_superseded_screenshots_tx(conn, uid)
        total_records = conn.execute("SELECT COUNT(*) AS c FROM records WHERE uid=?", (uid,)).fetchone()["c"]
        total_dup = total_incoming - total_added
        conn.execute(
            """
            INSERT INTO imports(uid, imported_at, source, new_count, duplicate_count, incoming_count, message, detail_json)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                now,
                source,
                total_added,
                total_dup,
                total_incoming,
                message[:500],
                json.dumps(by_pool, ensure_ascii=False),
            ),
        )
        return {
            "uid": uid,
            "incoming": total_incoming,
            "added": total_added,
            "duplicates": total_dup,
            "total_records": total_records,
            "by_pool": by_pool,
            "screenshot_removed": int(screenshot_removed),
        }

    def merge_pools(self, uid: str, incoming_by_pool: dict[int, list[dict]], source: str, message: str = "") -> dict:
        """合并官方链接读取结果（调用方已完成字段规范化）。"""
        uid = str(uid).strip()
        if not uid:
            raise StoreError("缺少账号 UID。", "invalid_uid")
        # 只保留合法卡池；确保每个值都是列表
        clean: dict[int, list[dict]] = {}
        for pid, items in incoming_by_pool.items():
            try:
                pid_int = int(pid)
            except (TypeError, ValueError):
                continue
            if pid_int in POOLS and items:
                clean[pid_int] = list(items)
        with self._write_lock:
            now = local_now_iso()
            with self._connect() as conn:
                existing = conn.execute("SELECT COUNT(*) AS c FROM records WHERE uid=?", (uid,)).fetchone()["c"]
                if existing:
                    self.write_backup(uid, "before_link")
                with conn:
                    result = self._merge_uid_tx(conn, uid, clean, source, now, message)
                    self._set_meta(conn, "active_uid", uid)
            return result

    def _normalize_backup_payload(self, payload) -> list[tuple[str, dict[int, list[dict]]]]:
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise StoreError("存档文件不是有效的 JSON。", "invalid_backup") from exc
        if not isinstance(payload, dict):
            raise StoreError("存档文件格式不正确。", "invalid_backup")
        accounts_in = payload.get("accounts")
        if accounts_in is None:
            # 容错：单账号结构 {"uid": ..., "records": [...]} 或直接 {"records": [...]}
            if isinstance(payload.get("records"), list):
                uid = str(payload.get("uid") or payload.get("player_id") or "unknown")
                accounts_in = [{"uid": uid, "records": payload["records"]}]
            else:
                raise StoreError("存档文件里没有找到 accounts / records 数据。", "invalid_backup")
        if not isinstance(accounts_in, list):
            raise StoreError("存档文件格式不正确。", "invalid_backup")
        normalized: list[tuple[str, dict[int, list[dict]]]] = []
        for acc in accounts_in:
            if not isinstance(acc, dict):
                continue
            uid = str(acc.get("uid") or "").strip()
            records = acc.get("records")
            if not uid or not isinstance(records, list):
                continue
            by_pool: dict[int, list[dict]] = {}
            for item in records:
                rec = normalize_import_record(item)
                if rec is None:
                    continue
                by_pool.setdefault(rec["pool_type"], []).append(rec)
            if by_pool:
                normalized.append((uid, by_pool))
        return normalized

    def _normalize_backup_screenshots(self, payload) -> dict[str, list[dict]]:
        """提取备份中的截图补充五星记录。旧备份没有这个键时返回空字典。"""
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                return {}
        if not isinstance(payload, dict) or not isinstance(payload.get("accounts"), list):
            return {}
        result: dict[str, list[dict]] = {}
        for acc in payload["accounts"]:
            if not isinstance(acc, dict):
                continue
            uid = str(acc.get("uid") or "").strip()
            items = acc.get("screenshot_records")
            if not uid or not isinstance(items, list) or not items:
                continue
            clean = []
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                pid = canonical_pool(raw.get("poolType", raw.get("pool_type")))
                if pid is None:
                    continue
                name = str(raw.get("name") or "").strip()
                pity = _int(raw.get("pity"), 0)
                if not name or pity <= 0:
                    continue
                quality = _int(raw.get("qualityLevel", raw.get("quality", 5)), 5)
                alternatives = raw.get("alternatives") or []
                if isinstance(alternatives, str):
                    try:
                        alternatives = json.loads(alternatives)
                    except json.JSONDecodeError:
                        alternatives = []
                if not isinstance(alternatives, list):
                    alternatives = []
                clean.append(
                    {
                        "pool_type": int(pid),
                        "resource_id": str(raw.get("resourceId", raw.get("resource_id", "")) or ""),
                        "quality": quality,
                        "resource_type": str(raw.get("resourceType", raw.get("resource_type", "")) or ""),
                        "name": name,
                        "pity": pity,
                        "outcome": str(raw.get("outcome") or ""),
                        "is_off_banner": bool(raw.get("isOffBanner", raw.get("is_off_banner", False))),
                        "is_up": bool(raw.get("isUp", raw.get("is_up", False))),
                        "order_no": _int(raw.get("orderNo", raw.get("order_no")), 0),
                        "cum_pulls": _int(raw.get("cumPulls", raw.get("cum_pulls")), 0),
                        "visual_group": str(raw.get("visualGroup", raw.get("visual_group", "")) or ""),
                        "ambiguous": bool(raw.get("ambiguous", False)),
                        "alternatives": [str(x) for x in alternatives if x is not None],
                        "pool_start": raw.get("poolStart", raw.get("pool_start")),
                        "pool_end": raw.get("poolEnd", raw.get("pool_end")),
                        "feature_code": str(raw.get("featureCode", raw.get("feature_code", "")) or ""),
                        "image_sha256": str(raw.get("imageSha256", raw.get("image_sha256", "")) or ""),
                        "source_name": str(raw.get("sourceName", raw.get("source_name", "")) or ""),
                        "imported_at": raw.get("importedAt") or raw.get("imported_at"),
                    }
                )
            if clean:
                result[uid] = clean
        return result

    def _normalize_backup_snapshots(self, payload) -> dict[str, list[dict]]:
        """提取完整截图快照；旧备份没有 screenshot_snapshots 时返回空字典。"""
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                return {}
        if not isinstance(payload, dict) or not isinstance(payload.get("accounts"), list):
            return {}
        result: dict[str, list[dict]] = {}
        for acc in payload["accounts"]:
            if not isinstance(acc, dict):
                continue
            uid = str(acc.get("uid") or "").strip()
            items = acc.get("screenshot_snapshots")
            if not uid or not isinstance(items, list):
                continue
            clean_snapshots = []
            for raw in items:
                if not isinstance(raw, dict):
                    continue
                pid = canonical_pool(raw.get("poolType", raw.get("pool_type")))
                if pid is None:
                    continue
                total = _int(raw.get("totalPulls", raw.get("total_pulls")), 0)
                raw_cards = raw.get("cards")
                if total <= 0 or not isinstance(raw_cards, list):
                    continue
                start = raw.get("start")
                end = raw.get("end")
                cards = []
                for card in raw_cards:
                    if not isinstance(card, dict):
                        continue
                    name = str(card.get("name") or "").strip()
                    pity = _int(card.get("pity"), 0)
                    if not name or pity <= 0:
                        continue
                    quality = _int(card.get("quality"), 5)
                    if quality != 5:
                        continue
                    alternatives = card.get("alternatives") or []
                    if isinstance(alternatives, str):
                        try:
                            alternatives = json.loads(alternatives)
                        except json.JSONDecodeError:
                            alternatives = []
                    if not isinstance(alternatives, list):
                        alternatives = []
                    cards.append(
                        {
                            "name": name,
                            "resource_id": str(card.get("resource_id", card.get("resourceId", "")) or ""),
                            "quality": 5,
                            "resource_type": str(card.get("resource_type", card.get("resourceType", "")) or ""),
                            "pity": pity,
                            "outcome": str(card.get("outcome") or ""),
                            "is_off_banner": bool(card.get("is_off_banner", card.get("isOffBanner", False))),
                            "is_up": bool(card.get("is_up", card.get("isUp", False))),
                            "order_no": _int(card.get("order_no", card.get("orderNo")), 0),
                            "cum_pulls": _int(card.get("cum_pulls", card.get("cumPulls")), 0),
                            "visual_group": str(card.get("visual_group", card.get("visualGroup", "")) or ""),
                            "ambiguous": bool(card.get("ambiguous", False)),
                            "alternatives": [str(x) for x in alternatives if x is not None],
                            "pool_start": card.get("pool_start") or start,
                            "pool_end": card.get("pool_end") or end,
                        }
                    )
                if not cards:
                    continue
                current = _int(raw.get("currentPity", raw.get("current_pity")), -1)
                if current < 0:
                    current = total - sum(int(card["pity"]) for card in cards)
                clean_snapshots.append(
                    {
                        "pool_type": int(pid),
                        "title": str(raw.get("title") or POOLS[pid]["name"]),
                        "start": start,
                        "end": end,
                        "total_pulls": total,
                        "five_stars": len(cards),
                        "current_pity": current,
                        "cards": cards,
                        "feature_code": str(raw.get("featureCode", raw.get("feature_code", "")) or ""),
                        "source_name": str(raw.get("sourceName", raw.get("source_name", "")) or ""),
                        "image_sha256": str(raw.get("imageSha256", raw.get("image_sha256", "")) or ""),
                        "imported_at": raw.get("importedAt") or raw.get("imported_at"),
                    }
                )
            if clean_snapshots:
                result[uid] = clean_snapshots
        return result

    def _merge_snapshot_backup_tx(
        self, conn: sqlite3.Connection, uid: str, snapshots: list[dict], now: str
    ) -> int:
        added = 0
        for item in snapshots:
            sha = str(item.get("image_sha256") or "")
            if sha:
                exists = conn.execute(
                    """
                    SELECT 1 FROM screenshot_pools
                    WHERE uid=? AND pool_type=? AND image_sha256=? LIMIT 1
                    """,
                    (uid, int(item["pool_type"]), sha),
                ).fetchone()
                if exists:
                    continue
            self._ensure_account(conn, uid, now, "backup")
            conn.execute(
                """
                INSERT INTO screenshot_pools(
                    uid, import_id, pool_type, title, start, end, total_pulls,
                    five_stars, current_pity, cards_json, feature_code, source_name,
                    image_sha256, imported_at
                ) VALUES(?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    int(item["pool_type"]),
                    str(item.get("title") or ""),
                    item.get("start"),
                    item.get("end"),
                    int(item.get("total_pulls") or 0),
                    int(item.get("five_stars") or len(item.get("cards") or [])),
                    item.get("current_pity"),
                    json.dumps(item.get("cards") or [], ensure_ascii=False),
                    str(item.get("feature_code") or ""),
                    str(item.get("source_name") or ""),
                    sha,
                    item.get("imported_at") or now,
                ),
            )
            added += 1
        return added

    def _merge_screenshot_backup_tx(self, conn: sqlite3.Connection, uid: str, items: list[dict], now: str) -> dict:
        existing = self._supplements_by_pool_conn(conn, uid)
        counts: dict[tuple[str, int, bool], int] = defaultdict(int)
        for pool_items in existing.values():
            for item in pool_items:
                key = (
                    str(item.get("visual_group") or ("name:" + str(item.get("name") or ""))),
                    int(item.get("pity") or 0),
                    bool(item.get("is_off_banner")),
                )
                counts[key] += 1
        added = 0
        duplicates = 0
        by_pool: dict[int, dict] = {}
        to_insert: list[dict] = []
        for item in items:
            pid = int(item["pool_type"])
            row = by_pool.setdefault(
                pid,
                {
                    "id": pid,
                    "name": POOLS[pid]["name"],
                    "incoming": 0,
                    "added": 0,
                    "duplicates": 0,
                },
            )
            row["incoming"] += 1
            key = (
                str(item.get("visual_group") or ("name:" + str(item.get("name") or ""))),
                int(item.get("pity") or 0),
                bool(item.get("is_off_banner")),
            )
            if counts.get(key):
                counts[key] -= 1
                duplicates += 1
                row["duplicates"] += 1
                continue
            to_insert.append(item)
            added += 1
            row["added"] += 1

        if not items:
            return {"added": 0, "duplicates": 0, "incoming": 0, "by_pool": []}
        self._ensure_account(conn, uid, now, "backup")
        feature_code = next((str(x.get("feature_code") or "") for x in items if x.get("feature_code")), "")
        image_sha = next((str(x.get("image_sha256") or "") for x in items if x.get("image_sha256")), "")
        cursor = conn.execute(
            """
            INSERT INTO screenshot_imports(uid, imported_at, feature_code, source_name, image_sha256,
                                           screenshot_count, added_count, duplicate_count, message, detail_json)
            VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                now,
                feature_code,
                "本地存档恢复",
                image_sha,
                len(items),
                added,
                duplicates,
                "本地存档恢复截图补充五星",
                json.dumps(list(by_pool.values()), ensure_ascii=False),
            ),
        )
        import_id = cursor.lastrowid
        for item in to_insert:
            conn.execute(
                """
                INSERT INTO screenshot_records(
                    uid, import_id, pool_type, resource_id, quality, resource_type, name,
                    pity, outcome, is_off_banner, is_up, order_no, cum_pulls,
                    visual_group, ambiguous, alternatives_json, pool_start, pool_end,
                    feature_code, image_sha256, source_name, imported_at
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    import_id,
                    int(item["pool_type"]),
                    str(item.get("resource_id") or ""),
                    int(item.get("quality") or 5),
                    str(item.get("resource_type") or ""),
                    str(item.get("name") or ""),
                    int(item.get("pity") or 0),
                    str(item.get("outcome") or ""),
                    1 if item.get("is_off_banner") else 0,
                    1 if item.get("is_up") else 0,
                    int(item.get("order_no") or 0),
                    int(item.get("cum_pulls") or 0),
                    str(item.get("visual_group") or ""),
                    1 if item.get("ambiguous") else 0,
                    json.dumps(item.get("alternatives") or [], ensure_ascii=False),
                    item.get("pool_start"),
                    item.get("pool_end"),
                    str(item.get("feature_code") or ""),
                    str(item.get("image_sha256") or ""),
                    str(item.get("source_name") or ""),
                    item.get("imported_at") or now,
                ),
            )
        return {"added": added, "duplicates": duplicates, "incoming": len(items), "by_pool": list(by_pool.values())}

    def merge_backup(self, payload) -> dict:
        accounts = self._normalize_backup_payload(payload)
        screenshot_accounts = self._normalize_backup_screenshots(payload)
        snapshot_accounts = self._normalize_backup_snapshots(payload)
        if not accounts and not screenshot_accounts and not snapshot_accounts:
            raise StoreError("存档文件中没有可导入的抽卡记录。", "empty_backup")
        all_uids: list[str] = []
        for uid, _ in accounts:
            if uid not in all_uids:
                all_uids.append(uid)
        for uid in list(screenshot_accounts.keys()) + list(snapshot_accounts.keys()):
            if uid not in all_uids:
                all_uids.append(uid)
        results = []
        total_added = 0
        total_dup = 0
        total_incoming = 0
        shot_added = 0
        shot_dup = 0
        shot_incoming = 0
        snapshot_added = 0
        with self._write_lock:
            now = local_now_iso()
            with self._connect() as conn:
                for uid in all_uids:
                    existing = conn.execute(
                        "SELECT (SELECT COUNT(*) FROM records WHERE uid=?) + "
                        "(SELECT COUNT(*) FROM screenshot_records WHERE uid=?) AS c",
                        (uid, uid),
                    ).fetchone()["c"]
                    if existing:
                        self.write_backup(uid, "before_restore")
                with conn:
                    shot_results: dict[str, dict] = {}
                    for uid, by_pool in accounts:
                        res = self._merge_uid_tx(conn, uid, by_pool, "backup", now, "导入本地存档")
                        results.append(res)
                        total_added += res["added"]
                        total_dup += res["duplicates"]
                        total_incoming += res["incoming"]
                    for uid, items in screenshot_accounts.items():
                        shot = self._merge_screenshot_backup_tx(conn, uid, items, now)
                        shot_results[uid] = shot
                        shot_added += shot["added"]
                        shot_dup += shot["duplicates"]
                        shot_incoming += shot["incoming"]
                    for uid, snapshots in snapshot_accounts.items():
                        snapshot_added += self._merge_snapshot_backup_tx(conn, uid, snapshots, now)
                    for uid in all_uids:
                        self._purge_superseded_screenshots_tx(conn, uid)
                    # 截图专属账号（无官方逐抽记录）也要显示在合并结果里。
                    results_by_uid = {str(r["uid"]): r for r in results}
                    for uid in all_uids:
                        if uid not in results_by_uid:
                            item = {
                                "uid": uid,
                                "incoming": 0,
                                "added": 0,
                                "duplicates": 0,
                                "total_records": 0,
                                "by_pool": [],
                                "screenshot_removed": 0,
                            }
                            results.append(item)
                            results_by_uid[uid] = item
                        target = results_by_uid[uid]
                        counts = conn.execute(
                            "SELECT (SELECT COUNT(*) FROM records WHERE uid=?) AS official, "
                            "(SELECT COUNT(*) FROM screenshot_records WHERE uid=?) AS shots",
                            (uid, uid),
                        ).fetchone()
                        target["total_records"] = int(counts["official"] or 0)
                        target["total_screenshot_records"] = int(counts["shots"] or 0)
                        shot = shot_results.get(uid) or {}
                        target["screenshot_added"] = int(shot.get("added") or 0)
                        target["screenshot_duplicates"] = int(shot.get("duplicates") or 0)
                        target["screenshot_incoming"] = int(shot.get("incoming") or 0)
                    self._set_meta(conn, "active_uid", all_uids[0])
        return {
            "accounts": results,
            "added": total_added,
            "duplicates": total_dup,
            "incoming": total_incoming,
            "screenshot_added": shot_added,
            "screenshot_duplicates": shot_dup,
            "screenshot_incoming": shot_incoming,
            "screenshot_snapshots_added": snapshot_added,
            "source": "backup",
        }

    # ------------------------------------------------------------------ wipe
    def wipe_account(self, uid: str, confirmation: str) -> dict:
        uid = str(uid or "").strip()
        if not uid:
            raise StoreError("缺少账号 UID。", "invalid_uid")
        if str(confirmation or "").strip() != uid:
            raise StoreError("确认信息不匹配，未清空任何数据。请输入完整 UID 以确认。", "confirmation_mismatch")
        with self._write_lock:
            with self._connect() as conn:
                exists = conn.execute("SELECT 1 FROM accounts WHERE uid=?", (uid,)).fetchone()
                if not exists:
                    raise StoreError("找不到该账号的本地记录。", "not_found")
                backup = self.write_backup(uid, "before_wipe")
                with conn:
                    conn.execute("DELETE FROM records WHERE uid=?", (uid,))
                    conn.execute("DELETE FROM imports WHERE uid=?", (uid,))
                    conn.execute("DELETE FROM screenshot_records WHERE uid=?", (uid,))
                    conn.execute("DELETE FROM screenshot_pools WHERE uid=?", (uid,))
                    conn.execute("DELETE FROM screenshot_imports WHERE uid=?", (uid,))
                    conn.execute("DELETE FROM accounts WHERE uid=?", (uid,))
                    if self._get_meta(conn, "active_uid") == uid:
                        conn.execute("DELETE FROM meta WHERE key='active_uid'")
        return {"uid": uid, "backup": backup}

    # ---------------------------------------------------------------- imports
    def list_imports(self, uid: str | None = None, limit: int = 12) -> list[dict]:
        with self._connect() as conn:
            if uid:
                rows = conn.execute(
                    "SELECT * FROM imports WHERE uid=? ORDER BY id DESC LIMIT ?", (uid, limit)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM imports ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            try:
                item["by_pool"] = json.loads(item.pop("detail_json") or "[]")
            except json.JSONDecodeError:
                item["by_pool"] = []
            out.append(item)
        return out

    # ----------------------------------------------------------------- state
    def get_state(self, uid: str | None = None) -> dict:
        with self._connect() as conn:
            accounts = self._account_rows(conn)
            active = self.resolve_active_uid(conn, uid)
            snapshots = self._latest_screenshot_snapshots_conn(conn, active) if active else {}
        if active:
            records_by_pool = self.load_records_by_pool(active)
        else:
            records_by_pool = {}
        pools = analyze_all(records_by_pool)
        full_history_available = False
        if snapshots:
            for idx, pool in enumerate(pools):
                snapshot = snapshots.get(int(pool["id"]))
                if not snapshot:
                    continue
                merged = apply_screenshot_history(
                    pool, records_by_pool.get(int(pool["id"]), []), snapshot
                )
                if merged.get("screenshot_history"):
                    full_history_available = True
                pools[idx] = merged
            if full_history_available:
                firsts = [str(p["first_time"]) for p in pools if p.get("first_time")]
                lasts = [str(p["last_time"]) for p in pools if p.get("last_time")]
                if firsts and lasts:
                    for acc in accounts:
                        if acc["uid"] == active:
                            acc["first_time"] = min(firsts)
                            acc["last_time"] = max(lasts)
                            break
        overall = build_overall(pools)
        active_account = next((a for a in accounts if a["uid"] == active), None)
        return {
            "ok": True,
            "generated_at": local_now_iso(),
            "accounts": accounts,
            "active_uid": active,
            "pools": pools,
            "overall": overall,
            "recent_imports": self.list_imports(active, limit=12) if active else [],
            "backup_count": self.backup_count(),
            "screenshot_count": int(active_account["screenshot_count"]) if active_account else 0,
            "full_history_available": full_history_available,
        }

    def get_records_page(
        self,
        uid: str | None,
        *,
        pool: int | None = None,
        rarity: int | None = None,
        q: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        page = max(1, _int(page, 1))
        page_size = min(200, max(1, _int(page_size, 50)))
        if not uid:
            return {
                "uid": None,
                "items": [],
                "total": 0,
                "all_total": 0,
                "page": page,
                "page_size": page_size,
                "pages": 0,
                "counts": {},
            }
        all_records = self.load_all_records(uid)
        all_total = len(all_records)
        by_pool: dict[int, list[dict]] = {}
        for rec in all_records:
            by_pool.setdefault(int(rec["pool_type"]), []).append(rec)

        enriched_by_id: dict[int, dict] = {}
        for pid, recs in by_pool.items():
            analysis = analyze_pool(pid, recs)
            for cyc in analysis["five_star_records"]:
                enriched_by_id[int(cyc["id"])] = cyc

        merged: list[dict] = []
        for rec in all_records:
            item = dict(rec)
            item["pool_name"] = POOLS.get(int(item["pool_type"]), {}).get("name", "未知卡池")
            if int(item["quality"]) == 5 and int(item["id"]) in enriched_by_id:
                extra = enriched_by_id[int(item["id"])]
                for key in ("pity", "outcome", "is_off_banner", "is_up", "is_guaranteed", "is_fifty", "order_no"):
                    item[key] = extra.get(key)
            merged.append(item)

        pool_counts: dict[str, int] = {}
        rarity_counts: dict[str, int] = {}
        for rec in merged:
            pool_counts[str(rec["pool_type"])] = pool_counts.get(str(rec["pool_type"]), 0) + 1
            rarity_counts[str(rec["quality"])] = rarity_counts.get(str(rec["quality"]), 0) + 1

        # 按时间升序 key 反向得到最新在前；排序键与保底计算一致
        from .analytics import chronological_key

        merged.sort(key=chronological_key, reverse=True)

        filtered = merged
        if pool is not None:
            filtered = [r for r in filtered if int(r["pool_type"]) == pool]
        if rarity is not None:
            filtered = [r for r in filtered if int(r["quality"]) == rarity]
        if q:
            needle = str(q).strip().lower()
            filtered = [r for r in filtered if needle in str(r["name"]).lower()]

        total = len(filtered)
        pages = (total + page_size - 1) // page_size if total else 0
        if pages and page > pages:
            page = pages
        start = (page - 1) * page_size
        items = filtered[start : start + page_size]
        return {
            "uid": uid,
            "items": items,
            "total": total,
            "all_total": all_total,
            "page": page,
            "page_size": page_size,
            "pages": pages,
            "counts": {"pools": pool_counts, "rarities": rarity_counts},
        }
