"""One original x86 carried-timer causal diagnostic; no target or native profile."""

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
SOURCE = C / ".cache/integration/frozen/DIAG-P6-CORE-PORTAL-12FF-TEST-20261125"
HEAD = "12ff07ffcd71791b1d4dc32b4490254f241fb7f4"
LABEL = "DIAG-P6-CURRENT-ASSEMBLY-CODEC-12FF-X86-20261125"

FILES = (
    "native_readonly_probe.py",
    "native_prefix_retirement.py",
    "namespace_mechanics.py",
    "native_disposition.py",
    "native_namespace_geometry.py",
    "native_current_resources.py",
    "native_run_current.py",
    "native_run_current_before_api_fix.py",
    "assembly_conformance_selfcheck.py",
    "current_public_facts_for_control.json",
    "codec_roundtrip_selfcheck.py",
    "CODEC-CONTROL-PROGRAM.py.txt",
    "CODEC-CONTROL-PAYLOAD.b85.txt",
)
CONTROL_PINS: dict[str, str] = {
    "native_readonly_probe.py": (
        "5eb91d8d67a9bb1b87960ad780378aeeaf7ee40390b2938d43b310256b7fca9f"
    ),
    "native_prefix_retirement.py": (
        "881af10331b9c68ecee8300ac0a0d1c0cceac6c2155860c91fb5347a9fd9a08e"
    ),
    "namespace_mechanics.py": ("25f5360e062f1661a1d176209cc242141bd87677eef2591a37162f5a812534c9"),
    "native_disposition.py": ("93539dc333caef9e3df562d2eedcd1ee67fce9ed49f6525bc6f6686ed82554c8"),
    "native_namespace_geometry.py": (
        "0515a6e50503cc09c3bee2edece8b378400fb6c3131866f8f6253b58ddef74fc"
    ),
    "native_current_resources.py": (
        "043c58a320751055df363de823cb4f09709e740fc1de00dc63fc800f493546a5"
    ),
    "native_run_current.py": ("deb4c19424bc5aebb4dbe1afdde6f9d6343f0ca0d6b29655606e141fed2d8fc2"),
    "native_run_current_before_api_fix.py": (
        "9262375b6ff777c58bf5d97fa4fd5f701154e48daceb8b1c380939f23ba5e36d"
    ),
    "assembly_conformance_selfcheck.py": (
        "1a831df83cdd197466ead985f89ca9fa71153c0df5370af325ec086dcf4c49bc"
    ),
    "current_public_facts_for_control.json": (
        "cc4bcdd97922c0cd1820b488c9e060eae05b01de86d97d88c6671b92a6c0b2d4"
    ),
    "codec_roundtrip_selfcheck.py": (
        "9ac5fdb17c02846cf9009e53a15e4881908af8dc7a8659950f4ab6d5912e5e81"
    ),
    "CODEC-CONTROL-PROGRAM.py.txt": (
        "a59d34b0fda8f415a7a9d980efabdff1bdb4f4c8ed3f1d7b45dd59912cd39e03"
    ),
    "CODEC-CONTROL-PAYLOAD.b85.txt": (
        "faf4c065498790cb2b050207b14aa115407912903283f8177741c7fa06b460f9"
    ),
}


def require(ok: object, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)


def control_args() -> list[str]:
    return [
        "run",
        "--label",
        LABEL,
        "--",
        "/opt/venv/bin/python",
        "-m",
        "pytest",
        "-c",
        "/work/pyproject.toml",
        "-p",
        "scripts.linux_gate",
        "--linux-gate-report",
        "/scratch/report-pytest-run.json",
        "--basetemp=/scratch/basetemp",
        "--continue-on-collection-errors",
        "-o",
        "verbosity_assertions=2",
        "--tb=short",
        "-q",
        "/src/.cache/p6-current-assembly-codec/assembly_conformance_selfcheck.py",
        "/src/.cache/p6-current-assembly-codec/codec_roundtrip_selfcheck.py",
    ]


def validate_cache_pytest_config(args: list[str]) -> None:
    """A CACHE selector must use the actual original writable-work config before any freeze."""
    if any(value.startswith("/src/.cache/") for value in args):
        pytest_at = args.index("-m") if "-m" in args else -1
        config_at = args.index("-c") if "-c" in args else -1
        require(
            pytest_at >= 0 and pytest_at + 1 < len(args) and args[pytest_at + 1] == "pytest",
            "CACHE_PYTEST_COMMAND_REQUIRED",
        )
        require(
            args.count("-c") == 1
            and config_at >= 0
            and config_at + 1 < len(args)
            and args[config_at + 1] == "/work/pyproject.toml",
            "CACHE_PYTEST_ORIGINAL_WORK_CONFIG_REQUIRED_BEFORE_FREEZE",
        )


def execute() -> int:  # noqa: C901, PLR0912, PLR0915 -- One bounded official receipt/archive/cleanup lifetime.
    args = control_args()
    validate_cache_pytest_config(args)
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
    output = A / "assembly-codec-control"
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
        fixture = frozen / ".cache/p6-current-assembly-codec"
        fixture.mkdir(parents=True)
        for name, raw in content.items():
            (fixture / name).write_bytes(raw)
        before = q.receipt.ident(frozen)
        require(
            before["head"] == HEAD and before["detached"] and not before["status_porcelain"],
            "Actual detached clean source boundary refused",
        )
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
