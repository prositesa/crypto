"""Only released SI6A server/slots files; no pytest or incomplete MANIFEST checks."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
OUT = Path(__file__).resolve().parent / sys.argv[1]
OUT.mkdir()
files = ['src/trader_safebox/attestd/server.py', 'src/trader_safebox/attestd/slots.py',
         'tests/safebox/attestd/test_server.py', 'tests/safebox/attestd/test_slots.py']
ruff = str(ROOT / '.venv/Scripts/ruff.exe')
python = str(ROOT / '.venv/Scripts/python.exe')
commands = [('format', [ruff, 'format', *files]), ('ruff', [ruff, 'check', *files]),
            ('mypy', [python, '-m', 'mypy', '--strict', *files]),
            ('format-check', [ruff, 'format', '--check', *files])]
results = []
for name, command in commands:
    done = subprocess.run(command, cwd=WT, capture_output=True)
    raw = done.stdout + done.stderr
    log = OUT / (name + '.log')
    log.write_bytes(raw)
    results.append({'tool': name, 'exit': done.returncode, 'command': command,
                    'log': str(log), 'log_sha256': hashlib.sha256(raw).hexdigest()})
    print(json.dumps({'tool': name, 'exit': done.returncode,
                      'output': raw.decode('utf-8', errors='replace')}), flush=True)
receipt = {'status': 'STATIC_PASS' if all(row['exit'] == 0 for row in results) else 'STATIC_RED',
           'results': results,
           'source_files': {name: hashlib.sha256((WT / name).read_bytes()).hexdigest() for name in files},
           'pytest_runs': 0, 'native_runs': 0, 'MANIFEST_and_socket_grants_owned_by_root': True}
(OUT / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
raise SystemExit(0 if receipt['status'] == 'STATIC_PASS' else 1)
