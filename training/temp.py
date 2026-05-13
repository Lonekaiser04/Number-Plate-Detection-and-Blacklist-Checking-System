# """
# import_csv_to_db.py
# -------------------
# Reads blacklist.csv and inserts all entries into the SQLite database.

# Usage:
#     python import_csv_to_db.py

# Run this from inside your License_PD/ folder, or adjust the paths below.
# """

# import csv
# import os
# import sqlite3
# import re
# import sys

# # ── Paths — adjust if needed ──────────────────────────────────────────
# BASE_DIR  = os.path.dirname(os.path.abspath(__file__))

# CSV_PATH = r"C:\Users\HP\Desktop\License_PD\data\blacklist.csv"
# DB_PATH  = r"C:\Users\HP\Desktop\License_PD\data\license_pd.db"


# def clean_plate(plate: str) -> str:
#     """Strip spaces and non-alphanumeric characters, uppercase."""
#     return re.sub(r'[^A-Z0-9]', '', plate.upper().strip())


# def read_csv(path: str) -> list[dict]:
#     """Read the CSV and return a list of {plate_number, reason} dicts."""
#     rows = []
#     with open(path, newline='', encoding='utf-8-sig') as f:   # utf-8-sig handles BOM
#         reader = csv.DictReader(f)

#         # Normalize column names (handle case differences)
#         for row in reader:
#             keys = {k.lower().strip(): v.strip() for k, v in row.items()}

#             # Accept both 'PlateNumber' and 'plate_number' etc.
#             plate  = keys.get('platenumber') or keys.get('plate_number') or keys.get('plate') or ''
#             reason = keys.get('reason') or keys.get('remarks') or 'Unknown'

#             plate = clean_plate(plate)
#             if plate:
#                 rows.append({'plate_number': plate, 'reason': reason})

#     return rows


# def ensure_table(conn: sqlite3.Connection):
#     """Create the blacklist table if it doesn't exist yet."""
#     conn.execute("""
#         CREATE TABLE IF NOT EXISTS blacklist (
#             id           INTEGER PRIMARY KEY AUTOINCREMENT,
#             plate_number TEXT    NOT NULL UNIQUE,
#             reason       TEXT    NOT NULL,
#             added_by     TEXT    DEFAULT 'csv_import',
#             added_at     TEXT    DEFAULT (datetime('now','localtime')),
#             is_active    INTEGER DEFAULT 1
#         )
#     """)
#     conn.commit()


# def import_rows(conn: sqlite3.Connection, rows: list[dict]) -> tuple[int, int, int]:
#     """
#     Insert rows using UPSERT logic.
#     Returns (inserted, updated, skipped).
#     """
#     inserted = updated = skipped = 0

#     for r in rows:
#         plate  = r['plate_number']
#         reason = r['reason']

#         existing = conn.execute(
#             "SELECT id, reason, is_active FROM blacklist WHERE plate_number = ?", (plate,)
#         ).fetchone()

#         if existing is None:
#             # Brand new entry
#             conn.execute(
#                 "INSERT INTO blacklist (plate_number, reason, added_by) VALUES (?, ?, 'csv_import')",
#                 (plate, reason)
#             )
#             inserted += 1
#             print(f"  [INSERT]  {plate:15}  —  {reason}")

#         elif existing['reason'] != reason or existing['is_active'] == 0:
#             # Exists but reason changed or was soft-deleted — update it
#             conn.execute(
#                 """UPDATE blacklist
#                    SET reason = ?, is_active = 1, added_by = 'csv_import',
#                        added_at = datetime('now','localtime')
#                    WHERE plate_number = ?""",
#                 (reason, plate)
#             )
#             updated += 1
#             print(f"  [UPDATE]  {plate:15}  —  {reason}")

#         else:
#             skipped += 1
#             print(f"  [SKIP]    {plate:15}  (already up-to-date)")

#     conn.commit()
#     return inserted, updated, skipped


# def main():
#     # ── Validate paths ────────────────────────────────────────────────
#     if not os.path.exists(CSV_PATH):
#         print(f"❌  CSV not found: {CSV_PATH}")
#         print("    Edit CSV_PATH at the top of this script.")
#         sys.exit(1)

#     os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

#     print(f"📄  Reading CSV  : {CSV_PATH}")
#     print(f"🗄️  Database     : {DB_PATH}")
#     print("-" * 55)

#     # ── Read CSV ──────────────────────────────────────────────────────
#     try:
#         rows = read_csv(CSV_PATH)
#     except Exception as e:
#         print(f"❌  Failed to read CSV: {e}")
#         sys.exit(1)

#     if not rows:
#         print("⚠️  No valid rows found in CSV. Check column names (PlateNumber, Reason).")
#         sys.exit(0)

