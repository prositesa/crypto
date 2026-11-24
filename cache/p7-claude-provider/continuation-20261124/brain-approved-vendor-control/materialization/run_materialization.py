"""One fixed offline artifact purpose through original linux_gate Docker APIs.

Host development tool only. Review this CACHE helper before the parent runs it.
It makes no native/router request and never treats materialization as phase acceptance.
"""

from __future__ import annotations

# ruff: noqa: INP001, S603, S607, SLF001, T201 -- Standalone host workflow using original Docker/reader APIs, fixed purpose and public receipts only.
import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path("C:/Users/NSDAA/CRYPTO")
AREA = Path(__file__).resolve().parent
INPUT = ROOT / ".cache/p7-claude-provider/continuation-20261108/artifact"
LEAF = "claude-cli-2.1.292-approved.tar.gz"
FINAL = AREA.parent / "approved-payload" / LEAF
EXPECTED_BYTES = 110318926
EXPECTED_SHA256 = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"


def module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("TOOL_MODULE_UNAVAILABLE")
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


def write(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".partial")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def owned_containers(label: str) -> list[str]:
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-a",
            "--filter",
            "label=trader.linux-gate.label=" + label,
            "--format",
            '{{.ID}}|{{.Label "trader.linux-gate.label"}}',
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    return result.stdout.splitlines()


def publish(gate: ModuleType, export: Path) -> dict[str, object]:
    # Reuse the original platform-aware no-follow artifact reader, not a Python Windows stat clone.
    data = gate._role_host_artifact(export / LEAF, EXPECTED_BYTES)
    if len(data) != EXPECTED_BYTES or hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
        raise ValueError("EXPORTED_VENDOR_BYTES_CHANGED")
    FINAL.parent.mkdir(exist_ok=True)
    reader, _head = gate._role_windows_artifact_reader()
    reader._directory(FINAL.parent)
    temporary = FINAL.with_suffix(FINAL.suffix + ".partial")
    with temporary.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    # Windows MoveFile's no-overwrite rename publishes only this new owned fixed leaf.
    temporary.rename(FINAL)
    return {
        "path": str(FINAL),
        "bytes": len(data),
        "sha256": EXPECTED_SHA256,
        "export_bytes_verified": True,
        "copied_other_artifacts": False,
    }


