"""One official approved-vendor component; default PLANONLY and no product imports.

--execute additionally needs the actual Root-supplied exact-head source review
and official x86 B/required A delivery. No credential/sign-in/provider execution.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
import traceback
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from types import ModuleType

    from trader_domain.clock import Clock

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).resolve().parent
QUALIFY = CANON / "_wf/claude-85437152/qualify.py"
APPROVED_CASE = "brain-cli-approved-installed"
SYNTHETIC_CASE = "brain-cli-installed"
CASES = (APPROVED_CASE, SYNTHETIC_CASE)
OBSERVED_HEAD = "84e3b971d5864ccd61c4b4152a40ae9f27331a75"
CONTRACT_PINS = {
    "scripts/linux_gate.py": "56083f3f1a41b3f40922ef6034984ab0e27e974cc28c747f67b3c3e89e73bec3",
    "scripts/linux_si9_root_control.py": (
        "afcaaae1d9bb9da620464ce581d4713ccf679f8ca125c0686ad36539b5c032f7"
    ),
}
E0_HEAD = "e0c10669109c7e1dc6a8dc187b2ff7910f46bac0"
E0_LABEL = "DIAG-P7-NATIVE55-E0C1-TEST2-20261124"
E0_AREA = (
    CANON
    / ".cache/p7-claude-provider/continuation-20261124/native55-execution"
    / "e0c1-prepared-20261124"
    / E0_LABEL
)
E0_RESULT_SHA = "aab277f87fddc10086373c66b663d31ff327bd92acfa511b5dd60e36b7ea38a9"
E0_INSPECTION_SHA = "fa264dcca00d80d30aebb75e888ff77fbc315cad1c9d99e667fe679fb5c098f3"
E0_ARCHIVE_SHA = "ffd1874660c6446d514a84ea4f41af3206996652ed30deb5b80a8d0f829bd9c8"
VENDOR_NAME = "claude-cli-2.1.292-approved.tar.gz"
VENDOR_BYTES = 110_318_926
VENDOR_SHA = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
REASON = (
    "Actual approved aarch64 vendor install/reconcile through original Root/IMAGE channel; "
    "namespace-only, no vendor ELF execution."
)
SYNTHETIC_REASON = "Original synthetic physical-channel component only; no approved-vendor proof."


def require(ok: bool, message: str) -> None:  # noqa: FBT001 -- Tool precondition.
    if not ok:
        raise RuntimeError(message)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    body = json.loads(path.read_bytes())
    require(type(body) is dict, "external record must be a JSON object: " + str(path))
    return cast("dict[str, Any]", body)


def text(body: dict[str, Any], key: str) -> str:
    value = body.get(key)
    require(type(value) is str and bool(value), "missing text field: " + key)
    return cast("str", value)


def pinned(spec: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    path, expected = Path(text(spec, "path")), text(spec, "sha256")
    require(re.fullmatch(r"[0-9a-f]{64}", expected) is not None, "full artifact digest required")
    require(digest(path) == expected, "external artifact bytes differ: " + str(path))
    return path, read_json(path)


def current_cohort_review(spec: dict[str, Any], head: str, tree: str) -> dict[str, Any]:
    """Read the actual integrated review SOURCE contract, never normalize approval.

    Schema source: reviewer artifact2861/5cc7e700. Its status is descriptive;
    actual SOURCE authority is its published contextual-review completion,
    regressions and verification-debt fields. Runtime/B/A acceptance is checked
    separately below. A changed producer/schema must be read before binding.
    """
    _, body = pinned(spec)
    require(
        body.get("reviewer") == "/root/p6_integrated_review"
        and type(body.get("review_identity")) is str
        and bool(body["review_identity"]),
        "UNBOUND: actual integrated current review producer identity is unavailable",
    )
    # These are original producer fields, not a DCD codec or a new status permit.
    text(body, "status")
    text(body, "scope")
    require(body.get("head") == head and body.get("tree") == tree, "review HEAD/tree differs")
    compare_base = text(body, "source_compare_base")
    require(re.fullmatch(r"[0-9a-f]{40}", compare_base) is not None, "review comparison base")
    drift_raw = body.get("no_drift_evidence")
    require(type(drift_raw) is dict, "actual current no-drift evidence missing")
    drift = cast("dict[str, Any]", drift_raw)
    require(
        drift.get("head") == head
        and drift.get("tree") == tree
        and drift.get("base") == compare_base
        and drift.get("status_clean") is True,
        "actual current no-drift HEAD/tree/clean evidence differs",
    )
    proofs, source_rows = drift.get("proof_sha256"), drift.get("source_test_paths_exact")
    require(
        type(proofs) is dict and bool(proofs) and type(source_rows) is dict and bool(source_rows),
        "actual contextual provenance/source rows missing",
    )
    for raw_rows in (proofs, source_rows):
        rows = cast("dict[str, Any]", raw_rows)
        require(
            all(
                type(name) is str
                and bool(name)
                and type(value) is str
                and re.fullmatch(r"[0-9a-f]{64}", value) is not None
                for name, value in rows.items()
            ),
            "actual contextual provenance/source digest rows differ",
        )
    reused = body.get("reused_component_reviews")
    require(type(reused) is list and bool(reused), "actual component review provenance missing")
    for row in cast("list[Any]", reused):
        require(type(row) is dict, "actual component review row differs")
        text(row, "scope")
        text(row, "path")
        require(
            type(row.get("sha256")) is str
            and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is not None
            and row.get("unchanged_component_review_reused") is True,
            "actual unchanged component review provenance differs; read changed contract",
        )
    acceptance_raw = body.get("acceptance")
    require(type(acceptance_raw) is dict, "actual review SOURCE acceptance fields missing")
    acceptance = cast("dict[str, Any]", acceptance_raw)
    require(
        type(acceptance.get("contextual_changed_input_review_complete")) is bool,
        "actual contextual SOURCE review completion field missing",
    )
    require(
        type(body.get("new_contextual_production_regressions")) is list
        and type(body.get("open_verification_debts")) is list,
        "actual review regression/debt fields missing",
    )
    for row in body["open_verification_debts"]:
        require(type(row) is dict, "actual review verification debt row differs")
        text(row, "id")
    # Return the original owner record; no synthesized APPROVED/CLOSED/grant body.
    return body


def load_tool(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("official tool unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def native55_prerequisite() -> dict[str, Any]:
    """The actual terminal result, receipt and parent-inspected archive; no permit bool."""
    result_path, inspection_path = (
        E0_AREA / "result.json",
        E0_AREA / "PARENT_COMPONENT_INSPECTION.json",
    )
    require(digest(result_path) == E0_RESULT_SHA, "actual E0C1 terminal result changed")
    require(digest(inspection_path) == E0_INSPECTION_SHA, "actual parent E0C1 inspection changed")
    result = read_json(result_path)
    require(
        result.get("head") == E0_HEAD
        and result.get("label") == E0_LABEL
        and result.get("status") == "COMPONENT_GREEN"
        and result.get("exit") == 0
        and result.get("gate_exit") == 0
        and result.get("worktree_removed") is True
        and result.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED",
        "E0C1 terminal/archive/owned-cleanup prerequisite is not proven",
    )
    archive = Path(result["archive"])
    require(
        result.get("archive_sha256") == E0_ARCHIVE_SHA and digest(archive) == E0_ARCHIVE_SHA,
        "actual E0C1 archived bytes differ",
    )
    # The old E0C1 worktrees and live log leaves may be cleaned. The immutable
    # official archive owns these records; never require their old paths alive.
    with zipfile.ZipFile(archive) as saved:
        receipt = json.loads(saved.read("receipts/" + E0_LABEL + ".json"))
        summary_names = [name for name in saved.namelist() if name.endswith("/summary.json")]
        require(len(summary_names) == 1, "actual E0C1 archived summary ambiguous")
        summary = json.loads(saved.read(summary_names[0]))
    require(
        receipt.get("state") == "TERMINAL"
        and receipt.get("exit") == 0
        and receipt.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        and receipt.get("before", {}).get("head") == E0_HEAD
        and receipt.get("after", {}).get("head") == E0_HEAD,
        "actual E0C1 receipt is not terminal clean",
    )
    require(
        summary.get("complete") is True
        and summary.get("namespace_removed") is True
        and summary.get("verdict") == "GREEN"
        and summary.get("pytest_leg_accepted") is False
        and summary.get("phase_accepted") is False,
        "actual E0C1 namespace retirement unproven",
    )
    # Parent already performed archive CRC18 and exact report readback. Reuse it
    # at the pinned archive bytes; no duplicate CRC or old-worktree requirement.
    return {
        "result": str(result_path),
        "result_sha256": E0_RESULT_SHA,
        "parent_inspection_sha256": E0_INSPECTION_SHA,
        "archive": str(archive),
        "archive_sha256": E0_ARCHIVE_SHA,
        "scope": "original native55 component only; no phase acceptance",
    }


def x86_leg(q: ModuleType, spec: dict[str, Any], head: str, base: str, leg: str) -> dict[str, Any]:
    path, body = pinned(spec)
    require(
        body.get("status") == "GREEN"
        and body.get("leg") == leg
        and body.get("target") == "x86"
        and body.get("head") == head
        and body.get("base") == base
        and body.get("exit") == 0
        and body.get("gate_exit") == 0,
        "actual exact-head official x86 " + leg + " is not GREEN",
    )
    require(
        body.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        and body.get("worktree_removed") is True
        and body.get("before", {}).get("head") == head
        and body.get("after", {}).get("head") == head,
        "actual qualification source/cleanup unproven",
    )
    archive = Path(body["archive"])
    require(digest(archive) == body.get("archive_sha256"), "qualification archive differs")
    with zipfile.ZipFile(archive) as saved:
        pre = saved.read("workflow/pregate.stdout.txt").decode("utf-8")
        receipt_raw = saved.read("receipts/" + body["label"] + ".json")
    require(
        any(line.startswith("PREGATE GREEN ") for line in pre.splitlines()),
        "official full pre-gate is not GREEN",
    )
    require(
        body.get("required") == q.receipt.selected_scope(pre, leg),
        "qualification scope differs from original selector",
    )
    receipt = json.loads(receipt_raw)
    require(
        receipt.get("state") == "TERMINAL"
        and receipt.get("exit") == 0
        and receipt.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        and receipt.get("before", {}).get("head") == head
        and receipt.get("after", {}).get("head") == head,
        "qualification actual receipt differs",
    )
    return {
        "path": str(path),
        "sha256": spec["sha256"],
        "archive_sha256": body["archive_sha256"],
        "required": body["required"],
        "A_required": q.receipt.selected_scope(pre, "A"),
    }


def delivery(q: ModuleType, path: Path) -> tuple[Path, str, dict[str, Any]]:
    record = read_json(path)
    require(
        record.get("format") == "p7.approved-brain-cli-native-delivery.v1",
        "delivery format differs",
    )
    head, base = text(record, "head"), text(record, "base")
    require(
        all(re.fullmatch(r"[0-9a-f]{40}", value) for value in (head, base)),
        "full actual heads required",
    )
    source = Path(text(record, "source")).resolve(strict=True)
    require(q.common_dir(source) == q.common_dir(CANON), "source is outside canonical repository")
    source_id = q.receipt.ident(source)
    require(
        source_id["head"] == head and not source_id["status_porcelain"],
        "source not exact clean delivery",
    )
    for name, expected in CONTRACT_PINS.items():
        require(
            digest(source / name) == expected,
            "current closed-case contract changed; reprepare: " + name,
        )
    require(type(record.get("review")) is dict, "HELD: actual current SOURCE review required")
    review = current_cohort_review(record["review"], head, source_id["tree"])
    source_holds = []
    if review["acceptance"]["contextual_changed_input_review_complete"] is not True:
        source_holds.append("CONTEXTUAL_SOURCE_REVIEW_INCOMPLETE")
    if review["new_contextual_production_regressions"]:
        source_holds.append("CURRENT_CONTEXTUAL_PRODUCTION_REGRESSIONS")
    if review["open_verification_debts"]:
        source_holds.append(
            "CURRENT_REVIEW_VERIFICATION_DEBTS:"
            + ",".join(row["id"] for row in review["open_verification_debts"])
        )
    if type(record.get("x86_B")) is not dict:
        source_holds.append("MISSING_ACTUAL_CURRENT_GREEN_B_AND_REQUIRED_A_SELECTION")
    require(not source_holds, "HELD: " + "; ".join(source_holds))
    # The review's historical runtime/native/static flags are not test permits.
    # Official B/A must independently prove the actual same HEAD and selected scope.
    b = x86_leg(q, record["x86_B"], head, base, "B")
    a: dict[str, Any] = {"status": "NOT_REQUIRED_BY_OFFICIAL_SELECTOR"}
    if b["A_required"]:
        require(type(record.get("x86_A")) is dict, "official selector requires actual A")
        a = x86_leg(q, record["x86_A"], head, base, "A")
        require(a["required"] == b["A_required"], "actual required A scope differs")
    else:
        require(record.get("x86_A") is None, "A is not selected; do not invent an A run")
    return source, head, {"source": source_id, "review": record["review"], "B": b, "A": a}


def observe(gate: ModuleType, clock: Clock, output: Path, phase: str) -> dict[str, Any]:
    link = gate.RouterLink.default("test2")
    started = clock.now_utc().isoformat()
    primary: BaseException | None = None
    try:
        code, raw = link.remote("cat /proc/loadavg /proc/meminfo", cwd=output, timeout_s=15)
    except BaseException as error:
        primary = error
        raise
    finally:
        try:
            ended = clock.now_utc().isoformat()
        except BaseException as error:
            if primary is not None:
                primary.add_note("read-ended Clock metadata unavailable")
                raise primary from error
            raise
    value = {
        "scope": "OUTSIDE_PRODUCT_HORIZON_PUBLIC_LOAD_NOT_PEAK_OR_PERFORMANCE_ACCEPTANCE",
        "phase": phase,
        "read_started_utc": started,
        "read_ended_utc": ended,
        "target": gate.target_record(link.target),
        "exit": code,
        "raw": raw,
    }
    (output / ("load-memory-" + phase + ".json")).write_text(
        json.dumps(value, indent=2) + "\n", encoding="utf-8"
    )
    require(code == 0, "bounded public load/memory observation failed")
    return value


def main() -> int:  # noqa: PLR0915 -- One original freeze/receipt/archive/cleanup lifecycle.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("--case", choices=CASES, default=APPROVED_CASE)
    parser.add_argument("--delivery", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    require(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.label) is not None,
        "fresh original label grammar required",
    )
    command = [
        "router-pytest",
        "--leg",
        "B",
        "--root-control",
        args.case,
        "--target",
        "test2",
        "--label",
        args.label,
    ]
    if not args.execute:
        print(
            json.dumps(
                {
                    "status": "PLANONLY_NOT_READY_NO_JOB",
                    "observed_cohort_head": OBSERVED_HEAD,
                    "command": [
                        "C:/Python314/python.exe",
                        "-I",
                        "-B",
                        "scripts/linux_gate.py",
                        *command,
                    ],
                    "held": [
                        "current SOURCE review complete; no regressions or debts",
                        "official exact-head B/requiredA delivery",
                    ],
                    "native55": {"result_sha256": E0_RESULT_SHA, "archive_sha256": E0_ARCHIVE_SHA},
                    "vendor": {
                        "file": VENDOR_NAME,
                        "bytes": VENDOR_BYTES,
                        "sha256": VENDOR_SHA,
                        "live_byte_read_owner": "unchanged official courier; not this driver",
                    }
                    if args.case == APPROVED_CASE
                    else {"fixture_only": True, "actual_vendor_proof": False},
                    "case_scope": REASON if args.case == APPROVED_CASE else SYNTHETIC_REASON,
                    "case": args.case,
                    "target": "test2",
                    "execute": False,
                },
                indent=2,
            )
        )
        return 0
    require(
        args.delivery is not None,
        "HELD: actual current SOURCE review and exact-head GREEN B/requiredA delivery required",
    )
    q = load_tool(QUALIFY, "p7_approved_native_official_qualify")
    r = q.receipt
    source, head, prerequisites = delivery(q, args.delivery)
    previous = native55_prerequisite()
    output, parent = AREA / args.label, (CANON / ".cache/integration/frozen").resolve()
    frozen = parent / args.label
    require(
        not r.present(frozen)
        and not r.present(output)
        and not r.present(CANON / ".cache/linux-gate" / args.label),
        "label already exists; preserve",
    )
    output.mkdir(parents=True, exist_ok=False)
    record: dict[str, Any] = {
        "format": "p7.approved-brain-cli-native-orchestration.v1",
        "head": head,
        "label": args.label,
        "target": "test2",
        "source": str(source),
        "frozen": str(frozen),
        "scope": "DIAGNOSTIC_NOT_QUALIFYING",
        "case": args.case,
        "router_reason": REASON if args.case == APPROVED_CASE else SYNTHETIC_REASON,
        "prerequisites": prerequisites,
        "actual_native55_terminal": previous,
        "status": "PREPARING",
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        "leg_launched": False,
        "worktree_removed": False,
    }
    created = terminal = False
    before: dict[str, Any] | None = None
    code = 3
    try:
        parent.mkdir(parents=True, exist_ok=True)
        r.git(CANON, "worktree", "add", "--detach", str(frozen), head)
        created = True
        before = r.ident(frozen)
        require(
            before["head"] == head and before["detached"] and not before["status_porcelain"],
            "frozen source differs",
        )
        record["before"] = before
        gate = load_tool(frozen / "scripts/linux_gate.py", "p7_approved_native_official_gate")
        clock = cast("Clock", gate.source_clock(frozen))
        record["load_before"] = observe(gate, clock, output, "before")
        record.update(status="NATIVE_COMPONENT_RUNNING", leg_launched="POSSIBLE_UNTIL_RECEIPT")
        r.write_json(output / "source.json", record)
        primary: BaseException | None = None
        run: dict[str, Any] = {}
        try:
            code, run = r.run_receipted(
                frozen, args.label, command, diagnostic=True, expected=before
            )
            record["leg_launched"] = True
        except BaseException as error:  # noqa: BLE001 -- Preserve uncertain child/lock.
            primary = error
        try:
            record["load_after"] = observe(gate, clock, output, "after")
        except BaseException as error:  # noqa: BLE001 -- Preserve first error and native uncertainty.
            if primary is None:
                primary = error
            else:
                primary.add_note("after-load metadata: " + repr(error))
        if primary is not None:
            raise primary  # noqa: TRY301 -- Keep original first exception.
        rows = list((CANON / ".cache/linux-gate" / args.label).glob("run-*/summary.json"))
        require(len(rows) == 1, "one official closed-case summary required")
        summary = read_json(rows[0])
        terminal = (
            run.get("state") == "TERMINAL"
            and run.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
            and summary.get("complete") is True
            and summary.get("namespace_removed") is True
            and summary.get("target", {}).get("name") == "test2"
        )
        require(terminal, "actual terminal namespace cleanup unproven; retain frozen")
        validator = (
            gate.brain_cli_approved_native_findings
            if args.case == APPROVED_CASE
            else gate.brain_cli_native_findings
        )
        findings = validator(summary, summary["pack"]["role_inputs"], Path(summary["run"]).name)
        require(
            summary.get("root_control", {}).get("source_head") == head
            and summary.get("pytest_leg_accepted") is False
            and summary.get("phase_accepted") is False,
            "closed component source/scope differs",
        )
        record.update(
            summary=str(rows[0]),
            receipt=str(CANON / ".cache/integration/receipts" / (args.label + ".json")),
            native_findings=findings,
            qualification=summary.get("qualification"),
            gate_exit=run["exit"],
            status="COMPONENT_GREEN"
            if code == 0 and not findings and summary.get("verdict") == "GREEN"
            else "COMPONENT_RED",
        )
        if record["status"] != "COMPONENT_GREEN":
            code = 3
    except BaseException as error:  # noqa: BLE001 -- Never infer a live namespace/child is dead.
        record.update(status="PRESERVED_UNCERTAINTY", error=repr(error))
        (output / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        code = 3
    if created:
        try:
            record["after"] = r.ident(frozen)
            record["identity"] = (
                "PROVEN_CLEAN_AND_UNCHANGED"
                if before is not None
                and r.unchanged(before, record["after"])
                and not record["after"]["status_porcelain"]
                else "IDENTITY_UNPROVEN"
            )
            require(
                record["identity"] == "PROVEN_CLEAN_AND_UNCHANGED",
                "final source identity unproven; retain frozen",
            )
        except Exception as error:  # noqa: BLE001 -- Archive actual uncertainty.
            terminal = False
            code = 3
            record.update(status="PRESERVED_UNCERTAINTY", identity="IDENTITY_UNPROVEN")
            record["identity_error"] = repr(error)
    r.write_json(output / "source.json", record)
    try:
        archive, pin = q.archive_logs(output, CANON, args.label)
        record.update(archive=str(archive), archive_sha256=pin)
        if (
            created
            and terminal
            and before is not None
            and record.get("identity") == "PROVEN_CLEAN_AND_UNCHANGED"
        ):
            q.cleanup(frozen, parent, source, before)
            record["worktree_removed"] = True
    except Exception as error:  # noqa: BLE001 -- No cleanup retry or alternate deletion.
        record["preservation_error"] = repr(error)
        code = 3
    record["exit"] = code
    r.write_json(output / "result.json", record)
    print(json.dumps(record, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
