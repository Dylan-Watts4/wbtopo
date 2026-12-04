"""Ratio CIs and clause checks for the Python 3.15 JIT case study.

Wall-time ratio intervals come from wbbench.stats.bootstrap_ratio_ci: 10,000
resamples, 2.5 and 97.5 percentiles, numpy linear, numpy PCG64, seeded.
That is the function named in PREREGISTRATION.md. This module does not
reimplement it.

The bootstrap CI of (speedup on mode p minus speedup on mode e), and any
sentinel figure, are supplementary. They are not verdict inputs.

Nothing this module prints is a measured result unless the JSON it read came
from the frozen sessions. The synthetic fixtures are not those sessions.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from wbbench.stats import (
    CI_PERCENTILES,
    MIN_VERDICT_RUNS,
    N_RESAMPLES,
    _rng,
    bootstrap_ratio_ci,
    peak_mem_median,
)

WIDTH_AT_LEAST = 2.0
COMPARATOR_FACTOR = 1.25
SPEEDUP_POINTS = 2.0
REPRODUCTION_MAX_OVER_MIN = 1.01

NOT_A_MEASUREMENT = (
    "This is a calculation on the samples it was given. "
    "It is not a case-study result. The synthetic fixtures are not a session."
)


def _load(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sign(estimate: float | None) -> int | None:
    if estimate is None:
        return None
    if estimate > 1:
        return 1
    if estimate < 1:
        return -1
    return 0


def _speedup(median_a: float | None, median_b: float | None) -> float | None:
    if median_a is None or median_b is None or median_a == 0:
        return None
    return (median_a - median_b) / median_a


def _measured_runs(runs: list[dict[str, Any]], arm: str) -> list[dict[str, Any]]:
    chosen = []
    for run in runs:
        if run.get("arm") != arm or run.get("warmup"):
            continue
        if run.get("included_in_stats") is False:
            continue
        chosen.append(run)
    return chosen


def _wall_times(runs: list[dict[str, Any]]) -> list[float]:
    times = []
    for run in runs:
        wall = run.get("wall_sec")
        if wall is None:
            continue
        times.append(float(wall))
    return times


def _nonzero_exit(runs: list[dict[str, Any]]) -> bool:
    for run in runs:
        code = run.get("exit_code")
        if code not in (None, 0):
            return True
        if run.get("signal") not in (None, 0):
            return True
    return False


def ratio_block(a_values: list[float], b_values: list[float], *, seed: int) -> dict[str, Any]:
    """Ratio CI via wbbench's bootstrap, plus the preregistered sign and speedup."""
    ratio = bootstrap_ratio_ci(a_values, b_values, seed=seed)
    n_ok = len(a_values) >= MIN_VERDICT_RUNS and len(b_values) >= MIN_VERDICT_RUNS
    excludes = ratio.get("excludes_one")
    if not n_ok or excludes is None:
        significant = None
    else:
        significant = bool(excludes)
    return {
        "ratio": ratio,
        "sign": _sign(ratio.get("estimate")),
        "significant": significant,
        "verdict_eligible": n_ok and excludes is not None,
        "speedup_B": _speedup(ratio.get("median_a"), ratio.get("median_b")),
        "n_a": len(a_values),
        "n_b": len(b_values),
        "seed": seed,
        "n_resamples": ratio.get("n_resamples"),
        "percentiles": ratio.get("percentiles"),
        "generator": ratio.get("generator"),
    }


