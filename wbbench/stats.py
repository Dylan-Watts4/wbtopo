"""Medians, outlier flags, and percentile bootstrap intervals.

Outlier flags are informational. Nothing in this module removes a sample
from a median or a bootstrap.
"""

from __future__ import annotations

from typing import Any

import numpy as np

N_RESAMPLES = 10_000
MIN_VERDICT_RUNS = 30
CI_PERCENTILES = (2.5, 97.5)


def _as_1d(values: list[float] | np.ndarray, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError(f"{name} must be a non-empty 1-d sample")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains a non-finite value; it was not dropped")
    return arr


def _rng(seed: int) -> np.random.Generator:
    if type(seed) is not int or seed < 0:
        raise ValueError(f"seed must be a non-negative int, got {seed!r}")
    return np.random.Generator(np.random.PCG64(seed))


def sample_median(values: list[float] | np.ndarray) -> float:
    return float(np.median(_as_1d(values, "sample")))


def iqr_fences(values: list[float] | np.ndarray) -> tuple[float, float]:
    """Tukey fences from numpy's linear percentile (Q1, Q3)."""
    arr = _as_1d(values, "sample")
    q1, q3 = np.percentile(arr, [25, 75], method="linear")
    iqr = float(q3 - q1)
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def outlier_flags(values: list[float] | np.ndarray) -> list[bool]:
    lo, hi = iqr_fences(values)
    arr = _as_1d(values, "sample")
    return [bool(v < lo or v > hi) for v in arr]


def _ci_from_replicates(replicates: np.ndarray) -> tuple[float, float, float]:
    lo, hi = np.percentile(replicates, list(CI_PERCENTILES), method="linear")
    lo_f, hi_f = float(lo), float(hi)
    return lo_f, hi_f, hi_f - lo_f


def _relative(width: float, point: float) -> tuple[float | None, str | None]:
    if point == 0:
        return None, "width/estimate is undefined because the estimate is 0"
    return width / point, None


def bootstrap_median_ci(
    values: list[float] | np.ndarray,
    *,
    seed: int,
    n_resamples: int = N_RESAMPLES,
) -> dict[str, Any]:
    """Percentile bootstrap CI of the sample median.

    The point estimate is the median of the original sample, not the median
    of the bootstrap replicates. Replicates are drawn with replacement.
    """
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")
    arr = _as_1d(values, "sample")
    point = float(np.median(arr))
    rng = _rng(seed)
    idx = rng.integers(0, arr.shape[0], size=(n_resamples, arr.shape[0]))
    replicates = np.median(arr[idx], axis=1)
    lo, hi, width = _ci_from_replicates(replicates)
    rel, rel_note = _relative(width, point)
    return {
        "n": int(arr.shape[0]),
        "median": point,
        "lo": lo,
        "hi": hi,
        "width": width,
        "width_relative": rel,
        "width_relative_note": rel_note,
        "n_resamples": n_resamples,
        "seed": seed,
        "method": "percentile",
        "percentile_method": "linear",
        "percentiles": list(CI_PERCENTILES),
        "generator": "numpy.random.PCG64",
        "outliers_removed": False,
    }


def bootstrap_ratio_ci(
    a_values: list[float] | np.ndarray,
    b_values: list[float] | np.ndarray,
    *,
    seed: int,
    n_resamples: int = N_RESAMPLES,
) -> dict[str, Any]:
    """Percentile bootstrap CI of median(B) / median(A).

    A and B are resampled independently. Each call builds its own generator
    from ``seed`` (A's indices are drawn before B's). Draws with median(A)
    equal to 0 are not dropped: if any occur, no interval is published.
    """
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")
    a = _as_1d(a_values, "A")
    b = _as_1d(b_values, "B")
    med_a = float(np.median(a))
    med_b = float(np.median(b))
    base = {
        "n_a": int(a.shape[0]),
        "n_b": int(b.shape[0]),
        "median_a": med_a,
        "median_b": med_b,
        "n_resamples": n_resamples,
        "seed": seed,
        "method": "percentile",
        "percentile_method": "linear",
        "percentiles": list(CI_PERCENTILES),
        "generator": "numpy.random.PCG64",
        "resample": "A and B independently; A indices drawn before B indices",
        "outliers_removed": False,
    }
    if med_a == 0:
        return {
            **base,
            "estimate": None,
            "lo": None,
            "hi": None,
            "width": None,
            "width_relative": None,
            "width_relative_note": None,
            "excludes_one": None,
            "note": "median(A) is 0; median(B)/median(A) is undefined and was not replaced with a number",
        }
    estimate = med_b / med_a
    rng = _rng(seed)
    ia = rng.integers(0, a.shape[0], size=(n_resamples, a.shape[0]))
    ib = rng.integers(0, b.shape[0], size=(n_resamples, b.shape[0]))
    boot_a = np.median(a[ia], axis=1)
    boot_b = np.median(b[ib], axis=1)
    n_zero = int(np.sum(boot_a == 0))
    if n_zero:
        return {
            **base,
            "estimate": estimate,
            "lo": None,
            "hi": None,
            "width": None,
            "width_relative": None,
            "width_relative_note": None,
            "excludes_one": None,
            "undefined_denominator_draws": n_zero,
            "note": (
                f"{n_zero} of {n_resamples} bootstrap draws had median(A)=0. "
                "No CI is reported; skipping those draws would hide them."
            ),
        }
    lo, hi, width = _ci_from_replicates(boot_b / boot_a)
    rel, rel_note = _relative(width, estimate)
    return {
        **base,
        "estimate": estimate,
        "lo": lo,
        "hi": hi,
        "width": width,
        "width_relative": rel,
        "width_relative_note": rel_note,
        "excludes_one": bool(hi < 1.0 or lo > 1.0),
        "undefined_denominator_draws": 0,
        "note": None,
    }


def arm_summary(values: list[float], *, seed: int) -> tuple[dict[str, Any], list[bool]]:
    """Median CI plus 1.5×IQR flags. Flags do not change the median or the CI."""
    flags = outlier_flags(values)
    fences = iqr_fences(values)
    summary = bootstrap_median_ci(values, seed=seed)
    summary["fence_lo"] = fences[0]
    summary["fence_hi"] = fences[1]
    summary["outlier_rule"] = "Tukey 1.5*IQR; flagged runs stay in the median and the bootstrap"
    summary["outlier_count"] = int(sum(flags))
    return summary, flags


def verdict_eligible(n_a: int, n_b: int) -> bool:
    return n_a >= MIN_VERDICT_RUNS and n_b >= MIN_VERDICT_RUNS


def summarize_pair(a_values: list[float], b_values: list[float], *, seed: int) -> dict[str, Any]:
    a_summary, a_flags = arm_summary(a_values, seed=seed)
    b_summary, b_flags = arm_summary(b_values, seed=seed)
    ratio = bootstrap_ratio_ci(a_values, b_values, seed=seed)
    eligible = verdict_eligible(len(a_values), len(b_values))
    excludes = ratio["excludes_one"]
    if not eligible or excludes is None:
        significant = None
    else:
        significant = bool(excludes)
    med_a = a_summary["median"]
    med_b = b_summary["median"]
    if med_a == 0:
        speedup = None
        speedup_note = "speedup of B is undefined because median(A) is 0"
    else:
        speedup = (med_a - med_b) / med_a
        speedup_note = "(median A - median B) / median A; positive means B is faster"
    if not eligible:
        significance_note = (
            f"not a verdict: each arm needs at least {MIN_VERDICT_RUNS} measured runs "
            f"(A has {len(a_values)}, B has {len(b_values)}). "
            "Whether the interval excludes 1 is still reported."
        )
    elif excludes is None:
        significance_note = ratio["note"]
    elif excludes:
        significance_note = "verdict: the 95% percentile bootstrap CI for median(B)/median(A) excludes 1"
    else:
        significance_note = "verdict: the 95% percentile bootstrap CI for median(B)/median(A) includes 1"
    return {
        "A": a_summary,
        "B": b_summary,
        "ratio": ratio,
        "speedup_B": speedup,
        "speedup_B_note": speedup_note,
        "verdict_eligible": eligible,
        "significant": significant,
        "significance_note": significance_note,
        "minimum_runs_for_verdict": MIN_VERDICT_RUNS,
        "_outlier_flags": {"A": a_flags, "B": b_flags},
    }


def peak_mem_median(values: list[int | None]) -> dict[str, Any]:
    """Median of peak-memory readings, in bytes.

    Null entries are counted and left out. They are not filled in with a
    guessed value. This function does not touch the wall-time bootstrap,
    the ratio interval, or the verdict.
    """
    present: list[int] = []
    null_runs = 0
    for value in values:
        if value is None:
            null_runs += 1
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"peak_mem_bytes must be an int or null, got {value!r}")
        present.append(value)
    if not present:
        median: int | float | None = None
    else:
        med = float(np.median(np.asarray(present, dtype=np.float64)))
        median = int(med) if med.is_integer() else med
    return {"median_bytes": median, "n": len(present), "null_runs": null_runs}
