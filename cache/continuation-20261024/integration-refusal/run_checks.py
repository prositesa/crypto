"""Pinned minimal cash-model checks in the integration worktree."""

from pathlib import Path
import hashlib
import importlib
import json
import os
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-phase4-integration"
OUT = Path(__file__).resolve().parent
label, *targets = sys.argv[1:]
sys.dont_write_bytecode = True
sys.path[:0] = [str(WT / "src"), str(WT)]
os.environ["HYPOTHESIS_PROFILE"] = "gate"

import pytest

PATHS = ["src/trader_domain/risk_book.py", "src/trader_domain/risk_verify.py",
         "tests/unit/risk/test_cash_pool_cost.py", "tests/unit/risk/test_cash_verifier_cost.py"]
pins = lambda: {name: hashlib.sha256((WT / name).read_bytes()).hexdigest() for name in PATHS}
before = pins()
(OUT / f"{label}-before.json").write_text(json.dumps(before, indent=2) + "\n", encoding="utf-8")


class EvidencePlugin:
    @pytest.hookimpl(trylast=True)
    def pytest_configure(self, config):
        from hypothesis.configuration import set_hypothesis_home_dir
        set_hypothesis_home_dir(OUT / "hypothesis")

    def pytest_collection_finish(self, session):
        for name in ("trader_domain.risk_book", "trader_domain.risk_verify"):
            module = importlib.import_module(name)
            assert Path(module.__file__).resolve().is_relative_to(WT)
        print("INTEGRATION_REFUSAL_PIN", WT, "COLLECTED", len(session.items))


code = pytest.main([*targets, "-q", "-rA", "-p", "no:cacheprovider", "--basetemp",
                   str(OUT / f"{label}-temp"), "--junitxml", str(OUT / f"{label}.xml")],
                  plugins=[EvidencePlugin()])
after = pins()
result = {"exit": int(code), "source_pins_unchanged": before == after, "source_pins": after,
          "targets": targets, "worktree": str(WT)}
(OUT / f"{label}-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
assert before == after, result
raise SystemExit(code)
