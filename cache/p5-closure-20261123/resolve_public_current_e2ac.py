"""Resolve only coordination conflicts before reviewing the final resource batch."""
from pathlib import Path
import importlib.util
import re

root = Path(__file__).resolve().parents[2]
repo = root / '.cache/market-data-recorder-20261124'
spec = importlib.util.spec_from_file_location('guard', Path(__file__).with_name('checked_git_evidence.py'))
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
raw = lambda *a: guard.runner(['git', '-C', str(repo), *a]).stdout
git = lambda *a: raw(*a).decode().strip()
base = 'e2acdd4a9d9459f09990b6cb58e00fa6bb648538'
assert git('rev-parse', 'MERGE_HEAD') == base
assert set(git('diff', '--name-only', '--diff-filter=U').splitlines()) == {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
save = repo / '.cache/main-before-resource-final-e2ac'
save.mkdir()
for name in ('docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'):
    for stage in (2, 3):
        (save / f'{Path(name).name}.stage{stage}').write_bytes(raw('show', f':{stage}:{name}'))

def corrected(text):
    return text.replace('existing lesson432 already', 'the existing operator-kit no-environment-output lesson already')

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
    '- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:**',
    '- **PUBLIC-PLAN-SEED-NO-RELIST-20261124 (Root design):**'))]
assert len(notes) == 2
assert not any(note in current for note in notes)
lines = current.splitlines(keepends=True)
index = next(i for i, line in enumerate(lines) if line.startswith('## Open work board'))
lines[index:index] = notes + ['\n']
(repo / 'docs/HANDOFF.md').write_text(''.join(lines), encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge current independent phase coordination before final public resource review')
git('merge-base', '--is-ancestor', base, 'HEAD')
git('push', 'origin', 'codex/market-data-recorder-20261124')
assert not git('status', '--porcelain')
print('HEAD', git('rev-parse', 'HEAD'), 'BASE', base)
