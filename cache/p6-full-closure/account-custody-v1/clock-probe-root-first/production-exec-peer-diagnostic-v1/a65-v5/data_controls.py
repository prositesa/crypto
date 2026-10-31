"""Pure DATA oracle only; does not import Gate/runner/probe or execute native code."""
from pathlib import Path
import ast, copy, hashlib, json, re, stat
HERE = Path(__file__).resolve().parent
text = (HERE / "runner.py").read_text(encoding="utf-8")
tree = ast.parse(text)
constants = {}
for node in tree.body:
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in {"PINS", "IMAGE", "CLOSED_SOURCES"}:
                constants[target.id] = ast.literal_eval(node.value)
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {"parse_native_objects", "classify_diagnostic", "normalize_inspected_mount_metadata"}]
namespace = {"json": json, "re": re, "stat": stat, **constants}
exec(compile(ast.Module(body=functions, type_ignores=[]), "PURE_DATA_AST_ONLY", "exec"), namespace)
packet = json.loads((HERE / "synthetic-DATA-oracle.json").read_text(encoding="utf-8"))
results = []
def check(name, data, expected):
    result = namespace["classify_diagnostic"](**data)
    assert result["diagnostic_complete"] is expected, name
    assert result["qualified"] is result["phase_ready"] is False
    results.append({"case": name, "expected_diagnostic_complete": expected, "actual": result["diagnostic_complete"], "product_or_P0_acceptance": False})
check("synthetic_DATA_HELD_complete_not_native_proof", packet, True)
returned = copy.deepcopy(packet)
returned["objects"][3] = {"status":"ROOT_EXEC_OBSERVATION_RETURNED", "peer_pid":92, "peer_start_ticks":2345, "domain":"time:[4026531834]", "target_or_P0_acceptance":False}
returned["objects"][-1].update(outcome="RETURNED_DATA_ONLY", original_observation_error_reraised=False)
check("synthetic_DATA_returned_still_not_native_proof", returned, True)
# Each change is literal closed DATA, never a native process fact.
changes = [
("peer_wrong_uid", ["objects",2,"peer",1],1131),
("peer_fsuid_differs", ["objects",2,"metadata","uid4",3],0),
("peer_added_caps", ["objects",2,"metadata","caps","CapEff"],"0000000000080000"),
("peer_no_nnp", ["objects",2,"metadata","nnp"],0),
("peer_dumpable_bool", ["objects",2,"metadata","dumpable"],True),
("root_fsuid_differs", ["objects",0,"root","uid4",3],1120),
("root_added_caps", ["objects",0,"root","caps","CapEff"],"00000000a80c25fb"),
("root_before_after_differs", ["objects",-1,"root_after","pid"],93),
("fixture_remains", ["objects",-1,"abstract_fixtures_after"],["@brain-clock-exec-peer-fixture-91"]),
("child_not_reaped", ["objects",-1,"child_normal_exit0"],False),
("FD_leak", ["objects",-1,"fd_after"],{}),
("wrong_protected_inode", ["objects",-1,"protected_after",1],999),
("observation_twice", ["objects",-1,"observations_requested"],2),
("unknown_frame_source", ["objects",3,"contexts",1,"frames",0,"source"],"/etc/secret"),
("truncated_context", ["objects",3,"truncated"],True),
("unexpected_exception_class", ["objects",3,"contexts",1,"exception_class"],"UNLISTED_EXCEPTION"),
("errno_string", ["objects",3,"contexts",1,"errno"],"13"),
("depth_bool", ["objects",3,"contexts",1,"depth"],True),
("wrong_owned_id", ["ownership","immediate_inspect","id"],"b"*64),
("source_mount_writable", ["ownership","immediate_inspect","mounts",0,"rw"],True),
("source_mount_rw_integer", ["ownership","immediate_inspect","mounts",0,"rw"],0),
("undeclared_tmpfs", ["ownership","immediate_inspect","tmpfs"],{"/tmp":"rw"}),
("unexpected_volume", ["ownership","immediate_inspect","configured_volumes"],{"/data":{}}),
("added_capability", ["ownership","immediate_inspect","cap_add"],["SYS_PTRACE"]),
("security_override", ["ownership","immediate_inspect","security_opt"],["seccomp=unconfined"]),
("foreign_touch", ["ownership","foreign_touches"],1),
("container_not_removed", ["ownership","cleanup_completed"],False),
("remove_exit_bool", ["ownership","remove_exit"],False),
("inspect_exit_bool", ["ownership","immediate_inspect","exit_code"],True),
("wrong_network", ["ownership","immediate_inspect","network"],"bridge"),
("wrong_memory", ["ownership","immediate_inspect","memory"],8*1024**3),
("timeout", ["timed_out"],True),
("source_changed", ["source_held"],False),
("image_changed", ["image_after"],"sha256:"+"b"*64),
("snapshot_skipped", ["native","steps","snapshot","skipped"],1),
("install_exit_bool", ["native","steps","install","exit"],False),
("wrong_interpreter", ["objects",1,"interpreter"],"/usr/bin/python"),
("modified_command", ["objects",1,"command_prefix",5],"--bounding-set=+sys_ptrace"),
("invalid_success_classification", ["objects",-1,"qualified"],True),
]
for name, path, value in changes:
    item = copy.deepcopy(packet)
    target = item
    for component in path[:-1]:
        target = target[component]
    target[path[-1]] = value
    check(name, item, False)
