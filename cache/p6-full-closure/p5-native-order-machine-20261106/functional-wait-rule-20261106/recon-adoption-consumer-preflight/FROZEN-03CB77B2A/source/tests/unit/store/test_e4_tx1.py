"""Native P4 approval, E2 dispatch and H1 reservation share one real SQL tx1."""

import hashlib
import sqlite3
from dataclasses import replace
from typing import NamedTuple

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.risk.input_support import make_reservation
from tests.unit.risk.support import make_approval, make_intent, make_verdict
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from trader.admin.audit.audit import Audit, AuditIntegrityError
from trader.store.journal_db import key_text
from trader.store.repos.base import RepositoryConflictError, load_row
from trader.store.repos.execution import IntentRepository
from trader.store.repos.models import DispatchRow, TradeIntentRow
from trader.store.repos.reservations import ReservationRepository, ledger_data
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import GENESIS_HASH, canonical_json, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationLedger,
    ReservationSpec,
    empty_ledger,
    reserve,
)
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict, check_record
from trader_domain.venues import VenueId


class Inputs(NamedTuple):
    intent: TradeIntent
    approval: ApprovedOrderIntent
    verdict: RiskVerdict
    dispatch: DispatchRecord
    ledger: ReservationLedger
    event: ReservationEvent


def inputs(now_ns: int) -> Inputs:
    intent = make_intent(book="LIVE")
    verdict = make_verdict(
        intent_id=intent.intent_id, book=RiskBook.LIVE, valid_until_utc_ns=now_ns + 1_000_000_000
    )
    approval = make_approval(
        intent_id=intent.intent_id,
        verdict_hash=verdict.verdict_hash,
        book=RiskBook.LIVE,
        valid_until_utc_ns=verdict.valid_until_utc_ns,
    )
    base = make_record()
    request = loads_strict(base.canonical_request)
    assert isinstance(request, dict)
    assert isinstance(request["params"], dict)
    request["intent_id"] = intent.intent_id
    request["params"]["quantity"] = str(approval.quantity)
    encoded = canonical_json(request).encode("ascii")
    dispatch = replace(
        base,
        key=DispatchKey(intent.intent_id, base.key.purpose, 0, 0),
        quantity=approval.quantity,
        canonical_request=encoded,
        request_hash=hashlib.sha256(encoded).hexdigest(),
    )
    original = make_reservation(
        book=RiskBook.LIVE,
        intent_id=intent.intent_id,
        reservation_id=approval.reservation_id,
        valid_until_utc_ns=approval.valid_until_utc_ns,
    )
    ledger = reserve(
        empty_ledger(RiskBook.LIVE), ReservationSpec(original, RiskScope.of_venue(VenueId.BINANCE))
    ).ledger
    event = ReservationEvent(
        ReservationEventKind.DISPATCH,
        "synthetic-dispatch",
        OrderBinding(original.book, original.key, original.trade_ref, str(dispatch.client_id)),
        None,
        dispatch.request_hash,
    )
    return Inputs(intent, approval, verdict, dispatch, ledger, event)


def prepare(owner: WriterThread, values: Inputs) -> IntentRepository:
    repository = IntentRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    repository.receive(values.intent)
    repository.record_verdict(
        check_record(values.intent, values.verdict, prev_hash=GENESIS_HASH, at_utc_ns=1)
    )
    ReservationRepository(owner).keep(values.ledger, expected_revision=None)
    return repository


def test_tx1_atomic_success_and_idempotent_retry_do_not_grant_send_authority(
    owner: WriterThread,
) -> None:
    values = inputs(owner.clock.now_utc_ns())
    repository = prepare(owner, values)
    receipt = repository.tx1(**values._asdict())
    assert receipt.intent_id == values.intent.intent_id
    assert receipt.duplicate is False
    assert not hasattr(receipt, "live_authorized")
    assert not hasattr(receipt, "token")
    observed_intent = owner.call(
        lambda writer: load_row(writer, TradeIntentRow, (values.intent.intent_id,), owner.clock)
    )
    assert observed_intent is not None
    assert observed_intent.state == "DISPATCHED"
    observed_dispatch = owner.call(
        lambda writer: load_row(writer, DispatchRow, (key_text(values.dispatch.key),), owner.clock)
    )
    assert observed_dispatch is not None
    assert observed_dispatch.state == "CREATED"
    assert owner.call(
        lambda writer: writer.query('SELECT reservation_id,verdict_id FROM "order"')
    ) == [(values.approval.reservation_id, values.verdict.verdict_hash)]
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    assert repository.tx1(**values._asdict()).duplicate is True
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head


def test_tx1_late_effect_failure_rolls_back_intent_reservation_and_audit(
    owner: WriterThread,
) -> None:
    values = inputs(owner.clock.now_utc_ns())
    repository = prepare(owner, values)
    owner.call(
        lambda writer: writer.execute(
            "CREATE TRIGGER reject_tx1_order BEFORE INSERT ON 'order' BEGIN SE"
            "LECT RAISE(ABORT,'synthetic last effect failure'); END"
        )
    )
    head = owner.call(lambda writer: Audit(writer, owner.clock).head())
    with pytest.raises(sqlite3.IntegrityError, match="last effect failure"):
        repository.tx1(**values._asdict())
    assert owner.call(lambda writer: writer.query("SELECT state FROM trade_intent")) == [
        ("APPROVED",)
    ]
    assert owner.call(lambda writer: writer.query("SELECT state FROM risk_reservation")) == [
        ("RESERVED",)
    ]
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head