def main() -> int:  # noqa: C901, PLR0912, PLR0915 -- One existing runner/export lifetime with independently observed terminal evidence.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise RuntimeError("WINDOWS_DEVELOPMENT_HOST_ONLY")
    receipt = module(
        "_p7_materialization_receipt", ROOT / "_wf/claude-85437152/run_with_receipt.py"
    )
    label = receipt.valid_label(args.label)
    source = args.source.resolve(strict=True)
    before = receipt.ident(source)
    if before["head"] != args.head or not before["detached"] or before["status_porcelain"]:
        raise RuntimeError("EXACT_CLEAN_FROZEN_SOURCE_REQUIRED")
    # Refuse an existing result before raw input reads or dispatch; reuse its receipt instead.
    if receipt.present(FINAL):
        raise RuntimeError("FIXED_PAYLOAD_ALREADY_PRESENT_REUSE_ITS_RECEIPT")
    run = AREA / "runs" / label
    run.mkdir(parents=True)
    export = run / "export"
    export.mkdir()
    gate = module("_p7_materialization_original_gate", source / "scripts/linux_gate.py")
    tag, key = gate.runner_tag("amd64", source)
    if not gate._image_exists(tag):
        raise RuntimeError("CURRENT_QUALIFIED_RUNNER_IMAGE_REQUIRED")
    image_id = gate._image_id(tag)
    if not image_id.startswith("sha256:"):
        raise RuntimeError("CURRENT_RUNNER_IMAGE_IDENTITY_REQUIRED")
    request = {
        "format": "p7.approved-vendor-materialization-request.v1",
        "source": before,
        "image_id": image_id,
        "budget_seconds": gate.BUILD_TIMEOUT_S,
    }
    write(run / "REQUEST.json", request)
    spec = gate.ContainerSpec(
        image=tag,
        network=False,
        command=gate.inner_command(
            "run", rest=(gate.VENV_PYTHON, "-I", "/p7-tools/build_once_linux.py")
        ),
        mounts=(
            gate.source_mount(source),
            gate.Mount(target=gate.SCRATCH),
            gate.Mount(target="/p7-approved-input", source=str(INPUT), kind="bind", readonly=True),
            gate.Mount(
                target="/p7-tools/build_once_linux.py",
                source=str(AREA / "build_once_linux.py"),
                kind="bind",
                readonly=True,
            ),
            gate.Mount(
                target="/p7-materialization-request.json",
                source=str(run / "REQUEST.json"),
                kind="bind",
                readonly=True,
            ),
            gate.Mount(target="/p7-approved-output", source=str(export), kind="bind"),
        ),
        labels=gate._labels(label, "run"),
    )
    record: dict[str, Any] = {
        "format": "p7.approved-vendor-materialization-host.v1",
        "status": "STARTED",
        "label": label,
        "source_before": before,
        "image": tag,
        "image_key": key,
        "image_id": image_id,
        "network": False,
        "scope": "MATERIALIZATION_ONLY",
        "provider_executed": False,
        "production_release_accepted": False,
        "phase_accepted": False,
    }
    write(run / "HOST_RECEIPT.json", record)
    code = 1
    primary = None
    errors = []
    try:
        code = gate._single("run", spec, label, gate.BUILD_TIMEOUT_S)
    except BaseException as failure:  # noqa: BLE001 -- Retain the first runner failure while observing every independent terminal fact.
        primary = failure
    finally:
        for name, observe in (
            ("source_after", lambda: receipt.ident(source)),
            ("image_id_after", lambda: gate._image_id(tag)),
            ("owned_containers_after", lambda: owned_containers(label)),
        ):
            try:
                record[name] = observe()
            except BaseException as failure:  # noqa: BLE001 -- One unavailable observer must not skip the others.
                errors.append({"step": name, "error_type": type(failure).__name__})
                record[name] = None
        record.update(
            exit=code, status="TERMINAL_UNKNOWN" if errors or primary else "TERMINAL", errors=errors
        )
        record["source_unchanged"] = record["source_after"] is not None and receipt.unchanged(
            before, record["source_after"]
        )
        record["cleanup_proven"] = record["owned_containers_after"] == []
        try:
            write(run / "HOST_RECEIPT.json", record)
        except BaseException as receipt_failure:
            if primary is not None:
                primary.add_note("MATERIALIZATION_HOST_RECEIPT_UNCONFIRMED")
                raise primary from receipt_failure
            raise
    if primary is not None:
        raise primary
    if (
        code
        or errors
        or not record["source_unchanged"]
        or not record["cleanup_proven"]
        or record["image_id_after"] != image_id
    ):
        raise RuntimeError("MATERIALIZATION_OR_CUSTODY_UNCONFIRMED")
    result = json.loads((export / "RESULT.json").read_text(encoding="utf-8"))
    if (
        result.get("status") != "MATERIALIZED_VENDOR_DATA_ONLY"
        or result.get("build_count") != 1
        or result.get("verification_count") != 1
        or result.get("provider_executed") is not False
        or result.get("installed") is not False
    ):
        raise RuntimeError("EXACT_ONE_BUILD_EXPORT_REQUIRED")
    try:
        record["publication"] = publish(gate, export)
    except BaseException as failure:
        record.update(status="PUBLICATION_REFUSED", error_type=type(failure).__name__)
        try:
            write(run / "HOST_RECEIPT.json", record)
        except BaseException as receipt_failure:
            failure.add_note("MATERIALIZATION_PUBLICATION_RECEIPT_UNCONFIRMED")
            raise failure from receipt_failure
        raise
    record["status"] = "MATERIALIZED_AND_BYTE_VERIFIED_ONLY"
    write(run / "HOST_RECEIPT.json", record)
    print(json.dumps(record, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
