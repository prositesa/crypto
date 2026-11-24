"""Ask the shared tool for scope only; no qualifying static or Linux leg is claimed."""
from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
WORK = ROOT / '.cache/p5-workers/h3-transport-scope'
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = WORK / '.cache/h3-transport-scope'
OUT = AREA / 'affected-selector-passive-final'
OUT.mkdir(exist_ok=False)
spec = importlib.util.spec_from_file_location('guard', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
head = guard.git(WORK, 'rev-parse', 'HEAD')
assert head == '2a6e6529704d4894d242893cf6341e70d2ee875e'
assert not guard.git(WORK, 'status', '--porcelain')
tool = CANON / '_wf/claude-85437152/pregate.py'
before = hashlib.sha256(tool.read_bytes()).hexdigest()
args = ['C:/Python314/python.exe', '-I', str(tool), str(WORK), '--base',
        '7203f611e10b23259b7795ce4fc2796f491ae82d', '--affected-only']
result = subprocess.run(args, cwd=WORK, capture_output=True, timeout=300)
(OUT / 'stdout.txt').write_bytes(result.stdout)
(OUT / 'stderr.txt').write_bytes(result.stderr)
assert before == hashlib.sha256(tool.read_bytes()).hexdigest()
assert guard.git(WORK, 'rev-parse', 'HEAD') == head and not guard.git(WORK, 'status', '--porcelain')
lines = result.stdout.decode('utf-8').splitlines()
report = {'scope': 'AFFECTED_SELECTION_ONLY_NOT_QUALIFYING', 'head': head,
          'args': args, 'exit': result.returncode, 'tool_sha256': before,
          'selection': [line for line in lines if line.startswith(('PREGATE-AFFECTED ', 'PREGATE-LEG-A '))],
          'runtime': False, 'full_static_pre_gate': False}
(OUT / 'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(result.stdout.decode('utf-8'))
print(result.stderr.decode('utf-8'))
raise SystemExit(result.returncode)
