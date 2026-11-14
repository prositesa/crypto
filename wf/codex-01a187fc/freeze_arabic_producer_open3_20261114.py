from __future__ import annotations
import ast,difflib,hashlib,json,subprocess
from pathlib import Path
from datetime import datetime,timezone
r=Path("C:/Users/NSDAA/CRYPTO");w=r/".claude/worktrees/p6-portal-arabic-assets"
h=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
e=h/"packaged-assets-author-v1/open3-repair-v1";c=e/"checkpoint-002-final-source6";c.mkdir()
def sha(raw:bytes)->str:return hashlib.sha256(raw).hexdigest()
def put(name:str,value:object)->str:
    raw=(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode("utf-8");(c/name).write_bytes(raw);return sha(raw)
def git(*args:str)->str:return subprocess.run(["git",*args],cwd=w,capture_output=True,text=True,encoding="utf-8",check=True).stdout
claim_path=h/"packaged-assets-open3-repair-claim-v1/CLAIM.json";claimraw=claim_path.read_bytes();assert sha(claimraw)=="30c75dca327fa3dc719b611dc93dea3988c85c81aaffc62e8e7c06aa4000db79";claim=json.loads(claimraw)
assert git("rev-parse","HEAD").strip()=="a81a120f0527a7038b57f55eceaac87d9cc65c10"
assert not git("diff","--cached","--name-only")
sources={}
for path in (*claim["source_paths2_before"],*claim["other4_source6_held"]):
    raw=(w/path).read_bytes();p=c/"SOURCE"/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);sources[path]=sha(raw)
for path,digest in {**claim["other4_source6_held"],**claim["fixed_existing3"]}.items():assert sha((w/path).read_bytes())==digest,path
oldcp=json.loads((h/"packaged-assets-author-v1/checkpoint-002-final-source6/CHECKPOINT.json").read_bytes())
for path,digest in oldcp["effective6"].items():
    actual=r/path if path.startswith(".cache/") else w/path
    assert sha(actual.read_bytes())==digest,path
    if not path.startswith(".cache/"):assert sha((r/path).read_bytes())==digest,path
inverse={}
for path in (*claim["source_paths2_before"],"AGENTS.md"):
    before=(e/"before"/path).read_bytes();after=(w/path).read_bytes()
    delta=list(difflib.ndiff(before.decode("utf-8").splitlines(keepends=True),after.decode("utf-8").splitlines(keepends=True)))
    assert "".join(difflib.restore(delta,1)).encode("utf-8")==before
    assert "".join(difflib.restore(delta,2)).encode("utf-8")==after
    out=c/"INVERSE"/(path+".ndiff.json");out.parent.mkdir(parents=True,exist_ok=True);raw=(json.dumps(delta,ensure_ascii=False)+"\n").encode("utf-8");out.write_bytes(raw)
    inverse[path]={"before_sha256":sha(before),"after_sha256":sha(after),"complete_reversible_byte_delta":sha(raw)}
