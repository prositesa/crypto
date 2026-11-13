"""Bind unchanged formal receipt orchestration to the repaired automatic owner."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
original = R / "_wf/codex-01a187fc/run_portal_device_current_affected_20261113.py"
raw = original.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "b0e452fd03d5a2bfdf14b137a7de40f257abe614bb944b7e7b016ef043d14db5"
text = raw.decode("utf-8")
before_scope = "['tests/architecture', 'tests/hardening', 'tests/unit/dash/test_device_sources.py', 'tests/unit/dash/test_devices.py', 'tests/unit/domain/test_portal_devices.py', 'tests/unit/domain/test_portal_security.py']"
after_scope = "['tests/architecture', 'tests/integration/brain/test_core_runner_loopback.py', 'tests/unit/brain', 'tests/unit/service']"
changes = [
    ("E = R / '.cache/p6-full-closure/early-portal-20261113'", "E = R / '.cache/p6-full-closure/canary-schedule-20261113'"),
    ("P = E / 'slot-fix-pregate'", "P = E / 'auto02-repair-pregate'"),
    ("cc5f2684ed50518ff891cb483dadd519442f0ab4", "2dd641ae70db1cfbbe35b550e4505c8612bfaca5"),
    ("PRE-P6-PORTAL-DEVICE-A", "PRE-P6-AUTO02-A"),
    ("run_device_source_pregate_2499_20261113.py", "run_canary_source_pregate_2495_20261113.py"),
    ("09991ded4bbff7392b8f364fe4f1a44cfdd0fc1d215ce606f318d5b78b61d54d", "a7735fa2a0809b523ddb83b5cd1f5b78d059ec7d8385bd79151085f3fbbe680d"),
    (before_scope, after_scope),
    (
        "assert HEAD == '2dd641ae70db1cfbbe35b550e4505c8612bfaca5'\n",
        "assert HEAD == '2dd641ae70db1cfbbe35b550e4505c8612bfaca5'\n"
        "focused_path = E / 'DIAG-P6-AUTO02-REPAIRED1-A/ROOT_ACTUAL_RESULT.json'\n"
        "focused = json.loads(focused_path.read_bytes())\n"
        "assert focused['head'] == HEAD and focused['outcomes'] == {'passed': 1} and focused['exit'] == 0\n"
        "assert focused['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and focused['included_RAW_and_all_metadata_before_after_exact']\n",
    ),
    (
        "'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True",
        "'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True, 'protected_physical':before['protected_physical'], 'repaired1_result_sha256':sha(focused_path.read_bytes())",
    ),
]
for old, new in changes:
    assert text.count(old) == 1, old
    text = text.replace(old, new, 1)
ast.parse(text)
destination = R / "_wf/codex-01a187fc/run_auto02_current_affected_20261113.py"
assert not destination.exists()
destination.write_text(text, encoding="utf-8", newline="\n")
inverse = text
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse.encode("utf-8") == raw
evidence = R / ".cache/p6-full-closure/canary-schedule-20261113/AUTO02_FORMAL_ORCHESTRATION_PROOF.json"
assert not evidence.exists()
evidence.write_text(json.dumps({
    "original_sha256": hashlib.sha256(raw).hexdigest(),
    "current_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    "inverse_byte_exact": True,
    "changes": "Exact automatic-owner head, pregate, four actual paths, metadata capture adapter and repaired1 prerequisite only",
    "canonical845unchanged": True,
    "flags": "NO diagnostic/base/scope override",
    "not_executed_here": True,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("AUTO02_FORMAL_ORCHESTRATION_PREPARED_NOT_EXECUTED")
