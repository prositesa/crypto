from pathlib import Path
import subprocess,json
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-ticker-mutant-01a20b61';branch='codex/mut-p6-trade-ticker-01a20b61-never-merge';base='72b6beb2cdb9306b9069d94fd81f8307b7697e33'
if repo.exists(): raise RuntimeError('Preserve existing mutant worktree')
for ref in ['refs/heads/'+branch,'refs/remotes/origin/'+branch]:
 r=subprocess.run(['git','-C',str(canon),'show-ref','--verify','--quiet',ref])
 if r.returncode!=1: raise RuntimeError('Preserve existing or refused mutant ref')
subprocess.run(['git','-C',str(canon),'worktree','add','-b',branch,str(repo),base],check=True,capture_output=True)
p=repo/'docs/HANDOFF.md'
if not p.is_file(): raise RuntimeError('Actual owned claim destination absent')
s=p.read_text(encoding='utf-8');line='- **P6-TRADE-TICKER-MUTANT-CLAIM-20261124:** Codex helper /root/p6_canary_delivery/session01a20b61/win-naji owns this never-merge derivative of actual healthy producer72b6beb2 solely for one genuine display-wiring mutation in marketdata/ingest.py: exclude TICKER24H from its display callback after original typed/financial ingest, retaining all byte validation/receipts/financial behavior. Actual Hub UM/CM healthy cases must fail at the live broker/page frontier after successful real seeds. Commit claim and ordinary sync before source mutation; Linux x86 official clean detached locked DIAG only, preserve raw/patch/ref before verified owned cleanup. No donor/ownCode/DATA counterfeit subject or phase/native/default claim.\n\n';p.write_text(s.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+line,1),encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','docs(p6): claim genuine live ticker display wiring mutant','--push','HEAD:'+branch,'docs/HANDOFF.md'],check=True,encoding='utf-8')
subprocess.run(['C:/Python314/python.exe','-I','scripts/sync_state.py','sync'],cwd=repo,check=True,encoding='utf-8')
