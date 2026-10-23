"""Join saved real pytest collection metadata; do not collect or execute again."""
import hashlib
import json
from pathlib import Path

folder = Path(__file__).resolve().parent
root = Path(__file__).resolve().parents[3]
profiles = {}
for profile in ("dev", "ci", "gate", "thorough"):
    before = json.loads((folder / f"before-{profile}.json").read_text(encoding="utf-8"))
    after = json.loads((folder / f"after-{profile}.json").read_text(encoding="utf-8"))
    assert before["unchanged_profile_sha256"] == after["unchanged_profile_sha256"]
    assert before["default_max_examples"] == after["default_max_examples"]
    assert set(before["actual_collected_decorators"]) == set(after["actual_collected_decorators"])
    if profile != "thorough":
        assert before["actual_collected_decorators"] == after["actual_collected_decorators"]
    else:
        assert set(before["actual_collected_decorators"].values()) == {2500}
        assert set(after["actual_collected_decorators"].values()) == {10000}
    profiles[profile] = {
        "before_count_per_property": sorted(set(before["actual_collected_decorators"].values())),
        "after_count_per_property": sorted(set(after["actual_collected_decorators"].values())),
        "actual_properties_collected_each_time": after["collected"],
        "before_receipt": f"before-{profile}.json",
        "after_receipt": f"after-{profile}.json",
    }
result = {
    "status": "PROFILE_METADATA_GREEN_FULL_THOROUGH_EXECUTION_NOT_RUN",
    "source_frozen": True,
    "owned_tracked_path": "tests/unit/risk/strategies.py",
    "source_sha256_before": before["strategy_sha256"],
    "source_sha256_after": hashlib.sha256((root / "tests/unit/risk/strategies.py").read_bytes()).hexdigest(),
    "profile_definition_sha256_unchanged": after["unchanged_profile_sha256"],
    "actual_pytest_collect_only_processes_passed": 8,
    "property_examples_executed": 0,
    "profiles": profiles,
    "scoped_static": {"ruff": {"exit_code": 0, "output": "All checks passed!"}, "format": {"exit_code": 0, "output": "1 file already formatted"}, "mypy": {"exit_code": 0, "output": "Success: no issues found in 1 source file"}},
    "preserved_probe_setup_failures": "before-{dev,ci,gate,thorough}.txt: importing Hypothesis before pytest plugin loading triggered assertion-rewrite warning-as-error. Probe import moved into collection hook; no product/test profile/warning policy changed. Successful before logs use before-r2-*.",
    "limits": "No 10000-case property execution or gate acceptance is claimed. The five original decorators, conftest, gate/plugin budgets remain untouched.",
}
(folder / "verification.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"source_sha256": result["source_sha256_after"], "profiles": profiles}, indent=2))
