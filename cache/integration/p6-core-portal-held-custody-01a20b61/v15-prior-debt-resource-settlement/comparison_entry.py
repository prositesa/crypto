"""One Linux mechanics suite, then one candidate window; no baseline or subject retry."""

from __future__ import annotations

# ruff: noqa: INP001 -- Standalone official Linux diagnostic entry.
import importlib.util
import runpy
import unittest
from pathlib import Path

A = Path(__file__).resolve().parent


def main() -> None:
    spec = importlib.util.spec_from_file_location(
        "namespace_sync_boundary_selfcheck", A / "prior_debt_selfcheck.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Actual sync-boundary controls unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise RuntimeError("Actual sync-boundary mechanics failed; do not measure candidate")
    runpy.run_path(str(A / "namespace_candidate_diagnostic.py"), run_name="__main__")


if __name__ == "__main__":
    main()
