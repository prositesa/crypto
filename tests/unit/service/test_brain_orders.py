"""Real FINAL producer and authority owner exercise the caller's missing-input HOLD.

The existing Runtime/STATUS/PROBE, HUMAN SettingsFile, PackStore and physical
journal own the original chain. Model transport, clocks and observations are
declared unit DATA. No TradeIntent, mapper, bootstrap or successful execution is
supplied; these controls prove no native model, PAPER order or financial grant.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_final_v2_production import drive
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Reuse the actual opt-in STATUS file fixture.
from trader.config.brain_keys import AI_BOOK, AiBook
from trader.sys.service.brain_orders import BrainOrderConsumer
from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
from trader_domain import brain_adminwire as aw
from trader_domain.brain_outputs import DecisionAction, DecisionV2, Parsed
from trader_domain.brain_records import AdminVerb, DecisionRecordV3
from trader_domain.brain_specs import SPECS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.brain.test_hb1_actual_producers import ProducerWorld
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader_domain.brain_records import JournalEntry


@asynccontextmanager
async def original_decision(
    path: Path,
    root: Path,
    *,
    mode: Literal["entry", "no_trade"] = "entry",
) -> AsyncIterator[tuple[ProducerWorld, BrainOrderConsumer, BookBrainAuthorities, JournalEntry]]:
    """Borrow one actual producer result; no fixture inserts an accepted decision."""
    async with production_world(path, root) as (given, cycle, pack, boundary):
        actual = await drive(given, cycle, pack, boundary, mode=mode)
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
