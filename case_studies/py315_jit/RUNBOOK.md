# Runbook: Python 3.15 JIT on vs off

PowerShell, native Windows 11, repository root. No WSL2 and no Linux path. This runbook does not download anything. If a check below fails, stop. Do not start a timed session to find out.

Nothing in these commands has been timed for the case study. The scout numbers are not results. Do not paste a number from a scout into a conclusion.

Pinned interpreter, every process. `PY315_PYTHON` is the absolute path of the python.org Windows 64-bit CPython 3.15 `python.exe`. Do not call `py`, and do not commit that path.

```powershell
if (-not $env:PY315_PYTHON) { throw "Set PY315_PYTHON to the pinned python.exe" }
$py = $env:PY315_PYTHON
```

Hyperfine and pyperf command strings use that path with forward slashes. `-N` does not find a backslash path.

```powershell
$pyf = $py -replace '\\','/'
```

## 1. Install check

```powershell
& $py -c "import sys, numpy, psutil, pyperf; print(sys.version); print(sys.executable); print('numpy', numpy.__version__); print('psutil', psutil.__version__); print('pyperf', pyperf.__version__)"
hyperfine --version
```

`hyperfine --version` must be 2.0.0 or later. On 2.x, `--env` is the arm switch. If the version is 1.x, stop. Do not fall back to setting `PYTHON_JIT` in the parent for hyperfine.

```powershell
& $py -c "import sys; print('free_threaded', sys.abi_info.free_threaded)"
```

The free-threaded line must be false.

```powershell
git rev-parse HEAD
git status --porcelain
```

## 2. Preflight

Run each arm as its own child. Then clear the variable.

```powershell
function Assert-Jit($want) {
  $env:PYTHON_JIT = "$want"
  $flag = $(if ($want -eq "1") { "true" } else { "false" })
  & $py case_studies/py315_jit/preflight.py --expect-enabled $flag --expect-executable $py --out "results/preflight_jit$want.json"
  if ($LASTEXITCODE -ne 0) { throw "preflight failed for PYTHON_JIT=$want" }
}
Assert-Jit 0
Assert-Jit 1
Remove-Item Env:PYTHON_JIT
```

Sessions 2 and 3 add `--expect-sha256` with the SHA-256 printed in session 1. A mismatch is a failed preflight. During a session, `--out` is `$dir/preflight/jit0.json` and `$dir/preflight/jit1.json`.

## 3. Scout, before any session

Not a verdict and not one of the three sessions. JIT off, unpinned, one process. Change `N` until the wall time is about 1–3 s. `startup` has no `N`.

```powershell
$env:PYTHON_JIT = "0"
Measure-Command { & $py case_studies/py315_jit/workloads/nbody.py 20000 }
Remove-Item Env:PYTHON_JIT
```

Repeat for each driver in `workloads.toml`. Write the chosen integer into `iteration_count`, set `iteration_count_status` to `frozen`, and set `scout_median_seconds` to the median of those few runs (a number, not `UNMEASURED`). Commit that file before session 1. If one repeat is already far outside 1–3 s, or the process uses an unreasonable amount of memory, stop. The only substitutes are `chaos`, `go`, `hexiom`, `nqueens`, `pyflate`, and one `scimark` kernel, and the swap has to be committed before session 1.

Startup, exempt from the window, no padding:

```powershell
$env:PYTHON_JIT = "0"
Measure-Command { & $py -c pass }
Remove-Item Env:PYTHON_JIT
```

## 4. Session directory

`YYYY-MM-DD` is the session's Europe/London date. `sessionN` is `session1`, `session2`, or `session3`.

```powershell
$dir = "results/YYYY-MM-DD_i9-12900K_windows_py315_jit/session1"
New-Item -ItemType Directory -Force -Path $dir, "$dir/wbbench", "$dir/hyperfine_primary", "$dir/hyperfine_ablation_nocooldown", "$dir/pyperf", "$dir/load", "$dir/preflight" | Out-Null
```

## 5. Power, Update, Indexer, Defender

