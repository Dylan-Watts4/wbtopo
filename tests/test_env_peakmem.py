"""Env overrides and peak-memory readings.

Windows peak-working-set tests mock ctypes. They do not run a Windows process.
"""

import json
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from wbbench import runner
from wbbench.cli import _parser, main
from wbbench.runner import (
    _peak_mem_from_rusage,
    _peak_mem_windows,
    _record_peak_mem,
    _stats_for,
    child_env,
    execute_command,
    parse_env_overrides,
)
from wbbench.stats import peak_mem_median

ROOT = Path(__file__).resolve().parents[1]
MICRO = ROOT / "results" / "2026-11-21_hp-microserver-gen10_linux.json"


def _source_for_this_platform() -> str:
    if sys.platform.startswith("linux"):
        return "linux_ru_maxrss"
    if sys.platform == "darwin":
        return "macos_ru_maxrss"
    raise AssertionError(f"no peak-memory source defined for {sys.platform}")


def test_parse_env_overrides_repeat_equals_and_empty_value():
    parsed = parse_env_overrides(["SHARED=stale", "ONLY_A=aaa", "SHARED=from-a=z", "EMPTY="])
    assert parsed == {"SHARED": "from-a=z", "ONLY_A": "aaa", "EMPTY": ""}
    assert list(parsed) == ["SHARED", "ONLY_A", "EMPTY"]
    assert parse_env_overrides(None) == {}
    assert parse_env_overrides([]) == {}


@pytest.mark.parametrize("bad", ["NOEQUALS", "=novalue", "", "   "])
def test_parse_env_overrides_rejects_bad_format(bad):
    with pytest.raises(ValueError, match="KEY=VALUE"):
        parse_env_overrides([bad])


def test_parser_appends_env_flags():
    args = _parser().parse_args(
        [
            "run",
            "--a",
            "a",
            "--b",
            "b",
            "--modes",
            "unpinned",
            "--out",
            "out",
            "--env-a",
            "A=1",
            "--env-a",
            "B=x=y",
            "--env-b",
            "C=",
        ]
    )
    assert args.env_a == ["A=1", "B=x=y"]
    assert args.env_b == ["C="]


@pytest.mark.parametrize("flag", ["--env-a", "--env-b"])
@pytest.mark.parametrize("bad", ["NOEQUALS", "=novalue", ""])
def test_cli_rejects_bad_env_before_a_run(tmp_path, capsys, flag, bad):
    out = tmp_path / "out"
    rc = main(
        [
            "run",
            "--a",
            "python3 -c pass",
            "--b",
            "python3 -c pass",
            "--modes",
            "unpinned",
            "--runs",
            "1",
            "--warmup",
            "0",
            "--out",
            str(out),
            "--topo-json",
            str(MICRO),
            flag,
            bad,
        ]
    )
    err = capsys.readouterr().err
    assert rc == 2
    assert flag in err
    assert "KEY=VALUE" in err
    assert not out.exists()


def test_child_env_is_a_fresh_copy():
    env_a = child_env({"ONLY_A": "aaa"})
    env_b = child_env({"ONLY_B": "bbb"})
    assert child_env({}) is None
    assert env_a is not None and env_b is not None
    assert env_a is not os_environ()
    assert env_b is not os_environ()
    assert env_a is not env_b
    assert env_a["ONLY_A"] == "aaa"
    assert "ONLY_B" not in env_a
    assert env_b["ONLY_B"] == "bbb"
    assert "ONLY_A" not in env_b


def os_environ():
    import os

    return os.environ


def test_real_child_prints_only_its_arm(monkeypatch, capfd):
    import os

    monkeypatch.delenv("ONLY_A", raising=False)
    monkeypatch.delenv("ONLY_B", raising=False)
    monkeypatch.setenv("WBENCH_PARENT_KEEP", "kept")
    script = (
        "import os; print(os.environ.get('ONLY_A', 'missing'), "
        "os.environ.get('ONLY_B', 'missing'), os.environ['WBENCH_PARENT_KEEP'])"
    )
    argv = [sys.executable, "-c", script]
    execute_command(argv, "a", env=child_env({"ONLY_A": "aaa"}))
    execute_command(argv, "b", env=child_env({"ONLY_B": "bbb"}))
    out = capfd.readouterr().out
    assert "aaa missing kept" in out
    assert "missing bbb kept" in out
    assert "ONLY_A" not in os.environ
    assert "ONLY_B" not in os.environ
    assert os.environ["WBENCH_PARENT_KEEP"] == "kept"


