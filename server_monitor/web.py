"""FastAPI web application — REST API + SSE + Dashboard."""

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from .collector import collect_system_info
from .engine import MonitorEngine

logger = logging.getLogger(__name__)

app = FastAPI(title="Server Monitor", version="1.0.0")
engine: Optional[MonitorEngine] = None

HERE = Path(__file__).parent


# ─── API Models ───────────────────────────────────────────────

class AlertRuleCreate(BaseModel):
    name: str
    metric: str
    condition: str  # "gt" or "lt"
    threshold: float


class AlertRuleUpdate(BaseModel):
    name: Optional[str] = None
    metric: Optional[str] = None
    condition: Optional[str] = None
    threshold: Optional[float] = None
    enabled: Optional[bool] = None


# ─── REST Endpoints ──────────────────────────────────────────

@app.get("/api/metrics")
def get_current_metrics():
    """Get the latest metrics snapshot."""
    snapshot = engine.latest_snapshot if engine else None
    if not snapshot:
        raise HTTPException(status_code=503, detail="Metrics not yet available")
    return snapshot.to_dict()


@app.get("/api/metrics/history")
def get_metrics_history(
    metric: str = Query("cpu.percent"),
    range: str = Query("1h"),
):
    """Get historical metric data."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    range_seconds = {"15m": 900, "1h": 3600, "6h": 21600, "24h": 86400, "7d": 604800}
    seconds = range_seconds.get(range, 3600)
    since = time.time() - seconds

    # Try ring buffer first for recent data
    recent = engine.ring_buffer.get_since(since)

    # If we need more history, load from SQLite
    if len(recent) < 2:
        db_metrics = engine.store.get_metrics(since=since)
        # Merge, avoiding duplicates by timestamp
        seen = {m["timestamp"] for m in recent}
        for m in db_metrics:
            if m["timestamp"] not in seen:
                recent.append(m)
                seen.add(m["timestamp"])

    # Extract the requested metric using dot notation
    parts = metric.split(".")
    data_points = []
    for m in sorted(recent, key=lambda x: x["timestamp"]):
        try:
            value = m
            for part in parts:
                value = value[part]
            if isinstance(value, (int, float)):
                data_points.append({
                    "timestamp": m["timestamp"],
                    "value": round(float(value), 2),
                })
        except (KeyError, TypeError):
            continue

    return {"metric": metric, "data": data_points}


@app.get("/api/metrics/stream")
async def stream_metrics():
    """SSE endpoint for real-time metric updates."""
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")

    event = engine.register_sse_client()

    async def event_generator():
        try:
            while True:
                event.wait(timeout=30)
                event.clear()
                snapshot = engine.latest_snapshot
                if snapshot:
                    yield f"data: {json.dumps(snapshot.to_dict())}\n\n"
        finally:
            engine.unregister_sse_client(event)

    from fastapi.responses import StreamingResponse
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/system")
def get_system_info():
    """Get static system information."""
    return collect_system_info()


# ─── Alert Endpoints ─────────────────────────────────────────

@app.get("/api/alerts/rules")
def list_alert_rules():
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    return engine.store.get_alert_rules()


@app.post("/api/alerts/rules")
def create_alert_rule(rule: AlertRuleCreate):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    if rule.condition not in ("gt", "lt"):
        raise HTTPException(status_code=400, detail="Condition must be 'gt' or 'lt'")
    rule_id = engine.store.create_alert_rule(
        name=rule.name, metric=rule.metric,
        condition=rule.condition, threshold=rule.threshold,
    )
    return {"id": rule_id, **rule.model_dump()}


@app.put("/api/alerts/rules/{rule_id}")
def update_alert_rule(rule_id: int, update: AlertRuleUpdate):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    success = engine.store.update_alert_rule(
        rule_id,
        **{k: v for k, v in update.model_dump().items() if v is not None},
    )
    if not success:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"status": "updated"}


@app.delete("/api/alerts/rules/{rule_id}")
def delete_alert_rule(rule_id: int):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    success = engine.store.delete_alert_rule(rule_id)
    if not success:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"status": "deleted"}


@app.get("/api/alerts/events")
def list_alert_events(limit: int = Query(50)):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    return engine.store.get_alert_events(limit=limit)


@app.post("/api/alerts/events/{event_id}/acknowledge")
def acknowledge_alert(event_id: int):
    if not engine:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    success = engine.store.acknowledge_alert(event_id)
    if not success:
        raise HTTPException(status_code=404, detail="Event not found")
    return {"status": "acknowledged"}


# ─── Dashboard ───────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def get_dashboard():
    dashboard_path = HERE / "dashboard.html"
    if not dashboard_path.exists():
        return HTMLResponse("<h1>Dashboard not found</h1>", status_code=404)
    return HTMLResponse(dashboard_path.read_text(encoding="utf-8"))
