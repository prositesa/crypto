"""AST/source qualification only: no imports of production or tests, no native execution."""
import ast
import hashlib
import json
from pathlib import Path

WORK = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
CACHE = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/installed-projection-v1")
SOURCE = {
 "deploy/router/brain_startup_coordinator.py":"e84d3a9f3f09108c67429ee3f72ac6fc30aef921bcaf1718735a621ee0940cb8",
 "tests/unit/deploy/test_brain_startup_coordinator.py":"b38f056112abc0a825c76f67c24426b1178656189cbc99a8af52447490af29f7",
 "src/trader/sys/service/brain_installation.py":"b954b7dce017e577559e16ac6fe03a55c763b7d967d8ef0f4867aad9051e249b",
 "tests/unit/service/test_brain_installation.py":"32c627570b88b2bfb1d4b607d8e871ca89537ba87278f3494b9ec036ff8f2269",
}
def sha(data): return hashlib.sha256(data).hexdigest()
def defs(tree):
 result={}
 for node in tree.body:
  if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)): result[node.name]=node
  elif isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name): result[node.target.id]=node
  elif isinstance(node,ast.Assign):
   for name in node.targets:
    if isinstance(name,ast.Name): result[name.id]=node
 return result

trees={}
for name,pin in SOURCE.items():
 raw=(WORK/name).read_bytes()
 assert sha(raw)==pin,name
 assert b"\r" not in raw,name
 trees[name]=ast.parse(raw.decode("utf-8"))

before=json.loads((CACHE/"inputs-before.json").read_text(encoding="utf-8"))["source"]
inputs={name:sha((WORK/name).read_bytes()) for name in before}
changes={name:{"before":before[name],"now":value} for name,value in inputs.items() if before[name]!=value}
assert not changes,changes
image=defs(trees["deploy/router/brain_startup_coordinator.py"])
core=defs(trees["src/trader/sys/service/brain_installation.py"])
fields={"format","boot_id","time_namespace","published_mono_ns","observation_max_age_ms","release","observations"}
release={"sv","seq","bundle_sha256","table_sha256","receipt_sha256"}
observation={"format","provider_id","runner_uid","cli_uid","sv","seq","bundle_sha256","table_sha256","receipt_sha256","tree_pin_sha256","tree_sha256","cli_version","stdout_sha256","stderr_sha256","measured_mono_ns"}
for module in (image,core):
 assert ast.literal_eval(module["_FIELDS"].value.args[0])==fields
 assert ast.literal_eval(module["_RELEASE_FIELDS"].value.args[0])==release
 assert ast.literal_eval(module["_OBS_FIELDS"].value.args[0])==observation
 assert ast.literal_eval(module["PUBLIC_PATH"].value.args[0])=="/run/trader-brain-installed/providers.json"
 assert ast.literal_eval(module["BOOT_ID"].value.args[0])=="/proc/sys/kernel/random/boot_id"
 assert ast.literal_eval(module["TIME_NAMESPACE"].value.args[0])=="/proc/self/ns/time"
 identity=module["_file_identity"].body[0].value
 assert [field.attr for field in identity.elts]==["st_dev","st_ino","st_uid","st_gid","st_mode","st_nlink","st_size","st_mtime_ns","st_ctime_ns"]
 assert "TIME_NAMESPACE.readlink()" in ast.unparse(module["_time_namespace"])
 assert not any(isinstance(n,ast.ExceptHandler) for n in ast.walk(module["_time_namespace"]))
assert [a.arg for a in image["coordinate"].args.args]==["trusted_release","selections"]
assert not image["coordinate"].args.defaults
assert [a.arg for a in core["installed_specs"].args.args]==["clock"]
assert [a.arg for a in core["installed_specs"].args.kwonlyargs]==["max_age_ms"]
assert core["installed_specs"].args.kw_defaults==[None]
for node in ast.walk(trees["src/trader/sys/service/brain_installation.py"]):
 if isinstance(node,ast.ImportFrom):
  assert not (node.module or "").startswith(("deploy","trader_harness","trader_safebox"))
for node in ast.walk(trees["deploy/router/brain_startup_coordinator.py"]):
 if isinstance(node,ast.ImportFrom):
  assert not (node.module or "").startswith(("trader.","trader_domain","trader_harness","trader_safebox"))
observed_fields=defs(ast.parse((WORK/"src/trader_harness/supervisor/startup.py").read_text(encoding="utf-8")))["_OBSERVATION_FIELDS"]
assert ast.literal_eval(observed_fields.value.args[0])==observation

selectors={}
counts={}
for name,tree in trees.items():
 if not name.startswith("tests/"):continue
 selectors[name]=[]
 count=0
 for node in tree.body:
  if not isinstance(node,ast.FunctionDef) or not node.name.startswith("test_"):continue
  selectors[name].append(name+"::"+node.name)
  size=1
  for decorator in node.decorator_list:
   if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=="parametrize":
    names=ast.literal_eval(decorator.args[0])
    if isinstance(names,str):names=names.split(",")
    assert all(n.strip()!="request" for n in names)
    assert isinstance(decorator.args[1],(ast.List,ast.Tuple))
    size*=len(decorator.args[1].elts)
  count+=size
 counts[name]=count
