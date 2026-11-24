from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-causal-01a20b61';branch='codex/diag-p6-trade-producer-raw-01a20b61-never-merge';base='24b62388afa09b53a5e97365c949f23ea81cb160';area=canon/'.cache/integration/p6-trade-market-01a20b61'
def git(*args,cwd=canon): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if repo.exists(): raise RuntimeError('Preserve existing diagnostic worktree')
for ref in ['refs/heads/'+branch,'refs/remotes/origin/'+branch]:
 r=subprocess.run(['git','-C',str(canon),'show-ref','--verify','--quiet',ref])
 if r.returncode!=1: raise RuntimeError('Preserve existing or refused diagnostic branch')
git('worktree','add','-b',branch,str(repo),base)
raw=(area/'adoption-raw-causal-input/test_trade_display_gap.py').read_bytes()
if hashlib.sha256(raw).hexdigest()!='5bfe0e0ff7e703080c5cf05c4effa3d62b5a57f30f7efa5d2a5e078552fca052': raise RuntimeError('Original tested causal bytes changed')
(repo/'tests/unit/binance_market/test_trade_display_gap.py').write_bytes(raw)
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8')
line='- **P6-TRADE-RAW-CAUSAL-SNAPSHOT-20261124:** Codex helper /root/p6_canary_delivery/session01a20b61/win-naji reuses committed+terminal-synced named direct-test ownership0a985910 on this never-merge test-only derivative of actualproducer24b62388. Restore ONLY original gap input2398bytes/SHA5bfe0e0f from measured RED4 baseline9a599; finalproducer carrier keeps canonical PT006 tuple spellingb4224e68. Payloads/assertions/parameters byte-identical to original baseline; product15 bytes and inherited Root metadata testcbc015 unchanged. Clean committed/pushed/manual locked x86 official DIAG only; no statics/qualification/phase/native/default claim from this raw fixture style, and never merge this derivative.\n\n'
p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','diag(p6): retain exact original trade ingress causal input','--push','HEAD:'+branch,'docs/HANDOFF.md','tests/unit/binance_market/test_trade_display_gap.py'],check=True,encoding='utf-8')
head=git('rev-parse','HEAD',cwd=repo);remote='origin/'+branch
if git('rev-parse',remote)!=head or git('status','--porcelain',cwd=repo) or git('diff',base,head,'--','src',cwd=repo): raise RuntimeError('Actual adopted product snapshot differs')
label='DIAG-P6-TRADE-PRODUCER-RAW-B';frozen=canon/'.cache/integration/frozen'/label
if frozen.exists(): raise RuntimeError('Preserve existing frozen source')
git('worktree','add','--detach',str(frozen),head);git('worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen))
if git('rev-parse','HEAD',cwd=frozen)!=head or git('rev-parse','--abbrev-ref','HEAD',cwd=frozen)!='HEAD' or git('status','--porcelain',cwd=frozen): raise RuntimeError('Clean frozen source not proved')
proof={'label':label,'base_actual_producer':base,'head':head,'remote_ref':remote,'frozen':str(frozen),'original_causal_input_sha256':hashlib.sha256(raw).hexdigest(),'original_baseline':'9a599be6d5ebb8e3c171d16a8196b06a84176b40','product_source_changed_by_snapshot':False}
(area/'actual-producer-raw-source.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps(proof),flush=True)
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--','tests/unit/binance_market/test_trade_display_gap.py'],check=True,encoding='utf-8')
