"""Real FINAL producer and authority owner exercise the caller's missing-input HOLD.

The existing Runtime/STATUS/PROBE, HUMAN SettingsFile, PackStore and physical
journal own the original chain. Model transport, clocks and observations are
declared unit DATA. No TradeIntent, mapper, bootstrap or successful execution is
supplied; these controls prove no native model, PAPER order or financial grant.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_candidate_production import declared_answer
from tests.unit.brain.test_final_v2_production import ActualFinal, ActualRun, final_v2_answer
from tests.unit.brain.test_hb1_actual_producers import native_answer
from tests.unit.brain.test_original_timing_runtime import WAIT_S
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Reuse the actual opt-in STATUS file fixture.
from trader.config.brain_keys import AI_BOOK, AiBook
from trader.sys.service.brain_orders import BrainOrderConsumer
from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import Role
from trader_domain.brain_invocation import read_call_export
from trader_domain.brain_outputs import DecisionAction, DecisionV2, Parsed
from trader_domain.brain_records import (
    AdminVerb,
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
)
from trader_domain.brain_specs import SPECS
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainInvocationV2,
    LinkFrame,
    LinkVerb,
    raw_call_bytes,
    request_sha256,
)
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.brain.test_hb1_actual_producers import ProducerWorld
    from trader.agent.brain.cycle import BrainCycleEngine
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry


def _original_native_request(
    given: ProducerWorld, frame: LinkFrame, root: Path, pack: EvidencePack
) -> tuple[BrainCallRequest, JournalEntry]:
    """Read the real Core frame/export and its existing physical original chain."""
    assert frame.verb is LinkVerb.CALL_INVOKE_V2
    assert isinstance(frame.body, BrainInvocationV2)
    request = frame.body.request
    assert isinstance(request, BrainCallRequest)
    assert (request.pack_ref, request.pack_sha256) == (pack.pack_ref, pack.content_sha256())
    entries = given.journal.replay()
    by_hash = {entry.record_hash: entry for entry in entries}
    debit = by_hash[frame.body.context.dispatch_record_hash]
    assert isinstance(debit.record, AiDispatchRecordV3)
    plan = by_hash[debit.record.planned_record_hash]
    assert isinstance(plan.record, AiCallPlannedRecord)
    assert plan.record.request == request
    assert frame.body.context.request_sha256 == request_sha256(request)
    start = by_hash[plan.record.started_record_hash]
    assert isinstance(start.record, CycleStartedRecordV3)
    original = start.record.original_call_window
    assert original is not None
    if plan.record.episode_opened_record_hash is not None:
        opening = by_hash[plan.record.episode_opened_record_hash]
        assert isinstance(opening.record, EpisodeOpenedRecord)
        child = opening.record.original_call_window
        assert child is not None
        assert (child.issued_mono_ns, child.boot_id, child.time_namespace) == (
            original.issued_mono_ns,
            original.boot_id,
            original.time_namespace,
        )
        assert child.expires_mono_ns <= original.expires_mono_ns
    (invocation,) = (
        entry
        for entry in entries
        if isinstance(entry.record, AiInvocationRecordV3)
        and entry.record.request_id == request.request_id
    )
    assert isinstance(invocation.record, AiInvocationRecordV3)
    assert invocation.record.context == frame.body.context
    assert frame.body.context.expected_charter_sha256 == debit.record.charter_sha256
    assert entries.index(start) < entries.index(plan) < entries.index(debit)
    assert entries.index(debit) < entries.index(invocation)
    payload_sha = hashlib.sha256(raw_call_bytes(frame.body)).hexdigest()
    name = f"{frame.body.context.call_id}.{payload_sha}.json"
    raw = (root / "calls" / name).read_bytes()
    document = read_call_export(raw)
    publication = given.runtime._pending[request.request_id].publication
    assert publication is not None
    assert publication.context_ref == f"calls/{name}"
    assert publication.context_sha256 == hashlib.sha256(raw).hexdigest()
    assert document["call_payload_sha256"] == publication.call_payload_sha256 == payload_sha
    assert (document["dispatch_record_hash"], document["invocation_record_hash"]) == (
        debit.record_hash,
        invocation.record_hash,
    )
    assert document["request_sha256"] == request_sha256(request)
    assert publication.boot_id == original.boot_id
    assert publication.time_namespace == original.time_namespace
    return request, invocation


def _reply_to_original_invocation(
    given: ProducerWorld,
    frame: LinkFrame,
    root: Path,
    pack: EvidencePack,
    mode: Literal["entry", "no_trade"],
) -> tuple[BrainCallRequest, ActualFinal | None]:
    assert isinstance(frame.body, BrainInvocationV2)
    request, invocation = _original_native_request(given, frame, root, pack)
    provider = frame.body.context.provider_id
    if request.role is Role.FINAL:
        assert request.output_schema_id == "brain.decision.v2"
        document = final_v2_answer(pack, mode)
    else:
        document = declared_answer(pack, request.role)
    raw = json.dumps(document)
    receipt = given.runtime.receive(
        given.sessions[provider], native_answer(given, provider, request, raw)
    )
    assert receipt is not None
    entries = given.journal.replay()
    call = next(entry for entry in entries if entry.record_hash == receipt.journal_hash)
    assert isinstance(call.record, AiCallRecordV3)
    assert call.record.request_id == request.request_id
    assert call.record.dispatch_record_hash == frame.body.context.dispatch_record_hash
    assert entries.index(invocation) < entries.index(call)
    if request.role is Role.FINAL:
        return request, ActualFinal(request, raw, receipt)
    assert isinstance(receipt.parsed, Parsed)
    return request, None


async def _drive_original_final(
    given: ProducerWorld,
    cycle: BrainCycleEngine,
    root: Path,
    pack: EvidencePack,
    boundary: int,
    mode: Literal["entry", "no_trade"],
) -> ActualRun:
    """The existing finite driver race, consuming genuine V2 invocation frames."""
    task = asyncio.create_task(cycle.run_boundary(boundary))
    waiting = {
        asyncio.create_task(channel.sent.get()): provider
        for provider, channel in given.channels.items()
    }
    issued: list[BrainCallRequest] = []
    finals: list[ActualFinal] = []
    try:
        while True:
            done, _ = await asyncio.wait(
                (task, *waiting), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
            )
            assert done, "actual production neither dispatched nor reached its terminal"
            for received in tuple(waiting):
                if received not in done:
                    continue
                provider = waiting.pop(received)
                frame = received.result()
                assert isinstance(frame.body, BrainInvocationV2)
                assert frame.body.context.provider_id is provider
                request, final = _reply_to_original_invocation(given, frame, root, pack, mode)
                issued.append(request)
                if final is not None:
                    finals.append(final)
                waiting[asyncio.create_task(given.channels[provider].sent.get())] = provider
            if task in done:
                return ActualRun(task.result(), tuple(issued), tuple(finals))
    finally:
        for child in (*waiting, task):
            if not child.done():
                child.cancel()
        for child in (*waiting, task):
            with suppress(asyncio.CancelledError):
                await child


@asynccontextmanager
async def original_decision(
    path: Path,
    root: Path,
    *,
    mode: Literal["entry", "no_trade"] = "entry",
) -> AsyncIterator[tuple[ProducerWorld, BrainOrderConsumer, BookBrainAuthorities, JournalEntry]]:
    """Borrow one actual producer result; no fixture inserts an accepted decision."""
    async with production_world(
        path, root, clock=BracketClock(old.AT_NS), native_invocations=True
    ) as (given, cycle, pack, boundary):
        actual = await _drive_original_final(given, cycle, root, pack, boundary, mode)
        assert actual.result.state == "COMPLETE"
        assert actual.result.handoff_reason is None
        assert len(actual.finals) == 1
        checked = actual.finals[0].receipt.parsed
        assert isinstance(checked, Parsed)
        assert isinstance(checked.answer, DecisionV2)
        assert checked.answer.action is (
            DecisionAction.NO_TRADE if mode == "no_trade" else DecisionAction.ENTER_LONG
        )
        (digest,) = actual.result.decision_record_hashes
        entry = next(row for row in given.journal.replay() if row.record_hash == digest)
        assert isinstance(entry.record, DecisionRecordV3)
        assert entry.record.final_origin == given.files.current_paper_origin()
        assert entry.record.final_origin is not None
        assert given.store.get(pack.content_sha256()) == pack
        owner = BrainOrderAuthorities(
            given.journal,
            given.store,
            given.clock,
            SPECS,
            current_paper_origin=given.files.current_paper_origin,
        )
        book = owner.for_book(RiskBook.PAPER)
        consumer = BrainOrderConsumer(
            given.journal,
            given.clock,
            authorities=owner,
            load_pack=given.store.get,
        )
        try:
            yield given, consumer, book, entry
        finally:
            consumer.close()
            owner.close()


def test_original_accepted_entry_without_intent_inputs_is_held_without_effect(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with original_decision(tmp_path, owned_status_files) as (
            given,
            consumer,
            book,
            entry,
        ):
            assert isinstance(entry.record, DecisionRecordV3)
            accepted = book.accepted_entry(entry.record.decision_id)
            assert accepted is not None
            answer, decision, final = accepted
            assert decision == entry
            assert final.record_hash == entry.record.final_call_record_hash
            assert answer.book is RiskBook.PAPER
            assert answer.action is DecisionAction.ENTER_LONG
            before = given.journal.replay()
            consumer.notify(entry)
            assert consumer.changed.is_set()
            (attempt,) = await consumer.advance()
            assert not consumer.changed.is_set()
            assert attempt.decision_record_hash == entry.record_hash
            assert attempt.reason == "BRAIN_INTENT_INPUTS_UNAVAILABLE"
            assert attempt.intent is None
            assert attempt.submission is None
            assert consumer.last_run == (attempt,)
            # A notification or second pass is no consumption/authority ledger.
            consumer.notify(entry)
            assert await consumer.advance() == (attempt,)
            assert book.accepted_entry(entry.record.decision_id) == accepted
            assert given.journal.replay() == before
            assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())


def test_idle_human_predict_only_revokes_the_same_original_entry_before_the_next_pass(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with original_decision(tmp_path, owned_status_files) as (
            given,
            consumer,
            book,
            entry,
        ):
            assert isinstance(entry.record, DecisionRecordV3)
            assert book.accepted_entry(entry.record.decision_id) is not None
            (before_attempt,) = await consumer.advance()
            assert before_attempt.reason == "BRAIN_INTENT_INPUTS_UNAVAILABLE"
            assert not given.runtime._pending
            assert all(row[3].future.done() for row in given.runtime._queue)
            original = given.journal.replay()
            reply = given.status_owner.controller.handle(
                aw.AdminWriteV2(
                    v=2,
                    request_id="brain-orders-predict-only-HUMAN-DATA",
                    verb=AdminVerb.CYCLE_SET,
                    device_id="synthetic-human-device",
                    provider_id=None,
                    if_settings_sha256=given.files.current_digest,
                    changes=(
                        aw.SettingChangeV2(key=AI_BOOK.name, value=AiBook.PREDICT_ONLY.value),
                    ),
                )
            )
            assert isinstance(reply, aw.AdminStateV2)
            assert reply.state == "APPLIED"
            assert given.files.current_paper_origin() is None
            assert book.accepted_entry(entry.record.decision_id) is None
            after_write = given.journal.replay()
            assert after_write[: len(original)] == original
            consumer.notify(entry)
            (attempt,) = await consumer.advance()
            assert attempt.decision_record_hash == entry.record_hash
            assert attempt.reason == "BRAIN_ACCEPTED_ENTRY_UNAVAILABLE"
            assert attempt.intent is None
            assert attempt.submission is None
            assert consumer.last_run == (attempt,)
            assert given.journal.replay() == after_write
            assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["entry", "no_trade"])
def test_close_seals_the_same_consumer_without_manufacturing_an_order(
    tmp_path: Path, owned_status_files: Path, mode: Literal["entry", "no_trade"]
) -> None:
    async def run() -> None:
        async with original_decision(tmp_path, owned_status_files, mode=mode) as (
            given,
            consumer,
            book,
            entry,
        ):
            assert isinstance(entry.record, DecisionRecordV3)
            accepted = book.accepted_entry(entry.record.decision_id)
            assert (accepted is None) is (mode == "no_trade")
            before = given.journal.replay()
            (attempt,) = await consumer.advance()
            assert attempt.reason == (
                "BRAIN_ACCEPTED_ENTRY_UNAVAILABLE"
                if mode == "no_trade"
                else "BRAIN_INTENT_INPUTS_UNAVAILABLE"
            )
            assert attempt.intent is None
            assert attempt.submission is None
            consumer.close()
            consumer.close()
            consumer.notify(entry)
            assert consumer.changed.is_set()
            assert await consumer.advance() == ()
            assert consumer.last_run == (attempt,)
            # The closed borrower leaves its original authority owner readable.
            assert book.accepted_entry(entry.record.decision_id) == accepted
            assert given.journal.replay() == before
            assert all(channel.sent.empty() for channel in given.channels.values())

    asyncio.run(run())
