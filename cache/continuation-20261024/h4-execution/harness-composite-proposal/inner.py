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
from common import check_manifest, changed_bytes, clean_private_bytecode, complete_identity, encoded, inside, inventory, label_for, module_name, node_matches, read, save, sha, validate_pack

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-sha256", required=True)
    args = parser.parse_args()
    bundle_raw = (HARNESS / "bundle.json").read_bytes()
    if sha(bundle_raw) != args.bundle_sha256:
        raise ValueError("Host's explicit bundle hash differs")
    bundle = json.loads(bundle_raw)
    if bundle.get("schema") != "h4-composite-bundle-v1":
        raise ValueError("Only the explicit complete two-file bundle schema is supported")
    for name, expected in bundle["harness_sha256"].items():
        if Path(name).name != name or sha((HARNESS / name).read_bytes()) != expected:
            raise ValueError("Frozen harness file differs: " + name)
    request = read(EVIDENCE / "host-request.json")
    if request.get("schema") != "h4-composite-host-request-v1" or request["bundle_sha256"] != args.bundle_sha256 or request["source_head"] != bundle["source_head"]:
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
    report = {"schema": "h4-composite-result-v1", "purpose": bundle["purpose"], "pack_id": pack["pack_id"], "source_head": bundle["source_head"], "bundle_sha256": args.bundle_sha256, "catalogue_sha256": bundle["catalogue_sha256"], "status": "PREPARING", "selected_ids": selected, "ready_unselected": request["ready_unselected"], "nonready_dispositions": [{"id": row["id"], "status": row["status"], "reason": row["disposition"]} for row in rows if row["status"] != "READY"], "baselines": {}, "results": [], "native_runtime": {"python": sys.version, "machine": platform.machine(), "platform": sys.platform}, "private_fully_restored": False, "mutation_acceptance_complete": False, "H4_credit": 0 if bundle["purpose"] == "harness-validation" else "candidate-only-needs-independent-primary-review"}
    originals, private_base = {}, None
    journal = EVIDENCE / "active-mutation.json"

    def checkpoint():
        save(EVIDENCE / "results.json", report)

    def run_pytest(label, tests, targets):
        removed = clean_private_bytecode(WORK)
        proof_path, xml_path, gate_path, child_request = [EVIDENCE / (label + suffix) for suffix in (".imports.json", ".xml", ".gate.json", ".request.json")]
        for path in (proof_path, xml_path, gate_path, child_request):
            if path.exists():
                raise ValueError("Duplicate native trial output")
        expected = dict(private_base)
        for target in targets:
            expected[target["path"]] = target["sha256"]
        payload = complete_identity([{**target, "mutant_sha256": target["sha256"]} for target in targets])
        child = {"schema": "h4-composite-child-request-v1", "expected_private_inventory": expected, "source_targets": targets, "complete_payload_sha256": payload, "removed_private_bytecode": removed, "targets": tests}
        save(child_request, child, exclusive=True)
        inside(Path("/scratch"), label).mkdir(parents=True, exist_ok=False)
        # Preserve gate recorder/verbosity/leg semantics; isolate basetemp per fresh child.
        argv = gate.leg_command(str(gate_path), ["-p", "no:cacheprovider", f"--basetemp=/scratch/{label}/basetemp", f"--junitxml={xml_path}", *tests])
        argv = [gate.VENV_PYTHON, "/harness/fresh_pytest.py", str(child_request), str(proof_path), *argv[3:]]
        result = run_command(label, argv, environment, request["per_test_timeout"])
        result.update(proof=read(proof_path) if proof_path.is_file() else {}, gate=read(gate_path) if gate_path.is_file() else {}, junit=junit(xml_path), import_proof=proof_path.name, gate_report=gate_path.name, junit_file=xml_path.name)
        proof = result["proof"]
        pins = {"targets": {target["path"]: {"path": str(inside(WORK, target["path"])), "sha256": target["sha256"], "base_sha256": target["base_sha256"], "kind": target["kind"], "module": module_name(target["path"])} for target in targets}, "complete_payload_sha256": payload}
        valid = (proof.get("schema") == "h4-composite-child-proof-v1"
                 and proof.get("source_targets") == targets
                 and proof.get("expected_complete_payload_sha256") == payload
                 and proof.get("targets_before") == pins
                 and proof.get("targets_after") == pins)
        result["complete_target_proof_valid"] = valid
        if not valid:
            proof.setdefault("integrity_errors", []).append("Complete two-target import/payload proof is missing or differs")
        return result

    def restore_all(items):
        # Attempt every original even when restoring the first target fails.
        restored = []
        for name, raw in items:
            item = {"path": name, "base_sha256": sha(raw), "byte_exact_restored": False}
            try:
                target = inside(WORK, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                actual = target.read_bytes()
                item.update(restored_sha256=sha(actual), byte_exact_restored=actual == raw)
            except BaseException as error:
                item["error"] = repr(error)
            restored.append(item)
        return restored

    try:
        if journal.exists():
            old = read(journal)
            prepared = bundle["prepared_ready_rows"].get(old.get("id"))
            if (old.get("schema") != "h4-composite-journal-v1" or old.get("bundle_sha256") != args.bundle_sha256
                or not isinstance(prepared, dict) or old.get("complete_payload_sha256") != prepared["complete_payload_sha256"]):
                raise ValueError("Stale recovery journal belongs to a different complete payload/bundle")
            prior_targets = old.get("targets")
            if not isinstance(prior_targets, list) or len(prior_targets) != 2:
                raise ValueError("Recovery requires both original target descriptors")
            descriptors = [{key: target[key] for key in ("path", "base_sha256", "mutant_sha256", "target_kind")} for target in prior_targets]
            if descriptors != prepared["targets"] or complete_identity(descriptors) != old["complete_payload_sha256"]:
                raise ValueError("Recovery target list differs from complete frozen payload")
            recovery_originals = []
            for target in prior_targets:
                raw = inside(EVIDENCE, target["backup"]).read_bytes()
                if sha(raw) != target["base_sha256"] or sha(inside(SOURCE, target["path"]).read_bytes()) != target["base_sha256"]:
                    raise ValueError("Interrupted composite backup/original source is corrupt")
                recovery_originals.append((target["path"], raw))
            # Both backups were read and verified before either restoration write.
            restored = restore_all(recovery_originals)
            complete = all(target["byte_exact_restored"] for target in restored)
            save(EVIDENCE / "recovery-result.json", {"target_restores": restored, "both_targets_restored": complete, "prior": old, "whole_source_not_yet_certified": True}, exclusive=True)
            if complete:
                journal.unlink()
            raise ValueError("Prior composite recovery attempted; preserve evidence and prepare a fresh run before continuing")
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
        originals = {target["path"]: inside(WORK, target["path"]).read_bytes() for row in chosen for target in row["targets"]}
        groups = {}
        for row in chosen:
            group = {"tests": sorted(row["tests"]), "targets": [{"path": target["path"], "kind": target["target_kind"]} for target in row["targets"]]}
            key = sha(encoded(group))[:24]
            if key in groups and {field: groups[key][field] for field in group} != group:
                raise ValueError("Baseline group digest collision")
            groups.setdefault(key, {**group, "rows": []})["rows"].append(row)
            row["_group"] = key
        report["status"] = "BASELINES_RUNNING"
        checkpoint()
        for key, group in sorted(groups.items()):
            targets = [{**target, "base_sha256": source_files[target["path"]], "sha256": source_files[target["path"]]} for target in group["targets"]]
            baseline = run_pytest("baseline-" + key, group["tests"], targets)
            baseline["status"] = classify(baseline, None, None)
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
            prepared = bundle["prepared_ready_rows"][row["id"]]
            changes, recovery_targets = [], []
            for target in row["targets"]:
                name = target["path"]
                original = originals[name]
                if inside(WORK, name).read_bytes() != original:
                    raise ValueError("Composite target not restored before mutation: " + name)
                changed = changed_bytes(original, {**target, "id": row["id"] + ":" + name})
                descriptor = {"path": name, "base_sha256": sha(original), "mutant_sha256": sha(changed), "target_kind": target["target_kind"]}
                changes.append((descriptor, original, changed))
                compile(changed, name, "exec", dont_inherit=True)
                backup = backups / (sha(original) + ".bin")
                if backup.exists():
                    if backup.read_bytes() != original:
                        raise ValueError("Original-byte backup differs")
                else:
                    with backup.open("xb") as handle:
                        handle.write(original)
                recovery_targets.append({**descriptor, "backup": backup.relative_to(EVIDENCE).as_posix()})
            descriptors = [item[0] for item in changes]
            if descriptors != prepared["targets"] or complete_identity(descriptors) != prepared["complete_payload_sha256"]:
                raise ValueError("Exact complete payload differs from frozen static preparation")
            recovery = {"schema": "h4-composite-journal-v1", "id": row["id"], "bundle_sha256": args.bundle_sha256, "complete_payload_sha256": prepared["complete_payload_sha256"], "targets": recovery_targets}
            # Both validated backups and exclusive journal exist before the first target write.
            save(journal, recovery, exclusive=True)
            entry = {"id": row["id"], "targets": descriptors, "complete_payload_sha256": prepared["complete_payload_sha256"], "baseline": row["_group"], "primary_nodes": row["primary_nodes"], "automatic_candidate_only": True, "application_complete": False, "status": "INFRA"}
            report["results"].append(entry)
            checkpoint()
            try:
                for descriptor, original, changed in changes:
                    target = inside(WORK, descriptor["path"])
                    target.write_bytes(changed)
                    if sha(target.read_bytes()) != descriptor["mutant_sha256"]:
                        raise ValueError("Composite target write differs: " + descriptor["path"])
                entry["application_complete"] = True
                targets = [{"path": item["path"], "kind": item["target_kind"], "base_sha256": item["base_sha256"], "sha256": item["mutant_sha256"]} for item in descriptors]
                entry.update(run_pytest(label, sorted(row["tests"]), targets))
                entry["status"] = classify(entry, report["baselines"][row["_group"]], row)
            finally:
                entry["target_restores"] = restore_all([(item[0]["path"], item[1]) for item in changes])
                entry["byte_exact_restored"] = all(item["byte_exact_restored"] for item in entry["target_restores"])
                entry["whole_private_inventory_restored"] = inventory(WORK, gate.PRUNED_DIRECTORIES) == private_base
                save(EVIDENCE / (label + ".recovery.json"), {**recovery, "target_restores": entry["target_restores"], "restored": entry["byte_exact_restored"], "whole_inventory_restored": entry["whole_private_inventory_restored"]}, exclusive=True)
                if entry["byte_exact_restored"] and entry["whole_private_inventory_restored"]:
                    journal.unlink()
                checkpoint()
            if row.get("recheck_restored") is True:
                if not entry["byte_exact_restored"] or not entry["whole_private_inventory_restored"]:
                    raise ValueError("Both originals must restore before an optional restored-source recheck")
                targets = [{"path": item["path"], "kind": item["target_kind"], "base_sha256": item["base_sha256"], "sha256": item["base_sha256"]} for item in descriptors]
                restored = run_pytest(label + "-restored", sorted(row["tests"]), targets)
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
        report["final_target_restores"] = restore_all(sorted(originals.items()))
        try:
            report["private_fully_restored"] = private_base is not None and inventory(WORK, gate.PRUNED_DIRECTORIES) == private_base
            report["source_unchanged"] = inventory(SOURCE, gate.PRUNED_DIRECTORIES) == source_files
        except BaseException as error:
            report.update(private_fully_restored=False, source_unchanged=False, final_inventory_error=repr(error))
        if not report["private_fully_restored"] or not report["source_unchanged"] or any(not item["byte_exact_restored"] for item in report["final_target_restores"]):
            report["status"] = "INFRASTRUCTURE_FAILURE"
        report["summary"] = dict(Counter(row["status"] for row in report["results"]))
        report["completed_selected_rows"] = report["status"] == "COMPLETED_NEEDS_PRIMARY_REVIEW" and len(report["results"]) == len(selected)
        checkpoint()
        print("\n" + gate.RESULT_MARKER + json.dumps(report), flush=True)



if __name__ == "__main__":
    raise SystemExit(main())
