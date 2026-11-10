from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
raw_a = (B / 'current-coherent-6a24/affected-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw_a).hexdigest() == '13fc59740eb0aab7083b11ce4f91d11485273b336b7049972062b3cca3df437f'
a = json.loads(raw_a)
assert a['outcomes'] == {'failed': 3, 'passed': 7386, 'skipped': 1} and a['source_all2512_RAW_before_after_exact']
raw_review = (Q / 'RECON_QUALITY_COPY_INTEGRATED_SOURCE_REVIEW.json').read_bytes()
assert hashlib.sha256(raw_review).hexdigest() == 'b1af9b3f43ba728d09e7daaf4dff5ab7f9dfd598799c4b715e12af04d34d3156'
review = json.loads(raw_review)
assert review['status'] == 'OPEN1_SOURCE_ONLY' and len(review['findings']) == 1
pg = json.loads((Q / 'root-d90-pregate/RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['public2563_RAW_and2564metadata_before_after_exact'] and len(pg['actual_affected_paths']) == 207
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT/UID/E11/RECON: P6current63affectedA actualTERMINAL7386PASS3FAIL1approvedSI5skip/CLEAN/all2512RAWheld/2653.9s/archived8artifacts13fc5974, originalfullREDpreserved/no wholepromotion. B independentFIRSTleg alreadyRUNNING6a24 beforeAterminal, preserveit/nointerrupt. ThreeIDs: step4_state_name_pins, cleanexec_ownedpressure bothactualpost_serve hasNOsbox.db-wal/shm vsoldpin; definitions_only rejectsNEWROUTE_B_DATA_PINS AnnAssign. RootREADcurrentSBXdiffold8e→SI8: newserved_web_stores/_stop_run explicitlyclosePairing+Devices afterlisteners; oldside_listeners createdDeviceswithoutlifetimeclose. CurrentoriginalmeasurementtakespostnamesAFTER genuinegracefulexit0/reap, notlivefieldset; retain all status/FD/socket/exit/oracles. RootCLAIMS SAMEPR166authorW6a24 repairONLYRootControltypedconstantdeclaration +exactcurrentpostserveDATApins/necessarycompaniontests, no product/SBX/kernel/limits/timers/sourceoraclelogic changes; measurednative-tableAST companion pins mustmovewithactualtable, no blindrepin/oldKITpromotion, causalevidence beforeedit. EntireoldA RED7386+3 remains; onlyfailed/actuallyaffected changedcontrols next thenONEfinalfulltrainlater, not7386replay. Allcostlybuild/R8/KIT/operatorsteps HELD. QUALITYd90 actualDEFAULTPG0/207affected/public2563RAWheld93a8b3b6, butONEintegratedSourceIR OPEN1 b1af9b3f: newmetadatahelper omits existingfields binding/Code witness before originalrequire_class callsfields. Root RELEASES UID SAMEbranch preciseNEWtuple(fields,fields)+alias/Code donor0/refusal/restoration controls preservingold20/4productscope; nohelpersmove/framework/oldcodecchange/newwaiver/20dispatchyet. Scope ofdonor0 isNEWguardboundary; sharedoldcodec mutation isnotclaimedrepaired. PreserveSourceD90+PG/IR. E11existingS9 lease ABI refinement ACCEPTED afterRootreadoriginalRuntime._capture_system_execution andSYSTEMbinder: adddistinctSTATE operating_execution capture andSTATE-onlybind/current helpers, sameoriginalRetainedJob Event/Future/pool/threads/Writer; minoriginalhorizon, no newContextVar/pool/SYSTEMgrant. AlloriginalSYSTEMmethods/initialrestore unchanged, helperoriginalsbeforeworkerdispatch/failurestillgatesandretainsbarrier/cut/locks. NoService._start/receiver/midnightgrant. Full5/6OPEN; noClaudeinboxpoll.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
states = {
    'P6 SI9 authenticated initialization and recovery': 'Currentcoherent6a24 normalA COMPLETE7386P3F1approvedskip/CLEAN13fc5974; B independentcurrentrunning. Twofailedpostservepins retainoldSboxWAL afternewSI8properclose; thirdASTAnnAssign. RootSAMEPR166 precise3pathfixture/controlpin repairclaim, originalproduct/kernel/timers/FD/status/oraclesheld; actualNativeAST/tablecompanions qualified. No build/wholeacceptance; failed+actualaffected checks/ONEfinaltrain/newimage/R8/KIT/nativeRootroles/deploy/full6OPEN.',
    'P5 PRICE native target integration': 'QUALITYd90 currentDEFAULTPG0/207toolaffected/public2563RAWheld93a8b3b6; IR b1af9b3f OPEN1 missingfields witnessinNEWmetadatahelper. UIDsamebranch tuple+newalias/Codecontrols RELEASED, old20UNRUN/payloadsheld/nodispatchuntilsourcefixed. Actualprotectedrecorderread/crediterrorpreserved/d90guardd848; originalStorefirst/terminalstrictcopy/CAS/oldchecked2kindheld. No soleTCP/performance/phaseclaim.'
}
for title, state in states.items():
    prefix = '| ' + title + ' |'
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / UID quality / E11 recovery / win-naji | {state} |\n'
prefix = '- تجميع مصدر الخزنة اجتاز'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- فحص تجميع الخزنة الأول اكتمل:٧٬٣٨٦ نجاحًا و٣ إخفاقات وحالة تخطٍ معتمدة، مع ثبات المصدر. الجزء الثاني مستمر؛ البناء معلّق حتى تصحيح الإخفاقات والتحقق منها. اثنان يخصان أسماء ملفات بعد الإغلاق، والثالث شكل تصريح ثابت؛ لم تُقبل المرحلة بعد.\n'
prefix = '- إصلاح النسخ المتكرر صار'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
lines[hits[0]] = '- إصلاح النسخ المتكرر اجتاز الفحص السابق، والمراجعة كشفت حارسًا ناقصًا قبل تشغيل الحالات العشرين. التصحيح المحدد جارٍ؛ لا تحسن أداء مثبت ولا أمر تجريبي مقبول بعد. فحص التداول السابق محفوظ بفشله، وباقي إثبات الأمر والحفظ والاستعادة والتشغيل الكامل.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Preserve coherent gate failures and repair exact review and state pins'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('COHERENT_A_RED_QUALITY_OPEN1_AND_SCOPED_REPAIRS_RECORDED')
