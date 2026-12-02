"""Verified physical history and real discussion producer with declared unit DATA.

This read-only kernel grants no native peer, provider, charter or order authority.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import discussion_builders as discussion_data
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing short native fixture.
from tests.unit.brain.test_discussion_timing_publication import produce, published, world
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Real opt-in DATA file-custody fixture.
from trader.agent.brain import readviews
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_ensemble import discussion_outcome
from trader_domain.brain_ids import cycle_id_of
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecordV3,
    DecisionMode,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    EpisodeOpenedRecord,
    ExchangeTimingV1,
    RecordKind,
)
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Literal

    from trader_domain.brain_records import JournalEntry


def legacy_decision(
    book: Literal["PAPER", "SIMULATION"] | None = None,
) -> DecisionRecord | DecisionRecordV2:
    outcome = discussion_outcome(
        discussion_data.full_quorum(),
        pack_ref=discussion_data.PACK_REF,
        symbol=discussion_data.SYMBOL,
    )
    if book is None:
        return DecisionRecord.of(outcome, cycle_id=packs.CYCLE, at_utc_ns=old.AT_NS)
    return DecisionRecordV2.of(outcome, cycle_id=packs.CYCLE, at_utc_ns=old.AT_NS, book=book)


@pytest.mark.parametrize("book", [None, "PAPER", "SIMULATION"])
def test_legacy_history_keeps_actual_source_and_utc_with_unknown_opening(
    tmp_path: Path, book: Literal["PAPER", "SIMULATION"] | None
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        record = legacy_decision(book)
        entry = journal.append(record)
        projection = readviews.BrainReadProjection(journal.replay())
        view = projection.discussion_view()
        assert view.source_entry_count == len(journal.replay())
        assert view.source_tip_hash == entry.record_hash
        assert view.total == 1
        (row,) = view.rows
        assert (row.episode_id, row.cycle_id, row.symbol, row.pack_ref) == (
            record.episode_id,
            record.cycle_id,
            record.outcome.symbol,
            record.outcome.pack_ref,
        )
        assert row.opening is None
        assert row.decision is not None
        assert row.decision.source_record_hash == entry.record_hash
        assert row.decision.at_utc_ns == record.at_utc_ns
        assert row.decision.version == record.v
        assert row.decision.book == book
        assert row.decision.mode == (DecisionMode.EARLY if book is None else None)
        assert row.decision.outcome == record.outcome
        assert row.decision.published is None
        assert row.decision.episode_opened_record_hash is None
        assert row.decision.final_call_record_hash is None
        assert readviews.discussion_view(journal.replay()) == view


def test_actual_equal_append_keeps_first_physical_source_and_timestamp(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        record = legacy_decision()
        first = journal.append(record)
        projection = readviews.BrainReadProjection(journal.replay())
        before = projection.discussion_view()
        clock.advance_ns(1000)
        repeated = type(record).model_validate(
            {**record.body(), "at_utc_ns": clock.now_utc_ns()}, strict=True
        )
        second = journal.append(repeated)
        projection.extend((second,))
        after = projection.discussion_view()
        assert after.total == 1
        assert after.rows == before.rows
        assert after.source_entry_count == before.source_entry_count + 1
        assert after.source_tip_hash == second.record_hash
        assert first.record_hash != second.record_hash
        assert readviews.BrainReadProjection(journal.replay()).discussion_view() == after


def test_actual_conflicting_book_identity_refuses_only_the_discussion_area(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        journal.append(legacy_decision("PAPER"))
        journal.append(legacy_decision("SIMULATION"))
        projection = readviews.BrainReadProjection(journal.replay())
        with pytest.raises(readviews.ReadViewRefusedError) as refused:
            projection.discussion_view()
        assert refused.value.code == "READ_DISCUSSION_AMBIGUOUS"
        assert projection.calibration_view(as_of_ms=packs.AS_OF_MS).snapshot is None


@pytest.mark.parametrize("limit", [False, 0, readviews.MAX_LOG_ROWS + 1])
def test_discussion_limit_is_a_bounded_native_integer(limit: int) -> None:
    with pytest.raises(readviews.ReadViewRefusedError) as refused:
        readviews.BrainReadProjection().discussion_view(limit=limit)
    assert refused.value.code == "READ_LIMIT_REFUSED"


def test_empty_prefix_has_actual_genesis_and_no_inferred_episode() -> None:
    result = readviews.BrainReadProjection().discussion_view()
    assert result.source_entry_count == 0
    assert result.source_tip_hash == GENESIS_HASH
    assert result.total == 0
    assert result.rows == ()


def test_maintained_tail_is_bounded_and_queries_do_not_fold_source_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folded: list[int] = []
    original_fold = readviews._Journal.fold

    def fold(owner: readviews._Journal, entry: JournalEntry, position: int) -> None:
        folded.append(position)
        original_fold(owner, entry, position)

    monkeypatch.setattr(readviews._Journal, "fold", fold)
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        journal.append(legacy_decision())
        projection = readviews.BrainReadProjection(journal.replay())
        second = DecisionRecord.of(
            discussion_outcome(
                discussion_data.full_quorum(),
                pack_ref=discussion_data.PACK_REF,
                symbol=discussion_data.SYMBOL,
            ),
            cycle_id=cycle_id_of(packs.AS_OF_MS + 600_000),
            at_utc_ns=clock.now_utc_ns(),
        )
        journal.append(second)
        projection.extend(journal.replay()[projection.entry_count :])
        work = len(folded)
        view = projection.discussion_view(limit=1)
        assert view.total == 2
        assert len(view.rows) == 1
        assert view.rows[0].cycle_id == second.cycle_id
        assert projection.discussion_view(limit=1) == view
        assert projection.discussion_view().total == 2
        assert len(folded) == work
        assert readviews.BrainReadProjection(journal.replay()).discussion_view(limit=1) == view


def copy_recorded_prefix(
    directory: Path,
    entries: tuple[JournalEntry, ...],
    *,
    change: Literal["receipt", "opening", "unknown_publication"],
) -> tuple[JournalEntry, ...]:
    """Strict external DATA with one changed reference/publication; actual append/chain."""
    clock = ManualClock(entries[0].record.at_utc_ns)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        wrong_call = next(entry for entry in entries if isinstance(entry.record, AiCallRecordV3))
        for entry in entries:
            row = entry.record
            if row.at_utc_ns > clock.now_utc_ns():
                clock.advance_ns(row.at_utc_ns - clock.now_utc_ns())
            if row.kind is RecordKind.DAY_ANCHOR:
                continue  # The actual first append owns the new physical day's anchor.
            if row.kind is RecordKind.CHECKPOINT:
                journal.checkpoint()
                continue
            if isinstance(row, DecisionRecordV3):
                fields = row.body()
                if change == "unknown_publication":
                    fields["published"] = ExchangeTimingV1.unavailable("SOURCE_UNAVAILABLE")
                else:
                    fields[
                        "final_call_record_hash"
                        if change == "receipt"
                        else "episode_opened_record_hash"
                    ] = wrong_call.record_hash
                row = DecisionRecordV3.model_validate(fields, strict=True)
            journal.append(row)
        return journal.replay()


@pytest.mark.parametrize("changed_ref", [None, "receipt", "opening", "unknown_publication"])
def test_real_discussion_publication_keeps_prefix_facts_and_original_source_bindings(
    tmp_path: Path,
    owned_status_files: Path,
    changed_ref: Literal["receipt", "opening", "unknown_publication"] | None,
) -> None:
    async def run() -> None:
        actual = tmp_path / "actual"
        actual.mkdir(mode=0o700)
        async with world(actual, owned_status_files) as given:
            result = await produce(given)
            decision_entry, decision = published(given, result)
            entries = given.journal.replay()
            if changed_ref is not None:
                directory = tmp_path / "wrong-source"
                directory.mkdir(mode=0o700)
                changed = copy_recorded_prefix(directory, entries, change=changed_ref)
                if changed_ref == "unknown_publication":
                    projection = readviews.BrainReadProjection(changed)
                    (row,) = projection.discussion_view().rows
                    assert row.opening is not None
                    assert row.decision is not None
                    assert row.decision.published is not None
                    assert row.decision.published.exchange_ms is None
                    assert row.decision.at_utc_ns == decision.at_utc_ns
                    assert not any(
                        isinstance(item.record, DecisionRecordV3)
                        for item in projection.log_view(as_of_ms=packs.AS_OF_MS + 600_000).rows
                    )
                    return
                with pytest.raises(readviews.ReadViewRefusedError) as refused:
                    readviews.BrainReadProjection(changed).discussion_view()
                assert refused.value.code == "READ_DISCUSSION_BINDING_REFUSED"
                return
            cut = entries.index(decision_entry)
            projection = readviews.BrainReadProjection(entries[:cut])
            (opening_only,) = projection.discussion_view().rows
            assert opening_only.opening is not None
            assert opening_only.decision is None
            projection.extend(entries[cut:])
            shown = projection.discussion_view()
            (row,) = shown.rows
            opening = next(
                entry
                for entry in entries
                if entry.record_hash == decision.episode_opened_record_hash
            )
            assert isinstance(opening.record, EpisodeOpenedRecord)
            assert row.opening is not None
            assert row.opening.source_record_hash == opening.record_hash
            assert row.opening.at_utc_ns == opening.record.at_utc_ns
            assert row.opening.opened == opening.record.opened
            assert row.opening.deadline == opening.record.deadline
            assert row.decision is not None
            assert row.decision.source_record_hash == decision_entry.record_hash
            assert row.decision.outcome == decision.outcome
            assert row.decision.published == decision.published
            assert shown.source_entry_count == len(entries)
            assert shown.source_tip_hash == entries[-1].record_hash
            assert shown == readviews.BrainReadProjection(entries).discussion_view()

    asyncio.run(run())
