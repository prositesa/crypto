from pathlib import Path
import ast
import hashlib
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
D=Q.parent/'SYSTEM_CONSUMER_TEST_DRAFT.py';raw=D.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='2a81701feead5d05578836b1cb96eb63ca5d3b16b4fcb3b858b5742f3b00470f'
p=W/'tests/unit/service/test_runtime_inputs.py';before=p.read_bytes()
assert before==(Q/'ORIGINAL_test_runtime_inputs.py').read_bytes()
old=before.decode('utf-8').replace('\r\n','\n');draft=raw.decode('utf-8').replace('\r\n','\n')
a=ast.parse(old);d=ast.parse(draft);oldlines=old.splitlines(keepends=True);dlines=draft.splitlines(keepends=True)
known={x.name for x in a.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
additions=[x for x in d.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))]
assert not known.intersection(x.name for x in additions)
imports=[ast.unparse(x)+'\n' for x in d.body if isinstance(x,(ast.Import,ast.ImportFrom)) and not (isinstance(x,ast.ImportFrom) and x.module=='__future__')]
oldif=next(x for x in a.body if isinstance(x,ast.If) and isinstance(x.test,ast.Name) and x.test.id=='TYPE_CHECKING')
newif=next(x for x in d.body if isinstance(x,ast.If) and isinstance(x.test,ast.Name) and x.test.id=='TYPE_CHECKING')
types=['    '+ast.unparse(x)+'\n' for x in newif.body]
s=''.join(oldlines[:oldif.lineno-1])+''.join(imports)+'\n'+''.join(oldlines[oldif.lineno-1:oldif.end_lineno])+''.join(types)+''.join(oldlines[oldif.end_lineno:])
for node in additions:
    start=min([node.lineno]+[x.lineno for x in getattr(node,'decorator_list',[])])
    s+='\n\n'+''.join(dlines[start-1:node.end_lineno]).rstrip()+'\n'
assert p.read_bytes()==before;p.write_text(s,encoding='utf-8',newline='\n')
P=R/'.venv/Scripts/python.exe'
for args in [('-m','ruff','check','--select','I','--fix',str(p)),('-m','ruff','format',str(p)),('-m','ruff','check',str(p))]:
    run=subprocess.run([str(P),'-I','-B','-X','utf8',*args],cwd=R,capture_output=True,encoding='utf-8')
    print(run.stdout+run.stderr,flush=True)
    (Q/('TEST_INTEGRATION_'+args[2]+'.log')).write_text(run.stdout+run.stderr,encoding='utf-8')
    if run.returncode:raise SystemExit(run.returncode)
