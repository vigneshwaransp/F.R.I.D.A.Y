"""Read-only Windows 11 & NVIDIA GPU hardware monitoring."""

from __future__ import annotations

import subprocess
import time
from typing import Any, Dict, List

import psutil

_last_net = psutil.net_io_counters()
_last_net_ts = time.monotonic()
_last_valid_gpu: Dict[str, Any] = {"available": False, "name": "Unavailable"}
_last_valid_gpu_ts: float = 0.0


def _query_nvidia_gpu() -> Dict[str, Any]:
    """Query NVIDIA GPU telemetry via nvidia-smi with brief transient-timeout cache."""
    global _last_valid_gpu, _last_valid_gpu_ts
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3.5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            if _last_valid_gpu.get("available") and (time.monotonic() - _last_valid_gpu_ts) < 15.0:
                return _last_valid_gpu
            return {"available": False, "name": "Not detected"}

        line = proc.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            return {"available": False, "name": "Unknown"}

        name = parts[0]
        util = float(parts[1])
        temp = float(parts[2])
        vram_used = float(parts[3])
        vram_total = float(parts[4])
        vram_pct = round((vram_used / vram_total) * 100, 1) if vram_total > 0 else 0.0

        res = {
            "available": True,
            "name": name,
            "utilization_percent": round(util, 1),
            "temperature_c": round(temp, 1),
            "vram_used_mb": int(vram_used),
            "vram_total_mb": int(vram_total),
            "vram_percent": vram_pct,
            "overheating": temp >= 85.0,
        }
        _last_valid_gpu = res
        _last_valid_gpu_ts = time.monotonic()
        return res
    except Exception:
        if _last_valid_gpu.get("available") and (time.monotonic() - _last_valid_gpu_ts) < 15.0:
            return _last_valid_gpu
        return {"available": False, "name": "Unavailable"}


def get_system_snapshot(include_processes: bool = True) -> Dict[str, Any]:
    """Collect read-only CPU, RAM, GPU, Battery, Disk, Network, and top processes."""
    global _last_net, _last_net_ts

    cpu_pct = psutil.cpu_percent(interval=0.1)
    freq = psutil.cpu_freq()
    vm = psutil.virtual_memory()
    drives: List[Dict[str, Any]] = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts.lower():
            continue
        try:
            du = psutil.disk_usage(part.mountpoint)
            drives.append(
                {
                    "drive": part.mountpoint,
                    "percent": round(du.percent, 1),
                    "used_gb": round(du.used / (1024**3), 1),
                    "total_gb": round(du.total / (1024**3), 1),
                    "free_gb": round(du.free / (1024**3), 1),
                }
            )
        except OSError:
            continue
    primary_disk = drives[0] if drives else {"drive": "N/A", "percent": 0.0, "used_gb": 0.0, "total_gb": 0.0, "free_gb": 0.0}
    battery = psutil.sensors_battery()

    now = time.monotonic()
    net_now = psutil.net_io_counters()
    dt = max(0.1, now - _last_net_ts)
    up_kbps = round(((net_now.bytes_sent - _last_net.bytes_sent) / 1024.0) / dt, 1)
    down_kbps = round(((net_now.bytes_recv - _last_net.bytes_recv) / 1024.0) / dt, 1)
    _last_net = net_now
    _last_net_ts = now

    gpu = _query_nvidia_gpu()

    processes: List[Dict[str, Any]] = []
    if include_processes:
        procs: List[Dict[str, Any]] = []
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
            try:
                info = p.info
                mem_mb = round((info["memory_info"].rss / (1024 * 1024)), 1) if info.get("memory_info") else 0.0
                procs.append(
                    {
                        "pid": info["pid"],
                        "name": info["name"] or "unknown",
                        "cpu_percent": round(info.get("cpu_percent") or 0.0, 1),
                        "memory_mb": mem_mb,
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        procs.sort(key=lambda x: (x["memory_mb"], x["cpu_percent"]), reverse=True)
        processes = procs[:8]

    return {
        "cpu": {
            "percent": round(cpu_pct, 1),
            "freq_mhz": round(freq.current, 0) if freq else 0,
            "cores_logical": psutil.cpu_count(logical=True) or 0,
        },
        "ram": {
            "percent": round(vm.percent, 1),
            "used_gb": round(vm.used / (1024**3), 2),
            "total_gb": round(vm.total / (1024**3), 2),
        },
        "gpu": gpu,
        "battery": {
            "present": battery is not None,
            "percent": round(battery.percent, 1) if battery else None,
            "plugged_in": bool(battery.power_plugged) if battery else None,
            "secs_left": battery.secsleft if battery else None,
        },
        "disk": primary_disk,
        "disks": drives,
        "network": {
            "upload_kbps": max(0.0, up_kbps),
            "download_kbps": max(0.0, down_kbps),
            "sent_mb": round(net_now.bytes_sent / (1024**2), 1),
            "recv_mb": round(net_now.bytes_recv / (1024**2), 1),
        },
        "top_processes": processes,
        "thermal_warning": bool(gpu.get("overheating", False)),
    }
