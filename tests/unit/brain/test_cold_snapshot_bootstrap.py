"""Actual Daily/WeightBook cold membership, same native unit transport and journal.

Declared market/clock/HELLO/answers remain unit DATA, not a Linux-native release
or financial approval. Only the original publishers append the snapshot rows.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_cold_start_snapshots import (
    _assert_zero_history_snapshots,
    _complete_first_forecast,
)
from tests.unit.brain.test_hb1_actual_producers import ProducerWorld, Q, native_answer, world
from tests.unit.brain.test_original_timing_runtime import WAIT_S
from tests.unit.brain.test_original_window_producer import BracketClock
from tests.unit.brain.test_runtime import probe
from tests.unit.service import canary_status_fixture as codex_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Same original private native-input fixture.
from tests.unit.service.test_brain_daily_snapshots import UnitObservedTime
from trader.agent.brain.daily_snapshots import (
    DailySnapshotIndex,
    DailySnapshotRefusedError,
    DailySnapshots,
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.readviews import BrainReadProjection, ReadViewRefusedError, _History
from trader.agent.brain.scores import WeightBook
from trader.sys.service.brain_snapshots import daily_score_policy, production_daily_snapshots
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_records import (
    DAILY_DUE_UTC_NS,
    DAILY_UTC_DAY_NS,
    GENESIS_HASH,
    AdminVerb,
    AiCallRecordV3,
    CycleStartedRecordV3,
    DailySnapshotPlannedRecord,
    WeightSnapshotRecordV2,
    read_entry,
)
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainInvocationV1,
    LinkVerb,
    SignInEvent,
    SignInState,
)
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.daily_snapshots import DailyBatch
    from trader_domain.brain_catalog import ProviderId
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_scoring import ScoreCell
    from trader_domain.brain_weights import WeightSnapshot


def _daily(given: ProducerWorld) -> DailySnapshots:
    return production_daily_snapshots(
        given.runtime, given.files, given.store, UnitObservedTime(given.clock)
    )


def _weights(batch: DailyBatch) -> tuple[WeightSnapshotRecordV2, ...]:
    return tuple(
        entry.record for entry in batch.outputs if isinstance(entry.record, WeightSnapshotRecordV2)
    )


def _assert_reopened(
    path: Path, clock: BracketClock, entries: tuple[JournalEntry, ...], last: DailyBatch
) -> None:
    with BrainJournal.open(path, clock, state_digest=provider_state_digest) as restored:
        actual = restored.replay()
        tail, count, tip = restored.tail_from(0, GENESIS_HASH)
        assert tail == actual
        assert count == len(actual)
        assert tip == actual[-1].record_hash
        assert restored.tail_from(count, tip) == ((), count, tip)
        with pytest.raises(ValueError, match="journal prefix is unavailable"):
            restored.tail_from(count, GENESIS_HASH)
        with pytest.raises(ValueError, match="journal prefix is unavailable"):
            restored.tail_from(count + 1, tip)
        assert tuple(entry.line() for entry in actual[: len(entries)]) == tuple(
            entry.line() for entry in entries
        )
        assert not any(
            isinstance(entry.record, DailySnapshotPlannedRecord) for entry in actual[len(entries) :]
        )
        rebuilt = DailySnapshotIndex(actual)
        assert rebuilt.published_batch(last.entry.record_hash) == last
        as_of = clock.now_utc_ns() // NS_PER_MS
        assert BrainReadProjection(actual).scoreboard_view(as_of_ms=as_of) == (
            BrainReadProjection(entries).scoreboard_view(as_of_ms=as_of)
        )
        assert BrainReadProjection(actual).calibration_view(as_of_ms=as_of) == (
            BrainReadProjection(entries).calibration_view(as_of_ms=as_of)
        )


def test_first_boot_before_daily_due_publishes_original_prior_and_survives_reopen(
    tmp_path: Path, owned_status_files: Path
) -> None:
    clock = BracketClock(old.AT_NS // DAILY_UTC_DAY_NS * DAILY_UTC_DAY_NS + DAILY_DUE_UTC_NS // 2)

    async def run() -> tuple[tuple[JournalEntry, ...], DailyBatch]:
        async with world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            clock=clock,
            native_invocations=True,
        ) as given:
            daily = _daily(given)
            first = daily.tick()
            assert first.state == "COMPLETE"
            assert first.plan_record_hash is not None
            batch = DailySnapshotIndex(given.journal.replay()).published_batch(
                first.plan_record_hash
            )
            assert batch.plan.bootstrap is not None
            assert batch.plan.bootstrap.knowledge_plan_record_hash is None
            assert batch.plan.bootstrap.previous_plan_record_hash is None
            assert batch.plan.forecast_cells
            request = await _complete_first_forecast(given, boundary_ms=given.pack.as_of_exch_ms)
            entries = given.journal.replay()
            (start,) = (
                entry for entry in entries if isinstance(entry.record, CycleStartedRecordV3)
            )
            assert given.pool.last_refusal is None, given.pool.last_refusal
            _assert_zero_history_snapshots(given, entries[: entries.index(start)], request)
            repeated = daily.tick()
            assert repeated.plan_record_hash == first.plan_record_hash
            assert len(DailySnapshotIndex(given.journal.replay()).batches()) == 1
            return given.journal.replay(), batch

    entries, batch = asyncio.run(run())
    _assert_reopened(tmp_path / "journal", clock, entries, batch)


def test_enable_after_original_empty_daily_keeps_knowledge_and_old_prefix(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as given:
            # Existing legacy owner publishes the genuinely empty performance history.
            legacy = DailySnapshots(
                given.journal,
                given.clock,
                books=WeightBook(
                    given.journal,
                    given.clock,
                    load_pack=given.store.get,
                    policy=lambda: daily_score_policy(given.files),
                ),
                observe=UnitObservedTime(given.clock).observe,
            )
            empty = legacy.tick()
            assert empty.state == "COMPLETE"
            assert empty.plan_record_hash is not None
            old_prefix = given.journal.replay()
            original = DailySnapshotIndex(old_prefix).published_batch(empty.plan_record_hash)
            assert original.outputs == ()
            assert original.plan.forecast_cells is None
            assert original.plan.bootstrap is None
            assert "forecast_cells" not in original.plan.body()
            assert "bootstrap" not in original.plan.body()
            assert read_entry(original.entry.line()).line() == original.entry.line()
            given.clock.advance_ns(NS_PER_MS)
            daily = _daily(given)
            result = daily.tick()
            assert result.state == "COMPLETE"
            assert result.plan_record_hash is not None
            assert result.plan_record_hash != empty.plan_record_hash
            entries = given.journal.replay()
            child = DailySnapshotIndex(entries).published_batch(result.plan_record_hash)
            assert child.plan.bootstrap is not None
            assert child.plan.bootstrap.knowledge_plan_record_hash == original.entry.record_hash
            assert child.plan.bootstrap.previous_plan_record_hash == original.entry.record_hash
            assert (child.plan.as_of_ms, child.plan.source_tip_hash, child.plan.policy) == (
                original.plan.as_of_ms,
                original.plan.source_tip_hash,
                original.plan.policy,
            )
            assert entries[: len(old_prefix)] == old_prefix
            assert (
                DailySnapshotIndex(old_prefix).snapshot_entries(as_of_ms=child.plan.as_of_ms) == ()
            )
            assert all(
                member.n_eff == 0 for row in _weights(child) for member in row.snapshot.members
            )
            assert daily.tick().plan_record_hash == result.plan_record_hash
            # A real first forecast still requires the actual ready route/STATUS/PROBE.
            request = await _complete_first_forecast(given)
            assert given.pool.last_refusal is None, given.pool.last_refusal
            assert request.model_id == old.MODEL

    asyncio.run(run())


def test_known_empty_routes_keep_normal_daily_without_claiming_ai_availability(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as given:
            given.runtime.detach(given.sessions[P])
            assert given.runtime.forecast_routes() == ()
            daily = _daily(given)
            result = daily.tick()
            assert result.state == "COMPLETE"
            assert result.plan_record_hash is not None
            batch = DailySnapshotIndex(given.journal.replay()).published_batch(
                result.plan_record_hash
            )
            assert batch.plan.bootstrap is None
            assert batch.outputs == ()
            assert not any(
                isinstance(entry.record, AiCallRecordV3) for entry in given.journal.replay()
            )
            assert given.runtime.forecast_routes() == ()
            assert daily.tick().plan_record_hash == result.plan_record_hash

    asyncio.run(run())


def test_unavailable_routes_before_due_cannot_make_bootstrap_members(
    tmp_path: Path, owned_status_files: Path
) -> None:
    clock = BracketClock(old.AT_NS // DAILY_UTC_DAY_NS * DAILY_UTC_DAY_NS + DAILY_DUE_UTC_NS // 2)

    async def run() -> None:
        async with world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            clock=clock,
            native_invocations=True,
        ) as given:
            given.runtime.detach(given.sessions[P])
            before = given.journal.replay()
            result = _daily(given).tick()
            assert result.state == "NOT_DUE"
            assert result.plan_record_hash is None
            assert given.journal.replay() == before
            assert not any(isinstance(entry.record, DailySnapshotPlannedRecord) for entry in before)

    asyncio.run(run())


async def _refresh_original_probe(given: ProducerWorld, provider: ProviderId, account: str) -> None:
    original = probe(given.clock, index=1, account=account)
    fields = original.request.model_dump(mode="python")
    fields["model_id"] = old.MODEL if provider is P else codex_data.MODEL
    # Request identity is Core's original request_id_of over this fresh probe cycle.
    fields["request_id"] = request_id_of(original.request.cycle_id, Role.FORECASTER, provider, 0)
    request = BrainCallRequest.model_validate(fields, strict=True)
    job = replace(
        original, provider_id=provider, request=request, invocation=InvocationIntent.probe()
    )
    future = given.runtime.submit(job)
    frame = await asyncio.wait_for(given.channels[provider].sent.get(), WAIT_S)
    assert frame.verb is LinkVerb.CALL_INVOKE
    assert isinstance(frame.body, BrainInvocationV1)
    assert frame.body.request == request
    receipt = given.runtime.receive(
        given.sessions[provider],
        native_answer(given, provider, request, json.dumps({"ok": True, "echo": "unit-echo"})),
    )
    assert receipt is await asyncio.wait_for(future, WAIT_S)


async def _reconnect_same_codex_account(given: ProducerWorld, root: Path, account: str) -> None:
    previous = given.sessions[Q]
    session = given.runtime.attach(previous.peer_uid, previous.hello, given.channels[Q])
    given.sessions[Q] = session
    sid = codex_data.applied(
        given.status_owner.controller.handle(
            codex_data.action(AdminVerb.SIGNIN_START, account=account)
        )
    ).session_id
    assert sid is not None
    await given.runtime._flush()
    start = await asyncio.wait_for(given.channels[Q].sent.get(), WAIT_S)
    assert start.verb is LinkVerb.SIGNIN_START
    await codex_data._status(
        given.runtime, given.status_owner.publisher, given.channels[Q], root, session, sid, account
    )
    given.runtime.signin_event(
        session,
        SignInEvent(
            session_id=sid,
            provider_id=Q,
            account_id=account,
            state=SignInState.DONE_OK,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    given.runtime.check_context_retirement()


def _assert_raw_duplicate_refused(parent: DailyBatch, child: DailyBatch, now_ms: int) -> None:
    # Actual produced content, supplied without its original parent link, stays ambiguous.
    history: _History[tuple[str, int, int], WeightSnapshot] = _History("READ_WEIGHTS_AMBIGUOUS")
    previous = next(row for row in _weights(parent) if row.snapshot.horizon_s == 3600)
    current = next(row for row in _weights(child) if row.snapshot.horizon_s == 3600)
    assert current.snapshot_sha256 != previous.snapshot_sha256
    key = (previous.snapshot.role.value, previous.snapshot.target_version, 3600)
    assert parent.visible_ms is not None
    assert child.visible_ms is not None
    history.add(
        key,
        parent.plan.as_of_ms,
        previous.snapshot_sha256,
        previous.snapshot,
        visible_ms=parent.visible_ms,
    )
    history.add(
        key,
        child.plan.as_of_ms,
        current.snapshot_sha256,
        current.snapshot,
        visible_ms=child.visible_ms,
    )
    with pytest.raises(ReadViewRefusedError, match="READ_WEIGHTS_AMBIGUOUS"):
        history.latest(now_ms)


@pytest.mark.parametrize("keep_original_ready", [True, False])
def test_ready_missing_member_supplements_same_knowledge_and_preserves_history_on_reopen(
    tmp_path: Path, owned_status_files: Path, keep_original_ready: bool
) -> None:
    clock = BracketClock(old.AT_NS)

    async def run() -> tuple[tuple[JournalEntry, ...], DailyBatch]:
        async with world(
            tmp_path,
            owned_status_files,
            mixed=True,
            initial_snapshots=False,
            clock=clock,
            native_invocations=True,
        ) as given:
            p_account = next(
                route.account_id
                for route in given.runtime.forecast_routes()
                if route.provider_id is P
            )
            q_account = next(
                route.account_id
                for route in given.runtime.forecast_routes()
                if route.provider_id is Q
            )
            given.runtime.detach(given.sessions[Q])
            assert {route.provider_id for route in given.runtime.forecast_routes()} == {P}
            daily = _daily(given)
            first = daily.tick()
            assert first.state == "COMPLETE"
            assert first.plan_record_hash is not None
            old_prefix = given.journal.replay()
            parent = DailySnapshotIndex(old_prefix).published_batch(first.plan_record_hash)
            assert all(
                {member.provider for member in row.snapshot.members} == {P}
                for row in _weights(parent)
            )
            old_view = BrainReadProjection(old_prefix).scoreboard_view(
                as_of_ms=parent.plan.as_of_ms
            )
            # Fresh original attach/HUMAN STATUS/PROBE inputs; no route or snapshot fabrication.
            clock.advance_ns(NS_PER_MS)
            await _reconnect_same_codex_account(given, owned_status_files, q_account)
            await _refresh_original_probe(given, P, p_account)
            await _refresh_original_probe(given, Q, q_account)
            assert {route.provider_id for route in given.runtime.forecast_routes()} == {P, Q}
            if not keep_original_ready:
                given.runtime.detach(given.sessions[P])
                assert {route.provider_id for route in given.runtime.forecast_routes()} == {Q}
            result = daily.tick()
            assert result.state == "COMPLETE"
            assert result.plan_record_hash is not None
            entries = given.journal.replay()
            child = DailySnapshotIndex(entries).published_batch(result.plan_record_hash)
            assert child.plan.bootstrap is not None
            assert child.plan.bootstrap.previous_plan_record_hash == parent.entry.record_hash
            assert child.plan.bootstrap.knowledge_plan_record_hash == parent.entry.record_hash
            assert (child.plan.source_tip_hash, child.plan.as_of_ms, child.plan.policy) == (
                parent.plan.source_tip_hash,
                parent.plan.as_of_ms,
                parent.plan.policy,
            )
            assert entries[: len(old_prefix)] == old_prefix
            projection = BrainReadProjection(entries)
            assert projection.scoreboard_view(as_of_ms=parent.plan.as_of_ms) == old_view
            now_ms = clock.now_utc_ns() // NS_PER_MS
            view = projection.scoreboard_view(as_of_ms=now_ms)
            assert all(
                {member.provider for member in row.snapshot.members} == {P, Q}
                for row in view.weights
            )
            assert all(member.n_eff == 0 for row in view.weights for member in row.snapshot.members)
            assert all(
                member.weight == Decimal("0.5")
                for row in view.weights
                for member in row.snapshot.members
            )
            calibration = projection.calibration_view(as_of_ms=now_ms).snapshot
            assert calibration is not None
            assert {item.cell.provider for item in calibration.cells} == {P, Q}
            _assert_raw_duplicate_refused(parent, child, now_ms)
            assert daily.tick().plan_record_hash == child.entry.record_hash
            assert len(DailySnapshotIndex(given.journal.replay()).batches()) == 2
            return given.journal.replay(), child

    entries, child = asyncio.run(run())
    _assert_reopened(tmp_path / "journal", clock, entries, child)


def test_failed_roster_read_before_due_retains_original_error_without_publication(
    tmp_path: Path, owned_status_files: Path
) -> None:
    clock = BracketClock(old.AT_NS // DAILY_UTC_DAY_NS * DAILY_UTC_DAY_NS + DAILY_DUE_UTC_NS // 2)

    async def run() -> None:
        async with world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            clock=clock,
            native_invocations=True,
        ) as given:
            error = DailySnapshotRefusedError("DAILY_FORECAST_ROSTER_UNAVAILABLE")

            def failed_roster() -> tuple[ScoreCell, ...]:
                raise error

            daily = DailySnapshots(
                given.journal,
                given.clock,
                books=WeightBook(
                    given.journal,
                    given.clock,
                    load_pack=given.store.get,
                    policy=lambda: daily_score_policy(given.files),
                    roster=failed_roster,
                ),
                observe=UnitObservedTime(given.clock).observe,
            )
            before = given.journal.replay()
            result = daily.tick()
            assert result.state == "HOLD"
            assert result.reason == error.code
            assert daily.last_refusal is error
            assert result.plan_record_hash is None
            assert given.journal.replay() == before

    asyncio.run(run())


def test_normal_next_daily_keeps_published_zero_history_member_when_route_is_unready(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with world(
            tmp_path,
            owned_status_files,
            initial_snapshots=False,
            clock=BracketClock(old.AT_NS),
            native_invocations=True,
        ) as given:
            daily = _daily(given)
            first = daily.tick()
            assert first.state == "COMPLETE"
            before = given.journal.replay()
            given.runtime.detach(given.sessions[P])
            given.clock.advance_ns(DAILY_UTC_DAY_NS)
            assert given.runtime.forecast_routes() == ()
            following = daily.tick()
            assert following.state == "COMPLETE"
            assert following.plan_record_hash is not None
            assert following.plan_record_hash != first.plan_record_hash
            entries = given.journal.replay()
            assert entries[: len(before)] == before
            batch = DailySnapshotIndex(entries).published_batch(following.plan_record_hash)
            assert batch.plan.bootstrap is None
            assert batch.plan.forecast_cells == ()
            assert {row.snapshot.horizon_s for row in _weights(batch)} == {3600, 14400}
            assert all(
                len(row.snapshot.members) == 1
                and row.snapshot.members[0].provider is P
                and row.snapshot.members[0].n_eff == 0
                for row in _weights(batch)
            )
            assert given.runtime.forecast_routes() == ()

    asyncio.run(run())
