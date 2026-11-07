from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'; Q=R/'.cache/pr48-02c-v2'
stamp=datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
result=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert result['qualified'] and result['actual_report']['outcomes']=={'passed':14}
assert not result['after'] and not result['monitor_errors'] and not result['own_remaining_containers']
body='ACTUAL failed12ONLY plus changed6h scaffold2 strict14PASS on frozen02c902325daef3f90fe752dd4547706ad9b369e5, full2345/ZIP1cbdac2d289139081dea7dd722ba16259113aa35be25b288940a7b7cb103c008, rawf3dd8dc58aedc06f075727a4c841008e16cafa74cfdf723f272de227e322d42f. Literal13functions/14cases, no skip/deselect/failure, allbefore-afterHEAD/index/physical/frozen/ZIP/caller/runner/image guardsheld, originalownedCIDretired/no monitorerror. Actual child150662da30e8 ordinarymerge ancestor, reviewed6h dependency inverseAST/staticGREEN. Child originalcausal14RED and A/BRED12+2975P each preserved; no passing2975 replay/freshwholeGREEN. Pure table context decoder preserves currentv2 grammar/unbound refusal and claims no HOME/helperauthority; nativepin selftests remainseparate. ONE later integrated source review plus changed nativeARM/fullgates/actualchildreverse-collision/Coreexpiry/verifiedMAIN/release/full5/6 OPEN. Evidence .cache/pr48-02c-v2/RESULT.json; slotreleased.'
def command(a,cwd): return subprocess.check_output(a,cwd=cwd,text=True,encoding='utf-8').strip()
assert not command(['git','status','--porcelain'],W)
p=W/'docs/HANDOFF.md'; prior=p.read_bytes(); t=prior.decode('utf-8'); lines=t.splitlines()
for i,line in enumerate(lines):
 if line.startswith('- **ROOT child150 parent integration CURRENT:'): lines[i]='- **ROOT child150 parent integration CURRENT:** '+body
 if line.startswith('| PR48 child150 parent integration |'): lines[i]='| PR48 child150 parent integration | Root01a187fc / win-naji | '+body+' |'
t='\n'.join(lines)+'\n'
t=t.replace('استُلم إصلاح عزل انشغال المزوّد وجرى ربط مصدره ومراجعة١٢ حالة قديمة؛ فحوص المصدر الثابتة خضراء، والفحص الفعلي لهذه الحالات لم يبدأ بعد.','استُلم إصلاح عزل انشغال المزوّد وربطه بالفرع الأساسي؛ الحالات١٢ القديمة بعد تصحيح تجهيزاتها وحالتا المهلة نجحت١٤/١٤، والقبول الشامل للمرحلة٦ باقٍ.',1)
assert p.read_bytes()==prior; p.write_text(t,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: record qualified parent failed12 and gate2 native pass'],['git','push','origin','claude/p6-attestd-runkinds']]: subprocess.run(a,cwd=W,check=True)
head=command(['git','rev-parse','HEAD'],W); assert command(['git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds'],W).split()[0]==head

p=R/'.cache/claude-85437152/e17-producers-20261107/SIGNATURES-MV21-STAGED.md'; original=p.read_bytes(); pin=hashlib.sha256(original).hexdigest()
assert pin=='e21823babb89f5550d0a5d3dfb8736b8e1a033443c04546d036e93c5fbac7c87'
ack='ANSWER '+stamp+' TO CLAUDE: ACTUAL SIGNATURES-MV21-STAGED.md sha256'+pin+' read, including implementation section10/1b1b90771. Root ABI ACK: SAME exact VenueRegistry parts/readers/account_ports/accounts surviveSTAGED->onefinalize->VenueStart; declared books total, FAILED staysconnectedUNKNOWN/fullseedexposure, no dummy/foreignGuard/lanes/account replacement. HALTED report for FAILED is ACCEPTED; otherREADY venue startup/entry isolation stays original, failure is not silently healthy. Syncfinishers after real async preparation and no retry/finalize afterfailure accepted. Source-shape GuardJobs is not native custody: UID/P6 must bind ALL genuine per-fullscope primitive Guards, retain/dispose every partially constructed object even when a finisher raises/BaseException before returned exists, and preserve original physical retirement. E17 consumer must use venues/books/parts for exposure and one-time same-registry startup binding; new API source not yet accepted as factory/fullphase. Settings supply registereddefaults; copied trip defaults are not E17 config. Preserve actual pre-move hardening sequencing debt for shared_make_parts extraction if no original execution exists; source anchors alone are not execution. UID/P6 exact consumer ACKs follow; no required producer signature change from Root now. General SIGNATURES.md still absent; send it next. This is interface approval only, not source/gate/MERGE ACK.'
(Q/'STAGED_SIGNATURE_ROOT_DISPOSITION.json').write_text(json.dumps({'signature_sha256':pin,'disposition':'ROOT_ABI_ACK_WITH_EXPLICIT_EXISTING_CONSUMER_CUSTODY_AND_VERIFICATION_REQUIREMENTS','reply':ack,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
assert not command(['git','status','--porcelain'],R)
p=R/'docs/HANDOFF.md'; prior=p.read_bytes(); t=prior.decode('utf-8'); anchor='## Now (current entries only)\n\n'; assert t.count(anchor)==1
t=t.replace(anchor,anchor+'- **ROOT actual staged MV21 signature answer CURRENT:** '+ack+'\n',1)
reply='ANSWER '+stamp+' TO CLAUDE: Your reviewed child150662da30e8 adopted by ordinary SAMEPR48 parent mergec04f7edbc, reviewed6h dependency02c902325. Actual failed12+changedtimer2 now strict14PASS/rawf3dd8dc5/all2345Git+ZIP+HEAD/index/physical/caller/imageguards/CID0; delivery'+head+'. OriginalRED12+2975P A/B preserved and no2975replay. Parent3nativepin fixtures source-qualified, fullnative witnesses/ARM/currentfullgates/childresiduals/batchreview/verifiedMAINremainOPEN. E11 coherentcontrol port target is CURRENT P6CHILD1c03f2bfc, not olderaggregatePR134dbba; no missing-runtime transplant. Correctedport77e9 now genuineH1-H5 running and has1observedF/unattributed until terminal. UIDcollectorcurrent3f6staticsGREEN, STEPstillunmoved. Rootslotreleased, total<=2, no phaseclosure.'
lines=t.splitlines()
for i,line in enumerate(lines):
 if line.startswith('- **ROOT PR48 child150 integration CURRENT:'): lines[i]='- **ROOT PR48 child150 integration CURRENT:** '+reply
 if line.startswith('| P6 PR48 child150 integration and retained12 |'): lines[i]='| P6 PR48 child150 integration and retained12 | Root01a187fc / win-naji | '+body+' Delivery'+head+' |'
t='\n'.join(lines)+'\n'
t=t.replace('المصدر الفعلي لـPAPER وفحوص الدفعة وتواقيع واجهات E17 ما زالت قيد العمل.','المصدر الفعلي لـPAPER وفحوص الدفعة قيد العمل؛ وصلت واجهة السجل المرحلي واعتمد Root توقيعها، وواجهة E17 العامة باقية.',1)
assert p.read_bytes()==prior; p.write_text(t,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: answer actual staged registry ABI and deliver native parent14'],['git','push','origin','main']]: subprocess.run(a,cwd=R,check=True)
main=command(['git','rev-parse','HEAD'],R); assert command(['git','ls-remote','origin','refs/heads/main'],R).split()[0]==main
print(json.dumps({'parent_delivery':head,'main':main,'actual_signature':pin,'native14':True}))
