"""Dedicated diagnostic suite plus three real runner controls, one ordinary run."""

import importlib.util
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parent
suite = unittest.TestSuite()
for name in ("test_startup_diagnostic", "test_runner_controls"):
    spec = importlib.util.spec_from_file_location(name, root / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
