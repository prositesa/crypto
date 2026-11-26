"""Prepare/check current v2 context using unchanged retained bootstrap artifact bytes.

No canonical publication, tracked tool edits, native execution or build job.
The original Gate equality verifier may compute the pure distribution in memory.
"""

from __future__ import annotations

# ruff: noqa: INP001, SLF001, T201, S603, S607 -- Fixed Git argv and unchanged data-only Gate APIs.
import argparse
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".claude/worktrees/p6-phase-join-01a20b61"
HEAD = "c6215877fa3c4d28f21400c34db16c9cf4cc7ef4"
BUILD = C / ".cache/integration/p6-current-tls-bootstrap-build-01a20b61/v1"
BUILD_HEAD = "2d850c3e4bd4969f5de2d05129fb5c458cdfa300"
PACKET_REL = Path("p6-full-closure/sbox-role-installed-cohort-20261106")
PRIVATE_CACHE = Path("\\\\?\\" + str((A / "private-cache").resolve()))
ARM = (
    C
    / ".cache/p6-full-closure/image-context-v1/actual-arm-context-7b556-metadata32/safe-box-wheels"
)


def require(value: object, reason: str) -> None:
    if not value:
        raise RuntimeError(reason)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git(*arguments: str) -> bytes:
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", *arguments],
        cwd=SOURCE,
        capture_output=True,
        check=True,
    ).stdout


