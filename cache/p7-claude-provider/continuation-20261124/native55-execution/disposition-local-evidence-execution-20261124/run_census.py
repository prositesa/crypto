"""Owned CACHE local-evidence Census driver; actual closed delivery.json required.

Only the official metadata census command is permitted here. This driver neither
creates Root ACK nor retires the original namespace, and grants no test acceptance.
"""
from __future__ import annotations

import ast
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import traceback
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).resolve().parent
PARENT = C / ".cache/integration/frozen"
RUN = "DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4"
CLOCK_SCOPE = "OUTSIDE_PRODUCT_HORIZON_REMOTE_READ_METADATA"
EXPECTED_HELPER = "314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157"
EXPECTED_NATIVE = "b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4"
EXPECTED_BASE = "e36773bbba3a79642f21e4544bee3b059f586bd0"
CLOCK_REVIEW_SHA = "696970d8964b0e4752ab1e864a076038cf6e7b406ad2d8edcc7a73ba0becdff7"
PARENT_REVIEW_SHA = "f1a18d5480e56f78ad92f3861a62f8d370a6e36e3f1e17e408d912bb8a5f8f6b"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "Tool unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def pinned_file(row):
    path = Path(row["path"])
    require(sha(path) == row["sha256"], "Pinned evidence/tool changed: " + str(path))
    return path


def qualification(row, leg, head, base, receipt):
    result = json.loads(pinned_file(row).read_text(encoding="utf-8"))
    require(
        result["head"] == head and result["base"] == base
        and result["leg"] == leg and result["target"] == "x86"
        and result["status"] == "GREEN" and result["gate_exit"] == 0
        and result["exit"] == 0 and result["worktree_removed"] is True
        and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED",
        "Actual exact-source x86 qualification is not GREEN",
    )
    archive = Path(result["archive"])
    require(sha(archive) == result["archive_sha256"], "Qualification archive changed")
    with zipfile.ZipFile(archive) as saved:
        require(saved.testzip() is None, "Qualification archive CRC")
        pre = saved.read("workflow/pregate.stdout.txt").decode("utf-8")
        receipt_member = "receipts/" + result["label"] + ".json"
        receipt_raw = saved.read(receipt_member)
    actual = json.loads(receipt_raw)
    command = actual["command"]
    require(actual["label"] == result["label"] and actual["state"] == "TERMINAL" and actual["exit"] == 0 and actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and actual["before"]["head"] == head and actual["after"]["head"] == head and command[:2] == ["scripts/linux_gate.py", "pytest"] and command[command.index("--leg") + 1] == leg, "Actual archived qualification receipt differs or missing")
    require(any(line.startswith("PREGATE GREEN ") for line in pre.splitlines()), "Full pre-gate missing")
    require(result["required"] == receipt.selected_scope(pre, leg), "Tool-selected scope differs")
    proof = {"label": result["label"], "leg": leg, "status": "GREEN", "required": result["required"], "result_receipt": result["receipt"], "receipt_archive_member": receipt_member, "receipt_sha256": hashlib.sha256(receipt_raw).hexdigest(), "archive": str(archive), "archive_sha256": result["archive_sha256"]}
    return result, pre, proof


