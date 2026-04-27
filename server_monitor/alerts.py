"""Alert engine — evaluates rules against metrics and triggers notifications."""

import logging
import time
from typing import Callable, List

from .collector import MetricSnapshot
from .storage import SQLiteStore

logger = logging.getLogger(__name__)

NotificationCallback = Callable[[str], None]


def _get_metric_value(snapshot: MetricSnapshot, metric_path: str) -> float:
    """Extract a value from a snapshot using dot notation like 'cpu.percent'."""
    parts = metric_path.split(".")
    if len(parts) < 2:
        raise ValueError(f"Invalid metric path: {metric_path}")
    category = parts[0]
    field = parts[1]

    if category == "cpu":
        return snapshot.cpu.get(field, 0.0)
    elif category == "memory":
        return snapshot.memory.get(field, 0.0)
    elif category == "disk":
        if field == "percent":
            disks = snapshot.disk
            return max((d.get("percent", 0) for d in disks), default=0.0)
        return 0.0
    elif category == "network":
        return snapshot.network.get(field, 0.0)
    return 0.0


class AlertEngine:
    """Evaluates alert rules against metric snapshots."""

    def __init__(self, store: SQLiteStore, cooldown_seconds: float = 60):
        self.store = store
        self.cooldown = cooldown_seconds
        self._last_fired: dict[int, float] = {}
        self._callbacks: List[NotificationCallback] = []

    def add_callback(self, callback: NotificationCallback):
        self._callbacks.append(callback)

    def evaluate(self, snapshot: MetricSnapshot):
        rules = self.store.get_alert_rules()
        for rule in rules:
            if not rule["enabled"]:
                continue
            if rule["id"] in self._last_fired:
                if time.time() - self._last_fired[rule["id"]] < self.cooldown:
                    continue

            try:
                value = _get_metric_value(snapshot, rule["metric"])
            except (ValueError, KeyError):
                continue

            triggered = False
            if rule["condition"] == "gt" and value > rule["threshold"]:
                triggered = True
            elif rule["condition"] == "lt" and value < rule["threshold"]:
                triggered = True

            if triggered:
                message = (
                    f"Alert: {rule['name']} — {rule['metric']} is {value:.1f} "
                    f"({rule['condition']} {rule['threshold']})"
                )
                self.store.add_alert_event(
                    rule_id=rule["id"],
                    metric=rule["metric"],
                    value=value,
                    message=message,
                )
                self._last_fired[rule["id"]] = time.time()
                logger.warning(message)
                for cb in self._callbacks:
                    try:
                        cb(message)
                    except Exception:
                        logger.exception("Notification callback failed")


class NotificationChannel:
    """Built-in notification channels."""

    @staticmethod
    def terminal(message: str):
        """Print alert to terminal with timestamp."""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"\n🚨 [{timestamp}] {message}\n")

    @staticmethod
    def webhook(url: str):
        """Create a webhook notification callback."""
        import urllib.request
        import json

        def _send(message: str):
            payload = json.dumps({"text": message}).encode()
            req = urllib.request.Request(
                url, data=payload,
                headers={"Content-Type": "application/json"},
            )
            try:
                urllib.request.urlopen(req, timeout=5)
            except Exception as e:
                logger.error(f"Webhook notification failed: {e}")

        return _send
