"""Repair two raw module-slot comparisons; preserve all previous proposals."""
from __future__ import annotations
import ast,difflib,hashlib,json,subprocess
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO")
N=Path(__file__).parent
V4=N/"claude-integration-v4"; V5=N/"claude-integration-v5"
U1=N/"protection-union-v1"; U2=N/"protection-union-v2"
BASE="04e44aca2cf5d8800bfcb067523dabd0cea14058"
SHA=lambda b:hashlib.sha256(b).hexdigest()
def save(f,b):
 f.parent.mkdir(parents=True,exist_ok=True)
 assert not f.exists(),str(f)
 f.write_bytes(b)
def git_file(path):return subprocess.run(["git","show",BASE+":"+path],cwd=R,capture_output=True,check=True).stdout
old='if paper_recovery.Cover is not cover_kind:'
new='if vars(paper_recovery).get("Cover") is not cover_kind:'
source="src/trader/sys/service/paper_financial_source.py"
paths=["src/trader/store/repos/paper.py",source]
patch=[]; rows={}
for path in paths:
 b=(V4/"candidate"/path).read_bytes(); text=b.decode("utf-8")
 if path==source:
  assert text.count(old)==2
  text=text.replace(old,new)
  assert text.replace(new,old).encode("utf-8")==b
 out=text.encode("utf-8"); save(V5/"candidate"/path,out)
 original=git_file(path)
 patch.extend(difflib.unified_diff(original.decode("utf-8").splitlines(keepends=True),text.splitlines(keepends=True),fromfile="a/"+path,tofile="b/"+path))
 rows[path]={"v4_sha256":SHA(b),"v5_sha256":SHA(out),"inverse_byte_exact":True}
patchbytes="".join(patch).encode("utf-8"); save(V5/"integration.patch",patchbytes)
input1=json.loads((U1/"UNION_INPUTS.json").read_text(encoding="utf-8"))
shared=json.loads((U1/"MERGE_PREPARATION.json").read_text(encoding="utf-8"))["files"]
unionrows={}
for path in [*shared,"src/trader/sys/service/paper_recovery.py"]:
 b=(U1/"candidate"/path).read_bytes(); text=b.decode("utf-8")
 if path==source:
  assert text.count(old)==2
  text=text.replace(old,new)
  assert text.replace(new,old).encode("utf-8")==b
 out=text.encode("utf-8"); save(U2/"candidate"/path,out)
 compile(out,path,"exec",dont_inherit=True)
 unionrows[path]={"previous_sha256":SHA(b),"current_sha256":SHA(out),"inverse_byte_exact":True}
proof={"status":"TWO_SOURCE_COMPARISONS_REPAIRED_STATIC_RECHECK_PENDING","supplier_source":input1["source"],"own_source":input1["own_source"],"old_patch":input1["own_patch"],"new_patch":SHA(patchbytes),"supplier_patch":input1["supplier_patch"],"files":rows,"union":unionrows,"reason":"Strict Mypy prohibits treating an incidental imported alias as an explicit export; actual raw module slot identity remains mandatory. vars(module).get reads that existing slot and invokes no callback.","same_fix_rule_pending":True,"no_runtime":True}
save(V5/"PROOF.json",(json.dumps(proof,indent=2,sort_keys=True)+"\n").encode("utf-8"))
save(U2/"REPAIR_INPUTS.json",(json.dumps(proof,indent=2,sort_keys=True)+"\n").encode("utf-8"))
print(json.dumps(proof,indent=2))
