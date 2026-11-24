"""Use current shared ownership and preserve the released public-source status."""
from pathlib import Path
import subprocess

repo = Path(__file__).resolve().parents[2] / '.cache/market-data-recorder-20261124'


def raw(*args: str) -> bytes:
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True,
                          timeout=90).stdout


def git(*args: str) -> str:
    return raw(*args).decode('utf-8').strip()


assert git('diff', '--name-only', '--diff-filter=U') == 'docs/HANDOFF.md'
parent = git('rev-parse', 'MERGE_HEAD')
saved = repo / '.cache/public-release-main-merge'
saved.mkdir()
for stage in (2, 3):
    (saved / f'HANDOFF.stage{stage}.md').write_bytes(raw('show', f':{stage}:docs/HANDOFF.md'))
current = raw('show', ':3:docs/HANDOFF.md').decode('utf-8')
ours = raw('show', ':2:docs/HANDOFF.md').decode('utf-8')
lines = []
for line in current.splitlines(keepends=True):
    if line.startswith('| PUBLIC-PROCESS-OWNER-20261124 |'):
        continue
    if line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        line = ('| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | DraftPR215 coherent source includes released f8d033ff0c/source8125: UTF8 encoding/transport + retained nativeFD partial-handoff custody + actual signal-lock deadlock repair. Final focused5LegAGREEN/archive2f07e37e; actual old-handler deterministic lock stack archiveee22768f. Full db4PGGREEN/B1721PASS1FAIL/A496PASS2FAIL originals and every intermittent/forensic/pruned-trace failure preserved. Currentmain ordinarily merged/resolved BEFORE final qualification. Next one immutable source feeds shared full PG/x86A+B and nativeA+B (Phase5test3 only), plus final independent delta review. No new production collector deployed. |\n')
    lines.append(line)
notes = [line for line in ours.splitlines(keepends=True)
         if line.startswith(('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:**',
                             '- **PUBLIC-PLAN-SEED-NO-RELIST-20261124 (Root design):**'))]
assert len(notes) == 2 and not any('PUBLIC-DATA-FINAL-CANDIDATE-20261124' in line for line in lines)
index = next(i for i, line in enumerate(lines) if line.startswith('## Open work board'))
lines[index:index] = notes + ['\n']
(repo / 'docs/HANDOFF.md').write_text(''.join(lines), encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge current main and dedicated phase targets before public final qualification')
head = git('rev-parse', 'HEAD')
git('merge-base', '--is-ancestor', parent, head)
assert not git('status', '--porcelain')
git('push', 'origin', 'codex/market-data-recorder-20261124')
print('HEAD', head, 'BASE', parent)
