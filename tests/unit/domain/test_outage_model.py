"""FN24/FN25 boot and outage data contracts; all timestamps and secrets are synthetic."""

import ast
from decimal import Decimal
from typing import Any, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.outage_model import (
    BootClass,
    OutageEvent,
    OutageEventKind,
    OutageRecord,
    OutageWindow,
    PositionState,
    ProtectionState,
    classify_boot,
)

D = Decimal
BOOT_A = "123e4567-e89b-12d3-a456-426614174000"
BOOT_B = "123e4567-e89b-12d3-a456-426614174001"


def test_boot_classification_process_and_host() -> None:
    assert classify_boot(BOOT_A, BOOT_A) is BootClass.PROCESS_RESTART
    assert classify_boot(BOOT_A, BOOT_B) is BootClass.HOST_REBOOT


@pytest.mark.parametrize("bad", ["", "not-a-uuid", BOOT_A.upper(), 1, None])
def test_invalid_boot_ids_are_refused(bad: object) -> None:
    with pytest.raises(ValueError, match="boot UUID"):
        classify_boot(cast("Any", bad), BOOT_A)


def test_window_is_closed_and_has_explicit_precision() -> None:
    window = OutageWindow(start_ms=1_000, end_ms=2_000, precision_s=10)
    assert window.duration_ms == 1_000
    assert window.contains(1_000)
    assert window.contains(1_999)
    assert window.contains(2_000)


def test_window_refuses_reversed_time_and_bad_precision() -> None:
    with pytest.raises(ValueError, match="after start_ms"):
        OutageWindow(start_ms=2_000, end_ms=1_000)
    with pytest.raises(ValueError, match="precision_s"):
        OutageWindow(start_ms=1_000, end_ms=2_000, precision_s=0)


def test_outage_end_accepts_recovery_and_gap_events() -> None:
    window = OutageWindow(start_ms=1_000, end_ms=2_000, precision_s=10)
    record = OutageRecord(
        boot_class=BootClass.PROCESS_RESTART,
        window=window,
        recovered_ms=window.end_ms,
        gap_events=(OutageEvent(kind=OutageEventKind.FILL, at_ms=window.end_ms),),
    )
    assert record.is_recovered
    assert window.contains(window.end_ms)


def _position(
    protection: ProtectionState = ProtectionState.VERIFIED, *, verified_at_ms: int = 1_500
) -> PositionState:
    return PositionState(
        symbol="BTCUSDT",
        quantity=D("0.5"),
        entry_price=D("40000"),
        mark_price=D("41000"),
        protection=protection,
        verified_at_ms=verified_at_ms if protection is ProtectionState.VERIFIED else None,
    )


def test_verified_position_requires_evidence_and_nonzero_native_values() -> None:
    assert _position().protection is ProtectionState.VERIFIED
    with pytest.raises(ValueError, match="verified_at_ms"):
        PositionState(
            symbol="BTCUSDT",
            quantity=D("1"),
            entry_price=D("40000"),
            mark_price=None,
            protection=ProtectionState.VERIFIED,
        )
    with pytest.raises(ValueError, match="must not be zero"):
        PositionState(
            symbol="BTCUSDT",
            quantity=D(0),
            entry_price=D("40000"),
            mark_price=None,
            protection=ProtectionState.UNKNOWN,
        )
    with pytest.raises(ValueError, match="finite Decimal"):
        PositionState(
            symbol="BTCUSDT",
            quantity=D("NaN"),
            entry_price=D("40000"),
            mark_price=None,
            protection=ProtectionState.UNKNOWN,
        )


def test_outage_record_distinguishes_unknown_from_known_empty() -> None:
    window = OutageWindow(start_ms=1_000, end_ms=2_000)
    unknown = OutageRecord(boot_class=BootClass.HOST_REBOOT, window=window)
    flat = OutageRecord(
        boot_class=BootClass.PROCESS_RESTART,
        window=window,
        positions_after=(),
        gap_events=(),
    )
    assert not unknown.is_recovered
    assert not unknown.all_protected
    assert flat.all_protected


