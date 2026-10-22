"""Audit terminal four-leg evidence only; never run/import candidate code or tests."""
import hashlib
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

HERE=Path(__file__).resolve().parent
RUN=HERE/"focused-runtime/epoch-1792650016893644400"
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())


def write(path,value):
    assert not path.exists(),path
    path.write_bytes((json.dumps(value,indent=2)+"\n").encode("utf-8"))


external={
    "packet.json":"bc92858b08f5de583d13a4747d1884fc216118a564d0baa673a255e0d9b6065d",
    "source-static-completed-root-review-v1.json":"3845e8d6d232e8b0faa2ab3bf70e618b608521769b292028048e75bdd541d24d",
    "source-static-completed-independent-peer-r11-v1.json":"2c554ad58809acc97a81c426d52353c2c166b9c9b18fa6407b6b63a86b703631",
    "runtime-harness-completed-root-review-v1.json":"f25c713a15444465f0cc659d9e35f2407fb64f1c77c35cb870d0d4a2d155a2ca",
    "runtime-root-release-four-v1.json":"0d5ed74259dd4a7210fd26740629de4a891d98a6d505d4fb5a36a9343d4a102e",
    "runtime-plan-linux-01a16039-v1.json":"489df4f02e6696109c5ea81f8a9429327953de430d17d4fa2630adc6f9fdae6d",
    "runtime_host_guarded_linux_01a16039.py":"2c2237acaf31933aa7ef5f1ee91d85c8b871558c4b5416288354d27f645dcff5",
    "runtime_inner_linux_01a16039.py":"f845ab8d580dce07ba094607f478b3f9f11bba6f85ddc412762d7a844be0f77b",
    "runtime-source981-pins.json":"d24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399",
}
terminal=read(RUN/"terminal.json")
assert terminal["status"]=="ALL_FOUR_GREEN_SELECTED_ONLY"
assert len(terminal["legs"])==4
for path,value in external.items():assert sha(HERE/path)==value,path
assert sha(RUN/"host_runner.py")==external["runtime_host_guarded_linux_01a16039.py"]
assert sha(RUN/"control/run_inner.py")==external["runtime_inner_linux_01a16039.py"]
assert sha(RUN/"control/runtime-plan.json")==external["runtime-plan-linux-01a16039-v1.json"]
assert sha(RUN/"control/runtime-source981-pins.json")==external["runtime-source981-pins.json"]
plan=read(HERE/"runtime-plan-linux-01a16039-v1.json")
pins=read(HERE/"runtime-source981-pins.json")
base=read(HERE/"runtime-base979-pins.json")
unchanged=read(HERE/"runtime-original975-pins.json")
candidate=read(HERE/"candidate-pins.json")
assert len(pins)==981 and len(base)==979 and len(unchanged)==975 and len(candidate)==6
assert pins==base|candidate
inventory=read(HERE/"runtime-tracked980-git-inventory.json")
assert len(inventory)==980 and {row["path"] for row in inventory}-set(base)=={".claude/settings.json"}
assert not any(p.startswith((".claude/",".cache/",".git/",".venv/","_wf/")) for p in pins)
assert len({p for p in base if p in candidate})==4
assert all(pins[p]==value for p,value in unchanged.items())
snapshot=HERE/"runtime-source"
actual={p.relative_to(snapshot).as_posix():sha(p) for p in snapshot.rglob("*") if p.is_file()}
assert actual==pins
assert all(sha(HERE/"candidate"/p)==sha(HERE/"frozen-candidate6"/p)==value for p,value in candidate.items())
configured=tomllib.loads((snapshot/"pyproject.toml").read_bytes().decode("utf-8"))["tool"]["pytest"]["ini_options"]["addopts"]
rows=[]
node_lists=[]
containers=[]
for name,terminal_row in zip(("amd64-A","amd64-B","arm64-A","arm64-B"),terminal["legs"],strict=True):
    assert terminal_row["directory"]==name and terminal_row["status"]=="GREEN_SELECTED_ONLY"
    out=RUN/name
    receipt,proof=read(out/"receipt.json"),read(out/"proof.json")
    assert sha(out/"receipt.json")==terminal_row["receipt_sha256"]
    assert receipt["proof"]==proof and receipt["exit"]==proof["pytest_exit"]==0
    assert receipt["source981_before_after_exact"] and proof["source981_before_after_exact"]
    assert receipt["source981_pins_sha256"]==external["runtime-source981-pins.json"]
    assert proof["original_conftest_loaded_without_stub"]
    assert proof["original_conftest_sha256"]==pins["tests/conftest.py"]
    assert proof["PROJECT_ROOT"]=="/tmp/source"
    assert proof["hypothesis_profile"]=="gate" and proof["hypothesis_max_examples"]==500
    assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"] is True
    assert proof["property_examples_claimed"] is False
    assert proof["pytest_config"]["configured_addopts"]==configured
    assert proof["pytest_config"]["rootpath"]=="/tmp/source"
    assert proof["pytest_config"]["inipath"]=="/tmp/source/pyproject.toml"
    assert proof["requested_pytest_command_before_pytest"][-10:]==plan["selectors"]
    assert proof["collection_errors"]==proof["deselected"]==[]
    ids=proof["collected_unique_nodeids"]
    assert len(ids)==len(set(ids))==47
    assert {node.split("[",1)[0] for node in ids}==set(plan["expected_families"])
    assert not {node.split("[",1)[0] for node in ids}&set(plan["old37_unselected_families"])
    assert proof["observed_cases_by_module"]==plan["module_static_forecasts"]
    assert len(proof["reports"])==141 and all(row["outcome"]=="passed" for row in proof["reports"])
    for when in ("setup","call","teardown"):
        assert [row["nodeid"] for row in proof["reports"] if row["when"]==when]==ids
    assert sha(out/"stdout.txt")==receipt["stdout_sha256"]
    assert sha(out/"stderr.txt")==receipt["stderr_sha256"]
    assert not (out/"stderr.txt").read_bytes()
    vv=[match.group(1).decode("utf-8") for match in re.finditer(
        rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$",(out/"stdout.txt").read_bytes(),re.MULTILINE)]
    assert vv==receipt["successful_unique_vv_nodeids"]==ids
    assert sha(out/"report.xml")==proof["junit_raw_sha256"]
    suites=ET.fromstring((out/"report.xml").read_bytes()).findall("testsuite")
    assert len(suites)==1
    suite=suites[0]
    assert {key:suite.attrib[key] for key in ("tests","failures","errors","skipped")}=={
        "tests":"47","failures":"0","errors":"0","skipped":"0"}
    cases=suite.findall("testcase")
    assert len(cases)==47 and all(len(case)==0 for case in cases)
    assert [case.attrib["name"] for case in cases]==[node.split("::",1)[1] for node in ids]
    architecture,leg=name.split("-")
    assert proof["architecture"]==architecture and proof["leg"]==leg
    assert proof["uid"]==proof["gid"]==1000 and proof["HOME"]=="/home/tester"
    assert proof["python"].startswith("3.14.8 ")
    assert proof["machine"]=={"amd64":"x86_64","arm64":"aarch64"}[architecture]
    assert proof["network_interfaces"]==["lo"]
    assert proof["security_status"]=={"CapEff":"0000000000000000","NoNewPrivs":"1"}
    assert proof["LC_ALL"]==("C" if leg=="A" else "C.UTF-8")
    assert proof["PYTHONUTF8"]==str(proof["utf8_mode"])==("0" if leg=="A" else "1")
    assert leg!="B" or (proof["TZ"]=="UTC" and proof["LANG"]=="C.UTF-8")
    command=receipt["command"]
    assert receipt["image"]==plan["images"][architecture]
    for flag,value in (("--network","none"),("--platform","linux/"+architecture),("--user","1000:1000"),
                       ("--memory","512m"),("--cap-drop","ALL"),("--security-opt","no-new-privileges")):
        assert command[command.index(flag)+1]==value
    assert "--read-only" in command and "--pull=never" in command
    assert sum(arg=="--mount" for arg in command)==2
    containers.append(command[command.index("--name")+1])
    assert proof["old37_clock_cases_executed"] is False
    node_lists.append(ids)
    rows.append({"leg":name,"passed":47,"families":15,"failures_errors_skips_deselected":0,
        "module_counts":proof["observed_cases_by_module"],"receipt_sha256":sha(out/"receipt.json"),
        "proof_sha256":sha(out/"proof.json"),"stdout_sha256":sha(out/"stdout.txt"),
        "stderr_sha256":sha(out/"stderr.txt"),"junit_raw_sha256":sha(out/"report.xml"),
        "seconds":receipt["seconds"],"exit":0,"image":receipt["image"]})
assert len(set(containers))==4 and all(nodes==node_lists[0] for nodes in node_lists)
assert {p.relative_to(snapshot).as_posix():sha(p) for p in snapshot.rglob("*") if p.is_file()}==pins
write(HERE/"runtime-four-observed-nodeids-linux-01a16039.json",{
    "unique_ids_each_leg":node_lists[0],"observed_each_leg":47,"families_each_leg":15,
    "old37_unselected_families":plan["old37_unselected_families"],"old37_executed":False})
evidence={p.relative_to(HERE).as_posix():sha(p) for p in sorted(RUN.rglob("*")) if p.is_file()}
for path in sorted(snapshot.rglob("*")):
    if path.is_file():evidence[path.relative_to(HERE).as_posix()]=sha(path)
names=[*external,"runtime-base979-pins.json","runtime-original975-pins.json","runtime-tracked980-git-inventory.json",
    "runtime-harness-preparation-linux-01a16039-v1.json","runtime-four-observed-nodeids-linux-01a16039.json",
    "prepare_runtime_source_linux_01a16039.py","revise_runtime_filtered_count_linux_01a16039.py",
    "refine_runtime_vv_metadata_linux_01a16039.py","close_runtime_four_packet_linux_01a16039.py"]
for name in names:evidence[name]=sha(HERE/name)
for directory in ("history/runtime-preparation-stop1","history/runtime-count981-revision","history/runtime-vv-preparation-revision"):
    for path in sorted((HERE/directory).rglob("*")):
        if path.is_file():evidence[path.relative_to(HERE).as_posix()]=sha(path)
evidence_path=HERE/"runtime-four-evidence-pins-linux-01a16039.json"
write(evidence_path,evidence)
packet={
    "status":"COMPLETED_FOUR_FRESH_DURATION_COHORT47_AUTHOR_CLOSED_PENDING_ROOT_INDEPENDENT_AUDITS",
    "runtime_epoch":RUN.relative_to(HERE).as_posix(),"terminal_sha256":sha(RUN/"terminal.json"),
    "external_source_static_harness_release_pins":external,
    "evidence":{"path":evidence_path.name,"sha256":sha(evidence_path),"entries":len(evidence)},
    "source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"candidate6_pins":candidate,
    "private_snapshot":"tracked979 at ab154 + NEW2 =981, exact original975 plus four overlays. Exact tracked.claude/settings.json excluded by root without reading/copying/stubbing; ignoredlocal/env/cache/Git/account paths excluded.",
    "not_gate_snapshot":"Private981 is distinct from rootwhole2gate981(actual980+ignoredlocal1). Equal counts do not mean equal inventories. No rootwholepartialraws read or actualfreeze acceptance claimed here.",
    "observed_legs":rows,"observed_cases_each_leg":47,"observed_families_each_leg":15,
    "observed_total_case_executions":188,"source981_and_original975_before_after_exact":True,
    "original_full_conftest_loaded":True,"conftest_sha256":pins["tests/conftest.py"],
    "original_pytest_strict_config_and_gate_profile":"Original conftest, PROJECT_ROOT=/tmp/source, unchanged pytest addopts including strictmarkers/config/importlib/default marker expression. gate profile500/databaseNone/derandomized; no property-example coverage claim.",
    "old37_clock_cases_or_reader_kernel_frame_baselines_repeated":False,
    "source_static_preparation_history":"Original packetbc928/141pins unchanged. Initial metadata STOP before copy for trackedClaudeconfig; root selected honest filtered981. Old982host/plan and old38174vvparser retained PREPARED_NOT_EXECUTED. Space-safe parser fixed before any container/test; current fourleg epoch has no metadataRED.",
    "raw_hash_semantics":"Actual subprocess stdout/stderr and rawJUnit bytes, SHA256 without text/newline normalization.",
    "isolation":"Four fresh immutable b04f/6be338 containers, sequential MAXONEcachefunctional, networknone/readonlyroot/uid1000/defaultHOME/capdrop/noprivileges/512MiB/privatecopy. Only filtered test snapshot and controls mounted; generated private Hypothesis/pytest caches are not copied host configuration.",
    "current_policy_exception_actual_manifest_or_implementation_accepted":False,
    "fullowner_5sflock_acquisition_cadence_UTC_or_actualSI3_R11_proved":False,
    "limits":"Bounded native-duration helper and exact proposed CLKpolicy behavior only; no wallresponse/suspend/powerloss/currentness/readiness guarantee, no reader/kernel revalidation, no automatic policy or safebox approval.",
    "actual_source_docs_HF_SAME2_memory_git_sync_router_accounts_models_network_modified":False,
    "next":"Root and independent completed audits. Then independent source/static review of held-auth5539 as separately delegated; no held-auth runtime or actual adoption follows.",
}
write(HERE/"runtime-four-completed-packet-linux-01a16039.json",packet)
print(json.dumps({"packet":str(HERE/"runtime-four-completed-packet-linux-01a16039.json"),
    "sha256":sha(HERE/"runtime-four-completed-packet-linux-01a16039.json"),"entries":len(evidence),
    "observed_each_leg":47,"legs":4,"old37_rerun":False}))
