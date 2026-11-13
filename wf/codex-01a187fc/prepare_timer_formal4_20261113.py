"""Bind the exact repaired Timer source to the unchanged formal affected-scope wrapper."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113"
pg = json.loads((B / "timers-signin-oracle-pregate/RESULT.json").read_bytes())
assert pg["head"] == "c9908b53cea08396bf32df270b0de806faaf7c25" and pg["exit"] == 0
scope = pg["actual_affected_paths"]
assert scope == ["tests/architecture", "tests/integration/brain/test_core_runner_loopback.py", "tests/unit/brain", "tests/unit/service"]
raw = (R / "_wf/codex-01a187fc/run_portal_device_current_affected_20261113.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "b0e452fd03d5a2bfdf14b137a7de40f257abe614bb944b7e7b016ef043d14db5"
text = raw.decode("utf-8")
old_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_security.py']"
prereq = """
focused_path = E / 'DIAG-P6-TIMERS-SIGNIN-ORACLE1-A/ROOT_ACTUAL_RESULT.json'
focused = json.loads(focused_path.read_bytes())
assert focused['head'] == HEAD and focused['outcomes'] == {'passed': 1} and focused['exit'] == 0
assert focused['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and focused['included_RAW_and_all_metadata_before_after_exact']
assert focused['deselected'] == 0
assert hashlib.sha256(focused_path.read_bytes()).hexdigest() == '727845ff96f04ef0db7b1585653724ac40b351aae270eb2ff9f20f54872d3ed0'
repair_proof = E / 'author-v1/timers-implementation-v1/signin-oracle-repair-v1/SOURCE_PROOF.json'
assert hashlib.sha256(repair_proof.read_bytes()).hexdigest() == '713d5cc43ce6d0d6399703f919f3a8fba7cc6af3b7b4ecf671df3b84034e7864'
retained_path = E / 'DIAG-P6-TIMERS-REMAINING78-A/ROOT_ACTUAL_RESULT.json'
retained = json.loads(retained_path.read_bytes())
assert hashlib.sha256(retained_path.read_bytes()).hexdigest() == '42c94ae617af6b8f6f6228d20a92c507942843bc0b052e10f3fa2ed4dd437e2e'
assert retained['outcomes'] == {'failed': 1, 'passed': 77} and retained['verdict'] == 'RED'
assert retained['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and len(retained['failures']) == 1
assert retained['failures'][0]['id'] == 'tests/unit/service/test_brain_canary_backoff.py::test_fresh_genuine_signin_preserves_admitted_automatic_delay_and_original_account'
focused_results = [{'label': focused['label'], 'sha256': hashlib.sha256(focused_path.read_bytes()).hexdigest()},
                   {'retained_RED_no_relabel': hashlib.sha256(retained_path.read_bytes()).hexdigest()},
                   {'one_test_only_inverse_proof': hashlib.sha256(repair_proof.read_bytes()).hexdigest()}]
"""
changes = [
    ("E = R / '.cache/p6-full-closure/early-portal-20261113'", "E = R / '.cache/p6-full-closure/canary-schedule-20261113'"),
    ("P = E / 'slot-fix-pregate'", "P = E / 'timers-signin-oracle-pregate'"),
    ("cc5f2684ed50518ff891cb483dadd519442f0ab4", "c9908b53cea08396bf32df270b0de806faaf7c25"),
    ("PRE-P6-PORTAL-DEVICE-A", "PRE-P6-TIMERS-A"),
    ("run_device_source_pregate_2499_20261113.py", "run_p6_actual_source_counts_2501_2504_20261113.py"),
    ("09991ded4bbff7392b8f364fe4f1a44cfdd0fc1d215ce606f318d5b78b61d54d", "fa4bedf83c7a5c725d9b11eb0281dd3f1246fee3eeb26ca72c4c1bb3a321d979"),
    (old_scope, repr(scope)),
    ("assert HEAD == 'c9908b53cea08396bf32df270b0de806faaf7c25'\n",
     "assert HEAD == 'c9908b53cea08396bf32df270b0de806faaf7c25'\n" + prereq),
    ("'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True",
     "'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True, 'protected_physical':before['protected_physical'], 'focused_results':focused_results"),
]
for old, new in changes:
    assert text.count(old) == 1
    text = text.replace(old, new, 1)
ast.parse(text)
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
target = R / "_wf/codex-01a187fc/run_timer_current_affected4_20261113.py"
assert not target.exists()
target.write_text(text, encoding="utf-8", newline="\n")
proof = B / "TIMERS_FORMAL4_ORCHESTRATION_PROOF.json"
assert not proof.exists()
proof.write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(),
    "current_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_byte_exact": True, "canonical845_unchanged": True, "actual_affected_paths": scope,
    "changes": "Only exact Timer source/pregate/scope/capture adapter and measured failed1/inverse/retainedRED prerequisites",
    "flags": "NO diagnostic/base/scope override", "not_executed_here": True,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("TIMERS_FORMAL4_PREPARED_NOT_EXECUTED")
