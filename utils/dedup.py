"""
Bounded Deduplication Sets
LRU-based dedup that doesn't grow forever.
Persists across restarts via SQLite.
"""
import sqlite3
import time
from collections import OrderedDict
from typing import Optional


class BoundedDedup:
    """LRU dedup set with optional SQLite persistence."""

    def __init__(self, max_size: int = 10_000, db_path: Optional[str] = None, table: str = "seen"):
        self._cache: OrderedDict[str, float] = OrderedDict()
        self._max_size = max_size
        self._db_path = db_path
        self._table = table

        if db_path:
            self._init_db()
            self._load_from_db()

    def _init_db(self):
        conn = sqlite3.connect(self._db_path)
        conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {self._table} (
                key TEXT PRIMARY KEY,
                seen_at REAL
            )
        """)
        conn.commit()
        conn.close()

    def _load_from_db(self):
        conn = sqlite3.connect(self._db_path)
        rows = conn.execute(
            f"SELECT key, seen_at FROM {self._table} ORDER BY seen_at DESC LIMIT ?",
            (self._max_size,),
        ).fetchall()
        conn.close()

        # Load in reverse order so newest is last (LRU ordering)
        for key, seen_at in reversed(rows):
            self._cache[key] = seen_at

    def contains(self, key: str) -> bool:
        """Check if key has been seen."""
        if key in self._cache:
            self._cache.move_to_end(key)
            return True
        return False

    def add(self, key: str) -> bool:
        """Add key. Returns True if new, False if already seen."""
        if key in self._cache:
            self._cache.move_to_end(key)
            return False

        now = time.time()
        self._cache[key] = now

        # Evict oldest if over capacity
        while len(self._cache) > self._max_size:
            evicted_key, _ = self._cache.popitem(last=False)
            if self._db_path:
                self._db_delete(evicted_key)

        # Persist
        if self._db_path:
            self._db_insert(key, now)

        return True

    def _db_insert(self, key: str, seen_at: float):
        try:
            conn = sqlite3.connect(self._db_path)
            conn.execute(
                f"INSERT OR REPLACE INTO {self._table} (key, seen_at) VALUES (?, ?)",
                (key, seen_at),
            )
            conn.commit()
            conn.close()
        except Exception:
            pass

    def _db_delete(self, key: str):
        try:
            conn = sqlite3.connect(self._db_path)
            conn.execute(f"DELETE FROM {self._table} WHERE key = ?", (key,))
            conn.commit()
            conn.close()
        except Exception:
            pass

    def __len__(self) -> int:
        return len(self._cache)

    def __contains__(self, key: str) -> bool:
        return self.contains(key)
