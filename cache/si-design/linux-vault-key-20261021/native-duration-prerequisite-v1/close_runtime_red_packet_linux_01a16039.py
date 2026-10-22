"""Preserve two GREEN legs plus ARM timeout raw partial evidence; no reruns."""
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

HERE=Path(__file__).resolve().parent
RUN=HERE/"focused-runtime/epoch-1792650016893644400"
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())


def write(path,value):
    assert not path.exists(),path
    path.write_bytes((json.dumps(value,indent=2)+"\n").encode("utf-8"))


terminal=read(RUN/"terminal.json")
assert terminal["status"]=="RED_STOPPED" and len(terminal["legs"])==3
assert sha(RUN/"terminal.json")=="ab13beeaa0219d3bbffa748ee8bd80532b2ea776dbd698fa69618bcdce0d19a2"
assert not (RUN/"arm64-B").exists()
pins=read(HERE/"runtime-source981-pins.json")
plan=read(HERE/"runtime-plan-linux-01a16039-v1.json")
base=read(HERE/"runtime-base979-pins.json")
unchanged=read(HERE/"runtime-original975-pins.json")
candidate=read(HERE/"candidate-pins.json")
assert len(pins)==981 and len(base)==979 and len(unchanged)==975 and pins==base|candidate
snapshot=HERE/"runtime-source"
assert {p.relative_to(snapshot).as_posix():sha(p) for p in snapshot.rglob("*") if p.is_file()}==pins
assert all(sha(HERE/"candidate"/p)==sha(HERE/"frozen-candidate6"/p)==value for p,value in candidate.items())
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
for path,value in external.items():assert sha(HERE/path)==value,path
rows=[]
all_ids=None
pattern=rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$"
for name,terminal_row in zip(("amd64-A","amd64-B","arm64-A"),terminal["legs"],strict=True):
    out=RUN/name
    receipt=read(out/"receipt.json")
    assert terminal_row["directory"]==name and sha(out/"receipt.json")==terminal_row["receipt_sha256"]
    assert sha(out/"stdout.txt")==receipt["stdout_sha256"]
    assert sha(out/"stderr.txt")==receipt["stderr_sha256"]
    assert not (out/"stderr.txt").read_bytes()
    vv=[m.group(1).decode("utf-8") for m in re.finditer(pattern,(out/"stdout.txt").read_bytes(),re.MULTILINE)]
    assert vv==receipt["successful_unique_vv_nodeids"] and len(vv)==len(set(vv))
    assert receipt["source981_before_after_exact"]
    assert receipt["source981_pins_sha256"]==external["runtime-source981-pins.json"]
    row={"leg":name,"receipt_sha256":sha(out/"receipt.json"),"stdout_sha256":sha(out/"stdout.txt"),
         "stderr_sha256":sha(out/"stderr.txt"),"exit":receipt["exit"],"seconds":receipt["seconds"],
         "observed_unique_vv_passed":len(vv),"nodeids":vv}
    if name.startswith("amd64"):
        proof=read(out/"proof.json")
        assert receipt["proof"]==proof and receipt["exit"]==proof["pytest_exit"]==0
        assert len(vv)==47 and vv==proof["collected_unique_nodeids"]
        assert proof["all_selected_passed_no_skips_errors"]
        assert proof["collection_errors"]==proof["deselected"]==[]
        assert proof["observed_cases_by_module"]==plan["module_static_forecasts"]
        assert {node.split("[",1)[0] for node in vv}==set(plan["expected_families"])
        assert len(proof["reports"])==141 and all(r["outcome"]=="passed" for r in proof["reports"])
        for phase in ("setup","call","teardown"):
            assert [r["nodeid"] for r in proof["reports"] if r["when"]==phase]==vv
        assert proof["original_conftest_loaded_without_stub"] and proof["original_conftest_sha256"]==pins["tests/conftest.py"]
        assert proof["PROJECT_ROOT"]=="/tmp/source" and proof["source981_before_after_exact"]
        assert proof["hypothesis_profile"]=="gate" and proof["hypothesis_max_examples"]==500
        assert proof["hypothesis_database"] is None and proof["hypothesis_derandomized"] is True
        assert proof["uid"]==proof["gid"]==1000 and proof["HOME"]=="/home/tester"
        assert proof["python"].startswith("3.14.8 ") and proof["machine"]=="x86_64"
        assert proof["network_interfaces"]==["lo"] and proof["security_status"]=={"CapEff":"0000000000000000","NoNewPrivs":"1"}
        assert sha(out/"report.xml")==proof["junit_raw_sha256"]
        suite=ET.fromstring((out/"report.xml").read_bytes()).find("testsuite")
        assert suite is not None and {k:suite.attrib[k] for k in ("tests","failures","errors","skipped")}=={
            "tests":"47","failures":"0","errors":"0","skipped":"0"}
        cases=suite.findall("testcase")
        assert len(cases)==47 and all(len(case)==0 for case in cases)
        assert [case.attrib["name"] for case in cases]==[node.split("::",1)[1] for node in vv]
        if all_ids is None:all_ids=vv
        else:assert all_ids==vv
        row.update({"status":"COMPLETE_GREEN47_ONLY","full_setup_call_teardown_pass_proof":True,
            "proof_sha256":sha(out/"proof.json"),"junit_raw_sha256":sha(out/"report.xml"),
            "observed_module_counts":proof["observed_cases_by_module"],"source_private_and_snapshot_after_exact":True})
    else:
        assert receipt["exit"]==124 and receipt["proof"] is None and len(vv)==45
        assert vv==all_ids[:45]
        assert not (out/"proof.json").exists() and not (out/"report.xml").exists()
        raw=(out/"stdout.txt").read_bytes()
        assert b"FAILED" not in raw and b"ERROR" not in raw
        pending=all_ids[45:]
        assert pending==[
            "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
            "tests/architecture/test_tripwires.py::test_no_code_rule_is_silenced_with_noqa_in_src"]
        assert raw.rstrip().endswith(pending[0].encode("utf-8"))
        command=receipt["command"]
        name_of_container=command[command.index("--name")+1]
        assert (out/"timeout-kill-stdout.txt").read_bytes().strip().decode("utf-8")==name_of_container
        assert not (out/"timeout-kill-stderr.txt").read_bytes()
        check=subprocess.run(["docker","ps","-a","--filter","name=^/"+name_of_container+"$","--format","{{.Names}}"],capture_output=True,check=True)
        assert not check.stdout and not check.stderr
        (out/"posttimeout-owned-container-check.stdout.txt").write_bytes(check.stdout)
        (out/"posttimeout-owned-container-check.stderr.txt").write_bytes(check.stderr)
        write(out/"posttimeout-owned-container-check.json",{"command":["docker","ps","-a","--filter","name=^/"+name_of_container+"$","--format","{{.Names}}"],"exit":check.returncode,"named_container_remaining":False})
        row.update({"status":"TIMEOUT124_PARTIAL45_VV_PASS_ONLY_NOT_FULL_LEG",
            "full_setup_call_teardown_or_postrun_private_source_proof_available":False,
            "raw_passed_new43_and_clock_HYG2":True,"pending_scope_started_no_outcome":pending[0],
            "pending_suppressions_not_started":pending[1],"functional_failure_observed":False,
            "host_timeout_seconds":300,"cause_of_latency":"UNPROVEN",
            "controlled_named_container_killed_and_absent":True})
    rows.append(row)
