"""One original x86 Gate diagnostic of real closed-hardlink retirement mechanics."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone CACHE orchestration of official workflow APIs.
import argparse
import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path
from typing import Any

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".claude/worktrees/p6-hardlink-mutant-never-merge-01a20b61"
HEAD = '824118876ae0f6e0ae048b1c935ad2c81fba7ac9'
LABEL = "DIAG-P6-CLOSED-HL-MUTANT-8241-X86-20261125"
TEST_FILE = "tests/unit/scaffold/test_linux_trade_portal_hardlinks.py"
TEST_MODULE = TEST_FILE + "::test_external_alias_refuses_before_any_unlink"
FILES = ("scripts/linux_trade_portal_data.py", TEST_FILE)
CONTROL_PINS: dict[str, str] = {'scripts/linux_trade_portal_data.py': 'b66d2b2f6e60015eaa996c90adfc281364eebfb35d41f5f82912346b36c66ae8', 'tests/unit/scaffold/test_linux_trade_portal_hardlinks.py': 'cc778f2085e9305222a62be9e9ae38c92657891eaa056e79ba5cc1ce2a5a12c6'}


def require(ok: object, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One bounded official receipt/archive/cleanup lifetime.
    if set(CONTROL_PINS) != set(FILES):
        raise RuntimeError("Actual consumer control pins remain UNBOUND")
    spec = importlib.util.spec_from_file_location(
        "p6_witness_control_original_qualify", C / "_wf/claude-85437152/qualify.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Original qualifying workflow unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    original = q.receipt.ident(SOURCE)
    if original["head"] != HEAD or original["status_porcelain"]:
        raise RuntimeError("Exact clean incident source required")
    content = {name: (SOURCE / name).read_bytes() for name in FILES}
    if any(hashlib.sha256(raw).hexdigest() != CONTROL_PINS[name] for name, raw in content.items()):
        raise RuntimeError("Actual final control source changed")
    parent = C / ".cache/integration/frozen"
    frozen = parent / LABEL
    output = A / "mutant-controls"
    archive_path = C / ".cache/integration/run-logs" / f"{LABEL}.zip"
    if q.receipt.present(frozen) or output.exists() or archive_path.exists():
        raise RuntimeError("Fresh owned control label required; no replay")
    output.mkdir()
    data: dict[str, Any] = {
        "label": LABEL,
        "incident_head": HEAD,
        "tested_files": CONTROL_PINS,
        "scope": "WORKFLOW_MECHANICS_DIAGNOSTIC_NOT_QUALIFYING_NO_TARGET_OR_EFFECT",
        "created": False,
        "owned_frozen_removed": False,
    }
    primary: BaseException | None = None
    secondary: list[BaseException] = []
    before: dict[str, Any] | None = None
    can_remove = False
    code = 3
    try:
        q.receipt.git(C, "worktree", "add", "--detach", str(frozen), HEAD)
        data["created"] = True
        before = q.receipt.ident(frozen)
        require(
            before["head"] == HEAD and before["detached"] and not before["status_porcelain"],
            "Actual detached clean source boundary refused",
        )
        args = ["pytest", "--leg", "B", "--label", LABEL, "--", TEST_MODULE]
        q.receipt.write_json(output / "COMMAND.json", {**data, "argv": args, "before": before})
        code, receipt = q.receipt.run_receipted(
            frozen, LABEL, args, diagnostic=True, expected=before
        )
        data.update(exit=code, receipt=receipt)
        after = q.receipt.ident(frozen)
        can_remove = (
            receipt["state"] == "TERMINAL"
            and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
            and q.receipt.unchanged(before, after)
            and not after["status_porcelain"]
        )
        data["after"] = after
        require(can_remove, "Actual terminal identity unproven; retain freeze")
    except BaseException as error:  # noqa: BLE001 -- Keep first failure and preserve uncertain work.
        primary = error
        data["error_type"] = type(error).__name__
    finally:
        try:
            q.receipt.write_json(output / "RESULT.json", data)
            archive, digest = q.archive_logs(output, frozen, LABEL)
            with zipfile.ZipFile(archive) as saved:
                names = saved.namelist()
                require(
                    saved.testzip() is None and len(names) == len(set(names)),
                    "Actual archive CRC or unique members refused",
                )
                require(
                    not can_remove or any(name.endswith("/summary.json") for name in names),
                    "Original Gate summary absent from archive; preserve freeze",
                )
            data.update(archive=str(archive), archive_sha256=digest, archive_members=len(names))
            if can_remove and before is not None:
                q.cleanup(frozen, parent, SOURCE, before)
                data["owned_frozen_removed"] = not q.receipt.present(frozen)
        except BaseException as error:  # noqa: BLE001 -- Retain archive/cleanup errors independently.
            secondary.append(error)
        try:
            q.receipt.write_json(output / "FINAL.json", data)
        except BaseException as error:  # noqa: BLE001 -- Recording cannot replace the first failure.
            secondary.append(error)
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "witness control preservation", ([prior] if prior else []) + secondary
            )
        raise primary
    if secondary:
        raise BaseExceptionGroup("witness control preservation", secondary)
    print(json.dumps(data))
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    if not parser.parse_args().execute:
        print(json.dumps({"state": "HOLD_DIAGNOSTIC_SOURCE_ONLY", "target_operations": 0, "runtime": 0}))
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
