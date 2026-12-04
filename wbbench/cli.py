"""python -m wbbench"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from wbbench.report import render_markdown, to_jsonable
from wbbench.runner import campaign_failed, execute_and_write, parse_env_overrides
from wbbench.selftest import run_selftest
from wbbench.stats import MIN_VERDICT_RUNS
from wbbench.topo import ModeRefused, TopologyError, discover_topology, parse_modes, repo_root


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wbbench")
    sub = parser.add_subparsers(dest="cmd", required=True)

    topo = sub.add_parser("topo", help="print the topology wbbench would use")
    topo.add_argument("--topo-json", help="parse this wbtopo JSON instead of probing the machine")

    run = sub.add_parser("run", help="A/B benchmark under one or more affinity modes")
    run.add_argument("--a", required=True, help="command string for arm A")
    run.add_argument("--b", required=True, help="command string for arm B")
    run.add_argument(
        "--env-a",
        action="append",
        metavar="KEY=VALUE",
        help="environment override for arm A (repeatable; VALUE may be empty or contain '=')",
    )
    run.add_argument(
        "--env-b",
        action="append",
        metavar="KEY=VALUE",
        help="environment override for arm B (repeatable; VALUE may be empty or contain '=')",
    )
    run.add_argument("--modes", required=True, help="comma-separated: p, p1, e, unpinned, cpus:LIST")
    run.add_argument("--runs", type=int, default=30)
    run.add_argument("--warmup", type=int, default=3)
    run.add_argument("--seed", type=int, default=1)
    run.add_argument("--cooldown", type=float, default=0.0)
    run.add_argument("--out", required=True, help="directory for report.json and report.md")
    run.add_argument("--topo-json")

    selftest = sub.add_parser("selftest", help="build kat and compare P vs E; not a verdict by default")
    selftest.add_argument("--out")
    selftest.add_argument("--runs", type=int, default=5)
    selftest.add_argument("--warmup", type=int, default=1)
    selftest.add_argument("--seed", type=int, default=1)
    selftest.add_argument("--cooldown", type=float, default=0.0)
    selftest.add_argument("--topo-json")

    report = sub.add_parser("report", help="regenerate report.md from report.json")
    report.add_argument("path", help="directory containing report.json, or the json file")
    return parser


def _cmd_topo(args: argparse.Namespace) -> int:
    topo = discover_topology(repo_root(), args.topo_json)
    print(json.dumps(to_jsonable(topo.to_dict()), indent=2, allow_nan=False))
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    if args.runs < 1:
        raise ValueError("--runs must be >= 1")
    if args.warmup < 0:
        raise ValueError("--warmup must be >= 0")
    if args.seed < 0:
        raise ValueError("--seed must be >= 0")
    if args.cooldown < 0:
        raise ValueError("--cooldown must be >= 0")
    try:
        env_a = parse_env_overrides(args.env_a)
    except ValueError as exc:
        raise ValueError(f"--env-a: {exc}") from exc
    try:
        env_b = parse_env_overrides(args.env_b)
    except ValueError as exc:
        raise ValueError(f"--env-b: {exc}") from exc
    modes = parse_modes(args.modes)
    if args.runs < MIN_VERDICT_RUNS:
        print(
            f"warning: --runs {args.runs} is below {MIN_VERDICT_RUNS}, so this report will not "
            "call a result a verdict. Every run is still kept and the statistics are still computed.",
            file=sys.stderr,
        )
    root = repo_root()
    topo = discover_topology(root, args.topo_json)
    doc, json_path, md_path = execute_and_write(
        {
            "command_a": args.a,
            "command_b": args.b,
            "modes": modes,
            "topology": topo,
            "runs": args.runs,
            "warmup": args.warmup,
            "seed": args.seed,
            "cooldown": args.cooldown,
            "root": root,
            "argv": sys.argv,
            "env_a": env_a,
            "env_b": env_b,
        },
        Path(args.out),
    )
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    for mode in doc["modes"]:
        stats = mode.get("stats")
        if not stats:
            print(f"mode {mode['mode']}: no stats ({mode.get('error')})")
            continue
        ratio = stats["ratio"]
        print(
            f"mode {mode['mode']}: median A={stats['A']['median']:.6g}s "
            f"median B={stats['B']['median']:.6g}s ratio={ratio['estimate']} "
            f"CI=[{ratio['lo']}, {ratio['hi']}] {_significant_text(stats)}"
        )
    return 1 if campaign_failed(doc) else 0


def _significant_text(stats: dict) -> str:
    if not stats["verdict_eligible"]:
        return "not a verdict (n<30)"
    if stats["significant"] is None:
        return "significant undefined"
    return "significant" if stats["significant"] else "not significant"


def _cmd_report(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if path.is_dir():
        json_path = path / "report.json"
        md_path = path / "report.md"
    else:
        json_path = path
        md_path = path.with_suffix(".md")
    doc = json.loads(json_path.read_text(encoding="utf-8"))
    md_path.write_text(render_markdown(doc), encoding="utf-8")
    print(f"wrote {md_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.cmd == "topo":
            return _cmd_topo(args)
        if args.cmd == "run":
            return _cmd_run(args)
        if args.cmd == "selftest":
            return run_selftest(
                out=Path(args.out) if args.out else None,
                runs=args.runs,
                warmup=args.warmup,
                seed=args.seed,
                cooldown=args.cooldown,
                topo_json=args.topo_json,
                argv=sys.argv if argv is None else ["python", "-m", "wbbench", *argv],
            )
        if args.cmd == "report":
            return _cmd_report(args)
    except ModeRefused as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except TopologyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    raise AssertionError(f"unhandled command {args.cmd}")
