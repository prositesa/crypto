from pathlib import Path
import hashlib
import json
import os
import subprocess
import xml.etree.ElementTree as ET

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/continuation-20261024/public-brackets'
(base / 'run-0001/infra.json').write_text(json.dumps({
    'status': 'INFRA_TIMEOUT', 'timeout_seconds': 300,
    'stage': 'focused Windows two-file pytest inside socket-restricting sandbox',
    'completed_stages': {'format': 0, 'ruff': 0, 'mypy': 0},
    'partial_pytest_not_counted_as_success': True,
    'next': 'same relevant two-file scope outside sandbox; new4 integration cases also added',
}, indent=2) + '\n', encoding='utf-8')
out = base / 'run-0002'
out.mkdir(exist_ok=False)
files = ['src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_verify.py',
         'tests/unit/risk/test_inputs.py', 'tests/unit/risk/test_verify_independence.py']
pins = {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in files}
environment = dict(os.environ)
environment.update(PYTHONPATH=str(root / 'src'), PYTHONUTF8='1', HYPOTHESIS_PROFILE='gate',
                   HYPOTHESIS_STORAGE_DIRECTORY=str(out / 'hypothesis'))
results = {}
commands = [
    ('mypy-new-integration', [str(root / '.venv/Scripts/mypy.exe'), '--strict', '--cache-dir',
                            str(out / 'mypy'), 'tests/unit/risk/test_verify_independence.py']),
    ('focused', [str(root / '.venv/Scripts/python.exe'), '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                 '--basetemp', str(out / 'pt'), '--junitxml', str(out / 'focused.xml'),
                 *files[2:]]),
]
for label, command in commands:
    with (out / f'{label}.log').open('wb') as stream:
        done = subprocess.run(command, cwd=root, env=environment, stdout=stream, stderr=subprocess.STDOUT, timeout=300)
    results[label] = {'exit': done.returncode}
    print(f'{label}: exit {done.returncode}', flush=True)
    if done.returncode:
        print((out / f'{label}.log').read_text(encoding='utf-8', errors='replace')[-6000:], flush=True)
        break
report = out / 'focused.xml'
if report.exists():
    suites = ET.parse(report).getroot()
    cases = suites.findall('.//testcase')
    results['pytest_counts'] = {'cases': len(cases), 'failed': len(suites.findall('.//failure')),
                               'errors': len(suites.findall('.//error')), 'skips': len(suites.findall('.//skipped'))}
assert all(hashlib.sha256((root / p).read_bytes()).hexdigest() == h for p, h in pins.items())
results['unchanged_sha256'] = pins
(out / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
print(json.dumps(results.get('pytest_counts')), flush=True)
raise SystemExit(any(r.get('exit', 0) for r in results.values() if isinstance(r, dict)))
