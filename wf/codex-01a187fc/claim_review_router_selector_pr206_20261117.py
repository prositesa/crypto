from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/c85-targets-standalone'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'router-target-selector-current-claim-v1'
BR = 'claude/p6-router-targets-standalone'
OLD = 'bbeffa526fff2daa0fa624097fb6529c1cdf1573'


def git(w, *args, data=None):
    return subprocess.run(['git', '-C', str(w), *args], input=data,
                          capture_output=True, check=True).stdout


def out(w, *args):
    return git(w, *args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


review_path = B / 'router-target-selector-current-source-review-v1/SOURCE_REVIEW.json'
review_raw = review_path.read_bytes()
assert sha(review_raw) == '713731c2e96f872602c6607a472d4de30db70e4d094af5a0d072debc6bb2ce8f'
review = json.loads(review_raw)
assert review['status'] == 'C0_INTEGRATED_SOURCE3_ONLY' and not review['blocking_findings']
assert out(W, 'rev-parse', 'HEAD') == OLD and out(W, 'symbolic-ref', '--short', 'HEAD') == BR
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
metadata = git(W, 'ls-tree', '-r', '-z', OLD)
assert all(row.split(b'\t', 1)[0].split()[-1] != b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
           for row in metadata.split(b'\0') if row)
for name, row in review['subject']['source3'].items():
    assert sha((W / name).read_bytes()) == row['sha256']
    assert (W / name).read_bytes() == git(W, 'show', OLD + ':' + name)
assert not out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--')
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert before == git(W, 'show', OLD + ':docs/HANDOFF.md')
canonical_head = out(R, 'rev-parse', 'HEAD')
canonical_hf = (R / 'docs/HANDOFF.md').read_bytes()
assert canonical_hf == git(R, 'show', canonical_head + ':docs/HANDOFF.md')
E.mkdir(exist_ok=False)
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {'at': stamp, 'status': 'ROOT_SOURCE3_ADOPTION_AND_CURRENT_ACCEPTANCE_CLAIM',
         'source_owner': 'Claude85437152 supplier retained; RootCodex01a1d35d-6f16 acceptance/review; Root-P5 verified merge coordinator',
         'PR': 206, 'branch': BR, 'parent': OLD, 'canonical_coordination_head': canonical_head,
         'source_paths': list(review['subject']['source3']), 'source_pins': review['subject']['source3'],
         'authority': 'Explicit user PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117; Root-P5 expressly adopts necessary third test companion before current gates.',
         'scope_correction': 'Earlier lease named two paths; actual third tests/unit/scaffold/test_linux_gate.py companion is now explicitly adopted as indispensable to this same goal. No retrospective qualification or old results upgrade.',
         'review_sha256': sha(review_raw), 'source_review': 'C0 source-only on exact original bbeff; this commit changes HANDOFF only.',
         'literal_logins': ['root@172.31.0.3', 'root@172.31.0.4', 'root@172.31.0.5'], 'port': 22,
         'default': 'test (.3)', 'product_container': 'REFUSED',
         'privilege': 'Original official test-runner root login unchanged; no new root-control case or product deployment permission.',
         'remaining': 'Current qualified pre-gate/required affected and whole gates, actual target isolation/capacity, verified expected-head ordinary merge. No unfinished auto-merge.',
         'protected': 'Full current tree metadata screened oldOID7 before IO; no protected body read.',
         'Native201': 'Source3 from201 remains separate, not included; future integration must preserve both changes.'}
raw = (json.dumps(claim, indent=2) + '\n').encode('utf-8')
(E / 'CLAIM.json').write_bytes(raw)
ls = canonical_hf.decode('utf-8').splitlines()
line = (f'ANSWER {stamp} TO ROOT / CLAUDE85437152 / CODEX-P5: ROUTER_TARGET_SELECTOR_CURRENT '
        f'PR206_SOURCE3_CLAIMED_CURRENT_GATES_OPEN. Rootadopts exact3paths beforecurrentacceptance, claim{sha(raw)} atB/router-target-selector-current-claim-v1. '
        'Originalsourcebbeffa526fff2daa0fa624097fb6529c1cdf1573/sourceIR713731c2 C0batch coversrunner589348cd/testd9e9284c/routertestc39c1472. '
        'Necessarythirdtest_linux_gate.py companion nowexplicit underuserGoal/RootP5ACK; original2pathprocessdebt retained/no oldgateupgrade. '
        'FixedACTUAL logins root@172.31.0.3/.4/.5 port22/defaulttest.3; earlierRoottraderlogin shorthand wasincorrect, correctedfromactualsource. '
        'Same-job/link/SSH/SCP/probe/cache/lock/cleanup propagation/no .2/no arbitraryhost-port/no newrootcontrolcases sourcequalified; physicalcapacity/native/currentgatesOPEN. '
        'RootP5actualparallelREADONLYuname3targets exit0 availabilityonly, not parallelpytest/capacity. '
        'PR206DRAFT exists; thisHFcarrier doesnotchange source3 orretagIRbbeff. NEXT qualifiedprivatecurrentPG/sourceaffectedA/Bsequential max1Docker underP5priority, thenremainingrequiredgates/verifiedordinarymerge ASAP. '
        'No unfinishedautomerge/RootOS/LIVE/paid grants; Native201futurecomposition remainsseparate.')
ids = [i for i, item in enumerate(ls) if item.startswith('ANSWER ') and 'ROUTER_TARGET_SELECTOR_CURRENT' in item]
assert len(ids) <= 1
if ids:
    ls[ids[0]] = line
else:
    at = ls.index('## Now (current entries only)') + 1
    ls[at:at] = ['', line, '']
row = '| P56 standalone router target selector | Claude854 supplier /RootCodex01a1d35d-6f16 current acceptance /Root-P5 verifiedmerge | PR206 DRAFT sourcebbeff/source3IR7137 C0; exact3pathclaim corrected thirdcompanion beforecurrentgates. Actualroot@.3/.4/.5 port22/default.3/no.2; nativeparallelcapacityUNRUN. CurrentprivatePG/affectedA+B/requiredgates thenverifiedordinarymerge immediatepriority; Native201separate. |'
ids = [i for i, item in enumerate(ls) if item.startswith('| P56 standalone router target selector |')]
assert len(ids) <= 1
if ids:
    ls[ids[0]] = row
else:
    at = next(i for i, item in enumerate(ls) if item.startswith('| Phase 5 full closure |'))
    ls.insert(at + 1, row)
ids = [i for i, item in enumerate(ls) if item.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
ls[ids[0]] += ' طلب٢٠٦ لدعم الحاويات الثلاث موجود، ومراجعته المصدرية مكتملة للملفات الثلاثة؛ الفحوص الحالية والدمج المتحقق باقيان، ولم تُشغّل اختبارات متوازية عليها بعد.'
after = ('\n'.join(ls) + '\n').encode('utf-8')
(E / 'HF-before.md').write_bytes(before)
assert hp.read_bytes() == before and out(W, 'rev-parse', 'HEAD') == OLD
hp.write_bytes(after)
oid = git(W, 'hash-object', '-w', '--stdin', data=after).decode().strip()
out(W, 'update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out(W, 'write-tree')
head = git(W, 'commit-tree', tree, '-p', OLD,
           data=b'Claim exact router selector source3 and record integrated review\n').decode().strip()
out(W, 'update-ref', 'refs/heads/' + BR, head, OLD)
out(W, '-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
for name, pin in review['subject']['source3'].items():
    assert sha((W / name).read_bytes()) == pin['sha256']
result = {'at': stamp, 'status': 'EXACT3_CLAIM_REVIEW_PR206_BRANCH_HF_COMMITTED_REMOTE_VERIFIED',
          'parent': OLD, 'head': head, 'tree': tree, 'claim_sha256': sha(raw),
          'source3_unchanged': True, 'main_write': False, 'project_PG_Docker_native_started': False,
          'merge_ready': False, 'PR': 206}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
