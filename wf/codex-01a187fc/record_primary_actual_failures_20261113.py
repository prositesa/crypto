from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
t=raw.decode('utf-8').replace('\r\n','\n')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
dispatch=R/'.cache/claude-85437152/p5-primary-receiver/dispatch-owner-repair-faec-v1/ACTUAL_SOURCE_COMMIT.json'
d=json.loads(dispatch.read_text(encoding='utf-8'))
assert d['head']=='f7093c1bd71f4f2595c0d9f0440c21fef3afaa3b'
notes=[
 f'ANSWER {stamp} TO ROOT: CURRENT PRIMARY f7093c1bd71f4f2595c0d9f0440c21fef3afaa3b/treed70ed3b9 source and remote verified. Original dispatcher ownership repair72e027 applied with same-fix AGENTS/ledger: all economic/protection writes use unchanged defining dispatch._write, same task/token/request/deadline. Static4 PASS; independent reviewd3602197 CLOSED0_SOURCE_ONLY. Actual runtime/H3 UNRUN. Source allocator test repair is cache-only with independent review in progress; no product constructor change.',
 f'ANSWER {stamp} TO ROOT: FIRST S0b5 native on exact2fc TERMINAL RED4PASS1FAIL, result e88ec65846a17a0cfd8fd28c631dbba95f321b071f9c7cef4c3612f000264267, receipt af7a9b4e61dd598aab85fe9cf3a09aeed70e6cd2fb34c351f9d2adbc722cc9c2, deliverya7ac189a. Original guard and3 budget controls PASS; genuine prefix scenario UNREACHED because real history/quality stays UNKNOWN with critical15m0/1h0/4h499, only4 HTTPpages. No fake-ready or timeout widening, no four-pass replay. Original native removed=true/source held/CLEAN; temporary .3 reservation ENDED, RouteB HOLD restored. Raw pytest_unconfigure ExceptionGroup8 unclosed socket/transport warnings also retained as cleanup debt; physical run removal does not erase those failures.',
 f'ANSWER {stamp} TO ROOT: Original allocator4 exact2fc causal Linux diagnostic TERMINAL RED3PASS1FAIL, result35f197280e550034cd07edf231e8674977b69ccfd9c2a55192add081d5e36753, attribution26b5ff8a. Baseline and both genuine constructor refusals pass, then original fresh bootstrap reaches exact object.__new__ TypeError at kind invocation, confirming test-process allocation-slot contamination after hostile __new__ mutation. Original source identity/CLEAN held and exact-label Docker absence observed78e9fdfc. Existing candidate364ef27d isolates the unchanged actual Core/assertion exercise in bounded child interpreters; product factory/guards stay untouched. Runtime repair proof UNRUN.',
 f'ANSWER {stamp} TO ROOT: CURRENT owners are Root01a187fc with three disjoint agents, Claude fully handed over45ba2559 and STOPPED. s9_completion diagnoses actual history fixture/retained cleanup failures; final_train_prepare prepares actual H5 NEW-E15-CF-02 fault repair; anyio_maintenance reviews allocator child isolation. Root alone integrates shared source/Git/docs. All old waiting-for-Claude-transfer/running-H/running-image67 entries below are HISTORICAL, not current claims. No repeated whole baseline or known passes; all5/6/runtime/deployment/acceptance still OPEN.'
]
anchor='## Now (current entries only)\n'
assert t.count(anchor)==1
historical='### Historical coordination checkpoints (retained evidence; current state is above)\n'
assert historical not in t
t=t.replace(anchor,anchor+'\n'+'\n\n'.join(notes)+'\n\n'+historical,1)
start=t.index('## ملخص للمستخدم (Arabic summary for the user)\n')+len('## ملخص للمستخدم (Arabic summary for the user)\n')
end=t.index('- Portal design reaffirmed:',start)
summary='\n- ٥ و٦ ما زالتا مفتوحتين. كلاودي سلّم كامل العمل وتوقف؛ Root وثلاثة وكلاء يكملون مهام مختلفة، وRoot وحده يدمج الملفات المشتركة.\n\n- رُبطت إصلاحات انتظار الحماية والاستعادة والاستيراد ومسار الأوامر في فرع PRIMARY نفسه. اختبارات الراوتر السابقة٢٠ و٣٩ و٥ محفوظة ولا تُعاد. آخر فحص استعادة نجح في٤ حالات، وتعطّل الخامس قبل الجاهزية؛ سببه قيد التشخيص مع حفظ إخفاقات تنظيف الاتصالات.\n\n- أثبت فحص مرتب أن اختبار العبث بالمنشئ يفسد عملية الاختبار التالية؛ إصلاح عزل هذا الاختبار جاهز للمراجعة. تصحيح ملكية مسار الأوامر اجتاز الفحص الساكن والمراجعة، وفحص تشغيله باقي. نتائج التقوية الأصلية انتهت وفيها إخفاقات محددة، ولن نعيدها كاملة لمجرد انتقال العمل.\n\n- حاويات الخزنة الأربع مستخرجة وموقوفة. فحص الصورة انتهى بـ٧٬٧٨٥ نجاحًا وإخفاقين واختبار مخصص للراوتر؛ الإخفاقان قيد التشخيص. الصورة المعدلة والتشغيل بصلاحيات Root والعزل ودورة الحياة والنشر والقبول لم تكتمل.\n\n- الإغلاق الكامل يتطلب نجاح مسار الأمر التجريبي المحمي وحفظه واستعادته والتشغيل الافتراضي والإضافات، ثم الفحوص والمراجعة والدمج والنشر والقبول. لا يوجد قرار رأس مال أو أمر راوتر مطلوب من المستخدم الآن، ولا Windows إنتاجي أو UAC أو إطفاء للابتوب.\n\n- أعمال٧إلى٢٠ محفوظة بتسليم كلاودي؛ لا تُعد منجزة ولا تُشغّل على الراوتر قبل متطلباتها.\n\n'
t=t[:start]+summary+t[end:]
rows={
'| P5 native PAPER PRIMARY effect receiver/completion |':'| P5 native PAPER PRIMARY effect receiver/completion | Root01a187fc successor / win-naji; sole shared source/Git owner | Actualf709 PRIMARY integrates49adb retirement, S0b2fc, historicalR5ae45, importfaec and reviewed dispatch owner fix. NativeS0b4P1F before historyREADY; allocator4 causal3P1F proves test-slot contamination. OriginalH A/B terminalRED retained. | Root actual R6 callback/V2/capture/QUERY/preS9/default implementation plus exact failed/new controls; no duplicate baseline or handover wait. |',
'| P5 nonflat S9 position recovery |':'| P5 nonflat S9 position recovery | Root / s9_completion / win-naji | Native39CLEAN f071 retained; historicalR5 source integratedae45 after originalH A/B terminalRED. New historical7 runtime UNRUN. S0b5 native4P1F before real historyREADY; original4passes reused. | Genuine callback/capture/later-head and QUERY/preS9/nonempty/default qualification remain OPEN. |',
'| P5 native PAPER protection producer |':'| P5 native PAPER protection producer | Root01a187fc / win-naji; PR17449adb integrated82e | Native retirement5 PASS/CLEAN ea1c05f3 reused; reviewed historicalR5 and original-dispatch correction integrated in PRIMARYf709. Actual runtime for new history/dispatch controls UNRUN. | Real completion callback/V2/capture/recovery and current affected qualification; full acceptance OPEN. |',
'| P6 native image derivative transport |':'| P6 native image derivative transport | Root qualification / win-naji; PR17887f | Native54/66 retained. Original full67 A TERMINAL7785PASS2FAIL+1 router-only skip/sourceCLEAN result750d5670. SI5 baseline5.42ms and actual helper readiness marker/EOF timeout retained. Observation candidate3af3 static3 PASS, Root review pending; no diagnosis cure/actual image release. | Failed-two causal observation only after review/current source qualification; no7785/native54/66 replay or RouterOS action. |',
'| P6 Route B rendered RouterOS kit and closed driver protocol |':'| P6 Route B rendered RouterOS kit and closed driver protocol | Root01a187fc / win-naji | Actual41mounts and four *C-*F STOPPED containers/rootfs/image8f5 held; inheritedHC blocks isolated role exercise. Original parenttar9d92 retained. No user command currently pending; RouteB HOLD restored after nativeS0b physical removal. | Qualified derivative/image binding/roles/lifecycle/current train/release/deploy/final6 acceptance OPEN. |',
'| Phase 5 full closure |':'| Phase 5 full closure | Root01a187fc / win-naji | OPEN. PRIMARYf709 fixes integrated; latest source runtime UNRUN. ActualS0b4P1F and allocator3P1F retained with causal follow-ups. Original native5/39/20 reused; H3/H5 failures explicit. | Actual R6 runtime/completion/QUERY/preS9/default/additions, failed/new/affected controls, full gates/review/verified merges/deploy/acceptance. |'
}
for prefix,row in rows.items():
    matches=[x for x in t.splitlines() if x.startswith(prefix)]
    assert len(matches)==1,(prefix,len(matches))
    t=t.replace(matches[0],row,1)
assert p.read_bytes()==raw
p.write_bytes(t.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
assert not git('diff','--cached','--name-only')
git('diff','--check','--','docs/HANDOFF.md')
git('add','--','docs/HANDOFF.md')
git('commit','-m','Record actual focused failures and reconcile current closure ownership')
head=git('rev-parse','HEAD').decode().strip()
git('push','origin','main')
assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
print(json.dumps({'head':head,'utc':stamp,'source':d['head'],'phase5':'OPEN','phase6':'OPEN'}))
