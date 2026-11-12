from pathlib import Path
import ast
import hashlib
import json

R=Path('C:/Users/NSDAA/CRYPTO')
D=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
def io(p):
    assert p.is_absolute() and p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\'+str(p))
old=R/'_wf/codex-01a187fc/run_si9b_prepare_current_once.py'
o0_raw=io(D/'ACTUAL-SI9B-PREPARE1D-ARM-A/ROOT_ACTUAL_O0_RESULT.json').read_bytes()
assert hashlib.sha256(o0_raw).hexdigest()=='e15aacdf9a32605f968dc3c1af02464c4418e84ad2cba9a58f5b90720a41a25e'
s=old.read_text(encoding='utf-8')
changes={
'Execute the original governed native prepare once, after actual transfer identity join.':'Execute the original governed read-only observe once after the user-reported router fault.',
"LABEL = 'ACTUAL-SI9B-PREPARE1D-ARM-A'":"LABEL = 'ACTUAL-SI9B-CONTINUITY1D-ARM-A'",
"'--root-control', 'si9b-prepare'":"'--root-control', 'si9b-observe'",
'ONE_ORIGINAL_GOVERNED_NATIVE_PREPARE_600S_ROUTE_B_OBSERVATION_ONLY':'ONE_ORIGINAL_GOVERNED_NATIVE_OBSERVE_90S_ROUTE_B_CONTINUITY_ONLY',
'Judge actual O0 and full tar digest/layout before any user U1 command':'Join current observation to original O0 IDs/owned record, never adopt a fresh layout; tar hash not repeated',
'ACTUAL_GOVERNED_SI9B_PREPARE_STARTED':'ACTUAL_GOVERNED_SI9B_CONTINUITY_STARTED',
'ACTUAL_GOVERNED_SI9B_PREPARE_TERMINAL':'ACTUAL_GOVERNED_SI9B_CONTINUITY_TERMINAL',
'TERMINAL_READ_ACTUAL_NATIVE_RECEIPT_BEFORE_O0_ACCEPTANCE':'TERMINAL_READ_ACTUAL_NATIVE_RECEIPT_BEFORE_CONTINUITY_ACCEPTANCE',
}
for a,b in changes.items():
    assert s.count(a)==1,a
    s=s.replace(a,b)
insertion="""o0_raw = io(D / 'ACTUAL-SI9B-PREPARE1D-ARM-A/ROOT_ACTUAL_O0_RESULT.json').read_bytes()
assert sha(o0_raw) == 'e15aacdf9a32605f968dc3c1af02464c4418e84ad2cba9a58f5b90720a41a25e'
assert json.loads(o0_raw)['status'] == 'ACTUAL_O0_PREPARED_ACCEPTED_FOR_U1_ONLY'
"""
assert s.count("post_raw = io(")==1
s=s.replace('post_raw = io(',insertion+'post_raw = io(',1)
assert "'--root-control', 'si9b-prepare'" not in s
ast.parse(s)
compile(s,'run_si9b_continuity_current_once.py','exec')
p=R/'_wf/codex-01a187fc/run_si9b_continuity_current_once.py'
if p.exists():
    assert p.read_text(encoding='utf-8')==s
else:
    p.write_text(s,encoding='utf-8')
e=io(D/'router-fault-continuity-20261112')
if e.exists():
    assert list(e.iterdir())==[]
else:
    e.mkdir()
data={'source':'User RouterOS terminal messages, projection only; no supout contents read','router_reported_time':'2026-11-11 17:36:31','message':'Automatic supout.rif file generated due to service malfunction','copy_destination':'nvme1/trader-vps-si9b-9d92eeda-arm64.tar','file_print_result':'EMPTY','copy_execution':'NOT_REPORTED','original_O0_sha256':hashlib.sha256(o0_raw).hexdigest(),'action':'Original read-only si9b-observe90, same1d source and original335 tests retained, no prepare/transfer/role/RouterOS mutation','helper_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'continuity':'PENDING'}
(e/'USER_EVENT_AND_RELEASE.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
print('READONLY_OBSERVE_PREPARED',data['helper_sha256'])