def bootstrap_speedup_difference_ci(
    p_a: list[float],
    p_b: list[float],
    e_a: list[float],
    e_b: list[float],
    *,
    seed: int,
    n_resamples: int = N_RESAMPLES,
) -> dict[str, Any]:
    """Supplementary CI of speedup_p - speedup_e.

    The four measured samples are resampled independently. Index draws use a
    fresh numpy PCG64 seeded with ``seed``, in the order pA, pB, eA, eB, the
    same generator and the same percentile rule as bootstrap_ratio_ci. A draw
    whose median(A) is 0 is not dropped: if any occur, no interval is published.
    """
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")
    point_p = _speedup(float(np.median(p_a)), float(np.median(p_b)))
    point_e = _speedup(float(np.median(e_a)), float(np.median(e_b)))
    point = None if point_p is None or point_e is None else point_p - point_e
    base: dict[str, Any] = {
        "role": "supplementary",
        "verdict_input": False,
        "statistic": "speedup_p - speedup_e",
        "estimate": point,
        "n_resamples": n_resamples,
        "seed": seed,
        "method": "percentile",
        "percentile_method": "linear",
        "percentiles": list(CI_PERCENTILES),
        "generator": "numpy.random.PCG64",
        "resample": "pA, pB, eA, eB independently; that draw order",
        "note": (
            "Supplementary only. Does not replace the point-estimate rule that "
            "|speedup_p - speedup_e| * 100 <= 2. Not a verdict input."
        ),
    }
    if point is None:
        return {**base, "lo": None, "hi": None, "width": None, "contains_0": None, "entirely_inside_pm_0_02": None}
    arrays = [np.asarray(sample, dtype=float) for sample in (p_a, p_b, e_a, e_b)]
    rng = _rng(seed)
    medians = []
    for arr in arrays:
        idx = rng.integers(0, arr.shape[0], size=(n_resamples, arr.shape[0]))
        medians.append(np.median(arr[idx], axis=1))
    p_med_a, p_med_b, e_med_a, e_med_b = medians
    bad = (p_med_a == 0) | (e_med_a == 0)
    n_bad = int(np.sum(bad))
    if n_bad:
        return {
            **base,
            "lo": None,
            "hi": None,
            "width": None,
            "contains_0": None,
            "entirely_inside_pm_0_02": None,
            "undefined_denominator_draws": n_bad,
            "note": base["note"] + f" {n_bad} draws had median(A)=0. No CI is reported.",
        }
    diff = ((p_med_a - p_med_b) / p_med_a) - ((e_med_a - e_med_b) / e_med_a)
    lo, hi = np.percentile(diff, list(CI_PERCENTILES), method="linear")
    lo_f, hi_f = float(lo), float(hi)
    return {
        **base,
        "lo": lo_f,
        "hi": hi_f,
        "width": hi_f - lo_f,
        "contains_0": bool(lo_f <= 0.0 <= hi_f),
        "entirely_inside_pm_0_02": bool(lo_f >= -0.02 and hi_f <= 0.02),
        "undefined_denominator_draws": 0,
    }


def _peak_for_arm(runs: list[dict[str, Any]]) -> dict[str, Any]:
    readings: list[int | None] = []
    sources = []
    for run in runs:
        value = run.get("peak_mem_bytes")
        if value is None:
            readings.append(None)
        else:
            readings.append(int(value))
        source = run.get("peak_mem_source")
        if source:
            sources.append(source)
    summary = peak_mem_median(readings)
    summary["sources"] = sorted(set(sources))
    return summary


def analyse_wbbench(doc: dict[str, Any], *, seed: int | None = None) -> dict[str, Any]:
    protocol = doc.get("protocol") or {}
    report_seed = protocol.get("bootstrap_seed", protocol.get("order_seed"))
    if seed is None:
        if report_seed is None:
            raise ValueError("wbbench report has no bootstrap_seed; pass --seed")
        seed = int(report_seed)
    elif report_seed is not None and int(report_seed) != int(seed):
        raise ValueError(
            f"wbbench bootstrap_seed is {report_seed}, --seed is {seed}. "
            "Refusing to recompute the interval with a different seed."
        )
    modes_out = []
    clean = True
    for mode in doc.get("modes") or []:
        name = mode.get("mode")
        if mode.get("error") or not mode.get("runs"):
            clean = False
            modes_out.append({"mode": name, "status": "not run", "error": mode.get("error")})
            continue
        runs = mode["runs"]
        a_runs = _measured_runs(runs, "A")
        b_runs = _measured_runs(runs, "B")
        if _nonzero_exit(a_runs) or _nonzero_exit(b_runs):
            clean = False
        block = ratio_block(_wall_times(a_runs), _wall_times(b_runs), seed=seed)
        block["mode"] = name
        block["status"] = "run"
        block["peak_mem"] = {"A": _peak_for_arm(a_runs), "B": _peak_for_arm(b_runs)}
        modes_out.append(block)
    by = {row["mode"]: row for row in modes_out if row.get("status") == "run"}
    return {
        "source": "wbbench",
        "seed": seed,
        "clean": clean,
        "env_overrides": doc.get("env_overrides"),
        "modes": modes_out,
        "clauses": _wbbench_clauses(by, clean=clean),
        "peak_mem_medians": {
            name: row.get("peak_mem") for name, row in by.items()
        },
    }


