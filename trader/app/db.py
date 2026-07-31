"""SQLite persistence layer. Plain sqlite3 with a small migration list — no ORM."""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import config

_local = threading.local()

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS strategy_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        params_json TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS picks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scan_date TEXT NOT NULL,
        symbol TEXT NOT NULL,
        score REAL NOT NULL,
        breakdown_json TEXT NOT NULL DEFAULT '{}',
        entry_price REAL NOT NULL,
        stop_price REAL NOT NULL,
        target_price REAL NOT NULL,
        shares INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        note TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        UNIQUE(scan_date, symbol)
    )""",
    """CREATE TABLE IF NOT EXISTS positions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pick_id INTEGER,
        symbol TEXT NOT NULL,
        shares INTEGER NOT NULL,
        entry_price REAL NOT NULL,
        entry_date TEXT NOT NULL,
        stop_price REAL NOT NULL,
        target_price REAL NOT NULL,
        stop_order_id TEXT,
        target_order_id TEXT,
        status TEXT NOT NULL DEFAULT 'open',
        exit_price REAL,
        exit_date TEXT,
        exit_reason TEXT,
        dry_run INTEGER NOT NULL DEFAULT 1
    )""",
    """CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        broker_order_id TEXT,
        position_id INTEGER,
        symbol TEXT NOT NULL,
        side TEXT NOT NULL,
        order_type TEXT NOT NULL,
        qty INTEGER NOT NULL,
        limit_price REAL,
        stop_price REAL,
        status TEXT NOT NULL DEFAULT 'submitted',
        filled_price REAL,
        dry_run INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS day_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        trade_date TEXT NOT NULL,
        symbol TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS equity_snapshots (
        snap_date TEXT PRIMARY KEY,
        equity REAL NOT NULL,
        cash REAL NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS event_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts TEXT NOT NULL,
        level TEXT NOT NULL DEFAULT 'info',
        message TEXT NOT NULL
    )""",
]


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_conn(db_path: Path | None = None) -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        path = db_path or config.db_path()
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        _local.conn = conn
        init_db(conn)
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    for stmt in SCHEMA:
        conn.execute(stmt)
    conn.commit()


@contextmanager
def tx(conn: sqlite3.Connection | None = None):
    c = conn or get_conn()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise


# ---- settings helpers -------------------------------------------------------

def get_setting(key: str, default: str | None = None) -> str | None:
    row = get_conn().execute("SELECT value FROM app_settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with tx() as c:
        c.execute(
            "INSERT INTO app_settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


def log_event(message: str, level: str = "info") -> None:
    with tx() as c:
        c.execute(
            "INSERT INTO event_log(ts, level, message) VALUES(?, ?, ?)",
            (utcnow(), level, message),
        )


# ---- strategy helpers -------------------------------------------------------

def get_active_strategy() -> dict | None:
    row = get_conn().execute(
        "SELECT * FROM strategy_versions WHERE active=1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if not row:
        return None
    return {"id": row["id"], "name": row["name"], "params": json.loads(row["params_json"]),
            "created_at": row["created_at"]}


def save_strategy(name: str, params: dict) -> int:
    with tx() as c:
        c.execute("UPDATE strategy_versions SET active=0 WHERE active=1")
        cur = c.execute(
            "INSERT INTO strategy_versions(name, params_json, active, created_at) VALUES(?, ?, 1, ?)",
            (name, json.dumps(params, indent=2), utcnow()),
        )
        return cur.lastrowid
