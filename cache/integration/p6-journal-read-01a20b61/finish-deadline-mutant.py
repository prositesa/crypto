from pathlib import Path
import subprocess,json,shutil,hashlib
canon=Path('C:/Users/NSDAA/CRYPTO')
area=canon/'.cache/integration/p6-journal-read-01a20b61'
source=json.loads((area/'deadline-mutant-source.json').read_text(encoding='utf-8'))
meta=canon/'.cache/integration/diagnostics'/source['label']
frozen=Path(source['frozen'])
proc=json.loads((meta/'diagnostic.process.json').read_text(encoding='utf-8'))
summary_paths=list((frozen/'.cache/linux-gate'/source['label']).glob('run-*/summary.json'))
if proc.get('terminal') is not True or proc.get('exit')!=1 or len(summary_paths)!=1: raise RuntimeError('Terminal mutant process/summary required')
summary=json.loads(summary_paths[0].read_text(encoding='utf-8'))
report=summary['steps']['pytest-B']['report']
failures=report['failures']
expected={source['selector']+'[ValueError]',source['selector']+'[RuntimeRefusedError]'}
if summary['head']!=source['head'] or summary['verdict']!='RED' or report['outcomes']!={'failed':2} or {row['id'] for row in failures}!=expected: raise RuntimeError('Unexpected causal failure')
raw=(meta/'diagnostic.stdout.txt').read_text(encoding='utf-8')
if 'assert observed == [journal.replay()[0]]' not in raw or 'Left contains 12 more items' not in raw: raise RuntimeError('Actual first-row-bound assertion not proved')
proof={**source,'diagnostic_only':True,'terminal':True,'outcomes':report['outcomes'],'first_failure':'tests/unit/brain/test_admin_accounts.py:1343 assert observed == [journal.replay()[0]]','semantic_result':'Both actual exception objects are raised and identity assertion passes; without real per-row abort calls the scan observes13 rows instead of1. Both genuine error-family cases kill the mutant at the retained deadline frontier.','raw_stdout_sha256':hashlib.sha256((meta/'diagnostic.stdout.txt').read_bytes()).hexdigest(),'failure_fingerprints':{row['id']:row['fingerprint'] for row in failures}}
(meta/'mutation-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
shutil.copyfile(area/'deadline-mutant.patch',meta/'mutation.patch')
subprocess.run(['C:/Python314/python.exe','-I',str(canon/'_wf/codex-01a20b61/finish_diagnostic.py'),source['label'],str(frozen),source['head'],source['remote_ref'],'p6-journal-read-01a20b61','--exit','1','--remove'],check=True,encoding='utf-8')
repo=canon/'.claude/worktrees/p6-journal-abort-mutant-01a20b61'
def git(*args,cwd=repo):
 return subprocess.run(['git','-C',str(cwd),*args],check=True,capture_output=True,encoding='utf-8').stdout.strip()
if repo.resolve().parent!=(canon/'.claude/worktrees').resolve() or repo.is_symlink() or repo.is_junction(): raise RuntimeError('Unexpected owned mutant path')
if git('rev-parse','HEAD')!=source['head'] or git('rev-parse',source['remote_ref'])!=source['head'] or git('status','--porcelain'): raise RuntimeError('Preserve changed mutant custody')
registered=[Path(line[9:]).resolve() for line in git('worktree','list','--porcelain',cwd=canon).splitlines() if line.startswith('worktree ')]
if any(p!=repo.resolve() and repo.resolve() in p.parents for p in registered) or any(p.parent!=repo for p in repo.rglob('.git')): raise RuntimeError('Nested Git work retained')
git('worktree','remove',str(repo),cwd=canon)
if repo.exists(): raise RuntimeError('Owned mutant worktree removal failed')
print(json.dumps({'mutant_worktree_removed':True,'branch_preserved':source['remote_ref'],'head':source['head']}))
