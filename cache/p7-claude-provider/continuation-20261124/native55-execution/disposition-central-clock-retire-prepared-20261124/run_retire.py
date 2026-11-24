"""Prepared CACHE glue: one official cc65/test2 guarded incident retirement.

No delivery.json is supplied by preparation. The parent supplies the actual
terminal census/result pins and P6 Root-authored canonical ACK only after its
inspection. This driver never authors or reserializes an ACK and never removes
the historical 81dd source/input. Execution remains separately authorized.
"""
from __future__ import annotations

import ast
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import sys
import traceback
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).resolve().parent
PARENT = C / ".cache/integration/frozen"
CENSUS_AREA = AREA.parent / "disposition-central-clock-read-profile-execution-20261124"
HEAD = "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
BASE = "b9f4383aabb7d1e8dd11b2e149edb893a3632bf4"
RUN = "DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4"
ORIGINAL_HELPER = "72f14ef8d78515c004adccf66977c97ca4754ee09f553a6261d841564e9def5b"
ORIGINAL_NATIVE = "5053bb040b0557e1dd5036fa86471a6a1b1f3ef6938c069f9a3be2fb1164150d"
GATE_SHA = "2bf9b53635dbb0963e90693bf1766290fd3c020c7fb2aef5f2da304c7c4e4b45"
REVIEW_SHA = "696970d8964b0e4752ab1e864a076038cf6e7b406ad2d8edcc7a73ba0becdff7"
TOOL_REVIEW_SHA = "0bc5a2bf7b5979af0afbf79dd4eb3f8ac88c4312cb7dc1256793cf22388d8985"
WORKFLOW = {
    "qualify.py": "50c090b87961a9316973973c723ccec509547ec99db4bb364457ba24c5ad6144",
    "run_with_receipt.py": "379f315c7b9e48f7474166dace0b93d35c2c16c32ac22312f81b2e899151aec0",
    "pregate.py": "43acd2a3a42f065b7f58a4a67131df703f1803f7ab1e8a388523cd448d292247",
}
CLOCK_SCOPE = "OUTSIDE_PRODUCT_HORIZON_REMOTE_READ_METADATA"
CENSUS_NAMES = ("census.json", "census-report.json", "census.log")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def regular(path):
    require(not path.is_symlink() and not path.is_junction()
            and stat.S_ISREG(path.stat(follow_symlinks=False).st_mode),
            "Linked or nonregular input: " + str(path))
    return path


def pinned_file(row, expected=None):
    path = regular(Path(row["path"]))
    if expected is not None:
        require(path.resolve() == expected.resolve(), "Unexpected input path")
    require(sha(path) == row["sha256"], "Pinned input changed: " + str(path))
    return path


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "Tool unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def check_workflow(delivery):
    rows = delivery["workflow_pins"]
    require(len(rows) == len(WORKFLOW), "Complete shared workflow pins required")
    actual = {}
    for row in rows:
        path = pinned_file(row)
        actual[path.resolve()] = row["sha256"]
    expected = {(C / "_wf/claude-85437152" / name).resolve(): digest
                for name, digest in WORKFLOW.items()}
    require(actual == expected, "Shared workflow differs from reviewed qualification")


def qualification(row, leg, receipt):
    result = json.loads(pinned_file(row).read_text(encoding="utf-8"))
    require(result["head"] == HEAD and result["base"] == BASE
            and result["leg"] == leg and result["target"] == "x86"
            and result["status"] == "GREEN" and result["gate_exit"] == 0
            and result["exit"] == 0 and result["worktree_removed"] is True
            and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED",
            "Actual exact-source official x86 qualification is not GREEN")
    archive = regular(Path(result["archive"]))
    require(sha(archive) == result["archive_sha256"], "Qualification archive changed")
    with zipfile.ZipFile(archive) as saved:
        require(saved.testzip() is None, "Qualification archive CRC")
        pre = saved.read("workflow/pregate.stdout.txt").decode("utf-8")
    require(any(line.startswith("PREGATE GREEN ") for line in pre.splitlines()),
            "Full official pre-gate missing")
    require(result["required"] == receipt.selected_scope(pre, leg), "Tool-selected scope differs")
    return result, pre


