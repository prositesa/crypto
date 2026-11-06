from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next'
q.mkdir(exist_ok=True)
f=q/'PARALLEL_E17_PRODUCER_CLAIM_20261107.json'
assert not f.exists()
base='dbba81ffb98012c13cbf4c971773b0a7ee49366d'
claim={
 'status':'ROOT_CLAIMED_TWO_DISJOINT_PRODUCERS_OF_SAME_UNFINISHED_E17_BEFORE_SOURCE',
 'owner':'Root01a187fc coordination / P6 reconciliation author / UID restored-input author / win-naji',
 'canonical':'C:/Users/NSDAA/CRYPTO; existing shared cache and Claude memory only',
 'preserved':'PR134 is clean at dbba81ff. Product41799/frozen source and every RED/verification receipt are retained. These parallel task branches are temporary review copies, not new projects/memories.',
 'effective_plan':{'P5':'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d','scope':'P5 O16/E13/E17, M65-66 and later multi-venue amendments. AM5 keeps private exchange writes exclusively in SafeBox; Q-SI3-A3 interim Core vault custody is not a Core write permission. Linux/router production only.'},
 'preflight':'recon-adoption-consumer-preflight/PREFLIGHT.json 5cbcea164698cb42eea6a75a99049975da02afd2ddb848e90f21cc11050383ed plus retained runtime-composition-next source/ABI evidence. Do not repeat completed absence searches.',
 'shared_goal':'Actually compose restored native execution and reconciliation in production_ports/startup/reconnect. Real signed reads, same Store/Clock, audited native adoption and two complete stable reads precede unfreeze. No unused factory or caller-provided readiness/approval DTO can count as delivery.',
 'reconciliation_task':{
  'assistant':'P6 author','branch':'codex/p5-native-reconciliation-runtime','worktree':str(R/'.claude/worktrees/p5-native-reconciliation-runtime'),'base':base,
  'files':['NEW src/trader/sys/service/recon_runtime.py','NEW src/trader/store/repos/recon_runtime.py','src/trader/recon/recon.py','src/trader/sys/service/oms_runtime.py','src/trader/sys/service/oms_publication.py','src/trader/execution/oms.py','src/trader/store/repos/order_machine.py','NEW tests/unit/service/test_native_recon_adoption.py','tests/unit/recon/test_recon_fakebinance.py','tests/unit/adapters/test_gate_face_send_window.py'],
  'contract':'Implement the full actual LocalStateSource obligations (orders, positions/trades/algos/quarantines/surviving intents), real audited Store adoption and owned pass receipts. Consume actual Recon captures; retain holds across first/missing/overlapping/changed/late/failed reads; no ACK shortcut or sign-cell clearing. Expose lifecycle API to the restored-input/app owner and integrate its actual startup consumer before accepting the goal.',
  'forbidden_edits':['app.py','runtime_inputs.py','execution_bootstrap.py','Claude registry/two_leg/campaign files','Root/vault/supervisor/Linux Gate files']},
 'restored_inputs_task':{
  'assistant':'UID author','branch':'codex/p5-live-runtime-inputs','worktree':str(R/'.claude/worktrees/p5-live-runtime-inputs'),'base':base,
  'files':['NEW src/trader/sys/service/runtime_inputs.py','src/trader/sys/service/app.py','NEW src/trader/sys/service/execution_bootstrap.py','NEW tests/unit/service/test_runtime_inputs.py','NEW tests/unit/service/test_production_execution_inputs.py'],
  'contract':'Supply the actual service-owned restored Risk/intake/PlanInputs/market/order source and production default ExecutionFactory. Bind the same live Store/Clock/settings/read/account generations, actual Guard/Sbox read faces and existing human budgets. Start required real market/recon producers before entry exposure; quiesce/revoke before restart/close. Default production_ports must invoke it. Missing genuine pin/slot/auth/clock/read prerequisites stay unavailable, never default healthy. Do not duplicate retained producers or hard-code Binance as full multi-venue completion.',
  'forbidden_edits':['recon_runtime.py','oms_runtime.py','oms_publication.py','execution/oms.py','store/repos/order_machine.py','Claude registry/two_leg/campaign files','Root/vault/supervisor/Linux Gate files']},
 'dependency_ownership':{
  'MV21':'Claude owns actual registry. Committed producer0d453ce3d21a3101745939257328fcc966384979 is now available; the old absence search is historical. Read/consume its real API, never duplicate or edit it. Development ordinary merge of this exact dependency is allowed with acceptance explicitly held; only HANDOFF conflicts may be resolved without new disposition.',
  'PR98':'Reuse actual GateTimeouts producer0fa1a037. Claude owns PR95-vs-98 configuration resolution on claude/*; do not reimplement or resolve his eight leased files. Record the required released resolved head before expensive acceptance.',
  'app':'UID owns app/startup during this work. Claude already deferred MV21 service wiring until Root E17 integration. P6 calls its own recon lifecycle through the agreed API; no concurrent app edits.',
  'SI9':'Root/E11 own native pin/state/slot/import/startup producers. Reuse existing real interfaces. Do not invent Root APIs, keys, authority, new vault format or opaque ready flags.'},
 'workflow':'Verify clean preserved base, then create only the named temporary task branch/worktree. Publish the claim/HANDOFF pointer there before source. Agree one concrete constructor/lifecycle ABI directly between P6 and UID first, then code disjoint files in parallel. Commit small with current readable HANDOFF. Any genuinely necessary extra file needs a precise unclaimed lease recorded before edit; no numeric source cap or artificial slicing. Do not take active foreign files.',
 'checks':'Functional DB tests use shared30000 helper; product/read/deadline budgets and deterministic timeout subjects unchanged. AST selectors/reserved request check before native. H1-H5 effects in same delivery. Real clock/production-sized read controls. One later integrated review; no per-slice blocking reviews. Source freeze/current dependency qualification/authoritative gates before merge. Native target tests use official .3 runner only; no product/LIVE/paid/sign-in/RouterOS/power actions.',
 'acceptance':'Both source goals and actual consumer integration must close before E17/unknown adoption acceptance; bounded code/focused passes are not full5/6. Old peer RED remains RED until genuine operational path is exercised.',
 'phase_accepted':False,
}
f.write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
spec=importlib.util.spec_from_file_location('terminal',R/'.cache/continuation-20261024/record_terminal_20261105.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,encoding='utf-8').strip()
doc=R/'docs/HANDOFF.md'; lines=doc.read_text(encoding='utf-8').splitlines()
oldnow=next(x for x in lines if x.startswith('- **P5 native E2 persisted order machine CURRENT'))
oldrow=next(x for x in lines if x.startswith('| P5 native E2 persisted order machine |'))
assert not any(x.startswith('- **P5 E17 restored execution inputs CURRENT') for x in lines)
newnow=(oldnow+'\n\n'
 '- **P5 E13/E17 native reconciliation runtime CURRENT (Root01a187fc / P6 author / win-naji):** The actual adoption consumer is missing; the real Recon pass and stable-read model already exist. Root claims codex/p5-native-reconciliation-runtime from preserved PR134 dbba81ff. P6 owns the native LocalStateSource/adoption/lifecycle files; UID owns app and restored inputs. The shared exact lease is PARALLEL_E17_PRODUCER_CLAIM_20261107.json in the existing runtime-composition-next cache. Implement real Store publication and full local-state obligations, not an ACK-only shortcut. Agree the lifecycle ABI with UID, then author in the named temporary worktree. Old native peer RED remains open until the genuine path is exercised.\n\n'
 '- **P5 E17 restored execution inputs CURRENT (Root01a187fc / UID author / win-naji):** Root claims codex/p5-live-runtime-inputs from the same preserved PR134 base. UID owns runtime_inputs.py, execution_bootstrap.py, app.py and new whole tests. Build the actual default production execution input owner and bind real market/account/recon sources to the same Store and Clock. Consume Claude MV21 registry0d453 and the retained PR98 budget producer; do not duplicate them or touch their files. Claude owns the PR95/98 config resolution. Missing genuine native authority stays unavailable. This is the same unfinished E17 continuation with disjoint files, not a new project or memory. Full input/consumer/source gates and integrated acceptance remain open.')
newrows=(oldrow+'\n'
 '| P5 E13/E17 native reconciliation runtime | Root01a187fc / P6 author / win-naji | Claimed actual native LocalStateSource/adoption and recon lifecycle on a temporary task branch. Must integrate with the real startup consumer; no ACK shortcut or phase acceptance. |\n'
 '| P5 E17 restored execution inputs | Root01a187fc / UID author / win-naji | Claimed actual production input owner/default factory and app startup. Existing registry/budget producers are reused; source and operational acceptance are open. |')
coord=next(x for x in lines if x.startswith('- **ROOT to Claude85437152 coordination CURRENT'))
coord+=' Root has now claimed two disjoint E17 producers: UID owns app.py/runtime input/default factory; P6 owns native reconciliation/adoption. The actual MV21 producer0d453 will be consumed unchanged. Claude should publish the resolved PR98 dependency head when ready; Root does not edit those leased config files.'
m.update(R,head,'docs: claim real execution input and reconciliation producers in parallel',[
 ('- **P5 native E2 persisted order machine CURRENT',newnow),
 ('| P5 native E2 persisted order machine |',newrows),
 ('- **ROOT to Claude85437152 coordination CURRENT',coord),
],'- ROOT ربط استعادة الطلبات بالخدمة ناقص فعليًا؛ وزّعت استكماله مع مدخلات التشغيل على مهمتين بملفات منفصلة. نستخدم سجل المنصات الذي بناه كلاودي، وتبقى النتيجة القديمة فاشلة حتى يعمل المسار الفعلي كاملًا.',cleanup_root_summaries=True)
print('CLAIM_SHA256',hashlib.sha256(f.read_bytes()).hexdigest())
