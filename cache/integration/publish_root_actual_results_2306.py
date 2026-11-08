from pathlib import Path
import datetime
import json
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
assert not subprocess.check_output(['git','status','--porcelain'],cwd=R).decode().strip()
p=R/'docs/HANDOFF.md';prior=p.read_bytes();hf=prior.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert hf.count(marker)==1
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT: Actual results, no wholephaseACK: PR136 a2a542c5199de14817a23c66b44c251c95f80b7f defaultPGGREEN188, original5module run382PASS/3staleoraclesRED retained; repaired3 exactexpectedsource/COPY/doc literals now native3PASS clean, reuseunchanged382. Newtemplate source review E11 CLOSED0 93024580. Remaining inherited142 native IDs are beingqualified/run onactual136carrier, notreadyforTrain7yet; ControlFallback production500ms/16MiB STOP issue remainsOPEN underRoot/E11. Source156 exact71bf pair nowactualpositivePASS thenintendedcrossFULLRED (source32/M1=33/chain35/M2=36), clean; Rootreleased preciseintervaljoin toRecon, no debtclear. PAPER149 fixed2measuredowner/optionalcfg defects exact4a1b, Rootnonauthorfixed-deltaCLOSED0, nativepair running0c7c; originalactivation500ms unresolved, diagnosticprofile overhead notacceptedperformance. SYSTEM157 originalproduct0d source reviewE11CLOSED0; oldPG wholeidentityUNQUALIFIED retained but exactHF-onlycarrier/staticcodeinputs independentlyqualified. Actualnativead51 stoppedRED at unheldbaseline8s observation timeout beforeheldsubject; sixnew+H1-H5 UNC0LLECTED. E11 owns onefunctionaltestsettings call toexisting registered30shelper, actual2sCorewatchdog/20k/foreign/finance/Writerbudget unchanged; production8s throughput notqualified. Hummingbot P5 report917ce5 independentRootreference reviewCLOSED0:14concrete comparisons/5rejectedalternatives,103nodes/26files+49testbodies hashed, no native/run/adoption. Currentcomponentchecklist updated; NautilusP5 obligation stillOPEN. Claude owns static5/PR124/Train8 and sendsactualreceipts; no duplicate source leases. All5/6integration/nativeARM/wholegates/deployment/finalacceptance remainOPEN.\n'
hf=hf.replace(marker,marker+entry,1)
rows={
'P5 Hummingbot initial reference and gap qualification': '| P5 Hummingbot initial reference and gap qualification | E11 author / Root nonauthor disposition CLOSED0 | Pinned9af100d/v2.17.0 Apache2;14 useful comparisons+5rejected alternatives. Root independently qualified26files/103wholeASTnodes/49namedbodies (41native+8upstream), consumed control/design decisions and report917ce5; INDEPENDENT_ROOT_REFERENCE_REVIEW.json CLOSED0_REFERENCE_DISPOSITION_ONLY. No native run/runtimeadoption. Currentphase checklist records bounded reference obligation delivered/reviewed; existing native/default/ARM/deploy debts and NautilusP5 remainOPEN. |',
'TRAIN7 PR136 container context union repair': '| TRAIN7 PR136 container context union repair | Root01a187fc / UID native qualification / SAME136 | Actuala2a542c51 currentPGGREEN188; prior0520 five-module native382PASS/3FAIL retained. Exact3 stale dependent oracles fixed, native ROOT136-ORACLES-a2a5 now3PASS clean. Product/template/filters/legacy unchanged; E11 template source reviewCLOSED0. Reuse385 bounded passes, original142 remainingfailed native scope underway onactualcarrier. Fullaffected/nativeARM/integratedtrain/build/deploy OPEN; notTRAIN7ready. |',
'Native Source child sameFULL interval causal qualification': '| Native Source child sameFULL interval causal qualification | Recon author / Root fixed-delta reviewer | Actual71bf pair clean: sameFULLpositive1PASS thencrossFULL1FAIL intended ORIGINAL_CROSS_FULL_CHAIN_REPLAY_ACCEPTED (S32/M1=33/C34/D35/M2=36). Previoussetup/APIRED retained separately. PreciseboundedfirstFULL intervaljoin released toRecon; all87tests/originalsingle/group/FULL5/financialcustody unchanged. Fix/nativeafter/full/defaultstartup remainOPEN; noFOLLOW/terminaldebt clearing. |',
'Native SYSTEM startup recovery diagnostic preparation': '| Native SYSTEM startup recovery diagnostic preparation | Recon product author / E11 fixture successor / Root | Actual019 originalheldWriter causes established. Product0d explicit4 asyncprimitives source reviewE11CLOSED0; static159codechecks reused onlyafterHF-onlyad51carrier qualification, oldwholePGidentityUNQUALIFIED retained. Actual SYSTEM-ASYNC-ad51 cleanRED1 at unheldbaseline8sreportwait beforeheldsubject; new6+H1-H5 uncollected. E11 fixes ONLYoriginalfunctionalsettings toexisting30sregisteredhelper; actual2sCorewatchdog/20k/128batch/foreign/finance/Writer30s unchanged. Production8s throughput and nativeafter/defaultfactory/startupreceipt/wholeacceptance OPEN. |',
'Native PAPER ACTIVE configuration integrated source review': '| Native PAPER ACTIVE configuration integrated source review | UID author / Root fixed-delta reviewer | E11 originalOPEN3 retained; actualc932 causalRED3 exposedoptionalcfg financialread withdrawal, foreignbackend realCFG FULL andoriginalpositive500mstimeout. Positiveprofile046a actualRED1/clean, observer shiftsfailure earlier andnotperformanceacceptance. Exact4a1b fixed ONLY3methods foroptionalcfg/currentordering andbackend/Storeownerjoin, whole3moduleinverse/tests exact. Root source reviewCLOSED0; native2case0c7crunning. Actualpositive500cost/fullgenesis/fee/currentconfig/defaultfactory remainOPEN. |',
}
lines=hf.splitlines()
for key,value in rows.items():
    ix=[i for i,x in enumerate(lines) if x.startswith('| '+key+' |')];assert len(ix)==1,key;lines[ix[0]]=value