def verify_source_delivery(delivery, q):
    require(delivery["head"] == HEAD and delivery["base"] == BASE,
            "Only actual cc65 versus b9 delivery accepted")
    source = Path(delivery["source"])
    require(source.resolve().parent == (C / ".cache/integration").resolve()
            and not source.is_symlink() and not source.is_junction(),
            "Source outside owned integration inputs")
    r = q.receipt
    review_path = pinned_file(delivery["source_review"])
    require(sha(review_path) == REVIEW_SHA, "Actual source review differs")
    review = json.loads(review_path.read_text(encoding="utf-8"))
    require(review["status"] == delivery["source_review_status"] == "ACTUAL_SOURCE_CLOSED0"
            and review["open_findings"] == [] and review["head"] == HEAD
            and review["base"] == BASE and review["same_integrated_review"] is True
            and review["reviewer"] == "/root/p6_integrated_review"
            and review["path"] == "scripts/linux_gate.py"
            and review["after_sha256"] == sha(source / review["path"]) == GATE_SHA,
            "Exact integrated source review not closed")
    proof = review["independent_static_proof"]
    require(all(proof[name] is True for name in (
        "helper72f_byteheld", "native_program5053_byteheld",
        "installed_shared_pregate43acd_byteheld")), "Unchanged original inputs not proven")
    tool_path = pinned_file(delivery["tool_review"])
    require(sha(tool_path) == TOOL_REVIEW_SHA, "Existing finite tool review differs")
    tool = json.loads(tool_path.read_text(encoding="utf-8"))
    require(tool["status"] == delivery["tool_review_status"]
            == "TOOL_SOURCE_CLOSED_0_ACTUAL_5B_CONTROLS_11"
            and tool["findings"] == [] and tool["same_integrated_review"] is True
            and tool["reviewer"] == review["reviewer"]
            and tool["scope"]["consumer_head"] == BASE
            and tool["scope"]["after_sha256"] == sha(r.PREGATE) == WORKFLOW["pregate.py"]
            and tool["scope"]["consumer_sha256"]
            == sha(source / "scripts/linux_cli_incident_retire.py") == ORIGINAL_HELPER,
            "Original finite policy/helper differs")
    pinned_file(tool["actual_controls"])
    controls = tool["actual_controls"]
    require(controls["sha256"] == "6f43676a5e4bc8d40b9839680c3942e58ca5be4afbd8b06de3914191e3e6e0db"
            and len(controls["cases"]) == 11
            and all(case["status"] == "PASS" for case in controls["cases"]),
            "Original unchanged11 actual controls not closed")
    b, pre = qualification(delivery["B_result"], "B", r)
    required_a = r.selected_scope(pre, "A")
    a_evidence = "NOT_REQUIRED_BY_FULL_OFFICIAL_PRE_GATE"
    if required_a:
        a, a_pre = qualification(delivery["A_result"], "A", r)
        require(r.selected_scope(a_pre, "A") == required_a, "Required A scope differs")
        a_evidence = a["archive"]
    else:
        require(delivery.get("A_result") is None, "Unexpected A for empty official scope")
    identity = r.ident(source)
    require(identity["head"] == HEAD and identity["detached"]
            and not identity["status_porcelain"] and q.common_dir(source) == q.common_dir(C),
            "Source input not exact clean detached same repository")
    published = json.loads(pinned_file(delivery["publication_response"]).read_text(encoding="utf-8"))
    require(published["ref"] == delivery["published_ref"]
            and published["object"]["type"] == "commit"
            and published["object"]["sha"] == HEAD,
            "Actual saved publication response differs; no Git network lookup")
    parsed = ast.parse((source / "scripts/linux_cli_incident_retire.py").read_text(encoding="utf-8"))
    native = [node.value.value for node in parsed.body
              if isinstance(node, ast.Assign) and len(node.targets) == 1
              and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "_NATIVE"
              and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)]
    require(len(native) == 1 and hashlib.sha256(native[0].encode("utf-8")).hexdigest()
            == delivery["native_program_sha256"] == ORIGINAL_NATIVE,
            "Original native5053 program differs")
    return source, identity, b["archive"], a_evidence


