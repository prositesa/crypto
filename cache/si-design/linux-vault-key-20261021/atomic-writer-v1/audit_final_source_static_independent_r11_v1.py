"""Completed immutable cache source/test/static review only; no runtime rerun."""
import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
dump=lambda n:ast.dump(n,include_attributes=False)
packetfile=HERE/"source-static-preparation-packet-01a16039.json"
assert sha(packetfile)=="2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca"
p=load(packetfile)
manifest=HERE/p["evidence"]["path"]
assert sha(manifest)=="6843824c9b91826b2c6cd3996b856f7d1e53746993d4df5a9f9c15d08fa9d698"
evidence=load(manifest)
assert len(evidence)==410
for name,row in evidence.items():
    path=HERE/name
    assert path.resolve().is_relative_to(HERE) and sha(path)==row["sha256"] and path.stat().st_size==row["bytes"],name
for name,d in p["external_closed_evidence_pins"].items():
    assert sha(HERE.parent/name)==d
pins=p["source21_pins"]
assert len(pins)==21 and p["base20_pins"]==load(HERE/"base20-pins.json")
for name,d in pins.items():
    assert sha(HERE/"source"/name)==sha(HERE/p["frozen_snapshot"]/name)==d
source_name="src/trader_safebox/vault/filevault.py"
test_name="tests/safebox/vault/test_atomic_file_replace.py"
assert pins[source_name]=="ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1"
assert pins[test_name]=="ddadc7db2e8c1fb412204946e1d7dc11c9d301c17047cb8924760fa798e6ad88"
assert set(pins)-set(p["base20_pins"])=={test_name}
assert {n for n,d in p["base20_pins"].items() if pins[n]!=d}=={source_name}
assert all(sha(HERE.parent/"authenticated-reader-v1/source"/n)==d for n,d in p["base20_pins"].items())
source_peer=HERE/"ecaa-source-delta-independent-peer-r11-v1.json"
assert sha(source_peer)=="aaa310c2583f76c0911c0b24380e3aba06694dce0b58759681829a8d90ae2710"
assert load(source_peer)["source_sha256"]==pins[source_name]
old_test=HERE/"history/test-epoch0006-before-precreation-spies/test_atomic_file_replace.py"
assert sha(old_test)=="3987a256ea456939dee3119700d3454bdc5be8c45270ee85fa0c4ced5c76e37e"
before=ast.parse(old_test.read_bytes());current=ast.parse((HERE/"source"/test_name).read_bytes())
normal=deepcopy(current)
helper=next(n for n in normal.body if isinstance(n,ast.FunctionDef) and n.name=="forbid_temporary_open")
normal.body.remove(helper)
families={"test_unsafe_metadata_refuses_before_temporary_creation","test_wrong_explicit_expected_uid_refuses_before_creating_a_name","test_different_regular_primary_inode_refuses_the_stale_borrowed_old_fd"}
for function in normal.body:
    if not isinstance(function,ast.FunctionDef) or function.name not in families:
        continue
    assert function.args.args[-1].arg=="monkeypatch"
    function.args.args.pop()
    first,last=function.body[0],function.body[-1]
    assert isinstance(first,ast.Assign) and first.targets[0].id=="calls" and first.value.func.id=="forbid_temporary_open"
    assert isinstance(last,ast.Assert) and dump(last.test)==dump(ast.parse("calls == []",mode="eval").body)
    function.body=function.body[1:-1]
    if function.name=="test_unsafe_metadata_refuses_before_temporary_creation":
        branch=next(n for n in ast.walk(function) if isinstance(n,ast.If) and isinstance(n.test,ast.Call) and isinstance(n.test.func,ast.Attribute) and n.test.func.attr=="startswith")
        assert branch.body[0].targets[0].id=="held_link"
        assert isinstance(branch.body[1],ast.If)
        branch.body=branch.body[2:]
        symlink=branch.body[1].body[0].value
        assert symlink.func.attr=="symlink_to" and symlink.args[0].attr=="name"
        symlink.args=[ast.Constant(value="vault.tv1.prev")]
assert dump(normal)==dump(before)
assert not Counter(dump(n) for n in ast.walk(before) if isinstance(n,ast.Assert))-Counter(dump(n) for n in ast.walk(current) if isinstance(n,ast.Assert))
utility=ROOT/".cache/p4-impl/R11/resume-20261019/minimum-feasibility-v1/audit_combined_full_01a16039.py"
assert sha(utility)=="58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
count_cases=runpy.run_path(str(utility),run_name="AST_forecast_only")["count_cases"]
assert count_cases(HERE/"source"/test_name)==(53,[])
assert sum(isinstance(n,ast.FunctionDef) and n.name.startswith("test_") for n in current.body)==22
run=HERE/"statics/run0007"
receipt=load(run/"receipt.json")
assert sha(run/"receipt.json")=="1d515f3733b21961329728afe84ba0221d3bda8aead11549a27bb8919a1e1469"
assert receipt["exit"]==0 and receipt["source21_pins"]==pins
assert receipt["source_before_after_exact"] and receipt["product_imports_tests_collection_or_runtime"] is False
assert receipt["root_repo_accounts_or_network_mount"] is False
assert sha(run/"stdout.txt")==receipt["stdout_sha256"] and sha(run/"stderr.txt")==receipt["stderr_sha256"]
assert (run/"stderr.txt").read_bytes()==b""
records=[json.loads(line.removeprefix("ATOMIC_STATIC_RESULT ")) for line in (run/"stdout.txt").read_text().splitlines() if line.startswith("ATOMIC_STATIC_RESULT ")]
assert records==[receipt["proof"]]
proof=receipt["proof"]
assert [r["exit"] for r in proof["tools"]]==[0,0,0]
assert proof["original_HYG_scope_findings"]==proof["scanner_exemptions_or_grants"]==[]
assert proof["functional_tests_or_collection"]==0 and proof["product_runtime_imports"] is False
assert proof["python"].startswith("3.14.8 ") and proof["machine"]=="x86_64" and proof["uid"]==1000 and proof["HOME"]=="/home/tester"
for row in proof["tools"]:
    assert row["command"][-2:]==[source_name,test_name]
    for channel in ("stdout","stderr"):
        assert hashlib.sha256(row[channel].encode()).hexdigest()==row[channel+"_sha256"]
