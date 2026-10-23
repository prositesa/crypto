import ast
import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
out=root/'.cache/continuation-20261024/r14-registration'
path=root/'tests/unit/config/test_posture_and_phase_gate.py'
before=ast.dump(ast.parse(path.read_text(encoding='utf-8')),include_attributes=False)
commands=[
[str(root/'.venv/Scripts/ruff.exe'),'format',str(path)],
[str(root/'.venv/Scripts/ruff.exe'),'check','src/trader/config/keys.py','scripts/linux_gate.py',str(path)],
[str(root/'.venv/Scripts/ruff.exe'),'format','--check','src/trader/config/keys.py','scripts/linux_gate.py',str(path)],
]
results=[]
for n,command in enumerate(commands):
    done=subprocess.run(command,cwd=root,capture_output=True,text=True)
    (out/f'format-repair-{n}.log').write_text(done.stdout+done.stderr,encoding='utf-8')
    print(done.stdout,flush=True)
    results.append({'command':command,'exit':done.returncode})
    assert done.returncode==0
assert ast.dump(ast.parse(path.read_text(encoding='utf-8')),include_attributes=False)==before
files=['src/trader/config/keys.py','scripts/linux_gate.py','tests/unit/config/test_posture_and_phase_gate.py']
record={'checks':results,'test_ast_unchanged':True,'reuse':'10pytestcases and mypy3files PASS from result.json; no successful tests repeated','files':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in files}}
(out/'format-repair-result.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print('Formatting only; tested AST unchanged. Existing10passes and mypy retained.')
