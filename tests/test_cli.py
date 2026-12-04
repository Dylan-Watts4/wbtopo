import json
from pathlib import Path

from wbbench.cli import main

ROOT = Path(__file__).resolve().parents[1]
WSL = ROOT / "results" / "2026-11-21_i9-12900K_wsl2.json"
MICRO = ROOT / "results" / "2026-11-21_hp-microserver-gen10_linux.json"


def test_pe_mode_refuses_before_writing_a_report(tmp_path, capsys):
    out = tmp_path / "out"
    rc = main(
        [
            "run",
            "--a",
            "python3 -c pass",
            "--b",
            "python3 -c pass",
            "--modes",
            "p,unpinned",
            "--runs",
            "30",
            "--warmup",
            "0",
            "--out",
            str(out),
            "--topo-json",
            str(WSL),
        ]
    )
    err = capsys.readouterr().err
    assert rc == 2
    assert not out.exists()
    assert "not visible" in err
    assert "unpinned" in err


def test_unpinned_run_writes_every_warmup_and_regenerates_markdown(tmp_path):
    out = tmp_path / "demo"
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
            "2",
            "--warmup",
            "1",
            "--seed",
            "1",
            "--out",
            str(out),
            "--topo-json",
            str(MICRO),
        ]
    )
    assert rc == 0
    doc = json.loads((out / "report.json").read_text(encoding="utf-8"))
    md = (out / "report.md").read_text(encoding="utf-8")
    assert len(doc["modes"][0]["runs"]) == 6
    assert doc["protocol"]["verdict_eligible"] is False
    assert "Limitations" in md
    assert "system-wide" in md
    assert "not a verdict" in md
    walls = [run["wall_sec"] for run in doc["modes"][0]["runs"]]
    assert all(wall is not None and wall >= 0 for wall in walls)
    # Outlier flags may or may not fire; every run is still present.
    assert sum(1 for run in doc["modes"][0]["runs"] if run["warmup"]) == 2
    rc = main(["report", str(out)])
    assert rc == 0
    assert (out / "report.md").read_text(encoding="utf-8") == md


def test_selftest_on_hidden_topology_builds_kat_and_does_not_fail(capsys):
    rc = main(["selftest", "--topo-json", str(WSL)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "not visible" in out
    assert (ROOT / "kat" / "kat_compute").is_file()
    assert (ROOT / "kat" / "kat_memory").is_file()
