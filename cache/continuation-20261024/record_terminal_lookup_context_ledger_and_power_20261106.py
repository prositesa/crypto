from pathlib import Path
import json
import re
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
head=api['checked'](R,'git','rev-parse','HEAD');assert not api['checked'](R,'git','status','--porcelain')
hpath=R/'docs/HANDOFF.md';apath=R/'docs/spec/readme-answers.md'
oldh=hpath.read_bytes();olda=apath.read_bytes();lines=oldh.decode('utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
status=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
status,n=re.subn(r'FIRSTnewordinary53functionscopes/literal120cases\(AST26b1\).*?Root29explicitFS cases separateUNRUN\.',
 'FIRSTactualnew120 oncommitted7b556/2309/ZIP24f9353 TERMINAL RED112PASS8FAIL/log4bfada138ca449e5b6dcd44a076fede13f297fc9023ac62bbf1fe022bd83ffe9; allsource/ZIP/imageheld. Core7 failBEFOREtarget:2 RPCstatusownerbind aftersessionconnect;5 MODEL_REQUIRED duringfixtureproviderenable. E11 CLAIMED3WHOLEfixtures current_rpc/test_admin/test_admin_accounts ONLY, publicsameownerlifecycle+existingmodel_base DATA, preserveproduction/guards/alloldtests/asserts. UID1 badnegativeDATAequalsactual4*64claim, codecacceptancecorrect: p6 CLAIMED WHOLEtest_account_execution ONLY precisebadliteral→8*64, keeprefusalassert/production/otherDATA. Rootnonauthorreviews thenFAILED8only, no112replay. Root29explicitFS cases separateUNRUN.',status)
assert n==1
status += ' User2026-11-06 explicitlyNOlaptopshutdown; architectureindependence meansrouterhostsproduct, no laptop power action or physicalshutdown test authorized.'
image=(
 'ACTUAL officialcontextCLI -I -B qualifiedexit0 fromimmutable7b556/2309/sourceinventory19f4/ZIP24f9353 withEXACTretained4ARMwheels/lock354351; receipt40cb824df711dda8d88005efb4a474186d0f63d6be8dd1ebe7fd61ba8f4573d6. '
 'Output .cache/p6-full-closure/image-context-v1/actual-arm-context-7b556-metadata32 exact26files(20router+lock+4wheels+contextmanifest), source/wheels/ZIP/inventorybeforeAFTERheld. Claude31 reuseactualtypedcontext and26hashes; no download/rebuild/reinstall or old4ARMtestreplay. '
 'R1exit2/0f971 andR2exit2/7b6f90 retained; R1generatedpyc additionalsourceviolation, notsoleprovenexception. Rootnative-preparation hardlinks madeall2309sourcesnlink2, actualbuildercorrectlyrequires1 (guardproof23b71); orchestrationnotproductionbug. OnlyourA links privatelycopied/atomicallyreplaced; Factualsource restoredexact2309/nlink1; stops24ee/b596 retained, nativeA2309tracked+2officialgatereceipts kept, no unrelatedcleanup/guardwaiver. '
 'Prior imageaudit600528 wrongdirtysourceheader keptUNQUALIFIED; aa94+9bdfa bindall19 pinsexact7b556. Docker8281/buildere945 alreadydeliver20/26; actualchecker7source/8bakedidentity gaps remainClaude31 exclusiveSOURCE_STACKING_RELEASED303493/reack5b986cf. Claude29probe/rootpolicy/wholeimagecontext untouched. '
 'ThisisCONTEXTgenerationONLY, NOTimagebuild/install/nativeARMfactory/CoreUID/Rootclock/mounts/CLI/release/deploy/fullP6 acceptance. NoLaptopPowerAction.')
ledger=(
 'FULL-R2 actualfrozen0a7a9ae59934d2be5e384f1c70e8f005c1b6f3e3/2061ZIP6722 terminalINFRAexit3/log728389066b433ca7d6c824fa3c5486a09b8e2a9527007f63f1e518cf0b0b6083, allsourceheld. '
 'ToolsGREEN exactall6exits0; A48075PASS1FAIL+ONEdocumentedSI5targetskip: test_dispatch_runtime::test_all_seven_native_verbs_handoff_only_after_actual_tx2[MARGIN_TYPE] DB_WRITE_FAILED fingerprint17c43ab4; nativecauseUNKNOWN. '
 'B timedoutandkilled, no terminaljudgement/count orwholeGREEN. Rawsummary.headunknown caveat retained withexternalexact-sourcebinding, originalR1cb1REDff7 andCP3UNKNOWN preserved. '
 'SinglewriterROobserver fixture097a/7b5 43EACH+7mutants andcurrentaffected1443EACH6ac/15cf validboundedreused, no replay. '
 'NEXT exact-source passiveoriginalStorefailure/writerlifecycle diagnosis beforeanyrepair/scopeddiagnostic; no budgetincrease/assertdrop/environmentcauseinference/unchangedfullretry. '
 'SI9root.sock-only STUCK/UNRESTORED/init/genesis-vault binding/currentmainqualification/integratedreview/verifiedmerge/fullP6OPEN.')
repls=[
 (prefix,prefix+' (Root01a187fc / E11 Core7 / p6 UID1 / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11 Core3WHOLEfixtures / p6 UID1WHOLEfixture / win-naji | '+status+' |'),
 ('- **P6 Root account-operator IMAGE context CLAIM','- **P6 Root account-operator IMAGE context CLAIM (Root01a187fc / UID artifact build / win-naji):** '+image),
 ('| P6 Root account-operator IMAGE context |','| P6 Root account-operator IMAGE context | Root01a187fc / UID artifact build / win-naji | '+image+' |'),
 ('- **P6 existing ledger startup precondition CURRENT','- **P6 existing ledger startup precondition CURRENT (Root01a187fc / win-naji; PR106DRAFT):** '+ledger),
 ('| P6 existing ledger startup precondition |','| P6 existing ledger startup precondition | Root01a187fc / win-naji; PR106DRAFT | '+ledger+' |')]
for pfx,val in repls:
 ids=[i for i,x in enumerate(lines) if x.startswith(pfx)];assert len(ids)==1,(pfx,ids);lines[ids[0]]=val
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT الفحص الجديد112 نجاحًا و8 إخفاقات في تهيئة بيانات الحالات؛ أُسندت4 ملفات اختبار فقط لإصلاحها ثم إعادة الثماني وحدها. نجح توليد سياق الصورة26 ملفًا بالحزمARM الأصلية بعد إصلاح عزل نسخة التحضير؛ هذا لا يعني بناء الصورة أو نشرها. بوابة PR106 انتهت دون قبول: إخفاق في الساقA وتوقفB بالمهلة. اللابتوب لن يُطفأ؛ استقلال تشغيل الراوتر مطلب معماري فقط.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
decision='\n\n## 2026-11-06 — توضيح تشغيل الراوتر واللابتوب\n\nالمستخدم: «لاتطفي اللابتوب» ثم أكد استمرار العمل. لا يطفئ المساعد اللابتوب ولا ينفذ اختبارًا بإطفائه. المقصود باستقلال المنتج أن خادمه وحاوياته تعمل على الراوتر ولا تعتمد على اللابتوب كخادم؛ التحقق من ذلك لا يفوض أي تغيير في طاقة جهاز المستخدم. يستمر العمل على إغلاق المرحلتين٥ و٦ بالتوزيع القائم مع كلاودي، دون إعادة العمل المنتهي.\n'
assert '## 2026-11-06 — توضيح تشغيل الراوتر واللابتوب' not in olda.decode('utf-8')
assert hpath.read_bytes()==oldh and apath.read_bytes()==olda and api['checked'](R,'git','rev-parse','HEAD')==head
hpath.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
apath.write_bytes(olda.rstrip()+decision.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=R,check=True)
subprocess.run(['git','add','docs/HANDOFF.md','docs/spec/readme-answers.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','docs: preserve terminal native results and clarify laptop power boundary'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
newhead=api['checked'](R,'git','rev-parse','HEAD');assert api['checked'](R,'git','ls-remote','origin','refs/heads/main').split()[0]==newhead
(P/'TERMINAL112_8_CONTEXT26_LEDGER_INFRA_AND_POWER_CLAIM.json').write_text(json.dumps(
 {'main':newhead,'Core7_author':'E11 only3WHOLEfixtures','UID1_author':'p6 only1WHOLEfixture',
  'no_laptop_shutdown':True,'source_code_changed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':newhead,'claims_published':True}),flush=True)
