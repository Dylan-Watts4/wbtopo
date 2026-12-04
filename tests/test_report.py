import pytest

from wbbench.report import LIMITATIONS, build_comparison, render_markdown


def _mode(name: str, ratio: float, lo: float, hi: float, *, n: int = 30) -> dict:
    width = hi - lo
    med_a = 1.0
    med_b = ratio
    return {
        "mode": name,
        "error": None,
        "runs": [],
        "stats": {
            "A": {"median": med_a, "n": n},
            "B": {"median": med_b, "n": n},
            "ratio": {
                "estimate": ratio,
                "lo": lo,
                "hi": hi,
                "width": width,
                "width_relative": width / ratio,
                "excludes_one": hi < 1 or lo > 1,
            },
            "speedup_B": (med_a - med_b) / med_a,
            "verdict_eligible": n >= 30,
            "significant": (hi < 1 or lo > 1) if n >= 30 else None,
        },
    }


def test_limitations_name_the_load_bearing_caveats():
    text = "\n".join(LIMITATIONS)
    assert "system-wide" in text
    assert "never removed" in text
    assert "base clock" in text
    assert "10,000" in text
    assert "not a CPU reservation" in text
    assert "approximate" in text


def test_conclusion_table_does_not_invent_a_missing_mode():
    comp = build_comparison(
        [
            _mode("unpinned", 0.9, 0.7, 1.3),
            _mode("cpus:0", 0.8, 0.79, 0.81),
        ]
    )
    by = {row["mode"]: row for row in comp["rows"]}
    assert by["p"]["status"] == "not run"
    assert by["e"]["status"] == "not run"
    assert by["unpinned"]["status"] == "run"
    assert comp["unpinned_over_p_ci_width"] is None
    assert comp["p_vs_e_differ_in_sign_or_significance"] is None
    assert comp["within_session_success_condition"] == "not applicable"


def test_width_ratio_and_sign_difference_are_explicit():
    comp = build_comparison(
        [
            _mode("p", 0.8, 0.78, 0.82),
            _mode("e", 1.1, 0.9, 1.3),
            _mode("unpinned", 0.85, 0.4, 1.4),
        ]
    )
    assert comp["p_vs_e_differ_in_sign_or_significance"] is True
    # unpinned width 1.0, p width 0.04
    assert comp["unpinned_over_p_ci_width"] == pytest.approx(25.0)
    assert comp["within_session_success_condition"] == "met"


def test_markdown_lists_every_run_and_the_limitations():
    mode = _mode("unpinned", 1.2, 1.1, 1.4, n=2)
    mode["stats"]["verdict_eligible"] = False
    mode["stats"]["significant"] = None
    mode["runs"] = [
        {
            "sequence_index": 0,
            "warmup": True,
            "arm": "A",
            "wall_sec": 0.01,
            "exit_code": 0,
            "signal": None,
            "outlier": None,
            "telemetry": {"busy_cpus": [], "busy_outside_pinned_set": None},
        },
        {
            "sequence_index": 1,
            "warmup": False,
            "arm": "B",
            "wall_sec": 0.5,
            "exit_code": 0,
            "signal": None,
            "outlier": True,
            "telemetry": {"busy_cpus": [0], "busy_outside_pinned_set": None},
        },
    ]
    comp = build_comparison([mode])
    doc = {
        "commands": {"a": "true", "b": "true"},
        "protocol": {"runs_per_arm": 2, "warmups_per_arm": 1, "verdict_eligible": False, "order_seed": 1},
        "environment": {
            "timestamp": "2026-11-21T00:00:00+00:00",
            "git": {"sha": "abc", "dirty": False},
            "os": {"platform": "test", "release": "test"},
            "cpu_model": {"proc_cpuinfo_model_name": "test", "platform_processor": "test"},
            "cpu_counts": {"psutil_logical": 1, "psutil_physical": 1},
            "python": {"version": "3.12.0"},
            "numpy_version": "0",
            "psutil_version": "0",
            "power": {"available": False},
            "ac_power": {"power_plugged": None, "available": False},
            "load_before_runs": {"loadavg_1_5_15": None, "cpu_percent_interval_sec": 0.1, "cpu_percent_mean": None},
        },
        "topology": {
            "source": "test",
            "probe_verdict": None,
            "hybrid_visible": False,
            "hybrid_reason": "not visible",
            "p_cpus": [],
            "e_cpus": [],
            "p1_cpus": None,
            "p1_method": None,
            "p1_approximate": None,
            "p1_reason": "none",
            "summary_mismatch": [],
            "notes": [],
            "cpus": [],
        },
        "modes": [mode],
        "comparison": comp,
        "limitations": list(LIMITATIONS),
    }
    text = render_markdown(doc)
    assert "Does the conclusion hold per core type?" in text
    assert "0.5" in text
    assert "0.01" in text
    assert "not a verdict" in text
    assert "system-wide" in text
    assert "base clock" in text
    assert "not run" in text
