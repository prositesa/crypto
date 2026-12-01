"""Legacy discussion projection from the real verified journal.

The broader B8 score-fixture cohort remains in its source branch. These controls
use current native constructors, physical source hashes and the existing owner.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, cast

import pytest

from tests.unit.brain import discussion_builders as discussion_data
from tests.unit.brain.pack_builders import AS_OF_MS, CYCLE
from tests.unit.brain.record_builders import AT_NS, sample_records
from trader.agent.brain import readviews
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_adminwire import READ_VERBS
from trader_domain.brain_ensemble import discussion_outcome
from trader_domain.brain_ids import cycle_id_of
from trader_domain.brain_records import (
    GENESIS_HASH,
    DecisionMode,
    DecisionRecord,
    DecisionRecordV2,
    RecordKind,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry


def _legacy_decision(
    book: Literal["PAPER", "SIMULATION"] | None = None,
    *,
    cycle_id: str = CYCLE,
    at_utc_ns: int = AT_NS,
) -> DecisionRecord | DecisionRecordV2:
    outcome = discussion_outcome(
        discussion_data.full_quorum(),
        pack_ref=discussion_data.PACK_REF,
        symbol=discussion_data.SYMBOL,
    )
    if book is None:
        return DecisionRecord.of(outcome, cycle_id=cycle_id, at_utc_ns=at_utc_ns)
    return DecisionRecordV2.of(outcome, cycle_id=cycle_id, at_utc_ns=at_utc_ns, book=book)


def test_read_view_verbs_belong_to_the_admin_contract() -> None:
    assert set(readviews.VIEW_VERBS) <= set(READ_VERBS)


def test_verified_empty_prefix_keeps_genesis_and_existing_empty_views(tmp_path: Path) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        entries = journal.replay()
        projection = readviews.BrainReadProjection(entries)
        assert projection.source_tip_hash == journal.tip == GENESIS_HASH
        assert projection.discussion_view() == readviews.DiscussionView(0, journal.tip, (), 0)
        assert projection.scoreboard_view(as_of_ms=AS_OF_MS) == readviews.ScoreboardView(
            as_of_ms=AS_OF_MS, cells=(), aggregates=(), weights=()
        )
        assert projection.calibration_view(as_of_ms=AS_OF_MS).snapshot is None
        assert projection.log_view(as_of_ms=AS_OF_MS).rows == ()
        status = projection.status_view(as_of_ms=AS_OF_MS, providers=())
        assert status.providers == ()
        assert (status.latest_cycle_ms, status.score_as_of_ms) == (None, None)


@pytest.mark.parametrize("book", [None, "PAPER", "SIMULATION"])
def test_legacy_history_preserves_actual_chain_hash_utc_and_unknown_facts(
    tmp_path: Path, book: Literal["PAPER", "SIMULATION"] | None
) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        record = _legacy_decision(book)
        entry = journal.append(record)
        entries = journal.replay()
        projection = readviews.BrainReadProjection(entries)
        view = projection.discussion_view()
        assert view.source_entry_count == projection.entry_count == len(entries)
        assert (
            view.source_tip_hash == projection.source_tip_hash == journal.tip == entry.record_hash
        )
        assert entry.record_hash != canonical_sha256(entry.record.body())
        assert view.total == 1
        (row,) = view.rows
        assert (row.episode_id, row.cycle_id, row.symbol, row.pack_ref) == (
            record.episode_id,
            record.cycle_id,
            record.outcome.symbol,
            record.outcome.pack_ref,
        )
        assert row.opening is None
        decision = row.decision
        assert decision is not None
        assert (decision.source_record_hash, decision.at_utc_ns) == (
            entry.record_hash,
            record.at_utc_ns,
        )
        assert (decision.decision_id, decision.version, decision.book) == (
            record.decision_id,
            record.v,
            book,
        )
        assert decision.mode == (DecisionMode.EARLY if book is None else None)
        assert decision.outcome == record.outcome
        assert decision.published is None
        assert decision.episode_opened_record_hash is None
        assert decision.final_call_record_hash is None
        assert not hasattr(decision, "output_json")


def test_maintained_tail_keeps_physical_order_and_first_semantic_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ManualClock(AT_NS)
    folded: list[int] = []
    original_fold = readviews._Journal.fold

    def fold(owner: readviews._Journal, entry: JournalEntry, position: int) -> None:
        folded.append(position)
        original_fold(owner, entry, position)

    monkeypatch.setattr(readviews._Journal, "fold", fold)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        first = journal.append(_legacy_decision())
        prefix = journal.replay()
        projection = readviews.BrainReadProjection(prefix)
        first_view = projection.discussion_view()
        second_record = _legacy_decision(
            "PAPER", cycle_id=cycle_id_of(AS_OF_MS + 600_000), at_utc_ns=AT_NS - 1
        )
        second = journal.append(second_record)
        clock.advance_ns(1)
        duplicate = journal.append(_legacy_decision(at_utc_ns=clock.now_utc_ns()))
        checkpoint = journal.checkpoint()
        projection.extend((second, duplicate, checkpoint))
        count = len(journal.replay())
        assert duplicate.record_hash != first.record_hash
        assert folded == list(range(count))
        assert projection.entry_count == count
        assert projection.source_tip_hash == journal.tip == checkpoint.record_hash

        view = projection.discussion_view()
        assert (view.source_entry_count, view.source_tip_hash, view.total) == (
            count,
            checkpoint.record_hash,
            2,
        )
        assert view.rows[:1] == first_view.rows
        assert view.rows[-1].cycle_id == second_record.cycle_id
        newest = projection.discussion_view(limit=1)
        assert newest.rows == view.rows[-1:]
        assert newest.total == view.total
        assert projection.discussion_view() == view
        assert folded == list(range(count))
        all_entries = journal.replay()
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        assert journal.replay() == all_entries
        assert readviews.BrainReadProjection(journal.replay()).discussion_view() == view


def test_non_native_tail_leaves_count_tip_and_discussion_unchanged(tmp_path: Path) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        journal.append(_legacy_decision())
        projection = readviews.BrainReadProjection(journal.replay())
        before = projection.discussion_view()
        good = journal.append(_legacy_decision("PAPER", cycle_id=cycle_id_of(AS_OF_MS + 600_000)))
        invalid = cast("Sequence[JournalEntry]", (good, object()))
        with pytest.raises(readviews.ReadViewRefusedError) as captured:
            projection.extend(invalid)
        assert captured.value.code == "READ_ENTRIES_REQUIRED"
        assert projection.source_tip_hash == before.source_tip_hash
        assert projection.entry_count == before.source_entry_count
        assert projection.discussion_view() == before
        projection.extend((good,))
        assert projection.source_tip_hash == good.record_hash
        assert projection.discussion_view().total == 2


def test_conflicting_book_does_not_change_existing_exchange_views(tmp_path: Path) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        start = sample_records()[RecordKind.CYCLE_STARTED]
        journal.append(start)
        projection = readviews.BrainReadProjection(journal.replay())
        as_of = AS_OF_MS
        scoreboard = projection.scoreboard_view(as_of_ms=as_of)
        calibration = projection.calibration_view(as_of_ms=as_of)
        log = projection.log_view(as_of_ms=as_of)
        status = projection.status_view(as_of_ms=as_of, providers=())
        first = journal.append(_legacy_decision("PAPER"))
        conflicting = journal.append(_legacy_decision("SIMULATION"))
        projection.extend((first, conflicting))
        with pytest.raises(readviews.ReadViewRefusedError) as captured:
            projection.discussion_view()
        assert captured.value.code == "READ_DISCUSSION_AMBIGUOUS"
        assert projection.scoreboard_view(as_of_ms=as_of) == scoreboard
        assert projection.calibration_view(as_of_ms=as_of) == calibration
        assert projection.log_view(as_of_ms=as_of) == log
        assert projection.status_view(as_of_ms=as_of, providers=()) == status


@pytest.mark.parametrize("limit", [False, 0, readviews.MAX_LOG_ROWS + 1])
def test_discussion_limit_requires_a_bounded_native_integer(tmp_path: Path, limit: int) -> None:
    with BrainJournal.open(
        tmp_path, ManualClock(AT_NS), state_digest=provider_state_digest
    ) as journal:
        projection = readviews.BrainReadProjection(journal.replay())
        with pytest.raises(readviews.ReadViewRefusedError) as captured:
            projection.discussion_view(limit=limit)
        assert captured.value.code == "READ_LIMIT_REFUSED"
