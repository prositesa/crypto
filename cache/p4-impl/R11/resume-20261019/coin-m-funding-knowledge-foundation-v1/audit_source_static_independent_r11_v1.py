"""Independent artifact/source review only; no tool rerun or product import."""
import ast
import copy
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
assert ROOT.name=="CRYPTO"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
dump=lambda n:ast.dump(n,include_attributes=False)
packetpath=HERE/"source-static-packet-v4.json"
assert sha(packetpath)=="9a8b3acee6141dbc11e20866baa6a4c7df82b20aa3d9ea531b8ff372365d4de9"
p=read(packetpath)
assert len(p["candidate_pins"])==9 and len(p["preimage_pins"])==7 and len(p["evidence_pins"])==541 and len(p["external_pins"])==3
for rel,h in p["evidence_pins"].items():
 q=(HERE/rel).resolve();assert q.is_relative_to(HERE) and sha(q)==h
for rel,h in p["external_pins"].items():assert sha(ROOT/rel)==h
for rel,h in p["preimage_pins"].items():assert sha(ROOT/rel)==h==sha(HERE/"preimages"/rel)
for rel,h in p["candidate_pins"].items():assert sha(HERE/"candidates-v4"/rel)==h
records=[]
addnames={"_ObservedJson","FundingHistoryObservation","_BODY_SHA256_HEX_CHARS","RULE_OBSERVATION_MISSING","RULE_OBSERVATION_SIGNED"}
addmethods={"get_observed","fetch_coin_m_funding_history_observed","_get_observed"}
for rel,h in p["preimage_pins"].items():
 before=ast.parse((HERE/"preimages"/rel).read_bytes(),filename=rel)
 offered=ast.parse((HERE/"candidates-v4"/rel).read_bytes(),filename=rel)
 tree=copy.deepcopy(offered)
 for n in list(tree.body):
  name=getattr(n,"name",None)
  if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):name=n.target.id
  if name in addnames:tree.body.remove(n)
  elif isinstance(n,ast.ImportFrom):
   additions={"sha256","FundingHistoryObservation","_ObservedJson"}
   if rel=="src/trader/adapters/binance/client.py":additions.add("dataclass")
   n.names=[a for a in n.names if a.name not in additions]
   if not n.names:tree.body.remove(n)
 for cls in [n for n in tree.body if isinstance(n,ast.ClassDef)]:
  cls.body=[n for n in cls.body if getattr(n,"name",None) not in addmethods]
  if cls.name=="HttpResponse":
   fields=[n for n in cls.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="body_available_mono_ns"]
   assert len(fields)==1
   assert dump(fields[0])==dump(ast.parse('body_available_mono_ns: int | None = Field(default=None, exclude_if=lambda value: value is None)').body[0])
   cls.body.remove(fields[0])
  if cls.name not in {"Httpx2Transport","StdlibHttpTransport"}:continue
  oldcls=next(n for n in before.body if isinstance(n,ast.ClassDef) and n.name==cls.name)
  oldfn=next(n for n in oldcls.body if getattr(n,"name",None)=="_collect")
  newfn=next(n for n in cls.body if getattr(n,"name",None)=="_collect")
  assert len(newfn.body)==len(oldfn.body)+2
  assert [dump(n) for n in newfn.body[:-3]]==[dump(n) for n in oldfn.body[:-1]]
  expected=ast.parse('frozen_body = bytes(body)\nbody_available_mono_ns = self._clock.monotonic_ns()').body
  assert [dump(n) for n in newfn.body[-3:-1]]==[dump(n) for n in expected]
  original_return=copy.deepcopy(oldfn.body[-1])
  assert isinstance(original_return,ast.Return) and isinstance(original_return.value,ast.Call)
  call=original_return.value
  for kw in call.keywords:
   if kw.arg=="body":kw.value=ast.Name(id="frozen_body",ctx=ast.Load())
   if kw.arg=="elapsed_ms":kw.value.left.left=ast.Name(id="body_available_mono_ns",ctx=ast.Load())
  call.keywords.append(ast.keyword(arg="body_available_mono_ns",value=ast.Name(id="body_available_mono_ns",ctx=ast.Load())))
  assert dump(newfn.body[-1])==dump(original_return)
  newfn.body=copy.deepcopy(oldfn.body)
 if rel.startswith("tests/"):
  hits=[]
  for n in ast.walk(tree):
   if isinstance(n,ast.Set):
    for x in list(n.elts):
     if isinstance(x,ast.Constant) and x.value=="fetch_coin_m_funding_history_observed":n.elts.remove(x);hits.append(x)
  assert len(hits)==1
 assert dump(tree)==dump(before),rel
 records.append({"path":rel,"whole_original_module_AST_exact_after_declared_inverse":True,"original_assert_nodes":sum(isinstance(n,ast.Assert) for n in ast.walk(before)),"candidate_sha256":p["candidate_pins"][rel]})

ruff=read(HERE/"statics-v3-v4/receipt.json")
assert len(ruff)==9
for i,row in enumerate(ruff):
 assert row["v4_sha256"]==p["candidate_pins"][row["path"]] and row["v4_findings"]==[]
 for run in row["runs"]:
  label=run["label"]
  for stream in ("stdout","stderr"):assert sha(HERE/f"statics-v3-v4/{i}-{label}.{stream}")==run[stream+"_sha256"]
  if label in {"v4-check","v4-format"}:assert run["exit"]==0
  if label=="v4-check":assert json.loads((HERE/f"statics-v3-v4/{i}-{label}.stdout").read_bytes())==[]
 assert {r["label"] for r in row["runs"]}>={"v4-check","v4-format"}
