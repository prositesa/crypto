import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1/pregate-remedy-v1'
HEAD = '2e5bc762cceac8aa31be1496ee41d28fd802009b'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def identity() -> dict[str, object]:
    index = git('ls-files', '-s')
    return {'utc': datetime.now(timezone.utc).isoformat(), 'head': git('rev-parse', 'HEAD').decode().strip(), 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'status': git('status', '--porcelain').decode('utf-8').splitlines(), 'tracked_count': len(index.splitlines()), 'index_sha256': hashlib.sha256(index).hexdigest(), 'origin_main': git('rev-parse', 'origin/main').decode().strip()}

out = Q / 'PRE_GATE_AFTER_SIX_PINS_RECEIPT.json'
assert not out.exists()
before = identity()
assert before['head'] == HEAD and not before['status']
command = ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/pregate.py'), str(W)]
run = subprocess.run(command, cwd=W, capture_output=True, text=True, encoding='utf-8', errors='replace')
output = run.stdout + run.stderr
(Q / 'PRE_GATE_AFTER_SIX_PINS.log').write_text(output, encoding='utf-8')
after = identity()
same = all(before[k] == after[k] for k in ('head', 'tree', 'status', 'tracked_count', 'index_sha256'))
record = {'kind': 'STATIC_ONLY_DEFAULT_PREGATE_NO_NATIVE', 'command': command, 'before': before, 'after': after, 'identity': 'PROVEN_CLEAN_UNCHANGED' if same and not before['status'] else 'UNQUALIFIED_IDENTITY', 'exit': run.returncode, 'printed_affected_command': next((line.strip() for line in output.splitlines() if 'run_with_receipt.py' in line), None), 'native_dispatch': 0, 'scope': 'Preserve current actual result; no native/full/merge readiness. Account fixture remains ownership HOLD unless separate explicit release.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(output)
print('STATIC_RECEIPT', record['identity'], hashlib.sha256(out.read_bytes()).hexdigest())
raise SystemExit(run.returncode if same else 2)
