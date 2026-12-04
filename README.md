# wbtopo

wbtopo is a small hybrid-CPU topology probe, plus `wbbench`, a harness that runs an A/B command under a chosen CPU affinity mask.

The probe prints one JSON document and restores the process affinity mask it started with. `wbbench` pins itself before it spawns the child, so the child inherits the mask, then restores the previous mask. It does not run a linker comparison, and it does not run the Python 3.15 JIT sessions described under `case_studies/`. Those sessions are a protocol. Their iteration counts have been sized. The three-session campaign is not in this repository.

Author: Dylan Watts. Source: https://github.com/Dylan-Watts4/wbtopo. License: Apache-2.0 (`LICENSE`). Kernels under `third_party/` keep their own MIT licences.

## Install

Python 3.12 or later. The benchmark harness needs numpy and psutil. Tests and lint need the `dev` extra.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

The C probe is not installed by pip. Build it separately.

## Linux probe

`make` builds `./wbtopo` with `gcc -O2 -std=c11 -Wall -Wextra -Werror`.

```bash
make
./wbtopo > out.json; echo $?
```

Top-level `out*.json` files are gitignored. `taskset` is respected: only CPUs in the allowed set are probed.

For each logical CPU in the affinity mask the probe:

1. Pins with `sched_setaffinity` and checks `sched_getcpu`.
2. Reads CPUID leaf `0x1A` after checking the hybrid flag at `CPUID.7:EDX[15]`. Leaf `0x1A` EAX[31:24] is `0x40` for a P-core and `0x20` for an E-core. The host object also records `hypervisor_present` from CPUID.1:ECX[31].
3. Reads `/sys/devices/cpu_core/cpus`, `/sys/devices/cpu_atom/cpus`, `thread_siblings_list`, and `cpuinfo_max_freq`.

| Exit | Verdict | Meaning |
| --- | --- | --- |
| 0 | `hybrid_visible` | Hybrid flag set, every probed CPU is P or E, both kinds are present, pins succeeded, and sysfs agrees where it classifies a CPU. |
| 2 | `hybrid_hidden` | Core type is not visible. This includes a clear hybrid flag under WSL or a hypervisor, and missing or incomplete types. |
| 3 | `inconsistent` | A pin failed, or CPUID and sysfs disagree on a CPU that both classify. |
| 4 | `not_hybrid` | Hybrid flag clear, not WSL, and the hypervisor-present bit clear. The note is `single core type: CPUID hybrid flag clear on bare metal`. |
| 1 | error | `sched_getaffinity` failed, or allocation failed. |

`schema_example.json` shows the JSON shape. Its numbers are not a measurement.

## Windows probe

`wbtopo_win.c` pins with `SetThreadGroupAffinity`, reads CPUID leaf `0x1A`, and reads `EfficiencyClass` from `GetLogicalProcessorInformationEx`. The JSON uses `os_type` and `efficiency_class` instead of `sysfs_type`. `max_khz` comes from `CallNtPowerInformation` and is the base clock, not turbo.

`wbtopo_win.c` reads `EfficiencyClass` as the byte at offset 1 of `PROCESSOR_RELATIONSHIP`. MSVC and newer MinGW name that field `EfficiencyClass`. Older MinGW headers name the same byte `Reserved[0]`. The file checks that `GroupCount` is at offset 22 and `GroupMask` at offset 24.

MSVC, from a Visual Studio developer prompt, in the repository root:

```bat
cl /O2 wbtopo_win.c powrprof.lib
```

MinGW:

```bash
x86_64-w64-mingw32-gcc -O2 -std=c11 -Wall -Wextra -Werror -o wbtopo_win.exe wbtopo_win.c -lpowrprof -static
```

PowerShell:

```powershell
.\wbtopo_win.exe > out_win.json; $LASTEXITCODE
```

Windows exit codes follow the same table. `not_hybrid` requires the hybrid flag clear and a single `EfficiencyClass`. `hybrid_hidden` is also used when Windows reports both classes but CPUID does not.

## wbbench

From the repository root, after the install above:

```bash
python -m wbbench topo
python -m wbbench topo --topo-json results/2026-11-21_i9-12900K_windows.json
python -m wbbench run --a "python -c \"sum(range(10**6))\"" --b "python -c \"sum(range(10**6))\"" --env-a PYTHON_JIT=0 --env-b PYTHON_JIT=1 --modes unpinned --runs 30 --warmup 3 --seed 1 --out results/NAME
python -m wbbench report results/NAME
python -m wbbench selftest
```

`python -m wbbench topo` probes the machine. `--topo-json` reads a saved probe and skips the live probe and the pure-Python fallback.

`run` times arm A and arm B. Command strings are split with `shlex` on POSIX and `CommandLineToArgvW` on Windows. They are not passed through a shell, so pipes and shell builtins do not run unless the command itself starts a shell.

`--env-a KEY=VALUE` and `--env-b KEY=VALUE` add environment variables for that arm. Each flag may be repeated. The key is the text before the first `=` and must be non-empty. The value is the rest, so it may be empty or contain `=`. A repeated key keeps the last value. For an arm with at least one override, wbbench copies `os.environ`, applies that arm's overrides, and passes the copy as `env` to `Popen`. The copy is built before the timed section. The parent environment is not modified. An arm with no overrides is started with `env` unset, so it inherits the parent. wbbench passes variables such as `PYTHON_JIT` through. It does not itself turn a JIT on or off. `report.json` records the overrides as `env_overrides`.

