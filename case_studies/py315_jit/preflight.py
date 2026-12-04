"""JIT and interpreter preflight for the Python 3.15 case study.

Run this as the child that will do the work, with PYTHON_JIT already set to
0 or 1. It asserts sys._jit.is_available(), and that sys._jit.is_enabled()
matches that variable. It records sys.version, the executable path, and the
SHA-256 of that file. A mismatch exits non-zero and says why.

This script does not time anything and it is not a case-study result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any


def pinned_python_from_env(environ: dict[str, str] | None = None) -> str | None:
    """Absolute interpreter from PY315_PYTHON, or None when that variable is unset."""
    env = os.environ if environ is None else environ
    value = env.get("PY315_PYTHON", "").strip()
    return value or None


class PreflightError(Exception):
    def __init__(self, errors: list[str], record: dict[str, Any]):
        self.errors = errors
        self.record = record
        super().__init__("; ".join(errors))


def norm_exe(path: str) -> str:
    return os.path.normcase(os.path.normpath(path.replace("/", "\\")))


def sha256_file(path: str) -> str:
    data = Path(path).read_bytes()
    return hashlib.sha256(data).hexdigest()


def parse_expect_enabled(text: str | None) -> bool | None:
    if text is None:
        return None
    value = text.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"--expect-enabled must be true or false, got {text!r}")


def evaluate(
    *,
    version: str,
    executable: str,
    executable_sha256: str,
    jit_available: bool,
    jit_enabled: bool,
    free_threaded: bool | None,
    python_jit: str | None,
    expect_enabled: bool | None,
    expect_executable: str | None,
    expect_sha256: str | None,
    pinned_python: str | None = None,
) -> dict[str, Any]:
    """Return the preflight record, or raise PreflightError after filling it."""
    errors: list[str] = []
    if expect_executable is not None and norm_exe(executable) != norm_exe(expect_executable):
        errors.append(
            f"executable is {executable!r}, expected {expect_executable!r}. "
            "Use the pinned python.exe. Do not use the py launcher."
        )
    if expect_sha256 is not None and executable_sha256.lower() != expect_sha256.lower():
        errors.append(
            f"SHA-256 of {executable} is {executable_sha256}, expected {expect_sha256}. "
            "The interpreter changed; this session is invalid."
        )
    if python_jit not in {"0", "1"}:
        errors.append(
            f"PYTHON_JIT must be set explicitly to 0 or 1, got {python_jit!r}. "
            "Unset is not an arm."
        )
    if jit_available is not True:
        errors.append("sys._jit.is_available() is not true. Do not switch interpreters silently.")
    want_enabled = python_jit == "1"
    if python_jit in {"0", "1"} and bool(jit_enabled) != want_enabled:
        errors.append(
            f"sys._jit.is_enabled() is {bool(jit_enabled)}, PYTHON_JIT={python_jit} "
            f"requires {want_enabled}."
        )
    if expect_enabled is not None and python_jit in {"0", "1"} and expect_enabled != want_enabled:
        errors.append(
            f"--expect-enabled {expect_enabled} does not match PYTHON_JIT={python_jit}."
        )
    if expect_enabled is not None and python_jit in {"0", "1"} and bool(jit_enabled) != expect_enabled:
        errors.append(
            f"sys._jit.is_enabled() is {bool(jit_enabled)}, --expect-enabled requires {expect_enabled}."
        )
    if free_threaded is None:
        errors.append(
            "sys.abi_info.free_threaded is missing, so this process cannot show it is not free-threaded."
        )
    elif free_threaded:
        errors.append("free-threaded build refused. Use the standard 64-bit interpreter.")

    record: dict[str, Any] = {
        "ok": not errors,
        "role": "preflight",
        "measured_result": False,
        "sys_version": version,
        "executable": executable,
        "executable_sha256": executable_sha256,
        "python_jit": python_jit,
        "jit_available": jit_available,
        "jit_enabled": bool(jit_enabled),
        "expect_enabled": expect_enabled,
        "free_threaded": free_threaded,
        "pinned_python": pinned_python,
        "errors": errors,
        "note": (
            "Preflight record only. JIT-off on the official Windows 64-bit 3.15 binary "
            "is the tail-calling interpreter. This file is not a timed result."
        ),
    }
    if errors:
        raise PreflightError(errors, record)
    return record


def _live_bits(environ: dict[str, str]) -> dict[str, Any]:
    jit = getattr(sys, "_jit", None)
    if jit is None:
        available = False
        enabled = False
    else:
        available = bool(jit.is_available())
        enabled = bool(jit.is_enabled())
    abi = getattr(sys, "abi_info", None)
    if abi is None or not hasattr(abi, "free_threaded"):
        free_threaded = None
    else:
        free_threaded = bool(abi.free_threaded)
    return {
        "version": sys.version,
        "executable": sys.executable,
        "executable_sha256": sha256_file(sys.executable),
        "jit_available": available,
        "jit_enabled": enabled,
        "free_threaded": free_threaded,
        "python_jit": environ.get("PYTHON_JIT"),
    }


def _write(record: dict[str, Any], out: str | None) -> None:
    text = json.dumps(record, indent=2) + "\n"
    if out:
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(text, end="")


def main(argv: list[str] | None = None, *, environ: dict[str, str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python 3.15 JIT preflight. Not a timed result.")
    parser.add_argument("--expect-enabled", default=None, help="true if this arm is JIT on, false if off")
    parser.add_argument(
        "--expect-executable",
        default=None,
        help="absolute python.exe this process must be (default: PY315_PYTHON when that variable is set)",
    )
    parser.add_argument("--expect-sha256", default=None, help="hex SHA-256 the executable must match")
    parser.add_argument("--out", default=None, help="write the JSON record here as well as stdout")
    args = parser.parse_args(argv)
    env = os.environ if environ is None else environ
    try:
        expect_enabled = parse_expect_enabled(args.expect_enabled)
    except ValueError as exc:
        print(f"preflight failed: {exc}", file=sys.stderr)
        return 1
    try:
        bits = _live_bits(env)
        expect_executable = args.expect_executable
        if not expect_executable:
            expect_executable = pinned_python_from_env(env)
        record = evaluate(
            expect_enabled=expect_enabled,
            expect_executable=expect_executable,
            expect_sha256=args.expect_sha256,
            pinned_python=expect_executable,
            **bits,
        )
    except PreflightError as exc:
        for line in exc.errors:
            print(f"preflight failed: {line}", file=sys.stderr)
        _write(exc.record, args.out)
        return 1
    except OSError as exc:
        print(f"preflight failed: cannot read the executable: {exc}", file=sys.stderr)
        return 1
    _write(record, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