def _width(block: dict[str, Any] | None) -> float | None:
    if not block:
        return None
    return (block.get("ratio") or {}).get("width")


def _wbbench_clauses(by: dict[str, dict[str, Any]], *, clean: bool) -> dict[str, Any]:
    p, e, unpinned = by.get("p"), by.get("e"), by.get("unpinned")
    wp, wu = _width(p), _width(unpinned)
    if wp is None or wu is None:
        width_ratio = None
        width_note = "not computed; mode p or unpinned has no ratio CI width"
    elif wp == 0:
        width_ratio = None
        width_note = "not computed; the mode p ratio CI width is 0, and dividing by it would hide that"
    else:
        width_ratio = wu / wp
        width_note = " (hi-lo unpinned) / (hi-lo mode p). Mode p1 is not used."
    width_met = None if width_ratio is None else bool(width_ratio >= WIDTH_AT_LEAST)
    sign_differs = None
    significance_differs = None
    if p and e and p.get("sign") is not None and e.get("sign") is not None:
        sign_differs = p["sign"] != e["sign"]
    if p and e and p.get("significant") is not None and e.get("significant") is not None:
        significance_differs = bool(p["significant"]) != bool(e["significant"])
    disagreement = None
    if sign_differs is None and significance_differs is None:
        disagreement = None
    else:
        disagreement = bool(sign_differs) or bool(significance_differs)
    eligible = bool(
        clean
        and p
        and e
        and unpinned
        and p.get("verdict_eligible")
        and e.get("verdict_eligible")
        and unpinned.get("verdict_eligible")
    )
    met = None
    if eligible and (width_met or disagreement):
        met = True
    elif eligible:
        met = False
    speed_p = None if not p else p.get("speedup_B")
    speed_e = None if not e else e.get("speedup_B")
    points = None
    within = None
    if speed_p is not None and speed_e is not None:
        points = abs(speed_p - speed_e) * 100
        within = bool(points <= SPEEDUP_POINTS)
    return {
        "verdict_eligible": eligible,
        "clean": clean,
        "width_ratio_unpinned_over_p": width_ratio,
        "width_ratio_note": width_note,
        "width_at_least_2": width_met,
        "p_vs_e_sign_differs": sign_differs,
        "p_vs_e_significance_differs": significance_differs,
        "p_vs_e_disagreement": disagreement,
        "clause1_met": met,
        "speedup_p": speed_p,
        "speedup_e": speed_e,
        "speedup_abs_diff_percentage_points": points,
        "speedup_within_2_points": within if eligible else None,
        "speedup_within_2_points_value": within,
        "p1_not_used": True,
        "note": (
            "clause1 is a verdict only when the campaign is clean and modes p, e, and "
            "unpinned each have at least 30 measured runs with a defined ratio CI. "
            "The 2 percentage-point check is the point estimate. p1 is ignored."
        ),
    }


def _attach_speedup_ci(doc: dict[str, Any], analysis: dict[str, Any], *, seed: int) -> dict[str, Any]:
    by_runs: dict[str, tuple[list[float], list[float]]] = {}
    for mode in doc.get("modes") or []:
        if not mode.get("runs"):
            continue
        a_runs = _measured_runs(mode["runs"], "A")
        b_runs = _measured_runs(mode["runs"], "B")
        by_runs[mode.get("mode")] = (_wall_times(a_runs), _wall_times(b_runs))
    if "p" in by_runs and "e" in by_runs:
        ci = bootstrap_speedup_difference_ci(*by_runs["p"], *by_runs["e"], seed=seed)
    else:
        ci = {
            "role": "supplementary",
            "verdict_input": False,
            "estimate": None,
            "lo": None,
            "hi": None,
            "note": "Supplementary CI not computed; mode p or e is missing. Not a verdict input.",
        }
    analysis["supplementary"] = {"speedup_difference_ci": ci}
    return analysis


