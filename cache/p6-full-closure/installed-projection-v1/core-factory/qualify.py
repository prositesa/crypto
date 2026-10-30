"""Source/ABI/selector proof only; no imports, collection or native tests."""
import ast
import copy
import hashlib
import json
from pathlib import Path
WORK=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CACHE=Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/installed-projection-v1/core-factory")
PRE=CACHE/"preimage-446e8e8c2"
SOURCE={"src/trader/sys/service/brain.py":"edd0a67fcafeeb90c1da36cab869db28f1b94ad8c7fe284bfc3dfb2e557786c9","tests/unit/service/test_brain_installation_factory.py":"86bee8960e9383294792c1fe4a4b0bf0a2e303e283f594f846ad27ddcbd86bdc"}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def defs(tree):
 result={}
 for node in tree.body:
  if isinstance(node,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef)):result[node.name]=node
  elif isinstance(node,ast.Assign):
   for target in node.targets:
    if isinstance(target,ast.Name):result[target.id]=node
 return result
initial=json.loads((PRE/"inputs.json").read_text(encoding="utf-8"))
assert initial["new_test_absent"] is True
for name,pin in initial["source"].items():
 if name not in SOURCE:assert sha((WORK/name).read_bytes())==pin,name
for name,pin in SOURCE.items():
 raw=(WORK/name).read_bytes();assert sha(raw)==pin,name;assert b"\r" not in raw;ast.parse(raw.decode("utf-8"))
oldtext=(PRE/"brain.py").read_text(encoding="utf-8");text=(WORK/"src/trader/sys/service/brain.py").read_text(encoding="utf-8")
old=defs(ast.parse(oldtext));current=defs(ast.parse(text))
for name,node in old.items():
 if name!="production_brain":
  assert dump(node)==dump(current[name]),name
  assert ast.get_source_segment(oldtext,node)==ast.get_source_segment(text,current[name]),name
assert set(current)-set(old)=={"_installation_specs","_INSTALLATION_MAX_AGE_MS"}
assert ast.literal_eval(current["_INSTALLATION_MAX_AGE_MS"].value)==300000
contract=json.loads(Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/runtime-transport-policy-v1/contract-defaults.json").read_text(encoding="utf-8"))
assert contract["observation_max_age_ms"]==300000
factory=copy.deepcopy(current["production_brain"])
assert [arg.arg for arg in factory.args.args]==["settings","clock","log"] and not factory.args.defaults
insert=next(n for n in factory.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="specs" for t in n.targets))
assert ast.unparse(insert)=="specs = _installation_specs(clock, log)"
factory.body.remove(insert)
call=next(n for n in ast.walk(factory) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="BrainRuntime")
assert ast.unparse(call.args[3])=="specs"
call.args[3]=ast.Name(id="SPECS",ctx=ast.Load())
assert dump(factory)==dump(old["production_brain"])
body=ast.unparse(current["production_brain"])
assert body.index("_native_group()")<body.index("snapshot(settings)")<body.index("_installation_specs(clock, log)")<body.index("_private_child(")<body.index("BrainJournal.open(")
helper=current["_installation_specs"]
assign=helper.body[0]
assert isinstance(assign,ast.Assign) and isinstance(assign.value,ast.DictComp)
assert ast.unparse(assign.value.value)=="replace(spec, tree_sha256=None)"
assert ast.unparse(assign.value.generators[0].iter)=="SPECS.items()"
handlers=[n for n in ast.walk(helper) if isinstance(n,ast.ExceptHandler)]
assert len(handlers)==1 and ast.unparse(handlers[0].type)=="InstallationUnavailableError" and handlers[0].name is None
helpertext=ast.unparse(helper)
assert "installed_specs(clock, max_age_ms=_INSTALLATION_MAX_AGE_MS)" in helpertext
assert "catalog.update(observed)" in helpertext
assert "state='INSTALLATION_UNAVAILABLE'" in helpertext and "provider_readiness='UNVERIFIED'" in helpertext
assert all(x not in helpertext for x in ("refuse_configuration", "_broken", "_set_state", "str(error)", "charter_hash"))
for node in ast.walk(ast.parse(text)):
 if isinstance(node,ast.ImportFrom):assert not (node.module or "").startswith(("deploy","trader_harness","trader_safebox"))
reader=ast.parse((WORK/"src/trader/sys/service/brain_installation.py").read_text(encoding="utf-8"))
readfn=defs(reader)["installed_specs"]
assert [a.arg for a in readfn.args.args]==["clock"] and [a.arg for a in readfn.args.kwonlyargs]==["max_age_ms"] and readfn.args.kw_defaults==[None]

