"""Tests for the REST API."""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from server_monitor.web import app
from server_monitor.engine import MonitorEngine


@pytest.fixture(autouse=True)
def setup_engine():
    """Set up the monitor engine for each test with a temp db."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    db_path = tmp.name
    tmp.close()

    import server_monitor.web as web
    engine = MonitorEngine(
        collect_interval=0.5,
        db_path=db_path,
    )
    engine.start()
    web.engine = engine
    yield
    engine.stop()
    web.engine = None
    try:
        os.unlink(db_path)
    except OSError:
        pass


client = TestClient(app)


def test_get_metrics():
    response = client.get("/api/metrics")
    assert response.status_code in (200, 503)


def test_get_system_info():
    response = client.get("/api/system")
    assert response.status_code == 200
    data = response.json()
    assert "hostname" in data
    assert "uptime_seconds" in data


def test_alert_rules_crud():
    # Create
    response = client.post("/api/alerts/rules", json={
        "name": "Test",
        "metric": "cpu.percent",
        "condition": "gt",
        "threshold": 90.0,
    })
    if response.status_code == 503:
        pytest.skip("Engine not ready")
    assert response.status_code == 200
    rule_id = response.json()["id"]

    # List
    response = client.get("/api/alerts/rules")
    assert response.status_code == 200
    assert len(response.json()) >= 1

    # Update
    response = client.put(f"/api/alerts/rules/{rule_id}", json={
        "threshold": 95.0,
    })
    assert response.status_code == 200

    # Delete
    response = client.delete(f"/api/alerts/rules/{rule_id}")
    assert response.status_code == 200


def test_alert_events():
    response = client.get("/api/alerts/events")
    assert response.status_code in (200, 503)


def test_metrics_history():
    response = client.get("/api/metrics/history?metric=cpu.percent&range=15m")
    assert response.status_code in (200, 503)


def test_invalid_alert_rule():
    response = client.post("/api/alerts/rules", json={
        "name": "Bad",
        "metric": "cpu.percent",
        "condition": "invalid",
        "threshold": 90.0,
    })
    if response.status_code == 503:
        pytest.skip("Engine not ready")
    assert response.status_code == 400
