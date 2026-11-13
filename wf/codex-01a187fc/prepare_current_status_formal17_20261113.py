"""Bind actual seventeen affected paths to the unchanged formal receipt wrapper."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113"
pg = json.loads((B / "current-status-data-pregate/RESULT.json").read_bytes())
assert pg["head"] == "4a85291eb528a9ac8c8a77edcf2fe644fa5b62f7" and pg["exit"] == 0
scope = pg["actual_affected_paths"]
assert len(scope) == len(set(scope)) == 17
assert all(s.startswith("tests/") and "'" not in s and ".." not in s and not s.startswith("-") for s in scope)
original = R / "_wf/codex-01a187fc/run_portal_device_current_affected_20261113.py"
raw = original.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "b0e452fd03d5a2bfdf14b137a7de40f257abe614bb944b7e7b016ef043d14db5"
text = raw.decode("utf-8")
old_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_security.py']"
changes = [
    ("E = R / '.cache/p6-full-closure/early-portal-20261113'", "E = R / '.cache/p6-full-closure/canary-schedule-20261113'"),
    ("P = E / 'slot-fix-pregate'", "P = E / 'current-status-data-pregate'"),
    ("cc5f2684ed50518ff891cb483dadd519442f0ab4", "4a85291eb528a9ac8c8a77edcf2fe644fa5b62f7"),
    ("PRE-P6-PORTAL-DEVICE-A", "PRE-P6-CURRENT-STATUS-DATA-A"),
    ("run_device_source_pregate_2499_20261113.py", "run_p6_actual_source_counts_2501_2504_20261113.py"),
    ("09991ded4bbff7392b8f364fe4f1a44cfdd0fc1d215ce606f318d5b78b61d54d", "fa4bedf83c7a5c725d9b11eb0281dd3f1246fee3eeb26ca72c4c1bb3a321d979"),
    (old_scope, repr(scope)),
    (
        "assert HEAD == '4a85291eb528a9ac8c8a77edcf2fe644fa5b62f7'\n",
        "assert HEAD == '4a85291eb528a9ac8c8a77edcf2fe644fa5b62f7'\n"
        "focused_results = []\n"
        "for focused_label, expected_pass in [('DIAG-P6-CURRENT-STATUS-HEALTHY4-A', 4), ('DIAG-P6-CURRENT-STATUS-REMAINING128-A', 128)]:\n"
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
target = R / "_wf/codex-01a187fc/run_current_status_data_affected17_20261113.py"
assert not target.exists()
target.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
proof = B / "CURRENT_STATUS_FORMAL17_ORCHESTRATION_PROOF.json"
assert not proof.exists()
proof.write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(), "current_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    "inverse_byte_exact": True, "canonical845_unchanged": True, "actual_affected_paths": scope,
    "changes": "Only exact DATA source/pregate/actual17paths/public capture adapter and actual4+128 prerequisites",
    "flags": "NO diagnostic/base/scope override", "not_executed_here": True
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("CURRENT_STATUS_FORMAL17_PREPARED_NOT_EXECUTED")