def utc_metadata(report):
    require(report["clock_scope"] == CLOCK_SCOPE, "Original clock metadata scope differs")
    for key in ("read_started_utc", "read_ended_utc"):
        require(isinstance(report[key], str), "Original clock metadata absent")
        require(datetime.datetime.fromisoformat(report[key]).utcoffset() == datetime.timedelta(0),
                "Original clock metadata not UTC")
    # No ordering, age or clock-movement veto. The native recheck determines current facts.


def verify_census(config, delivery, r, helper):
    result_path = pinned_file(config["census_result"], CENSUS_AREA / "CENSUS_RESULT.json")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    require(result["head"] == HEAD and result["status"]
            == "CENSUS_RECORDED_PENDING_ROOT_INSPECTION_AND_ACK"
            and result["exit"] == 0 and result["child_exit"] == 0
            and result["receipt_state"] == "TERMINAL"
            and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
            and result["worktree_removed"] is True and result["receipt_return"] in (0, 3)
            and result["native_case_accepted"] is False and result["phase_accepted"] is False
            and result["old_namespace_released"] is False
            and result["delivery_sha256"] == config["census_delivery"]["sha256"]
            and result["label"] == delivery["label"]
            and Path(result["evidence"]).resolve() == (CENSUS_AREA / "evidence").resolve(),
            "Actual completed fresh census not proven")
    archive = regular(Path(result["archive"]))
    require(sha(archive) == result["archive_sha256"], "Actual census archive SHA differs")
    receipt_path = regular(Path(result["receipt"]))
    require(receipt_path.resolve() == (C / ".cache/integration/receipts"
            / (delivery["label"] + ".json")).resolve(), "Census receipt path differs")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    require(receipt["label"] == delivery["label"] and receipt["state"] == "TERMINAL"
            and receipt["exit"] == 0 and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
            and receipt["result_lines"] == [] and receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
            and receipt["before"]["head"] == HEAD and r.unchanged(receipt["before"], receipt["after"])
            and not receipt["after"]["status_porcelain"]
            and receipt["command"] == ["scripts/linux_gate.py", "router-cli-incident-retire",
                "--phase", "census", "--evidence", result["evidence"]],
            "Actual terminal metadata census receipt differs")
    inputs = {name: regular(CENSUS_AREA / "evidence" / name).read_bytes() for name in CENSUS_NAMES}
    raw = inputs["census.json"]
    helper.parse_census(raw, program_sha256=ORIGINAL_NATIVE, source_head=HEAD)
    digest = hashlib.sha256(raw).hexdigest()
    report = json.loads(inputs["census-report.json"])
    require(report["verdict"] == "CENSUS_RECORDED" and report["source_head"] == HEAD
            and report["program_sha256"] == ORIGINAL_NATIVE
            and report["census_sha256"] == digest == result["census_sha256"]
            and report["native_case_accepted"] is False and report["phase_accepted"] is False
            and report == result["census_report"], "Actual census report binding differs")
    utc_metadata(report)
    markers = [line.removeprefix("CLI-INCIDENT-CENSUS ") for line
               in inputs["census.log"].decode("utf-8").splitlines()
               if line.startswith("CLI-INCIDENT-CENSUS ")]
    require(len(markers) == 1 and markers[0].encode("ascii") == raw,
            "Actual canonical native census marker differs")
    with zipfile.ZipFile(archive) as saved:
        require(saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())),
                "Actual census archive CRC/member uniqueness differs")
        for name, data in inputs.items():
            require(saved.read("workflow/evidence/" + name) == data,
                    "Actual archived census bytes differ")
        for name, row in (("run_census.py", config["census_driver"]),
                          ("delivery.json", config["census_delivery"])):
            require(saved.read("workflow/" + name) == pinned_file(row, CENSUS_AREA / name).read_bytes(),
                    "Actual archived census driver/delivery differs")
        require(saved.read("receipts/" + receipt_path.name) == receipt_path.read_bytes(),
                "Actual archived terminal census receipt differs")
        for stage in ("before", "after"):
            observation = json.loads(saved.read("workflow/load-memory-" + stage + ".json"))
            require(observation["target"] == "test2" and observation["exit"] == 0,
                    "Actual census router-load observation not terminal")
    ack_path = pinned_file(config["root_ack"])
    ack_raw = ack_path.read_bytes()
    # The official canonical parser requires exactly 8 sorted compact ASCII fields,
    # no duplicate fields, no newline, and this exact birth/run/target/source/census.
    # Authorship is the existing P6 Root delivery/HANDOFF; no flag invents approval.
    helper.parse_ack(ack_raw, census_sha256=digest,
                     program_sha256=ORIGINAL_NATIVE, source_head=HEAD)
    return result, inputs, ack_raw, digest


