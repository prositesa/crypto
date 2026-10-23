from pathlib import Path
import json
import os
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
base = root / '.cache/continuation-20261024/public-brackets'
out = base / f'run-{len(list(base.glob("run-*"))) + 1:04d}'
out.mkdir(parents=True, exist_ok=False)
files = ['src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_verify.py',
         'tests/unit/risk/test_inputs.py', 'tests/unit/risk/test_verify_independence.py']
env = dict(os.environ)
env.update(PYTHONPATH=str(root / 'src'), PYTHONUTF8='1', HYPOTHESIS_PROFILE='gate',
           HYPOTHESIS_STORAGE_DIRECTORY=str(out / 'hypothesis'))
commands = [
    ('format', [str(root / '.venv/Scripts/ruff.exe'), 'format', *files]),
    ('ruff', [str(root / '.venv/Scripts/ruff.exe'), 'check', *files]),
    ('mypy', [str(root / '.venv/Scripts/mypy.exe'), '--strict', '--cache-dir', str(out / 'mypy'), *files]),
    ('focused', [str(root / '.venv/Scripts/python.exe'), '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                 '--basetemp', str(out / 'pt'), '--junitxml', str(out / 'focused.xml'),
                 'tests/unit/risk/test_inputs.py', 'tests/unit/risk/test_verify_independence.py']),
]
results = {}
for label, command in commands:
    with (out / f'{label}.log').open('wb') as log:
        done = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300)
    results[label] = done.returncode
    print(f'{label}: exit {done.returncode}', flush=True)
    if done.returncode:
        print((out / f'{label}.log').read_text(encoding='utf-8', errors='replace')[-6000:], flush=True)
        break
(out / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
raise SystemExit(any(results.values()))
