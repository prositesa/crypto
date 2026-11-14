"""One changed Hub test target in a complete private static context; never imports tests."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TARGET = 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda b: hashlib.sha256(b).hexdigest()
assert len(sys.argv) == 6
candidate_name, candidate_sha, expected_head, evidence_rel, case_name = sys.argv[1:]
assert len(candidate_sha) == 64 and len(expected_head) == 40
assert case_name.isidentifier()

def extended(path):
    assert path.is_absolute() and path.is_relative_to(R / '.cache') and '..' not in path.parts
    return Path('\\\\?\\' + str(path))

candidate_normal = Path(candidate_name.removeprefix('\\\\?\\'))
assert candidate_normal.is_relative_to(R / '.cache/p6-full-closure')
candidate = extended(candidate_normal)
N = extended(R / evidence_rel)
K = R / '.cache' / case_name / 'context'
assert not N.exists() and not K.exists()
assert sha(candidate.read_bytes()) == candidate_sha
ast.parse(candidate.read_text(encoding='utf-8'))
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, check=True, capture_output=True).stdout

def capture():
    assert git('rev-parse', 'HEAD').decode().strip() == expected_head
    status = git('status', '--porcelain', '--untracked-files=no', '--', '.', ':(exclude)' + PROTECTED)
    assert not status.strip()
    metadata = git('ls-files', '--stage', '-z')
    rows = {}
    for raw in metadata.rstrip(b'\0').split(b'\0'):
        left, name = raw.split(b'\t', 1)
        mode, oid, stage = left.decode().split()
        assert stage == '0'
        rows[name.decode('utf-8')] = (mode, oid)
    assert len(rows) == 2591 and rows[PROTECTED][1] == OID
    names = git('ls-files', '-z', '--', '*.py', '*/py.typed', 'pyproject.toml', 'requirements-dev.lock', 'requirements.lock').decode('utf-8').rstrip('\0').split('\0')
    assert len(names) == 2110 and PROTECTED not in names
    inputs = {}
    for name in names:
        b = (W / name).read_bytes()
        blob = hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()
        assert blob == rows[name][1], name
        inputs[name] = sha(b)
    return {'head': expected_head, 'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(), 'metadata_sha256': sha(metadata), 'inputs': inputs, 'protected': 'NAME_AND_GIT_METADATA_ONLY_UNREAD'}

before = capture()
N.mkdir(parents=True)
K.mkdir(parents=True)
for name, pin in before['inputs'].items():
    b = (W / name).read_bytes()
    assert sha(b) == pin
    dest = K / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b)
(K / TARGET).write_bytes(candidate.read_bytes())
expected = dict(before['inputs'])
expected[TARGET] = candidate_sha

def context_capture():
    actual = {f.relative_to(K).as_posix(): sha(f.read_bytes()) for f in K.rglob('*') if f.is_file()}
    assert actual == expected
    return actual

context_before = context_capture()
command = [str(R / '.venv/Scripts/python.exe'), '-I', '-m', 'mypy', '--config-file', str(K / 'pyproject.toml'), '--no-incremental', '--cache-dir', str(N / 'mypy-cache'), TARGET]
(N / 'START.json').write_bytes((json.dumps({'utc': datetime.now(timezone.utc).isoformat(), 'command': command, 'before': before, 'context_before': context_before, 'candidate_sha256': candidate_sha, 'target_count': 1, 'scope': 'PRIVATE_STATIC_CONTEXT_NOT_GATE_ACCEPTANCE'}, indent=2) + '\n').encode('utf-8'))
print('ONE_TARGET_MYPY_RUNNING', flush=True)
with (N / 'stdout.log').open('xb') as out, (N / 'stderr.log').open('xb') as err:
    child = subprocess.Popen(command, cwd=K, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_bytes((json.dumps({'workflow_pid': os.getpid(), 'mypy_pid': child.pid}) + '\n').encode('utf-8'))
    code = child.wait()
after = capture()
context_after = context_capture()
held = before == after and context_before == context_after and sha(candidate.read_bytes()) == candidate_sha
result = {'exit': code, 'identity_qualified': held, 'head': expected_head, 'candidate_sha256': candidate_sha, 'target_count': 1, 'tracked_static_inputs': 2110, 'inputs_include_deploy_python15': True, 'context_complete': True, 'protected': 'NAME_AND_GIT_METADATA_ONLY_UNREAD', 'stdout_sha256': sha((N / 'stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'stderr.log').read_bytes()), 'scope': 'PRIVATE_STATIC_CONTEXT_NOT_GATE_ACCEPTANCE'}
(N / 'RESULT.json').write_bytes((json.dumps(result, indent=2) + '\n').encode('utf-8'))
print(json.dumps(result), flush=True)
print((N / 'stdout.log').read_text(encoding='utf-8')[-4000:])
print((N / 'stderr.log').read_text(encoding='utf-8')[-1000:])
assert held
raise SystemExit(code)
