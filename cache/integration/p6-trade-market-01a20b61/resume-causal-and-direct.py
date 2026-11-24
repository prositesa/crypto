from pathlib import Path
import subprocess,json,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');repo=canon/'.claude/worktrees/p6-trade-join-01a20b61';area=canon/'.cache/integration/p6-trade-market-01a20b61'
def git(*args,cwd=repo): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
planned=['docs/HANDOFF.md','docs/spec/mistakes-ledger.md']
if any(not (repo/name).is_file() for name in planned): raise RuntimeError('Preflight every actual owned evidence destination before writing')
if git('rev-parse','HEAD')!='24b62388afa09b53a5e97365c949f23ea81cb160' or set(git('diff','--name-only').splitlines())!=set(planned) or git('diff','--cached','--name-only') or git('ls-files','--others','--exclude-standard'): raise RuntimeError('Preserve unexpected partial authoring/source/index state')
m=json.loads((area/'delivery-v2/manifest.json').read_text(encoding='utf-8'))
for row in m['files']:
 if hashlib.sha256((repo/row['path']).read_bytes()).hexdigest()!=row['sha256']: raise RuntimeError('Source/test byte changed during evidence authoring')
if (repo/'docs/HANDOFF.md').read_text(encoding='utf-8').count('P6-TRADE-PRODUCER-FIRST-CAUSAL-20261124')!=1: raise RuntimeError('Exactly one accurate raw-result line required')
(area/'evidence-destination-refusal.json').write_text(json.dumps({'original_refusal':'Canary-only docs/evidence/phase-6/report.md absent on released schema-base branch; dependent commit/tests stopped','actual_partial_changes':planned,'source_and_test_bytes_changed':False,'repair':'Preflight every actual branch evidence destination; preserve Root-owned canary report and use current owned HF/ledger plus canonical cache proof'},indent=2)+'\n',encoding='utf-8',newline='\n')
p=repo/'docs/spec/mistakes-ledger.md';text=p.read_text(encoding='utf-8');text+='\nBefore evidence authoring, preflight every planned destination on the actual source branch. A canary-only report path was absent on the schema-base producer branch; dependent commit/tests correctly stopped. Keep Root report ownership and use the existing current HF/ledger plus canonical cache proof, rather than inventing a second report. The resumed workflow guard checks both real destinations before any further write.\n';p.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/checked_commit.py'),'--repo',str(repo),'--message','docs(p6): record unchanged trade ingress causal pass','--push','HEAD:codex/p6-trade-join-01a20b61','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'],check=True,encoding='utf-8')
head=git('rev-parse','HEAD');label='DIAG-P6-TRADE-DIRECT-B';frozen=canon/'.cache/integration/frozen'/label
if git('status','--porcelain') or git('rev-parse','origin/codex/p6-trade-join-01a20b61')!=head or frozen.exists(): raise RuntimeError('Exact clean canonical source not proved')
git('worktree','add','--detach',str(frozen),head,cwd=canon);git('worktree','lock','--reason',f'Codex01a20b61 owned {label}',str(frozen),cwd=canon)
if git('rev-parse','HEAD',cwd=frozen)!=head or git('status','--porcelain',cwd=frozen): raise RuntimeError('Exact clean frozen source not proved')
m=json.loads((area/'delivery-v2/manifest.json').read_text(encoding='utf-8'));tests=[r['path'] for r in m['files'] if r['path'].startswith('tests/')]
(area/'actual-producer-direct-source.json').write_text(json.dumps({'label':label,'head':head,'frozen':str(frozen),'remote_ref':'origin/codex/p6-trade-join-01a20b61','tests':tests},indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps({'label':label,'head':head,'tests':len(tests)}),flush=True)
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/claude-85437152/qualify.py'),str(frozen),label,'--leg','B','--target','x86','--diagnostic','--',*tests],check=True,encoding='utf-8')
