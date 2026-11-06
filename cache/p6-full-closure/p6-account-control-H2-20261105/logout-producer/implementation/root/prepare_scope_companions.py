from pathlib import Path
import ast
from dataclasses import asdict
import hashlib
import json
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
HERE=Path(__file__).resolve().parent
UID=HERE.parent/'uid/v3/files'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
sys.path.insert(0,str(WORK))
from tests.architecture.rules.scope import apply_grants, scan_scope_law
from tests.architecture.rules.scope_brain import EARLY_BRAIN_GRANTS
from tests.architecture.rules.scope_sb import SB_GRANTS

names=['src/trader_safebox/attestd/account_core_rpc.py','src/trader_harness/supervisor/account_control.py']
pins={n:sha(UID/n) for n in names}
rules=['tests/architecture/rules/scope_sb.py','tests/architecture/rules/scope_brain.py']
expected_pins=['72797e4fab915d106990d792c9592975696190bcf90d8f65037d53b778dbe346','32e34e626a54122c1d2a77843130b60c53f32632b2a152f96c084f8f32a22ce1']
assert [sha(WORK/n) for n in rules]==expected_pins
findings=[]
for name in names:
    findings.extend(scan_scope_law(ast.parse((UID/name).read_text(encoding='utf-8')),name))
ungranted=apply_grants(findings,SB_GRANTS+EARLY_BRAIN_GRANTS)
expected={(names[0],'SCOPE-NET','calls sock_connect'),(names[0],'SCOPE-NET','calls sock_sendall'),
          (names[1],'SCOPE-NET','calls open_unix_connection')}
assert {(x.path,x.rule,x.detail) for x in ungranted}==expected
out=HERE/'scope-companion-v1'
out.mkdir()
proof={'status':'ACTUAL_FROZEN_UID_V3_AST_FINDINGS_ONLY; no native/whole architecture/phase acceptance',
       'before_rule_pins':dict(zip(rules,expected_pins,strict=True)),
       'actual_source_pins':pins,'raw_findings':[asdict(f) for f in findings],
       'actual_ungranted_findings':[asdict(f) for f in ungranted],
       'classification':'New exact NET grants are PERMISSION_WIDENING, at least CORE/TW7 and receipts; SAFE_BOX classification retained where applicable. No gate/review/release waiver.',
       'basis':'Exact frozen UIDV3 source and actual current PR48 grant tables; no guessed filenames or ignored grants. Full assembled native architecture and runtime wrong-peer/path/purpose/mutation proof remain required.'}
(out/'BEFORE_ACTUAL_SOURCE_FINDINGS.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
sb=(WORK/rules[0]).read_text(encoding='utf-8')
anchor='SB_GRANTS: tuple[Grant, ...] = (\n'
rows=''
for detail,reason in [
 ('calls sock_connect','Connect only to fixed Core context status.sock for distinct ACCOUNTOP current/claim/cancel/complete; authenticate native Core1001 before bytes.'),
 ('calls sock_sendall','Send only closed ACCOUNTOP frames on the authenticated owned Core1001 context channel; never borrow STATUS purpose or report effect authority.'),
]:
    rows+='    Grant(\n        '+repr(names[0])+',\n        "SCOPE-NET",\n        '+repr(detail)+',\n        SB_PLAN + " 4.7; brain-design AMENDMENT 6 B6/B7 HUMAN account operation",\n        '+repr(reason)+',\n    ),\n'
assert sb.count(anchor)==1
sb=sb.replace(anchor,anchor+rows)
brain=(WORK/rules[1]).read_text(encoding='utf-8')
anchor='    Grant(\n        "src/trader/sys/service/brain_status_rpc.py",'
assert brain.count(anchor)==3
row=('    Grant(\n        '+repr(names[1])+',\n        "SCOPE-NET",\n        "calls open_unix_connection",\n'
     '        BRAIN_PLAN + " B6 official logout/REMOVE; AMENDMENT 6 B6/B7 attestd",\n'
     '        "Connect only to fixed attestd endpoint; verify native UID1120 before STATUS or distinct HUMAN ACCOUNTOP bytes.",\n    ),\n')
brain=brain.replace(anchor,row+anchor,1)
brain=brain.replace('in the service. Current STATUS adds only its exact named local socket operations below.',
                    'in the service. STATUS and distinct closed ACCOUNTOP messages use only the exact named\nlocal native endpoints below; neither purpose supplies authority for the other.')
brain=brain.replace('BRAIN_PLAN + " AMENDMENT 6; B6/B7 current STATUS",','BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP",')
brain=brain.replace('Accept only the owned local STATUS listener; native peer is checked before any request.',
                    'Accept only the owned Core context listener; peer1120 precedes closed STATUS or distinct ACCOUNTOP dispatch.')
brain=brain.replace('Return bounded STATUS facts after actual pending-owner and kernel-peer revalidation.',
                    'Return bounded STATUS facts or exact ACCOUNTOP current/claim/cancel/complete ACK after native peer and purpose-owner checks.')
brain=brain.replace('Create only the fixed protected context STATUS socket as Core:brainrun mode0660.',
                    'Create only the fixed protected context socket as Core:brainrun mode0660; STATUS and ACCOUNTOP retain separate authority checks.')
brain=brain.replace('Exact local attestd/core-link/sign-in/current-STATUS rows; no process or restricted grants.',
                    'Exact local attestd/core-link/sign-in/STATUS and distinct ACCOUNTOP rows; no process or restricted grants.')
for name,text in zip(rules,[sb,brain],strict=True):
    target=out/'files'/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(text,encoding='utf-8',newline='\n')
assert pins=={n:sha(UID/n) for n in names}
assert [sha(WORK/n) for n in rules]==expected_pins
print(json.dumps({'ungranted':len(ungranted),'cache_drafts':str(out),'native':'UNRUN'}),flush=True)
