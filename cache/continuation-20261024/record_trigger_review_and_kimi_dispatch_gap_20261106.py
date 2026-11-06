from pathlib import Path
import ast
import hashlib
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
B=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/functional-wait-rule-20261106'
Q=B/'peer-trigger-data-v1'
K=ROOT/'.cache/phase8-kimi-assignment-20261106'
sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)
def emit(p,v):
    assert not p.exists(),p
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

rp=Q/'SOURCE_READY.json'
assert sha(rp.read_bytes())=='a71d35cb9e58947ede16f860def8a16857e0c6aa4573115b55b3ddb35674ce26'
r=json.loads(rp.read_text(encoding='utf-8'))
old='5ae2eed5908f0fdf0c96d7694f31047813f2266f'
new='7ec07d45b24fea316722260db7d08e783cdb35cc'
test='tests/unit/adapters/test_gate_face_send_window.py'
ob,nb=(git('show',h+':'+test) for h in (old,new))
ot,nt=(ast.parse(b.decode('utf-8')) for b in (ob,nb))
dump=lambda x:ast.dump(x,include_attributes=False)
needle='document["leg"] = intent.leg + 1'
assert ob.decode('utf-8').count(needle)==2
assert dump(ast.parse(ob.decode('utf-8').replace(needle,'document["trigger_ref"] = intent.trigger_ref + ".next"')))==dump(nt)
assert [dump(x) for x in ast.walk(ot) if isinstance(x,ast.Assert)]==[dump(x) for x in ast.walk(nt) if isinstance(x,ast.Assert)]
assert not git('diff','--name-only',old,new,'--','src','deploy').strip()
v8=B/'peer-intent-data-v1/native-peer-driver-v8-intent-data'
v9=Path(r['driver']).parent
outer=(v8/'run_peer_checked.py').read_bytes()
for a,b in r['only_outer_rebinds'].items():
    assert a.encode() in outer
    outer=outer.replace(a.encode(),b.encode())
assert outer==(v9/'run_peer_checked.py').read_bytes() and sha(outer)==r['driver_sha256']
inner=(v8/'peer_inner.py').read_bytes().replace(sha(ob).encode(),sha(nb).encode())
assert inner==(v9/'peer_inner.py').read_bytes() and sha(inner)==r['inner_sha256']
review={
    'status':'CLOSED_SOURCE_AND_DRIVER_DELTA_ONLY_NATIVE_UNRUN',
    'reviewer':'Root01a187fc independent of P6 author','source':new,
    'prior_review_correction':'Root previous leg DATA semantic acceptance was wrong: field nonnegative is insufficient because new-trade ENTER requires leg0. Prior source5ae2/v8/review/raw33a9 remain preserved, semantic acceptance superseded. This is a reviewer mistake, not a product schema fault.',
    'full_contract':'Root read complete TradeIntent identity/action/shape methods and canonical IntentKey/id plus TriggerRef lexical contract. New DATA changes only trigger_ref to original+.next, keeping actual entry leg0 and all original financial/authority/instrument fields. Existing entry fixture trigger30 grows to35 within actual printableASCII<=128 contract.',
    'proof':'Only two assignments invert to exact whole module AST. All136 asserts, native probe/lifetimes/cleanup, product and budgets exact. Outer8 binding and inner single TEST_PIN inverse bytes exact.',
    'driver':str(v9/'run_peer_checked.py'),'driver_sha256':r['driver_sha256'],'inner_sha256':r['inner_sha256'],
    'release':'CLOSED_REPORT_GAP5 on exact full2149/ZIP660ea9e3. Previous internalACK has no qualified closed receipt. No repeated qualifiedGREEN, no phase/Guard/Core1001/Clock/factory acceptance.',
    'merge_ack':False,
}
review_path=Q/'INDEPENDENT_TRIGGER_DATA_DRIVER_REVIEW_ROOT.json'
emit(review_path,review)
emit(B/'peer-intent-data-v1/ROOT_SEMANTIC_ACCEPTANCE_SUPERSESSION.json',{'status':'SEMANTIC_ACCEPTANCE_SUPERSEDED_BY_ACTUAL_MODEL_FAILURE','prior_review':'INDEPENDENT_DATA_DRIVER_REVIEW_ROOT.json','actual_failure_raw':'33a9fd3cdada252ec56920820c527dc997d77f4ded47b7215ffb845c157689d8','current_review':str(review_path),'prior_bytes_preserved':True})
dispatch={
    'status':'ASSIGNED_APP_DELIVERY_AND_START_UNCONFIRMED',
    'assignment_main':'ea9f37bf8c1a9259c0ae64aa903eb8bda29df28c',
    'assignment':str(K/'ASSIGNMENT.md'),'app':'com.kimi.code.desktop',
    'existing_session':'session_bf64e024-0103-4fc4-8e5a-23450d8276af',
    'observed':'Own assignment text was observed in existing Message input2141; Send2148 attempts never yielded input clear, a posted user message, acknowledgment or tool progress. App page refresh then exposed only native window with no RootWebArea; close/reopen attempts did not restore usable content. No provider-limit cause inferred.',
    'delivered':False,'acknowledged':False,'source_started_verified':False,
    'no_transcript_or_screenshot_saved':True,'no_credentials_or_account_switch_or_purchase_or_install_or_schedule':True,
    'next':'Restore usable existing Kimi app/session, inspect current input/history before any resend to avoid duplication, submit stored exact assignment and verify acknowledgment plus real task claim/tool progress. Root/Claude continue5/6 meanwhile.',
}
emit(K/'APP_DISPATCH_UNCONFIRMED.json',dispatch)
driver_review_path=ROOT/'.cache/p6-full-closure/p6-safebox-vault-production-binding-20261105/private-source-transition-20261106/driver-proposal-v1/ROOT_MECHANISM_REVIEW_OPEN.json'
emit(driver_review_path,{'status':'OPEN_EXECUTION_DISABLED','source_driver_sha256':'b1436c0e0dfb1b8c7278445c88857c7bb817be8ce570be175c4265cee23e5831','reviewer':'Root01a187fc','findings':['Pin final real source READY/FREEZE and exact Git/ZIP/physical set; reject extra/symlink/hardlink inputs, distinguish HEAD annotation from real repository.','Post-source/image/own-container checks must each run independently even if a preceding check or native run raises; retain original failure.','Enforce exact closed helper marker key set, not get() subset.','Load captured hashed original gate bytes, avoiding reopened path/stale pyc; restore module binding.'],'disposition':'Author owns coherent final driver correction/rebind; fixed3 closed cases/180/4g/6slots/anonymousdata/offline otherwise within existing scope. No execution release.'})

helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=git('rev-parse','HEAD').decode('utf-8').strip()
main=helper['update'](ROOT,head,'docs: correct peer semantic review and preserve unconfirmed Kimi dispatch',[
    ('- **P5 native E2 persisted order machine CURRENT','- **P5 native E2 persisted order machine CURRENT (Root01a187fc / P6 successor / win-naji; PR134 DRAFT):** Actual v8 source5ae2 remains RED raw33a9fd3c: ENTER requires leg0. Root explicitly withdraws its previous leg DATA semantic acceptance, which missed the full action constraint; source/schema/product did not change to pass. Original setup4774 and forbidden-field e791 failures stay preserved. Current source7ec07d45b changes only both second-intent trigger references using the actual printable canonical identity input; original leg0, all136 assertions, financial/authority/instrument fields, budgets and product bytes remain exact. Full TradeIntent/action/identity/shape/lexical contract is now reviewed. Root independent current-source/v9 eight-pin and inner literal review is CLOSED; coherent CLOSED_REPORT_GAP5 is released on full2149/ZIP660ea9e3, driver13cb9853/inner38954005. No qualified old ACK/group receipt is invented. Evidence: peer-trigger-data-v1/INDEPENDENT_TRIGGER_DATA_DRIVER_REVIEW_ROOT.json and prior ROOT_SEMANTIC_ACCEPTANCE_SUPERSESSION.json. Full production inputs/factory/Clock/SYSTEMALGO, acceptance gates, verified main merge/deployment/full5/6 remain open.'),
    ('| P5 native E2 persisted order machine |','| P5 native E2 persisted order machine | Root01a187fc / P6 successor / win-naji; PR134 DRAFT | Prior leg DATA semantic review explicitly withdrawn after actualRED33a9. Current7ec0 trigger DATA/v9 delta reviewed; closed-report-gap5 released, all136 asserts/product fixed. Factory/full acceptance open. |'),
    ('- **Phase 8 continuation CURRENT','- **Phase 8 continuation CURRENT (Kimi Code, existing CRYPTO session_bf64e024 / win-naji; Root dispatch coordinator): ASSIGNED, APP DELIVERY AND START UNCONFIRMED.** New user7-9 parallel instruction and Phase8 Gemini assignment are committed in ea9f37bf8/readme-answers. Existing PR53/codex/p8-gemini-provider e337e85d5, first921 fullgate A41100/B41100, B53/ARM51/review and all source/evidence remain preserved. Root observed own assignment in the existing app input but Send attempts did not produce a cleared input, posted message, acknowledgment or task progress. The page then exposed no usable conversation after refresh; close/reopen attempts have not restored it. Do not infer provider quota or count this as active work. No credentials/account/install/purchase/schedule or laptop power act occurred, and no transcript/screenshots were saved. Exact assignment and next step are in .cache/phase8-kimi-assignment-20261106/ASSIGNMENT.md and APP_DISPATCH_UNCONFIRMED.json: restore existing session, inspect for any late delivery before resending, verify actual claim and tool progress. Kimi owns only the reserved independent Gemini goal/follow-up; Root and Claude continue5/6. Shared runner/Root/vault/Bybit leases and full acceptance gates remain unchanged.'),
    ('| Phase 8 Gemini provider continuation |','| Phase 8 Gemini provider continuation | Kimi Code / existing session_bf64e024 / win-naji; Root dispatch coordinator | ASSIGNED; app delivery/ACK/start UNCONFIRMED. Concrete PR53/Gemini packet saved, all41100 each/B53/ARM51 evidence preserved. Recover usable existing session, check late delivery, then verify actual task start. No claimed progress from prepared input. |'),
],'- ROOT خصّصت لكيمي المرحلة٨ وسجّلت التكليف، لكن وصوله وبدءه لم يتأكدا بسبب واجهة الجلسة. فريق٥ و٦ مستمر؛ تصحيح بيانات اختبار الأوامر السابق سُجّل كإخفاق، والتصحيح الموافق للعقد تحت الفحص.',cleanup_root_summaries=True)
emit(Q/'ROOT_TRIGGER_REVIEW_RECORD.json',{'main':main,'source_review_sha256':sha(review_path.read_bytes()),'kimi_status':dispatch['status']})
print(json.dumps({'main':main,'review':review['status'],'kimi':dispatch['status']},indent=2))