```powershell
powercfg /GetActiveScheme
powercfg /query SCHEME_CURRENT SUB_PROCESSOR
Get-CimInstance -ClassName Win32_Battery | Select-Object BatteryStatus, EstimatedChargeRemaining
Get-CimInstance -Namespace root\wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue
Stop-Service WSearch -ErrorAction SilentlyContinue
Get-Service WSearch | Select-Object Status, StartType
Get-MpComputerStatus | Select-Object AMServiceEnabled, AntivirusEnabled, RealTimeProtectionEnabled, IoavProtectionEnabled, NISEnabled, FullScanStartTime, FullScanEndTime, QuickScanStartTime, QuickScanEndTime
Get-MpPreference | Select-Object DisableRealtimeMonitoring, ExclusionPath, ExclusionProcess
```

Pause Windows Update in Settings and write the pause end date in the session log. The Indexer command needs elevation. Record both states. Do not change Defender.

Top processes, for the CPU 8 / 10 note:

```powershell
Get-Process | Sort-Object CPU -Descending | Select-Object -First 15 Id, ProcessName, CPU
```

## 6. Per-core load

Interval is 2 seconds. Call this before and after each arm. For wbbench, once before the command and once after, labelled as both arms.

```powershell
& $py case_studies/py315_jit/log_load.py --label "nbody-wbbench-before" --out "$dir/load/nbody-wbbench-before.json" --interval 2
```

Read `cpu8_percent` and `cpu10_percent` in that file and follow `SESSION_CHECKLIST.md` if either is busy.

## 7. Kat sentinel

Appendix only. Same command on both arms. Seed is the session number. No `--env-a` or `--env-b`.

```powershell
& $py -m wbbench run `
  --a "kat/kat_compute.exe 80000000" `
  --b "kat/kat_compute.exe 80000000" `
  --modes p `
  --runs 30 --warmup 3 --cooldown 1 --seed 1 `
  --out "$dir/sentinel_kat_compute"
```

## 8. wbbench

`$N` is the frozen integer from `workloads.toml`. Repeat for every workload. `startup` has no integer: the command is `& $pyf -c pass` on both arms (pass `$pyf` through to the child string).

```powershell
& $py case_studies/py315_jit/log_load.py --label "nbody-wbbench-before" --out "$dir/load/nbody-wbbench-before.json" --interval 2
& $py -m wbbench run `
  --a "$pyf case_studies/py315_jit/workloads/nbody.py $N" `
  --b "$pyf case_studies/py315_jit/workloads/nbody.py $N" `
  --env-a PYTHON_JIT=0 `
  --env-b PYTHON_JIT=1 `
  --modes p,e,p1,unpinned `
  --runs 30 --warmup 3 --cooldown 1 --seed 1 `
  --out "$dir/wbbench/nbody"
& $py case_studies/py315_jit/log_load.py --label "nbody-wbbench-after" --out "$dir/load/nbody-wbbench-after.json" --interval 2
```

`--seed` is 1, 2, or 3 for the session. `--env-a` and `--env-b` are repeatable `KEY=VALUE` flags. One flag each is enough here.

Startup:

```powershell
& $py -m wbbench run `
  --a "$pyf -c pass" `
  --b "$pyf -c pass" `
  --env-a PYTHON_JIT=0 `
  --env-b PYTHON_JIT=1 `
  --modes p,e,p1,unpinned `
  --runs 30 --warmup 3 --cooldown 1 --seed 1 `
  --out "$dir/wbbench/startup"
```

## 9. Hyperfine primary

Unpinned. Warmups 3, runs 30, and a 1 s gap. `--prepare` runs in a shell even with `-N`, including before warmups. It sleeps before each run, so there is an extra gap before the first run and none after the last. That is close to wbbench's cooldown and is not the same. The benchmarked command itself is not run through a shell.

Session 1, A listed first. Session 2: swap the two `--env` lines and the two commands. Session 3: same as session 1. One invocation contains both arms. Log load immediately before this command and immediately after it, and label that pair as covering both arms. Do not split the invocation.

```powershell
hyperfine -N --warmup 3 --runs 30 `
  --prepare "$pyf -c `"import time; time.sleep(1)`"" `
  --env PYTHON_JIT=0 `
  --env PYTHON_JIT=1 `
  "$pyf case_studies/py315_jit/workloads/nbody.py $N" `
  "$pyf case_studies/py315_jit/workloads/nbody.py $N" `
  --export-json "$dir/hyperfine_primary/nbody.json"
