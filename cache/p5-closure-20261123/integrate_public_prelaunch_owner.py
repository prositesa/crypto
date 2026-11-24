"""Adopt the released prelaunch kernel-child ownership repair with original evidence."""
from pathlib import Path
import importlib.util

root = Path(__file__).resolve().parents[2]
repo = root / '.cache/market-data-recorder-20261124'
spec = importlib.util.spec_from_file_location('git_guard', Path(__file__).with_name('checked_git_evidence.py'))
assert spec and spec.loader
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def raw(*args):
    return guard.runner(['git', '-C', str(repo), *args]).stdout


def git(*args):
    return raw(*args).decode('utf-8').strip()


delivery = '416ec9a10c230f86c95fcdf96fe83b5a647b7b3d'
assert git('rev-parse', 'MERGE_HEAD') == delivery
assert git('diff', '--name-only', '--diff-filter=U') == 'docs/HANDOFF.md'
saved = repo / '.cache/merge-prelaunch-owner-416'
saved.mkdir()
for stage in (2, 3):
    (saved / f'HANDOFF.stage{stage}.md').write_bytes(raw('show', f':{stage}:docs/HANDOFF.md'))
board = raw('show', ':2:docs/HANDOFF.md').decode()
lines = []
for line in board.splitlines(keepends=True):
    if line.startswith('| PUBLIC-PROCESS-OWNER-20261124 |'):
        continue
    if line.startswith('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:**'):
        line = ('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:** ordinary416ec9a10c delivery integrates real kernel-child custody BEFORE firstlaunch/detach: privateperfixture subreaper READY, optionalspawner, actual roots/nativeFDs retainedunreaped untilcallerwait; controlEOF/earlycancel/TERM→KILL drain complete before readerclose. Finalsourceeddcc focused7GREEN/archiveb9b15690 plusprior11GREEN/archive0362632d, strictMypy5/Ruff/sharedPGGREEN. Originale0ce fullx86B1726/A502 andOPEN1 source preserved; thischangedfixture needsfinal integrateddelta review/currentmain adoption before nextwholetrain. Only3test/helper paths changed, no businessscript changes. No newcollector deployed.\n')
    elif line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        line = ('| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | PR215 integratesreleased416 privateprelaunchDescendantOwner; actualnew earlycancel/EOF/unreapedroot/multiroot/stubbornKILL/reader-start cleanup controlsGREEN7+prior11, sourceeddcc. Earlier fullx86e0ce1726/502 preservedatoldsource. Finaldelta review/currentmain conflictresolution/coherent newx86/nativeA+B pending. Phase5native targettest3 only; normalglobal3nowoneperphase afteractualcapacitypass. No newproductioncollector deployed. |\n')
    lines.append(line)
(repo / 'docs/HANDOFF.md').write_text(''.join(lines), encoding='utf-8', newline='')
git('add', 'docs/HANDOFF.md')
expected = {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'tests/support/owned_subprocess.py',
    'tests/unit/scaffold/test_owned_subprocess.py', 'tests/unit/scaffold/test_public_market_startup.py'}
assert set(git('diff', '--cached', '--name-only').splitlines()) == expected
for name in expected - {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}:
    assert raw('show', ':' + name) == raw('show', delivery + ':' + name)
git('diff', '--cached', '--check')
git('commit', '-m', 'Merge proved prelaunch descendant ownership for public startup tests')
print(git('rev-parse', 'HEAD'))
