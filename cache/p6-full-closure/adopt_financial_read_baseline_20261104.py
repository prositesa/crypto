from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f')
packet=root/'.cache/p6-full-closure/p5-financial-wait-integration-20261104/future-completion-event-v2'
preflight=json.loads((packet/'ROOT-MAIN-INPUT-PREFLIGHT.json').read_text(encoding='utf-8'))
assert preflight['differences']=={} and preflight['declared17']==17
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='cba0d47a45c69c9ee6c73ae7dc1d04db8f8baa2d'
subprocess.run(['git','switch','-c','codex/p5-financial-read-wait-baseline','main'],cwd=work,check=True)
baseline=json.loads((packet/'baseline-test-only/SOURCE_READY.json').read_text(encoding='utf-8'))
for name,pin in baseline['original_production_sha256'].items():
    assert hashlib.sha256((work/name).read_bytes()).hexdigest()==pin
name=baseline['new_test']
path=work/name
assert not path.exists()
data=(packet/'baseline-test-only/files'/name).read_bytes()
assert hashlib.sha256(data).hexdigest()==baseline['new_test_sha256']
path.write_bytes(data)
path=work/'docs/HANDOFF.md'
old=path.read_bytes()
text=old.decode('utf-8')
prefix='- **P5 E17 native financial writer-wait integration CLAIM '
lines=text.splitlines()
matches=[i for i,line in enumerate(lines) if line.startswith(prefix)]
assert len(matches)==1
lines[matches[0]]='- **P5 E17 original financial prepare causal baseline (ROOT01a187fc / win-naji):** Currentmain17declaredinputpins EXACT1b authoredclosure; originalOMSf74e/Repo07dd productionheld. Adopt ONLYnewtestd9da52 sourcev2oneblockedrealwriterselector; cleanupFuture-donecallback/release/reap/noDB/RAMeffects intact. NativeoriginalONEcaseNEXT before anyproductionremedy. Other8newtestsUNRUN; productionv2UNADOPTED/SAMEjournalmutablewaitfindingOPEN; writer-lock/latecommit/postcommitfences remainseparateasyncownergoal/no wholefinancialdeadline orphaseclaim.'
assert path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',name],cwd=work,check=True)
subprocess.run(['git','commit','-m','test(execution): capture blocked native OMS prepare wait'],cwd=work,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip())
