"""AST-only new lock maintenance selectors; no import or test process."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p5-http-cleanup-676"
B=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/snapshot-integration-v1"
B=Path("\\\\?\\"+str(B));name="tests/unit/scaffold/test_lock.py"
head="4e84e1947d9e6424f7ff23cc60557fcaa73c85c5"
def git(*args):return subprocess.check_output(["git","-c","core.fsmonitor=false",*args],cwd=W)
assert git("rev-parse","HEAD").decode().strip()==head
old=git("show","e872efb497431c7f4799a969863b6d7f1c9c26ec:"+name)
current=(W/name).read_bytes();assert current==git("show",head+":"+name)
def functions(tree,prefix=""):
    found={}
    for node in tree.body:
        if isinstance(node,ast.ClassDef):found.update(functions(node,prefix+node.name+"::"))
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith("test_"):found[prefix+node.name]=node
    return found
before=functions(ast.parse(old));after=functions(ast.parse(current))
assert len(before)==64 and len(after)==75 and set(before)<=set(after)
assert all(ast.dump(before[n],include_attributes=False)==ast.dump(after[n],include_attributes=False) for n in before)
new={n:node for n,node in after.items() if n not in before};assert len(new)==11
rows=[]
for label,node in new.items():
    count=1
    for decorator in node.decorator_list:
        if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=="parametrize":
            parameter=ast.literal_eval(decorator.args[0])
            names=parameter.replace(" ","").split(",") if isinstance(parameter,str) else parameter
            assert "request" not in names
            assert len(decorator.args)>=2 and isinstance(decorator.args[1],(ast.List,ast.Tuple))
            count*=len(decorator.args[1].elts)
    rows.append({"selector":name+"::"+label,"literal_parameterized_cases":count})
assert sum(row["literal_parameterized_cases"] for row in rows)==48
selectors=[row["selector"] for row in rows]
raw=(json.dumps(selectors,indent=2)+"\n").encode()
p=B/"new_selectors.json"
if p.exists():assert p.read_bytes()==raw
else:
    with p.open("xb") as stream:stream.write(raw)
proof={"format":"anyio.maintenance-new-selector-proof.v1","source_head":head,"source_sha256":hashlib.sha256(current).hexdigest(),"baseline_head":"e872efb497431c7f4799a969863b6d7f1c9c26ec","baseline_definitions":64,"current_definitions":75,"old_test_asts_held":64,"new_test_definitions":11,"literal_parameterized_cases":48,"selectors_sha256":hashlib.sha256(raw).hexdigest(),"rows":rows,"tests_executed":False}
encoded=(json.dumps(proof,indent=2)+"\n").encode();p=B/"new_selectors.proof.json"
if p.exists():assert p.read_bytes()==encoded
else:
    with p.open("xb") as stream:stream.write(encoded)
print(json.dumps(proof,indent=2))