def test_no_override_omits_env_and_records_positive_peak(monkeypatch):
    import subprocess

    real = subprocess.Popen
    seen = {}

    def spy(argv, *args, **kwargs):
        seen["env_passed"] = "env" in kwargs
        return real(argv, *args, **kwargs)

    monkeypatch.setattr(runner.subprocess, "Popen", spy)
    result = execute_command([sys.executable, "-c", "pass"], "pass", env=None)
    assert seen["env_passed"] is False
    assert result["exit_code"] == 0
    assert isinstance(result["peak_mem_bytes"], int)
    assert result["peak_mem_bytes"] > 0
    assert result["peak_mem_source"] == _source_for_this_platform()
    assert result["peak_mem_error"] is None
    if sys.platform.startswith("linux"):
        assert result["peak_mem_bytes"] % 1024 == 0


def test_campaign_env_does_not_leak_and_report_records_it(tmp_path, monkeypatch, capfd):
    import os
    import subprocess

    monkeypatch.setenv("WBENCH_PARENT_KEEP", "kept")
    monkeypatch.delenv("ONLY_A", raising=False)
    monkeypatch.delenv("SHARED", raising=False)
    real = subprocess.Popen
    launches = []

    def spy(argv, *args, **kwargs):
        launches.append({"argv": list(argv), "env_passed": "env" in kwargs, "env": kwargs.get("env")})
        return real(argv, *args, **kwargs)

    monkeypatch.setattr(runner.subprocess, "Popen", spy)
    script = (
        "import os; "
        "print('ONLY_A=' + os.environ.get('ONLY_A', 'missing')); "
        "print('SHARED=' + os.environ.get('SHARED', 'missing')); "
        "print('PARENT=' + os.environ.get('WBENCH_PARENT_KEEP', 'missing'))"
    )
    command = sys.executable + " -c " + shlex.quote(script)
    out = tmp_path / "out"
    rc = main(
        [
            "run",
            "--a",
            command,
            "--b",
            command,
            "--env-a",
            "SHARED=stale",
            "--env-a",
            "ONLY_A=aaa",
            "--env-a",
            "SHARED=from-a=z",
            "--modes",
            "unpinned",
            "--runs",
            "1",
            "--warmup",
            "0",
            "--seed",
            "1",
            "--out",
            str(out),
            "--topo-json",
            str(MICRO),
        ]
    )
    assert rc == 0
    printed = capfd.readouterr().out
    assert printed.count("ONLY_A=aaa") == 1
    assert printed.count("ONLY_A=missing") == 1
    assert printed.count("SHARED=from-a=z") == 1
    assert printed.count("SHARED=missing") == 1
    assert printed.count("PARENT=kept") == 2
    assert os.environ["WBENCH_PARENT_KEEP"] == "kept"
    assert "ONLY_A" not in os.environ
    assert "SHARED" not in os.environ

    children = [item for item in launches if item["argv"] and item["argv"][0] == sys.executable]
    assert len(children) == 2
    passed = [item for item in children if item["env_passed"]]
    omitted = [item for item in children if not item["env_passed"]]
    assert len(passed) == 1 and len(omitted) == 1
    assert passed[0]["env"] is not os.environ
    assert passed[0]["env"]["ONLY_A"] == "aaa"
    assert passed[0]["env"]["SHARED"] == "from-a=z"
    assert passed[0]["env"]["WBENCH_PARENT_KEEP"] == "kept"
    passed[0]["env"]["ONLY_A"] = "mutated"
    assert "ONLY_A" not in os.environ

    doc = json.loads((out / "report.json").read_text(encoding="utf-8"))
    md = (out / "report.md").read_text(encoding="utf-8")
    assert doc["env_overrides"] == {"a": {"SHARED": "from-a=z", "ONLY_A": "aaa"}, "b": {}}
    assert "from-a=z" in md
    assert "env_overrides" in md
    for field in (
        "peak_mem_bytes",
        "peak_mem_median_bytes",
        "peak_mem_null_runs",
        "peak_mem_source",
        "peak_mem_error",
    ):
        assert field in md
    stats = doc["modes"][0]["stats"]
    assert stats["verdict_eligible"] is False
    assert stats["significant"] is None
    assert doc["protocol"]["bootstrap_resamples"] == 10000
    assert "ratio" in stats
    by_arm = {}
    for run in doc["modes"][0]["runs"]:
        assert isinstance(run["peak_mem_bytes"], int) and run["peak_mem_bytes"] > 0
        assert run["peak_mem_source"] == _source_for_this_platform()
        assert run["peak_mem_error"] is None
        if sys.platform.startswith("linux"):
            assert run["peak_mem_bytes"] % 1024 == 0
        by_arm[run["arm"]] = run["peak_mem_bytes"]
        assert str(run["peak_mem_bytes"]) in md
    for arm in ("A", "B"):
        assert stats[arm]["peak_mem_null_runs"] == 0
        assert stats[arm]["peak_mem_n"] == 1
        assert stats[arm]["peak_mem_median_bytes"] == by_arm[arm]
        assert str(stats[arm]["peak_mem_median_bytes"]) in md


