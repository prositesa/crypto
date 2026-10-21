"""Fresh published-tree freeze, then the ordinary authoritative Linux full gate."""
import hashlib
import json
from pathlib import Path
import subprocess
import time

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
assert git('status', '--porcelain') == ''
head = git('rev-parse', 'HEAD')
assert head == git('rev-parse', 'origin/main')
assert head.startswith('12f47ec5')
paths = [p for p in subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0') if p]
assert len(paths) == 967 and len(set(paths)) == 967
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p: sha(root / p) for p in paths}
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
same = {str(memory / name): sha(memory / name) for name in ('MEMORY.md', 'project_ai-trader-desktop.md')}
freeze = {'head': head, 'origin': head, 'status': '', 'pins': pins,
          'shared_memory_pins': same, 'expected_passed_each_leg': 24071,
          'label': 'R11-STAGEA-MINIMUM', 'unchanged_ledger_sha256': pins['scripts/linux_ledger.json']}
target = here / 'combined-before-01a16039.json'
assert not target.exists()
target.write_text(json.dumps(freeze, indent=2) + '\n')
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', freeze['label']]
started = time.monotonic()
with (here / 'combined-host-01a16039.stdout.txt').open('x') as output, (here / 'combined-host-01a16039.stderr.txt').open('x') as errors:
    result = subprocess.run(command, cwd=root, stdout=output, stderr=errors)
unchanged = all(sha(root / p) == value for p, value in pins.items())
same_unchanged = all(sha(Path(p)) == value for p, value in same.items())
receipt = {'exit': result.returncode, 'seconds': round(time.monotonic()-started, 3), 'command': command,
           'freeze_sha256': sha(target), 'all967_tracked_bytes_unchanged': unchanged,
           'same_existing_memory2_unchanged': same_unchanged,
           'head_origin_status_unchanged': git('rev-parse', 'HEAD') == head == git('rev-parse', 'origin/main') and not git('status', '--porcelain'),
           'raw_audit_required_before_acceptance': True}
(here / 'combined-host-01a16039-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt, indent=2))
print((here / 'combined-host-01a16039.stdout.txt').read_text()[-5000:])
print((here / 'combined-host-01a16039.stderr.txt').read_text()[-2000:])
raise SystemExit(result.returncode)
