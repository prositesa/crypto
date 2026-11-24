from pathlib import Path
import ast,json,subprocess
repo=Path('C:/Users/NSDAA/CRYPTO')
a=repo/'.cache/p7-claude-provider/continuation-20261124/brain-role-native-control'
files=json.loads((a/'gate-registration-preparation.json').read_text())['owned_files']
rows=[]
ruff=str(repo/'.venv/Scripts/ruff.exe')
for name in files:
    p=a/'candidate'/name
    fmt=subprocess.run([ruff,'format','--stdin-filename',name,'-'],input=p.read_bytes(),capture_output=True,cwd=repo)
    assert fmt.returncode==0, (name,fmt.stderr)
    p.write_bytes(fmt.stdout)
    ast.parse(p.read_text(encoding='utf-8'))
    checked=subprocess.run([ruff,'check','--stdin-filename',name,'-'],input=p.read_bytes(),capture_output=True,cwd=repo)
    rows.append({'path':name,'exit':checked.returncode,'stdout':checked.stdout.decode(),'stderr':checked.stderr.decode()})
(a/'gate-static-first.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print(json.dumps(rows,indent=2))