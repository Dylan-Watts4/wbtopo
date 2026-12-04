# Protocol: Python 3.15 JIT on vs off

Status: protocol only. No three-session campaign has been run for this case study. Non-startup iteration counts in `workloads.toml` are frozen from the scout, and those scout medians are sizing notes, not a verdict. Nothing in this directory is a three-session result.

Machine: Intel Core i9-12900K, native Windows 11, PowerShell. No Linux and no WSL2 for this study.

Interpreter, pinned for every arm and for the harness: the absolute path in `PY315_PYTHON`. Copy that same path into `pinned_python` in `workloads.toml` before session 1. The repository leaves `pinned_python` empty. Do not use the `py` launcher and do not commit a home-directory path.

The target build is the python.org Windows 64-bit CPython 3.15 installer. On that build, with `PYTHON_JIT=1`, `sys._jit.is_available()` and `sys._jit.is_enabled()` were both true before this protocol was written. JIT-off on that official Windows 64-bit build is the tail-calling interpreter. Record that in every session log. Do not compare published Linux JIT percentages to this CPU as a target.

Harness: `wbbench` on the frozen commit. Per-arm environment is the repeatable `--env-a KEY=VALUE` and `--env-b KEY=VALUE` flags. Peak memory is `peak_mem_bytes` on each run. On Windows the source is `windows_peak_working_set`. Do not wrap arms in `cmd.exe`.

`PREREGISTRATION.md` is not edited by this protocol. The criteria below are quoted from it.

## Criteria

> Success: in at least one case study (linker shoot-out mold/wild/lld; Python 3.15 JIT on/off), the unpinned ratio CI is at least 2× wider than the P-pinned one, or the speedup's sign or significance differs between P-only and E-only; and P-pinned medians reproduce within ±1% across 3 sessions with reboots between.
>
> Kill: in both case studies, unpinned hyperfine/pyperf at ≥30 runs reaches the same conclusion with a CI no more than 1.25× ours, and P-only and E-only speedups agree within 2 percentage points; then publish the null result and stop.

Harness reading, also quoted from `PREREGISTRATION.md`:

> Wall-time ratio: median(B) / median(A), measured runs only. Above 1 means B is slower.
>
> Speedup of B: (median(A) − median(B)) / median(A). "2 percentage points" means the absolute difference of two such speedups, multiplied by 100, is at most 2.
>
> Ratio CI: percentile bootstrap, 10,000 resamples, 2.5 and 97.5 percentiles (numpy linear), seeded.
>
> CI width, for the "2× wider" and "1.25×" comparisons: hi − lo of that ratio CI (absolute, in ratio units).
>
> P-pinned, for the unpinned:P-pinned width ratio: mode `p` (every P thread). Mode `p1` is reported on its own and is not substituted for `p`.
>
> Sign: the sign of (ratio − 1) on the point estimate. Significance: the ratio CI excludes 1. A comparison of significance is a verdict only when each arm has at least 30 measured runs.
>
> The operational reading, when three session medians exist, is: for each arm, max(session medians) / min(session medians) ≤ 1.01.

`analyse.py` calls `wbbench.stats.bootstrap_ratio_ci` for every ratio interval. It does not reimplement that function.

## Arms

Arm A is JIT off: `PYTHON_JIT=0`. Arm B is JIT on: `PYTHON_JIT=1`. Same `python.exe`. The variable is always set explicitly. Unset is not an arm.

`preflight.py` runs as the child, once per arm, before every campaign. It asserts `sys._jit.is_available()`, asserts `sys._jit.is_enabled()` matches `PYTHON_JIT`, records `sys.version`, the executable path, and the SHA-256 of that file, and refuses a free-threaded build. Clear `PYTHON_JIT` in the parent afterwards. wbbench children with no `--env-*` inherit the parent.

## Workloads

Frozen order:

`nbody`, `richards`, `spectral_norm`, `raytrace`, `deltablue`, `float`, `crypto_pyaes`, `fannkuch`, `json_loads`, `regex_v8`, `startup`.

The first eight are pure-Python kernels from pyperformance tag `1.14.0` (commit `2ab96f98f98274d07ebfdfd66e4f021723179706`). `json_loads` and `regex_v8` are the C-heavy controls. `startup` is `python -c pass`, exempt from the 1–3 s window. Do not pad it.

Kernels are the unmodified `run_benchmark.py` files under `third_party/pyperformance/`, with that repository's `COPYING`. Drivers live in `workloads/` and run a fixed iteration count. They do not construct `pyperf.Runner`. `crypto_pyaes` imports `pyaes==1.6.1`, which is the requirement named by that kernel and is vendored at `third_party/pyaes-1.6.1` with its licence. That is not a substitute workload.

Raytrace is called with no PPM filename, so the timed path does not write a file.

In this tree, every non-startup `iteration_count` is `frozen` and `scout_median_seconds` is the scout median from `RUNBOOK.md`. `startup` stays `UNMEASURED` and `not_applicable`. Changing `workloads.toml` after session 1 is a protocol break. If JIT-on later drops a workload below 1 s, keep the locked count. The scout medians are not a three-session result, and no such session is stored here.

