"""Re-encode only observed public JSON, proving every exact original byte SHA."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Standalone CACHE evidence preparation, no remote execution.
import hashlib
import json
import os
import zipfile
from pathlib import Path
from typing import Any

PUBLIC_RECORD_COUNT = 19
A = Path(__file__).resolve().parent
C = Path("C:/Users/NSDAA/CRYPTO")
FACTS = A.parent / "v3-r2-worker/observation/public-facts.json"
FACTS_SHA = "90785e55c673de1520146af4398c3ea0b7147aac845100009506832c8397f035"


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def durable_exact(path: Path, raw: bytes) -> None:
    if path.exists():
        if path.is_symlink() or path.read_bytes() != raw:
            raise ValueError("Existing public evidence differs; retained")
        return
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def reconstruct() -> dict[str, Any]:  # noqa: C901, PLR0912 -- Closed record codecs, no defaults or remote effects.
    raw = FACTS.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FACTS_SHA:
        raise ValueError("Original actual public capture changed")
    facts = json.loads(raw)
    result: dict[str, bytes] = {}
    aliases = {
        "bootstrap": "bootstrap-owner.json",
        "owner": "owner.json",
        "uncertainty": "uncertainty.json",
        "data_before": "trade-portal-data-before.json",
    }
    for label, record in facts["public_records"].items():
        if record["state"] != "READ":
            raise ValueError("Original public record unavailable; no fallback")
        body = record["public"]
        if label == "bootstrap":
            projected = body["namespaces"]
            full = facts["native_namespaces"]
            if (
                set(projected) != {"format", "mandatory", "time_interface_state_only"}
                or projected["format"] != full["format"]
                or projected["mandatory"] != full["mandatory"]
                or projected["time_interface_state_only"] != "LSTAT_ABSENT"
                or full["time_interface"]
                != {
                    "state": "LSTAT_ABSENT",
                    "paths": ["ns/time", "ns/time_for_children", "timens_offsets"],
                }
            ):
                raise ValueError("Projected namespace is not losslessly reconstructable")
            body = {**body, "namespaces": full}
        if label == "data_before" and body["reader_witness"] is not None:
            raise ValueError("Projected reader witness not recoverable; no invented fields")
        encoded = canonical(body)
        if hashlib.sha256(encoded).hexdigest() != record["sha256"]:
            raise ValueError("Canonical bytes do not match observed original SHA")
        name = aliases.get(label, label)
        if "/" in name or "\\" in name or not name.endswith(".json"):
            raise ValueError("Public record filename refused")
        result[name] = encoded
    if len(result) != PUBLIC_RECORD_COUNT:
        raise ValueError("Exact public record set required")
    output = A / "public-records-before"
    output.mkdir(exist_ok=True)
    for name, encoded in result.items():
        durable_exact(output / name, encoded)
    proof = {
        "origin": "RECONSTRUCTED_NOT_REMOTE_COPY",
        "facts_sha256": FACTS_SHA,
        "no_defaults_unknown_fields_or_success_census": True,
        "records": {
            n: {"bytes": len(v), "sha256": hashlib.sha256(v).hexdigest()} for n, v in result.items()
        },
    }
    durable_exact(output / "RECONSTRUCTION.json", canonical(proof))
    archive = A / "public-records-before.zip"
    if not archive.exists():
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as saved:
            for name in sorted(result):
                saved.write(output / name, name)
            saved.write(output / "RECONSTRUCTION.json", "RECONSTRUCTION.json")
    with archive.open("r+b") as stream:
        os.fsync(stream.fileno())
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None or len(saved.namelist()) != len(set(saved.namelist())):
            raise ValueError("Public record archive CRC/member mismatch")
        for name, encoded in result.items():
            if saved.read(name) != encoded or (output / name).read_bytes() != encoded:
                raise ValueError("Public record archived/source byte mismatch")
    report = {
        **proof,
        "archive": str(archive),
        "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "CRC_byte_verified_members": 20,
        "SSH_or_target_effects": False,
    }
    durable_exact(A / "PUBLIC-RECORDS-ARCHIVE.json", canonical(report))
    return report


if __name__ == "__main__":
    print(json.dumps(reconstruct()))