assert "--strict" in proof["tools"][2]["command"] and "--follow-imports=silent" in proof["tools"][2]["command"]
assert len(receipt["original_scanner_pins"])==13
for name,d in receipt["original_scanner_pins"].items():
    assert sha(ROOT/name)==sha(run/"scanners"/name)==d
for name,d in pins.items():
    assert sha(run/"source"/name)==d
command=receipt["command"]
assert command[:2]==["docker","run"] and "--read-only" in command and "--pull=never" in command
assert command[command.index("--network")+1]=="none" and command[command.index("--user")+1]=="1000:1000"
assert command[command.index("--memory")+1]=="1g" and receipt["image"]=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
mounts=[command[i+1] for i,v in enumerate(command) if v=="--mount"]
assert len(mounts)==3 and all(str(run) in m and m.endswith(",readonly") for m in mounts)
inner=(run/"run_inner.py").read_text()
assert "pytest" not in inner and 'types.ModuleType("tests.conftest")' in inner and 'assert not any(n=="trader"' in inner
history=[]
for history_run in sorted((HERE/"statics").iterdir()):
    historical=load(history_run/"receipt.json")
    history.append({"path":history_run.name,"receipt_sha256":sha(history_run/"receipt.json"),"exit":historical["exit"],"tool_exits":[r["exit"] for r in historical["proof"]["tools"]] if historical["proof"] else None})
out={"status":"CLEAR_IMMUTABLE_CACHE2_SOURCE_TEST_STATIC_PREPARATION_FOR_SEPARATE_ROOT_RUNTIME_REVIEW","reviewer":"/root/r11_feasibility","packet_sha256":sha(packetfile),"evidence410_all_raw_bytes_verified":True,"source21_and_frozen21_base20_except_exact_two_delta_paths":True,"source_sha256":pins[source_name],"NEW_test_sha256":pins[test_name],"own_source_delta_and_old_reader_whole_AST_peer_sha256":sha(source_peer),"final_NEW_test_full_body_read_plus_precise_delta":True,"NEW_test_whole_module_inverse_to3987_after_only_declared_spies_and_same_held_inode_symlink_fixture":True,"all3987_asserts_and_param_cases_retained":True,"cases_forecast_only":53,"families_forecast_only":22,"collected_or_executed":0,"source_review":["Native shapes/1MiB caps,0700/0600 expected UID and held old-primary identity precede temporary creation. New temporary EXCL/fschmod/write-all/file-fsync/one-close precede previous link and primary attempt.","Positive returned exclusive operation plus held recorded identity alone grants name cleanup. EEXIST, unregistered completed-then-raised operations or matching old inode do not donate ownership; possible_orphan is conservative and false is not a no-leak claim.","Previous/primary attempt facts are set before replace; returned replacement and directory barriers remain independent of cleanup failure/reason. Previous barrier precedes primary; no rollback/replay, no primary/previous unlink, no borrowed-FD close/lock/unlock.","AW_R11_01 now protected by an outer active-control guard. Meaningful two-fault oracle retains exact original KeyboardInterrupt from errno handler while owned cleanup's distinct SystemExit cannot mask it; remaining owned cleanup and borrowed descriptors are asserted."],"NEW_test_oracles":"Read all stages12, real synthetic authenticated old/new and separate flock fixture, short writes/native types, EEXIST including old-inode hardlink, ambiguous create/link/replace, immediate FailAppend registration close-once, retained old hardlink/parent rename, cleanup failures, independent closed outcomes, three precreation syscall spies and same-inode symlink control. These are unexecuted source oracles, conditional on the stated cooperative owner premises.","statics":{"receipt_sha256":sha(run/"receipt.json"),"ruff_check2":0,"ruff_format2":0,"strict2_follow_imports_silent":0,"original_HYG_scope":[],"scanners13_exact":True,"immutable_Linux_image":receipt["image"],"runtime_or_imports":0},"preserved_static_epochs":history,"prior_b811_NON_CLEAR_remains_source_evidence":"cc44bba5b256d36fff9b3f40cdedc656bf67ee468dff2d0dba9389faeec83394","findings":[],"reviewer_only_stdlib_AST_hash_artifact_read_no_tools_tests_product_imports_or_actual_mutation":True,"functional_acceptance":False,"actual_adoption":False,"whole_or_SI3_acceptance":False,"limits":"Separate root functional/causal Linux grant required. No old reader70/composition133 tests repeated or transferred as new passes. Borrowed raw FDs do not prove auth/flock/lifetime; sameUID inode/name races and ambiguous-close no-leak guarantees are excluded. This is private complete-byte mechanics, not a public writer, generation/nonce/time/antirollback/fullstore/media-powerloss or readiness authority.","auditor_sha256":sha(Path(__file__))}
target=HERE/"final-source-static-independent-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out,indent=2)+"\n")
print(target.as_posix(),sha(target))
