"""Static cache-only editing helper; never imports or runs the proposed harness."""
from pathlib import Path

root = Path(__file__).resolve().parent
path = root / "inner.py"
text = path.read_text(encoding="utf-8")
text = text.replace('"schema": "h4-result-v1"', '"schema": "h4-composite-result-v1"')
start = text.index("    def run_pytest(")
end = text.index("    try:\n        if journal.exists():", start)
text = text[:start] + '''    def run_pytest(label, tests, targets):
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

''' + text[end:]
start = text.index("        if journal.exists():")
end = text.index('        if platform.python_version()', start)
text = text[:start] + '''        if journal.exists():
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
''' + text[end:]
start = text.index('        originals = {row["path"]')
end = text.index('        report["status"] = "COMPLETED_NEEDS_PRIMARY_REVIEW"', start)
text = text[:start] + '''        originals = {target["path"]: inside(WORK, target["path"]).read_bytes() for row in chosen for target in row["targets"]}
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
''' + text[end:]
start = text.index("    finally:\n        for name, raw in originals.items():")
end = text.index('\n\n\nif __name__ == "__main__":', start)
text = text[:start] + '''    finally:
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
        print("\\n" + gate.RESULT_MARKER + json.dumps(report), flush=True)
''' + text[end:]
path.write_bytes(text.encode("utf-8"))
print("Composite inner source written; no harness execution")