`--runs` defaults to 30. Fewer than 30 measured runs per arm are kept and summarised, and the report says they are not a verdict. Warmups default to 3: they are stored, marked, and left out of the median and the bootstrap. Outliers (1.5×IQR) are flagged and kept. The ratio is median wall time of B divided by median wall time of A. The 95% interval is a percentile bootstrap of 10,000 resamples.

| Mode | CPUs |
| --- | --- |
| `p` | every logical CPU classified P |
| `p1` | one logical CPU per P-core, SMT siblings dropped |
| `e` | every logical CPU classified E |
| `unpinned` | do not change the harness affinity |
| `cpus:0,2,4-7` | that list |

P/E modes are refused when the topology is not hybrid, and when the probe JSON and the pure-Python fallback disagree. Both lists are written down in the disagreement case. `unpinned` and `cpus:LIST` still run. WSL2 hides P/E topology on the recorded Intel probe below, so P/E modes refuse there.

`p1` from wbtopo JSON is an approximation: the JSON has a sibling count but not the sibling list, so CPUs are grouped by the APIC id with the low `log2(siblings)` bits cleared. The report labels that `approximate: true`. The Linux sysfs fallback and the Windows `GetLogicalProcessorInformationEx` fallback have real sibling masks and label `approximate: false`.

`results/NAME` is a directory. `report.json` holds every run, the statistics, `env_overrides`, the environment, and the topology document. `report.md` is a view of that file. `python -m wbbench report` rewrites the markdown and does not recompute the numbers.

Each run stores `peak_mem_bytes` and `peak_mem_source`. The read happens after the child has exited and after the timer has stopped. wbbench does not poll memory while the child runs. On Linux the source is `linux_ru_maxrss` (`ru_maxrss` from `os.wait4`, KiB converted to bytes). On macOS it is `macos_ru_maxrss` (already bytes). On Windows it is `windows_peak_working_set` (`PeakWorkingSetSize` from `GetProcessMemoryInfo`). If the counter cannot be read, `peak_mem_bytes` is null and `peak_mem_error` holds the reason. A missing reading is not replaced with an estimate.

`python -m wbbench selftest` builds `kat/kat_compute` and `kat/kat_memory` with `kat/build.sh` on Linux, or the `.exe` names with `kat/build-mingw.sh` or `kat/build-msvc.bat` on Windows. When P/E topology is visible it times a compute loop and a 64 MiB pointer chase on `p` and on `e`. Whether P is faster is a sentence in the output, not a failed build. The default is 5 measured runs, which is below the verdict minimum. When P/E topology is not visible, selftest still builds `kat` and exits 0 without running those modes. The memory buffer is larger than a 30 MiB last-level cache and is not a claim about every CPU.

## Tests

```bash
python -m ruff check .
python -m pytest
```

## Recorded probes and runs

Files under `results/` are outputs from 21 Nov 2026. Published copies replace the operator home directory with `C:\wbtopo`, the Python install path with `C:\Python314`, and the machine hostname with `redacted`. Timings and topology fields are otherwise the recorded values.

| File | What it is |
| --- | --- |
| `results/2026-11-21_i9-12900K_wsl2.json` | Intel Core i9-12900K under WSL2. Tool version 0.1. Verdict `hybrid_hidden`: the hybrid flag is clear and leaf `0x1A` reports type `0x00`. Pinning reaches vCPUs. |
| `results/2026-11-21_i9-12900K_windows.json` | Same CPU, Windows-native. Tool version 0.2-win. Verdict `hybrid_visible`, 16 P threads and 8 E threads. CPUID and `EfficiencyClass` agree. `max_khz` is 3200000 on every logical CPU. The hypervisor bit is set. |
| `results/2026-11-21_hp-microserver-gen10_linux.json` | AMD machine, four logical CPUs, bare-metal Linux. Tool version 0.1. The file's verdict string is `hybrid_hidden`. The current Linux probe reports `not_hybrid` when the hybrid flag is clear, the host is not WSL, and the hypervisor bit is clear. This file was not relabeled. |
| `results/2026-11-21_i9-12900K_windows_selftest/` | Windows self-test, 5 runs per arm. The report says it is not a verdict. |
| `results/2026-11-21_i9-12900K_windows_selftest_n30/` | Same self-test shape at 30 runs. |
| `results/2026-11-21_i9-12900K_windows_modes_n30/` | `kat` compute against `kat` memory, modes `p`, `e`, `p1`, and `unpinned`, 30 runs. |
| `results/2026-11-21_i9-12900K_windows_hyperfine_n30/hyperfine.json` | Hyperfine 2.0.0 export of the `kat` compute command, 30 runs. |
| `results/selftest-12900K/` | Earlier 5-run Windows self-test. Not a verdict. |

On the Windows i9-12900K fixture, mode `p` is 16 threads, `p1` is 8, and `e` is 8. A native Linux boot of that CPU is not in `results/`.

## Python 3.15 JIT case study

`case_studies/py315_jit/` is the protocol, runbook, checklist, workload drivers, and analyser for a JIT-on versus JIT-off comparison on native Windows. It is not a finished measurement.

`workloads.toml` freezes iteration counts from a scout pass. `scout_median_seconds` on those rows is the scout median used to land each workload in about 1–3 seconds. `startup` is `python -c pass` and stays unmeasured. `pinned_python` is empty. Set `PY315_PYTHON` to the absolute path of the pinned interpreter before a session, as `RUNBOOK.md` describes.

The synthetic check, which does not read a session, is:

```bash
python -m case_studies.py315_jit.analyse fixtures
```

The success and kill criteria are in `PREREGISTRATION.md`. `wbbench` computes the quantities those criteria name. One report cannot decide the three-session ±1% check.
