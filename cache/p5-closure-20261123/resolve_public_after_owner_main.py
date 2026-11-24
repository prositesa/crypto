"""Preserve current instructions and the released resource repair before final review."""
import importlib.util
from pathlib import Path
import re

root = Path(__file__).resolve().parents[2]
repo = root / '.cache/market-data-recorder-20261124'
spec = importlib.util.spec_from_file_location('guard', Path(__file__).with_name('checked_git_evidence.py'))
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def raw(*args):
    return guard.runner(['git', '-C', str(repo), *args]).stdout


def git(*args):
    return raw(*args).decode().strip()


assert set(git('diff', '--name-only', '--diff-filter=U').splitlines()) == {
    'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
main = git('rev-parse', 'MERGE_HEAD')
backup = repo / '.cache/main-after-owner-416'
backup.mkdir()
for name in ('docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'):
    for stage in (2, 3):
        (backup / f'{Path(name).name}.stage{stage}').write_bytes(raw('show', f':{stage}:{name}'))


def corrected(text):
    return text.replace('existing lesson432 already',
        'the existing operator-kit no-environment-output lesson already')


def sections(text):
    chunks = re.split(r'(?=^#{2,3} )', text, flags=re.M)
    result, counts = {}, {}
    for value in chunks[1:]:
        key = value.splitlines()[0]
        counts[key] = counts.get(key, 0) + 1
        result[(key, counts[key])] = corrected(value)
    return chunks[0], result


ours, latest = (raw('show', f':{stage}:docs/spec/mistakes-ledger.md').decode() for stage in (2, 3))
prefix, merged = sections(latest)
old_prefix, retained = sections(ours)
assert prefix == old_prefix
for key, value in retained.items():
    if key in merged:
        a, b = value.strip(), merged[key].strip()
        if b.startswith(a):
            continue
        assert a.startswith(b), key
    merged[key] = value
ledger = (prefix + ''.join(value.rstrip() + '\n\n' for value in merged.values())).rstrip() + '\n'
assert all(value.strip() in ledger for value in retained.values())
assert all(value.strip() in ledger for value in sections(latest)[1].values())
(repo / 'docs/spec/mistakes-ledger.md').write_text(ledger, encoding='utf-8', newline='')
ours = raw('show', ':2:docs/HANDOFF.md').decode()
current = raw('show', ':3:docs/HANDOFF.md').decode()
notes = [line for line in ours.splitlines(keepends=True) if line.startswith((
    '- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:**', '- **PUBLIC-PLAN-SEED-NO-RELIST-20261124 (Root design):**'))]
assert len(notes) == 2
lines = []
for line in current.splitlines(keepends=True):
    if line.startswith('| PUBLIC-PROCESS-OWNER-20261124 |'):
        continue
    if line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        line = ('| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | PR215 coherent416ec9 prelaunchprivateOwner sourceeddcc integrated; currentmain conflictsresolved beforefinalreview. Actual final7GREEN/archiveb9b15690+prior11GREEN/archive0362632d; olde0ce fullB1726/A502 remainshistorical. Final integratedreviewmustclose earlyownershipfinding onthiscompleteversion before nextwholequal. Then full sharedx86A+B/nativeA+B ononeimmutablehead, Phase5targettest3 undernormal3global. No businessscriptdelta ornewproductiondeployment. |\n')
    lines.append(line)
index = next(i for i, line in enumerate(lines) if line.startswith('## Open work board'))
lines[index:index] = notes + ['\n']
(repo / 'docs/HANDOFF.md').write_text(''.join(lines), encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge current main after complete private descendant ownership repair')
git('push', 'origin', 'codex/market-data-recorder-20261124')
assert not git('status', '--porcelain')
print('HEAD', git('rev-parse', 'HEAD'), 'BASE', main)
