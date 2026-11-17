from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/c85-targets-standalone'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'router-target-selector-three-small-probe-claim-v1'
P = B / 'router-target-selector-three-small-probe-plan-v1'
OLD = '8581406cd165e62e4089b0da31320182c0485a20'
BR = 'claude/p6-router-targets-standalone'


def git(w, *args, data=None):
    return subprocess.run(['git', '-C', str(w), *args], input=data,
                          check=True, capture_output=True).stdout


def out(w, *args):
    return git(w, *args).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


planraw = (P / 'RESULT.json').read_bytes()
assert sha(planraw) == '80feaea46bd20c0c13ac934ff479bb0eff2c66dec512b1cae986b9dea1958485'
plan = json.loads(planraw)
assert out(W, 'rev-parse', 'HEAD') == OLD
assert out(W, 'symbolic-ref', '--short', 'HEAD') == BR
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == OLD
metadata = git(W, 'ls-tree', '-r', '-z', OLD)
assert all(row.split(b'\t', 1)[0].split()[-1] != b'007735c8c2f6a76bc7e5788597dbf8b32228b47f'
           for row in metadata.split(b'\0') if row)
for name, pin in plan['source']['pins'].items():
    assert sha((W / name).read_bytes()) == pin['sha256']
assert not out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--')
hp = W / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert before == git(W, 'show', OLD + ':docs/HANDOFF.md')
canonical = out(R, 'rev-parse', 'HEAD')
canonical_hf = (R / 'docs/HANDOFF.md').read_bytes()
assert canonical_hf == git(R, 'show', canonical + ':docs/HANDOFF.md')
full_hf = git(R, 'show', '89c25c105dfc522bcfb793ab805070f270f18345:docs/HANDOFF.md').decode('utf-8').splitlines()
lines = canonical_hf.decode('utf-8').splitlines()
for prefix in ['| P6 safe public bootstrap template |', '| Phase 6 full closure (then7then8) |', '- المرحلة٦ مفتوحة.']:
    current = [i for i, x in enumerate(lines) if x.startswith(prefix)]
    newer = [x for x in full_hf if x.startswith(prefix)]
    assert len(current) == len(newer) == 1
    lines[current[0]] = newer[0]
current = [i for i, x in enumerate(lines) if x.startswith('ANSWER ') and 'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT' in x]
newer = [x for x in full_hf if x.startswith('ANSWER ') and 'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT' in x]
assert len(current) == len(newer) == 1
lines[current[0]] = newer[0]
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {'at': stamp, 'status': 'THREE_SMALL_NATIVE_BATCH_RELEASED_CLAIM_BEFORE_TEST_LAUNCH',
         'owner': 'RootCodex01a1d35d-6f16 + p6_http_source / win-naji; Root-P5 queue coordinator',
         'PR': 206, 'source_head': OLD, 'source_tree': plan['source']['tree'],
         'plan_sha256': sha(planraw), 'source_paths': list(plan['source']['pins']),
         'release': 'Root-P5 direct quickreview release 2026-11-17: baseline then original845 diagnostic3selectors x3 targets concurrent barrier; cold exactvenv originalrunner warmup sequential if needed; no further confirmation.',
         'targets': ['test', 'test2', 'test3'], 'expected_cases_each': 3,
         'purpose': 'Actual bounded simultaneous native capacity/target isolation qualification supporting fullP5/6, not phase acceptance.',
         'limits': 'FullP5 first heavy slot; no other native job competes; no production.2/RouterOS/manualtests/credentials/LIVE/paid; phases7-20 paused.',
         'baselines': 'Actual read-only root0/aarch64/16/Py3.14.8/exacthost/WARMde24 all3; rootcgroup memory.max6/4/4GiB/OOM0. Distinct data inodes+mount namespaces on same intentionalNVME. Leafinitmax=max within boundedparent. memory.peak file unavailable UNKNOWN.',
         'baseline_result_sha256': '85f5710e0f5348c5c74d37aa8858d9df131ced73b32d9d44264bad702ec1d182',
         'cgroup_ancestors_sha256': 'f083d9bbc991e49c47541f9c544ecb5ab5ab0bd54152a442029fa168f5f558d5',
         'tests': 'NOT_STARTED_AT_CLAIM; source fullmetadata/name/OID7 fence, RAW/index capture, original845 and ASTselectors/request0 required before launch; coldwarmup if needed separately reported.',
         'remaining': 'Actual batch current receipts/overlap/RSS/wall/cgroupdelta/cleanup, currentPG206/fullaffected7 x86+native/IR/exactdependency and verifiedordinarymerge; no full206wholeGREEN claim.',
         'main_origin_refs': 'UNCHANGED; PG203 frozen publication HOLD remains.'}
