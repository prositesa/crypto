"""Workflow-only checked Git calls with original failure evidence retained before raising."""
from pathlib import Path
import json
import subprocess
import sys
import uuid

AREA = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/git-failures')


def runner(argv, *, check=True, capture_output=True):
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
