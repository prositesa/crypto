"""Run only changed host-scope assertions and their original/seeded refusal controls."""

from pathlib import Path
import hashlib
import importlib
import json
import os
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
os.environ["HYPOTHESIS_PROFILE"] = "gate"

import pytest

REL = "tests/unit/ctl/test_market_scope.py"
TARGETS = [
    "test_phase_3_grants_are_exactly_the_websocket_module_and_the_two_stream_hosts",
    "test_the_two_stream_hosts_are_written_once_each_and_in_one_file",
    "test_no_other_module_of_src_holds_a_stream_host_or_a_rest_host_of_the_market_group",
    "test_a_copy_of_a_stream_host_in_another_ctl_module_is_a_finding_no_grant_covers",
    "test_the_literal_in_the_composition_root_is_covered_and_a_third_host_is_not",
    "test_a_copy_of_the_bybit_stream_origin_outside_its_exact_grant_is_refused",
    "test_another_stream_origin_in_bybit_settings_is_not_covered",
]
PATHS = [REL, "tests/architecture/rules/scope.py", "tests/architecture/rules/scope_mv.py",
         "src/trader/adapters/bybit/settings.py", "src/trader/admin/ctl/market_real_wiring.py"]
pins = lambda: {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in PATHS}
before = pins()


class EvidencePlugin:
    @pytest.hookimpl(trylast=True)
    def pytest_configure(self, config):
        from hypothesis.configuration import set_hypothesis_home_dir
        set_hypothesis_home_dir(OUT / "hypothesis")

    def pytest_collection_finish(self, session):
        module = importlib.import_module("tests.unit.ctl.test_market_scope")
        assert Path(module.__file__).resolve() == (ROOT / REL).resolve()
        print("CANONICAL_HOSTSCOPE_PIN", before[REL], "COLLECTED", len(session.items))


code = pytest.main([*[f"{REL}::{name}" for name in TARGETS], "-q", "-rA", "-p", "no:cacheprovider",
                   "--basetemp", str(OUT / "temp"), "--junitxml", str(OUT / "affected.xml")],
                  plugins=[EvidencePlugin()])
after = pins()
result = {"pytest_exit": int(code), "source_pins_unchanged": before == after,
          "source_pins": after, "targets": TARGETS, "no_broad_cohort": True}
(OUT / "affected-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
assert before == after, result
raise SystemExit(code)
