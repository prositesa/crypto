"""Pinned focused H2 checks over the claimed worktree, all caches in canonical evidence."""
from pathlib import Path
import hashlib
import importlib
import json
import os
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p4-hardening"
EVIDENCE = Path(__file__).resolve().parent
label, *targets = sys.argv[1:]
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
        for name in ("trader_domain.risk_book", "trader_domain.risk_money", "trader_domain.risk_sizing", "trader_domain.risk_evaluate", "trader_domain.risk_verify"):
            module = importlib.import_module(name)
            assert Path(module.__file__).resolve().is_relative_to(WT.resolve()), (name, module.__file__)
        print("H2_LOCATION_PIN", WT, "COLLECTED", len(session.items))


paths = [f"src/trader_domain/{name}.py" for name in ("risk_book", "risk_money", "risk_sizing", "risk_evaluate", "risk_verify", "risk_state")]
paths.append("tests/unit/risk/test_hardening_arithmetic.py")
before = {path: hashlib.sha256((WT / path).read_bytes()).hexdigest() for path in paths}
(EVIDENCE / f"{label}-pins-before.json").write_text(json.dumps(before, indent=2) + "\n", encoding="utf-8")
code = pytest.main([
    *targets, "-q", "-rA", "--basetemp", str(EVIDENCE / f"{label}-temp"),
    "--junitxml", str(EVIDENCE / f"{label}.xml"),
    "-o", f"cache_dir={EVIDENCE / 'pytest-cache'}",
], plugins=[LocationAndStorage()])
after = {path: hashlib.sha256((WT / path).read_bytes()).hexdigest() for path in paths}
result = {"pytest_exit_code": int(code), "source_hashes_unchanged": after == before, "hashes_after": after}
(EVIDENCE / f"{label}-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
assert result["source_hashes_unchanged"], result
raise SystemExit(code)
