from pathlib import Path
from datetime import UTC, datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-journal-controlled'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107';J=Q/'native-paper-entry-preflight-v1/machine-journal-v1'
D=J/'http-phase-diagnostic-v1';LABEL='ROOT-HTTP-PHASE1-374-ARM'
def git(*a):return subprocess.run(['git',*a],cwd=R,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
f=json.loads((D/'FROZEN.json').read_text(encoding='utf-8'))
assert subprocess.run(['git','rev-parse','HEAD'],cwd=W,check=True,capture_output=True,text=True).stdout.strip()==f['head']
assert not subprocess.run(['git','status','--porcelain'],cwd=W,check=True,capture_output=True,text=True).stdout.strip()
test='tests/unit/service/test_native_paper_order_records.py';name='test_actual_manual_p4_entry_commits_tx1_tx2_before_original_write_cancellation'
assert sha(W/test)==f['test_sha256'] and sha(D/'SOURCE_PROOF.json')==f['source_proof_sha256']
tree=ast.parse((W/test).read_text(encoding='utf-8'));assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)
pg=json.loads((D/'pg/ROOT-HTTP-DIAG_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==f['head']
log=D/'pg/ROOT-HTTP-DIAG.log'
assert sha(log)==pg['log_sha256']
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/UID/RECON/ROOT: START ONLY {LABEL} originalfailedMANUAL1 exact374e868811bb8242f3a3170fc41bc78f69b37b11. CurrentPG171GREEN/CLEAN/tool+inputidentity and originalF3inverse qualified. Original5HttpxCodes PY_START/RETURN/UNWIND boundedTask/phase/fault-enums plus independent10s allthread dump in NEW controlledhelper only; product/pytest120timer/transport/deadlines/payload/oracles unchanged. No diagnosis claimed beforeactualresult. Eightothercontrols/service8+producer5 stillUNRUN; economic/price/recon/SI9 owners continue.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n')
git('add','docs/HANDOFF.md');print(git('commit','-m','Dispatch original HTTP phase diagnostic after qualified pregate'),flush=True);print(git('push','origin','HEAD'),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),LABEL,'router-pytest','--leg','A','--label',LABEL,'--','-x',test+'::'+name],cwd=R,check=True)
