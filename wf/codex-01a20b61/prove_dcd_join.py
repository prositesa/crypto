"""Exact terminal-returned host-reader and lock-parent consumer on coherent P6."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
H='68bf72a62c77ee23ad7b4630254b0bb85bd925ec'
I='dcd66fa6561e22b641e307cc4d10576fff30549a'
PINS={'scripts/linux_cli_incident_retire.py':'314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157','tests/unit/scaffold/test_linux_cli_incident_lock_contract.py':'9bf5e8f89ab0f5f217a3687e17c0cda819c8874534e4bdfe55ae1d337d457a91'}
DOCS={'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
O=C/'.cache/integration/p6-phase-join-01a20b61/coherent-dcd-join-v1'
ROW='- **P6-CURRENT-DCD-ORDINARY-JOIN-20261124:** explicit P7 RETURN19a9a3d366 afteractualguardedDCDretirementD10F/Rootverificationedda permits exact2sourceadoption onto68bf. Helper314/test9bf exactDCD/sourcebb71/guard8a62; source17/Graph/ClockGateD52/financial/private/allotherproducttestsheld. ActualDCD fullaffectedB1540GREEN/A40GREEN/a9b0+611e reused, source0/toolV5e6 C13review869 held. Currentcarrier nowhascurrentfiniteconsumer314; old72fcohortblocker resolved without stalecopy or duplicatequalifier/SSH. Three docs-only conflicts archived andBOTHhistorieskept. Old81ddnamespace actuallyremoved; test2dedicatedP7native55active, no borrowing. Source17threeisolatedmutants/nativeDEFAULTCACHE/actualcurrentclosure/wheels/pins/P5H3+financialresolution remain; productionbudgetsNone/HOLD, wholeB/A/native/PAPERrestart/all11+17/finaltrain/release/deploy OPEN.'
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--head',required=True);p.add_argument('--prepare',action='store_true');a=p.parse_args()
def git(*args):return subprocess.check_output(['git','-C',str(a.repo),*args])
def sha(raw):return hashlib.sha256(raw).hexdigest()
assert a.head==H and git('rev-parse','HEAD').decode().strip()==H and git('rev-parse','MERGE_HEAD').decode().strip()==I
review_raw=(C/'.cache/integration/p7-local-evidence-adoption-01a20b62/v1/independent-review.json').read_bytes()
assert sha(review_raw)=='bb7147202d124431b6a0c07d350a55c721c3710fd41f7f89e433c31311d76320'
review=json.loads(review_raw);assert review['status']=='ACTUAL_SOURCE_CLOSED0' and review['open_findings']==[]
for name,pin in PINS.items():
    raw=git('show',I+':'+name)
    assert sha(raw)==pin and (a.repo/name).read_bytes()==git('show',':'+name)==raw
native=next(ast.literal_eval(n.value) for n in ast.parse((a.repo/'scripts/linux_cli_incident_retire.py').read_bytes()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_NATIVE' for t in n.targets))
assert sha(native.encode())=='b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4'
assert sha(git('show',':scripts/linux_gate.py'))=='d52f82a70ded3fb8ec044900f429c1c28653d6f8ca2acf3b6839d099d8653182'
assert sha((C/'_wf/claude-85437152/pregate.py').read_bytes())=='e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628'
if a.prepare:
    assert not O.exists();O.mkdir(parents=True)
    assert {line.split('\t',1)[1] for line in git('ls-files','-u').decode().splitlines()}==DOCS
    for name in sorted(DOCS):
        dest=a.repo/name;raw=dest.read_bytes();(O/(Path(name).name+'.conflict-preserved')).write_bytes(raw)
        kept=[];state=0;count=0
        for line in raw.splitlines(keepends=True):
            if line.startswith(b'<<<<<<< '):assert state==0 and line.rstrip()==b'<<<<<<< HEAD';state=1
            elif line.rstrip()==b'=======':assert state==1;state=2
            elif line.startswith(b'>>>>>>> '):assert state==2 and line.rstrip()==b'>>>>>>> '+I.encode();state=0;count+=1
            else:kept.append(line)
        assert state==0 and count>0;dest.write_bytes(b''.join(kept))
    dest=a.repo/'docs/HANDOFF.md';t=dest.read_text(encoding='utf-8');assert ROW not in t;dest.write_text(ROW+'\n\n'+t,encoding='utf-8',newline='')
    subprocess.run(['git','-C',str(a.repo),'add','--',*sorted(DOCS)],check=True)
assert not git('ls-files','-u')
changed=set(git('diff','--cached','--name-only',H).decode().splitlines())
assert set(PINS)<=changed<=set(PINS)|DOCS
assert not git('diff','--name-only')
assert ROW in (a.repo/'docs/HANDOFF.md').read_text(encoding='utf-8')
proof={'status':'EXACT_TERMINAL_RETURNED_DCD_CURRENT_CONSUMER_ON_COHERENT_P6','prior':H,'incoming':I,'release_main':'19a9a3d366','files':PINS,'source_review_sha256':sha(review_raw),'Gate_D52_and_every_other_source_test_held':True,'native_b31_held':True,'current_finite_consumer314_adopted':True,'qualification_replayed':False,'whole_native_default_phase_release_deploy_accepted':False}
dest=O/'SOURCE-PROOF.json';raw=(json.dumps(proof,indent=2,sort_keys=True)+'\n').encode()
if dest.exists():assert json.loads(dest.read_bytes())==proof;raw=dest.read_bytes()
else:dest.write_bytes(raw)
print(json.dumps({'status':proof['status'],'sha256':sha(raw)}))
