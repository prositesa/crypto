from pathlib import Path
import subprocess,json,datetime
canon=Path('C:/Users/NSDAA/CRYPTO')
area=canon/'.cache/integration/p6-journal-read-01a20b61'
(area/'SOURCE7-FINISH-SYNC.json').write_text(json.dumps({'observed_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'LOCK_HELD','lock':str(canon/'.git/sync-state/lock'),'bypassed':False,'carrier_head':'9e7ddb2e386dc91a75bf58bbd74d9512c9b4f20a','delivery_sha256':'634c2e71850941e7910a9f88edf40521066ece8e626a5ebec8cccb977d631645','custody_returned_to':'/root'},indent=2)+'\n',encoding='utf-8',newline='\n')
repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';branch='codex/p6-trade-join-01a20b61';base='eb84a7e03ad94b91bde6a96f8fd16fd2ee231694'
def git(*args,cwd=canon): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if repo.exists() or repo.is_symlink() or repo.is_junction(): raise RuntimeError('Preserve existing proposed worktree')
for ref in ['refs/heads/'+branch,'refs/remotes/origin/'+branch]:
 r=subprocess.run(['git','-C',str(canon),'show-ref','--verify','--quiet',ref])
 if r.returncode!=1: raise RuntimeError('Preserve existing or refused branch reference')
if git('rev-parse',base+'^{commit}')!=base: raise RuntimeError('Given source base unavailable')
git('worktree','add','-b',branch,str(repo),base)
if git('rev-parse','HEAD',cwd=repo)!=base or git('status','--porcelain',cwd=repo): raise RuntimeError('New exact clean source not proved')
print(json.dumps({'created_clean_worktree':str(repo),'branch':branch,'base':base,'source_edited':False}))
