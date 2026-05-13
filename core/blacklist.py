"""
blacklist.py
------------
Thin wrapper around database.py for backwards-compatibility.
The actual storage is now SQLite (not CSV).
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.database import blacklist_check, blacklist_count, init_db


class BlacklistManager:
    """Drop-in replacement for the old CSV-based BlacklistManager."""

    def __init__(self):
        init_db()
        count = blacklist_count()
        print(f"[Blacklist] SQLite ready — {count} active entries")

    # Keep old .df attribute shape for any code that reads len(blacklist.df)
    class _FakeDF:
        def __init__(self, count):
            self._count = count
        def __len__(self):
            return self._count

    @property
    def df(self):
        return self._FakeDF(blacklist_count())

    def check(self, plate_text: str) -> tuple[bool, str]:
        """Returns (is_blacklisted, reason) — same interface as before."""
        return blacklist_check(plate_text)

    def reload(self):
        """No-op: SQLite reads live data on every check."""
        pass
