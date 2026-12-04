"""Unit tests for the JIT case-study analyser. Fixtures are synthetic."""

import json
from pathlib import Path

import pytest

from case_studies.py315_jit.analyse import (
    N_RESAMPLES,
    analyse_fixture_dir,
    analyse_hyperfine,
    analyse_pyperf,
    analyse_sessions,
    analyse_wbbench,
    bootstrap_speedup_difference_ci,
    combine,
    main,
    reproduction,
)
from case_studies.py315_jit.analyse import _attach_speedup_ci
from wbbench.stats import bootstrap_ratio_ci

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "case_studies" / "py315_jit" / "fixtures"


def _report(a, b, *, seed=1, mode="p", extra_modes=None, exit_code=0):
    def runs(arm, values):
        rows = [{
            "arm": arm,
            "warmup": True,
            "wall_sec": 999.0,
            "included_in_stats": False,
            "peak_mem_bytes": 1,
            "peak_mem_source": "windows_peak_working_set",
            "exit_code": 0,
            "signal": None,
        }]
        for value in values:
            rows.append({
                "arm": arm,
                "warmup": False,
                "wall_sec": value,
                "included_in_stats": True,
                "peak_mem_bytes": 4096 if arm == "A" else 8192,
                "peak_mem_source": "windows_peak_working_set",
                "exit_code": exit_code,
                "signal": None,
            })
        return rows

    modes = [{"mode": mode, "error": None, "runs": runs("A", a) + runs("B", b)}]
    for extra in extra_modes or []:
        modes.append(extra)
    return {
        "protocol": {"bootstrap_seed": seed},
        "env_overrides": {"a": {"PYTHON_JIT": "0"}, "b": {"PYTHON_JIT": "1"}},
        "modes": modes,
    }


def test_ratio_ci_is_wbbench_bootstrap_not_a_second_implementation():
    doc = _report([1.0, 1.2, 1.1] * 10, [0.8, 0.9, 0.7] * 10, seed=7)
    analysis = analyse_wbbench(doc)
    block = analysis["modes"][0]
    direct = bootstrap_ratio_ci([1.0, 1.2, 1.1] * 10, [0.8, 0.9, 0.7] * 10, seed=7)
    assert block["ratio"] == direct
    assert block["ratio"]["n_resamples"] == N_RESAMPLES == 10_000
    assert block["ratio"]["percentiles"] == [2.5, 97.5]
    assert block["ratio"]["generator"] == "numpy.random.PCG64"
    assert block["ratio"]["percentile_method"] == "linear"
    # The warmup of 999s would move the median if it were included.
    assert block["ratio"]["median_a"] == direct["median_a"]
    assert block["ratio"]["median_a"] < 2


def test_warmup_and_p1_do_not_decide_clause1_or_peak_median():
    noisy_a = [1.0 + (i % 3) * 0.05 for i in range(30)]
    noisy_b = [2.0 + (i % 3) * 0.05 for i in range(30)]
    p1 = {
        "mode": "p1",
        "error": None,
        "runs": [
            {"arm": "A", "warmup": False, "wall_sec": 1.0, "included_in_stats": True,
             "peak_mem_bytes": 10, "peak_mem_source": "windows_peak_working_set", "exit_code": 0, "signal": None},
            {"arm": "B", "warmup": False, "wall_sec": 100.0, "included_in_stats": True,
             "peak_mem_bytes": 10, "peak_mem_source": "windows_peak_working_set", "exit_code": 0, "signal": None},
        ],
    }
    # p and e disagree; unpinned matches p. p1 is the opposite story and is short.
    doc = _report([1.0] * 30, [0.5] * 30, mode="p")
    doc["modes"].append({
        "mode": "e",
        "error": None,
        "runs": _report([1.0] * 30, [1.0] * 30)["modes"][0]["runs"],
    })
    doc["modes"].append({
        "mode": "unpinned",
        "error": None,
        "runs": _report(noisy_a, noisy_b)["modes"][0]["runs"],
    })
    doc["modes"].append(p1)
    analysis = analyse_wbbench(doc)
    assert analysis["clauses"]["clause1_met"] is True
    assert analysis["clauses"]["p_vs_e_sign_differs"] is True
    assert analysis["clauses"]["p1_not_used"] is True
    assert analysis["peak_mem_medians"]["p"]["A"]["median_bytes"] == 4096
    assert analysis["peak_mem_medians"]["p"]["A"]["null_runs"] == 0
    assert analysis["peak_mem_medians"]["p"]["A"]["sources"] == ["windows_peak_working_set"]


def test_null_peak_is_counted_and_not_filled_in():
    doc = _report([1.0] * 30, [1.0] * 30)
    doc["modes"][0]["runs"][1]["peak_mem_bytes"] = None
    analysis = analyse_wbbench(doc)
    peak = analysis["peak_mem_medians"]["p"]["A"]
    assert peak["null_runs"] == 1
    assert peak["n"] == 29
    assert peak["median_bytes"] == 4096


