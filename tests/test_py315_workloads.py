"""Drivers run a fixed count and do not build pyperf.Runner."""

import importlib.util
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "case_studies" / "py315_jit" / "workloads"
TOML = ROOT / "case_studies" / "py315_jit" / "workloads.toml"
KERNELS = ROOT / "third_party" / "pyperformance" / "pyperformance" / "data-files" / "benchmarks"

EXPECTED = [
    "nbody",
    "richards",
    "spectral_norm",
    "raytrace",
    "deltablue",
    "float",
    "crypto_pyaes",
    "fannkuch",
    "json_loads",
    "regex_v8",
    "startup",
]


def _load():
    spec = importlib.util.spec_from_file_location("py315_load", WORK / "_load.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_workloads_toml_keeps_the_order_and_frozen_scout_counts():
    doc = tomllib.loads(TOML.read_text(encoding="utf-8"))
    names = [row["name"] for row in doc["workload"]]
    assert names == EXPECTED
    assert doc["pyperformance_tag"] == "1.14.0"
    assert doc["pyperformance_commit"] == "2ab96f98f98274d07ebfdfd66e4f021723179706"
    assert doc["pinned_python"] == ""
    for row in doc["workload"]:
        assert "scout_median_seconds" in row
        if row["name"] == "startup":
            assert row["iteration_count_status"] == "not_applicable"
            assert row["scout_median_seconds"] == "UNMEASURED"
            assert row["exempt_from_sizing"] is True
            assert row["command"] == ["-c", "pass"]
            assert "iteration_count" not in row
        else:
            assert row["iteration_count_status"] == "frozen"
            assert isinstance(row["iteration_count"], int)
            assert row["iteration_count"] >= 1
            assert isinstance(row["scout_median_seconds"], (int, float))
            assert row["exempt_from_sizing"] is False


def test_kernels_are_the_upstream_files_and_runner_is_not_constructed():
    source = (ROOT / "third_party" / "pyperformance" / "SOURCE.txt").read_text(encoding="utf-8")
    assert "2ab96f98f98274d07ebfdfd66e4f021723179706" in source
    copying = (ROOT / "third_party" / "pyperformance" / "COPYING").read_text(encoding="utf-8")
    assert "MIT License" in copying
    nbody = (KERNELS / "bm_nbody" / "run_benchmark.py").read_text(encoding="utf-8")
    assert "import pyperf" in nbody
    assert "pyperf.Runner" in nbody
    assert "DEFAULT_ITERATIONS = 20000" in nbody
    pyaes_pin = (KERNELS / "bm_crypto_pyaes" / "requirements.txt").read_text(encoding="utf-8")
    assert "pyaes==1.6.1" in pyaes_pin
    licence = (ROOT / "third_party" / "pyaes-1.6.1" / "LICENSE.txt").read_text(encoding="utf-8")
    assert "MIT License" in licence
    mod = _load()
    kernel = mod.load_kernel("nbody")
    try:
        kernel.pyperf.Runner()
        raised = False
    except RuntimeError as exc:
        raised = True
        assert "Runner" in str(exc)
    assert raised


def test_each_driver_prints_a_stable_checksum_and_raytrace_writes_nothing(tmp_path):
    counts = {
        "nbody": "30",
        "richards": "1",
        "spectral_norm": "1",
        "raytrace": "1",
        "deltablue": "1",
        "float": "1000",
        "crypto_pyaes": "1",
        "fannkuch": "1",
        "json_loads": "1",
        "regex_v8": "1",
    }
    for name, count in counts.items():
        script = WORK / f"{name}.py"
        first = subprocess.run(
            [sys.executable, str(script), count],
            cwd=tmp_path,
            check=False,
            capture_output=True,
            text=True,
        )
        assert first.returncode == 0, first.stderr
        line = first.stdout.strip().splitlines()[-1]
        assert line.startswith(f"checksum {name} "), line
        second = subprocess.run(
            [sys.executable, str(script), count],
            cwd=tmp_path,
            check=False,
            capture_output=True,
            text=True,
        )
        assert second.returncode == 0, second.stderr
        assert second.stdout == first.stdout
    assert list(tmp_path.glob("*.ppm")) == []
    refused = subprocess.run(
        [sys.executable, str(WORK / "nbody.py"), "0"],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )
    assert refused.returncode == 2


def test_fannkuch_checksum_is_the_upstream_n9_result():
    # The driver repeats fannkuch(9). 30 is that function's return value.
    proc = subprocess.run(
        [sys.executable, str(WORK / "fannkuch.py"), "1"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "checksum fannkuch 30"
