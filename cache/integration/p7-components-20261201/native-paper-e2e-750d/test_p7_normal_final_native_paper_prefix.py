"""Original normal FINAL publication and the real PAPER authority reader.

The native transport returns declared answer DATA to the actual Core invocation.
This candidate ends at the reader until the separate P9 production caller binds
the accepted decision to the original PAPER intent and execution owner.
"""

from __future__ import annotations

import asyncio
import sys
from typing import TYPE_CHECKING

import pytest

from tests.unit.service import paper_v3_fixture as actual
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Original native status fixture.
)
from trader.config.brain_keys import AiBook
from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    BrainAdminRecord,
    CycleStartedRecordV3,
    DecisionRecordV3,
    EpisodeOpenedRecord,
)
from trader_domain.brain_specs import SPECS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual native fixture IPC")


def _assert_original_paper_delivery(
    entries: tuple[JournalEntry, ...],
    human_entry: JournalEntry,
    decision_entry: JournalEntry,
    final_entry: JournalEntry,
) -> None:
    by_hash = {entry.record_hash: entry for entry in entries}
    final, decision = final_entry.record, decision_entry.record
    assert isinstance(final, AiCallRecordV3)
    assert isinstance(decision, DecisionRecordV3)
    opening_entry = by_hash[decision.episode_opened_record_hash]
    opening = opening_entry.record
    assert isinstance(opening, EpisodeOpenedRecord)
    start_entry = by_hash[opening.started_record_hash]
    start = start_entry.record
    assert isinstance(start, CycleStartedRecordV3)
    debit_entry = by_hash[final.dispatch_record_hash]
    debit = debit_entry.record
    assert isinstance(debit, AiDispatchRecordV3)
    plan_entry = by_hash[debit.planned_record_hash]
    plan = plan_entry.record
    assert isinstance(plan, AiCallPlannedRecord)
    (invocation_entry,) = (
        entry
        for entry in entries
        if isinstance(entry.record, AiInvocationRecordV3)
        and entry.record.request_id == final.request_id
    )
    invocation = invocation_entry.record
    assert isinstance(invocation, AiInvocationRecordV3)
    assert invocation.context.dispatch_record_hash == debit_entry.record_hash
    assert plan.episode_opened_record_hash == opening_entry.record_hash
    assert plan.started_record_hash == start_entry.record_hash
    assert opening.original_final_book is start.original_final_book is RiskBook.PAPER
    assert opening.final_origin == start.final_origin == decision.final_origin
    assert (
        entries.index(human_entry)
        < entries.index(start_entry)
        < entries.index(opening_entry)
        < entries.index(plan_entry)
        < entries.index(debit_entry)
        < entries.index(invocation_entry)
        < entries.index(final_entry)
        < entries.index(decision_entry)
    )


def test_normal_final3_reader_borrows_original_paper_delivery(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def scenario() -> None:
        async with actual.production_world(
            tmp_path,
            owned_status_files,
            native_invocations=True,
            ai_book=AiBook.PAPER,
        ) as (given, cycle, pack, boundary):
            origin = given.files.current_paper_origin()
            assert origin is not None
            (human_entry,) = (
                entry
                for entry in given.journal.replay()
                if entry.record_hash == origin.settings_record_hash
            )
            human = human_entry.record
            assert isinstance(human, BrainAdminRecord)
            assert human.actor == "HUMAN"
            assert human.after_sha256 == origin.settings_sha256

            owner = BrainOrderAuthorities(
                given.journal,
                given.store,
                given.clock,
                SPECS,
                current_paper_origin=given.files.current_paper_origin,
            )
            published: list[JournalEntry] = []

            def after_durable(entry: JournalEntry) -> None:
                assert entry in given.journal.replay()
                owner.observe_decision(entry)
                published.append(entry)

            given.runtime.bind_decision_consumer(after_durable)
            try:
                result = await actual.drive(given, cycle, pack, boundary)
                assert result.result.handoff_reason is None, result.result.handoff_reason
                (decision_hash,) = result.result.decision_record_hashes
                (call,) = result.finals
                (published_entry,) = published
                decision = published_entry.record
                assert isinstance(decision, DecisionRecordV3)
                assert decision.final_origin == origin
                assert published_entry.record_hash == decision_hash
                assert call.request.role is Role.FINAL
                parsed = call.receipt.parsed
                assert isinstance(parsed, Parsed)

                before_read = given.journal.tip
                accepted = owner.for_book(RiskBook.PAPER).accepted_entry(decision.decision_id)
                assert accepted is not None
                answer, decision_entry, final_entry = accepted
                assert answer.book is RiskBook.PAPER
                assert answer == parsed.answer
                assert decision_entry == published_entry
                assert final_entry.record_hash == decision.final_call_record_hash
                assert final_entry.record_hash == call.receipt.journal_hash
                _assert_original_paper_delivery(
                    given.journal.replay(), human_entry, decision_entry, final_entry
                )
                assert given.journal.tip == before_read
            finally:
                owner.close()

    asyncio.run(scenario())