before_agents=(e/"before/AGENTS.md").read_bytes();assert (w/"AGENTS.md").read_bytes()==before_agents+(e/"AGENTS_LESSON.txt").read_bytes()
oldtest=ast.parse((e/"before/tests/unit/dash/test_assets.py").read_text(encoding="utf-8"));newtest=ast.parse((w/"tests/unit/dash/test_assets.py").read_text(encoding="utf-8"))
old_nodes={n.name:n for n in oldtest.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
new_nodes={n.name:n for n in newtest.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
for name,node in old_nodes.items():assert ast.dump(node,include_attributes=False)==ast.dump(new_nodes[name],include_attributes=False),name
controls=[]
for fn in newtest.body:
    if isinstance(fn,ast.FunctionDef) and fn.name.startswith("test_"):
        count=1
        for dec in fn.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
                names=ast.literal_eval(dec.args[0]);names=names.split(",") if isinstance(names,str) else names;assert "request" not in [x.strip() for x in names]
                values=dec.args[1];assert isinstance(values,(ast.List,ast.Tuple));count*=len(values.elts)
        controls.append({"selector":"tests/unit/dash/test_assets.py::"+fn.name,"literal_cases":count,"historical_old39":fn.name in old_nodes})
assert len([x for x in controls if x["historical_old39"]])==12
assert sum(x["literal_cases"] for x in controls if x["historical_old39"])==39
assert len(controls)==17 and sum(x["literal_cases"] for x in controls)==79
selectorssha=put("SELECTORS.json",[x["selector"] for x in controls])
newselectorssha=put("NEW40_SELECTORS.json",[x["selector"] for x in controls if not x["historical_old39"]])
product=ast.parse((w/"src/trader_dash/assets.py").read_text(encoding="utf-8"));oldproduct=ast.parse((e/"before/src/trader_dash/assets.py").read_text(encoding="utf-8"))
changed_functions={"_open","_close_all","_finish","_read","_load","_origin"}
olddefs={n.name:n for n in oldproduct.body if isinstance(n,(ast.ClassDef,ast.FunctionDef))}
newdefs={n.name:n for n in product.body if isinstance(n,(ast.ClassDef,ast.FunctionDef))}
unmodified=[]
for name,node in olddefs.items():
    if name not in changed_functions:
        assert ast.dump(node,include_attributes=False)==ast.dump(newdefs[name],include_attributes=False),name
        unmodified.append(name)
for path in claim["source_paths2_before"]:compile((w/path).read_bytes(),path,"exec")
# Cleanup closures use their pre-IO cells, not global helper/operation dispatch.
factory=newdefs["_close_all"];assert isinstance(factory,ast.FunctionDef)
retire=next(n for n in factory.body if isinstance(n,ast.FunctionDef) and n.name=="retire")
for node in ast.walk(retire):
    if isinstance(node,ast.arg):node.annotation=None
    if isinstance(node,ast.FunctionDef):node.returns=None
    if isinstance(node,ast.AnnAssign):node.annotation=ast.Constant(None)
forbidden={"_CLOSE","_FSTAT","_STAT","_identity","_require","_Handle","_GETATTR","_finish","_close_all","cast"}
assert not ({n.id for n in ast.walk(retire) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}&forbidden)
finish=newdefs["_finish"];assert isinstance(finish,ast.FunctionDef)
failed=next(n for n in finish.body if isinstance(n,ast.FunctionDef) and n.name=="failed")
assert not ({n.id for n in ast.walk(failed) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}&{"_finish","_close_all","_CLOSE","_FSTAT","_identity"})
for name in ("_read","_load"):
    fn=newdefs[name];assert isinstance(fn,ast.FunctionDef)
    body=fn.body
    assigned={n.targets[0].id:n.value for n in body if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)}
    assert isinstance(assigned["close_all"],ast.Call) and isinstance(assigned["close_all"].func,ast.Name) and assigned["close_all"].func.id=="_close_all"
    assert isinstance(assigned["finish"],ast.Call) and isinstance(assigned["finish"].func,ast.Name) and assigned["finish"].func.id=="_finish"
static_path=e/"static-007-all2/RESULT.json";static=json.loads(static_path.read_bytes());assert static["status"]=="STATIC_PASS"
for path,digest in static["after"].items():assert sources[path]==digest,path
assert set(git("diff","--name-only").splitlines())=={*claim["source_paths2_before"],"AGENTS.md"}
proof={"claim_sha256":sha(claimraw),"before_edit_claim_head":"a81a120f0527a7038b57f55eceaac87d9cc65c10","original_open3_review":"418f61581696d9ab8e320b36452521fbc783104d98b11828fec5791530109012","source6":sources,"fixed3":claim["fixed_existing3"],"effective6":oldcp["effective6"],"whole_byte_inverses":inverse,"old39_all_function_class_AST_exact":list(old_nodes),"product_unmodified_definitions_AST_exact":unmodified,"only_changed_product_functions":sorted(changed_functions),"private_companions":["PRIVATE_COMPANION_BEFORE_EDIT.json","PRE_HANDLE_IDENTITY_COMPANION.json"],"new_imports":"test-only CodeType and TYPE_CHECKING _typeshed.TraceFunction; product TYPE_CHECKING Callable/MemberDescriptorType and cast. Original39 function/class/decorator/payload/oracles exact.","source_remedies":{"01":"_read/_load instantiate original _close_all/_finish factories before first owned IO. Returned local closures retain original native close/fstat, original slot getter/setter operations, class pointer and native exception/note/length operations. Actual cleanup avoids current module aliases/helpers/field descriptors; error paths attempt all and preserve exact primary+secondary. Successful closes mark only original descriptor slot -1. Failed handles remain in the cleanup failure traceback with native identities; no success/cleanup claim or retry queue.","02":"_open captures native close/stat/error operations before open, immediately protects the resulting FD through identity/constructor/list registration. Any unregistered failure closes through original native operation after original identity comparison; a receipt appended before an observer c_return failure is removed from the list before fallback, avoiding duplicate ownership. Registered receipts already contain native identity; no later fallible identity allocation gap.","03":"Finite capsule seals actually consumed _Handle/PortalAsset __new__, exact native metaclasses and original Handle/owner __setattr__. Constructor arguments are computed before final defining-origin check. No broader heap/library crawler or authority seam."},"controls":controls,"census":{"old_functions":12,"old_cases":39,"new_functions":5,"new_cases":40,"total_functions":17,"total_cases":79},"static_sha256":sha(static_path.read_bytes()),"static_result":"PASS2 Ruff/format/strictMypy +compile/AST ONLY","historical_static":["oldsource226127/old39UNRUN retained","repair001 ebae Ruff2/Mypy1","repair002 e3de Ruff1imports","repair003 7a21 PASS2 before additional affected source refinements","repair00456e0PASS2 before actual constructor setter/debt controls","repair0051cc5 Ruff1unusedfixture","repair006e181PASS2 before final _Handle argument-origin ordering","repair0078543 currentPASS2"],"preparation_refusals":"Two apply_patch context refusals before effect, exact expected formatter context corrected; no product execution implied.","review_limits":"Author source-remedy proof only. OPEN3 original retained; no self C0 or executed exploit/RED cure. All79 UNRUN. Other4/fixed3 exact and oldJS47/font/browser work not replayed/retagged.","remaining":"Root independent delta plus prior source6 review, qualified health198 dependency/serving claim, original PG/gates/actual79/build/wheel/HTTP/browser/native/provision/TLS/default/Phase6 OPEN."}
proofsha=put("SOURCE_PROOF.json",proof)
cp={"at":datetime.now(timezone.utc).isoformat(),"status":"FINAL_OPEN3_REPAIR_SOURCE_ONLY_HOLD_PENDING_INDEPENDENT_DELTA","source_paths6":sources,"other4_held":claim["other4_source6_held"],"fixed_existing3":claim["fixed_existing3"],"source_proof_sha256":proofsha,"static_sha256":sha(static_path.read_bytes()),"selectors_sha256":selectorssha,"new40_selectors_sha256":newselectorssha,"functions":17,"literal_cases":79,"old39_AST_exact":True,"runtime":"ALL79_UNRUN","effective6":oldcp["effective6"]}
cpsha=put("CHECKPOINT.json",cp)
print(json.dumps({"checkpoint":str(c/"CHECKPOINT.json"),"sha256":cpsha,"proof":proofsha,"selectors":selectorssha,"new40selectors":newselectorssha,"static":sha(static_path.read_bytes()),"source6":sources,"functions":17,"cases":79},indent=2))

