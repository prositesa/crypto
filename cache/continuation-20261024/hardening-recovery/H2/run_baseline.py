"""Run the byte-exact stopped H2 tests against the frozen claimed worktree."""
from pathlib import Path
import hashlib
import importlib
import json
import os
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p4-hardening"
EVIDENCE = Path(__file__).resolve().parent
os.environ["HYPOTHESIS_PROFILE"] = "gate"
sys.dont_write_bytecode = True
sys.path[:0] = [str(WT / "src"), str(WT)]

import pytest


class LocationAndStorage:
    @pytest.hookimpl(trylast=True)
    def pytest_configure(self, config):
        from hypothesis.configuration import set_hypothesis_home_dir
        set_hypothesis_home_dir(EVIDENCE / "hypothesis")

    def pytest_collection_finish(self, session):
        for name in ("trader_domain.risk_book", "trader_domain.risk_money", "trader_domain.risk_sizing", "trader_domain.risk_evaluate", "trader_domain.risk_verify", "tests.unit.risk.test_hardening_arithmetic"):
            module = importlib.import_module(name)
            assert Path(module.__file__).resolve().is_relative_to(WT.resolve()), (name, module.__file__)
        print("H2_LOCATION_PIN", WT, "COLLECTED", len(session.items))


before = json.loads((EVIDENCE / "baseline-source-pins.json").read_text(encoding="utf-8"))
code = pytest.main([
    "tests/unit/risk/test_hardening_arithmetic.py", "-q", "-rA",
    "--basetemp", str(EVIDENCE / "baseline-temp"),
    "--junitxml", str(EVIDENCE / "baseline.xml"),
    "-o", f"cache_dir={EVIDENCE / 'pytest-cache'}",
], plugins=[LocationAndStorage()])
after = {path: hashlib.sha256((WT / path).read_bytes()).hexdigest() for path in before["hashes"]}
result = {"pytest_exit_code": int(code), "source_hashes_unchanged": after == before["hashes"], "hashes_after": after}
(EVIDENCE / "baseline-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
assert result["source_hashes_unchanged"], result
raise SystemExit(code)
