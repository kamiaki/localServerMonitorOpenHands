"""Data storage — in-memory ring buffer + SQLite persistence."""

import json
import sqlite3
import threading
import time
from collections import deque
from typing import Callable, List, Optional

from .collector import MetricSnapshot


class RingBuffer:
    """Thread-safe in-memory ring buffer for recent metrics."""

    def __init__(self, maxlen: int = 3600):
        self._buffer: deque = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def append(self, snapshot: MetricSnapshot):
        with self._lock:
            self._buffer.append(snapshot.to_dict())

    def get_all(self) -> List[dict]:
        with self._lock:
            return list(self._buffer)

    def get_since(self, since: float) -> List[dict]:
        with self._lock:
            return [m for m in self._buffer if m["timestamp"] >= since]

    def latest(self) -> Optional[dict]:
        with self._lock:
            return self._buffer[-1] if self._buffer else None

    def __len__(self):
        with self._lock:
            return len(self._buffer)


class SQLiteStore:
    """Persistent storage for historical metrics and alerts."""

    def __init__(self, db_path: str = "server_monitor.db"):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        with self._lock, sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS metrics (
                    timestamp REAL PRIMARY KEY,
                    data TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS alert_rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    condition TEXT NOT NULL,
                    threshold REAL NOT NULL,
                    enabled INTEGER DEFAULT 1
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS alert_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rule_id INTEGER,
                    metric TEXT NOT NULL,
                    value REAL NOT NULL,
                    message TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    acknowledged INTEGER DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_metrics_time ON metrics(timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_alerts_time ON alert_events(timestamp)
            """)

    def save_metric(self, snapshot: MetricSnapshot):
        with self._lock, sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO metrics (timestamp, data) VALUES (?, ?)",
                (snapshot.timestamp, json.dumps(snapshot.to_dict())),
            )

    def get_metrics(self, since: float, until: Optional[float] = None) -> List[dict]:
        if until is None:
            until = time.time()
        with self._lock, sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT data FROM metrics WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
                (since, until),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def get_latest_metric_time(self) -> Optional[float]:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT timestamp FROM metrics ORDER BY timestamp DESC LIMIT 1"
            ).fetchone()
        return row[0] if row else None

    def cleanup_old_metrics(self, retention_hours: float = 168):
        cutoff = time.time() - retention_hours * 3600
        with self._lock, sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM metrics WHERE timestamp < ?", (cutoff,))
            conn.execute("DELETE FROM alert_events WHERE timestamp < ?", (cutoff,))

    # Alert rules
    def get_alert_rules(self) -> List[dict]:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT id, name, metric, condition, threshold, enabled FROM alert_rules"
            ).fetchall()
        return [
            {"id": r[0], "name": r[1], "metric": r[2], "condition": r[3],
             "threshold": r[4], "enabled": bool(r[5])}
            for r in rows
        ]

    def create_alert_rule(self, name: str, metric: str, condition: str,
                          threshold: float) -> int:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO alert_rules (name, metric, condition, threshold) VALUES (?, ?, ?, ?)",
                (name, metric, condition, threshold),
            )
            return cur.lastrowid

    def update_alert_rule(self, rule_id: int, **kwargs) -> bool:
        allowed = {"name", "metric", "condition", "threshold", "enabled"}
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return False
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [rule_id]
        with self._lock, sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                f"UPDATE alert_rules SET {set_clause} WHERE id = ?", values
            )
            return cur.rowcount > 0

    def delete_alert_rule(self, rule_id: int) -> bool:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            cur = conn.execute("DELETE FROM alert_rules WHERE id = ?", (rule_id,))
            return cur.rowcount > 0

    # Alert events
    def add_alert_event(self, rule_id: int, metric: str, value: float,
                        message: str) -> int:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO alert_events (rule_id, metric, value, message, timestamp) VALUES (?, ?, ?, ?, ?)",
                (rule_id, metric, value, message, time.time()),
            )
            return cur.lastrowid

    def get_alert_events(self, limit: int = 100) -> List[dict]:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT id, rule_id, metric, value, message, timestamp, acknowledged "
                "FROM alert_events ORDER BY timestamp DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {"id": r[0], "rule_id": r[1], "metric": r[2], "value": r[3],
             "message": r[4], "timestamp": r[5], "acknowledged": bool(r[6])}
            for r in rows
        ]

    def acknowledge_alert(self, event_id: int) -> bool:
        with self._lock, sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                "UPDATE alert_events SET acknowledged = 1 WHERE id = ?", (event_id,)
            )
            return cur.rowcount > 0
