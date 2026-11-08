from pathlib import Path
import json
import os
import subprocess
from hashlib import sha256

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q = Path(__file__).parent
PY = Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe')
FILES = ['src/trader/sys/service/paper_financial_source.py',
         'src/trader/adapters/paper/venue.py',
         'src/trader/sys/service/paper_runtime.py',
         'src/trader/store/repos/paper.py', 'src/trader/store/runtime.py',
         'tests/unit/service/test_native_paper_financial_source.py',
         'tests/unit/service/test_native_paper_fresh_bootstrap.py',
         'tests/unit/store/test_native_paper_flat_root.py']
env = dict(os.environ, MYPYPATH=str(W / 'src'), PYTHONUTF8='1')
rows = []
for label, args in [('ruff', ['ruff','check']),
                    ('format', ['ruff','format','--check']),
                    ('mypy', ['mypy','--config-file',str(W/'pyproject.toml')])]:
    result = subprocess.run([str(PY),'-m',*args,*FILES], cwd=W, env=env,
                            capture_output=True, text=True, encoding='utf-8', check=False)
    output = result.stdout + result.stderr
    log = Q / ('WIP3_STATIC_' + label + '.log')
    if log.exists() and log.read_bytes() != output.encode('utf-8'):
        old = log.read_bytes()
        (Q / ('WIP3_STATIC_' + label + '_retained_' + sha256(old).hexdigest()[:12] + '.log')).write_bytes(old)
    log.write_text(output, encoding='utf-8')
    rows.append({'label':label, 'exit_code':result.returncode})
    print(label, result.returncode, output[:14000], flush=True)
    if result.returncode:
        break
(Q/'WIP3_STATIC.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
raise SystemExit(rows[-1]['exit_code'])
