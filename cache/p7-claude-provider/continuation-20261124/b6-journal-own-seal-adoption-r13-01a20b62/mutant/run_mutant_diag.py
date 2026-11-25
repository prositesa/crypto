"""One Root-authorized leased functional job through original frozen receipt APIs."""
from __future__ import annotations
import hashlib
import importlib.util
import json
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from typing import Any
CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).parent
SOURCE = CANON / ".claude/worktrees/p7-journal-append-r13-mutant-01a20b62"
HEAD = "0a38c2e84a6cb9d9fc137fe3dbd400a65c085482"
BASE = "bb06d5baadbdecaa69e264a61f4fdb14db1869fb"
LABEL = "DIAG-P7-JOURNAL-REPARSE-0A38C2E-B-20261125"
SELECTOR = "tests/unit/brain/test_journal_own_seal_cost_r13.py"
def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)
def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()
spec = importlib.util.spec_from_file_location("p7_r13_leased_shared_qualify", CANON / "_wf/claude-85437152/qualify.py")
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
require(context["actual_sha256"]["src/trader/agent/brain/journal.py"] == "6704a611f935c7028ae66167597acbe7aca4dde97f0cfad1b2da38c2dae59bd6", "exact leased product source is required")
workflow_paths = [CANON / "_wf/claude-85437152/qualify.py", CANON / "_wf/claude-85437152/run_with_receipt.py", CANON / "_wf/claude-85437152/validate_receipt.py"]
workflow_pins = {str(p): sha(p.read_bytes()) for p in workflow_paths if p.is_file()}
parent = (CANON / ".cache/integration/frozen").resolve()
frozen = parent / LABEL
output = AREA / LABEL
require(not r.present(output) and not r.present(frozen), "used label must be preserved")
output.mkdir(parents=True, exist_ok=False)
(output / "launcher.py").write_bytes(Path(__file__).read_bytes())
record: dict[str, Any] = {"format": "p7.journal-own-seal-cost-counterfactual.v1", "label": LABEL, "source": str(SOURCE), "head": HEAD, "base": BASE, "source_observed": source_id, "source_context_sha256": sha((AREA / "ACTUAL_SOURCE_CONTEXT.json").read_bytes()), "workflow_pins_before": workflow_pins, "frozen": str(frozen), "selectors": [SELECTOR], "target": "x86", "scope": "DIAGNOSTIC_NOT_QUALIFYING", "justification": "One Root-authorized biting counterfactual restoring ONLY original private own-seal parser assignment in NEVER-MERGE variant derived from actual AFTER bb06. Exact same tests/current e6da Gate/constructors/IO/profile/environment; real parser still forwarded first. Expected cost assertion3==1 only after native durable/close/recovery, separate external-corruption case unchanged; no auth fence, performance threshold or qualification claim.", "hypothesis_profile_override": False, "never_merge": True, "mutants_run": True, "status": "PREPARING", "leg_launched": False, "worktree_removed": False, "phase_accepted": False}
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
    record.update(before=before, status="ORIGINAL_COUNTERFACTUAL_X86_DIAG_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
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
