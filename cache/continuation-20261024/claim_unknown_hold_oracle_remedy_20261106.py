from pathlib import Path
import json
import hashlib
import importlib.util
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106'
f=q/'UNKNOWN_HOLD_CONTRACT_REMEDY_CLAIM.json'
assert not f.exists()
body={
 'status':'ROOT_CLAIMED_CONTRACT_CORRECT_FIXTURE_ORACLE_REMEDY_BEFORE_EDITS',
 'owner':'P6 author / Root oracle disposition / UID same integrated review / win-naji',
 'branch':'codex/p5-native-order-machine / PR134',
 'base_source':'1f35cda8a4ecdd81943141e9da17eb79f711cd4f',
 'source_file':'tests/unit/adapters/test_gate_face_send_window.py',
 'effective_scope':'Existing native unknown_hold case only; original four other cases and every genuine E2/native/financial/timer/cleanup obligation remain. No product/budget/authority change.',
 'evidence':'Actual monitor6ea62256 increasing-view ValueError plus _increase_view blocks_new_increases guard; native DISPATCH preserves coveragepending reservations. A second NEW LIVE approval after A dispatch cannot be required legitimately. Earlier B approval would be stale at nativeTX1; do not borrow it.',
 'historical_supersession':'Preserve exact old136 AST/assertion map and all raw failures. Explicitly replace impossible B approval/B native TX1/second B SENT expectations, not a silent 136-held assertion or original closed5 acceptance claim.',
 'required_oracles':[
  'Keep actual A Root->nativeUID peer, UNKNOWN same sign cell/time, rollback and financial snapshots. No ManualClock/DTO/paid/write production authority expansion.',
  'B remains parsed valid DATA only. Actual RiskGate must REJECT with current CALC_FAILURE and no approval; no B dispatch/machine/new sign request, no retained B grant or favorable financial facts.',
  'Actual writer remains healthy and autocommit; A retained quantities, coverage pending and financial facts stay unchanged across B refusal.',
  'Keep genuine QUERY NEW evidence for A to actual ACKED; use actual owner._order/native read to retire only persisted sign data. Do not manually clear gate/sign/coverage state.',
  'Reclaim same actual A through original claim_sent_async must returnFalse and leave no resend/new signature/horizon extension; ledger coverage remains held and no B grant after ACKED.',
  'All four other case ASTs, Root/UID/native signature identity, timing and whole finally/socket/process cleanup stay exact; map changed unknown case assertions to strict replacement oracles.'
 ],
 'next':'Author coherent fixture + explicit old-to-new oracle map, meaningful static checks and freeze; same UID integrated delta review then Root exact source/driver native disposition. NO automatic native run or extra diagnostic.',
 'native_authorized':False,
 'phase_accepted':False,
}
f.write_text(json.dumps(body,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
current=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
state=('Actual monitored failure6ea62256 and source contract establish the fixture asks for a forbidden second new approval after A native DISPATCH retains coverage pending. '
       'Product guard is retained. Root now claims a contract-correct unknown_hold-only fixture remedy in UNKNOWN_HOLD_CONTRACT_REMEDY_CLAIM.json before edits: '
       'B actual RiskGate refusal/noapproval/no B row/sign/grant, A UNKNOWN retained sign/time/financial state, real QUERY NEW->ACKED, genuine owner read retires persisted DATA only, same A claimFalse/no resend with coverage stillheld. '
       'Impossible Bapproval/Btx1/BnewSENT assertions explicitly superseded and mapped, original136/failures preserved historically; no false all136-held or original closed5 acceptance. '
       'Four other cases/product/budgets/authority/cleanup held. P6 authors+freezes; same UID delta review and exact Root native disposition required, no automatic run. '
       'Production composition/factory/Clock/SYSTEMALGO/currentgates/mainmerge/deploy/full5/6 remain open.')
m.update(R,current,'docs: claim contract-correct unknown-hold fixture remedy',[ 
 ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT):** '+state),
 ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / P6 author / UID reviewer / win-naji; PR134 DRAFT | '+state+' |'),
],'- ROOT بدأ تصحيح حالة الفحص التي كانت تتوقع موافقة مخالفة لمنع التغطية المعلّقة؛ البديل يثبت الرفض وبقاء الحجز وعدم إعادة الإرسال. إصلاح المنتج لا يخفف المخاطر، والمراجعة ثم الفحص الفعلي ما زالا مطلوبين.',cleanup_root_summaries=True)
print('CLAIM_SHA256',hashlib.sha256(f.read_bytes()).hexdigest())
