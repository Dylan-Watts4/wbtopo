"""Known-answer check: is P faster than E for compute and for a pointer chase?

The result is an expectation to read. A miss does not fail the process.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from wbbench.report import write_report
from wbbench.runner import campaign_failed, run_campaign
from wbbench.stats import bootstrap_ratio_ci, sample_median
from wbbench.topo import TopologyError, discover_topology, repo_root

# 64 MiB exceeds the i9-12900K last-level cache (30 MiB). It may not exceed a
# larger LLC. kat_memory does not detect the cache size.
# Chosen so the loop, not process startup, is most of the wall time on a desktop
# CPU. 8e6 compute iterations was about the same wall time as 2e6 on a quick
# check (startup-dominated). 8e7 compute iterations scaled linearly past that.
# 4e5 memory chases were mostly the 64 MiB shuffle; 2e6 makes the chase a
# large fraction of the run. These are not tuned to the i9-12900K.
COMPUTE_ITERS = 80_000_000
MEMORY_ITERS = 2_000_000
BUFFER_BYTES = 64 << 20


def _quote(path: Path) -> str:
    text = str(path)
    if os.name == "nt":
        return f'"{text}"' if " " in text else text
    return shlex.quote(text)


_NO_TOOLCHAIN = (
    "neither cl nor sh is on PATH, so kat cannot be built. "
    "Build with cl (kat/build-msvc.bat), or with x86_64-w64-mingw32-gcc or gcc via kat/build-mingw.sh."
)


def _binaries_newer_than_source(compute: Path, memory: Path, source: Path) -> bool:
    if not compute.is_file() or not memory.is_file() or not source.is_file():
        return False
    source_mtime = source.stat().st_mtime
    return compute.stat().st_mtime > source_mtime and memory.stat().st_mtime > source_mtime


def build_kat(root: Path) -> tuple[Path, Path]:
    kat = root / "kat"
    source = kat / "kat.c"
    if os.name == "nt":
        compute = kat / "kat_compute.exe"
        memory = kat / "kat_memory.exe"
    else:
        compute = kat / "kat_compute"
        memory = kat / "kat_memory"
    if _binaries_newer_than_source(compute, memory, source):
        print(
            f"kat build skipped: {compute.name} and {memory.name} "
            f"are newer than {source.name}"
        )
        return compute, memory
    if os.name == "nt":
        if shutil_which("cl"):
            subprocess.run(["cmd", "/c", str(kat / "build-msvc.bat")], cwd=kat, check=True)
        elif shutil_which("sh"):
            subprocess.run(["sh", str(kat / "build-mingw.sh")], cwd=kat, check=True)
        else:
            raise RuntimeError(_NO_TOOLCHAIN)
    else:
        if not shutil_which("sh"):
            raise RuntimeError(_NO_TOOLCHAIN)
        subprocess.run(["sh", str(kat / "build.sh")], cwd=kat, check=True)
    if not compute.is_file() or not memory.is_file():
        raise RuntimeError(f"kat build did not produce {compute} and {memory}")
    return compute, memory


def shutil_which(name: str) -> str | None:
    from shutil import which

    return which(name)


def _walls(doc: dict, mode: str, arm: str) -> list[float] | None:
    for mode_doc in doc["modes"]:
        if mode_doc["mode"] != mode:
            continue
        values = [
            float(run["wall_sec"])
            for run in mode_doc["runs"]
            if run["arm"] == arm and not run["warmup"] and run.get("wall_sec") is not None and run.get("included_in_stats", True)
        ]
        return values
    return None


def expectation_from_doc(doc: dict, *, seed: int) -> dict[str, Any]:
    """Point-estimate comparison of median wall time on p versus e.

    Arm A is the compute workload and arm B is the memory workload when this
    is produced by selftest. The ratio CI is median(E) / median(P) for that
    workload. It is descriptive when there are fewer than 30 measured runs.
    """

    def one(arm: str, label: str) -> dict[str, Any]:
        p_values = _walls(doc, "p", arm)
        e_values = _walls(doc, "e", arm)
        if p_values is None or e_values is None:
            return {
                "workload": label,
                "median_p_sec": None,
                "median_e_sec": None,
                "p_faster_point_estimate": None,
                "note": "mode p or mode e is not in the document",
            }
        if not p_values or not e_values:
            return {
                "workload": label,
                "median_p_sec": None,
                "median_e_sec": None,
                "p_faster_point_estimate": None,
                "note": "no measured wall times",
            }
        med_p = sample_median(p_values)
        med_e = sample_median(e_values)
        ratio = bootstrap_ratio_ci(p_values, e_values, seed=seed)
        n = min(len(p_values), len(e_values))
        return {
            "workload": label,
            "n_p": len(p_values),
            "n_e": len(e_values),
            "median_p_sec": med_p,
            "median_e_sec": med_e,
            "p_faster_point_estimate": med_p < med_e,
            "ratio_e_over_p": ratio["estimate"],
            "ratio_ci95": [ratio["lo"], ratio["hi"]],
            "ratio_ci_excludes_1": ratio["excludes_one"],
            "verdict_eligible": n >= 30,
            "note": (
                "Point estimate only. P faster means median wall time on mode p is lower than on mode e. "
                + (
                    "Fewer than 30 measured runs: the CI is not a verdict."
                    if n < 30
                    else "At least 30 measured runs: CI excludes 1 is a verdict for this workload's E/P ratio."
                )
            ),
        }

    compute = one("A", "compute")
    memory = one("B", "memory")
    flags = [compute["p_faster_point_estimate"], memory["p_faster_point_estimate"]]
    if any(flag is None for flag in flags):
        both = None
    else:
        both = all(flags)
    return {
        "statement": "median wall time on P is lower than median wall time on E, for compute and for the pointer chase",
        "kind": "expectation, not an assertion and not a build failure",
        "buffer_bytes": BUFFER_BYTES,
        "buffer_note": (
            f"The memory workload chases through {BUFFER_BYTES} bytes, chosen to exceed the "
            "i9-12900K last-level cache (30 MiB). On a CPU with a larger last-level cache the "
            "chase may hit in cache. The program does not detect cache size."
        ),
        "compute": compute,
        "memory": memory,
        "both_point_estimates": both,
    }


def format_expectation(exp: dict[str, Any]) -> str:
    lines = [
        exp["statement"],
        exp["kind"],
        exp["buffer_note"],
    ]
    for key in ("compute", "memory"):
        row = exp[key]
        lines.append(
            f"{row['workload']}: median_p={row['median_p_sec']} median_e={row['median_e_sec']} "
            f"P faster (point estimate)={row['p_faster_point_estimate']} "
            f"E/P ratio={row.get('ratio_e_over_p')} CI={row.get('ratio_ci95')} "
            f"CI excludes 1={row.get('ratio_ci_excludes_1')} verdict_eligible={row.get('verdict_eligible')}"
        )
        if row.get("note"):
            lines.append(row["note"])
    lines.append(f"Both point estimates say P is faster: {exp['both_point_estimates']}")
    return "\n".join(lines)


def run_selftest(
    *,
    root: Path | None = None,
    out: Path | None = None,
    runs: int = 5,
    warmup: int = 1,
    seed: int = 1,
    cooldown: float = 0.0,
    topo_json: str | None = None,
    argv: list[str] | None = None,
) -> int:
    root = root or repo_root()
    try:
        compute, memory = build_kat(root)
    except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
        print(f"error: kat build failed: {exc}", file=sys.stderr)
        return 1
    try:
        topo = discover_topology(root, topo_json)
    except TopologyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not topo.hybrid_visible:
        print("Hybrid P/E topology is not visible.")
        print(topo.hybrid_reason)
        print("selftest did not run P/E modes, so it cannot say whether P is faster than E.")
        print("unpinned remains available for `wbbench run`. kat was built: " f"{compute} , {memory}")
        return 0
    command_a = f"{_quote(compute)} {COMPUTE_ITERS}"
    command_b = f"{_quote(memory)} {MEMORY_ITERS}"
    doc = run_campaign(
        command_a=command_a,
        command_b=command_b,
        modes=["p", "e"],
        topology=topo,
        runs=runs,
        warmup=warmup,
        seed=seed,
        cooldown=cooldown,
        root=root,
        argv=argv if argv is not None else sys.argv,
    )
    doc["expectation"] = expectation_from_doc(doc, seed=seed)
    if out is not None:
        json_path, md_path = write_report(doc, out)
        print(f"wrote {json_path}")
        print(f"wrote {md_path}")
    else:
        print("per-CPU telemetry was not kept. Pass --out DIR to write report.json and report.md.")
    print(format_expectation(doc["expectation"]))
    if campaign_failed(doc):
        print("error: a selftest mode failed; see the messages above and report.json if --out was set", file=sys.stderr)
        return 1
    return 0
