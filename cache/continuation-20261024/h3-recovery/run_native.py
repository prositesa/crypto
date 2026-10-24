"""Scoped H3 checks with immutable source receipts; no Git operations."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p4-h3'
EVIDENCE = ROOT / '.cache/continuation-20261024/h3-recovery'
PYTHON = ROOT / '.venv/Scripts/python.exe'
OWNED = ['src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py',
         'tests/unit/risk/test_hardening_gates.py']

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if sys.argv[1] == '--pytest-child':
    sys.dont_write_bytecode = True
    overlay_raw = os.environ.get('H3_DOMAIN_OVERLAY')
    overlay = Path(overlay_raw).resolve() if overlay_raw else None
    if overlay is not None and not overlay.is_relative_to(EVIDENCE / 'mutations'):
        raise RuntimeError('domain overlay must stay inside this task mutation cache')
    sys.path[:0] = ([str(overlay / 'src')] if overlay is not None else []) + [str(WT / 'src'), str(WT)]
    import pytest
    class OriginProof:
        def pytest_collection_finish(self, session):
            origins = {}
            for name, module in sorted(sys.modules.items()):
                if name.split('.')[0] in {'trader', 'trader_domain', 'trader_safebox', 'tests'}:
                    raw = getattr(module, '__file__', None)
                    if raw is not None:
                        path = Path(raw).resolve()
                        expected = overlay / 'src/trader_domain' if overlay is not None and name.split('.')[0] == 'trader_domain' else WT
                        if not path.is_relative_to(expected):
                            raise RuntimeError('unexpected project import origin: ' + name + '=' + str(path))
                        origins[name] = {'path': str(path), 'sha256': sha(path)}
            Path(sys.argv[2]).write_text(json.dumps(origins, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(pytest.main(sys.argv[3:], plugins=[OriginProof()]))

job = sys.argv[1]
dest = EVIDENCE / job
dest.mkdir(parents=True, exist_ok=True)
selected = sys.argv[2:] or [OWNED[-1]]
production = sorted((WT / 'src').rglob('*.py'))
before = {p.relative_to(WT).as_posix(): sha(p) for p in production}
owned_before = {rel: sha(WT / rel) for rel in OWNED}
command = [str(PYTHON), '-I', '-B', str(Path(__file__).resolve()), '--pytest-child',
           str(dest / 'module-origins.json'), '-q', '-o', 'cache_dir=' + str(dest / 'pytest-cache'),
           '--basetemp', str(dest / 'tmp'), '--junitxml', str(dest / 'junit.xml'), *selected]
env = os.environ.copy()
env['PYTHONDONTWRITEBYTECODE'] = '1'
env['HYPOTHESIS_PROFILE'] = 'gate'
env['PYTHONPATH'] = str(WT / 'src') + os.pathsep + str(WT)
env['TEMP'] = str(dest)
env['TMP'] = str(dest)
started = time.monotonic()
timed_out = False
with (dest / 'run.log').open('w', encoding='utf-8', newline='\n') as log:
    try:
        result = subprocess.run(command, cwd=WT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                text=True, encoding='utf-8', timeout=180)
        code = result.returncode
    except subprocess.TimeoutExpired:
        timed_out = True
        code = 124
        log.write('\nINFRA: scoped child exceeded180seconds; no product failure inferred.\n')
after = {p.relative_to(WT).as_posix(): sha(p) for p in production}
owned_after = {rel: sha(WT / rel) for rel in OWNED}
cases = []
if (dest / 'junit.xml').is_file():
    for case in ET.parse(dest / 'junit.xml').findall('.//testcase'):
        state = 'FAIL' if case.find('failure') is not None else 'ERROR' if case.find('error') is not None else 'SKIP' if case.find('skipped') is not None else 'PASS'
        item = {'nodeid': case.attrib['classname'].replace('.', '/') + '.py::' + case.attrib['name'], 'result': state}
        for tag in ['failure', 'error']:
            child = case.find(tag)
            if child is not None:
                item[tag] = child.text
                item['message'] = child.attrib.get('message')
        cases.append(item)
counts = {state: sum(c['result'] == state for c in cases) for state in ['PASS', 'FAIL', 'ERROR', 'SKIP']}
receipt = {'job': job, 'command': command, 'cwd': str(WT), 'returncode': code,
           'timeout_infra': timed_out, 'seconds': time.monotonic() - started,
           'source_pins_before': before, 'source_pins_after': after,
           'all_production_source_unchanged': before == after,
           'owned_before': owned_before, 'owned_after': owned_after,
           'all_owned_bytes_unchanged': owned_before == owned_after,
           'counts': counts, 'cases': cases, 'raw_log_sha256': sha(dest / 'run.log')}
(dest / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(dest / 'receipt.json'), 'returncode': code, 'timeout_infra': timed_out,
                  'counts': counts, 'source_unchanged': before == after, 'owned_unchanged': owned_before == owned_after}))
raise SystemExit(code)
