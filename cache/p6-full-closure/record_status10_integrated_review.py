from pathlib import Path
import hashlib
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
STATUS = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
RELAY = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
review = ROOT / '.cache/p6-full-closure/r12-codex-completion-preflight-20261031/status-contract-v1/core-transport-preflight-v1/runtime-source-v1/failed2-fixture-retarget-v1/independent-native10-prior26-review.json'
assert hashlib.sha256(review.read_bytes()).hexdigest() == 'ae48efe142e2a19c8652de6cf819ccba73442b0ce720c557051cc69251f35341'


def git(work, *args):
    return subprocess.check_output(['git', *args], cwd=work, encoding='utf-8').strip()


def update(work, substitutions, message):
    assert not git(work, 'diff', '--cached', '--name-only')
    path = work / 'docs/HANDOFF.md'
    assert not git(work, 'status', '--porcelain', 'docs/HANDOFF.md')
    original = path.read_bytes()
    text = original.decode('utf-8').replace('\r\n', '\n')
    for old, new in substitutions:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    assert path.read_bytes() == original
    path.write_text(text, encoding='utf-8', newline='\n')
    for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', message], ['push', 'origin', git(work, 'branch', '--show-current')]):
        subprocess.run(['git', *args], cwd=work, check=True)


update(STATUS, [
    ('NEXT sameintegratedtest-inputreview then separatelyclaimed genuinecurrentpipeline fixtures for17affectedoldselectors, no replayunchanged26/codec133.',
     'Sameintegratedfailed2/input/native10+prior26review ae48efe142e2/reportd7b7daf8 CLOSED0: both2028manifestsets/allZIPmembers/sourcebytes verified, exactoldAST/assert/payload/sourceguards/defaultFalse/genuineHUMANspare/native10/26bridge confirmed. No componentproductionIR/nativeCore1001/P0/fullgate/wholephase claim. First reviewer ASTwalkerstaticstop c9eaa483 retained, correctedwalkeronly/no source/nativechange. Old17sameauthorclaimedACTIVE7933; no replayunchanged26/codec133.'),
    ('freshnative10PASS1e342/log7a002/0afe+exactprior26bridge8a4f/8overlapnotfresh36; no wholeGREEN.',
     'freshnative10PASS1e342/log7a002/0afe+exactprior26bridge8a4f/8overlapnotfresh36, sameintegratednarrowreviewae48 CLOSED0/reportd7b7; no wholeGREEN.')
], 'docs(p6): close bounded STATUS repair and retained-input review')
update(RELAY, [
    ('Sameintegratedtest-inputreview and17affectedoldfixtures/coupledproductionremainOPEN.',
     'Sameintegratedfailed2/source/native10+prior26inputreviewae48/reportd7b7 CLOSED0; 17affectedoldfixturesauthorACTIVEclaim7933 andcoupledproductionremainOPEN. No fresh36/fullphase claim.')
], 'docs(p6): carry integrated STATUS qualification into closure board')
print('Narrow review recorded; current authors keep disjoint source ownership.')
