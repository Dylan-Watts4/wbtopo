"""Load vendored pyperformance kernels and run a fixed iteration count.

The timed process must not construct pyperf.Runner. Each kernel file imports
pyperf and only builds a Runner under ``if __name__ == "__main__"``. The
drivers load those files as modules after installing a stub ``pyperf`` so the
import succeeds and Runner cannot be constructed.

pyaes 1.6.1 is put on sys.path for crypto_pyaes only. It is the requirement
pinned by that kernel at pyperformance 1.14.0.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sys
import time
import types
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KERNELS = REPO / "third_party" / "pyperformance" / "pyperformance" / "data-files" / "benchmarks"
PYAES_ROOT = REPO / "third_party" / "pyaes-1.6.1"

# Inner sizes are the upstream defaults at tag 1.14.0. The scout changes the
# single integer N in workloads.toml; it does not retune these unless a
# substitute is frozen before session 1.
DELTABLUE_N = 100
FANNKUCH_N = 9
RAYTRACE_WIDTH = 100
RAYTRACE_HEIGHT = 100


def _install_pyperf_stub() -> None:
    stub = types.ModuleType("pyperf")
    stub.perf_counter = time.perf_counter

    def _runner(*_args, **_kwargs):
        raise RuntimeError("pyperf.Runner is not used in the timed workload process")

    stub.Runner = _runner
    sys.modules["pyperf"] = stub


def load_kernel(name: str):
    path = KERNELS / f"bm_{name}" / "run_benchmark.py"
    if not path.is_file():
        raise FileNotFoundError(f"vendored kernel missing: {path}")
    if name == "crypto_pyaes":
        root = str(PYAES_ROOT)
        if root not in sys.path:
            sys.path.insert(0, root)
    _install_pyperf_stub()
    spec = importlib.util.spec_from_file_location(f"py315_kernel_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_n(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: driver.py N", file=sys.stderr)
        raise SystemExit(2)
    try:
        n = int(argv[1])
    except ValueError:
        print("N must be an integer >= 1", file=sys.stderr)
        raise SystemExit(2)
    if n < 1:
        print("N must be an integer >= 1", file=sys.stderr)
        raise SystemExit(2)
    return n


def _emit(text: str) -> None:
    print(f"checksum {text}")


def run_nbody(n: int) -> None:
    mod = load_kernel("nbody")
    # One timed call. N is advance() steps, matching the plan's nbody.py 20000 example.
    mod.bench_nbody(1, mod.DEFAULT_REFERENCE, n)
    energy = mod.report_energy()
    _emit(f"nbody {energy:.16g}")


def run_richards(n: int) -> None:
    mod = load_kernel("richards")
    ok = mod.Richards().run(n)
    if ok is not True:
        print("richards returned a failing checksum", file=sys.stderr)
        raise SystemExit(1)
    _emit("richards ok")


def run_spectral_norm(n: int) -> None:
    mod = load_kernel("spectral_norm")
    last_v_bv = last_vv = None
    for _ in range(n):
        u = [1] * mod.DEFAULT_N
        v = u
        for _dummy in range(10):
            v = mod.eval_AtA_times_u(u)
            u = mod.eval_AtA_times_u(v)
        v_bv = 0.0
        vv = 0.0
        for ue, ve in zip(u, v):
            v_bv += ue * ve
            vv += ve * ve
        last_v_bv, last_vv = v_bv, vv
    if last_vv == 0:
        print("spectral_norm vv is 0", file=sys.stderr)
        raise SystemExit(1)
    norm = (last_v_bv / last_vv) ** 0.5
    _emit(f"spectral_norm {norm:.16g}")


def run_raytrace(n: int) -> None:
    mod = load_kernel("raytrace")
    seen: dict[str, object] = {}
    real = mod.Canvas

    class _Remember(real):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            seen["canvas"] = self

    mod.Canvas = _Remember
    # filename is None: bench_raytrace must not write a PPM.
    mod.bench_raytrace(n, RAYTRACE_WIDTH, RAYTRACE_HEIGHT, None)
    canvas = seen.get("canvas")
    if canvas is None:
        print("raytrace produced no canvas", file=sys.stderr)
        raise SystemExit(1)
    digest = hashlib.sha256(canvas.bytes.tobytes()).hexdigest()
    _emit(f"raytrace {digest}")


def run_deltablue(n: int) -> None:
    mod = load_kernel("deltablue")
    buf = io.StringIO()
    with redirect_stdout(buf):
        for _ in range(n):
            mod.delta_blue(DELTABLUE_N)
    text = buf.getvalue()
    if text:
        print(text, file=sys.stderr, end="" if text.endswith("\n") else "\n")
    if "fail" in text.lower():
        print("deltablue reported a failed check", file=sys.stderr)
        raise SystemExit(1)
    _emit("deltablue ok")


def run_float(n: int) -> None:
    mod = load_kernel("float")
    point = mod.benchmark(n)
    _emit(f"float {point.x!r} {point.y!r} {point.z!r}")


def run_crypto_pyaes(n: int) -> None:
    mod = load_kernel("crypto_pyaes")
    mod.bench_pyaes(n)
    digest = hashlib.sha256(mod.CLEARTEXT).hexdigest()
    _emit(f"crypto_pyaes {digest}")


def run_fannkuch(n: int) -> None:
    mod = load_kernel("fannkuch")
    flips = None
    for _ in range(n):
        got = mod.fannkuch(FANNKUCH_N)
        if flips is None:
            flips = got
        elif got != flips:
            print(f"fannkuch checksum changed from {flips} to {got}", file=sys.stderr)
            raise SystemExit(1)
    _emit(f"fannkuch {flips}")


def run_json_loads(n: int) -> None:
    mod = load_kernel("json_loads")
    objs = (
        json.dumps(mod.DICT),
        json.dumps(mod.TUPLE),
        json.dumps(mod.DICT_GROUP),
    )
    for _ in range(n):
        mod.bench_json_loads(objs)
    loaded = [json.loads(obj) for obj in objs]
    digest = hashlib.sha256(repr(loaded).encode("utf-8")).hexdigest()
    _emit(f"json_loads {digest}")


def run_regex_v8(n: int) -> None:
    mod = load_kernel("regex_v8")
    mod.bench_regex_v8(n)
    blob = repr(mod.compiled_regex_strings).encode("utf-8")
    digest = hashlib.sha256(blob).hexdigest()
    _emit(f"regex_v8 {digest}")


RUNNERS = {
    "nbody": run_nbody,
    "richards": run_richards,
    "spectral_norm": run_spectral_norm,
    "raytrace": run_raytrace,
    "deltablue": run_deltablue,
    "float": run_float,
    "crypto_pyaes": run_crypto_pyaes,
    "fannkuch": run_fannkuch,
    "json_loads": run_json_loads,
    "regex_v8": run_regex_v8,
}


def main(name: str, argv: list[str] | None = None) -> None:
    n = parse_n(sys.argv if argv is None else argv)
    RUNNERS[name](n)
