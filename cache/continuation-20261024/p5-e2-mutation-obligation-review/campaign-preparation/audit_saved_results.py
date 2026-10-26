"""Read-only saved-artifact audit of the adopted E2 eight-row campaign."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sha = lambda data: hashlib.sha256(data).hexdigest()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError("Frozen cache auditor dependency unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assembly", type=Path, required=True)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--results-sha256", required=True)
    parser.add_argument("--host-result-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build = load_module("e2_cache_builder_for_audit", HERE / "build_campaign.py")
    pins, authority, _, common = build.load_inputs()
    # Import only the pinned cache classifier, never a producer or the gate.
    sys.modules["common"] = common
    inner = load_module("e2_frozen_cache_inner_for_audit", HERE / "driver/inner.py")
    assembly = build.project_path(args.assembly)
    require(
        assembly.is_relative_to(HERE / "assemblies"),
        "Use the builder-owned frozen assembly",
    )
    output = args.out.resolve()
    require(
        output.is_relative_to(HERE) and not output.exists(),
        "New audit output inside claimed cache only",
    )
    bundle_dir, run = assembly / "bundle", assembly / "run"
    observed = {}
    findings = []
    candidate_rows = []

    def raw(path):
        data = path.read_bytes()
        observed[str(path)] = sha(data)
        return data

    def data(path, expected=None):
        value = raw(path)
        if expected is not None:
            require(sha(value) == expected, "Pinned artifact differs: " + str(path))
        return json.loads(value)

    def artifact(name):
        require(
            isinstance(name, str) and Path(name).name == name,
            "Unsafe child artifact name",
        )
        return run / name

    try:
        bundle = data(bundle_dir / "bundle.json", args.bundle_sha256)
        for name, digest in bundle["harness_sha256"].items():
            require(
                Path(name).name == name and sha(raw(bundle_dir / name)) == digest,
                "Frozen bundle file changed",
            )
        for name, digest in pins["driver_pins"].items():
            require(
                sha(raw(bundle_dir / name)) == digest, "Unchanged driver bytes required"
            )
        manifest_raw = raw(bundle_dir / "source-manifest.json")
        manifest = json.loads(manifest_raw)
        pack = data(bundle_dir / "catalogue.json")
        rows = common.validate_pack(pack, manifest, sha(manifest_raw))
        final_catalogue = data(
            assembly / "final-catalogue.json", pack["final_catalogue_sha256"]
        )
        templates = final_catalogue["mutations"]
        require(
            rows == templates,
            "Actual complete eight-row payload/oracle maps differ from adoption",
        )
        expected_ids = [row["id"] for row in templates]
        require(
            [row["id"] for row in rows] == expected_ids,
            "Exactly the adopted eight rows required",
        )
        require(len(rows) == 8, "Wrong adopted row count")
        launch = data(assembly / "ROOT-launch-plan.json")
        release = data(Path(launch["root_release"]), launch["root_release_sha256"])
        require(
            release["e0_accepted"] is True
            and release["owner"] == "ROOT"
            and release["independent_catalogue_review_closed"] is True,
            "Accepted E0 ROOT release missing",
        )
        require(
            release["catalogue_sha256"] == sha(raw(assembly / "final-catalogue.json")),
            "Wrong adopted catalogue",
        )
        require(
            release["adoption_sha256"] == pins["inputs"]["ROOT-adoption.json"],
            "Wrong ROOT verification-only adoption receipt",
        )
        data(
            Path(release["e0_acceptance_evidence"]["path"]),
            release["e0_acceptance_evidence"]["sha256"],
        )
        data(
            Path(release["catalogue_review_evidence"]["path"]),
            release["catalogue_review_evidence"]["sha256"],
        )
        source = build.project_path(bundle["source"])
        source_zip = build.project_path(bundle["source_archive"])
        require(
            raw(source.parent / "manifest.json") == manifest_raw,
            "External source manifest differs from frozen bundle copy",
        )
        require(
            release["source_head"] == manifest["head"]
            and release["source_manifest_sha256"] == sha(manifest_raw)
            and release["source_archive_sha256"] == manifest["archive_sha256"],
            "ROOT source release binding differs",
        )
        require(
            sha(raw(source_zip))
            == bundle["source_archive_sha256"]
            == manifest["archive_sha256"],
            "ZIP/source binding differs",
        )
        require(
            bundle["source_head"] == pack["source_head"] == manifest["head"],
            "Source head binding differs",
        )
        require(
            bundle["source_manifest_sha256"]
            == sha(manifest_raw)
            == pack["source_manifest_sha256"],
            "Manifest binding differs",
        )
        common.check_manifest(source, manifest)
        build.check_rows(rows, common, source)
        report = data(run / "results.json", args.results_sha256)
        host = data(run / "host-result.json", args.host_result_sha256)
        request = data(run / "host-request.json")
        specification = data(run / "launch-spec.json")
        require(
            host.get("exit") == 0
            and host.get("timed_out") is False
            and host.get("error") is None,
            "Host terminal is not successful/untimed",
        )
        require(
            host.get("inner") == report, "Host result/actual terminal report differs"
        )
        require(
            host.get("source_unchanged") is True
            and host.get("source_files_after") == manifest["files"],
            "Full source restore differs",
        )
        require(
            report.get("status") == "COMPLETED_NEEDS_PRIMARY_REVIEW",
            "Native report not completed",
        )
        require(
            report.get("private_fully_restored") is True
            and report.get("source_unchanged") is True
            and report.get("completed_selected_rows") is True,
            "Native restore/completeness debt",
        )
        require(
            report.get("selected_ids") == expected_ids
            and request.get("selected_ids") == expected_ids,
            "Actual row order/selection differs",
        )
        require(
            report.get("source_head") == manifest["head"]
            and report.get("bundle_sha256") == args.bundle_sha256,
            "Native source/bundle pin differs",
        )
        require(
            report.get("catalogue_sha256")
            == bundle["catalogue_sha256"]
            == sha(raw(bundle_dir / "catalogue.json")),
            "Native catalogue pin differs",
        )
        require(
            request["source_files_before"] == manifest["files"],
            "Full host source inventory differs",
        )
        require(
            request["image_id"] == bundle["image_id"] == request["actual_image"]["Id"],
            "Actual immutable image differs",
        )
        require(
            request["actual_image"]["Os"] == "linux"
            and request["actual_image"]["Architecture"] == "amd64",
            "Wrong actual image platform",
        )
        require(
            request["network"] == "none" and request["pull"] == "never",
            "Network/pull policy differs",
        )
        require(
            request["per_test_timeout"] == 300 and request["pack_timeout"] == 7200,
            "Timeouts changed",
        )
        require(
            specification["user"] == "1000:1000"
            and specification["memory_limit"] == "4g",
            "Resource/user policy differs",
        )
        require(
            specification["environment"]["HYPOTHESIS_PROFILE"] == "gate",
            "Profile declaration differs",
        )
        require(
            report["native_runtime"]["machine"] == "x86_64"
            and report["native_runtime"]["platform"] == "linux",
            "Wrong native runtime",
        )
        private = report["private_postinstall_inventory"]
        require(
            all(
                private.get(name) == digest
                for name, digest in manifest["files"].items()
            ),
            "Private original source differs",
        )
        for name in ("requirements.lock", "requirements-dev.lock"):
            require(
                report["locks"].get(name) == manifest["files"][name],
                "Actual native locks differ",
            )
        require(
            len(report["preparation"]) == 4
            and all(
                item["exit"] == 0 and not item["unexpected_live_processes"]
                for item in report["preparation"]
            ),
            "Native offline preparation failed",
        )
        require(
            not (run / "active-mutation.json").exists(),
            "Active mutation journal remains",
        )

        def child(item, row, digest):
            proof = data(artifact(item["import_proof"]))
            gate = data(artifact(item["gate_report"]))
            require(
                proof == item["proof"] and gate == item["gate"],
                "Embedded proof/recorder differs from raw",
            )
            prefix = item["import_proof"]
            require(prefix.endswith(".imports.json"), "Unknown proof filename")
            request_child = data(
                artifact(prefix.removesuffix(".imports.json") + ".request.json")
            )
            expected_private = dict(private)
            expected_private[row["path"]] = digest
            require(
                request_child["expected_private_inventory"] == expected_private,
                "Full child private inventory differs",
            )
            target = {"path": row["path"], "kind": "python_module", "sha256": digest}
            require(
                request_child["target"] == target and proof["source_target"] == target,
                "Actual child target differs",
            )
            require(
                request_child["targets"] == sorted(row["tests"]),
                "Actual child selectors differ",
            )
            require(
                item["pid"] == proof["pid"]
                and proof["configured"] is True
                and proof["finished"] is True,
                "Actual fresh child missing/incomplete",
            )
            require(
                proof["version"] == "3.14.8"
                and proof["platform"] == "linux"
                and proof["machine"] == "x86_64",
                "Wrong actual Python/Linux",
            )
            require(
                proof["utf8_mode"] == 1
                and proof["hash_seed"] == "1"
                and not proof["ignore_environment"],
                "Runtime flags differ",
            )
            require(
                not proof["integrity_errors"] and not proof["bytecode_after_tests"],
                "Native source/import integrity error",
            )
            expected_profile = {
                "name": "gate",
                "max_examples": 500,
                "derandomize": True,
                "database_is_none": True,
                "deadline_is_none": True,
            }
            require(
                proof["profile"] == expected_profile,
                "Actual unchanged gate500 profile differs",
            )
            native_path = "/work/" + row["path"]
            for field in ("target_before", "target_after"):
                require(
                    proof[field]
                    == {
                        "path": native_path,
                        "sha256": digest,
                        "kind": "python_module",
                        "module": common.module_name(row["path"]),
                    },
                    "Native imported target origin/hash differs",
                )
            for field in ("module_origins_before", "module_origins"):
                require(proof[field], "Actual source origins absent")
                for origin in proof[field].values():
                    if "namespace_paths" in origin:
                        require(
                            origin["namespace_paths"]
                            and all(
                                PurePosixPath(path).is_relative_to("/work")
                                for path in origin["namespace_paths"]
                            ),
                            "Foreign namespace origin",
                        )
                    else:
                        path = PurePosixPath(origin["path"])
                        require(
                            path.is_relative_to("/work"), "Foreign producer/test module"
                        )
                        rel = path.relative_to("/work").as_posix()
                        require(
                            expected_private.get(rel) == origin["sha256"],
                            "Imported source hash differs",
                        )
            xml_raw = raw(artifact(item["junit_file"]))
            xml_root = ET.fromstring(xml_raw)
            pairs = sorted(
                (case.get("classname"), case.get("name"))
                for case in xml_root.iter("testcase")
            )
            require(
                len(pairs) == len(set(pairs)) == len(proof["collected_nodeids"]),
                "XML/collection identity count differs",
            )
            require(
                inner.junit(artifact(item["junit_file"])) == item["junit"],
                "Raw XML counts differ",
            )
            raw(artifact(item["log"]))
            return proof, pairs

        results = {entry["id"]: entry for entry in report["results"]}
        require(
            len(results) == len(report["results"]) == 8
            and set(results) == set(expected_ids),
            "Missing/duplicate/unexpected actual trials",
        )
        actual_statuses = Counter()
        for row in rows:
            entry = results[row["id"]]
            baseline = report["baselines"][entry["baseline"]]
            restored = entry.get("restored_recheck")
            require(isinstance(restored, dict), "Missing actual restored recheck")
            label = entry["log"].removesuffix(".log")
            recovery = data(artifact(label + ".recovery.json"))
            expected_backup = "backups/" + row["base_sha256"] + ".bin"
            require(
                recovery["id"] == row["id"]
                and recovery["path"] == row["path"]
                and recovery["bundle_sha256"] == args.bundle_sha256,
                "Recovery row/source binding differs",
            )
            require(
                recovery["original_sha256"] == row["base_sha256"]
                and recovery["mutant_sha256"] == row["candidate_mutant_sha256"]
                and recovery["backup"] == expected_backup,
                "Recovery payload identity differs",
            )
            require(
                recovery["restored"] is True
                and recovery["whole_inventory_restored"] is True,
                "Raw recovery evidence is not restored",
            )
            require(
                sha(raw(run / expected_backup)) == row["base_sha256"],
                "Original backup bytes differ",
            )
            require(
                data(artifact(label + ".restored-recheck.json")) == restored,
                "Raw restored recheck differs from terminal embedding",
            )
            base_proof, base_xml = child(baseline, row, row["base_sha256"])
            mutant_proof, mutant_xml = child(entry, row, row["candidate_mutant_sha256"])
            rest_proof, rest_xml = child(restored, row, row["base_sha256"])
            require(
                len({base_proof["pid"], mutant_proof["pid"], rest_proof["pid"]}) == 3,
                "Three fresh distinct child PIDs per fault required",
            )
            require(
                inner.classify(baseline, None, None)
                == baseline["status"]
                == "BASELINE_PASS",
                "Invalid original baseline",
            )
            require(
                inner.classify(restored, None, None)
                == restored["status"]
                == "BASELINE_PASS",
                "Invalid restored baseline",
            )
            require(
                sorted(base_proof["collected_nodeids"])
                == sorted(mutant_proof["collected_nodeids"])
                == sorted(rest_proof["collected_nodeids"]),
                "Changed actual collected IDs",
            )
            require(
                base_xml == mutant_xml == rest_xml, "Changed actual XML test identities"
            )
            require(
                base_proof["effective_test_settings"]
                == mutant_proof["effective_test_settings"]
                == rest_proof["effective_test_settings"],
                "Changed actual test settings",
            )
            actual = inner.classify(entry, baseline, row)
            require(actual == entry["status"], "Raw candidate classification differs")
            actual_statuses[actual] += 1
            require(
                entry["base_sha256"] == row["base_sha256"]
                and entry["mutant_sha256"] == row["candidate_mutant_sha256"],
                "Executed payload differs",
            )
            require(
                entry["byte_exact_restored"] is True
                and entry["whole_private_inventory_restored"] is True,
                "Per-row restore failed",
            )
            require(
                actual == "KILLED_CANDIDATE",
                "Actual survivor/error/unrelated assertion: "
                + row["id"]
                + "/"
                + actual,
            )
            primary = mutant_proof["failures"]
            require(
                primary
                and all(
                    item["actual_assertion"] is True
                    and item["when"] == "call"
                    and item["exception_type"] in {"AssertionError", "Failed"}
                    and any(
                        common.node_matches(item["nodeid"], expected)
                        for expected in row["primary_nodes"]
                    )
                    for item in primary
                ),
                "No eligible actual named call failure",
            )
            if row["expected_assertion"]["any_message_contains"]:
                require(
                    any(
                        marker in item["longrepr"]
                        for marker in row["expected_assertion"]["any_message_contains"]
                        for item in primary
                    ),
                    "Named literal cause marker absent",
                )
            candidate_rows.append(
                {
                    "id": row["id"],
                    "status": actual,
                    "fresh_pids": [
                        base_proof["pid"],
                        mutant_proof["pid"],
                        rest_proof["pid"],
                    ],
                    "actual_named_failures": primary,
                    "baseline": entry["baseline"],
                    "full_restore": True,
                    "manual_primary_cause_review": "REQUIRED_BEFORE_ROOT_ACCEPTANCE",
                    "accepted_kill_credit": 0,
                }
            )
        require(
            dict(actual_statuses) == report["summary"] == {"KILLED_CANDIDATE": 8},
            "Actual summary differs",
        )
        common.check_manifest(source, manifest)
        require(
            sha(raw(source_zip)) == manifest["archive_sha256"],
            "ZIP changed during audit",
        )
        status = "RAW_EIGHT_STRICT_CANDIDATES_QUALIFIED_PENDING_MANUAL_PRIMARY_ROOT_ACCEPTANCE"
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        json.JSONDecodeError,
        ET.ParseError,
    ) as error:
        findings.append({"kind": "RED_OR_INFRA_ZERO_CREDIT", "reason": str(error)})
        status = "RED_OR_INFRA_NOT_ACCEPTED"
    # Never rewrite inputs or relabel a producer result.
    for name, digest in list(observed.items()):
        if sha(Path(name).read_bytes()) != digest:
            findings.append({"kind": "MOVING_ARTIFACT_INFRA", "path": name})
            status = "RED_OR_INFRA_NOT_ACCEPTED"
    output.parent.mkdir(parents=True, exist_ok=True)
    build.save(
        output,
        {
            "schema": "e2-adopted-eight-runtime-audit-v1",
            "status": status,
            "findings": findings,
            "rows": candidate_rows,
            "raw_artifact_pins": observed,
            "runtime_actions": 0,
            "accepted_kill_credit": 0,
            "manual_primary_cause_review_required": True,
            "E2_acceptance": False,
            "Phase5_acceptance": False,
            "historical_missing_ids_UNKNOWN": authority[
                "historical_missing_ids_UNKNOWN"
            ],
            "old_E1_properties_or_kills_replayed": False,
        },
    )
    print(
        json.dumps(
            {
                "status": status,
                "findings": len(findings),
                "candidate_rows": len(candidate_rows),
                "output": str(output),
            }
        )
    )
    return 3 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
