"""Execute retained H1 tests against the coordinated frozen worktree; never edit source."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p4-hardening'
OUT = Path(__file__).resolve().parent
PYTHON = ROOT / '.venv/Scripts/python.exe'
LABEL = sys.argv[1] if len(sys.argv) == 2 else 'baseline-sandbox'
RUN = OUT / LABEL
RUN.mkdir(exist_ok=False)

def pins():
    return {p.relative_to(WT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((WT/'src').rglob('*.py'))}

before = pins()
test = WT/'tests/unit/risk/test_hardening_bypass.py'
test_sha = hashlib.sha256(test.read_bytes()).hexdigest()
assert test_sha == 'abb5ca6214aae16cb50b496df338b3f43fc5af5f027715421ab0fb0f307542a7'
env = dict(os.environ, PYTHONPATH=str(WT/'src') + os.pathsep + str(WT),
           PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8',
           HYPOTHESIS_STORAGE_DIRECTORY=str(RUN/'hypothesis'),
           TEMP=str(RUN/'temp'), TMP=str(RUN/'temp'))
(RUN/'temp').mkdir()
modules = ['trader_domain.risk_evaluate','trader_domain.risk_verify','trader_domain.risk_state',
           'trader_domain.risk_money','trader_domain.risk_sizing','trader_domain.risk_book']
probe = 'import importlib,json; from pathlib import Path; print(json.dumps({n:str(Path(importlib.import_module(n).__file__).resolve()) for n in '+repr(modules)+'}))'
receipt = subprocess.run([str(PYTHON),'-B','-c',probe],cwd=WT,env=env,capture_output=True,text=True,check=True)
imports=json.loads(receipt.stdout)
for name,path in imports.items():
    assert Path(path)==(WT/'src'/Path(*name.split('.'))).with_suffix('.py').resolve()
(RUN/'imports.json').write_text(json.dumps(imports,indent=2),encoding='utf-8')
command = [str(PYTHON),'-B','-m','pytest','-q','-p','no:cacheprovider',
           '--basetemp='+str(RUN/'temp'/'pytest'), '--junitxml='+str(RUN/'results.xml'),
           'tests/unit/risk/test_hardening_bypass.py']
timeout=False
with (RUN/'run.log').open('w',encoding='utf-8') as log:
    try:
        result = subprocess.run(command,cwd=WT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=False)
        code=result.returncode
    except subprocess.TimeoutExpired:
        timeout=True
        code=None
after=pins()
assert before==after, 'Shared source changed during baseline; do not claim a frozen result.'
assert hashlib.sha256(test.read_bytes()).hexdigest()==test_sha
cases=[]
if (RUN/'results.xml').exists():
    for node in ET.parse(RUN/'results.xml').getroot().iter('testcase'):
        failed,error=node.find('failure'),node.find('error')
        cases.append({'name':node.attrib['name'], 'classname':node.attrib['classname'],
                      'failure':None if failed is None else failed.text,
                      'error':None if error is None else error.text,
                      'skipped':node.find('skipped') is not None})
errors=[x for x in cases if x['error'] is not None]
failed=[x for x in cases if x['failure'] is not None]
assertions=[x for x in failed if 'AssertionError' in x['failure'] or 'assert ' in x['failure']]
report={'status':'INFRA_TIMEOUT' if timeout else ('BASELINE_ERRORS_REQUIRE_REVIEW' if errors else 'BASELINE_EXECUTED'),
        'head':'f6424c666da69ef8b39bfb40fa7799dfc5b1d755', 'command':command, 'exit':code,
        'source_pins':before,'sources_unchanged':before==after,'test_sha256':test_sha,
        'import_receipt':imports, 'cases':cases, 'count':len(cases),
        'passed':len([x for x in cases if x['failure'] is None and x['error'] is None and not x['skipped']]),
        'failed':len(failed),'errors':len(errors),'assertion_failures_only':len(assertions),
        'runtime_failures_not_counted_as_findings':len(failed)-len(assertions)}
(RUN/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in {'source_pins','cases','command'}},indent=2))