def test_peak_mem_failure_stores_null_and_does_not_fail_the_run(monkeypatch):
    def boom(_rusage):
        raise OSError("mocked failure")

    monkeypatch.setattr(runner, "_peak_mem_from_rusage", boom)
    result = execute_command([sys.executable, "-c", "pass"], "pass")
    assert result["exit_code"] == 0
    assert result["wall_sec"] is not None and result["wall_sec"] >= 0
    assert result["peak_mem_bytes"] is None
    assert result["peak_mem_source"] is None
    assert "mocked failure" in result["peak_mem_error"]


def test_peak_mem_is_read_after_the_clock_stops(monkeypatch):
    order = []
    real_ns = runner.time.perf_counter_ns

    def clock():
        order.append("clock")
        return real_ns()

    def peak(_proc, _reaped):
        order.append("peak")
        return {
            "peak_mem_bytes": 2048,
            "peak_mem_source": "linux_ru_maxrss",
            "peak_mem_error": None,
        }

    monkeypatch.setattr(runner.time, "perf_counter_ns", clock)
    monkeypatch.setattr(runner, "_record_peak_mem", peak)
    result = execute_command([sys.executable, "-c", "pass"], "pass")
    assert order == ["clock", "clock", "peak"]
    assert result["peak_mem_bytes"] == 2048
    assert result["wall_sec"] >= 0


def test_linux_ru_maxrss_converts_kib_to_bytes(monkeypatch):
    monkeypatch.setattr(runner.sys, "platform", "linux")
    result = _peak_mem_from_rusage(SimpleNamespace(ru_maxrss=12))
    assert result == {
        "peak_mem_bytes": 12 * 1024,
        "peak_mem_source": "linux_ru_maxrss",
        "peak_mem_error": None,
    }


def test_macos_ru_maxrss_is_already_bytes(monkeypatch):
    monkeypatch.setattr(runner.sys, "platform", "darwin")
    result = _peak_mem_from_rusage(SimpleNamespace(ru_maxrss=12))
    assert result == {
        "peak_mem_bytes": 12,
        "peak_mem_source": "macos_ru_maxrss",
        "peak_mem_error": None,
    }


def test_unknown_platform_does_not_invent_bytes(monkeypatch):
    monkeypatch.setattr(runner.sys, "platform", "freebsd")
    result = _peak_mem_from_rusage(SimpleNamespace(ru_maxrss=12))
    assert result["peak_mem_bytes"] is None
    assert result["peak_mem_source"] is None
    assert "12" in result["peak_mem_error"]
    assert "freebsd" in result["peak_mem_error"]
    assert "not converted" in result["peak_mem_error"]


def test_missing_rusage_is_null():
    result = _peak_mem_from_rusage(SimpleNamespace())
    assert result["peak_mem_bytes"] is None
    assert result["peak_mem_error"]


def test_windows_reader_does_not_invent_a_value_without_windll():
    import ctypes

    if getattr(ctypes, "WinDLL", None) is not None:
        pytest.skip("ctypes.WinDLL exists; this guard is the non-Windows path")
    result = _peak_mem_windows(1)
    assert result["peak_mem_bytes"] is None
    assert result["peak_mem_source"] == "windows_peak_working_set"
    assert "WinDLL" in result["peak_mem_error"]


def _install_fake_psapi(monkeypatch, call, last_error=0):
    import ctypes

    def fake_windll(name, use_last_error=False):
        assert name == "psapi"
        assert use_last_error is True

        def get_process_memory_info(handle, ptr, cb):
            return call(handle, ptr, cb)

        fake = SimpleNamespace(GetProcessMemoryInfo=get_process_memory_info)
        return fake

    monkeypatch.setattr(ctypes, "WinDLL", fake_windll, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: last_error, raising=False)


