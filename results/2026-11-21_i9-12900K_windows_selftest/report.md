# wbbench report

Timestamp: 2026-11-21T14:51:27.977757+00:00
wbbench git: 9dceab3bbe52af6ecc0a4d27d65d5c4177db14ba (dirty: True)
Commands: A `C:\wbtopo\kat\kat_compute.exe 80000000`  B `C:\wbtopo\kat\kat_memory.exe 2000000`
Runs per arm: 5 (verdict eligible: False). Warmups per arm: 1 (recorded, excluded from stats). Seed: 1.

Full-precision numbers, per-CPU deltas, and the unmodified topology document are in `report.json` in this directory. Every run is in the tables below, including warmups, outliers, and non-zero exits.

## Environment

- OS: Windows-11-10.0.26200-SP0 / kernel 11
- CPU model (proc/cpuinfo): None
- CPU model (platform.processor): Intel64 Family 6 Model 151 Stepping 2, GenuineIntel
- CPUs: logical 24, physical 16
- Python: 3.14.4 (tags/v3.14.4:23116f9, Apr  7 2026, 14:10:54) [MSC v.1944 64 bit (AMD64)]
- numpy 2.5.2, psutil 7.2.2
- Power scheme available: True
- AC / battery: power_plugged=None available=False
- Load average (1, 5, 15): None
- CPU percent over 0.1s before runs (mean): 0.0

## Topology

- Source: probe+fallback
- Probe verdict (as recorded, not rewritten): hybrid_visible
- Hybrid visible to the harness: True
- Reason: probe and python fallback agree, and both report both P and E. P and E lists are both non-empty (cpuid classification)
- P CPUs: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
- E CPUs: [16, 17, 18, 19, 20, 21, 22, 23]
- p1 CPUs: [0, 2, 4, 6, 8, 10, 12, 14] (method os_sibling_mask, approximate: False)
- p1 note: one lowest CPU id from each OS sibling list among P CPUs; approximate: false Grouping taken from the python fallback; P/E membership matches the probe.
- Note: probe and python fallback were both run. Their P and E lists match.
- Note: probe summary.verdict is 'python_fallback' and the harness hybrid_visible flag is true. Modes follow the harness flag. The raw document is unchanged.
- Note: at least one CPU has pin_ok null. That means this source did not pin; it is not recorded as a pin failure.
- Note: max_khz below 0 is the missing-value sentinel used by wbtopo, not a measured negative frequency.

| cpu | effective | cpuid | os/sysfs | siblings | apic | max_khz |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | P | P | P | 2 | 0 | 3200000 |
| 1 | P | P | P | 2 | 1 | 3200000 |
| 2 | P | P | P | 2 | 8 | 3200000 |
| 3 | P | P | P | 2 | 9 | 3200000 |
| 4 | P | P | P | 2 | 16 | 3200000 |
| 5 | P | P | P | 2 | 17 | 3200000 |
| 6 | P | P | P | 2 | 24 | 3200000 |
| 7 | P | P | P | 2 | 25 | 3200000 |
| 8 | P | P | P | 2 | 32 | 3200000 |
| 9 | P | P | P | 2 | 33 | 3200000 |
| 10 | P | P | P | 2 | 40 | 3200000 |
| 11 | P | P | P | 2 | 41 | 3200000 |
| 12 | P | P | P | 2 | 48 | 3200000 |
| 13 | P | P | P | 2 | 49 | 3200000 |
| 14 | P | P | P | 2 | 56 | 3200000 |
| 15 | P | P | P | 2 | 57 | 3200000 |
| 16 | E | E | E | 1 | 64 | 3200000 |
| 17 | E | E | E | 1 | 66 | 3200000 |
| 18 | E | E | E | 1 | 68 | 3200000 |
| 19 | E | E | E | 1 | 70 | 3200000 |
| 20 | E | E | E | 1 | 72 | 3200000 |
| 21 | E | E | E | 1 | 74 | 3200000 |
| 22 | E | E | E | 1 | 76 | 3200000 |
| 23 | E | E | E | 1 | 78 | 3200000 |

## Results by mode

| mode | median A (s) | median B (s) | ratio B/A | 95% CI | CI width (hi−lo) | width/estimate | significant? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| p | 0.123214 | 0.278929 | 2.26378 | [2.21872, 2.28378] | 0.0650616 | 0.0287403 | not a verdict (n<30); CI excludes 1: yes |
| e | 0.154384 | 0.275463 | 1.78427 | [1.73854, 1.81093] | 0.0723895 | 0.0405709 | not a verdict (n<30); CI excludes 1: yes |

