"""Collect real MV property decorators without executing any examples."""
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
FOLDER = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
phase, profile = sys.argv[1:]
os.environ["HYPOTHESIS_PROFILE"] = profile

import pytest

NODES = (
    "tests/unit/risk/test_engine_gate_properties.py::test_mvp3_one_bet_per_coin_across_venues",
    "tests/unit/risk/test_engine_gate_properties.py::test_mvp5_a_stop_refuses_the_venues_its_scope_covers_and_a_reduction_always_passes",
    "tests/unit/risk/test_engine_limit_properties.py::test_mvp1_no_aggregate_or_venue_cap_is_ever_exceeded_by_splitting",
    "tests/unit/risk/test_engine_limit_properties.py::test_mvp2_the_aggregate_layer_judges_the_union_however_it_is_split",
    "tests/unit/risk/test_engine_limit_properties.py::test_mvp4_an_unknown_venue_only_shrinks_an_approval",
)


class Metadata:
    def pytest_collection_finish(self, session):
        from hypothesis import settings
        actual = {
            item.nodeid: getattr(item.obj, "_hypothesis_internal_use_settings").max_examples
            for item in session.items
        }
        assert set(actual) == set(NODES), actual
        expected = {"dev": 25, "ci": 125, "gate": 125, "thorough": 2500 if phase == "before" else 10000}[profile]
        assert set(actual.values()) == {expected}, actual
        assert settings.get_current_profile_name() == profile
        report = {
            "phase": phase,
            "profile": settings.get_current_profile_name(),
            "default_max_examples": settings.default.max_examples,
            "actual_collected_decorators": actual,
            "collected": len(actual),
            "property_examples_executed": 0,
            "strategy_sha256": hashlib.sha256((ROOT / "tests/unit/risk/strategies.py").read_bytes()).hexdigest(),
            "unchanged_profile_sha256": hashlib.sha256((ROOT / "tests/conftest.py").read_bytes()).hexdigest(),
        }
        target = FOLDER / f"{phase}-{profile}.json"
        target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


code = pytest.main(
    ["--collect-only", "-q", "--basetemp", str(FOLDER / f"tmp-{phase}-{profile}"), "-o", f"cache_dir={FOLDER / 'pytest-cache'}", *NODES],
    plugins=[Metadata()],
)
raise SystemExit(code)
