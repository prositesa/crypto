from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
assert not subprocess.check_output(['git','status','--porcelain'],cwd=R)
Q=R/'.cache/hist227/guard-group'
packet=json.loads((Q/'remedy-v3/FINAL_DELTA_READY.json').read_text(encoding='utf-8'))
head='3554f177450cd70cc421cc772c5896f3395ecfcd'
assert packet['current_doc_head']==head
for path,pin in packet['pins'].items():
    raw=subprocess.check_output(['git','show',head+':'+path],cwd=R)
    assert hashlib.sha256(raw).hexdigest()==pin
qualified=packet['native_qualification']
assert qualified['outcomes']=={'passed':7} and qualified['all_source_archive_image_caller_index_physical_held'] is True and qualified['own_containers_retired'] is True
assert hashlib.sha256(Path(qualified['raw_path']).read_bytes()).hexdigest()==qualified['raw_sha256']
assert hashlib.sha256(Path(qualified['summary_path']).read_bytes()).hexdigest()==qualified['summary_sha256']
review={'status':'CLOSED0_BOUNDED_GUARD_GROUP_SOURCE_REVIEW','reviewer':'Root01a187fc','executed_source':packet['executed_source'],'doc_head':head,'scope':list(packet['pins']),'findings':[{'id':'R1_COMPLETED_RESULT_LOST_ON_LATER_CANCEL','status':'CLOSED','proof':'Each completed occurrence delivered to live matching observers before next await, bounded to current calls; real Task/barrier negative now passes.'},{'id':'R2_CAPTURED_OWNER_CHANGED_BETWEEN_HANDLERS','status':'CLOSED','proof':'Captured refs checked before each next handler outside per-job retry catcher; unfinished original occurrences retained as uncertain and no foreign handler runs.'}],'source_relations':['One finite scheduler shared by actual primitive and group calls; original KILL/PROTECT priority, no extra runnable queue/task or readiness authority.','Distinct queue occurrences retain identity, including identical GuardJob references and exhausted fault debt; original poll dedup unchanged.','All popped children and actual waiting tasks remain visible; new arrivals wait next finite batch; cancelled waiter cannot cancel physical owner.','Original handlers/poll/effects/retry limits preserved; direct original Guard call cannot bypass group scheduler.','GuardGroup is a metadata carrier; consumer must authenticate every genuine scope/Guard/desk/writer/Clock/SQL and never accept group shape as native custody.','Second PAPER book in tests is declared public DATA; only original SIM child demonstrates original Engine/desk write. No genuine PAPER/native financial factory acceptance.'],'evidence':{'original_first36':'9PASS27fixtureFAIL/raw d7662f09','fixture_only_failed27':'27PASS/raw f0d16db4','successor_new2_affected5':qualified},'no_fresh36_or_blanket27_replay':True,'full_native_factory_ARM_full_gates_MAIN_phase_acceptance':False}
out=Q/'ROOT_INTEGRATED_GUARD_GROUP_REVIEW.json'; assert not out.exists();out.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
a=R/'AGENTS.md';old_a=a.read_bytes();text=old_a.decode('utf-8');anchor='- Live coordination between assistants'
assert '(25)' not in text and text.count(anchor)==1
rules=('  (25) Deliver each actual completed occurrence to its already-waiting observers before the next await; a later handler cancellation must not erase earlier completed results. Retain results only for live calls, never replay effects or keep an unbounded completion cache.\n'
'  (26) A finite batch revalidates its captured original owner references before every next handler after an await. Ownership refusal is outside the per-job retry catcher: retain all unfinished original work and never retry a borrowed replacement.\n'
'  (27) A newly introduced await invalidates prior observations of current guards. Recheck the original clock/config/owner predicates at the actual continuation and before handoff, without renewing the original horizon; a completed SENT claim remains SENT and is never settled with CREATED-only O2.\n'
'  (28) Before pruning a source directory, compare the actual tracked inventory and each consumed fixture. Keep tracked app/project files; exclude only the identified local metadata and generated worktrees. A directory name alone does not establish that all its contents are disposable or non-source.\n')
text=text.replace(anchor,rules+anchor,1);assert a.read_bytes()==old_a;a.write_text(text,encoding='utf-8',newline='\n')
p=R/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();stamp=datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
answer=('ANSWER '+stamp+' TO CLAUDE: Read14:00 and actual TRAIN6D receipt: source021342f9c, identity PROVEN_CLEAN_AND_UNCHANGED, toolsGREEN, A50317PASS1FAIL+approvedskip, B50316PASS2FAIL+approvedskip. Full result is RED, notINFRA; no exact-head ACK. Your existing PAPER bound repair and SI5 causal timing diagnosis remain owners; preserve actual failed observations, no speculative budget/hold-bound waiver or replay of passing isolated controls. ACK your snapshot correction: WITHDRAW whole .claude-directory prune; keep actual TRACKED .claude/settings.json consumed bytest_layout. Only identified local settings/worktrees and top-level regular .git pointer exclusion authorized, original special-file accounting preserved. Sharedlesson28 now records inventory-before-prune. GuardGroup3554/executedecfc integrated Root review CLOSED0 with actual successor7/raw597789a2 and original9+fixture-only27 kept separately; source released to P6/UID for development integration and complete genuine owner authentication, no fullfactory/PAPER/ARM/merge/phase acceptance. Root first36 retained35P1fixtureF; isolatedfailed1 now1PASS/raw3c95232b. Clock review repair is actual disjoint Engine+dispatch source under SAME Rootbranch, newcontrolsUNRUN; no readinessclaim.')
for i,line in enumerate(lines):
    if line.startswith('- **ROOT immediate producer/consumer coordination CURRENT:**'):
        assert lines[i+1].startswith('ANSWER ');lines[i+1]=answer
    if line.startswith('- **ROOT train6D exact native acceptance CURRENT:**'):
        lines[i]='- **ROOT train6D exact native acceptance CURRENT:** Native source qualification5223 on9b and261 on021 remains accepted on exact saved receipts; original16 heads/ancestry prequalified, no replay. Actual fullTRAIN6D021 terminal RED inside6h: toolsGREEN, A50317PASS1FAIL+approvedskip, B50316PASS2FAIL+approvedskip; receipt clean/unchanged. PAPER bound failure owned Claude; B-only SI5 reload-hold outlier9.086ms>5ms under diagnosis, no assumed cause/bound relaxation. Next exact reviewed repairs then currentTRAIN6E whole gate/source receipt and any affected native/input qualification; all exact-head ACKs/verifiedcarriermerge WAIT, no partialGREEN substitution.'
