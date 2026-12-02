"""Closed private history reads over the original Core journal."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import discussion_builders as data
from tests.unit.brain.pack_builders import AS_OF_MS, CYCLE
from tests.unit.brain.test_admin import owners
from trader.agent.brain import journal as journal_io
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection
from trader_domain import brain_adminwire as aw
from trader_domain.brain_ensemble import discussion_outcome
from trader_domain.brain_ids import cycle_id_of
from trader_domain.brain_portal_view import DiscussionRead
from trader_domain.brain_records import GENESIS_HASH, DecisionMode, DecisionRecord, DecisionRecordV2

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry


def _request(*, limit: int = 2) -> aw.AdminDiscussionReadV2:
    return aw.AdminDiscussionReadV2(
        v=2,
        request_id="discussion-read",
        verb="brain.discussion",
        projection="private-discussion/v1",
        query=DiscussionRead(limit=limit),
    )


def _decision(at: int, *, next_cycle: bool = False) -> DecisionRecord | DecisionRecordV2:
    outcome = discussion_outcome(data.full_quorum(), pack_ref=data.PACK_REF, symbol=data.SYMBOL)
    if next_cycle:
        return DecisionRecordV2.of(
            outcome,
            cycle_id=cycle_id_of(AS_OF_MS + 600_000),
            at_utc_ns=at,
            book="PAPER",
        )
    return DecisionRecord.of(outcome, cycle_id=CYCLE, at_utc_ns=at)


def test_discussion_requires_the_bound_typed_capability(tmp_path: Path) -> None:
    with owners(tmp_path) as (_, _, journal, _, _, admin):
        typed = admin.handle(_request())
        assert isinstance(typed, aw.AdminRefusedV2)
        assert typed.code == "CAPABILITY_UNAVAILABLE"
        admin.bind_discussion_projection(BrainReadProjection(journal.replay()))
        legacy = admin.handle(
            aw.AdminRead(v=1, request_id="legacy-discussion", verb="brain.discussion")
        )
        generic = admin.handle(
            aw.AdminReadV2(v=2, request_id="generic-discussion", verb="brain.discussion")
        )
        assert isinstance(legacy, aw.AdminRefused)
        assert isinstance(generic, aw.AdminRefusedV2)
        assert legacy.code == generic.code == "CAPABILITY_UNAVAILABLE"


def test_discussion_reads_verified_empty_and_appended_legacy_entries_without_full_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_replay(_owner: BrainJournal) -> tuple[JournalEntry, ...]:
        raise AssertionError("discussion query replayed the whole journal")

    with owners(tmp_path) as (_, clock, journal, _, _, admin):
        admin.bind_discussion_projection(BrainReadProjection(journal.replay()))
        empty = admin.handle(_request())
        assert isinstance(empty, aw.AdminDiscussionStateV2)
        assert empty.view.source_entry_count == empty.view.total == 0
        assert empty.view.source_tip_hash == GENESIS_HASH
        assert empty.view.rows == ()

        first = journal.append(_decision(clock.now_utc_ns()))
        prefix = journal.replay()
        with monkeypatch.context() as patch:
            patch.setattr(BrainJournal, "replay", unexpected_replay)
            first_reply = admin.handle(_request())
        assert isinstance(first_reply, aw.AdminDiscussionStateV2)
        assert first_reply.view.source_entry_count == len(prefix)
        (first_row,) = first_reply.view.rows
        assert first_row.decision is not None
        assert first_row.decision.source_record_hash == first.record_hash
        assert first_row.decision.version == 1
        assert first_row.decision.mode is DecisionMode.EARLY

        second = journal.append(_decision(clock.now_utc_ns(), next_cycle=True))
        current = journal.replay()
        latest_only = _request(limit=1)
        with monkeypatch.context() as patch:
            patch.setattr(BrainJournal, "replay", unexpected_replay)
            latest = admin.handle(latest_only)
            combined = admin.handle(_request())
        assert isinstance(latest, aw.AdminDiscussionStateV2)
        assert isinstance(combined, aw.AdminDiscussionStateV2)
        assert latest.request_id == latest_only.request_id
        assert latest.query == latest_only.query
        assert latest.view.total == combined.view.total == 2
        assert latest.view.source_entry_count == len(current)
        assert latest.view.source_tip_hash == journal.tip == second.record_hash
        (latest_row,) = latest.view.rows
        assert latest_row.decision is not None
        assert latest_row.decision.source_record_hash == second.record_hash
        assert latest_row.decision.version == 2
        assert latest_row.decision.book == "PAPER"
        assert latest_row.opening is latest_row.decision.published is None
        assert combined.view.rows == (first_row, latest_row)


def test_discussion_refuses_a_different_verified_prefix(tmp_path: Path) -> None:
    with owners(tmp_path) as (_, clock, journal, runtime, _, admin):
        journal.append(_decision(clock.now_utc_ns()))
        projection = BrainReadProjection(journal.replay())
        admin.bind_discussion_projection(projection)
        second = journal.append(_decision(clock.now_utc_ns(), next_cycle=True))
        clock.advance_ns(1)
        other_journal = tmp_path / "other-journal"
        other_journal.mkdir(mode=0o700)
        with BrainJournal.open(other_journal, clock, state_digest=provider_state_digest) as foreign:
            foreign.append(_decision(clock.now_utc_ns()))
            foreign_second = foreign.append(_decision(clock.now_utc_ns(), next_cycle=True))
        projection.extend((foreign_second,))
        assert projection.entry_count == len(journal.replay())
        assert projection.source_tip_hash != second.record_hash
        failed = admin.handle(_request())
        assert isinstance(failed, aw.AdminRefusedV2)
        assert failed.code == "CAPABILITY_UNAVAILABLE"
        assert journal.tip == second.record_hash
        assert runtime.available


@pytest.mark.parametrize("state", ["closed", "broken"])
def test_discussion_refuses_closed_or_broken_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    with owners(tmp_path) as (_, clock, journal, runtime, _, admin):
        journal.append(_decision(clock.now_utc_ns()))
        admin.bind_discussion_projection(BrainReadProjection(journal.replay()))
        if state == "closed":
            journal.close()
        else:
            with monkeypatch.context() as patch:
                patch.setattr(journal_io, "_write", lambda _fd, _data: 0)
                with pytest.raises(JournalBrokenError):
                    journal.append(_decision(clock.now_utc_ns(), next_cycle=True))
            assert journal.broken
        failed = admin.handle(_request())
        assert isinstance(failed, aw.AdminRefusedV2)
        assert failed.code == "PENDING_OR_BROKEN"
        assert not runtime.available
