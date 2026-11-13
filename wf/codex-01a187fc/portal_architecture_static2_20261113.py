"""Two owned architecture files: preserve, format when requested, then three static checks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-core-ipc'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-runtime-next-v1/root-architecture-client-v1'
names = ['tests/architecture/rules/scope_portal.py', 'tests/architecture/test_tripwires.py']
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert len(sys.argv) == 3 and sys.argv[2] in {'format', 'check'}
leaf = sys.argv[1]
assert leaf.startswith('static-') and '/' not in leaf and '\\' not in leaf
N = E / leaf
assert not N.exists()
N.mkdir()
deps = {'tests/__init__.py', 'tests/architecture/__init__.py', 'tests/conftest.py',
        'src/trader_dash/core.py', 'src/trader_domain/brain_adminwire.py',
        'src/trader_domain/brain_portal_view.py', 'src/trader_domain/health_wire.py',
        'docs/spec/readme-answers.md', 'docs/spec/RULES-PRECEDENCE.md', 'pyproject.toml'}
deps.update(p.relative_to(W).as_posix() for p in (W / 'tests/architecture/rules').glob('*.py'))
deps.difference_update(names)
pins = {name: sha((W / name).read_bytes()) for name in sorted(deps)}
assert pins['src/trader_dash/core.py'] == 'ccc57bab969b22af7726f2b7bc728e9f4e1ed018cb3d78d61047601756ede0ec'
before = {name: (W / name).read_bytes() for name in names}
for name, raw in before.items():
    p = N / 'BEFORE' / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    ast.parse(raw.decode('utf-8'))

def run(item):
    key, args = item
    with (N / (key + '.stdout.log')).open('xb') as out, (N / (key + '.stderr.log')).open('xb') as err:
        child = subprocess.Popen(args, cwd=W, stdout=out, stderr=err)
        (N / (key + '.PROCESS.json')).write_text(json.dumps({'pid': child.pid, 'workflow_pid': os.getpid(), 'command': args}) + '\n', encoding='utf-8')
        code = child.wait()
    stdout = (N / (key + '.stdout.log')).read_bytes()
    stderr = (N / (key + '.stderr.log')).read_bytes()
    return key, {'command': args, 'exit': code, 'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr)}

formatter = None
if sys.argv[2] == 'format':
    _, formatter = run(('format-write', [str(R / '.venv/Scripts/ruff.exe'), 'format', *names]))
    assert formatter['exit'] == 0
formatted = {name: (W / name).read_bytes() for name in names}
commands = {
    'ruff': [str(R / '.venv/Scripts/ruff.exe'), 'check', '--no-cache', *names],
    'format': [str(R / '.venv/Scripts/ruff.exe'), 'format', '--check', *names],
    'mypy': [str(R / '.venv/Scripts/mypy.exe'), '--strict', '--cache-dir', str(E / 'mypy'), *names],
}
with ThreadPoolExecutor(max_workers=3) as pool:
    results = dict(pool.map(run, commands.items()))
after = {name: (W / name).read_bytes() for name in names}
deps_after = {name: sha((W / name).read_bytes()) for name in pins}
result = {'source_before_format': {name: sha(raw) for name, raw in before.items()},
          'source_pins': {name: sha(raw) for name, raw in formatted.items()},
          'source_after': {name: sha(raw) for name, raw in after.items()},
          'source_held_during_checks': formatted == after, 'dependency_pins': pins,
          'dependencies_before_after_exact': deps_after == pins, 'format_write': formatter, 'checks': results,
          'scope': 'STATIC_ONLY_NO_PRODUCT_TEST_IMPORT_PYTEST_GATE_NATIVE_OR_ACCEPTANCE'}
(N / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'checks': {key: row['exit'] for key, row in results.items()}, 'source_held': formatted == after, 'deps_held': deps_after == pins, 'result_sha256': sha((N / 'RESULT.json').read_bytes())}))
for key, row in results.items():
    if row['exit']:
        print(key, (N / (key + '.stdout.log')).read_text(encoding='utf-8')[-7500:])
        print((N / (key + '.stderr.log')).read_text(encoding='utf-8')[-1000:])
assert formatted == after and deps_after == pins
raise SystemExit(int(any(row['exit'] for row in results.values())))
