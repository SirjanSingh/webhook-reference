"""Orders and the deliveries they came from, in SQLite."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from typing import Any, Literal

Outcome = Literal["stored", "duplicate", "conflict"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
  id          TEXT PRIMARY KEY,
  sender      TEXT NOT NULL,
  total_cents INTEGER NOT NULL,
  currency    TEXT NOT NULL,
  received_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS deliveries (
  sender      TEXT NOT NULL,
  delivery_id TEXT NOT NULL,
  body_hash   TEXT NOT NULL,
  order_id    TEXT NOT NULL,
  received_at REAL NOT NULL,
  PRIMARY KEY (sender, delivery_id)
);
"""


class OrderStore:
    def __init__(self, path: str) -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._lock = threading.Lock()

    def record(self, sender: str, delivery_id: str, body: bytes, now: float) -> tuple[Outcome, str]:
        """Store the order of a delivery once. The delivery and its order are written together."""
        order = json.loads(body)
        body_hash = hashlib.sha256(body).hexdigest()
        with self._lock, self._conn:
            seen = self._conn.execute(
                "SELECT body_hash, order_id FROM deliveries WHERE sender = ? AND delivery_id = ?",
                (sender, delivery_id),
            ).fetchone()
            if seen:
                return ("duplicate" if seen["body_hash"] == body_hash else "conflict"), seen["order_id"]
            taken = self._conn.execute(
                "SELECT sender, total_cents, currency FROM orders WHERE id = ?", (order["id"],)
            ).fetchone()
            if taken and tuple(taken) != (sender, order["total_cents"], order["currency"]):
                return "conflict", order["id"]
            self._conn.execute(
                "INSERT OR IGNORE INTO orders VALUES (?, ?, ?, ?, ?)",
                (order["id"], sender, order["total_cents"], order["currency"], now),
            )
            self._conn.execute(
                "INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)",
                (sender, delivery_id, body_hash, order["id"], now),
            )
        return ("duplicate" if taken else "stored"), order["id"]

    def get(self, order_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(row) if row else None

    def ping(self) -> bool:
        try:
            with self._lock:
                self._conn.execute("SELECT 1 FROM orders LIMIT 1")
        except sqlite3.Error:
            return False
        return True

    def close(self) -> None:
        self._conn.close()
