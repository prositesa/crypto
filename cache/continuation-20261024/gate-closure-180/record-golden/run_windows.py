"""Exact five-node smoke proof with immutable production pins and actual module origins."""
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
import hashlib
import json
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / '.claude/worktrees/codex-phase4-integration'
OUT = Path(__file__).resolve().parent / 'windows-five'
OUT.mkdir(exist_ok=True)
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-H4-ASSEMBLED'
manifest = json.loads((ARCHIVE / 'manifest.json').read_text(encoding='utf8'))
sys.dont_write_bytecode = True
sys.path[:0] = [str(WORK / 'src'), str(WORK)]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

owned = ['tests/unit/risk/test_r10_record_golden.py', 'tests/fixtures/risk/r10-approved-check-v2.json', 'tests/fixtures/risk/r10-approved-check-v1.json']
before = {path: sha(WORK / path) for path in owned}
production = {path: sha(WORK / path) for path in manifest['files'] if path.startswith('src/')}
assert all(digest == manifest['files'][path] for path, digest in production.items())
assert before[owned[-1]] == '34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc'
import pytest

start = time.monotonic()
args = ['-q', 'tests/unit/risk/test_r10_record_golden.py', '--junitxml=' + str(OUT / 'results.xml'), '--basetemp=' + str(OUT / 'pytest-temp')]
with (OUT / 'run.log').open('w', encoding='utf8') as log, redirect_stdout(log), redirect_stderr(log):
    exit_code = int(pytest.main(args))
origins = []
for name, module in sorted(sys.modules.items()):
    if not (name.startswith('trader') or name.startswith('tests')):
        continue
    file = getattr(module, '__file__', None)
    if not file:
        continue
    path = Path(file).resolve()
    origins.append({'name': name, 'file': str(path), 'within_worktree': path.is_relative_to(WORK.resolve()), 'sha256': sha(path)})
assert all(row['within_worktree'] for row in origins)
for name, relative in [('trader_domain.risk_evaluate', 'src/trader_domain/risk_evaluate.py'), ('trader_domain.risk_verify', 'src/trader_domain/risk_verify.py'), ('tests.unit.risk.test_r10_record_golden', owned[0])]:
    assert Path(sys.modules[name].__file__).resolve() == (WORK / relative).resolve()
after = {path: sha(WORK / path) for path in owned}
production_after = {path: sha(WORK / path) for path in production}
assert before == after
assert production == production_after
root = ET.parse(OUT / 'results.xml').getroot()
cases = list(root.iter('testcase'))
failed = sum(node.find('failure') is not None for node in cases)
errors = sum(node.find('error') is not None for node in cases)
skipped = sum(node.find('skipped') is not None for node in cases)
receipt = {'status': 'PASS' if exit_code == 0 and len(cases) == 5 and failed == errors == skipped == 0 else 'FAIL',
           'exit_code': exit_code, 'passed': len(cases) - failed - errors - skipped, 'failures': failed, 'errors': errors, 'skipped': skipped,
           'seconds': time.monotonic() - start, 'args': args, 'interpreter': sys.executable,
           'case_ids': [node.attrib['classname'] + '::' + node.attrib['name'] for node in cases],
           'before_pins': before, 'after_pins': after, 'all_production_files_unchanged_against_h4_manifest': True,
           'production_file_count': len(production), 'module_origins': origins,
           'baseline': 'Original 180 native Linux actual assertion failure in both legs; no duplicate baseline run.'}
(OUT / 'result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf8')
print(json.dumps({key: value for key, value in receipt.items() if key not in ['module_origins', 'args']}))
raise SystemExit(exit_code)