```

Startup uses `"$pyf -c pass"` for both commands. One `--env` per command: the first `--env` belongs to the first command.

## 10. Hyperfine ablation

Same as the primary, without `--prepare`. Same ABBA order. This is the cooldown ablation: unpinned, not interleaved, no 1 s gap.

```powershell
hyperfine -N --warmup 3 --runs 30 `
  --env PYTHON_JIT=0 `
  --env PYTHON_JIT=1 `
  "$pyf case_studies/py315_jit/workloads/nbody.py $N" `
  "$pyf case_studies/py315_jit/workloads/nbody.py $N" `
  --export-json "$dir/hyperfine_ablation_nocooldown/nbody.json"
```

The four widths to compare later, all `hi − lo` of the ratio CI: wbbench `p`, wbbench `unpinned`, hyperfine primary, hyperfine ablation.

## 11. pyperf

Unpinned. No `--affinity`. Do not run `pyperf system tune`. `--inherit-environ=PYTHON_JIT` is required. Session 1 runs JIT off first; session 2 runs JIT on first; session 3 runs JIT off first. Log load before and after each arm. Each of the 30 workers also runs 3 warmups that are not the measured values.

```powershell
$env:PYTHON_JIT = "0"
& $py -m pyperf command --processes 30 --values 1 --warmups 3 `
  --inherit-environ=PYTHON_JIT `
  --name nbody_jit0 `
  -o "$dir/pyperf/nbody_jit0.json" `
  -- $pyf case_studies/py315_jit/workloads/nbody.py $N
$env:PYTHON_JIT = "1"
& $py -m pyperf command --processes 30 --values 1 --warmups 3 `
  --inherit-environ=PYTHON_JIT `
  --name nbody_jit1 `
  -o "$dir/pyperf/nbody_jit1.json" `
  -- $pyf case_studies/py315_jit/workloads/nbody.py $N
Remove-Item Env:PYTHON_JIT
```

Startup is `-- $pyf -c pass`.

## 12. Analysis

Use wbbench's bootstrap. The report's own seed is the one `analyse.py` uses for a wbbench file. Pass the session number as `--seed` for hyperfine and pyperf.

```powershell
& $py -m case_studies.py315_jit.analyse wbbench --report "$dir/wbbench/nbody/report.json"
& $py -m case_studies.py315_jit.analyse hyperfine --json "$dir/hyperfine_primary/nbody.json" --seed 1
& $py -m case_studies.py315_jit.analyse pyperf --off "$dir/pyperf/nbody_jit0.json" --on "$dir/pyperf/nbody_jit1.json" --seed 1
& $py -m case_studies.py315_jit.analyse workload `
  --wbbench "$dir/wbbench/nbody/report.json" `
  --hyperfine "$dir/hyperfine_primary/nbody.json" `
  --pyperf-off "$dir/pyperf/nbody_jit0.json" `
  --pyperf-on "$dir/pyperf/nbody_jit1.json" `
  --sentinel "$dir/sentinel_kat_compute/report.json"
```

After all three sessions, one workload:

```powershell
& $py -m case_studies.py315_jit.analyse sessions `
  --session "results/<session1>/wbbench/nbody/report.json" `
  --session "results/<session2>/wbbench/nbody/report.json" `
  --session "results/<session3>/wbbench/nbody/report.json"
```

If a session was discarded, pass `--discarded 2=the reason you logged` (1-based). The output lists it and does not treat the remaining runs as a passing ±1% check.

The speedup-difference interval and the sentinel block are supplementary. They are not the verdict. The synthetic check, which is not a session, is:

```powershell
& $py -m case_studies.py315_jit.analyse fixtures
```
