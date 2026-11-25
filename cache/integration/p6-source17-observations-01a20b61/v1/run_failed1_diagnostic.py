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
SOURCE = C / ".claude/worktrees/p6-source17-observations-01a20b61"
HEAD = "bebb12f5d5296680c9a626ddf09d1d2892b50e29"
LABEL = "DIAG-P6-S17-BEBB-FAILED1-X86-20261125"
CONTROL_PINS: dict[str, str] = {
    "deploy/router/portal_tls.py": (
        "0bdb2cb5ad9147efdd9820c86023b97f2d6f0da1daaa0b7663a59808602135cf"
    ),
    "tests/unit/service/default_ca_native_controls.py": (
        "421b6cc945ce9652413f9a5c363eff467e2357399cf7c234ac0992fd47223981"
    ),
    "tests/unit/deploy/test_portal_tls_observations.py": (
        "0e552f04bbdb84ab9c5d372725064568599d0678e4a2363985330afcd992b5e8"
    ),
    "scripts/linux_default_ca_control.py": (
        "2d906549c8868495795a47fc4fd7ec22108b6ba2bac4c814b73db2a430583d5a"
    ),
}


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
    output = A / "failed1-control"
    archive_path = C / ".cache/integration/run-logs" / f"{LABEL}.zip"
    if q.receipt.present(frozen) or output.exists() or archive_path.exists():
        raise RuntimeError("Fresh owned control label required; no replay")
    output.mkdir()
    data: dict[str, Any] = {
        "label": LABEL,
        "tested_head": HEAD,
        "tested_files": CONTROL_PINS,
        "scope": "SOURCE17_DIAGNOSTIC_NOT_QUALIFYING_NO_TARGET_OR_NATIVE",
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
            "tests/unit/deploy/test_portal_tls_observations.py::test_actual_worker_endpoints_follow_reap_drain_and_fd_retirement[False]",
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
