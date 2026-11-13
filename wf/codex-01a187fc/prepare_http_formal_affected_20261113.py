"""Bind original formal receipt to the complete current HTTP affected scope."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
original = R / "_wf/codex-01a187fc/run_portal_device_current_affected_20261113.py"
raw = original.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "b0e452fd03d5a2bfdf14b137a7de40f257abe614bb944b7e7b016ef043d14db5"
text = raw.decode("utf-8")
old_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_security.py']"
new_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/dash/test_security.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_http_prelude.py', 'tests/unit/domain/test_portal_security.py']"
changes = [
    ("P = E / 'slot-fix-pregate'", "P = E / 'final-strict-http6-pregate'"),
    ("cc5f2684ed50518ff891cb483dadd519442f0ab4", "6f4f5370baf7233cd731f66f7e0fece716d15724"),
    ("PRE-P6-PORTAL-DEVICE-A", "PRE-P6-HTTP-ADMISSION-A"),
    ("run_device_source_pregate_2499_20261113.py", "run_p6_new_source_pregate_2498_2503_20261113.py"),
    ("09991ded4bbff7392b8f364fe4f1a44cfdd0fc1d215ce606f318d5b78b61d54d", "5f5fec99a6f18923b8dc28a76a269195eeec6636094e20984b96588d1443385e"),
    (old_scope, new_scope),
    (
        "assert HEAD == '6f4f5370baf7233cd731f66f7e0fece716d15724'\n",
        "assert HEAD == '6f4f5370baf7233cd731f66f7e0fece716d15724'\n"
        "focused_results = []\n"
        "for focused_label, expected_pass in [('DIAG-P6-HTTP-HEALTHY4-A', 4), ('DIAG-P6-HTTP-REMAINING87-A', 87)]:\n"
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
    assert text.count(old) == 1
    text = text.replace(old, new, 1)
ast.parse(text)
target = R / "_wf/codex-01a187fc/run_http_current_affected_20261113.py"
assert not target.exists()
target.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
proof = R / ".cache/p6-full-closure/early-portal-20261113/HTTP_FORMAL_ORCHESTRATION_PROOF.json"
assert not proof.exists()
proof.write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(), "current_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_byte_exact": True, "canonical845_unchanged": True,
    "changes": "Only exact HTTP source/pregate/eight actual paths/public capture adapter and actual4+87 prerequisites",
    "flags": "NO diagnostic/base/scope override", "not_executed_here": True
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("HTTP_FORMAL_COMPLETE_AFFECTED_PREPARED_NOT_EXECUTED")
