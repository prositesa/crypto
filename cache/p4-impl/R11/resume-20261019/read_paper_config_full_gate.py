"""Read actual full gate reports and source945; do not rerun tests."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess
ROOT=Path(__file__).resolve().parents[4];HERE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
freeze_raw=(HERE/'paper-config-full-gate-freeze.json').read_bytes();freeze=json.loads(freeze_raw)
finite=json.loads((HERE/'paper-config-root-finite-runtime-evidence.json').read_bytes())
gate_dir=ROOT/'.cache/linux-gate/R11-PAPER-CONFIG-CUSTODY/run-0001'
gate=json.loads((gate_dir/'summary.json').read_bytes());assert gate['verdict']=='GREEN' and not gate['findings'],gate.get('findings')
assert freeze['head']==gate['head']=='320b60cd56db5f55142aba3cf87b514921d52ae4'
assert len(freeze['files'])==945 and freeze['source8StillExact']
after={}
for name,before in freeze['files'].items():
 path=ROOT/name;assert path.is_file() and not path.is_symlink() and not path.is_junction(),name
 assert path.resolve(strict=True)==path.absolute(),name
 raw=path.read_bytes();after[name]={'bytes':len(raw),'sha256':sha(raw)}
 assert after[name]==before,name
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==freeze['head']
assert not git('status','--porcelain')
assert set(git('ls-files','-z').split('\0'))-{''}==set(freeze['files'])
prior_dir=ROOT/'.cache/linux-gate/SYNC-OPENAI-BOUNDARY/run-0002'
prior=json.loads((prior_dir/'summary.json').read_bytes())
new_delta=finite['windows']['newCommonCases']+finite['crossOS']['linuxNewNative'];assert new_delta==51
for leg in ('pytest-A','pytest-B'):
 expected={**prior['counts'][leg],'passed':prior['counts'][leg]['passed']+new_delta}
 assert gate['counts'][leg]==expected,(leg,gate['counts'][leg],expected)
def result(path):
 lines=path.read_text(encoding='utf8').splitlines();matches=[line.removeprefix('LINUX-GATE-RESULT ') for line in lines if line.startswith('LINUX-GATE-RESULT ')]
 assert len(matches)==1,str(path)
 return json.loads(matches[0])
tools=result(gate_dir/'tools.log');old_tools=result(prior_dir/'tools.log')
assert tools['steps']['mypy']['errors']==old_tools['steps']['mypy']['errors']
assert len(tools['steps']['mypy']['errors'])==6
assert all(row['exit']==0 for name,row in tools['steps'].items() if name!='mypy')
for leg in ('A','B'):
 rr=result(gate_dir/('pytest-'+leg+'.log'))
 assert rr['steps']['snapshot']['exit']==rr['steps']['install']['exit']==0
 step=rr['steps']['pytest-'+leg];assert step['exit']==1 and step['report']['exit_status']==1
 assert step['report']['outcomes']==gate['counts']['pytest-'+leg]
 assert not step['report']['deselected']
raws={}
for name in ('summary.json','observed-ledger.json','failures.json','tools.log','pytest-A.log','pytest-B.log'):
 p=gate_dir/name;raw=p.read_bytes();raws[p.relative_to(ROOT).as_posix()]={'bytes':len(raw),'sha256':sha(raw)}
owned=json.loads((HERE/'paper-config-actual-freeze.json').read_bytes())['owned8']
for name,before in owned.items():assert after[name]==before,name
receipt={'schema':'same-r11-paper-config-full-gate-final-runtime-review-v1','at':datetime.now(timezone.utc).isoformat(),'head':freeze['head'],'helper_sha256':sha(Path(__file__).read_bytes()),'freeze_sha256':sha(freeze_raw),'all945BeforeAfterCurrentExact':True,'owned8':owned,'counts':gate['counts'],'verdict':gate['verdict'],'findings':gate['findings'],'ledger_sha256':gate['ledger_sha256'],'newActualCasesFromFinite':51,'actualNewPassDeltaEachLeg':51,'mypy6ExactlyKnown':True,'finiteWindowsPassed':363,'finiteLinuxPassed':430,'rawReports':raws,'beforeLateAcceptedHandoffBookkeeping':True,'scope':'Finite configured-model custody only; full gate ledger-exact with original known failures/skips, no full R11/ENTRY/phase acceptance. FirstRED/INFRA and postgenesis/ABA coverage debt remain explicit.'}
with (HERE/'paper-config-full-gate-final-runtime-review.json').open('x',encoding='utf8',newline='\n') as out:json.dump(receipt,out,indent=2);out.write('\n')
print(json.dumps({'all945Exact':True,'verdict':gate['verdict'],'counts':gate['counts'],'newCasesEachLeg':51,'receipt':str(HERE/'paper-config-full-gate-final-runtime-review.json')}))
