from pathlib import Path
import ast, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/parallel-closure-20261030/review-repair-claims'
scope=repo/'tests/architecture/rules/scope_sb.py'; test=repo/'tests/architecture/test_tripwires.py'
(e/'sql-companion-static-before-format.json').write_bytes((e/'sql-companion-static.json').read_bytes())
for path in (scope,test):
 old=path.read_bytes(); done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff','format','--stdin-filename',str(path),'-'],input=old,capture_output=True,check=True)
 assert ast.dump(ast.parse(old.decode('utf-8')))==ast.dump(ast.parse(done.stdout.decode('utf-8')))
 assert b'\r\n' not in done.stdout
 path.write_bytes(done.stdout)
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(scope),str(test)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr}); (e/'sql-companion-static-final.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert done.returncode==0,(done.stdout,done.stderr)
source=(root/'.cache/p6-full-closure/repair_sql_grant_companion.py').read_text(encoding='utf-8')
suffix=source[source.index("h=repo/'docs/HANDOFF.md'"):]
exec(compile(suffix,'finish-existing-sql-companion-checkpoint','exec'))
