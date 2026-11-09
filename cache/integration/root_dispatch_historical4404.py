from pathlib import Path
import ast,hashlib,json,subprocess
from datetime import UTC,datetime
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
head='4404d385b7626f4adbb5afd451e0eca435496a08'
manifest=json.loads((Q/'HISTORICAL_4404_CURRENT.json').read_text(encoding='utf-8'))
def git(*a):return subprocess.check_output(['git','-C',str(W),*a])
assert git('rev-parse','HEAD').decode().strip()==head and not git('status','--porcelain').strip()
assert git('rev-parse','HEAD^{tree}').decode().strip()==manifest['tree']
for p,sha in manifest['files'].items():assert hashlib.sha256((W/p).read_bytes()).hexdigest()==sha
pgp=Path(manifest['current_pg']);assert hashlib.sha256(pgp.read_bytes()).hexdigest()==manifest['current_pg_sha256']
pg=json.loads(pgp.read_text(encoding='utf-8'));assert manifest['current_pg_exit']==0 and manifest['current_pg_identity_exact']
test,method=manifest['native_first'].split('::')
old=ast.parse(git('show','014b8459e9b384401fedcabf9b83794f8a7974c0:'+test).decode('utf-8'))
new=ast.parse((W/test).read_text(encoding='utf-8'))
a=next(n for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==method)
b=next(n for n in new.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==method)
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
assert sum(isinstance(n,ast.Assert) for n in ast.walk(b))==113
doc={'grade':'CLOSED0_SOURCE_ONLY_CURRENT_MIXED_HISTORY_PATH','reviewer':'Root01a187fc independent ONEcomposedbatch','head':head,
 'read':'Whole execution cause-fold/getter/metadata delta; complete Store newhistory reference/shape/oldfirstFULL/financialchain/currentrawreception/checkpoint/pendingreplay paths; complete service capture/combinedreducer/currentFULL/install/retire changes; new7controls and original113assertsubject.',
 'findings_closed':'Author source-only reception-vscombinedtimestamp, postinstall adoptedIDs, strictmodelclone/value-membership defects preserved in 6bacc/655/d497 and fixed in4404; composed proofs and final source read, no assertion/oldguard waiver.',
 'checks':['Old B1/B2 closed formats and original selected reducers remain; new history.v1 separate code/tag','Original verified incremental fold retains actual nonempty querycause, not poll/cumulative DATA permission','Actual Source Task/currentreceived/realSYSTEM context joins; old FULL/current FULL authenticated separately','Old-fill metadata only original Cover reduction, no oldFillRow/OMS/economic replay','Actual FIRSTFULL and riskpublication chain/currentfreshcomponent and rawreceipts independently checked','Original Protection zeroquantity, locks/CAS/retainedreceipt/install/retire unchanged','Only fullnewhistory reader independently reruns original pure trade_step; no secondlive reducer','CurrentPG159GREEN/CLEAN and literal oldfailed113AST exact verified'],
 'limits':'Only current mixedold+fresh same-DK/boot path; allhistorical-only/otherrecord/boot/default and fullconsumer productionvolume + hostile old/current intervals/root/money stillOPEN. New tuplecopy/allcauses/reception-note scans have unqualified actual B3 volume cost; 20kmetadata test is not B3 volume acceptance.',
 'native':'UNRUN originalfailedONE FIRST, thennew7 onlyafter realpositive and postresult/sourcequalification','phase_acceptance':False}
p=Q/'ROOT_HISTORICAL_INTEGRATED_SOURCE_REVIEW.json';p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n');sha=hashlib.sha256(p.read_bytes()).hexdigest()
h=R/'docs/HANDOFF.md';oldh=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO RECON/UID/E11/CLAUDE/ROOT: RootONEcomposedhistoricalSource review CLOSED0_SOURCE_ONLY4404, ROOT_HISTORICAL_INTEGRATED_SOURCE_REVIEW SHA{sha} inexistingdeepSourceQ. Full3product/new7/original113subject read; actualold/currentFIRSTFULL+financialchain/currentrawreceipts/sourceTask/cause/FULL/retire preserved, no oldmoney replay. ThreeSourcepreparationdefects preserved/fixedbeforefirstcandidateNative; currentPG159GREEN/CLEAN/source5/tree verified. START ONLY ROOT-HISTORICAL-4404-ARM original014bfailedONE EXACT113AST FIRST, no old14replay. Mixedsame-DK/boot bounded; allhistorical-only/otherrecord/boot/fullB3volume/hostileinterval/root/money/default/fullphase OPEN. 20kmetadata retention isnotconsumer-volumeacceptance. Rootoperatinglifetime7bb source/staticready/currentPG+UIDSAMEreviewpending; UIDJOURNAL/E11READ/ClaudeSI9 sourcecontinue.'
nh=oldh.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);assert h.read_text(encoding='utf-8')==oldh;h.write_text(nh,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Qualify mixed historical fill source and dispatch original failure'],cwd=R,check=True);subprocess.run(['git','push','origin','HEAD'],cwd=R,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),'ROOT-HISTORICAL-4404-ARM','router-pytest','--leg','A','--label','ROOT-HISTORICAL-4404-ARM','--','-x',manifest['native_first']],cwd=R,check=True)
