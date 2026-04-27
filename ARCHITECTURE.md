# Server Monitor — Architecture

## Technology Stack

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| **Language** | Python 3.11+ | Cross-platform, rich stdlib for system info |
| **Backend** | FastAPI | Async, auto-docs, lightweight |
| **Database** | SQLite + In-memory ring buffer | Zero deps for storage, fast recent data |
| **Frontend** | Vanilla JS + Chart.js | No build step, single HTML, lightweight |
| **Process Mgmt** | psutil | De-facto standard for system metrics |

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Web Browser (Dashboard)                   │
└─────────────────────┬───────────────────────────────────────┘
                      │ HTTP/SSE
┌─────────────────────▼───────────────────────────────────────┐
│                    FastAPI Server                             │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────┐   │
│  │ REST API    │  │ SSE Stream   │  │ Alert Manager    │   │
│  │ (queries)   │  │ (real-time)  │  │ (rule engine)    │   │
│  └──────┬──────┘  └──────┬───────┘  └────────┬─────────┘   │
│         │                │                    │             │
│  ┌──────▼────────────────▼────────────────────▼─────────┐   │
│  │              Data Layer                               │   │
│  │  ┌─────────────────┐  ┌────────────────────────┐     │   │
│  │  │ Ring Buffer     │  │ SQLite (historical)    │     │   │
│  │  │ (last 1h in mem)│  │ (1h+ data, 7d retention)│     │   │
│  │  └─────────────────┘  └────────────────────────┘     │   │
│  └───────────────────────────────────────────────────────┘   │
│                         │                                    │
│  ┌──────────────────────▼────────────────────────────────┐   │
│  │              Collector Engine                          │   │
│  │  ┌──────┐ ┌──────┐ ┌──────┐ ┌───────┐ ┌──────────┐  │   │
│  │  │ CPU  │ │Memory│ │ Disk │ │Network│ │ Process  │  │   │
│  │  │Monitor│ │Monitor│ │Monitor│ │Monitor│ │ Monitor  │  │   │
│  │  └──────┘ └──────┘ └──────┘ └───────┘ └──────────┘  │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## Data Flow

```
System Metrics (psutil) → Collector → Ring Buffer (in-memory)
                                     → SQLite (persist every 30s)
                                     → SSE Stream (connected browsers)
                                     → Alert Engine (rule matching)
```

## API Design

```
GET  /api/metrics            # Current snapshot of all metrics
GET  /api/metrics/history    # Historical data (query params: ?metric=cpu&range=1h)
GET  /api/metrics/stream     # SSE endpoint for real-time updates

GET  /api/alerts/rules       # List alert rules
POST /api/alerts/rules       # Create alert rule
PUT  /api/alerts/rules/:id   # Update alert rule
DELETE /api/alerts/rules/:id # Delete alert rule
GET  /api/alerts/events      # List alert events (history)

GET  /api/system             # System info (OS, uptime, hostname)

GET  /                       # Dashboard HTML
```

## Data Model

```python
# Metric (in-memory ring buffer)
{
    "timestamp": float,       # unix timestamp
    "cpu": { "percent": float, "cores": [float, ...], "load_avg": [float, float, float] },
    "memory": { "total": int, "available": int, "percent": float, "used": int },
    "disk": [{ "mount": str, "total": int, "used": int, "percent": float }],
    "network": { "bytes_sent": int, "bytes_recv": int, "packets_sent": int, "packets_recv": int },
    "processes": [{ "pid": int, "name": str, "cpu_percent": float, "memory_percent": float }]
}

# AlertRule (SQLite)
{
    "id": int,
    "name": str,
    "metric": str,            # "cpu.percent", "memory.percent", "disk.percent"
    "condition": str,         # "gt", "lt"
    "threshold": float,
    "enabled": bool
}

# AlertEvent (SQLite)
{
    "id": int,
    "rule_id": int,
    "metric": str,
    "value": float,
    "message": str,
    "timestamp": float,
    "acknowledged": bool
}
```

## Key Design Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Single binary deployment | Python script + embedded SQLite | Zero external deps, easy setup |
| Real-time updates | SSE (Server-Sent Events) | Simpler than WebSocket, native browser support |
| Data retention | 7 days in SQLite | Balance of storage vs usefulness |
| Frontend | Vanilla JS + Chart.js | No build tools, single HTML file |