def test_fewer_than_30_runs_is_not_a_verdict():
    doc = _report([1.0] * 5, [2.0] * 5)
    doc["modes"].append(_report([1.0] * 5, [2.0] * 5, mode="e")["modes"][0])
    doc["modes"].append(_report([1.0] * 5, [2.0] * 5, mode="unpinned")["modes"][0])
    analysis = analyse_wbbench(doc)
    assert analysis["clauses"]["verdict_eligible"] is False
    assert analysis["clauses"]["clause1_met"] is None
    assert analysis["modes"][0]["ratio"]["estimate"] == 2.0


def test_nonzero_exit_is_not_a_clean_verdict():
    doc = _report([1.0] * 30, [0.5] * 30, exit_code=1)
    doc["modes"].append(_report([1.0] * 30, [1.0] * 30, mode="e")["modes"][0])
    doc["modes"].append(_report([1.0] * 30, [0.5] * 30, mode="unpinned")["modes"][0])
    analysis = analyse_wbbench(doc)
    assert analysis["clean"] is False
    assert analysis["clauses"]["clause1_met"] is None


def test_seed_mismatch_is_refused():
    doc = _report([1.0] * 3, [1.0] * 3, seed=4)
    with pytest.raises(ValueError, match="bootstrap_seed"):
        analyse_wbbench(doc, seed=5)


def test_speedup_difference_ci_is_supplementary_and_uses_the_same_percentile_rule():
    ci = bootstrap_speedup_difference_ci([1.0] * 30, [0.8] * 30, [1.0] * 30, [1.0] * 30, seed=1)
    assert ci["verdict_input"] is False
    assert ci["role"] == "supplementary"
    assert ci["estimate"] == pytest.approx(0.2)
    assert ci["lo"] == pytest.approx(0.2)
    assert ci["hi"] == pytest.approx(0.2)
    assert ci["contains_0"] is False
    assert ci["entirely_inside_pm_0_02"] is False
    assert ci["n_resamples"] == 10_000
    assert ci["percentiles"] == [2.5, 97.5]
    assert ci["generator"] == "numpy.random.PCG64"
    again = bootstrap_speedup_difference_ci([1.0] * 30, [0.8] * 30, [1.0] * 30, [1.0] * 30, seed=1)
    assert (again["lo"], again["hi"]) == (ci["lo"], ci["hi"])
    inside = bootstrap_speedup_difference_ci([1.0] * 30, [0.99] * 30, [1.0] * 30, [1.0] * 30, seed=2)
    assert inside["estimate"] == pytest.approx(0.01)
    assert inside["entirely_inside_pm_0_02"] is True
    assert inside["contains_0"] is False


def test_reproduction_threshold_and_the_ban_on_a_fourth_session():
    ok = reproduction([1.0, 1.005, 1.009])
    assert ok["passes"] is True
    assert ok["max_over_min"] == pytest.approx(1.009)
    missed = reproduction([1.0, 1.0, 1.011])
    assert missed["passes"] is False
    assert missed["verdict"] is True
    short = reproduction([1.0, 1.0])
    assert short["passes"] is None
    assert short["verdict"] is False


def test_discarded_session_is_reported_and_not_used_as_a_pass():
    base = analyse_wbbench(_report([1.0] * 30, [1.0] * 30, mode="p"))
    # Give each a mode p median. Three identical valid sessions pass.
    passed = analyse_sessions([base, base, base])
    assert passed["reproduction_p"]["both_arms_pass"] is True
    dropped = analyse_sessions([base, base, base], discarded={2: "preflight failed"})
    assert dropped["n_discarded"] == 1
    assert dropped["discarded"][0]["reason"] == "preflight failed"
    assert dropped["reproduction_p"]["A"]["passes"] is None
    assert dropped["workload_success"] is None


def test_hyperfine_uses_raw_samples_and_python_jit_not_the_summary():
    a = [1.0 + i * 0.001 for i in range(30)]
    b = [1.5 + i * 0.001 for i in range(30)]
    doc = {
        "results": [
            {
                "command": "same",
                "environment": {"PYTHON_JIT": "1"},
                "summary": {"time_wall_clock": {"median": 999}},
                "measurements": [
                    {"time_wall_clock": {"value": v, "unit": "second"}, "exit_code": 0} for v in b
                ],
            },
            {
                "command": "same",
                "environment": {"PYTHON_JIT": "0"},
                "summary": {"time_wall_clock": {"median": 1}},
                "measurements": [
                    {"time_wall_clock": {"value": v, "unit": "second"}, "exit_code": 0,
                     "memory_peak_resident": {"value": 3000, "unit": "byte"}} for v in a
                ],
            },
        ]
    }
    # File order is B then A. Environment, not order and not the lying summary, assigns arms.
    analysis = analyse_hyperfine(doc, seed=3, first_arm="A")
    direct = bootstrap_ratio_ci(a, b, seed=3)
    assert analysis["block"]["ratio"] == direct
    assert analysis["arm_assignment"].startswith("PYTHON_JIT")
    assert analysis["block"]["ratio"]["median_a"] == pytest.approx(float(__import__("numpy").median(a)))
    assert analysis["peak_mem_medians"]["A"]["median_bytes"] == 3000
    assert analysis["peak_mem_medians"]["A"]["source"] == "hyperfine_memory_peak_resident"


