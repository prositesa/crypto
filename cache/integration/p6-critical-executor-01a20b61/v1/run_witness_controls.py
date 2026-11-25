"""One original x86 Gate diagnostic of the fixed custody-consumer controls."""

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
CONSUMER = (
    C / ".cache/integration/p6-core-portal-held-custody-01a20b61/v6-same-target-witness-consumer"
)
SOURCE = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
LABEL = "DIAG-P6-WITNESS-CONSUMER-6648-X86-20261125"
WIRE_SCHEMA_HEAD = "eb3a3c84b5046b2d43835fff85c08f6625cc8a44"
CONTROL_PINS: dict[str, str] = {
    "witness_selfcheck.py": "95fd306e7accac2c9fcfef491d8e57b3de3b871580f9b49c7866efc2e8c9b3d6",
    "native_disposition.py": "5f2038d13d6fe5d188012e20274626c33c40d89fe15d812653c470de0b29d1a5",
    "native_readonly_probe.py": "8aefd811237026869604318e8427b59661ed316b60a89c1fa7b764f637774b77",
}
FILES = ("witness_selfcheck.py", "native_disposition.py", "native_readonly_probe.py")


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
    content = {name: (CONSUMER / name).read_bytes() for name in FILES}
    if any(hashlib.sha256(raw).hexdigest() != CONTROL_PINS[name] for name, raw in content.items()):
        raise RuntimeError("Actual final control source changed")
    parent = C / ".cache/integration/frozen"
    frozen = parent / LABEL
    output = A / "witness-controls"
    archive_path = C / ".cache/integration/run-logs" / f"{LABEL}.zip"
    if q.receipt.present(frozen) or output.exists() or archive_path.exists():
        raise RuntimeError("Fresh owned control label required; no replay")
    output.mkdir()
    data: dict[str, Any] = {
        "label": LABEL,
        "incident_head": HEAD,
        "wire_schema_source_head_only_not_tool_acceptance": WIRE_SCHEMA_HEAD,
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
        fixture = frozen / ".cache/p6-witness-consumer"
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
            "/src/.cache/p6-witness-consumer/witness_selfcheck.py",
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
        print(json.dumps({"state": "HOLD_UNBOUND", "target_operations": 0, "runtime": 0}))
        return 0
    return execute()


if __name__ == "__main__":
    raise SystemExit(main())
