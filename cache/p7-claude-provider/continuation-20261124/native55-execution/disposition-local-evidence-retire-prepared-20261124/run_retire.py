"""Prepared CACHE glue: new local-evidence helper314/nativeb31 guarded retirement.

No runtime delivery or ACK is created here. The future actual adopted source head,
review/tool controls and B/required-A proofs come only from the actual archived new
Census delivery. P6 Root authors its eight-field ACK after inspecting that Census.
All prior E367/census8a07/ACK4fe/retire0709 artifacts and historical81dd remain untouched.
"""
from __future__ import annotations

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
CENSUS_AREA = AREA.parent / "disposition-local-evidence-execution-20261124"
BASE = "e36773bbba3a79642f21e4544bee3b059f586bd0"
RUN = "DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4"
HELPER_SHA = "314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157"
NATIVE_SHA = "b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4"
CLOCK_REVIEW_SHA = "696970d8964b0e4752ab1e864a076038cf6e7b406ad2d8edcc7a73ba0becdff7"
WORKFLOW_FIXED = {
    "qualify.py": "50c090b87961a9316973973c723ccec509547ec99db4bb364457ba24c5ad6144",
    "run_with_receipt.py": "379f315c7b9e48f7474166dace0b93d35c2c16c32ac22312f81b2e899151aec0",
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
    require(len(rows) == 3, "Complete shared workflow pins required")
    actual = {pinned_file(row).resolve(): row["sha256"] for row in rows}
    root = C / "_wf/claude-85437152"
    require(set(actual) == {(root / name).resolve() for name in
            ("qualify.py", "run_with_receipt.py", "pregate.py")}, "Unexpected shared workflow")
    require(all(actual[(root / name).resolve()] == digest for name, digest in WORKFLOW_FIXED.items()),
            "Installed qualifying/receipt API changed")
    # The actual installed pregate hash is supplied by actual delivery and is joined
    # to the new actual same-reviewer tool review/controls in Census.verify_delivery.
    # Candidateee47 is not presumed installed or approved by this preparation.


def utc_metadata(report):
    require(report["clock_scope"] == CLOCK_SCOPE, "Original clock metadata scope differs")
    for key in ("read_started_utc", "read_ended_utc"):
        require(isinstance(report[key], str), "Original clock metadata absent")
        require(datetime.datetime.fromisoformat(report[key]).utcoffset() == datetime.timedelta(0),
                "Original clock metadata not UTC")


def verify_census(config, delivery, r, helper):
    head = delivery["head"]
    result_path = pinned_file(config["census_result"], CENSUS_AREA / "CENSUS_RESULT.json")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    require(result["head"] == head and result["status"]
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
            and receipt["before"]["head"] == head and r.unchanged(receipt["before"], receipt["after"])
            and not receipt["after"]["status_porcelain"]
            and receipt["command"] == ["scripts/linux_gate.py", "router-cli-incident-retire",
                "--phase", "census", "--evidence", result["evidence"]],
            "Actual terminal metadata census receipt differs")
    inputs = {name: regular(CENSUS_AREA / "evidence" / name).read_bytes() for name in CENSUS_NAMES}
    raw = inputs["census.json"]
    helper.parse_census(raw, program_sha256=NATIVE_SHA, source_head=head)
    digest = hashlib.sha256(raw).hexdigest()
    report = json.loads(inputs["census-report.json"])
    require(report["verdict"] == "CENSUS_RECORDED" and report["source_head"] == head
            and report["program_sha256"] == NATIVE_SHA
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
                     program_sha256=NATIVE_SHA, source_head=head)
    return result, inputs, ack_raw, digest


def main():
    require(Path(sys.executable).resolve() == Path("C:/Python314/python.exe").resolve()
            and sys.flags.isolated and sys.dont_write_bytecode, "Use approved C314 -I -B transport")
    config_path = regular(AREA / "delivery.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    require(config["format"] == "p7.local-evidence-retirement-delivery.v1", "Unknown delivery format")
    census_delivery = pinned_file(config["census_delivery"], CENSUS_AREA / "delivery.json")
    delivery = json.loads(census_delivery.read_text(encoding="utf-8"))
    head = delivery["head"]
    require(delivery["base"] == BASE and head != BASE, "Actual new adopted head versus e367 required")
    check_workflow(delivery)
    q = load("p7_local_evidence_retire_qualify", C / "_wf/claude-85437152/qualify.py")
    r = q.receipt
    label = r.valid_label(config["label"])
    require(label.startswith("P7-CLI-RETIRE-LE-TEST2-"), "Fresh dedicated retirement label required")
    census_driver = pinned_file(config["census_driver"], CENSUS_AREA / "run_census.py")
    validator = load("p7_local_evidence_census_validation", census_driver)
    validated = validator.verify_delivery(delivery, q)
    require(validated["head"] == head and validated["base"] == BASE, "Actual Census validation source differs")
    source, input_before = Path(validated["source"]), validated["identity"]
    require(sha(source / "scripts/linux_cli_incident_retire.py") == HELPER_SHA
            and delivery["native_program_sha256"] == NATIVE_SHA, "Local-evidence helper314/nativeb31 differs")
    require(delivery["prior_clock_review"]["sha256"] == CLOCK_REVIEW_SHA,
            "Prior Clock review696 must remain separately reused")
    b_proof = validated["qualification_proofs"]["B"]
    a_proof = validated["qualification_proofs"]["A"]
    require(bool(validated["A_required"]) == (validated["A"] is not None),
            "Actual tool-selected A and actual archived A receipt must agree")
    helper = load("p7_local_evidence_retire_official_codec", source / "scripts/linux_cli_incident_retire.py")
    census, census_inputs, ack_raw, census_sha = verify_census(config, delivery, r, helper)
    frozen, evidence = PARENT / label, AREA / "evidence"
    require(not r.present(frozen) and not r.present(evidence)
            and not r.present(AREA / "RETIREMENT_SOURCE.json")
            and not r.present(AREA / "RETIREMENT_RESULT.json"), "Used operation retained; use new preparation")
    record = {"scope": "OFFICIAL_GUARDED_INCIDENT_RETIREMENT_NOT_TEST_OR_PHASE_ACCEPTANCE",
              "label": label, "head": head, "base": BASE, "source": str(source),
              "frozen": str(frozen), "evidence": str(evidence),
              "delivery_sha256": sha(config_path), "census_sha256": census_sha,
              "census_result": config["census_result"], "census_archive": census["archive"],
              "census_archive_sha256": census["archive_sha256"], "root_ack": config["root_ack"],
              "census_receipt_sha256": sha(Path(census["receipt"])),
              "transport_interpreter": str(Path(sys.executable).resolve()),
              "driver_flags": ["-I", "-B"], "official_receipt_child_flags": ["-I"],
              "clock_composition": "ORIGINAL_CENTRAL_CLOCK_REVIEWED_READONLY_DEVELOPMENT_PROFILE",
              "x86_B": b_proof, "x86_A": a_proof,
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

    def recheck_inputs():
        # Reuse completed qualification/CRC evidence. Recheck pins and current source
        # only; do not repeat qualification, its review, or full archive validation.
        check_workflow(delivery)
        require(sha(config_path) == record["delivery_sha256"], "Retirement delivery changed")
        for key in ("census_driver", "census_delivery", "census_result", "root_ack"):
            pinned_file(config[key])
        for key in ("source_review", "prior_parent_review", "prior_clock_review", "tool_review", "publication_response", "B_result"):
            pinned_file(delivery[key])
        if validated["A"] is not None:
            pinned_file(delivery["A_result"])
        require(sha(Path(census["archive"])) == census["archive_sha256"]
                and sha(Path(census["receipt"])) == record["census_receipt_sha256"],
                "Actual archived Census/terminal receipt changed")
        for name, data in census_inputs.items():
            require((CENSUS_AREA / "evidence" / name).read_bytes() == data,
                    "Original Census evidence changed")
        require(r.unchanged(input_before, r.ident(source)), "Qualified input changed; retain freeze")

    try:
        r.git(C, "worktree", "add", "--detach", str(frozen), head)
        created = True
        before = r.ident(frozen)
        require(before["head"] == head and before["detached"] and not before["status_porcelain"],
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
        gate = load("p7_local_evidence_retire_observer", frozen / "scripts/linux_gate.py")
        observation(gate, "before")
        # Recheck actual inputs immediately before the official receipt/guarded effect.
        recheck_inputs()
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
        require(report["verdict"] == "RETIRED" and report["source_head"] == head
                and report["program_sha256"] == NATIVE_SHA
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
            recheck_inputs()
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
