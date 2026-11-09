from pathlib import Path
from datetime import UTC,datetime
import hashlib,json,subprocess,ast
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107'
N=Q/'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1';D=N/'systemclock-registered-context-v1'
W=R/'.claude/worktrees/p5-native-reconciliation-runtime';H='af7a5eda20363e3aa0df5684fb0d99dfb0e5e5dc';L='ROOT-N1-BOOL-AF7-ARM'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
assert git(W,'rev-parse','HEAD')==H and not git(W,'status','--porcelain')
test='tests/unit/service/test_native_system_history_real_clock.py';name='test_actual_system_clock_source_adopts_prior_and_current_system_fills_once'
assert sha(W/test)=='cc30241eea884149e694aad71bdab7bfd5c6212a5a2240b7a4bf638df122563c'
assert sha(D/'SOURCE_INVERSE.json')=='84f1e51ff092114e6ccbba6c3c69197989e37687da974c7b10ffdbd570dff04d'
p=json.loads((D/'pg/PG_RECEIPT.json').read_text(encoding='utf-8'))
assert p['exit']==0 and p['identity_exact'] and p['before']==p['after'] and p['before']['head']==H
assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in ast.parse((W/test).read_text(encoding='utf-8')).body)
# Preserve actual prior run, without upgrading its original failure.
rp=R/'.cache/integration/receipts/ROOT-SYSTEMCLOCK-N1-OBS974-ARM.json';rec=json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit']!=0 and rec['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=W/'.cache/linux-gate/ROOT-SYSTEMCLOCK-N1-OBS974-ARM/run-0001/router-pytest-A.log'
(rp.parent/'ROOT-SYSTEMCLOCK-N1-OBS974-ARM.router.log').write_bytes(raw.read_bytes())
review={'grade':'CLOSED0_BOUNDED_BOOLEAN_DIAGNOSTIC_SOURCE_ONLY','head':H,'review':'Read entire exact diff and aggregate original guard. Same Task immediate narrow exact-exception catch, original origin and registered context sampled before cleanup; fixed24bools only; original clock predicate sampled before hash cost; no frames/locals/rawpayload/probes/SQL/map mutation or renewal. Bare reraises same original error. Product4404, all116 original tests and 1s3s30s unchanged. CurrentPG160 GREEN/CLEAN. Prior974 actualRED1/CLEAN registered-read-context refusal preserved; no false-clause cause guessed.','proposal_sha256':sha(D/'GUARD_AND_BOOL_PROPOSAL.json')}
(D/'ROOT_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO RECON/CLAUDE/ROOT: START ONLY {L} failedN1 diagnostic on cleanexact{H}; currentPG160GREEN/CLEAN, Rootreview{sha(D/"ROOT_REVIEW.json")}. Actual974RED1/CLEAN32.30s sameexception508 preserved/canonicalraw copied. Fixed24bools of originalsameTask actualorigin/registeredcontext beforecleanup, no guard/deadline/Root/Clock/payload change. No falseclause cause known. Root HTTPdiagnostic374 failed PRE-probe ValueError invalidlocalPY_UNWIND; preserved, localSTART/RETURN-only fix follows officialAPI+standalonepreflight, no productcause inferred.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n');git(R,'add','docs/HANDOFF.md');print(git(R,'commit','-m','Preserve native refusals and dispatch exact registered-context diagnostic'),flush=True);print(git(R,'push','origin','HEAD'),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),L,'router-pytest','--leg','A','--label',L,'--','-x',test+'::'+name],cwd=R,check=True)
