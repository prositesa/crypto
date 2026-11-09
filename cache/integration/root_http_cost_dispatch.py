from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-journal-controlled';D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/http-phase-diagnostic-v1';L='ROOT-HTTP-COST-A027-ARM'
def git(*a):return subprocess.run(['git',*a],cwd=R,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
f=json.loads((D/'COST_FROZEN.json').read_text(encoding='utf-8'));H=f['head']
assert H=='a027abde24cea876b5535b75b62d4519559a2e38' and subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==H and not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
test='tests/unit/service/test_native_paper_order_records.py';name='test_actual_manual_p4_entry_commits_tx1_tx2_before_original_write_cancellation';assert sha(W/test)==f['test_sha256']
assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in ast.parse((W/test).read_text(encoding='utf-8')).body)
p=json.loads((D/'pg-cost/ROOT-HTTP-COST_RECEIPT.json').read_text(encoding='utf-8'));assert p['exit']==0 and p['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and p['before']['head']==H
assert sha(D/'pg-cost/ROOT-HTTP-COST.log')==p['log_sha256']
rp=R/'.cache/integration/receipts/ROOT-N1-FUNCTIONAL-229-ARM.json';nr=json.loads(rp.read_text(encoding='utf-8'));assert nr['exit']!=0 and nr['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=Path(nr['worktree'])/'.cache/linux-gate/ROOT-N1-FUNCTIONAL-229-ARM/run-0001/router-pytest-A.log';rp.with_suffix('.router.log').write_bytes(raw.read_bytes())
assert 'APPROVAL_EXPIRED' in raw.read_text(encoding='utf-8')
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/UID: START ONLY {L} originalfailedMANUAL1 exacta027, currentPG171GREEN/CLEAN/sourceinverse+standalonecallbacks/static1 held. Three originalsyncCode costs count/total/max added; oldHTTPpartialtrace and10sthreadsdump retained, no product/guard/deadline change. NativeN1229 actualRED1/CLEAN33.25s passedreadcontext then actualStore FULL guardAPPROVAL_EXPIRED; preservedcanonicalraw. No5sverdictwaiver; Reconqualifies actualacceptedcodec/schema supplier andhotpathcause. SI9cd7 currentPG36GREEN/CLEAN samefrozenactualW, RootARM25A→B nextafterthisshortdiagnostic. Claude continuex86andprepare actualIMAGE/workshop/Rootinit controls plan withoriginalsourceandmountconstraints; unitpacket alonecannotcloseactualimage/init. Price734 SAMEreviewCLOSED0 supplementab178; static8GREEN/currentPGresultpending/native8UNRUN.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n');git('add','docs/HANDOFF.md');print(git('commit','-m','Preserve approval expiry and measure original publication cost'),flush=True);print(git('push','origin','HEAD'),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),L,'router-pytest','--leg','A','--label',L,'--','-x',test+'::'+name],cwd=R,check=True)