def test_complete_outage_record_accepts_every_gap_event_kind() -> None:
    window = OutageWindow(start_ms=1_000, end_ms=2_000)
    events = tuple(
        OutageEvent(kind=kind, at_ms=1_100 + index * 100)
        for index, kind in enumerate(OutageEventKind)
    )
    record = OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=window,
        nvme_wait_ms=100,
        container_start_ms=1_050,
        protected_ms=1_600,
        recovered_ms=1_700,
        gap_events=events,
        positions_before=(_position(),),
        positions_after=(_position(),),
    )
    assert record.is_recovered
    assert record.all_protected
    assert len(record.gap_events or ()) == len(OutageEventKind)


def test_protection_evidence_cannot_postdate_recovery() -> None:
    window = OutageWindow(start_ms=1_000, end_ms=2_000)
    with pytest.raises(ValueError, match=r"verified_at_ms.*recovered_ms"):
        OutageRecord(
            boot_class=BootClass.HOST_REBOOT,
            window=window,
            recovered_ms=window.end_ms,
            positions_after=(
                PositionState(
                    symbol="BTCUSDT",
                    quantity=D("0.5"),
                    entry_price=D("40000"),
                    mark_price=D("41000"),
                    protection=ProtectionState.VERIFIED,
                    verified_at_ms=window.end_ms + 1,
                ),
            ),
        )


def test_post_outage_protection_evidence_must_come_from_the_recovery() -> None:
    """Pre-outage (stale) evidence must never make an after-position VERIFIED."""
    window = OutageWindow(start_ms=1_000, end_ms=2_000)
    stale = _position(verified_at_ms=window.start_ms - 1)
    with pytest.raises(ValueError, match="verified_at_ms must be inside the outage window"):
        OutageRecord(boot_class=BootClass.HOST_REBOOT, window=window, positions_after=(stale,))
    with pytest.raises(ValueError, match="verified_at_ms must be inside the outage window"):
        OutageRecord(
            boot_class=BootClass.HOST_REBOOT,
            window=window,
            positions_after=(_position(verified_at_ms=window.end_ms + 1),),
        )
    with pytest.raises(ValueError, match="verified_at_ms cannot precede container_start_ms"):
        OutageRecord(
            boot_class=BootClass.HOST_REBOOT,
            window=window,
            container_start_ms=1_200,
            positions_after=(_position(verified_at_ms=1_100),),
        )
    with pytest.raises(ValueError, match="verified_at_ms cannot be after recovered_ms"):
        OutageRecord(
            boot_class=BootClass.HOST_REBOOT,
            window=window,
            recovered_ms=1_700,
            positions_after=(_position(verified_at_ms=1_800),),
        )
    accepted = OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=window,
        container_start_ms=1_200,
        recovered_ms=1_700,
        positions_before=(stale,),
        positions_after=(_position(verified_at_ms=1_200), _position(verified_at_ms=1_700)),
    )
    assert accepted.all_protected
    assert accepted.positions_before == (stale,)


def test_temporal_inversions_and_out_of_window_events_are_refused() -> None:
    window = OutageWindow(start_ms=1_000, end_ms=2_000)
    with pytest.raises(ValueError, match="cannot precede protected_ms"):
        OutageRecord(
            boot_class=BootClass.HOST_REBOOT,
            window=window,
            protected_ms=1_600,
            recovered_ms=1_500,
        )
    with pytest.raises(ValueError, match="inside the outage window"):
        OutageRecord(
            boot_class=BootClass.HOST_REBOOT,
            window=window,
            gap_events=(OutageEvent(kind=OutageEventKind.FILL, at_ms=2_001),),
        )
    with pytest.raises(ValueError, match="chronologically ordered"):
        OutageRecord(
            boot_class=BootClass.HOST_REBOOT,
            window=window,
            gap_events=(
                OutageEvent(kind=OutageEventKind.FILL, at_ms=1_500),
                OutageEvent(kind=OutageEventKind.FUNDING, at_ms=1_400),
            ),
        )


def test_outage_model_is_stdlib_only() -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / "outage_model.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported <= {"re", "dataclasses", "decimal", "enum", "typing"}
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )
