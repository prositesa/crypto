from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); PIN='4e73a0d8e1f48d8c57d0f5fdc5645bc9afba0082'
Q=R/'.cache/external-components-20261107/current-phase56/ccxt'/PIN
matrix_path=Q/'NATIVE_PRODUCT_OPERATION_MATRIX.json'
matrix=json.loads(matrix_path.read_text(encoding='utf-8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert len(matrix['matrix'])==60 and len({(x['segment'],x['area']) for x in matrix['matrix']})==60
assert matrix['disposition']=='REFERENCE_ONLY' and all(x['state']=='OPEN' for x in matrix['readiness_debts'])
assert sha(Q/'STATIC_SOURCE_INVENTORY.json')==matrix['static_inventory_sha256']
assert sha(Q/'SOURCE_MANIFEST.json')==matrix['source_manifest_sha256']
assert sha(R/'.cache/p5-design/PLAN.md')==matrix['scope']['P5_sha256']
assert not subprocess.check_output(['git','status','--porcelain'],cwd=R).strip()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip()
assert head==matrix['native_head']

area_paths={
'instrument_identity':['src/trader_domain/venues.py','src/trader_domain/contract_family.py'],
'quantity_contract_size':['src/trader_domain/contract_family.py'],
'decimal_tick_lot_minimum_notional':[],
'account_position_margin_modes':['src/trader_domain/venue_models.py'],
'new_order':[], 'reduce_only_post_only':[], 'conditional_trailing_protection':[], 'cancel_amend':[],
'order_client_ids':['src/trader_domain/linear_write.py'],
'typed_errors':[], 'rate_budgets':['src/trader/adapters/base/write_lanes.py'],
'reconciliation_unknown_no_duplicate':['src/trader_domain/exec_machine.py']}
inv=json.loads((Q/'STATIC_SOURCE_INVENTORY.json').read_text(encoding='utf-8'))
anchors=[]
for row in matrix['matrix']:
    segment=row['segment']; area=row['area']
    venue='binance' if segment in ('USD_M','COIN_M') else {'BYBIT_LINEAR':'bybit','OKX_SWAP':'okx','KRAKEN_PF':'kraken'}[segment]
    paths=list(area_paths[area])
    if venue!='kraken':
        parser={'binance':'parse_instrument_risk','bybit':'parse_instruments','okx':'parse_instruments'}[venue]
        if area in ('instrument_identity','quantity_contract_size','decimal_tick_lot_minimum_notional'): paths.append(f'src/trader/adapters/{venue}/{parser}.py')
        if area in ('account_position_margin_modes','new_order','reduce_only_post_only','conditional_trailing_protection','cancel_amend','order_client_ids'):
            paths.extend([f'src/trader_domain/{venue}_write.py',f'src/trader/adapters/{venue}/trade_face.py',f'src/trader/adapters/{venue}/trade_endpoints.py'])
        if area=='typed_errors':paths.append('src/trader_domain/outcomes.py' if venue=='binance' else f'src/trader/adapters/{venue}/outcomes.py')
        if area=='rate_budgets':paths.append(f'src/trader/adapters/{venue}/trade_face.py' if venue=='binance' else 'src/trader/adapters/base/gate_face.py')
        if area=='reconciliation_unknown_no_duplicate':paths.append(f'src/trader/adapters/{venue}/recon_reads.py')
    else:
        paths.extend(['src/trader_domain/venues.py','src/trader_domain/contract_family.py'])
        if area=='typed_errors':paths.append('src/trader/adapters/kraken/outcomes.py')
        if area=='rate_budgets':paths.append('src/trader/adapters/kraken/budget.py')
    paths=list(dict.fromkeys(paths))
    assert all(p in inv['native'] and 'sha256' in inv['native'][p] for p in paths)
    anchors.append({'segment':segment,'area':area,'original_native_operation_sources':[{'path':p,'sha256':inv['native'][p]['sha256'],'node_manifest':'STATIC_SOURCE_INVENTORY.json/native/'+p} for p in paths],
    'scope':'Exact original committed operation sources, supplementing shared parser/context anchor in matrix. For KR incomplete operations, referenced domain is context ONLY; no native private implementation is claimed.'})
out=Q/'OPERATION_SOURCE_ANCHORS.json'; assert not out.exists()
out.write_text(json.dumps({'matrix_sha256':sha(matrix_path),'native_head':head,'anchors':anchors},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
check={'kind':'DOCUMENT_SOURCE_REFERENCE_QUALIFICATION_NOT_NATIVE_GATE','source_head':head,'matrix_rows':60,'distinct_segment_areas':60,'matrix_sha256':sha(matrix_path),'anchors_sha256':sha(out),'source_manifest_sha256':sha(Q/'SOURCE_MANIFEST.json'),'checks':'PASS: frozen source file hashes, exact AST expression differences, complete matrix uniqueness/areas, existing native selector ASTs, current P5 plan hash, all original-native acceptance debts OPEN; no source/runtime dependency change','runtime_tests':'NOT RUN; none newly required for source-reference document only, unchanged existing GREEN not replayed','phase5':'OPEN','phase6':'OPEN'}
(Q/'REFERENCE_DELIVERY_CHECKS.json').write_text(json.dumps(check,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

accept=R/'.cache/external-components-20261107/current-phase56/ACCEPTANCE.json'
v=json.loads(accept.read_text(encoding='utf-8'));v['status']='CURRENT56_NATIVE_ACCEPTANCE_OPEN; P5_PINNED_REFERENCE_COMPARISON_DELIVERED'
v['phase5'].update(disposition='REFERENCE_ONLY',reference_delivery='DELIVERED_STATIC_PINNED_SOURCE_AND60ROW_MATRIX',evidence=str(matrix_path),evidence_sha256=sha(matrix_path),actual_native_readiness='OPEN five existing-owner acceptance debts, not phase closure')
accept.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

p=R/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
marker='## Now (current entries only)\n\n';assert text.count(marker)==1
answer=f'ANSWER {stamp} TO CLAUDE/UID/E11/RECON: Root personally delivered new P5 CCXT pinned4e73a0d8/version4.5.92 MIT/source/dependency-metadata freeze +60 native-segment×operation rows, exactsource/node anchors and measured staticdifferences in .cache/external-components-20261107/current-phase56/ccxt/4e73a0d8e1f48d8c57d0f5fdc5645bc9afba0082/. Disposition REFERENCE_ONLY, private signer/transport NOT_SELECTED; no codecopy/install/runtime call. ActualOKX ctVal×ctMult versus unifiedctVal, defaultCCXTnumberfloat configurable, optionalOperationFailedretry withDEFAULT0, broadpostonly declarations cannot override native originalpolicy. Existing nativecontrols inventoried/notreplayed; actual Source/SYSTEM/PAPER/MV22/KR/drills/currentgates/deploy readiness remains5 named OPEN debts. P6OpenMausBot public exactsource acquisitionE11 inprogress, no addedClaude task; Root0TRAIN7. UID079cf2ac actualnative configurationloader source/current6statics/import32GREEN, new20+old77nativeUNRUN; ACTIVEactivation/physicalreceipt/consumer remainsOPEN. Source156aaf98729/b279 groupedcurrent+retired source58UNRUN/static4GREEN; originalPGRED10 preserved, SYSTEM/STREAMboot/child source debtsOPEN. Rule43 mirrored canonical12acc andauthor fixturecorrection sameaafcommit.\n'
text=text.replace(marker,marker+answer,1)
lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| Current Phase5/6 external-component qualification |'):
        lines[i]='| Current Phase5/6 external-component qualification | Root01a187fc CCXT / Root+E11 P6 OpenMausBot / existing MV-KR-FV feed owners | P5 CCXT pinned4e73a0d8/v4.5.92 MIT/source+dependency metadata and60segment×operation matrix DELIVERED_STATIC_REFERENCE_ONLY; exact originalnative operation anchors/expression differences and existingcontrol ASTs qualified, no package/private transport/codecopy. Five native readiness debts explicitlyOPEN, not P5 acceptance. P6 OMB exact5e3 public primary source acquisition/report E11 inprogress; OUR pin/capture/IMAGE/egress qualification separate. Cryptofeed consumed5/6 impact stillOPEN under existingfeedowners. Rootteam owns newadditions; Claude onlyexistingtrain/queue, no extra task. current-phase56/ACCEPTANCE.json authoritative checklistOPEN. |'
    elif line.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i]='| P5 E13/E17 native reconciliation runtime | Recon sameSource PR156 / Root coordination / win-naji | Actual carrier PR156aaf98729, productb27903ee: grouped SAMEoriginalCover lock/beforeCAS/orderedoriginaltuple refs/fullfinal current+ALLretired image/newgroup-v1 pending+outbox/actualpostCOMMITreceipt thenloopinstall-retire. Originalsinglev1 serializedfields/producer and full5 marker exact; Source guards causal debt unchanged. Total58UNRUN incl20realSQL/worker/group controls, current4staticsGREEN; inherited defaultPGd7fRED10 remains. Fixtureopaqueidentity donation measured/corrected withRule43 inaaf samecommit; originalalltestfunctionsASTexact. Full authenticatedrestore/census requiresknownfirstboot, current economic/risk/owner proof; STREAMNone never filledlater. QUERY11/absence6/originalclass replacementcausal nativeUNRUN; SYSTEM actualnativeasyncproducer awaitingoriginaldiagnostic, Source startup/effect/child next. Actual134order-machine remainsdbba parent, not156head. WholeSource/factory/currentgates/merge/5/6OPEN; Root0TRAIN7. |'
    elif line.startswith('| Native PAPER ACTIVE configuration and actual fee association |'):
        lines[i]='| Native PAPER ACTIVE configuration and actual fee association | UID same149 continuation / Root approved10source+4tests / win-naji | Actual079cf2ac sourcecheckpoint: SAMEoriginal Runtime startupworker invokes originalStorepaper constructorONCE, retains exactreturnedpaired link in closedregistry, actual Coregeneration before/after+fullaudit+ORIGINAL LOADED compilerONCE before originalrestore. Distinct newnative configcodec uses originalriskinputs/codecs and exactclockfloathex, no untaggedunion/derivedEWMAfloat/Memory/fakeGENESIS/newpool/Store.runtimeedit. Current6Ruff/format/strictmypy +actual import32GREEN; originalnodes held, native new20+frozen77UNRUN. Actual ACTIVEowner/issuedCFGwork/SAMEpaperFULL physicalreceipt/economic+policy+Coreorigins/Collector+StageA/nativeassociation INPROGRESS under released10source+4tests, not runtimecomplete. Everypolicyinstrument maker/taker mustmatch actualfeeprofile, mismatch unavailable. Freshreal economicGENESIS/S9/nativefactory/guard/prepared/fullmarket/currentgates/deploy/phaseOPEN. |'
text='\n'.join(lines)+'\n'
# Replace superseded Arabic checkpoints with one current summary; preserve original results in git and evidence.
start=text.index('## ملخص للمستخدم (Arabic summary for the user)\n\n')
end=text.index('## Closed phases',start)
summary='''## ملخص للمستخدم (Arabic summary for the user)

- ٥ و٦ ما زالتا مفتوحتين على الربط والتشغيل والقبول الكامل؛ لا نعد نجاح مكوّن إغلاقًا للمرحلة.
- كلاودي أنجز دمجTRAIN6F؛ النتيجة٥٠٬٣١٨ اختبارًا بكل جزء وتحقق الدمج الفعليPR154. الآن يملك فحصTRAIN7 لمجموعة أساس المرحلة٦، ومعه بقية دفعة الدمج التي سبق أن استلمها.
- كوديكس وفريقه يستلمون الإضافات الجديدة: مقارنةCCXT للمرحلة٥ صارت٦٠ خانة موثقة على نسخة ثابتة، واعتمدت كمرجع دون استبدال مسار الأوامر. تدقيق مراجعOpenMausBot المناسبة للمرحلة٦ مستمر، وأثرCryptofeed على المتطلبات الحالية محفوظ عند مالكي البيانات.
- PAPER: مصدر الساعة١٦ ضابطًا ومراجعة المصدر دون ملاحظات؛ اختباراته غير مشغلة. UID يكمّل التهيئة الفعلية والرسوم؛ محمّل الإعدادات مكتوب وفحوصه الساكنة ناجحة، والاعتماد الفعلي وربط المستهلك لم يكتملَا.
- المصالحة: Recon ربط حفظ صورة الحماية الحالية والمتقاعدة في العملية الأصلية ثم تثبيتها بعد الحفظ الفعلي؛٥٨ ضابطًا غير مشغلة. مصدر توقيت STREAM واستعادة SYSTEM وتفويض آثار الحماية ما زالت مفتوحة.
- قياس القراءة الأصلي كشف انتظار الكاتب داخل حلقة التشغيل؛ تصحيح المصدر ومراجعته اكتملَا، وفحص التصحيح باقٍ. تجهيز فحص SYSTEM صُحّح ورُوجع، وقياس السبب الأصلي نفسه لم يبدأ.
- Root يحافظ على صفر اختباراتDocker جديدة أثناء فحص كلاودي الحصري. فحوص الجهاز تُجرى في حاوية الاختبار الأصلية على الراوتر؛ النشر والخزنةSI9 والقبول النهائي باقية.
- المنتج على Linux في الراوتر؛ اللابتوب للتطوير والفحص والمزامنة. لا توجد أي خطوة لإطفائه. المراحل١–٤ مغلقة، ولم تُغلق أي مرحلة٥–٢٠ بالكامل بعد.

'''
text=text[:start]+summary+text[end:]
assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')

memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_lean-agent-use.md')
prior=memory.read_bytes();memo=prior.decode('utf-8')
addition='\nUser 2026-11-07: «ليش كل شي تكلف فيه كلاودي بزياده ؟». Balance actual work: do not route every new component or producer to Claude while he owns an integration train. Root owns its new substantial source/qualification work and uses existing team capacity with disjoint ownership. Withdraw a mistaken extra assignment explicitly in HANDOFF; do not let workload rebalancing silently drop current-phase scope. Reuse retained evidence.\n'
assert addition.strip() not in memo
assert memory.read_bytes()==prior;memory.write_text(memo+addition,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: deliver pinned CCXT phase 5 reference matrix and current owners'],['git','push','origin','main']]:subprocess.run(command,cwd=R,check=True)
print(json.dumps({'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip(),'matrix_sha256':sha(matrix_path),'reference_checks':str(Q/'REFERENCE_DELIVERY_CHECKS.json'),'phase_acceptance':'OPEN','memory':'existing lean-agent note updated; ignored mirror not claimed'}))
