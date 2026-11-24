"""Integrate the owner's released core slice without claiming its phase qualification."""
from pathlib import Path
import importlib.util

root = Path(__file__).resolve().parents[2]
canon = Path('C:/Users/NSDAA/CRYPTO')
spec = importlib.util.spec_from_file_location('git_guard', Path(__file__).with_name('checked_git_evidence.py'))
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def git(*args):
    return guard.git(root, *args)


delivery = '8f55da51f5109742dce1a77ec3530ef75ba65488'
assert git('rev-parse', 'MERGE_HEAD') == delivery
assert git('diff', '--name-only', '--diff-filter=U') == 'docs/HANDOFF.md'
backup = root / '.cache/p5-closure-20261123/merge-core-8f55'
backup.mkdir()
for stage in (2, 3):
    content = guard.runner(['git', '-C', str(root), 'show', f':{stage}:docs/HANDOFF.md']).stdout
    (backup / f'HANDOFF.stage{stage}.md').write_bytes(content)
path = canon / 'docs/HANDOFF.md'
current = path.read_bytes()
main_head = guard.git(canon, 'rev-parse', 'HEAD')
text = current.decode('utf-8')
note = ('- **P5-CORE-PARTIAL-INTEGRATION-8F55-20261124:** Owner explicitly RELEASED immutable8f55 '
    'cumulative product/fixture delta for ordinary integration into Root2b19; source lease for future '
    'decoder work remains Core. Includes conservative governing economic recheck/realDATA producer/current '
    'guard view, paired funding-clock atread, direct Source observations, canceled snapshot identity '
    'auth removal, typed decimal event canonicalization, selected original reservation association, '
    'known-own-FULL observed/checkpoint incremental replay and single strict SYSTEM origin read. '
    'Bounded initial real producer observation repairs fixture-native staleguard; full production '
    'fixture/retry/action/per-read adoption remains. NativeSYSTEM6s handoff stillRED; this is PARTIAL '
    'STATIC PREPARATION, notqualification/mainmerge orphaseacceptance. All named coordinator decisions '
    'and original measurements remain in released [8f55 HANDOFF](https://github.com/prositesa/crypto/blob/'
    + delivery + '/docs/HANDOFF.md), its ledger, and canonical economic-cut evidence. '
    'Current shared board adopted from main' + main_head[:10] + ' without replacing newer P6/P7 ownership.\n\n')
assert text.count('## Open work board') == 1 and 'P5-CORE-PARTIAL-INTEGRATION-8F55-20261124' not in text
text = text.replace('## Open work board', note + '## Open work board')
assert path.read_bytes() == current and guard.git(canon, 'rev-parse', 'HEAD') == main_head
(root / 'docs/HANDOFF.md').write_text(text, encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md')
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge released P5 economic and fixture repairs for coherent static preparation')
git('push', 'origin', 'claude/p5-path-merge')
assert not git('status', '--porcelain')
print(git('rev-parse', 'HEAD'))
