"""Tests for the metrics collector."""

from server_monitor.collector import MetricsCollector, collect_system_info


def test_collect_all_metric_categories():
    c = MetricsCollector()
    m = c.collect()

    assert m.timestamp > 0
    assert 0 <= m.cpu["percent"] <= 100
    assert len(m.cpu["cores"]) > 0
    assert len(m.cpu["load_avg"]) == 3

    assert m.memory["total"] > 0
    assert m.memory["available"] > 0
    assert 0 <= m.memory["percent"] <= 100

    assert len(m.disk) > 0
    for disk in m.disk:
        assert disk["mount"] != ""
        assert disk["total"] > 0

    assert m.network["bytes_sent"] >= 0
    assert m.network["bytes_recv"] >= 0

    assert len(m.processes) > 0
    assert m.processes[0]["pid"] > 0
    assert m.processes[0]["name"] != ""

    # Dict serialization
    d = m.to_dict()
    assert d["timestamp"] == m.timestamp
    assert d["cpu"]["percent"] == m.cpu["percent"]


def test_collector_process_limit():
    c = MetricsCollector(process_count=3)
    m = c.collect()
    assert len(m.processes) <= 3


def test_system_info():
    info = collect_system_info()
    assert info["hostname"] != ""
    assert info["os"] != ""
    assert info["uptime_seconds"] > 0
    assert info["cpu_count"] > 0
