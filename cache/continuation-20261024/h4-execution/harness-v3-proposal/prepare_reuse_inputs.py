"""Copy/hash retained data only. No harness/project imports or subprocesses."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
H4 = ROOT / ".cache/continuation-20261024/h4-execution"
HERE = H4 / "harness-v3-proposal"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"


def load(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--approved-inner-sha", action="append", default=["05728da0938e9fbb407c86099cc03933ecaed3673172a57b8acdb5ca0040c3f7"])
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(HERE.resolve()) or output.exists():
        raise ValueError("A new disjoint proposal-data directory is required")
    manifest = load(ARCHIVE / "manifest.json")
    index = {"schema": "h4-baseline-reuse-v1", "source_head": manifest["head"], "source_manifest_sha256": sha((ARCHIVE / "manifest.json").read_bytes()), "source_archive_sha256": manifest["archive_sha256"], "leg": "B", "approved_prior_inner_sha256": args.approved_inner_sha, "files": {}, "runs": {}, "groups": {}, "alternate_same_group_provenance": [], "native_validation": "PENDING_PARENT_REVIEW_RELEASE", "fresh_baseline_credit": 0}
    raw_files = {}

    def stage(label, name, path):
        alias = "reuse-" + label.lower() + "-" + name
        if not re.fullmatch(r"reuse-[A-Za-z0-9_.-]{1,180}", alias) or path.is_symlink():
            raise ValueError("Unbounded/nonflat input")
        raw = path.read_bytes()
        if alias in raw_files:
            raise ValueError("Repeated evidence name")
        raw_files[alias] = raw
        index["files"][alias] = sha(raw)
        return alias

    for label in args.run:
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", label) or label in index["runs"]:
            raise ValueError("Exact unique known run label required")
        run = H4 / "runs" / label
        result = load(run / "results.json")
        host = load(run / "host-result.json") if (run / "host-result.json").is_file() else None
        if (host is not None and (host["inner"] != result or host.get("timed_out") or host.get("error") is not None)) or not result["source_unchanged"] or not result["private_fully_restored"]:
            raise ValueError("Prior producer not terminal/restored")
        if result["source_head"] != manifest["head"] or result["private_postinstall_inventory"] != manifest["files"]:
            raise ValueError("Prior source differs")
        origin = {key: stage(label, "prior-" + name, path) for key, name, path in [
            ("results", "results.json", run / "results.json"),
            ("host_request", "host-request.json", run / "host-request.json"),
            ("launch_spec", "launch-spec.json", run / "launch-spec.json"),
            ("bundle", "bundle.json", H4 / "bundles" / label / "bundle.json"),
        ]}
        if host is not None:
            origin["host_result"] = stage(label, "prior-host-result.json", run / "host-result.json")
        else:
            audit = H4 / "packs/r11-165-cef/interruption-audit"
            recovery_path = audit / "root-baseline-only-attestation.json"
            if label != "R11-165-CEF" or not recovery_path.is_file() or sha(recovery_path.read_bytes()) != "5f0563ef80ddc5b997ee02a1b4ad29858bd5976687cca9c3decec49fec48b760":
                raise ValueError("Missing wrapper requires the exact root-approved R11 recovery attestation")
            for field, name, path in [
                ("root_baseline_only_recovery_attestation", "root-recovery-attestation.json", recovery_path),
                ("recovery_peer_receipt", "recovery-peer-receipt.json", audit / "receipt.json"),
                ("process_snapshot", "native-process-snapshot.json", H4 / "phase4-native-process-snapshot.json"),
                ("prior_manifest", "prior-source-manifest.json", H4 / "bundles" / label / "source-manifest.json"),
            ]:
                origin[field] = stage(label, name, path)
        origin["baseline_only_restored_attestation"] = result["results"] == [] and result["status"] == "INFRASTRUCTURE_FAILURE"
        origin["not_whole_prior_run_green"] = result["status"] == "INFRASTRUCTURE_FAILURE"
        origin["preparation_logs"] = {entry["log"]: stage(label, entry["log"], run / entry["log"]) for entry in result["preparation"]}
        index["runs"][label] = origin
        for key, entry in result["baselines"].items():
            if entry["status"] != "BASELINE_PASS":
                continue
            child = load(run / Path(entry["command"][2]).name)
            group = {"tests": sorted(child["targets"]), "path": child["target"]["path"], "kind": child["target"]["kind"]}
            if sha((json.dumps(group, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("ascii"))[:24] != key:
                raise ValueError("Prior baseline key differs from raw request")
            if key in index["groups"]:
                index["alternate_same_group_provenance"].append({"key": key, "run_id": label, "original_selected_run_id": index["groups"][key]["run_id"]})
                continue
            names = {field: entry[field] for field in ("import_proof", "gate_report", "junit_file", "log")}
            names["request"] = Path(entry["command"][2]).name
            artifacts = {field: stage(label, name, run / name) for field, name in names.items()}
            index["groups"][key] = {"run_id": label, "group": group, "artifacts": artifacts, "prior_pid": entry["pid"], "profile": entry["proof"]["profile"], "effective_test_settings": entry["proof"]["effective_test_settings"]}
    assert index["groups"] and len(index["groups"]) <= 256 and len(raw_files) <= 2048
    output.mkdir()
    for name, raw in raw_files.items():
        with (output / name).open("xb") as file:
            file.write(raw)
    raw = (json.dumps(index, indent=2, sort_keys=True) + "\n").encode()
    (output / "baseline-reuse-index.json").write_bytes(raw)
    print(json.dumps({"index": str(output / "baseline-reuse-index.json"), "sha256": sha(raw), "runs": list(index["runs"]), "groups": len(index["groups"]), "files": len(raw_files), "execution": "NONE_STATIC_DATA_COPIES_ONLY"}))


if __name__ == "__main__":
    main()
