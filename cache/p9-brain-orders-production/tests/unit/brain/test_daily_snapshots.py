"""Real daily journal/restart and point-in-time DATA controls, no router claim."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.brain import test_scores as inputs
from tests.unit.brain.pack_builders import AS_OF_MS
from tests.unit.brain.record_builders import daily_snapshot_plan
from tests.unit.brain.test_original_timing_runtime import Observations
from trader.agent.brain.daily_snapshots import DailySnapshots, eligible_snapshot_entries
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection, ReadViewRefusedError
from trader.agent.brain.scores import ScorePolicy, WeightBook
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import (
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    DailySnapshotPlannedRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
    read_entry,
)
from trader_domain.brain_weights import WeightPolicy
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_records import JournalEntry, JournalRecord
    from trader_domain.clock_service import OwnedExchangeObservation

DAY_NS = 86_400 * NS_PER_S
DUE_NS = (
    inputs.ready_ms(0, inputs.FOUR_HOURS_S) * NS_PER_MS // DAY_NS + 1
) * DAY_NS + 1800 * NS_PER_S
POLICY = ScorePolicy(cadence_s=900, weights=WeightPolicy(), parent=Decimal("0.1"))


def source() -> inputs.World:
    return inputs.world([inputs.Answer(inputs.A, horizons=inputs.BOTH)])


def seed(journal: BrainJournal, clock: ManualClock, given: inputs.World, now_ns: int) -> None:
    for record in sorted(given.records, key=lambda row: row.at_utc_ns):
        assert record.at_utc_ns >= clock.now_utc_ns()
        clock.advance_ns(record.at_utc_ns - clock.now_utc_ns())
        journal.append(record)
    clock.advance_ns(now_ns - clock.now_utc_ns())


def assert_original_outputs(
    entries: tuple[JournalEntry, ...], first_hash: str, original_asof: int, clock: ManualClock
) -> None:
    outputs = [
        entry
        for entry in entries
        if isinstance(entry.record, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2))
    ]
    assert len(outputs) == 3
    assert sum(entry.record_hash == first_hash for entry in outputs) == 1
    for entry in outputs:
        assert read_entry(entry.line()) == entry
        row = entry.record
        assert isinstance(row, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2))
        assert row.snapshot.as_of_ms == original_asof
        if entry.record_hash != first_hash:
            assert row.at_utc_ns == clock.now_utc_ns()
        if isinstance(row, WeightSnapshotRecordV2):
            assert row.snapshot.w_clim == POLICY.weights.w_clim_initial


def append_later_source(journal: BrainJournal, clock: ManualClock, given: inputs.World) -> None:
    index = (clock.now_utc_ns() // NS_PER_MS - AS_OF_MS) // inputs.CADENCE_MS + 1
    pack, records = inputs.cycle_records(index, [inputs.Answer(inputs.B, horizons=inputs.BOTH)])
    later = inputs.World(tuple(records), {pack.content_sha256(): pack})
    given.packs.update(later.packs)
    seed(journal, clock, later, records[-1].at_utc_ns)


def assert_completed_views(
    projection: BrainReadProjection, entries: tuple[JournalEntry, ...], original_asof: int, cut: int
) -> None:
    restart_view = BrainReadProjection(entries)
    assert projection.scoreboard_view(as_of_ms=original_asof) == restart_view.scoreboard_view(
        as_of_ms=original_asof
    )
    assert projection.scoreboard_view(as_of_ms=original_asof).weights == ()
    assert len(projection.scoreboard_view(as_of_ms=cut).weights) == 2
    assert projection.calibration_view(as_of_ms=cut).snapshot is not None
    assert eligible_snapshot_entries(entries, as_of_ms=original_asof) == ()


def assert_unpublished_not_previous(
    journal: BrainJournal,
    clock: ManualClock,
    given: inputs.World,
    entries: tuple[JournalEntry, ...],
    as_of_ms: int,
) -> None:
    policy = replace(POLICY, weights=replace(POLICY.weights, w_clim_initial=Decimal("0.4")))
    books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: policy)
    prepared = books.prepare_daily(entries, as_of_ms)
    assert all(row.snapshot.w_clim == Decimal("0.4") for row in prepared.weights)


def test_due_uses_actual_host_point_but_asof_requires_its_exchange_observation(
    tmp_path: Path,
) -> None:
    given = source()
    clock = ManualClock(given.records[0].at_utc_ns)
    observations = Observations(clock, offset_ns=37 * NS_PER_S)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given, DUE_NS - 1)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: POLICY)
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        before = journal.replay()
        assert daily.tick().state == "NOT_DUE"
        assert journal.replay() == before
        clock.advance_ns(1)
        observations.unavailable = True
        held = daily.tick()
        assert held.state == "HOLD"
        assert held.reason == "DAILY_EXCHANGE_TIME_UNAVAILABLE"
        assert journal.replay() == before
        observations.unavailable = False
        result = daily.tick()
        assert result.state == "COMPLETE"
        plan = next(
            e.record for e in journal.replay() if isinstance(e.record, DailySnapshotPlannedRecord)
        )
        assert plan.utc_day == DUE_NS // DAY_NS
        assert plan.as_of_ms == (DUE_NS + observations.offset_ns) // NS_PER_MS
        assert plan.observed == result.observed
        assert plan.policy.cadence_s == POLICY.cadence_s
        assert plan.policy.parent == POLICY.parent
        assert plan.policy.weights.to_policy() == POLICY.weights
        prefix = tuple(e.line() for e in journal.replay())
        assert daily.tick().state == "COMPLETE"
        assert tuple(e.line() for e in journal.replay()) == prefix


def test_partial_restart_keeps_original_prefix_policy_and_actual_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = source()
    clock = ManualClock(given.records[0].at_utc_ns)
    observations = Observations(clock)
    policy = [POLICY]
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given, DUE_NS)
        projection = BrainReadProjection(journal.replay())
        original_count = len(journal.replay())
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: policy[0])
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        append = journal.append
        published = 0

        def interrupted(record: JournalRecord) -> JournalEntry:
            nonlocal published
            if isinstance(record, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2)):
                published += 1
                if published == 2:
                    raise OSError("declared second daily append failure")
            return append(record)

        with monkeypatch.context() as patch:
            patch.setattr(journal, "append", interrupted)
            with pytest.raises(OSError, match="declared second daily append failure"):
                daily.tick()
        partial = journal.replay()
        (planned,) = [e for e in partial if isinstance(e.record, DailySnapshotPlannedRecord)]
        (first,) = [e for e in partial if isinstance(e.record, WeightSnapshotRecordV2)]
        assert isinstance(planned.record, DailySnapshotPlannedRecord)
        original_asof = planned.record.as_of_ms
        projection.extend(partial[original_count:])
        assert projection.scoreboard_view(as_of_ms=original_asof).weights == ()
        assert projection.calibration_view(as_of_ms=original_asof).snapshot is None
        policy[0] = replace(POLICY, weights=replace(POLICY.weights, w_clim_initial=Decimal("0.4")))
    clock.advance_ns(600 * NS_PER_S)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        append_later_source(journal, clock, given)
        restored = DailySnapshots(
            journal,
            clock,
            books=WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: policy[0]),
            observe=observations.observe,
        )
        result = restored.tick()
        assert result.state == "COMPLETE"
        assert result.plan_record_hash == planned.record_hash
        entries = journal.replay()
        assert tuple(e.line() for e in entries[: len(partial)]) == tuple(e.line() for e in partial)
        assert_original_outputs(entries, first.record_hash, original_asof, clock)
        assert all(
            {member.provider for member in entry.record.snapshot.members} == {inputs.A}
            for entry in entries
            if isinstance(entry.record, WeightSnapshotRecordV2)
        )
        projection.extend(entries[len(partial) :])
        cut = clock.now_utc_ns() // NS_PER_MS
        assert_completed_views(projection, entries, original_asof, cut)
        assert_unpublished_not_previous(journal, clock, given, entries, original_asof + 60_000)


def test_unknown_publication_is_not_repaired_by_retimestamping_it(tmp_path: Path) -> None:
    given = source()
    clock = ManualClock(given.records[0].at_utc_ns)
    observations = Observations(clock)
    captures = 0

    def observe() -> OwnedExchangeObservation:
        nonlocal captures
        captures += 1
        observations.unavailable = captures > 1
        return observations.observe()

    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given, DUE_NS)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: POLICY)
        daily = DailySnapshots(journal, clock, books=books, observe=observe)
        result = daily.tick()
        assert result.state == "HOLD"
        assert result.reason == "DAILY_PUBLICATION_UNKNOWN"
        before = tuple(e.line() for e in journal.replay())
        observations.unavailable = False
        restored = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        assert restored.tick().reason == "DAILY_PUBLICATION_UNKNOWN"
        assert tuple(e.line() for e in journal.replay()) == before
        projection = BrainReadProjection(journal.replay())
        assert projection.scoreboard_view(as_of_ms=DUE_NS // NS_PER_MS + 1000).weights == ()
        assert projection.calibration_view(as_of_ms=DUE_NS // NS_PER_MS + 1000).snapshot is None


def test_old_unknown_publication_does_not_block_the_next_known_daily_plan(tmp_path: Path) -> None:
    given = source()
    clock = ManualClock(given.records[0].at_utc_ns)
    observations = Observations(clock)
    captures = 0

    def first_day() -> OwnedExchangeObservation:
        nonlocal captures
        captures += 1
        observations.unavailable = captures > 1
        return observations.observe()

    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given, DUE_NS)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: POLICY)
        old = DailySnapshots(journal, clock, books=books, observe=first_day).tick()
        assert old.reason == "DAILY_PUBLICATION_UNKNOWN"
        old_entries = journal.replay()
        immutable = tuple(entry.line() for entry in old_entries)
        clock.advance_ns(DAY_NS)
        observations.unavailable = False
        fresh = DailySnapshots(journal, clock, books=books, observe=observations.observe).tick()
        assert fresh.state == "COMPLETE"
        assert fresh.plan_record_hash != old.plan_record_hash
        assert fresh.utc_day == DUE_NS // DAY_NS + 1
        entries = journal.replay()
        assert tuple(entry.line() for entry in entries[: len(old_entries)]) == immutable
        assert eligible_snapshot_entries(entries, as_of_ms=DUE_NS // NS_PER_MS + 1000) == ()
        eligible = eligible_snapshot_entries(entries, as_of_ms=clock.now_utc_ns() // NS_PER_MS)
        assert len(eligible) == 3
        for entry in eligible:
            assert isinstance(entry.record, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2))
            assert entry.record.daily_plan_record_hash == fresh.plan_record_hash
            assert entry.record.published.exchange_ms is not None
        assert sum(isinstance(entry.record, DailySnapshotPlannedRecord) for entry in entries) == 2


def test_notice_sources_survive_actual_later_v1_publication_and_full_prefix_restore(
    tmp_path: Path,
) -> None:
    given = inputs.world(
        [
            inputs.Answer(inputs.A, horizons=inputs.BOTH),
            inputs.Answer(
                ProviderId.OLLAMA, model="local-model", cli_version="0.40.3", horizons=inputs.BOTH
            ),
        ]
    )
    clock = ManualClock(given.records[0].at_utc_ns)
    observations = Observations(clock)
    current = [POLICY]
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given, DUE_NS)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: current[0])
        assert books.publish(DUE_NS // NS_PER_MS).reason is None
        original_refs = {
            entry.record_hash
            for entry in journal.replay()
            if isinstance(entry.record, WeightSnapshotRecord)
        }
        projection = BrainReadProjection(journal.replay())
        cursor = len(journal.replay())
        clock.advance_ns(DAY_NS // 2)
        late_asof = clock.now_utc_ns() // NS_PER_MS
        current[0] = replace(
            POLICY, weights=replace(POLICY.weights, local_weight_cap=Decimal("0.20"))
        )
        delayed = books.prepare_daily(journal.replay(), late_asof)
        clock.advance_ns(DAY_NS // 2)
        current[0] = replace(
            POLICY, weights=replace(POLICY.weights, local_weight_cap=Decimal("0.30"))
        )
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe).tick()
        assert daily.state == "COMPLETE"
        projection.extend(journal.replay()[cursor:])
        cut = clock.now_utc_ns() // NS_PER_MS
        original_notices = projection.scoreboard_view(as_of_ms=cut).weight_changes
        assert len(original_notices) == 4
        assert {notice.previous_record_hash for notice in original_notices} == original_refs
        cursor = len(journal.replay())
        clock.advance_ns(60 * NS_PER_S)
        for row in delayed.weights:
            journal.append(
                WeightSnapshotRecord(
                    at_utc_ns=clock.now_utc_ns(),
                    snapshot=row.snapshot,
                    snapshot_sha256=row.snapshot_sha256,
                )
            )
        assert delayed.calibration is not None
        journal.append(
            CalibrationSnapshotRecord(
                at_utc_ns=clock.now_utc_ns(),
                snapshot=delayed.calibration.snapshot,
                snapshot_sha256=delayed.calibration.snapshot_sha256,
            )
        )
        late_tail = journal.replay()[cursor:]
        assert all(entry.record.at_utc_ns == clock.now_utc_ns() for entry in late_tail)
        projection.extend(late_tail)
        restored = BrainReadProjection(journal.replay())
        # V1 retains its original payload-asof visibility after a genuinely later append.
        legacy = projection.scoreboard_view(as_of_ms=late_asof)
        assert legacy == restored.scoreboard_view(as_of_ms=late_asof)
        assert {row.snapshot_sha256 for row in legacy.weights} == {
            row.snapshot_sha256 for row in delayed.weights
        }
        assert projection.scoreboard_view(as_of_ms=cut).weight_changes == original_notices
        assert restored.scoreboard_view(as_of_ms=cut).weight_changes == original_notices


def test_actual_weight_change_notices_have_two_sources_and_strict_threshold(tmp_path: Path) -> None:
    given = inputs.world(
        [
            inputs.Answer(inputs.A, horizons=inputs.BOTH),
            inputs.Answer(
                ProviderId.OLLAMA,
                model="local-model",
                cli_version="0.40.3",
                horizons=inputs.BOTH,
            ),
        ]
    )
    clock = ManualClock(given.records[0].at_utc_ns)
    observations = Observations(clock)
    current = [POLICY]
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given, DUE_NS)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: current[0])
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        assert daily.tick().state == "COMPLETE"
        projection = BrainReadProjection(journal.replay())
        first_cut = clock.now_utc_ns() // NS_PER_MS
        assert projection.scoreboard_view(as_of_ms=first_cut).weight_changes == ()
        cursor = len(journal.replay())
        clock.advance_ns(DAY_NS)
        current[0] = replace(
            POLICY, weights=replace(POLICY.weights, local_weight_cap=Decimal("0.30"))
        )
        assert daily.tick().state == "COMPLETE"
        projection.extend(journal.replay()[cursor:])
        second_cut = clock.now_utc_ns() // NS_PER_MS
        notices = projection.scoreboard_view(as_of_ms=second_cut).weight_changes
        assert len(notices) == 4
        indexed = {entry.record_hash: entry.record for entry in journal.replay()}
        for notice in notices:
            old, new = indexed[notice.previous_record_hash], indexed[notice.current_record_hash]
            assert isinstance(old, WeightSnapshotRecordV2)
            assert isinstance(new, WeightSnapshotRecordV2)
            assert old.snapshot_sha256 == notice.previous_snapshot_sha256
            assert new.snapshot_sha256 == notice.current_snapshot_sha256
            assert notice.before == next(
                member.weight
                for member in old.snapshot.members
                if member.provider is notice.provider_id
            )
            assert notice.after == next(
                member.weight
                for member in new.snapshot.members
                if member.provider is notice.provider_id
            )
            assert abs(notice.after - notice.before) > Decimal("0.05")
        assert projection.scoreboard_view(as_of_ms=first_cut).weight_changes == ()
        cursor = len(journal.replay())
        clock.advance_ns(DAY_NS)
        assert daily.tick().state == "COMPLETE"
        projection.extend(journal.replay()[cursor:])
        third_cut = clock.now_utc_ns() // NS_PER_MS
        assert projection.scoreboard_view(as_of_ms=third_cut).weight_changes == notices
        assert projection.scoreboard_view(as_of_ms=third_cut) == BrainReadProjection(
            journal.replay()
        ).scoreboard_view(as_of_ms=third_cut)


@pytest.mark.parametrize(
    ("field", "value"), [("v", True), ("utc_day", True), ("unregistered", "x")]
)
def test_external_daily_plan_codec_refuses_strict_types_and_unknown_fields(
    field: str, value: object
) -> None:
    original = daily_snapshot_plan()
    document = original.model_dump(mode="python")
    document[field] = value
    with pytest.raises(ValidationError):
        DailySnapshotPlannedRecord.model_validate(document, strict=True)


@pytest.mark.parametrize(
    ("broken", "code"),
    [("foreign_plan", "DAILY_PLAN_REQUIRED"), ("duplicate_weight", "DAILY_WEIGHT_ROSTER_REFUSED")],
)
def test_external_daily_publication_must_match_one_original_plan_and_roster(
    tmp_path: Path, broken: str, code: str
) -> None:
    given = source()
    clock = ManualClock(given.records[0].at_utc_ns)
    observations = Observations(clock)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        seed(journal, clock, given, DUE_NS)
        books = WeightBook(journal, clock, load_pack=given.packs.get, policy=lambda: POLICY)
        daily = DailySnapshots(journal, clock, books=books, observe=observations.observe)
        assert daily.tick().state == "COMPLETE"
        first = next(
            entry.record
            for entry in journal.replay()
            if isinstance(entry.record, WeightSnapshotRecordV2)
        )
        fields = first.model_dump(mode="python")
        if broken == "foreign_plan":
            fields["daily_plan_record_hash"] = "f" * 64
        external = WeightSnapshotRecordV2.model_validate(fields, strict=True)
        journal.append(external)
        before = tuple(entry.line() for entry in journal.replay())
        refused = daily.tick()
        assert refused.state == "HOLD"
        assert refused.reason == code
        assert tuple(entry.line() for entry in journal.replay()) == before
        with pytest.raises(ReadViewRefusedError, match=code):
            BrainReadProjection(journal.replay()).scoreboard_view(as_of_ms=DUE_NS // NS_PER_MS)
