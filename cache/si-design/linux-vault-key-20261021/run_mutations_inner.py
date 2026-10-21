"""Apply bounded cache-candidate mutants in private Linux scratch, never in source."""

import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

assert platform.python_version() == '3.14.8' and sys.platform == 'linux'
assert os.getuid() == os.getgid() == 1000
expected = json.loads(Path('/control/pins.json').read_text())
for relative, digest in expected.items():
    assert hashlib.sha256((Path('/prototype') / relative).read_bytes()).hexdigest() == digest
mutations = json.loads(Path('/control/mutations.json').read_text())
results = []
for row in mutations:
    work = Path('/tmp') / row['id']
    shutil.copytree('/prototype', work)
    for path in work.rglob('*'):
        path.chmod(0o755 if path.is_dir() else 0o644)
    work.chmod(0o755)
    source = work / 'src/trader_safebox/vault/vaultkey.py'
    original = source.read_text()
    assert original.count(row['before']) == 1
    source.write_text(original.replace(row['before'], row['after']))
    mutated_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    assert mutated_sha != expected['src/trader_safebox/vault/vaultkey.py']
    report = work / 'report.xml'
    bootstrap = """
import hashlib,importlib,json,pathlib,sys
work=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(work/'src'))
module=importlib.import_module('trader_safebox.vault.vaultkey')
assert pathlib.Path(module.__file__).resolve()==work/'src/trader_safebox/vault/vaultkey.py'
assert hashlib.sha256(pathlib.Path(module.__file__).read_bytes()).hexdigest()==sys.argv[2]
print('MUTANT_SOURCE_PROOF '+json.dumps({'module':module.__file__,'sha256':sys.argv[2]}))
import pytest
raise SystemExit(pytest.main(['-c','/control/pytest.ini','--confcutdir='+str(work/'tests/safebox/vault'),
 '--import-mode=importlib','-p','no:cacheprovider','-q','--junitxml='+str(work/'report.xml'),
 'tests/safebox/vault/test_vault_key.py::'+sys.argv[3]]))
"""
    done = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8=1', '-c', bootstrap,
                           str(work), mutated_sha, row['test']], cwd=work,
                          capture_output=True, text=True, timeout=20, check=False)
    assert report.is_file()
    xml = ET.parse(report).getroot()
    proof = {'id': row['id'], 'test': row['test'], 'exit': done.returncode,
             'mutated_sha256': mutated_sha, 'cases': len(list(xml.iter('testcase'))),
             'failures': len(list(xml.iter('failure'))), 'errors': len(list(xml.iter('error'))),
             'skips': len(list(xml.iter('skipped'))), 'stdout': done.stdout,
             'stderr': done.stderr}
    results.append(proof)
    assert proof['cases'] == proof['failures'] == 1
    assert done.returncode == 1 and proof['errors'] == proof['skips'] == 0
for relative, digest in expected.items():
    assert hashlib.sha256((Path('/prototype') / relative).read_bytes()).hexdigest() == digest
print('SI3-KEY-MUTATION-RESULT ' + json.dumps({'results': results, 'source_unchanged': True}, sort_keys=True))