#     print(f"📋  Found {len(rows)} rows in CSV\n")

#     # ── Connect & import ──────────────────────────────────────────────
#     conn = sqlite3.connect(DB_PATH)
#     conn.row_factory = sqlite3.Row
#     conn.execute("PRAGMA journal_mode=WAL")

#     try:
#         ensure_table(conn)
#         inserted, updated, skipped = import_rows(conn, rows)
#     finally:
#         conn.close()

#     # ── Summary ───────────────────────────────────────────────────────
#     print("\n" + "=" * 55)
#     print(f"✅  Import complete!")
#     print(f"    Inserted : {inserted}")
#     print(f"    Updated  : {updated}")
#     print(f"    Skipped  : {skipped}")
#     print(f"    Total    : {len(rows)}")
#     print("=" * 55)


# if __name__ == "__main__":
#     main()


"""
insert_plates.py
----------------
Inserts the 13 plate numbers (read from vehicle images) into the SQLite blacklist DB.

Usage:
    python insert_plates.py

Run from inside your License_PD/ folder.
"""

import sqlite3
import os
import re
import sys

# ── Path to your DB ───────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = r"C:\Users\HP\Desktop\License_PD\data\blacklist.csv"
DB_PATH  = r"C:\Users\HP\Desktop\License_PD\data\license_pd.db"


# ── Plate data from images ────────────────────────────────────────────
PLATES = [
    # (plate_number,   reason,                  state)
    ("MH47N4570",  "Under Investigation",   "Maharashtra"),
    ("MH01AE8017", "Under Investigation",   "Maharashtra"),
    ("MH20EE7598", "Under Investigation",   "Maharashtra"),
    ("MH46X9996",  "Under Investigation",   "Maharashtra"),
    ("GJ15CD0564", "Under Investigation",   "Gujarat"),
    ("JK01AB1234", "Stolen Vehicle",        "Jammu & Kashmir"),
    ("JK08D4356",  "Seized by Police",      "Jammu & Kashmir"),
    ("DL6CAB123X", "Under Investigation",   "Delhi"),
    ("PB08CO3690", "Under Investigation",   "Punjab"),
    ("MH46BF2342", "Under Investigation",   "Maharashtra"),
    ("MH02BG9542", "Under Investigation",   "Maharashtra"),
    ("TN66U8215",  "Under Investigation",   "Tamil Nadu"),
    ("AP31AT5064", "Under Investigation",   "Andhra Pradesh"),
]


def clean_plate(plate: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', plate.upper().strip())


def insert_plates(db_path: str = DB_PATH, plates: list = PLATES):
    """
    Insert plates into the blacklist table.
    Uses UPSERT — safe to run multiple times (no duplicates).
    Returns dict with counts: inserted, updated, skipped.
    """
    if not os.path.exists(db_path):
        print(f"❌  DB not found: {db_path}")
        print("    Run your app first so the DB gets created, then re-run this script.")
        sys.exit(1)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")

    inserted = updated = skipped = 0

    try:
        for plate_raw, reason, state in plates:
            plate = clean_plate(plate_raw)
            if not plate:
                continue

            existing = conn.execute(
                "SELECT id, reason, is_active FROM blacklist WHERE plate_number = ?",
                (plate,)
            ).fetchone()

            if existing is None:
                conn.execute(
                    """INSERT INTO blacklist (plate_number, reason, added_by)
                       VALUES (?, ?, ?)""",
                    (plate, reason, f"image_scan_{state.replace(' ','_').lower()}")
                )
                inserted += 1
                print(f"  [INSERT]  {plate:<14}  {reason:<25}  ({state})")

            elif existing["reason"] != reason or existing["is_active"] == 0:
                conn.execute(
                    """UPDATE blacklist
                       SET reason=?, is_active=1, added_by=?,
                           added_at=datetime('now','localtime')
                       WHERE plate_number=?""",
                    (reason, f"image_scan_{state.replace(' ','_').lower()}", plate)
                )
                updated += 1
                print(f"  [UPDATE]  {plate:<14}  {reason:<25}  ({state})")

            else:
                skipped += 1
                print(f"  [SKIP]    {plate:<14}  already in DB")

        conn.commit()

    finally:
        conn.close()

    return {"inserted": inserted, "updated": updated, "skipped": skipped}


# ── Run directly ──────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"🗄️  Database : {DB_PATH}")
    print(f"📋  Plates   : {len(PLATES)}")
    print("-" * 60)

    result = insert_plates()

    print("\n" + "=" * 60)
    print(f"✅  Done!")
    print(f"    Inserted : {result['inserted']}")
    print(f"    Updated  : {result['updated']}")
    print(f"    Skipped  : {result['skipped']}")
    print("=" * 60)