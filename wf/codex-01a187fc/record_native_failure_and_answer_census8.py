from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
B=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
review=(B/'RECON_PRECONDITION_V2_REVIEW.json').read_bytes()
assert hashlib.sha256(review).hexdigest()=='6fba9d9c019b96da7367274130d142aaa084b719465f2df4ea9ac7717873b9a0'
v2=json.loads(review)
assert {x['id'] for x in v2['findings']}=={'V2-R1','V2-R2'}
label='DIAG-PRIMARY-FIRST-9EEF-ARM-A'
W=R/'.claude/worktrees/run-first-primary-9eef-arm'
rawdir=W/'.cache/linux-gate'/label/'run-0001'
receipts=R/'.cache/integration/receipts'
receipt=json.loads((receipts/(label+'.json')).read_text(encoding='utf-8'))
summary=json.loads((rawdir/'summary.json').read_text(encoding='utf-8'))
assert receipt['exit']==1 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head']==receipt['after']['head']=='9eefe790cb1cd87d47a36beaf018b3361a0b188c'
assert summary['complete'] and summary['router']['removed']
assert summary['steps']['pytest-A']['report']['outcomes']=={'error':1,'failed':1}
raw=(rawdir/'router-pytest-A.log').read_bytes()
line=next(x for x in raw.decode('utf-8').splitlines() if x.startswith('E ') and 'paired_quality=' in x)
decoder=json.JSONDecoder()
quality,_=decoder.raw_decode(line.split('paired_quality=',1)[1])
trace,_=decoder.raw_decode(line.split('original_http_trace=',1)[1])
for name,suffix in [('router-pytest-A.log','.raw.log'),('summary.json','.RESULT.json'),('router-result.json','.native-result.json'),('failures.json','.failures.json'),('observed-results.json','.observed-results.json')]:
    data=(rawdir/name).read_bytes(); target=receipts/(label+suffix)
    if target.exists(): assert target.read_bytes()==data
    else: target.write_bytes(data)