assert not {node.split("[",1)[0] for row in rows for node in row["nodeids"]}&set(plan["old37_unselected_families"])
assert {p.relative_to(snapshot).as_posix():sha(p) for p in snapshot.rglob("*") if p.is_file()}==pins
evidence={p.relative_to(HERE).as_posix():sha(p) for p in sorted(RUN.rglob("*")) if p.is_file()}
for p in snapshot.rglob("*"):
    if p.is_file():evidence[p.relative_to(HERE).as_posix()]=sha(p)
for path in (*external,"runtime-base979-pins.json","runtime-original975-pins.json","runtime-tracked980-git-inventory.json",
             "runtime-harness-preparation-linux-01a16039-v1.json","close_runtime_red_packet_linux_01a16039.py",
             "close_runtime_four_packet_linux_01a16039.py"):
    evidence[path]=sha(HERE/path)
evidence_path=HERE/"runtime-red-evidence-pins-linux-01a16039.json"
write(evidence_path,evidence)
packet={
    "status":"RED_HOST_TIMEOUT_STOPPED_AFTER_TWO_COMPLETE_AMD47_AND_PARTIAL_ARM45_NO_RETRY",
    "runtime_epoch":RUN.relative_to(HERE).as_posix(),"terminal_sha256":sha(RUN/"terminal.json"),
    "external_pins":external,"evidence":{"path":evidence_path.name,"sha256":sha(evidence_path),"entries":len(evidence)},
    "source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"candidate6_pins":candidate,
    "observed_legs":rows,"complete_GREEN47_legs":2,"partial_timeout_legs":1,"unexecuted_legs":["arm64-B"],
    "ARM_unverified":"ARM-A scope test started but no result; suppression test notstarted. ARM-A has no terminal hook/XML or private postrun-source proof. ARM-B all47 unexecuted. No fourleg/fullARM acceptance.",
    "distinct_credits":"AMD-A/B47each proven raw-vv/hook141phases/JUnit/source981beforeafter/fulloriginalconftest. ARM-A only45 raw-vv callPASSED lines before timeout, no full-phase/47claim. No new failed product assertion observed; host elapsed timeout is not a demonstrated semantic defect or proven contention cause.",
    "snapshot":"Private981=filteredtracked979+NEW2/other975rawexact; not rootwholegate981=actual980+ignoredlocal1. Claudesettings/env/ignoredcache excluded; originalconftest/code/config present.",
    "raw_hash_semantics":"Actual raw subprocess/JUnit bytes; no text normalization.",
    "old37_reader_kernel_frame_or_other_suites_rerun":False,
    "retry_timeout_change_selector_removal_or_source_change_after_RED":False,
    "current_clock_policy_actual_adoption_manifest_fullowner_5sacquisition_or_R11_acceptance":False,
    "actual_source_docs_HF_SAME2_memory_git_sync_router_accounts_models_network_modified":False,
    "next":"Root+independent RED completed audit before any continuation. Preserve all3legs/timeout300 and sourceepoch. Separate independent held-auth source/static review allowed; no held-auth or furtherduration runtime.",
}
write(HERE/"runtime-red-completed-packet-linux-01a16039.json",packet)
print(json.dumps({"packet":str(HERE/"runtime-red-completed-packet-linux-01a16039.json"),"sha256":sha(HERE/"runtime-red-completed-packet-linux-01a16039.json"),"entries":len(evidence),"complete_AMD47_legs":2,"ARM_partial_vv_passed":45,"ARMB_executed":False}))
