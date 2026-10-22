"""Close source/AST/config/static evidence; no candidate import or test collection."""
import ast
import copy
import difflib
import hashlib
import json
import shutil
import tomllib
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())
dump=lambda node:ast.dump(node,include_attributes=False)


def write(path,value):
    assert not path.exists(),path
    path.write_bytes((json.dumps(value,indent=2)+"\n").encode("utf-8"))


candidate=read(HERE/"candidate-pins.json")
preimages=read(HERE/"preimage-pins.json")
assert len(candidate)==6 and len(preimages)==4
assert all(sha(HERE/"candidate"/p)==h for p,h in candidate.items())
assert all(sha(ROOT/p)==h for p,h in preimages.items())
assert not (ROOT/"src/trader_safebox/_duration.py").exists()
assert not (ROOT/"tests/safebox/test_duration.py").exists()
old={p:ast.parse((HERE/"preimages"/p).read_bytes()) for p in preimages if p.endswith(".py")}
new={p:ast.parse((HERE/"candidate"/p).read_bytes()) for p in candidate if p.endswith(".py")}
clock="tests/architecture/rules/clock.py"
trip="tests/architecture/test_tripwires.py"
boundary="tests/unit/boundary/test_clock_rule.py"
native="src/trader_safebox/_duration.py"
timer_test="tests/safebox/test_duration.py"
assert (HERE/"candidate"/clock).read_bytes().startswith((HERE/"preimages"/clock).read_bytes())
assert [dump(n) for n in new[clock].body[:len(old[clock].body)]]==[dump(n) for n in old[clock].body]
old_clock_functions={n.name:dump(n) for n in old[clock].body if isinstance(n,ast.FunctionDef)}
new_clock_functions={n.name:dump(n) for n in new[clock].body if isinstance(n,ast.FunctionDef)}
assert all(new_clock_functions[name]==value for name,value in old_clock_functions.items())
literal=next(n.value.value for n in new[clock].body if isinstance(n,ast.Assign)
    and any(isinstance(t,ast.Name) and t.id=="_NATIVE_DURATION_SOURCE" for t in n.targets))
assert isinstance(literal,str)
native_body=new[native].body[1:]
assert dump(ast.Module(body=native_body,type_ignores=[]))==dump(ast.parse(literal))
assert [ast.unparse(n) for n in native_body[:2]]==["import threading","import time"]
functions={n.name:n for n in native_body if isinstance(n,ast.FunctionDef)}
assert list(functions)==["_monotonic_ns","_wait_ns"]
reader=functions["_monotonic_ns"]
assert len(reader.body)==1 and isinstance(reader.body[0],ast.Return)
assert ast.unparse(reader.body[0])=="return time.monotonic_ns()"
assert not reader.decorator_list and not reader.args.args and not reader.args.defaults
host_calls=[n for n in ast.walk(new[native]) if isinstance(n,ast.Call) and ast.unparse(n.func)=="time.monotonic_ns"]
assert len(host_calls)==1 and not host_calls[0].args and not host_calls[0].keywords
assert not any(isinstance(n,ast.ClassDef) for n in new[native].body)
native_names={n.targets[0].id:n.value.value for n in native_body if isinstance(n,ast.Assign)}
assert native_names=={"VAULT_LOCK_WAIT_NS":5_000_000_000,"_NS_PER_SECOND":1_000_000_000}
normalized=copy.deepcopy(new[trip])
old_names={n.name for n in old[trip].body if isinstance(n,ast.FunctionDef)}
normalized.body=[n for n in normalized.body if not isinstance(n,ast.FunctionDef) or n.name in old_names]
for node in normalized.body:
    if isinstance(node,ast.ImportFrom) and node.module=="tests.architecture.rules.clock":
        node.names=[n for n in node.names if n.name in ("CLOCK_MODULE","scan_host_clock")]
    if isinstance(node,ast.FunctionDef) and node.name=="test_no_host_clock_read_outside_the_clock_module":
        calls=[n for n in ast.walk(node) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=="scan_files"]
        assert len(calls)==1 and calls[0].args[0].id=="scan_host_clock_with_duration_policy"
        assert ast.unparse(calls[0].keywords[0].value)=="frozenset({CLOCK_MODULE})"
        calls[0].args[0].id="scan_host_clock"
assert dump(normalized)==dump(old[trip])
normalized=copy.deepcopy(new[boundary])
old_names={n.name for n in old[boundary].body if isinstance(n,ast.FunctionDef)}
normalized.body=[n for n in normalized.body if not isinstance(n,ast.FunctionDef) or n.name in old_names]
normalized.body=[n for n in normalized.body if not (isinstance(n,ast.ImportFrom) and n.module=="tests.conftest")]
for node in normalized.body:
    if isinstance(node,ast.ImportFrom) and node.module=="tests.architecture.rules.clock":
        node.names=[n for n in node.names if n.name=="scan_host_clock"]
