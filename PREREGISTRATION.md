# Preregistration

Recorded on 20 Nov 2026, before any wbbench case-study result.

## Criteria (verbatim)

Success: in at least one case study (linker shoot-out mold/wild/lld; Python 3.15 JIT on/off), the unpinned ratio CI is at least 2× wider than the P-pinned one, or the speedup's sign or significance differs between P-only and E-only; and P-pinned medians reproduce within ±1% across 3 sessions with reboots between.

Kill: in both case studies, unpinned hyperfine/pyperf at ≥30 runs reaches the same conclusion with a CI no more than 1.25× ours, and P-only and E-only speedups agree within 2 percentage points; then publish the null result and stop.

Day-1 gate result: WSL2 fail, Windows-native pass (see results/).

## Day-1 gate, already recorded

The day-1 gate is the wbtopo probe output committed on 21 Nov 2026, not a wbbench case study:

- `results/2026-11-21_i9-12900K_wsl2.json` is `hybrid_hidden` (WSL2 fail: core type is not visible, so P/E pinning is not trustworthy).
- `results/2026-11-21_i9-12900K_windows.json` is `hybrid_visible`, 16 P-threads and 8 E-threads, CPUID and EfficiencyClass agreeing (Windows-native pass).

No mold/wild/lld or Python 3.15 JIT case study is in this repository from the harness change that added wbbench. Those runs happen on the hardware.

## How wbbench computes the quantities named above

These definitions are the harness's reading of the criteria. They do not replace the wording in the verbatim section.

- Wall-time ratio: median(B) / median(A), measured runs only. Above 1 means B is slower.
- Speedup of B: (median(A) − median(B)) / median(A). "2 percentage points" means the absolute difference of two such speedups, multiplied by 100, is at most 2.
- Ratio CI: percentile bootstrap, 10,000 resamples, 2.5 and 97.5 percentiles (numpy linear), seeded. See the report's limitations for what this interval does not cover.
- CI width, for the "2× wider" and "1.25×" comparisons: hi − lo of that ratio CI (absolute, in ratio units). The report also prints (hi − lo) / point estimate and labels it as relative width.
- P-pinned, for the unpinned:P-pinned width ratio: mode `p` (every P thread). Mode `p1` is reported on its own and is not substituted for `p`.
- Sign: the sign of (ratio − 1) on the point estimate. Significance: the ratio CI excludes 1. A comparison of significance is a verdict only when each arm has at least 30 measured runs. With fewer runs the report still shows the interval and says it is not a verdict.
- "P-pinned medians reproduce within ±1% across 3 sessions" is not computable from a single report. The report does not claim it. The operational reading, when three session medians exist, is: for each arm, max(session medians) / min(session medians) ≤ 1.01.