Allowed substitutes, only if a primary cannot be sized to about 1–3 s (JIT off, unpinned, quiet machine) or fails to import, and only if the swap is committed before session 1: `chaos`, `go`, `hexiom`, `nqueens`, `pyflate`, `scimark` (one scimark kernel). No network, template-server, or docs workloads.

The C-heavy controls and the startup case are first-class. They can satisfy or block a clause. A small JIT regression there is a result, not a reason to drop them.

## Sessions

Exactly three sessions. Reboot between them. A discarded session is logged and reported. It is not replaced. Do not run a fourth session. Do not rerun a completed session to make the ±1% check pass. A session that finishes and then misses ±1% is a failed success criterion.

The checklist and the discard rules are in `SESSION_CHECKLIST.md`, written before any run.

wbbench `--seed` is the session number (1, 2, 3). Mode order inside each wbbench run is `p,e,p1,unpinned`. `p1` is reported and is not used for the 2× width, the ±1%, or the 2-point clause.

Hyperfine and pyperf are unpinned only. Arm order rotates ABBA: session 1 A then B, session 2 B then A, session 3 A then B. Hyperfine does not interleave. Hyperfine 2.x provides `--env`. Hyperfine 1.x does not; stop if that is the installed version. `-N` needs forward slashes in paths. pyperf does not keep `PYTHON_JIT` unless `--inherit-environ=PYTHON_JIT` is passed. Do not pass `--affinity`. Do not run `pyperf system tune`.

Logical CPUs 0–15 are P threads and 16–23 are E threads. CPUs 8 and 10 are P-core threads with unexplained background load. Log per-core load before and after each arm, as the checklist says.

The kat compute sentinel (both arms the same command, mode `p` only) is appendix-only. It is not a success input and not a kill input.

## How clauses are scored

A clause is a verdict only when the relevant arms have at least 30 measured runs and the campaign is clean (no non-zero child exit).

Success, per workload, needs both of these:

1. In at least one valid session, `(unpinned ratio CI hi − lo) / (mode p ratio CI hi − lo) ≥ 2`, or the sign of `(ratio − 1)` differs between mode `p` and mode `e`, or one of those CIs excludes 1 and the other does not. Mode `p1` is not used. A mode `p` width of 0 is not divided.
2. After three valid sessions, for mode `p` only, for arm A and arm B separately: `max / min ≤ 1.01`. The workload that supplies clause 1 must itself pass clause 2 on both arms.

Kill, for this study, is not declared here. It can be declared only after the linker study as well. For each workload the analyser reports:

- Hyperfine primary, 30 runs, unpinned: same sign of `(ratio − 1)` and the same significance as wbbench unpinned, and hyperfine ratio-CI width `≤ 1.25 ×` the wbbench unpinned width.
- The same comparison against mode `p`, reported and not used as the primary reading. `PREREGISTRATION.md` says "ours" without naming the mode. This protocol follows the plan's primary reading (wbbench unpinned) and keeps the mode `p` figure beside it.
- pyperf, same two comparisons. If hyperfine and pyperf disagree, say so. Do not pick the friendlier one.
- `|speedup_p − speedup_e| × 100 ≤ 2` on the point estimates.

Supplementary, never verdict inputs:

- A bootstrap CI of `speedup_p − speedup_e`, 10,000 resamples, the same percentile rule, the four measured samples (A and B on `p`, A and B on `e`) resampled independently with a PCG64 generator seeded like the ratio intervals. Report whether it contains 0 and whether it lies entirely inside [−0.02, 0.02].
- The kat sentinel's own mode `p` ratio, if a report is supplied.
- Sentinel-normalised workload figures are not computed. No formula for them is defined.

Peak-memory medians use `wbbench.stats.peak_mem_median` on non-null measured runs. They are reported per arm and per mode. They are not verdict inputs. Hyperfine `memory_peak_resident`, when the JSON has it, is reported separately and is not `windows_peak_working_set`.

Tukey 1.5·IQR outliers are flagged by the harness and kept. An outlier is not a discard.

## Confounders to log, not to tune away

- Background load on CPUs 8 and 10. Stopping it is the first investigation. If it cannot be stopped, log it and continue. Do not pretend the machine was quiet.
- Interleaving and the 1 s cooldown. The hyperfine ablation drops `--prepare` so a leftover gap can be attributed. The success rule is unpinned versus P-pinned width, or a P versus E disagreement. It is not "we beat hyperfine."
- Between-session drift. The response is the reboot, the 10-minute idle, the power log, the sentinel, and the ±1% rule. Do not collect another session in the hope of a stabler number.
- JIT compile time sits inside wall time. It is not subtracted.
- wbbench busy-CPU accounting is system-wide.
- Defender, Update, and the Indexer can stall the machine. Their state is recorded. This protocol pauses Update and the Indexer for the three sessions and does not change Defender.
