from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
out=root/'.cache/p6-full-closure/p5-report-wait-key-20261104'
names=['src/trader/config/keys.py','src/trader/config/deferred.py','tests/unit/config/test_properties.py','tests/unit/config/test_report_wait_key.py']
python=str(root/'.venv/Scripts/python.exe')
checks=[]
for mode in [('ruff','check','--no-cache'),('ruff','format','--no-cache','--check'),('mypy','--cache-dir',str(out/'mypy-cache'))]:
    result=subprocess.run([python,'-I','-m',*mode,*names],cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
    (out/f'repaired-static-{len(checks)}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    checks.append({'command':mode,'exit':result.returncode})
    if result.returncode:
        break
proof={'scope':'P5a370E11 existing classH/8000 report_wait_ms promoted fromdeferred, no new value or wholefinancialdeadline','files':{},'checks':checks,'original_first_ruff4RED':'preserved; longsource literal wrap/compositeassert split without deletingconjuncts/unnecessaryescape only, samebadwirevalue','native':'NEXT','phase_closed':False}
files=out/'files'
for name in names:
    raw=(work/name).read_bytes()
    target=files/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(raw)
    proof['files'][name]={'sha256':hashlib.sha256(raw).hexdigest()}
    for node in ast.walk(ast.parse(raw.decode('utf-8'))):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str):
            assert 'request' not in [part.strip() for part in node.args[0].value.split(',')]
(out/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
assert len(checks)==3 and all(item['exit']==0 for item in checks),checks
path=work/'docs/HANDOFF.md'
old=path.read_bytes()
text=old.decode('utf-8')
text=text.replace('NEXTactualstrict registry/AIreach/typedpositiveoverride/nativegate/SAMEreview;','Actualsource promoted with originalH/8000intpositive and removedonlydeferredrow; new10cases+existingintegerpropertyDATA/nativeNEXT; scopedstatic3GREEN/firstRuff4preserved/SAMEreview;')
assert path.read_bytes()==old
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md',*names],cwd=work,check=True)
subprocess.run(['git','commit','-m','feat(config): register existing execution report caller wait'],cwd=work,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=work,text=True).strip()
proof['head']=head
(out/'SOURCE_READY.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'checks':checks,'packet':str(files),'phase_closed':False}))