def _hyperfine_times(result: dict[str, Any]) -> tuple[list[float], list[int | None], list[int | None]]:
    """Measured wall times, exit codes, and optional peak-resident bytes.

    Hyperfine does not export warmups. A ``summary`` object is ignored: the
    ratio uses the raw samples and wbbench's bootstrap, not hyperfine's mean.
    """
    times: list[float] = []
    codes: list[int | None] = []
    peaks: list[int | None] = []
    if "measurements" in result:
        for row in result["measurements"]:
            wall = row.get("time_wall_clock")
            if isinstance(wall, dict):
                if wall.get("unit") not in (None, "second"):
                    raise ValueError(f"hyperfine wall unit is {wall.get('unit')!r}, expected second")
                times.append(float(wall["value"]))
            else:
                times.append(float(wall))
            code = row.get("exit_code")
            codes.append(None if code is None else int(code))
            mem = row.get("memory_peak_resident")
            if mem is None:
                peaks.append(None)
            elif isinstance(mem, dict):
                if mem.get("unit") not in (None, "byte"):
                    raise ValueError(f"hyperfine memory unit is {mem.get('unit')!r}, expected byte")
                peaks.append(int(mem["value"]))
            else:
                peaks.append(int(mem))
        return times, codes, peaks
    if "times" in result:
        for value in result["times"]:
            times.append(float(value))
            codes.append(0)
            peaks.append(None)
        return times, codes, peaks
    raise ValueError("hyperfine result has neither measurements nor times")


def _arm_from_environment(result: dict[str, Any]) -> str | None:
    env = result.get("environment") or {}
    jit = env.get("PYTHON_JIT")
    if jit == "0":
        return "A"
    if jit == "1":
        return "B"
    return None


def analyse_hyperfine(doc: dict[str, Any], *, seed: int, first_arm: str = "A") -> dict[str, Any]:
    results = doc.get("results") or []
    if len(results) != 2:
        raise ValueError(f"hyperfine JSON must contain exactly two results, found {len(results)}")
    labeled: dict[str, dict[str, Any]] = {}
    env_arms = [_arm_from_environment(row) for row in results]
    if env_arms[0] and env_arms[1] and set(env_arms) == {"A", "B"}:
        for row, arm in zip(results, env_arms):
            labeled[arm] = row
        assignment = "PYTHON_JIT in the hyperfine environment field"
    else:
        if first_arm not in {"A", "B"}:
            raise ValueError("--first-arm must be A or B")
        second = "B" if first_arm == "A" else "A"
        labeled[first_arm] = results[0]
        labeled[second] = results[1]
        assignment = f"--first-arm {first_arm}; environment did not name both arms"
    parsed = {arm: _hyperfine_times(labeled[arm]) for arm in ("A", "B")}
    clean = all(code in (None, 0) for _times, codes, _peaks in parsed.values() for code in codes)
    block = ratio_block(parsed["A"][0], parsed["B"][0], seed=seed)
    if not clean:
        block["verdict_eligible"] = False
        block["significant"] = None
    peaks = {}
    for arm in ("A", "B"):
        readings = parsed[arm][2]
        if any(value is not None for value in readings):
            peaks[arm] = peak_mem_median(readings)
            peaks[arm]["source"] = "hyperfine_memory_peak_resident"
            peaks[arm]["role"] = "not a verdict input; hyperfine's counter, not windows_peak_working_set"
    return {
        "source": "hyperfine",
        "seed": seed,
        "clean": clean,
        "arm_assignment": assignment,
        "commands": {"A": labeled["A"].get("command"), "B": labeled["B"].get("command")},
        "ignored_hyperfine_summary": True,
        "block": block,
        "peak_mem_medians": peaks,
    }


def _pyperf_values(doc: dict[str, Any]) -> tuple[list[float], dict[str, Any]]:
    values: list[float] = []
    affinity: Any = "not present"
    benchmarks = doc.get("benchmarks") or []
    for bench in benchmarks:
        meta = bench.get("metadata") or {}
        if "cpu_affinity" in meta:
            affinity = meta.get("cpu_affinity")
        for run in bench.get("runs") or []:
            # warmups are a separate list of [loops, time] pairs. Do not read them.
            for value in run.get("values") or []:
                values.append(float(value))
    top = doc.get("metadata") or {}
    if affinity == "not present" and "cpu_affinity" in top:
        affinity = top.get("cpu_affinity")
    return values, {"cpu_affinity": affinity}


