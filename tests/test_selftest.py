import os

import pytest

from wbbench import selftest
from wbbench.selftest import build_kat


def _kat_tree(tmp_path, os_name, *, compute_mtime=None, memory_mtime=None):
    kat = tmp_path / "kat"
    kat.mkdir(parents=True)
    source = kat / "kat.c"
    source.write_text("int main(void){return 0;}\n", encoding="utf-8")
    os.utime(source, (1_000, 1_000))
    if os_name == "nt":
        names = ("kat_compute.exe", "kat_memory.exe")
    else:
        names = ("kat_compute", "kat_memory")
    paths = [kat / name for name in names]
    mtimes = (compute_mtime, memory_mtime)
    for path, mtime in zip(paths, mtimes):
        if mtime is None:
            continue
        path.write_bytes(b"bin")
        os.utime(path, (mtime, mtime))
    return paths


def _patch_platform(monkeypatch, os_name, which):
    monkeypatch.setattr(selftest.os, "name", os_name)
    monkeypatch.setattr(selftest, "shutil_which", lambda name: which.get(name))


def test_build_kat_skips_when_binaries_are_fresh(tmp_path, monkeypatch, capsys):
    def fail_run(*_args, **_kwargs):
        raise AssertionError("build should not run when both binaries are newer than kat.c")

    monkeypatch.setattr(selftest.subprocess, "run", fail_run)
    for os_name in ("nt", "posix"):
        root = tmp_path / os_name
        root.mkdir()
        compute, memory = _kat_tree(root, os_name, compute_mtime=2_000, memory_mtime=2_000)
        # No toolchain: a fresh pair must still skip, including the Windows case
        # where sh is absent and an unconditional build raises WinError 2.
        _patch_platform(monkeypatch, os_name, {"cl": None, "sh": None})
        built_compute, built_memory = build_kat(root)
        assert (built_compute, built_memory) == (compute, memory)
        out = capsys.readouterr().out
        assert "kat build skipped" in out
        assert compute.name in out
        assert memory.name in out
        assert "kat.c" in out


@pytest.mark.parametrize(
    "os_name, which, freshness, expected",
    [
        ("nt", {"cl": r"C:\cl.EXE", "sh": None}, "missing", "msvc"),
        ("nt", {"cl": None, "sh": r"C:\msys\sh.exe"}, "missing", "mingw"),
        ("nt", {"cl": r"C:\cl.EXE", "sh": None}, "stale", "msvc"),
        ("posix", {"cl": None, "sh": "/bin/sh"}, "missing", "posix"),
        ("posix", {"cl": None, "sh": "/bin/sh"}, "stale", "posix"),
        ("posix", {"cl": None, "sh": "/bin/sh"}, "equal", "posix"),
    ],
)
def test_build_kat_builds_when_stale_or_missing(tmp_path, monkeypatch, os_name, which, freshness, expected):
    if freshness == "missing":
        mtime = None
    elif freshness == "stale":
        mtime = 500
    else:
        mtime = 1_000
    root = tmp_path / "tree"
    compute, memory = _kat_tree(root, os_name, compute_mtime=mtime, memory_mtime=mtime)
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        compute.write_bytes(b"built")
        memory.write_bytes(b"built")

        class _Done:
            returncode = 0

        return _Done()

    _patch_platform(monkeypatch, os_name, which)
    monkeypatch.setattr(selftest.subprocess, "run", fake_run)
    built_compute, built_memory = build_kat(root)
    assert (built_compute, built_memory) == (compute, memory)
    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert kwargs["cwd"] == root / "kat"
    assert kwargs["check"] is True
    if expected == "msvc":
        assert cmd == ["cmd", "/c", str(root / "kat" / "build-msvc.bat")]
    elif expected == "mingw":
        assert cmd == ["sh", str(root / "kat" / "build-mingw.sh")]
    else:
        assert cmd == ["sh", str(root / "kat" / "build.sh")]


@pytest.mark.parametrize("os_name", ["nt", "posix"])
def test_build_kat_errors_when_no_toolchain(tmp_path, monkeypatch, os_name):
    root = tmp_path / "tree"
    _kat_tree(root, os_name)
    calls = []
    monkeypatch.setattr(selftest.subprocess, "run", lambda *args, **kwargs: calls.append(args))
    _patch_platform(monkeypatch, os_name, {"cl": None, "sh": None})
    with pytest.raises(RuntimeError) as caught:
        build_kat(root)
    text = str(caught.value)
    assert "cl" in text
    assert "sh" in text
    assert "x86_64-w64-mingw32-gcc" in text
    assert "build-mingw.sh" in text
    assert calls == []
