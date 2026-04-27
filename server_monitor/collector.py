"""System metrics collector using psutil."""

import os
import time
from dataclasses import dataclass, field, asdict
from typing import List

import psutil


@dataclass
class MetricSnapshot:
    timestamp: float
    cpu: dict
    memory: dict
    disk: List[dict]
    network: dict
    processes: List[dict]

    def to_dict(self):
        return asdict(self)


class MetricsCollector:
    """Collects system metrics at regular intervals."""

    def __init__(self, process_count: int = 10):
        self.process_count = process_count
        self._previous_net = psutil.net_io_counters()
        self._previous_time = time.time()

    def collect(self) -> MetricSnapshot:
        timestamp = time.time()
        cpu = self._collect_cpu()
        memory = self._collect_memory()
        disk = self._collect_disk()
        network = self._collect_network(timestamp)
        processes = self._collect_processes()
        return MetricSnapshot(
            timestamp=timestamp,
            cpu=cpu,
            memory=memory,
            disk=disk,
            network=network,
            processes=processes,
        )

    def _collect_cpu(self) -> dict:
        return {
            "percent": psutil.cpu_percent(interval=0.1, percpu=False),
            "cores": psutil.cpu_percent(interval=0.1, percpu=True),
            "load_avg": [round(x, 2) for x in os.getloadavg()],
            "count": psutil.cpu_count(),
        }

    def _collect_memory(self) -> dict:
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        return {
            "total": mem.total,
            "available": mem.available,
            "percent": mem.percent,
            "used": mem.used,
            "swap_total": swap.total,
            "swap_used": swap.used,
            "swap_percent": swap.percent,
        }

    def _collect_disk(self) -> List[dict]:
        partitions = []
        for part in psutil.disk_partitions():
            try:
                usage = psutil.disk_usage(part.mountpoint)
                partitions.append({
                    "mount": part.mountpoint,
                    "device": part.device,
                    "fstype": part.fstype,
                    "total": usage.total,
                    "used": usage.used,
                    "free": usage.free,
                    "percent": usage.percent,
                })
            except PermissionError:
                continue
        return partitions

    def _collect_network(self, timestamp: float) -> dict:
        current = psutil.net_io_counters()
        elapsed = timestamp - self._previous_time
        bytes_sent_rate = (current.bytes_sent - self._previous_net.bytes_sent) / elapsed if elapsed > 0 else 0
        bytes_recv_rate = (current.bytes_recv - self._previous_net.bytes_recv) / elapsed if elapsed > 0 else 0

        self._previous_net = current
        self._previous_time = timestamp

        return {
            "bytes_sent": current.bytes_sent,
            "bytes_recv": current.bytes_recv,
            "packets_sent": current.packets_sent,
            "packets_recv": current.packets_recv,
            "bytes_sent_rate": round(bytes_sent_rate, 2),
            "bytes_recv_rate": round(bytes_recv_rate, 2),
        }

    def _collect_processes(self) -> List[dict]:
        processes = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                processes.append(proc.info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        processes.sort(key=lambda p: p.get("cpu_percent", 0) or 0, reverse=True)
        return processes[:self.process_count]


def collect_system_info() -> dict:
    """Collect static system information."""
    boot_time = datetime.fromtimestamp(psutil.boot_time())
    return {
        "hostname": os.uname().nodename,
        "os": f"{os.uname().sysname} {os.uname().release}",
        "kernel": os.uname().version,
        "architecture": os.uname().machine,
        "boot_time": boot_time.isoformat(),
        "uptime_seconds": int(time.time() - psutil.boot_time()),
        "cpu_count": psutil.cpu_count(),
        "cpu_freq": psutil.cpu_freq()._asdict() if psutil.cpu_freq() else {},
    }


from datetime import datetime
