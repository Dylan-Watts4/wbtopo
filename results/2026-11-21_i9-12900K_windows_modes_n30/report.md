# wbbench report

Timestamp: 2026-11-21T17:02:53.392979+00:00
wbbench git: 4fec4f95af135db00656d653237c1b06c9329be1 (dirty: True)
Commands: A `kat\kat_compute.exe 80000000`  B `kat\kat_memory.exe 2000000`
Runs per arm: 30 (verdict eligible: True). Warmups per arm: 3 (recorded, excluded from stats). Seed: 1.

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
- CPU percent over 0.1s before runs (mean): 3.8083333333333336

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
| p | 0.1222 | 0.27602 | 2.25876 | [2.24265, 2.27917] | 0.0365247 | 0.0161702 | yes |
| e | 0.15068 | 0.280315 | 1.86034 | [1.84425, 1.87208] | 0.0278377 | 0.0149638 | yes |
| p1 | 0.125481 | 0.278315 | 2.21798 | [2.20257, 2.25285] | 0.0502876 | 0.0226727 | yes |
| unpinned | 0.121959 | 0.278066 | 2.28 | [2.25758, 2.29197] | 0.034391 | 0.0150838 | yes |

Speedup of B is (median A − median B) / median A and is in `report.json` (`speedup_B`). Positive means B is faster.
Outliers are flagged in the per-run tables and are included in the medians above.

## Does the conclusion hold per core type?

| mode | point-estimate direction | CI excludes 1 | significant? | ratio B/A | CI width (hi−lo) | speedup of B |
| --- | --- | --- | --- | --- | --- | --- |
| p | B slower | yes | yes | 2.25876 | 0.0365247 | -1.25876 |
| e | B slower | yes | yes | 1.86034 | 0.0278377 | -0.860335 |
| unpinned | B slower | yes | yes | 2.28 | 0.034391 | -1.28 |
| p1 | B slower | yes | yes | 2.21798 | 0.0502876 | -1.21798 |

Point-estimate signs for p, e, and unpinned: {'p': 'B slower', 'e': 'B slower', 'unpinned': 'B slower'}.
Those signs agree: yes.
CI-excludes-1 values for p, e, and unpinned: {'p': True, 'e': True, 'unpinned': True}.
Those agree: yes.
P-only versus E-only differ in sign or significance: no. P-only direction B slower, CI excludes 1: True. E-only direction B slower, CI excludes 1: True.
Unpinned:P-pinned CI-width ratio: 0.941584. absolute (hi−lo) of the unpinned ratio CI divided by absolute (hi−lo) of mode p. Mode p1 is not used here.
Within-session success condition: not met. Within this single session, the unpinned ratio CI is not 2× the mode-p CI, and P-only and E-only do not differ in sign or significance. This is a mechanical reading of PREREGISTRATION.md, not a claim that the study failed overall.
P-pinned medians within ±1% across 3 sessions with reboots between cannot be decided from this file. This report does not claim it.
The kill criterion compares an unpinned hyperfine or pyperf interval with ours. wbbench did not run hyperfine or pyperf.

## Runs

### p