def write(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        require(path.read_bytes() == raw, "Preserve different existing owned context bytes")
        return
    with path.open("xb") as stream:
        stream.write(raw)
    require(path.read_bytes() == raw, "Owned context write verification refused")


def encode(value: object) -> bytes:
    return (json.dumps(value, indent=2) + "\n").encode("utf-8")


def load_gate() -> Any:  # noqa: ANN401 -- Original captured Gate data-only API.
    spec = importlib.util.spec_from_file_location(
        "_p6_installed_context_gate", SOURCE / "scripts/linux_gate.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Original Gate unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def prepare() -> dict[str, object]:  # noqa: PLR0915 -- One exact metadata preparation, no new runtime controller.
    require(
        (C / ".cache/integration/p6-h3-gate-read-adoption-01a20b61/v1/CLAIM-SYNC.exit.txt").read_text().strip() == "1", "Actual claim sync terminal missing"
    )
    require(not (A / "READINESS.json").exists(), "Preserve completed readiness; no replay")
    before = (
        git("rev-parse", "HEAD"),
        git("rev-parse", "HEAD^{tree}"),
        git("status", "--porcelain"),
    )
    require(
        before[0].decode().strip() == HEAD and not before[2],
        "Actual current source must be clean c621",
    )
    gate = load_gate()
    sealed = gate._public_source_metadata(all_public=True)
    require(sealed.head == HEAD, "Original source metadata head refused")
    archive = git("archive", "--format=zip", HEAD)
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        require(
            zipped.comment.decode("ascii") == HEAD and zipped.testzip() is None,
            "Original Git archive refused",
        )
        original = {row.filename: zipped.read(row) for row in zipped.infolist() if not row.is_dir()}
    source = {name: raw for name, raw in original.items() if gate.snapshot_refusal(name) is None}
    inventory = {
        "head": HEAD,
        "files": {name: sha(raw) for name, raw in original.items()},
        "archive_sha256": sha(archive),
    }
    # Exact original _role_fresh_artifacts inventory encoder has no trailing newline.
    inventory_raw = json.dumps(inventory, indent=2).encode("utf-8")
    build_inventory_raw = gate._role_host_artifact(
        BUILD / "artifacts/source-input-inventory.json", 4 * 1024 * 1024
    )
    require(
        sha(build_inventory_raw)
        == "83db7b24fb9ffc8cfaf17cc8d65139e7e49b8b8aca65a838bca99370fefd4729",
        "Retained build input inventory changed",
    )
    build_inventory = json.loads(build_inventory_raw)
    delivery = json.loads(gate._role_host_artifact(BUILD / "DELIVERY.json", 2 * 1024 * 1024))
    require(delivery["head"] == BUILD_HEAD, "Retained build provenance changed")
    names = {name for name in source if name.startswith("src/trader_safebox/")} | {
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "deps/locks/safebox.lock",
    }
    for name in names:
        row = build_inventory["selected"][name]
        require(
            sha(source[name]) == row["sha256"] and len(source[name]) == row["size"],
            "Actual selected artifact input changed",
        )
    artifacts: dict[str, bytes] = {}
    for name, key in (
        ("safebox.lock", "safebox_lock"),
        ("source.json", "source_census"),
        ("trader_safebox_bootstrap-0-py3-none-any.whl", "wheel"),
    ):
        row = delivery[key]
        raw = gate._role_host_artifact(Path(row["path"]), 32 * 1024 * 1024)
        require(sha(raw) == row["sha256"], "Retained build artifact changed")
        artifacts[name] = raw
    census = json.loads(artifacts["source.json"])
    expected_package = {
        name.removeprefix("src/"): {"sha256": sha(raw), "size": len(raw)}
        for name, raw in source.items()
        if name.startswith("src/trader_safebox/")
    }
    require(
        census["files"] == expected_package and census["source_files"] == len(expected_package),
        "Retained package census differs from current source",
    )
    for name, digest in gate._ROLE_ARM_WHEELS.items():
        raw = gate._role_host_artifact(ARM / name, 32 * 1024 * 1024)
        require(sha(raw) == digest, "Retained approved ARM dependency changed")
        artifacts[name] = raw
    old_paths = [
        C / ".cache" / PACKET_REL / leaf / "ARTIFACT_PACKET.json"
        for leaf in ("packet-arm-namespace-current-v1", "packet-arm-metadata-current-v1")
    ]
    old_paths += [
        C / ".cache" / PACKET_REL / "cohort_arm_artifacts_v2.py",
        C / ".cache" / PACKET_REL / "native-driver-v4/bind_reused_packet.py",
    ]
    old_raw = {str(path): path.read_bytes() for path in old_paths}
    for index, (path, raw) in enumerate(old_raw.items()):
        write(A / "originals" / f"{index}-{Path(path).name}", raw)
    write(A / "source-context/source.zip", archive)
    write(A / "source-context/inventory.json", inventory_raw)
    records: dict[str, object] = {}
    for metadata, leaf in (
        (False, "packet-arm-namespace-current-v1"),
        (True, "packet-arm-metadata-current-v1"),
    ):
        current_artifacts = dict(artifacts)
        current_names = set(names)
        if metadata:
            current_names.update(
                {
                    "scripts/deploy/build_image_context.py",
                    *[
                        f"src/trader/adapters/{venue}/trade_endpoints.py"
                        for venue in ("binance", "bybit", "okx")
                    ],
                }
            )
            current_artifacts["core-builder-subsets.json"] = gate._role_metadata_artifact(source)
        record = {
            "format": "trader.sbox-role-artifacts.v2",
            "source_head": HEAD,
            "source_zip_sha256": sha(archive),
            "source_inventory_sha256": sha(inventory_raw),
            "source_files": len(original),
            "inputs": {name: sha(source[name]) for name in sorted(current_names)},
            "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
            "files": {
                name: {"sha256": sha(raw), "size": len(raw)}
                for name, raw in current_artifacts.items()
            },
        }
        packet = PRIVATE_CACHE / PACKET_REL / leaf
        for name, raw in current_artifacts.items():
            write(packet / name, raw)
        write(packet / "ARTIFACT_PACKET.json", encode(record))
        # Full ORIGINAL metadata/physical/hash/distribution checks, unchanged.
        # This verifies the retained artifact in memory; it creates no build output.
        observed = gate._role_fresh_artifacts(source, PRIVATE_CACHE, metadata=metadata)
        require(observed == current_artifacts, "Original current-context verifier refused")
        records[leaf] = {
            "path": str(packet),
            "record_sha256": sha((packet / "ARTIFACT_PACKET.json").read_bytes()),
            "inputs": len(current_names),
            "artifacts": len(current_artifacts),
            "original_private_cache_verification": True,
        }
    after = (
        git("rev-parse", "HEAD"),
        git("rev-parse", "HEAD^{tree}"),
        git("status", "--porcelain"),
    )
    require(
        before == after and gate._public_source_metadata(all_public=True) == sealed,
        "Actual source changed",
    )
    require(
        all(Path(path).read_bytes() == raw for path, raw in old_raw.items()),
        "Original packet or producer changed",
    )
    result: dict[str, object] = {
        "state": "CURRENT_CONTEXT_PRIVATE_PACKET_VERIFIED_NOT_PUBLISHED",
        "context_head": HEAD,
        "context_tree": before[1].decode().strip(),
        "source_zip_sha256": sha(archive),
        "source_inventory_sha256": sha(inventory_raw),
        "source_files": len(original),
        "records": records,
        "retained_build_head": BUILD_HEAD,
        "retained_wheel_sha256": delivery["wheel"]["sha256"],
        "retained_source_census_sha256": delivery["source_census"]["sha256"],
        "retained_build_receipt_sha256": delivery["references"]["artifacts/build-receipt.json"][
            "sha256"
        ],
        "historical_D134_348_174_proof": str(
            C
            / ".cache/integration/p6-critical-executor-01a20b61/v1"
            / "HOST-WAITSTATUS-CARRIER-ADOPTION.json"
        ),
        "all_173_artifact_input_bytes_equal_retained_build": len(names),
        "current_selected348_delta_from_D134_inherited_source6_plusH3": ["scripts/linux_gate.py"],
        "current_build174_delta_from_D134_inherited_source6_plusH3": [],
        "build_reuse_basis": "ALL174buildinputs held; current Gate source context updated separately; no claim ALL348held",
        "original_records_producers_before_after_held": {
            path: sha(raw) for path, raw in old_raw.items()
        },
        "original_Gate_and_SI9_unmodified": True,
        "source_before_after_held": True,
        "official_build_jobs": 0,
        "new_artifact_build_or_retag": False,
        "product_imports_runtime_target_SSH": 0,
        "canonical_packet_publication": False,
        "CLI_readiness": "HOLD_PENDING_EXCLUSIVE_CANONICAL_PUBLICATION",
        "next_original_command": (
            "C:/Python314/python.exe -I scripts/linux_gate.py router-pytest "
            "--target test --leg A --root-control sbox-installed-role "
            "--label DIAG-P6-SBOX-META-C621-TEST-20261126"
        ),
        "role_image_initialization_release_phase_accepted": False,
    }
    write(A / "READINESS.json", encode(result))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    if not parser.parse_args().prepare:
        print(json.dumps({"state": "CACHE_PREPARATION_ONLY", "publication": False, "native": 0}))
        return
    print(json.dumps(prepare()))


if __name__ == "__main__":
    main()
