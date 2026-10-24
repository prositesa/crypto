"""Recheck only H1's22 causal pool-cost dependants; never repeat shared/H2 cohorts."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-p4-hardening'
HOME=Path(__file__).resolve().parent
OUT=HOME/'pool-dependency-recheck'
OUT.mkdir(exist_ok=False)
PYTHON=ROOT/'.venv/Scripts/python.exe'
selection=json.loads((HOME/'pool-dependency-selection.json').read_text(encoding='utf-8'))
nodes=[row['node'] for row in selection['selected']]
assert len(nodes)==22 and len(set(nodes))==22
assert all(x.startswith('tests/unit/risk/test_hardening_bypass.py::') for x in nodes)
def pins():
    paths=[*sorted((WT/'src').rglob('*.py')),WT/'tests/unit/risk/test_hardening_bypass.py']
    return {p.relative_to(WT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
before=pins()
assert before['src/trader_domain/risk_book.py']=='4407bf5a42ff673c1b24ac05dc4dc01819bd3fa5214a2fb83166a7bb65aaf603'
assert before['src/trader_domain/risk_state.py']=='8e081700dc87290fa0e924b61bf71830e5579dd2772591ba04c892065e03e151'
assert before['tests/unit/risk/test_hardening_bypass.py']=='f79a0325004ca0751368b36b38ec2ca939bcea3675c341ebce4f53d71f263daf'
env=dict(os.environ,PYTHONPATH=str(WT/'src')+os.pathsep+str(WT),PYTHONDONTWRITEBYTECODE='1',
         PYTHONIOENCODING='utf-8',HYPOTHESIS_STORAGE_DIRECTORY=str(OUT/'hypothesis'),
         TEMP=str(OUT/'temp'),TMP=str(OUT/'temp'))
(OUT/'temp').mkdir()
modules=['trader_domain.risk_state','trader_domain.risk_evaluate','trader_domain.risk_verify',
         'trader_domain.risk_book','trader_domain.risk_money','trader_domain.risk_sizing']
probe='import importlib,json,hashlib; from pathlib import Path; print(json.dumps({n:{"path":str(p:=Path(importlib.import_module(n).__file__).resolve()),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for n in '+repr(modules)+'}))'
receipt=subprocess.run([str(PYTHON),'-B','-c',probe],cwd=WT,env=env,capture_output=True,text=True,check=True)
imports=json.loads(receipt.stdout)
for name,row in imports.items():
    expected=(WT/'src'/Path(*name.split('.'))).with_suffix('.py').resolve()
    assert Path(row['path'])==expected
    assert row['sha256']==before[expected.relative_to(WT).as_posix()]
(OUT/'imports.json').write_text(json.dumps(imports,indent=2),encoding='utf-8')
command=[str(PYTHON),'-B','-m','pytest','-q','-p','no:cacheprovider',
         '--basetemp='+str(OUT/'temp'/'pytest'),'--junitxml='+str(OUT/'results.xml'),*nodes]
with (OUT/'run.log').open('w',encoding='utf-8') as log:
    run=subprocess.run(command,cwd=WT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=False)
cases=[]
for node in ET.parse(OUT/'results.xml').getroot().iter('testcase'):
    failure,error=node.find('failure'),node.find('error')
    cases.append({'name':node.attrib['name'],'failure':None if failure is None else failure.text,
                  'error':None if error is None else error.text,'skipped':node.find('skipped') is not None})
after=pins()
assert before==after
passed=run.returncode==0 and len(cases)==22 and all(x['failure'] is None and x['error'] is None and not x['skipped'] for x in cases)
report={'status':'POOL_DEPENDENCY22_GREEN' if passed else 'POOL_DEPENDENCY22_RED',
        'exit':run.returncode,'command':command,'cases':cases,'passed':sum(x['failure'] is None and x['error'] is None and not x['skipped'] for x in cases),
        'sources_unchanged':True,'source_pins':after,'imports':imports,
        'reused_unaffected_cases':42,'distinct_functional_union':64 if passed else None,
        'no_shared_execution_or_H2_book_cases_repeated':True,
        'causal_selection':'../pool-dependency-selection.json','earlier_functional_evidence':'../final-windows/result.json',
        'static_checks_reused':'../static-cleanup/result.json: owned files unchanged since scopedPASS',
        'full_linux_gate':'PENDING_ROOT_COORDINATION'}
(OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
if passed:
    summary=json.loads((HOME/'result.json').read_text(encoding='utf-8'))
    summary['pool_dependency_recheck']={k:v for k,v in report.items() if k not in {'command','cases','source_pins','imports'}}
    summary['pool_dependency_recheck']['result']='pool-dependency-recheck/result.json'
    (HOME/'result.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in {'command','cases','source_pins','imports'}},indent=2))