Speedup of B is (median A − median B) / median A and is in `report.json` (`speedup_B`). Positive means B is faster.
Outliers are flagged in the per-run tables and are included in the medians above.

## Does the conclusion hold per core type?

| mode | point-estimate direction | CI excludes 1 | significant? | ratio B/A | CI width (hi−lo) | speedup of B |
| --- | --- | --- | --- | --- | --- | --- |
| p | B slower | yes | not a verdict (n<30) | 2.26378 | 0.0650616 | -1.26378 |
| e | B slower | yes | not a verdict (n<30) | 1.78427 | 0.0723895 | -0.784271 |
| unpinned | not run |  |  |  |  |  |
| p1 | not run |  |  |  |  |  |

Point-estimate signs for p, e, and unpinned: {'p': 'B slower', 'e': 'B slower'}.
Those signs agree: yes.
CI-excludes-1 values for p, e, and unpinned: {'p': True, 'e': True}.
Those agree: yes.
P-only versus E-only differ in sign or significance: no. P-only direction B slower, CI excludes 1: True. E-only direction B slower, CI excludes 1: True.
Unpinned:P-pinned CI-width ratio: n/a. not computed; unpinned was not run.
Within-session success condition: not applicable. The within-session success condition needs verdict-eligible results (at least 30 measured runs per arm) for modes p, e, and unpinned.
P-pinned medians within ±1% across 3 sessions with reboots between cannot be decided from this file. This report does not claim it.
The kill criterion compares an unpinned hyperfine or pyperf interval with ours. wbbench did not run hyperfine or pyperf.

## Runs

### p

| # | warmup | arm | wall_s | exit | signal | outlier | busy_cpus | outside pinned set |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | yes | A | 0.12386 | 0 | n/a | n/a | [8, 10] | [] |
| 1 | yes | B | 0.296096 | 0 | n/a | n/a | [0, 8, 10] | [] |
| 2 | no | B | 0.278929 | 0 | n/a | no | [0, 2, 8, 10] | [] |
| 3 | no | A | 0.123404 | 0 | n/a | no | [0, 2, 4, 8, 10, 12] | [] |
| 4 | no | B | 0.273377 | 0 | n/a | no | [0, 2, 8, 10, 14] | [] |
| 5 | no | A | 0.122427 | 0 | n/a | yes | [8, 10] | [] |
| 6 | no | A | 0.123993 | 0 | n/a | yes | [8, 10] | [] |
| 7 | no | A | 0.123214 | 0 | n/a | no | [8, 10] | [] |
| 8 | no | B | 0.279151 | 0 | n/a | no | [8, 10] | [] |
| 9 | no | B | 0.281393 | 0 | n/a | no | [0, 2, 8, 10, 20] | [20] |
| 10 | no | B | 0.276327 | 0 | n/a | no | [8, 10] | [] |
| 11 | no | A | 0.123092 | 0 | n/a | no | [8, 10, 16, 20] | [16, 20] |

### e

| # | warmup | arm | wall_s | exit | signal | outlier | busy_cpus | outside pinned set |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | yes | A | 0.150551 | 0 | n/a | n/a | [0, 2, 8, 10, 17, 20] | [0, 2, 8, 10] |
| 1 | yes | B | 0.278132 | 0 | n/a | n/a | [0, 2, 8, 10, 16, 17, 20] | [0, 2, 8, 10] |
| 2 | no | B | 0.268932 | 0 | n/a | no | [0, 8, 10, 17] | [0, 8, 10] |
| 3 | no | A | 0.153428 | 0 | n/a | no | [8, 10, 17] | [8, 10] |
| 4 | no | B | 0.269156 | 0 | n/a | no | [8, 10, 17, 20] | [8, 10] |
| 5 | no | A | 0.154384 | 0 | n/a | no | [8, 10, 17, 20] | [8, 10] |
| 6 | no | A | 0.154688 | 0 | n/a | no | [8, 17, 20] | [8] |
| 7 | no | A | 0.156988 | 0 | n/a | yes | [8, 10, 17] | [8, 10] |
| 8 | no | B | 0.276944 | 0 | n/a | no | [10, 17] | [10] |
| 9 | no | B | 0.277197 | 0 | n/a | no | [8, 10, 17, 20] | [8, 10] |
| 10 | no | B | 0.275463 | 0 | n/a | no | [8, 10, 17, 18, 20] | [8, 10] |
| 11 | no | A | 0.152111 | 0 | n/a | no | [8, 10, 17, 20] | [8, 10] |

## Limitations

1. Busy-time deltas are system-wide. psutil.cpu_times(percpu=True) counts every process on the machine, not only the child. A CPU outside the pinned set can cross the busy threshold because another process ran there, and a CPU inside the set can do the same.

