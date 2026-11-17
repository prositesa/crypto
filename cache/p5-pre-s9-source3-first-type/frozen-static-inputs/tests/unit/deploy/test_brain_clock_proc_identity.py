"""Synthetic stat DATA tests for the narrow proc-root identity projection.

These tests confer no native UID, procfs, peer liveness, CLOCK stamp or readiness.
The real coordinator's identity encoder is used without replacing a native reader.
"""

# ruff: noqa: INP001 -- Existing standalone deploy test namespace.
from __future__ import annotations

import os
from typing import cast

import pytest
from deploy.router import brain_clock_probe as probe
from deploy.router import brain_startup_coordinator as coordinator


def _rows() -> tuple[os.stat_result, ...]:
    return (
        os.stat_result((0o40555, 101, 7, 80, 0, 0, 0, 0, 0, 0)),
        os.stat_result((0o40555, 202, 7, 9, 1120, 1120, 0, 0, 0, 0)),
        os.stat_result((0o40555, 303, 7, 2, 1120, 1120, 0, 0, 0, 0)),
    )


def _changed(info: os.stat_result, index: int) -> os.stat_result:
    values = list(info)
    values[index] += 1
    return os.stat_result(values)


def _identities(infos: tuple[os.stat_result, ...]) -> tuple[tuple[int, ...], ...]:
    # A module's actual pure encoder is a static Protocol view, not a native fact.
    return probe._peer_stat_identities(cast("probe.Guard", coordinator), infos)


def test_proc_root_process_counter_does_not_replace_structural_identity() -> None:
    rows = _rows()
    baseline = _identities(rows)
    changed = (_changed(rows[0], 3), *rows[1:])
    assert _identities(changed) == baseline
    assert tuple(map(len, baseline)) == (5, 6, 6)
    assert baseline[0] == coordinator._clock_identity(rows[0])[:5]
    assert baseline[1:] == tuple(coordinator._clock_identity(row) for row in rows[1:])


@pytest.mark.parametrize("field_index", [0, 1, 2, 4, 5])
def test_proc_root_device_inode_mode_and_credentials_still_fence_identity(
    field_index: int,
) -> None:
    rows = _rows()
    assert _identities((_changed(rows[0], field_index), *rows[1:])) != _identities(rows)


@pytest.mark.parametrize("row_index", [1, 2])
def test_original_peer_and_namespace_link_counts_still_fence_identity(row_index: int) -> None:
    rows = _rows()
    changed = list(rows)
    changed[row_index] = _changed(rows[row_index], 3)
    assert _identities(tuple(changed)) != _identities(rows)


@pytest.mark.parametrize("row_index", [1, 2])
@pytest.mark.parametrize("field_index", [0, 1, 2, 4, 5])
def test_original_peer_and_namespace_other_identity_fields_stay_fenced(
    row_index: int, field_index: int
) -> None:
    rows = _rows()
    changed = list(rows)
    changed[row_index] = _changed(rows[row_index], field_index)
    assert _identities(tuple(changed)) != _identities(rows)
