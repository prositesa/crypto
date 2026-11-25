"""Official deploy test: reuse completed shared qualifications for these exact files.

Workflow only, stdlib only. This does not run or import production code, qualify
a diagnostic, relax a required leg, modify the router, or launch a second train.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

CANON = Path('C:/Users/NSDAA/CRYPTO')
CONFIG = CANON / '.cache/integration/venues-fullspeed-20261125/metadata-v2/qualified-release.json'
EXPECTED = {('x86', 'A'), ('x86', 'B'), ('native', 'A'), ('native', 'B')}
PAYLOAD = {'.cache/integration/public-market-20261124/DIAG-PUBLIC-PLAN-a755/aggTrades-plan.json', '.cache/integration/public-market-20261124/pinned-market-symbols.json', 'deploy/router/restart_tape_recorder.py', 'deploy/router/start-public-market.sh', 'deploy/router/start-recorder.sh', 'deploy/router/tape_recorder.py', 'deploy/router/venues.py', 'scripts/public_deribit_recorder.py', 'scripts/public_liquidation_recorder.py', 'scripts/public_market_history.py', 'scripts/public_market_reconcile.py', 'scripts/public_market_recorder.py'}


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def contained(relative: str) -> Path:
    path = CANON / relative
    require(not Path(relative).is_absolute() and path.resolve().is_relative_to(CANON.resolve()), 'release path leaves canonical project')
    require(not path.is_symlink() and not path.is_junction(), 'linked release evidence/source refused')
    return path


def read_json(path: Path) -> dict:
    value = json.loads(path.read_bytes())
    require(type(value) is dict, 'release JSON object required')
    return value


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(['git', '-C', str(CANON), *args], check=True, capture_output=True, text=True, timeout=30).stdout.strip()


def qualification(relative: str, head: str) -> tuple[str, str]:
    path = contained(relative)
    require(path.parent.parent.name == 'qualifications' and path.name == 'result.json', 'only shared full qualification results are accepted')
    result = read_json(path)
    require(result.get('status') == 'GREEN' and result.get('gate_exit') == 0 and result.get('pregate_exit') == 0, 'required qualification is not GREEN')
    require(result.get('identity') == 'PROVEN_CLEAN_AND_UNCHANGED' and result.get('worktree_removed') is True, 'terminal clean qualification proof required')
    require(result.get('head') == head and result.get('leg_launched') is True and result.get('required'), 'qualification source/scope differs')
    before, after = result['before'], result['after']
    require(before == after or all(before[key] == after[key] for key in ('head', 'tree', 'status_porcelain', 'tracked_files', 'tracked_index_sha256')), 'qualification inputs changed')
    require(before['head'] == head and before['detached'] is True and after['detached'] is True and not before['status_porcelain'], 'frozen source proof differs')
    archive = Path(result['archive'])
    require(archive.resolve().is_relative_to((CANON / '.cache/integration/run-logs').resolve()), 'qualification archive leaves canonical evidence')
    require(not archive.is_symlink() and sha(archive) == result['archive_sha256'], 'qualification archive hash differs')
    with zipfile.ZipFile(archive) as saved:
        require(saved.testzip() is None, 'qualification archive CRC differs')
        names = [name for name in saved.namelist() if name.endswith('/run-0001/summary.json')]
        require(len(names) == 1, 'one official terminal summary required')
        summary = json.loads(saved.read(names[0]))
        require(summary.get('head') == head and summary.get('verdict') == 'GREEN', 'official runner summary differs')
        step = summary['steps'].get('pytest-' + result['leg'])
        require(step is not None and step.get('exit') == 0, 'official pytest leg incomplete')
    require(result['target'] in {'x86', 'test', 'test2', 'test3'}, 'unknown qualification target')
    return ('x86' if result['target'] == 'x86' else 'native'), result['leg']


def main() -> None:
    config = read_json(CONFIG)
    head = config['qualified_head']
    require(config.get('format') == 1 and len(head) == 40, 'release proof format/head required')
    require(git('branch', '--show-current') == 'main', 'production deploy source must be merged main')
    git('merge-base', '--is-ancestor', head, 'HEAD')
    git('merge-base', '--is-ancestor', config['merged_commit'], 'HEAD')
    changed = git('diff', '--name-only', head, 'HEAD').splitlines()
    require(all(name == 'AGENTS.md' or name.startswith('docs/') for name in changed), 'code changed after qualification; new qualification needed')
    require(not git('status', '--porcelain', '--untracked-files=no'), 'canonical source has tracked changes')
    legs = [qualification(relative, head) for relative in config['qualifications']]
    require(len(legs) == 4 and set(legs) == EXPECTED, 'all x86/native A/B qualifications are required')
    review_path = contained(config['review']['path'])
    require(sha(review_path) == config['review']['sha256'], 'source review evidence changed')
    review = read_json(review_path)
    require(review.get('head') == head and review.get('status') == 'CLOSED0_SOURCE_REVIEW_ONLY' and review.get('findings') == [], 'independent integrated review remains open or belongs to other source')
    require(len(config['files']) == len(PAYLOAD) and {entry['path'] for entry in config['files']} == PAYLOAD, 'complete reviewed deployment payload required')
    for entry in config['files']:
        require(sha(contained(entry['path'])) == entry['sha256'], 'deploy source bytes differ: ' + entry['path'])
    print('GREEN: exact merged public release reuses all four clean shared qualifications and closed review')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        print('REFUSED:', str(exc), file=sys.stderr)
        raise SystemExit(1) from None
