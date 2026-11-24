"""Preserve both lesson sets and current coordination before static preparation."""
import importlib.util
from pathlib import Path
import re

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('git_guard', Path(__file__).with_name('checked_git_evidence.py'))
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def raw(*args):
    return guard.runner(['git', '-C', str(root), *args]).stdout


def git(*args):
    return raw(*args).decode('utf-8').strip()


assert set(git('diff', '--name-only', '--diff-filter=U').splitlines()) == {
    'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
main = git('rev-parse', 'MERGE_HEAD')
saved = root / '.cache/p5-closure-20261123/merge-core-current-rules'
saved.mkdir()
for name in ('docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'):
    for stage in (2, 3):
        (saved / f'{Path(name).name}.stage{stage}').write_bytes(raw('show', f':{stage}:{name}'))
name = 'docs/spec/mistakes-ledger.md'
ours, current = (raw('show', f':{stage}:{name}').decode() for stage in (2, 3))


def sections(text):
    chunks = re.split(r'(?=^#{2,3} )', text, flags=re.M)
    result, counts = {}, {}
    for value in chunks[1:]:
        title = value.splitlines()[0]
        counts[title] = counts.get(title, 0) + 1
        result[(title, counts[title])] = value
    return chunks[0], result


prefix, merged = sections(current)
old_prefix, retained = sections(ours)
assert old_prefix == prefix
for key, value in retained.items():
    if key in merged:
        a, b = value.strip(), merged[key].strip()
        if b.startswith(a):
            continue
        assert a.startswith(b), key
    merged[key] = value
ledger = (prefix + ''.join(value.rstrip() + '\n\n' for value in merged.values())).rstrip() + '\n'
assert all(value.strip() in ledger for value in retained.values())
assert all(value.strip() in ledger for value in sections(current)[1].values())
(root / name).write_text(ledger, encoding='utf-8', newline='')
ours = raw('show', ':2:docs/HANDOFF.md').decode()
board = raw('show', ':3:docs/HANDOFF.md').decode()
note = next(line for line in ours.splitlines(keepends=True)
    if line.startswith('- **P5-CORE-PARTIAL-INTEGRATION-8F55-20261124:**'))
assert 'P5-CORE-PARTIAL-INTEGRATION-8F55-20261124' not in board
assert board.count('## Open work board') == 1
board = board.replace('## Open work board', note + '\n## Open work board')
(root / 'docs/HANDOFF.md').write_text(board, encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge current rules and measured three-target capacity into P5 carrier')
git('push', 'origin', 'claude/p5-path-merge')
assert not git('status', '--porcelain')
print('HEAD', git('rev-parse', 'HEAD'), 'MAIN', main)
