"""Real SQL amend identity persistence/rollback; observed rows are synthetic DATA."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - fixture registration
from trader.store import DatabaseSettings, WriterConnection
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.journal_db import DbJournal
from trader.store.migrate import paper_database_settings
from trader.store.repos import amendments
from trader.store.repos.amendments import AmendmentRepository
from trader.store.repos.base import effect_hash, insert_pending, load_row
from trader.store.repos.models import OrderRow, Record
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import plain_object
from trader_domain.venue_models import AmendRequest, VenueScope
from trader_domain.venues import InstrumentKey


def observed(owner: WriterThread, **changes: object) -> OrderRow:
    original = DbJournal(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).initial_order(make_record())
    row = OrderRow.model_validate(
        {
            **vars(original),
            "order_id": "123",
            "order_type": "LIMIT",
            "price": Decimal(100),
            "state": "ACKED",
            "last_source": "Q",
            "last_exchange_T": 1000,
            **changes,
        },
        strict=True,
    )
    # Order rows keep their own writers; the generic Repository refuses them. This synthetic
    # observation uses the same audited ROW_INSERT shape through the native row primitive.
    context = AuditContext("SYSTEM", "synthetic.observation", RiskBook.LIVE)
    payload = {
        "table": "order",
        "key": (row.client_id,),
        "after": plain_object(row),
        "effect_hash": effect_hash(row),
    }

    def write(writer: WriterConnection) -> None:
        with writer.transaction():
            audit = AuditLog(writer, owner.clock).append_pending("ROW_INSERT", payload, context)
            insert_pending(writer, row, audit.sequence)

    owner.call(write)
    return row


def change(row: OrderRow, **updates: object) -> AmendRequest:
    return AmendRequest.model_validate(
        {
            "scope": VenueScope(book=row.book, venue_id=row.venue_id, segment=row.venue),
            "key": InstrumentKey(row.venue, row.symbol),
            "dispatch_key": DispatchKey(row.intent_id, DispatchPurpose.AMEND, 0, 0),
            "client_id": row.client_id,
            "venue_order_id": None,
            "quantity": None,
            "price": Decimal(101),
            "envelope": None,
            **updates,
        },
        strict=True,
    )


def test_amend_counter_uses_real_chain_and_retries_never_allocate_a_second_identity(
    owner: WriterThread,
) -> None:
    row = observed(owner)
    request = change(row)
    repository = AmendmentRepository(owner)
    first = repository.reserve("synthetic-one", request)
    assert repository.reserve("synthetic-one", request) == first
    owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "INTERVENING", {}, AuditContext("SYSTEM", "synthetic.other", RiskBook.LIVE)
        )
    )
    second = repository.reserve("synthetic-two", request)
    assert second.modify_id > first.modify_id + 1
    events = owner.call(
        lambda writer: writer.query(
            "SELECT audit_seq FROM order_event WHERE event_kind=? ORDER BY audit_seq",
            ("AMEND_ID_RESERVED",),
        )
    )
    assert events == [(first.modify_id,), (second.modify_id,)]
    assert (
        owner.call(lambda writer: load_row(writer, OrderRow, (row.client_id,), owner.clock)) == row
    )
    assert (
        owner.call(lambda writer: AuditLog(writer, owner.clock).verify()).sequence
        == second.modify_id
    )


def test_actual_runtime_amend_port_survives_restart_without_recreating_identity(
    core_settings: DatabaseSettings, clock: ManualClock
) -> None:
    first = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    second = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        first.open_writer(core_settings, wait_for_dead_holder=True)
        row = observed(first.journal.owner)
        request = change(row)
        receipt = first.amendments.reserve("synthetic-restart", request)
        first.close()
        second.open_writer(core_settings, wait_for_dead_holder=True)
        assert second.amendments.reserve("synthetic-restart", request) == receipt
        assert second.amendments.reserve("synthetic-next", request).modify_id > receipt.modify_id
    finally:
        first.close()
        second.close()


def test_concurrent_identical_amend_reservations_commit_once_on_existing_single_writer(
    owner: WriterThread,
) -> None:
    request = change(observed(owner))
    repository = AmendmentRepository(owner)
    with ThreadPoolExecutor(max_workers=4) as callers:
        receipts = tuple(
            callers.map(lambda _: repository.reserve("synthetic-same", request), range(8))
        )
    assert len({item.modify_id for item in receipts}) == 1
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM order_event")) == [(1,)]


def test_existing_request_id_cannot_change_body_or_target(owner: WriterThread) -> None:
    row = observed(owner)
    repository = AmendmentRepository(owner)
    request = change(row)
    original = repository.reserve("synthetic-conflict", request)
    for changed in (
        change(row, price=Decimal(102)),
        change(row, client_id=None, venue_order_id="456"),
    ):
        with pytest.raises(ValueError, match="AMEND_REQUEST_BINDING_REFUSED"):
            repository.reserve("synthetic-conflict", changed)
    assert repository.reserve("synthetic-conflict", request) == original


@pytest.mark.parametrize(
    "changes",
    [
        {"reduce_only": True},
        {"purpose": "PROTECT_STOP"},
        {"order_type": "MARKET"},
        {"state": "CREATED"},
        {"last_source": "R"},
        {"last_exchange_T": None},
        {"order_id": None},
        {"price": None},
        {"pending_op": "CANCEL"},
        {"close_position": True},
    ],
    ids=[
        "reduce",
        "protect",
        "market",
        "unobserved",
        "place-response",
        "missing-time",
        "no-id",
        "no-price",
        "cancel",
        "close",
    ],
)
def test_missing_or_non_entry_observations_cannot_allocate_modify_id(
    owner: WriterThread, changes: dict[str, object]
) -> None:
    row = observed(owner, **changes)
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    with pytest.raises(ValueError):  # noqa: PT011 - public native/binding refusal variants
        AmendmentRepository(owner).reserve("synthetic-bad-order", change(row))
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM order_event")) == [(0,)]


def test_atomic_failure_after_event_insert_rolls_back_counter_and_audit(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = change(observed(owner))
    repository = AmendmentRepository(owner)
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    actual = insert_pending

    def failed(writer: WriterConnection, record: Record, sequence: int) -> None:
        actual(writer, record, sequence)
        raise OSError("synthetic after actual event insert")

    with monkeypatch.context() as patch:
        patch.setattr(amendments, "insert_pending", failed)
        with pytest.raises(OSError, match="synthetic after actual event insert"):
            repository.reserve("synthetic-rollback", request)
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM order_event")) == [(0,)]
    assert repository.reserve("synthetic-rollback", request).modify_id == before.sequence + 1


def test_unchecked_native_money_text_cannot_be_normalized_into_a_reserved_identity(
    owner: WriterThread,
) -> None:
    request = change(observed(owner))
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    malformed = request.model_copy(update={"price": "101"})
    with pytest.raises(ValueError):  # noqa: PT011 - strict public Pydantic validation
        AmendmentRepository(owner).reserve("synthetic-native-type", malformed)
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before


def test_amend_counter_cannot_open_or_allocate_in_paper_database(
    data_dir: Path, clock: ManualClock
) -> None:
    owner = WriterThread(paper_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        with pytest.raises(ValueError, match="AMEND_CORE_DATABASE_REQUIRED"):
            AmendmentRepository(owner)
        assert owner.call(lambda writer: AuditLog(writer, clock).verify()).sequence == 0
    finally:
        owner.close()


def test_first_amend_request_cannot_allocate_against_a_different_instrument(
    owner: WriterThread,
) -> None:
    row = observed(owner)
    proposed = change(row, key=InstrumentKey(row.venue, "ETHUSDT"))
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).verify())
    with pytest.raises(ValueError, match="AMEND_OBSERVED_ORDER_REQUIRED"):
        AmendmentRepository(owner).reserve("synthetic-cross-context", proposed)
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).verify()) == before
