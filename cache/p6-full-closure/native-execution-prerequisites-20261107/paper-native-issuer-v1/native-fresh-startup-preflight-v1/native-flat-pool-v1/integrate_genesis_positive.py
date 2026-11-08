from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent/'genuine-genesis-positive-v1';Q.mkdir(exist_ok=True)
SOURCE=Q.parent/'FRESH_GENESIS_POSITIVE_DRAFT.py'
TARGET=W/'tests/unit/service/test_native_paper_fresh_bootstrap.py'
BASE='f70ad566a01aa0fe693a8def75c41e450220dc97'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
assert git('rev-parse','HEAD').decode().strip()==BASE and not git('status','--porcelain')
raw=TARGET.read_bytes();(Q/'ORIGINAL_test_native_paper_fresh_bootstrap.py').write_bytes(raw)
old=ast.parse(raw.decode('utf-8'));draft_raw=SOURCE.read_text(encoding='utf-8');draft=ast.parse(draft_raw)
lines=draft_raw.splitlines(keepends=True)
imports={};order=[]
for node in old.body+draft.body:
    if isinstance(node,ast.ImportFrom):
        key=('from',node.level,node.module)
    elif isinstance(node,ast.Import):
        key=('import',ast.dump(node,include_attributes=False))
    else:continue
    if key not in imports:
        imports[key]=copy.deepcopy(node);order.append(key)
    elif isinstance(node,ast.ImportFrom):
        seen={(x.name,x.asname) for x in imports[key].names}
        imports[key].names.extend(copy.deepcopy(x) for x in node.names if (x.name,x.asname) not in seen)
extra=[]
for node in draft.body:
    if isinstance(node,(ast.Import,ast.ImportFrom)) or (isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str)):
        continue
    start=min([node.lineno,*[d.lineno for d in getattr(node,'decorator_list',[])]])
    extra.append(''.join(lines[start-1:node.end_lineno]))
original_functions=[n for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
assert len(original_functions)==1
first=original_functions[0].lineno
old_body=''.join(raw.decode('utf-8').splitlines(keepends=True)[first-1:])
doc='''"""Actual retained native flat startup: genuine GR1 before original Risk.

The public source uses real HTTPX2/WebSocket/SystemClock and original producer
custody. Peer frame values are explicitly synthetic. This proves neither ENTRY,
S9 nor a completed phase. New positive is UNRUN until its official native gate.
"""'''
text=doc+'\n\n'+'\n'.join(ast.unparse(imports[k]) for k in order)+'\n\n'+old_body.rstrip()+'\n\n\n'+'\n\n\n'.join(extra)+'\n'
new=ast.parse(text)
actual=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==original_functions[0].name)
assert ast.dump(actual,include_attributes=False)==ast.dump(original_functions[0],include_attributes=False)
assert not git('diff','--','src')
TARGET.write_text(text,encoding='utf-8',newline='\n')
proof={'base':BASE,'status':'AUTHORING_TESTONLY_NO_PRODUCT_DELTA_NO_RUN',
       'original_test_sha256':hashlib.sha256(raw).hexdigest(),
       'draft_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
       'original_negative_function':'EXACT AST, unchanged goal/inputs/oracles',
       'new_nodes':[n.name for n in draft.body if isinstance(n,ast.FunctionDef)],
       'prerequisites':'Actual original calibration before Hub; original owned instrument-risk read; original measured REST RTT; actual funding pair; Coreloan+once-open Paper; no fake samples/Root/actor/READY',
       'target':'Original commit return before original risk-init start; single observed startup even second call; actualWriter/history/onepool/UNRESTOREDnoS9',
       'remaining':'Actualsource positive and lifetime/cancel/currentness controls UNRUN; finalPaperClock/ENTRY/rootreview/fullphaseOPEN'}
(Q/'PRECODE_AND_INTEGRATION.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof,indent=2))