| # | warmup | arm | wall_s | exit | signal | outlier | busy_cpus | outside pinned set |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | yes | B | 0.274346 | 0 | n/a | n/a | [1, 8, 10, 11, 15, 16, 20] | [16, 20] |
| 1 | yes | A | 0.12579 | 0 | n/a | n/a | [0, 2, 4, 8, 11, 15] | [] |
| 2 | yes | A | 0.1266 | 0 | n/a | n/a | [8, 11, 16, 23] | [16, 23] |
| 3 | yes | A | 0.118791 | 0 | n/a | n/a | [8, 11] | [] |
| 4 | yes | B | 0.266305 | 0 | n/a | n/a | [8, 11, 15] | [] |
| 5 | yes | B | 0.265619 | 0 | n/a | n/a | [8, 11, 15, 23] | [23] |
| 6 | no | A | 0.119641 | 0 | n/a | no | [8, 11, 15] | [] |
| 7 | no | B | 0.272536 | 0 | n/a | no | [8, 11, 15, 23] | [23] |
| 8 | no | B | 0.271675 | 0 | n/a | no | [8, 11] | [] |
| 9 | no | A | 0.119919 | 0 | n/a | no | [8, 11] | [] |
| 10 | no | B | 0.273341 | 0 | n/a | no | [1, 8, 11, 23] | [23] |
| 11 | no | A | 0.118409 | 0 | n/a | no | [8, 11] | [] |
| 12 | no | B | 0.271092 | 0 | n/a | no | [1, 8, 11, 15] | [] |
| 13 | no | B | 0.268824 | 0 | n/a | no | [8, 11, 15] | [] |
| 14 | no | B | 0.268983 | 0 | n/a | no | [8, 11, 15] | [] |
| 15 | no | B | 0.275123 | 0 | n/a | no | [8, 11] | [] |
| 16 | no | A | 0.122724 | 0 | n/a | no | [8, 11] | [] |
| 17 | no | A | 0.122197 | 0 | n/a | no | [1, 8, 11, 15, 23] | [23] |
| 18 | no | A | 0.121189 | 0 | n/a | no | [8, 11] | [] |
| 19 | no | A | 0.120727 | 0 | n/a | no | [8, 11, 15] | [] |
| 20 | no | A | 0.121423 | 0 | n/a | no | [8, 11] | [] |
| 21 | no | A | 0.121624 | 0 | n/a | no | [8, 11] | [] |
| 22 | no | B | 0.272635 | 0 | n/a | no | [0, 2, 4, 8, 11, 15, 23] | [23] |
| 23 | no | B | 0.275118 | 0 | n/a | no | [1, 8, 11] | [] |
| 24 | no | A | 0.120774 | 0 | n/a | no | [8, 11] | [] |
| 25 | no | B | 0.276013 | 0 | n/a | no | [8, 11, 15, 23] | [23] |
| 26 | no | B | 0.280201 | 0 | n/a | no | [0, 8, 10] | [] |
| 27 | no | A | 0.121877 | 0 | n/a | no | [0, 8, 10] | [] |
| 28 | no | A | 0.123733 | 0 | n/a | no | [8, 10] | [] |
| 29 | no | B | 0.286324 | 0 | n/a | no | [0, 8, 10] | [] |
| 30 | no | B | 0.276838 | 0 | n/a | no | [8, 10] | [] |
| 31 | no | A | 0.125668 | 0 | n/a | no | [8, 10] | [] |
| 32 | no | A | 0.125304 | 0 | n/a | no | [0, 8, 10, 16] | [16] |
| 33 | no | A | 0.122095 | 0 | n/a | no | [8, 10] | [] |
| 34 | no | B | 0.278495 | 0 | n/a | no | [0, 8, 10] | [] |
| 35 | no | A | 0.124956 | 0 | n/a | no | [1, 8, 10] | [] |
| 36 | no | A | 0.123329 | 0 | n/a | no | [8, 10] | [] |
| 37 | no | A | 0.122735 | 0 | n/a | no | [0, 2, 8, 10] | [] |
| 38 | no | B | 0.276474 | 0 | n/a | no | [0, 8, 10, 16, 17] | [16, 17] |
| 39 | no | A | 0.121598 | 0 | n/a | no | [8, 10] | [] |
| 40 | no | A | 0.124851 | 0 | n/a | no | [8, 10] | [] |
| 41 | no | A | 0.120304 | 0 | n/a | no | [8, 10] | [] |
| 42 | no | A | 0.12404 | 0 | n/a | no | [8, 10] | [] |
| 43 | no | A | 0.122452 | 0 | n/a | no | [0, 8, 10] | [] |
| 44 | no | A | 0.120702 | 0 | n/a | no | [8, 10] | [] |
| 45 | no | B | 0.273684 | 0 | n/a | no | [8, 10] | [] |
| 46 | no | B | 0.277328 | 0 | n/a | no | [0, 2, 8, 10] | [] |
| 47 | no | B | 0.282669 | 0 | n/a | no | [0, 8, 10] | [] |
| 48 | no | B | 0.275227 | 0 | n/a | no | [8, 10] | [] |
| 49 | no | B | 0.282542 | 0 | n/a | no | [0, 8, 10] | [] |
| 50 | no | B | 0.275937 | 0 | n/a | no | [0, 8, 10] | [] |
| 51 | no | A | 0.122203 | 0 | n/a | no | [9, 10] | [] |
| 52 | no | B | 0.28068 | 0 | n/a | no | [1, 9, 10] | [] |
| 53 | no | B | 0.277902 | 0 | n/a | no | [1, 2, 9, 10] | [] |
| 54 | no | B | 0.284046 | 0 | n/a | no | [1, 2, 9, 10] | [] |
| 55 | no | A | 0.123285 | 0 | n/a | no | [9, 10] | [] |
| 56 | no | B | 0.276027 | 0 | n/a | no | [1, 2, 9, 10] | [] |
| 57 | no | A | 0.122987 | 0 | n/a | no | [9, 10, 17] | [17] |
| 58 | no | A | 0.121961 | 0 | n/a | no | [9, 10] | [] |
| 59 | no | B | 0.278548 | 0 | n/a | no | [1, 9, 10, 17] | [17] |
| 60 | no | B | 0.268652 | 0 | n/a | no | [9, 10, 17] | [17] |
| 61 | no | A | 0.123384 | 0 | n/a | no | [9, 10] | [] |
| 62 | no | A | 0.12246 | 0 | n/a | no | [9, 10, 17, 20] | [17, 20] |
| 63 | no | B | 0.279781 | 0 | n/a | no | [1, 9, 10] | [] |
| 64 | no | B | 0.275893 | 0 | n/a | no | [1, 9, 10] | [] |
| 65 | no | B | 0.289105 | 0 | n/a | yes | [9, 10, 17] | [17] |

