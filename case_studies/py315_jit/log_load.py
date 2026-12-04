"""Write one per-core CPU snapshot for the session log.

The runbook calls this immediately before and after each arm that is its own
process, and immediately before and after each wbbench campaign (wbbench
interleaves the two arms, so one pair of snapshots covers both).

The numbers are a log. They are not a benchmark result and they are not, by
themselves, a discard.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable


def build_record(cpus: list[float], *, label: str, interval_sec: float) -> dict[str, Any]:
    if any(not isinstance(value, (int, float)) or isinstance(value, bool) for value in cpus):
        raise TypeError("per-cpu readings must be numbers")
    return {
        "role": "per_core_load",
        "measured_result": False,
        "label": label,
        "interval_sec": interval_sec,
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "percpu_percent": [float(value) for value in cpus],
        "logical_cpu_count": len(cpus),
        "cpu8_percent": float(cpus[8]) if len(cpus) > 8 else None,
        "cpu10_percent": float(cpus[10]) if len(cpus) > 10 else None,
        "note": (
            "On the i9-12900K, logical CPUs 0-15 are P threads and 16-23 are E threads. "
            "CPUs 8 and 10 are P-core threads and have shown unexplained background load. "
            "If either stays busy, follow SESSION_CHECKLIST.md. This snapshot is not a verdict."
        ),
    }


def main(
    argv: list[str] | None = None,
    *,
    reader: Callable[..., list[float]] | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Log per-core CPU percent. Not a timed result.")
    parser.add_argument("--label", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--interval", type=float, default=2.0)
    args = parser.parse_args(argv)
    if args.interval < 0:
        print("log_load failed: --interval must be >= 0", file=sys.stderr)
        return 2
    if reader is None:
        import psutil

        cpus = psutil.cpu_percent(percpu=True, interval=args.interval)
    else:
        cpus = reader(percpu=True, interval=args.interval)
    record = build_record(list(cpus), label=args.label, interval_sec=args.interval)
    text = json.dumps(record, indent=2) + "\n"
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(
        f"load {args.label}: cpu8={record['cpu8_percent']} cpu10={record['cpu10_percent']} "
        f"n={record['logical_cpu_count']} -> {path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