def analyse_pyperf(off: dict[str, Any], on: dict[str, Any], *, seed: int) -> dict[str, Any]:
    a_values, a_meta = _pyperf_values(off)
    b_values, b_meta = _pyperf_values(on)
    if not a_values or not b_values:
        raise ValueError("pyperf JSON has no measured values. Warmups were not used as values.")
    block = ratio_block(a_values, b_values, seed=seed)
    return {
        "source": "pyperf",
        "seed": seed,
        "clean": True,
        "block": block,
        "metadata": {"A": a_meta, "B": b_meta},
        "note": (
            "Values are the measured pyperf samples. In-worker warmups are not included. "
            "Each worker also ran unreported warmups, so this is a different warmup structure "
            "from wbbench. cpu_affinity is recorded and was not set by this protocol."
        ),
    }


def _comparator(name: str, comp: dict[str, Any], ours: dict[str, Any] | None) -> dict[str, Any]:
    """1.25× check and same-conclusion check. ``ours`` is one wbbench mode."""
    comp_block = comp["block"]
    ours_width = _width(ours)
    comp_width = _width(comp_block)
    if ours_width is None or comp_width is None or not comp.get("clean") or not (ours or {}).get("verdict_eligible"):
        le_125 = None
        quotient = None
    else:
        le_125 = bool(comp_width <= COMPARATOR_FACTOR * ours_width)
        quotient = None if ours_width == 0 else comp_width / ours_width
    same = None
    if (
        comp.get("clean")
        and ours
        and ours.get("verdict_eligible")
        and comp_block.get("verdict_eligible")
        and ours.get("sign") is not None
        and comp_block.get("sign") is not None
    ):
        same = bool(ours["sign"] == comp_block["sign"] and bool(ours["significant"]) == bool(comp_block["significant"]))
    return {
        "comparator": name,
        "ours_mode": None if not ours else ours.get("mode"),
        "ours_width": ours_width,
        "comparator_width": comp_width,
        "width_quotient": quotient,
        "width_le_1_25_times_ours": le_125,
        "same_conclusion": same,
        "verdict_input": True,
    }


def reproduction(medians: list[float]) -> dict[str, Any]:
    """Per-arm max(session medians) / min(session medians) <= 1.01. Needs exactly 3."""
    if len(medians) != 3:
        return {
            "n": len(medians),
            "max_over_min": None,
            "passes": None,
            "verdict": False,
            "note": "The ±1% check needs exactly 3 valid sessions. Discarded sessions are not replaced.",
        }
    lo = min(medians)
    hi = max(medians)
    if lo == 0:
        return {
            "n": 3,
            "max_over_min": None,
            "passes": None,
            "verdict": False,
            "note": "min session median is 0; the ratio was not invented.",
        }
    ratio = hi / lo
    return {
        "n": 3,
        "medians": list(medians),
        "max_over_min": ratio,
        "passes": bool(ratio <= REPRODUCTION_MAX_OVER_MIN),
        "verdict": True,
        "threshold": REPRODUCTION_MAX_OVER_MIN,
        "note": "Per arm, on mode p only. A miss is a failed success criterion, not a reason to rerun.",
    }


def _mode_p_medians(analysis: dict[str, Any]) -> tuple[float | None, float | None]:
    for row in analysis["modes"]:
        if row.get("mode") == "p" and row.get("status") == "run":
            ratio = row["ratio"]
            return ratio.get("median_a"), ratio.get("median_b")
    return None, None


