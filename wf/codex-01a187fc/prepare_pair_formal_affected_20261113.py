"""Bind original formal receipt orchestration to the repaired Pair source."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
original = R / "_wf/codex-01a187fc/run_portal_device_current_affected_20261113.py"
raw = original.read_bytes()
sha = lambda value: hashlib.sha256(value).hexdigest()
assert sha(raw) == "b0e452fd03d5a2bfdf14b137a7de40f257abe614bb944b7e7b016ef043d14db5"
text = raw.decode("utf-8")
before_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_security.py']"
after_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/dash/test_pairing.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_pairing_wire.py', 'tests/unit/domain/test_portal_security.py']"
changes = [
    ("P = E / 'slot-fix-pregate'", "P = E / 'pair01-02-repair-pregate'"),
    ("cc5f2684ed50518ff891cb483dadd519442f0ab4", "f5d81f24016137adc6ce349e03ec8f09f93d58f9"),
    ("PRE-P6-PORTAL-DEVICE-A", "PRE-P6-PAIR-A"),
    ("run_device_source_pregate_2499_20261113.py", "run_p6_new_source_pregate_2498_2503_20261113.py"),
    ("09991ded4bbff7392b8f364fe4f1a44cfdd0fc1d215ce606f318d5b78b61d54d", "5f5fec99a6f18923b8dc28a76a269195eeec6636094e20984b96588d1443385e"),
    (before_scope, after_scope),
    (
        "assert HEAD == 'f5d81f24016137adc6ce349e03ec8f09f93d58f9'\n",
        "assert HEAD == 'f5d81f24016137adc6ce349e03ec8f09f93d58f9'\n"
        "focused_path = E / 'DIAG-P6-PAIR-REPAIRED3-A/ROOT_ACTUAL_RESULT.json'\n"
        "focused = json.loads(focused_path.read_bytes())\n"
        "assert focused['head'] == HEAD and focused['outcomes'] == {'passed': 3} and focused['exit'] == 0\n"
        "assert focused['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and focused['included_RAW_and_all_metadata_before_after_exact']\n"
        "assert focused['deselected'] == 0\n",
    ),
    (
        "'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True",
        "'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True, 'protected_physical':before['protected_physical'], 'repaired3_result_sha256':sha(focused_path.read_bytes())",
    ),
]
for old, new in changes:
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
ast.parse(text)
destination = R / "_wf/codex-01a187fc/run_pair_current_affected_20261113.py"
assert not destination.exists()
destination.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
evidence = R / ".cache/p6-full-closure/early-portal-20261113/PAIR_FORMAL_ORCHESTRATION_PROOF.json"
assert not evidence.exists()
evidence.write_text(json.dumps({
    "original_sha256": sha(raw), "current_sha256": sha(destination.read_bytes()),
    "inverse_byte_exact": True, "canonical845_unchanged": True,
    "changes": "Exact Pair head/pregate/eight actual paths/public capture adapter and existing actual repaired3 prerequisite only",
    "flags": "NO diagnostic/base/scope override", "not_executed_here": True
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("PAIR_FORMAL_ORCHESTRATION_PREPARED_NOT_EXECUTED")