def test_windows_peak_working_set_reads_the_counter(monkeypatch):
    seen = {}

    def call(handle, ptr, cb):
        seen["handle"] = handle
        seen["cb"] = cb
        ptr._obj.PeakWorkingSetSize = 123456
        return 1

    _install_fake_psapi(monkeypatch, call)
    result = _peak_mem_windows(77)
    assert result == {
        "peak_mem_bytes": 123456,
        "peak_mem_source": "windows_peak_working_set",
        "peak_mem_error": None,
    }
    assert seen["handle"] == 77
    assert seen["cb"] > 0


def test_windows_peak_working_set_keeps_a_zero_reading(monkeypatch):
    def call(_handle, ptr, _cb):
        ptr._obj.PeakWorkingSetSize = 0
        return 1

    _install_fake_psapi(monkeypatch, call)
    result = _peak_mem_windows(7)
    assert result["peak_mem_bytes"] == 0
    assert result["peak_mem_error"] is None


def test_windows_peak_working_set_failure_is_null(monkeypatch):
    def call(_handle, _ptr, _cb):
        return 0

    _install_fake_psapi(monkeypatch, call, last_error=5)
    result = _peak_mem_windows(7)
    assert result["peak_mem_bytes"] is None
    assert result["peak_mem_source"] == "windows_peak_working_set"
    assert "WinError 5" in result["peak_mem_error"]


def test_windows_closed_handle_is_null():
    result = _peak_mem_windows(None)
    assert result["peak_mem_bytes"] is None
    assert result["peak_mem_source"] == "windows_peak_working_set"
    assert "handle" in result["peak_mem_error"]


def test_record_peak_mem_dispatches_to_windows_without_polling(monkeypatch):
    monkeypatch.setattr(runner.os, "name", "nt")
    seen = {}

    def fake(handle):
        seen["handle"] = handle
        return {
            "peak_mem_bytes": 10,
            "peak_mem_source": "windows_peak_working_set",
            "peak_mem_error": None,
        }

    monkeypatch.setattr(runner, "_peak_mem_windows", fake)
    result = _record_peak_mem(SimpleNamespace(_handle=42), {})
    assert seen == {"handle": 42}
    assert result["peak_mem_bytes"] == 10


def test_record_peak_mem_windows_exception_is_null(monkeypatch):
    monkeypatch.setattr(runner.os, "name", "nt")

    def fake(_handle):
        raise OSError("mocked failure")

    monkeypatch.setattr(runner, "_peak_mem_windows", fake)
    result = _record_peak_mem(SimpleNamespace(_handle=1), {})
    assert result["peak_mem_bytes"] is None
    assert "mocked failure" in result["peak_mem_error"]


def test_peak_mem_median_skips_nulls_and_does_not_impute():
    assert peak_mem_median([100, None, 300]) == {"median_bytes": 200, "n": 2, "null_runs": 1}
    assert peak_mem_median([100, 101]) == {"median_bytes": 100.5, "n": 2, "null_runs": 0}
    assert peak_mem_median([None, None]) == {"median_bytes": None, "n": 0, "null_runs": 2}
    with pytest.raises(TypeError):
        peak_mem_median([1.5])


def test_peak_median_ignores_warmups_and_leaves_the_verdict_alone():
    runs = [
        {"arm": "A", "warmup": True, "wall_sec": 9.0, "included_in_stats": True, "peak_mem_bytes": 9, "sequence_index": 0},
        {"arm": "A", "warmup": False, "wall_sec": 1.0, "included_in_stats": True, "peak_mem_bytes": 100, "sequence_index": 1},
        {"arm": "A", "warmup": False, "wall_sec": 1.0, "included_in_stats": True, "peak_mem_bytes": None, "sequence_index": 2},
        {"arm": "A", "warmup": False, "wall_sec": 1.0, "included_in_stats": True, "peak_mem_bytes": 300, "sequence_index": 3},
        {"arm": "B", "warmup": False, "wall_sec": 2.0, "included_in_stats": True, "peak_mem_bytes": 50, "sequence_index": 4},
        {"arm": "B", "warmup": False, "wall_sec": 2.0, "included_in_stats": True, "sequence_index": 5},
    ]
    summary = _stats_for(runs, seed=1)
    assert summary["A"]["median"] == 1.0
    assert summary["B"]["median"] == 2.0
    assert summary["ratio"]["estimate"] == 2.0
    assert summary["verdict_eligible"] is False
    assert summary["significant"] is None
    assert summary["A"]["peak_mem_median_bytes"] == 200
    assert summary["A"]["peak_mem_n"] == 2
    assert summary["A"]["peak_mem_null_runs"] == 1
    assert summary["B"]["peak_mem_median_bytes"] == 50
    assert summary["B"]["peak_mem_n"] == 1
    assert summary["B"]["peak_mem_null_runs"] == 1
