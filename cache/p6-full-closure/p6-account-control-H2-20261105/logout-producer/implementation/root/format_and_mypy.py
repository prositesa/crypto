from pathlib import Path
import ast
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds';PYTHON=ROOT/'.venv/Scripts/python.exe'
names=['deploy/router/supervisor_image.py','scripts/deploy/build_image_context.py']
round_name=sys.argv[1] if len(sys.argv)>1 else 'first'
records=[]
for n in names:
    path=HERE/'files'/n;before=path.read_bytes()
    result=subprocess.run([str(PYTHON),'-I','-m','ruff','format','--stdin-filename',n,'-'],input=before,cwd=ROOT,capture_output=True)
    assert result.returncode==0,result.stderr.decode('utf-8')
    assert ast.dump(ast.parse(before),include_attributes=False)==ast.dump(ast.parse(result.stdout),include_attributes=False)
    backup=HERE/('preformat-'+round_name)/n;backup.parent.mkdir(parents=True,exist_ok=True);assert not backup.exists();backup.write_bytes(before)
    path.write_bytes(result.stdout)
command=[str(PYTHON),'-I','-m','mypy','--config-file','pyproject.toml','--cache-dir',str(HERE/'mypy-cache')]
for n in names:command+=['--shadow-file',n,str(HERE/'files'/n)]
command+=names
result=subprocess.run(command,cwd=WORK,capture_output=True,text=True,encoding='utf-8')
(HERE/('mypy-'+round_name+'.json')).write_text(json.dumps({'argv':command,'exit':result.returncode,'output':result.stdout+result.stderr},indent=2)+'\n',encoding='utf-8')
print(result.stdout+result.stderr,flush=True)
raise SystemExit(result.returncode)
