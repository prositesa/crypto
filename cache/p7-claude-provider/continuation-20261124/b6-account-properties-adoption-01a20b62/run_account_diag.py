"""One Root-authorized original x86 diagnostic with shared receipt custody."""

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
SOURCE = CANON / ".claude/worktrees/p7-account-properties-01a20b62"
HEAD = "6996b77cc8d85431f54ba188ca2b14fc4f027d2c"
BASE = "10c663588a10c8424535e22e306e227dd985e49e"
LABEL = "DIAG-P7-ACCOUNT4-6996B77-B-20261125"
SELECTOR = "tests/unit/brain/test_account_properties.py"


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
    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.restype = ctypes.c_void_p
    for path in (CANON / ".cache/integration/receipts").glob("*.json"):
        value = json.loads(path.read_bytes())
        if not isinstance(value, dict) or value.get("state") != "RUNNING":
            continue
        pid = value.get("child_pid")
        alive: bool | None = None
        if isinstance(pid, int):
            handle = kernel.OpenProcess(0x1000, False, pid)
            if handle:
                status = ctypes.c_ulong()
                measured = kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(status))
                kernel.CloseHandle(ctypes.c_void_p(handle))
                alive = status.value == 259 if measured else None
            else:
                alive = False
        command = value.get("command") or []
        selectors = command[command.index("--") + 1 :] if "--" in command else []
        overlap = [
            item
            for item in selectors
            if item.split("::")[0] in {"tests", "tests/unit", "tests/unit/brain", SELECTOR}
        ]
        jobs.append(
            {
                "label": value.get("label"),
                "receipt": str(path),
                "child_pid": pid,
                "child_alive": alive,
                "selectors": selectors,
                "overlap": overlap,
            }
        )
        require(alive is False or (alive is True and not overlap), "actual overlapping/uncertain job")
    return {"docker_running": docker.stdout.splitlines(), "RUNNING_receipts": jobs}


spec = importlib.util.spec_from_file_location(
    "p7_account_shared_qualify", CANON / "_wf/claude-85437152/qualify.py"
)
require(spec is not None and spec.loader is not None, "original shared workflow unavailable")
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
r = q.receipt
source_id = r.ident(SOURCE)
require(source_id["head"] == HEAD and not source_id["status_porcelain"], "source not exact clean head")
require(q.common_dir(SOURCE) == q.common_dir(CANON), "noncanonical source")
require(
    sha((SOURCE / SELECTOR).read_bytes())
    == "64b487e0dbd976c266d4edbaf83a5b2d538fcbc99f5b1bea3f2a3565ae7596fd",
    "new test source changed after verified adoption",
)
context = json.loads((AREA / "ACTUAL_SOURCE_CONTEXT.json").read_bytes())
require(context["base"] == BASE, "current P6 context mismatch")
jobs = running_jobs()
parent = (CANON / ".cache/integration/frozen").resolve()
frozen = parent / LABEL
output = AREA / LABEL
require(not r.present(output) and not r.present(frozen), "used label must be preserved")
output.mkdir(parents=True, exist_ok=False)
(output / "launcher.py").write_bytes(Path(__file__).read_bytes())
record: dict[str, Any] = {
    "format": "p7.account-property4.actual-diagnostic.v1",
    "label": LABEL,
    "source": str(SOURCE),
    "head": HEAD,
    "base": BASE,
    "source_observed": source_id,
    "source_context_sha256": sha((AREA / "ACTUAL_SOURCE_CONTEXT.json").read_bytes()),
    "original_workflow_sha256": sha((CANON / "_wf/claude-85437152/qualify.py").read_bytes()),
    "original_receipt_tool_sha256": sha((CANON / "_wf/claude-85437152/run_with_receipt.py").read_bytes()),
    "frozen": str(frozen),
    "selectors": [SELECTOR],
    "target": "x86",
    "scope": "DIAGNOSTIC_NOT_QUALIFYING",
    "justification": "New original B6 property file4 absent in current10c; first actual execution after test-only adoption; all17 direct consumer files/36 anchors held. No prior GREEN covers this new test.",
    "jobs_at_read": jobs,
    "owner": "Codex /root/p7_composed_call_scenarios; Root01a20b62; win-naji",
    "hypothesis_profile_override": False,
    "mutants_run": False,
    "status": "PREPARING",
    "leg_launched": False,
    "worktree_removed": False,
    "phase_accepted": False,
}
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
    record.update(before=before, status="ORIGINAL_X86_DIAG_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
    r.write_json(output / "source.json", record)
    started = time.perf_counter()
    code, run = r.run_receipted(
        frozen,
        LABEL,
        ["pytest", "--leg", "B", "--label", LABEL, "--", SELECTOR],
        diagnostic=True,
        expected=before,
    )
    record["receipted_wall_seconds"] = time.perf_counter() - started
    record["leg_launched"] = True
    terminal = q.terminal_summary(frozen, SimpleNamespace(label=LABEL, target="x86"), run)
    require(terminal, "original tool cannot prove terminal summary; retain freeze")
    summaries = list((frozen / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
    require(len(summaries) == 1, "exactly one official summary required")
    record.update(
        summary=str(summaries[0]),
        summary_body=json.loads(summaries[0].read_bytes()),
        receipt=str(CANON / ".cache/integration/receipts" / (LABEL + ".json")),
        receipt_record=run,
        status="DIAG_GREEN" if code == 0 else "DIAG_RED",
    )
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
if code == 3:
    record["status"] = "INFRA_PRESERVED_UNCERTAINTY"
record["exit"] = code
r.write_json(output / "result.json", record)
print(json.dumps({key: value for key, value in record.items() if key not in {"summary_body", "receipt_record"}}, indent=2))
raise SystemExit(code)
