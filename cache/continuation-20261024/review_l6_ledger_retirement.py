from pathlib import Path
import ast,hashlib,json
root=Path(r"C:/Users/NSDAA/CRYPTO");tree=Path(r"C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
base=root/".cache/continuation-20261024/linux-runtime-reconciliation/l6-ledger-retirement-candidate"
ready=base/"proof/source-ready.json"
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(ready)=="9d62ecbb1c3df0072b7b83fe5691ee7c73c2fa0fcf924d55c7d744665ebf2e4a"
d=json.loads(ready.read_text()); src=Path(d["source_root"])
for r in d["files"]:
    assert sha(tree/r["path"])==r["before_sha256"]
    assert sha(src/r["path"])==r["sha256"]
assert sha(tree/"scripts/linux_gate.py")=="a01f90bc9b835033b50db3c74d33c92b1b4328fad7a0983bac1c122fe34ecc24"
old=json.loads((tree/"scripts/linux_ledger.json").read_text()); new=json.loads((src/"scripts/linux_ledger.json").read_text())
removed={}
for key in ["pytest","mypy"]:
    removed[key]=[r for r in old[key] if r["owner"]=="L6"]
    assert new[key]==[r for r in old[key] if r["owner"]!="L6"]
assert len(removed["pytest"])==14 and len(removed["mypy"])==2
assert new["changes"][:-1]==old["changes"] and len(new["changes"])==len(old["changes"])+1
for key in old.keys()-{"pytest","mypy","changes"}: assert old[key]==new[key],key
a=ast.parse((tree/"tests/unit/scaffold/test_linux_gate.py").read_text())
b=ast.parse((src/"tests/unit/scaffold/test_linux_gate.py").read_text())
fa=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=="_repository_document")
fb=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name=="_repository_document")
loaded=next(n for n in fb.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="loaded")
fixture=ast.literal_eval(loaded.value)
assert fixture["format"]==old["format"] and fixture["changes"]==[]
assert fixture["mypy"]==old["mypy"] and fixture["skips"]==old["skips"]
assert len(fixture["pytest"])==2 and {x["owner"] for x in fixture["pytest"]}=={"L6","L7"}
assert all(x in old["pytest"] for x in fixture["pytest"])
fa.body=fb.body
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
record={"status":"BOUNDED_TWO_PATH_SOURCE_PEER_CLOSED_APPLY_CONDITIONAL_FINAL_ACTUAL_MYPY","author_ready_sha256":sha(ready),"reviewer":"ROOT independent of KR4 author","source_head":"3c80d8f28c0e00558c798eb3e501beeffe40774c","checks":{"only14L6pytest_removed":True,"only2L6mypy_removed":True,"allL7andhistory_exact":True,"allASTexcept_explicit_historical_fixture_exact":True,"every_old_assertion_exact":True,"fixture_rows_from_frozen_original_only":True,"gate_andbaseline_unchanged":True},"issues":[],"qualification":"No imports/native/mypy replay. Exact final actualWT type proof remains required before applying candidate; native11 scaffold cases after apply. Collection inner exit0 with outerREDfloor explicitly preserved; no collection functional pass donation."}
p=base/"proof/root-independent-review.json";assert not p.exists()
p.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":str(p),"sha256":sha(p),**record}),flush=True)