assert dump(normalized)==dump(old[boundary])
for path in (trip,boundary):
    old_funcs={n.name:n for n in old[path].body if isinstance(n,ast.FunctionDef)}
    final_funcs={n.name:n for n in new[path].body if isinstance(n,ast.FunctionDef)}
    for name,before in old_funcs.items():
        after=final_funcs[name]
        assert [dump(n) for n in before.decorator_list]==[dump(n) for n in after.decorator_list]
        assert [dump(n) for n in ast.walk(before) if isinstance(n,ast.Assert)]==[dump(n) for n in ast.walk(after) if isinstance(n,ast.Assert)]
old_config=(HERE/"preimages/pyproject.toml").read_bytes()
new_config=(HERE/"candidate/pyproject.toml").read_bytes()
addition=b'# Proposed isolated native duration only; mandatory exact AST policy in rules/clock.py.\n"src/trader_safebox/_duration.py" = ["TID251"]\n'
assert new_config.count(addition)==1 and new_config.replace(addition,b"",1)==old_config
config_before=tomllib.loads(old_config.decode("utf-8"))
config_after=tomllib.loads(new_config.decode("utf-8"))
per_file=config_after["tool"]["ruff"]["lint"]["per-file-ignores"]
assert per_file.pop(native)==["TID251"]
assert config_after==config_before
counts={}
for path in (trip,boundary,timer_test):
    old_names={n.name for n in old.get(path,ast.Module(body=[],type_ignores=[])).body if isinstance(n,ast.FunctionDef)}
    selected=[n for n in new[path].body if isinstance(n,ast.FunctionDef) and n.name.startswith("test_") and n.name not in old_names]
    cases=0
    for function in selected:
        count=1
        for decorator in function.decorator_list:
            if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=="parametrize":
                assert isinstance(decorator.args[1],(ast.List,ast.Tuple))
                count*=len(decorator.args[1].elts)
        cases+=count
    counts[path]={"new_families":len(selected),"new_static_case_forecast":cases,"collected_or_executed":0}
proof={
    "status":"CACHE6_SOURCE_AST_CONFIG_CONSERVATION_ONLY",
    "raw_clock_scanner":{"entire_original_file_is_byte_exact_prefix":True,"all_old_module_statements_and_functions_AST_exact":True,"old_function_names":list(old_clock_functions)},
    "policy_shape":{"native_module_body_AST_matches_literal":True,"only_direct_zeroarg_time_monotonic_ns_return":True,"imports":["threading","time"],"constants":native_names,"wholemodule_closed_shape":True,"path":"src/trader_safebox/_duration.py","no_directory_exemption":True},
    "tripwires":"WholemoduleAST inverse exact after removing only new importnames/newnonvacuitytest and changing declared ALL_CODE scanner argument back; original core CLOCK_MODULE exemption and every old assertion/decorator exact.",
    "clock_units":"WholemoduleAST inverse exact after removing appended helpers/tests plus new policy/PROJECT_ROOT imports. Original VIOLATING/CLEAN lists, functions, cases, assertions and decorators exact.",
    "config":"Remove exactly2appended comment/path lines to recover original bytes. Parsed TOML differs only one exactperfile TID251 allowance paired with mandatory closedASTpolicy; all bannedAPI/coreClock/AR-SB/deps/risk configuration exact.",
    "new_tests_static_forecast_only":counts,"total_new_static_cases":sum(v["new_static_case_forecast"] for v in counts.values()),
    "new_test_typing_epoch":"Direct stdlib threading module is the same native module used by duration; typed Callable[[int],object] alias retains _wait_ns exact object and original isNone assertions. No production behavior change; initial/final epochs retained.",
    "candidate6_pins":candidate,"actual4_preimages":preimages,"product_imports_collection_or_runtime":0,
}
proof_path=HERE/"source-policy-conservation-proof.json"
write(proof_path,proof)
for path,value in candidate.items():
    dest=HERE/"frozen-candidate6"/path;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(HERE/"candidate"/path,dest)
    assert sha(dest)==value
    before=(HERE/"preimages"/path).read_bytes().decode("utf-8") if path in preimages else ""
    after=(HERE/"candidate"/path).read_bytes().decode("utf-8")
    diff="".join(difflib.unified_diff(before.splitlines(keepends=True),after.splitlines(keepends=True),fromfile="actual/"+path,tofile="cache/"+path))
    dest=HERE/"diffs"/(path.replace("/","__")+".diff");dest.parent.mkdir(exist_ok=True);dest.write_bytes(diff.encode("utf-8"))
