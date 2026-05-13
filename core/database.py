"""
database.py
-----------
SQLite-based database manager.
Handles:
  - Blacklist CRUD (replaces blacklist.csv)
  - Detection logs (every scan is saved)
  - Query helpers for Streamlit dashboard
"""

import sqlite3
import os
import re
import threading
from datetime import datetime
from contextlib import contextmanager

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import BASE_DIR

DB_PATH = os.path.join(BASE_DIR, "data", "license_pd.db")

# Thread-local storage for connections (safe in multi-threaded environments)
_local = threading.local()


@contextmanager
def get_conn():
    """Context manager: yields a connection, commits on success, rolls back on error."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # better concurrency
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create tables if they don't exist and seed default data."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS blacklist (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT NOT NULL UNIQUE,
                reason       TEXT NOT NULL,
                added_by     TEXT DEFAULT 'admin',
                added_at     TEXT DEFAULT (datetime('now','localtime')),
                is_active    INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS detection_logs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                detected_at     TEXT DEFAULT (datetime('now','localtime')),
                plate_text      TEXT NOT NULL,
                status          TEXT NOT NULL,   -- 'clean' | 'blacklisted' | 'unreadable' | 'error'
                reason          TEXT,
                is_blacklisted  INTEGER DEFAULT 0,
                confidence      REAL,
                image_filename  TEXT,
                processing_time REAL,
                location        TEXT,
                operator        TEXT DEFAULT 'system'
            );

            CREATE INDEX IF NOT EXISTS idx_blacklist_plate   ON blacklist(plate_number);
            CREATE INDEX IF NOT EXISTS idx_logs_plate        ON detection_logs(plate_text);
            CREATE INDEX IF NOT EXISTS idx_logs_status       ON detection_logs(status);
            CREATE INDEX IF NOT EXISTS idx_logs_detected_at  ON detection_logs(detected_at);
        """)
        _seed_default_blacklist(conn)
    print(f"[DB] Database ready at {DB_PATH}")


def _seed_default_blacklist(conn):
    """Insert default entries only if blacklist is empty."""
    count = conn.execute("SELECT COUNT(*) FROM blacklist").fetchone()[0]
    if count > 0:
        return

    defaults = [
        ("JK14SU3550", "Duplicate Number Plate"),
        ("JK08XP1434", "Unregistered Vehicle"),
        ("JK20RX9430", "Hit & Run Suspect"),
        ("JK20CC2643", "Unpaid Traffic Fines"),
        ("JK08MR8826", "Hit & Run Suspect"),
        ("JK01HJ7301", "Illegal Modification"),
        ("JK07TS5341", "Unpaid Traffic Fines"),
        ("JK08D4356",  "Seized by Police"),
        ("JK01AB1234", "Stolen Vehicle"),
        ("JK08VE7000", "Seized by Police"),
        ("JK02BJ7997", "Expired Insurance"),
        ("JK07NS5433", "Unregistered Vehicle"),
        ("JK06OF8846", "Under Investigation"),
        ("JK05XM7966", "Unregistered Vehicle"),
        ("JK14JR8482", "Hit & Run Suspect"),
        ("JK07PW9956", "Expired Insurance"),
        ("JK05FO9372", "Stolen Vehicle"),
        ("JK04LC7399", "Unregistered Vehicle"),
        ("JK08D4356",  "Seized by Police"),
        
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO blacklist (plate_number, reason) VALUES (?, ?)",
        defaults,
    )
    print(f"[DB] Seeded {len(defaults)} default blacklist entries")


# ── Blacklist CRUD ────────────────────────────────────────────────────

def blacklist_check(plate_text: str, fuzzy_threshold: float = 0.85) -> tuple[bool, str]:
    """
    Returns (is_blacklisted, reason).
    First tries exact match, then fuzzy using difflib.
    """
    if not plate_text or plate_text in ("UNREADABLE", "ERROR"):
        return False, ""

    from difflib import SequenceMatcher
    clean = re.sub(r'[^A-Z0-9]', '', plate_text.upper())

    with get_conn() as conn:
        # Exact match
        row = conn.execute(
            "SELECT reason FROM blacklist WHERE plate_number = ? AND is_active = 1",
            (clean,)
        ).fetchone()
        if row:
            return True, row["reason"]

        # Fuzzy match
        rows = conn.execute(
            "SELECT plate_number, reason FROM blacklist WHERE is_active = 1"
        ).fetchall()
        for r in rows:
            ratio = SequenceMatcher(None, clean, r["plate_number"]).ratio()
            if ratio >= fuzzy_threshold:
                return True, r["reason"]

    return False, ""


