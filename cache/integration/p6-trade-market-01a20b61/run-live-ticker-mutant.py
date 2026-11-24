from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-ticker-mutant-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61'
def git(*args,cwd=repo): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if git('rev-parse','HEAD')!='49ed8b17f675140f81c3c3f459a9af8befb5ab48' or git('status','--porcelain'): raise RuntimeError('Preserve unexpected mutant source')
p=repo/'src/trader/marketdata/ingest.py';s=p.read_text(encoding='utf-8');old='''                FrameKind.CONTROL,
                FrameKind.UNKNOWN,
                FrameKind.MALFORMED,
'''
if s.count(old)!=1: raise RuntimeError('Exact display callback filter changed')
s=s.replace(old,old+'                FrameKind.TICKER24H,\n',1);p.write_text(s,encoding='utf-8',newline='\n')
p=repo/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');line='- **P6-TRADE-TICKER-MUTANT-SOURCE-20261124:** after committed claim49ed8b17 and normal sync terminal LOCK_HELD (preserved), add exactly TICKER24H to the post-ingest display exclusion set. Original external decoder/receipts/counters/financial store/other events, real RESTseed and selected borrower/close behavior remain unchanged. Actual Hub healthy two-segment control should fail at missing live broker/page update after seed success. This never-merge source is unqualified and must not enter the carrier.\n\n';p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
branch='codex/mut-p6-trade-ticker-01a20b61-never-merge'
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','mutant(p6): suppress live ticker display after real ingest','--push','HEAD:'+branch,'docs/HANDOFF.md','src/trader/marketdata/ingest.py'],check=True,encoding='utf-8')
head=git('rev-parse','HEAD');remote='origin/'+branch
if git('rev-parse',remote)!=head or git('status','--porcelain'): raise RuntimeError('Saved clean mutant not proved')
patch=subprocess.run(['git','-C',str(repo),'diff','49ed8b17f675140f81c3c3f459a9af8befb5ab48',head,'--','src/trader/marketdata/ingest.py'],check=True,capture_output=True).stdout;(area/'live-ticker-mutant.patch').write_bytes(patch)
label='MUT-P6-TRADE-TICKER-B';frozen=canon/'.cache/integration/frozen'/label
if frozen.exists(): raise RuntimeError('Preserve existing frozen run')
git('worktree','add','--detach',str(frozen),head,cwd=canon);git('worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen),cwd=canon)
if git('rev-parse','HEAD',cwd=frozen)!=head or git('status','--porcelain',cwd=frozen) or git('rev-parse','--abbrev-ref','HEAD',cwd=frozen)!='HEAD': raise RuntimeError('Exact frozen mutant source not proved')
proof={'label':label,'head':head,'frozen':str(frozen),'remote_ref':remote,'patch_sha256':hashlib.sha256(patch).hexdigest(),'healthy_product_head':'72b6beb2cdb9306b9069d94fd81f8307b7697e33','selector':'tests/unit/marketdata/test_trade_display_owner.py::test_actual_hub_seeds_merged_tickers_borrows_prints_and_joins_owned_tasks'}
(area/'live-ticker-mutant-source.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps(proof),flush=True)
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--',proof['selector']],check=True,encoding='utf-8')
