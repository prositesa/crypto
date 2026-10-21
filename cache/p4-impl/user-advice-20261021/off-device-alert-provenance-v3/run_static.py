import hashlib
import json
import subprocess
import sys
from pathlib import Path

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p4-impl/user-advice-20261021/off-device-alert-provenance-v3/")
ROOT = Path("C:/Users/NSDAA/CRYPTO/")
source = (BASE / 'candidate/src/trader/config/keys.py').read_bytes()
receipt = {'schema': 'notify-provenance-canonical-static/v1', 'sourceSha256': hashlib.sha256(source).hexdigest(), 'productImports': False, 'functionalTests': False, 'results': []}
commands = [[sys.executable, '-I', str(BASE / 'check_source_preservation.py')], [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-m', 'ruff', 'check', '--config', 'pyproject.toml', '--stdin-filename', 'src/trader/config/keys.py', '-'], [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-m', 'ruff', 'format', '--check', '--config', 'pyproject.toml', '--stdin-filename', 'src/trader/config/keys.py', '-']]
for i, argv in enumerate(commands):
    result = subprocess.run(argv, input=source if i else None, capture_output=True, cwd=ROOT, check=False)
    for suffix, content in (('stdout', result.stdout), ('stderr', result.stderr)):
        with (BASE / f'{i}.{suffix}').open('xb') as out:
            out.write(content)
    receipt['results'].append({'argv': argv, 'exit': result.returncode, 'stdoutSha256': hashlib.sha256(result.stdout).hexdigest(), 'stderrSha256': hashlib.sha256(result.stderr).hexdigest()})
    if result.returncode:
        break
receipt['status'] = 'PASS' if len(receipt['results']) == 3 and all(r['exit'] == 0 for r in receipt['results']) else 'FAIL'
with (BASE / 'static-receipt.json').open('x', encoding='utf-8') as out:
    json.dump(receipt, out, indent=2)
    out.write('\n')
print(json.dumps({'status': receipt['status'], 'exits': [r['exit'] for r in receipt['results']]}))
raise SystemExit(0 if receipt['status'] == 'PASS' else 1)