def blacklist_add(plate_number: str, reason: str, added_by: str = "admin") -> bool:
    """Add or re-activate a blacklist entry. Returns True on success."""
    clean = re.sub(r'[^A-Z0-9]', '', plate_number.upper())
    if not clean:
        return False
    try:
        with get_conn() as conn:
            conn.execute("""
                INSERT INTO blacklist (plate_number, reason, added_by, is_active)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(plate_number) DO UPDATE SET
                    reason    = excluded.reason,
                    added_by  = excluded.added_by,
                    added_at  = datetime('now','localtime'),
                    is_active = 1
            """, (clean, reason, added_by))
        return True
    except Exception as e:
        print(f"[DB] blacklist_add error: {e}")
        return False


def blacklist_remove(plate_number: str) -> bool:
    """Soft-delete: set is_active = 0."""
    clean = re.sub(r'[^A-Z0-9]', '', plate_number.upper())
    try:
        with get_conn() as conn:
            conn.execute(
                "UPDATE blacklist SET is_active = 0 WHERE plate_number = ?",
                (clean,)
            )
        return True
    except Exception as e:
        print(f"[DB] blacklist_remove error: {e}")
        return False


def blacklist_get_all(active_only: bool = True):
    """Return all blacklist entries as a list of dicts."""
    with get_conn() as conn:
        query = "SELECT * FROM blacklist"
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY added_at DESC"
        rows = conn.execute(query).fetchall()
        return [dict(r) for r in rows]


def blacklist_count() -> int:
    with get_conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM blacklist WHERE is_active = 1"
        ).fetchone()[0]


# ── Detection Logs ────────────────────────────────────────────────────

def log_detection(
    plate_text: str,
    status: str,
    reason: str = "",
    is_blacklisted: bool = False,
    confidence: float = None,
    image_filename: str = None,
    processing_time: float = None,
    location: str = None,
    operator: str = "system",
) -> int:
    """Save a detection result. Returns the new row id."""
    try:
        with get_conn() as conn:
            cur = conn.execute("""
                INSERT INTO detection_logs
                    (plate_text, status, reason, is_blacklisted,
                     confidence, image_filename, processing_time, location, operator)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                plate_text, status, reason, int(is_blacklisted),
                confidence, image_filename, processing_time, location, operator
            ))
            return cur.lastrowid
    except Exception as e:
        print(f"[DB] log_detection error: {e}")
        return -1


def logs_get_recent(limit: int = 100, status_filter: str = None):
    """Return recent detection logs as list of dicts."""
    with get_conn() as conn:
        if status_filter:
            rows = conn.execute(
                "SELECT * FROM detection_logs WHERE status = ? ORDER BY detected_at DESC LIMIT ?",
                (status_filter, limit)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM detection_logs ORDER BY detected_at DESC LIMIT ?",
                (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


def logs_get_stats():
    """Return aggregate stats for the dashboard."""
    with get_conn() as conn:
        total     = conn.execute("SELECT COUNT(*) FROM detection_logs").fetchone()[0]
        blacklisted = conn.execute(
            "SELECT COUNT(*) FROM detection_logs WHERE is_blacklisted = 1"
        ).fetchone()[0]
        clean     = conn.execute(
            "SELECT COUNT(*) FROM detection_logs WHERE status = 'clean'"
        ).fetchone()[0]
        unreadable = conn.execute(
            "SELECT COUNT(*) FROM detection_logs WHERE status = 'unreadable'"
        ).fetchone()[0]
        today     = conn.execute(
            "SELECT COUNT(*) FROM detection_logs WHERE date(detected_at) = date('now','localtime')"
        ).fetchone()[0]
        return {
            "total": total,
            "blacklisted": blacklisted,
            "clean": clean,
            "unreadable": unreadable,
            "today": today,
            "blacklist_size": blacklist_count(),
        }


def logs_get_hourly_counts(days: int = 7):
    """Return detection counts grouped by hour for the last N days."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT strftime('%Y-%m-%d %H:00', detected_at) AS hour,
                   COUNT(*) AS count,
                   SUM(is_blacklisted) AS blacklisted
            FROM detection_logs
            WHERE detected_at >= datetime('now', ?, 'localtime')
            GROUP BY hour
            ORDER BY hour
        """, (f"-{days} days",)).fetchall()
        return [dict(r) for r in rows]


def logs_search(plate_query: str):
    """Search logs by partial plate number."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM detection_logs WHERE plate_text LIKE ? ORDER BY detected_at DESC LIMIT 200",
            (f"%{plate_query.upper()}%",)
        ).fetchall()
        return [dict(r) for r in rows]