def analyse_sessions(
    sessions: list[dict[str, Any]],
    *,
    discarded: dict[int, str] | None = None,
) -> dict[str, Any]:
    """Three-session reproduction. ``sessions`` are wbbench analyses, in order.

    ``discarded`` maps a 1-based session number to a reason. A discarded session
    is reported and is not one of the three valid medians. It is not replaced.
    """
    discarded = discarded or {}
    rows = []
    med_a: list[float] = []
    med_b: list[float] = []
    clause1 = []
    for index, analysis in enumerate(sessions, start=1):
        reason = discarded.get(index)
        median_a, median_b = _mode_p_medians(analysis)
        row = {
            "session": index,
            "discarded": reason is not None,
            "discard_reason": reason,
            "median_a_p": median_a,
            "median_b_p": median_b,
            "clause1_met": None if reason else (analysis.get("clauses") or {}).get("clause1_met"),
            "seed": analysis.get("seed"),
        }
        rows.append(row)
        if reason is None and median_a is not None and median_b is not None:
            med_a.append(median_a)
            med_b.append(median_b)
            clause1.append(row["clause1_met"])
    arm_a = reproduction(med_a)
    arm_b = reproduction(med_b)
    both = None
    if arm_a["verdict"] and arm_b["verdict"]:
        both = bool(arm_a["passes"] and arm_b["passes"])
    clause1_once = True in clause1 if clause1 else None
    success = None
    if both is not None and clause1_once is not None and not discarded:
        success = bool(clause1_once and both)
    elif discarded:
        success = None
    return {
        "source": "sessions",
        "n_reported": len(sessions),
        "n_discarded": len(discarded),
        "discarded": [{"session": key, "reason": discarded[key]} for key in sorted(discarded)],
        "sessions": rows,
        "reproduction_p": {"A": arm_a, "B": arm_b, "both_arms_pass": both},
        "clause1_met_in_a_valid_session": clause1_once,
        "workload_success": success,
        "note": (
            "Exactly three sessions. A discarded session is logged here and is not replaced. "
            "Do not rerun a session to make the ±1% check pass. workload_success needs clause 1 in a "
            "valid session and the ±1% check on both arms of mode p. Supplementary statistics "
            "are not read."
        ),
    }


def _empty_sentinel_normalised() -> dict[str, Any]:
    return {
        "role": "supplementary",
        "verdict_input": False,
        "value": None,
        "note": (
            "Not computed. Neither PREREGISTRATION.md nor the plan defines a formula that "
            "normalises a workload by the kat sentinel. This is not a verdict input."
        ),
    }


def sentinel_summary(doc: dict[str, Any] | None, *, seed: int | None = None) -> dict[str, Any]:
    if doc is None:
        return {
            "present": False,
            "role": "supplementary",
            "verdict_input": False,
            "note": "No sentinel report was supplied. Not a verdict input.",
        }
    analysis = analyse_wbbench(doc, seed=seed)
    _attach_speedup_ci(doc, analysis, seed=analysis["seed"])
    mode_p = None
    for row in analysis["modes"]:
        if row.get("mode") == "p":
            mode_p = row
    return {
        "present": True,
        "role": "supplementary",
        "verdict_input": False,
        "mode_p": mode_p,
        "note": (
            "Kat compute on mode p, both arms the same command. Appendix only. "
            "Not used for success or kill, and not used to scale any workload."
        ),
    }


