"""Claim the two measured architecture failures without changing source."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-portal-disable'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
H = B / 'portal-http-runtime-next-v1'
V = B / 'version-runtime-next-v1'
E = H / 'actual142-role-fix-claim-v1'
E.mkdir(parents=True, exist_ok=True)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(w, *args):
    return subprocess.run(args, cwd=w, check=True, capture_output=True, encoding='utf-8').stdout.strip()


proposal = H / 'composed142-failed2-diagnosis-v1/DIAGNOSIS.json'
assert sha(proposal) == '0df8572f02aafd34c07dd8103b0d7809b4d4a3e0dc6ebdcb0747f3b04620b788'
audit = B / 'integrated-review-v1/PHASE6_EFFECTIVE_EXIT_MAPPING_CURRENT.json'
assert sha(audit) == 'ebfaedd2dbeffbd20992feda4279e4484cf58515a42dfac8b833e9da2a5e55e6'
inputs = json.loads(audit.read_text(encoding='utf-8'))['input_hashes_after']
authorities = [x for x in inputs if x['path'].startswith('docs/spec/') or x['path'] in ('docs/ARCHITECTURE.md', '.cache/brain-design/PLAN.md', '.cache/linux-design/PLAN.md', '.cache/ROADMAP.md', '.cache/claude-85437152/p7-p10/P78-2-design/design.md', '.cache/p17-design/PLAN.md')]
for x in authorities:
    assert sha(R / x['path']) == x['sha256'], x['path']
before_head = '2bd1239deb3d477210716b9b0a4f81290a79dada'
assert run(W, 'git', 'rev-parse', 'HEAD') == before_head
assert not run(W, 'git', 'status', '--porcelain', '--untracked-files=no')
source = 'tests/architecture/test_tripwires.py'
before_sha = '5050aea20ddb77c8cb381ffc83c9c016d324f6cab769df09bcfc7119e91381ad'
assert sha(W / source) == before_sha
actual = H / 'composed-source9-remaining-preparation-v1/DIAG-P6-DISABLE-REMAINING142-A/ROOT_ACTUAL_RESULT.json'
assert sha(actual) == 'd2723c405bd7d08608a328f31a4b6c617e3d1a3339a6c1cc300869bee993bf65'
now = datetime.now(UTC).isoformat()
claim = {
    'at': now, 'owner': 'RootCodex01a1d35d-6f16 / p6_safebox_failure / win-naji',
    'task': 'Existing Draft197 measured architecture source-fence role repair',
    'before_head': before_head, 'actual_source': '40c2c7a9603bd53464fc326a04c95eb7ef75c19b',
    'source_file': source, 'source_before_sha256': before_sha,
    'proposal_sha256': sha(proposal), 'actual_RED142_sha256': sha(actual),
    'effective_scope': {'audit_sha256': sha(audit), 'current_authorities_requalified': authorities, 'owner': 'Original early portal disable consumer architecture; no transferred P9/P17 capability'},
    'allowed': [
        'Change only existing helper _assert_portal_disable_exchange to bind the two direct timeout-body checks by exact owned role and order, preserving the inside-write check, total4 and original origin checks.',
        'Append only the proposed one test function and literal fault6 controls. Every mutant first accepts genuine and unparsed healthy context, then holds original raw findings/grants while rejecting missing/moved/neutralized predecode or postcleanup fence.',
        'AGENTS.md section4 companion: one short measured lesson that an architecture matcher must bind repeated safety checks to exact control-flow role/order, not a generic occurrence count; add in same repair commit.'
    ],
    'held': ['All nine consumed product/test files except the named architecture helper and appended test', 'All prior test bodies/decorators/payloads/oracles and 140 original passes', '_portal_core_statements default and _assert_portal_disable_origins', 'NET/POST grants and identities/limits/native ABI', 'Original RED142, separate FIRST3 PASS, original HTTP NORMAL66 RED'],
    'author_release': 'Only after pushed task+main claims and invocation of original sync; source/static/inverse/freeze/push/checkpoint then return source/Git/HF custody. No runtime or gate by source author.',
    'next_runtime': 'Root qualifies failed2 + new6 and concretely changed old guard dependents, using current original pregate then original bounded LinuxA; no blanket140/FIRST3 rerun.',
    'phase6': 'OPEN; source repair is not native/default/whole-gate/integrated-phase-review/verified-main-merge/release/deploy acceptance'
}
p = E / 'CLAIM.json'
assert not p.exists()
p.write_text(json.dumps(claim, ensure_ascii=False, indent=2)+'\n', encoding='utf-8', newline='\n')
pin = sha(p)
value = f'ANSWER {now} TO ROOT / CODEX-P5: PORTALDISABLE7 CURRENT ACTUAL142 RED140PASS2FAIL/CLEAN on integrated source40c2c7a9/all2543; strict ROOT d2723c40, originalPG67 f74e9c, separate FIRST3PASS75a09e and source9 review2e75 retained. Terminal taskHF2bd1239d clean/pushed; custody Root. Measured failures are architecture method-row and Core-network context guards: generic lookup assumes one direct timeout _disable_sources but original method has preauthority and predecode checks, plus inside-write and postcleanup checks. Beforeedit source1+AGENTS lesson claim {pin} atH/actual142-role-fix-claim-v1, proposal0df8572f; SBox author owns only _assert_portal_disable_exchange plus appended causal mutant6, default matcher/origin helper/grants/product9/all old test bodies fixed. Bind exact call roles/order/adjacency and awaited cleanup before return, preserve total4. No source fix yet; release follows published claims/original sync invocation. NEXT source proof/static/checkpoint, current originalPG, failed2/new6/concretely affected guards only. Original140/FIRST3 not replayed; no synthetic145/whole GREEN. Required native/default/other consumers/whole gates/integrated phase review/verified merge/release/deploy/full6 OPEN; real accounts BLOCKED until P7P8 acceptance step, P5 Root owns app/IMAGE/router window.'
row = '| P6 paired provider disable consumer | RootCodex01a1d35d-6f16 / SBox bounded architecture role repair / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | Integrated40c source9; PG67 GREENf74e/sourceC02e75/FIRST3PASS75a. Actual142 RED140P2F/CLEANd272, terminalHF2bd. Source1+AGENTS beforeedit claim; bind exact safety-check roles/order, append6 causal controls, keep product/grants/old tests fixed. NEXT source proof/static then failed2/new6/affected guards; no140 replay. Native/default/whole gates/merge/release/full6 OPEN. |'
summary = '- المرحلة٦ مفتوحة. نجح إصلاح توقع رسالة VERSION في الحالة الفاشلة وحدها؛ فحص التوافق القديم انتهى بإخفاقات محفوظة وقيد التشخيص. فحص التعطيل كشف خطأين في حارس ترتيب نداءات التحقق؛ أُسند إصلاح الحارس مع ستة ضوابط سببية، دون تغيير المنتج أو إعادة الحالات الناجحة. يبقى مسار إقلاع ثم أمرPAPER وحفظ وإعادة تشغيل واستعادة، وبقية القبول الأصلي، شروطًا للإغلاق.'
records = []
for w, branch in ((W, 'codex/p6-portal-disable'), (R, 'main')):
    assert not run(w, 'git', 'diff', '--cached', '--name-only')
    head = run(w, 'git', 'rev-parse', 'HEAD')
    hf = w / 'docs/HANDOFF.md'; before = hf.read_bytes()
    nl = '\r\n' if b'\r\n' in before else '\n'
    lines = before.decode('utf-8').splitlines(keepends=True)
    def replace(pred, text):
        indexes = [i for i, line in enumerate(lines) if pred(line)]
        assert len(indexes) == 1, indexes
        lines[indexes[0]] = text+nl
    replace(lambda x: x.startswith('ANSWER ') and 'PORTALDISABLE7 ' in x, value)
    replace(lambda x: x.startswith('| P6 paired provider disable consumer |'), row)
    replace(lambda x: x.startswith('- نجحت أول حالة VERSION') or x.startswith('- نجحت حالاتHTTP الثماني المحددة بعد الإصلاح؛ النتيجة الشاملة القديمة تبقى فاشلة ومحفوظة. انتهى النطاق١٤٢'), summary)
    if w == R:
        replace(lambda x: x.startswith('ANSWER ') and 'VERSIONDURABLE29 ' in x,
                f'ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 CURRENT SOURCE630893b1/all2546, sourceC06217+regex-only inverseC04749 and original currentPG68 GREEN61c86a held. New154 covered across separate healthy1PASS6f476/source3d, NEW153 RED152P1F/e7f468/source3d, and only corrected actualfailed1PASS408187/source630; original153 stays RED, no synthetic fresh154 receipt. OLD81 actual collected265 and ended RED254PASS11FAIL/CLEAN/no skips-deselect on630; strict ROOT79729a20, terminal source/receipt/owned-label and same-HF carrier being recorded by transport owner. STOP source29: exact first-cause diagnosis only, no fix/retry before bounded claim; old positives retained. Native reader8/cohort/installer/rollback/default/mutations/required whole gates/final integrated phase review/verified merge/release/deploy/full6 OPEN. Real accounts BLOCKED until P7P8 acceptance step; no paid/LIVE/native action or other-owner files.')
        replace(lambda x: x.startswith('| P6 productive VERSION observation and durable admission |'),
                '| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / transport terminal evidence and bounded diagnosis / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | Source630/2546/currentPG68 GREEN61c/source review6217+regex inverse4749; new154 separate1+152+1 receipts. OLD81 collected265: RED254P11F/CLEAN79729a20. NEXT exact failures diagnosis then bounded claim; no successful-scope replay. Native8/default/whole gates/merge/release/full6 OPEN. |')
        replace(lambda x: x.startswith('ANSWER ') and 'PHASE6 FULL CLOSURE CURRENT OPEN;' in x,
                f'ANSWER {now} TO ROOT / CODEX-P5: PHASE6 FULL CLOSURE CURRENT OPEN; RootCodex01a1d35d-6f16/win-naji. Required full path remains startup -> one protected PAPER order -> save -> restart -> recovery under existing P5 Root01a1d35d-362d; no completed full-path claim. Effective exit/owner mapping ebfaedd2 retains direct Codex/shared native harness, early L12/B11 consumers, real B12/P9 capabilities, native IMAGE/SI9/default/TLS/cohort, component benefits, required x86/native gates/mutations/integrated phase review/verified main merges/release/deploy/current HANDOFF/shared memory. Current196 source630: new154 separately covered1+152+1, OLD81 RED254P11F/CLEAN7972 diagnosis, reader8 STOP. Current197 source40c: source9C0/PG67/FIRST3PASS then actual142 RED140P2F/CLEANd272, exact architecture repair source1+AGENTS claim; product fixed. HTTP195 old NORMAL66 RED12608P2F retained, repair8PASS988 on72c, B not started. Portal194 A/B12536PASS each on0ab retained. No failed whole receipt upgraded by a focused pass. P5 app/IMAGE/router window owned separate Root; real accounts blocked only until P7P8 acceptance STEP, no early ask/waiver/paid/LIVE. Selected GitHub reference benefits retained, no frozen scope or blanket future-phase ownership transfer. Sync lock/partial mirror debt stays explicit; ordinary pushes separate from ignored-cache/shared-memory mirror.')
        replace(lambda x: x.startswith('| Phase 6 full closure (then 7, then 8) |'),
                '| Phase 6 full closure (then 7, then 8) | RootCodex01a1d35d-6f16 / win-naji; P5 separate01a1d35d-362d | OPEN. Full PAPER startup/order/save/restart/recovery remains unproved. VERSION old265 RED254P11F; disable142 RED140P2F with bounded architecture fix claimed; old whole receipts preserved. NEXT actual repairs and remaining early portal/native/default/B12 prerequisites, authoritative gates/mutations/integrated review/verified merges/release/deploy/HANDOFF-memory. Real accounts blocked until7/8 acceptance step. |')
    after = ''.join(lines).encode('utf-8')
    assert run(w, 'git', 'rev-parse', 'HEAD') == head and hf.read_bytes() == before
    hf.write_bytes(after)
    run(w, 'git', 'diff', '--check', '--', 'docs/HANDOFF.md')
    run(w, 'git', 'add', '--', 'docs/HANDOFF.md')
    assert run(w, 'git', 'diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    run(w, 'git', 'commit', '-m', 'docs: claim measured disable safety-check role repair')
    run(w, 'git', 'push', 'origin', branch)
    published = run(w, 'git', 'rev-parse', 'HEAD')
    remote = run(w, 'git', 'ls-remote', 'origin', 'refs/heads/'+branch).split()[0]
    assert remote == published
    records.append({'branch': branch, 'head': published, 'remote_verified': True})
(E/'PUSHED_CLAIMS.json').write_text(json.dumps({'claim_sha256': pin, 'records': records}, indent=2)+'\n', encoding='utf-8', newline='\n')
print(json.dumps({'claim_sha256': pin, 'records': records}))
