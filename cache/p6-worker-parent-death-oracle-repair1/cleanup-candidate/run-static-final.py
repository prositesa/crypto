from pathlib import Path
import ast, difflib, hashlib, json, subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/wf_9d669769-6a3-9'
out=root/'.cache/p6-worker-parent-death-oracle-repair1/cleanup-candidate'
name='tests/unit/deploy/test_brain_worker_parent_death.py'
candidate=out/'candidate'/name
python=root/'.venv/Scripts/python.exe'
raw=candidate.read_bytes()
cmd=[str(python),'-I','-m','ruff','format','--no-cache','--config',str(tree/'pyproject.toml'),'--stdin-filename',name,'-']
done=subprocess.run(cmd,input=raw,capture_output=True,check=True)
assert ast.dump(ast.parse(raw.decode('utf-8')))==ast.dump(ast.parse(done.stdout.decode('utf-8')))
(out/'candidate-before-final-format.py').write_bytes(raw)
candidate.write_bytes(done.stdout)
checks=[]
for kind in [('check',),('format','--check')]:
    command=[str(python),'-I','-m','ruff',*kind,'--no-cache','--config',str(tree/'pyproject.toml'),'--stdin-filename',name,'-']
    run=subprocess.run(command,input=candidate.read_bytes(),capture_output=True,check=False)
    checks.append({'command':command,'exit':run.returncode,'stdout':run.stdout.decode('utf-8'),'stderr':run.stderr.decode('utf-8')})
    if run.returncode:break
if all(v['exit']==0 for v in checks):
    command=[str(python),'-I','-m','mypy','--strict','--no-incremental','--config-file',str(tree/'pyproject.toml'),'--cache-dir',str(out/'mypy-cache'),str(candidate)]
    run=subprocess.run(command,cwd=tree,capture_output=True,text=True,encoding='utf-8')
    checks.append({'command':command,'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr})
(out/'static-final.json').write_bytes(json.dumps(checks,indent=2).encode('utf-8'))
original=(out/'original'/name).read_text(encoding='utf-8')
new=candidate.read_text(encoding='utf-8')
(out/'candidate.patch').write_bytes(''.join(difflib.unified_diff(original.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name)).encode('utf-8'))
nums=subprocess.check_output(['git','diff','--numstat','e3de93d0d4d7e7c97c9d1146ce5f5ff06deab4d8','HEAD'],cwd=tree,text=True)
coord=sum(int(x) for line in nums.splitlines() if line.endswith('docs/HANDOFF.md') for x in line.split('\t')[:2])
print(json.dumps({'source_lines':len(new.splitlines()),'coord_current_alltracked':coord,'whole_prospective':len(new.splitlines())+coord,'candidate_sha256':hashlib.sha256(candidate.read_bytes()).hexdigest(),'checks':checks},ensure_ascii=True))
