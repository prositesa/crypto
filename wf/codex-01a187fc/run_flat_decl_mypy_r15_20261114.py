"""One serialized configured Mypy run against immutable shadow candidates."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
lease = json.loads((R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_R15_FLAT_SOURCE_DECLARATION_LEASE.json').read_bytes())
E = Path(lease['cache_output'])
sha = lambda b: hashlib.sha256(b).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

def context():
    names = git('ls-files', '-z').decode('utf-8').split('\0')
    result = {}
    for name in sorted(names):
        if not name or name == 'deploy/router/bootstrap.toml':
            continue
        if ((name.startswith(('src/', 'tests/', 'scripts/', 'tools/')) and name.endswith('.py'))
                or name in {'pyproject.toml', 'requirements.lock', 'requirements-dev.lock'}):
            result[name] = sha((W/name).read_bytes())
    return {'head': git('rev-parse', 'HEAD').decode().strip(),
            'tree': git('rev-parse', 'HEAD^{tree}').decode().strip(),
            'public_status': git('status', '--porcelain', '--', '.', ':(exclude)deploy/router/bootstrap.toml').decode(),
            'files': result}

projection_raw = (E/'SOURCE_PROJECTION.json').read_bytes()
assert sha(projection_raw) == '4e7104e8ddba0fcc4903366853ada464f0fb4f34fd720da00c4a9456dd41cdbb'
projection = json.loads(projection_raw)
expected = {name: row['candidate'] for name, row in projection['files'].items()}
candidate_before = {name: sha((E/'candidate'/name).read_bytes()) for name in expected}
assert candidate_before == expected
assert all(sha((W/name).read_bytes()) == digest for name, digest in lease['files_before'].items())
before = context()
assert not before['public_status']
argv = [sys.executable, '-I', '-B', '-m', 'mypy', '--no-incremental', '--cache-dir', str(E/'mypy-cache')]
for name in expected:
    argv.extend(('--shadow-file', str(W/name), str(E/'candidate'/name)))
argv.extend(str(W/name) for name in expected)
start = {'at': datetime.now(timezone.utc).isoformat(), 'status': 'RUNNING_STATIC_ONLY',
         'argv': argv, 'cwd': str(W), 'context_before': before,
         'candidate_before': candidate_before, 'scope_projection_sha256': sha(projection_raw),
         'canonical_mypy_slot': 'Root notified all three helpers; their typing held; private cache, no overlap',
         'runtime': 'UNRUN', 'phase5': 'OPEN'}
start_path = E/'MYPY1_START.json'
assert not start_path.exists()
start_path.write_text(json.dumps(start, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'status': 'ROOT_FLAT3_MYPY_RUNNING', 'head': before['head'],
                  'context_files': len(before['files']), 'candidate': candidate_before}), flush=True)
done = subprocess.run(argv, cwd=W, env=env, capture_output=True, check=False)
(E/'MYPY1.stdout.log').write_bytes(done.stdout)
(E/'MYPY1.stderr.log').write_bytes(done.stderr)
candidate_after = {name: sha((E/'candidate'/name).read_bytes()) for name in expected}
after = context()
identity = before == after and candidate_before == candidate_after
result = {'at': datetime.now(timezone.utc).isoformat(), 'exit': done.returncode,
          'identity_qualified': identity, 'candidate_after': candidate_after,
          'context_after': after, 'start_sha256': sha(start_path.read_bytes()),
          'stdout_sha256': sha(done.stdout), 'stderr_sha256': sha(done.stderr),
          'runtime': 'UNRUN', 'phase5': 'OPEN'}
path = E/'MYPY1_RESULT.json'
path.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'status': 'ROOT_FLAT3_MYPY_TERMINAL', 'exit': done.returncode,
                  'identity_qualified': identity, 'context_files': len(after['files']),
                  'receipt_sha256': sha(path.read_bytes()),
                  'stdout': done.stdout.decode('utf-8'), 'stderr': done.stderr.decode('utf-8')}), flush=True)
raise SystemExit(done.returncode if identity else 90)