2. Counters are sampled just before spawn and just after the child is reaped, so the window is slightly wider than wall time. They advance in OS accounting ticks, which are often coarser than the run. A zero delta does not prove the child did not run, and one tick does not prove the child ran for that whole tick.

3. The busy list is the CPUs whose summed non-idle delta is at least max(1 ms, 5% of that run's wall time). Deltas below the threshold are still stored. The threshold only defines the list; it does not delete data. On Linux the sum is user+nice+system+irq+softirq+steal. guest and guest_nice are not added again, because Linux already includes them in user and nice. iowait is not counted as busy. On Windows the sum is user+system+interrupt+dpc. The fields actually summed are named on each run.

4. Child user and system time are the direct child only. They do not include grandchildren. Command strings are split with shlex (POSIX) or CommandLineToArgvW (Windows) and are not run through a shell unless the command string itself names one. Wall time is time.perf_counter_ns from just before process creation until the child is reaped, and it includes startup. Wall time and child CPU time measure different things.

5. Outliers use Tukey's 1.5×IQR rule on the measured wall times of that arm (numpy linear percentiles for Q1 and Q3). Flagged runs are never removed from medians, bootstrap resamples, ratios, or the report. Warmups are excluded from those statistics, are marked warmup, and stay in the run list.

6. Runs with a non-zero exit code or a signal are kept and are included in the statistics when they have a wall time. The exit code or signal is on the run record.

7. Each 95% interval is a percentile bootstrap of the sample median, or of the ratio of the two sample medians: 10,000 resamples, numpy linear percentiles at 2.5 and 97.5. Each interval uses its own numpy PCG64 generator seeded with the recorded seed. The interval is not bias-corrected and is not a model of thermal drift, background load, or dependence between runs. Significant means the ratio interval excludes 1, and it is a verdict only when both arms have at least 30 measured runs. With fewer runs the report still says whether the interval excludes 1 and marks that this is not a verdict. Comparing several modes is not corrected for the number of comparisons.

8. Ratio is median wall time of B divided by median wall time of A. Above 1 means B is slower. Speedup of B is (median A − median B) / median A. For the preregistered comparison of 2 percentage points, multiply the absolute difference of two such speedups by 100.

9. CI width for the unpinned:P-pinned comparison is the absolute length hi−lo of the ratio interval. width/estimate is that length divided by the point estimate. P-pinned in that comparison is mode p, every P thread. Mode p1 is not substituted for p. A single session cannot decide the three-session ±1% reproduction clause, and this report does not claim it.

10. Affinity is the harness process mask. It is set before spawn so the child inherits it, then restored. The mask is read back and the read-back is stored. When the child's own mask was read in time, that reading is stored; when the child had already exited, the report says inheritance was not observed. Affinity is not a CPU reservation. Other processes can run on those CPUs, and the child may run on any CPU in the mask.

11. On Windows, max_khz from wbtopo and the max frequency from psutil come from the Windows power API and are the base clock, not the turbo frequency. On the 21 Nov 2026 i9-12900K Windows probe every logical CPU reported max_khz 3200000, P and E alike, so that field did not distinguish core types. A psutil.cpu_freq sample taken after the child exits is one reading, not the frequency the child ran at. A reported max of 0 is stored as 0 and is not a usable maximum.

12. p1 keeps one logical CPU from each P-core and drops SMT siblings. An OS sibling mask (Linux thread_siblings_list, or the logical processors in one Windows RelationProcessorCore record) is used when the topology source has one, and is labeled approximate false. wbtopo JSON does not carry that mask. p1 then groups P CPUs that share apic_id with the low log2(siblings) bits cleared, and is labeled approximate true. That matches Intel's APIC-ID SMT sub-field only when the platform uses that layout. If the group sizes do not match the sibling counts, p1 is refused and the reason is stored. p and e do not depend on that grouping.

13. When the probe and the pure-Python fallback both run and their P or E lists differ, P/E modes are refused and both lists are stored. A --topo-json file is not compared with the live machine. The pure-Python fallback does not pin and does not read CPUID. A null pin_ok on a fallback document means pin was not attempted.

14. The environment block records OS, kernel, CPU model, logical and physical counts, the topology document, Python, numpy, and psutil versions, the wbbench git SHA and dirty flag, the Windows power scheme or Linux scaling governor, battery AC state when the OS reports a battery, a load snapshot, the timestamp with timezone, the working directory, and the command lines. It does not record the full process environment. A null battery, governor, or load average means it was not reported. It does not mean the machine is on AC power or running a particular governor. The load snapshot is system-wide and includes other processes.

15. The child's stdout and stderr are inherited, not captured, so they are not in this report.
