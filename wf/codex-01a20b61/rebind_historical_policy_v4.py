"""Rebind only the actual reviewed consumer; preserve the complete finite policy."""
import ast
import hashlib
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
T=C/'_wf/claude-85437152/pregate.py'
O=C/'.cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v4-measured-parent'
R=C/'.cache/integration/p7-lock-parent-adoption-01a20b62/v1/independent-review.json'
if hashlib.sha256(R.read_bytes()).hexdigest()!='f1a18d5480e56f78ad92f3861a62f8d370a6e36e3f1e17e408d912bb8a5f8f6b':raise RuntimeError('Actual source review mismatch')
head='e36773bbba3a79642f21e4544bee3b059f586bd0'
raw=subprocess.check_output(['git','-C',str(C),'show',head+':scripts/linux_cli_incident_retire.py'])
new=b'4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41'
old=b'72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b'
before=T.read_bytes()
if O.exists() or hashlib.sha256(before).hexdigest()!='43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247' or hashlib.sha256(raw).hexdigest()!=new.decode() or before.count(old)!=1:
    raise RuntimeError('Require unused output and exact current reviewed tool/source')
after=before.replace(old,new,1)
if hashlib.sha256(after).hexdigest()!='ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed':raise RuntimeError('Unexpected policy delta')
a=ast.parse(after)
node=next(n for n in a.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ARCHIVED_PIN_CONSUMER_SHA' for t in n.targets))
node.value=ast.copy_location(ast.Constant(old.decode()),node.value)
if ast.dump(a,include_attributes=False)!=ast.dump(ast.parse(before),include_attributes=False):raise RuntimeError('Policy predicates/guards changed')
O.mkdir(parents=True)
(O/'pregate-before.py').write_bytes(before)
(O/'pregate-after.py').write_bytes(after)
driver=(C/'_wf/codex-01a20b61/check_historical_pin_tool_v3.py').read_bytes()
driver=driver.replace(b'historical-pin-tool-v3-central-clock',b'historical-pin-tool-v4-measured-parent').replace(b'b9f4383aabb7d1e8dd11b2e149edb893a3632bf4',head.encode())
anchor=b'scan_case("previous-consumer-with-direct-metadata-clock"'
if driver.count(anchor)!=1:raise RuntimeError('Unexpected real controls driver')
extra=b'scan_case("previous-qualified-cc65-consumer-is-not-current-reviewed-source", raw=git_object("cc65b761f283a0f2f3a05a7db52199abe2ef1ab7", CONSUMER), failures=2, notes=0, reads=0)\n'
driver=driver.replace(anchor,extra+anchor,1)
out=C/'_wf/codex-01a20b61/check_historical_pin_tool_v4.py'
if out.exists():raise RuntimeError('Preserve actual controls driver')
out.write_bytes(driver)
if T.read_bytes()!=before:raise RuntimeError('Concurrent tool writer')
T.write_bytes(after)
print('Actual reviewed4d source rebound ONLY; complete policy/ordinary guards held; actual12 controls next')
