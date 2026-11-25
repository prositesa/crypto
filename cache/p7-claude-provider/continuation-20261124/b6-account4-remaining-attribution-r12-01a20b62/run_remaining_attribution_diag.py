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
SOURCE = CANON / ".claude/worktrees/p7-account4-attrib-r12-01a20b62"
HEAD = "cbf38dad9aed3db846dd381f794e2e66c2aea611"
BASE = "545a809099f421c4051b9385b1c6bdb32b3a41ab"
LABEL = "DIAG-P7-ACCOUNT4-REMAIN-CBF38DA-B-20261125"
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


spec = importlib.util.spec_from_file_location(
    "p7_account_attribution_shared_qualify", CANON / "_wf/claude-85437152/qualify.py"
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
    == "4a4e8d2045f99d9c3329cccb6544f8ce1f89da9cdcdfa4dab546ca26e983c86a",
    "new test source changed after verified adoption",
)
require(
    sha((SOURCE / "tests/unit/brain/account_property_cost_probe.py").read_bytes())
    == "bdfb046b36d478891d6d1ac124d8c2358bbfdc6284f5e8023e078343c850d752",
    "observer source changed after reviewed adoption",
)
require(
    sha((SOURCE / "tests/unit/brain/test_admin.py").read_bytes())
    == "d7215a759f68583d887d41929e856047a6d4ffea64a9d51b2ad48b0c26c11390",
    "actual post-R10 fixture changed",
)
validator_source = (CANON / ".cache/p7-claude-provider/continuation-20261124/b6-account-properties-cost-attribution-r7b/validator/attribution_validation.py").read_bytes()
require(sha(validator_source) == "e32eda949bcd2e58de4fdabf1503c14bef4adc24da2412d10876f2fb4e7bbc54", "reviewed validator input changed")
context = json.loads((AREA / "ACTUAL_SOURCE_CONTEXT.json").read_bytes())
require(context["base"] == BASE, "current pinned source base mismatch")
jobs = running_jobs()
parent = (CANON / ".cache/integration/frozen").resolve()
frozen = parent / LABEL
output = AREA / LABEL
require(not r.present(output) and not r.present(frozen), "used label must be preserved")
output.mkdir(parents=True, exist_ok=False)
(output / "launcher.py").write_bytes(Path(__file__).read_bytes())
(output / "observer_validation.py").write_bytes(validator_source)
record: dict[str, Any] = {
    "format": "p7.account-property4.post-R10-remaining-attribution.v1",
    "label": LABEL,
    "source": str(SOURCE),
    "head": HEAD,
    "base": BASE,
    "source_observed": source_id,
    "source_context_sha256": sha((AREA / "ACTUAL_SOURCE_CONTEXT.json").read_bytes()),
    "validator_source_sha256": sha(validator_source),
    "validator_copied_input": str(output / "observer_validation.py"),
    "original_workflow_sha256": sha((CANON / "_wf/claude-85437152/qualify.py").read_bytes()),
    "original_receipt_tool_sha256": sha((CANON / "_wf/claude-85437152/run_with_receipt.py").read_bytes()),
    "frozen": str(frozen),
    "selectors": [SELECTOR],
    "target": "x86",
    "scope": "DIAGNOSTIC_NOT_QUALIFYING",
    "justification": "ONE Root-authorized remaining-cost observation on post-R9/R10 actual code because unprofiled source4a4 remains17.17s total/account11.04s and the about3s target is NOT_MET. Exact existing R7b native observer and strict reader are reused with no product/fixture/Hypothesis/deadline change. Direct subentries and product rows show current measured callers; no qualification, optimization, timing allocation or speed credit.",
    "jobs_at_read": jobs,
    "owner": "Codex /root/p7_composed_call_scenarios/p7_r4_status_admission; Root01a20b62; win-naji",
    "hypothesis_profile_override": False,
    "profiling_overhead": "NOT_ISOLATED; no speed credit",
    "startup_before_sessionstart_and_other_threads": "UNOBSERVED",
    "baseline_tested_head": "e93095af950579a0f75fae78c180adafaca7b8c4",
    "baseline_pytest_seconds": 17.17,
    "baseline_account_call_seconds": 11.04,
    "observer_valid": False,
    "never_merge": True,
    "original_property_custody": "exclusive Root P7",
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
        ["pytest", "--leg", "B", "--label", LABEL, "--", "-p", "tests.unit.brain.account_property_cost_probe", SELECTOR],
        diagnostic=True,
        expected=before,
    )
    record["receipted_wall_seconds"] = time.perf_counter() - started
    record["leg_launched"] = True
    record["original_pytest_exit"] = code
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
    observer_log = summaries[0].parent / "pytest-B.log"
    validation_spec = importlib.util.spec_from_file_location("p7_account_attribution_validation", output / "observer_validation.py")
    require(validation_spec is not None and validation_spec.loader is not None, "metadata reader unavailable")
    validator = importlib.util.module_from_spec(validation_spec)
    validation_spec.loader.exec_module(validator)
    observer_raw = observer_log.read_text(encoding="utf-8")
    observer = validator.validate_attribution_log(observer_raw)
    account_window = next(window for window in observer["observations"] if window["phase"] == "account-sequence")
    require(account_window["product_function_count"] > 0, "uninformative product-src account filter")
    require(account_window["product_top_self"] and account_window["product_top_cumulative"], "missing measured account product rows")
    require(any(row["total_calls"] > 0 and row["self_seconds"] > 0 for row in account_window["product_top_self"]), "account product self rows contain no positive measurement")
    require(any(row["total_calls"] > 0 and row["cumulative_seconds"] > 0 for row in account_window["product_top_cumulative"]), "account product cumulative rows contain no positive measurement")
    record["account_product_information"] = {
        "product_function_count": account_window["product_function_count"],
        "top_self_rows": len(account_window["product_top_self"]),
        "top_cumulative_rows": len(account_window["product_top_cumulative"]),
        "informative": True,
    }
    r.write_json(output / "observer.json", observer)
    record.update(
        observer_valid=True,
        observer_record=str(output / "observer.json"),
        observer_record_sha256=sha((output / "observer.json").read_bytes()),
        observer_log_sha256=sha(observer_log.read_bytes()),
        observer_windows=3,
        observer_max_function_rows=144,
        observer_max_direct_edges=144,
        observer_max_reachability_paths=72,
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
    if created and terminal and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED" and record.get("observer_valid") is True:
        q.cleanup(frozen, parent, SOURCE, before)
        require(not r.present(frozen), "owned freeze removal not proven")
        record["worktree_removed"] = True
    elif created:
        code = 3
except Exception as error:
    record["preservation_error"] = repr(error)
    code = 3
if code == 3:
    record["status"] = "OBSERVER_INVALID_OR_INFRA_PRESERVED"
record["exit"] = code
r.write_json(output / "result.json", record)
print(json.dumps({key: value for key, value in record.items() if key not in {"summary_body", "receipt_record"}}, indent=2))
raise SystemExit(code)