def main():
    require(Path(sys.executable).resolve() == Path("C:/Python314/python.exe").resolve()
            and sys.flags.isolated and sys.dont_write_bytecode, "Use approved C314 -I -B transport")
    config_path = regular(AREA / "delivery.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    require(config["format"] == "p7.central-clock-retirement-delivery.v1", "Unknown delivery format")
    census_delivery = pinned_file(config["census_delivery"], CENSUS_AREA / "delivery.json")
    delivery = json.loads(census_delivery.read_text(encoding="utf-8"))
    check_workflow(delivery)
    q = load("p7_cc65_retire_qualify", C / "_wf/claude-85437152/qualify.py")
    r = q.receipt
    label = r.valid_label(config["label"])
    require(label.startswith("P7-CLI-RETIRE-CC65-TEST2-"), "Fresh dedicated retirement label required")
    source, input_before, b_archive, a_archive = verify_source_delivery(delivery, q)
    helper = load("p7_cc65_retire_official_codec", source / "scripts/linux_cli_incident_retire.py")
    census, census_inputs, ack_raw, census_sha = verify_census(config, delivery, r, helper)
    frozen, evidence = PARENT / label, AREA / "evidence"
    require(not r.present(frozen) and not r.present(evidence)
            and not r.present(AREA / "RETIREMENT_SOURCE.json")
            and not r.present(AREA / "RETIREMENT_RESULT.json"), "Used operation retained; use new preparation")
    record = {"scope": "OFFICIAL_GUARDED_INCIDENT_RETIREMENT_NOT_TEST_OR_PHASE_ACCEPTANCE",
              "label": label, "head": HEAD, "base": BASE, "source": str(source),
              "frozen": str(frozen), "evidence": str(evidence),
              "delivery_sha256": sha(config_path), "census_sha256": census_sha,
              "census_result": config["census_result"], "census_archive": census["archive"],
              "census_archive_sha256": census["archive_sha256"], "root_ack": config["root_ack"],
              "transport_interpreter": str(Path(sys.executable).resolve()),
              "driver_flags": ["-I", "-B"], "official_receipt_child_flags": ["-I"],
              "clock_composition": "ORIGINAL_CENTRAL_CLOCK_REVIEWED_READONLY_DEVELOPMENT_PROFILE",
              "x86_B_archive": b_archive, "x86_A": a_archive,
              "status": "PREPARING", "native_case_accepted": False, "phase_accepted": False,
              "old_namespace_released": False, "historical81dd_freeze_or_input_removed": False,
              "worktree_removed": False}
    r.write_json(AREA / "RETIREMENT_SOURCE.json", record)
    created = terminal = False
    before = None
    exit_code = 3

    def observation(gate, stage):
        started = datetime.datetime.now(datetime.UTC).isoformat()
        code, raw = gate.RouterLink.default("test2").remote(
            "cat /proc/loadavg /proc/meminfo", cwd=AREA, timeout_s=15)
        r.write_json(AREA / ("load-memory-" + stage + ".json"), {
            "scope": "OUTSIDE_PRODUCT_HORIZON_PUBLIC_LOAD_METADATA_NOT_PEAK_OR_PERFORMANCE_ACCEPTANCE",
            "stage": stage, "target": "test2", "read_started_utc": started,
            "read_ended_utc": datetime.datetime.now(datetime.UTC).isoformat(), "exit": code, "stdout": raw})
        require(code == 0, "Read-only router load observation failed; retain freeze")

    try:
        r.git(C, "worktree", "add", "--detach", str(frozen), HEAD)
        created = True
        before = r.ident(frozen)
        require(before["head"] == HEAD and before["detached"] and not before["status_porcelain"],
                "Frozen source differs")
        record["before"] = before
        manifest_path = C / ".cache/sync-router/manifest.json"
        configured = json.loads(manifest_path.read_text(encoding="utf-8"))
        selected = {key: configured[key] for key in ("identity", "test_host", "test_port") if key in configured}
        require(isinstance(selected.get("identity"), str) and selected["identity"],
                "Existing canonical public identity reference absent")
        transport = frozen / ".cache/sync-router/manifest.json"
        transport.parent.mkdir(parents=True, exist_ok=True)
        with transport.open("x", encoding="utf-8") as stream:
            json.dump(selected, stream, sort_keys=True)
        record["transport_metadata"] = {"source": str(manifest_path), "copied_fields": list(selected),
                                        "private_key_material_copied": False}
        evidence.mkdir()
        # DATA copies only. Original census area and actual Root ACK remain byte untouched.
        for name, data in {**census_inputs, "root-ack.json": ack_raw}.items():
            path = evidence / name
            with path.open("xb") as stream:
                stream.write(data)
            require(path.read_bytes() == data, "Persisted input copy differs")
        gate = load("p7_cc65_retire_observer", frozen / "scripts/linux_gate.py")
        observation(gate, "before")
        # Recheck actual inputs immediately before the official receipt/guarded effect.
        check_workflow(delivery)
        require(sha(config_path) == record["delivery_sha256"], "Retirement delivery changed")
        verify_census(config, delivery, r, helper)
        require(r.unchanged(input_before, r.ident(source)), "Qualified input changed before retirement")
        record["status"] = "OFFICIAL_GUARDED_RETIREMENT_RUNNING"
        r.write_json(AREA / "RETIREMENT_SOURCE.json", record)
        receipt_code, run = r.run_receipted(frozen, label, [
            "router-cli-incident-retire", "--phase", "retire", "--evidence", str(evidence),
            "--root-ack", str(evidence / "root-ack.json")], diagnostic=True, expected=before)
        record.update(receipt_return=receipt_code, child_exit=run["exit"],
                      receipt=str(C / ".cache/integration/receipts" / (label + ".json")),
                      receipt_state=run["state"], identity=run["identity"])
        require(run["state"] == "TERMINAL" and run["exit"] == 0
                and run["identity"] == "PROVEN_CLEAN_AND_UNCHANGED",
                "Official metadata child/source/terminal unproven; preserve")
        require(receipt_code in (0, 3) and run["result_lines"] == [], "Unexpected metadata receipt result")
        report = json.loads((evidence / "retire-report.json").read_text(encoding="utf-8"))
        expected = {"run": RUN, "target": "test2", "dev": 27, "ino": 36966953,
                    "census_sha256": census_sha, "namespace_removed": True,
                    "native_case_accepted": False, "phase_accepted": False}
        require(report["verdict"] == "RETIRED" and report["source_head"] == HEAD
                and report["program_sha256"] == ORIGINAL_NATIVE
                and all(type(report[key]) is type(value) and report[key] == value
                        for key, value in expected.items()), "Actual retirement report binding differs")
        utc_metadata(report)
        lines = (evidence / "retire.log").read_text(encoding="utf-8").splitlines()
        markers = [line.removeprefix("CLI-INCIDENT-RETIRED ") for line in lines
                   if line.startswith("CLI-INCIDENT-RETIRED ")]
        require(lines.count("ROOT-ROLE-NAMESPACE-REMOVED") == 1
                and len(markers) == 1 and markers[0].encode("ascii") == helper.canonical(expected),
                "Actual original CLEAN/removal markers differ")
        for name, data in {**census_inputs, "root-ack.json": ack_raw}.items():
            require((evidence / name).read_bytes() == data, "Copied original evidence changed")
        record.update(retirement_report=report, namespace_removed_reported=True,
                      metadata_receipt_interpretation="Wrapper return3 can mean no pytest GREEN marker; actual terminal childexit0/source identity plus RETIRED/report/log prove this incident retirement only")
        observation(gate, "after")
        terminal = True
        record["status"] = "RETIRED_PENDING_FINAL_SOURCE_AND_BYTE_ARCHIVE"
        exit_code = 0
    except BaseException as error:
        record.update(status="PRESERVED_UNCERTAINTY", error=type(error).__name__ + ": " + str(error))
        (AREA / "retirement-error.txt").write_text(traceback.format_exc(), encoding="utf-8", newline="\n")
    if created:
        try:
            record["after"] = r.ident(frozen)
            require(r.unchanged(before, record["after"]) and not record["after"]["status_porcelain"],
                    "Final frozen source identity changed; retain")
            require(r.unchanged(input_before, r.ident(source)), "Original source input changed; retain")
            check_workflow(delivery)
            require(sha(config_path) == record["delivery_sha256"], "Retirement delivery changed; retain")
            verify_census(config, delivery, r, helper)
            record["identity"] = "PROVEN_CLEAN_AND_UNCHANGED"
        except BaseException as error:
            terminal = False
            exit_code = 3
            record.update(status="PRESERVED_UNCERTAINTY", identity="IDENTITY_UNPROVEN",
                          source_after_error=str(error))
    r.write_json(AREA / "RETIREMENT_SOURCE.json", record)
    try:
        archive, digest = q.archive_logs(AREA, frozen, label)
        record.update(archive=str(archive), archive_sha256=digest)
        with zipfile.ZipFile(archive) as saved:
            require(saved.testzip() is None and sha(archive) == digest, "Retirement archive CRC/SHA")
            if terminal:
                for name in (*CENSUS_NAMES, "root-ack.json", "retire-report.json", "retire.log"):
                    require(saved.read("workflow/evidence/" + name) == (evidence / name).read_bytes(),
                            "Archived retirement/census/ACK bytes differ")
        if terminal and exit_code == 0 and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED":
            # Only this new metadata freeze; official cleanup enforces actual locks/nested ownership.
            q.cleanup(frozen, PARENT, source, before)
            record.update(worktree_removed=True, old_namespace_released=True,
                          status="RETIRED_WITH_ARCHIVED_EVIDENCE")
    except BaseException as error:
        record.update(archive_or_cleanup_error=str(error), status="PRESERVED_UNCERTAINTY")
        exit_code = 3
    record["exit"] = exit_code
    r.write_json(AREA / "RETIREMENT_RESULT.json", record)
    print(json.dumps(record, indent=2), flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