test=ast.parse((WORK/"tests/unit/service/test_brain_installation_factory.py").read_text(encoding="utf-8"))
selectors=[];count=0
for node in test.body:
 if not isinstance(node,ast.FunctionDef) or not node.name.startswith("test_"):continue
 selectors.append("tests/unit/service/test_brain_installation_factory.py::"+node.name)
 size=1
 for decorator in node.decorator_list:
  if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=="parametrize":
   names=ast.literal_eval(decorator.args[0]);names=names.split(",") if isinstance(names,str) else names
   assert all(n.strip()!="request" for n in names)
   assert isinstance(decorator.args[1],(ast.List,ast.Tuple));size*=len(decorator.args[1].elts)
 count+=size
assert len(selectors)==6 and count==11
oldselectors=["tests/unit/brain/test_admin.py::test_production_component_binds_same_admin_on_existing_core_socket_and_releases_all_owners","tests/unit/brain/test_pack_store.py::test_production_factory_binds_single_real_pack_owner_and_releases_on_failure"]
for selector in oldselectors:
 name,function=selector.split("::");assert function in defs(ast.parse((WORK/name).read_text(encoding="utf-8")))
static=json.loads((CACHE/"static-current.json").read_text(encoding="utf-8"));assert static["source"]==SOURCE
assert all(item["exit"]==0 and sha(Path(item["log"]).read_bytes())==item["log_sha256"] for item in static["results"])
plans={"Brain":"854c7307d482689a702533fac15ff865ad89749dada4db6f35532d8b91f8b2aa","Linux":"39918b4daaacbcf41361c751b203d5510f044552c6d5f105a37810fe41c552da","SI":"fef05b2e40ea02e62e37617df66406fcff3d31e87b0574bfb7145f1d9bbddd9d"}
for label,pin in plans.items():
 directory={"Brain":"brain","Linux":"linux","SI":"si"}[label]
 assert sha((Path("C:/Users/NSDAA/CRYPTO/.cache")/(directory+"-design/PLAN.md")).read_bytes())==pin
receipt={
 "status":"SOURCE_STATIC_FROZEN_READY_NATIVE_UNRUN","claim":"446e8e8c2","source":SOURCE,
 "effective_plans":plans,"preflight_dependency_pins":{name:pin for name,pin in initial["source"].items() if name not in SOURCE},
 "reader_pin_before_after_static":initial["source"]["src/trader/sys/service/brain_installation.py"],
 "dependency_changes":[],"old_functions_classes_constants_byte_AST_held_except":["production_brain"],
 "production_factory_old_AST_exact_after_only_removing_spec_load_and_restoring_SPECS_argument":True,
 "contract":"Same ownedClock/ROOTengineering300000 before journal. Clear every compiled tree, overlay protected reader rows only. Typed installation refusal fixed UNVERIFIEDlog; keep model-validation catalog/admin. No defaultmodel/charter/account/canary/READY/bookstate or broad exception mask.",
 "static_reused_after_no_further_source_change":static["results"],
 "new_selectors":selectors,"new_literal_case_count":count,"reserved_request_parameter_names":[],
 "direct_affected_old_selectors":oldselectors,"direct_affected_old_literal_cases":3,
 "test_evidence_limits":"Ordinary test UID/path and projection-DATA seams explicitly declared; actual Runtime/Journal/PackStore/SettingsFile/Admin/locks and loopback listener used. HELLO uid is policy input, not kernel SO_PEERCRED proof. No provider/native1001/RO/P0/approval acceptance.",
 "native_run_by_worker":False,"production_release_accepted":False,
 "remaining":[
  "ROOT new11 and directly affected3 native qualification, changed import/architecture input checks and same integrated review",
  "Unmocked CoreUID1001/group and actual brainRW/CoreRO/P0/kernel-clock compatibility remain separate required proof; reader may advance under ROOT/Signed lease and requires dependency requalification",
  "Genuine observed projection/HUMANmodel selection producer/helper startup caller remains required, no desired pin fallback",
  "Factory snapshots installation at startup; no live install refresh API introduced",
  "Registry-supported future providers without existing SPECS remain unavailable; no invented ProviderSpec or silently discarded HUMAN model config",
  "SI7 charter owner/hash and official account/STATUS/canary/HOME/control/SI9 ports remain explicit prerequisites",
  "Full gates/target/verified merge/release/deploy and whole phase6 remain OPEN"
 ]
}
out=CACHE/("source-"+SOURCE["src/trader/sys/service/brain.py"][:16]+"-"+SOURCE["tests/unit/service/test_brain_installation_factory.py"][:16]);out.mkdir(exist_ok=True)
(out/"ready-static.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
(CACHE/"latest.json").write_text(json.dumps({"receipt":str(out/"ready-static.json"),"source":SOURCE},indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"receipt":str(out/"ready-static.json"),"source":SOURCE,"selectors":selectors,"cases":count},indent=2))
