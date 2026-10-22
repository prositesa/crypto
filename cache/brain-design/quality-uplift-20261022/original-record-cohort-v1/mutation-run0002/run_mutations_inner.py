"""Targeted final controls then new intake mutants in private Linux scratch only."""

import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

assert platform.python_version()=='3.14.8' and platform.machine()=='x86_64'
assert os.getuid()==os.getgid()==1000 and os.path.expanduser('~')=='/home/tester'
pins=json.loads(Path('/control/pins.json').read_text())
for relative,digest in pins.items():assert hashlib.sha256((Path('/prototype')/relative).read_bytes()).hexdigest()==digest
plan=json.loads(Path('/control/plan.json').read_text())
rows=[]
for row in [{'id':'BASELINE','tests':plan['baseline_tests']},*plan['mutants']]:
    root=Path('/tmp')/row['id']
    shutil.copytree('/prototype',root)
    for p in root.rglob('*'):p.chmod(0o755 if p.is_dir() else 0o644)
    path=root/'src/trader_domain/brain_calibration_cohort.py'
    text=path.read_text()
    if row['id']!='BASELINE':
        assert text.count(row['before'])==1
        path.write_text(text.replace(row['before'],row['after']))
    source_hash=hashlib.sha256(path.read_bytes()).hexdigest()
    if row['id']=='BASELINE':assert source_hash==pins['src/trader_domain/brain_calibration_cohort.py']
    else:assert source_hash!=pins['src/trader_domain/brain_calibration_cohort.py']
    report=root/'report.xml'
    child="""
import hashlib,importlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1]);sys.path[:0]=[str(root/'src'),str(root)]
module=importlib.import_module('trader_domain.brain_calibration_cohort')
assert pathlib.Path(module.__file__).resolve()==root/'src/trader_domain/brain_calibration_cohort.py'
assert hashlib.sha256(pathlib.Path(module.__file__).read_bytes()).hexdigest()==sys.argv[2]
print('SOURCE_PROOF '+json.dumps({'path':module.__file__,'sha256':sys.argv[2]}))
import pytest
tests=json.loads(sys.argv[3])
raise SystemExit(pytest.main(['-c','/control/pytest.ini','--confcutdir='+str(root/'tests'),
 '--import-mode=importlib','-p','no:cacheprovider','-q','--junitxml='+str(root/'report.xml'),
 *['tests/unit/brain/test_calibration_cohort.py::'+test for test in tests]]))
"""
    done=subprocess.run([sys.executable,'-I','-B','-X','utf8=1','-c',child,str(root),source_hash,
                         json.dumps(row['tests'])],cwd=root,capture_output=True,timeout=30,check=False)
    assert report.is_file()
    xml=ET.parse(report).getroot()
    proof={'id':row['id'],'tests':row['tests'],'exit':done.returncode,'source_sha256':source_hash,
           'cases':len(list(xml.iter('testcase'))),'failures':len(list(xml.iter('failure'))),
           'errors':len(list(xml.iter('error'))),'skips':len(list(xml.iter('skipped'))),
           'stdout_b64':base64.b64encode(done.stdout).decode('ascii'),
           'stderr_b64':base64.b64encode(done.stderr).decode('ascii'),
           'stdout_sha256':hashlib.sha256(done.stdout).hexdigest(),
           'stderr_sha256':hashlib.sha256(done.stderr).hexdigest()}
    rows.append(proof)
    print('CONTROL_FINISHED '+json.dumps(proof,sort_keys=True),flush=True)
    if row['id']=='BASELINE':
        assert proof['cases']==len(plan['baseline_tests']) and done.returncode==0
        assert proof['failures']==proof['errors']==proof['skips']==0
    else:
        assert done.returncode==1 and proof['cases']==proof['failures']==1
        assert proof['errors']==proof['skips']==0
for relative,digest in pins.items():assert hashlib.sha256((Path('/prototype')/relative).read_bytes()).hexdigest()==digest
print('INTAKE_MUTATION_RESULT '+json.dumps({'rows':rows,'original_source_exact':True},sort_keys=True))
