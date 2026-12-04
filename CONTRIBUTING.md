# Contributing

Issues and pull requests go to https://github.com/Dylan-Watts4/wbtopo.

This project is licensed under Apache-2.0. See `LICENSE`.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m ruff check .
python -m pytest
make
```

On Windows, activate with `.venv\Scripts\Activate.ps1`.

Do not commit a home-directory path, a machine hostname, or a personal email address. The Python 3.15 interpreter path belongs in the `PY315_PYTHON` environment variable, or in a local edit of `pinned_python` in `case_studies/py315_jit/workloads.toml`. Leave that field empty in published commits.

`PREREGISTRATION.md` records the case-study criteria. Do not edit it to match a result. The session rules are in `case_studies/py315_jit/PROTOCOL.md`.

Code under `third_party/` is vendored and keeps its own licence. Do not reformat it.
