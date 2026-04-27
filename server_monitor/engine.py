"""Background collection engine — runs metrics collection on a schedule."""

import logging
import threading
import time
from typing import Optional

from .alerts import AlertEngine
from .collector import MetricsCollector, MetricSnapshot
from .storage import RingBuffer, SQLiteStore

logger = logging.getLogger(__name__)


class MonitorEngine:
    """Orchestrates metric collection, storage, and alert evaluation."""

    def __init__(
        self,
        collect_interval: float = 2.0,
        persist_interval: float = 30.0,
        retention_hours: float = 168,
        db_path: str = "server_monitor.db",
        process_count: int = 10,
    ):
        self.collect_interval = collect_interval
        self.persist_interval = persist_interval
        self.retention_hours = retention_hours

        self.collector = MetricsCollector(process_count=process_count)
        self.ring_buffer = RingBuffer(maxlen=3600)
        self.store = SQLiteStore(db_path=db_path)
        self.alerts = AlertEngine(store=self.store)

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._latest: Optional[MetricSnapshot] = None
        self._sse_clients: list[threading.Event] = []
        self._sse_lock = threading.Lock()

    @property
    def latest_snapshot(self) -> Optional[MetricSnapshot]:
        return self._latest

    def register_sse_client(self) -> threading.Event:
        event = threading.Event()
        with self._sse_lock:
            self._sse_clients.append(event)
        return event

    def unregister_sse_client(self, event: threading.Event):
        with self._sse_lock:
            if event in self._sse_clients:
                self._sse_clients.remove(event)

    def _notify_sse_clients(self):
        with self._sse_lock:
            for event in self._sse_clients:
                event.set()

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info(
            "Monitor engine started "
            f"(collect={self.collect_interval}s, persist={self.persist_interval}s)"
        )

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("Monitor engine stopped")

    def _run_loop(self):
        last_persist = 0.0
        last_cleanup = 0.0

        while self._running:
            try:
                snapshot = self.collector.collect()
                self._latest = snapshot

                # In-memory ring buffer
                self.ring_buffer.append(snapshot)

                # Persist to SQLite periodically
                now = snapshot.timestamp
                if now - last_persist >= self.persist_interval:
                    self.store.save_metric(snapshot)
                    last_persist = now

                # Cleanup old data daily
                if now - last_cleanup >= 86400:
                    self.store.cleanup_old_metrics(self.retention_hours)
                    last_cleanup = now

                # Evaluate alert rules
                self.alerts.evaluate(snapshot)

                # Notify SSE clients
                self._notify_sse_clients()

            except Exception:
                logger.exception("Error in collection loop")

            time.sleep(self.collect_interval)
