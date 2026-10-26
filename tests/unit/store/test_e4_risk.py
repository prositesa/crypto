"""Actual P4 ports preserve seals, scope and native reservation ledger history."""

from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.state_support import state
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.store.repos.base import RepositoryConflictError, load_row
from trader.store.repos.models import RiskReservationRow
from trader.store.repos.reservations import ReservationRepository, exact_decimal
from trader.store.repos.risk import RiskAuditSink, SqlRiskStore
from trader.store.writer_thread import WriterThread
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditSink, RiskStore, RiskStoreError
from trader_domain.risk_records import (
    GENESIS_HASH,
    RecordKind,
    RiskCheckRecord,
    canonical_json,
    plain_object,
)
from trader_domain.risk_reservations import ReservationSpec, empty_ledger, reserve
from trader_domain.venues import VenueId


def test_real_risk_audit_sink_keeps_original_p4_seals_and_detached_records(
    owner: WriterThread,
) -> None:
    sink: AuditSink = RiskAuditSink(owner)
    record = RiskCheckRecord(
        record_kind=RecordKind.RISK_CHECK,
        at_utc_ns=1,
        prev_hash=GENESIS_HASH,
        book=RiskBook.LIVE,
        intent_id="ti_" + "0" * 26,
        intent={},
        verdict={},
    ).sealed()
    assert sink.head_hash() == GENESIS_HASH
    sink.append(record)
    sink.append(record)
    assert sink.head_hash() == record.record_hash
    rows = RiskAuditSink(owner).records()
    assert rows == (record,)
    assert rows[0] is not record
    with pytest.raises(ValueError, match=r"validation|hash|record"):
        sink.append(record.model_copy(update={"at_utc_ns": True}))
    assert sink.head_hash() == record.record_hash


def test_real_risk_store_roundtrip_keeps_scope_and_exact_rationals_without_live_authority(
    owner: WriterThread,
) -> None:
    store: RiskStore = SqlRiskStore(owner)
    native = state(durable=True)
    assert store.load(native.book) is None
    store.save(native.book, plain_object(native))
    observed = store.load(native.book)
    assert canonical_json(observed) == canonical_json(native)
    assert observed is not None
    assert "live_authorized" not in observed
    observed["status"] = "forged"
    assert plain_object(store.load(native.book))["status"] != "forged"
    assert store.is_durable() is True


def test_book_only_risk_load_refuses_multiple_venue_slots(owner: WriterThread) -> None:
    store = SqlRiskStore(owner)
    first = state(durable=True)
    second = state(durable=True, scope=RiskScope.of_venue(VenueId.BYBIT))
    store.save(first.book, plain_object(first))
    store.save(second.book, plain_object(second))
    with pytest.raises(RiskStoreError, match="EXPLICIT_SCOPE"):
        store.load(first.book)
    assert store.load_scope(first.book, first.scope) is not None
    assert store.load_scope(second.book, second.scope) is not None


def test_native_reservation_ledger_is_whole_book_cas_and_keeps_tombstones(
    owner: WriterThread,
) -> None:
    original = make_reservation(book=RiskBook.LIVE)
    spec = ReservationSpec(original, RiskScope.of_venue(VenueId.BINANCE))
    empty = empty_ledger(original.book)
    repository = ReservationRepository(owner)
    repository.keep(empty, expected_revision=None)
    ledger = reserve(empty, spec).ledger
    repository.keep(ledger, expected_revision=0)
    repository.keep(ledger, expected_revision=0)
    row = owner.call(
        lambda writer: load_row(writer, RiskReservationRow, (original.reservation_id,), owner.clock)
    )
    assert row is not None
    assert row.quantity == original.quantity
    assert row.worst_loss is None
    assert row.notional is None
    assert row.filled_num == "0"
    assert row.retained_num == "3"
    assert row.retained_den == "100"
    with pytest.raises(RepositoryConflictError):
        repository.keep(empty, expected_revision=ledger.revision)
    assert plain_object(repository.observation(original.book))["ledger_revision"] == ledger.revision


@pytest.mark.parametrize(
    ("value", "expected"),
    [(Fraction(1, 8), Decimal("0.125")), (Fraction(1, 5), Decimal("0.2")), (Fraction(1, 3), None)],
)
def test_nonterminating_native_quantity_is_never_rounded_into_money(
    value: Fraction, expected: Decimal | None
) -> None:
    assert exact_decimal(value) == expected
