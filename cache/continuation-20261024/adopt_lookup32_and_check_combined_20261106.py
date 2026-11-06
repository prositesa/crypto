from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
T=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/implementation/root/lookup29-integrated-v4'
proof=json.loads((T/'PREPARED_SOURCE.json').read_text(encoding='utf-8'))
assert hashlib.sha256((T/'PREPARED_SOURCE.json').read_bytes()).hexdigest()=='859e178b443f6d46d94fa62578b94ca2029fa9aabd7219c749ea40299b3fa05a'
def git(*args):return subprocess.check_output(['git',*args],cwd=W,text=True,encoding='utf-8').strip()
assert git('rev-parse','HEAD')==proof['actual_parent'] and not git('status','--porcelain')
copy=R/'.claude/worktrees/p6-arch-review-60ab'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=copy,text=True).strip()==proof['actual_parent']
assert (T.parent.parent.parent.parent.parent/'no-such-root-marker').exists() is False
for name,pin in proof['groups'].items():
 assert hashlib.sha256((W/name).read_bytes()).hexdigest()==pin['original']
 assert hashlib.sha256((T/'files'/name).read_bytes()).hexdigest()==pin['candidate']
for name in proof['groups']:(W/name).write_bytes((T/'files'/name).read_bytes())
files=list(proof['groups']);py=[n for n in files if n.endswith('.py')]
assert len(files)==32 and len(py)==31
results=[];python=R/'.venv/Scripts/python.exe'
commands=[['git','diff','--check'],[str(python),'-I','-m','ruff','check',*py],
 [str(python),'-I','-m','ruff','format','--check',*py],
 [str(python),'-I','-m','mypy','--strict','--cache-dir',str(T/'combined-mypy-cache'),
  *[n for n in py if not n.startswith('tests/architecture/')]]]
for command in commands:
 done=subprocess.run(command,cwd=W,capture_output=True)
 row={'command':command,'exit':done.returncode,'output':(done.stdout+done.stderr).decode('utf-8')}
 results.append(row)
 (T/'ACTUAL_COMBINED_STATICS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(row),flush=True)
 if done.returncode:raise SystemExit(done.returncode)
assert set(git('diff','--name-only').splitlines())==set(files)
print(json.dumps({'state':'ACTUAL32_ADOPTED_UNCOMMITTED_COMBINED_STATICS_GREEN',
 'parent':proof['actual_parent'],'files':32,'native_tests_run':False,'next':'Samecommit currentHANDOFF Now/row/summary before sourcepush'}),flush=True)