statics=HERE/"statics/run-1792647883769681200/receipt.json"
receipt=read(statics)
assert receipt["exit"]==0 and [r["exit"] for r in receipt["proof"]["tools"]]==[0,0,0]
assert receipt["proof"]["original_HYG_scope_findings"]==[] and receipt["candidate_pins"]==candidate
external={
    "native-duration-cache-candidate-root-grant-v1.json":"33c50d97d23f7f3d326dc5a3f3c0c1a0798b03cb9cc32736ec6ae66401b9f405",
    "native-duration-composition-prerequisite-design-r11-v1.json":"4fbcd44381a2b9038d4dec286c184d69941457dcc7c85ea4bb78838d19e07b9c",
}
for path,value in external.items():assert sha(HERE.parent/path)==value
evidence={}
for directory in ("candidate","frozen-candidate6","preimages","diffs","history","statics"):
    for path in sorted((HERE/directory).rglob("*")):
        if path.is_file():evidence[path.relative_to(HERE).as_posix()]=sha(path)
for path in HERE.glob("*"):
    if path.is_file() and path.name not in ("packet.json","evidence-pins.json"):
        evidence[path.name]=sha(path)
evidence_path=HERE/"evidence-pins.json"
write(evidence_path,evidence)
packet={
    "status":"CACHE6_SOURCE_STATIC_PREPARATION_COMPLETE_EXPLICIT_POLICY_PROPOSAL_NOT_ACCEPTED",
    "candidate6_pins":candidate,"actual4_preimages":preimages,"actual_new2_absent":True,
    "frozen_snapshot":"frozen-candidate6","external_grant_design_pins":external,
    "proof":{"path":proof_path.name,"sha256":sha(proof_path)},
    "evidence":{"path":evidence_path.name,"sha256":sha(evidence_path),"entries":len(evidence)},
    "final_statics":{"path":statics.relative_to(HERE).as_posix(),"sha256":sha(statics),"Ruff_format_strict5_exits":[0,0,0],"original_HYG_scope":[],"source_closure_files":receipt["closure_files"],"image":receipt["image"],"python":receipt["proof"]["python"],"uid":1000,"HOME":"/home/tester","network":"none","seconds":receipt["seconds"]},
    "original_source_tests_conserved":"RawCLKfile byte-exact prefix, raw function bodies/oldtests assertions+decorators exact; one declared tripwire scanner argument/explicit newimports only. Core Clock exception, frozen boundary/RSK4/AR-SB/locks/MANIFEST not changed.",
    "new_tests_forecast_only":counts,"new_static_case_forecast":proof["total_new_static_cases"],
    "history":"Static1 RED801a57be Ruff9/format3/mypy7 all NEW source spelling/test typing; HYG[]. Static2 RED4fe63dd9 one typing-only Callable import, format+strict0. All snapshots/raw/pins retained. Static3 all0 on final6. Production native44b848 behavior/raw unchanged throughout; shape literal valueASTexact and testformat/type-only fixes explicit.",
    "native_contract":"Only own-package monotonic origin plus bounded one local Event wait0..original5s. No caller clock, wallUTC/order/currentness/signing, cadence or transaction deadline. Future owner must recheck one unchanged elapsed deadline after all waits; native scheduling may return late.",
    "proposed_policy":"Exact path TID251 allowance is broad at Ruff level and compensated by mandatory whole-native-module closed AST policy, one direct zeroarg returnread/one raw CLKfinding only, plus missing/stale/foreignlabel/nonvacuity tests. This is a visible implementation-policy amendment proposal, not an exemption currently accepted by spec/currentsource.",
    "current_policy_exception_or_actual_implementation_accepted":False,
    "functional_product_imports_pytest_collection_or_tests_run":0,
    "owner_acquisition_cadence_deadline_transforms_runtime_or_old_reader_kernel_baseline_run":False,
    "next":"Root+independent source/static review before any functional runtime or actual adoption. Root must later document any adopted implementation policy openly in ARCHITECTURE/HANDOFF and complete existing safebox approval/MANIFEST path; no invented human readme decision. No full owner grant follows from this prerequisite.",
    "actual_source_docs_HF_SAME2_memory_git_sync_router_accounts_models_network_modified":False,
}
write(HERE/"packet.json",packet)
print(json.dumps({"packet":str(HERE/"packet.json"),"sha256":sha(HERE/"packet.json"),"evidence_pins":len(evidence),"new_cases_forecast_only":proof["total_new_static_cases"],"runtime":0}))
