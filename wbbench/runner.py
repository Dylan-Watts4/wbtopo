"""A/B runs: inherited affinity, wall time, child CPU time, system-wide telemetry."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

from wbbench import __version__
from wbbench.affinity import AffinityError, pinned
from wbbench.environment import capture_environment
from wbbench.report import LIMITATIONS, build_comparison, write_report
from wbbench.stats import MIN_VERDICT_RUNS, peak_mem_median, summarize_pair
from wbbench.topo import Topology, cpus_for_mode, repo_root

LINUX_BUSY = ("user", "nice", "system", "irq", "softirq", "steal")
WINDOWS_BUSY = ("user", "system", "interrupt", "dpc")


def schedule(n_runs: int, n_warmup: int, seed: int) -> list[dict[str, Any]]:
    """Balanced interleaved order.

    One ``numpy.random.PCG64`` generator seeded with ``seed`` shuffles the
    warmup block (``n_warmup`` of A then B, encoded 0/1) and then the measured
    block. Warmups come first. 0 is A and 1 is B.
    """
    import numpy as np

    if n_runs < 1:
        raise ValueError("runs must be >= 1")
    if n_warmup < 0:
        raise ValueError("warmup must be >= 0")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative int")
    rng = np.random.Generator(np.random.PCG64(seed))
    warm = np.array([0] * n_warmup + [1] * n_warmup, dtype=np.int8)
    rng.shuffle(warm)
    measured = np.array([0] * n_runs + [1] * n_runs, dtype=np.int8)
    rng.shuffle(measured)
    rows = [{"arm": "A" if value == 0 else "B", "warmup": True} for value in warm.tolist()]
    rows += [{"arm": "A" if value == 0 else "B", "warmup": False} for value in measured.tolist()]
    for index, row in enumerate(rows):
        row["sequence_index"] = index
    return rows


def split_command(command: str) -> list[str]:
    if not command or not command.strip():
        raise ValueError("command is empty")
    if os.name == "nt":
        return _split_windows(command)
    return shlex.split(command, posix=True)


def parse_env_override(item: str) -> tuple[str, str]:
    """Split one ``KEY=VALUE`` override on the first ``=``.

    The key must be non-empty. The value may be empty or contain ``=``.
    """
    message = (
        "env override must be KEY=VALUE with a non-empty KEY "
        "(split on the first '='; the value may be empty or contain '='), "
        f"got {item!r}"
    )
    if not isinstance(item, str) or "=" not in item:
        raise ValueError(message)
    key, value = item.split("=", 1)
    if key == "":
        raise ValueError(message)
    return key, value


def parse_env_overrides(items: list[str] | None) -> dict[str, str]:
    """Parse repeatable KEY=VALUE items. A repeated key keeps the last value."""
    parsed: dict[str, str] = {}
    for item in items or []:
        key, value = parse_env_override(item)
        parsed[key] = value
    return parsed


def child_env(overrides: dict[str, str]) -> dict[str, str] | None:
    """Environment to pass to one arm, or None when that arm has no overrides.

    None means the child is spawned without ``env=``, so it inherits
    ``os.environ``. A non-empty map is a fresh copy of ``os.environ`` updated
    with that arm's keys. The parent environment is not modified.
    """
    if not overrides:
        return None
    env = dict(os.environ)
    env.update(overrides)
    return env


def _split_windows(command: str) -> list[str]:
    import ctypes
    from ctypes import wintypes

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    argc = ctypes.c_int()
    argv = shell32.CommandLineToArgvW(command, ctypes.byref(argc))
    if not argv:
        raise OSError(f"CommandLineToArgvW failed: WinError {ctypes.get_last_error()}")
    try:
        return [argv[i] for i in range(argc.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(argv)


def _busy_delta(before: list, after: list) -> dict[str, Any]:
    if len(before) != len(after):
        return {
            "error": "per-cpu count changed during the run; deltas were not aligned or dropped",
            "before_n": len(before),
            "after_n": len(after),
            "per_cpu_busy_sec": None,
            "per_cpu_fields_sec": None,
        }
    names = before[0]._fields
    preferred = WINDOWS_BUSY if os.name == "nt" else LINUX_BUSY
    used = [name for name in preferred if name in names]
    missing = [name for name in preferred if name not in names]
    not_summed = [name for name in names if name not in used]
    rows = []
    notes = []
    for index, (old, new) in enumerate(zip(before, after)):
        old_d = old._asdict()
        new_d = new._asdict()
        parts = {}
        total = 0.0
        for name in used:
            delta = float(new_d[name]) - float(old_d[name])
            parts[name] = delta
            total += delta
        rows.append({"cpu": index, "busy_sec": total, "fields": parts})
        if total < 0:
            notes.append(f"cpu {index} busy delta is negative ({total}); the raw value is kept")
    return {
        "error": None,
        "per_cpu_busy_sec": [row["busy_sec"] for row in rows],
        "per_cpu_fields_sec": rows,
        "fields_summed": used,
        "fields_missing": missing,
        "fields_not_summed": not_summed,
        "notes": notes,
        "scope": "system-wide",
        "scope_note": "psutil.cpu_times includes every process on the machine, not only the child",
    }


def _freq_sample() -> dict[str, Any]:
    try:
        per = psutil.cpu_freq(percpu=True)
    except Exception as exc:
        return {"available": False, "percpu": None, "error": f"{type(exc).__name__}: {exc}"}
    if not per:
        return {
            "available": False,
            "percpu": None,
            "note": "psutil.cpu_freq(percpu=True) returned no data",
        }
    rows = [{"current": item.current, "min": item.min, "max": item.max} for item in per]
    note = (
        "Single psutil.cpu_freq(percpu=True) sample taken after the child was reaped. "
        "Not an average over the run, and not the frequency the child ran at."
    )
    if all(row["max"] == 0 for row in rows):
        note += " Every reported max is 0.0, so this sample has no usable maximum frequency."
    return {"available": True, "percpu": rows, "note": note}


def _child_times_windows(handle: int) -> dict[str, Any]:
    import ctypes
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]

    def seconds(ft: FILETIME) -> float:
        return ((ft.hi << 32) + ft.lo) / 10_000_000

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
    ]
    k32.GetProcessTimes.restype = wintypes.BOOL
    created, exited, kernel, user = FILETIME(), FILETIME(), FILETIME(), FILETIME()
    ok = k32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel), ctypes.byref(user))
    if not ok:
        return {
            "user_sec": None,
            "sys_sec": None,
            "includes_descendants": False,
            "error": f"GetProcessTimes failed: WinError {ctypes.get_last_error()}",
        }
    return {
        "user_sec": seconds(user),
        "sys_sec": seconds(kernel),
        "includes_descendants": False,
        "error": None,
    }


def _observe_child(pid: int) -> dict[str, Any]:
    try:
        observed = sorted(int(cpu) for cpu in psutil.Process(pid).cpu_affinity())
        return {"child_affinity": observed, "note": None}
    except psutil.NoSuchProcess:
        return {
            "child_affinity": None,
            "note": "child exited before its affinity could be read; inheritance was not observed",
        }
    except (OSError, psutil.Error) as exc:
        return {"child_affinity": None, "note": f"could not read child affinity: {type(exc).__name__}: {exc}"}


def _reap(proc: subprocess.Popen) -> dict[str, Any]:
    if os.name == "nt":
        code = proc.wait()
        times = _child_times_windows(proc._handle)
        return {"exit_code": code, "signal": None, "wait_status": None, **times}
    while True:
        try:
            _pid, status, rusage = os.wait4(proc.pid, 0)
            break
        except InterruptedError:
            continue
    if os.WIFEXITED(status):
        proc.returncode = os.WEXITSTATUS(status)
        exit_code = proc.returncode
        sig = None
    elif os.WIFSIGNALED(status):
        sig = os.WTERMSIG(status)
        proc.returncode = -sig
        exit_code = None
    else:
        proc.returncode = None
        exit_code = None
        sig = None
    # ru_maxrss is left on the rusage object. Bytes are derived after the
    # wall clock stops; this return does not convert it.
    return {
        "exit_code": exit_code,
        "signal": sig,
        "wait_status": int(status),
        "user_sec": float(rusage.ru_utime),
        "sys_sec": float(rusage.ru_stime),
        "includes_descendants": False,
        "error": None,
        "rusage": rusage,
    }


def _peak_unavailable(source: str | None, reason: str) -> dict[str, Any]:
    return {"peak_mem_bytes": None, "peak_mem_source": source, "peak_mem_error": reason}


def _peak_mem_from_rusage(rusage: Any) -> dict[str, Any]:
    """Convert one child's ``ru_maxrss`` to bytes.

    Linux reports KiB. macOS reports bytes. Any other platform is stored as
    null rather than converted with a guessed unit.
    """
    if rusage is None or not hasattr(rusage, "ru_maxrss"):
        return _peak_unavailable(None, "os.wait4 did not return ru_maxrss for this child")
    raw = rusage.ru_maxrss
    if isinstance(raw, bool) or not isinstance(raw, int):
        return _peak_unavailable(None, f"ru_maxrss is not an int ({raw!r}); it was not converted")
    if sys.platform.startswith("linux"):
        return {
            "peak_mem_bytes": raw * 1024,
            "peak_mem_source": "linux_ru_maxrss",
            "peak_mem_error": None,
        }
    if sys.platform == "darwin":
        return {
            "peak_mem_bytes": raw,
            "peak_mem_source": "macos_ru_maxrss",
            "peak_mem_error": None,
        }
    return _peak_unavailable(
        None,
        (
            f"ru_maxrss is {raw} on {sys.platform}; its unit is not defined for this platform, "
            "so it was not converted to bytes"
        ),
    )


def _peak_mem_windows(handle: int | None) -> dict[str, Any]:
    """``PeakWorkingSetSize`` in bytes from ``GetProcessMemoryInfo``.

    The handle is the one ``Popen`` already holds. The process may already
    have exited; the peak is a property of that process object and is read
    once, with no polling thread. Untested on a real Windows process.
    """
    source = "windows_peak_working_set"
    if handle is None:
        return _peak_unavailable(source, "process handle is not open; PeakWorkingSetSize was not read")
    try:
        import ctypes
        from ctypes import wintypes

        win_dll = getattr(ctypes, "WinDLL", None)
        if win_dll is None:
            return _peak_unavailable(
                source,
                "ctypes.WinDLL is not available on this platform; PeakWorkingSetSize was not read",
            )

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        psapi = win_dll("psapi", use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
        if not ok:
            get_last_error = getattr(ctypes, "get_last_error", None)
            err = get_last_error() if get_last_error is not None else "unknown"
            return _peak_unavailable(source, f"GetProcessMemoryInfo failed: WinError {err}")
        return {
            "peak_mem_bytes": int(counters.PeakWorkingSetSize),
            "peak_mem_source": source,
            "peak_mem_error": None,
        }
    except Exception as exc:
        return _peak_unavailable(source, f"{type(exc).__name__}: {exc}")


def _record_peak_mem(proc: subprocess.Popen, reaped: dict[str, Any]) -> dict[str, Any]:
    """Read peak memory after the child has been reaped.

    Callers must invoke this only after ``time.perf_counter_ns`` has stopped.
    A failure becomes null plus a reason. It does not invent a byte count.
    """
    try:
        if os.name == "nt":
            return _peak_mem_windows(getattr(proc, "_handle", None))
        return _peak_mem_from_rusage(reaped.get("rusage"))
    except Exception as exc:
        return _peak_unavailable(None, f"{type(exc).__name__}: {exc}")


def _threshold(wall_sec: float | None) -> float:
    if wall_sec is None or wall_sec <= 0:
        return 0.001
    return max(0.001, 0.05 * wall_sec)


def _busy_view(delta: dict[str, Any], wall_sec: float | None, affinity: dict) -> dict[str, Any]:
    threshold = _threshold(wall_sec)
    busy: list[int] = []
    if delta.get("per_cpu_busy_sec") is not None:
        for cpu, value in enumerate(delta["per_cpu_busy_sec"]):
            if value is not None and value >= threshold:
                busy.append(cpu)
    applied = affinity.get("applied") or []
    outside_applied = [cpu for cpu in busy if cpu not in applied]
    pinned_set = affinity.get("requested") if affinity.get("pinned") else None
    if not affinity.get("pinned"):
        within = None
        outside_pinned = None
        note = "mode is unpinned; there is no pinned set to compare against"
    elif not busy:
        within = None
        outside_pinned = []
        note = "no CPU reached the busy threshold; whether work stayed inside the pin is inconclusive"
    else:
        outside_pinned = [cpu for cpu in busy if cpu not in pinned_set]
        within = len(outside_pinned) == 0
        if outside_pinned:
            note = (
                "busy CPUs fall outside the pinned set. Counters are system-wide; "
                "other processes can cause this, so it does not by itself prove the child left the mask."
            )
        else:
            note = (
                "every CPU that crossed the threshold is inside the pinned set. "
                "This does not prove the child ran only there."
            )
    return {
        **delta,
        "busy_threshold_sec": threshold,
        "busy_threshold_rule": "max(0.001, 0.05 * wall_sec); values below the threshold are still stored",
        "busy_cpus": busy,
        "busy_outside_applied_affinity": outside_applied,
        "busy_within_pinned_set": within,
        "busy_outside_pinned_set": outside_pinned,
        "busy_within_pinned_set_note": note,
    }


def execute_command(
    argv: list[str],
    command: str,
    *,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    before = psutil.cpu_times(percpu=True)
    wall0 = time.perf_counter_ns()
    try:
        # env is built by the caller before this timed section. None keeps the
        # historical spawn: no env argument, no shell, the same argv list.
        if env is None:
            proc = subprocess.Popen(argv)
        else:
            proc = subprocess.Popen(argv, env=env)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"command not found: {argv[0]!r} from command string {command!r}"
        ) from exc
    observed = _observe_child(proc.pid)
    reaped = _reap(proc)
    wall1 = time.perf_counter_ns()
    after = psutil.cpu_times(percpu=True)
    # After the clock and after the post-run cpu_times sample, so neither wall
    # time nor the busy-delta window includes this read. No polling thread.
    peak = _record_peak_mem(proc, reaped)
    wall_ns = wall1 - wall0
    return {
        "argv": argv,
        "command": command,
        "exit_code": reaped["exit_code"],
        "signal": reaped["signal"],
        "wait_status": reaped["wait_status"],
        "wall_ns": wall_ns,
        "wall_sec": wall_ns / 1_000_000_000,
        "child_user_sec": reaped["user_sec"],
        "child_sys_sec": reaped["sys_sec"],
        "child_cpu_includes_descendants": False,
        "child_cpu_error": reaped["error"],
        "peak_mem_bytes": peak["peak_mem_bytes"],
        "peak_mem_source": peak["peak_mem_source"],
        "peak_mem_error": peak["peak_mem_error"],
        "child_affinity": observed,
        "telemetry_parts": _busy_delta(list(before), list(after)),
        "cpu_freq": _freq_sample(),
        "included_in_stats": True,
    }


def _apply_outliers(runs: list[dict], flags: dict[str, list[bool]]) -> None:
    for arm, arm_flags in flags.items():
        measured = [
            run
            for run in runs
            if run["arm"] == arm and not run["warmup"] and run.get("included_in_stats") and run.get("wall_sec") is not None
        ]
        for run, flag in zip(measured, arm_flags):
            run["outlier"] = bool(flag)
        for run in runs:
            if run["arm"] == arm and run["warmup"]:
                run["outlier"] = None
                run["outlier_note"] = "warmup; not part of the IQR sample"
            elif run["arm"] == arm and not run.get("included_in_stats"):
                run["outlier"] = None
                run["outlier_note"] = "not in the IQR sample because it has no wall time"


def _stats_for(runs: list[dict], seed: int) -> dict | None:
    def values(arm: str) -> list[float]:
        return [
            float(run["wall_sec"])
            for run in runs
            if run["arm"] == arm and not run["warmup"] and run.get("included_in_stats") and run.get("wall_sec") is not None
        ]

    a_values, b_values = values("A"), values("B")
    if not a_values or not b_values:
        return None
    summary = summarize_pair(a_values, b_values, seed=seed)
    flags = summary.pop("_outlier_flags")
    _apply_outliers(runs, flags)
    summary["A"]["outlier_sequence_indices"] = [
        run["sequence_index"] for run in runs if run["arm"] == "A" and run.get("outlier")
    ]
    summary["B"]["outlier_sequence_indices"] = [
        run["sequence_index"] for run in runs if run["arm"] == "B" and run.get("outlier")
    ]
    summary["sample_note"] = "Medians and bootstrap CIs use every measured wall time, including outlier-flagged runs and non-zero exits."
    for arm in ("A", "B"):
        readings = [
            run["peak_mem_bytes"] if "peak_mem_bytes" in run else None
            for run in runs
            if run["arm"] == arm and not run["warmup"]
        ]
        peak = peak_mem_median(readings)
        summary[arm]["peak_mem_median_bytes"] = peak["median_bytes"]
        summary[arm]["peak_mem_n"] = peak["n"]
        summary[arm]["peak_mem_null_runs"] = peak["null_runs"]
    return summary


def run_mode(
    *,
    mode: str,
    cpus: list[int] | None,
    argv_a: list[str],
    argv_b: list[str],
    command_a: str,
    command_b: str,
    n_runs: int,
    n_warmup: int,
    seed: int,
    cooldown: float,
    popen_env_a: dict[str, str] | None = None,
    popen_env_b: dict[str, str] | None = None,
) -> dict[str, Any]:
    order = schedule(n_runs, n_warmup, seed)
    try:
        with pinned(cpus) as info:
            pass
    except AffinityError as exc:
        return {
            "mode": mode,
            "cpus": cpus,
            "error": str(exc),
            "preflight": None,
            "runs": [],
            "stats": None,
            "schedule": order,
        }
    if not info["restore_ok"]:
        return {
            "mode": mode,
            "cpus": cpus,
            "error": info["restore_error"],
            "preflight": info,
            "runs": [],
            "stats": None,
            "schedule": order,
        }
    runs: list[dict] = []
    error = None
    for index, step in enumerate(order):
        command = command_a if step["arm"] == "A" else command_b
        argv = argv_a if step["arm"] == "A" else argv_b
        popen_env = popen_env_a if step["arm"] == "A" else popen_env_b
        record: dict[str, Any] = {
            "mode": mode,
            "arm": step["arm"],
            "warmup": step["warmup"],
            "sequence_index": step["sequence_index"],
            "command": command,
        }
        try:
            with pinned(cpus) as info:
                result = execute_command(argv, command, env=popen_env)
                record.update(result)
                record["affinity"] = {
                    "requested": info["requested"],
                    "applied": info["applied"],
                    "verified": info["verified"],
                    "changed": info["changed"],
                    "pinned": info["pinned"],
                    "original": info["original"],
                    "note": info["note"],
                }
                record["child_affinity_observed"] = result.pop("child_affinity")
                parts = record.pop("telemetry_parts")
                record["telemetry"] = _busy_view(parts, record["wall_sec"], record["affinity"])
                record["cpu_freq"] = record.pop("cpu_freq")
        except (FileNotFoundError, OSError, AffinityError) as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
            record["wall_sec"] = None
            record["included_in_stats"] = False
            record["peak_mem_bytes"] = None
            record["peak_mem_source"] = None
            record["peak_mem_error"] = "child was not measured; peak memory was not read"
            runs.append(record)
            error = record["error"]
            break
        else:
            # restore status is known only after the context exits
            record["affinity"]["restore_ok"] = info["restore_ok"]
            record["affinity"]["restored_to"] = info["restored_to"]
            record["affinity"]["restore_error"] = info["restore_error"]
            if not info["restore_ok"]:
                record["error"] = info["restore_error"]
                error = info["restore_error"]
                runs.append(record)
                break
        runs.append(record)
        if cooldown > 0 and index + 1 < len(order):
            start = time.perf_counter()
            time.sleep(cooldown)
            record["cooldown_after_sec"] = time.perf_counter() - start
        elif cooldown > 0:
            record["cooldown_after_sec"] = None
            record["cooldown_after_note"] = "no cooldown after the last run"
    stats = _stats_for(runs, seed)
    return {
        "mode": mode,
        "cpus": None if cpus is None else list(cpus),
        "error": error,
        "runs": runs,
        "stats": stats,
        "schedule": order,
    }


def run_campaign(
    *,
    command_a: str,
    command_b: str,
    modes: list[str],
    topology: Topology,
    runs: int,
    warmup: int,
    seed: int,
    cooldown: float,
    root: Path,
    argv: list[str],
    env_a: dict[str, str] | None = None,
    env_b: dict[str, str] | None = None,
) -> dict[str, Any]:
    if runs < 1:
        raise ValueError("runs must be >= 1")
    if warmup < 0:
        raise ValueError("warmup must be >= 0")
    if cooldown < 0:
        raise ValueError("cooldown must be >= 0")
    resolved = [(mode, cpus_for_mode(topology, mode)) for mode in modes]
    argv_a = split_command(command_a)
    argv_b = split_command(command_b)
    overrides_a = dict(env_a or {})
    overrides_b = dict(env_b or {})
    # One copy per arm, before any timed spawn. Empty maps stay None so Popen
    # is called without env=, matching a run that passed no overrides.
    popen_env_a = child_env(overrides_a)
    popen_env_b = child_env(overrides_b)
    import numpy as np

    env = capture_environment(
        root,
        argv=argv,
        commands={"a": command_a, "b": command_b, "a_argv": argv_a, "b_argv": argv_b},
    )
    env["topology_json"] = {
        "probe": topology.raw_document,
        "fallback": None if not topology.by_source else topology.by_source.get("fallback_document"),
        "note": "The derived lists used for modes are in the top-level topology object. This block is the unmodified source document or documents.",
    }
    mode_docs = [
        run_mode(
            mode=mode,
            cpus=cpus,
            argv_a=argv_a,
            argv_b=argv_b,
            command_a=command_a,
            command_b=command_b,
            n_runs=runs,
            n_warmup=warmup,
            seed=seed,
            cooldown=cooldown,
            popen_env_a=popen_env_a,
            popen_env_b=popen_env_b,
        )
        for mode, cpus in resolved
    ]
    doc = {
        "tool": "wbbench",
        "version": __version__,
        "commands": {"a": command_a, "b": command_b, "a_argv": argv_a, "b_argv": argv_b},
        "env_overrides": {"a": overrides_a, "b": overrides_b},
        "protocol": {
            "runs_per_arm": runs,
            "warmups_per_arm": warmup,
            "warmup_policy": "Warmup runs are executed first, in randomised interleaved order, recorded, and excluded from medians and bootstrap CIs.",
            "order": "numpy.random.PCG64 shuffles a warmup block of A/B then a measured block of A/B. 0 is A and 1 is B.",
            "order_seed": seed,
            "bootstrap_seed": seed,
            "bootstrap_note": "Order and bootstrap use separate PCG64 generators, both seeded with this integer. They do not share a stream.",
            "bootstrap_resamples": 10000,
            "bootstrap_method": "percentile",
            "percentile_method": "linear",
            "ci_percentiles": [2.5, 97.5],
            "generator": "numpy.random.PCG64",
            "numpy_version": np.__version__,
            "cooldown_sec": cooldown,
            "cooldown_policy": "When cooldown is positive, time.sleep runs after affinity is restored, between runs, and not after the last run. The slept duration is recorded on the run.",
            "minimum_runs_for_verdict": MIN_VERDICT_RUNS,
            "verdict_eligible": runs >= MIN_VERDICT_RUNS,
            "outlier_rule": "Tukey 1.5*IQR on measured wall seconds of that arm. Flagged, never removed.",
            "ratio_definition": "median(B)/median(A) of measured wall seconds",
            "clock": "time.perf_counter_ns",
            "child_launch": "The harness process affinity is set before Popen and the child inherits it. The command is not passed through a shell.",
            "env_overrides_policy": (
                "env_overrides is the per-arm map from --env-a and --env-b. "
                "For a non-empty map the harness builds env = dict(os.environ), updates it with that map, "
                "and passes env= to Popen. The copy is made before the timed section. "
                "The parent os.environ is not modified. "
                "An empty map is spawned with env left unset, so the child inherits the parent environment."
            ),
            "peak_mem_policy": (
                "peak_mem_bytes is the direct child's peak memory in bytes, read after the child is reaped, "
                "after time.perf_counter_ns stops, and after the post-run cpu_times sample. "
                "No memory-polling thread is started. "
                "Linux: ru_maxrss from os.wait4, KiB converted to bytes, source linux_ru_maxrss. "
                "macOS: ru_maxrss already in bytes, source macos_ru_maxrss. "
                "Windows: PeakWorkingSetSize from GetProcessMemoryInfo on the still-open Popen process handle, "
                "source windows_peak_working_set. "
                "If the counter cannot be read, peak_mem_bytes is null and peak_mem_error is the reason. "
                "The value is never estimated. "
                "peak_mem_median_bytes is the median over non-null measured runs of that arm; "
                "warmups are excluded; peak_mem_null_runs counts measured runs with a null reading."
            ),
        },
        "environment": env,
        "topology": topology.to_dict(),
        "modes": mode_docs,
        "limitations": list(LIMITATIONS),
    }
    doc["comparison"] = build_comparison(mode_docs)
    return doc


def execute_and_write(doc_kwargs: dict, out_dir: Path) -> tuple[dict, Path, Path]:
    doc = run_campaign(**doc_kwargs)
    json_path, md_path = write_report(doc, out_dir)
    return doc, json_path, md_path


def default_root() -> Path:
    return repo_root()


def campaign_failed(doc: dict) -> bool:
    return any(mode.get("error") for mode in doc["modes"])
