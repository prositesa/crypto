"""Compose official workflow APIs for one component-only native55 run.

Default is plan-only. --execute requires current exact-head x86 qualification
evidence first. No product imports/tests run on Windows: linux_gate is loaded
only as the explicitly allowed official RouterLink load-observer tool.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import sys
import traceback
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/p7-claude-provider/continuation-20261124/native55-execution/81dd"
HEAD = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
BASE = "6680ffb9fb9031a2554e5178874b230a86728fbf"
X86_B_LABEL = "P7-NATIVE55-81DD-B-20261124"
X86_A_LABEL = "P7-NATIVE55-81DD-A-20261124"
SOURCE = CANON / ".cache/integration/p7-native55-source-81dd-20261124"
QUALIFY = CANON / "_wf/claude-85437152/qualify.py"
REVIEW = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-target-adoption-v1/independent-review.json"
WHEELS = CANON / ".cache/p7-claude-provider/continuation-20261117/native-control/wheels"
PLACEMENT_RECEIPT = CANON / ".cache/p7-claude-provider/continuation-20261124/native55-fixed-wheel-placement.json"
SOURCE_REPAIR_HEAD: str | None = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"  # Actual adopted repair, current integrated SOURCE_CLOSED_0.
REASON = "Actual aarch64 Root UID, native installer physical ownership/cancellation and protected courier; component diagnostic only."


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def load_tool(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "official workflow tool unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def x86_evidence(q: ModuleType, b_path: Path, a_path: Path | None) -> dict:
    b = read_json(b_path)
    require(b.get("status") == "GREEN" and b.get("leg") == "B", "exact-head x86 selected B is not GREEN")
    require(b.get("target") == "x86" and b.get("head") == HEAD, "x86 B source or target differs")
    require(b.get("base") == BASE and b.get("label") == X86_B_LABEL, "x86 B exact prerequisite binding differs")
    require(b.get("exit") == 0 and b.get("gate_exit") == 0, "x86 B terminal exit is not GREEN")
    require(b.get("before", {}).get("head") == HEAD and b.get("after", {}).get("head") == HEAD, "x86 B actual before/after head differs")
    require(b.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED" and b.get("worktree_removed") is True, "x86 B identity/terminal cleanup unproven")
    archive = Path(b["archive"])
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == b["archive_sha256"], "x86 B archive mismatch")
    with zipfile.ZipFile(archive) as saved:
        pre = saved.read("workflow/pregate.stdout.txt").decode("utf-8")
    require(any(line.startswith("PREGATE GREEN ") for line in pre.splitlines()), "full pre-gate is not GREEN")
    require(b.get("required") == q.receipt.selected_scope(pre, "B"), "x86 B scope differs from official selection")
    a_required = q.receipt.selected_scope(pre, "A")
    result = {"B": {"result": str(b_path), "sha256": hashlib.sha256(b_path.read_bytes()).hexdigest(), "label": b["label"], "base": b["base"]}, "A_required": a_required}
    if not a_required:
        result["A"] = {"status": "NOT_REQUIRED_BY_OFFICIAL_PREGATE"}
    else:
        require(a_path is not None, "official pre-gate requires x86 A; supply its GREEN result")
        a = read_json(a_path)
        require(a.get("status") == "GREEN" and a.get("leg") == "A", "required x86 selected A is not GREEN")
        require(a.get("target") == "x86" and a.get("head") == HEAD and a.get("base") == b.get("base"), "x86 A source/target/base differs")
        require(a.get("label") == X86_A_LABEL, "x86 A exact prerequisite label differs")
        require(a.get("exit") == 0 and a.get("gate_exit") == 0, "x86 A terminal exit is not GREEN")
        require(a.get("before", {}).get("head") == HEAD and a.get("after", {}).get("head") == HEAD, "x86 A actual before/after head differs")
        require(a.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED" and a.get("worktree_removed") is True, "x86 A identity/terminal cleanup unproven")
        require(a.get("required") == a_required, "x86 A scope differs from official selection")
        require(hashlib.sha256(Path(a["archive"]).read_bytes()).hexdigest() == a["archive_sha256"], "x86 A archive mismatch")
        result["A"] = {"result": str(a_path), "sha256": hashlib.sha256(a_path.read_bytes()).hexdigest(), "label": a["label"]}
    return result


def prepared_payload_inputs(q: ModuleType) -> dict:
    """Preparation records only; actual wheel reads belong to the official courier."""
    raw = q.receipt.git(CANON, "show", HEAD + ":scripts/linux_cli_install_control.py").stdout
    tree = ast.parse(raw)
    pins = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "WHEELS" for t in n.targets))
    placement = read_json(PLACEMENT_RECEIPT)
    return {
        "status": "PREPARED_INPUTS_NOT_LIVE_VALIDATED",
        "wheel_directory": str(WHEELS),
        "expected_pins": [{"name": name, "sha256": pin} for name, pin in pins.items()],
        "placement_receipt": str(PLACEMENT_RECEIPT),
        "placement_receipt_sha256": hashlib.sha256(PLACEMENT_RECEIPT.read_bytes()).hexdigest(),
        "placement_status": placement.get("status"),
        "actual_wheel_files_read": 0,
        "live_wheel_validation_claimed": False,
        "actual_validation_owner": "official linux_gate courier -> linux_cli_install_control.fresh_artifacts",
    }


def load_observation(gate: ModuleType, output: Path, phase: str) -> dict:
    link = gate.RouterLink.default("test2")
    command = "cat /proc/loadavg /proc/meminfo"
    started = datetime.now(timezone.utc).isoformat()
    code, text = link.remote(command, cwd=output, timeout_s=15)
    ended = datetime.now(timezone.utc).isoformat()
    lines = text.splitlines()
    memory_kib = {}
    for line in lines[1:]:
        name, _separator, raw_value = line.partition(":")
        fields = raw_value.split()
        if name in {"MemTotal", "MemAvailable", "MemFree"}:
            if len(fields) == 2 and fields[0].isdigit() and fields[1] == "kB":
                memory_kib[name] = int(fields[0])
    value = {
        "kind": "OUTSIDE_PRODUCT_HORIZON_TARGET_LOAD_AND_MEMORY",
        "phase": phase,
        "started_utc": started,
        "ended_utc": ended,
        "target": gate.target_record(link.target),
        "command": command,
        "timeout_s": 15,
        "exit": code,
        "stdout": text,
        "loadavg_line": lines[0] if lines else None,
        "memory_source": "/proc/meminfo",
        "memory_kib": memory_kib,
        "memory_scope": "Public kernel proc memory metadata; no cgroup limit claim",
        "causal_performance_comparison": False,
    }
    (output / f"target-load-memory-{phase}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    require(code == 0, "bounded read-only load/memory observation failed")
    return value


def component_terminal(summary: dict, label: str, run: dict) -> bool:
    report = summary.get("root_control", {})
    return (
        run.get("state") == "TERMINAL"
        and run.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        and summary.get("complete") is True
        and summary.get("namespace_removed") is True
        and summary.get("pytest_leg_accepted") is False
        and summary.get("phase_accepted") is False
        and summary.get("target", {}).get("name") == "test2"
        and report.get("source_head") == HEAD
        and summary.get("verdict") in {"GREEN", "RED"}
        and bool(run.get("result_lines"))
        and run["result_lines"][-1].startswith(summary["verdict"] + " " + label + ":")
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("--x86-b-result", type=Path)
    parser.add_argument("--x86-a-result", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    q = load_tool(QUALIFY, "p7_native55_official_qualify")
    r = q.receipt
    r.valid_label(args.label)
    command = ["router-pytest", "--leg", "B", "--root-control", "cli-installed", "--target", "test2", "--label", args.label]
    if not args.execute:
        print(json.dumps({"status": "PLAN_ONLY_NO_JOB", "head": HEAD, "source": str(SOURCE), "command": ["C:/Python314/python.exe", "-I", "scripts/linux_gate.py", *command], "receipt_mode": "DIAGNOSTIC_NOT_QUALIFYING", "router_reason": REASON, "needs": "GREEN exact-head selected B and required file-I/O A; --execute is explicit launch", "target_mapping": {"P5": "test3", "P6": "test", "P7": "test2"}}, indent=2))
        return 0
    require(SOURCE_REPAIR_HEAD is not None and HEAD == SOURCE_REPAIR_HEAD, "SOURCE_FIX_BINDING_PENDING: bind the actual adopted selected-target repair and its exact current review first")
    require(args.x86_b_result is not None, "x86 GREEN result required before native preparation")
    pre = x86_evidence(q, args.x86_b_result, args.x86_a_result)
    review = read_json(REVIEW)
    require(review.get("status") == "SOURCE_CLOSED_0" and review.get("scope", {}).get("reviewed_head") == HEAD, "existing closed source review differs")
    source = SOURCE.resolve(strict=True)
    source_id = r.ident(source)
    require(source_id["head"] == HEAD and source_id["detached"] and not source_id["status_porcelain"], "source is not exact clean detached current repair")
    require(q.common_dir(source) == q.common_dir(CANON), "source is not canonical repository")
    payload_inputs = prepared_payload_inputs(q)
    output = AREA / args.label
    output.mkdir(exist_ok=False)
    parent = (CANON / ".cache/integration/frozen").resolve()
    frozen = parent / args.label
    require(not r.present(frozen), "frozen label already exists; preserve it")
    require(not r.present(CANON / ".cache/linux-gate" / args.label), "official router log label already exists; preserve it")
    record = {"format": "p7.native55-component-orchestration.v1", "head": HEAD, "source": str(source), "frozen": str(frozen), "label": args.label, "target": "test2", "scope": "DIAGNOSTIC_NOT_QUALIFYING", "router_reason": REASON, "pytest_leg_accepted": False, "phase_accepted": False, "x86_prerequisites": pre, "payload_inputs": payload_inputs, "status": "PREPARING", "leg_launched": False, "worktree_removed": False}
    r.write_json(output / "source.json", record)
    created = terminal = False
    before = None
    run = {}
    code = 3
    try:
        parent.mkdir(parents=True, exist_ok=True)
        r.git(CANON, "worktree", "add", "--detach", str(frozen), HEAD)
        created = True
        before = r.ident(frozen)
        require(before["head"] == HEAD and before["detached"] and not before["status_porcelain"], "frozen identity differs")
        record["before"] = before
        # Only the official runner tool is imported for its permitted fixed read observer.
        gate = load_tool(frozen / "scripts/linux_gate.py", "p7_native55_official_load_observer")
        record["load_before"] = load_observation(gate, output, "before")
        record["status"], record["leg_launched"] = "NATIVE_COMPONENT_RUNNING", "POSSIBLE_UNTIL_RECEIPT"
        r.write_json(output / "source.json", record)
        primary = None
        try:
            code, run = r.run_receipted(frozen, args.label, command, diagnostic=True, expected=before)
            record["leg_launched"] = True
        except BaseException as error:
            primary = error
        try:
            record["load_after"] = load_observation(gate, output, "after")
        except BaseException as error:
            if primary is None:
                primary = error
            else:
                primary.add_note("secondary after-load observation: " + type(error).__name__ + ": " + str(error))
        if primary is not None:
            raise primary
        summaries = list((CANON / ".cache/linux-gate" / args.label).glob("run-*/summary.json"))
        require(len(summaries) == 1, "expected exactly one official component summary")
        summary = read_json(summaries[0])
        terminal = component_terminal(summary, args.label, run)
        require(terminal, "native terminality/source/owned namespace retirement is unproven; preserve")
        record.update(summary=str(summaries[0]), qualification=summary.get("qualification"), status="COMPONENT_GREEN" if code == 0 else "COMPONENT_RED", gate_exit=run["exit"], receipt=str(CANON / ".cache/integration/receipts" / (args.label + ".json")))
    except r.ReceiptRefusedError as error:
        record.update(status="REFUSED", error=str(error))
        code = 2
    except BaseException as error:
        record.update(status="PRESERVED_UNCERTAINTY", error=type(error).__name__ + ": " + str(error))
        (output / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        code = 3
    if created:
        try:
            record["after"] = r.ident(frozen)
            record["identity"] = "PROVEN_CLEAN_AND_UNCHANGED" if before is not None and r.unchanged(before, record["after"]) and not record["after"]["status_porcelain"] else "IDENTITY_UNPROVEN"
        except Exception as error:
            record["identity_error"] = str(error)
    r.write_json(output / "source.json", record)
    try:
        # The original courier emits canonical logs, not frozen-local logs. Pass the
        # actual canonical log owner to the unchanged official archive API.
        archive, digest = q.archive_logs(output, CANON, args.label)
        record.update(archive=str(archive), archive_sha256=digest)
        if created and terminal and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED":
            q.cleanup(frozen, parent, source, before)
            record["worktree_removed"] = True
    except Exception as error:
        record.update(preservation_error=type(error).__name__ + ": " + str(error))
        code = 3
    record["exit"] = code
    r.write_json(output / "result.json", record)
    print(json.dumps(record, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
