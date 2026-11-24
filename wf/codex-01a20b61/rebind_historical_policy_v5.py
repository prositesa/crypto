"""Install only the newly reviewed Windows-host consumer SHA, then preserve C13 driver."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
T = C / '_wf/claude-85437152/pregate.py'
O = C / '.cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v5-windows-evidence'
R = C / '.cache/integration/p7-local-evidence-adoption-01a20b62/v1/independent-review.json'
review_raw = R.read_bytes()
assert hashlib.sha256(review_raw).hexdigest() == 'bb7147202d124431b6a0c07d350a55c721c3710fd41f7f89e433c31311d76320'
review = json.loads(review_raw)
assert review['status'] == 'ACTUAL_SOURCE_CLOSED0' and review['open_findings'] == []
H = 'dcd66fa6561e22b641e307cc4d10576fff30549a'
raw = subprocess.check_output(['git', '-C', str(C), 'show', H + ':scripts/linux_cli_incident_retire.py'])
old = b'4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41'
new = b'314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157'
before = T.read_bytes()
assert not O.exists() and hashlib.sha256(before).hexdigest() == 'ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed'
assert hashlib.sha256(raw).hexdigest() == new.decode() and before.count(old) == 1
after = before.replace(old, new, 1)
tree = ast.parse(after)
node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'ARCHIVED_PIN_CONSUMER_SHA' for t in n.targets))
node.value = ast.copy_location(ast.Constant(old.decode()), node.value)
assert ast.dump(tree, include_attributes=False) == ast.dump(ast.parse(before), include_attributes=False)
driver = (C / '_wf/codex-01a20b61/check_historical_pin_tool_v4.py').read_bytes()
driver = driver.replace(b'historical-pin-tool-v4-measured-parent', b'historical-pin-tool-v5-windows-evidence').replace(b'e36773bbba3a79642f21e4544bee3b059f586bd0', H.encode())
anchor = b'scan_case("previous-qualified-cc65-consumer-is-not-current-reviewed-source"'
assert driver.count(anchor) == 1
extra = b'scan_case("previous-qualified-e367-consumer-is-not-current-reviewed-source", raw=git_object("e36773bbba3a79642f21e4544bee3b059f586bd0", CONSUMER), failures=2, notes=0, reads=0)\n'
driver = driver.replace(anchor, extra + anchor, 1)
out = C / '_wf/codex-01a20b61/check_historical_pin_tool_v5.py'
assert not out.exists()
O.mkdir(parents=True)
(O / 'pregate-before.py').write_bytes(before)
(O / 'pregate-after.py').write_bytes(after)
(O / 'ACTUAL-REBIND.json').write_text(json.dumps({'status': 'ACTUAL_SINGLE_REVIEWED_CONSUMER_REBIND', 'source_head': H, 'source_review_sha256': hashlib.sha256(review_raw).hexdigest(), 'before_sha256': hashlib.sha256(before).hexdigest(), 'after_sha256': hashlib.sha256(after).hexdigest(), 'consumer': new.decode(), 'all_other_AST_and_raw_bytes_held': True, 'actual_controls': 'PENDING13', 'runtime_native_phase_accepted': False}, indent=2) + '\n', encoding='utf-8')
out.write_bytes(driver)
assert T.read_bytes() == before
T.write_bytes(after)
print(json.dumps({'status': 'ACTUAL_REBIND_DONE_CONTROLS_NEXT', 'tool_sha256': hashlib.sha256(after).hexdigest(), 'driver': str(out)}))
