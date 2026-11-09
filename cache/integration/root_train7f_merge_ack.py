from pathlib import Path
from datetime import UTC, datetime
import hashlib, json, subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
D=R/'.cache/claude-85437152/train7-20261107/train7f'
HEAD='d5187e9012b7a25860e3dc4b54da8b88e95365d0'
def run(args):
    return subprocess.run(args,cwd=R,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def git(*args): return run(['git',*args])
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
rec=read(D/'TRAIN7F-d5187e901-receipt.json'); summary=read(D/'TRAIN7F-d5187e901-summary.json')
assert rec['exit']==0 and rec['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
for field in ('head','tree','status_porcelain','tracked_index_sha256','tracked_files'):
    assert rec['before'][field]==rec['after'][field]
assert rec['before']['head']==HEAD and not rec['before']['status_porcelain']
assert summary['verdict']=='GREEN' and not summary['findings']
assert summary['counts']=={'pytest-A':{'passed':56708,'skipped':1},'pytest-B':{'passed':56708,'skipped':1}}
assert summary['schedule']=='serial' and set(summary['containers'])=={'tools','pytest-A','pytest-B'}
target=read(D/'ROOT_TRAIN7F_ARM_DELTA_RESULT.json')
assert target['head']==HEAD and target['report']['complete']
assert target['report']['steps']['pytest-B']['report']['outcomes']=={'passed':2857}
assert target['report']['steps']['pytest-B']['exit']==0
review=read(D/'REVIEW-train7f-integration.json')
assert all(not v['confirmed'] for v in review['result']['verified']['results'])
assert read(R/'.cache/integration/receipts/ROOT_TRAIN7E_TERMINAL_MAIN_QUALIFICATION.json')['grade']=='ACTUAL_WHOLE_GATE_GREEN_SOURCE_BOUND_MERGE_NOT_RELEASED'
git('fetch','origin','main')
main=git('rev-parse','origin/main')
changes=git('diff','--name-only','753351c5a',main).splitlines()
assert set(changes)<= {'AGENTS.md','docs/HANDOFF.md'},changes
expected={25:'9df9162e5',48:'47f53d8a3',51:'c7fb61eb9',68:'1628d9875',106:'943ba460c',124:'9b40645a9',128:'7d2dbf420',131:'8bc0a96ed',135:'2650c4837',136:'ff528ede3',140:'def99b3c1',142:'597c6f19d',158:'518926fcf',163:'60b12447f'}
heads=[]
for number,prefix in expected.items():
    pr=json.loads(run(['C:/Program Files/GitHub CLI/gh.exe','pr','view',str(number),'--repo','prositesa/crypto','--json','number,headRefOid,state']))
    assert pr['headRefOid'].startswith(prefix) and pr['state']=='OPEN',pr
    if number==163:
        assert set(git('diff','--name-only','64fe25acf',pr['headRefOid']).splitlines())<= {'docs/HANDOFF.md'}
        git('merge-base','--is-ancestor','64fe25acf',HEAD)
    else: git('merge-base','--is-ancestor',pr['headRefOid'],HEAD)
    heads.append(pr)
extras=[]
for name,prefix in [('claude/p6-proc-nlink','12e7dec0f'),('claude/p6-static5','a8b2d688b'),('claude/p5-stop-decode-once','432b63dfe')]:
    full=git('rev-parse',prefix); git('merge-base','--is-ancestor',full,HEAD);extras.append({'branch':name,'head':full})
packet={'utc':datetime.now(UTC).isoformat(),'grade':'EXACT_HEAD_COMPONENT_TRAIN_MERGE_ACK_NOT_PHASE_ACCEPTANCE','carrier':HEAD,'main':main,'main_changes':changes,'full_receipt_sha256':sha(D/'TRAIN7F-d5187e901-receipt.json'),'full_summary_sha256':sha(D/'TRAIN7F-d5187e901-summary.json'),'review_sha256':sha(D/'REVIEW-train7f-integration.json'),'target_sha256':sha(D/'ROOT_TRAIN7F_ARM_DELTA_RESULT.json'),'heads':heads,'extra_sources':extras,'conditions':'Claude owns ordinary doc reconciliation and carrier PR; prove all non-doc blobs equal d518 immediately before exact-head merge and after main merge. Verify actual contained PR states. Existing component review evidence reused. No full5/6, SI9 keymove, LIVE or RouterOS authorization.'}
p=D/'ROOT_EXACT_HEAD_MERGE_ACK.json';p.write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8')
stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
headtext='; '.join(f"PR{x['number']} {x['headRefOid']}" for x in heads)
line=f'ANSWER {stamp} TO CLAUDE: MERGE ACK TRAIN7F exact {HEAD}. Independently read whole gate tools/A56708+approvedSI5skip1/B56708+approvedSI5skip1 GREEN/CLEAN, target2857 samehead, integrated delta review and verified rejected doc note. Old7E sole main25-source HOLD resolved by actual7F current-main composition. Live GitHub exact-head ACKs: {headtext}. PR163 current60b result-only HF over qualified64fe source; extra12e7/a8b/432b ancestry verified. ROOT_EXACT_HEAD_MERGE_ACK SHA{sha(p)}. Current originmain{main} differs from753351 only AGENTS/HANDOFF. Proceed NOW with your carrier PR, ordinary docs reconciliation preserving current rows, prove non-doc tree equal d518 before --match-head-commit merge, verify actual main tree and contained PR states afterward. No new fullgate on unchanged code. This closes bounded train merge prerequisites, NOT whole5/6/SI9/privatekeymove/LIVE/RouterOS/deploy acceptance. Root native HTTP diagnostic next; Docker released to your coherent SI9 packet.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
new=new.replace('CURRENT TRAIN7F exactd518 focused8151each/reviewclosed/currenttargetARM2857GREEN/CLEAN; exclusive serialfullx86stillrunning, finalperheadACKpending.','CURRENT TRAIN7F exactd518 tools/fullA56708+approvedskip1/fullB56708+approvedskip1 GREEN/CLEAN; focused8151each/reviewclosed/currenttargetARM2857GREEN/CLEAN; Root exact-per-head ACK delivered, Claude ordinary docs reconciliation/carrier verified merge next. Phase acceptance remainsOPEN.')
assert h.read_text(encoding='utf-8')==old
h.write_text(new,encoding='utf-8',newline='\n')
git('add','docs/HANDOFF.md');print(git('commit','-m','Approve exact-head TRAIN7F component merge after terminal qualification'),flush=True)
print(git('push','origin','HEAD'),flush=True)
print('ACK_PACKET',sha(p),flush=True)
