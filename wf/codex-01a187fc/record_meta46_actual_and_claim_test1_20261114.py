from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
W = R / '.claude/worktrees/p6-market-schema-metadata'
E = B / 'native-market-schema-actual2-test1-claim-v1'
N = B / 'native-market-schema-first46-runtime-preparation-v1/DIAG-P6-MARKET-SCHEMA-FIRST46-A'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(w, *args):
    return subprocess.check_output(['git', '-C', str(w), *args]).decode('utf-8').strip()

assert not E.exists()
result = json.loads((N / 'ROOT_ACTUAL_RESULT.json').read_text(encoding='utf-8'))
assert result['outcomes'] == {'failed': 2, 'passed': 44}
assert result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert json.loads((N / 'OWNED_LABEL_ABSENCE.json').read_text(encoding='utf-8'))['owned_label_absent']
assert not git(W, 'status', '--porcelain=v1')
before = W / 'tests/unit/store/test_market_schema.py'
assert sha(before) == 'ad298a3ab70c76085942c3af1aae93eac1e5a24503c5b6395755febf2cfc0cc4'
cp = json.loads((B / 'native-market-schema-physical-source10-author-v1/checkpoint-001-final-physical-source10/CHECKPOINT.json').read_text(encoding='utf-8'))
for name, digest in cp['source10'].items():
    assert sha(W / name) == digest, name
for name, digest in cp['effective6'].items():
    assert sha(R / name) == digest, name
