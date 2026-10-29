"""Router-down protection evidence remains factual and never grants readiness."""

from decimal import Decimal
from typing import Any

import pytest

from trader_domain.contract_family import ContractVenue
from trader_domain.guard_view import ProtectionState, ProtectionView, RouterDownView
from trader_domain.portal_view import AgeStatus
from trader_domain.venues import InstrumentKey


def instrument() -> InstrumentKey:
    return InstrumentKey(ContractVenue.USD_M, "BTCUSDT")


def verified() -> ProtectionView:
    return ProtectionView(
        instrument(),
        ProtectionState.VERIFIED,
        40,
        "fixture-v1",
        stop_price=Decimal("81518.60"),
        take_profit_prices=(Decimal("82760.00"),),
        verified_at_utc_ns=42,
        exchange_order_id="stop-fixture-1",
    )


def test_verified_protection_preserves_actual_evidence_and_freshness() -> None:
    view = RouterDownView((verified(),), 40, "fixture-v1", 42)
    assert view.verified_count == 1
    assert view.last_protect_verified_ns == 42
    assert view.freshness(41, 2).status is AgeStatus.FRESH
    assert view.freshness(42, 2).status is AgeStatus.STALE
    assert view.freshness(39, 2).status is AgeStatus.FUTURE


def test_pending_protection_does_not_invent_verification_or_ready_state() -> None:
    row = ProtectionView(
        instrument(),
        ProtectionState.PENDING,
        40,
        "fixture-v1",
        stop_price=Decimal("81518.60"),
        exchange_order_id="stop-pending",
    )
    view = RouterDownView((row,), 40, "fixture-v1")
    assert row.verified_at_utc_ns is None
    assert view.last_protect_verified_ns is None
    assert view.verified_count == 0
    assert not hasattr(view, "ready")


def test_missing_and_unknown_protection_require_explicit_reasons() -> None:
    missing = ProtectionView(
        instrument(), ProtectionState.MISSING, 40, "fixture-v1", reason="no stop read"
    )
    unknown = ProtectionView(
        instrument(), ProtectionState.UNKNOWN, 40, "fixture-v1", reason="unavailable"
    )
    assert missing.reason == "no stop read"
    assert unknown.reason == "unavailable"
    with pytest.raises(ValueError, match="missing protection needs a reason"):
        ProtectionView(instrument(), ProtectionState.MISSING, 40, "fixture-v1")
    with pytest.raises(ValueError, match="unknown protection needs an explicit reason"):
        ProtectionView(instrument(), ProtectionState.UNKNOWN, 40, "fixture-v1")


def test_verified_protection_requires_all_actual_fields() -> None:
    with pytest.raises(ValueError, match="verified protection requires"):
        ProtectionView(instrument(), ProtectionState.VERIFIED, 40, "fixture-v1")
    with pytest.raises(ValueError, match="pending protection cannot have a verification time"):
        ProtectionView(
            instrument(),
            ProtectionState.PENDING,
            40,
            "fixture-v1",
            verified_at_utc_ns=42,
        )


def test_last_verified_timestamp_must_match_the_actual_latest_row() -> None:
    with pytest.raises(ValueError, match="latest actual verification"):
        RouterDownView((verified(),), 40, "fixture-v1", 41)
    with pytest.raises(ValueError, match="latest actual verification"):
        RouterDownView((), 40, "fixture-v1", 42)


def test_duplicate_instruments_and_future_rows_are_refused() -> None:
    with pytest.raises(ValueError, match="duplicate instrument"):
        RouterDownView((verified(), verified()), 40, "fixture-v1", 42)
    with pytest.raises(ValueError, match="later than its view"):
        RouterDownView((verified(),), 39, "fixture-v1", 42)


def test_mutable_sequences_are_refused_so_a_view_stays_as_validated() -> None:
    prices: Any = [Decimal("82760.00")]
    with pytest.raises(TypeError, match="take_profit_prices must be a native tuple"):
        ProtectionView(
            instrument(),
            ProtectionState.PENDING,
            40,
            "fixture-v1",
            take_profit_prices=prices,
        )
    rows: Any = [verified()]
    with pytest.raises(TypeError, match="rows must be a native tuple"):
        RouterDownView(rows, 40, "fixture-v1", 42)


def test_verification_cannot_be_later_than_its_own_fact() -> None:
    def row(verified_at_utc_ns: int) -> ProtectionView:
        return ProtectionView(
            instrument(),
            ProtectionState.VERIFIED,
            40,
            "fixture-v1",
            stop_price=Decimal("81518.60"),
            verified_at_utc_ns=verified_at_utc_ns,
            exchange_order_id="stop-fixture-1",
        )

    assert row(40_999_999).verified_at_utc_ns == 40_999_999
    with pytest.raises(ValueError, match="verification is later than its fact"):
        row(41_000_000)


def test_invalid_decimal_time_and_source_values_are_refused() -> None:
    with pytest.raises(ValueError, match="positive finite Decimal"):
        ProtectionView(
            instrument(),
            ProtectionState.PENDING,
            40,
            "fixture-v1",
            stop_price=Decimal(0),
        )
    with pytest.raises(ValueError, match="non-negative integer timestamp"):
        ProtectionView(instrument(), ProtectionState.PENDING, -1, "fixture-v1")
    with pytest.raises(ValueError, match="source_version"):
        ProtectionView(instrument(), ProtectionState.PENDING, 40, " ")
