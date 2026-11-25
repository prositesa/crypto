"""Log the unmodified official static pre-gate over the clean actual source."""

from pathlib import Path
import datetime
import hashlib
import json
import subprocess

REPO = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-b6-r8-01a20b62')
CACHE = Path(__file__).resolve().parent
TOOLS = Path('C:/Users/NSDAA/CRYPTO/_wf/claude-85437152')
SCOPE = json.loads((CACHE / 'UNION_SCOPE.json').read_bytes())


def digest(body):
    return hashlib.sha256(body).hexdigest()


def source_pins():
    return {name: digest((REPO / name).read_bytes()) for name in SCOPE['union32']}


expected = {
    'pregate.py': '15fdb4338dc02e17cba0b00d64136e00f155c1128cb9985a9556f00923d093cc',
    'self_oracle_guard.py': '5aff8559cd87590efde3e560037cbec1d1a07af75e038e86ea2b70b329d54585',
    'fence_guard.py': 'ec664c098a99c70d4c96edbe9ac60fde8a901b16fd335ea94dd0482adfd0a538',
}
before_tools = {name: digest((TOOLS / name).read_bytes()) for name in expected}
assert before_tools == expected
before = source_pins()
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip()
assert not subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=REPO)
command = ['C:/Python314/python.exe', '-I', str(TOOLS / 'pregate.py'), str(REPO), '--base', SCOPE['base']]
start = datetime.datetime.now(datetime.timezone.utc).isoformat()
result = subprocess.run(command, cwd='C:/Users/NSDAA/CRYPTO', capture_output=True, text=True, encoding='utf-8', errors='strict')
(CACHE / 'PREGATE.stdout.txt').write_bytes(result.stdout.encode('utf-8'))
(CACHE / 'PREGATE.stderr.txt').write_bytes(result.stderr.encode('utf-8'))
after = source_pins()
after_tools = {name: digest((TOOLS / name).read_bytes()) for name in expected}
record = {
    'command': command, 'actual_clean_head': head, 'base': SCOPE['base'],
    'started_utc': start, 'finished_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'exit_code': result.returncode, 'terminal': True,
    'before_source32': before, 'after_source32': after, 'source_unchanged': before == after,
    'before_tools': before_tools, 'after_tools': after_tools, 'tool_unchanged': before_tools == after_tools,
    'original_changed_line_contracts': True, 'no_mypy_skip_or_tool_edit': True,
    'fresh_owned_mypy_cache_cleanup_explicitly_authorized': True,
    'old_rejected_apply_proof_or_other_artifacts_deleted': False,
    'runtime_executed': False,
}
(CACHE / 'PREGATE_PROCESS.json').write_bytes((json.dumps(record, indent=2) + '\n').encode())
if result.returncode:
    (CACHE / 'FIRST_ACTUAL_PREGATE_FAILURE.json').write_bytes((json.dumps(record, indent=2) + '\n').encode())
assert before == after and before_tools == after_tools
print(json.dumps({'exit': result.returncode, 'head': head, 'source_unchanged': True,
                  'tool_unchanged': True, 'stdout_tail': result.stdout[-5000:], 'stderr_tail': result.stderr[-1000:]}), flush=True)
raise SystemExit(result.returncode)
