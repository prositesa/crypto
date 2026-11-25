"""Workflow-only checked Git calls with original failure evidence retained before raising."""
from pathlib import Path
import json
import subprocess
import sys
import uuid

AREA = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/git-failures')
STATIC_PYTHON = Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe')


def staged_static(argv):
    """Cheap existing Ruff checks before own commits; never a qualifying pre-gate."""
    if len(argv) < 4 or argv[:2] != ['git', '-C'] or argv[3] != 'commit':
        return
    repo = Path(argv[2])
    result = subprocess.run(['git', '-C', str(repo), 'diff', '--cached', '--name-only',
        '--diff-filter=ACMR', '-z', '--', '*.py'], capture_output=True, check=True, timeout=90)
    paths = [str(repo / name.decode('utf-8')) for name in result.stdout.split(b'\0') if name]
    if not paths:
        return
    assert STATIC_PYTHON.is_file()
    for options in (['check', '--no-cache'], ['format', '--check', '--no-cache']):
        command = [str(STATIC_PYTHON), '-I', '-m', 'ruff', *options, *paths]
        checked = subprocess.run(command, cwd=repo, capture_output=True, timeout=90)
        if checked.returncode:
            AREA.mkdir(parents=True, exist_ok=True)
            evidence = AREA / (uuid.uuid4().hex + '.json')
            evidence.write_text(json.dumps({'scope':'OWN_COMMIT_CHEAP_RUFF_NOT_QUALIFYING',
                'argv':command,'cwd':str(repo),'exit':checked.returncode,
                'stdout':checked.stdout.decode('utf-8','replace'),
                'stderr':checked.stderr.decode('utf-8','replace')}, indent=2), encoding='utf-8')
            print('COMMIT_STATIC_FAILURE_EVIDENCE', str(evidence), file=sys.stderr)
            sys.stderr.write(checked.stdout.decode('utf-8','replace'))
            sys.stderr.write(checked.stderr.decode('utf-8','replace'))
            checked.check_returncode()


def runner(argv, *, check=True, capture_output=True):
    staged_static(argv)
    result = subprocess.run(argv, check=False, capture_output=capture_output, timeout=90)
    if result.returncode:
        AREA.mkdir(parents=True, exist_ok=True)
        evidence = AREA / (uuid.uuid4().hex + '.json')
        evidence.write_text(json.dumps({'argv': argv, 'exit': result.returncode,
            'stdout': (result.stdout or b'').decode('utf-8', 'replace'),
            'stderr': (result.stderr or b'').decode('utf-8', 'replace')}, indent=2), encoding='utf-8')
        print('GIT_FAILURE_EVIDENCE', str(evidence), file=sys.stderr)
        sys.stderr.write((result.stderr or b'').decode('utf-8', 'replace'))
        if check:
            result.check_returncode()
    return result


def git(repo, *arguments):
    return runner(['git', '-C', str(repo), *arguments]).stdout.decode('utf-8').strip()
