"""Focused fresh own-package Foundation proof, isolated from the current project runtime."""

import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

assert platform.python_version()=='3.14.8' and platform.machine()=='aarch64'
assert os.getuid()==os.getgid()==1000
assert os.path.expanduser('~')=='/home/tester' and sys.dont_write_bytecode
root=Path('/tmp/source')
shutil.copytree('/prototype',root)
for p in root.rglob('*'):p.chmod(0o755 if p.is_dir() else 0o644)
os.chdir(root)
sys.path[:0]=[str(root/'src'),str(root)]
expected=json.loads(Path('/control/pins.json').read_text())
for relative,digest in expected.items():assert hashlib.sha256((root/relative).read_bytes()).hexdigest()==digest
for name in ['composition', 'entry_payload', 'envelope', 'errors', 'fileformat', 'index_codec', 'scrub', 'secret', 'secret_scan', 'subkeys', 'vault', 'vaultkey', 'filevault']:
    module=importlib.import_module('trader_safebox.vault.'+name)
    assert Path(module.__file__).resolve()==root/'src/trader_safebox/vault'/(name+'.py')
assert not any(n=='trader' or n.startswith('trader.') or n=='trader_domain' or n.startswith('trader_domain.') for n in sys.modules)
if sys.argv[1]=='statics':
    commands=[['/opt/venv/bin/ruff','check','--no-cache','--config',str(root/'pyproject.toml'),'src/trader_safebox/vault','tests/safebox/vault'],
              ['/opt/venv/bin/ruff','format','--check','--no-cache','--config',str(root/'pyproject.toml'),'src/trader_safebox/vault','tests/safebox/vault'],
              ['/opt/venv/bin/mypy','--strict','--config-file',str(root/'pyproject.toml'),'--no-incremental','--cache-dir=/tmp/mypy','src/trader_safebox/vault','tests/safebox/vault']]
    rows=[]
    for command in commands:
        done=subprocess.run(command,capture_output=True,text=True,check=False)
        rows.append({'command':command,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr})
    code=int(any(r['exit']!=0 for r in rows))
    proof={'kind':'statics','tools':rows}
else:
    from hypothesis import settings,HealthCheck
    from hypothesis.configuration import set_hypothesis_home_dir
    set_hypothesis_home_dir('/tmp/hypothesis')
    settings.register_profile('si3-foundation',max_examples=500,derandomize=True,database=None,
                              deadline=None,suppress_health_check=[HealthCheck.too_slow])
    settings.load_profile('si3-foundation')
    import pytest
    leg=sys.argv[2]
    assert sys.flags.utf8_mode == (0 if leg == 'A' else 1)
    collected=[]
    by_file={}
    report=Path('/tmp')/('report-'+leg+'.xml')
    class Proof:
        def pytest_collection_finish(self,session):
            assert settings().max_examples==500 and settings().derandomize and settings().database is None
            for item in session.items:
                path=Path(item.module.__file__).resolve()
                assert path.is_relative_to(root/'tests/safebox/vault')
                assert hashlib.sha256(path.read_bytes()).hexdigest()==expected[path.relative_to(root).as_posix()]
                collected.append(item.nodeid)
                by_file[path.name]=by_file.get(path.name,0)+1
                if hasattr(item,'callspec') and 'vault' in item.callspec.params:
                    assert item.callspec.params['vault']=='memory'
    code=pytest.main(['-c','/control/pytest.ini','--confcutdir='+str(root/'tests/safebox/vault'),
                     '--import-mode=importlib','-p','no:cacheprovider','-q',
                     '--junitxml='+str(report),'tests/safebox/vault/test_file_vault_read.py'],plugins=[Proof()])
    xml=ET.parse(report).getroot()
    proof={'kind':'pytest','leg':leg,'exit':int(code),'cases':len(list(xml.iter('testcase'))),
           'failures':len(list(xml.iter('failure'))),'errors':len(list(xml.iter('error'))),
           'skips':len(list(xml.iter('skipped'))),'utf8_mode':sys.flags.utf8_mode,
           'hypothesis':{'max_examples':500,'derandomize':True,'database':None,'deadline':None},'collected':collected,'cases_by_file':by_file}
proof.update({'python':sys.version,'machine':platform.machine(),'uid':os.getuid(),
              'home':os.path.expanduser('~'),'source_pins':expected})
print('SECRET_MASKER_RESULT '+json.dumps(proof,sort_keys=True))
for relative,digest in expected.items():assert hashlib.sha256((root/relative).read_bytes()).hexdigest()==digest
raise SystemExit(code)
