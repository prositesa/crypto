from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
def digest(ref,path):
    return hashlib.sha256(subprocess.check_output(['git','show',ref+':'+path],cwd=R)).hexdigest()
algo_head='be66b0b918b79a4b47aa10a18b94491bb390e79c'
aq=Q/'native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-evidence-sidecar-v1'
ap=aq/'ROOT_INTEGRATED_SIDECAR_SOURCE_REVIEW.json'
assert not ap.exists()
ap.write_text(json.dumps({'source':algo_head,'disposition':'CLOSED0_ORIGINAL_ALGO_DATA_SIDECAR_SOURCE_NATIVE_UNRUN','findings':[],'files':{p:digest(algo_head,p) for p in ['src/trader_domain/recon_model.py','tests/unit/recon/test_compare.py']},'review':'Root read all three product-node deltas and all9 new literal controls. Original constructed evidence/apply once/effects and no-sink outputs preserved, exact empty builtin list validated. Existing105 original test bodies exact per saved inverse; no changed selection/effect math/wire. Native9 remains UNRUN. Actual effect is FOLLOW_ENGINE_ORDER, not informal START_CHILD. Genuine child normal-order proof/ProtectionDesk/full Source consumer still required.','authority':'Pure DATA sidecar only, never SQL/Cover/reception/adoption permission'},indent=2)+'\n',encoding='utf-8')
ctx='c0fa62e934fc4faffa5d15348bb4ad22cf7010e1'
cq=Q/'native-query-publication-producer-v1/predispatch-context-v1'
cp=cq/'ROOT_INTEGRATED_SOURCE_REVIEW_OPEN2.json'
assert not cp.exists()
paths=['src/trader/sys/service/runtime_inputs.py','src/trader/sys/service/order_records.py','src/trader/store/repos/order_machine.py','tests/unit/service/test_runtime_inputs.py','tests/unit/service/test_order_records.py','tests/unit/store/test_order_machine.py']
cp.write_text(json.dumps({'source':ctx,'disposition':'OPEN2_BEFORE_NATIVE','files':{p:digest(ctx,p) for p in paths},'findings':[{'id':'NDC-CORE-WRITER-01','evidence':'NEW _private_dispatch_reader calls projection._store.core_writer on Core; original property takes legacy _lock and owner.call finite500ms','remedy':'Retain actual _core/_generation under original short _lifetime in leased ctor, verify original _generation_current plus same actual financial owner/Clock and owner.closed metadata; no runtime API edit, new Worker or weaker proof.'},{'id':'NDC-METADATA-DEPENDENCY-02','evidence':'Actual c0fa current dependency lacks delivered durable metadata remedy; original _OwnedExchangeTime.estimate reaches DurableRiskRepository._capture_root holding publication lock across FULL I/O.','remedy':'Ordinarily consume original delivered bed6376ec267f2cc831cf261633d8231775fab0b, source987/P6 independent review8c3f6c0c. No source copy/re-authoring. Qualify current inputs and actual heldWriter read control; queued original4 native once on current union, no repeat.'}],'otherwise_reviewed':'Complete new three product deltas and six changed-file controls read. Closed7 v2/closed12 context/v1 legacy, actual registry/Task/original read receipt retention, original two timestamp READ windows, baseline/stored history/one-use TX1 and detached DATA semantics match approved ABI. No actual private peer/epoch/default-factory/ABSENT or full Source acceptance. Original28+affected1 UNRUN.','next':'E11 repairs same owned task after nonauthor correctedUTC review; Root reviews only changed remedy/current dependency; no native quiet TRAIN6F.'},indent=2)+'\n',encoding='utf-8')
assert subprocess.check_output(['git','status','--porcelain'],cwd=R)==b''
p=R/'docs/HANDOFF.md'
old=p.read_bytes()
lines=old.decode('utf-8').splitlines()
ix=[i for i,x in enumerate(lines) if x.startswith('- **ROOT/E11 native pre-dispatch context CURRENT:')]
assert len(ix)==1
lines[ix[0]]='- **ROOT/E11 native pre-dispatch context CURRENT:** Sourcec0fa62e93 exact6 authored/frozen, statics6/source inverse/all222 anchors GREEN,28new+affected1UNRUN. Root integrated source review OPEN2 BEFORE native: new hot _private_dispatch_reader uses legacy blocking core_writer getter; current dependency also lacks already delivered bed637 metadata frame, so original clock estimate reaches long publication lock. E11 repairs same6file lease with original noIO generation custody +ordinary bed637 integration, actual realClock/heldWriter control and current input requalification; no runtime/reader/projection/staged edits or weaker Clock/native proof. ROOT_INTEGRATED_SOURCE_REVIEW_OPEN2.json retains c0fa original source/freeze. Closed7v2/12context/legacyv1/registry/Task/TX1 reviewed, full exact-cursor ABSENT/PAPER/Source/default/native acceptance OPEN. No Docker/native quietTRAIN6F.'
idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
lines.insert(idx+2,'ANSWER 2026-11-07 15:35 UTC TO CLAUDE/P6/E11: Root actual source review of ALGO sidecarbe66 CLOSED0_DATA_SIDECAR only (all3 product nodes/new9 controls read, original selector/effect once/order preserved); genuine FOLLOW_ENGINE_ORDER/child/Cover consumer remains required. E11 precontextc0fa integrated review OPEN2 before native: legacy core_writer I/O in new Core hot check and missing ALREADY DELIVERED short financial metadata dependencybed637; same owner repairs using original short generation seam and ordinary exact dependency, no duplicate metadata implementation or native rerun. Root reported-position correctedUTC9689 fix27UNRUN is with E11 nonauthor review. UID frozen physical/runtime owner packet requested to unblock actual disjoint PAPER clock. All work continues under explicit latest user no-stop/full5/6 decision, F full gate/rootDocker0 maintained.')
for i,x in enumerate(lines):
    if x.startswith('- ثُبّت عقد سياق القراءة الحقيقي قبل الإرسال لدى E11'):
        lines[i]='- مصدر سياق القراءة قبل الإرسال وصل للمراجعة؛ ظهرت ملاحظتان على انتظار الكاتب داخل حلقة التشغيل وعلى اعتماد قراءة الحالة المالية. التصحيحان في نفس الفرع قبل أي فحص فعلي؛ غياب الأوامر الكامل ما زال مفتوحًا.'
answers=R/'docs/spec/readme-answers.md'
aold=answers.read_bytes()
at=aold.decode('utf-8')
anchor='The user instructed: after finishing phases 5 and 6, continue phase 7 and every remaining phase until the final one; each phase must close completely.'
assert at.count(anchor)==1
addition=' Reaffirmed 2026-11-07: «كمل ولاعاد توقف لين تقفلهم» — continue the same coordinated work until full Phases 5/6 closure, not a bounded component handback; reuse existing evidence and keep all original acceptance/deployment/LIVE boundaries.'
assert addition not in at
at=at.replace(anchor,anchor+addition)
assert p.read_bytes()==old and answers.read_bytes()==aold
p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
answers.write_text(at,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','docs: record actual integration findings and continued closure priority'],['git','push','origin','main']]:
    subprocess.run(args,cwd=R,check=True)
print(ap)
print(cp)
