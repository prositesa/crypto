"""One original frozen receipted x86 diagnostic of the changed passive observation module."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone CACHE orchestration of official workflow APIs.
import argparse
import importlib.util
import json
import zipfile
from pathlib import Path
from typing import Any

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".claude/worktrees/p6-source17-finite-budgets-01a20b61"
HEAD = "0eb2d669a4f73fce9c4e0a6df459ee6321521253"
LABEL = "DIAG-P6-FINITE-POLICY-0EB2-X86-20261125"
CONTROL_PINS: dict[str, str] = {'deploy/router/portal_tls.py': 'b1f05c67ac884bba4ab1bbdfefc2b577925e4b63d2be8d059fbee3352e71d1b7', 'tests/unit/deploy/test_portal_tls.py': 'f36968393d69b1eb28702cc4df023d8d8ae02062bcfd8331f15ae46d1aa1f4e6', 'tests/unit/service/default_ca_native_controls.py': '1793e9cb74d14a05c98c1afceaa1bb936284bb425a2febb7fdbb5133fcb1dc99', 'scripts/linux_default_ca_control.py': '957e0de5b46dc1f034e8af7e58db0b00cec55c14ff42fc77acd1176b88029d2a', 'tests/unit/service/test_default_ca_native_controls.py': '5a6d2e0660e3e4fea2be3a79726d29ef66e5f839be25e73d440fcf95b8f38a58'}


def require(ok: object, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)


def execute() -> int:  # noqa: PLR0915 -- One bounded official receipt/archive/cleanup lifetime.
    spec = importlib.util.spec_from_file_location(
        "p6_witness_control_original_qualify", C / "_wf/claude-85437152/qualify.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Original qualifying workflow unavailable")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    original = q.receipt.ident(SOURCE)
    if original["head"] != HEAD or original["status_porcelain"]:
        raise RuntimeError("Exact clean TLS source required")
    parent = C / ".cache/integration/frozen"
    frozen = parent / LABEL
    output = A / "policy-control"
    archive_path = C / ".cache/integration/run-logs" / f"{LABEL}.zip"
    if q.receipt.present(frozen) or output.exists() or archive_path.exists():
        raise RuntimeError("Fresh owned control label required; no replay")
    output.mkdir()
    data: dict[str, Any] = {
        "label": LABEL,
        "tested_head": HEAD,
        "tested_files": CONTROL_PINS,
        "scope": "ACTUAL_DEFAULT_POLICY_EXPLICIT_NONE_RENEWAL_GRAMMAR_NO_ROOT_OR_TARGET",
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
        args = [
            "pytest",
            "--leg",
            "B",
            "--label",
            LABEL,
            "--",
            "tests/unit/deploy/test_portal_tls.py::test_explicit_none_root_owner_holds_without_file_network_or_fork_effects",
            "tests/unit/deploy/test_portal_tls.py::test_original_30day_renewal_boundary_is_independent_of_finite_operation_policy",
            "tests/unit/service/test_default_ca_native_controls.py::test_actual_owner_budget_report_roundtrip_and_closed_policy_rejection",
        ]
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
        print(
            json.dumps(
                {"state": "HOLD_DIAGNOSTIC_SOURCE_ONLY", "target_operations": 0, "runtime": 0}
            )
        )
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