hf='\n'.join(lines)+'\n'
hf=hf.replace('- PAPER: اختبارات الساعة١٦ اجتازت فحصLinux على مصدر ثابت، ومراجعة المصدر دون ملاحظات. مراجعة إعداداتPAPER والتفعيل كشفت٣ ملاحظات؛ تجهيز فحوص السبب تحت التنفيذ، والربط والقبول الكامل باقيان.','- PAPER: الساعة١٦ اختبارًا ناجحة. فحوص إعداداتPAPER أثبتت خللين في القراءة والمالك وصارت إصلاحاتهما تحت التحقق؛ تكلفة مهلة التفعيل٥٠٠مللي ثانية وربط التشغيل والقبول الكامل باقيان.')
assert p.read_bytes()==prior;p.write_text(hf,encoding='utf-8',newline='\n')
p=R/'AGENTS.md';prior=p.read_bytes();a=prior.decode('utf-8').replace('\r\n','\n')
template=(R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/template-name-v1/RULE50.txt').read_text(encoding='utf-8')
if '  (50) Track secret-free IMAGE' not in a:
    assert '  (50)' not in a;a=a.replace('\n- Live coordination','\n'+template+'- Live coordination',1)
systempath=R/'.claude/worktrees/p5-system-startup-recovery/AGENTS.md';system=systempath.read_text(encoding='utf-8');m=re.search(r'  \(51\) A native SYSTEM.*?(?=\n  \(\d+\)|\n- Live coordination)',system,re.S)
if m is None:
    matches=[x for x in system.splitlines() if '  (51)' in x];print('SYSTEM_LESSON_SELECTOR_NOT_MATCHED',matches)
else:
    lesson=m.group(0).replace('  (51)','  (56)',1)
    if lesson not in a:assert '  (56)' not in a;a=a.replace('\n- Live coordination','\n'+lesson.rstrip()+'\n- Live coordination',1)
old='  and test missing or substituted new leaves; never solve drift with a broad COPY allowlist or omitted hashes.\n';extension='  Qualify dependent literal counts, exact COPY lists and current documentation claims in the same change;\n  retain closed path/mode assertions and historical evidence instead of dropping the stale assertions.\n'
assert a.count(old)==1
if extension not in a:a=a.replace(old,old+extension,1)
assert p.read_bytes()==prior;p.write_text(a,encoding='utf-8',newline='\n')
for cmd in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','AGENTS.md'],['git','commit','-m','docs: record actual phase closure checks and reviewed useful references'],['git','push','origin','main']]:subprocess.run(cmd,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
