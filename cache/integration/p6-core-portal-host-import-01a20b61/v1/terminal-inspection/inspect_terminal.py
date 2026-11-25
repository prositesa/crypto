"""Read only the fixed completed component receipt and finite original metadata.

No product import, native judge, cleanup, retry, SSH or acceptance decision exists.
The entry refuses before reading active-run output unless the original receipt
is TERMINAL. Unknown archive content is listed and remains unread.
"""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- CACHE read-only terminal metadata inspector.
import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

C = Path("C:/Users/NSDAA/CRYPTO")
LABEL = "DIAG-P6-CORE-PORTAL-6648-TEST-20261125"
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
OUTPUT = (
    C
    / ".cache/integration/p6-default-native-control-01a20b61"
    / "v6-core-portal-host-import-current/runs"
    / LABEL
)
RECEIPTS = C / ".cache/integration/receipts"
NATIVE = C / ".cache/linux-gate" / LABEL
FROZEN = C / ".cache/integration/frozen" / LABEL
LEAVES = frozenset(
    {
        "summary.json",
        "result.json",
        "source-guard.json",
        "creation.json",
        "namespace-census.json",
        "precondition-census.json",
        "root-role.log",
        "root-role-cleanup.log",
    }
)
WORKFLOW = frozenset(
    {
        "operation.json",
        "load-memory-before.json",
        "load-memory-during.json",
        "load-memory-after.json",
        "during-stage.json",
    }
)
WORKFLOW_LEAF_DEPTH = 2
NATIVE_COPY_LEAF_DEPTH = 4
FROZEN_LEAF_DEPTH = 3


def _object(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise TypeError("Original metadata is not an object")
    return value


def _pin(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _source(name: str) -> Path | None:
    """Map only original finite log/metadata names before reading any member."""
    parts = PurePosixPath(name).parts
    if name in {f"receipts/{LABEL}{s}" for s in (".json", ".stdout.txt", ".stderr.txt")}:
        return RECEIPTS / parts[-1]
    if parts[:1] == ("workflow",):
        if len(parts) == WORKFLOW_LEAF_DEPTH and (
            parts[1] in WORKFLOW or re.fullmatch(r"during-unmeasured-[1-9][0-9]*\.json", parts[1])
        ):
            return OUTPUT / parts[1]
        if (
            len(parts) == NATIVE_COPY_LEAF_DEPTH
            and parts[1] == "native-raw"
            and re.fullmatch(r"run-[0-9]+", parts[2])
            and parts[3] in LEAVES
        ):
            return OUTPUT.joinpath(*parts[1:])
    if parts[:1] == ("linux-gate",):
        if len(parts) == WORKFLOW_LEAF_DEPTH and parts[1] == "receipt.json":
            return FROZEN / ".cache/linux-gate" / LABEL / parts[1]
        if (
            len(parts) == FROZEN_LEAF_DEPTH
            and re.fullmatch(r"run-[0-9]+", parts[1])
            and parts[2] in LEAVES
        ):
            return FROZEN.joinpath(".cache/linux-gate", LABEL, *parts[1:])
    return None


def inspect_terminal() -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- One read-only finite original evidence pass.
    receipt_raw = (RECEIPTS / (LABEL + ".json")).read_bytes()
    receipt = _object(receipt_raw)
    if receipt.get("state") != "TERMINAL":
        raise RuntimeError("Original receipt is not TERMINAL; active run is not inspected")
    terminal = _object((OUTPUT / "terminal.json").read_bytes())
    archive_record = _object((OUTPUT / "archive.json").read_bytes())
    archive = C / ".cache/integration/run-logs" / (LABEL + ".zip")
    if Path(archive_record["archive"]).resolve() != archive.resolve():
        raise RuntimeError("Original archive path differs from the fixed label")
    digest = _pin(archive.read_bytes())
    if digest != archive_record["sha256"]:
        raise RuntimeError("Original archive SHA256 differs")
    records: dict[str, Any] = {}
    summaries: dict[str, Any] = {}
    traces: dict[str, str] = {}
    unread: list[str] = []
    raw_receipt_in_archive = False
    with zipfile.ZipFile(archive) as saved:
        names = saved.namelist()
        if len(names) != len(set(names)):
            raise RuntimeError("Original archive contains duplicate members")
        for name in names:
            source = _source(name)
            if source is None:
                unread.append(name)
                continue
            raw = saved.read(name)  # zipfile checks this member's actual CRC.
            row: dict[str, Any] = {"bytes": len(raw), "sha256": _pin(raw), "CRC_verified": True}
            if source.is_file():
                row["source_byte_equal"] = source.read_bytes() == raw
                if row["source_byte_equal"] is not True:
                    raise RuntimeError("Original archived/source bytes differ: " + name)
            else:
                row["source_byte_equal"] = "SOURCE_ABSENT_NO_CAUSE_INFERRED"
            parts = PurePosixPath(name).parts
            if parts[:2] == ("workflow", "native-raw"):
                canonical = NATIVE.joinpath(*parts[2:])
                row["canonical_byte_equal"] = canonical.read_bytes() == raw
                if row["canonical_byte_equal"] is not True:
                    raise RuntimeError("Original canonical/native copy differs: " + name)
            if name == f"receipts/{LABEL}.json":
                raw_receipt_in_archive = raw == receipt_raw
                if not raw_receipt_in_archive:
                    raise RuntimeError("Original raw receipt differs from archived bytes")
            if parts[-1] in {"summary.json", "result.json", "source-guard.json", "creation.json"}:
                summaries[name] = _object(raw)
            if parts[-1].endswith(".log") or name == f"receipts/{LABEL}.stderr.txt":
                text = raw.decode("utf-8", errors="replace")
                start = text.find("Traceback (most recent call last):")
                if start >= 0:
                    traces[name] = text[start:]
            records[name] = row
    if not raw_receipt_in_archive:
        raise RuntimeError("Original raw receipt is absent from the archive")
    source_summary = {
        name: {
            key: value.get(key)
            for key in (
                "verdict",
                "qualification",
                "findings",
                "namespace_removed",
                "complete",
                "machine",
                "head",
                "source_head",
                "held",
                "target",
                "run",
                "steps",
                "pytest_leg_accepted",
                "phase_accepted",
            )
            if key in value
        }
        for name, value in summaries.items()
    }
    raw_counts = {}
    for name, value in summaries.items():
        control = value.get("root_control")
        if not isinstance(control, dict):
            continue
        raw_counts[name] = {
            key: control.get(key)
            for key in ("source_files", "payload_files", "cleanup", "roles", "auxiliary_controls")
            if key in control
        }
    return {
        "scope": "READ_ONLY_ORIGINAL_COMPLETED_COMPONENT_FACTS_NO_NEW_VERDICT",
        "label": LABEL,
        "expected_source_head": HEAD,
        "archive_sha256": digest,
        "unique_members": len(records) + len(unread),
        "CRC_and_source_bytes_verified_selected_members": records,
        "unread_unknown_members": unread,
        "all_archive_member_CRC_verified": not unread,
        "receipt_raw": receipt,
        "wrapper_terminal_raw": terminal,
        "original_raw_fields": source_summary,
        "original_control_counts_and_roles_raw": raw_counts,
        "exact_traceback_suffixes_from_finite_logs": traces,
        "new_acceptance_cleanup_retry_probe_or_native_action": False,
    }


if __name__ == "__main__":
    print(json.dumps(inspect_terminal(), indent=2))
