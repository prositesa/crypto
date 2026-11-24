"""Resolve the current board after the released, measured process-fixture repair."""
from pathlib import Path
import subprocess

repo = Path(__file__).resolve().parents[2] / '.cache/market-data-recorder-20261124'
delivery = 'f8d033ff0c615e0aca48bb351b4a5e63200039eb'


def raw(*args: str) -> bytes:
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True,
                          timeout=90).stdout


def git(*args: str) -> str:
    return raw(*args).decode('utf-8').strip()


assert git('rev-parse', 'MERGE_HEAD') == delivery
assert git('diff', '--name-only', '--diff-filter=U') == 'docs/HANDOFF.md'
name = 'docs/HANDOFF.md'
backups = repo / '.cache/merge-public-f8d033ff'
backups.mkdir()
for stage in (2, 3):
    (backups / f'HANDOFF.stage{stage}.md').write_bytes(raw('show', f':{stage}:{name}'))
board = raw('show', ':2:docs/HANDOFF.md').decode('utf-8')
lines = []
for line in board.splitlines(keepends=True):
    if line.startswith('| PUBLIC-PROCESS-OWNER-20261124 |'):
        continue
    if line.startswith('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:**'):
        line = ('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:** released process repair f8d033ff0c ordinarily integrated; code qualified focused at8125db32cc. UTF8 parent transport and exact encoding fixed; retained nativeFD ownership covers actual partial handoffs and late rejection. Two real TERM deliveries could reenter threading.Event.set and deadlock its nonreentrant lock; actual deterministic stack proof archiveee22768f, fixture-only lockfree notification+OS wakeup fix final5focusedLegAGREEN/archive2f07e37e. Original full db4 B1721PASS1FAIL/A496PASS2FAIL and all intermittent/forensics/pruned-trace failures remain preserved. Whole coherent gates and independent final delta review still pending; currentmain adoption next before qualification. No production collector deployment.\n')
    lines.append(line)
(repo / name).write_text(''.join(lines), encoding='utf-8', newline='')
git('add', name)
expected = {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md',
    'tests/support/owned_subprocess.py', 'tests/unit/scaffold/test_owned_subprocess.py',
    'tests/unit/scaffold/test_public_market_startup.py'}
assert set(git('diff', '--cached', '--name-only').splitlines()) == expected
for path in expected - {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}:
    assert raw('show', ':' + path) == raw('show', delivery + ':' + path), path
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge proved UTF8 and owned-process shutdown repair for public data')
print(git('rev-parse', 'HEAD'))
