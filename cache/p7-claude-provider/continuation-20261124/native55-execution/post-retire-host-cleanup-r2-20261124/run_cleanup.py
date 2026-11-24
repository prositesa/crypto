"""Exact four owner-authorized host worktrees; official q.cleanup is sole remover."""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import traceback
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO").resolve()
AREA = Path(__file__).resolve().parent
WF = C / "_wf/claude-85437152"
ROOT = C / ".cache/p7-claude-provider/continuation-20261124/native55-execution"
INTEGRATION = C / ".cache/integration"
FROZEN = INTEGRATION / "frozen"
INPUT81 = INTEGRATION / "p7-native55-source-81dd-20261124"
ARCHIVES = {
    "DIAG-P7-NATIVE55-81DD-TEST2-20261124": "e4bf5954f2a395c992114b6052362ea2595ad565e505f04ff8ed2b07c1587353",
    "META-P7-CLI-CENSUS-CC65-20261124": "9a9acded3eae8f05e6db2c576c74e769d1bb172a9df3c4b7f5a659cd5db7c869",
    "P7-CLI-RETIRE-MP-TEST2-E367-20261124": "070904928c30a00287ddd70875655e10826ab2c33e2bd93c48db07e8985d67eb",
}
ROWS = (
    ("DIAG-P7-NATIVE55-81DD-TEST2-20261124", FROZEN, INPUT81, "81dd5fdb01092ad4d593bc51253680e5f6a1044a"),
    ("META-P7-CLI-CENSUS-CC65-20261124", FROZEN, INTEGRATION / "p7-cli-disposition-source-cc65-20261124", "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"),
    ("P7-CLI-RETIRE-MP-TEST2-E367-20261124", FROZEN, INTEGRATION / "p7-cli-disposition-source-e367-20261124", "e36773bbba3a79642f21e4544bee3b059f586bd0"),
    ("p7-native55-source-81dd-20261124", INTEGRATION, C, "81dd5fdb01092ad4d593bc51253680e5f6a1044a"),
)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, body):
    path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    require(Path(sys.executable).resolve() == Path("C:/Python314/python.exe").resolve()
            and sys.flags.isolated and sys.dont_write_bytecode, "Approved C314 -I -B only")
    require(sha(WF / "qualify.py") == "50c090b87961a9316973973c723ccec509547ec99db4bb364457ba24c5ad6144"
            and sha(WF / "run_with_receipt.py") == "379f315c7b9e48f7474166dace0b93d35c2c16c32ac22312f81b2e899151aec0",
            "Official cleanup/receipt API changed")
    spec = importlib.util.spec_from_file_location("p7_official_host_cleanup", WF / "qualify.py")
    require(spec is not None and spec.loader is not None, "Official workflow unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    r = q.receipt
    require(not r.present(AREA / "RESULT.json") and not r.present(AREA / "PREFLIGHT.json"),
            "Preserve used cleanup evidence; no rerun")
    record = {"format": "p7.post-retirement-owned-host-cleanup.v1",
              "recorded_at_utc": datetime.datetime.now(datetime.UTC).isoformat(),
              "scope": "EXACT_FOUR_HOST_REGISTERED_OWNED_WORKTREES_OFFICIAL_Q_CLEANUP_ONLY",
              "status": "PREFLIGHT", "targets": [], "removed": [], "retained": [],
              "first_refusal": None, "original_archive_pins": {},
              "namespace_proof": {}, "Router_commands_or_SSH": False,
              "new_E0_job_or_inputs_touched": False, "phase_accepted": False}
    try:
        inspection_path = ROOT / "disposition-local-evidence-retire-prepared-20261124/PARENT_RETIREMENT_INSPECTION.json"
        inspection = json.loads(inspection_path.read_bytes())
        require(sha(inspection_path).startswith("000707e39c")
                and inspection["status"] == "PARENT_INSPECTED_ACTUAL_ORIGINAL_NAMESPACE_RETIRED"
                and inspection["report"]["verdict"] == "RETIRED"
                and inspection["report"]["namespace_removed"] is True,
                "Parent actual namespace retirement inspection differs")
        retire_archive = Path(inspection["archive"])
        require(sha(retire_archive) == inspection["archive_sha256"]
                == "d10f1041aaa96f73ac3be19913ffc2057f32ce139e551b3bc07135286930aff0",
                "Actual terminal namespace archive changed")
        record["namespace_proof"] = {"inspection": str(inspection_path),
            "inspection_sha256": sha(inspection_path), "archive": str(retire_archive),
            "archive_sha256": inspection["archive_sha256"], "actual_report": inspection["report"]}
        registration = r.git(C, "worktree", "list", "--porcelain").stdout
        registered = [Path(line[9:]).resolve() for line in registration.splitlines()
                      if line.startswith("worktree ")]
        archive_receipts = {}
        for label, digest in ARCHIVES.items():
            path = INTEGRATION / "run-logs" / (label + ".zip")
            require(sha(path) == digest, "Original archive byte pin changed: " + label)
            receipt_path = INTEGRATION / "receipts" / (label + ".json")
            raw = receipt_path.read_bytes()
            with zipfile.ZipFile(path) as saved:
                require(saved.read("receipts/" + label + ".json") == raw,
                        "Original archived terminal receipt differs: " + label)
                receipt = json.loads(raw)
                require(receipt["state"] == "TERMINAL"
                        and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED",
                        "Original terminal source identity not proven: " + label)
                current_logs = q.collected_logs(FROZEN / label / ".cache/linux-gate" / label, "linux-gate")
                for member, file in current_logs.items():
                    archived_member = member
                    if label == "DIAG-P7-NATIVE55-81DD-TEST2-20261124" and member == "linux-gate/receipt.json" and member not in saved.namelist():
                        # Original e4bf saves this exact duplicate only under canonical
                        # receipts/LABEL.json. Retain strict raw-byte equality; no
                        # other missing/unknown log member receives an alias.
                        archived_member = "receipts/" + label + ".json"
                    require(saved.read(archived_member) == file.read_bytes(), "Unarchived or changed original log: " + member)
            archive_receipts[label] = receipt
            record["original_archive_pins"][label] = {"path": str(path), "sha256_before": digest,
                "terminal_receipt": str(receipt_path), "terminal_receipt_sha256": sha(receipt_path),
                "current_frozen_log_members_byte_equal": len(current_logs),
                "legacy81dd_local_receipt_alias": "only linux-gate/receipt.json to canonical receipts/LABEL.json with exact raw-byte equality; all other paths strict",
                "original_outcome_preserved": {"state": receipt["state"], "exit": receipt["exit"], "identity": receipt["identity"]}}
        for name, parent, source, head in ROWS:
            target = parent / name
            resolved = target.resolve()
            require(resolved == target.absolute() and resolved.parent == parent.resolve()
                    and resolved.is_relative_to(C) and resolved != C
                    and not target.is_symlink() and not target.is_junction(), "Absolute target boundary refused")
            require(resolved in registered and q.common_dir(target) == q.common_dir(C),
                    "Unknown registration or foreign Git common directory: " + name)
            current = r.ident(target)
            require(current["head"] == head and current["detached"] and not current["status_porcelain"],
                    "Unexpected head, attached or dirty worktree: " + name)
            gitdir = Path(r.git(target, "rev-parse", "--absolute-git-dir").stdout.strip())
            marks = gitdir / "receipt-runs"
            require(not r.present(gitdir / "locked") and not (r.present(marks) and any(marks.iterdir())),
                    "Actual worktree lock/run marker retained: " + name)
            require(not any(other != resolved and resolved in other.parents for other in registered),
                    "Registered nested consumer retained: " + name)
            if name in archive_receipts:
                before = archive_receipts[name]["before"]
                basis = "ACTUAL_ORIGINAL_ARCHIVED_TERMINAL_RECEIPT_BEFORE_IDENTITY"
            else:
                before = current
                require(r.unchanged(archive_receipts["DIAG-P7-NATIVE55-81DD-TEST2-20261124"]["before"], current),
                        "Original input no longer matches archived owned 81dd source snapshot")
                basis = "FRESH_INPUT_IDENTITY_MATCHES_ARCHIVED_ORIGINAL_81DD_TREE_AND_INDEX; no historical input-before fabricated"
            require(r.unchanged(before, current), "Original before/current identity changed: " + name)
            record["targets"].append({"name": name, "path": str(target), "resolved": str(resolved),
                "expected_parent": str(parent.resolve()), "source_exclusion": str(source.resolve()),
                "expected_head": head, "before": before, "current": current, "identity_basis": basis,
                "registered": True, "actual_lock_or_marker": False, "registered_nested_consumer": False})
        # Active E0 owner explicitly confirms its source/frozen are distinct. Also reject
        # any actually RUNNING receipt directly naming a target/descendant as its worktree.
        active = []
        for path in (INTEGRATION / "receipts").glob("*.json"):
            body = json.loads(path.read_bytes())
            if body.get("state") != "RUNNING":
                continue
            raw_path = body.get("worktree")
            require(isinstance(raw_path, str), "Unknown running receipt worktree")
            worktree = Path(raw_path).resolve()
            for row in record["targets"]:
                target = Path(row["resolved"])
                require(worktree != target and target not in worktree.parents, "Active receipt consumes cleanup target")
            active.append({"receipt": str(path), "worktree": str(worktree), "state": body["state"]})
        record["active_receipts_readonly"] = active
        record["active_owner_coordination"] = "p7_probe_execution confirms current job79941 uses E0 input/frozen only, wheels canonical, E0 B/A and DCD retirement evidence; none of these four targets"
        record["status"] = "PREFLIGHT_PROVEN"
        write(AREA / "PREFLIGHT.json", record)
        for row in record["targets"]:
            target, parent, source = Path(row["path"]), Path(row["expected_parent"]), Path(row["source_exclusion"])
            # Only the installed official API performs removal, with fresh identity,
            # lock, run-marker and registered nested-worktree checks immediately inside it.
            q.cleanup(target, parent, source, row["before"])
            row["removed"] = True
            record["removed"].append(row["path"])
            write(AREA / "PROGRESS.json", record)
            print("OFFICIAL_Q_CLEANUP_REMOVED " + row["path"], flush=True)
        record["status"] = "ALL_FOUR_OWNED_HOST_WORKTREES_REMOVED"
    except BaseException as error:
        record["status"] = "PRESERVED_AT_FIRST_REFUSAL_OR_UNKNOWN"
        record["first_refusal"] = type(error).__name__ + ": " + str(error)
        (AREA / "error.txt").write_text(traceback.format_exc(), encoding="utf-8", newline="\n")
    finally:
        for name, parent, source, head in ROWS:
            path = parent / name
            if str(path) not in record["removed"]:
                record["retained"].append(str(path))
        for label, row in record["original_archive_pins"].items():
            try:
                row["sha256_after"] = sha(Path(row["path"]))
                require(row["sha256_after"] == row["sha256_before"], "Original archive changed after cleanup")
            except BaseException as error:
                record["status"] = "PRESERVED_AT_FIRST_REFUSAL_OR_UNKNOWN"
                if record["first_refusal"] is None:
                    record["first_refusal"] = type(error).__name__ + ": " + str(error)
        write(AREA / "RESULT.json", record)
        print(json.dumps(record, indent=2), flush=True)
    return 0 if record["status"] == "ALL_FOUR_OWNED_HOST_WORKTREES_REMOVED" else 3


if __name__ == "__main__":
    raise SystemExit(main())
