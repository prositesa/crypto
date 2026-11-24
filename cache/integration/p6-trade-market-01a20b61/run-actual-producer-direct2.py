from pathlib import Path
import subprocess,json
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61';head='2dc77ae0c43be473b02296044d6307768fb89fd6';label='DIAG-P6-TRADE-DIRECT2-B';frozen=canon/'.cache/integration/frozen'/label

def git(*args,cwd=repo): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if git('rev-parse','HEAD')!=head or git('rev-parse','origin/codex/p6-trade-join-01a20b61')!=head or git('status','--porcelain') or git('diff','f18a17587f092ca2f8997132664918d641452a7e',head,'--','src') or frozen.exists(): raise RuntimeError('Exact clean unchanged product source not proved')
git('worktree','add','--detach',str(frozen),head,cwd=canon);git('worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen),cwd=canon)
if git('rev-parse','HEAD',cwd=frozen)!=head or git('status','--porcelain',cwd=frozen): raise RuntimeError('Exact frozen source not proved')
m=json.loads((area/'delivery-v2/manifest.json').read_text(encoding='utf-8'));tests=[r['path'] for r in m['files'] if r['path'].startswith('tests/')]
proof={'label':label,'head':head,'frozen':str(frozen),'remote_ref':'origin/codex/p6-trade-join-01a20b61','tests':tests,'product_unchanged_from':'f18a17587f092ca2f8997132664918d641452a7e'}
(area/'actual-producer-direct2-source.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'label':label,'head':head,'tests':len(tests)}),flush=True)
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--',*tests],check=True,encoding='utf-8')
