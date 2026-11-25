"""One authorized never-merge original x86 cost observation; strict metadata custody."""

from __future__ import annotations

import ctypes
import hashlib
import importlib.util
import json
import subprocess
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from typing import Any

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent
SOURCE = CANON / ".claude/worktrees/p7-journal-ownseal-r13-01a20b62"
HEAD = "5ae7a1f329052b84390aa9d78cba813cc07721e7"
BASE = "545a809099f421c4051b9385b1c6bdb32b3a41ab"
LABEL = "DIAG-P7-JOURNAL-OWNSEAL-5AE7A1F-B-20261125"
SELECTOR = "tests/unit/brain/test_journal_own_seal_cost_r13.py"


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def running_jobs() -> dict[str, Any]:
    docker = subprocess.run(
        ["docker", "ps", "--format", "{{.ID}} {{.Names}}"],
        capture_output=True,
        text=True,
        check=True,
    )
    jobs = []
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    for path in (CANON / ".cache/integration/receipts").glob("*.json"):
        value = json.loads(path.read_bytes())
        if not isinstance(value, dict) or value.get("state") != "RUNNING":
            continue
        pid = value.get("child_pid")
        alive: bool | None = None
        read_error: int | None = None
        if isinstance(pid, int):
            handle = kernel.OpenProcess(0x1000, False, pid)
            if handle:
                status = ctypes.c_ulong()
                measured = kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(status))
                kernel.CloseHandle(ctypes.c_void_p(handle))
                alive = status.value == 259 if measured else None
            else:
                read_error = ctypes.get_last_error()
                alive = False if read_error == 87 else None
        command = value.get("command") or []
        selectors = command[command.index("--") + 1 :] if "--" in command else []
        overlap = [
            item
            for item in selectors
            if SELECTOR == item.split("::")[0].rstrip("/")
            or SELECTOR.startswith(item.split("::")[0].rstrip("/") + "/")
        ]
        if not selectors and any(token in command for token in ("pytest", "router-pytest")):
            overlap.append("implicit whole pytest scope")
        jobs.append(
            {
                "label": value.get("label"),
                "receipt": str(path),
                "child_pid": pid,
                "child_alive": alive,
                "read_error": read_error,
                "selectors": selectors,
                "overlap": overlap,
            }
        )
        require(alive is False or (alive is True and not overlap), "actual overlapping/uncertain job")
    return {"docker_running": docker.stdout.splitlines(), "RUNNING_receipts": jobs}


spec = importlib.util.spec_from_file_location("p7_r13_original_shared_qualify", CANON / "_wf/claude-85437152/qualify.py")
require(spec is not None and spec.loader is not None, "original shared workflow unavailable")
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
r = q.receipt
source_id = r.ident(SOURCE)
require(source_id["head"] == HEAD and not source_id["status_porcelain"], "source not exact clean head")
require(q.common_dir(SOURCE) == q.common_dir(CANON), "noncanonical source")
context = json.loads((AREA / "ACTUAL_SOURCE_CONTEXT.json").read_bytes())
require(context["head"] == HEAD and context["base"] == BASE, "pinned source context mismatch")
for path, pin in context["actual_sha256"].items():
    require(sha((SOURCE / path).read_bytes()) == pin, "actual source input changed")
