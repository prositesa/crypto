"""Preserve the required original end-sync result, without retry or lock intervention."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-startup-formal54-v1/end-sync-v1'
assert not E.exists()
E.mkdir()
command = ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', 'scripts/sync_state.py', 'sync']
started = datetime.now(timezone.utc).isoformat()
with (E / 'stdout.log').open('wb') as out, (E / 'stderr.log').open('wb') as err:
    process = subprocess.Popen(command, cwd=R, stdout=out, stderr=err)
    (E / 'START.json').write_text(json.dumps({'started_utc': started, 'command': command, 'cwd': str(R), 'pid': process.pid}, indent=2) + '\n', encoding='utf-8')
    code = process.wait()
result = {'started_utc': started, 'finished_utc': datetime.now(timezone.utc).isoformat(), 'command': command, 'pid': process.pid, 'exit': code,
          'artifacts': {name: {'bytes': (E / name).stat().st_size, 'sha256': hashlib.sha256((E / name).read_bytes()).hexdigest()} for name in ('START.json', 'stdout.log', 'stderr.log')},
          'lock_intervention': False, 'mirror_confirmation': 'Inspect original output; no completeness inferred by this wrapper.'}
(E / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'exit': code, 'pid': process.pid, 'result_sha256': hashlib.sha256((E / 'RESULT.json').read_bytes()).hexdigest()}))
raise SystemExit(code)
