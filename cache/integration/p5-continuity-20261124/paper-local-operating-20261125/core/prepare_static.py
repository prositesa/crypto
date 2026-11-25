from pathlib import Path
import datetime
import hashlib
import json
import shutil
import subprocess
import tempfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
PACKET = Path(__file__).resolve().parent
PATHS = {
    'src/trader/sys/service/paper_inputs.py': 'paper_inputs.candidate.py',
    'src/trader/sys/service/paper_service.py': 'paper_service.candidate.py',
    'tests/unit/service/test_default_paper_operating_producers.py':
        'test_default_paper_operating_producers.candidate.py',
}
ruff = 'C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe'
rows = []
for target, candidate in PATHS.items():
    path = PACKET / candidate
    result = subprocess.run(
        [ruff, 'format', '--no-cache', '--stdin-filename', target, '-'],
        input=path.read_bytes(), capture_output=True, check=False,
    )
    if result.returncode:
        raise SystemExit(result.stderr.decode())
    path.write_bytes(result.stdout)
    for command in ('check', 'format'):
        args = [ruff, command, '--no-cache']
        if command == 'format':
            args += ['--check']
        args += ['--stdin-filename', target, '-']
        result = subprocess.run(args, input=path.read_bytes(), capture_output=True, check=False)
        (PACKET / (path.stem + '.' + command + '.stdout')).write_bytes(result.stdout)
        (PACKET / (path.stem + '.' + command + '.stderr')).write_bytes(result.stderr)
        rows.append({'target': target, 'command': command, 'exit': result.returncode})
        if result.returncode:
            raise SystemExit(result.stdout.decode() + result.stderr.decode())
parent = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/pregate-cache').resolve()
cache = Path(tempfile.mkdtemp(prefix='mypy-paper-local-', dir=parent)).resolve()
assert cache.parent == parent and cache.name.startswith('mypy-paper-local-')
args = ['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe', '-m', 'mypy',
        '--strict', '--show-traceback', '--cache-dir', str(cache)]
for target, candidate in PATHS.items():
    args += ['--shadow-file', str(ROOT / target), str(PACKET / candidate)]
args += [str(ROOT / target) for target in PATHS if not target.startswith('tests/')]
args += [str(PACKET / 'test_default_paper_operating_producers.candidate.py')]
started = datetime.datetime.now(datetime.timezone.utc).isoformat()
try:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, check=False)
    (PACKET / 'mypy.stdout.txt').write_bytes(result.stdout)
    (PACKET / 'mypy.stderr.txt').write_bytes(result.stderr)
    evidence = {
        'args': args, 'cwd': str(ROOT), 'started': started,
        'finished': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'exit': result.returncode, 'ruff': rows, 'cache': str(cache),
        'cache_removed_after_terminal': True,
        'candidate_sha256': {target: hashlib.sha256((PACKET / candidate).read_bytes()).hexdigest()
                            for target, candidate in PATHS.items()},
    }
    (PACKET / 'static-result.json').write_text(json.dumps(evidence, indent=2) + '\n')
    print(result.returncode, result.stdout.decode(), result.stderr.decode())
finally:
    assert cache.parent == parent and cache.name.startswith('mypy-paper-local-')
    shutil.rmtree(cache)
