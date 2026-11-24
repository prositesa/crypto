"""Owner-authorized fifth host source input only; official q.cleanup sole remover."""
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
ROOT = C / ".cache/p7-claude-provider/continuation-20261124/native55-execution"
AREA = Path(__file__).resolve().parent
WF = C / "_wf/claude-85437152"
PARENT = C / ".cache/integration"
TARGET = PARENT / "p7-native55-source-e0c1-20261124"
HEAD = "e0c10669109c7e1dc6a8dc187b2ff7910f46bac0"
LABEL = "DIAG-P7-NATIVE55-E0C1-TEST2-20261124"
JOB = ROOT / "e0c1-prepared-20261124" / LABEL
ARCHIVE_SHA = "ffd1874660c6446d514a84ea4f41af3206996652ed30deb5b80a8d0f829bd9c8"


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
            "Official q/receipt API changed")
    spec = importlib.util.spec_from_file_location("p7_q_e0_source_cleanup", WF / "qualify.py")
    require(spec is not None and spec.loader is not None, "Official q unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    r = q.receipt
    require(not r.present(AREA / "RESULT.json"), "Preserve used sidecar; no rerun")
    record = {"format": "p7.post-component-e0-owned-input-cleanup.v1",
              "recorded_at_utc": datetime.datetime.now(datetime.UTC).isoformat(),
              "scope": "FIFTH_EXACT_OWNER_AUTHORIZED_HOST_INPUT_OFFICIAL_Q_CLEANUP_ONLY",
              "target": str(TARGET), "expected_head": HEAD, "removed": False,
              "status": "PREFLIGHT", "first_refusal": None,
              "Router_commands_or_SSH": False, "source_custody_return": False,
              "phase_accepted": False}
    archive = None
    try:
        four_path = ROOT / "post-retire-host-cleanup-r3-20261124/RESULT.json"
        require(sha(four_path) == "d3c390e091bac2e48ea81d4475ef8f5a75bec89c47d2de6b9706d77a2798ab3a",
                "Prior four-target cleanup record changed")
        four = json.loads(four_path.read_bytes())
        require(four["status"] == "ALL_FOUR_OWNED_HOST_WORKTREES_REMOVED" and len(four["removed"]) == 4,
                "Prior four-target cleanup incomplete")
        inspection_path = JOB / "PARENT_COMPONENT_INSPECTION.json"
        inspection = json.loads(inspection_path.read_bytes())
        require(sha(inspection_path).startswith("fa264d")
                and inspection["status"] == "PARENT_VERIFIED_ACTUAL_NATIVE55_COMPONENT_GREEN"
                and inspection["head"] == HEAD and inspection["receipt_state"] == "TERMINAL"
                and inspection["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
                and inspection["cleanup"] == "COMPLETE" and inspection["frozen_absent"] is True,
                "Parent E0 terminal/component/archive proof differs")
        archive = Path(inspection["archive"])
        require(sha(archive) == inspection["archive_sha256"] == ARCHIVE_SHA, "Original E0 archive changed")
        receipt_path = PARENT / "receipts" / (LABEL + ".json")
        require(sha(receipt_path) == inspection["receipt_sha256"], "Original E0 terminal receipt changed")
        raw = receipt_path.read_bytes()
        receipt = json.loads(raw)
        require(receipt["label"] == LABEL and receipt["state"] == "TERMINAL" and receipt["exit"] == 0
                and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
                and receipt["before"]["head"] == HEAD and receipt["after"]["head"] == HEAD,
                "E0 actual terminal receipt identity not GREEN")
        with zipfile.ZipFile(archive) as saved:
            require(saved.read("receipts/" + LABEL + ".json") == raw, "E0 archived receipt bytes differ")
        require(TARGET.resolve() == TARGET.absolute() and TARGET.resolve().parent == PARENT.resolve()
                and TARGET.resolve().is_relative_to(C) and not TARGET.is_symlink() and not TARGET.is_junction(),
                "Exact absolute owned input boundary refused")
        registered = [Path(line[9:]).resolve() for line in r.git(C, "worktree", "list", "--porcelain").stdout.splitlines()
                      if line.startswith("worktree ")]
        require(TARGET.resolve() in registered and q.common_dir(TARGET) == q.common_dir(C),
                "E0 input not registered in canonical repository")
        before = r.ident(TARGET)
        require(before["head"] == HEAD and before["detached"] and not before["status_porcelain"]
                and r.unchanged(receipt["before"], before), "Current E0 input differs from original exact owned snapshot")
        record.update(parent_component_proof={"path": str(inspection_path), "sha256": sha(inspection_path)},
            archive={"path": str(archive), "sha256_before": ARCHIVE_SHA},
            canonical_receipt={"path": str(receipt_path), "sha256": sha(receipt_path)},
            before=before, identity_basis="Fresh current source-input identity matches original archived E0 snapshot; no historical input-before fabricated",
            active_owner_confirmation="Root reports terminal E0 and no current/future consumer; next driver consumes terminal evidence/archive only",
            status="PRE_REMOVE_BOUNDARIES_PROVEN")
        write(AREA / "PREFLIGHT.json", record)
        # Sole removal API, with fresh identity/cleanliness/locks/run marks/nested checks.
        q.cleanup(TARGET, PARENT, C, before)
        record.update(removed=True, status="OWNED_E0_HOST_INPUT_REMOVED")
        print("OFFICIAL_Q_CLEANUP_REMOVED " + str(TARGET), flush=True)
    except BaseException as error:
        record.update(status="RETAINED_AT_REFUSAL_OR_UNKNOWN", first_refusal=type(error).__name__ + ": " + str(error))
        (AREA / "error.txt").write_text(traceback.format_exc(), encoding="utf-8", newline="\n")
    finally:
        if archive is not None:
            after = sha(archive)
            record["archive_sha256_after"] = after
            if after != ARCHIVE_SHA:
                record.update(status="RETAINED_AT_REFUSAL_OR_UNKNOWN", first_refusal="Original E0 archive changed")
        write(AREA / "RESULT.json", record)
        print(json.dumps(record, indent=2), flush=True)
    return 0 if record["status"] == "OWNED_E0_HOST_INPUT_REMOVED" else 3


if __name__ == "__main__":
    raise SystemExit(main())