### e

| # | warmup | arm | wall_s | exit | signal | outlier | busy_cpus | outside pinned set |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | yes | B | 0.267361 | 0 | n/a | n/a | [1, 9, 10, 16, 17, 21] | [1, 9, 10] |
| 1 | yes | A | 0.150725 | 0 | n/a | n/a | [1, 9, 10, 17, 20] | [1, 9, 10] |
| 2 | yes | A | 0.15396 | 0 | n/a | n/a | [9, 10, 16, 17, 21] | [9, 10] |
| 3 | yes | A | 0.150173 | 0 | n/a | n/a | [1, 6, 9, 10, 16, 17] | [1, 6, 9, 10] |
| 4 | yes | B | 0.27064 | 0 | n/a | n/a | [9, 10, 17, 21] | [9, 10] |
| 5 | yes | B | 0.280037 | 0 | n/a | n/a | [1, 9, 10, 16, 17] | [1, 9, 10] |
| 6 | no | A | 0.150518 | 0 | n/a | no | [9, 17] | [9] |
| 7 | no | B | 0.277513 | 0 | n/a | no | [1, 2, 9, 10, 16, 17] | [1, 2, 9, 10] |
| 8 | no | B | 0.268211 | 0 | n/a | no | [9, 10, 16, 17, 21] | [9, 10] |
| 9 | no | A | 0.148151 | 0 | n/a | no | [9, 10, 17, 20] | [9, 10] |
| 10 | no | B | 0.266394 | 0 | n/a | no | [8, 10, 17] | [8, 10] |
| 11 | no | A | 0.148417 | 0 | n/a | no | [10, 17] | [10] |
| 12 | no | B | 0.281873 | 0 | n/a | no | [8, 10, 17] | [8, 10] |
| 13 | no | B | 0.277176 | 0 | n/a | no | [8, 10, 17, 18, 20] | [8, 10] |
| 14 | no | B | 0.279443 | 0 | n/a | no | [2, 8, 10, 17] | [2, 8, 10] |
| 15 | no | B | 0.273232 | 0 | n/a | no | [8, 10, 17] | [8, 10] |
| 16 | no | A | 0.150509 | 0 | n/a | no | [10, 17] | [10] |
| 17 | no | A | 0.155763 | 0 | n/a | no | [8, 10, 17, 18, 20] | [8, 10] |
| 18 | no | A | 0.154717 | 0 | n/a | no | [10, 17, 20] | [10] |
| 19 | no | A | 0.149479 | 0 | n/a | no | [8, 10, 16, 17] | [8, 10] |
| 20 | no | A | 0.148149 | 0 | n/a | no | [8, 10, 17] | [8, 10] |
| 21 | no | A | 0.148036 | 0 | n/a | no | [10, 17] | [10] |
| 22 | no | B | 0.287861 | 0 | n/a | no | [2, 4, 8, 10, 17, 20, 22] | [2, 4, 8, 10] |
| 23 | no | B | 0.292766 | 0 | n/a | no | [8, 10, 16, 17, 18, 20, 22] | [8, 10] |
| 24 | no | A | 0.150659 | 0 | n/a | no | [17] | [] |
| 25 | no | B | 0.274931 | 0 | n/a | no | [8, 10, 16, 17] | [8, 10] |
| 26 | no | B | 0.330431 | 0 | n/a | yes | [8, 10, 17, 20, 21] | [8, 10] |
| 27 | no | A | 0.150063 | 0 | n/a | no | [8, 10, 17] | [8, 10] |
| 28 | no | A | 0.151309 | 0 | n/a | no | [8, 10, 17, 18] | [8, 10] |
| 29 | no | B | 0.287469 | 0 | n/a | no | [8, 10, 17, 18, 20] | [8, 10] |
| 30 | no | B | 0.303072 | 0 | n/a | yes | [2, 8, 10, 17] | [2, 8, 10] |
| 31 | no | A | 0.149235 | 0 | n/a | no | [8, 10, 17, 22] | [8, 10] |
| 32 | no | A | 0.150701 | 0 | n/a | no | [10, 17, 22] | [10] |
| 33 | no | A | 0.150033 | 0 | n/a | no | [2, 8, 10, 17] | [2, 8, 10] |
| 34 | no | B | 0.28047 | 0 | n/a | no | [8, 10, 17, 20] | [8, 10] |
| 35 | no | A | 0.152189 | 0 | n/a | no | [8, 11, 17] | [8, 11] |
| 36 | no | A | 0.150541 | 0 | n/a | no | [8, 11, 17] | [8, 11] |
| 37 | no | A | 0.155931 | 0 | n/a | no | [8, 11, 17, 23] | [8, 11] |
| 38 | no | B | 0.28016 | 0 | n/a | no | [3, 4, 8, 11, 17, 22] | [3, 4, 8, 11] |
| 39 | no | A | 0.150918 | 0 | n/a | no | [8, 11, 17] | [8, 11] |
| 40 | no | A | 0.156612 | 0 | n/a | yes | [1, 6, 8, 11, 16, 17, 19, 20, 21] | [1, 6, 8, 11] |
| 41 | no | A | 0.152586 | 0 | n/a | no | [8, 11, 17, 23] | [8, 11] |
| 42 | no | A | 0.150747 | 0 | n/a | no | [3, 8, 11, 17] | [3, 8, 11] |
| 43 | no | A | 0.180646 | 0 | n/a | yes | [3, 4, 8, 11, 16, 17, 19, 20, 23] | [3, 4, 8, 11] |
| 44 | no | A | 0.150249 | 0 | n/a | no | [17] | [] |
| 45 | no | B | 0.287162 | 0 | n/a | no | [11, 16, 17] | [11] |
| 46 | no | B | 0.281598 | 0 | n/a | no | [8, 11, 17] | [8, 11] |
| 47 | no | B | 0.286721 | 0 | n/a | no | [8, 11, 17, 20] | [8, 11] |
| 48 | no | B | 0.277304 | 0 | n/a | no | [3, 8, 11, 16, 17, 19, 20] | [3, 8, 11] |
| 49 | no | B | 0.279417 | 0 | n/a | no | [8, 11, 16, 17] | [8, 11] |
| 50 | no | B | 0.287287 | 0 | n/a | no | [4, 6, 8, 11, 16, 17, 20] | [4, 6, 8, 11] |
| 51 | no | A | 0.200565 | 0 | n/a | yes | [8, 11, 17, 19, 20, 21] | [8, 11] |
| 52 | no | B | 0.27994 | 0 | n/a | no | [3, 8, 11, 17] | [3, 8, 11] |
| 53 | no | B | 0.281676 | 0 | n/a | no | [11, 17] | [11] |
| 54 | no | B | 0.2823 | 0 | n/a | no | [11, 17] | [11] |
| 55 | no | A | 0.14992 | 0 | n/a | no | [11, 17, 20] | [11] |
| 56 | no | B | 0.279062 | 0 | n/a | no | [3, 8, 11, 17] | [3, 8, 11] |
| 57 | no | A | 0.150836 | 0 | n/a | no | [8, 11, 17, 20] | [8, 11] |
| 58 | no | A | 0.150809 | 0 | n/a | no | [8, 11, 16, 17] | [8, 11] |
| 59 | no | B | 0.281634 | 0 | n/a | no | [8, 10, 16, 17] | [8, 10] |
| 60 | no | B | 0.274138 | 0 | n/a | no | [8, 10, 16, 17, 20] | [8, 10] |
| 61 | no | A | 0.153677 | 0 | n/a | no | [17] | [] |
| 62 | no | A | 0.150461 | 0 | n/a | no | [8, 17] | [8] |
| 63 | no | B | 0.2694 | 0 | n/a | no | [4, 8, 10, 17] | [4, 8, 10] |
| 64 | no | B | 0.280785 | 0 | n/a | no | [0, 8, 10, 16, 17, 20] | [0, 8, 10] |
| 65 | no | B | 0.276338 | 0 | n/a | no | [8, 10, 17] | [8, 10] |

