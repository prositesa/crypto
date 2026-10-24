"""Scoped development tools only; no pytest or incomplete MANIFEST check."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
OUT = ROOT / '.cache/continuation-20261024/p6-si6a-protocol-profile' / sys.argv[1]
OUT.mkdir()
files = ['src/trader_safebox/attestd/__init__.py', 'src/trader_safebox/attestd/protocol.py',
         'src/trader_safebox/attestd/spawn_profile.py', 'src/trader_safebox/attestd/data/__init__.py',
         'tests/safebox/attestd/__init__.py', 'tests/safebox/attestd/test_protocol.py',
         'tests/safebox/attestd/test_spawn_profile.py']
ruff = str(ROOT / '.venv/Scripts/ruff.exe')
python = str(ROOT / '.venv/Scripts/python.exe')
commands = [('format', [ruff, 'format', *files]), ('ruff', [ruff, 'check', *files]),
            ('mypy', [python, '-m', 'mypy', '--strict', *files]),
            ('format-check', [ruff, 'format', '--check', *files])]
results = []
for name, command in commands:
    done = subprocess.run(command, cwd=WT, capture_output=True)
    raw = done.stdout + done.stderr
    path = OUT / (name + '.log')
    path.write_bytes(raw)
    results.append({'tool': name, 'exit': done.returncode, 'command': command,
                    'log': str(path), 'log_sha256': hashlib.sha256(raw).hexdigest()})
    print(json.dumps({'tool': name, 'exit': done.returncode, 'output': raw.decode('utf-8', errors='replace')}), flush=True)
all_files = files + ['src/trader_safebox/attestd/data/deciders.toml']
receipt = {'status': 'STATIC_PASS' if all(row['exit'] == 0 for row in results) else 'STATIC_RED',
           'results': results, 'source_files': {name: hashlib.sha256((WT / name).read_bytes()).hexdigest() for name in all_files},
           'pytest_runs': 0, 'native_runs': 0, 'MANIFEST_owned_by_root_not_checked_incomplete': True}
(OUT / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
raise SystemExit(0 if receipt['status'] == 'STATIC_PASS' else 1)
