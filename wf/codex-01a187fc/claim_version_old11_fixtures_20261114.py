"""Publish the exact measured eleven-failure test-only repair claim."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-version-durable-status'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
V = B / 'version-runtime-next-v1'
E = V / 'actual-old11-test-repair-claim-v1'
E.mkdir(parents=True, exist_ok=True)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(w, *args):
    return subprocess.run(args, cwd=w, capture_output=True, encoding='utf-8', check=True).stdout.strip()


proposal = V / 'old81-current-qualified-preparation-v1/ALL11_REPAIR_PROPOSAL_V2.json'
assert sha(proposal) == '76731cccc7fe2c1618e8ede76bfa885b08be82105d2cfb8e3be55deeb19cb8fd'
data = json.loads(proposal.read_text(encoding='utf-8'))
assert run(W, 'git', 'rev-parse', 'HEAD') == data['records_head']
assert not run(W, 'git', 'status', '--porcelain', '--untracked-files=no')
for name, pin in data['retained_sources29'].items():
    assert sha(W / name) == pin, name
audit = json.loads((B/'integrated-review-v1/PHASE6_EFFECTIVE_EXIT_MAPPING_CURRENT.json').read_text(encoding='utf-8'))
authorities = [x for x in audit['input_hashes_after'] if x['path'].startswith('docs/spec/') or x['path'] in ('docs/ARCHITECTURE.md', '.cache/brain-design/PLAN.md', '.cache/linux-design/PLAN.md', '.cache/ROADMAP.md', '.cache/claude-85437152/p7-p10/P78-2-design/design.md', '.cache/p17-design/PLAN.md')]
for x in authorities:
    assert sha(R/x['path']) == x['sha256'], x['path']
now = datetime.now(UTC).isoformat()
claim = {
    'at': now, 'owner': 'RootCodex01a1d35d-6f16 / p6_transport_continuation / win-naji',
    'task': 'Existing Draft196 exact OLD81 eleven failed cases fixture repair',
    'before_head': data['records_head'], 'before_source': data['actual_source_head'],
    'proposal_sha256': sha(proposal), 'actual_RED_sha256': data['strict_ROOT_sha256'],
    'outcomes': data['outcomes'], 'original_collection': 265,
    'allowed_test_paths_before': data['before_test_hashes'],
    'allowed_test_delta': [g['minimal_proposed_test_delta'] for g in data['groups']],
    'additional_obligations': [g.get('unreached_source_input_obligation') for g in data['groups'] if g.get('unreached_source_input_obligation')],
    'fixture_scope': 'Finite DATA input for exact original AGY unsupported profile and pre-baseline release alignment; all default CODEX DATA/call-order/behavior unchanged and explicitly proved. No product flags/callback authority, no baseline recapture or history adoption.',
    'AGENTS_companion': 'One short section4 lesson in SAME fix commit: accepted native installation DATA is prepared before its initial baseline; genuine owner/session cleanup and catalog selection are used rather than second owner binding, invented registry membership, or late history replacement.',
    'effective_authorities_requalified': authorities,
    'fixed': ['Every product source and remaining27 source29 files', 'Original history/lifetime/deny-only replay/orphan guards', 'Root16/CheckV2/identity20/MF322/reader8/UID/argv/limits', 'All old passing test bodies except exactly declared fixture dependency inputs', 'Actual RED11+254 and original new154 separate receipts'],
    'required_proof': 'Complete exact declared AST/bytes delta and default fixture input equivalence; preserve all business/payload/deadline/cancel/EOF/debt assertions. Explicit exact added original ACCEPTED/RETIRED facts plus unchanged business-record projection for restart; no silently dropped whole-journal assertion. Source freezes before any runtime.',
    'author_release': 'After task/main claim publication plus original sync invocation: source2+AGENTS/own HF+Git only, static/proof/checkpoint/push/verify then return custody. NO runtime/pregate/other tree/main edits.',
    'next_runtime': 'Only original failed11 and explicitly qualified changed-input/new controls after current original pregate and literal selector qualification; no blanket old254/OLD81 replay.',
    'phase6': 'OPEN; native8/default/cohort/required whole gates/integrated phase review/verified main merge/release/deploy not accepted'
}
p=E/'CLAIM.json'; assert not p.exists()
p.write_text(json.dumps(claim,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
pin=sha(p)
value=f'ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 CURRENT ACTUAL_OLD11 TEST_ONLY REPAIR CLAIM. Source630/all2546/currentPG68 GREEN61c/sourceC06217+regex4749 retained; separate new154 coverage1+152+1 receipts6f/e7/408, original153RED never upgraded. OLD81 actual265 RED254PASS11FAIL/CLEAN79729a20, task terminal95576aae clean/pushed/remoteverified, receiptb9798823. All11 measured groups sealed76731ccc: exact earlier legitimate installation-HOLD oracle1, synthetic-session original detach before close2, reuse already-bound original AccountOperationOwner2, genuine AGY unsupported catalog fixture1, pre-baseline local release DATA alignment5. Beforeedit two-testfile+AGENTS companion claim {pin} atV/actual-old11-test-repair-claim-v1; no product/history/Root/UID/limits/grants changes. Default CODEX fixture bytes/behavior must be qualified; no fake registry/history adoption/second owner/source-guard bypass. Downstream restart journal equality UNREACHED: explicitly preserve business projection and assert exact new native lifecycle records. Source NOTSTARTED until Root release after original sync invocation; transport owns only source2/AGENTS/own taskHF+Git, static/inverse/freeze/push then custody return. NEXT current originalPG and only failed11 plus concrete new/changed-input controls, no254 blanket rerun. Native reader8/cohort/installer/rollback/default/required whole gates/final integrated phase review/verified main merge/release/deploy/full6 OPEN. Real accounts BLOCKED until P7P8 acceptance STEP; P5 Root app/IMAGE/router window held, no paid/LIVE/native action.'
row='| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / transport bounded test2+AGENTS repair / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | Source630/2546/currentPG68 GREEN61c/sourceC06217+4749; new154 separate1+152+1. OLD81 actual265 RED254P11F/CLEAN7972, terminalHF9557. Beforeedit exact test2/AGENTS claim, measured groups1+2+2+1+5; product/limits fixed, default fixture proof required. NEXT source/static/inverse then failed11/affected controls; no254 replay. Native8/default/whole gates/merge/release/full6 OPEN. |'
summary='- المرحلة٦ مفتوحة. حُددت أسباب إخفاقات التوافق١١ وأُسند إصلاح ملفي الاختبار فقط: استخدام المالك والكتالوج الأصليين وتجهيز بيانات التركيب قبل اعتمادها، مع حفظ شروط المنتج. تصحيح حارس ترتيب التحقق في التعطيل مستمر. يبقى مسار إقلاع ثم أمرPAPER وحفظ وإعادة تشغيل واستعادة، وبقية القبول الأصلي، شروطًا للإغلاق.'
records=[]
for w,branch in ((W,'codex/p6-version-durable-status'),(R,'main')):
    assert not run(w,'git','diff','--cached','--name-only')
    head=run(w,'git','rev-parse','HEAD'); hf=w/'docs/HANDOFF.md'; before=hf.read_bytes()
    nl='\r\n' if b'\r\n' in before else '\n'; lines=before.decode('utf-8').splitlines(keepends=True)
    def replace(pred,text):
        indexes=[i for i,s in enumerate(lines) if pred(s)]; assert len(indexes)==1,indexes
        lines[indexes[0]]=text+nl
    replace(lambda s:s.startswith('ANSWER ') and 'VERSIONDURABLE29 ' in s,value)
    replace(lambda s:s.startswith('| P6 productive VERSION observation and durable admission |'),row)
    replace(lambda s:s.startswith('- انتهى فحص OLD81 القديم المؤهل') or s.startswith('- المرحلة٦ مفتوحة. نجح إصلاح توقع رسالة VERSION'),summary)
    assert run(w,'git','rev-parse','HEAD')==head and hf.read_bytes()==before
    hf.write_bytes(''.join(lines).encode('utf-8'))
    run(w,'git','diff','--check','--','docs/HANDOFF.md'); run(w,'git','add','--','docs/HANDOFF.md')
    assert run(w,'git','diff','--cached','--name-only')=='docs/HANDOFF.md'
    run(w,'git','commit','-m','docs: claim measured VERSION compatibility fixture repairs')
    run(w,'git','push','origin',branch)
    published=run(w,'git','rev-parse','HEAD')
    assert run(w,'git','ls-remote','origin','refs/heads/'+branch).split()[0]==published
    records.append({'branch':branch,'head':published,'remote_verified':True})
(E/'PUSHED_CLAIMS.json').write_text(json.dumps({'claim_sha256':pin,'records':records},indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'claim_sha256':pin,'records':records}))
