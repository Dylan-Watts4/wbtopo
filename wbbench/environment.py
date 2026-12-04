"""Snapshot the machine around a benchmark. Missing sensors stay null."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import psutil

from wbbench import __version__


def _git(root: Path) -> dict[str, Any]:
    def run(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, cwd=root, capture_output=True, text=True)

    sha = run(["git", "rev-parse", "HEAD"])
    dirty = run(["git", "status", "--porcelain"])
    ok = sha.returncode == 0 and dirty.returncode == 0
    return {
        "sha": sha.stdout.strip() if sha.returncode == 0 else None,
        "dirty": bool(dirty.stdout.strip()) if dirty.returncode == 0 else None,
        "rev_parse_exit": sha.returncode,
        "status_exit": dirty.returncode,
        "error": None if ok else (sha.stderr + dirty.stderr).strip() or "git command failed",
    }


def _power() -> dict[str, Any]:
    if os.name == "nt":
        proc = subprocess.run(
            ["powercfg", "/getactivescheme"],
            capture_output=True,
            text=True,
        )
        return {
            "source": "powercfg /getactivescheme",
            "available": proc.returncode == 0 and bool(proc.stdout.strip()),
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }
    govs: dict[str, str] = {}
    root = Path("/sys/devices/system/cpu")
    if root.is_dir():
        for path in sorted(root.glob("cpu[0-9]*/cpufreq/scaling_governor")):
            name = path.parents[1].name
            try:
                govs[name] = path.read_text(encoding="utf-8").strip()
            except OSError as exc:
                govs[name] = f"unreadable: {exc}"
    if not govs:
        return {
            "source": "sysfs scaling_governor",
            "available": False,
            "governors": {},
            "note": "no cpufreq scaling_governor files were readable. The governor is unknown; it was not assumed.",
        }
    values = sorted(set(govs.values()))
    return {
        "source": "sysfs scaling_governor",
        "available": True,
        "governors": govs,
        "distinct": values,
        "note": None if len(values) == 1 else "governors differ across CPUs; all of them are listed",
    }


def _battery() -> dict[str, Any]:
    try:
        bat = psutil.sensors_battery()
    except Exception as exc:  # psutil raises platform-specific errors
        return {"available": False, "power_plugged": None, "error": f"{type(exc).__name__}: {exc}"}
    if bat is None:
        return {
            "available": False,
            "power_plugged": None,
            "percent": None,
            "note": (
                "psutil.sensors_battery() returned None. AC state is unknown. "
                "This is not a report that the machine is on AC power."
            ),
        }
    unlimited = bat.secsleft == psutil.POWER_TIME_UNLIMITED
    unknown = bat.secsleft == psutil.POWER_TIME_UNKNOWN
    return {
        "available": True,
        "power_plugged": bat.power_plugged,
        "percent": bat.percent,
        "secsleft": None if unlimited or unknown else bat.secsleft,
        "secsleft_unlimited": unlimited,
        "secsleft_unknown": unknown,
        "secsleft_raw": bat.secsleft,
    }


def _cpu_model() -> dict[str, Any]:
    model = None
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    proc_name = platform.processor() or None
    return {
        "proc_cpuinfo_model_name": model,
        "platform_processor": proc_name,
    }


def _load_snapshot() -> dict[str, Any]:
    snap: dict[str, Any] = {}
    try:
        snap["loadavg_1_5_15"] = [float(v) for v in os.getloadavg()]
    except (AttributeError, OSError) as exc:
        snap["loadavg_1_5_15"] = None
        snap["loadavg_note"] = f"os.getloadavg is unavailable: {exc}"
    # interval=None would return 0.0 on the first call. Use a real sample.
    snap["cpu_percent_interval_sec"] = 0.1
    snap["cpu_percent_percpu"] = [float(v) for v in psutil.cpu_percent(interval=0.1, percpu=True)]
    values = snap["cpu_percent_percpu"]
    snap["cpu_percent_mean"] = float(sum(values) / len(values)) if values else None
    snap["note"] = (
        "system-wide utilisation over the interval above, taken before runs start. "
        "It includes other processes. cpu_percent_mean is the unweighted mean of the per-CPU sample."
    )
    return snap


def capture_environment(root: Path, *, argv: list[str], commands: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now().astimezone()
    uname = os.uname() if hasattr(os, "uname") else None
    windows = None
    if os.name == "nt":
        ver = sys.getwindowsversion()
        windows = {
            "major": ver.major,
            "minor": ver.minor,
            "build": ver.build,
            "platform": ver.platform,
            "service_pack": ver.service_pack,
        }
    physical = psutil.cpu_count(logical=False)
    return {
        "wbbench_version": __version__,
        "timestamp": now.isoformat(timespec="microseconds"),
        "timezone_name": now.tzname(),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "node": platform.node(),
            "win32_ver": platform.win32_ver(),
            "windows_build": windows,
            "uname": None
            if uname is None
            else {
                "sysname": uname.sysname,
                "nodename": uname.nodename,
                "release": uname.release,
                "version": uname.version,
                "machine": uname.machine,
            },
        },
        "cpu_model": _cpu_model(),
        "cpu_counts": {
            "os_cpu_count": os.cpu_count(),
            "psutil_logical": psutil.cpu_count(logical=True),
            "psutil_physical": physical,
            "psutil_physical_note": None
            if physical is not None
            else "psutil could not report a physical CPU count. None was not replaced with the logical count.",
        },
        "python": {"version": sys.version, "executable": sys.executable},
        "numpy_version": __import__("numpy").__version__,
        "psutil_version": psutil.__version__,
        "git": _git(root),
        "power": _power(),
        "ac_power": _battery(),
        "load_before_runs": _load_snapshot(),
        "cwd": os.getcwd(),
        "argv": list(argv),
        "commands": commands,
    }
