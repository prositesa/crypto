"""Finish Claude's pending SI0 mutation catalogue in the same checkout, restoring each edit."""
import hashlib
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
PYTHON = ROOT / '.venv/Scripts/python.exe'
cases = json.loads((OUT / 'mutations.json').read_text(encoding='utf-8'))
results_path = OUT / 'mutation-results.json'
results = json.loads(results_path.read_text()) if results_path.exists() else []
for result in results:
    if result['id'] == 'SI0-M3c' and result['outcome'] == 'INVALID':
        evidence = (OUT / 'SI0-M3c.log').read_text(encoding='utf-8')
        if 'WireError: a refusal carries the kind of its code' in evidence:
            result['outcome'] = 'KILLED_AT_COLLECTION'
            result['reason'] = 'The mutated kind is refused while constructing the valid fixture.'
results_path.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
for case in cases:
    if any(row['id'] == case['id'] and row['outcome'] != 'INVALID' for row in results):
        continue
    path = ROOT / case['path']
    original = path.read_bytes()
    old = case['old'].encode()
    if original.count(old) != 1:
        raise RuntimeError(f"{case['id']}: expected one mutation anchor")
    report = OUT / f"{case['id']}.xml"
    temp = OUT / 'pytest-temp' / case['id']
    try:
        path.write_bytes(original.replace(old, case['new'].encode(), 1))
        run = subprocess.run(
            [str(PYTHON), '-m', 'pytest', '-q', '--tb=short',
             f'--basetemp={temp}', f'--junitxml={report}', *case['tests']],
            cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace', timeout=180,
        )
        (OUT / f"{case['id']}.log").write_text(run.stdout + run.stderr, encoding='utf-8')
        root = ET.parse(report).getroot()
        failures = len(root.findall('.//testcase/failure'))
        errors = len(root.findall('.//testcase/error'))
        result = dict(id=case['id'], path=case['path'], exit=run.returncode,
                      failures=failures, errors=errors,
                      outcome='KILLED' if failures and not errors else
                              'SURVIVED' if run.returncode == 0 else 'INVALID')
    finally:
        path.write_bytes(original)
        if hashlib.sha256(path.read_bytes()).digest() != hashlib.sha256(original).digest():
            raise RuntimeError(f"{case['id']}: restoration failed")
    results.append(result)
    (OUT / 'mutation-results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    print(f"{result['id']}: {result['outcome']} (failed={failures}, errors={errors})", flush=True)
    if result['outcome'] == 'INVALID':
        sys.exit(1)
