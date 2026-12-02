"""Notify from the actual saved decision, never from an unaccepted FINAL call.

These controls reuse the original physical journal and production cycle. Public
model responses are unit DATA; an EARLY decision notification grants no PAPER
authority and does not exercise a provider or create a second decision writer.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_candidate_discussion_production import production_world
from tests.unit.brain.test_final_v2_production import FinalMode, drive
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Reuse the actual opt-in STATUS owner.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import RuntimeRefusedError
from trader_domain.brain_ensemble import OutcomeKind
from trader_domain.brain_records import (
    AiCallRecordV3,
    AiCallRecordV4,
    DecisionRecordV3,
    JournalEntry,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("mode", ["entry", "no_trade", "secret"])
def test_actual_decision_notifies_once_after_durable_append_and_reopens(
    tmp_path: Path, owned_status_files: Path, mode: FinalMode
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            events: list[JournalEntry] = []
            legacy_events: list[object] = []

            def observed(entry: JournalEntry) -> None:
                # This callback reads the actual published prefix. It neither
                # parses a model answer nor appends an authority or decision.
                assert entry in given.journal.replay()
                assert isinstance(entry.record, DecisionRecordV3)
                assert entry.record.final_call_record_hash is not None
                final = next(
                    row.record
                    for row in given.journal.replay()
                    if row.record_hash == entry.record.final_call_record_hash
                )
                assert isinstance(final, AiCallRecordV3 | AiCallRecordV4)
                events.append(entry)

            given.runtime.bind_order_decision_consumer(legacy_events.append)
            given.runtime.bind_decision_consumer(observed)
            with pytest.raises(RuntimeRefusedError, match="DECISION_CONSUMER_ALREADY_BOUND"):
                given.runtime.bind_decision_consumer(observed)
            result = await drive(given, cycle, pack, boundary, mode=mode)
            assert result.result.handoff_reason is None
            assert len(events) == 1
            (entry,) = events
            assert result.result.decision_record_hashes == (entry.record_hash,)
            assert isinstance(entry.record, DecisionRecordV3)
            assert entry.record.outcome.kind is (
                OutcomeKind.NO_DECISION if mode == "secret" else OutcomeKind.DECIDED
            )
            assert legacy_events == []
            saved = given.journal.replay()
            repeated = await cycle.run_boundary(boundary)
            assert repeated.decision_record_hashes == (entry.record_hash,)
            assert given.journal.replay() == saved
            assert events == [entry]
            assert all(channel.sent.empty() for channel in given.channels.values())
            clock = given.clock
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as reopened:
            assert reopened.replay() == saved
            assert entry in reopened.replay()

    asyncio.run(run())


def test_notification_error_preserves_actual_saved_decision_without_recalling_final(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with production_world(tmp_path, owned_status_files) as (given, cycle, pack, boundary):
            failure = OSError("synthetic unit notification failure")
            events: list[JournalEntry] = []

            def fail_after_save(entry: JournalEntry) -> None:
                assert entry in given.journal.replay()
                events.append(entry)
                raise failure

            given.runtime.bind_decision_consumer(fail_after_save)
            with pytest.raises(OSError, match="synthetic unit notification failure") as failed:
                await drive(given, cycle, pack, boundary)
            assert failed.value is failure
            assert len(events) == 1
            (entry,) = events
            saved = given.journal.replay()
            assert isinstance(entry.record, DecisionRecordV3)
            assert entry.record.outcome.kind is OutcomeKind.DECIDED
            recovered = await cycle.run_boundary(boundary)
            assert recovered.state == "ALREADY_RECORDED"
            assert recovered.decision_record_hashes == (entry.record_hash,)
            assert given.journal.replay() == saved
            assert events == [entry]
            assert all(channel.sent.empty() for channel in given.channels.values())
            clock = given.clock
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as reopened:
            assert reopened.replay() == saved
            assert entry in reopened.replay()

    asyncio.run(run())
