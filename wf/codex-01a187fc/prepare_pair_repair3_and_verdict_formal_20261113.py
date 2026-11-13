"""Freeze three affected Pair selectors and bind original formal wrapper metadata."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
pair = R / ".cache/p6-full-closure/early-portal-20261113"
pg = json.loads((pair / "pair01-02-repair-pregate/RESULT.json").read_bytes())
assert pg["head"] == "f5d81f24016137adc6ce349e03ec8f09f93d58f9" and pg["exit"] == 0
selectors = [
    "tests/unit/dash/test_pairing.py::test_original_worker_cancelled_before_entry_retires_owned_peer_during_close",
    "tests/unit/dash/test_pairing.py::test_done_listener_secondary_failure_notifies_original_primary_before_cleanup",
    "tests/unit/dash/test_pairing.py::test_endpoint_listener_unknown_failure_preserves_primary_and_retires_original_parent",
]
source = Path(pg["worktree"]) / "tests/unit/dash/test_pairing.py"
tree = ast.parse(source.read_text(encoding="utf-8"))
for selector in selectors:
    name = selector.split("::")[1]
    assert sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name for node in tree.body) == 1
selector_path = pair / "PAIR_REPAIR_FAILED2_PLUS_NEW_PARENT1_SELECTORS.json"
assert not selector_path.exists()
selector_path.write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8", newline="\n")

original = R / "_wf/codex-01a187fc/run_portal_device_current_affected_20261113.py"
raw = original.read_bytes()
assert sha(raw) == "b0e452fd03d5a2bfdf14b137a7de40f257abe614bb944b7e7b016ef043d14db5"
text = raw.decode("utf-8")
before_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_security.py']"
after_scope = "['tests/architecture', 'tests/integration/brain/test_core_runner_loopback.py', 'tests/unit/brain', 'tests/unit/service']"
changes = [
    ("E = R / '.cache/p6-full-closure/early-portal-20261113'", "E = R / '.cache/p6-full-closure/canary-verdict-20261113'"),
    ("P = E / 'slot-fix-pregate'", "P = E / 'current-pregate'"),
    ("cc5f2684ed50518ff891cb483dadd519442f0ab4", "56f48ce1d488b1da9b4e7c564792459ff12cb08e"),
    ("PRE-P6-PORTAL-DEVICE-A", "PRE-P6-VERDICT-A"),
    ("run_device_source_pregate_2499_20261113.py", "run_p6_new_source_pregate_2498_2503_20261113.py"),
    ("09991ded4bbff7392b8f364fe4f1a44cfdd0fc1d215ce606f318d5b78b61d54d", "5f5fec99a6f18923b8dc28a76a269195eeec6636094e20984b96588d1443385e"),
    (before_scope, after_scope),
    (
        "assert HEAD == '56f48ce1d488b1da9b4e7c564792459ff12cb08e'\n",
        "assert HEAD == '56f48ce1d488b1da9b4e7c564792459ff12cb08e'\n"
        "focused_results = []\n"
        "for focused_label, expected_pass in [('DIAG-P6-VERDICT-HEALTHY2-A', 2), ('DIAG-P6-VERDICT-NEW37-A', 37)]:\n"
        "    focused_path = E / focused_label / 'ROOT_ACTUAL_RESULT.json'\n"
        "    focused = json.loads(focused_path.read_bytes())\n"
        "    assert focused['head'] == HEAD and focused['outcomes'] == {'passed': expected_pass} and focused['exit'] == 0\n"
        "    assert focused['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and focused['included_RAW_and_all_metadata_before_after_exact']\n"
        "    assert focused['deselected'] == 0\n"
        "    focused_results.append({'label': focused_label, 'sha256': hashlib.sha256(focused_path.read_bytes()).hexdigest()})\n",
    ),
    (
        "'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True",
        "'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True, 'protected_physical':before['protected_physical'], 'focused_results':focused_results",
    ),
]
for old, new in changes:
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
ast.parse(text)
destination = R / "_wf/codex-01a187fc/run_native_verdict_current_affected_20261113.py"
assert not destination.exists()
destination.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
evidence = R / ".cache/p6-full-closure/canary-verdict-20261113/FORMAL_ORCHESTRATION_PROOF.json"
assert not evidence.exists()
evidence.write_text(json.dumps({
    "original_sha256": sha(raw), "current_sha256": sha(destination.read_bytes()),
    "inverse_byte_exact": True, "canonical845_unchanged": True,
    "changes": "Exact head/pregate/four actual paths/public capture adapter and existing actual2+37 result prerequisites only",
    "flags": "NO diagnostic/base/scope override", "not_executed_here": True
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("PAIR_FAILED2_NEW1_AND_VERDICT_FORMAL_PREPARED_NOT_EXECUTED")
