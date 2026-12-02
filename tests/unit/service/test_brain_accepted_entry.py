"""Actual committed non-LIVE FINAL payload and original immutable source refs."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from tests.unit.service.test_paper_brain_authority import published_authorities
from trader_domain.brain_outputs import DecisionV2, structured_view
from trader_domain.brain_records import AiCallRecord, DecisionRecordV2, JournalEntry
from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def test_actual_registered_entry_exposes_same_v2_and_original_journal_refs(
    tmp_path: Path,
) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "accepted", clock) as (owner, decision_id):
        assert decision_id is not None
        source = owner.for_book(RiskBook.PAPER)
        registered = source.registered_authorities()
        assert decision_id in registered
        before = owner._journal.replay()
        getter = cast(
            "Callable[[str], tuple[DecisionV2, JournalEntry, JournalEntry] | None]",
            getattr(source, "accepted_entry"),  # noqa: B009 -- Original capability is intentionally absent before implementation.
        )
        accepted = getter(decision_id)
        assert accepted is not None
        answer, decision_entry, final_entry = accepted
        assert isinstance(answer, DecisionV2)
        assert answer.is_entry
        assert answer.book is RiskBook.PAPER
        assert decision_entry in before
        assert final_entry in before
        assert isinstance(decision_entry.record, DecisionRecordV2)
        assert isinstance(final_entry.record, AiCallRecord)
        decision, final = decision_entry.record, final_entry.record
        assert decision.decision_id == decision_id
        assert decision.outcome.final is not None
        assert decision.outcome.final.request_id == final.request_id
        assert canonical_sha256(structured_view(answer)) == decision.outcome.final.structured_sha256
        assert final.result.output_json is not None
        original = loads_strict(final.result.output_json.encode("utf-8"))
        assert isinstance(original, dict)
        assert answer.model_dump(mode="json") == original
        assert answer.horizon.max_hold_min > 0
        assert getter(decision_id) == accepted
        assert source.registered_authorities() == registered
        assert owner._journal.replay() == before
