from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
K=ROOT/'.cache/phase8-kimi-assignment-20261106'
Q=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/private-source-transition-20261106'
sha=lambda b:hashlib.sha256(b).hexdigest()
def emit(path,value):
    assert not path.exists(),path
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
receipt=K/'APP_DISPATCH_VERIFIED_UID_20261106.json'
assert sha(receipt.read_bytes())=='d58f377f58595d83b9ff31c7ebb6b0e46547d3b4a67e31b0e1d86cc544198aff'
km=json.loads(receipt.read_text(encoding='utf-8'))
assert km['assignment_received_verified'] and km['source_started_verified']
assert km['remote_PR53']['headRefOid']=='add652385818848c83cc6afe71665bde556ad943'
assert km['claim_commit']=='bde6645ef7939fb9f2a8f7f03c985ce09e24bf04'
driver=Q/'driver-final-v3/fixed_root3_driver.py'
assert sha(driver.read_bytes())=='761f9dcb863ec9135f6fcade31e9fe18a6de6cf7ee503d052d1b9d18b0d998ea'
assert sha((Q/'driver-proposal-v2/fixed_purpose_driver_PROPOSAL.py').read_bytes())=='54412f8bca5e20c9ddf683a5106e711b6b383be5de738a18800ba28dca9859c8'
ir=Q/'source-remedy-v2/frozen/INDEPENDENT_INTEGRATED_DELTA_REVIEW_UID_4FED.json'
assert sha(ir.read_bytes())=='a88d6517934b81f2ba57ea6859830f074b3f5793387120f713c5f6d7069d8814'
review={
    'status':'CLOSED_NO_BLOCKING_FIXED_PURPOSE_DRIVER_FINDINGS',
    'reviewer':'Root01a187fc independent of E11 author',
    'source':'4fed850bab88ee512f2ea013b32821a5801f3cfb',
    'driver':str(driver),'driver_sha256':sha(driver.read_bytes()),
    'scope':'Whole V2 source read plus final V3 delta. Three literal supplemental native x86 Root public-fixture cases only; ordinary60 is separate and already ran.',
    'closed_findings':['Final READY/FREEZE/ZIP pinned; actual Git blob OIDs and exact ZIP/source physical sets checked; no symlinks/multilinks/extras.','Original run/loader failure retained and independent after source/image/ownedCID/basis checks always attempted.','Exact closed helper marker key/types; genuine nativeRootUID/PID and original RUN steps with all phase/factory/privateproducer flagsfalse.','Hashed captured original runner compiled fresh without reopening pyc; ABSENT sentinel restores missing versus presentNone sys.modules binding.'],
    'limits':'Original nativeamd64/4g/sixslots/run_container180, fresh anonymousdata/scratch, no network/product/home/Docker socket. Fresh one-attempt result/source directories; no arbitraryRoot command/path/FD or general selector interface.',
    'release':'Author may run each of the three fixed cases once on exact4fed with this driver, preserving failures and original native lifecycle/cleanup. First ordinary55PASS5FAIL does not becomeGREEN; no phase/mainmerge/deploy acceptance follows.',
    'current_debt':'Known ordinary failed5 fixture remedies are separate, preserve55 and qualify only concretely affected scope. Any source change invalidating Root helper/product/manifest inputs requires explicit input qualification before reusing these bounded results.',
}
review_path=Q/'driver-final-v3/INDEPENDENT_FIXED_PURPOSE_REVIEW_ROOT.json'
emit(review_path,review)
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
main=helper['update'](ROOT,head,'docs: verify Kimi task start and release bounded vault Root controls',[
    ('- **Phase 8 continuation CURRENT','- **Phase 8 continuation CURRENT (KimiCode session_bf64e024 / win-naji): ACTIVE OWNERSHIP, ACTUAL START VERIFIED.** Kimi received the user7-9 parallel assignment and published its own claim bde6645ef before edits on existing codex/p8-gemini-provider. First concrete goal is complete at add652385: PR53 body now matches retained gate921 A41100/B41100, B53/ARM51 and review evidence; original interrupted gate09a is no longer described as running. Root directly verified actual GitHub PR53 head/body, and independent UID receipt d58f377f verifies the clean worktree and exact qualifier/test/report pins with zero test replay. This is committed task progress, not a successful UI-send inference. Historical APP_DISPATCH_UNCONFIRMED.json remains preserved and superseded; the blank frontend caused an observation gap, and no further app input/restart/kill is needed. NEXT Kimi selects and claims one genuinely missing independent Gemini component from the effective plan in a narrow one-goal follow-up; that source component is not yet claimed. Root/Claude retain5/6 and all shared runner/Root/vault/Bybit leases. Full8/dependency/current gates/verified merge/release remain open. Current receipt: .cache/phase8-kimi-assignment-20261106/APP_DISPATCH_VERIFIED_UID_20261106.json.'),
    ('| Phase 8 Gemini provider continuation |','| Phase 8 Gemini provider continuation | KimiCode session_bf64e024 / win-naji; PR53 headadd652385 | Assignment ACK/start VERIFIED by own claimbde6645 and committed PR53 reconciliation; zero GREEN replay. NEXT claim missing Gemini-only component, not yet claimed. Full8/runtime/target/release open; Root/Claude keep5/6. |'),
    ('- **P6 SI9 authenticated initialization and recovery CURRENT','- **P6 SI9 authenticated initialization and recovery CURRENT (Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT):** Coherent source4fed850ba/full2387/ZIP5fe281f4 closed the same independent source batch with no blocking source findings, UID reporta88d6517. Reaped numeric Runtime authority is cleared before fallible I/O; PID-free cleanup custody and sticky uncertainty remain. FIRST actual new50 plus affectedold10 is terminal55PASS5FAIL, raw10b7fbf0; source/image/owned-container retirement held. Preserve55, do not replay them. E11 owns the failed5 fixture correction: valid source_000 names, defer unrelated SSH retry while keeping the real stale-PID kill branch, and replace a new incorrect same-generation backup-relink expectation with actual preserved-inode refusal. No product/backup safety or original baseline oracle is relaxed; source33e1/4fed/raw failures retained. Root has closed full V2/finalV3 fixed-purpose driver review: driver761f9dcb may run ONLY its three previously unexecuted supplemental native x86 Root public-fixture cases once on exact4fed, original180/4g/sixslots and independent cleanup checks. This does not make ordinary60 or the phaseGREEN; all privateproducer/ARM/IMAGE/init/slot/deploy acceptance flags stayfalse. Evidence: driver-final-v3/INDEPENDENT_FIXED_PURPOSE_REVIEW_ROOT.json. Actual production/data1000:1000 mode750 and absent/data/state remain a planned L9 Root-owned-layout deployment prerequisite; neverauto-adopt/chown. FullSI9/import/init/pins/state/slot/startup/currentgates/verifiedmerge/deployment/full5/6 remain open.'),
    ('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root01a187fc / E11 author / UID reviewer / win-naji; PR142 DRAFT | Source4fed integratedIR CLOSED0; FIRST60 actual55PASS5FAIL, failures preserved/owned fixture remedy, no55replay. FixedRoot3 driver761f reviewed/released once, all fullaccept flagsfalse. Full SI9/phase/deploy open. |'),
    ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 successor / UID diagnostic reviewer / win-naji; PR134 DRAFT):** Current trigger DATA parses, but actual7ec native run now reaches genuine second-intent RiskIntake refusal in unknown_hold, rawb226f94e. Original failing approval assertion and all source/image/cleanup facts are retained; no qualified closed group or prior ACK/terminal_late receipt is invented. Source1f35cda8 adds only bounded typed decision/reason-enum observation on actual approvalNone, with all136 assertions/product/budgets preserved. UID owns the one diagnostic mechanism review and identified a chained-cleanup/final-exception proof gap; author must close it before execution. Root conditionally releases ONE exact frozen unknown_hold-only diagnostic after UID closes source/driver review with final propagated assertion identity and physical cleanup bound. No arbitrary case/path args, monkeypatch, favorable approval/financial state, previous ACK replay or PASS claim; require original snapshot/install0/run1 plus only the typed enum observation and owned retirement/source/image/CID checks. All acceptanceflagsfalse. Author sends exact terminal receipt and fixes only the actual measured fixture cause; full production inputs/factory/current gates/mainmerge/deploy/full5/6 remain open.'),
    ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / P6 successor / UID diagnostic reviewer / win-naji; PR134 DRAFT | ActualRiskGate refusal rawb226, assertion preserved. Enum-only source1f35 diagnostic review OPEN for final-exception/cleanup binding. ONEfixedunknown diagnostic conditionally released only after UIDCLOSED0; no acceptance or oldcase replay. |'),
],'- ROOT كيمي استلم المرحلة٨ وبدأ فعليًا: حجز مهمته وحدّث طلبه على GitHub دون إعادة الفحوص المنتهية. فريق٥ و٦ مستمر؛ فحص الخزنة كشف خمسة إخفاقات محفوظة ويجري إصلاح تجهيزها، وتشخيص رفض المخاطر جارٍ دون تخفيف الحماية.',cleanup_root_summaries=True)
emit(K/'CANONICAL_ACTIVE_RECORD.json',{'main':main,'verified_receipt_sha256':sha(receipt.read_bytes()),'state':'ACTUAL_KIMI_START_VERIFIED_FIRST_GOAL_COMPLETE_NEXT_COMPONENT_PENDING'})
emit(Q/'driver-final-v3/ROOT_RELEASE_RECORD.json',{'main':main,'review_sha256':sha(review_path.read_bytes()),'source':review['source'],'full_phase_accepted':False})
print(json.dumps({'main':main,'kimi':'ACTUAL_START_VERIFIED','root3':'FIXED_PURPOSE_RELEASED'},indent=2))
