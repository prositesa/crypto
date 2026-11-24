"""Ordinarily integrate two released sources, retaining current coordination and lessons."""
from pathlib import Path
import importlib.util
import re

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('guard', Path(__file__).with_name('checked_git_evidence.py'))
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
raw = lambda *args: guard.runner(['git', '-C', str(root), *args]).stdout
git = lambda *args: raw(*args).decode().strip()

def sections(text):
    text = text.replace('existing lesson432 already', 'the existing operator-kit no-environment-output lesson already')
    pieces = re.split(r'(?=^#{2,3} )', text, flags=re.M)
    rows, counts = {}, {}
    for value in pieces[1:]:
        key = value.splitlines()[0]
        counts[key] = counts.get(key, 0) + 1
        rows[(key, counts[key])] = value
    return pieces[0], rows

def merge(delivery, title, note, expected):
    assert not git('status', '--porcelain')
    assert int(git('rev-list', '--count', delivery, '^HEAD')) > 0
    before = git('rev-parse', 'HEAD')
    guard.runner(['git', '-C', str(root), 'merge', '--no-ff', '--no-commit', delivery], check=False)
    assert git('rev-parse', 'MERGE_HEAD') == delivery
    unresolved = set(git('diff', '--name-only', '--diff-filter=U').splitlines())
    assert unresolved <= {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
    save = root / '.cache/p5-closure-20261123' / ('released-' + delivery[:8])
    save.mkdir()
    for name in unresolved:
        for stage in (2, 3):
            (save / f'{Path(name).name}.stage{stage}').write_bytes(raw('show', f':{stage}:{name}'))
    if 'docs/spec/mistakes-ledger.md' in unresolved:
        a, b = (raw('show', f':{stage}:docs/spec/mistakes-ledger.md').decode() for stage in (2, 3))
        prefix, rows = sections(a)
        other_prefix, other = sections(b)
        assert prefix == other_prefix
        for key, value in other.items():
            if key in rows:
                ours, theirs = rows[key].strip(), value.strip()
                if ours.startswith(theirs):
                    continue
                assert theirs.startswith(ours), key
            rows[key] = value
        value = (prefix + ''.join(row.rstrip() + '\n\n' for row in rows.values())).rstrip() + '\n'
        assert all(row.strip() in value for row in sections(a)[1].values())
        assert all(row.strip() in value for row in other.values())
        (root / 'docs/spec/mistakes-ledger.md').write_text(value, encoding='utf-8', newline='')
    if 'docs/HANDOFF.md' in unresolved:
        board = raw('show', ':2:docs/HANDOFF.md').decode()
    else:
        board = (root / 'docs/HANDOFF.md').read_text(encoding='utf-8')
    assert note.split(':', 1)[0] not in board
    board = board.replace('## Open work board', note + '\n\n## Open work board', 1)
    (root / 'docs/HANDOFF.md').write_text(board, encoding='utf-8', newline='')
    git('add', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md')
    changed = set(git('diff', '--cached', '--name-only').splitlines()) - {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
    assert changed == set(expected), changed
    for name in expected:
        assert raw('show', ':' + name) == raw('show', delivery + ':' + name), name
    git('diff', '--cached', '--check')
    git('commit', '-m', title)
    git('merge-base', '--is-ancestor', before, 'HEAD')
    git('merge-base', '--is-ancestor', delivery, 'HEAD')
    git('push', 'origin', 'claude/p5-path-merge')
    assert not git('status', '--porcelain')
    print('INTEGRATED', delivery, git('rev-parse', 'HEAD'), flush=True)

assert git('rev-parse', 'HEAD') == 'da388bb7ff885e73fb779cbc91cd1d52de680f88'
merge('58a04670b22b9f8e66fc191a2b94611b078bc90a',
      'Merge measured P5 configuration reencoding removal and exact timing evidence',
      '- **P5-CONFIG-B6-INTEGRATED-20261124:** Released58a046/productionb6 now ordinarily integrated. '
      'Only own activation reencoding clause removed from _match_record; strict raw decode/compiler '
      'association, error and real resource/deadline guards kept. Actual7REAL controlsPASS; native '
      'reserve4525.029→4067.747ms and claim remainder1457.079→1914.846ms. SYSTEM now enters TX2 '
      'body but rolls back after true6s cutoff; existing raw proves nested stage returned45.361ms '
      'after deadline before final four-predicate block. No lease/financial/machine change inferred. '
      'Native archivec600b73f/clean/removed, no successfulTX2FULL/origins or phase acceptance. '
      'Next boundary-validation reuse remains Core-owned separate source work; no native during '
      'RootData finalB/A ontest3. Full fixture integration/phase exits remainOPEN.',
      ['src/trader/risk/paper_config.py', 'tests/unit/service/test_native_paper_market_delivery.py'])
merge('a51a44b99e5859160a6cef1272fcd07147926d6b',
      'Merge shared positive P5 collector refresh at the actual read boundary',
      '- **P5-POSITIVE-FIXTURE-27A-INTEGRATED-20261124:** Releaseda51a44b9/source27a now ordinarily '
      'integrated. Shared positive collector refreshes real quote/funding/depth ports on each '
      'actual _read with test-owned functional wait and unchanged source timestamps/funding age. '
      'Financial writes remain explicit action/retry observation steps; duplicate refresh from '
      'the two observation helpers removed. Separate UNKNOWN recovery/system_journal stays '
      'byte-identical. Genuine repeated collect/realHTTP503/no stale fallback/no financial '
      'publication control GREEN1/15.91s/archive d00c431e, static2/cheapPGGREEN; toolB17/Aempty '
      'fullqualification remains Root work. Core local observer explicit refresh still needs '
      'Root short-lease cleanup before coherent causal check; no whole acceptance.',
      ['tests/unit/service/test_native_paper_order_records.py'])
