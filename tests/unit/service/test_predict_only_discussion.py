"""Actual default-book hypothetical FINAL; no PAPER financial authority is inferred.

Controlled CLI messages enter the original native Runtime/DiscussionEngine. This
is a Linux component fixture, not a provider call or native deployment receipt.
"""

from __future__ import annotations

import asyncio
import sys
from typing import TYPE_CHECKING

import pytest

from tests.unit.service import paper_v3_fixture as actual
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Original native account/status fixture, no new owner.
from trader.agent.brain.readviews import BrainReadProjection
from trader.config.brain_keys import AI_BOOK, AiBook
from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import DecisionV1, Parsed
from trader_domain.brain_records import (
    AiCallRecordV3,
    CycleStartedRecordV3,
    DecisionMode,
    DecisionRecordV2,
    DecisionRecordV3,
    EpisodeOpenedRecord,
)
from trader_domain.brain_specs import SPECS
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual native fixture IPC")


def test_default_predict_produces_hypothetical_final_without_financial_authority(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with actual.production_world(
            tmp_path, owned_status_files, ai_book=AiBook.PREDICT_ONLY, native_invocations=True
        ) as (given, cycle, pack, boundary):
            assert given.files.effective_values(given.files.values)[AI_BOOK.name] == "PREDICT_ONLY"
            assert given.files.current_paper_origin() is None
            owner = BrainOrderAuthorities(
                given.journal,
                given.store,
                given.clock,
                SPECS,
                current_paper_origin=given.files.current_paper_origin,
            )
            given.runtime.bind_decision_consumer(owner.observe_decision)
            try:
                result = await actual.drive(
                    given, cycle, pack, boundary, final_schema="brain.decision.v1"
                )
                assert result.result.handoff_reason is None
                assert len(result.result.decision_record_hashes) == 1
                assert len(result.finals) == 1
                final = result.finals[0]
                assert final.request.role is Role.FINAL
                assert final.request.output_schema_id == "brain.decision.v1"
                assert isinstance(final.receipt.parsed, Parsed)
                assert isinstance(final.receipt.parsed.answer, DecisionV1)
                entries = given.journal.replay()
                saved = next(
                    entry
                    for entry in entries
                    if entry.record_hash == result.result.decision_record_hashes[0]
                )
                decision = saved.record
                assert isinstance(decision, DecisionRecordV3)
                assert decision.mode is DecisionMode.EARLY
                assert decision.final_origin is None
                assert decision.outcome.final is not None
                assert not any(isinstance(entry.record, DecisionRecordV2) for entry in entries)
                original = next(
                    entry.record
                    for entry in entries
                    if isinstance(entry.record, CycleStartedRecordV3)
                    and entry.record.cycle_id == decision.cycle_id
                )
                assert original.original_final_book is None
                assert original.final_origin is None
                opening = next(
                    entry.record
                    for entry in entries
                    if entry.record_hash == decision.episode_opened_record_hash
                )
                assert isinstance(opening, EpisodeOpenedRecord)
                assert opening.original_final_book is None
                assert opening.final_origin is None
                _same_original_window(original, opening)
                final_entry = next(
                    entry.record
                    for entry in entries
                    if entry.record_hash == decision.final_call_record_hash
                )
                assert isinstance(final_entry, AiCallRecordV3)
                assert final_entry.output_schema_id == "brain.decision.v1"
                view = BrainReadProjection(entries).discussion_view()
                assert view.total == 1
                assert view.rows[0].decision is not None
                assert view.rows[0].decision.mode is DecisionMode.EARLY
                assert view.rows[0].decision.book is None
                assert view.rows[0].decision.final_origin is None
                tip = given.journal.tip
                for book in (RiskBook.PAPER, RiskBook.SIMULATION):
                    assert owner.for_book(book).accepted_entry(decision.decision_id) is None
                    assert owner.for_book(book).registered_authorities() == {}
                assert given.journal.tip == tip
            finally:
                owner.close()

    asyncio.run(run())


def _same_original_window(start: CycleStartedRecordV3, opening: EpisodeOpenedRecord) -> None:
    window = start.original_call_window
    assert window is not None
    # Opening retains the one original issue, expiry, boot and time namespace.
    assert opening.original_call_window == window
    origin = start.forecast_deadline.origin.observation
    assert origin is not None
    assert origin.estimate.offset_ns is not None
    assert window.issued_mono_ns == origin.monotonic_ns
    policy = start.original_cycle_policy
    cadence = policy.cadence_s
    assert cadence is not None
    # PLAN B9: D is next cycle + 300s, even for a hypothetical default FINAL.
    boundary = start.boundary_exch_ms
    assert boundary is not None
    discussion_end_ms = boundary + cadence * 1000 + 300_000
    end_utc_ns = discussion_end_ms * 1_000_000 - origin.estimate.offset_ns
    assert window.expires_mono_ns == origin.monotonic_ns + end_utc_ns - origin.host_utc_ns
    forecast_end_mono = origin.monotonic_ns + (
        start.forecast_deadline.deadline_utc_ns - origin.host_utc_ns
    )
    assert window.expires_mono_ns > forecast_end_mono
