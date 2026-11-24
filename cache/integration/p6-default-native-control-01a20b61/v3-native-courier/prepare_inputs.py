# ruff: noqa: INP001, S603, S607, T201 -- CACHE-only metadata proof using immutable Git objects; no product imports.
"""Prove prior bootstrap build inputs still match Root4c23 without reading payloads."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
AREA = CANON / ".cache/integration/p6-default-native-control-01a20b61/v3-native-courier"
HEAD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
BUILD = AREA.parent / "v1/bootstrap-build-2861"
PACKAGE_FILES = 170


def main() -> None:
    inventory_raw = (BUILD / "source-input-inventory.json").read_bytes()
    inventory = json.loads(inventory_raw)
    requirements = json.loads((BUILD / "BOOTSTRAP-BUILD-REQUIREMENTS.json").read_bytes())
    reference_raw = (AREA.parent / "v2-resource-causal/PAYLOAD-REFERENCE-INPUTS.json").read_bytes()
    if (
        hashlib.sha256(reference_raw).hexdigest()
        != "066717b693ee6bafcd0d78cb9391f3b15d5019a2f36a0a77c90c4e5de60d609e"
    ):
        raise RuntimeError("Original30 reference input map changed")
    # ls-tree is metadata ONLY. No cat-file, working-tree payload, wheel, ZIP or
    # protected bootstrap*.toml content is opened, captured, read or hashed here.
    raw = subprocess.run(
        ["git", "-C", str(CANON), "ls-tree", "-r", "--full-tree", "-z", HEAD],
        check=True,
        capture_output=True,
    ).stdout
    current = {}
    for record in raw.split(b"\0"):
        if not record:
            continue
        metadata, name = record.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        current[name.decode("utf-8")] = (mode, kind, oid)
    selected = inventory["selected"]
    differences = {}
    for name, row in selected.items():
        if Path(name).name.lower().startswith("bootstrap") and name.lower().endswith(".toml"):
            raise RuntimeError("Protected name must never enter the declared source-input set")
        if current.get(name) != (row["mode"], "blob", row["git_blob"]):
            differences[name] = {"build_capture": row["git_blob"], "current": current.get(name)}
    for name, row in requirements["input_pins"].items():
        if current.get(name) != (selected[name]["mode"], "blob", row["git_blob"]):
            raise RuntimeError("Actual declared distribution input differs: " + name)
    package = [name for name in selected if name.startswith("src/trader_safebox/")]
    actual_package = [name for name in current if name.startswith("src/trader_safebox/")]
    if set(package) != set(actual_package) or len(package) != PACKAGE_FILES:
        raise RuntimeError("Current full SafeBox package inventory differs")
    proof = {
        "status": "GIT_INPUTS_IDENTICAL_PRIOR_BUILD_REUSED_NO_RUNTIME_CREDIT",
        "head": HEAD,
        "build_head": inventory["head"],
        "selected_public_inputs": len(selected),
        "package_files": len(package),
        "manifest_file_rows": inventory["complete_manifest_rows"],
        "locks": inventory["locks"],
        "declared_build_input_count": len(requirements["input_pins"]),
        "all_declared_build_input_mode_type_and_Git_blob_ids_equal": True,
        "source_capture_context_differences_not_distribution_inputs": differences,
        "context_changes_require_actual_Root_review_before_native": True,
        "inventory_reference": str(BUILD / "source-input-inventory.json"),
        "inventory_sha256": hashlib.sha256(inventory_raw).hexdigest(),
        "payload_reference": str(AREA.parent / "v2-resource-causal/PAYLOAD-REFERENCE-INPUTS.json"),
        "payload_reference_sha256": hashlib.sha256(reference_raw).hexdigest(),
        "original27_plus_current3": 30,
        "payload_bytes_read_rehashed_copied": 0,
        "protected_content_read_or_hashed": 0,
        "builds_runtime_native_qualification": 0,
        "readiness": "HOLD_FOR_ACTUAL_ROOT_CONTEXT_REVIEW_B_A_AND_CODEC_BINDING",
    }
    with (AREA / "CURRENT-GIT-BUILD-INPUT-PROOF.json").open(
        "x", encoding="utf-8", newline="\n"
    ) as stream:
        json.dump(proof, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
