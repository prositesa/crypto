from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');SOURCE=ROOT/'.claude/worktrees/wf_9d669769-6a3-9';HERE=ROOT/'.cache/p6-full-closure/si5-auth-echo-remedy-20261031'
HERE.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
names=['src/trader_safebox/gate/websock.py','tests/safebox/gate/test_websock.py']
pins={name:sha(SOURCE/name) for name in names}
assert pins[names[0]]=='512cc99f63151b4184f4cd6ddb2eae1be1e2bfe7a6cbebff55512db7db57de8c'.replace('a6cbebff','a6cbefbf')
claim=dict(format='p5.si5-session-auth-echo-owner-remedy.v1',owner='ROOT01a187fc/win-naji; parent-only cache source',source_basis=subprocess.check_output(['git','rev-parse','HEAD'],cwd=SOURCE,encoding='utf-8').strip(),finding='KIMI-SI5-WS-01 from original independent review; actual current _logon still returns empty secret tuple for Bybit/OKX despite changed file SHA',before_CAS=pins,existing_only=names,new_only=[],scope='Keep exact native sent authentication values once per logon for session withholding; API id/passphrase/signature never relayed, including encoded/nested JSON echoes. Preserve exact outbound auth fields/builders/signing once/closed grammar, normal login/subscription/ping, gaps/clock/budgets/no network production requests. Synthetic existing loopback fixtures ONLY; no key files or actual credentials. Reject ambiguous malformed auth echo input conservatively without exposing payload. No new exchange operations or Core writes.',effective_plan='P5AM5/SI fef05b2e/SI5 SG1 secret boundary and FV6240; full5+6 ROOT takeover/parallel, old Kimi review read-only complete not active source lease.',goal='Separate bounded SI5 bugfix PR on ordinary branch after parent cache/static/native qualification; not mix in E17 goal. Parent owns gates/review/merge. Source two-file cache only until explicit adoption.',native='FIRST causal regression then remedy/affected old loopback/grammar+architecture; exact original review/failures retained. No actual venue/LIVE/paid/router changes.',phase_closed=False)
(HERE/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
for name in names:
    p=HERE/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((SOURCE/name).read_bytes())
p=ROOT/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines();row='| P5 SI5 session authentication echo boundary | ROOT01a187fc / win-naji; parent cache-only two-file source | CLAIMED before source for existing KIMI-SI5-WS-01: current websock512cc still drops Bybit/OKX session-secret tuple. Preserve actual signed values/closed grammar/normal control flow; new synthetic TLS echo+gap controls and source/encoded JSON withholding. Separate bugfix goal/branch/native/review; no credentials/actual venue/LIVE. |'
assert not any(l.startswith('| P5 SI5 session authentication echo boundary |') for l in lines)
idx=next(i for i,l in enumerate(lines) if l.startswith('| P5 E17 actual read-service composition |'));lines.insert(idx+1,row)
for i,l in enumerate(lines):
    if l.startswith('- **Phase5 CURRENT FULL CLOSURE'):lines[i]+=' Existing independent KIMI-SI5-WS-01 still applies to current websock512cc; parent claims isolated two-file cache-only remedy before source, no overlap with E17/P0/Root witness.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p5): claim existing SI5 authentication echo finding'],['git','push','origin','main']]:subprocess.run(args,cwd=ROOT,check=True)
print(json.dumps(dict(claim_sha256=sha(HERE/'CLAIM.json'),pins=pins)),flush=True)
