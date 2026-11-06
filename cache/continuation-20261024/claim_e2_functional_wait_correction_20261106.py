from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
OUT=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106'
OUT.mkdir(exist_ok=False)
proof_path=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/PEER_QUEUE_CANCELLED_UNRUN_FINAL.json'
proof=json.loads(proof_path.read_bytes())
claim={
    'status':'CURRENT_USER_RULE_FIXTURE_CORRECTION_CLAIM_BEFORE_EDITS',
    'owner':'Root01a187fc / P6 successor / win-naji',
    'branch':'codex/p5-native-order-machine','worktree':'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine',
    'expected_head':'719a456e8274b7c26eefbf2934c6f9823aa7a840',
    'decision':'User directly reaffirmed the three a30b820d0 rules: unified functional DB writer wait, H1-H5 for product moves, real-clock production-size read evidence.',
    'dependency':'Ordinarily merge exact PR139 patient functional helper/test source7c8a909cbbb5ad3aa74c317193b631148f168287. Auto-merged dependency test files are authorized; preserve all stages and stop before unclaimed semantic conflicts.',
    'whole_owned_test_paths':['tests/unit/store/test_order_machine.py','tests/unit/execution/test_engine.py','tests/unit/service/test_order_records.py','tests/unit/service/test_app.py','tests/unit/adapters/test_gate_face_send_window.py'],
    'bounds':'No production changes, assertion/payload/clock/horizon/claim/cancellation/oracle weakening, or product budget increases. All new functional Core writer fixtures use FUNCTIONAL_JOURNAL_WAIT_MS. Keep500 only in genuine timeout-subject tests with deterministic block; add explicit fixture parameter where needed rather than globally altering those subjects. busy_timeout and actual read/lock/deadline limits stay fixed.',
    'app_shared_ownership':'Claude owns its already released four functional test_app Runtime calls at old lines618/693/745/816 on claude train5 harness follow-up. Do not repeat those edits now; preserve lease and record integration debt. This Root slice handles its separate later HYG2 fixture call and other newly delivered E2 own fixtures only.',
    'proof':'Per-call disposition and exact AST inverse showing only helper import/budget wiring (plus optional explicit fixture argument at actual subject), all assertions and payloads exact. Read effective input/param selectors before first native. Product source must remain byte-exact; known PR130/PR103 hardening harness repairs stay Claude-owned and explicit.',
    'queue':'Old peerV3 was ended only while unstarted: own PID206988 terminated125; zero raw/Snapshot/native/ownCID, all2147/ZIP/manifest/image held. Original RUNNING evidence is historical and preserved. No completed case is replayed. New current-source freeze and driver rebind/review precede first five native cases.',
    'workflow':'Continue same PR134 and source worktree, current claim/HANDOFF commit/sync before code. No new provider memory/project. Commit source plus Now/row/summary; current full gates/batchreview/merge/production factory remain open.'
}
(OUT/'ROOT_FUNCTIONAL_WAIT_CORRECTION_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
text=(
    'Reviewed HYG2 parent and E8 remedies remain preserved: separate six and eight passes, not a fresh whole gate. '
    'The old peer V3 run was ended only while still waiting for a Docker slot. Exact owned process, no child/container/raw/Snapshot and all 2,147 source/archive/image identities were checked before and after; all five native cases remain unrun. The old RUNNING file is historical, superseded by PEER_QUEUE_CANCELLED_UNRUN_FINAL.json. '
    'Under the user reaffirmed rules, Root now assigns P6 the same-PR134 fixture correction and ordinary PR139 dependency integration. New functional DB writer waits use the unified helper; actual deterministic timeout subjects and all product/read/deadline limits stay fixed. '
    'Claude keeps its four already released test_app waits and hardening harness repair; this slice does not repeat them. Product source and every assertion/payload must remain exact. '
    'Next: per-call subject disposition, focused static/input proof, pristine current-source freeze, fixed-driver rebind and independent delta review before the first five native peer cases. Production input owner/factory, full gates, merge, deployment and full Phase5/6 acceptance remain open. '
    'Claim: functional-wait-rule-20261106/ROOT_FUNCTIONAL_WAIT_CORRECTION_CLAIM.json.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
main=helper['update'](ROOT,head,'docs: apply current functional wait rule before first peer execution',[
    ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 successor / win-naji; PR134 DRAFT):** '+text),
    ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / P6 successor / win-naji; PR134 DRAFT | Old peer queue ended before any case. Same-PR unified functional-wait correction now claimed, product/assertions fixed. Fresh source/driver binding precedes first native5; whole/factory acceptance open. |'),
],'- ROOT طبّقت القواعد المؤكدة على العمل المعلّق أيضًا: أُوقف انتظار فحص الاتصال القديم قبل أن يبدأ أي اختبار، لتصحيح مهلة تجهيز اختبارات قاعدة البيانات أولًا. لم يُحسب أي نجاح أو إخفاق منتج من هذا الانتظار، وإصلاحات الخزنة والإدارة مستمرة.',cleanup_root_summaries=True)
(OUT/'CLAIM_RECORD.json').write_text(json.dumps({'main':main,'claim':claim,'peer_termination_proof_sha256':hashlib.sha256(proof_path.read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
