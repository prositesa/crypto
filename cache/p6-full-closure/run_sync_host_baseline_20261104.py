from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet=root/'.cache/p6-full-closure/sync-incremental-performance-20261104'
out=packet/'root-baseline'
selectors=json.loads((packet/'selectors.json').read_text(encoding='utf-8'))['selectors']
for selector in selectors:
    filename,name=selector.split('::')
    tree=ast.parse((work/filename).read_text(encoding='utf-8'))
    assert any(isinstance(node,ast.FunctionDef) and node.name==name for node in tree.body)
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            arg=node.args[0]
            if isinstance(arg,ast.Constant) and isinstance(arg.value,str):
                assert 'request' not in [part.strip() for part in arg.value.split(',')]
names=['scripts/sync_state.py','tests/unit/scaffold/test_sync_state.py']
pins={name:hashlib.sha256((work/name).read_bytes()).hexdigest() for name in names}
assert pins[names[0]]=='58d7b0e59f3f14091cb9e254d3c94dfb0aecd9c8d331778b0096569079bacd8e'
command=[str(root/'.venv/Scripts/python.exe'),'-I','-m','pytest','-q','--tb=short','--basetemp',str(out/'pytest-temp'),'-o','addopts=',*selectors]
result=subprocess.run(command,cwd=work,capture_output=True,text=True,encoding='utf-8',check=False)
log=result.stdout+result.stderr
(out/'WINDOWS-CAUSAL-BASELINE.log').write_text(log,encoding='utf-8')
held=all(hashlib.sha256((work/name).read_bytes()).hexdigest()==value for name,value in pins.items())
receipt={'state':'HOST_DEVELOPMENT_CAUSAL_BASELINE_ONLY','exit':result.returncode,'source_held':held,'files':pins,'command':command,'tail':log[-2500:],'authoritative_linux_gate':False,'phase_acceptance':False}
(out/'WINDOWS-CAUSAL-BASELINE.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt))
assert held
assert result.returncode==1 and '4 failed' in log, 'Expected only the four causal failures; inspect before dependent readiness'
