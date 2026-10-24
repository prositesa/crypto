"""Focused H1 recovery validation; use only after parent releases stable shared sources."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/codex-p4-hardening'
OUT=Path(__file__).resolve().parent/'final-windows'
OUT.mkdir(exist_ok=False)
PYTHON=ROOT/'.venv/Scripts/python.exe'
OWNED=['src/trader_domain/risk_state.py','tests/unit/risk/test_hardening_bypass.py']
def pins():
    paths=[*sorted((WT/'src').rglob('*.py')), *(WT/path for path in OWNED[1:])]
    return {p.relative_to(WT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
before=pins()
env=dict(os.environ,PYTHONPATH=str(WT/'src')+os.pathsep+str(WT),PYTHONDONTWRITEBYTECODE='1',
         PYTHONIOENCODING='utf-8',HYPOTHESIS_STORAGE_DIRECTORY=str(OUT/'hypothesis'),
         MYPY_CACHE_DIR=str(OUT/'mypy'),RUFF_CACHE_DIR=str(OUT/'ruff'),
         TEMP=str(OUT/'temp'),TMP=str(OUT/'temp'))
(OUT/'temp').mkdir()
modules=['trader_domain.risk_state','trader_domain.risk_evaluate','trader_domain.risk_verify',
         'trader_domain.risk_book','trader_domain.risk_money','trader_domain.risk_sizing']
probe='import importlib,json; from pathlib import Path; print(json.dumps({n:str(Path(importlib.import_module(n).__file__).resolve()) for n in '+repr(modules)+'}))'
receipt=subprocess.run([str(PYTHON),'-B','-c',probe],cwd=WT,env=env,capture_output=True,text=True,check=True)
imports=json.loads(receipt.stdout)
for name,path in imports.items():
    assert Path(path)==(WT/'src'/Path(*name.split('.'))).with_suffix('.py').resolve()
(OUT/'imports.json').write_text(json.dumps(imports,indent=2),encoding='utf-8')
restore='tests/unit/risk/test_state.py::'
nodes=['tests/unit/risk/test_hardening_bypass.py',
       restore+'test_durable_books_fail_closed_until_a_verified_restore',
       restore+'test_state_record_round_trip_keeps_every_counter_and_scope',
       restore+'test_tampering_and_foreign_scope_cannot_restore',
       restore+'test_unknown_or_malformed_saved_fields_fail_closed_even_with_recomputed_hash',
       restore+'test_future_outcomes_and_state_snapshots_are_refused']
commands=[('pytest',[str(PYTHON),'-B','-m','pytest','-q','-p','no:cacheprovider',
                    '--basetemp='+str(OUT/'temp'/'pytest'),'--junitxml='+str(OUT/'results.xml'),*nodes]),
          ('ruff',[str(PYTHON),'-B','-m','ruff','check',*OWNED]),
          ('format',[str(PYTHON),'-B','-m','ruff','format','--check',*OWNED]),
          ('mypy',[str(PYTHON),'-B','-m','mypy','--strict',*OWNED])]
results=[]
for label,command in commands:
    with (OUT/(label+'.log')).open('w',encoding='utf-8') as log:
        result=subprocess.run(command,cwd=WT,env=env,stdout=log,stderr=subprocess.STDOUT,
                              timeout=180,check=False)
    results.append({'check':label,'exit':result.returncode,'command':command})
    print(label,result.returncode,flush=True)
cases=[]
for case in ET.parse(OUT/'results.xml').getroot().iter('testcase'):
    fail,error=case.find('failure'),case.find('error')
    cases.append({'name':case.attrib['name'],'classname':case.attrib['classname'],
                  'failure':None if fail is None else fail.text,
                  'error':None if error is None else error.text,
                  'skipped':case.find('skipped') is not None})
after=pins()
report={'status':'FOCUSED_GREEN' if all(x['exit']==0 for x in results) else 'FOCUSED_RED',
        'checks':results,'cases':cases,'case_count':len(cases),
        'passed':len([x for x in cases if x['failure'] is None and x['error'] is None and not x['skipped']]),
        'failures':len([x for x in cases if x['failure'] is not None]),
        'errors':len([x for x in cases if x['error'] is not None]),
        'sources_unchanged':before==after,'source_pins_before':before,'source_pins_after':after,
        'owned_file_pins':{p:after[p] for p in OWNED},'import_receipt':imports,
        'baseline':'baseline-unsandboxed/result.json',
        'full_linux_gate':'PENDING_ROOT_COORDINATION'}
if before!=after:
    report['status']='SOURCE_CHANGED_NO_FROZEN_CREDIT'
(OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in {'source_pins_before','source_pins_after','cases','checks'}},indent=2))