def combine(
    *,
    wbbench: dict[str, Any],
    hyperfine: dict[str, Any] | None = None,
    pyperf: dict[str, Any] | None = None,
    sentinel: dict[str, Any] | None = None,
    sessions: dict[str, Any] | None = None,
) -> dict[str, Any]:
    by = {row["mode"]: row for row in wbbench["modes"] if row.get("status") == "run"}
    comparators = {}
    if hyperfine is not None:
        comparators["hyperfine_vs_unpinned"] = _comparator("hyperfine", hyperfine, by.get("unpinned"))
        comparators["hyperfine_vs_p"] = _comparator("hyperfine", hyperfine, by.get("p"))
        comparators["hyperfine_vs_p"]["verdict_input"] = False
        comparators["hyperfine_vs_p"]["note"] = (
            "Reported beside the unpinned comparison. The plan's primary reading of "
            "'ours' for this unpinned comparator is wbbench unpinned. Mode p is not the primary."
        )
    if pyperf is not None:
        comparators["pyperf_vs_unpinned"] = _comparator("pyperf", pyperf, by.get("unpinned"))
        comparators["pyperf_vs_p"] = _comparator("pyperf", pyperf, by.get("p"))
        comparators["pyperf_vs_p"]["verdict_input"] = False
        comparators["pyperf_vs_p"]["note"] = "Reported. Not the primary 1.25× reading."
    disagree = None
    h = comparators.get("hyperfine_vs_unpinned")
    p = comparators.get("pyperf_vs_unpinned")
    if h and p and h["same_conclusion"] is not None and p["same_conclusion"] is not None:
        disagree = h["same_conclusion"] != p["same_conclusion"]

    def _both(row: dict[str, Any] | None) -> bool | None:
        if row is None:
            return None
        same = row.get("same_conclusion")
        narrow = row.get("width_le_1_25_times_ours")
        if same is None or narrow is None:
            return None
        return bool(same and narrow)

    points_ok = wbbench["clauses"].get("speedup_within_2_points")
    parts = [_both(h), _both(p), points_ok]
    if any(part is None for part in parts):
        kill_shape: bool | None = None
    else:
        kill_shape = all(bool(part) for part in parts)
    supplementary = dict(wbbench.get("supplementary") or {})
    supplementary["sentinel"] = sentinel_summary(sentinel, seed=None if sentinel is None else (sentinel.get("protocol") or {}).get("bootstrap_seed"))
    supplementary["sentinel_normalised"] = _empty_sentinel_normalised()
    # Verdict inputs are assembled without the supplementary object so a sentinel
    # cannot leak into them.
    verdict = {
        "clause1": wbbench["clauses"],
        "reproduction": None if sessions is None else sessions.get("reproduction_p"),
        "workload_success": None if sessions is None else sessions.get("workload_success"),
        "comparator_1_25_primary": "wbbench unpinned",
        "comparators": {
            key: value
            for key, value in comparators.items()
            if value.get("verdict_input")
        },
        "comparators_disagree": disagree,
        "peak_mem_medians_are_verdict_inputs": False,
        "kill_shape_for_this_workload": kill_shape,
        "kill_shape_note": (
            "True only when hyperfine and pyperf each reach the same conclusion as "
            "wbbench unpinned with a ratio CI no more than 1.25× as wide, and "
            "|speedup_p - speedup_e| is within 2 percentage points. "
            "A kill is declared only after the linker case study as well. "
            "This flag does not declare one. The supplementary speedup-difference CI is not read."
        ),
    }
    return {
        "measured_result": False,
        "note": NOT_A_MEASUREMENT,
        "verdict_inputs": verdict,
        "reported_not_verdict": {
            "peak_mem_medians": wbbench.get("peak_mem_medians"),
            "hyperfine_peak_mem_medians": None if hyperfine is None else hyperfine.get("peak_mem_medians"),
            "comparators_vs_mode_p": {
                key: value for key, value in comparators.items() if not value.get("verdict_input")
            },
        },
        "supplementary": supplementary,
        "wbbench": wbbench,
        "hyperfine": hyperfine,
        "pyperf": pyperf,
        "sessions": sessions,
    }


