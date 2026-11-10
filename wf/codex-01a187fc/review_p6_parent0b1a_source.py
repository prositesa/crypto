from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/worker-parent-death-current-input-v1/source-current-v1'
HEAD = '0b1a013b15abcbab86fab934298e8e80628740ea'
BASE = 'f65a5d2b15b01f15bb7f6f2646aa9991fb8db2bf'
ORIGINAL = '532111c43814b777e1715b2c3a17d0ae8edbd067'
TEST = 'tests/unit/deploy/test_brain_worker_parent_death.py'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
raw = (N / 'FROZEN_SOURCE_PACKET.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '8a1e3019142d4fb88d88b4bac6341b6adb547d93f9c0dfe21150fb65bb922c24'
packet = json.loads(raw)
assert packet['head'] == HEAD
assert hashlib.sha256((N / 'SOURCE_INVERSE.json').read_bytes()).hexdigest() == 'ec40862e1dea47fcad223b9ed1537964a1fe07eb1c1a601dd9f8330ba5744d45'
assert set(git('diff', '--name-only', BASE, HEAD).decode().splitlines()) == {TEST, 'AGENTS.md', 'docs/HANDOFF.md'}
source = git('show', HEAD + ':' + TEST)
assert hashlib.sha256(source).hexdigest() == 'f01cfeec06e2a39dcc689246ba311bcdaaa0856226d032e58c2edfbc2a285160'
old = ast.parse(git('show', ORIGINAL + ':' + TEST).decode('utf-8'))
new = ast.parse(source.decode('utf-8'))
old_defs = {node.name: node for node in old.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
new_defs = {node.name: node for node in new.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
held = [name for name in old_defs if name != '_scenario']
assert len(held) == 7
assert all(ast.dump(old_defs[name], include_attributes=False) == ast.dump(new_defs[name], include_attributes=False) for name in held)
for name in ('deploy/router/brain_spawn_helper.py', 'scripts/linux_gate.py', 'tests/unit/scaffold/test_hypothesis.py'):
    assert git('rev-parse', BASE + ':' + name) == git('rev-parse', HEAD + ':' + name)
entries = [item.split(b'\t', 1)[1] for item in git('ls-tree', '-r', '-z', HEAD).split(b'\0') if item]
assert len(entries) == 2488 and b'deploy/router/bootstrap.toml' not in entries
review = {'head': HEAD, 'tree': packet['tree'], 'reviewer': 'Root nonauthor', 'status': 'CLOSED0_SOURCE_ONLY', 'scope': 'Existing kernel parent-death test leaf plus exact missing-birth/children-list-only owned cleanup; no runtime helper or whole phase acceptance', 'source_sha256': hashlib.sha256(source).hexdigest(), 'old_other_definitions_AST_exact': held, 'whole_inverse_sha256': 'ec40862e1dea47fcad223b9ed1537964a1fe07eb1c1a601dd9f8330ba5744d45', 'Git_metadata_count': 2488, 'protected_name': 'ABSENT_GIT_METADATA_ONLY', 'manual_findings': [], 'reviewed': ['Coordinator own SID==PID/stable birth/subreaper measured before fork and checked again', 'Original worker only setpgid, never setsid; finite no-provider stub', 'Only missing children-list FileNotFound may use kernel procstat scan, and matching SID candidates require actual adopted PPID/current start around pidfd', 'pidfd signal then positive wait/reap; WNOWAIT distinguishes live unregistered worker; strict kernel ECHILD and FD census remain', 'Original pending error remains on cleanup refusal; cleanup cannot supply original natural-death success', 'Original four test bodies/30 assertions/return and 3/8/15 bounds retained; six new physical controls require real untouched live child then original retirement', 'Parent-only run_bounded import skips new tests/project imports under isolated -I child', 'Production helper/runner inputs whole Git blobs unchanged'], 'not_qualified': ['New10 all UNRUN', 'Old source historical4 pass receipts remain unconfirmed and are not reused as actual current', 'Full proc loss/provider setsid/outer timeout and broader failure-path cleanup', 'Root roles/UID drop/installed factory/P0/full phase/final gates/merge/deploy'], 'next': 'Default canonical PG on exact2488 then actual declared module10 on Linux and router; no whole gate for this piece'}
target = N / 'ROOT_PARENT_REPORT_SOURCE_REVIEW.json'
assert not target.exists()
target.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
print('REVIEW_SHA', hashlib.sha256(target.read_bytes()).hexdigest())
selectors = N / 'whole_declared10.json'
assert not selectors.exists()
selectors.write_text(json.dumps([TEST], indent=2) + '\n', encoding='utf-8')
helper = R / '_wf/codex-01a187fc/run_current_source_pregate.py'
current = helper.read_bytes()
old_line = b'expected_count in {2487, 2512, 2564, 2566}'
assert current.count(old_line) == 1
backup = helper.with_name('run_current_source_pregate_before_parent2488.py')
assert not backup.exists()
backup.write_bytes(current)
changed = current.replace(old_line, b'expected_count in {2487, 2488, 2512, 2564, 2566}', 1)
helper.write_bytes(changed)
compile(changed, str(helper), 'exec')
print('WF_ONLY_ADD_MEASURED_COUNT_2488', hashlib.sha256(changed).hexdigest())
