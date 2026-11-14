from pathlib import Path
import ast, hashlib, json, subprocess
from datetime import datetime, timezone
R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p6-public-market-stream"
H=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
E=H/"public-market-sse-core-author-v1"
D=E/"checkpoint-003-final-source7"
assert not D.exists()
files=["src/trader_dash/core.py","src/trader_domain/health_wire.py","src/trader_domain/exchange_models.py","src/trader_domain/contract_family.py","src/trader_domain/market_models.py","src/trader_domain/market_quality.py","tests/unit/dash/test_core_market.py"]
sha=lambda b:hashlib.sha256(b).hexdigest()
static=E/"static-source7-002/RESULT.json"
st=json.loads(static.read_text(encoding="utf-8"))
assert all(v["exit"]==0 for v in st["checks"].values())
assert st["source_before_after_exact"]
raw={f:(W/f).read_bytes() for f in files}
assert st["sources"]=={f:sha(v) for f,v in raw.items()}
claim=json.loads((H/"public-market-sse-core-transport-claim-v1/CLAIM.json").read_text(encoding="utf-8"))
assert all(sha((R/f).read_bytes())==v for f,v in claim["effective_plan_hashes"].items())
assert all(sha((W/f).read_bytes())==claim["source9_before"][f] for f in claim["Root_architecture2"])
def maps(t):
 out={}
 for n in t.body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):out[n.name]=n
  if isinstance(n,ast.ClassDef):
   for q in n.body:
    if isinstance(q,(ast.FunctionDef,ast.AsyncFunctionDef)):out[n.name+"."+q.name]=q
 return out
def business(n):
 return not isinstance(n,(ast.Import,ast.ImportFrom)) and not(isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str)) and not(isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=="TYPE_CHECKING")
proof={}
for f in files[:-1]:
 old=(E/"before-source-v1"/f).read_bytes();new=raw[f]
 os=old.decode("utf-8").replace("\r\n","\n");ns=new.decode("utf-8").replace("\r\n","\n")
 ot,nt=ast.parse(os),ast.parse(ns);om,nm=maps(ot),maps(nt)
 exceptions={"PortalCoreClient.__init__","PortalCoreClient.close"} if f.endswith("trader_dash/core.py") else set()
 assert all(ast.dump(n,include_attributes=False)==ast.dump(nm[k],include_attributes=False) for k,n in om.items() if k not in exceptions),f
 if exceptions:
  candidate=ns.split("\n_MARKET_WIRE_ORIGINALS:")[0].rstrip("\n")+"\n"
  ct=ast.parse(candidate);c=next(n for n in ct.body if isinstance(n,ast.ClassDef) and n.name=="PortalCoreClient");ls=candidate.splitlines(keepends=True);edits=[]
  init=next(n for n in c.body if isinstance(n,ast.FunctionDef) and n.name=="__init__")
  added=[n for n in init.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Attribute) and n.target.attr=="_market_channel"];assert len(added)==1
  z=added[0];edits.append((sum(map(len,ls[:z.lineno-1])),sum(map(len,ls[:z.end_lineno])),""))
  n=next(n for n in c.body if isinstance(n,ast.FunctionDef) and n.name=="subscribe");edits.append((sum(map(len,ls[:n.lineno-1])),sum(map(len,ls[:n.end_lineno])),""))
  n=next(n for n in c.body if isinstance(n,ast.AsyncFunctionDef) and n.name=="close");o=om["PortalCoreClient.close"];ol=os.splitlines(keepends=True);edits.append((sum(map(len,ls[:n.lineno-1])),sum(map(len,ls[:n.end_lineno])),"".join(ol[o.lineno-1:o.end_lineno])))
  for a,z,v in sorted(edits,reverse=True):candidate=candidate[:a]+v+candidate[z:]
  candidate=candidate.replace("\n\n\n    async def close(self) -> None:","\n\n    async def close(self) -> None:",1)
 else:
  marker="\n# The stream purpose" if f.endswith("health_wire.py") else "\n# Original market-channel"
  assert ns.count(marker)==1
  candidate=ns.split(marker)[0].rstrip("\n")+"\n"
 first=next(n for n in ot.body if business(n));target=ast.dump(first,include_attributes=False);ct=ast.parse(candidate);match=next(n for n in ct.body if ast.dump(n,include_attributes=False)==target)
 obody="\n".join(os.split("\n")[first.lineno-1:]).rstrip("\n");nbody="\n".join(candidate.split("\n")[match.lineno-1:]).rstrip("\n")
 assert obody==nbody,f
 inverse="\n".join(os.split("\n")[:first.lineno-1])+"\n"+nbody+os[len(os.rstrip("\n")):]
 if b"\r\n" in old:inverse=inverse.replace("\n","\r\n")
 assert inverse.encode("utf-8")==old,f
 proof[f]={"before_sha256":sha(old),"after_sha256":sha(new),"old_functions_methods_AST_exact":len(om)-len(exceptions),"authorized_original_body_companions":sorted(exceptions),"wholebyte_inverse_exact":True,"inverse":"Remove exact new declaring/transport append, remove new subscribe + constructor field, restore original close body and import/type-only region and original newline spelling. All other original business suffix bytes exact."}