def test_tx1_requires_actual_durable_approval_and_current_ledger(owner: WriterThread) -> None:
    values = inputs(owner.clock.now_utc_ns())
    repository = IntentRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    repository.receive(values.intent)
    with pytest.raises(RepositoryConflictError, match="INTENT_NOT_APPROVED"):
        repository.tx1(**values._asdict())
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]


def test_tx1_refuses_self_consistent_verdict_that_was_never_durably_recorded(
    owner: WriterThread,
) -> None:
    """The intent is APPROVED by V1; a caller-built V2 binds everything except durability."""
    now_ns = owner.clock.now_utc_ns()
    recorded = inputs(now_ns)
    # V2 differs only in its expiry: approval, reservation and dispatch all bind V2 exactly,
    # so every pure binding check passes and only the durable risk_check fence remains.
    unrecorded = inputs(now_ns + 1)
    assert unrecorded.intent == recorded.intent
    assert unrecorded.verdict.verdict_hash != recorded.verdict.verdict_hash
    repository = IntentRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    repository.receive(recorded.intent)
    repository.record_verdict(
        check_record(recorded.intent, recorded.verdict, prev_hash=GENESIS_HASH, at_utc_ns=1)
    )
    ReservationRepository(owner).keep(unrecorded.ledger, expected_revision=None)
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    with pytest.raises(RepositoryConflictError, match=r"^DURABLE_RISK_CHECK_REQUIRED$"):
        repository.tx1(**unrecorded._asdict())
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]
    assert owner.call(lambda writer: writer.query('SELECT COUNT(*) FROM "order"')) == [(0,)]
    assert owner.call(lambda writer: writer.query("SELECT state FROM trade_intent")) == [
        ("APPROVED",)
    ]
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head


def test_tx1_refuses_a_reservation_ledger_that_is_no_longer_current(owner: WriterThread) -> None:
    values = inputs(owner.clock.now_utc_ns())
    repository = prepare(owner, values)
    other = make_reservation(
        book=RiskBook.LIVE, intent_id=values.intent.intent_id, reservation_id="rsv-newer"
    )
    newer = reserve(values.ledger, ReservationSpec(other, RiskScope.of_venue(VenueId.BINANCE)))
    assert newer.ledger.revision == values.ledger.revision + 1
    ReservationRepository(owner).keep(newer.ledger, expected_revision=values.ledger.revision)
    head = owner.call(lambda writer: Audit(writer, owner.clock).verify())
    with pytest.raises(RepositoryConflictError, match=r"^RESERVATION_SNAPSHOT_CAS_LOST$"):
        repository.tx1(**values._asdict())
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM dispatch")) == [(0,)]
    assert owner.call(lambda writer: writer.query("SELECT state FROM trade_intent")) == [
        ("APPROVED",)
    ]
    assert owner.call(lambda writer: Audit(writer, owner.clock).verify()) == head


def test_duplicate_receipt_matches_committed_dispatched_ledger_not_original_caller(
    owner: WriterThread,
) -> None:
    values = inputs(owner.clock.now_utc_ns())
    repository = prepare(owner, values)
    first = repository.tx1(**values._asdict())
    repeated = repository.tx1(**values._asdict())
    assert repeated.duplicate is True
    assert repeated.ledger == first.ledger
    assert repeated.ledger is not first.ledger
    assert repeated.ledger != values.ledger
    assert repeated.ledger.items[0].binding is not None
    committed = ReservationRepository(owner).observation(values.ledger.book)
    assert committed is not None
    assert committed["ledger_revision"] == repeated.ledger.revision
    assert committed["ledger"] == plain_object(ledger_data(repeated.ledger))
    forged = replace(values.ledger, revision=values.ledger.revision + 100)
    with pytest.raises(RepositoryConflictError, match="DUPLICATE_COMMITTED_LEDGER"):
        repository.tx1(**{**values._asdict(), "ledger": forged})
    owner.call(lambda writer: writer.execute("UPDATE risk_reservation SET state='RESERVED'"))
    with pytest.raises(AuditIntegrityError, match="MATERIALIZED_EFFECT_CHANGED"):
        repository.tx1(**values._asdict())


@pytest.mark.parametrize(
    ("field", "value"), [("entry_price", "82760"), ("leg", True), ("book", "LIVE")]
)
def test_native_intent_bad_kinds_cannot_normalize_through_wire(
    owner: WriterThread, field: str, value: object
) -> None:
    malformed = inputs(owner.clock.now_utc_ns()).intent.model_copy(update={field: value})
    with pytest.raises(ValueError, match="native"):
        IntentRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).receive(malformed)
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM trade_intent")) == [(0,)]


def test_native_intent_nested_decimal_string_is_refused_before_wire(owner: WriterThread) -> None:
    intent = inputs(owner.clock.now_utc_ns()).intent
    assert intent.sizing is not None
    malformed = intent.model_copy(
        update={"sizing": intent.sizing.model_copy(update={"value": "0.005"})}
    )
    with pytest.raises(ValueError, match="native Decimal"):
        IntentRepository(owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS).receive(malformed)
    assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM audit_log")) == [(0,)]