def verify_delivery(config, q):
    """Read-only common source/review/qualification checks; no SSH, freeze or ACK.

    Callers pin the complete workflow before importing q. Nonempty official A
    requires its own actual GREEN archived A receipt; B cannot stand in for it.
    """
    head, base, label = config["head"], config["base"], config["label"]
    require(base == EXPECTED_BASE and head != base, "Actual new adopted head versus e367 required")
    source = Path(config["source"])
    require(source.resolve().parent == (C / ".cache/integration").resolve(), "Source outside owned integration inputs")
    for row in config["workflow_pins"]:
        pinned_file(row)
    require(
        {Path(row["path"]).resolve() for row in config["workflow_pins"]}
        == {(C / "_wf/claude-85437152" / name).resolve() for name in ("qualify.py", "run_with_receipt.py", "pregate.py")},
        "Complete shared workflow pins required",
    )
    r = q.receipt
    r.valid_label(label)
    review = json.loads(pinned_file(config["source_review"]).read_text(encoding="utf-8"))
    review_scope = review.get("scope", review)
    require(review["status"] == config["source_review_status"] == "ACTUAL_SOURCE_CLOSED0" and review.get("open_findings", review.get("findings")) == [] and review_scope["head"] == head and review_scope["base"] == base and review["same_integrated_review"] is True and review["reviewer"] == "/root/p6_integrated_review", "Actual new integrated source-delta review not closed")
    parent_path = pinned_file(config["prior_parent_review"])
    require(sha(parent_path) == PARENT_REVIEW_SHA, "Original measured-parent review changed")
    parent = json.loads(parent_path.read_text(encoding="utf-8"))
    require(parent["status"] == "ACTUAL_SOURCE_CLOSED0" and parent["open_findings"] == [] and parent["head"] == base and parent["same_integrated_review"] is True and parent["reviewer"] == review["reviewer"] and parent["native_program_sha256"] == EXPECTED_NATIVE, "Actual measured-parent review not reusable exact")
    clock_path = pinned_file(config["prior_clock_review"])
    require(sha(clock_path) == CLOCK_REVIEW_SHA, "Original Clock review changed")
    clock = json.loads(clock_path.read_text(encoding="utf-8"))
    require(clock["status"] == "ACTUAL_SOURCE_CLOSED0" and clock["open_findings"] == [] and clock["head"] == parent["base"] and clock["reviewer"] == review["reviewer"] and clock["path"] == "scripts/linux_gate.py" and sha(source / clock["path"]) == clock["after_sha256"], "Prior actual Clock/Gate review not reusable exact")
    require(r.git(source, "merge-base", "--is-ancestor", clock["head"], base, check=False).returncode == 0, "Reviewed Clock source is not an ancestor of the selected base")
    tool = json.loads(pinned_file(config["tool_review"]).read_text(encoding="utf-8"))
    require(tool["status"] == config["tool_review_status"] == "TOOL_SOURCE_CLOSED0_ACTUAL13_CONTROLS" and tool["open_findings"] == [] and tool["same_integrated_review"] is True and tool["reviewer"] == review["reviewer"] and tool["scope"]["consumer_head"] == head, "Actual new finite-consumer tool review not closed")
    require(tool["scope"]["after_sha256"] == sha(r.PREGATE) and tool["scope"]["consumer_sha256"] == sha(source / "scripts/linux_cli_incident_retire.py") == EXPECTED_HELPER, "Actual new finite policy/helper314 pins differ")
    controls = json.loads(pinned_file(tool["actual_controls"]).read_text(encoding="utf-8"))
    require(controls["status"] == "GREEN_ACTUAL_TOOL_SECTION_CONTROLS" and controls["tool_sha256"] == sha(r.PREGATE) and controls["consumer_sha256"] == EXPECTED_HELPER and controls["cases"] == tool["actual_controls"]["cases"] and len(controls["cases"]) == 13 and all(case["status"] == "PASS" for case in controls["cases"]), "Actual new finite policy controls not closed")
    b, pre, b_proof = qualification(config["B_result"], "B", head, base, r)
    a_required = r.selected_scope(pre, "A")
    a = None
    if a_required:
        require(config.get("A_result") is not None, "Actual A receipt required by official nonempty scope")
        a, a_pre, a_proof = qualification(config["A_result"], "A", head, base, r)
        require(r.selected_scope(a_pre, "A") == a_required, "A source scope differs")
        a_evidence = a["archive"]
    else:
        require(config.get("A_result") is None, "Unexpected A evidence for empty official scope")
        a_evidence = "NOT_REQUIRED_BY_FULL_OFFICIAL_PRE_GATE"
        a_proof = {"leg": "A", "status": "NOT_REQUIRED_BY_FULL_OFFICIAL_PRE_GATE", "required": []}
    identity = r.ident(source)
    require(identity["head"] == head and identity["detached"] and not identity["status_porcelain"], "Source input not exact clean detached")
    require(q.common_dir(source) == q.common_dir(C), "Foreign repository")
    # Reuse the one actual saved remote Git-ref observation made at delivery.
    # No nested Git/SSH network process or second publication lookup is needed.
    published = json.loads(pinned_file(config["publication_response"]).read_text(encoding="utf-8"))
    require(published["ref"] == config["published_ref"] and published["object"]["type"] == "commit" and published["object"]["sha"] == head, "Actual saved remote source publication differs")
    parsed = ast.parse((source / "scripts/linux_cli_incident_retire.py").read_text(encoding="utf-8"))
    native = [node.value.value for node in parsed.body if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "_NATIVE" and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)]
    require(len(native) == 1 and hashlib.sha256(native[0].encode("utf-8")).hexdigest() == config["native_program_sha256"] == EXPECTED_NATIVE, "Actual measured-parent nativeb31 program differs")
    return {"head": head, "base": base, "label": label, "source": source, "identity": identity, "B": b, "A": a, "A_required": a_required, "A_evidence": a_evidence, "qualification_proofs": {"B": b_proof, "A": a_proof}}