result={'grade':'ACTUAL_CURRENT_NATIVE_ARM_RED_CALL_AND_TEARDOWN_CLEAN','head':receipt['before']['head'],'tree':receipt['before']['tree'],'run_removed':True,'pytest_seconds':100.9,'before_P4_and_new_PRIMARY_code':True,'failure_prefix':line.split('paired_quality=',1)[0].strip(),'paired_quality':quality,'original_trace_costs':trace['cost_count_total_max_ns'],'trace_overflow':trace['overflow'],'cost_open':trace.get('cost_open'),'cost_overlap':trace.get('cost_overlap'),'limit':'Inclusive timings/observer overhead not separately qualified. Do not sum nested costs or attribute all TCP/loop latency to these totals. Profiled current control only; old6ec OFF case has different inputs.','teardown':'Strict socket/SelectorTransport unclosed resource warnings remain actual ERROR; no warning suppression.','frontier':'No new nativeP4/acceptedPRIMARY/durable result/restart/default/fullphase. Older8d7P4 then firstorderREFUSED remains furthest accepted boundary.','raw_sha256':hashlib.sha256(raw).hexdigest(),'receipt_sha256':hashlib.sha256((receipts/(label+'.json')).read_bytes()).hexdigest()}
(O/'ROOT_ACTUAL_CURRENT_PRIMARY_NATIVE_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
answers={
'Q1':'YES conditional: same protected process after RouterLock acquire and before fence; original source-bound readers/mandatory declaration/FD refusal must finish before effects. Fix R1; keep original post-fence guards.',
'Q2':'YES unchanged check_target plus second read-only census after exact pack. Keep real source/pack binding and old CLEAN/RETIRE coupling; latency remains unqualified, not silently inserted into current reruns.',
'Q3':'S2 exact Root .3/int22; S1 current reviewed closed target selector including .4/.5 where separately qualified, no arbitrary manifest host/port. Qualify old trader-test hostname literal for each actual selected S1 target.',
'Q4':'Marker-free residue counts recorded, never new blanket NAMESPACE_FOREIGN refusal/empty proof; unsafe ancestry/unreadable marker remains uncertainty. Stop descendant metadata sampling at unsafe/unmeasured ancestors or correct the claim.',
'Q5':'NO automatic enforcement from one healthy record. Root ACK promotes only explicitly reviewed purpose/site/case/current-target fields with hostile controls and a separate reviewed switch. Existing RouteA evidence reused, never rerun to fill records.',
'Q6':'YES per-purpose caps. Ordinary pytest1000 does not inherit control-only CHOWN/KILL; drop requirements tied only to actual used call sites.',
'Q7':'YES fd3 own census stays separately leased followup; actual required RouteB Root init/3FD harness is not blocked by inventing this new census prerequisite.',
'Q8':'NARROW source lease after exact R1/R2 design correction, no second broad design: first existing installed-control S2/S3 producer/constants/pins/affected tests only. S1 shared-runner changes separately qualified later; no CLEAN/RETIRE/fence/nonce rewrite and no blanket20function lease now. RouteB realimage/mount/init preparation continues.'}
disposition={'design_sha256':'97dc493c2fc8483592751eef39aabea6a2b780326a130fdb7af033c20a1ee54e','review_sha256':hashlib.sha256(review).hexdigest(),'status':'ROOT_ANSWERS_8_WITH_2_PRE_SOURCE_DESIGN_CORRECTIONS','answers':answers,'R1':'Early close removes ownedFD before os.close, then errno folding can hide mandatory retirement failure. Retain distinct error, finish all other known closes and refuse beforefence; never blindly reclose ambiguousFD. Inject earlyproc/child/base/final close plus reader failure/no fence controls.','R2':'RECORD_ONLY S2 binding/declaration admits but unconditional finalfindings creates newRED aftereffects. Keep optional records visiblyUNKNOWN/unqualified for promotion without changing original verdict; distinct already-mandatory source/declaration/retirement failures stay beforefence, no hidden newgate.','native_execution_approval':False,'one_new_broad_plan_required':False,'current_native_run':'9eef diagnostic completeRED/CLEAN/.3free, max2total native remains','Root_review_basis':'Root read full nonauthor6fba report +full immutable question/request, actual original8e96source/pack/default target chain reused.'}
(B/'ROOT_PRECONDITION_V2_Q1_Q8_DISPOSITION.json').write_text(json.dumps(disposition,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE: FULL censusV2 SHA97dc493c +full independent6fba report READ. All8 exactanswers ROOT_PRECONDITION_V2_Q1_Q8_DISPOSITION.json. Q1YESlock/same-source-beforefence afterR1; Q2YESsecondreadonlycheck unchangedprobe/pack/CLEAN; Q3S2Root.3/int22/S1currentclosedselector+actualhostnamequalification; Q4residueRECORDneverempty/blanketforeign; Q5NOautomaticswitchfromonehealthyrecord, explicitpurpose/site/case/target+hostilecontrols+separatereviewedswitch; Q6YESsplitcaps/ordinarypytest1000notcontrolcaps; Q7FD3censusseparate/no newRouteBprerequisite; Q8NARROW S2/S3 sourcelease onlyafterexactR1/R2designcorrection, S1shared-runner separatelyqualified, notwhole20functionlease. R1earlyclose removesFD beforeclose, errnofold canlosemandatoryretirementrefusal: distinctfailure/otherclosesretired/no blindreclose/no fence; injectall4close sites+readerfailure. R2RECORD_ONLYbinding/declarationlaterfindings cannot turn originalsuccessREDaftereffects: optionalUNKNOWN/unqualified recorded only, mandatoryexistingrefusals beforefence separately. No secondbroadplan/no RouteBimage/mount/init delay; actualRouteA8e96reused/no replayforrecords. CurrentRootnative9eef RED/CLEANremoved, .3available/max2native total.\n'
entry+=f'\nANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} nativeARM REDcall+strictsocketteardownERROR/CLEAN100.9s, runremoved/source9eefheld. PREP4 historycoverage0/pages2/bookBUFFERING69/0snaploaded, scored61butBREADTHUNKNOWN, lag5600/loopP998964ms; newPRIMARYcode NOTreached. Existingprofile typedcopy4041calls17.272s vsnestedrisk3971/17.968s andquality20/5.874s, overflowtrue/open[]/overlapfalse, inclusive+observeroverheadUNQUALIFIED/no solecause or double-sum. Raw+fullRESULT/native-result/failures/receipt canonical, perleaf ROOT_ACTUAL_CURRENT_PRIMARY_NATIVE_RESULT.json. Rootclaims SAMEcurrent matchedtest-only observerOFF preparation byRecon/reuseoriginaltoggle, no product/quality/clock/budget/peer/universe change or speculativecopyoptimization; olddifferent6ecOFFRED retained. Metadata13actualPASS/new16includedPASS/currentproduct177PGSTATICGREEN retained, architecturepositivecontractUID authoring/testsonunchangedproduct. E11service0012 samebatchUID584242 CLOSED0_SOURCE +default176STATICGREEN, WHOLEnew35actualx86 started91975; no fullaffected/native/defaultacceptance. Full5/6open.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('nativefirstPRIMARY9eef on.3 RUNNING.','nativefirstPRIMARY9eef actualREDcall+teardown/CLEAN100.9s BEFOREP4 history/book/quality; matchedobserverOFF prepnext.',1)
old='- أُصلح خلط بصمة المخاطر ورقم سجل الحفظ وفقدان أنواع الطلب في المصدر5b. الفحص الساكن ناجح، لكن أول تجربة PAPER توقفت قبل P4 في التاريخ والدفتر وزمن الاستجابة؛ ناشر النتيجة الجديد لم يُنفّذ بعد. تصحيح معدل مُرسل الفحص تحت التحقق، وإصلاح H3 نجح97اختبارًا. ربط خدمة PAPER الفعلية وMARKET ونتيجة الأمر والاستعادة والقبول الكامل ما زالت مفتوحة.'
new='- تصحيح معدل مُرسل الفحص نجح٨حالات، وإصلاح إعدادات التنفيذ نجح١٦حالة ضمن الفحص الأوسع، ثم١٣حالة تصحيح محددة. المصدر المجمع9e32 اجتاز الفحص الساكن١٧٧مسارًا. تجربة ARM الحالية9eef توقفت قبل P4 في التاريخ والدفتر وتأخر الحلقة مع خطأ إغلاق موارد؛ لا أمر مقبول أو حفظ نتيجة واستعادة بعد. خدمة PAPER الجديدة تحت فحص٣٥حالة، وMARKET١٧حالة لم تُشغّل، والربط الفعلي وباقي القبول مفتوح.'
assert old in s; s=s.replace(old,new,1)
assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
for cmd in (['add','--','docs/HANDOFF.md'],['commit','-m','Record native PRIMARY boundary and answer all eight census questions'],['push','origin','main']): subprocess.run(['git','-c','core.fsmonitor=false',*cmd],cwd=R,check=True)
print('ROOT_EIGHT_ANSWERS_AND_NATIVE_RED_PUBLISHED')