child=E/"newtest-child-v1/frozen/tests/unit/dash/test_core_market.py"
childraw=child.read_bytes();assert sha(childraw)=="3769d952edcff86bd5c7154c917bcf3b623c36611508d3ea4a606443ea429cb3"
current=raw[files[-1]].decode("utf-8")
neworacle='assert all((item.v, item.verb) == (1, "market.update") for item in updates)'
oldoracle='assert all(item.v == 1 and item.verb == "market.update" for item in updates)'
assert current.count(neworacle)==1
restored=current.replace(neworacle,oldoracle,1)
oldtests={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(childraw.decode("utf-8")).body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")}
newtests={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(restored).body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_")}
assert oldtests==newtests and len(oldtests)==15
selectors=[];census=[]
for n in ast.parse(current).body:
 if not isinstance(n,ast.FunctionDef) or not n.name.startswith("test_"):continue
 cases=1;params=[]
 for dec in n.decorator_list:
  if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
   names=ast.literal_eval(dec.args[0]);names=[x.strip() for x in names.split(",")] if isinstance(names,str) else list(names)
   assert "request" not in names and len(names)==len(set(names))
   assert isinstance(dec.args[1],(ast.List,ast.Tuple));count=len(dec.args[1].elts);assert count>0;cases*=count;params.append({"names":names,"literal_rows":count})
 selectors.append(files[-1]+"::"+n.name);census.append({"selector":selectors[-1],"literal_cases":cases,"params":params})
assert len(selectors)==15 and sum(x["literal_cases"] for x in census)==41
proof[files[-1]]={"before":"NEW_ABSENT_IN_ROOT_CLAIM","after_sha256":sha(raw[files[-1]]),"child_frozen_sha256":sha(childraw),"child15_test_AST_inverse_exact":True,"literal_cases_before_after":41,"parent_test_only_companions":"canonical fifth close-factory graph pointer + native role typed observation; one equivalent (v,verb) tuple equality replacing boolean conjunction solely for strict literal-flow Mypy; all payloads/oracles retained."}
assert all((W/f).read_bytes()==b for f,b in raw.items())
D.mkdir(parents=True)
for f,b in raw.items():p=D/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
(D/"SOURCE_PROOF.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
(D/"SELECTORS.json").write_text(json.dumps(selectors,indent=2)+"\n",encoding="utf-8")
(D/"CENSUS.json").write_text(json.dumps({"functions":15,"literal_cases":41,"reserved_request":False,"runtime":"UNRUN","rows":census},indent=2)+"\n",encoding="utf-8")
(D/"STATIC_RESULT.json").write_bytes(static.read_bytes())
metadata={"status":"FROZEN_SOURCE7_STATIC_PASS_RUNTIME_UNRUN_NOT_HTTP_NATIVE_PHASE_ACCEPTANCE","at_utc":datetime.now(timezone.utc).isoformat(),"source7":{f:sha(v) for f,v in raw.items()},"source_proof_sha256":sha((D/"SOURCE_PROOF.json").read_bytes()),"static_sha256":sha(static.read_bytes()),"selectors_sha256":sha((D/"SELECTORS.json").read_bytes()),"census_sha256":sha((D/"CENSUS.json").read_bytes()),"functions":15,"literal_cases":41,"Root_architecture2_held":{f:claim["source9_before"][f] for f in claim["Root_architecture2"]},"effective_plan_hashes":claim["effective_plan_hashes"],"preserved_static_refusals":["producer4-001","producer4-002","source6-001","source6-002","source7-001"],"workflow_refusal":"checkpoint-002-source6-wip/WORKFLOW_REFUSAL.json 7d3d9bff; no HF/Git/source effects","debts":["Root original raw scanner + exact fourth-purpose architecture2 pending","Independent integrated source review and current exact-source pregate/meaningful Linux tests UNRUN","Actual native1001/1002/default/cohort/HTTP paired STREAM/idle revoke/SSE formatting/redaction/fullL12 payloads/final whole gates/train/merge/release/full6 OPEN"]}
(D/"CHECKPOINT.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"checkpoint":str(D/"CHECKPOINT.json"),"sha256":sha((D/"CHECKPOINT.json").read_bytes()),"source_proof":metadata["source_proof_sha256"],"selectors":metadata["selectors_sha256"],"source7":metadata["source7"]},indent=2))
