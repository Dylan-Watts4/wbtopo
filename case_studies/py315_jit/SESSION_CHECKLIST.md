# Session checklist

Written before any timed run. This is the whole session list: three sessions, then stop. A discarded session is logged and reported. It is not replaced. Do not run a fourth session. Do not rerun a session to make the ±1% check pass.

Nothing on this page is a measured result.

Machine: Intel Core i9-12900K, native Windows 11, PowerShell, mains power. Repository root, frozen commit. Interpreter, every time: the absolute path in `PY315_PYTHON` (the same path written to `pinned_python` in `workloads.toml` before session 1). Never the `py` launcher. Do not commit that path.

Logical CPUs 0–15 are P threads. Logical CPUs 16–23 are E threads. CPUs 8 and 10 are P-core threads and have shown unexplained background load. That load is still unidentified.

## Before session 1 only

- [ ] Scout pass from `RUNBOOK.md` has set every `iteration_count` and replaced every `scout_median_seconds = "UNMEASURED"` with the scout median. `iteration_count_status` is no longer `PROVISIONAL` except `startup`, which stays `not_applicable`.
- [ ] That `workloads.toml` is committed. The git SHA below is that commit.
- [ ] Frozen SHA: ____________________
- [ ] `python.exe` SHA-256 from preflight: ____________________

## Every session

Session number (1, 2, or 3 only): ____

Date (Europe/London): ____________________

- [ ] Reboot, then one PowerShell in the repository root.
- [ ] `git rev-parse HEAD` matches the frozen SHA. `git status --porcelain` is empty. If not, discard.
- [ ] Wait 10 minutes idle. Do not use the machine.
  - Wait start (Europe/London): ____________________
  - Wait end (Europe/London): ____________________
- [ ] Close Steam, browsers, Discord, RGB/OSD utilities, and other heavy apps.
- [ ] Mains power. Run the battery query in the runbook. No battery is fine; record that. On battery: discard.
- [ ] High performance power plan. Log `powercfg /GetActiveScheme` and `powercfg /query SCHEME_CURRENT SUB_PROCESSOR`.
  - AC `PROCTHROTTLEMAX` is 100. AC `PROCTHROTTLEMIN` logged: ____________________
  - DC values logged. If the active scheme is not High performance, or AC `PROCTHROTTLEMAX` is not 100: discard.
- [ ] Windows Update paused. Pause end date: ____________________
- [ ] Search Indexer paused (`WSearch` stopped). If either pause failed: discard, and write the error. Do not continue as if they were paused.
- [ ] Defender state recorded (`Get-MpComputerStatus` and `Get-MpPreference`). Do not add exclusions and do not turn real-time protection off.
- [ ] Optional temperature or frequency: try the WMI query in the runbook. Record success or failure. Do not install a monitor.
- [ ] Preflight for `PYTHON_JIT=0` and `PYTHON_JIT=1`. Both exit 0. Then remove `PYTHON_JIT` from the parent.
  - `sys.version`: ____________________
  - executable path matches the pinned path.
  - SHA-256 matches the session 1 hash (session 1: record it above).
- [ ] Kat drift sentinel, mode `p` only, seed = session number. Appendix only. Not a JIT comparison.

### ABBA

wbbench interleaves inside one process. Its `--seed` is the session number. Its mode order is always `p,e,p1,unpinned`.

Hyperfine and pyperf do not interleave. Which arm is launched first:

| Session | First arm | Second arm | wbbench `--seed` |
| --- | --- | --- | --- |
| 1 | A (`PYTHON_JIT=0`) | B (`PYTHON_JIT=1`) | 1 |
| 2 | B (`PYTHON_JIT=1`) | A (`PYTHON_JIT=0`) | 2 |
| 3 | A (`PYTHON_JIT=0`) | B (`PYTHON_JIT=1`) | 3 |

- [ ] This session's row is the one that will be used. Session number: ____

### Per-core load

Log a snapshot before and after each arm that is its own process. pyperf is one process per arm, so it gets a pair each. One hyperfine invocation contains both arms, in this session's ABBA order; log immediately before that invocation and immediately after it, and label the pair as covering both arms. Do not split the invocation to insert a snapshot. wbbench interleaves A and B, so log immediately before the wbbench command and immediately after it, and label that pair as covering both arms.

- [ ] If CPU 8 or CPU 10, or any other core, is still busy after the idle wait:

  1. Keep the snapshot. Do not delete it.
  2. Record the top processes (`Get-Process` in the runbook).
  3. If the process is a user app that can be closed without changing this protocol, close it, take another snapshot, and write what was closed.
  4. If it cannot be stopped, name it in the log, keep the per-core numbers, and continue. Do not describe the machine as quiet. This load is not, by itself, a discard: a quiet machine was not made a condition of these three sessions. Do not start a fourth session because of it.
  5. Do not ignore a busy core that is not 8 or 10. Use the same four steps.

- [ ] After the last campaign: a final per-core snapshot, the optional temperature or frequency note, and a line on anything unusual.

## Discard rules

Discard only for a reason on this list. Log the session number, the rule, and the time in the session log and in the result directory. Report it. Do not replace it. Do not rerun the session to obtain a pass. A result that looks unwelcome is not a discard. A Tukey outlier is not a discard.

- [ ] Preflight failed (`is_available()` false, `is_enabled()` does not match the arm, executable hash changed, free-threaded binary, or `PYTHON_JIT` was not 0 or 1).
- [ ] On battery, or the power plan / AC `PROCTHROTTLEMAX` is not the value above.
- [ ] Windows Update or the Search Indexer is not paused.
- [ ] A measured wbbench, hyperfine, or pyperf child exits non-zero, or the harness marks the campaign failed, and the failure is not a workload bug fixed without a protocol change.
- [ ] The user interrupts a campaign, or a reboot, Windows Update, sleep, or thermal shutdown happens mid-session.
- [ ] Wrong Python, a dirty `PYTHON_JIT` left in the parent and used by a command that does not override it, a dirty worktree, or a commit that is not the frozen SHA.

## Workload order

`nbody`, `richards`, `spectral_norm`, `raytrace`, `deltablue`, `float`, `crypto_pyaes`, `fannkuch`, `json_loads`, `regex_v8`, `startup`.

For each one: load snapshot, wbbench (all four modes), load snapshot, then the unpinned hyperfine primary, the hyperfine ablation, and pyperf, with a load snapshot before and after each of those arms, in this session's ABBA order.
