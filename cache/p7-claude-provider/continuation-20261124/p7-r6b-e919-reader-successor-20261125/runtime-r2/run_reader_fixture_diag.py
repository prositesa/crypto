"""One Root-authorized original pytest DIAG; no current qualification."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
import traceback
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
P = A.parent
HEAD = "e9193b3aa05e3ac92cb2c5996b29f3cded987c67"
TREE = "c08ab20cdc1a8afe336ac069735cddf2f414b6b2"
LABEL = "DIAG-P7-R6B-READER-E9193B3-X86-R2-20261125"
READER_SHA = "eae763eb1c8cb076b240be541f6608d8fb062f22e273e57be11b505e5fd05739"
TEST_SHA = "f637e5ae3515ec0e52441c43bfe0611d5f5c63a23bbc2934c97aac9b4ab3773f"
M_SHA = "13ff2434c59058e6a38eba5a49f10736b3c9941fa047b41c901d3026cc09b0f0"
OUT = A / "attempt"
PARENT = C / ".cache/integration/frozen"
FROZEN = PARENT / LABEL
SELECTOR = "/src/.cache/p7-r6b-reader/fixtures/test_reader_contract.py"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def execute():
    require(sha((P / "MANIFEST.json").read_bytes()) == M_SHA, "sealed manifest changed")
    manifest = json.loads((P / "MANIFEST.json").read_bytes())
    expected = {row["path"]: row for row in manifest["payload"]}
    require(sha((P / "run_approved_native.py").read_bytes()) == READER_SHA, "reader changed")
    require(sha((P / "fixtures/test_reader_contract.py").read_bytes()) == TEST_SHA, "fixture changed")
    spec = importlib.util.spec_from_file_location("p7_r6b_original_qualify", C / "_wf/claude-85437152/qualify.py")
    require(spec is not None and spec.loader is not None, "original qualifier missing")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    r = q.receipt
    receipt_path = C / ".cache/integration/receipts" / (LABEL + ".json")
    archive_path = C / ".cache/integration/run-logs" / (LABEL + ".zip")
    require(not any(r.present(x) for x in (OUT, FROZEN, receipt_path, archive_path)), "used label/output; preserve")
    OUT.mkdir(exist_ok=False)
    record = {"label": LABEL, "head": HEAD, "tree": TREE, "scope": "DIAGNOSTIC_NOT_QUALIFYING", "runtime_count_authorized": 1, "reader_sha256": READER_SHA, "fixture_sha256": TEST_SHA, "sealed_manifest_sha256": M_SHA, "frozen": str(FROZEN), "status": "PREPARING", "launched": False, "worktree_removed": False, "network": False, "current_B_requiredA_HYG": "MISSING_NOT_READY", "phase_acceptance": False, "source_product_edits": False, "no_alternative_or_replay": True}
    r.write_json(OUT / "RESULT.json", record)
    before = None
    terminal = False
    created = False
    code = 3
    try:
        jobs = subprocess.run(["docker", "ps", "--format", "{{.ID}} {{.Names}} {{.Status}}"], capture_output=True, text=True, check=True)
        record["active_local_docker_metadata_before"] = jobs.stdout.splitlines()
        for name in ("_wf/claude-85437152/qualify.py", "_wf/claude-85437152/run_with_receipt.py"):
            record.setdefault("original_workflow_pins", {})[name] = sha((C / name).read_bytes())
        PARENT.mkdir(exist_ok=True, parents=True)
        r.git(C, "worktree", "add", "--detach", str(FROZEN), HEAD)
        created = True
        names = ["__init__.py", "run_approved_native.py", "fixtures/__init__.py", "fixtures/test_reader_contract.py"]
        names += sorted(name for name in expected if name.startswith("fixtures/data/"))
        pins = []
        for name in names:
            raw = (P / name).read_bytes()
            require(sha(raw) == expected[name]["sha256"] and len(raw) == expected[name]["bytes"], "packet input changed: " + name)
            dest = FROZEN / ".cache/p7-r6b-reader" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            require(dest.read_bytes() == raw, "input copy differs")
            pins.append({"path": name, "sha256": sha(raw), "bytes": len(raw), "frozen_relative": dest.relative_to(FROZEN).as_posix()})
        before = r.ident(FROZEN)
        require(before["head"] == HEAD and before["tree"] == TREE and before["detached"] and not before["status_porcelain"], "source not exact clean detached e919")
        require(sha((FROZEN / "src/trader_domain/clock.py").read_bytes()) == "4991e63c6277ee19d5a5f71933912b364fe5d3057e9bfcdad61e5fda6ea5d7a0", "actual Clock differs")
        config_sha = sha((FROZEN / "pyproject.toml").read_bytes())
        require(config_sha == "02bddcca7694300816f8cf8e2c46b48908ad34c3ecdc8db3a4a392c4ac0c9314", "exact e919 config differs")
        record.update(config_source_sha256=config_sha, config_location="/work/pyproject.toml", config_snapshot_contract="original snapshot copies pyproject.toml raw bytes from exact e919 /src to /work; no config edit", payload_argv_only_addition=["-c", "/work/pyproject.toml"], first_RED_official_archive_sha256="37973a7675b5f2c82fc8eea03ef75c2cccbc78d6dc8aa305c6e7fbda92d8d5c9", first_RED_delivery_sha256="968b574fe77c0da0f9dce3b7510084cf50982fdbaad4977113181165c327f419")
        args = ["pytest", "--leg", "B", "--label", LABEL, "--", "-c", "/work/pyproject.toml", SELECTOR]
        record.update(before=before, copied_input_pins=pins, command=[str(sys.executable), "-I", "scripts/linux_gate.py", *args], status="ORIGINAL_PYTEST_DIAG_LAUNCHING", original_pytest_spec_network=False, launched="POSSIBLE_UNTIL_RECEIPT", gate_sha256=sha((FROZEN / "scripts/linux_gate.py").read_bytes()))
        r.write_json(OUT / "COMMAND.json", record)
        r.write_json(OUT / "RESULT.json", record)
        start = time.monotonic()
        code, run = r.run_receipted(FROZEN, LABEL, args, diagnostic=True, expected=before)
        record.update(launched=True, wall_seconds=time.monotonic() - start, receipt=run, receipt_path=str(receipt_path), exit=code)
        terminal = q.terminal_summary(FROZEN, argparse.Namespace(label=LABEL, target="x86"), run)
        require(terminal, "official terminal summary uncertain; preserve")
        summaries = list((FROZEN / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
        require(len(summaries) == 1, "one actual summary required")
        summary = json.loads(summaries[0].read_bytes())
        report = summary.get("steps", {}).get("pytest-B", {}).get("report", {})
        record.update(summary_path=str(summaries[0]), summary=summary, pytest_report=report, status="DIAG_GREEN" if code == 0 else "DIAG_RED_FIRST_RESULT")
        if code == 0:
            require(report.get("outcomes") == {"passed": 34} and report.get("deselected") == 0 and report.get("exit_status") == 0, "GREEN coverage is not exact 34; preserve uncertainty")
        after = r.ident(FROZEN)
        require(r.unchanged(before, after) and not after["status_porcelain"], "final source identity uncertain")
        require(run.get("state") == "TERMINAL" and run.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED", "receipt identity/terminal uncertain")
        for row in pins:
            require(sha((FROZEN / row["frozen_relative"]).read_bytes()) == row["sha256"], "frozen input changed during run")
        record.update(after=after, identity="PROVEN_CLEAN_AND_UNCHANGED", copied_inputs_held_after=True)
    except BaseException as error:
        code = 3
        record.update(status="PRESERVED_FIRST_REFUSAL_FAILURE_OR_UNCERTAINTY", error=type(error).__name__ + ": " + str(error))
        (OUT / "FIRST_ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    record["exit"] = code
    r.write_json(OUT / "RESULT.json", record)
    try:
        require(created, "no owned frozen source for archive")
        leaves = q.collected_logs(FROZEN / ".cache/linux-gate" / LABEL, "linux-gate")
        archive, pin = q.archive_logs(OUT, FROZEN, LABEL)
        with zipfile.ZipFile(archive) as saved:
            require(saved.testzip() is None and all(name in saved.namelist() for name in leaves), "actual Gate leaves missing or CRC failed")
            require(all(saved.read(name) == path.read_bytes() for name, path in leaves.items()), "actual Gate leaves differ")
            record["archive_members"] = len(saved.namelist())
        record.update(archive=str(archive), archive_sha256=pin, archive_all_member_bytes_verified=True, actual_gate_leaves=sorted(leaves))
        r.write_json(A / "ARCHIVE_PROOF.json", {key:record[key] for key in ("archive", "archive_sha256", "archive_members", "archive_all_member_bytes_verified", "actual_gate_leaves")})
        if terminal and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED" and record.get("copied_inputs_held_after") is True:
            q.cleanup(FROZEN, PARENT, C, before)
            require(not r.present(FROZEN), "owned cleanup absence unproven")
            record["worktree_removed"] = True
        else:
            code = 3
            record["cleanup"] = "PRESERVED_UNCERTAINTY"
    except BaseException as error:
        code = 3
        record["archive_cleanup_error"] = type(error).__name__ + ": " + str(error)
        (A / "ARCHIVE_CLEANUP_ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    record["exit"] = code
    r.write_json(A / "RESULT.json", record)
    print(json.dumps({key: record.get(key) for key in ("label", "status", "exit", "wall_seconds", "pytest_report", "archive", "archive_sha256", "identity", "worktree_removed", "error", "archive_cleanup_error")}, indent=2))
    return int(code)

if __name__ == "__main__":
    raise SystemExit(execute())
