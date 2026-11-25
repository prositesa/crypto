"""One original x86 prior-debt candidate and genuine causal controls."""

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
SOURCE = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
LABEL = "DIAG-P6-NAMESPACE-PRIOR-DEBT-GEOM2457-X86-20261125"

FILES = (
    "namespace_candidate_diagnostic.py",
    "prior_debt_selfcheck.py",
    "native_resume_coordinator.py",
    "comparison_entry.py",
    "namespace_mechanics.py",
    "ANON-GEOMETRY.json",
    "ORIGINAL-FAST.json",
)
CONTROL_PINS: dict[str, str] = {
    "namespace_candidate_diagnostic.py": (
        "9310bcf0135bf4fc0960c7cb7edc8f6e49b206434786cb5dbc9d9c7069a9efb5"
    ),
    "prior_debt_selfcheck.py": ("07ebb3a9931537fa14de8e64c11a4ffc150dbeacc39bc3f986c9c1b017de1e33"),
    "native_resume_coordinator.py": (
        "2e58da3af6b8f0fc29cbf4fb8476defd558b8099b328fc5ba801e39be303daab"
    ),
    "comparison_entry.py": ("f356fec5455cd7e9f0cb8c617ebd4df3e189421003f2ea682dc5c4283a5694a7"),
    "namespace_mechanics.py": ("25f5360e062f1661a1d176209cc242141bd87677eef2591a37162f5a812534c9"),
    "ANON-GEOMETRY.json": ("3419b93441f837c37748a5c18d16edee1af8836e243ab5bedb5daaf5aabf08ae"),
    "ORIGINAL-FAST.json": ("e45917551c4af0add33c95f7119ca77a529c262bfc3dace65191e298d8d162b5"),
}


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
    content = {name: (A / name).read_bytes() for name in FILES}
    if any(hashlib.sha256(raw).hexdigest() != CONTROL_PINS[name] for name, raw in content.items()):
        raise RuntimeError("Actual final control source changed")
    parent = C / ".cache/integration/frozen"
    frozen = parent / LABEL
    output = A / "candidate-control"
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
        fixture = frozen / ".cache/p6-namespace-prior-debt"
        fixture.mkdir(parents=True)
        for name, raw in content.items():
            (fixture / name).write_bytes(raw)
        before = q.receipt.ident(frozen)
        require(
            before["head"] == HEAD and before["detached"] and not before["status_porcelain"],
            "Actual detached clean source boundary refused",
        )
        args = [
            "run",
            "--label",
            LABEL,
            "--",
            "/opt/venv/bin/python",
            "-I",
            "-B",
            "/src/.cache/p6-namespace-prior-debt/comparison_entry.py",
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
