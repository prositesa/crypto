from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*a): return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')=='320b60cd56db5f55142aba3cf87b514921d52ae4'
assert not git('status','--porcelain')
f=json.loads((HERE/'paper-config-full-gate-freeze.json').read_bytes());assert len(f['files'])==945
for n,r in f['files'].items(): assert sha((ROOT/n).read_bytes())==r['sha256'],n
red=HERE/'paper-config-owner-dispatch-known-red.json';assert sha(red.read_bytes())=='91cdbce1d3ec3aec93ddf8e2f4dad34dddaecf266f5f228c6f9667d68f067bdb'
stamp=datetime.now(timezone.utc).isoformat(); marker='ACTIVE SAME R11 owner-dispatch repair claim'
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21; SAME prior claim, no new lane.
  Original320b60cd full R11-PAPER-CONFIG-CUSTODY/run-0001 gate GREEN:
  each leg23316PASS/3collect/5failed/115skipped, exact existing ledger16pytest/4mypy/2skip.
  Historical GREEN is NOT feature acceptance. Genuine additional diagnostic
  R11-PAPER-CONFIG-OWNER-DISPATCH-DIAG/run-0001 RED proves actual HTTP callback
  class-activation donor ran once and factory returned Runtime with UNAVAILABLE
  model. Healthy real SystemClock/genesis control ACTIVE; original945 exact.
  KnownRED91cdbce1 retained; old acceptance reader superseded. Do not erase or
  relabel this failure or reuse historical gate as repair acceptance.
  Continue existing claim on ONLY3previouslyclaimed paths:
  src/trader/risk/paper_config.py;src/trader/admin/ctl/virtual_account.py;
  tests/unit/ctl/test_paper_config_wiring.py. Exact v11 candidates UNAPPLIED.
  API amendmentv5 886d0058/pins38fbfdf8; riskb4ddcf40/native58327f24/test52c3f3a2.
  Root review adopts same-file original finalizer retention, together with held
  register/activate/validator, original module-definition owner dispatch/core,
  owner stable storage/field and graph-method shadow guards. No product rule change.
 39proposed new controls are UNRUN, not passed evidence. Canonical all945
  unchanged before this HF/SAME2 claim bookkeeping. Other942 protected inputs
  stay unchanged apart from this HANDOFF. No ledger/limits relaxations.
  NEXT committhis claim+normalSYNC0, recordrootadoption and apply exact3reviewed
  bytes; actual statics/HYG, real diagnostic regression, affected Windows/Linux
  focused tests, then fresh sourcecommit+SYNC+945freeze+full authoritative gate.
  FullR11/ENTRY/effective18P/feeage/guard/recheck/durability remain INCOMPLETE;
  posthealthygenesis independent signing-negative SAMEloop and real positiveABA
  remain explicit coverageDEBT. Routerdeploy/LIVE permissions unchanged.

'''
backup=HERE/('paper-config-dispatch-claim-before-'+stamp.replace(':','').replace('.',''));backup.mkdir();records=[]
def write(p,new,old):
 assert p.read_bytes()==old,'concurrent update'
 (backup/(('memory-' if p.parent.name=='memory' else '')+p.name)).write_bytes(old)
 assert p.read_bytes()==old,'concurrent update before write'
 p.write_bytes(new);records.append({'path':str(p),'before':sha(old),'after':sha(new)})
p=ROOT/'docs/HANDOFF.md';old=p.read_bytes();assert marker.encode() not in old
anchor=b'- ACTIVE SAME R11 paper-config finite checkpoint ';assert old.count(anchor)==1
pos=old.index(anchor);new=old[:pos]+note.encode()+old[pos:]
a=b'ACTUAL native configured-model custody5source/3tests finiteWindows363PASS/Linux430PASS,945exact/APIv5; full R11-PAPER-CONFIG-CUSTODY gate NEXT then selected publication and same-task original effectiveconfig/guard integration;'
b=b'ACTIVE SAME owner-dispatch repair3claimedpaths, v11 UNAPPLIED; historical320 fullgate GREEN23316/leg but real dispatch diagnostic RED91cdbce1 blocks acceptance; claimcommit+SYNC then rootapply/statics/regression/newfocused/newgate;'
assert new.count(a)==1;new=new.replace(a,b,1);write(p,new,old)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=mem/name;old=p.read_bytes();assert marker.encode() not in old;pos=old.index(b'CURRENT ')
 write(p,old[:pos]+f'CURRENT {stamp} SAME owner-dispatch repair; historical GREEN and genuine diagnostic RED preserved.\n'.encode()+note.encode()+old[pos:],old)
receipt={'schema':'same-r11-owner-dispatch-claim-v1','at':stamp,'head':git('rev-parse','HEAD'),'files':records,'all945ExactBeforeBookkeeping':True,'sourceEdits':0,'featureAccepted':False,'knownRed':sha(red.read_bytes()),'next':'claim commit+normalSYNC0 thenrootapply3'}
with (HERE/'paper-config-owner-dispatch-claim.json').open('x',encoding='utf8') as s:json.dump(receipt,s,indent=2);s.write('\n')
print(json.dumps(receipt))
