"""One authorized original loopback DIAG via shared freeze/receipt/archive/cleanup APIs."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace
from typing import Any

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent
HEAD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
OLD = "e45dc55ee42bbe0cc7f895c64247dcbb7f705ce3"
SOURCE = CANON / ".claude/worktrees/p6-phase-join-01a20b61"
LABEL = "DIAG-P7-CLAUDE-CONFORMANCE-4C23-20261124"
SELECTORS = ("tests/unit/brain/test_fixture_conformance.py", "tests/unit/brain/test_prep_claude.py")
ROOT_LABEL = "P6-DEFAULT-H3-4C23-B-20261124"


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def blob(head: str, path: str) -> bytes:
    return subprocess.run(["git", "show", head + ":" + path], cwd=CANON, capture_output=True, check=True).stdout


spec = importlib.util.spec_from_file_location("p7_original_conformance_qualify", CANON / "_wf/claude-85437152/qualify.py")
if spec is None or spec.loader is None:
    raise RuntimeError("original shared qualifier unavailable")
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
r = q.receipt
source_id = r.ident(SOURCE)
require(source_id["head"] == HEAD and not source_id["status_porcelain"], "actual source is not exact clean4c23")
require(q.common_dir(SOURCE) == q.common_dir(CANON), "noncanonical source")
root_area = CANON / ".cache/integration/qualifications" / ROOT_LABEL
pre_path = root_area / "pregate.stdout.txt"
pre_raw = pre_path.read_bytes()
root_scope = r.selected_scope(pre_raw.decode("utf-8"), "B")
require(not any(file == path or file.startswith(path + "/") for file in SELECTORS for path in root_scope), "overlaps actual running Root B17 scope")
previous_path = AREA / "DIAG-P7-CORE-RUNNER-4C23-20261124/result.json"
previous = json.loads(previous_path.read_bytes())
require(previous["exit"] == 0 and previous["worktree_removed"] is True and not r.present(Path(previous["frozen"])), "first owned diagnostic is not terminal/cleaned")
root_receipt_path = CANON / ".cache/integration/receipts" / (ROOT_LABEL + ".json")
root_receipt = json.loads(root_receipt_path.read_bytes())
changes = []
for path in ("src/trader_domain/market_models.py", "src/trader_domain/venues.py", "src/trader_safebox/gate/peers.py"):
    old, current = blob(OLD, path), blob(HEAD, path)
    if old != current:
        changes.append({"path": path, "old_sha256": sha(old), "current_sha256": sha(current)})
require(bool(changes), "no changed/uncertain corpus/prep closure input justifies a rerun")
output = AREA / LABEL
parent = (CANON / ".cache/integration/frozen").resolve()
frozen = parent / LABEL
require(not r.present(output) and not r.present(frozen), "preserve existing label/output")
output.mkdir(parents=True, exist_ok=False)
record: dict[str, Any] = {"format": "p7.current-provider-one-loopback-diagnostic.v1", "label": LABEL, "head": HEAD, "compared_GREEN_head": OLD, "source": str(SOURCE), "source_observed": source_id, "frozen": str(frozen), "selectors": list(SELECTORS), "target": "x86", "scope": "DIAGNOSTIC_NOT_QUALIFYING", "justification": "Actual later E45 GREEN covered these unchanged original files, but reachable market_models/venues/peers inputs changed. No current exact-source eligible GREEN covers these selected files. Required corpus provenance and fabricated prep metadata only; no vendor/account/credential/raw capture access.", "changed_actual_inputs": changes, "Root_B17_nonoverlap": {"label": ROOT_LABEL, "pregate": str(pre_path), "pregate_sha256": sha(pre_raw), "scope": root_scope, "receipt_state_at_read": root_receipt["state"], "selected_file_overlap": False}, "owner": "/root/p7_external_disposition authorized by Root; win-naji", "status": "PREPARING", "leg_launched": False, "worktree_removed": False, "pytest_leg_accepted": False, "phase_accepted": False, "source_fixes": False}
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
    require(before["head"] == HEAD and before["detached"] and not before["status_porcelain"], "frozen source not exact clean detached")
    record.update(before=before, status="ORIGINAL_LINUX_DIAG_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
    r.write_json(output / "source.json", record)
    code, run = r.run_receipted(frozen, LABEL, ["pytest", "--leg", "B", "--label", LABEL, "--", *SELECTORS], diagnostic=True, expected=before)
    record["leg_launched"] = True
    terminal = q.terminal_summary(frozen, SimpleNamespace(label=LABEL, target="x86"), run)
    require(terminal, "original workflow cannot prove terminal summary; retain source")
    summaries = list((frozen / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
    require(len(summaries) == 1, "one official x86 summary required")
    record.update(summary=str(summaries[0]), summary_body=json.loads(summaries[0].read_bytes()), status="DIAG_GREEN" if code == 0 else "DIAG_RED", receipt=str(CANON / ".cache/integration/receipts" / (LABEL + ".json")), receipt_record=run)
except BaseException as error:
    record.update(status="PRESERVED_FIRST_REFUSAL_OR_UNCERTAINTY", error=type(error).__name__ + ": " + str(error))
    (output / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
    code = 3
if created:
    try:
        record["after"] = r.ident(frozen)
        record["identity"] = "PROVEN_CLEAN_AND_UNCHANGED" if before is not None and r.unchanged(before, record["after"]) and not record["after"]["status_porcelain"] else "IDENTITY_UNPROVEN"
    except Exception as error:
        record["identity_error"] = repr(error)
r.write_json(output / "source.json", record)
try:
    archive, pin = q.archive_logs(output, frozen, LABEL)
    record.update(archive=str(archive), archive_sha256=pin)
    if created and terminal and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED":
        q.cleanup(frozen, parent, SOURCE, before)
        record["worktree_removed"] = True
except Exception as error:
    record["preservation_error"] = repr(error)
    code = 3
record["exit"] = code
r.write_json(output / "result.json", record)
print(json.dumps({key: value for key, value in record.items() if key not in {"summary_body", "receipt_record"}}, indent=2))
raise SystemExit(code)
