"""Immutable-image, cache-only focused test proof; not a product gate."""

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

root = Path('/tmp/source')
shutil.copytree('/prototype', root)
for path in root.rglob('*'):
    path.chmod(0o755 if path.is_dir() else 0o644)
root.chmod(0o755)
os.chdir(root)
src = root / 'src'
sys.path.insert(0, str(src))
assert platform.python_version() == '3.14.8'
assert platform.machine() == 'aarch64'
assert os.path.expanduser('~') == '/home/tester'
assert sys.platform == 'linux'
assert os.getuid() == os.getgid() == 1000
assert sys.dont_write_bytecode
expected = json.loads(Path('/control/pins.json').read_text())
for relative, digest in expected.items():
    assert hashlib.sha256((root / relative).read_bytes()).hexdigest() == digest
module = importlib.import_module('trader_safebox.vault.vaultkey')
assert Path(module.__file__).resolve() == src / 'trader_safebox/vault/vaultkey.py'
assert not any(name == 'trader' or name.startswith('trader.') for name in sys.modules)
mode = sys.argv[1]
if mode in ('pytest', 'regression'):
    import pytest
    leg = sys.argv[2]
    report = Path('/tmp') / ('pytest-' + leg + '.xml')
    class Proof:
        def pytest_collection_finish(self, session):
            for item in session.items:
                assert Path(item.module.__file__).resolve() == root / 'tests/safebox/vault/test_vault_key.py'
    selected = sys.argv[3:] if mode == 'regression' else ['tests/safebox/vault/test_vault_key.py']
    code = pytest.main([
        '-c', '/control/pytest.ini', '--confcutdir=/tmp/source/tests/safebox/vault',
        '--import-mode=importlib', '-p', 'no:cacheprovider', '-q',
        '--basetemp=/tmp/pytest-' + leg, '--junitxml=' + str(report),
        *selected,
    ], plugins=[Proof()])
    assert report.is_file()
    xml = ET.parse(report).getroot()
    cases = list(xml.iter('testcase'))
    proof = {'kind': mode, 'leg': leg, 'exit': int(code), 'cases': len(cases),
             'failures': len(list(xml.iter('failure'))), 'errors': len(list(xml.iter('error'))),
             'skips': len(list(xml.iter('skipped'))), 'utf8_mode': sys.flags.utf8_mode,
             'python': sys.version, 'machine': platform.machine(), 'home': os.path.expanduser('~'), 'source_pins': expected}
    print('SI3-KEY-PROTOTYPE-RESULT ' + json.dumps(proof, sort_keys=True))
else:
    commands = [
        ['/opt/venv/bin/ruff', 'check', '--no-cache', '--config', str(root / 'pyproject.toml'),
         'src/trader_safebox/vault', 'tests/safebox/vault'],
        ['/opt/venv/bin/ruff', 'format', '--check', '--no-cache', '--config', str(root / 'pyproject.toml'),
         'src/trader_safebox/vault', 'tests/safebox/vault'],
        ['/opt/venv/bin/mypy', '--strict', '--config-file', str(root / 'pyproject.toml'),
         '--no-incremental', '--cache-dir=/tmp/mypy',
         'src/trader_safebox/vault', 'tests/safebox/vault'],
    ]
    results = []
    for command in commands:
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        results.append({'command': command, 'exit': done.returncode,
                        'stdout': done.stdout, 'stderr': done.stderr})
    print('SI3-KEY-PROTOTYPE-RESULT ' + json.dumps({'kind': mode, 'tools': results}, sort_keys=True))
    code = int(any(row['exit'] != 0 for row in results))
for relative, digest in expected.items():
    assert hashlib.sha256((root / relative).read_bytes()).hexdigest() == digest
raise SystemExit(code)
