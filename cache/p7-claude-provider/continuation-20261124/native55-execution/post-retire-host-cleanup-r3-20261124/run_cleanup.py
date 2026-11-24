"""Reuse exact R2 evidence; refresh owned official receipt routes and q.cleanup guards."""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import traceback

C = Path("C:/Users/NSDAA/CRYPTO").resolve()
ROOT = C / ".cache/p7-claude-provider/continuation-20261124/native55-execution"
AREA = Path(__file__).resolve().parent
WF = C / "_wf/claude-85437152"
INTEGRATION = C / ".cache/integration"
FROZEN = INTEGRATION / "frozen"
ALLOWED = {
    FROZEN / "DIAG-P7-NATIVE55-81DD-TEST2-20261124": "81dd5fdb01092ad4d593bc51253680e5f6a1044a",
    FROZEN / "META-P7-CLI-CENSUS-CC65-20261124": "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7",
    FROZEN / "P7-CLI-RETIRE-MP-TEST2-E367-20261124": "e36773bbba3a79642f21e4544bee3b059f586bd0",
    INTEGRATION / "p7-native55-source-81dd-20261124": "81dd5fdb01092ad4d593bc51253680e5f6a1044a",
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, body):
    path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    require(Path(sys.executable).resolve() == Path("C:/Python314/python.exe").resolve()
            and sys.flags.isolated and sys.dont_write_bytecode, "Use C314 -I -B")
    require(sha(WF / "qualify.py") == "50c090b87961a9316973973c723ccec509547ec99db4bb364457ba24c5ad6144"
            and sha(WF / "run_with_receipt.py") == "379f315c7b9e48f7474166dace0b93d35c2c16c32ac22312f81b2e899151aec0",
            "Official q/receipt contract changed")
    spec = importlib.util.spec_from_file_location("p7_q_cleanup_r3", WF / "qualify.py")
    require(spec is not None and spec.loader is not None, "Official q unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    r = q.receipt
    require(not r.present(AREA / "RESULT.json"), "Used sidecar preserved; no rerun")
    prior_path = ROOT / "post-retire-host-cleanup-r2-20261124/RESULT.json"
    require(sha(prior_path) == "f3c16146a0a11849df49bb6accefd7f338030f1beb1ce44bf08a47eab67084e2",
            "Original R2 preflight evidence changed")
    prior = json.loads(prior_path.read_bytes())
    record = {"format": "p7.post-retirement-owned-host-cleanup-r3.v1",
              "recorded_at_utc": datetime.datetime.now(datetime.UTC).isoformat(),
              "scope": "FOUR_EXACT_HOST_WORKTREES_OFFICIAL_Q_CLEANUP_ONLY",
              "status": "FRESH_BOUNDARY_CHECKS", "removed": [], "retained": [],
              "first_refusal": None, "targets": prior["targets"],
              "reused_R2": {"path": str(prior_path), "sha256": sha(prior_path),
                "facts": "Absolute paths/registration/Git common/heads/detached/clean/original before identities and actual archive/log byte equality already proven; only unrelated PR-list scan failed before any q.cleanup"},
              "namespace_proof": prior["namespace_proof"],
              "original_archive_pins": prior["original_archive_pins"],
              "official_receipts_checked": [], "Router_commands_or_SSH": False,
              "E0_or_other_inputs_touched": False, "phase_accepted": False}
    try:
        require(not prior["removed"] and set(Path(row["path"]) for row in prior["targets"]) == set(ALLOWED),
                "R2 target set differs from exact authorization")
        inspection = Path(record["namespace_proof"]["inspection"])
        require(sha(inspection) == record["namespace_proof"]["inspection_sha256"],
                "Parent actual namespace terminal proof changed")
        for label, row in record["original_archive_pins"].items():
            require(sha(Path(row["path"])) == row["sha256_before"] == row["sha256_after"],
                    "Preserved archive changed: " + label)
            receipt_path = Path(row["terminal_receipt"])
            require(receipt_path == INTEGRATION / "receipts" / (label + ".json")
                    and sha(receipt_path) == row["terminal_receipt_sha256"], "Canonical owned receipt changed")
            body = json.loads(receipt_path.read_bytes())
            require(type(body) is dict and body["label"] == label
                    and Path(body["worktree"]).resolve() == (FROZEN / label).resolve()
                    and body["state"] == "TERMINAL"
                    and body["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
                    and isinstance(body["command"], list), "Official owned receipt schema/state differs")
            # The local duplicate's sole file and exact bytes were already archived
            # under the verified route in R2, including e4bf canonical receipt alias.
            current_logs = q.collected_logs(FROZEN / label / ".cache/linux-gate" / label, "linux-gate")
            require(set(current_logs) == {"linux-gate/receipt.json"}
                    and sha(current_logs["linux-gate/receipt.json"]) == row["terminal_receipt_sha256"],
                    "New or changed local log artifact; preserve")
            record["official_receipts_checked"].append({"canonical": str(receipt_path),
                "local": str(current_logs["linux-gate/receipt.json"]),
                "sha256": row["terminal_receipt_sha256"], "state": body["state"]})
        registered = [Path(line[9:]).resolve() for line in r.git(C, "worktree", "list", "--porcelain").stdout.splitlines()
                      if line.startswith("worktree ")]
        common = q.common_dir(C)
        for row in record["targets"]:
            target = Path(row["path"])
            parent = Path(row["expected_parent"])
            require(target in ALLOWED and row["expected_head"] == ALLOWED[target]
                    and target.resolve() == target.absolute()
                    and target.resolve().parent == parent.resolve()
                    and target.resolve().is_relative_to(C)
                    and not target.is_symlink() and not target.is_junction()
                    and target.resolve() in registered and q.common_dir(target) == common,
                    "Fresh absolute/registration/common boundary failed: " + target.name)
        record["active_ownership_scope"] = {
            "official_routes": "Only three explicit owner-authorized canonical LABEL.json/local receipt.json objects, plus official q.cleanup physical Git locked/receipt-runs/nested checks on all four targets; no *.json cache census",
            "unrelated_R2_file": "ROOT_TRAIN7E_LIVE_PR_SCOPES.json is a 13-item PR scope snapshot with exact body/headRefOid/isDraft/number/state/title keys and no official run receipt fields; outside receipt contract",
            "current_owner_confirmation": "p7_probe_execution confirms current E0 job uses E0 input/frozen, canonical wheels, E0 B/A, DCD retirement evidence/d10f; no four-target consumer"}
        record["status"] = "PRE_REMOVE_BOUNDARIES_PROVEN"
        write(AREA / "PREFLIGHT.json", record)
        for row in record["targets"]:
            target = Path(row["path"])
            # q.cleanup is the ONLY remover. It freshly recomputes identity/cleanliness,
            # physical locks/run marks, nested registrations and its exact path boundary.
            q.cleanup(target, Path(row["expected_parent"]), Path(row["source_exclusion"]), row["before"])
            row["removed"] = True
            record["removed"].append(str(target))
            write(AREA / "PROGRESS.json", record)
            print("OFFICIAL_Q_CLEANUP_REMOVED " + str(target), flush=True)
        record["status"] = "ALL_FOUR_OWNED_HOST_WORKTREES_REMOVED"
    except BaseException as error:
        record["status"] = "PRESERVED_AT_FIRST_REFUSAL_OR_UNKNOWN"
        record["first_refusal"] = type(error).__name__ + ": " + str(error)
        (AREA / "error.txt").write_text(traceback.format_exc(), encoding="utf-8", newline="\n")
    finally:
        for target in ALLOWED:
            if str(target) not in record["removed"]:
                record["retained"].append(str(target))
        for label, row in record["original_archive_pins"].items():
            try:
                row["sha256_after_R3"] = sha(Path(row["path"]))
                require(row["sha256_after_R3"] == row["sha256_before"], "Original archive changed")
            except BaseException as error:
                record["status"] = "PRESERVED_AT_FIRST_REFUSAL_OR_UNKNOWN"
                if record["first_refusal"] is None:
                    record["first_refusal"] = type(error).__name__ + ": " + str(error)
        write(AREA / "RESULT.json", record)
        print(json.dumps({key: record[key] for key in ("status", "removed", "retained", "first_refusal", "original_archive_pins")}, indent=2), flush=True)
    return 0 if record["status"] == "ALL_FOUR_OWNED_HOST_WORKTREES_REMOVED" else 3


if __name__ == "__main__":
    raise SystemExit(main())
