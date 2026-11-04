from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=root/'.claude/worktrees/project-status-remaining-dd262f'
packet=root/'.cache/p6-full-closure/p5-financial-wait-integration-20261104'
v2=packet/'future-completion-event-v2'
v3=packet/'captured-read-budget-v3'
original=json.loads((root/'.cache/p5-financial-read-baseline1/P5-FINANCIAL-READ-ORIGINAL-CAUSAL-ARM-router-result.json').read_text(encoding='utf-8'))
assert original['exit']==1 and not original['after'] and original['pack_exact_frozen_Git_tree']
assert original['summary']['steps']['pytest-B']['report']['outcomes']=={'failed':1}
assert original['summary']['router']['removed']
assert 'assert returned.wait(1)' in (root/'.cache/p5-financial-read-baseline1/P5-FINANCIAL-READ-ORIGINAL-CAUSAL-ARM-router.log').read_text(encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=work)==b''
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()=='73a04a3cdead77487e6607b354ca16a1871df574'
subprocess.run(['git','switch','-c','codex/p5-financial-read-drift-baseline'],cwd=work,check=True)
ready=json.loads((v2/'SOURCE_READY.json').read_text(encoding='utf-8'))
names=['src/trader/execution/oms.py','src/trader/store/repos/risk_publication.py']
for name in names:
    assert hashlib.sha256((work/name).read_bytes()).hexdigest()==ready['files'][name]['before_sha256']
    raw=(v2/'files'/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==ready['files'][name]['sha256']
    (work/name).write_bytes(raw)
name='tests/unit/service/test_financial_read_wait.py'
assert hashlib.sha256((work/name).read_bytes()).hexdigest()==ready['files'][name]['sha256']
drift=json.loads((v3/'drift-test-only-against-v2/SOURCE_READY.json').read_text(encoding='utf-8'))
data=(v3/'drift-test-only-against-v2/files'/name).read_bytes()
assert hashlib.sha256(data).hexdigest()==drift['test_sha256']
(work/name).write_bytes(data)
names.append(name)
path=work/'docs/HANDOFF.md'
old=path.read_bytes()
lines=old.decode('utf-8').splitlines()
matches=[i for i,line in enumerate(lines) if line.startswith('- **P5 E17 original financial prepare causal baseline ')]
assert len(matches)==1
lines[matches[0]]='- **P5 financial read drift REVIEW BASELINE WIP (ROOT01a187fc / win-naji):** Actualoriginal73a/2045ZIPd339 ONEARM1FAILa686 atreturned.wait1 whileREALWriterheld; allcleanup/source/job/removalheld. ForreviewfindingONLY adoptknown-incompletev2OMSabdac+Repoab2b andv3testbcdaa; selectorONLYNone/5000drift2 next, othernewV3privatefieldcontrolUNRUN. ThisisexplicitUNQUALIFIEDbaseline NOTproductionremedy/readiness; v3e6f5source315/static3GREEN/sourceCLOSEDbounded9ednextreview/nativecausal+new12/oldaffectedneeded. Zeroargfinancialpostcommitpathsnevernewtimeout/dynamicvalueguard; phaseOPEN.'
assert path.read_bytes()==old
path.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',*names],cwd=work,check=True)
subprocess.run(['git','commit','-m','test(execution): preserve incomplete read wait for drift controls'],cwd=work,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip())
