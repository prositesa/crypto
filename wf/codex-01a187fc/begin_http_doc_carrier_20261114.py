"""Start the released ordinary updated194-to195 docs-only join and preserve conflict bytes."""
from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-doc-carrier-194-195-v1'
P = json.loads((E / 'PREFLIGHT.json').read_bytes())
C = json.loads((E / 'PORTAL_COMMITTED_RESULT.json').read_bytes())
W = R / '.claude/worktrees/p6-portal-http-runtime'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_MERGE_AUTOEDIT='no')


def put(path, value):
    assert not path.exists()
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode())


def git(suffix, *args, allowed=(0,)):
    label = 'http-start-' + suffix
    command = ['git', '-c', 'core.fsmonitor=false', *args]
    with (E / (label + '.stdout.log')).open('xb') as out, (E / (label + '.stderr.log')).open('xb') as err:
        proc = subprocess.Popen(command, cwd=W, env=ENV, stdout=out, stderr=err)
        put(E / (label + '.PROCESS.json'), {'command': command, 'cwd': str(W), 'pid': proc.pid})
        code = proc.wait()
    raw = (E / (label + '.stdout.log')).read_bytes()
    put(E / (label + '.RESULT.json'), {'exit': code, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA((E / (label + '.stderr.log')).read_bytes())})
    assert code in allowed, (label, code)
    return code, raw


try:
    assert git('head', 'rev-parse', 'HEAD')[1].decode().strip() == P['http_before']['head']
    assert not git('status', 'status', '--porcelain=v1', '-z')[1]
    assert not git('index', 'diff', '--cached', '--name-only', '-z')[1]
    assert git('carrier-tree', 'rev-parse', C['head'] + '^{tree}')[1].decode().strip() == C['tree']
    for name, pin in P['http_before']['named_pins'].items():
        assert name != 'deploy/router/bootstrap.toml'
        assert SHA((W / name).read_bytes()) == pin, name
    code, _ = git('ordinary-merge', 'merge', '--no-ff', '--no-commit', C['head'], allowed=(0, 1))
    raw = git('unmerged', 'ls-files', '-u', '-z')[1]
    paths = sorted({r.split(b'\t', 1)[1].decode('utf-8') for r in raw.split(b'\0') if r})
    assert set(paths) <= {'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}, paths
    for name in paths:
        for stage in (1, 2, 3):
            data = git('conflict-' + str(stage) + '-' + name.replace('/', '_'), 'show', ':' + str(stage) + ':' + name)[1]
            path = E / 'CONFLICTS/http' / str(stage) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        path = E / 'CONFLICTS/http/worktree' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((W / name).read_bytes())
    put(E / 'HTTP_MERGE_PENDING.json', {'status': 'ORDINARY_DOC_MERGE_PENDING', 'ordinary_merge_exit': code,
                                      'head_before': P['http_before']['head'], 'carrier': C['head'], 'conflicts': paths,
                                      'source50_held_before': True, 'no_tests_or_gates': True})
    print(json.dumps({'status': 'HTTP_ORDINARY_MERGE_PENDING', 'conflicts': paths, 'carrier': C['head']}))
except BaseException as exc:
    put(E / 'HTTP_START_FAILURE.json', {'type': type(exc).__name__, 'message': str(exc), 'dependent_actions_stopped': True})
    raise