E.mkdir(exist_ok=False)
raw = (json.dumps(claim, indent=2) + '\n').encode('utf-8')
(E / 'CLAIM.json').write_bytes(raw)
line = (f'ANSWER {stamp} TO ROOT / CLAUDE85437152 / CODEX-P5: ROUTER_TARGET_SELECTOR_CURRENT '
        f'PR206_THREE_SMALL_NATIVE_BATCH_RELEASED_BEFORE_TEST_LAUNCH claim{sha(raw)} atB/router-target-selector-three-small-probe-claim-v1. '
        'Exactsource858/T3315/source3bbeffheld/sourceIR7137 C0; necessarythirdcompanionexplicitclaim2d1fc beforecurrentgates. '
        'RootP5quickreview RELEASED80fe/e5b5 plan actualreadonlybaselines thenoriginal845diagnostic same3literalrealSQLite/fsyncedWriterLock/SystemClock tests on eachtest/test2/test3 simultaneously. '
        'Actualbaseline85f5 +rootcgroupf083: root22/exacthosts/aarch64/16/Py3.14.8/WARMde24 all3; parentmemorycaps6/4/4GiB/OOM0, distinctdatainodes+mountnamespaces/sameintendedNVME; memory.peakUNKNOWN notzero. '
        'No testsstartedatclaim; completepublicsource/OID7/name/RAW/index/AST/request0/toolarchiveguards before3detachedworknames/startbarrier. '
        'Coldvenv ifneeded originalrunnerONEsequentialwarmup eachcoldtarget authorized/notcapacityPASS; no manualinstall/delete/override. '
        'FullP5firstheavyturnretained/no competingjob/no .2/no RouterOS/no paused7-20. Needactualpositiveoverlap/resource/cleanup; missingmetricUNKNOWN/no fakePASS/no blindrepeat. '
        'CurrentprivatePG206/fullaffected7A+B x86+native thenexactdependency/IR/verifiedordinarymerge immediatepriority underONE-FINAL-TRAIN; Full203actualGREEN notretag206wholegate. Main/originHOLDunchanged whilePG203active.')
ids = [i for i, x in enumerate(lines) if x.startswith('ANSWER ') and 'ROUTER_TARGET_SELECTOR_CURRENT' in x]
assert len(ids) <= 1
if ids:
    lines[ids[0]] = line
else:
    at = lines.index('## Now (current entries only)') + 1
    lines[at:at] = ['', line, '']
row = '| P56 standalone router target selector | Claude854 supplier /RootCodex01a1d35d-6f16 +p6_http_source capacity /Root-P5 verifiedmerge | PR206 source858 exactsource3IR7137 C0; threeSMALLnative batch RELEASED80fe/e5b5, baseline85f5/f083 caps6/4/4 andWARM3 confirmed; actual3testsx3 NOT_STARTEDatclaim. CurrentPG/fullaffected7x86+native/actualcapacity/exactdependency thenverifiedordinarymerge; no full206GREEN/phaseclosure. |'
ids = [i for i, x in enumerate(lines) if x.startswith('| P56 standalone router target selector |')]
assert len(ids) <= 1
if ids:
    lines[ids[0]] = row
else:
    at = next(i for i, x in enumerate(lines) if x.startswith('| Phase 5 full closure |'))
    lines.insert(at + 1, row)
ids = [i for i, x in enumerate(lines) if x.startswith('- المرحلة٦ مفتوحة.')]
lines[ids[0]] += ' تأكد اتصال الحاويات الثلاث وحدود ذاكرتها وعزل مجلداتها؛ حُجز الفحص الصغير المتزامن ولم يبدأ عند هذا التوثيق.'
after = ('\n'.join(lines) + '\n').encode('utf-8')
(E / 'HF-before.md').write_bytes(before)
assert hp.read_bytes() == before and out(W, 'rev-parse', 'HEAD') == OLD
hp.write_bytes(after)
oid = git(W, 'hash-object', '-w', '--stdin', data=after).decode().strip()
out(W, 'update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert out(W, 'diff-index', '--cached', '--no-renames', '--name-only', OLD, '--') == 'docs/HANDOFF.md'
tree = out(W, 'write-tree')
head = git(W, 'commit-tree', tree, '-p', OLD,
           data=b'Claim released three-container native capacity qualification\n').decode().strip()
out(W, 'update-ref', 'refs/heads/' + BR, head, OLD)
out(W, '-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/' + BR)
assert out(W, 'ls-remote', 'origin', 'refs/heads/' + BR).split()[0] == head
result = {'at': stamp, 'status': 'RELEASED_THREE_SMALL_BATCH_START_CLAIM_COMMITTED_REMOTE_VERIFIED',
          'head': head, 'tree': tree, 'frozen_test_source_head': OLD,
          'claim_sha256': sha(raw), 'only_HF_changed': True, 'main_origin_refs_untouched': True,
          'tests_started_at_claim': False, 'phase5_phase6': 'OPEN'}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps(result, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
