from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-journal-controlled';D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/http-phase-diagnostic-v1'
L='ROOT-HTTP-LOCAL-07CC-ARM';H='07cc18c32a84b19ea8b443a49ddcbb5cff9eaf03'
def git(*a):return subprocess.run(['git',*a],cwd=R,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==H and not subprocess.check_output(['git','status','--porcelain'],cwd=W,text=True).strip()
f=json.loads((D/'LOCAL_MASK_FROZEN.json').read_text(encoding='utf-8'));assert f['head']==H
test='tests/unit/service/test_native_paper_order_records.py';name='test_actual_manual_p4_entry_commits_tx1_tx2_before_original_write_cancellation'
assert sha(W/test)==f['test_sha256']
assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in ast.parse((W/test).read_text(encoding='utf-8')).body)
p=json.loads((D/'pg-local-mask/ROOT-HTTP-LOCAL-MASK_RECEIPT.json').read_text(encoding='utf-8'));assert p['exit']==0 and p['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and p['before']['head']==H
assert sha(D/'pg-local-mask/ROOT-HTTP-LOCAL-MASK.log')==p['log_sha256']
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/RECON: START ONLY {L} failedMANUAL1 current07cc: localSTART|RETURN exactsupportedmask/standalonecleanup/static1/currentPG171GREEN/CLEAN. Original374PRE-probeValueError preserved. Product/testoracles/HTTPbehavior/deadlines unchanged; phase/faultDATA+threadsdump only. Actualsourcecause remainsUNKNOWN. Initialsync22627 terminalLOCK_HELD/nooverride; ordinarycode/docs pushed, ignoredcachemirror unconfirmed.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n')
git('add','docs/HANDOFF.md');print(git('commit','-m','Dispatch corrected original HTTP diagnostic after current checks'),flush=True);print(git('push','origin','HEAD'),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),L,'router-pytest','--leg','A','--label',L,'--','-x',test+'::'+name],cwd=R,check=True)
