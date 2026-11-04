"""Additive fixture DATA guards; original positive judge must still run afterwards."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import cast

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core_domain_data as codec  # noqa: E402 -- Pinned sibling, host and container use same bytes.


def event(rows: list[dict[str, object]], name: str) -> dict[str, object]:
    found = [row for row in rows if row.get("event") == name]
    codec.need(len(found) == 1)
    return found[0]


def measurement(core: list[dict[str, object]], reader_pin: str) -> dict[str, object]:
    row = event(core, "driver.core-measurement")
    codec.need(
        set(row) == {"event", "data", "frame_sha256", "reader_sha256", "measurement_process_reaped"}
    )
    codec.need(row["measurement_process_reaped"] is True and row["reader_sha256"] == reader_pin)
    value = codec.validate(row["data"], reader_pin)
    codec.need(hashlib.sha256(codec.encode(value, reader_pin)).hexdigest() == row["frame_sha256"])
    return value


def prepared_legacy(
    row: dict[str, object], value: dict[str, object], reader_pin: str
) -> dict[str, object]:
    codec.validate(value, reader_pin)
    codec.need(row["Core_measurement_identity"] == value["identity"])
    codec.need(
        row["Core_measurement_frame_sha256"]
        == hashlib.sha256(codec.encode(value, reader_pin)).hexdigest()
    )
    codec.need(row["domain_from_actual_frozen_Core_reader"] == value["time_namespace"])
    return {
        name: item
        for name, item in row.items()
        if name not in {"Core_measurement_identity", "Core_measurement_frame_sha256"}
    }


def project_and_verify(
    core: list[dict[str, object]], sbox: list[dict[str, object]], reader_pin: str
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    value = measurement(core, reader_pin)
    bound = event(core, "core.measurement-bound")
    codec.need(
        set(bound)
        == {
            "event",
            "identity",
            "boot_id",
            "time_namespace",
            "namespaces",
            "reader_sha256",
            "measurement_pid",
        }
    )
    codec.identity(bound["identity"])
    codec.need(bound["identity"] == event(core, "core.ready")["identity"])
    codec.need(bound["measurement_pid"] == cast("dict[str, object]", value["identity"])["pid"])
    for field in ("boot_id", "time_namespace", "namespaces", "reader_sha256"):
        codec.need(bound[field] == value[field])
    namespaces = cast("dict[str, object]", value["namespaces"])
    codec.need(event(core, "core.ready")["pid_namespace"] == namespaces["pid"])
    preflight = event(core, "core.installation-preflight")
    codec.need(preflight["kernel_boot_id"] == value["boot_id"])
    codec.need(preflight["kernel_time_namespace"] == value["time_namespace"])
    codec.need(preflight["reader_accepted"] is True)
    projected_core = [
        row
        for row in core
        if row.get("event") not in {"driver.core-measurement", "core.measurement-bound"}
    ]
    projected_sbox = [
        prepared_legacy(row, value, reader_pin) if row.get("event") == "fixture.prepared" else row
        for row in sbox
    ]
    # No old query/identity/cleanup result is changed or synthesized here.
    return projected_core, projected_sbox
