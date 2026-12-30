"""SQLite database and domain layer for 一盞照明公司 (OneLight Lighting)."""

from __future__ import annotations

import hmac
import json
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "onelight.db"
SEED_PATH = DATA_DIR / "clients_seed.json"

ADMIN_USERNAME = "kmtiger"
ADMIN_PASSWORD = "km@iger"
ADMIN_DISPLAY_NAME = "翁戰虎（業務負責人）"

VALID_STATUSES = ("待處理", "已派工", "處理中", "已完工", "已結案")

PRODUCT_MODELS = (
    "艾迪森 2尺×2尺 輕鋼架節能平板燈 36W（標準款）",
    "艾迪森 2尺×2尺 輕鋼架護眼平板燈 40W（低眩光 UGR<19）",
    "艾迪森 1尺×4尺 輕鋼架節能平板燈 36W（長型款）",
    "艾迪森 節能平板燈專用驅動電源（變壓器）",
    "其他照明燈具 / 不確定型號",
)

ISSUE_TYPES = (
    "燈具不亮 / 無法啟動",
    "燈光閃爍 / 頻閃異常",
    "亮度明顯衰退 / 局部暗區",
    "驅動電源異常 / 異音",
    "輕鋼架固定 / 安裝結構調整",
    "其他異常問題",
)