for name, mutation in [
("missing_final", lambda p:p["objects"].pop()),
("replayed_peer", lambda p:p["objects"].append(copy.deepcopy(p["objects"][2]))),
("arbitrary_context_locals", lambda p:p["objects"][3]["contexts"][1]["frames"][0].__setitem__("locals","forbidden")),
("extra_mount", lambda p:p["ownership"]["immediate_inspect"]["mounts"].append({"destination":"/extra","type":"bind","rw":True})),
("timeout_kill_used", lambda p:p["ownership"].__setitem__("timeout_observation",{})),
]:
    item=copy.deepcopy(packet); mutation(item); check(name,item,False)
for name in ("tmpfs","configured_volumes"):
    value = copy.deepcopy(packet["ownership"]["immediate_inspect"]); value[name]=None
    normalized=namespace["normalize_inspected_mount_metadata"](value)
    assert normalized[name]=={} and name in normalized["optional_nulls_normalized"]
    results.append({"case":"V5_known_optional_null_"+name,"DATA_only":True,"passed":True})
raw="\n".join(json.dumps(v) for v in packet["objects"])+"\nLINUX-GATE-RESULT "+json.dumps(packet["native"])+"\n"
objects,native=namespace["parse_native_objects"](raw)
assert objects==packet["objects"] and native==packet["native"]
results.append({"case":"strict_parser_valid_closed_DATA","DATA_only":True,"passed":True})
for name,value in [
("duplicate_key",'{"status":"ROOT_EXEC_FINAL","status":"ROOT_EXEC_FINAL"}\nLINUX-GATE-RESULT {}'),
("duplicate_gate","LINUX-GATE-RESULT {}\nLINUX-GATE-RESULT {}"),
("missing_gate","{}"),
("malformed_json","{bad}\nLINUX-GATE-RESULT {}"),
]:
    try: namespace["parse_native_objects"](value)
    except (AssertionError,ValueError): results.append({"case":name,"refused":True,"DATA_only":True})
    else: raise AssertionError(name)
record={"status":"PURE_DATA_CONTROLS_GREEN_NOT_NATIVE","executed_only_extracted_function_AST":True,"runner_sha256":hashlib.sha256(text.encode("utf-8")).hexdigest(),"function_AST_sha256":{node.name:hashlib.sha256(ast.dump(node,include_attributes=False).encode("utf-8")).hexdigest() for node in functions},"count":len(results),"controls":results,"native_or_Docker_executed":False}
(HERE/"DATA-controls.json").write_bytes((json.dumps(record,indent=2)+"\n").encode("utf-8"))
print(json.dumps({"DATA_controls":len(results),"all_passed":True,"native":False}))