strict=read(HERE/"mypy-v4/receipt.json")
assert strict["exit"]==0 and strict["candidate"]==p["candidate_pins"] and len(strict["pins"])==128
for stream in ("stdout","stderr"):assert sha(HERE/f"mypy-v4/{stream}.txt")==strict[stream+"_sha256"]
assert (HERE/"mypy-v4/stdout.txt").read_text().strip()=="Success: no issues found in 9 source files"
assert "--strict" in strict["command"] and "--follow-imports=silent" in strict["command"]
for rel,rec in strict["pins"].items():
 assert sha(HERE/"mypy-v4/closure"/rel)==rec["sha256"]
 if rec["candidate"]:assert rec["sha256"]==p["candidate_pins"][rel]
 else:assert sha(ROOT/rel)==rec["sha256"]==rec["actual_preimage"]
assert sha(HERE/"mypy-v4/closure/pyproject.toml")==strict["pyproject_sha256"]==sha(ROOT/"pyproject.toml")
hyg=read(HERE/"hyg-scope-v4/receipt.json")
assert len(hyg["records"])==6 and all(r["original"]==r["candidate"] and r["new_findings"]==[] for r in hyg["records"])
assert sum(len(r["original"]) for r in hyg["records"])==3
for rel,h in hyg["helper_pins"].items():assert sha(HERE/"hyg-scope-v4/helpers"/rel)==h==sha(ROOT/rel)
assert len(hyg["helper_pins"])==7
tests=[]
for rel in set(p["candidate_pins"])-set(p["preimage_pins"]):
 tree=ast.parse((HERE/"candidates-v4"/rel).read_bytes(),filename=rel)
 counts={}
 for n in tree.body:
  if not isinstance(n,ast.FunctionDef) or not n.name.startswith("test_"):continue
  cases=2 if any(a.arg=="harness" for a in n.args.args) else 1
  for d in n.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":cases*=len(d.args[1].elts)
  counts[n.name]=cases
 tests.append({"path":rel,"families":len(counts),"static_case_forecast_not_collected":sum(counts.values()),"assert_nodes":sum(isinstance(n,ast.Assert) for n in ast.walk(tree))})
assert sorted(t["static_case_forecast_not_collected"] for t in tests)==[12,28] and sum(t["assert_nodes"] for t in tests)==79
out=HERE/"source-static-independent-peer-r11-v1.json"
assert not out.exists()
result={"status":"INDEPENDENT_CACHE_FACTS9_SOURCE_STATIC_CLEAR_READY_FOR_ROOT_ACTUAL_REVIEW_NOT_RUNTIME_ACCEPTANCE","reviewer":"r11_feasibility / SAME root claim / 01a16039","packet_sha256":sha(packetpath),"evidence541_and_external3_recomputed_exact":True,"actual7_source_test_preimages_exact_now":True,"candidate9_raw_pins_exact":p["candidate_pins"],"independent_inverse7":records,"new_tests":tests,"final_Ruff_check9_and_format9_raw_all_exit0":True,"strict9_original_closure128_raw_exit0":True,"strict_tool_environment":"Original host Windows .venv static run; no claim this was an immutable Linux runtime/gate or full-repository mypy.","original_HYG_scope_helpers7_raw_exact":True,"original_raw_HYG_scope_findings3_new0":True,"all_new_source_and_test_bodies_read":True,"findings":[],"bounded_source_conclusions":["Original body/head/cap/length operations precede one immutable bytes freeze and one reused existing end sample in both collectors.","Unsigned get_observed performs one original request/admission/send/interpret; private shallow response snapshot and local immutable body are held before budget/status/header callbacks, so the declared offered-response mutation cannot change decoded bytes/hash association.","Status/ban/header effects precede missing metadata refusal. Existing get/history/risk/quality/source lifecycle and original parser functions remain exact.","K_page is read after complete page parse, without UTC. New frozen records validate only exact supplied shapes/numeric order/digest and hide values in repr.","NEWtests meaningfully cover real loopback bounds, one collector end reading, oversize refusal before freeze, signed/absent/backwards metadata, original status effects, delayed parse, raw-byte SHA, response mutation, one GET and concurrent invocation-local association.","Optional None serialization exclusion preserves old default dump/repr while the optional schema property is explicitly additive. This does not supply native/source authority."],"unresolved_KCF01":True,"qualification":"Body/page readings and SHA remain supplied UNQUALIFIED facts. Original native transport/Clock coordinate/UTC/freshness/currentness/admin/rootCAS/financial ingestion authority are not established by these DTOs, shallow copy, numeric order or these tests.","preserved_RED":"Earlier Ruff/strict/style epochs remain in the pinned541; only final v4 checks are accepted here. No product runtime epoch exists.","functional_import_collection_rerun_or_network_by_this_reviewer":0,"actual_source_docs_memory_git_sync_changed":False,"actual_or_full_R11_acceptance":False}
out.write_bytes((json.dumps(result,indent=2)+"\n").encode())
print(json.dumps({"output":str(out),"sha256":sha(out),"evidence":541,"external":3,"inverse":7,"new_forecast":40,"runtime":0}))
