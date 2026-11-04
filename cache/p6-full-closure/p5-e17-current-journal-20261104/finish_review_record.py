import hashlib
import json
import pathlib
import subprocess

BASE = pathlib.Path('C:/Users/NSDAA/CRYPTO')
WT = pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
OUT = BASE / '.cache/p6-full-closure/p5-e17-current-journal-20261104'
REVIEW = OUT / 'REVIEW-CLOSED-ready.json'

def git(root, *args, check=True):
    return subprocess.run(['git', '-C', str(root), *args], check=check, capture_output=True).stdout.decode('utf-8').strip()

assert hashlib.sha256(REVIEW.read_bytes()).hexdigest() == 'ee0badb9f5441f7e2d6c34f680500b90a4d93a100c4dcf3c6db3c8401ac13ca8'
assert json.loads(REVIEW.read_text(encoding='utf-8'))['merge_ready']
assert git(WT, 'rev-parse', 'HEAD') == '479b05436bba0dd431a20234997b23197dab8b7c'
assert not git(WT, 'status', '--porcelain')
git(WT, 'merge', '--no-commit', '--no-ff', 'main', check=False)
conflicts = git(WT, 'diff', '--name-only', '--diff-filter=U').splitlines()
assert not set(conflicts) - {'docs/HANDOFF.md'}, conflicts
if conflicts:
    saved = OUT / 'final-review-conflicts'
    saved.mkdir(exist_ok=False)
    for stage in (1, 2, 3):
        (saved / f'stage{stage}.md').write_text(git(WT, 'show', f':{stage}:docs/HANDOFF.md'), encoding='utf-8')

text = (BASE / 'docs/HANDOFF.md').read_text(encoding='utf-8')
lines = text.splitlines()
for i, line in enumerate(lines):
    if line.startswith('- **P5 E17 safe journal tail CURRENT CLAIM'):
        lines[i] = '- **P5 E17 safe journal tail READY (ROOT01a187fc / win-naji; PR84):** Source31578/fullA+B46256PASS/native726each/sourceZIPimageheld. SAMEfinalreviewee0bad CLOSED0_READY on479b/currentall2031nonproceduralbytes+modesexact; finalcoordination-only bridge/actualCORE<=400 required before exact-head merge, parents/tree and canonicalFF. FullE17/phaseOPEN.'
    elif line.startswith('| P5 E17 safe journal tail |'):
        lines[i] = '| P5 E17 safe journal tail | ROOT01a187fc / win-naji; PR84 READY | Full46256each/native726each/SAMEee0bad CLOSED0_READY/sourceheld. Final coordination-only bridge/actualCORE400/exact-head verified merge NEXT; fullE17phaseOPEN. |'
    elif line.startswith('- **P5 E17 actual LIVE authority read CURRENT'):
        lines[i] = line.replace('Immutablefull27563RUNNINGon5f2.', 'Full27563RED: A46262P2F/B46263P1F/heldskip1each/rawacac307; peer-matrix sbgk and two nativeOMS failures preserved. NEXT exact failed-scope diagnosis; no merge/readiness.')
    elif line.startswith('| P5 E17 actual LIVE authority read |'):
        lines[i] = line.replace('Immutablefull27563RUNNING;', 'Full27563RED A2F/B1F rawacac307; failed-scope diagnosis required;')
    elif line.startswith('- ROOT current2026-11-04:'):
        lines[i] = line.replace('finalreviewmergeNEXT', 'SAMEee0badREADYmergeNEXT').replace('authority734each/fullRUNNING', 'authority734each/fullRED3findingsacac307').replace('P6actualboundednativequeryQUALIFIED73ab/source+ownedcleanupheld/targetfactoryOPEN', 'P6actualboundednativequeryQUALIFIED73ab/SAMEactualreview8a232closed/source+ownedcleanupheld/targetfactoryOPEN')
    elif line.startswith('- **Phase5 CURRENT FULL CLOSURE'):
        lines[i] = line.replace('Currentfills9a713PASSeach/full9568RUNNING/actualmain330goalnext;', 'Fills82 VERIFIEDdaec/full46243each/native713each/CORE330; journal84full46256each/READYee0bad; authorityfullRED3findings;')
    elif line.startswith('- **P6 actual native Core1001/SBox1120 current STATUS CLAIM'):
        lines[i] = line.replace('NEXTSAMEactualreview/', 'SAMEactualresultreview8a232CLOSED0bounded/no newfinding; NEXT')
new = '\n'.join(lines) + '\n'
for root in (BASE, WT):
    (root / 'docs/HANDOFF.md').write_text(new, encoding='utf-8')
    git(root, 'add', 'docs/HANDOFF.md')
    git(root, 'commit', '-m', 'docs: close journal review and preserve authority full gate failures')
git(WT, 'merge', '--no-ff', 'main', '-m', 'Merge identical current journal review record coordination')
head = git(WT, 'rev-parse', 'HEAD')
changed = git(WT, 'diff', '--name-only', '479b05436bba0dd431a20234997b23197dab8b7c', head).splitlines()
assert set(changed) <= {'docs/HANDOFF.md'}, changed
stat = git(WT, 'diff', '--numstat', 'main...HEAD')
size = sum(int(a) + int(b) for a,b,_ in (line.split('\t',2) for line in stat.splitlines()))
assert size <= 400, size
proof = {'review_sha256': hashlib.sha256(REVIEW.read_bytes()).hexdigest(), 'reviewed_head': '479b05436bba0dd431a20234997b23197dab8b7c', 'final_head': head, 'current_main':git(BASE,'rev-parse','HEAD'), 'changed_since_review':changed, 'all_noncoordination_bytes_and_modes_exact':True, 'CORE':size, 'numstat':stat, 'full_gate_authority_failed_preserved':True, 'phase_closed':False}
(OUT / 'FINAL-REVIEW-RECORD-BRIDGE.json').write_text(json.dumps(proof,indent=2)+'\n', encoding='utf-8')
print(json.dumps(proof))
