"""SI4 finite campaign source/identity/oracle controls. No product imports/native work."""
import ast,base64,hashlib,importlib.util,json,os,re,stat,sys
from pathlib import Path,PurePosixPath
sys.dont_write_bytecode=True

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def gate_module(source):
    name = "si4_mutation_frozen_linux_gate"
    spec = importlib.util.spec_from_file_location(name, source / "scripts/linux_gate.py")
    require(spec is not None and spec.loader is not None, "gate import spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def inventory(root, pruned):
    result = {}
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "source directory symlink")
        for name in sorted(names):
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "nonregular source")
            result[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return result

def verify_pins(root, pins):
    for name, digest in pins.items():
        path = root / name
        require(path.is_relative_to(root) and not path.is_symlink() and path.is_file(), "invalid pinned file: " + name)
        require(sha(path.read_bytes()) == digest, "pin mismatch: " + name)

def node_matches(node, selector):
    return node == selector or node.startswith(selector + "[")

def selector_ast(source, selector):
    path, _, node = selector.partition("::")
    target = source / path
    require(target.is_relative_to(source) and target.is_file(), "unknown selected path: " + path)
    tree = ast.parse(target.read_text(encoding="utf-8"), filename=path)
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in function.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
                continue
            names = dec.args[0] if dec.args else next((k.value for k in dec.keywords if k.arg == "argnames"), None)
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [s.strip() for s in names.value.split(",")]
            elif isinstance(names, (ast.Tuple, ast.List)):
                values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
            else:
                continue
            require("request" not in values, "pytest reserved parameter request: " + path)
    require(bool(node) and "::" not in node, "function-only SI4 selector expected")
    name = node.split("[", 1)[0]
    require(sum(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name for x in tree.body) == 1,
            "unknown literal function: " + selector)

def qualify(report, observation, code, expected, *, kill, predicate=None):
    problems = []
    outcomes = report.get("outcomes", {})
    if observation.get("exit_status") != code:
        problems.append("control recorder exit mismatch")
    if code != (1 if kill else 0) or report.get("exit_status") != code:
        problems.append("unexpected pytest exit")
    if any(value for key, value in outcomes.items() if key not in {"passed", "failed"}):
        problems.append("collection/error/skip/xfail outcome")
    if report.get("deselected") != 0 or report.get("skips"):
        problems.append("skip or deselection")
    collected = observation.get("collected", [])
    calls = observation.get("calls", [])
    if len(collected) != len(set(collected)) or set(collected) != set(expected):
        problems.append("collected identity differs")
    if len(calls) != len(expected) or {c.get("id") for c in calls} != set(expected):
        problems.append("call identity differs")
    if any(c.get("outcome") not in {"passed", "failed"} for c in calls):
        problems.append("nonterminal call outcome")
    failed = [c for c in calls if c.get("outcome") == "failed"]
    recorded = report.get("failures", [])
    if outcomes.get("passed", 0) != sum(c.get("outcome") == "passed" for c in calls):
        problems.append("passed outcome recorder mismatch")
    if kill:
        if not failed or outcomes.get("failed", 0) != len(failed):
            problems.append("no named assertion failure")
        if any(not c.get("assertion_failure", False) for c in failed):
            problems.append("unexpected exception is not a causal assertion kill")
        if predicate not in {"AssertionError", "Failed: DID NOT RAISE"}:
            problems.append("exact declared predicate missing")
        if any(c.get("predicate") != predicate for c in failed):
            problems.append("failed CALL differs from exact declared causal predicate")
        if any(f.get("kind") != "failed" or f.get("id") not in {c.get("id") for c in failed} for f in recorded):
            problems.append("unrelated recorded failure")
        if len(recorded) != len(failed):
            problems.append("failure recorder mismatch")
    elif failed or recorded or outcomes.get("passed", 0) != len(expected):
        problems.append("restored baseline is not completely green")
    return problems

def normalize_recorders(report, observation, expected_inventory):
    """Bind relative pytest IDs to observed native item paths; never suffix-match."""
    root = observation.get("pytest_root")
    config = observation.get("pytest_config", {})
    allowed = {".": "pyproject.toml", "tests/safebox": "tests/safebox/pytest.ini"}
    require(root in allowed and config.get("path") == allowed[root], "unqualified pytest root/config")
    require(config["path"] in expected_inventory and bool(re.fullmatch("[0-9a-f]{64}", config.get("sha256", ""))) and config["sha256"] == expected_inventory[config["path"]], "pytest config source identity differs")
    collected = observation.get("collected", [])
    origins = observation.get("node_origins", {})
    require(isinstance(collected, list) and len(collected) == len(set(collected)) and set(origins) == set(collected), "raw node origin bijection differs")
    mapped = {}
    for raw in collected:
        origin = origins[raw]
        path = origin.get("path")
        require(isinstance(path, str) and "\\" not in path and not PurePosixPath(path).is_absolute() and ".." not in PurePosixPath(path).parts and PurePosixPath(path).as_posix() == path, "unsafe node source path")
        require(path in expected_inventory and path.startswith("tests/") and path.endswith(".py") and bool(re.fullmatch("[0-9a-f]{64}", origin.get("sha256", ""))) and origin["sha256"] == expected_inventory[path], "actual node file is not the exact trial source")
        prefix = "" if root == "." else root + "/"
        require(path.startswith(prefix), "actual test is outside observed pytest root")
        filename, sep, suffix = raw.partition("::")
        require(sep and suffix and filename == path[len(prefix):], "raw node path is not relative to actual observed root")
        mapped[raw] = path + "::" + suffix
    require(len(set(mapped.values())) == len(mapped), "canonical node identity collision")
    normal_observation = json.loads(json.dumps(observation))
    normal_observation["raw_to_canonical"] = mapped
    normal_observation["collected"] = [mapped[n] for n in collected]
    for call in normal_observation.get("calls", []):
        require(call.get("id") in mapped, "call missing exact collected origin")
        call["id"] = mapped[call["id"]]
    normal_report = json.loads(json.dumps(report))
    for failure in normal_report.get("failures", []):
        require(failure.get("id") in mapped, "official failure missing exact collected origin")
        failure["id"] = mapped[failure["id"]]
    return normal_report, normal_observation

def source_directories(root, pruned):
    # Count the root explicitly, matching the archived155-directory convention.
    result = ["."]
    for current, directories, _ in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            path = Path(current) / name
            require(not path.is_symlink(), "source directory symlink")
            result.append(path.relative_to(root).as_posix())
    return sorted(result)

SOURCE_HEAD="ca7e9f35b5fff86c3af1a383e73a2f24c9516a69"
ZIP_SHA="daa8b7f118d347973556406b23c3458587fa468c78c6de86499adfb19b6afd89"
MANIFEST_SHA="9779623cf0a0ba7ea98cab4eb4e9cebf4fb25ae2116a289fad603fa9d9be0644"
PAYLOAD_SHA="2cce8bb29e24e994ad0ac05831b98d32d266d75285bc7957a2bb46b725ca9006"
APPROVED_GATE_BUNDLE="ccf4ca10e120d9a7301a8acd315071476ed4ff2c9d89c081c6a6e832f4c2a87b"
BUNDLE=("controller.py","inner.py","strict_plugin.py","si4_common.py","payload.json","proofs.json","provenance.json")
PROOF_NAMES={"root-bundle","root-controls","root-release","root-adapter-review","source-own4-review","full-summary","pytest-A-log","pytest-B-log","tools-log","arm-summary","arm-log"}
def bundle_pins(control):
 return {name:sha((control/name).read_bytes())for name in BUNDLE}
def payload_at(control):
 require(sha((control/"payload.json").read_bytes())==PAYLOAD_SHA,"reviewed exact22 catalog differs")
 payload=load(control/"payload.json")
 items=payload["candidates"]
 require(payload["source"]==SOURCE_HEAD and len(items)==payload["candidate_count"]==22,"exact22 source scope differs")
 require(len({x["id"]for x in items})==22,"duplicate mutation ID")
 require(all(x["native_status"]=="NOTRUN_CANDIDATE_NOT_KILLED"for x in items),"payload is not reviewed prepared catalog")
 return payload,sorted({x["selector"]for x in items})
def source_contract(archive):
 manifest=load(archive/"manifest.json");source=archive/"source"
 require(sha((archive/"manifest.json").read_bytes())==MANIFEST_SHA,"source manifest differs")
 require(manifest["head"]==SOURCE_HEAD and len(manifest["files"])==1546,"source head/count differs")
 require(sha((archive/"source.zip").read_bytes())==manifest["archive_sha256"]==ZIP_SHA,"sourceZIP differs")
 gate_path=source/"scripts/linux_gate.py"
 require(gate_path.is_file()and not gate_path.is_symlink()and sha(gate_path.read_bytes())==manifest["files"]["scripts/linux_gate.py"],"frozen gate pin mismatch before import")
 gate=gate_module(source)
 require(inventory(source,gate.PRUNED_DIRECTORIES)==manifest["files"],"all source bytes/inventory differs")
 require(not gate.ALLOWED_NONWINDOWS_SKIPS and gate.PASSED_FLOOR==15800,"official strict judge differs")
 return manifest,source,gate
def mutated_files(source,item):
 path=source/item["source_path"];original=path.read_bytes()
 require(sha(original)==item["source_sha256"],"mutation source before differs")
 text=original.decode("utf-8")
 old,new=item["exact_before"],item["exact_after"]
 if item["function"]=="ARM64_SPOT_TESTS literal":
  require(item["id"]=="M22_ARM_ATOMIC_REGISTRATION_REMOVED"and text.count(old)==1,"ARM metadata mutation differs")
  result=text.replace(old,new,1)
 else:
  nodes=ast.parse(text).body
  for part in item["function"].split("."):
   node=next(n for n in nodes if isinstance(n,(ast.FunctionDef,ast.ClassDef))and n.name==part)
   nodes=node.body
  require(sha(ast.dump(node,include_attributes=False).encode("utf-8"))==item["function_AST_sha256"],"owned function AST differs")
  segment=ast.get_source_segment(text,node);require(segment.count(old)==1 and old!=new,"mutation anchor absent/ambiguous")
  offsets=[0]
  for line in text.splitlines(keepends=True):offsets.append(offsets[-1]+len(line))
  start=offsets[node.lineno-1]+node.col_offset;end=offsets[node.end_lineno-1]+node.end_col_offset
  result=text[:start]+segment.replace(old,new,1)+text[end:]
 data=result.encode("utf-8");ast.parse(result,filename=item["source_path"])
 require(sha(data)==item["mutant_source_sha256"]and data!=original,"exact mutant bytes differ")
 return {item["source_path"]:data}
def proof_documents(control,check_original=False):
 document=load(control/"proofs.json")
 require(document.get("status")=="BOUND_ACTUAL_GREEN_FULL_AB_AND_ARM46","actual full/ARM baseline not bound")
 require(set(document["entries"])==PROOF_NAMES,"baseline proof inventory differs")
 values={};raw={}
 for name,item in document["entries"].items():
  data=base64.b64decode(item["bytes_b64"],validate=True)
  require(sha(data)==item["sha256"],"frozen proof differs:"+name)
  if check_original:
   path=Path(item["path"]).resolve()
   root=Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024").resolve()
   require(path.is_relative_to(root)and path.is_file()and sha(path.read_bytes())==item["sha256"],"actual original proof differs:"+name)
  raw[name]=data
  if not name.endswith("-log"):values[name]=json.loads(data.decode("utf-8"))
 return document,values,raw
def validate_baseline(control,archive,check_original=False):
 manifest,source,gate=source_contract(archive)
 proofs,values,raw=proof_documents(control,check_original)
 require(sha(raw["root-bundle"])==APPROVED_GATE_BUNDLE,"approved gate bundle differs")
 gate_bundle=values["root-bundle"];controls=values["root-controls"];release=values["root-release"];review=values["root-adapter-review"]
 require(gate_bundle["files"]["controls.json"]==sha(raw["root-controls"])and gate_bundle["files"]["mutation-catalog.json"]==PAYLOAD_SHA,"root controls/payload binding differs")
 require(review["status"]=="CLOSED"and review["findings_count"]==0 and review["source"]==SOURCE_HEAD and review["bundle_sha256"]==APPROVED_GATE_BUNDLE,"ROOT adapter review not closed")
 require(release["authority"]=="ROOT"and release["source"]==SOURCE_HEAD and release["bundle_sha256"]==APPROVED_GATE_BUNDLE,"ROOT full/ARM release differs")
 require(release["independent_review"]["sha256"]==sha(raw["root-adapter-review"]),"ROOT review/release linkage differs")
 owned=values["source-own4-review"]
 require(owned["status"]=="CLOSED"and owned["findings_count"]==0 and owned["source_head"]==SOURCE_HEAD and owned["source_zip_sha256"]==ZIP_SHA,"source integrated OWN4 review differs")
 require(gate_bundle["files"]["independent-own4-review-by-si2.json"]==sha(raw["source-own4-review"]),"source review pin differs")
 require(controls["source"]==SOURCE_HEAD and controls["files"]==1546 and controls["archive_sha256"]==ZIP_SHA and controls["manifest_sha256"]==MANIFEST_SHA,"source controls differ")
 require(controls["judge_sha256"]==manifest["files"]["scripts/linux_gate.py"],"frozen judge differs")
 actual={}
 for job,key in [("tools","tools-log"),("pytest-A","pytest-A-log"),("pytest-B","pytest-B-log")]:
  text=raw[key].decode("utf-8");require(text.count(gate.RESULT_MARKER)==1,"unique actual result required:"+key);actual[job]=gate.find_result(text)
 full=values["full-summary"]
 require(full["verdict"]=="GREEN"and full["findings"]==[] and full["head"]==SOURCE_HEAD and full["source"]==SOURCE_HEAD and full["files"]==1546 and full["archive_sha256"]==ZIP_SHA,"actual complete fullgate not GREEN exact source")
 require(full["judge_sha256"]==controls["judge_sha256"]and full["actual_raw_results"]==actual,"actual raw fullgate equality differs")
 require(full["tools_rerun"]is False and full["reused_tools"]==controls["retained_tools"],"actual retained tools provenance differs")
 require(controls["retained_tools"]["raw_log"]["sha256"]==sha(raw["tools-log"]),"actual same-source tools raw pin differs")
 require(full["process_exits"]=={"pytest-A":0,"pytest-B":0}or full["process_exits"]=={"pytest-B":0,"pytest-A":0},"full native exits differ")
 require(full["source_and_image_before_after_held"]is True and full["binding_bytes_held"]is True,"full source/control beforeafter proof missing")
 require(full["binding_before"]==full["binding_after"]=={"bundle_sha256":APPROVED_GATE_BUNDLE,"controls_sha256":sha(raw["root-controls"]),"root_release_sha256":sha(raw["root-release"])}and full["root_release"]==release,"full exact authorization binding differs")
 expected_steps={"tools":{"snapshot","install",*gate.TOOL_STEPS},"pytest-A":{"snapshot","install","pytest-A"},"pytest-B":{"snapshot","install","pytest-B"}}
 counts={}
 for job,result in actual.items():
  require(result["python"]=="3.14.8"and result["machine"]=="x86_64","actual full runtime differs")
  require(set(result["steps"])==expected_steps[job]and all(x["exit"]==0 for x in result["steps"].values()),"actual full step inventory/exit differs:"+job)
  snap=result["steps"]["snapshot"];require(snap["files"]==1546 and snap["skipped"]==0 and snap["directories"]==len(source_directories(source,gate.PRUNED_DIRECTORIES)),"actual full snapshot differs")
  if job!="tools":
   report=result["steps"][job]["report"];n=report["outcomes"].get("passed")
   require(type(n)is int and n>=gate.PASSED_FLOOR and report["outcomes"]=={"passed":n}and report["exit_status"]==0 and report["deselected"]==0 and report["skips"]=={}and report["failures"]==[],"actual full report not complete zero-other:"+job);counts[job]=n
 require(full["locks"]=={name:manifest["files"][name]for name in gate.IMAGE_LOCKS},"actual locks differ")
 require(full["image"]==controls["images"]["amd64"]and full["policy"]=={"mode":"strict","allowed_nonwindows_skips":sorted(gate.ALLOWED_NONWINDOWS_SKIPS)},"actual image/strict policy differs")
 expected_containers={job:{key:value for key,value in result.items()if key!="steps"}|{"durations":{name:step.get("seconds")for name,step in result["steps"].items()}}for job,result in actual.items()}
 require(full["containers"]==expected_containers and full["counts"]==gate._counts(actual),"canonical actual container schema/counts differ")
 findings,notes=gate.compare(gate.observe(actual));require(findings==full["findings"]==[]and notes==full["notes"]==[],"frozen official full judge rejects actual baseline")
 arm=values["arm-summary"];arm_text=raw["arm-log"].decode("utf-8");require(arm_text.count(gate.RESULT_MARKER)==1,"unique actual ARM result required");arm_actual=gate.find_result(arm_text)
 require(arm["verdict"]=="GREEN"and arm["findings"]==[]and arm["source"]==SOURCE_HEAD and arm["archive_sha256"]==ZIP_SHA and arm["actual_container"]==arm_actual and arm["process_exit"]==0,"actual required ARM notGREEN/source differs")
 require(arm["image"]==controls["images"]["arm64"]and arm["locks"]==full["locks"]and arm["policy"]==full["policy"],"ARM image/locks/policy differs")
 require(arm["binding_before"]==arm["binding_after"]==full["binding_before"]and arm["binding_bytes_held"]is True and arm["root_release"]==release and arm["source_and_image_before_after_held"]is True,"ARM exact source/authorization binding differs")
 require(arm["ARM46"]==list(gate.ARM64_SPOT_TESTS)==controls["arm64_tests"]and len(set(arm["ARM46"]))==46 and arm["ARM46"][-1]=="tests/safebox/vault/test_atomic_batch.py","actual direct ARM46 inventory differs")
 require(set(arm_actual["steps"])==set(controls["arm_expected_steps"])and all(x["exit"]==0 for x in arm_actual["steps"].values()),"ARM official complete7 inventory/exit differs")
 require(arm["required_official_steps"]==controls["arm_expected_steps"]and arm_actual["python"]=="3.14.8"and arm_actual["machine"]=="aarch64","ARM actual runtime/inventory binding differs")
 snap=arm_actual["steps"]["snapshot"];require(snap["files"]==1546 and snap["skipped"]==0,"ARM snapshot differs")
 report=arm_actual["steps"][gate.SPOT_STEP]["report"];n=report["outcomes"].get("passed")
 require(type(n)is int and n>0 and report["outcomes"]=={"passed":n}and report["exit_status"]==0 and report["deselected"]==0 and not report["skips"]and not report["failures"]and not gate.single_findings(arm_actual["steps"]),"actual ARM report notcomplete zeroother")
 require(arm["counts"]=={gate.SPOT_STEP:{"passed":n}},"ARM canonical counts differ")
 return {"source_head":SOURCE_HEAD,"source_manifest_sha256":MANIFEST_SHA,"source_zip_sha256":ZIP_SHA,"source_files":1546,"judge_sha256":controls["judge_sha256"],"image":full["image"],"locks":full["locks"],"python":"3.14.8","machine":"x86_64","platform":"linux","full_counts":counts,"ARM_passed":n,"proofs":{name:item["sha256"]for name,item in proofs["entries"].items()},"effective_inputs":controls["effective_inputs"]}
