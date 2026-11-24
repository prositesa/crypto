"""CACHE-only phase7 names proposal; never import/execute product or tests."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
KEYS = "src/trader/config/keys.py"
TEST = "tests/unit/config/test_posture_and_phase_gate.py"
NAMES = (
    "claude_parser_scenarios_green",
    "runner_scenarios_green",
    "os_no_tools_secrets_green",
    "property_file_4_green",
    "genuine_mutations_green",
    "approved_tree_install_green",
    "install_restart_activation_rollback_green",
    "official_portal_account_canary_status_green",
    "router_native_container_green",
    "b12_read_only_shared_cycle_green",
    "prior_phase_5_6_green",
    "openmausbot_reference_complete",
    "integrated_source_review_green",
    "verified_merge_release_deploy_green",
)


def blob(name):
    return subprocess.run(["git", "show", BASE + ":" + name], cwd=ROOT, capture_output=True, check=True).stdout


keys_before = blob(KEYS)
anchor = "PHASE_EXIT_NAMES: Final = MappingProxyType(\n"
addition = '''# AR-P-07 / EXIT-NAMES-P7-P8-20261113: identifiers for existing requirements,
# shown as an exact list and registered with Phase7 closure. These names neither
# record outcomes nor add configuration defaults or authority to write phase_gate.
PHASE_7_EXIT_NAMES: Final = (
'''
addition += "".join('    "' + name + '",\n' for name in NAMES) + ")\n"
assert keys_before.decode().count(anchor) == 1
keys_after = keys_before.decode().replace(anchor, addition + anchor)
old_map = "        5: (*PHASE_5_EXIT_NAMES, *COMMON_EXIT_NAMES),\n"
new_map = old_map + "        7: (*PHASE_7_EXIT_NAMES, *COMMON_EXIT_NAMES),\n"
assert keys_after.count(old_map) == 1
keys_after = keys_after.replace(old_map, new_map)
assert keys_after.replace(addition, "").replace(new_map, old_map).encode() == keys_before
test_before = blob(TEST)
all_names = (*NAMES, "regression_green", "docs_updated", "user_approval")
tests = '''

# --- Phase 7 named requirements: proposed exact list under EXIT-NAMES-P7-P8-20261113 ---------
# Pure gate DATA below are not evidence, user approval or writes of phase_gate rows.
PHASE_7_NAMES = (
'''
tests += "".join('    "' + name + '",\n' for name in all_names) + ")\n"
tests += '''

def test_phase_7_registration_names_every_existing_requirement_without_recording_a_pass() -> None:
    assert exit_names(7) == PHASE_7_NAMES
    assert k.PHASE_7_EXIT_NAMES == PHASE_7_NAMES[: -len(k.COMMON_EXIT_NAMES)]
    assert exit_names(7)[-len(k.COMMON_EXIT_NAMES) :] == k.COMMON_EXIT_NAMES
    assert len(set(exit_names(7))) == len(PHASE_7_NAMES)
    absent = evaluate_phase_exit(7, {})
    assert not absent.passed
    assert absent.missing == PHASE_7_NAMES
    assert absent.failed == absent.unexpected == ()


@pytest.mark.parametrize("name", PHASE_7_NAMES)
def test_every_phase_7_requirement_and_common_result_is_required(name: str) -> None:
    declared_data = dict.fromkeys(PHASE_7_NAMES, k.REQUIRED_EXIT_RESULT)
    del declared_data[name]
    verdict = evaluate_phase_exit(7, declared_data)
    assert not verdict.passed
    assert verdict.missing == (name,)
    assert verdict.failed == verdict.unexpected == ()


def test_phase_7_registration_adds_no_settings_defaults_and_keeps_the_live_lock() -> None:
    settings = build_settings(valid_bootstrap())
    assert not {k.phase_exit_key_name(7, name) for name in PHASE_7_NAMES} & settings.values.keys()
    assert k.LIVE_LOCK_PHASE == 19
    assert not live_lock_open({1, 4, 5, 7}, k.LIVE_LOCK_PHASE)
'''
for name, before, after in ((KEYS, keys_before, keys_after.encode()), (TEST, test_before, test_before + tests.encode())):
    for folder, raw in (("before", before), ("source", after)):
        path = OUT / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
record = {"base": BASE, "phase_specific_names": list(NAMES), "common_names": list(all_names[len(NAMES):]), "total": len(all_names), "names_state": "EXACT_DRAFT_NOT_YET_PRESENTED_UNDER_EXISTING_CLOSURE_DECISION", "actual_results_written": False, "source_imports_runtime_tests": False, "before_sha256": {KEYS: hashlib.sha256(keys_before).hexdigest(), TEST: hashlib.sha256(test_before).hexdigest()}}
(OUT / "NAMES.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
