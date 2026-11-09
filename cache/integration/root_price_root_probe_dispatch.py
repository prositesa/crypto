from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107';D=Q/'native-contract-price-v1/root-return-diagnostic-v1';W=R/'.claude/worktrees/p5-native-contract-price';H='22ce24141dcae504ca9e2eb40bb92216b1f63e02';L='ROOT-PRICE-ROOT22-ARM'
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert git(W,'rev-parse','HEAD')==H and not git(W,'status','--porcelain')
f=json.loads((D/'FROZEN.json').read_text(encoding='utf-8'));assert f['head']==H and sha(W/'tests/unit/service/test_native_paper_initial_state.py')==f['test_sha256'] and sha(D/'SOURCE_PROOF.json')==f['proof_sha256']
pg=json.loads((D/'pg/ROOT-PRICE-ROOT-PROBE_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==H
assert sha(D/'pg/ROOT-PRICE-ROOT-PROBE.log')==pg['log_sha256']
test='tests/unit/service/test_native_paper_contract_prices.py';name='test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'
assert any(isinstance(n,ast.FunctionDef) and n.name==name for n in ast.parse((W/test).read_text(encoding='utf-8')).body)
assert not git(W,'diff','734895543212553118961928b045df0ea58f6141','--','src',test)
rp=R/'.cache/integration/receipts/ROOT-N1-LIFETIME80-ARM.json';r=json.loads(rp.read_text(encoding='utf-8'));assert r['exit']!=0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=Path(r['worktree'])/'.cache/linux-gate/ROOT-N1-LIFETIME80-ARM/run-0001/router-pytest-A.log';rp.with_suffix('.router.log').write_bytes(raw.read_bytes())
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: START ONLY {L} failedprice1 onexact22ce currentPG171GREEN/CLEAN/inverse/static1. ExistingfailedoriginalpointLINE arms onlytwoactualoriginalControllerCapture RETURNrefs, fixedRoot/marketidentitybools/noextracapture/no guard/method/clock changes; actual_initial_case andwholeprice8testbody/productexact734. Sourcecauseunknownuntilcompletepair; ageinferencewithdrawn. Sevenuncollected pricecases stillnotrun. OriginalN180b actualRED/CLEAN32.98s canonicalrawsaved; originalapproval3.802s oldbeforesubmit/1.782sruntime correct5sexpiry, ReconauthorizedNEWfirstcollectobservation/evaluateONCEaftergraph usingexistingcomposeevaluateFalse. SI9HOLD untilClaude6causalfix/refreeze. Whole5/6/default/actualSYSTEMsetting/economic/ACK-fill/reopen/release/deploy/finalacceptanceOPEN.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1);assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n');git(R,'add','docs/HANDOFF.md');print(git(R,'commit','-m','Dispatch original Root identity diagnostic on unchanged price source'),flush=True);print(git(R,'push','origin','HEAD'),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),L,'router-pytest','--leg','A','--label',L,'--','-x',test+'::'+name],cwd=R,check=True)
