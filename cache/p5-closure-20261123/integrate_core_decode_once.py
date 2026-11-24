"""Preserve both histories while adopting the measured strict-once decoder slice."""
import importlib.util
from pathlib import Path
import re

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('guard', Path(__file__).with_name('checked_git_evidence.py'))
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def raw(*args):
    return guard.runner(['git', '-C', str(root), *args]).stdout


def git(*args):
    return raw(*args).decode().strip()


delivery = 'f38b11404007243923be1124a0219b76cf3d60bf'
assert git('rev-parse', 'MERGE_HEAD') == delivery
assert set(git('diff', '--name-only', '--diff-filter=U').splitlines()) == {
    'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
saved = root / '.cache/p5-closure-20261123/merge-core-decode35'
saved.mkdir()
for name in ('docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'):
    for stage in (2, 3):
        (saved / f'{Path(name).name}.stage{stage}').write_bytes(raw('show', f':{stage}:{name}'))


def sections(text):
    chunks = re.split(r'(?=^#{2,3} )', text, flags=re.M)
    result, counts = {}, {}
    for value in chunks[1:]:
        key = value.splitlines()[0]
        counts[key] = counts.get(key, 0) + 1
        result[(key, counts[key])] = value
    return chunks[0], result


ours, other = (raw('show', f':{stage}:docs/spec/mistakes-ledger.md').decode() for stage in (2, 3))
prefix, merged = sections(ours)
other_prefix, incoming = sections(other)
assert prefix == other_prefix
for key, value in incoming.items():
    if key in merged:
        a, b = value.strip(), merged[key].strip()
        if b.startswith(a):
            continue
        assert a.startswith(b), key
    merged[key] = value
ledger = (prefix + ''.join(value.rstrip() + '\n\n' for value in merged.values())).rstrip() + '\n'
assert all(value.strip() in ledger for value in sections(ours)[1].values())
assert all(value.strip() in ledger for value in incoming.values())
(root / 'docs/spec/mistakes-ledger.md').write_text(ledger, encoding='utf-8', newline='')
board = raw('show', ':2:docs/HANDOFF.md').decode()
note = ('- **P5-DECODE-ONCE-PARTIAL-INTEGRATION-20261124:** Released f38b114040/production35e5c1 '
    'ordinarily integrated. from_bytes keeps original strict external validation and exact canonical '
    'byte equality/error, directly serializing that validated value; to_bytes/semantic/clock/risk '
    'checks unchanged. Actual nativeTX1 reserve4743.564→4273.565ms, post-sync1439.619→1074.566ms; '
    'claim remaining1238.216→1707.875ms butreal6s SYSTEM stillTimeout beforeTX2FULL, no origin '
    'nativepass. Nativearchivef16ac26c/clean/removed retained. Five direct adaptercache REJECTED '
    'aftermeasured0.1percent cost. Nextmeasuredpre-currentness/prepare block underCoreowner, no '
    'guessedguard/deadline removal. Coherentstaticc1 Ruff/mypy352GREEN; measured2fixtureenum pins '
    'repaired e5f5c3734, exactchanged-input staticguardGREEN/17affectedimporters/Aempty. These '
    'are preparation/component evidence, notwholephasequalification; fullfixtureadoption/current '
    'metadata/gates/review/mutations/release remain.\n\n')
assert 'P5-DECODE-ONCE-PARTIAL-INTEGRATION-20261124' not in board
board = board.replace('## Open work board', note + '## Open work board')
(root / 'docs/HANDOFF.md').write_text(board, encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
for name in ('src/trader/store/repos/paper_risk.py', 'tests/unit/risk/test_paper_native_issuer.py'):
    assert raw('show', ':' + name) == raw('show', delivery + ':' + name)
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge measured single-validation PAPER risk decoder and retained evidence')
git('push', 'origin', 'claude/p5-path-merge')
assert not git('status', '--porcelain')
print(git('rev-parse', 'HEAD'))
