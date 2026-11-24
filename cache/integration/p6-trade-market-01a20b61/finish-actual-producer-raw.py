from pathlib import Path
import subprocess,json,hashlib,shutil
canon=Path('C:/Users/NSDAA/CRYPTO');area=canon/'.cache/integration/p6-trade-market-01a20b61';source=json.loads((area/'actual-producer-raw-source.json').read_text(encoding='utf-8'));meta=canon/'.cache/integration/diagnostics'/source['label'];frozen=Path(source['frozen'])
summaries=list((frozen/'.cache/linux-gate'/source['label']).glob('run-*/summary.json'))
if len(summaries)!=1: raise RuntimeError('Exact summary required')
s=json.loads(summaries[0].read_text(encoding='utf-8'))
if s['head']!=source['head'] or s['verdict']!='GREEN' or s['steps']['pytest-B']['report']['outcomes']!={'passed':4}: raise RuntimeError('Actual causal GREEN4 not proved')
m=json.loads((area/'delivery-v2/manifest.json').read_text(encoding='utf-8'));pins={}
for row in m['files']:
 if row['path'].startswith('src/'):
  got=hashlib.sha256((frozen/row['path']).read_bytes()).hexdigest()
  if got!=row['sha256']: raise RuntimeError('Frozen product source differs from immutable packet')
  pins[row['path']]=got
raw=(frozen/'tests/unit/binance_market/test_trade_display_gap.py').read_bytes()
if hashlib.sha256(raw).hexdigest()!=source['original_causal_input_sha256']: raise RuntimeError('Original causal input changed')
proof={**source,'diagnostic_only':True,'before_result':'RED4 exactly UnknownEvent','before_archive_sha256':'c2d36360dfaa69710e8781771ad7a36f83d9c0d7a9e0edbe2a28dacd9e6eebdf','after_outcomes':{'passed':4},'pytest_seconds':0.53,'source15_pins':pins,'scope':'Same original UM/CM ticker and aggTrade inputs reach typed ingress. Not Hub/default/UI/phase acceptance.'}
(meta/'causal-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');(meta/'original-causal-test.py').write_bytes(raw)
shutil.copyfile(area/'delivery-v2/producer.patch',meta/'producer-source.patch')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/finish_diagnostic.py'),source['label'],str(frozen),source['head'],source['remote_ref'],'p6-trade-market-01a20b61','--exit','0','--remove'],check=True,encoding='utf-8')
repo=canon/'.claude/worktrees/p6-trade-causal-01a20b61'
def git(*args,cwd=repo): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if repo.resolve().parent!=(canon/'.claude/worktrees').resolve() or repo.is_symlink() or repo.is_junction() or git('status','--porcelain') or git('rev-parse','HEAD')!=source['head'] or git('rev-parse',source['remote_ref'])!=source['head']: raise RuntimeError('Owned clean saved raw-causal source not proved')
registered=[Path(line[9:]).resolve() for line in git('worktree','list','--porcelain',cwd=canon).splitlines() if line.startswith('worktree ')]
if any(p!=repo.resolve() and repo.resolve() in p.parents for p in registered) or any(p.parent!=repo for p in repo.rglob('.git')): raise RuntimeError('Nested work retained')
git('worktree','remove',str(repo),cwd=canon)
if repo.exists(): raise RuntimeError('Owned raw-causal source removal failed')
print(json.dumps({'raw_causal_worktree_removed':True,'never_merge_branch_retained':source['remote_ref']}))
