"""Original FULL row/history mechanics; exchange inputs are declared DATA only."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution.test_ownership_supplier import _absence_codec_data, ownership_rig
from tests.unit.execution.test_venue_models import position, scope
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from tests.unit.store.e4_support import repository
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import RepositoryConflictError, load_row
from trader.store.repos.models import PositionRow
from trader.store.repos.portfolio import PortfolioRepository
from trader.store.repos.recon_positions import NativeReportedPositions
from trader.store.writer_thread import WriterThread
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import MarginType, VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection


def apply(
    owner: WriterThread,
    expected: tuple[PositionRow, ...],
    reported: tuple[VenuePosition, ...],
    *,
    supplier: NativeReportedPositions | None = None,
    scopes: tuple[VenueScope, ...] | None = None,
) -> tuple[PositionRow, ...]:
    pending = NativeReportedPositions(owner) if supplier is None else supplier
    captured = owner.clock.now_utc_ns()
    assert type(captured) is int

    def write(writer: WriterConnection) -> tuple[PositionRow, ...]:
        with writer.transaction():
            return pending.pending(
                writer,
                RiskBook.LIVE,
                VenueId.BINANCE,
                (scope(),) if scopes is None else scopes,
                expected,
                reported,
                captured,
            )

    return owner.call(write)


def read(owner: WriterThread, symbol: str = "BTCUSDT") -> PositionRow | None:
    return owner.call(
        lambda writer: load_row(
            writer, PositionRow, ("LIVE", "BINANCE", "USD_M", symbol), owner.clock
        )
    )


def audit_count(owner: WriterThread) -> int:
    return owner.call(lambda writer: AuditLog(writer, owner.clock).verify().sequence)


@pytest.mark.parametrize("quantity", [Decimal("-2.50"), Decimal(0), Decimal("3.125")])
def test_report_preserves_signed_native_values_and_unknown_fields(
    owner: WriterThread, quantity: Decimal
) -> None:
    report = position(signed_quantity=quantity, unrealized_pnl=Decimal("-9.25"))
    (row,) = apply(owner, (), (report,))
    assert row.signed_qty == quantity
    assert row.unrealized_pnl == Decimal("-9.25")
    assert row.entry_price is row.mark_price is row.liquidation_price is None
    assert row.leverage is None
    assert row.update_time_ms is None
    assert row.owned_trade_id is None
    assert row.margin_type == "UNKNOWN"
    assert row.revision == 1
    assert read(owner) == row
    assert audit_count(owner) == 1


def test_replacement_preserves_owned_trade_and_exact_reported_nulls(owner: WriterThread) -> None:
    original = PortfolioRepository(owner).position(
        position(
            signed_quantity=Decimal(2),
            entry_price=Decimal(100),
            mark_price=Decimal(110),
            liquidation_price=Decimal(70),
            leverage=3,
            margin_type=MarginType.ISOLATED,
            unrealized_pnl=Decimal(20),
            update_time_ms=123,
        ),
        expected_revision=None,
    )
    owned = PositionRow.model_validate(
        {**vars(original), "owned_trade_id": "declared-existing-owner", "revision": 2}, strict=True
    )
    repository(owner).replace(owned, expected_revision=1, event_kind=None)
    (row,) = apply(owner, (owned,), (position(signed_quantity=Decimal(-1)),))
    assert row.owned_trade_id == owned.owned_trade_id
    assert row.revision == 3
    assert row.signed_qty == -1
    assert row.entry_price is row.mark_price is row.liquidation_price is None
    assert row.leverage is row.unrealized_pnl is None
    assert row.update_time_ms is None
    assert row.margin_type == "UNKNOWN"
    assert read(owner) == row


def test_identical_report_keeps_revision_timestamp_and_audit(owner: WriterThread) -> None:
    report = position(signed_quantity=Decimal(1))
    (first,) = apply(owner, (), (report,))
    count = audit_count(owner)
    assert apply(owner, (first,), (report,)) == (first,)
    assert audit_count(owner) == count
    assert read(owner) == first


def test_captured_corrected_utc_is_not_compared_with_raw_store_clock(owner: WriterThread) -> None:
    """The caller owns cut authority; this positive-offset timestamp is only row DATA."""
    pending = NativeReportedPositions(owner)
    native_cut = owner.clock.now_utc_ns() + 2_000_000_000

    def write(writer: WriterConnection) -> tuple[PositionRow, ...]:
        with writer.transaction():
            return pending.pending(
                writer, RiskBook.LIVE, VenueId.BINANCE, (scope(),), (), (position(),), native_cut
            )

    (row,) = owner.call(write)
    assert row.ts_utc_ns == native_cut > owner.clock.now_utc_ns()
    assert read(owner) == row


@pytest.mark.parametrize("invalid_utc", [-1, True, 1 << 63, "1"])
def test_corrected_cut_data_keeps_original_strict_sql_count_bounds(
    owner: WriterThread, invalid_utc: object
) -> None:
    pending = NativeReportedPositions(owner)

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            with pytest.raises(RepositoryConflictError, match="RECON_POSITIONS_INPUT_REFUSED"):
                pending.pending(
                    writer,
                    RiskBook.LIVE,
                    VenueId.BINANCE,
                    (scope(),),
                    (),
                    (position(),),
                    cast("int", invalid_utc),
                )
            assert writer.query("SELECT COUNT(*) FROM position") == [(0,)]
            assert writer.query("SELECT COUNT(*) FROM audit_log") == [(0,)]

    owner.call(write)


def test_missing_report_never_deletes_or_infers_flat_and_other_scope_is_untouched(
    owner: WriterThread,
) -> None:
    btc, eth = (
        position(signed_quantity=Decimal(2)),
        position(key=InstrumentKey(ContractVenue.USD_M, "ETHUSDT"), signed_quantity=Decimal(-4)),
    )
    initial = apply(owner, (), (btc, eth))
    foreign = PortfolioRepository(owner).position(
        position(
            scope=scope(ContractVenue.BYBIT_LINEAR),
            key=InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
            signed_quantity=Decimal(9),
        ),
        expected_revision=None,
    )
    changed = position(signed_quantity=Decimal(3))
    final = apply(owner, initial, (changed,))
    assert final[0].signed_qty == 3
    assert final[1] == initial[1]
    assert read(owner, "ETHUSDT") == initial[1]
    assert (
        owner.call(
            lambda writer: load_row(
                writer, PositionRow, ("LIVE", "BYBIT", "BYBIT_LINEAR", "BTCUSDT"), owner.clock
            )
        )
        == foreign
    )
    count = audit_count(owner)
    assert apply(owner, final, ()) == final
    assert audit_count(owner) == count


@pytest.mark.parametrize("fault", ["missing-row", "stale-content", "duplicate-row", "foreign-book"])
def test_complete_prior_cas_refuses_before_any_effect(owner: WriterThread, fault: str) -> None:
    (first,) = apply(owner, (), (position(),))
    expected: tuple[PositionRow, ...] = (first,)
    if fault == "missing-row":
        expected = ()
    elif fault == "duplicate-row":
        expected = (first, first)
    else:
        changed: dict[str, object] = (
            {"signed_qty": Decimal(999)} if fault == "stale-content" else {"book": RiskBook.PAPER}
        )
        expected = (PositionRow.model_validate({**vars(first), **changed}, strict=True),)
    count = audit_count(owner)
    with pytest.raises(RepositoryConflictError, match="RECON_POSITIONS_"):
        apply(owner, expected, (position(signed_quantity=Decimal(5)),))
    assert read(owner) == first
    assert audit_count(owner) == count


@pytest.mark.parametrize("fault", ["duplicate-report", "foreign-segment", "foreign-book"])
def test_all_report_scopes_are_validated_before_any_audit(owner: WriterThread, fault: str) -> None:
    good = position()
    if fault == "duplicate-report":
        reports = (good, good)
    elif fault == "foreign-book":
        reports = (good, position(scope=scope(book=RiskBook.PAPER)))
    else:
        reports = (
            good,
            position(
                scope=scope(ContractVenue.BYBIT_LINEAR),
                key=InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"),
            ),
        )
    with pytest.raises(RepositoryConflictError, match="RECON_POSITIONS_REPORT_SCOPE_REFUSED"):
        apply(owner, (), reports)
    assert read(owner) is None
    assert audit_count(owner) == 0


def test_rejection_caught_inside_transaction_still_has_no_earlier_valid_row_effect(
    owner: WriterThread,
) -> None:
    pending = NativeReportedPositions(owner)
    good = position()
    bad = position(key=InstrumentKey(ContractVenue.USD_M, "ETHUSDT"))
    vars(bad)["signed_quantity"] = "not a native Decimal"

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            with pytest.raises(ValueError, match="Decimal"):
                pending.pending(
                    writer,
                    RiskBook.LIVE,
                    VenueId.BINANCE,
                    (scope(),),
                    (),
                    (good, bad),
                    1,
                )
            assert writer.query("SELECT COUNT(*) FROM position") == [(0,)]
            assert writer.query("SELECT COUNT(*) FROM audit_log") == [(0,)]

    owner.call(write)


def test_caller_rollback_removes_rows_and_their_audit_together(owner: WriterThread) -> None:
    pending = NativeReportedPositions(owner)

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            pending.pending(
                writer, RiskBook.LIVE, VenueId.BINANCE, (scope(),), (), (position(),), 1
            )
            assert writer.query("SELECT COUNT(*) FROM position") == [(1,)]
            raise RuntimeError("declared owner rollback")

    with pytest.raises(RuntimeError, match="declared owner rollback"):
        owner.call(write)
    assert read(owner) is None
    assert audit_count(owner) == 0


def test_active_original_writer_and_clock_are_required(owner: WriterThread) -> None:
    pending = NativeReportedPositions(owner)
    with pytest.raises(RepositoryConflictError, match="NATIVE_TRANSACTION_REQUIRED"):
        owner.call(
            lambda writer: pending.pending(
                writer, RiskBook.LIVE, VenueId.BINANCE, (scope(),), (), (position(),), 1
            )
        )
    original_clock = owner.clock
    from trader_domain.clock import ManualClock  # noqa: PLC0415 - explicit foreign equal clock

    owner.clock = ManualClock(original_clock.now_utc_ns())
    try:
        with pytest.raises(RepositoryConflictError, match="NATIVE_TRANSACTION_REQUIRED"):
            apply(owner, (), (position(),), supplier=pending)
    finally:
        owner.clock = original_clock
    assert audit_count(owner) == 0


def test_another_real_full_writer_cannot_borrow_the_supplier(
    owner: WriterThread, tmp_path: Path
) -> None:
    pending = NativeReportedPositions(owner)
    foreign_dir = tmp_path / "foreign"
    foreign_dir.mkdir()
    other = WriterThread(core_database_settings(foreign_dir), owner.clock)
    try:
        with pytest.raises(RepositoryConflictError, match="NATIVE_TRANSACTION_REQUIRED"):
            apply(other, (), (position(),), supplier=pending)
        assert audit_count(other) == 0
        assert read(other) is None
        assert audit_count(owner) == 0
    finally:
        other.close()


@pytest.mark.parametrize("fault", ["empty", "duplicate", "foreign-venue", "foreign-book"])
def test_declared_scope_set_is_closed_and_unambiguous(owner: WriterThread, fault: str) -> None:
    scopes: tuple[VenueScope, ...]
    if fault == "empty":
        scopes = ()
    elif fault == "duplicate":
        scopes = (scope(), scope())
    elif fault == "foreign-venue":
        scopes = (scope(ContractVenue.BYBIT_LINEAR),)
    else:
        scopes = (scope(book=RiskBook.PAPER),)
    with pytest.raises(RepositoryConflictError, match="RECON_POSITIONS_SCOPE_REFUSED"):
        apply(owner, (), (position(),), scopes=scopes)
    assert audit_count(owner) == 0


def test_real_report_supersedes_derived_absence_even_when_business_values_equal(
    tmp_path: Path,
) -> None:
    """Synthetic absence DATA exercises actual paired audit/history, not pass custody."""
    with ownership_rig(tmp_path, observe=False) as rig:
        owner = rig.runtime.journal.owner
        repo = repository(owner)
        data = _absence_codec_data()
        before = PositionRow.model_validate(
            {**vars(data.before), "ts_utc_ns": rig.clock.now_utc_ns()}, strict=True
        )
        repo.insert(before, event_kind=None)
        projection = PositionRow.model_validate(
            {**vars(data.projection), "ts_utc_ns": rig.clock.now_utc_ns()}, strict=True
        )

        def absence(writer: WriterConnection) -> None:
            with writer.transaction():
                [(sequence,)] = writer.query("SELECT audit_seq FROM position")
                assert type(sequence) is int
                proof = replace(
                    data,
                    before=before,
                    projection=projection,
                    before_audit_sequence=sequence,
                    as_of_utc_ns=projection.ts_utc_ns,
                )
                reference = rig.intents.position_absence_pending(writer, proof)
                AuditLog(writer, rig.clock).append_pending(
                    "reconciliation.native.full_pass",
                    {
                        "format": "trader.native-reconciliation-publication.v1",
                        "native_pass_sha256": proof.native_pass_sha256,
                        "financial_before_sha256": proof.financial_before_sha256,
                        "financial_after_sha256": proof.financial_after_sha256,
                        "position_absence_effects": [reference],
                    },
                    AuditContext("SYSTEM", "test.reported-position-data", RiskBook.LIVE),
                )

        owner.call(absence)
        financial = rig.financial.repository.financial_snapshot()
        prior = rig.intents.ownership_snapshot(RiskBook.LIVE, financial)
        assert prior.positions == (projection,)
        assert prior.position_history[-1].absence is not None
        report = position(family=ContractFamily.CRYPTO_PERPETUAL)
        (actual,) = apply(owner, (projection,), (report,))
        assert actual.signed_qty == projection.signed_qty == 0
        assert actual.revision == projection.revision + 1
        after = rig.intents.ownership_snapshot(RiskBook.LIVE, financial)
        assert after.positions == (actual,)
        assert after.position_history[-1].row == actual
        assert after.position_history[-1].absence is None
        count = audit_count(owner)
        assert apply(owner, (actual,), (report,)) == (actual,)
        assert audit_count(owner) == count
