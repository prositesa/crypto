"""Actual Core FULL/reopen over controlled original risk and dispatch DATA.

These tests establish auxiliary custody, not native ENTRY/actor authority or a
complete learning example. The financial Source join is owned by P10.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.test_entry_projection import produced
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.learn_entry import LearnEntryRepository
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import _envelope
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode, encode
from trader_domain.risk_intent import RiskBook, parse_intent_json
from trader_domain.risk_records import RiskCheckRecord, canonical_json
from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict
from trader_domain.venue_models import VenueScope
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from trader.store.connection import Row
    from trader.store.repos.learn_entry import StoredEntryUsed
    from trader_domain.risk_intent import TradeIntent

__all__ = ["owner"]

_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


@dataclass(frozen=True, slots=True)
class Originals:
    intent: TradeIntent
    verdict: RiskVerdict
    approval: ApprovedOrderIntent
    risk_record: RiskCheckRecord
    dispatch: DispatchRecord
    origin_json: bytes


def originals() -> Originals:
    intent, verdict, approval, risk_record = produced()
    assert intent.book is RiskBook.PAPER
    key = DispatchKey(approval.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    cid = client_id(key, ClientIdRole.ENT, BookLetter.PAPER, approval.venue, 0)
    base = make_record()
    source = decode(WriteRequest, base.canonical_request)
    params = {
        "symbol": approval.symbol,
        "side": approval.side.value,
        "quantity": str(approval.quantity),
        "type": approval.order_kind.value,
    }
    if approval.entry_price is not None:
        params["price"] = str(approval.entry_price)
    if approval.time_in_force is not None:
        params["timeInForce"] = approval.time_in_force.value
    raw = encode(
        replace(
            source,
            request_id="entry-used-unit-data:" + intent.intent_id,
            client_id=cid,
            intent_id=intent.intent_id,
            params=params,
            envelope=_envelope(approval),
        )
    )
    dispatch = replace(
        base,
        key=key,
        scope=VenueScope(
            book=RiskBook.PAPER, venue_id=venue_of(approval.venue), segment=approval.venue
        ),
        instrument=approval.key,
        family=approval.family,
        client_id=cid,
        side=approval.side,
        quantity=approval.quantity,
        origin=GateOrigin(intent.origin.value),
        canonical_request=raw,
        request_hash=sha256(raw).hexdigest(),
        gate_request_sha256=sha256(raw).hexdigest(),
    )
    origin_json = canonical_bytes(
        {"source": "CONTROLLED_ENTRY_ORIGIN_DATA", "intent_id": intent.intent_id}
    )
    return Originals(intent, verdict, approval, risk_record, dispatch, origin_json)


def repository(current: WriterThread, *, max_source_bytes: int = 262144) -> LearnEntryRepository:
    return LearnEntryRepository(
        current,
        max_source_bytes=max_source_bytes,
        max_audit_rows=1000,
        max_audit_bytes=16777216,
    )


def horizon(current: WriterThread) -> int:
    return current.clock.monotonic_ns() + _WAIT_NS


async def retain(
    repo: LearnEntryRepository, actual: Originals, *, deadline_ns: int
) -> StoredEntryUsed:
    return await repo.retain(
        intent=actual.intent,
        verdict=actual.verdict,
        approval=actual.approval,
        risk_record=actual.risk_record,
        dispatch=actual.dispatch,
        origin_json=actual.origin_json,
        deadline_ns=deadline_ns,
    )


def rows(current: WriterThread) -> tuple[tuple[Row, ...], ...]:
    return current.call(
        lambda writer: (
            tuple(writer.query("SELECT * FROM audit_log ORDER BY seq")),
            tuple(writer.query("SELECT * FROM event_outbox ORDER BY seq")),
            tuple(writer.query("SELECT * FROM training_example ORDER BY example_id")),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_original_data_has_one_specific_audit_and_survives_real_full_reopen(
    owner: WriterThread,
) -> None:
    actual = originals()
    repo = repository(owner)
    saved = asyncio.run(retain(repo, actual, deadline_ns=horizon(owner)))
    assert saved.risk_record_hash == actual.risk_record.record_hash
    assert saved.source_sha256 == sha256(saved.source_json).hexdigest()
    document = loads_strict(saved.source_json)
    assert isinstance(document, dict)
    assert document["origin_json"] == actual.origin_json.decode("ascii")
    assert document["risk_record_json"] == actual.risk_record.to_json()
    assert document["dispatch_json"] == canonical_bytes(actual.dispatch.body()).decode("ascii")
    assert saved.projection.kelly_state_ref is None
    assert saved.projection.m_learn is None
    audit, outbox, training = rows(owner)
    assert len(audit) == 1
    assert outbox == training == ()
    assert audit[0][0] == saved.audit_sequence
    settings, clock = owner.settings, owner.clock
    owner.close()
    restored = WriterThread(settings, clock)
    try:
        recovered = asyncio.run(
            repository(restored).read(
                audit_sequence=saved.audit_sequence, deadline_ns=horizon(restored)
            )
        )
        assert recovered == saved
        assert rows(restored) == (audit, outbox, training)
    finally:
        restored.close()


def test_completed_replay_after_expiry_returns_same_bytes_and_changed_source_is_conflict(
    owner: WriterThread,
) -> None:
    actual = originals()
    repo = repository(owner)
    deadline = horizon(owner)
    saved = asyncio.run(retain(repo, actual, deadline_ns=deadline))
    owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNRELATED_ENTRY_UNIT_DATA", {"source": "unrelated"}, AuditContext("SYSTEM", "unit")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    before = rows(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.advance_ns(deadline - clock.monotonic_ns())
    assert asyncio.run(retain(repo, actual, deadline_ns=deadline)) == saved
    changed = replace(actual, origin_json=canonical_bytes({"source": "changed original DATA"}))
    with pytest.raises(RepositoryConflictError, match="ENTRY_USED_ORIGINAL_SOURCE_CHANGED"):
        asyncio.run(retain(repo, changed, deadline_ns=deadline))
    assert rows(owner) == before


def test_expired_new_work_and_wrong_dispatch_never_publish(owner: WriterThread) -> None:
    actual = originals()
    before = rows(owner)
    with pytest.raises(TimeoutError, match="ENTRY_USED_ORIGINAL_DEADLINE_EXPIRED"):
        asyncio.run(retain(repository(owner), actual, deadline_ns=owner.clock.monotonic_ns()))
    quantity = actual.dispatch.quantity
    assert quantity is not None
    wrong = replace(actual, dispatch=replace(actual.dispatch, quantity=quantity * 2))
    with pytest.raises(RepositoryError, match="ENTRY_USED_ORIGINAL_DISPATCH_MISMATCH"):
        asyncio.run(retain(repository(owner), wrong, deadline_ns=horizon(owner)))
    assert rows(owner) == before


def test_same_original_concurrent_retries_share_one_actual_core_publication(
    owner: WriterThread,
) -> None:
    actual = originals()
    repo, deadline = repository(owner), horizon(owner)

    async def case() -> None:
        first, second = await asyncio.gather(
            retain(repo, actual, deadline_ns=deadline), retain(repo, actual, deadline_ns=deadline)
        )
        assert first == second

    asyncio.run(case())
    assert tuple(len(table) for table in rows(owner)) == (1, 0, 0)


def test_explicit_source_and_audit_allocations_refuse_before_append(owner: WriterThread) -> None:
    actual = originals()
    before = rows(owner)
    with pytest.raises(RepositoryError, match="ENTRY_USED_SOURCE_ALLOCATION_LIMIT"):
        asyncio.run(
            retain(repository(owner, max_source_bytes=128), actual, deadline_ns=horizon(owner))
        )
    saved = asyncio.run(retain(repository(owner), actual, deadline_ns=horizon(owner)))
    owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNRELATED_ENTRY_UNIT_DATA", {"value": 2}, AuditContext("SYSTEM", "unit")
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    limited = LearnEntryRepository(
        owner, max_source_bytes=262144, max_audit_rows=1, max_audit_bytes=16777216
    )
    with pytest.raises(RepositoryError, match="ENTRY_USED_AUDIT_ALLOCATION_LIMIT"):
        asyncio.run(limited.read(audit_sequence=saved.audit_sequence, deadline_ns=horizon(owner)))
    assert len(before[0]) == 0
    assert tuple(len(table) for table in rows(owner)) == (2, 0, 0)


def test_equivalent_native_and_durable_decimal_sources_share_original_custody(
    owner: WriterThread,
) -> None:
    actual = originals()
    fraction = actual.verdict.max_loss_fraction
    assert fraction is not None
    sign, digits, exponent = fraction.as_tuple()
    assert isinstance(exponent, int)
    original_fraction = Decimal((sign, (*digits, 0), exponent - 1))
    # P4 identity deliberately normalizes exponent/trailing zero. The durable
    # native source can reconstruct the same original value with another quantum.
    actual = replace(
        actual,
        verdict=actual.verdict.model_copy(update={"max_loss_fraction": original_fraction}),
    )
    durable = replace(
        actual,
        intent=parse_intent_json(canonical_bytes(actual.risk_record.intent)),
        verdict=RiskVerdict.from_record(actual.risk_record.verdict),
        approval=ApprovedOrderIntent.model_validate_json(canonical_json(actual.approval)),
        risk_record=RiskCheckRecord.from_json(actual.risk_record.to_json()),
        dispatch=DispatchRecord.from_body(loads_strict(canonical_bytes(actual.dispatch.body()))),
    )
    assert durable.verdict.max_loss_fraction is not None
    assert durable.verdict.max_loss_fraction == original_fraction
    assert durable.verdict.max_loss_fraction.as_tuple() != original_fraction.as_tuple()
    assert durable.risk_record.to_json() == actual.risk_record.to_json()
    repo = repository(owner)
    deadline = horizon(owner)
    saved = asyncio.run(retain(repo, actual, deadline_ns=deadline))
    before = rows(owner)
    replayed = asyncio.run(retain(repo, durable, deadline_ns=deadline))
    assert replayed == saved
    assert replayed.source_json == saved.source_json
    assert rows(owner) == before
    settings, clock = owner.settings, owner.clock
    owner.close()
    restored = WriterThread(settings, clock)
    try:
        recovered = asyncio.run(
            repository(restored).read(
                audit_sequence=saved.audit_sequence, deadline_ns=horizon(restored)
            )
        )
        assert recovered == saved
        assert recovered is not None
        recovered_fraction = recovered.projection.approved_risk_fraction
        assert recovered_fraction is not None
        assert recovered_fraction.as_integer_ratio() == original_fraction.as_integer_ratio()
        assert recovered.risk_record_hash == actual.risk_record.record_hash
        assert recovered.source_json == saved.source_json
    finally:
        restored.close()
