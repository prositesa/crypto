from pathlib import Path
import ast
import subprocess
import json
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
p=W/'src/trader/execution/engine.py';old=p.read_bytes()
commands=[[str(R/'.venv/Scripts/ruff.exe'),'format',str(p)],[str(R/'.venv/Scripts/ruff.exe'),'check',str(p)],[str(R/'.venv/Scripts/mypy.exe'),'--strict',str(p)]]
reports=[]
for args in commands:
    done=subprocess.run(args,cwd=W,text=True,encoding='utf-8',capture_output=True)
    reports.append({'command':args,'exit':done.returncode,'stdout':done.stdout,'stderr':done.stderr})
    (Q/'ENGINE_K3_ALPHA_FORMAT_SUCCESSOR_STATICS.json').write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8')
    print(done.stdout+done.stderr)
    if done.returncode:raise SystemExit(done.returncode)
assert ast.dump(ast.parse(old.decode('utf-8')))==ast.dump(ast.parse(p.read_text(encoding='utf-8')))
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'.cache/integration/qualify_async_recovery_mutation_v2.py')],cwd=R,check=True)
h=W/'docs/HANDOFF.md';prior=h.read_bytes();text=prior.decode('utf-8')
note=' Final pre-native format check after the local alpha-rename refused dd36 formatting; preserve frozen dd36 as UNRUN. Formatting successor changes only engine layout, whole AST exact dd36; Ruff/format/mypy current engine pass and all222 anchors still unique. Same review8920833f remains source-valid; native27 must freeze this new clean successor, not run dd36.'
lines=text.splitlines()
for i,x in enumerate(lines):
    if x.startswith('- **ROOT native async publication seam CURRENT:**'):lines[i]=x+note
    if x.startswith('| Native async publication seam |'):lines[i]=x[:-2]+note+' |'
assert h.read_bytes()==prior;h.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','src/trader/execution/engine.py','docs/HANDOFF.md'],['git','commit','-m','style: preserve clock guard AST while normalizing final source'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