E.mkdir()
(E / 'BEFORE_TEST.py').write_bytes(before.read_bytes())
stamp = datetime.datetime.now(datetime.UTC).isoformat()
claim = {
    'at': stamp, 'owner': 'RootP6Codex01a1d35d-6f16 / win-naji',
    'status': 'BEFORE_ACTUAL_FAILED2_TEST1_REPAIR', 'branch': 'codex/p6-market-schema-metadata',
    'head': git(W, 'rev-parse', 'HEAD'), 'source_head': result['head'],
    'actual46_result_sha256': sha(N / 'ROOT_ACTUAL_RESULT.json'),
    'owned_label_absence_sha256': sha(N / 'OWNED_LABEL_ABSENCE.json'),
    'files': {'tests/unit/store/test_market_schema.py': sha(before)},
    'effective6': cp['effective6'],
    'diagnosis': [
        'Actual original WriterConnection.open returns FULL then NORMAL, but test query-return observer sees only explicit FULL query; NORMAL original pragma_problems uses direct SQLite operations. Observe genuine returned writer query on its own worker thread at original open return, preserving FULL/NORMAL actual values and order.',
        'Python3.14 Future.result explicitly clears frame self in finally before actual return. Capture exact native Future at original result call, correlate same original caller future and cancellation object at actual return, then arm one-shot original Clock fault. No monkeypatch of production/Future/Clock state.',
    ],
    'scope': 'Only failed positive test and _FinalCallerClockFault observation helper; all product10, other test declarations, payloads/oracles/deadlines and source identity held. Original44 passes not replayed without concrete changed dependency. Preserve RED44P2F; failed2 remain UNRUN on future fix.',
    'next': 'Exact test1 repair + AST declaration inverse/static1/freeze/independent source review/current original PG and only actual failed2 runtime in separately coordinated window.',
    'not_authorized': 'No product/source guard change, Docker/build/native/SSH/router/Root/LIVE or full6 acceptance.',
}
(E / 'CLAIM.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
cs = sha(E / 'CLAIM.json')
fact = (
    'ACTUAL_FIRST46_RED44PASS2FAIL_CLEAN586b559e; beforetest1claim' + cs[:8] + '. '
    'Frozen a886cb93/T0acc6/2490 currentPGa3b0GREEN54 retained. Original845/fullRAW+index held/no skip-deselect; '
    'pytest11.47s/step13.4 ROOT586b559e529e571c3c6c475d3c8f1afa65ee7cf9b56e1a129f8cbf6ce298c00d '
    'atB/native-market-schema-first46-runtime-preparation-v1/DIAG-P6-MARKET-SCHEMA-FIRST46-A; '
    'ownedlabelABSENT3c4f0fca/windowreturnedP5. Actualtwofailedtestobservers: FULL-onlyexplicitquery vs NORMALdirectnativepragma; '
    'Future.result clears ownself before return. Root ownsONLYtest_market_schema.py failedpositive+Clockhelper '
    'underB/native-market-schema-actual2-test1-claim-v1/CLAIM.json; capturegenuinewriterstate andexactFutureatcall-correlatereturn, '
    'allbusiness10/other44inputs/oracles/budgetsheld/no replacementFuture/guardrelax. '
    'NEXT test1/static/inverses/independentdelta/currentPG/onlyfailed2innewwindow. OriginalREDpreserved/no46GREEN. '
    'P5Store-factoryjoin/CoreRootexport/native/default/gates/merge/release/full5-6OPEN.'
)
for w, branch in [(W, 'codex/p6-market-schema-metadata'), (R, 'main')]:
    assert not git(w, 'status', '--porcelain=v1'), (w, 'dirty before HF update')
    hp = w / 'docs/HANDOFF.md'
    raw = hp.read_bytes()
    text = raw.decode('utf-8')
    newline = '\r\n' if '\r\n' in text else '\n'
    parts = text.replace('\r\n', '\n').split('\n\n')
    ids = [i for i,p in enumerate(parts) if p.startswith('ANSWER ') and 'MARKET_SCHEMA_METADATA10 CURRENT' in p]
    assert len(ids) == 1, ids
    parts[ids[0]] = f'ANSWER {stamp} TO ROOT / CODEX-P5: MARKET_SCHEMA_METADATA10 CURRENT ' + fact
    lines = '\n\n'.join(parts).splitlines()
    ids = [i for i,l in enumerate(lines) if l.startswith('| P6 actual market schema metadata producer |')]
    assert len(ids) == 1
    lines[ids[0]] = '| P6 actual market schema metadata producer | RootP6Codex01a1d35d-6f16 / actualfailed2 test1 repair / win-naji; [Draft202](https://github.com/prositesa/crypto/pull/202) | a886/2490 PG0/54; actual46 RED44PASS2FAIL CLEAN586b/label3c4f; windowreturnedP5. Beforetest1claim' + cs[:8] + ' onlyactualobserverfixtures; product10/44passesheld. NEXT static/delta/currentPG/onlyfailed2; P5Storejoin/CoreRootexport/native/default/full6OPEN. |'
    ids = [i for i,l in enumerate(lines) if l.startswith('- المرحلة٦ مفتوحة.')]
    assert len(ids) == 1
    lines[ids[0]] = '- المرحلة٦ مفتوحة. فحص مخطط السوق الفعلي انتهى إلى٤٤ حالة ناجحة وحالتين فاشلتين؛ حُفظت النتيجة وحُجز تصحيح مراقبة الحالتين فقط دون تغيير شروط المنتج. يستمر إصلاح رفض اتصال السوق وتنظيفه وتقديم الواجهة العربية وفاحصRoot الأصلي بالتوازي؛ مسار PAPER والقبول الشامل باقيان.'
    new = (newline.join(lines) + newline).encode('utf-8')
    assert hp.read_bytes() == raw
    (E / (w.name + '_BEFORE_HANDOFF.md')).write_bytes(raw)
    hp.write_bytes(new)
    subprocess.run(['git','-C',str(w),'add','--','docs/HANDOFF.md'], check=True)
    subprocess.run(['git','-C',str(w),'diff','--cached','--check'], check=True)
    subprocess.run(['git','-C',str(w),'commit','-m','Record actual market 44 pass 2 fail and claim observer repairs'], check=True)
    subprocess.run(['git','-C',str(w),'push','origin','HEAD:'+branch], check=True)
    head = git(w,'rev-parse','HEAD')
    assert git(w,'ls-remote','origin','refs/heads/'+branch).split()[0] == head
    print(json.dumps({'branch':branch,'head':head,'claim_sha256':cs}), flush=True)
