"""Tests for storage layer."""

import os
import tempfile
import time

from server_monitor.collector import MetricsCollector
from server_monitor.storage import RingBuffer, SQLiteStore


def test_ring_buffer():
    rb = RingBuffer(maxlen=5)
    collector = MetricsCollector()

    for _ in range(10):
        rb.append(collector.collect())

    assert len(rb) == 5  # maxlen enforced

    all_items = rb.get_all()
    assert len(all_items) == 5

    latest = rb.latest()
    assert latest is not None
    assert latest["timestamp"] > 0


def test_ring_buffer_get_since():
    rb = RingBuffer(maxlen=100)
    collector = MetricsCollector()

    for _ in range(5):
        rb.append(collector.collect())
        time.sleep(0.05)

    now = time.time()
    recent = rb.get_since(now - 60)
    assert len(recent) == 5

    future = rb.get_since(now + 9999)
    assert len(future) == 0


def test_sqlite_store_crud():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        store = SQLiteStore(db_path)
        collector = MetricsCollector()

        # Save metrics
        m = collector.collect()
        store.save_metric(m)

        metrics = store.get_metrics(since=0)
        assert len(metrics) == 1

        # Alert rules CRUD
        rule_id = store.create_alert_rule(
            "Test Rule", "cpu.percent", "gt", 90.0
        )
        assert rule_id > 0

        rules = store.get_alert_rules()
        assert len(rules) == 1
        assert rules[0]["name"] == "Test Rule"

        # Update
        store.update_alert_rule(rule_id, threshold=95.0, enabled=False)
        rules = store.get_alert_rules()
        assert rules[0]["threshold"] == 95.0
        assert rules[0]["enabled"] is False

        # Delete
        store.delete_alert_rule(rule_id)
        assert len(store.get_alert_rules()) == 0

        # Alert events
        event_id = store.add_alert_event(
            1, "cpu.percent", 95.0, "High CPU usage"
        )
        assert event_id > 0

        events = store.get_alert_events()
        assert len(events) == 1
        assert events[0]["acknowledged"] is False

        # Acknowledge
        store.acknowledge_alert(event_id)
        events = store.get_alert_events()
        assert events[0]["acknowledged"] is True

    finally:
        os.unlink(db_path)
