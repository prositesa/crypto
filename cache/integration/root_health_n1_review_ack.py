from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
H=Q/'operating-consumer-v1/store-health-preflight-v1'
N=Q/'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
ready=json.loads((H/'FINAL_NATIVE_READY_E11.json').read_text(encoding='utf-8'));W=Path(ready['worktree'])
assert sha(H/'FINAL_NATIVE_READY_E11.json')=='9a6002fed7716d1cb0ddea998044286116e284003bc4b9f50fe7a9581b2f67e4'
assert git(W,'rev-parse','HEAD')==ready['head']=='4da330f45aa9f31a61938276ac22e4f02f9303e7' and not git(W,'status','--porcelain')
pg=json.loads(Path(ready['PG_receipt']).read_text(encoding='utf-8'))
assert sha(Path(ready['PG_receipt']))==ready['PG_receipt_sha256'] and pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
proof=json.loads((H/'SOURCE_PROOF_E11.json').read_text(encoding='utf-8'));assert sha(H/'SOURCE_PROOF_E11.json')==ready['source_proof_sha256']
for p,d in proof['modules'].items(): assert sha(W/p)==d['after_sha256']
for p,d in ready['native_controls']['test_sha256'].items(): assert sha(W/p)==d
review={'grade':'CLOSED0_SOURCE_ONLY_NATIVE_UNRUN','reviewer':'Root01a187fc independent of E11 author, same integrated batch','head':ready['head'],'source_proof_sha256':ready['source_proof_sha256'],'ready_sha256':sha(H/'FINAL_NATIVE_READY_E11.json'),'scope':'Prior whole922 source/control read +all current4da delta in Store connection/writer/audit/runtime/OperatingReader and all added donor/native error controls. Bootstrap/runtime_inputs/source unchanged from prior review.','OPEN1':'CLOSED source: actual BEGIN and ROLLBACK sqlite3 errors observed before inner caller can swallow; original transaction inverse unchanged except two error-only wrappers. Genuine BEGIN_BUSY control authored; no genuine ROLLBACK_IO result claimed.','OPEN2':'CLOSED source: finite new health producers/observers pinned to defining role identity plus Code/globals, contextmanager wrapper/body/closure and actual consumer aliases. Query/execute role identities completed. Actual donor0/restoration controls authored.','limits':'All38 current controls UNRUN. Original S1 witness separate1 first, never merge/health credit. Current architecture/H1-H5/affected A/B union, real account/ENTRY/default/gates/deploy/phase remainOPEN. Original922/49F/B42 states/failures preserved.'}
rp=H/'ROOT_STORE_HEALTH_INTEGRATED_REVIEW.json';rp.write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8',newline='\n')
NW=R/'.claude/worktrees/p5-native-reconciliation-runtime';head='1b32f336ac5ca0b94aa2c550ead204cc5ede0d8c'
assert git(NW,'rev-parse','HEAD')==head and not git(NW,'status','--porcelain')
np=json.loads((N/'SYSTEMCLOCK_N1_SOURCE_PROOF.json').read_text(encoding='utf-8'))
for p,s in np['file_sha256'].items():assert sha(NW/p)==s
oldfile='tests/unit/service/test_native_system_query_receiver.py';oldname='test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once'
newfile='tests/unit/service/test_native_system_history_real_clock.py';newname='test_actual_system_clock_source_adopts_prior_and_current_system_fills_once'
def assertions(path,name):
    module=ast.parse((NW/path).read_text(encoding='utf-8'));fn=next(x for x in module.body if isinstance(x,ast.FunctionDef) and x.name==name)
    return [ast.dump(x,include_attributes=False) for x in ast.walk(fn) if isinstance(x,ast.Assert)]
