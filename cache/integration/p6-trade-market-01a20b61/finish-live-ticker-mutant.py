from pathlib import Path
import subprocess,json,shutil,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO');area=canon/'.cache/integration/p6-trade-market-01a20b61';source=json.loads((area/'live-ticker-mutant-source.json').read_text(encoding='utf-8'));meta=canon/'.cache/integration/diagnostics'/source['label'];frozen=Path(source['frozen'])
paths=list((frozen/'.cache/linux-gate'/source['label']).glob('run-*/summary.json'))
if len(paths)!=1: raise RuntimeError('Exact terminal summary required')
s=json.loads(paths[0].read_text(encoding='utf-8'));r=s['steps']['pytest-B']['report'];raw=(meta/'diagnostic.stdout.txt').read_text(encoding='utf-8')
if s['head']!=source['head'] or s['verdict']!='RED' or r['outcomes']!={'failed':2} or len(r['failures'])!=2 or ':349: in scenario' not in raw or "assert set() == {'BTCUSDT', 'BTCUSD_PERP'}" not in raw: raise RuntimeError('Actual live broker failure not proved')
proof={**source,'diagnostic_only':True,'outcomes':r['outcomes'],'failures':r['failures'],'first_failure':'test_trade_display_owner.py349: actual live TICKER24H DISPLAY symbol set empty instead ofUM+CM','earlier_healthy_assertions':'Real Hub start, both REST seed venues, nonempty complete seeded page and actual !ticker@arr subscription passed before missing live callback.','semantics':'Original typed/financial ingestion and seed remain; only live display callback is suppressed. Both actual Hub controls kill at real broker frontier.','raw_stdout_sha256':hashlib.sha256((meta/'diagnostic.stdout.txt').read_bytes()).hexdigest(),'phase_acceptance':False}
(meta/'mutation-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');shutil.copyfile(area/'live-ticker-mutant.patch',meta/'mutation.patch')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/finish_diagnostic.py'),source['label'],str(frozen),source['head'],source['remote_ref'],'p6-trade-market-01a20b61','--exit','1','--remove'],check=True,encoding='utf-8')
repo=canon/'.claude/worktrees/p6-trade-ticker-mutant-01a20b61'
def git(*args,cwd=repo): return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if repo.resolve().parent!=(canon/'.claude/worktrees').resolve() or repo.is_symlink() or repo.is_junction() or git('status','--porcelain') or git('rev-parse','HEAD')!=source['head'] or git('rev-parse',source['remote_ref'])!=source['head']: raise RuntimeError('Owned saved clean mutant source not proved')
registered=[Path(line[9:]).resolve() for line in git('worktree','list','--porcelain',cwd=canon).splitlines() if line.startswith('worktree ')]
if any(p!=repo.resolve() and repo.resolve() in p.parents for p in registered) or any(p.parent!=repo for p in repo.rglob('.git')): raise RuntimeError('Nested work retained')
git('worktree','remove',str(repo),cwd=canon)
if repo.exists(): raise RuntimeError('Owned mutant source not removed')
print(json.dumps({'mutant_worktree_removed':True,'never_merge_ref_preserved':source['remote_ref']}))
