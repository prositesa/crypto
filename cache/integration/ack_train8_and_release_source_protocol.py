from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import subprocess

r = Path('C:/Users/NSDAA/CRYPTO')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a): return subprocess.check_output(['git', *a], cwd=r, text=True, encoding='utf-8').strip()
def load(p): return json.loads(p.read_text(encoding='utf-8'))
receipts = r/'.cache/claude-85437152/train7-20261107'
p = receipts/'TRAIN8B-1f93b1503-receipt.json'
receipt = load(p)
head = '1f93b15030cccb82c4adf0697a03daeb56a76a32'
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
assert receipt['before'] == {**receipt['after'], 'utc': receipt['before']['utc']}
assert receipt['before']['head'] == head and not receipt['before']['status_porcelain']
run = Path(receipt['worktree'])/'.cache/linux-gate/TRAIN8B-1f93b1503/run-0001'
s = load(run/'summary.json')
assert s['verdict'] == 'GREEN' and not s['findings']
assert s['counts'] == {k: {'passed': 50403, 'skipped': 1} for k in ('pytest-A','pytest-B')}
assert not load(run/'failures.json')['failures']
review = r/'.cache/integration/ROOT_TRAIN8_INTEGRATED_SOURCE_REVIEW.json'
d = load(review)
assert d['head'] == head and d['status'] == 'CLOSED_0_BLOCKING_FINDINGS_INTEGRATED_SOURCE_ONLY'
gh = 'C:/Program Files/GitHub CLI/gh.exe'
heads = {119:'754353e3a5472f60cef65b3acce8704f65d11165',151:'5267b46ee7c42fa9c2c074c786e69e1be9c60790',152:'0957a7ae5d71803b80798ad12d191be2e4527437',161:head}
for n, expected in heads.items():
    actual = json.loads(subprocess.check_output([gh,'pr','view',str(n),'--repo','prositesa/crypto','--json','headRefOid,state'],text=True,encoding='utf-8'))
    assert actual == {'headRefOid': expected, 'state':'OPEN'}, (n, actual)
ack = {'utc':datetime.now(timezone.utc).isoformat(),'status':'MERGE_ACK_EXACT_HEADS_AFTER_FULL_GATE','heads':heads,'review_sha256':sha(review),'full_receipt_sha256':sha(p),'summary_sha256':sha(run/'summary.json'),'counts':s['counts'],'conditions':['Ordinary carrier merge only after main docs merge has non-doc tree equality to tested source','Verify match-head and actual merged main tree; no phase acceptance implied'],'phase_acceptance':False}
ackp = r/'.cache/integration/ROOT_TRAIN8_FINAL_EXACT_HEAD_MERGE_ACK.json'
assert not ackp.exists()
ackp.write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
q = r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1'
proposal = q/'SYSTEM_OWNERSHIP_PROTOCOL_DELTA_PROPOSAL.json'
assert sha(proposal) == '1814e80a15b3d9b84f2728d99d1cca6a4b627007ddd8f7aefb6a4702a12f06d9'
lease = {'utc':ack['utc'],'status':'PRECISE_SOURCE_LEASE_NOT_ACCEPTANCE','owner':'Recon SAME156','proposal_sha256':sha(proposal),'lease':load(proposal)['leased_proposal_only'],'constraints':['Original per-producer raw codecs validated separately then typed equality; no raw N/S or S/E equality','Original PRIMARY bodies and test prefix AST exact; before-source and inverse qualification','Metadata-only v1 is historical DATA, not native Engine origin; actual V2 per-record producer remains UID-owned prerequisite','No Store to OMS import, schema/ledger/math change, new grant or action-only acceptance'],'new_native':'Source22 actual frozen f760/currentPGGREEN only released, original official runner/healthy first/-x/exact before-after; protocol tests remain UNRUN until source qualified'}
lp = q/'ROOT_SYSTEM_OWNERSHIP_PROTOCOL_SOURCE_LEASE.json'
assert not lp.exists()
lp.write_text(json.dumps(lease,indent=2)+'\n',encoding='utf-8')
assert git('status','--porcelain') == ''
h = r/'docs/HANDOFF.md'
b = h.read_bytes(); text = b.decode('utf-8')
now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {now} TO CLAUDE: MERGE ACK exact PR119 {heads[119]}, PR151 {heads[151]}, PR152 {heads[152]}, carrierPR161 {head}. Root read actual fullgate GREEN50403+1 documentedrouterSI5skip EACHLEG/tools0findings and cleanbefore-after receipt, integratedreview CLOSED0 reused. ROOT_TRAIN8_FINAL_EXACT_HEAD_MERGE_ACK.json SHA{sha(ackp)}. Proceed ordinarycarrier docs reconciliation/non-doc tree equality/match-head/verifiedmain; reportactualmerge. TRAIN7ARMdb48 GREEN11522 cleanreceipt read; old87RED retained. Docker/Router releases ACK; shortwindow Source22 currentf760 aftercurrentPGGREEN FIRST, Root frozenprofile30/closeMODEL10/quantity15 next, announceeach. No fullphaseclaim.'
line2 = f'ANSWER {now} TO RECON/UID/E11/CLAUDE: RELEASE SAME156 exact SYSTEM ownership grammar source lease {sha(lp)}: execution.py ONLY twoSYSroutes/historycontext and NEWclosedprivate query/O2 protocol helpers, append test_ownership_supplier tests; oldPRIMARYAST/financialmath unchanged. Originalcodec distinctions/current1814 proposal mandatory; V1 DATA cannot grant Engineorigin; newV2actualUIDproducer and realSource controls remainOPEN. E11 genuineGR1/nativeflat continues; ENTRY staysHELD until actualPAPERtransition/dispatch/reservation provenance, no LIVE/SYSalias. Root pairedfundingissuer/tests stillWIP, no inventedABI/facts.'
text = text.replace('## Now (current entries only)','## Now (current entries only)\n\n'+line+'\n\n'+line2,1)
text = text.replace('٥ و٦ ما زالتا مفتوحتين على الربط والتشغيل والقبول الكامل؛ لا نعد نجاح مكوّن إغلاقًا للمرحلة.','٥ و٦ ما زالتا مفتوحتين على الربط والتشغيل والقبول الكامل؛ الدفعة٨ اجتازت٥٠٬٤٠٣ اختبارًا بكل جزء واعتمدت رؤوسها للدمج بعد المراجعة، وفحص الدفعة٧ على الراوتر اجتاز١١٬٥٢٢. فحوص المكونات الجديدة وربط PAPER والمصالحة مستمرة؛ لا نعد نجاح مكوّن إغلاقًا للمرحلة.',1)
assert h.read_bytes() == b and git('status','--porcelain') == ''
h.write_bytes(text.encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=r,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=r,check=True)
subprocess.run(['git','commit','-m','Approve exact Train8 heads after full gate and release SYSTEM ownership integration'],cwd=r,check=True)
subprocess.run(['git','push','origin','main'],cwd=r,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8','_wf/codex-01a187fc/watch_inbox.py','--ack'],cwd=r,check=True)
print(json.dumps({'main':git('rev-parse','HEAD'),'ack_sha256':sha(ackp),'lease_sha256':sha(lp)}))