def _dump(doc: dict[str, Any]) -> None:
    json.dump(doc, sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")


def _wbbench_from_path(path: str, seed: int | None) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = _load(path)
    analysis = analyse_wbbench(raw, seed=seed)
    _attach_speedup_ci(raw, analysis, seed=analysis["seed"])
    return raw, analysis


def analyse_fixture_dir(root: Path) -> dict[str, Any]:
    """End-to-end read of the synthetic fixture directory. Not a measurement."""
    _raw1, s1 = _wbbench_from_path(root / "wbbench_session1.json", None)
    _raw2, s2 = _wbbench_from_path(root / "wbbench_session2.json", None)
    _raw3, s3 = _wbbench_from_path(root / "wbbench_session3.json", None)
    sessions = analyse_sessions([s1, s2, s3])
    hyper = analyse_hyperfine(_load(root / "hyperfine_primary.json"), seed=int(s1["seed"]))
    py = analyse_pyperf(_load(root / "pyperf_off.json"), _load(root / "pyperf_on.json"), seed=int(s1["seed"]))
    combined = combine(
        wbbench=s1,
        hyperfine=hyper,
        pyperf=py,
        sentinel=_load(root / "sentinel.json"),
        sessions=sessions,
    )
    combined["fixture_dir"] = str(root)
    combined["sessions_all"] = {"1": s1["clauses"], "2": s2["clauses"], "3": s3["clauses"]}
    return combined


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m case_studies.py315_jit.analyse",
        description="Compute preregistered ratio CIs. Does not claim a measured result.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    wb = sub.add_parser("wbbench", help="one wbbench report.json")
    wb.add_argument("--report", required=True)
    wb.add_argument("--seed", type=int, default=None)

    hy = sub.add_parser("hyperfine", help="one hyperfine --export-json with two arms")
    hy.add_argument("--json", required=True, dest="json_path")
    hy.add_argument("--seed", type=int, required=True)
    hy.add_argument("--first-arm", default="A", choices=("A", "B"))

    py = sub.add_parser("pyperf", help="pyperf JSON for JIT off and JIT on")
    py.add_argument("--off", required=True)
    py.add_argument("--on", required=True)
    py.add_argument("--seed", type=int, required=True)

    ses = sub.add_parser("sessions", help="exactly three wbbench reports, mode p reproduction")
    ses.add_argument("--session", action="append", required=True, dest="sessions")
    ses.add_argument("--seed", type=int, default=None)
    ses.add_argument(
        "--discarded",
        action="append",
        default=[],
        help="SESSION=reason, 1-based. Logged and not replaced. Example: 2=preflight failed",
    )

    both = sub.add_parser("workload", help="wbbench plus optional hyperfine, pyperf, and sentinel")
    both.add_argument("--wbbench", required=True)
    both.add_argument("--hyperfine")
    both.add_argument("--pyperf-off")
    both.add_argument("--pyperf-on")
    both.add_argument("--sentinel")
    both.add_argument("--seed", type=int, default=None)
    both.add_argument("--first-arm", default="A", choices=("A", "B"))

    fx = sub.add_parser("fixtures", help="run end to end on the synthetic fixtures")
    fx.add_argument("--dir", default=None)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "wbbench":
            _raw, analysis = _wbbench_from_path(args.report, args.seed)
            _dump({"measured_result": False, "note": NOT_A_MEASUREMENT, **analysis})
        elif args.cmd == "hyperfine":
            _dump({"measured_result": False, "note": NOT_A_MEASUREMENT, **analyse_hyperfine(_load(args.json_path), seed=args.seed, first_arm=args.first_arm)})
        elif args.cmd == "pyperf":
            _dump({"measured_result": False, "note": NOT_A_MEASUREMENT, **analyse_pyperf(_load(args.off), _load(args.on), seed=args.seed)})
        elif args.cmd == "sessions":
            if len(args.sessions) != 3:
                raise ValueError(f"exactly 3 sessions are required, got {len(args.sessions)}")
            analyses = []
            for path in args.sessions:
                _raw, analysis = _wbbench_from_path(path, args.seed)
                analyses.append(analysis)
            discarded: dict[int, str] = {}
            for item in args.discarded:
                if "=" not in item:
                    raise ValueError(f"--discarded must be SESSION=reason, got {item!r}")
                number, reason = item.split("=", 1)
                discarded[int(number)] = reason
            _dump({"measured_result": False, "note": NOT_A_MEASUREMENT, **analyse_sessions(analyses, discarded=discarded)})
        elif args.cmd == "workload":
            raw, analysis = _wbbench_from_path(args.wbbench, args.seed)
            hyper = None
            if args.hyperfine:
                hyper = analyse_hyperfine(_load(args.hyperfine), seed=analysis["seed"], first_arm=args.first_arm)
            perf = None
            if args.pyperf_off or args.pyperf_on:
                if not (args.pyperf_off and args.pyperf_on):
                    raise ValueError("pass both --pyperf-off and --pyperf-on")
                perf = analyse_pyperf(_load(args.pyperf_off), _load(args.pyperf_on), seed=analysis["seed"])
            sentinel = _load(args.sentinel) if args.sentinel else None
            _dump(combine(wbbench=analysis, hyperfine=hyper, pyperf=perf, sentinel=sentinel))
        elif args.cmd == "fixtures":
            root = Path(args.dir) if args.dir else Path(__file__).resolve().parent / "fixtures"
            _dump(analyse_fixture_dir(root))
    except (ValueError, OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"analyse failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
