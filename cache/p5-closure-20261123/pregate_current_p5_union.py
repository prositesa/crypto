"""Official full static pre-gate on an untouched detached source snapshot."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON = Path('C:/Users/NSDAA/CRYPTO')
assert len(sys.argv) in (4, 5)
HEAD, BASE, LABEL = sys.argv[1:4]
SOURCE_ROOT = Path(sys.argv[4]).resolve(strict=True) if len(sys.argv) == 5 else ROOT
assert len(HEAD) == len(BASE) == 40 and all(c in '0123456789abcdef' for c in HEAD + BASE)
assert LABEL.startswith('PG-P5-') and all(c.isalnum() or c in '-_' for c in LABEL)
PARENT = CANON / '.cache/integration/frozen'
FROZEN = PARENT / LABEL
OUT = CANON / '.cache/integration/p5-continuity-20261124/integrated-p5-current' / LABEL
sys.path.insert(0, str(CANON / '_wf/claude-85437152'))
spec = importlib.util.spec_from_file_location('wf', CANON / '_wf/claude-85437152/qualify.py')
workflow = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = workflow
spec.loader.exec_module(workflow)
gs = importlib.util.spec_from_file_location('g', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(gs)
gs.loader.exec_module(guard)

def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')

assert Path(guard.git(ROOT, 'rev-parse', '--path-format=absolute', '--git-common-dir')).resolve() == Path(guard.git(SOURCE_ROOT, 'rev-parse', '--path-format=absolute', '--git-common-dir')).resolve()
source = workflow.receipt.ident(SOURCE_ROOT)
assert source['head'] == HEAD and not source['status_porcelain']
assert FROZEN.resolve().parent == PARENT.resolve() and not FROZEN.exists()
OUT.mkdir(parents=True, exist_ok=False)
proc = guard.runner(['git', '-C', str(SOURCE_ROOT), 'worktree', 'add', '--detach', str(FROZEN), HEAD])
(OUT / 'worktree-add.stdout.txt').write_bytes(proc.stdout)
(OUT / 'worktree-add.stderr.txt').write_bytes(proc.stderr)
before = workflow.receipt.ident(FROZEN)
assert before['head'] == HEAD and before['detached'] and not before['status_porcelain']
tools = [CANON / '_wf/claude-85437152' / name for name in ('pregate.py', 'qualify.py', 'run_with_receipt.py')]
args = ['C:/Python314/python.exe', '-I', str(tools[0]), str(FROZEN), '--base', BASE]
save('plan.json', {'scope': 'FULL_STATIC_PREPARATION_NOT_RUNTIME', 'head': HEAD, 'base': BASE,
                  'source': str(SOURCE_ROOT), 'before': before, 'args': args, 'tools': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in tools}})
started = datetime.now(timezone.utc).isoformat()
proc = subprocess.run(args, cwd=FROZEN, capture_output=True)
(OUT / 'stdout.txt').write_bytes(proc.stdout)
(OUT / 'stderr.txt').write_bytes(proc.stderr)
after = workflow.receipt.ident(FROZEN)
save('result.json', {'head': HEAD, 'base': BASE, 'started_utc': started,
                     'finished_utc': datetime.now(timezone.utc).isoformat(), 'exit': proc.returncode,
                     'before': before, 'after': after, 'runtime': False})
assert workflow.receipt.unchanged(before, after) and not after['status_porcelain']
archive, digest = workflow.archive_logs(OUT, FROZEN, LABEL)
save('archive.json', {'path': str(archive), 'sha256': digest})
workflow.cleanup(FROZEN, PARENT, SOURCE_ROOT, before)
assert not FROZEN.exists()
save('cleanup.json', {'frozen': str(FROZEN), 'removed': True, 'pre_gate_exit': proc.returncode, 'runtime': False})
print(proc.stdout.decode('utf-8', errors='replace')[-6500:])
print(proc.stderr.decode('utf-8', errors='replace')[-2000:])
print(json.dumps({'exit': proc.returncode, 'archive': str(archive), 'sha256': digest, 'frozen_removed': True}))
raise SystemExit(proc.returncode)