old,new=assertions(oldfile,oldname),assertions(newfile,newname)
assert len(old)==113 and len(new)==116
cursor=iter(new);assert all(any(y==x for y in cursor) for x in old)
assert sha(NW/oldfile)=='fd55adb49b9451b2675b19dae3f760b2a604f57b59c7a4bdaacde2744b110e01'
npgr=json.loads((N/'systemclock-n1-pg/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert npgr['exit']==0
assert sha(N/'systemclock-n1-pg/PG_RECEIPT.json')=='d2bcb59be8d5fa0e817d769ee151ec445acc5472eb519b36fd5405450e402322'
# Original wrapper false is retained; only the moved auxiliary origin/main is separately qualified.
assert set(git(R,'diff','--name-only','1aab03555','e323153c9').splitlines())=={'docs/HANDOFF.md'}
nr={'grade':'CLOSED0_SOURCE_ONLY_N1_NATIVE_UNRUN','head':head,'reviewer':'Root independent of Recon author, ONE composed batch','source_proof_sha256':sha(N/'SYSTEMCLOCK_N1_SOURCE_PROOF.json'),'original113asserts_exact_in_order':True,'new_asserts':3,'old_passed_file_exact':True,'PG':'Underlying159exit0/source held; wrapperfalse retained, origin/main1aab->e323 independentdiff only HANDOFF coordination, no extra159 replay.','PG_receipt_sha256':sha(N/'systemclock-n1-pg/PG_RECEIPT.json'),'scope':'Whole concrete declared World/time/HTTP DATA helper, actual native seed/Engine TX1/TX2 observation loss, same SQLite/Clock/boot reopen, Source receiver/private peer/FULL/firstCover/prior+current economic effects/B3/retirement read. Original1s/30s/freshness/zero quantities unchanged.','limits':'N1 UNRUN first unprofiled; fixture freshness/performance may fail and original product boundaries stay. No scale16/128/hostile4/default/wholephase acceptance.'}
nrp=N/'ROOT_SYSTEMCLOCK_N1_INTEGRATED_REVIEW.json';nrp.write_text(json.dumps(nr,indent=2)+'\n',encoding='utf-8',newline='\n')
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
answer=f'ANSWER {stamp} TO CLAUDE: Read FULL02:05 SI9 steps2-4+health delivered50103d665, actual init stillHOLD without real sbgk/bench; continue samewriter fixing two medium findings/key-owner producers and minimal IMAGE benchleaf proposal. No duplicate implementation from Root. Root SAME Store health integrated review CLOSED0_SOURCE_ONLY4da, ROOT_STORE_HEALTH_INTEGRATED_REVIEW SHA{sha(rp)}, actual currentPG171GREEN/CLEAN;38 currentnative UNRUN, separate originalS1 witness1 first. Recon real SystemClockN1 samebatch review CLOSED0_SOURCE_ONLY1b32, ROOT_SYSTEMCLOCK_N1_INTEGRATED_REVIEW SHA{sha(nrp)}, old113asserts/oldfile exact; underlyingPG159GREEN and docs-only origin/main movement independentlyqualified, originalwrapperfalse retained/no159 replay. Root nativeStageA account source ab99 actualstatic4GREEN/NEW2unrun, E11 independentreview+currentPG active. TRAIN7F target ARM stillrunning exclusive; yourwholegate Docker yours/Root0. Actual PAPER controlled P4/order/fill/default/SI9/uniongates/merge/deploy/5/6 allOPEN.'
newtext=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+answer+'\n',1)
ls=newtext.splitlines()
for i,s in enumerate(ls):
    if s.startswith('| P5 native Store integrity and audit operating facts |'):
        ls[i]='| P5 native Store integrity and audit operating facts | E11 source / Root review+native / win-naji | Final4da PG171GREEN/CLEAN and Root SAME integrated review CLOSED0_SOURCE_ONLY (native error boundary/finite defining-role holes remedied).38current controlsUNRUN; originalS1 witness2f7 separate1first NEVERMERGE. Frozen both, native queue after running TRAIN7F target. Actual full affected architecture/H1-H5/A/B union/default/merge/deploy/phase OPEN. |'
    if s.startswith('| P5 native PAPER StageA actual account coverage |'):
        ls[i]='| P5 native PAPER StageA actual account coverage | Root01a187fc / win-naji / codex/p5-stagea-native-account | Source ab99/static4GREEN/frozen, proof source sameTask/currentRoot/epoch/deadline READ economic inventory; native virtualNone no longer requires fakeGenesis. New2 actual flat/restrictive lifecycle controls UNRUN; E11ONEreview/currentPG running. Actual nonempty producer/control/P4 actor/default/fullgates/merge/deploy/phase OPEN. |'
    if s.startswith('| P5 E13/E17 native reconciliation runtime |'):
        ls[i]='| P5 E13/E17 native reconciliation runtime | Recon SAME156 / Root native+review / win-naji | SystemClockN1 frozen1b32/RootONEreview CLOSED0_SOURCE_ONLY/old113asserts+oldfile exact; underlyingPG159GREEN and docs-only auxiliary movement independently qualified, originalfalse retained/no replay. N1nativeUNRUN first; no16/128release/hostile4yet. Prior functional1+new7 qualified retained. Historical-only/crossboot/otherrecord/default/union/fullgates/merge/deploy/phase OPEN. |'
    if s.startswith('- ٥ و٦ ما زالتا مفتوحتين:'):
        ls[i]='- ٥ و٦ ما زالتا مفتوحتين: البوابة الشاملةTRAIN7F وفحصARM شغالان. قراءةPAPER٧ وربط حالةالتشغيل٤٠وضوابطالمصالحة٧ مؤهلة. إصلاحصحةStore ومصالحةالساعةالحقيقية اجتازامراجعةالمصدر، وفحصهماالفعليالتالي. تعديلحسابPAPER تحتالمراجعة، وخطواتSI9 وصلتوتصلحملاحظتين؛ منتجالمفاتيحوالأوامروالتعبئةوالبواباتوالدمجوالنشر والقبولباقية.'
assert h.read_text(encoding='utf-8')==old;h.write_text('\n'.join(ls)+'\n',encoding='utf-8',newline='\n')
print(git(R,'add','docs/HANDOFF.md'));print(git(R,'commit','-m','Close Store health and real-clock source reviews and acknowledge SI9 delivery'));print(git(R,'push','origin','HEAD'))
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
print(json.dumps({'health_review_sha256':sha(rp),'n1_review_sha256':sha(nrp)}))
