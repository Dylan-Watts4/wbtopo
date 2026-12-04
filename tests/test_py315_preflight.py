"""Preflight and per-core load log. No interpreter is treated as a result."""

import json

import pytest

from case_studies.py315_jit.log_load import build_record, main as log_main
from case_studies.py315_jit.preflight import PreflightError, evaluate, main, sha256_file

PINNED = r"C:\Python315\python.exe"


def _ok(**overrides):
    base = dict(
        version="3.15.2 (tags/v3.15.2:..., Oct 25 2026) [MSC v.1944 64 bit (AMD64)]",
        executable=PINNED,
        executable_sha256="ab" * 32,
        jit_available=True,
        jit_enabled=False,
        free_threaded=False,
        python_jit="0",
        expect_enabled=False,
        expect_executable=PINNED,
        expect_sha256=None,
    )
    base.update(overrides)
    return base


def test_off_and_on_arms_match_python_jit():
    off = evaluate(**_ok())
    assert off["ok"] is True
    assert off["jit_enabled"] is False
    assert off["measured_result"] is False
    on = evaluate(**_ok(python_jit="1", jit_enabled=True, expect_enabled=True))
    assert on["ok"] is True
    assert on["jit_enabled"] is True


@pytest.mark.parametrize(
    "overrides, match",
    [
        ({"jit_available": False}, "is_available"),
        ({"jit_enabled": True}, "is_enabled"),
        ({"python_jit": None}, "PYTHON_JIT"),
        ({"python_jit": "2"}, "PYTHON_JIT"),
        ({"free_threaded": True}, "free-threaded"),
        ({"free_threaded": None}, "free_threaded"),
        ({"expect_enabled": True}, "expect-enabled"),
        ({"executable": r"C:\py\python.exe"}, "executable"),
        ({"expect_sha256": "cd" * 32}, "SHA-256"),
    ],
)
def test_preflight_fails_loudly(overrides, match):
    with pytest.raises(PreflightError, match=match):
        evaluate(**_ok(**overrides))


def test_forward_slashes_match_the_pinned_path():
    record = evaluate(**_ok(executable=PINNED.replace("\\", "/")))
    assert record["ok"] is True


def test_main_on_this_interpreter_fails(tmp_path, capsys):
    out = tmp_path / "preflight.json"
    rc = main(["--expect-enabled", "false", "--out", str(out)])
    assert rc == 1
    err = capsys.readouterr().err
    assert "preflight failed" in err
    record = json.loads(out.read_text(encoding="utf-8"))
    assert record["ok"] is False
    assert record["executable_sha256"] == sha256_file(record["executable"])


def test_log_load_records_cpus_8_and_10(tmp_path):
    cpus = [0.0] * 24
    cpus[8] = 20.0
    cpus[10] = 71.0
    record = build_record(cpus, label="before-A", interval_sec=2.0)
    assert record["cpu8_percent"] == 20.0
    assert record["cpu10_percent"] == 71.0
    assert record["measured_result"] is False
    assert record["logical_cpu_count"] == 24
    out = tmp_path / "load" / "before.json"
    rc = log_main(
        ["--label", "before-A", "--out", str(out), "--interval", "2"],
        reader=lambda percpu, interval: cpus,
    )
    assert rc == 0
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["cpu10_percent"] == 71.0
    assert "SESSION_CHECKLIST.md" in saved["note"]