def test_hyperfine_legacy_times_and_first_arm():
    doc = {"results": [{"command": "b", "times": [2.0] * 30}, {"command": "a", "times": [1.0] * 30}]}
    analysis = analyse_hyperfine(doc, seed=1, first_arm="B")
    # results[0] is arm B, so median(B)/median(A) is 2/1.
    assert analysis["block"]["ratio"]["estimate"] == pytest.approx(2.0)


def test_pyperf_ignores_warmups_and_records_affinity():
    def bench(values):
        return {"benchmarks": [{"metadata": {"cpu_affinity": None}, "runs": [
            {"warmups": [[1, 999.0]]},
            *[{"values": [v], "warmups": [[1, 999.0]]} for v in values],
        ]}]}

    analysis = analyse_pyperf(bench([1.0] * 30), bench([2.0] * 30), seed=9)
    assert analysis["block"]["ratio"]["estimate"] == 2.0
    assert analysis["block"]["n_a"] == 30
    assert analysis["metadata"]["A"]["cpu_affinity"] is None


def test_comparator_1_25_and_zero_width():
    from case_studies.py315_jit.analyse import _comparator

    ours = {"mode": "unpinned", "verdict_eligible": True, "sign": -1, "significant": True, "ratio": {"width": 0.0}}
    same = {"clean": True, "block": {"verdict_eligible": True, "sign": -1, "significant": True, "ratio": {"width": 0.0}}}
    wider = {"clean": True, "block": {"verdict_eligible": True, "sign": -1, "significant": True, "ratio": {"width": 0.1}}}
    assert _comparator("hyperfine", same, ours)["width_le_1_25_times_ours"] is True
    assert _comparator("hyperfine", wider, ours)["width_le_1_25_times_ours"] is False
    flipped = {"clean": True, "block": {"verdict_eligible": True, "sign": 1, "significant": True, "ratio": {"width": 0.0}}}
    assert _comparator("hyperfine", flipped, ours)["same_conclusion"] is False


def test_sentinel_does_not_change_verdict_inputs():
    doc = _report([1.0] * 30, [0.8] * 30, mode="p")
    doc["modes"].append(_report([1.0] * 30, [1.0] * 30, mode="e")["modes"][0])
    doc["modes"].append(_report([1.0] * 30, [0.9] * 30, mode="unpinned")["modes"][0])
    analysis = analyse_wbbench(doc)
    _attach_speedup_ci(doc, analysis, seed=analysis["seed"])
    sentinel = _report([0.2] * 30, [0.2] * 30, mode="p")
    first = combine(wbbench=analysis, sentinel=None)
    second = combine(wbbench=analysis, sentinel=sentinel)
    assert first["verdict_inputs"] == second["verdict_inputs"]
    assert second["supplementary"]["sentinel_normalised"]["value"] is None
    assert second["supplementary"]["sentinel_normalised"]["verdict_input"] is False
    assert second["supplementary"]["speedup_difference_ci"]["verdict_input"] is False
    blob = json.dumps(second["verdict_inputs"])
    assert "speedup_difference_ci" not in blob
    assert "sentinel_normalised" not in blob


def test_fixtures_run_end_to_end_and_are_not_a_measurement():
    doc = analyse_fixture_dir(FIXTURES)
    assert doc["measured_result"] is False
    assert doc["verdict_inputs"]["clause1"]["clause1_met"] is True
    assert doc["verdict_inputs"]["clause1"]["p_vs_e_significance_differs"] is True
    # p1 in the fixture is a large slowdown and must not be the clause.
    assert doc["verdict_inputs"]["clause1"]["speedup_p"] == pytest.approx(0.2)
    assert doc["sessions"]["reproduction_p"]["both_arms_pass"] is True
    assert doc["sessions"]["workload_success"] is True
    assert doc["verdict_inputs"]["kill_shape_for_this_workload"] is False
    assert doc["verdict_inputs"]["comparators"]["hyperfine_vs_unpinned"]["width_le_1_25_times_ours"] is True
    assert doc["verdict_inputs"]["comparators"]["hyperfine_vs_unpinned"]["same_conclusion"] is True
    assert doc["verdict_inputs"]["comparators_disagree"] is False
    assert doc["reported_not_verdict"]["peak_mem_medians"]["p"]["A"]["median_bytes"] == 4096
    assert doc["reported_not_verdict"]["peak_mem_medians"]["p"]["A"]["null_runs"] == 1
    assert doc["supplementary"]["sentinel"]["verdict_input"] is False
    assert doc["wbbench"]["modes"][0]["ratio"]["n_resamples"] == 10_000
    rc = main(["fixtures"])
    assert rc == 0


def test_cli_sessions_require_three(capsys):
    path = FIXTURES / "wbbench_session1.json"
    rc = main(["sessions", "--session", str(path), "--session", str(path)])
    assert rc == 1
    assert "exactly 3" in capsys.readouterr().err
