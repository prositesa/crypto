from pathlib import Path
import ast, hashlib, json, subprocess
root=Path('C:/Users/NSDAA/CRYPTO'); repo=root/'.claude/worktrees/wf_9d669769-6a3-9'; e=root/'.cache/p6-full-closure/installed-projection-v1/ir11-image-adapter'; test=repo/'tests/unit/deploy/test_brain_image.py'; h=repo/'docs/HANDOFF.md'
(e/'static-first-import-placement-failure.json').write_bytes((e/'static.json').read_bytes())
old=(e/'test-before.py').read_text(encoding='utf-8'); current=test.read_text(encoding='utf-8'); assert all(ast.dump(n) in [ast.dump(q) for q in ast.parse(current).body] for n in ast.parse(old).body)
(e/'static-format-failure.json').write_bytes((e/'static-final.json').read_bytes())
formatted=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff','format','--stdin-filename',str(test),'-'],input=current.encode('utf-8'),capture_output=True,check=True).stdout
assert ast.dump(ast.parse(current))==ast.dump(ast.parse(formatted.decode('utf-8')))
test.write_bytes(formatted)
checks=[]
for args in (('check','--no-cache'),('format','--check')):
 done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-m','ruff',*args,str(test)],cwd=repo,capture_output=True,text=True,encoding='utf-8'); checks.append({'args':args,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr}); (e/'static-final.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8',newline='\n'); assert done.returncode==0,(done.stdout,done.stderr)
source=(root/'.cache/p6-full-closure/add_ir11_image_adapter_tests.py').read_text(encoding='utf-8'); suffix=source[source.index("lines=h.read_text(encoding='utf-8').splitlines(); i=next"):]; exec(compile(suffix,'finish-existing-ir11-test-checkpoint','exec'))