### p1

| # | warmup | arm | wall_s | exit | signal | outlier | busy_cpus | outside pinned set |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | yes | B | 0.275362 | 0 | n/a | n/a | [4, 8, 10] | [] |
| 1 | yes | A | 0.126885 | 0 | n/a | n/a | [8, 10] | [] |
| 2 | yes | A | 0.127301 | 0 | n/a | n/a | [4, 8, 10, 20] | [20] |
| 3 | yes | A | 0.121179 | 0 | n/a | n/a | [4, 8, 10] | [] |
| 4 | yes | B | 0.279853 | 0 | n/a | n/a | [8, 10] | [] |
| 5 | yes | B | 0.278507 | 0 | n/a | n/a | [8, 10, 20] | [20] |
| 6 | no | A | 0.127137 | 0 | n/a | no | [1, 8, 10] | [1] |
| 7 | no | B | 0.277245 | 0 | n/a | no | [8, 10, 20] | [20] |
| 8 | no | B | 0.284459 | 0 | n/a | no | [0, 4, 8, 10] | [] |
| 9 | no | A | 0.124032 | 0 | n/a | no | [8, 10, 20] | [20] |
| 10 | no | B | 0.279158 | 0 | n/a | no | [8, 10] | [] |
| 11 | no | A | 0.12463 | 0 | n/a | no | [8, 10, 20] | [20] |
| 12 | no | B | 0.278889 | 0 | n/a | no | [8, 10, 20] | [20] |
| 13 | no | B | 0.2839 | 0 | n/a | no | [8, 10] | [] |
| 14 | no | B | 0.28246 | 0 | n/a | no | [4, 8, 10, 20] | [20] |
| 15 | no | B | 0.275165 | 0 | n/a | no | [8, 10] | [] |
| 16 | no | A | 0.127582 | 0 | n/a | no | [6, 8, 10, 16, 20, 21] | [16, 20, 21] |
| 17 | no | A | 0.123848 | 0 | n/a | no | [8, 10] | [] |
| 18 | no | A | 0.128508 | 0 | n/a | no | [8, 10, 20] | [20] |
| 19 | no | A | 0.166549 | 0 | n/a | yes | [2, 9, 10, 21] | [9, 21] |
| 20 | no | A | 0.126222 | 0 | n/a | no | [5, 6, 9, 10, 12] | [5, 9] |
| 21 | no | A | 0.125624 | 0 | n/a | no | [9, 10] | [9] |
| 22 | no | B | 0.278358 | 0 | n/a | no | [9, 10] | [9] |
| 23 | no | B | 0.27603 | 0 | n/a | no | [9, 10] | [9] |
| 24 | no | A | 0.123305 | 0 | n/a | no | [9, 10] | [9] |
| 25 | no | B | 0.277253 | 0 | n/a | no | [9, 10] | [9] |
| 26 | no | B | 0.280117 | 0 | n/a | no | [0, 2, 9, 10] | [9] |
| 27 | no | A | 0.125556 | 0 | n/a | no | [0, 2, 9, 10] | [9] |
| 28 | no | A | 0.127575 | 0 | n/a | no | [5, 6, 9, 10, 12] | [5, 9] |
| 29 | no | B | 0.277637 | 0 | n/a | no | [5, 9, 10] | [5, 9] |
| 30 | no | B | 0.279012 | 0 | n/a | no | [9, 10] | [9] |
| 31 | no | A | 0.123697 | 0 | n/a | no | [9, 10] | [9] |
| 32 | no | A | 0.125244 | 0 | n/a | no | [9, 10] | [9] |
| 33 | no | A | 0.127387 | 0 | n/a | no | [5, 9, 10, 16, 21, 22] | [5, 9, 16, 21, 22] |
| 34 | no | B | 0.281433 | 0 | n/a | no | [9, 10, 21] | [9, 21] |
| 35 | no | A | 0.134402 | 0 | n/a | yes | [2, 5, 6, 9, 10] | [5, 9] |
| 36 | no | A | 0.198412 | 0 | n/a | yes | [2, 5, 9, 10, 16, 21] | [5, 9, 16, 21] |
| 37 | no | A | 0.119933 | 0 | n/a | no | [9, 10] | [9] |
| 38 | no | B | 0.276535 | 0 | n/a | no | [9, 10] | [9] |
| 39 | no | A | 0.12325 | 0 | n/a | no | [0, 2, 9, 10, 21] | [9, 21] |
| 40 | no | A | 0.122923 | 0 | n/a | no | [9, 10, 21] | [9, 21] |
| 41 | no | A | 0.125678 | 0 | n/a | no | [6, 9, 10] | [9] |
| 42 | no | A | 0.125626 | 0 | n/a | no | [9, 10] | [9] |
| 43 | no | A | 0.125406 | 0 | n/a | no | [2, 9, 10, 16] | [9, 16] |
| 44 | no | A | 0.123328 | 0 | n/a | no | [8, 10, 22] | [22] |
| 45 | no | B | 0.278272 | 0 | n/a | no | [8, 10, 22] | [22] |
| 46 | no | B | 0.277339 | 0 | n/a | no | [8, 10, 12] | [] |
| 47 | no | B | 0.2804 | 0 | n/a | no | [6, 8, 10] | [] |
| 48 | no | B | 0.275151 | 0 | n/a | no | [8, 10] | [] |
| 49 | no | B | 0.277782 | 0 | n/a | no | [6, 8, 10] | [] |
| 50 | no | B | 0.294694 | 0 | n/a | yes | [0, 6, 8, 10, 14, 16, 22] | [16, 22] |
| 51 | no | A | 0.122656 | 0 | n/a | no | [8, 10] | [] |
| 52 | no | B | 0.277102 | 0 | n/a | no | [6, 8, 10, 22] | [22] |
| 53 | no | B | 0.271841 | 0 | n/a | yes | [8, 10] | [] |
| 54 | no | B | 0.275421 | 0 | n/a | no | [8, 10, 22] | [22] |
| 55 | no | A | 0.123131 | 0 | n/a | no | [6, 8, 10] | [] |
| 56 | no | B | 0.276374 | 0 | n/a | no | [8, 10] | [] |
| 57 | no | A | 0.122005 | 0 | n/a | no | [0, 2, 8, 10, 16, 17, 22, 23] | [16, 17, 22, 23] |
| 58 | no | A | 0.126154 | 0 | n/a | no | [8, 10] | [] |
| 59 | no | B | 0.283633 | 0 | n/a | no | [8, 10, 22] | [22] |
| 60 | no | B | 0.280369 | 0 | n/a | no | [6, 8, 10] | [] |
| 61 | no | A | 0.123045 | 0 | n/a | no | [0, 6, 8, 10] | [] |
| 62 | no | A | 0.127318 | 0 | n/a | no | [8, 10] | [] |
| 63 | no | B | 0.277868 | 0 | n/a | no | [8, 10, 22] | [22] |
| 64 | no | B | 0.280271 | 0 | n/a | no | [8, 10, 22] | [22] |
| 65 | no | B | 0.282509 | 0 | n/a | no | [8, 10] | [] |