assert counts=={"tests/unit/deploy/test_brain_startup_coordinator.py":10,"tests/unit/service/test_brain_installation.py":33},counts
cases=ast.literal_eval(defs(trees["tests/unit/deploy/test_brain_startup_coordinator.py"])["_ROOT_CASES"].value)
assert cases==("publish-refresh","custody","mutation","partial-write")
static=json.loads((CACHE/"final-static.json").read_text(encoding="utf-8"))
assert static["source"]==SOURCE
assert all(result["exit"]==0 for result in static["results"])
plans={"Brain":"854c7307d482689a702533fac15ff865ad89749dada4db6f35532d8b91f8b2aa","Linux":"39918b4daaacbcf41361c751b203d5510f044552c6d5f105a37810fe41c552da","SI":"fef05b2e40ea02e62e37617df66406fcff3d31e87b0574bfb7145f1d9bbddd9d"}
for name,pin in plans.items():
 rel={"Brain":"brain","Linux":"linux","SI":"si"}[name]
 assert sha((Path("C:/Users/NSDAA/CRYPTO/.cache")/(rel+"-design/PLAN.md")).read_bytes())==pin

receipt={
 "status":"STATIC_FROZEN_READY_NOT_NATIVE_ACCEPTANCE","claim":"070984013","source":SOURCE,
 "input_pins":inputs,"input_changes_since_preflight":changes,"effective_plans":plans,
 "schema":{"format":"brain.installation.v1","fields":sorted(fields),"release_fields":sorted(release),"observation_fields":sorted(observation),"canonical":"ASCII compact sorted JSON+LF; each nested observation is exact brain.startup.v1 DATA","byte_cap":65536},
 "custody":"fixed /run/trader-brain-installed/providers.json; root0:0 parent0755/file0444/nlink1; root protected nofollow ancestors; original parent identities and path/fd full9fields before/after; only atime excluded",
 "api":{"IMAGE":"coordinate(trusted_release: BrainRelease, selections: Mapping[str,str]) -> Path","Core":"installed_specs(clock: Clock, *, max_age_ms: int) -> Mapping[ProviderId,ProviderSpec]","pure_data_only":"decode_specs(bytes, *, now_mono_ns, boot_id, time_namespace, max_age_ms)"},
 "ordinary_selectors":selectors,"ordinary_literal_case_counts":counts,"ordinary_total":sum(counts.values()),
 "root_command":"python -m tests.unit.deploy.test_brain_startup_coordinator --root-native-installation <case>",
 "root_cases":list(cases),"root_status":"ROOT_INSTALLATION_PASS",
 "root_expected_control_counts":{"publish-refresh":2,"custody":1,"mutation":4,"partial-write":1},
 "root_fixture_prefix":"/run/brain-installation-fixture-","root_fixture_removed_required":True,
 "root_proof_limits":{"readonly_shared_mount_proven":False,"P0_proven":False,"provider_executed":False,"production_release_accepted":False},
 "static":static["results"],"native_run_by_worker":False,
 "required_ROOT_composition":[
  "Package fixed new IMAGE coordinator module and new Core module; add scoped filesystem/IO/import/manifest grants through ROOT-owned integration",
  "Provision separate nvme1/link/brain-installed mount at /run/trader-brain-installed: brain RW, Core RO, root0:0 dir0755; socket-only /run/trader-brain unchanged",
  "Qualify actual RO/P0 UID mapping plus same kernel boot_id/time namespace on RouterOS; no current target proof is asserted",
  "Resolve genuine explicit HUMAN model selections from authoritative settings; mandatory selections have no default and remain unproduced here",
  "Start real helper before coordinating VERSION probes, then declare requested runners only after coordinate succeeds; caller readiness/start barriers remain ROOT-owned",
  "Wire production_brain Specs input to installed_specs(clock,max_age_ms=trusted ceiling) with missing/unsafe/stale projection HELD; preserve charter/account/control prerequisites",
  "Refresh source-derived wheel/context after new modules and qualify exact changed scope; no old wheel/ARM evidence upgraded"
 ],
 "preserved_debt":["SI7 charter and genuine authenticated human acts","SI9 confirmed signed-export/sequence producer","actual model selections and official account/HOME context","full phase gates/integrated review/target release/deploy"],
}
out=CACHE/("source-"+SOURCE["deploy/router/brain_startup_coordinator.py"][:16]+"-"+SOURCE["src/trader/sys/service/brain_installation.py"][:16])
out.mkdir(exist_ok=True)
(out/"ready-static.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
(CACHE/"latest.json").write_text(json.dumps({"receipt":str(out/"ready-static.json"),"source":SOURCE},indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"receipt":str(out/"ready-static.json"),"counts":counts,"source":SOURCE},indent=2))