require(context["actual_sha256"]["src/trader/agent/brain/journal.py"] == "6704a611f935c7028ae66167597acbe7aca4dde97f0cfad1b2da38c2dae59bd6", "old product source is required")
workflow_paths = [CANON / "_wf/claude-85437152/qualify.py", CANON / "_wf/claude-85437152/run_with_receipt.py", CANON / "_wf/claude-85437152/validate_receipt.py"]
workflow_pins = {str(p): sha(p.read_bytes()) for p in workflow_paths if p.is_file()}
jobs = running_jobs()
parent = (CANON / ".cache/integration/frozen").resolve()
frozen = parent / LABEL
output = AREA / LABEL
require(not r.present(output) and not r.present(frozen), "used label must be preserved")
output.mkdir(parents=True, exist_ok=False)
(output / "launcher.py").write_bytes(Path(__file__).read_bytes())
record: dict[str, Any] = {"format": "p7.journal-own-seal-cost-old-source.v1", "label": LABEL, "source": str(SOURCE), "head": HEAD, "base": BASE, "source_observed": source_id, "source_context_sha256": sha((AREA / "ACTUAL_SOURCE_CONTEXT.json").read_bytes()), "workflow_pins_before": workflow_pins, "frozen": str(frozen), "selectors": [SELECTOR], "target": "x86", "scope": "DIAGNOSTIC_NOT_QUALIFYING", "justification": "One Root-authorized OLD-SOURCE native durable parser-cost control. Expected final first-append count RED3vs1 only after real write/close/checkpoint/recovery; separate genuine external persisted-byte corruption refusal. Product remains old, no production lease/adoption, fsync/Clock/IO/profile/deadline overrides, mutant or timing claim.", "jobs_at_read": jobs, "hypothesis_profile_override": False, "never_merge": True, "mutants_run": False, "status": "PREPARING", "leg_launched": False, "worktree_removed": False, "phase_accepted": False}
r.write_json(output / "source.json", record)
created = terminal = False
before = None
code = 3
run: dict[str, Any] = {}
try:
    parent.mkdir(parents=True, exist_ok=True)
    r.git(CANON, "worktree", "add", "--detach", str(frozen), HEAD)
    created = True
    before = r.ident(frozen)
    require(before["head"] == HEAD and before["detached"] and not before["status_porcelain"], "freeze not exact clean detached head")
    record.update(before=before, status="ORIGINAL_OLD_X86_DIAG_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
    r.write_json(output / "source.json", record)
    started = time.perf_counter()
    code, run = r.run_receipted(frozen, LABEL, ["pytest", "--leg", "B", "--label", LABEL, "--", SELECTOR], diagnostic=True, expected=before)
    record["receipted_wall_seconds"] = time.perf_counter() - started
    record["leg_launched"] = True
    record["original_pytest_exit"] = code
    terminal = q.terminal_summary(frozen, SimpleNamespace(label=LABEL, target="x86"), run)
    require(terminal, "original tool cannot prove terminal summary; retain freeze")
    summaries = list((frozen / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
    require(len(summaries) == 1, "exactly one official summary required")
    record.update(summary=str(summaries[0]), summary_body=json.loads(summaries[0].read_bytes()), receipt=str(CANON / ".cache/integration/receipts" / (LABEL + ".json")), receipt_record=run, status="DIAG_GREEN" if code == 0 else "DIAG_RED")
except BaseException as error:
    record.update(status="PRESERVED_FIRST_REFUSAL_OR_UNCERTAINTY", error=type(error).__name__ + ": " + str(error))
    (output / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    code = 3
if created:
    try:
        record["after"] = r.ident(frozen)
        proven = before is not None and r.unchanged(before, record["after"]) and not record["after"]["status_porcelain"]
        record["identity"] = "PROVEN_CLEAN_AND_UNCHANGED" if proven else "IDENTITY_UNPROVEN"
        if not proven:
            code = 3
    except Exception as error:
        record["identity_error"] = repr(error)
        code = 3
record["workflow_pins_after"] = {p: sha(Path(p).read_bytes()) for p in workflow_pins}
if workflow_pins != record["workflow_pins_after"]:
    record["workflow_changed"] = True
    code = 3
r.write_json(output / "source.json", record)
try:
    archive, pin = q.archive_logs(output, frozen, LABEL)
    record.update(archive=str(archive), archive_sha256=pin)
    if created and terminal and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED":
        q.cleanup(frozen, parent, SOURCE, before)
        require(not r.present(frozen), "owned freeze removal not proven")
        record["worktree_removed"] = True
    elif created:
        code = 3
except Exception as error:
    record["preservation_error"] = repr(error)
    code = 3
record["exit"] = code
r.write_json(output / "result.json", record)
print(json.dumps({key: value for key, value in record.items() if key not in {"summary_body", "receipt_record"}}, indent=2))
raise SystemExit(code)
