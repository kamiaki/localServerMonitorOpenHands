"""Server Monitor — CLI entry point."""

import argparse
import logging
import os
import signal
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("server-monitor")


def main():
    parser = argparse.ArgumentParser(description="Server Monitor")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address")
    parser.add_argument("--port", type=int, default=8010, help="Web port")
    parser.add_argument("--interval", type=float, default=2.0, help="Collection interval (s)")
    parser.add_argument("--db-path", default="server_monitor.db", help="SQLite path")
    parser.add_argument("--processes", type=int, default=10, help="Top processes count")
    parser.add_argument("--log-level", default="INFO", help="Log level")
    args = parser.parse_args()

    logging.getLogger().setLevel(getattr(logging, args.log_level.upper()))

    # Import here to allow running as `python -m server_monitor.main`
    from .engine import MonitorEngine
    from .web import app, engine as engine_ref

    import fastapi
    import uvicorn

    # Initialize engine
    engine = MonitorEngine(
        collect_interval=args.interval,
        db_path=args.db_path,
        process_count=args.processes,
    )

    # Add terminal notification for alerts
    from .alerts import NotificationChannel
    engine.alerts.add_callback(NotificationChannel.terminal)

    # Inject engine into web app
    import server_monitor.web as web
    web.engine = engine

    # Start collection
    engine.start()

    # Graceful shutdown
    def shutdown(sig, frame):
        logger.info("Shutting down...")
        engine.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    logger.info(f"Server Monitor starting on http://{args.host}:{args.port}")
    logger.info(f"Dashboard: http://{args.host}:{args.port}/")
    logger.info(f"API docs: http://{args.host}:{args.port}/docs")

    uvicorn.run(
        "server_monitor.web:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower(),
    )


if __name__ == "__main__":
    main()
