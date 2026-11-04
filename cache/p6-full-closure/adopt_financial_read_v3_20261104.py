from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=root/'.claude/worktrees/project-status-remaining-dd262f'
packet=root/'.cache/p6-full-closure/p5-financial-wait-integration-20261104/captured-read-budget-v3'
run=root/'.cache/p5-financial-read-drift-baseline1/P5-FINANCIAL-READ-DRIFT-CAUSAL-ARM-router-result.json'
actual=json.loads(run.read_text(encoding='utf-8'))
assert actual['exit']==1 and not actual['after'] and actual['pack_exact_frozen_Git_tree']
assert actual['summary']['steps']['pytest-B']['report']['outcomes']=={'failed':2}
assert actual['summary']['router']['removed']
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='9c33209f15e66754040f41697e4bd08354105c55'
subprocess.run(['git','switch','-c','codex/p5-financial-read-wait'],cwd=work,check=True)
ready=json.loads((packet/'SOURCE_READY.json').read_text(encoding='utf-8'))
names=list(ready['files'])
for name,info in ready['files'].items():
    current=hashlib.sha256((work/name).read_bytes()).hexdigest()
    assert current in {info['sha256'],info.get('v2_sha256')},(name,current)
    raw=(packet/'files'/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==info['sha256']
    (work/name).write_bytes(raw)
out=packet/'root-adoption'
out.mkdir(exist_ok=False)
checks=[]
python=str(root/'.venv/Scripts/python.exe')
for mode in [('ruff','check','--no-cache'),('ruff','format','--no-cache','--check'),('mypy','--cache-dir',str(out/'mypy-cache'))]:
    result=subprocess.run([python,'-I','-m',*mode,*names],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'static-{len(checks)}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':result.returncode})
    if result.returncode:
        break
proof={'actual_original_causal':'73aARM1FAILa686/source2045ZIPd339/cleanupheld','actual_v2_causal':'9c332ARM2FAILf96e1/None5000/2045ZIP6a6a/cleanupheld','adopted':'e6f5d821315lines/old9allASTheld/new12total','checks':checks,'native':'NEXT actualrepaired12+affectedoriginalOMS/nativefinancialscope','phase_closed':False}
(out/'ADOPTION-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks),checks
path=work/'docs/HANDOFF.md'
old=path.read_bytes()
lines=old.decode('utf-8').splitlines()
matches=[i for i,line in enumerate(lines) if line.startswith('- **P5 financial read drift REVIEW BASELINE WIP ')]
assert len(matches)==1
lines[matches[0]]='- **P5 financial read/prepare captured-budget remedy CURRENT (ROOT01a187fc / win-naji):** Actualoriginal73aARM1FAILa686 andv2reviewbaseline9c332ARM2FAILf96e1(None/5000) atreturned.wait1 preserved/source+pack+cleanupheld. Adoptv3e6f5OMS capturednativepositivebudget/readonlydriftcap/Repoexplicitwait,315allcode+tests/12cases/static3GREEN. Zeroargfinancialverify ignoresbudgetvalues withonlyknownfieldseal added; allfinancialwrite/postcommit/lockfunctionsASTheld/no latecommitrollbackclaim. SAMEde1eef boundedsourceCLOSED0/nativeMAJORpending; Rootactualrepaired12+oldaffected/gates/finalSIZE/mainNEXT. Baselinev2notqualified/old9testoraclesunchanged; wholefinancialwait/EngineasyncwiringseparategoalsOPEN.'
assert path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',*names],cwd=work,check=True)
subprocess.run(['git','commit','-m','fix(execution): pin finite native read budgets without altering write fences'],cwd=work,check=True)
proof['head']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
(out/'ADOPTION-STATIC.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
