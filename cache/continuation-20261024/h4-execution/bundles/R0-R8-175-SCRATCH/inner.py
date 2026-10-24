"""One offline isolated pack; original source remains read-only at /src."""

from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import check_manifest, changed_bytes, clean_private_bytecode, encoded, inside, inventory, label_for, module_name, node_matches, read, save, sha, validate_pack

SOURCE, WORK, HARNESS, EVIDENCE = map(Path, ("/src", "/work", "/harness", "/evidence"))


def load_gate():
    spec = importlib.util.spec_from_file_location("h4_frozen_gate_inner", SOURCE / "scripts/linux_gate.py")
    if spec is None or spec.loader is None:
        raise ValueError("Frozen gate unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def processes() -> dict[str, str]:
    result = {}
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            text = (path / "stat").read_text()
            fields = text[text.rindex(")") + 2:].split()
            if fields[0] != "Z":
                result[path.name] = fields[19]  # kernel starttime prevents PID reuse confusion
        except (FileNotFoundError, ProcessLookupError):
            continue
    return result


def run_command(label: str, argv: list[str], env: dict, timeout: int) -> dict:
    log = EVIDENCE / (label + ".log")
    if log.exists():
        raise ValueError("Refusing to overwrite native output: " + label)
    before = processes()
    started = time.monotonic()
    process = subprocess.Popen(argv, cwd=WORK, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    timed_out = False
    try:
        output, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGTERM)
        try:
            output, _ = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            output, _ = process.communicate()
    after = processes()
    leaked = {pid: start for pid, start in after.items() if before.get(pid) != start}
    with log.open("xb") as handle:
        handle.write(output)
    return {"command": argv, "pid": process.pid, "process_group": process.pid, "exit": "timeout" if timed_out else process.returncode, "seconds": round(time.monotonic() - started, 6), "log": log.name, "unexpected_live_processes": leaked}


def junit(path: Path) -> dict:
    if not path.is_file():
        return {"missing": True}
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    return {"missing": False, "cases": len(cases), "failures": sum(len(case.findall("failure")) for case in cases), "errors": max(sum(len(case.findall("error")) for case in cases), sum(int(s.get("errors", 0)) for s in root.iter("testsuite"))), "skipped": sum(len(case.findall("skipped")) for case in cases)}


def classify(result: dict, baseline: dict | None, row: dict | None) -> str:
    proof, gate, xml = result.get("proof", {}), result.get("gate", {}), result.get("junit", {})
    if result.get("exit") == "timeout" or result.get("unexpected_live_processes") or xml.get("missing", True):
        return "INFRA"
    if not proof.get("configured") or not proof.get("finished") or proof.get("integrity_errors") or proof.get("pytest_exit") != result.get("exit"):
        return "INFRA"
    nodes = proof.get("collected_nodeids", [])
    outcomes = gate.get("outcomes", {})
    if not nodes or len(nodes) != len(set(nodes)) or xml.get("cases") != len(nodes) or gate.get("exit_status") != result.get("exit") or gate.get("deselected"):
        return "INFRA"
    if xml.get("errors") or xml.get("skipped") or any(outcomes.get(name, 0) for name in ("collect", "error", "skipped", "xfailed", "xpassed")):
        return "INFRA"
    if baseline is not None:
        prior = baseline["proof"]
        if sorted(nodes) != sorted(prior["collected_nodeids"]) or proof.get("profile") != prior.get("profile") or proof.get("effective_test_settings") != prior.get("effective_test_settings"):
            return "INFRA"
    failures = proof.get("failures", [])
    if result["exit"] == 0 and not failures and not xml.get("failures") and outcomes.get("passed") == len(nodes):
        return "BASELINE_PASS" if baseline is None else "SURVIVED"
    if baseline is None:
        return "BASELINE_FAIL"
    if result["exit"] != 1 or not failures or xml.get("failures") != len(failures) or outcomes.get("failed") != len(failures):
        return "INFRA"
    if any(not item["actual_assertion"] or item["when"] != "call" for item in failures):
        return "INFRA"
    primary = [item for item in failures if any(node_matches(item["nodeid"], name) for name in row["primary_nodes"])]
    markers = row.get("expected_assertion", {}).get("any_message_contains", [])
    if not primary or (markers and not any(marker in item["longrepr"] for item in primary for marker in markers)):
        return "UNRELATED_ASSERTION"
    # A parent assertion about a failed startup/import does not turn infrastructure into a kill.
    forbidden = ("ModuleNotFoundError", "ImportError:", "SyntaxError:", "INTERNALERROR", "Error collecting")
    if any(token in item["longrepr"] for item in failures for token in forbidden):
        return "INFRA"
    return "KILLED_CANDIDATE"


def reused_baselines(bundle: dict, manifest: dict, request: dict, report: dict, groups: dict, gate) -> dict:
    """Revalidate pinned prior GREEN children; never execute old code or infer whole-run GREEN."""
    reference = bundle.get("baseline_reuse_index")
    if reference is None:
        return {}
    if not isinstance(reference, dict) or set(reference) != {"file", "sha256"} or reference["file"] != "baseline-reuse-index.json":
        raise ValueError("Invalid explicit reuse reference")
    raw = (HARNESS / reference["file"]).read_bytes()
    if sha(raw) != reference["sha256"] or bundle["harness_sha256"].get(reference["file"]) != reference["sha256"]:
        raise ValueError("Reuse index pin differs")
    index = json.loads(raw)
    if index.get("schema") != "h4-baseline-reuse-v1" or (index.get("source_head"), index.get("source_manifest_sha256"), index.get("source_archive_sha256")) != (bundle["source_head"], bundle["source_manifest_sha256"], manifest["archive_sha256"]):
        raise ValueError("Reuse source binding differs")
    files, runs, declared = index.get("files"), index.get("runs"), index.get("groups")
    if not isinstance(files, dict) or not 1 <= len(files) <= 2048 or not isinstance(runs, dict) or not 1 <= len(runs) <= 8 or not isinstance(declared, dict) or not 1 <= len(declared) <= 256:
        raise ValueError("Missing/beyond-bound reuse inventory")
    approved = index.get("approved_prior_inner_sha256")
    if not isinstance(approved, list) or not 1 <= len(approved) <= 4 or any(not isinstance(value, str) or len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value) for value in approved) or index.get("leg") != "B":
        raise ValueError("Exact reviewed driver pins and leg-B declaration required")

    def artifact(name):
        if not isinstance(name, str) or Path(name).name != name or not name.startswith("reuse-") or name not in files or bundle["harness_sha256"].get(name) != files[name]:
            raise ValueError("Undeclared/nonflat reuse artifact")
        path = inside(HARNESS, name)
        if sha(path.read_bytes()) != files[name]:
            raise ValueError("Reuse artifact changed: " + name)
        return path

    for name in files:
        artifact(name)
    inv = manifest["files"]
    expected_profile = {"name": "gate", "max_examples": 500, "derandomize": True, "database_is_none": True, "deadline_is_none": True}
    validated_runs, result = {}, {}
    for key, group in sorted(groups.items()):
        if key not in declared:
            continue
        declaration = declared[key]
        wanted = {field: group[field] for field in ("tests", "path", "kind")}
        if not isinstance(declaration, dict) or declaration.get("group") != wanted or sha(encoded(wanted))[:24] != key:
            raise ValueError("Reuse group/selector declaration differs: " + key)
        run_id = declaration.get("run_id")
        if not isinstance(run_id, str) or run_id not in runs:
            raise ValueError("Reuse has no exact originating run")
        if run_id not in validated_runs:
            origin = runs[run_id]
            prior = read(artifact(origin["results"]))
            host = None if origin.get("host_result") is None else read(artifact(origin["host_result"]))
            prior_request = read(artifact(origin["host_request"]))
            prior_bundle = read(artifact(origin["bundle"]))
            prior_launch = read(artifact(origin["launch_spec"]))
            if host is None:
                # Only this explicitly reviewed, hash-pinned interrupted-wrapper dataset.
                recovery_path = artifact(origin["root_baseline_only_recovery_attestation"])
                recovery = read(recovery_path)
                if sha(recovery_path.read_bytes()) != "5f0563ef80ddc5b997ee02a1b4ad29858bd5976687cca9c3decec49fec48b760" or recovery.get("type") != "ROOT_BASELINE_ONLY_RECOVERY_ATTESTATION" or recovery.get("pack_id") != "R11-165-CEF" or prior.get("pack_id") != "R11-165-CEF" or prior.get("bundle_sha256") != "b4cad915343f595a0582b89aabef41f2de24c18f753d2f500b3dfaa745575e56" or sha(artifact(origin["results"]).read_bytes()) != "6dcd1bb8710485a7fb3f81f30c755d6a68388b6d9791c784c119b17fe662df03":
                    raise ValueError("Missing/unreviewed exact R11 baseline-only recovery authority")
                if recovery.get("source_head") != bundle["source_head"] or recovery.get("source_manifest_sha256") != bundle["source_manifest_sha256"] or recovery.get("source_files_currently_rehashed") != inv or recovery.get("native_completed_mutations") != 0 or recovery.get("native_host_exit") != "UNKNOWN_NO_HOST_RESULT_OR_LAUNCHER_RESULT" or recovery.get("H4_credit") != 0:
                    raise ValueError("Recovery source/zero-mutation/UNKNOWN-host assurances differ")
                flags = ("private_inventory_equals_full_frozen_source", "source_currently_rehashed_exact", "native_private_fully_restored", "native_source_unchanged", "native_process_absent_and_no_container")
                if any(recovery.get(flag) is not True for flag in flags) or prior.get("results") != [] or recovery.get("native_terminal_status") != "INFRASTRUCTURE_FAILURE":
                    raise ValueError("Recovery has running process or source/private restore debt")
                for field in ("results", "host_request", "launch_spec", "bundle", "recovery_peer_receipt", "process_snapshot", "prior_manifest"):
                    if sha(artifact(origin[field]).read_bytes()) not in recovery["files_sha256"].values():
                        raise ValueError("Recovery authority evidence pin differs: " + field)
            elif host.get("inner") != prior or host.get("error") is not None or host.get("timed_out") is not False or host.get("source_unchanged") is not True:
                raise ValueError("Prior host wrapper was not terminal and fully restored")
            if prior.get("source_unchanged") is not True or prior.get("private_fully_restored") is not True:
                raise ValueError("Prior run was not terminal and fully restored")
            baseline_only = prior.get("results") == [] and prior.get("status") == "INFRASTRUCTURE_FAILURE" and prior.get("error") == "ValueError('Baseline failed/changed inventory; no mutation execution permitted')"
            if baseline_only:
                if origin.get("baseline_only_restored_attestation") is not True or (host is not None and host.get("exit") != 3):
                    raise ValueError("Interrupted baseline-only run needs explicit restored attestation")
            elif host is None or prior.get("status") != "COMPLETED_NEEDS_PRIMARY_REVIEW" or prior.get("completed_selected_rows") is not True or host.get("exit") != 0 or any(row.get("byte_exact_restored") is not True or row.get("whole_private_inventory_restored") is not True for row in prior.get("results", [])):
                raise ValueError("Prior mutation phase did not finish/restored inventory is uncertain")
            if any(value != bundle["source_head"] for value in (prior.get("source_head"), prior_bundle.get("source_head"), prior_request.get("source_head"))) or (host is not None and host.get("source_head") != bundle["source_head"]) or prior_bundle.get("source_manifest_sha256") != bundle["source_manifest_sha256"] or prior_bundle.get("source_archive_sha256") != manifest["archive_sha256"] or sha(artifact(origin["bundle"]).read_bytes()) != prior.get("bundle_sha256") or prior_request.get("bundle_sha256") != prior.get("bundle_sha256") or prior_bundle.get("source_files") != inv:
                raise ValueError("Prior bundle/source identity differs")
            if any(value != inv for value in (prior_request.get("source_files_before"), prior.get("private_postinstall_inventory"))) or (host is not None and host.get("source_files_after") != inv) or prior.get("locks") != report["locks"]:
                raise ValueError("Prior/current whole inventories or locks differ")
            if prior.get("environment") != report["environment"] or prior.get("native_runtime") != report["native_runtime"]:
                raise ValueError("Prior/current native runtime or leg-B environment differs")
            if prior_request.get("image_id") != request["image_id"] or prior_request.get("actual_image", {}).get("Id") != request["actual_image"]["Id"] or any(prior_request.get(field) != request.get(field) for field in ("network", "pull", "per_test_timeout", "pack_timeout")):
                raise ValueError("Prior/current image or resource policy differs")
            current_launch = read(EVIDENCE / "launch-spec.json")
            if any(prior_launch.get(field) != current_launch.get(field) for field in ("environment", "network", "user", "memory_limit")):
                raise ValueError("Prior/current container/leg policy differs")
            harness = prior_bundle.get("harness_sha256", {})
            if harness.get("common.py") != bundle["harness_sha256"]["common.py"] or harness.get("fresh_pytest.py") != bundle["harness_sha256"]["fresh_pytest.py"] or harness.get("host.py") != "9ad6e9332c1f36430c0f8c0634621902664e44f5e87c3bfd7bca9864bd7a5f43" or harness.get("inner.py") not in index.get("approved_prior_inner_sha256", []):
                raise ValueError("Prior classifier/import/resource driver was not explicitly reviewed")
            if len(prior.get("preparation", [])) != len(report["preparation"]):
                raise ValueError("Prior preparation is incomplete")
            for old, current in zip(prior["preparation"], report["preparation"], strict=True):
                if old.get("exit") != 0 or old.get("unexpected_live_processes") or old.get("command") != current["command"] or artifact(origin["preparation_logs"][old["log"]]).read_bytes() != (EVIDENCE / current["log"]).read_bytes():
                    raise ValueError("Prior/current install/package/lock proof differs")
            validated_runs[run_id] = prior
        prior = validated_runs[run_id]
        old = prior["baselines"].get(key)
        if not isinstance(old, dict) or old.get("status") != "BASELINE_PASS" or classify(old, None, None) != "BASELINE_PASS":
            raise ValueError("Reuse is not an actual GREEN baseline")
        refs = declaration.get("artifacts", {})
        if not isinstance(refs, dict) or set(refs) != {"import_proof", "gate_report", "junit_file", "log", "request"} or type(declaration.get("prior_pid")) is not int:
            raise ValueError("Missing typed five-artifact/PID reuse declaration")
        proof, recorded_gate = read(artifact(refs["import_proof"])), read(artifact(refs["gate_report"]))
        child_request = read(artifact(refs["request"]))
        if proof != old["proof"] or recorded_gate != old["gate"] or junit(artifact(refs["junit_file"])) != old["junit"]:
            raise ValueError("Prior raw proof/XML/gate differs from its native entry")
        label = "baseline-" + key
        expected_argv = gate.leg_command("/evidence/" + label + ".gate.json", ["-p", "no:cacheprovider", f"--basetemp=/scratch/{label}/basetemp", f"--junitxml=/evidence/{label}.xml", *group["tests"]])
        expected_argv = [gate.VENV_PYTHON, "/harness/fresh_pytest.py", "/evidence/" + label + ".request.json", "/evidence/" + label + ".imports.json", *expected_argv[3:]]
        target = {"path": group["path"], "kind": group["kind"], "sha256": inv[group["path"]]}
        if old["command"] != expected_argv or child_request.get("targets") != group["tests"] or child_request.get("target") != target or child_request.get("expected_private_inventory") != inv:
            raise ValueError("Prior exact selectors/command/source request differs")
        if proof.get("profile") != expected_profile or proof.get("profile") != declaration.get("profile") or proof.get("effective_test_settings") != declaration.get("effective_test_settings") or proof.get("source_target") != target or proof.get("pid") != declaration.get("prior_pid") or proof.get("pid") != old["pid"]:
            raise ValueError("Prior profile/settings/target/PID declaration differs")
        if proof.get("cwd") != "/work" or proof.get("executable") != gate.VENV_PYTHON or proof.get("version") != "3.14.8" or proof.get("platform") != "linux" or proof.get("machine") != "x86_64" or proof.get("ignore_environment") or proof.get("utf8_mode") != 1 or proof.get("hash_seed") != "1" or proof.get("bytecode_before_imports") or proof.get("bytecode_after_tests"):
            raise ValueError("Prior child runtime/import isolation differs")
        if proof.get("target_before") != proof.get("target_after") or proof["target_before"] != {**target, "path": "/work/" + group["path"], **({"module": module_name(group["path"])} if group["kind"] == "python_module" else {})}:
            raise ValueError("Prior target origin changed")
        for origins in (proof["module_origins_before"], proof["module_origins"]):
            for value in origins.values():
                if "namespace_paths" in value:
                    if not value["namespace_paths"] or any(not Path(path).resolve().is_relative_to(WORK) for path in value["namespace_paths"]):
                        raise ValueError("Prior namespace originated outside the private source")
                elif not value["path"].startswith("/work/") or inv.get(value["path"][6:]) != value["sha256"]:
                    raise ValueError("Prior source module origin/hash differs")
        cases = list(ET.parse(artifact(refs["junit_file"])).getroot().iter("testcase"))
        identities = [(case.attrib["classname"], case.attrib["name"]) for case in cases]
        wanted_ids = []
        for node in proof["collected_nodeids"]:
            parts = node.split("::")
            wanted_ids.append((parts[0][:-3].replace("/", ".") + ("." + ".".join(parts[1:-1]) if len(parts) > 2 else ""), parts[-1]))
        if sorted(identities) != sorted(wanted_ids) or any(not any(node_matches(node, primary) for node in proof["collected_nodeids"]) for row in group["rows"] for primary in row["primary_nodes"]):
            raise ValueError("Prior XML/primary collection differs")
        # Copies retain exact original bytes/names and commands, with explicit reused provenance.
        names = {field: old[field] for field in ("import_proof", "gate_report", "junit_file", "log")}
        names["request"] = Path(old["command"][2]).name
        for field, name in names.items():
            if Path(name).name != name or not name.startswith(label + "."):
                raise ValueError("Nonflat or wrong-group reused evidence name")
            with (EVIDENCE / name).open("xb") as handle:
                handle.write(artifact(refs[field]).read_bytes())
        copied = json.loads(json.dumps(old))
        copied.update(reused=True, fresh_execution=False, reuse_origin={"run_id": run_id, "prior_bundle_sha256": prior["bundle_sha256"], "index_sha256": reference["sha256"], "prior_results_sha256": files[runs[run_id]["results"]], "prior_pid": old["pid"], "artifact_sha256": {field: files[name] for field, name in refs.items()}})
        result[key] = copied
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-sha256", required=True)
    args = parser.parse_args()
    bundle_raw = (HARNESS / "bundle.json").read_bytes()
    if sha(bundle_raw) != args.bundle_sha256:
        raise ValueError("Host's explicit bundle hash differs")
    bundle = json.loads(bundle_raw)
    for name, expected in bundle["harness_sha256"].items():
        if Path(name).name != name or sha((HARNESS / name).read_bytes()) != expected:
            raise ValueError("Frozen harness file differs: " + name)
    request = read(EVIDENCE / "host-request.json")
    if request["bundle_sha256"] != args.bundle_sha256 or request["source_head"] != bundle["source_head"]:
        raise ValueError("Native host request differs from bundle")
    manifest, pack = read(HARNESS / "source-manifest.json"), read(HARNESS / "catalogue.json")
    rows = validate_pack(pack, manifest, bundle["source_manifest_sha256"])
    selected = request["selected_ids"]
    chosen = [row for row in rows if row["id"] in selected]
    if len(chosen) != len(selected) or any(row["status"] != "READY" for row in chosen):
        raise ValueError("Wrong native row selection")
    gate = load_gate()
    if gate.SLOT_COUNT != 6 or gate.PYTEST_TIMEOUT_S != 7200:
        raise ValueError("Unchanged gate policy required")
    source_files = check_manifest(SOURCE, manifest)
    if inventory(SOURCE, gate.PRUNED_DIRECTORIES) != source_files:
        raise ValueError("Whole mounted source inventory differs")
    report = {"schema": "h4-result-v1", "purpose": bundle["purpose"], "pack_id": pack["pack_id"], "source_head": bundle["source_head"], "bundle_sha256": args.bundle_sha256, "catalogue_sha256": bundle["catalogue_sha256"], "status": "PREPARING", "selected_ids": selected, "ready_unselected": request["ready_unselected"], "nonready_dispositions": [{"id": row["id"], "status": row["status"], "reason": row["disposition"]} for row in rows if row["status"] != "READY"], "baselines": {}, "results": [], "native_runtime": {"python": sys.version, "machine": platform.machine(), "platform": sys.platform}, "private_fully_restored": False, "mutation_acceptance_complete": False, "H4_credit": 0 if bundle["purpose"] == "harness-validation" else "candidate-only-needs-independent-primary-review"}
    originals, private_base = {}, None
    journal = EVIDENCE / "active-mutation.json"

    def checkpoint():
        save(EVIDENCE / "results.json", report)

    def run_pytest(label, targets, target):
        removed = clean_private_bytecode(WORK)
        proof_path, xml_path, gate_path, child_request = [EVIDENCE / (label + suffix) for suffix in (".imports.json", ".xml", ".gate.json", ".request.json")]
        for path in (proof_path, xml_path, gate_path, child_request):
            if path.exists():
                raise ValueError("Duplicate native trial output")
        expected = dict(private_base)
        if target is not None:
            expected[target["path"]] = target["sha256"]
        save(child_request, {"expected_private_inventory": expected, "target": target, "removed_private_bytecode": removed, "targets": targets}, exclusive=True)
        inside(Path("/scratch"), label).mkdir(parents=True, exist_ok=False)
        # Preserve gate recorder/verbosity/leg semantics; isolate basetemp per fresh child.
        argv = gate.leg_command(str(gate_path), ["-p", "no:cacheprovider", f"--basetemp=/scratch/{label}/basetemp", f"--junitxml={xml_path}", *targets])
        argv = [gate.VENV_PYTHON, "/harness/fresh_pytest.py", str(child_request), str(proof_path), *argv[3:]]
        result = run_command(label, argv, environment, request["per_test_timeout"])
        result.update(proof=read(proof_path) if proof_path.is_file() else {}, gate=read(gate_path) if gate_path.is_file() else {}, junit=junit(xml_path), import_proof=proof_path.name, gate_report=gate_path.name, junit_file=xml_path.name)
        return result

    try:
        if journal.exists():
            old = read(journal)
            if old["bundle_sha256"] != args.bundle_sha256:
                raise ValueError("Stale recovery journal belongs to a different source/bundle")
            backup = inside(EVIDENCE, old["backup"])
            raw = backup.read_bytes()
            if sha(raw) != old["original_sha256"]:
                raise ValueError("Interrupted mutation backup is corrupt")
            target = inside(WORK, old["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            if sha(target.read_bytes()) != old["original_sha256"]:
                raise ValueError("Interrupted target could not be restored")
            save(EVIDENCE / "recovery-result.json", {"target_restored": True, "prior": old, "whole_source_not_yet_certified": True}, exclusive=True)
            journal.unlink()
            raise ValueError("Recovered prior target; preserve old evidence and prepare a fresh run before continuing")
        if platform.python_version() != "3.14.8" or sys.platform != "linux" or platform.machine() != "x86_64":
            raise ValueError("Wrong pinned native runtime")
        counts = gate.snapshot(SOURCE, WORK)
        if inventory(WORK, gate.PRUNED_DIRECTORIES) != source_files:
            raise ValueError("Initial private snapshot differs from full manifest")
        environment = gate.child_environment({**gate.LEG_ENVIRONMENTS["B"], "LC_ALL": "C", "PYTHONHASHSEED": "1", "PYTHONDONTWRITEBYTECODE": "1", "HYPOTHESIS_PROFILE": "gate"})
        report["environment"] = environment
        report["snapshot"] = counts
        report["locks"] = {}
        for name in gate.IMAGE_LOCKS:
            expected = source_files[name]
            if sha(inside(WORK, name).read_bytes()) != expected or sha((Path("/opt/locks") / name).read_bytes()) != expected:
                raise ValueError("Native image/work/source lock differs: " + name)
            report["locks"][name] = expected
        preparation = []
        for label, command in (("install", list(gate.INSTALL_COMMAND)), ("pip-check", [gate.VENV_PYTHON, "-m", "pip", "check"]), ("lock-verify", [gate.VENV_PYTHON, "-I", "scripts/lock.py", "verify"]), ("packages", [gate.VENV_PYTHON, "-m", "pip", "list", "--format=json"])):
            result = run_command("setup-" + label, command, environment, 180)
            preparation.append(result)
            report["preparation"] = preparation
            checkpoint()
            if result["exit"] != 0 or result["unexpected_live_processes"]:
                raise ValueError("Native offline preparation failed: " + label)
        clean_private_bytecode(WORK)
        if any(sha(inside(WORK, name).read_bytes()) != expected for name, expected in source_files.items()):
            raise ValueError("Offline install altered a frozen input")
        private_base = inventory(WORK, gate.PRUNED_DIRECTORIES)
        report["private_postinstall_inventory"] = private_base
        originals = {row["path"]: inside(WORK, row["path"]).read_bytes() for row in chosen}
        groups = {}
        for row in chosen:
            group = {"tests": sorted(row["tests"]), "path": row["path"], "kind": row["target_kind"]}
            key = sha(encoded(group))[:24]
            if key in groups and {field: groups[key][field] for field in group} != group:
                raise ValueError("Baseline group digest collision")
            groups.setdefault(key, {**group, "rows": []})["rows"].append(row)
            row["_group"] = key
        report["status"] = "BASELINES_RUNNING"
        reuse = reused_baselines(bundle, manifest, request, report, groups, gate)
        report["baseline_reuse"] = {"enabled": bundle.get("baseline_reuse_index") is not None, "group_ids": sorted(reuse), "fresh_groups": 0, "reused_groups": 0, "reused_is_not_fresh_execution": True}
        checkpoint()
        for key, group in sorted(groups.items()):
            target = {"path": group["path"], "kind": group["kind"], "sha256": source_files[group["path"]]}
            if key in reuse:
                baseline = reuse[key]
                report["baseline_reuse"]["reused_groups"] += 1
            else:
                baseline = run_pytest("baseline-" + key, group["tests"], target)
                baseline["status"] = classify(baseline, None, None)
                baseline.update(reused=False, fresh_execution=True)
                report["baseline_reuse"]["fresh_groups"] += 1
            report["baselines"][key] = baseline
            checkpoint()
            if baseline["status"] != "BASELINE_PASS" or inventory(WORK, gate.PRUNED_DIRECTORIES) != private_base:
                raise ValueError("Baseline failed/changed inventory; no mutation execution permitted")
            collected = baseline["proof"]["collected_nodeids"]
            if any(not any(node_matches(node, primary) for node in collected) for row in group["rows"] for primary in row["primary_nodes"]):
                raise ValueError("A named primary oracle was not collected by its baseline selectors")
        report["status"] = "MUTANTS_RUNNING"
        checkpoint()
        backups = EVIDENCE / "backups"
        backups.mkdir()
        for row in chosen:
            if inventory(WORK, gate.PRUNED_DIRECTORIES) != private_base:
                raise ValueError("Private original inventory changed before next mutation")
            label = "row-" + label_for(row["id"])
            target = inside(WORK, row["path"])
            original = originals[row["path"]]
            if target.read_bytes() != original:
                raise ValueError("Target not restored before mutation")
            changed = changed_bytes(original, row)
            prepared = bundle["prepared_ready_rows"][row["id"]]
            if sha(original) != prepared["original_sha256"] or sha(changed) != prepared["mutant_sha256"]:
                raise ValueError("Applied exact mutant differs from frozen static preparation")
            if target.suffix == ".py":
                compile(changed, row["path"], "exec", dont_inherit=True)
            backup = backups / (sha(original) + ".bin")
            if backup.exists():
                if backup.read_bytes() != original:
                    raise ValueError("Original-byte backup differs")
            else:
                with backup.open("xb") as handle:
                    handle.write(original)
            recovery = {"id": row["id"], "path": row["path"], "bundle_sha256": args.bundle_sha256, "original_sha256": sha(original), "mutant_sha256": sha(changed), "backup": backup.relative_to(EVIDENCE).as_posix()}
            save(journal, recovery, exclusive=True)
            entry = {"id": row["id"], "path": row["path"], "baseline": row["_group"], "base_sha256": sha(original), "mutant_sha256": sha(changed), "primary_nodes": row["primary_nodes"], "automatic_candidate_only": True}
            try:
                target.write_bytes(changed)
                entry.update(run_pytest(label, sorted(row["tests"]), {"path": row["path"], "kind": row["target_kind"], "sha256": sha(changed)}))
                entry["status"] = classify(entry, report["baselines"][row["_group"]], row)
            finally:
                target.write_bytes(original)
                entry["byte_exact_restored"] = target.read_bytes() == original
                entry["whole_private_inventory_restored"] = inventory(WORK, gate.PRUNED_DIRECTORIES) == private_base
                save(EVIDENCE / (label + ".recovery.json"), {**recovery, "restored": entry["byte_exact_restored"], "whole_inventory_restored": entry["whole_private_inventory_restored"]}, exclusive=True)
                if entry["byte_exact_restored"] and entry["whole_private_inventory_restored"]:
                    journal.unlink()
            if row.get("recheck_restored") is True:
                if not entry["byte_exact_restored"] or not entry["whole_private_inventory_restored"]:
                    raise ValueError("Restore must succeed before an optional restored-source recheck")
                restored = run_pytest(label + "-restored", sorted(row["tests"]), {"path": row["path"], "kind": row["target_kind"], "sha256": sha(original)})
                restored["status"] = classify(restored, None, None)
                entry["restored_recheck"] = restored
                save(EVIDENCE / (label + ".restored-recheck.json"), restored, exclusive=True)
                prior = report["baselines"][row["_group"]]["proof"]
                if (restored["status"] != "BASELINE_PASS"
                    or restored["proof"]["collected_nodeids"] != prior["collected_nodeids"]
                    or restored["proof"]["profile"] != prior["profile"]
                    or restored["proof"]["effective_test_settings"] != prior["effective_test_settings"]
                    or inventory(WORK, gate.PRUNED_DIRECTORIES) != private_base):
                    raise ValueError("Restored-source recheck differs from the original green baseline")
            report["results"].append(entry)
            checkpoint()
            print(json.dumps({"id": row["id"], "status": entry["status"]}), flush=True)
            if not entry["byte_exact_restored"] or not entry["whole_private_inventory_restored"] or entry.get("unexpected_live_processes"):
                raise ValueError("Trial cleanup/isolation failed; no next mutation is permitted")
        report["status"] = "COMPLETED_NEEDS_PRIMARY_REVIEW"
        return 0
    except BaseException as error:
        report.update(status="INFRASTRUCTURE_FAILURE", error=repr(error), traceback=traceback.format_exc())
        return 3
    finally:
        for name, raw in originals.items():
            inside(WORK, name).write_bytes(raw)
        report["private_fully_restored"] = private_base is not None and inventory(WORK, gate.PRUNED_DIRECTORIES) == private_base
        report["source_unchanged"] = inventory(SOURCE, gate.PRUNED_DIRECTORIES) == source_files
        report["summary"] = dict(Counter(row["status"] for row in report["results"]))
        report["completed_selected_rows"] = len(report["results"]) == len(selected)
        checkpoint()
        print("\n" + gate.RESULT_MARKER + json.dumps(report), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
