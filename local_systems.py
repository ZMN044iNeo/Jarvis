"""Read-only local Windows/system diagnostics for Jarvis."""
from __future__ import annotations

import platform
import shutil
import socket
import urllib.request
import urllib.error
from pathlib import Path

import psutil


def _ollama_status(host: str = "http://127.0.0.1:11434") -> dict:
    url = host.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return {"reachable": response.status == 200, "url": host}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"reachable": False, "url": host, "detail": str(exc)[:240]}


def system_overview(ollama_host: str = "http://127.0.0.1:11434") -> dict:
    """Return a compact, read-only health snapshot. Does not change system state."""
    memory = psutil.virtual_memory()
    disk = shutil.disk_usage(Path.home().anchor or "/")
    cpu_percent = psutil.cpu_percent(interval=0.4)
    interfaces = []
    for name, stats in psutil.net_if_stats().items():
        interfaces.append({
            "name": name,
            "is_up": bool(stats.isup),
            "speed_mbps": stats.speed or None,
        })
    return {
        "computer": platform.node(),
        "operating_system": platform.platform(),
        "python": platform.python_version(),
        "cpu_logical_cores": psutil.cpu_count(logical=True),
        "cpu_usage_percent": cpu_percent,
        "memory": {
            "total_gb": round(memory.total / (1024 ** 3), 2),
            "available_gb": round(memory.available / (1024 ** 3), 2),
            "used_percent": memory.percent,
        },
        "system_drive": {
            "total_gb": round(disk.total / (1024 ** 3), 2),
            "free_gb": round(disk.free / (1024 ** 3), 2),
            "used_percent": round((disk.used / disk.total) * 100, 1) if disk.total else 0,
        },
        "network_interfaces": interfaces,
        "ollama": _ollama_status(ollama_host),
    }


def top_processes(limit: int = 10) -> dict:
    """List process names and resource use; never terminates or modifies processes."""
    limit = max(1, min(int(limit), 20))
    rows = []
    for proc in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
        try:
            info = proc.info
            mem = info.get("memory_info")
            rows.append({
                "pid": info.get("pid"),
                "name": info.get("name") or "unknown",
                "memory_mb": round(mem.rss / (1024 ** 2), 1) if mem else 0,
                "cpu_percent": info.get("cpu_percent") or 0,
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    rows.sort(key=lambda item: item["memory_mb"], reverse=True)
    return {"processes": rows[:limit], "note": "Read-only process listing; no processes were changed."}


TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "system_overview",
        "description": "Read-only health check of this Windows computer: OS, Python, CPU, RAM, system-drive space, network adapters, and local Ollama reachability.",
        "parameters": {"type": "object", "properties": {
            "ollama_host": {"type": "string", "description": "Ollama base URL; defaults to localhost."}
        }}
    }},
    {"type": "function", "function": {
        "name": "system_processes",
        "description": "Show the largest local processes by memory use. Read-only; cannot stop or change processes.",
        "parameters": {"type": "object", "properties": {
            "limit": {"type": "integer", "minimum": 1, "maximum": 20}
        }}
    }},
]


def dispatch_system(name: str, args: dict) -> dict:
    if name == "system_overview":
        return system_overview(args.get("ollama_host", "http://127.0.0.1:11434"))
    if name == "system_processes":
        return top_processes(args.get("limit", 10))
    return {"error": "Unknown system diagnostic tool"}