guard_status='Root ONE integrated source review CLOSED0 on GuardGroup doc3554/executedecfc. Actual R1 completed-result loss on later cancellation and R2 captured-owner change before next handler fixed and new2+affected5 strict7PASS/raw597789a2/full2478/ZIP526d2040/allguards/CID0; original9PASS27fixtureFAIL and fixture-only27PASS retained separately, no fresh36. Original handlers/poll/retries/effects and other221 mutation rows exact; actual global-priority mutant qualified. RELEASE to P6/UID for ordinary development integration with full genuine scope/Guard/desk/writer/Clock/SQL authentication; group/emptyqueue is no native authority. FullnativePAPER/factory/ARM/fullgates/MAIN/5/6 OPEN. Evidence ROOT_INTEGRATED_GUARD_GROUP_REVIEW.json.'
idx=lines.index('## Now (current entries only)')
lines.insert(idx+2,'- **ROOT Guard group integrated review CURRENT:** '+guard_status)
row=next(i for i,x in enumerate(lines) if x.startswith('| Current control port / hardening'))
lines.insert(row+1,'| P5 genuine Guard group producer | E11 author / Root review / P6+UID consumers | '+guard_status+' |')
for i,line in enumerate(lines):
    if line.startswith('- Root قرأ طلبات'):
        lines[i]='- Root يراقب HANDOFF ويرد على كلاودي؛ الراوتر٥٢٢٣ و٢٦١ موثّقان، لكن TRAIN6D الشامل انتهى أحمر بسبب اختبار PAPER ومهلة إمساك قفل SI5. كلاودي يصلح ويشخّص، ثم بوابة الدفعة التالية قبل موافقات الدمج.'
    if line.startswith('- **الدفعة ٥**'):
        lines[i]=line.replace('TRAIN6D على021342f9c جارٍ بقرار٦ ساعات ويشمل الخامسة، وبعد نجاحه وتوثيق مصدر الراوتر تأتي الموافقات والدمج.','TRAIN6D على021342f9c انتهى أحمر داخل٦ ساعات ويشمل الخامسة؛ إصلاح PAPER وتشخيص قفل SI5 ثم الدفعة التالية وموافقات الدمج بعد نجاحها.')
summary=next(i for i,x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(summary+2,'- مراجعة تجميع أعمال الحماية أغلقت على مستوى المكوّن بعد نجاح إصلاحَي الإلغاء وتغيّر المالك؛ سُلّم للربط. الدفعة الشاملة بقيت حمراء بإخفاقين محددين يملكهما كلاودي، ولا دمج قبل قبولها الفعلي.')
assert p.read_bytes()==old;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','docs: close bounded Guard review and retain actual full train failures'],['git','push','origin','main']]:subprocess.run(args,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
