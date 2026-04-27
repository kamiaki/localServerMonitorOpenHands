"""Tests for the alert engine."""

import os
import tempfile
import time

from server_monitor.alerts import AlertEngine, _get_metric_value
from server_monitor.collector import MetricsCollector
from server_monitor.storage import SQLiteStore


def test_get_metric_value():
    collector = MetricsCollector()
    snapshot = collector.collect()

    cpu_pct = _get_metric_value(snapshot, "cpu.percent")
    assert 0 <= cpu_pct <= 100

    mem_pct = _get_metric_value(snapshot, "memory.percent")
    assert 0 <= mem_pct <= 100

    disk_pct = _get_metric_value(snapshot, "disk.percent")
    assert disk_pct >= 0


def test_alert_engine_no_rules():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        store = SQLiteStore(db_path)
        engine = AlertEngine(store)
        collector = MetricsCollector()

        engine.evaluate(collector.collect())
        assert len(store.get_alert_events()) == 0
    finally:
        os.unlink(db_path)


def test_alert_engine_triggers():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        store = SQLiteStore(db_path)
        engine = AlertEngine(store, cooldown_seconds=0)
        collector = MetricsCollector()

        # Rule: CPU% > -1 (always triggers since CPU is always >= 0)
        store.create_alert_rule("CPU Alert", "cpu.percent", "gt", -1.0)

        engine.evaluate(collector.collect())
        events = store.get_alert_events()
        assert len(events) == 1
        assert "cpu.percent" in events[0]["metric"]
    finally:
        os.unlink(db_path)


def test_alert_engine_cooldown():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        store = SQLiteStore(db_path)
        engine = AlertEngine(store, cooldown_seconds=60)
        collector = MetricsCollector()

        store.create_alert_rule("CPU Alert", "cpu.percent", "gt", -1.0)

        # First evaluation should fire
        engine.evaluate(collector.collect())
        assert len(store.get_alert_events()) == 1

        # Second evaluation immediately after should NOT fire (cooldown)
        engine.evaluate(collector.collect())
        assert len(store.get_alert_events()) == 1
    finally:
        os.unlink(db_path)


def test_notification_callback():
    received = []

    def callback(message: str):
        received.append(message)

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    try:
        store = SQLiteStore(db_path)
        engine = AlertEngine(store, cooldown_seconds=0)
        engine.add_callback(callback)
        collector = MetricsCollector()

        store.create_alert_rule("CPU Alert", "cpu.percent", "gt", -1.0)
        engine.evaluate(collector.collect())

        assert len(received) == 1
        assert "CPU Alert" in received[0]
    finally:
        os.unlink(db_path)
