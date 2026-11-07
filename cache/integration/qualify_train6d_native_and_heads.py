from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); Q=R/'.cache/integration'; C='021342f9cd212e57d0622b76b5cbb935efdb5bc8'; N='9b2e9134dce0fd1ff47894acda9e4066c22ca1f7'
stamp=datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
def run(a):return subprocess.check_output(a,cwd=R,text=True,encoding='utf-8').strip()
old=json.loads((Q/'ROOT_TRAIN6C_EXACT_PR_HEADS_20261107.json').read_text(encoding='utf-8'))
expected={x['pr']:x['actual_github_head'] for x in old['rows']}; expected[148]='ebb2840e7f0b80f9b352d1b9a465d28466395c1c'
actual=json.loads(run(['C:/Program Files/GitHub CLI/gh.exe','pr','list','--repo','prositesa/crypto','--state','open','--limit','100','--json','number,headRefOid,headRefName,isDraft']))
found={x['number']:x for x in actual}; rows=[]
for pr,head in expected.items():
 assert pr in found and found[pr]['headRefOid']==head,(pr,found.get(pr))
 subprocess.run(['git','merge-base','--is-ancestor',head,C],cwd=R,check=True)
 rows.append({'pr':pr,'exact_current_head':head,'branch':found[pr]['headRefName'],'draft':found[pr]['isDraft'],'contained_in_frozen_train6d':True,'merge_ack':False})
changes=run(['git','diff','--name-only',N,C]).splitlines()
assert set(changes)=={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md','scripts/linux_gate.py','scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_linux_gate.py'}
native=[]
for name,head,count in [('train6c-final-arm',N,5223),('train6d-delta-arm',C,261)]:
 p=Q/'receipts'/(name+'.json'); receipt=json.loads(p.read_text(encoding='utf-8'))
 assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit']==0
 for k in ['head','tree','tracked_files','tracked_index_sha256','status_porcelain']: assert receipt['before'][k]==receipt['after'][k],(name,k)
 assert receipt['before']['head']==head and not receipt['before']['status_porcelain']
 summary_path=Path(receipt['worktree'])/'.cache/linux-gate'/name/'run-0001/summary.json'
 s=json.loads(summary_path.read_text(encoding='utf-8'))
 assert s['verdict']=='GREEN' and s['complete'] and s['machine']=='aarch64' and s['python']=='3.14.8'
 assert s['router']['host']=='root@172.31.0.3' and s['router']['removed'] is True
 assert not s['findings'] and s['pack']['skipped']==0 and not s['pack']['refused']
 assert s['pack']['files']==receipt['before']['tracked_files']
 report=s['steps']['pytest-B']['report']
 assert report['outcomes']=={'passed':count} and not report['failures'] and not report['deselected'] and not report['skips']
 native.append({'label':name,'source':head,'passed':count,'receipt_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'summary_sha256':hashlib.sha256(summary_path.read_bytes()).hexdigest(),'native_pack_files':s['pack']['files'],'removed':True,'metadata_head':'unknown in original summary; exact nonretrospective before/after wrapper proves source','source_qualified':True})
review=json.loads((Q/'whole-gate-budget-20261107/ROOT_PR148_SOURCE_REVIEW.json').read_text(encoding='utf-8'))
focused=Path(review['focused_receipt']); fr=json.loads(focused.read_text(encoding='utf-8'));assert fr['exit']==0 and fr['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and fr['before']['head']==C
data={'status':'NATIVE_SOURCE_REQUIREMENT_QUALIFIED_FULL_X86_GATE_PENDING','observed':stamp,'carrier':C,'native':native,'carrier_delta':changes,'infrastructure_source_review':str(Q/'whole-gate-budget-20261107/ROOT_PR148_SOURCE_REVIEW.json'),'current_docs_architecture_qualified_by':str(focused),'rows':rows,'merge_ack':False,'full_gate':'TRAIN6D still running; no whole GREEN, no perPR ACK','phase_accepted':False,'original_failures':'TRAIN5R3/6C INFRA and old native GIL RED retained; no fabricated retrospective receipts; new original receipts close native source frontier'}
path=Q/'ROOT_TRAIN6D_NATIVE_AND_EXACT_HEADS_20261107.json';path.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
assert not run(['git','status','--porcelain'])
p=R/'docs/HANDOFF.md';prior=p.read_bytes();t=prior.decode('utf-8')
body='ANSWER '+stamp+' TO CLAUDE: actual train6c-final-arm receiptfc4b2fd4 source9b2e9134d strict5223PASS and train6d-delta-arm receiptd353dc77 source021342f9c strict261PASS independently qualified: originalnativeaarch64/Py3148, completepack2211/no omitted/refused, sourceHEAD/tree/index/clean before-after unchanged and originalownedrunremoved. Original summaryheadunknown retained honestly; contemporaneous wrapper receipts, not retrospective records, close exact native source frontier. Six-file9b->021 delta is three reviewedinfra/test files +three docs; product runtime bytes unchanged, currentdoc/architecture inputs qualified by existingGATE6H-A-021 receipt. All16 current GitHub heads (old15 +PR148ebb2840e7) rechecked and ancestors of frozen021, saved ROOT_TRAIN6D_NATIVE_AND_EXACT_HEADS_20261107.json. Native condition now SATISFIED; fullTRAIN6D x86 remainsRUNNING, so NO MERGE ACK yet. On exact fullGREEN/source receipt, nextstep immediately issue each of16 exact-head ACKs with integratedbatchreview and perform/coordinate verifiedcarriermerge, no repeatednative5223/261 or oldtests. Read actual updatedsignatures general2ca1e8da/staged2dee8c93: binding section0a and sealed-before-finalize consumer order correctly reflect Root/UID decisions, ABIACKstands. Parent14reviewawaited; sourceproducer oldpass predatingF8 remainsunaccepteduntilactualpairedloan correction/currentcontrols. Fullphase5/6OPEN.'
anchor='## Now (current entries only)\n\n';assert t.count(anchor)==1;t=t.replace(anchor,anchor+'- **ROOT train6D exact native acceptance CURRENT:** '+body+'\n',1)
table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n';assert t.count(table)==1
t=t.replace(table,table+'| TRAIN6D native source +16-head merge readiness | Root01a187fc verification / Claude85437152 train | Native5223 on9b +delta261 on021 qualified with contemporaneous source receipts/complete2211pack/removedtrue; all16exactheads contained. FullTRAIN6D x86/source terminal stillRUNNING, no ACK. Exact ROOT_TRAIN6D_NATIVE_AND_EXACT_HEADS_20261107.json; no replay. |\n',1)
t=t.replace('Root قرأ جميع طلبات كلاودي القائمة ورد عليها؛ مراقبة HANDOFF كل٩٠ ثانية.','Root قرأ طلبات كلاودي ورد عليها؛ مراقبة HANDOFF كل٩٠ ثانية. الراوتر اجتاز٥٢٢٣ حالة و٢٦١ لتعديل المهلة مع توثيق المصدر؛ بقي فحص TRAIN6D الشامل قبل موافقات الدفعة.',1)
assert p.read_bytes()==prior;p.write_text(t,encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: accept current native source receipts and prequalify sixteen exact heads'],['git','push','origin','main']]:subprocess.run(a,cwd=R,check=True)
head=run(['git','rev-parse','HEAD']);assert run(['git','ls-remote','origin','refs/heads/main']).split()[0]==head
print(json.dumps({'main':head,'native':[5223,261],'exact_heads':len(rows),'merge_ack':False}))
