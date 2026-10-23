"""Run the unmodified authoritative KR1 gate on the reviewed immutable archive once."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '336f8432f63bfbf1e94616de4fec399db051876a'
FOLDER = ROOT / '.cache/continuation-20261024/kr1' / ('gate-' + HEAD[:9])
SOURCE = FOLDER / 'source'
manifest_path = FOLDER / 'manifest.json'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
assert manifest['commit'] == HEAD
assert not (FOLDER / 'launcher.json').exists(), 'Never replay a completed or running gate.'
for relative, expected in manifest['tracked_sha256'].items():
    assert hashlib.sha256((SOURCE / relative).read_bytes()).hexdigest() == expected, relative
console = SOURCE / '.cache/kr1-gate-console.log'
assert not console.exists(), 'Preserve any earlier console output.'
argv = ['C:/Python314/python.exe', '-I', '-B', str(SOURCE / 'scripts/linux_gate.py'),
        'gate', '--label', 'KR1']
with console.open('wb') as output:
    child = subprocess.Popen(argv, cwd=SOURCE, stdin=subprocess.DEVNULL,
                             stdout=output, stderr=subprocess.STDOUT,
                             creationflags=subprocess.CREATE_NO_WINDOW)
    state = {'source_commit': HEAD, 'argv': argv, 'pid': child.pid,
             'launcher_pid': os.getpid(), 'console': str(console),
             'source_manifest': str(manifest_path), 'status': 'RUNNING',
             'allocated_docker_slots': 3}
    (FOLDER / 'launcher.json').write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(state), flush=True)
    exit_code = child.wait()
changed = [relative for relative, expected in manifest['tracked_sha256'].items()
           if hashlib.sha256((SOURCE / relative).read_bytes()).hexdigest() != expected]
state.update(status='COMPLETED', exit_code=exit_code, source_unchanged=not changed,
             changed_tracked_paths=changed,
             forbidden_root_console_exists=(SOURCE / 'gate-run.log').exists(),
             console_sha256=hashlib.sha256(console.read_bytes()).hexdigest())
(FOLDER / 'launcher.json').write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
print(json.dumps(state), flush=True)
sys.exit(exit_code if not changed else 1)
