from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
OUT=ROOT/'.cache/p6-full-closure/p5-admin-audit-snapshot-20261106'
OUT.mkdir(exist_ok=False)
claim={
    'status':'ACTUAL_TRAIN6_REGRESSION_REPAIR_CLAIM_BEFORE_BRANCH_OR_EDITS',
    'owner':'Root01a187fc / UID author / win-naji',
    'branch':'codex/p5-admin-audit-snapshot',
    'worktree':'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-admin-audit-snapshot',
    'base':'abe19cb0cd687f3fc0b093472f36ca0e2e6d6bc2',
    'scope':'Repair actual orders/fills/journal long-history regression in PR108/train6, consumed by current admin service. No unused optimization helper or new user capability.',
    'source_paths':[
        'src/trader/store/audit_db.py','src/trader/store/connection.py',
        'src/trader/store/writer_thread.py','src/trader/store/reader_thread.py',
        'src/trader/store/runtime.py','src/trader/store/runtime_facts.py',
        'src/trader/store/repos/reader.py','src/trader/store/repos/admin.py',
        'src/trader/sys/service/admin_composition.py'],
    'whole_test_paths':[
        'tests/unit/store/test_e4_audit.py','tests/unit/store/test_audit_abort.py',
        'tests/unit/store/test_reader_thread.py','tests/unit/store/test_execution_runtime.py',
        'tests/unit/service/test_admin_read_isolation.py','tests/unit/service/test_admin_reads.py'],
    'effective_plan':'P5 a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d, E17 and audit/readonly/AM5 amendments; verify current inputs before authoring.',
    'cause':'AuditLog.verify_new falls back to genesis for ReaderConnection. Under PR108 every admin read rechecks all prior rows; a real-clock500ms request eventually expires on a legitimate long chain.',
    'required':'Keep product500ms read budget and all integrity/cancellation/rollback/snapshot checks. Reuse a genuine native verified prefix or correctly owned startup verification, bound to original same physical Store/database and actual committed readonly snapshot. No caller DTO/approved flag/hash-only watermark, skipped prefix verification without original append-only/integrity guarantees, uncommitted/foreign/rolledback head authority or source identity shortcut. Share verification facts, not private execution authority. Avoid costly admin work returning to or starving the financial writer.',
    'tests':'Real SystemClock/SQLite long-chain actual orders/fills/journal service path; no ManualClock-only performance claim. Original budget remains500, all data/request assertions remain. Include actual foreign DB/head, rollback/newer-than-snapshot head, corrupted audit/schema and cancellation/physical-retirement controls as applicable. First changed/failed/affected scope only, not whole-gate replay. Claude retains current train6 run and independent socketTimeout debt.',
    'functional_waits':'On this base the patient functional helper exists. Switch only functional writer waits in the two reviewer-identified reader_thread/admin_read_isolation fixtures; keep500 wherever read/writer timeout is the actual subject. Record exact per-call disposition; no product wait increase.',
    'workflow':'Own claim/HANDOFF commit/sync before code. Never edit/push Claude train or codex parent branches. One concrete draft follow-up PR. Current source reviews/gates and verified integration precede merge; no MERGE_ACK or auto-merge now.',
    'excluded':'No exchange/private gate/SafeBox/Root/image/Bybit changes, new phase expansion or router/product data actions.'
}
(OUT/'ROOT_ADMIN_AUDIT_REPAIR_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
release={
    'status':'CONDITIONAL_FIXED_INSTALLED_ROLE_TEST_RELEASE_ONLY',
    'owner':'Root01a187fc / P6 native coordinator / win-naji',
    'source':'adbd532870e8fbaf88617b1a6ae45f988c8f63e9',
    'packet_sha256':'69aa28db262e5fad34597d0e25b86857c45debaf7ed88fa808f0bd7481562108',
    'prerequisites':'Actual Windows admission PASS is recorded48cd02820 and all source batch/delta reviews closed. Before installed purpose, exact current ordinary19 must pass under official runner with source/archive/native/cleanup proof and actual original target lock must be free after Claude train5 turn. No unqualified/BUSY result may release it.',
    'allowed':'One existing closed official installed-role native purpose on .3 only from genuine frozen current source. Original one180 timer/shared2 containment, nonce/privateRootsource/uncertainty marker/pidfd/FD3/census/judge/conditional retirement unchanged. No generic command/path/PID/FD/pytest authority.',
    'refusal':'If any prefix/marker/owner uncertainty or identity/result/retirement failure appears, preserve RED/HELD and owned evidence; never adopt/kill foreign process, reset marker or force original lock.',
    'not_authorized':'No .2 testing, production deployment, RouterOS/LIVE/power/credential acts. No phase/IMAGE/init/slot acceptance from this component.'
}
(ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106/ROOT_CONDITIONAL_INSTALLED_ROLE_RELEASE.json').write_text(json.dumps(release,indent=2)+'\n',encoding='utf-8')
candidate=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/ROOT_SCOPE_COMPLETE_TRAIN_CANDIDATES.json'
before=candidate.read_bytes()
(OUT/'ROOT_CANDIDATES_BEFORE_REPAIR_CLAIM.json').write_bytes(before)
data=json.loads(before)
row=next(row for row in data['rows'] if row['pr']==108)
row.update(source_scope='REPAIR_OPEN_ACTUAL_LONG_HISTORY_REGRESSION_UID_OWNER',
           train_inclusion_release=False,merge_ack=False,
           unresolved=row['unresolved']+' New integrated review: actual readonly audit full-history500ms regression; Root/UID repair on codex/p5-admin-audit-snapshot. Current train6 may finish for retained evidence, but no merge until exact fix/gates/review.')
data['status']='ROOT_CANDIDATES_WITH_EXPLICIT_TRAIN6_PRODUCT_REPAIR_HOLD_NO_MERGE_ACK'
assert candidate.read_bytes()==before
candidate.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
status=(
    'Claude integrated train6 review found a real MEDIUM regression: ReaderConnection audit verification starts from genesis on every admin request and exhausts the original500ms budget on legitimate long histories. '
    'Root now assigns UID the consumed native verified-prefix/startup-owner repair on codex/p5-admin-audit-snapshot, based on immutable train6 abe19cb0c. Exact nine source and six whole-test paths are claimed before code in ROOT_ADMIN_AUDIT_REPAIR_CLAIM.json. '
    'Product500ms and all audit/snapshot/source/rollback/cancellation checks stay fixed. Genuine same-Store verification facts only; no caller watermark or uncommitted/foreign head. Real-clock long-chain service controls are required. '
    'UID also owns the two reviewer-identified functional writer-wait fixture repairs, preserving actual timeout-subject500ms assertions. '
    'Old PR108 whole RED and independent socketTimeout remain preserved. Existing train6 may finish for its other cases, but no PR108/train6 merge ACK until the actual source fix, review and current required gates close. Claude keeps hardening-suite repairs on train5; Root does not duplicate them. '
    'TO CLAUDE: no objection to your exact four functional test_app journal waits changing on your follow-up branch; preserve every other AST/assertion and product500ms. This is a source lease only, not merge ACK.'
)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
main=helper['update'](ROOT,head,'docs: claim actual admin audit regression and conditional native role turn',[
    ('- **P5 actual admin read isolation INTEGRATED CURRENT','- **P5 actual admin read isolation INTEGRATED CURRENT (Root01a187fc / UID repair / win-naji; PR108 DRAFT):** '+status),
    ('| P5 actual admin read isolation |','| P5 actual admin read isolation | Root01a187fc / UID repair / win-naji; PR108 DRAFT | Actual train6 long-history audit regression now claimed before code. Product500ms fixed; real-clock/native snapshot proof required. Functional fixture waits included. Original RED/socket debt preserved; no merge ACK. |'),
    ('| 108 |','| 108 | 4c201973bb | Actual integrated long-history regression requires UID source repair; train6 merge held. Independent socketTimeout preserved. No merge ACK. |'),
],'- ROOT تحقق حزمة الخزنة نجح، ودور فحص الراوتر محجوز بعد دفعة كلاودي الخامسة. مراجعة التجميع كشفت أيضًا تعثر قراءات الإدارة مع السجلات الكبيرة؛ أُسند إصلاحه مع بقاء حد القراءة كما هو. كلاودي يكمل فحوصه وإصلاح اختبارات التجميع.',cleanup_root_summaries=True)
(OUT/'CLAIM_RECORD.json').write_text(json.dumps({'main':main,'claim':claim,'conditional_role_release':release,'candidates_sha256':hashlib.sha256(candidate.read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