TAIPEI_DISTRICTS = (
    "中正區",
    "大同區",
    "中山區",
    "松山區",
    "大安區",
    "萬華區",
    "信義區",
    "士林區",
    "北投區",
    "內湖區",
    "南港區",
    "文山區",
)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_code TEXT NOT NULL,
                district TEXT NOT NULL,
                name TEXT NOT NULL,
                tax_id TEXT DEFAULT '',
                contact_name TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                fax TEXT DEFAULT '',
                address TEXT DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_clients_code ON clients (UPPER(client_code));
            CREATE INDEX IF NOT EXISTS idx_clients_district ON clients (district);

            CREATE TABLE IF NOT EXISTS repairs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_no TEXT NOT NULL UNIQUE,
                client_id INTEGER NOT NULL,
                client_code TEXT NOT NULL,
                contact_name TEXT NOT NULL,
                contact_phone TEXT NOT NULL,
                install_location TEXT NOT NULL,
                product_model TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                issue_type TEXT NOT NULL,
                description TEXT NOT NULL,
                preferred_time TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT '待處理',
                scheduled_date TEXT DEFAULT '',
                admin_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_repairs_client ON repairs (client_id);
            CREATE INDEX IF NOT EXISTS idx_repairs_status ON repairs (status);

            CREATE TABLE IF NOT EXISTS repair_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repair_id INTEGER NOT NULL,
                actor_role TEXT NOT NULL,
                actor_name TEXT NOT NULL,
                status_from TEXT DEFAULT '',
                status_to TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (repair_id) REFERENCES repairs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_repair_logs_repair ON repair_logs (repair_id);

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                role TEXT NOT NULL,
                client_id INTEGER,
                username TEXT NOT NULL,
                display_name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
            );
            """
        )

        client_count = conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
        if client_count == 0 and SEED_PATH.exists():
            with open(SEED_PATH, encoding="utf-8") as f:
                seed_clients = json.load(f)
            conn.executemany(
                """
                INSERT INTO clients (client_code, district, name, tax_id, contact_name, phone, fax, address)
                VALUES (:client_code, :district, :name, :tax_id, :contact_name, :phone, :fax, :address)
                """,
                seed_clients,
            )

        repair_count = conn.execute("SELECT COUNT(*) FROM repairs").fetchone()[0]
        if repair_count == 0:
            _seed_sample_repairs(conn)

        conn.commit()
    finally:
        conn.close()


def _seed_sample_repairs(conn: sqlite3.Connection) -> None:
    """Seed realistic initial repair tickets across Taipei clients for immediate verification."""
    samples = [
        {
            "client_code": "C1381",
            "install_location": "門市一樓調劑區上方",
            "product_model": "艾迪森 2尺×2尺 輕鋼架節能平板燈 36W（標準款）",
            "quantity": 2,
            "issue_type": "燈光閃爍 / 頻閃異常",
            "description": "櫃檯旁兩盞平板燈開機約 10 分鐘後會微幅閃爍，希望安排平日下午檢修。",
            "preferred_time": "平日下午 14:00 - 17:00",
            "status": "已派工",
            "scheduled_date": "2027-01-04 14:30",
            "admin_note": "已備妥艾迪森原廠驅動電源與平板燈組，翁戰虎將於 1/4 下午 14:30 到場檢測更換。",
            "days_ago": 1,
        },
        {
            "client_code": "C0032",
            "install_location": "8樓總部辦公區會議室 B",
            "product_model": "艾迪森 2尺×2尺 輕鋼架護眼平板燈 40W（低眩光 UGR<19）",
            "quantity": 1,
            "issue_type": "燈具不亮 / 無法啟動",
            "description": "會議室靠窗側一盞燈具完全無反應，已確認開關迴路正常。",
            "preferred_time": "平日上午 10:00 - 12:00",
            "status": "待處理",
            "scheduled_date": "",
            "admin_note": "",
            "days_ago": 0,
        },
        {
            "client_code": "C1438",
            "install_location": "2樓數學教室中央排",
            "product_model": "艾迪森 2尺×2尺 輕鋼架護眼平板燈 40W（低眩光 UGR<19）",
            "quantity": 3,
            "issue_type": "驅動電源異常 / 異音",
            "description": "上課安靜時可聽到天花板驅動器有些微高頻聲，請於白天空堂時間協助檢查。",
            "preferred_time": "平日上午 09:30 - 13:00（學生到班前）",
            "status": "處理中",
            "scheduled_date": "2026-12-31 10:00",
            "admin_note": "現場確認為 2 顆舊批次電源共振，已完成更換並持續測試穩定度。",
            "days_ago": 2,
        },
        {
            "client_code": "C383",
            "install_location": "一樓大班教室遊戲區",
            "product_model": "艾迪森 2尺×2尺 輕鋼架節能平板燈 36W（標準款）",
            "quantity": 2,
            "issue_type": "亮度明顯衰退 / 局部暗區",
            "description": "靠近走廊的兩盞平板燈明顯偏暗，色溫也與其他燈具略有差異。",
            "preferred_time": "週六上午 09:00 - 11:30",
            "status": "已完工",
            "scheduled_date": "2026-12-26 09:30",
            "admin_note": "已更換 2 組全新 4000K 自然光節能平板燈並完成照度檢測，全區亮度均勻正常。",
            "days_ago": 5,
        },
        {
            "client_code": "C784",
            "install_location": "B1 梯廳及管理室入口",
            "product_model": "艾迪森 1尺×4尺 輕鋼架節能平板燈 36W（長型款）",
            "quantity": 4,
            "issue_type": "燈具不亮 / 無法啟動",
            "description": "B1 梯廳長時間點亮之 4 盞平板燈故障，請協助保固內換新並提供完工單。",
            "preferred_time": "平日 09:00 - 17:00 皆可聯繫管理室",
            "status": "已結案",
            "scheduled_date": "2026-12-20 15:00",
            "admin_note": "已於 12/20 完工並由管委會張幹事簽收確認，列入年度保固追蹤。",
            "days_ago": 10,
        },
    ]

    now = datetime.now()
    for idx, item in enumerate(samples, start=1):
        client = conn.execute(
            "SELECT * FROM clients WHERE UPPER(client_code) = UPPER(?) LIMIT 1",
            (item["client_code"],),
        ).fetchone()
        if not client:
            continue
        created_dt = now - timedelta(days=item["days_ago"], hours=idx)
        updated_dt = created_dt + timedelta(hours=3)
        ticket_no = f"OL-{created_dt.strftime('%Y%m%d')}-{idx:03d}"
        cur = conn.execute(
            """
            INSERT INTO repairs (
                ticket_no, client_id, client_code, contact_name, contact_phone,
                install_location, product_model, quantity, issue_type, description,
                preferred_time, status, scheduled_date, admin_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticket_no,
                client["id"],
                client["client_code"],
                client["contact_name"] or "現場聯絡人",
                client["phone"] or "未填寫",
                item["install_location"],
                item["product_model"],
                item["quantity"],
                item["issue_type"],
                item["description"],
                item["preferred_time"],
                item["status"],
                item["scheduled_date"],
                item["admin_note"],
                created_dt.strftime("%Y-%m-%d %H:%M:%S"),
                updated_dt.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        repair_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO repair_logs (repair_id, actor_role, actor_name, status_from, status_to, note, created_at)
            VALUES (?, 'client', ?, '', '待處理', ?, ?)
            """,
            (
                repair_id,
                f"{client['name']}（{client['contact_name'] or '客戶端'}）",
                "客戶線上送出報修申請。",
                created_dt.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        if item["status"] != "待處理":
            conn.execute(
                """
                INSERT INTO repair_logs (repair_id, actor_role, actor_name, status_from, status_to, note, created_at)
                VALUES (?, 'admin', ?, '待處理', ?, ?, ?)
                """,
                (
                    repair_id,
                    ADMIN_DISPLAY_NAME,
                    item["status"],
                    item["admin_note"] or f"狀態更新為「{item['status']}」。",
                    updated_dt.strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )


def _generate_ticket_no(conn: sqlite3.Connection) -> str:
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"OL-{today}-"
    row = conn.execute(
        "SELECT ticket_no FROM repairs WHERE ticket_no LIKE ? ORDER BY ticket_no DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    if row:
        try:
            seq = int(row["ticket_no"].split("-")[-1]) + 1
        except ValueError:
            seq = 1
    else:
        seq = 1
    return f"{prefix}{seq:03d}"


def create_session(role: str, username: str, display_name: str, client_id: int | None = None) -> str:
    token = secrets.token_urlsafe(32)
    created = datetime.now()
    expires = created + timedelta(days=7)
    conn = get_conn()
    try:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now_str(),))
        conn.execute(
            """
            INSERT INTO sessions (token, role, client_id, username, display_name, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                token,
                role,
                client_id,
                username,
                display_name,
                created.strftime("%Y-%m-%d %H:%M:%S"),
                expires.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def get_session(token: str | None, expected_role: str) -> dict[str, Any] | None:
    if not token:
        return None
    conn = get_conn()
    try:
        row = conn.execute(
            """
            SELECT * FROM sessions
            WHERE token = ? AND role = ? AND expires_at >= ?
            """,
            (token, expected_role, now_str()),
        ).fetchone()
        if not row:
            return None
        sess = dict(row)
        if expected_role == "client" and sess["client_id"] is not None:
            client = conn.execute(
                "SELECT * FROM clients WHERE id = ?", (sess["client_id"],)
            ).fetchone()
            if not client:
                return None
            sess["client"] = dict(client)
        return sess
    finally:
        conn.close()


def delete_session(token: str | None) -> None:
    if not token:
        return
    conn = get_conn()
    try:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
    finally:
        conn.close()


def authenticate_admin(username: str, password: str) -> dict[str, Any] | None:
    u_ok = hmac.compare_digest(username.strip(), ADMIN_USERNAME)
    p_ok = hmac.compare_digest(password, ADMIN_PASSWORD)
    if not (u_ok and p_ok):
        return None
    token = create_session("admin", ADMIN_USERNAME, ADMIN_DISPLAY_NAME, client_id=None)
    return {
        "token": token,
        "role": "admin",
        "username": ADMIN_USERNAME,
        "display_name": ADMIN_DISPLAY_NAME,
    }


def authenticate_client(username: str, password: str, client_id: int | None = None) -> dict[str, Any]:
    u = username.strip()
    p = password.strip()
    if not u or not p or not hmac.compare_digest(u.upper(), p.upper()):
        return {"ok": False, "error": "帳號或密碼錯誤。客戶帳號與密碼皆為您的「客戶編號」（例如 C1381）。"}

    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM clients WHERE UPPER(client_code) = UPPER(?) ORDER BY id ASC",
            (u,),
        ).fetchall()
        if not rows:
            return {"ok": False, "error": "查無此客戶編號，請確認後再試或聯繫業務窗口翁戰虎。"}

        matches = [dict(r) for r in rows]
        if len(matches) > 1:
            if client_id is None:
                return {
                    "ok": False,
                    "needs_selection": True,
                    "companies": [
                        {
                            "id": m["id"],
                            "client_code": m["client_code"],
                            "name": m["name"],
                            "district": m["district"],
                            "address": m["address"],
                        }
                        for m in matches
                    ],
                }
            selected = next((m for m in matches if m["id"] == int(client_id)), None)
            if not selected:
                return {"ok": False, "error": "請選擇正確的公司名稱。"}
            target = selected
        else:
            target = matches[0]
    finally:
        conn.close()

    token = create_session("client", target["client_code"], target["name"], client_id=target["id"])
    return {
        "ok": True,
        "token": token,
        "client": target,
    }


def get_public_summary() -> dict[str, Any]:
    conn = get_conn()
    try:
        total_clients = conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
        dist_rows = conn.execute(
            "SELECT district, COUNT(*) as count FROM clients GROUP BY district ORDER BY count DESC"
        ).fetchall()
        return {
            "total_clients": total_clients,
            "district_count": len(dist_rows),
            "districts": [dict(r) for r in dist_rows],
            "product_models": list(PRODUCT_MODELS),
            "issue_types": list(ISSUE_TYPES),
        }
    finally:
        conn.close()


def _attach_logs(conn: sqlite3.Connection, repairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not repairs:
        return repairs
    ids = [r["id"] for r in repairs]
    placeholders = ",".join("?" for _ in ids)
    log_rows = conn.execute(
        f"SELECT * FROM repair_logs WHERE repair_id IN ({placeholders}) ORDER BY created_at DESC, id DESC",
        ids,
    ).fetchall()
    by_repair: dict[int, list[dict[str, Any]]] = {rid: [] for rid in ids}
    for lr in log_rows:
        by_repair[lr["repair_id"]].append(dict(lr))
    for r in repairs:
        r["logs"] = by_repair.get(r["id"], [])
    return repairs


def list_client_repairs(client_id: int) -> dict[str, Any]:
    """Strictly return repairs belonging ONLY to client_id."""
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT r.*, c.name AS client_name, c.district AS client_district, c.address AS client_address
            FROM repairs r
            JOIN clients c ON c.id = r.client_id
            WHERE r.client_id = ?
            ORDER BY r.created_at DESC, r.id DESC
            """,
            (client_id,),
        ).fetchall()
        repairs = _attach_logs(conn, [dict(r) for r in rows])
        counts = {s: 0 for s in VALID_STATUSES}
        for r in repairs:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        return {
            "repairs": repairs,
            "stats": {
                "total": len(repairs),
                "open": counts["待處理"] + counts["已派工"] + counts["處理中"],
                "completed": counts["已完工"] + counts["已結案"],
                "by_status": counts,
            },
        }
    finally:
        conn.close()


def create_repair(
    client_id: int,
    payload: dict[str, Any],
    actor_role: str = "client",
    actor_name: str | None = None,
) -> dict[str, Any]:
    conn = get_conn()
    try:
        client = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
        if not client:
            raise ValueError("找不到指定客戶資料")

        contact_name = str(payload.get("contact_name", "")).strip() or client["contact_name"] or "現場聯絡人"
        contact_phone = str(payload.get("contact_phone", "")).strip() or client["phone"] or ""
        install_location = str(payload.get("install_location", "")).strip()
        product_model = str(payload.get("product_model", "")).strip() or PRODUCT_MODELS[0]
        issue_type = str(payload.get("issue_type", "")).strip() or ISSUE_TYPES[0]
        description = str(payload.get("description", "")).strip()
        preferred_time = str(payload.get("preferred_time", "")).strip()
        try:
            quantity = max(1, min(999, int(payload.get("quantity", 1))))
        except (TypeError, ValueError):
            quantity = 1

        if not contact_phone:
            raise ValueError("請填寫聯絡電話")
        if not install_location:
            raise ValueError("請填寫燈具安裝位置（例如：二樓辦公區、門口櫃檯上方）")
        if not description:
            raise ValueError("請簡述燈具異常狀況")

        ts = now_str()
        ticket_no = _generate_ticket_no(conn)
        cur = conn.execute(
            """
            INSERT INTO repairs (
                ticket_no, client_id, client_code, contact_name, contact_phone,
                install_location, product_model, quantity, issue_type, description,
                preferred_time, status, scheduled_date, admin_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '待處理', '', '', ?, ?)
            """,
            (
                ticket_no,
                client["id"],
                client["client_code"],
                contact_name,
                contact_phone,
                install_location,
                product_model,
                quantity,
                issue_type,
                description,
                preferred_time,
                ts,
                ts,
            ),
        )
        repair_id = cur.lastrowid
        log_actor = actor_name or (
            ADMIN_DISPLAY_NAME if actor_role == "admin" else f"{client['name']}（{contact_name}）"
        )
        log_note = "管理員代客建立報修單。" if actor_role == "admin" else "客戶線上送出報修申請。"
        conn.execute(
            """
            INSERT INTO repair_logs (repair_id, actor_role, actor_name, status_from, status_to, note, created_at)
            VALUES (?, ?, ?, '', '待處理', ?, ?)
            """,
            (repair_id, actor_role, log_actor, log_note, ts),
        )
        conn.commit()

        row = conn.execute(
            """
            SELECT r.*, c.name AS client_name, c.district AS client_district, c.address AS client_address
            FROM repairs r
            JOIN clients c ON c.id = r.client_id
            WHERE r.id = ?
            """,
            (repair_id,),
        ).fetchone()
        return _attach_logs(conn, [dict(row)])[0]
    finally:
        conn.close()


def get_admin_overview() -> dict[str, Any]:
    conn = get_conn()
    try:
        total_clients = conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
        status_rows = conn.execute(
            "SELECT status, COUNT(*) as count FROM repairs GROUP BY status"
        ).fetchall()
        counts = {s: 0 for s in VALID_STATUSES}
        for sr in status_rows:
            counts[sr["status"]] = sr["count"]
        total_repairs = sum(counts.values())
        dist_rows = conn.execute(
            """
            SELECT c.district,
                   COUNT(DISTINCT c.id) AS client_count,
                   COUNT(r.id) AS repair_count
            FROM clients c
            LEFT JOIN repairs r ON r.client_id = c.id
            GROUP BY c.district
            ORDER BY client_count DESC
            """
        ).fetchall()
        return {
            "total_clients": total_clients,
            "total_repairs": total_repairs,
            "pending": counts["待處理"],
            "active": counts["已派工"] + counts["處理中"],
            "completed": counts["已完工"] + counts["已結案"],
            "by_status": counts,
            "districts": [dict(r) for r in dist_rows],
            "valid_statuses": list(VALID_STATUSES),
            "product_models": list(PRODUCT_MODELS),
            "issue_types": list(ISSUE_TYPES),
        }
    finally:
        conn.close()


def list_admin_repairs(
    status: str = "",
    district: str = "",
    query: str = "",
    client_id: int | None = None,
) -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        where = []
        params: list[Any] = []
        if status and status in VALID_STATUSES:
            where.append("r.status = ?")
            params.append(status)
        if district:
            where.append("c.district = ?")
            params.append(district)
        if client_id is not None:
            where.append("r.client_id = ?")
            params.append(client_id)
        if query:
            q = f"%{query.strip()}%"
            where.append(
                "(r.ticket_no LIKE ? OR r.client_code LIKE ? OR c.name LIKE ? "
                "OR r.contact_name LIKE ? OR r.contact_phone LIKE ? OR r.install_location LIKE ? "
                "OR r.description LIKE ?)"
            )
            params.extend([q] * 7)

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        rows = conn.execute(
            f"""
            SELECT r.*, c.name AS client_name, c.district AS client_district,
                   c.address AS client_address, c.tax_id AS client_tax_id
            FROM repairs r
            JOIN clients c ON c.id = r.client_id
            {where_sql}
            ORDER BY
                CASE r.status
                    WHEN '待處理' THEN 1
                    WHEN '已派工' THEN 2
                    WHEN '處理中' THEN 3
                    WHEN '已完工' THEN 4
                    ELSE 5
                END,
                r.updated_at DESC,
                r.id DESC
            """,
            params,
        ).fetchall()
        return _attach_logs(conn, [dict(r) for r in rows])
    finally:
        conn.close()


def update_admin_repair(repair_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    conn = get_conn()
    try:
        existing = conn.execute("SELECT * FROM repairs WHERE id = ?", (repair_id,)).fetchone()
        if not existing:
            raise KeyError("找不到該報修工單")

        new_status = str(payload.get("status", existing["status"])).strip()
        if new_status not in VALID_STATUSES:
            raise ValueError(f"無效的報修狀態：{new_status}")

        scheduled_date = str(payload.get("scheduled_date", existing["scheduled_date"])).strip()
        admin_note = str(payload.get("admin_note", existing["admin_note"])).strip()
        ts = now_str()

        conn.execute(
            """
            UPDATE repairs
            SET status = ?, scheduled_date = ?, admin_note = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, scheduled_date, admin_note, ts, repair_id),
        )

        status_changed = new_status != existing["status"]
        note_changed = admin_note != (existing["admin_note"] or "")
        sched_changed = scheduled_date != (existing["scheduled_date"] or "")
        if status_changed or note_changed or sched_changed:
            parts = []
            if status_changed:
                parts.append(f"狀態更新：{existing['status']} → {new_status}")
            if sched_changed and scheduled_date:
                parts.append(f"預約檢修時間：{scheduled_date}")
            if admin_note:
                parts.append(admin_note)
            log_text = "｜".join(parts) if parts else f"更新工單狀態為「{new_status}」"
            conn.execute(
                """
                INSERT INTO repair_logs (repair_id, actor_role, actor_name, status_from, status_to, note, created_at)
                VALUES (?, 'admin', ?, ?, ?, ?, ?)
                """,
                (repair_id, ADMIN_DISPLAY_NAME, existing["status"], new_status, log_text, ts),
            )
        conn.commit()

        row = conn.execute(
            """
            SELECT r.*, c.name AS client_name, c.district AS client_district,
                   c.address AS client_address, c.tax_id AS client_tax_id
            FROM repairs r
            JOIN clients c ON c.id = r.client_id
            WHERE r.id = ?
            """,
            (repair_id,),
        ).fetchone()
        return _attach_logs(conn, [dict(row)])[0]
    finally:
        conn.close()


def list_admin_clients(district: str = "", query: str = "") -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        where = []
        params: list[Any] = []
        if district:
            where.append("c.district = ?")
            params.append(district)
        if query:
            q = f"%{query.strip()}%"
            where.append(
                "(c.client_code LIKE ? OR c.name LIKE ? OR c.contact_name LIKE ? "
                "OR c.phone LIKE ? OR c.address LIKE ? OR c.tax_id LIKE ?)"
            )
            params.extend([q] * 6)
        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        rows = conn.execute(
            f"""
            SELECT c.*,
                   COUNT(r.id) AS repair_count,
                   SUM(CASE WHEN r.status IN ('待處理', '已派工', '處理中') THEN 1 ELSE 0 END) AS open_repair_count
            FROM clients c
            LEFT JOIN repairs r ON r.client_id = c.id
            {where_sql}
            GROUP BY c.id
            ORDER BY open_repair_count DESC, repair_count DESC, c.district ASC, c.client_code ASC
            """,
            params,
        ).fetchall()
        results = []
        for r in rows:
            item = dict(r)
            item["open_repair_count"] = item["open_repair_count"] or 0
            results.append(item)
        return results
    finally:
        conn.close()