### unpinned

| # | warmup | arm | wall_s | exit | signal | outlier | busy_cpus | outside pinned set |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | yes | B | 0.274394 | 0 | n/a | n/a | [6, 8, 10] | None |
| 1 | yes | A | 0.121918 | 0 | n/a | n/a | [8, 10] | None |
| 2 | yes | A | 0.127258 | 0 | n/a | n/a | [6, 8, 10, 22] | None |
| 3 | yes | A | 0.12796 | 0 | n/a | n/a | [6, 8, 10, 12, 14, 22] | None |
| 4 | yes | B | 0.279844 | 0 | n/a | n/a | [0, 7, 8, 11, 12, 14, 16, 23] | None |
| 5 | yes | B | 0.271021 | 0 | n/a | n/a | [1, 7, 8, 11, 12, 14, 16] | None |
| 6 | no | A | 0.120907 | 0 | n/a | no | [7, 8, 11, 16, 23] | None |
| 7 | no | B | 0.274203 | 0 | n/a | no | [1, 7, 8, 11, 12, 16, 20, 23] | None |
| 8 | no | B | 0.28011 | 0 | n/a | no | [7, 8, 11, 12, 16, 17, 20, 23] | None |
| 9 | no | A | 0.121972 | 0 | n/a | no | [8, 16, 17, 18, 20, 23] | None |
| 10 | no | B | 0.272239 | 0 | n/a | no | [7, 8, 11] | None |
| 11 | no | A | 0.120011 | 0 | n/a | no | [8, 11, 12, 14] | None |
| 12 | no | B | 0.280593 | 0 | n/a | no | [1, 7, 8, 11, 23] | None |
| 13 | no | B | 0.278311 | 0 | n/a | no | [7, 8, 11, 16, 20, 23] | None |
| 14 | no | B | 0.280142 | 0 | n/a | no | [1, 7, 8, 11, 16, 23] | None |
| 15 | no | B | 0.279533 | 0 | n/a | no | [7, 8, 11, 14, 16, 17, 20, 23] | None |
| 16 | no | A | 0.120729 | 0 | n/a | no | [7, 8, 14, 16, 20, 23] | None |
| 17 | no | A | 0.119501 | 0 | n/a | no | [8, 11, 16, 23] | None |
| 18 | no | A | 0.124422 | 0 | n/a | no | [0, 2, 4, 7, 8, 11, 16, 17, 18, 19, 20, 21, 22, 23] | None |
| 19 | no | A | 0.121946 | 0 | n/a | no | [2, 8, 11, 16, 17, 18, 19, 20, 21, 22, 23] | None |
| 20 | no | A | 0.123891 | 0 | n/a | no | [0, 2, 8, 11, 16, 17, 18, 19, 20, 21, 22, 23] | None |
| 21 | no | A | 0.124294 | 0 | n/a | no | [0, 2, 4, 7, 8, 11, 16, 17, 18, 19, 20, 21, 22, 23] | None |
| 22 | no | B | 0.278101 | 0 | n/a | no | [7, 8, 11, 16, 17, 18, 20, 23] | None |
| 23 | no | B | 0.278783 | 0 | n/a | no | [8, 11, 16, 17, 23] | None |
| 24 | no | A | 0.122177 | 0 | n/a | no | [7, 8, 11, 16, 20, 23] | None |
| 25 | no | B | 0.275876 | 0 | n/a | no | [1, 7, 8, 11, 16, 23] | None |
| 26 | no | B | 0.275192 | 0 | n/a | no | [1, 8, 11, 12, 16, 17, 18, 19, 20, 23] | None |
| 27 | no | A | 0.120775 | 0 | n/a | no | [8, 11] | None |
| 28 | no | A | 0.121283 | 0 | n/a | no | [7, 8, 10, 11] | None |
| 29 | no | B | 0.28349 | 0 | n/a | no | [8, 10, 14, 16, 20] | None |
| 30 | no | B | 0.280862 | 0 | n/a | no | [8, 10, 16, 17, 20] | None |
| 31 | no | A | 0.121892 | 0 | n/a | no | [8, 10] | None |
| 32 | no | A | 0.121457 | 0 | n/a | no | [8, 10, 12, 14] | None |
| 33 | no | A | 0.124688 | 0 | n/a | no | [8, 10] | None |
| 34 | no | B | 0.282864 | 0 | n/a | no | [1, 8, 10] | None |
| 35 | no | A | 0.121921 | 0 | n/a | no | [8, 10, 12, 14] | None |
| 36 | no | A | 0.121442 | 0 | n/a | no | [8, 10, 16] | None |
| 37 | no | A | 0.123752 | 0 | n/a | no | [8, 10] | None |
| 38 | no | B | 0.279487 | 0 | n/a | no | [8, 10] | None |
| 39 | no | A | 0.121639 | 0 | n/a | no | [8, 10, 12] | None |
| 40 | no | A | 0.121831 | 0 | n/a | no | [8, 10] | None |
| 41 | no | A | 0.121294 | 0 | n/a | no | [8, 10] | None |
| 42 | no | A | 0.124654 | 0 | n/a | no | [8, 10, 12, 16] | None |
| 43 | no | A | 0.123094 | 0 | n/a | no | [8, 10] | None |
| 44 | no | A | 0.125498 | 0 | n/a | no | [8, 10, 12] | None |
| 45 | no | B | 0.279095 | 0 | n/a | no | [8, 10] | None |
| 46 | no | B | 0.27444 | 0 | n/a | no | [8, 10] | None |
| 47 | no | B | 0.275618 | 0 | n/a | no | [8, 10, 14] | None |
| 48 | no | B | 0.276519 | 0 | n/a | no | [8, 10, 12, 16] | None |
| 49 | no | B | 0.277506 | 0 | n/a | no | [8, 10, 12] | None |
| 50 | no | B | 0.277236 | 0 | n/a | no | [8, 10] | None |
| 51 | no | A | 0.124262 | 0 | n/a | no | [8, 10] | None |
| 52 | no | B | 0.280361 | 0 | n/a | no | [8, 10, 12] | None |
| 53 | no | B | 0.277581 | 0 | n/a | no | [8, 10] | None |
| 54 | no | B | 0.278031 | 0 | n/a | no | [9, 10, 17] | None |
| 55 | no | A | 0.12451 | 0 | n/a | no | [0, 9, 10, 13, 14, 18, 20] | None |
| 56 | no | B | 0.27653 | 0 | n/a | no | [9, 10] | None |
| 57 | no | A | 0.122402 | 0 | n/a | no | [9, 10, 13] | None |
| 58 | no | A | 0.121109 | 0 | n/a | no | [9, 10] | None |
| 59 | no | B | 0.273626 | 0 | n/a | no | [9, 10, 13] | None |
| 60 | no | B | 0.276188 | 0 | n/a | no | [9, 10] | None |
| 61 | no | A | 0.122885 | 0 | n/a | no | [9, 10, 13, 14] | None |
| 62 | no | A | 0.122347 | 0 | n/a | no | [9, 10] | None |
| 63 | no | B | 0.280795 | 0 | n/a | no | [9, 10] | None |
| 64 | no | B | 0.272746 | 0 | n/a | no | [9, 10, 13, 14, 20] | None |
| 65 | no | B | 0.279277 | 0 | n/a | no | [9, 10, 13] | None |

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
