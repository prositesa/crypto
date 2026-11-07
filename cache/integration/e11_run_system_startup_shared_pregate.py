import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1'
HEAD = 'ea4feb3d7d7236cca68a3b7677833b1e5c3ca362'
TOOL = R / '_wf/claude-85437152/pregate.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def identity() -> dict[str, object]:
    index = git('ls-files', '-s')
    return {'utc': datetime.now(timezone.utc).isoformat(), 'head': git('rev-parse', 'HEAD').decode().strip(), 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'status': git('status', '--porcelain').decode('utf-8').splitlines(), 'tracked_count': len(index.splitlines()), 'index_sha256': sha(index), 'origin_main': git('rev-parse', 'origin/main').decode().strip(), 'effective_merge_base': git('merge-base', 'origin/main', 'HEAD').decode().strip(), 'pregate_tool_sha256': sha(TOOL.read_bytes())}

out = Q / 'SHARED_GOVERNOR_DEFAULT_PREGATE_RECEIPT.json'
assert not out.exists()
before = identity()
assert before['head'] == HEAD and not before['status']
command = ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(TOOL), str(W)]
run = subprocess.run(command, cwd=W, capture_output=True, text=True, encoding='utf-8', errors='replace')
output = run.stdout + run.stderr
log = Q / 'SHARED_GOVERNOR_DEFAULT_PREGATE.log'
log.write_text(output, encoding='utf-8')
after = identity()
same = all(before[k] == after[k] for k in ('head', 'tree', 'status', 'tracked_count', 'index_sha256', 'effective_merge_base', 'pregate_tool_sha256'))
printed = next((line.strip() for line in output.splitlines() if 'run_with_receipt.py' in line), None)
scope = Q / 'PRINTED_ALL_OWNER_AFFECTED_LEG_SHARED_GOVERNOR.txt'
if printed is not None:
    scope.write_text(printed + '\n', encoding='utf-8')
record = {'kind': 'STATIC_ONLY_DEFAULT_CURRENT_MAIN_PREGATE_FOR_ORIGINAL_CAUSAL_CONTROL', 'command': command, 'before': before, 'after': after, 'identity': 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' if same and not before['status'] else 'UNQUALIFIED_IDENTITY_OR_INPUTS', 'exit': run.returncode, 'printed_affected_command': printed, 'log_sha256': sha(log.read_bytes()), 'native_dispatch': 0, 'source_scope': 'New original SYSTEM causal test ONLY; no Engine/OMS/journal/runtime_inputs/oldtest/package changes from b9. Original causal result not measured and no remedy authorized yet.', 'next': 'Root nonauthor preparation review, then coordinated ORIGINAL diagnostic after ClaudeTRAIN7 exclusive release. Printed all-owner leg and native/whole/main/phase acceptance are separate pending obligations; no static-to-native acceptance upgrade.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
for line in output.splitlines():
    if 'run_with_receipt.py' not in line:
        print(line)
print('FULL_LOG', str(log))
if printed is not None:
    print('PRINTED_ALL_OWNER_AFFECTED_COMMAND', str(scope))
print('STATIC_RECEIPT', record['identity'], sha(out.read_bytes()))
raise SystemExit(run.returncode if same else 2)
