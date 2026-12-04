"""Fixed-iteration driver for the vendored pyperformance spectral_norm kernel.

Run from the repository root. N is the provisional iteration count in
workloads.toml. This process does not construct pyperf.Runner.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _load

if __name__ == "__main__":
    _load.main("spectral_norm")