def main():
    require(Path(sys.executable).resolve() == Path("C:/Python314/python.exe").resolve() and sys.flags.isolated and sys.dont_write_bytecode, "Use approved C314 -I -B transport")
    # No placeholder/default delivery is accepted. Parent must supply actual closure.
    config = json.loads((AREA / "delivery.json").read_text(encoding="utf-8"))
    for row in config["workflow_pins"]:
        pinned_file(row)
    require(
        {Path(row["path"]).resolve() for row in config["workflow_pins"]}
        == {(C / "_wf/claude-85437152" / name).resolve() for name in ("qualify.py", "run_with_receipt.py", "pregate.py")},
        "Complete shared workflow pins required before import",
    )
    q = load("p7_local_evidence_qualify", C / "_wf/claude-85437152/qualify.py")
    r = q.receipt
    bound = verify_delivery(config, q)
    head, base, label, source = (bound[key] for key in ("head", "base", "label", "source"))
    b, a_evidence = bound["B"], bound["A_evidence"]
    frozen, evidence = PARENT / label, AREA / "evidence"
    require(not r.present(frozen) and not r.present(evidence) and not r.present(AREA / "CENSUS_SOURCE.json"), "Used operation label/evidence preserved")
    record = {"scope": "METADATA_ONLY_DIAGNOSTIC_NOT_QUALIFYING_NOT_NATIVE55_ACCEPTANCE", "label": label, "head": head, "source": str(source), "frozen": str(frozen), "evidence": str(evidence), "delivery_sha256": sha(AREA / "delivery.json"), "transport_interpreter": str(Path(sys.executable).resolve()), "driver_flags": ["-I", "-B"], "official_receipt_child_flags": ["-I"], "existing_dependency_bytecode_protection": "ACTUAL_REVIEWED_SOURCE_CLOCK_TEMPORARY_FLAG_WITH_RESTORATION", "clock_composition": "ORIGINAL_CENTRAL_CLOCK_WITH_ACTUAL_REVIEWED_READONLY_DEVELOPMENT_DEPENDENCY_PROFILE", "tool_controls": "ACTUAL_NEW_POLICY_CONTROLS_AND_SAME_INDEPENDENT_REVIEW_REQUIRED", "x86_B_archive": b["archive"], "x86_A": a_evidence, "qualification_proofs": bound["qualification_proofs"], "status": "PREPARING", "native_case_accepted": False, "phase_accepted": False, "old_namespace_released": False, "worktree_removed": False}
    r.write_json(AREA / "CENSUS_SOURCE.json", record)
    created = terminal = False
    before = None
    exit_code = 3

    def observation(gate, stage):
        started = datetime.datetime.now(datetime.UTC).isoformat()
        code, raw = gate.RouterLink.default("test2").remote("cat /proc/loadavg /proc/meminfo", cwd=AREA, timeout_s=15)
        r.write_json(AREA / ("load-memory-" + stage + ".json"), {"scope": "OUTSIDE_PRODUCT_HORIZON_PUBLIC_LOAD_METADATA_NOT_PEAK_OR_PERFORMANCE_ACCEPTANCE", "stage": stage, "target": "test2", "read_started_utc": started, "read_ended_utc": datetime.datetime.now(datetime.UTC).isoformat(), "exit": code, "stdout": raw})
        require(code == 0, "Read-only load observation failed")

    try:
        r.git(C, "worktree", "add", "--detach", str(frozen), head)
        created = True
        before = r.ident(frozen)
        require(before["head"] == head and before["detached"] and not before["status_porcelain"], "Frozen source differs")
        record["before"] = before
        manifest_path = C / ".cache/sync-router/manifest.json"
        configured = json.loads(manifest_path.read_text(encoding="utf-8"))
        selected = {key: configured[key] for key in ("identity", "test_host", "test_port") if key in configured}
        require(isinstance(selected.get("identity"), str) and selected["identity"], "Existing canonical identity reference absent")
        transport = frozen / ".cache/sync-router/manifest.json"
        transport.parent.mkdir(parents=True, exist_ok=True)
        with transport.open("x", encoding="utf-8") as stream:
            json.dump(selected, stream, sort_keys=True)
        record["transport_metadata"] = {"source": str(manifest_path), "copied_fields": list(selected), "private_key_material_copied": False}
        gate = load("p7_local_evidence_observer", frozen / "scripts/linux_gate.py")
        observation(gate, "before")
        record["status"] = "READ_ONLY_CENSUS_RUNNING"
        r.write_json(AREA / "CENSUS_SOURCE.json", record)
        receipt_code, run = r.run_receipted(frozen, label, ["router-cli-incident-retire", "--phase", "census", "--evidence", str(evidence)], diagnostic=True, expected=before)
        record.update(receipt_return=receipt_code, child_exit=run["exit"], receipt=str(C / ".cache/integration/receipts" / (label + ".json")), receipt_state=run["state"], identity=run["identity"])
        require(run["state"] == "TERMINAL" and run["exit"] == 0 and run["identity"] == "PROVEN_CLEAN_AND_UNCHANGED", "Metadata child/source/terminal unproven; preserve")
        require(receipt_code in (0, 3) and run["result_lines"] == [], "Unexpected metadata receipt result")
        report = json.loads((evidence / "census-report.json").read_text(encoding="utf-8"))
        raw = (evidence / "census.json").read_bytes()
        body = json.loads(raw)
        digest = hashlib.sha256(raw).hexdigest()
        require(report["verdict"] == "CENSUS_RECORDED" and report["source_head"] == head and report["program_sha256"] == config["native_program_sha256"] and report["census_sha256"] == digest and report["native_case_accepted"] is False and report["phase_accepted"] is False, "Original census report binding")
        require(body["source_head"] == head and body["program_sha256"] == report["program_sha256"] and body["run"] == RUN and body["target"] == "test2" and type(body["dev"]) is int and body["dev"] == 27 and type(body["ino"]) is int and body["ino"] == 36966953, "Census source/birth/target differs")
        lines = (evidence / "census.log").read_text(encoding="utf-8").splitlines()
        markers = [line.removeprefix("CLI-INCIDENT-CENSUS ") for line in lines if line.startswith("CLI-INCIDENT-CENSUS ")]
        require(len(markers) == 1 and markers[0].encode("ascii") == raw, "Actual canonical native census marker differs")
        require(report["clock_scope"] == CLOCK_SCOPE and isinstance(report["read_started_utc"], str) and isinstance(report["read_ended_utc"], str), "Original Central Clock report metadata missing")
        # Parse formatting only; clock movement never grants or denies this census.
        for key in ("read_started_utc", "read_ended_utc"):
            timestamp = datetime.datetime.fromisoformat(report[key])
            require(timestamp.utcoffset() == datetime.timedelta(0), "Original Central Clock UTC metadata differs")
        record.update(census_sha256=digest, census_report=report, metadata_receipt_interpretation="Original wrapper return3 has no pytest GREEN marker; actual childexit0/terminal/source and original closed census report prove only metadata read, never native/phase acceptance")
        observation(gate, "after")
        terminal = True
        record["status"] = "CENSUS_RECORDED_PENDING_ROOT_INSPECTION_AND_ACK"
        exit_code = 0
    except BaseException as error:
        terminal = False
        record.update(status="PRESERVED_UNCERTAINTY", error=type(error).__name__ + ": " + str(error))
        (AREA / "census-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    if created:
        try:
            record["after"] = r.ident(frozen)
            record["identity"] = "PROVEN_CLEAN_AND_UNCHANGED" if r.unchanged(before, record["after"]) and not record["after"]["status_porcelain"] else "IDENTITY_UNPROVEN"
            require(record["identity"] == "PROVEN_CLEAN_AND_UNCHANGED", "Final source identity changed; preserve")
            for row in config["workflow_pins"]:
                pinned_file(row)
        except BaseException as error:
            terminal = False
            exit_code = 3
            record.update(status="PRESERVED_UNCERTAINTY", identity="IDENTITY_UNPROVEN")
            record["source_after_error"] = str(error)
    r.write_json(AREA / "CENSUS_SOURCE.json", record)
    try:
        archive, digest = q.archive_logs(AREA, frozen, label)
        record.update(archive=str(archive), archive_sha256=digest)
        with zipfile.ZipFile(archive) as saved:
            if terminal:
                require({"workflow/evidence/census.json", "workflow/evidence/census-report.json", "workflow/evidence/census.log"}.issubset(saved.namelist()), "Actual census evidence missing from archive")
        if terminal and exit_code == 0 and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED":
            q.cleanup(frozen, PARENT, source, before)
            record["worktree_removed"] = True
    except BaseException as error:
        record.update(archive_or_cleanup_error=str(error))
        exit_code = 3
    record["exit"] = exit_code
    r.write_json(AREA / "CENSUS_RESULT.json", record)
    print(json.dumps(record, indent=2), flush=True)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
