"""Original P4 preview and committed FINAL/RiskRef feed the next request's DATA.

FINAL messages and market inputs are the existing offline component fixtures.
No native CLI, successful order, financial authority or provider is exercised.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_prompt_compiler import route
from tests.unit.brain.test_risk_reference import _actual_reference
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.support import make_intent
from tests.unit.risk.test_engine_app import Source, _world
from tests.unit.service.test_paper_brain_authority import fixture_pack, published_authorities
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.risk_feedback import OriginalRiskFeedback
from trader.risk.engine import RiskEngine
from trader_domain.brain_records import AiCallRecord, RiskRefRecordV1
from trader_domain.brain_wire import request_sha256
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalEntry


@asynccontextmanager
async def original_feedback(
    path: Path,
) -> AsyncIterator[tuple[BrainJournal, EvidencePack, JournalEntry]]:
    case = entry_case()
    repository, clock, _source = _world(case)
    with published_authorities(path, clock) as (owner, decision_id):
        assert decision_id is not None
        accepted = owner.for_book(RiskBook.PAPER).accepted_entry(decision_id)
        assert accepted is not None
        _answer, decision, final = accepted
        assert isinstance(final.record, AiCallRecord)
        intent = make_intent(
            origin="AI",
            decision_id=decision_id,
            sizing={"basis": "RISK_FRACTION", "value": "0.00015"},
            authority_ref=None,
            authority_kind=None,
            authority_valid_until_utc_ns=None,
            authority_scope=None,
        )
        result = await RiskEngine(repository, Source(case)).dry_run(intent)
        assert result.verdict.dry_run
        assert RiskCode.NO_BRAIN_AUTHORITY in result.verdict.reason_codes
        reference = RiskRefRecordV1.of(
            intent,
            result.verdict,
            decision_record_hash=decision.record_hash,
            final_call_record_hash=final.record_hash,
            at_utc_ns=clock.now_utc_ns(),
        )
        # Borrow the original offline fixture's journal, not a new source.
        journal = owner._journal
        original = journal.append(reference)
        pack = fixture_pack(clock.now_utc_ns() // 1_000_000 + 1)
        yield journal, pack, original


def test_original_rejected_preview_supplies_fixed_code_messages_without_balances(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with original_feedback(tmp_path / "original") as (journal, pack, original):
            reference = original.record
            assert isinstance(reference, RiskRefRecordV1)
            before = journal.replay()
            material = OriginalRiskFeedback(journal).capture(pack)
            assert material is not None
            value = material.to_record_for(pack)
            assert value["source_tip"] == original.record_hash
            assert value["records"] == [
                {
                    "symbol": "BTCUSDT",
                    "decision_id": reference.decision_id,
                    "book": reference.book.value,
                    "venue": reference.venue.value,
                    "risk_record_hash": original.record_hash,
                    "decision_record_hash": reference.decision_record_hash,
                    "final_call_record_hash": reference.final_call_record_hash,
                    "verdict_hash": reference.verdict_hash,
                    "at_utc_ns": reference.at_utc_ns,
                    "dry_run": True,
                    "view": reference.view.model_dump(mode="json"),
                    "reason_messages": [
                        {"code": code.value, "message": code.message}
                        for code in reference.view.reason_codes
                    ],
                    "binding_message": (
                        None
                        if reference.view.binding_constraint is None
                        else reference.view.binding_constraint.message
                    ),
                }
            ]
            for forbidden in (b'"approved_quantity"', b'"balance"', b'"output_json"'):
                assert forbidden not in material.document
            assert journal.replay() == before

    asyncio.run(run())


def test_feedback_is_inside_the_original_request_hash_and_cannot_cross_pack(tmp_path: Path) -> None:
    async def run() -> None:
        async with original_feedback(tmp_path / "original") as (journal, pack, original):
            material = OriginalRiskFeedback(journal).capture(pack)
            assert material is not None
            reference = original.record
            assert isinstance(reference, RiskRefRecordV1)
            prefix = journal.replay()
            final = next(
                e.record for e in prefix if e.record_hash == reference.final_call_record_hash
            )
            assert isinstance(final, AiCallRecord)
            deadline = reference.at_utc_ns + 60_000_000_000
            plain = compile_forecast_call(route(), final.cycle_id, pack, deadline, 0, None)
            compiled = compile_forecast_call(
                route(), final.cycle_id, pack, deadline, 0, None, risk_feedback=material
            )
            request = compiled.prepared.outbound_request()
            value = loads_strict(request.user_text.encode("ascii"))
            assert isinstance(value, dict)
            assert canonical_bytes(value["risk_feedback"]) == material.document
            assert compiled.original_risk_feedback_document == material.document
            assert request_sha256(request) != request_sha256(plain.prepared.outbound_request())
            assert compiled.original_pack_document == plain.original_pack_document
            other = fixture_pack(pack.as_of_exch_ms + 1)
            with pytest.raises(ValueError, match="RISK_FEEDBACK_PACK_MISMATCH"):
                compile_forecast_call(
                    route(), final.cycle_id, other, deadline, 0, None, risk_feedback=material
                )
            assert journal.replay() == prefix

    asyncio.run(run())


def test_original_feedback_reopens_from_the_same_committed_journal(tmp_path: Path) -> None:
    async def run() -> None:
        async with original_feedback(tmp_path / "original") as (journal, pack, _original):
            expected = OriginalRiskFeedback(journal).capture(pack)
            clock = journal._clock
        with BrainJournal.open(
            tmp_path / "original" / "journal", clock, state_digest=provider_state_digest
        ) as reopened:
            assert OriginalRiskFeedback(reopened).capture(pack) == expected

    asyncio.run(run())


def test_unavailable_historical_prefix_is_visible_without_inventing_feedback(
    tmp_path: Path,
) -> None:
    # The existing standalone RiskRef component fixture has real P4 preview
    # output but no original FINAL/decision prefix. It is not an accepted trade.
    reference = _actual_reference()
    clock = ManualClock(reference.at_utc_ns)
    pack = fixture_pack(reference.at_utc_ns // 1_000_000 + 1)
    directory = tmp_path / "partial-history"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        reader = OriginalRiskFeedback(journal)
        assert reader.capture(pack) is None
        original = journal.append(reference)
        material = reader.capture(pack)
        assert material is not None
        value = material.to_record_for(pack)
        assert value["records"] == []
        assert value["ineligible_count"] == 1
        assert value["last_ineligible_risk_record_hash"] == original.record_hash
