from pathlib import Path
import datetime
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '6a24ad4ec53d908c5345bc4bbd90e0e052621267'
TREE = '3f95231d29de57c8915b076a8ff9f69ccb582a75'
F = R / '.claude/worktrees/run-p6-coherent-6a24-pg'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
Q = B / 'current-coherent-6a24'
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
sha = lambda data: hashlib.sha256(data).hexdigest()

def git(*args, cwd=F):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=cwd, env=env)

assert sha(T.read_bytes()) == TSHA
packet_raw = (B / 'integration-main-docs/MAIN_DOC_INTEGRATION_PACKET.json').read_bytes()
assert sha(packet_raw) == '2d45827887ed53db608e2eb77ac0f35807b514e2bdc3c2ef77a7b5e6a899a81f'
packet = json.loads(packet_raw)
assert packet['head'] == HEAD and packet['tree'] == TREE
assert not Q.exists() and not F.exists()
Q.mkdir()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, check=True, env=env, stdout=subprocess.DEVNULL)

def once(name, value):
    path = Q / name
    assert not path.exists(), name
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')

def capture():
    assert git('rev-parse', 'HEAD').decode().strip() == HEAD
    assert git('rev-parse', 'HEAD^{tree}').decode().strip() == TREE
    assert not git('status', '--porcelain') and not git('branch', '--show-current').strip()
    assert git('rev-parse', '--show-object-format').decode().strip() == 'sha1'
    entries = {}
    for line in git('ls-tree', '-r', '-z', HEAD).split(b'\0'):
        if not line:
            continue
        meta, name = line.split(b'\t', 1)
        mode, kind, oid = meta.decode('ascii').split()
        assert kind == 'blob' and mode in ('100644', '100755')
        entries[name.decode('utf-8')] = {'mode': mode, 'git_blob': oid}
    index = {}
    for line in git('ls-files', '--stage', '-z').split(b'\0'):
        if not line:
            continue
        meta, name = line.split(b'\t', 1)
        mode, oid, stage = meta.decode('ascii').split()
        assert stage == '0'
        index[name.decode('utf-8')] = {'mode': mode, 'git_blob': oid}
    assert entries == index and len(entries) == 2512
    assert 'deploy/router/bootstrap.toml' not in entries
    rows = {}
    for name, item in entries.items():
        path = F / name
        assert path.resolve().is_relative_to(F.resolve())
        info = path.lstat()
        assert stat.S_ISREG(info.st_mode) and not path.is_symlink(), name
        raw = path.read_bytes()
        oid = hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()
        assert oid == item['git_blob'], name
        rows[name] = {**item, 'bytes': len(raw), 'sha256': sha(raw), 'physical_raw_git_oid': oid}
    assert sha(T.read_bytes()) == TSHA
    return {'head': HEAD, 'tree': TREE, 'tracked_files': len(rows), 'detached': True, 'clean': True, 'git_object_format': 'sha1', 'git_optional_locks': '0', 'files': rows, 'pregate_sha256': TSHA}

before = capture()
once('BEFORE.json', before)
once('START.json', {'head': HEAD, 'tree': TREE, 'worktree': str(F), 'tool_sha256': TSHA, 'packet_sha256': sha(packet_raw), 'time_utc': datetime.datetime.now(datetime.UTC).isoformat(), 'mode': 'CANONICAL_DEFAULT_FULL_AFFECTED_NO_OVERRIDES', 'tests_or_native_or_build': False, 'status': 'RUNNING', 'source_2512_RAW': True, 'user_inbox_poll_suspended': True})
print('CURRENT_P6_DEFAULT_PREGATE_STARTED', HEAD, flush=True)
stdout = Q / 'PREGATE.stdout.log'
stderr = Q / 'PREGATE.stderr.log'
with stdout.open('xb') as out, stderr.open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(T), str(F)], cwd=R, env=env, stdout=out, stderr=err)
    once('PROCESS.json', {'workflow_pid': os.getpid(), 'pregate_pid': child.pid, 'head': HEAD})
    code = child.wait()
after = capture()
once('AFTER.json', after)
exact = before == after
output = stdout.read_text(encoding='utf-8')
affected = []
for line in output.splitlines():
    if line.startswith('PREGATE-AFFECTED '):
        affected = json.loads(line.removeprefix('PREGATE-AFFECTED '))
result = {'head': HEAD, 'tree': TREE, 'worktree': str(F), 'exit': code, 'source_all2512_RAW_before_after_exact': exact, 'tool_sha256': TSHA, 'stdout_sha256': sha(stdout.read_bytes()), 'stderr_sha256': sha(stderr.read_bytes()), 'before_sha256': sha((Q / 'BEFORE.json').read_bytes()), 'after_sha256': sha((Q / 'AFTER.json').read_bytes()), 'actual_affected_paths': affected, 'actual_affected_count': len(affected), 'no_scope_or_base_override': True, 'tests_or_native_or_build': False, 'status': 'TERMINAL_PREGATE_ONLY_NO_READY_OR_PHASE_ACCEPTANCE'}
once('RESULT.json', result)
print('CURRENT_P6_DEFAULT_PREGATE_TERMINAL', json.dumps({key: result[key] for key in ['head', 'exit', 'source_all2512_RAW_before_after_exact', 'actual_affected_count']}), flush=True)
print(output[-1800:])
print(stderr.read_text(encoding='utf-8')[-1800:])
assert exact
raise SystemExit(code)
