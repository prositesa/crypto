"""Retain all P5 carrier lessons while adopting the current shared work board."""
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[2]


def git(*args: str) -> str:
    return subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True,
                          text=True, encoding='utf-8', timeout=90).stdout


assert sorted(git('diff', '--name-only', '--diff-filter=U').splitlines()) == [
    'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md']
saved = root / '.cache/p5-closure-20261123/merge-main-d5c87764'
saved.mkdir(exist_ok=True)
for name in ('docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'):
    for stage in (2, 3):
        target = saved / f'{Path(name).name}.stage{stage}'
        content = git('show', f':{stage}:{name}')
        if target.exists():
            assert target.read_text(encoding='utf-8') == content
        else:
            target.write_text(content, encoding='utf-8')
name = 'docs/spec/mistakes-ledger.md'
ours, main = (git('show', f':{stage}:{name}') for stage in (2, 3))


def parts(text: str):
    values = re.split(r'(?=^### )', text, flags=re.M)
    result = {}
    occurrences = {}
    for value in values[1:]:
        heading = value.splitlines()[0]
        occurrences[heading] = occurrences.get(heading, 0) + 1
        key = (heading, occurrences[heading])
        result[key] = value
    return values[0], result


prefix, sections = parts(main)
previous, retained = parts(ours)
assert prefix == previous
for key, value in retained.items():
    if key in sections:
        assert value.strip().startswith(sections[key].strip()), key
    sections[key] = value
combined = (prefix + ''.join(value.rstrip() + '\n\n' for value in sections.values())).rstrip() + '\n'
assert all(value.strip() in combined for value in retained.values())
assert all(value.strip() in combined for value in parts(main)[1].values())
(root / name).write_text(combined, encoding='utf-8', newline='')

board = git('show', ':3:docs/HANDOFF.md')
note = ('- **P5-CARRIER-CURRENT-MAIN-INTEGRATION-20261124:** Root carrier now ordinarily merges currentmain d5c87764ac before final P5 qualification, including verified AUTOSTART source and current decisions/ownership. Root-only historical carrier lessons are preserved verbatim beside current main lessons, while current main work board wins over older completed static rows. Helper da869ba81c remains isolated: strict single-origin-read actual unprofiled case still physical deadline RED, minimal per-call timing measurement next. No P5 acceptance inferred; old bounded passes remain at their original exact sources. DATA PR215 transport diagnostic GREEN is separate, final process/UTF8 repair and whole qualification pending.\n\n')
anchor = '## Open work board'
assert board.count(anchor) == 1
board = board.replace(anchor, note + anchor)
(root / 'docs/HANDOFF.md').write_text(board, encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge current main and deployed autostart source before final P5 train')
git('push', 'origin', 'claude/p5-path-merge')
print(git('rev-parse', 'HEAD').strip())
