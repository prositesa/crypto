"""Actual P4 ports preserve seals, scope and native reservation ledger history."""

from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.state_support import state
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.store import WriterConnection
from trader.store.audit_db import AuditLog
from trader.store.repos import risk as risk_repository
from trader.store.repos.base import RepositoryConflictError, insert_pending, load_row
from trader.store.repos.models import Record, RiskReservationRow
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
    RiskStateRecord,
    canonical_json,
    plain_object,
)
from trader_domain.risk_reservations import ReservationSpec, empty_ledger, reserve
from trader_domain.risk_state import RiskState, to_record
from trader_domain.venues import VenueId


def audit_state(owner: WriterThread, native: RiskState) -> RiskStateRecord:
    sink = RiskAuditSink(owner)
    record = to_record(native, at_utc_ns=owner.clock.now_utc_ns(), prev_hash=sink.head_hash())
    sink.append(record)
    return record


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
    audit_state(owner, native)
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
    audit_state(owner, first)
    store.save(first.book, plain_object(first))
    audit_state(owner, second)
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


def test_native_reservation_ledger_stale_writer_loses_whole_book_cas(owner: WriterThread) -> None:
    """A valid successor built by a writer that read an older ledger is refused, not merged."""
    original = make_reservation(book=RiskBook.LIVE)
    other = make_reservation(book=RiskBook.LIVE, reservation_id="rsv-2")
    venue = RiskScope.of_venue(VenueId.BINANCE)
    empty = empty_ledger(original.book)
    repository = ReservationRepository(owner)
    repository.keep(empty, expected_revision=None)
    first = reserve(empty, ReservationSpec(original, venue)).ledger
    assert first.revision == 1
    repository.keep(first, expected_revision=0)
    second = reserve(first, ReservationSpec(other, venue)).ledger
    assert second.revision == 2
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    with pytest.raises(RepositoryConflictError, match=r"^RESERVATION_LEDGER_CAS_LOST$"):
        repository.keep(second, expected_revision=0)
    assert plain_object(repository.observation(original.book))["ledger_revision"] == 1
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
    assert (
        owner.call(lambda writer: load_row(writer, RiskReservationRow, ("rsv-2",), owner.clock))
        is None
    )
    repository.keep(second, expected_revision=1)
    assert plain_object(repository.observation(original.book))["ledger_revision"] == 2


@pytest.mark.parametrize(
    ("value", "expected"),
    [(Fraction(1, 8), Decimal("0.125")), (Fraction(1, 5), Decimal("0.2")), (Fraction(1, 3), None)],
)
def test_nonterminating_native_quantity_is_never_rounded_into_money(
    value: Fraction, expected: Decimal | None
) -> None:
    assert exact_decimal(value) == expected


def test_sql_state_materialization_refuses_unpaired_raw_state_without_writing(
    owner: WriterThread,
) -> None:
    native = state(durable=True)
    store = SqlRiskStore(owner)
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    with pytest.raises(RiskStoreError, match="AUDITED_STATE_REQUIRED"):
        store.save(native.book, plain_object(native))
    assert store.load(native.book) is None
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
    assert RiskAuditSink(owner).head_hash() == GENESIS_HASH


def test_sql_state_materialization_refuses_changed_working_limits_without_audited_r8_state(
    owner: WriterThread,
) -> None:
    native = state(durable=True)
    record = audit_state(owner, native)
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    changed = plain_object(native)
    working = changed["working"]
    assert isinstance(working, dict)
    working["risk_per_trade"] = str(native.working.risk_per_trade * 2)
    with pytest.raises(RiskStoreError, match="AUDITED_STATE_REQUIRED"):
        SqlRiskStore(owner).save(native.book, changed)
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
    assert RiskAuditSink(owner).head_hash() == record.record_hash


def test_sql_state_materialization_keeps_latest_scope_record_and_never_reappends_r8(
    owner: WriterThread,
) -> None:
    original = state(durable=True)
    audit_state(owner, original)
    latest = state(durable=True, now_ns=original.last_observed_ns + 1)
    record = audit_state(owner, latest)
    store = SqlRiskStore(owner)
    before = RiskAuditSink(owner).records()
    with pytest.raises(RiskStoreError, match="AUDITED_STATE_REQUIRED"):
        store.save(original.book, plain_object(original))
    store.save(latest.book, plain_object(latest))
    saved = store.load_scope(latest.book, latest.scope)
    assert canonical_json(saved) == canonical_json(latest)
    assert RiskAuditSink(owner).records() == before
    assert RiskAuditSink(owner).head_hash() == record.record_hash
    store.save(latest.book, plain_object(latest))
    assert RiskAuditSink(owner).records() == before
    assert owner.call(
        lambda writer: writer.query(
            "SELECT COUNT(*) FROM audit_log WHERE action=?", ("RISK_STATE_MATERIALIZED",)
        )
    ) == [(1,)]


def test_sql_state_save_reads_only_the_risk_records_after_its_verified_one(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P5 RiskDelta: save no longer re-reads and re-chains every P4 record of the history."""
    native = state(durable=True)
    audit_state(owner, native)
    store = SqlRiskStore(owner)
    store.save(native.book, plain_object(native))  # the writer's first save reads the chain once
    seen: list[str] = []
    adapter = risk_repository._ADAPTER

    class Counting:
        def validate_json(self, data: str, *, strict: bool) -> object:
            seen.append(data)
            return adapter.validate_json(data, strict=strict)

    monkeypatch.setattr(risk_repository, "_ADAPTER", Counting())
    for step in range(1, 4):
        latest = state(durable=True, now_ns=native.last_observed_ns + step)
        audit_state(owner, latest)
        seen.clear()
        store.save(latest.book, plain_object(latest))
        assert len(seen) == 1  # only the one record appended since this writer's last save
        saved = store.load_scope(latest.book, latest.scope)
        assert canonical_json(saved) == canonical_json(latest)
    with pytest.raises(RiskStoreError, match="AUDITED_STATE_REQUIRED"):
        store.save(native.book, plain_object(native))  # an older state is still refused


def test_sql_state_effect_failure_rolls_back_only_materialization_and_keeps_r8_record(
    owner: WriterThread,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    native = state(durable=True)
    record = audit_state(owner, native)
    store = SqlRiskStore(owner)
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    actual_insert = insert_pending

    def failed(writer: WriterConnection, row: Record, sequence: int) -> None:
        actual_insert(writer, row, sequence)
        raise OSError("synthetic after materialized state insert")

    with monkeypatch.context() as patch:
        patch.setattr(risk_repository, "insert_pending", failed)
        with pytest.raises(RiskStoreError, match="DB_RISK_SAVE_FAILED"):
            store.save(native.book, plain_object(native))
    assert store.load(native.book) is None
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
    assert RiskAuditSink(owner).head_hash() == record.record_hash
    store.save(native.book, plain_object(native))
    assert canonical_json(store.load(native.book)) == canonical_json(native)
    assert RiskAuditSink(owner).records() == (record,)
