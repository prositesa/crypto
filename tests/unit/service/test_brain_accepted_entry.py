"""Actual committed non-LIVE FINAL payload and original immutable source refs."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.service.test_paper_brain_authority import published_authorities
from tests.unit.service.test_unsupported_brain_authority_history import _decision_data
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.paper_brain_authority import (
    BrainAuthorityUnavailableError,
    BrainOrderAuthorities,
)
from trader_domain.brain_outputs import DecisionV2, structured_view
from trader_domain.brain_records import AiCallRecord, DecisionRecordV2, JournalEntry
from trader_domain.brain_specs import SPECS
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


def test_entry_read_does_not_cross_book_or_reopen_a_closed_owner(tmp_path: Path) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "accepted", clock) as (owner, decision_id):
        assert decision_id is not None
        before = owner._journal.replay()
        assert owner.for_book(RiskBook.SIMULATION).accepted_entry(decision_id) is None
        assert owner.for_book(RiskBook.PAPER).accepted_entry("unknown-entry") is None
        assert owner._journal.replay() == before
        owner.close()
        with pytest.raises(
            BrainAuthorityUnavailableError, match="BRAIN_AUTHORITY_SOURCE_UNAVAILABLE"
        ):
            owner.for_book(RiskBook.PAPER).accepted_entry(decision_id)


@pytest.mark.parametrize("case", ["legacy", "veto", "without_final"])
def test_entry_read_never_promotes_a_legacy_vetoed_or_incomplete_decision(
    tmp_path: Path, case: str
) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(
        tmp_path / case,
        clock,
        legacy=case == "legacy",
        veto=case == "veto",
        without_final=case == "without_final",
    ) as (owner, decision_id):
        before = owner._journal.replay()
        source = owner.for_book(RiskBook.PAPER)
        assert source.registered_authorities() == {}
        assert source.accepted_entry(decision_id or "unregistered-entry") is None
        assert owner._journal.replay() == before


def test_physical_reopen_returns_same_entry_and_refs_without_republication(tmp_path: Path) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    directory = tmp_path / "accepted"
    with published_authorities(directory, clock) as (owner, decision_id):
        assert decision_id is not None
        original = owner.for_book(RiskBook.PAPER).accepted_entry(decision_id)
        assert original is not None
        original_lines = tuple(entry.line() for entry in owner._journal.replay())
    with (
        BrainJournal.open(
            directory / "journal", clock, state_digest=provider_state_digest
        ) as journal,
        PackStore(directory / "packs") as packs,
    ):
        recovered = BrainOrderAuthorities(journal, packs, clock, SPECS)
        try:
            assert recovered.for_book(RiskBook.PAPER).accepted_entry(decision_id) == original
            assert tuple(entry.line() for entry in journal.replay()) == original_lines
        finally:
            recovered.close()


def test_entry_read_retains_the_existing_unsupported_history_hold(tmp_path: Path) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "accepted", clock) as (owner, decision_id):
        assert decision_id is not None
        assert owner.for_book(RiskBook.PAPER).accepted_entry(decision_id) is not None
        # Existing strict codec DATA with a DECLARED UNPROVEN external opening;
        # it supplies no ordinary V3 production or new order authority.
        _decision_data(owner)
        before = owner._journal.replay()
        with pytest.raises(BrainAuthorityUnavailableError, match="BRAIN_UNSUPPORTED_HISTORY"):
            owner.for_book(RiskBook.PAPER).accepted_entry(decision_id)
        assert owner._journal.replay() == before


def test_entry_read_holds_when_original_pack_source_is_absent(tmp_path: Path) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    with published_authorities(tmp_path / "accepted", clock) as (owner, decision_id):
        assert decision_id is not None
        empty_path = tmp_path / "empty-packs"
        empty_path.mkdir(mode=0o700)
        with PackStore(empty_path) as missing_packs:
            borrowed = BrainOrderAuthorities(owner._journal, missing_packs, clock, SPECS)
            try:
                with pytest.raises(
                    BrainAuthorityUnavailableError, match="BRAIN_ORDER_STATEMENT_JOIN_CHANGED"
                ):
                    borrowed.for_book(RiskBook.PAPER).accepted_entry(decision_id)
            finally:
                borrowed.close()
