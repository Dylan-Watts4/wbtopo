"""report.json / report.md. Markdown is a view of the JSON, not a second dataset."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LIMITATIONS: tuple[str, ...] = (
    "Busy-time deltas are system-wide. psutil.cpu_times(percpu=True) counts every process on the machine, not only the child. A CPU outside the pinned set can cross the busy threshold because another process ran there, and a CPU inside the set can do the same.",
    "Counters are sampled just before spawn and just after the child is reaped, so the window is slightly wider than wall time. They advance in OS accounting ticks, which are often coarser than the run. A zero delta does not prove the child did not run, and one tick does not prove the child ran for that whole tick.",
    "The busy list is the CPUs whose summed non-idle delta is at least max(1 ms, 5% of that run's wall time). Deltas below the threshold are still stored. The threshold only defines the list; it does not delete data. On Linux the sum is user+nice+system+irq+softirq+steal. guest and guest_nice are not added again, because Linux already includes them in user and nice. iowait is not counted as busy. On Windows the sum is user+system+interrupt+dpc. The fields actually summed are named on each run.",
    "Child user and system time are the direct child only. They do not include grandchildren. Command strings are split with shlex (POSIX) or CommandLineToArgvW (Windows) and are not run through a shell unless the command string itself names one. Wall time is time.perf_counter_ns from just before process creation until the child is reaped, and it includes startup. Wall time and child CPU time measure different things.",
    "Outliers use Tukey's 1.5×IQR rule on the measured wall times of that arm (numpy linear percentiles for Q1 and Q3). Flagged runs are never removed from medians, bootstrap resamples, ratios, or the report. Warmups are excluded from those statistics, are marked warmup, and stay in the run list.",
    "Runs with a non-zero exit code or a signal are kept and are included in the statistics when they have a wall time. The exit code or signal is on the run record.",
    "Each 95% interval is a percentile bootstrap of the sample median, or of the ratio of the two sample medians: 10,000 resamples, numpy linear percentiles at 2.5 and 97.5. Each interval uses its own numpy PCG64 generator seeded with the recorded seed. The interval is not bias-corrected and is not a model of thermal drift, background load, or dependence between runs. Significant means the ratio interval excludes 1, and it is a verdict only when both arms have at least 30 measured runs. With fewer runs the report still says whether the interval excludes 1 and marks that this is not a verdict. Comparing several modes is not corrected for the number of comparisons.",
    "Ratio is median wall time of B divided by median wall time of A. Above 1 means B is slower. Speedup of B is (median A − median B) / median A. For the preregistered comparison of 2 percentage points, multiply the absolute difference of two such speedups by 100.",
    "CI width for the unpinned:P-pinned comparison is the absolute length hi−lo of the ratio interval. width/estimate is that length divided by the point estimate. P-pinned in that comparison is mode p, every P thread. Mode p1 is not substituted for p. A single session cannot decide the three-session ±1% reproduction clause, and this report does not claim it.",
    "Affinity is the harness process mask. It is set before spawn so the child inherits it, then restored. The mask is read back and the read-back is stored. When the child's own mask was read in time, that reading is stored; when the child had already exited, the report says inheritance was not observed. Affinity is not a CPU reservation. Other processes can run on those CPUs, and the child may run on any CPU in the mask.",
    "On Windows, max_khz from wbtopo and the max frequency from psutil come from the Windows power API and are the base clock, not the turbo frequency. On the 21 Nov 2026 i9-12900K Windows probe every logical CPU reported max_khz 3200000, P and E alike, so that field did not distinguish core types. A psutil.cpu_freq sample taken after the child exits is one reading, not the frequency the child ran at. A reported max of 0 is stored as 0 and is not a usable maximum.",
    "p1 keeps one logical CPU from each P-core and drops SMT siblings. An OS sibling mask (Linux thread_siblings_list, or the logical processors in one Windows RelationProcessorCore record) is used when the topology source has one, and is labeled approximate false. wbtopo JSON does not carry that mask. p1 then groups P CPUs that share apic_id with the low log2(siblings) bits cleared, and is labeled approximate true. That matches Intel's APIC-ID SMT sub-field only when the platform uses that layout. If the group sizes do not match the sibling counts, p1 is refused and the reason is stored. p and e do not depend on that grouping.",
    "When the probe and the pure-Python fallback both run and their P or E lists differ, P/E modes are refused and both lists are stored. A --topo-json file is not compared with the live machine. The pure-Python fallback does not pin and does not read CPUID. A null pin_ok on a fallback document means pin was not attempted.",
    "The environment block records OS, kernel, CPU model, logical and physical counts, the topology document, Python, numpy, and psutil versions, the wbbench git SHA and dirty flag, the Windows power scheme or Linux scaling governor, battery AC state when the OS reports a battery, a load snapshot, the timestamp with timezone, the working directory, and the command lines. It does not record the full process environment. Per-arm variables passed to the child are recorded as env_overrides, not in this block. A null battery, governor, or load average means it was not reported. It does not mean the machine is on AC power or running a particular governor. The load snapshot is system-wide and includes other processes.",
    "The child's stdout and stderr are inherited, not captured, so they are not in this report.",
    "Peak memory is the direct child's high-water mark in bytes, read after the child is reaped and after wall time stops. It is not polled while the child runs, and it is not estimated when the read fails. On Linux it is ru_maxrss from wait4, converted from KiB to bytes. On macOS ru_maxrss is already bytes. On Windows it is PeakWorkingSetSize from GetProcessMemoryInfo on the still-open process handle. The same wait4 rusage is the one this report already treats as the direct child, not grandchildren. A null peak_mem_bytes has a peak_mem_error and stays null. The per-arm median uses non-null measured runs only. Warmups are excluded from that median and are not removed from the run list.",
)


def to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"refusing to encode a non-finite float: {value!r}")
        return value
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    # numpy scalars
    mod = type(value).__module__
    if mod == "numpy":
        if hasattr(value, "item"):
            return to_jsonable(value.item())
    raise TypeError(f"cannot encode {type(value).__name__}")


def _yes_no(value: Any) -> str:
    if value is None:
        return "not comparable"
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return str(value)


def _fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _fmt_overrides(overrides: Any) -> str:
    if not overrides:
        return "(none)"
    return json.dumps(overrides, ensure_ascii=False)


def _peak_cells(stats: dict | None, arm: str) -> tuple[str, str, str]:
    arm_stats = (stats or {}).get(arm) or {}
    if "peak_mem_median_bytes" not in arm_stats:
        return "n/a", "n/a", "n/a"
    return (
        _fmt(arm_stats.get("peak_mem_median_bytes")),
        _fmt(arm_stats.get("peak_mem_n")),
        _fmt(arm_stats.get("peak_mem_null_runs")),
    )


def _peak_sources(mode: dict) -> str:
    found: list[str] = []
    for run in mode.get("runs") or []:
        source = run.get("peak_mem_source")
        if source and source not in found:
            found.append(source)
    return ", ".join(found) if found else "n/a"


def _direction(ratio: float | None) -> str:
    if ratio is None:
        return "undefined"
    if ratio > 1:
        return "B slower"
    if ratio < 1:
        return "B faster"
    return "B equal to A"


def _significant_cell(stats: dict | None) -> str:
    if not stats:
        return "n/a"
    sig = stats.get("significant")
    ratio = stats.get("ratio") or {}
    excludes = ratio.get("excludes_one")
    if stats.get("verdict_eligible"):
        if sig is None:
            return "undefined"
        return "yes" if sig else "no"
    excl = "n/a" if excludes is None else ("yes" if excludes else "no")
    return f"not a verdict (n<30); CI excludes 1: {excl}"


def build_comparison(modes: list[dict]) -> dict[str, Any]:
    by = {m["mode"]: m for m in modes}
    wanted = ("p", "e", "unpinned", "p1")
    rows = []
    seen = set()

    def row_for(mode: str, mode_doc: dict | None) -> dict[str, Any]:
        if mode_doc is None or not mode_doc.get("stats"):
            return {"mode": mode, "status": "not run" if mode_doc is None else "no stats", "error": None if mode_doc is None else mode_doc.get("error")}
        stats = mode_doc["stats"]
        ratio = stats["ratio"]
        return {
            "mode": mode,
            "status": "run",
            "error": mode_doc.get("error"),
            "direction": _direction(ratio.get("estimate")),
            "ci_excludes_1": ratio.get("excludes_one"),
            "significant": stats.get("significant"),
            "verdict_eligible": stats.get("verdict_eligible"),
            "ratio": ratio.get("estimate"),
            "ci": [ratio.get("lo"), ratio.get("hi")],
            "ci_width": ratio.get("width"),
            "speedup_B": stats.get("speedup_B"),
            "median_A": stats["A"]["median"],
            "median_B": stats["B"]["median"],
        }

    for name in wanted:
        rows.append(row_for(name, by.get(name)))
        seen.add(name)
    for mode_doc in modes:
        if mode_doc["mode"] not in seen:
            rows.append(row_for(mode_doc["mode"], mode_doc))

    def present(name: str) -> dict | None:
        for row in rows:
            if row["mode"] == name and row["status"] == "run":
                return row
        return None

    core_rows = [present(name) for name in ("p", "e", "unpinned")]
    core_rows = [row for row in core_rows if row is not None]
    signs = {row["mode"]: row["direction"] for row in core_rows}
    sigs = {row["mode"]: row["ci_excludes_1"] for row in core_rows}
    signs_agree = None if len(core_rows) < 2 else len(set(signs.values())) == 1
    # Significance agreement ignores modes whose interval is undefined.
    sig_defined = {k: v for k, v in sigs.items() if v is not None}
    sig_agree = None if len(sig_defined) < 2 else len(set(sig_defined.values())) == 1

    p_row, e_row, u_row = present("p"), present("e"), present("unpinned")
    if p_row and e_row and p_row["ci_excludes_1"] is not None and e_row["ci_excludes_1"] is not None:
        differ = p_row["direction"] != e_row["direction"] or p_row["ci_excludes_1"] != e_row["ci_excludes_1"]
        differ_note = (
            f"P-only direction {p_row['direction']}, CI excludes 1: {p_row['ci_excludes_1']}. "
            f"E-only direction {e_row['direction']}, CI excludes 1: {e_row['ci_excludes_1']}."
        )
    elif p_row and e_row:
        differ = None
        differ_note = "p and e both ran, but a ratio CI is missing, so sign/significance was not scored as a boolean."
    else:
        missing = [name for name in ("p", "e") if present(name) is None]
        differ = None
        if len(missing) == 2:
            differ_note = "not comparable; modes p and e were not run."
        else:
            differ_note = f"not comparable; mode {missing[0]} was not run."

    width_ratio = None
    if p_row is None and u_row is None:
        width_note = "not computed; modes p and unpinned were not run."
    elif p_row is None:
        width_note = "not computed; mode p was not run."
    elif u_row is None:
        width_note = "not computed; unpinned was not run."
    else:
        width_note = "not computed."
    if u_row and p_row:
        wu, wp = u_row["ci_width"], p_row["ci_width"]
        if wu is None or wp is None:
            width_note = "not computed; a ratio CI width is missing."
        elif wp == 0:
            width_note = "not computed; the mode p ratio CI width is 0, and dividing by it would hide that."
        else:
            width_ratio = wu / wp
            width_note = (
                "absolute (hi−lo) of the unpinned ratio CI divided by absolute (hi−lo) of mode p. "
                "Mode p1 is not used here."
            )

    p_eligible = bool(p_row and p_row["verdict_eligible"])
    e_eligible = bool(e_row and e_row["verdict_eligible"])
    u_eligible = bool(u_row and u_row["verdict_eligible"])
    if not (p_row and e_row and u_row and p_eligible and e_eligible and u_eligible):
        success = "not applicable"
        success_note = (
            "The within-session success condition needs verdict-eligible results "
            "(at least 30 measured runs per arm) for modes p, e, and unpinned."
        )
    elif differ is None or (width_ratio is None and differ is False):
        success = "not applicable"
        success_note = "A clause of the within-session condition could not be evaluated. " + width_note
    elif differ or (width_ratio is not None and width_ratio >= 2):
        success = "met"
        success_note = (
            "Within this single session, the unpinned ratio CI is at least 2× the mode-p CI "
            "or P-only and E-only differ in sign or significance. "
            "This is a mechanical reading of PREREGISTRATION.md, not a claim that the study succeeded."
        )
    else:
        success = "not met"
        success_note = (
            "Within this single session, the unpinned ratio CI is not 2× the mode-p CI, "
            "and P-only and E-only do not differ in sign or significance. "
            "This is a mechanical reading of PREREGISTRATION.md, not a claim that the study failed overall."
        )

    return {
        "rows": rows,
        "point_estimate_signs": signs,
        "point_estimate_signs_agree": signs_agree,
        "ci_excludes_1": sigs,
        "ci_excludes_1_agree": sig_agree,
        "p_vs_e_differ_in_sign_or_significance": differ,
        "p_vs_e_note": differ_note,
        "unpinned_over_p_ci_width": width_ratio,
        "unpinned_over_p_note": width_note,
        "within_session_success_condition": success,
        "within_session_success_note": success_note,
        "three_session_note": (
            "P-pinned medians within ±1% across 3 sessions with reboots between "
            "cannot be decided from this file. This report does not claim it."
        ),
        "kill_criterion_note": (
            "The kill criterion compares an unpinned hyperfine or pyperf interval with ours. "
            "wbbench did not run hyperfine or pyperf."
        ),
    }


def render_markdown(doc: dict) -> str:
    proto = doc["protocol"]
    env = doc["environment"]
    topo = doc["topology"]
    lines: list[str] = []
    lines.append("# wbbench report")
    lines.append("")
    lines.append(f"Timestamp: {env.get('timestamp')}")
    git = env.get("git") or {}
    lines.append(f"wbbench git: {git.get('sha')} (dirty: {git.get('dirty')})")
    lines.append(f"Commands: A `{doc['commands']['a']}`  B `{doc['commands']['b']}`")
    if "env_overrides" not in doc:
        lines.append("Env overrides (`env_overrides`): not recorded")
    else:
        overrides = doc.get("env_overrides") or {}
        lines.append(
            "Env overrides (`env_overrides`): "
            f"A {_fmt_overrides(overrides.get('a'))}  "
            f"B {_fmt_overrides(overrides.get('b'))}"
        )
    lines.append(
        f"Runs per arm: {proto['runs_per_arm']} (verdict eligible: {proto['verdict_eligible']}). "
        f"Warmups per arm: {proto['warmups_per_arm']} (recorded, excluded from stats). "
        f"Seed: {proto['order_seed']}."
    )
    lines.append("")
    lines.append("Full-precision numbers, per-CPU deltas, and the unmodified topology document are in `report.json` in this directory. Every run is in the tables below, including warmups, outliers, and non-zero exits.")
    lines.append("")
    lines.append("## Environment")
    lines.append("")
    os_info = env.get("os") or {}
    lines.append(f"- OS: {os_info.get('platform')} / kernel {os_info.get('release')}")
    cpu = env.get("cpu_model") or {}
    lines.append(f"- CPU model (proc/cpuinfo): {cpu.get('proc_cpuinfo_model_name')}")
    lines.append(f"- CPU model (platform.processor): {cpu.get('platform_processor')}")
    counts = env.get("cpu_counts") or {}
    lines.append(
        f"- CPUs: logical {counts.get('psutil_logical')}, physical {counts.get('psutil_physical')}"
    )
    lines.append(f"- Python: {env.get('python', {}).get('version', '').splitlines()[0] if env.get('python') else 'n/a'}")
    lines.append(f"- numpy {env.get('numpy_version')}, psutil {env.get('psutil_version')}")
    power = env.get("power") or {}
    if power.get("available") and power.get("distinct") is not None:
        lines.append(f"- CPU governor: {power.get('distinct')} (per CPU in report.json)")
    elif power.get("note"):
        lines.append(f"- CPU governor / power scheme: {power.get('note')}")
    else:
        lines.append(f"- Power scheme available: {power.get('available')}")
    ac = env.get("ac_power") or {}
    lines.append(f"- AC / battery: power_plugged={ac.get('power_plugged')} available={ac.get('available')}")
    load = env.get("load_before_runs") or {}
    lines.append(f"- Load average (1, 5, 15): {load.get('loadavg_1_5_15')}")
    lines.append(f"- CPU percent over {load.get('cpu_percent_interval_sec')}s before runs (mean): {load.get('cpu_percent_mean')}")
    lines.append("")
    lines.append("## Topology")
    lines.append("")
    lines.append(f"- Source: {topo.get('source')}")
    lines.append(f"- Probe verdict (as recorded, not rewritten): {topo.get('probe_verdict')}")
    lines.append(f"- Hybrid visible to the harness: {topo.get('hybrid_visible')}")
    lines.append(f"- Reason: {topo.get('hybrid_reason')}")
    lines.append(f"- P CPUs: {topo.get('p_cpus')}")
    lines.append(f"- E CPUs: {topo.get('e_cpus')}")
    lines.append(
        f"- p1 CPUs: {topo.get('p1_cpus')} (method {topo.get('p1_method')}, "
        f"approximate: {topo.get('p1_approximate')})"
    )
    lines.append(f"- p1 note: {topo.get('p1_reason')}")
    if topo.get("summary_mismatch"):
        lines.append("- Summary mismatches (mode masks follow the cpu list):")
        for item in topo["summary_mismatch"]:
            lines.append(f"  - {item}")
    for note in topo.get("notes") or []:
        lines.append(f"- Note: {note}")
    lines.append("")
    lines.append("| cpu | effective | cpuid | os/sysfs | siblings | apic | max_khz |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for cpu_row in topo.get("cpus") or []:
        os_type = cpu_row.get("os_type", cpu_row.get("sysfs_type"))
        lines.append(
            f"| {cpu_row.get('cpu')} | {cpu_row.get('effective_type')} | {cpu_row.get('cpuid_type')} | "
            f"{os_type} | {cpu_row.get('siblings')} | {cpu_row.get('apic_id')} | {cpu_row.get('max_khz')} |"
        )
    lines.append("")
    lines.append("## Results by mode")
    lines.append("")
    lines.append("| mode | median A (s) | median B (s) | ratio B/A | 95% CI | CI width (hi−lo) | width/estimate | significant? |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for mode in doc["modes"]:
        stats = mode.get("stats")
        if not stats:
            lines.append(f"| {mode['mode']} | n/a | n/a | n/a | n/a | n/a | n/a | n/a |")
            if mode.get("error"):
                lines.append("")
                lines.append(f"Mode `{mode['mode']}` error: {mode['error']}")
                lines.append("")
            continue
        ratio = stats["ratio"]
        ci = "n/a" if ratio.get("lo") is None else f"[{_fmt(ratio['lo'])}, {_fmt(ratio['hi'])}]"
        lines.append(
            f"| {mode['mode']} | {_fmt(stats['A']['median'])} | {_fmt(stats['B']['median'])} | "
            f"{_fmt(ratio.get('estimate'))} | {ci} | {_fmt(ratio.get('width'))} | "
            f"{_fmt(ratio.get('width_relative'))} | {_significant_cell(stats)} |"
        )
    lines.append("")
    lines.append("Speedup of B is (median A − median B) / median A and is in `report.json` (`speedup_B`). Positive means B is faster.")
    lines.append("Outliers are flagged in the per-run tables and are included in the medians above.")
    lines.append("")
    lines.append("## Peak memory")
    lines.append("")
    lines.append(
        "Peak memory (`peak_mem_bytes`) is bytes, read after the child exits and after wall time stops. "
        "The per-arm median (`peak_mem_median_bytes`) uses non-null measured runs only. "
        "`peak_mem_null_runs` counts measured runs with a null reading. "
        "`peak_mem_n` is how many non-null measured runs went into the median. "
        "`peak_mem_source` names the counter. A null reading is not an estimate; the reason is `peak_mem_error`."
    )
    lines.append("")
    lines.append(
        "| mode | median peak A (bytes) | A n | A null | median peak B (bytes) | B n | B null | peak_mem_source |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for mode in doc["modes"]:
        stats = mode.get("stats")
        a_med, a_n, a_null = _peak_cells(stats, "A")
        b_med, b_n, b_null = _peak_cells(stats, "B")
        lines.append(
            f"| {mode['mode']} | {a_med} | {a_n} | {a_null} | {b_med} | {b_n} | {b_null} | {_peak_sources(mode)} |"
        )
    lines.append("")
    lines.append("## Does the conclusion hold per core type?")
    lines.append("")
    comp = doc["comparison"]
    lines.append("| mode | point-estimate direction | CI excludes 1 | significant? | ratio B/A | CI width (hi−lo) | speedup of B |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for row in comp["rows"]:
        if row["status"] != "run":
            lines.append(f"| {row['mode']} | {row['status']} |  |  |  |  |  |")
            continue
        sig = "n/a" if row["significant"] is None else ("yes" if row["significant"] else "no")
        if row["verdict_eligible"] is False:
            sig = "not a verdict (n<30)"
        lines.append(
            f"| {row['mode']} | {row['direction']} | {_fmt(row['ci_excludes_1'])} | {sig} | "
            f"{_fmt(row['ratio'])} | {_fmt(row['ci_width'])} | {_fmt(row['speedup_B'])} |"
        )
    lines.append("")
    lines.append(f"Point-estimate signs for p, e, and unpinned: {comp['point_estimate_signs'] or 'none of these modes were run'}.")
    lines.append(f"Those signs agree: {_yes_no(comp['point_estimate_signs_agree'])}.")
    lines.append(f"CI-excludes-1 values for p, e, and unpinned: {comp['ci_excludes_1'] or 'none of these modes were run'}.")
    lines.append(f"Those agree: {_yes_no(comp['ci_excludes_1_agree'])}.")
    lines.append(
        f"P-only versus E-only differ in sign or significance: "
        f"{_yes_no(comp['p_vs_e_differ_in_sign_or_significance'])}. {comp['p_vs_e_note']}"
    )
    lines.append(
        f"Unpinned:P-pinned CI-width ratio: {_fmt(comp['unpinned_over_p_ci_width'])}. {comp['unpinned_over_p_note']}"
    )
    lines.append(
        f"Within-session success condition: {comp['within_session_success_condition']}. {comp['within_session_success_note']}"
    )
    lines.append(comp["three_session_note"])
    lines.append(comp["kill_criterion_note"])
    lines.append("")
    lines.append("## Runs")
    lines.append("")
    for mode in doc["modes"]:
        lines.append(f"### {mode['mode']}")
        lines.append("")
        if mode.get("error"):
            lines.append(f"Error: {mode['error']}")
            lines.append("")
        lines.append(
            "| # | warmup | arm | wall_s | exit | signal | outlier | peak_mem_bytes | busy_cpus | outside pinned set |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for run in mode.get("runs") or []:
            tel = run.get("telemetry") or {}
            outside = tel.get("busy_outside_pinned_set")
            lines.append(
                f"| {run.get('sequence_index')} | {_fmt(run.get('warmup'))} | {run.get('arm')} | "
                f"{_fmt(run.get('wall_sec'))} | {_fmt(run.get('exit_code'))} | {_fmt(run.get('signal'))} | "
                f"{_fmt(run.get('outlier'))} | {_fmt(run.get('peak_mem_bytes'))} | {tel.get('busy_cpus')} | {outside} |"
            )
        peak_errors = [run for run in (mode.get("runs") or []) if run.get("peak_mem_error")]
        if peak_errors:
            lines.append("")
            lines.append("`peak_mem_error` (null readings, not estimates):")
            for run in peak_errors:
                lines.append(
                    f"- sequence {run.get('sequence_index')} arm {run.get('arm')}: {run.get('peak_mem_error')}"
                )
        lines.append("")
    lines.append("## Limitations")
    lines.append("")
    for index, item in enumerate(doc["limitations"], start=1):
        lines.append(f"{index}. {item}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_report(doc: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(to_jsonable(doc), indent=2, allow_nan=False) + "\n"
    json_path = out_dir / "report.json"
    md_path = out_dir / "report.md"
    json_path.write_text(text, encoding="utf-8")
    loaded = json.loads(text)
    md_path.write_text(render_markdown(loaded), encoding="utf-8")
    return json_path, md_path
