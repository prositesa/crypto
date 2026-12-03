"""Actual daily producer -> physical journal -> Core forecast -> Pool controls.

The existing STATUS/channel/clock/policy fixtures are explicit unit DATA, not
provider sign-in, native IMAGE, market readiness or financial authority.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders
from tests.unit.brain import test_pool_runtime as pool_data
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Existing bounded private Unix-socket fixture.
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_cycle import policy
from tests.unit.brain.test_daily_snapshots import DUE_NS, POLICY
from tests.unit.brain.test_original_timing_runtime import Observations
from tests.unit.brain.test_runtime import Channel, hello, owner
from tests.unit.service import brain_status_fixture as status_data
from trader.agent.brain import pool as pool_kernel
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.cycle import BrainCycleEngine
from trader.agent.brain.daily_snapshots import (
    DailySnapshots,
    daily_batches,
    eligible_snapshot_entries,
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.prompts import compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob
from trader.agent.brain.scores import PreparedDailySnapshots, WeightBook
from trader.sys.service.brain_admin import SettingsFile
from trader_domain import brain_wire as bw
from trader_domain.brain_records import (
    AdminVerb,
    CalibrationSnapshotRecord,
    CalibrationSnapshotRecordV2,
    CycleFinishedRecord,
    CycleStartedRecordV2,
    JournalEntry,
    JournalRecord,
    PoolRecord,
    WeightSnapshotRecord,
    WeightSnapshotRecordV2,
)
from trader_domain.brain_wire import BrainCallRequest
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.agent.brain.cycle import CycleRun
    from trader.agent.brain.runtime import BrainRuntime
    from trader.config.settings import Settings
    from trader.sys.service.brain_admin import BrainAdmin

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
FRESH_SHARE = Decimal("0.4")


@dataclass(frozen=True)
class OriginalSettings:
    base: Settings
    directory: Path
    body: bytes
    generation: int
    record_hash: str
    digest: str

    def assert_preserved(self, files: SettingsFile) -> None:
        assert (self.directory / "settings.json").read_bytes() == self.body
        assert (files.generation, files.record_hash, files.current_digest) == (
            self.generation,
            self.record_hash,
            self.digest,
        )


@contextmanager
def original_world(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[pool_data.World, OriginalSettings]]:
    """Capture the actual first owner inputs without changing its fixture."""
    captured: list[tuple[Settings, SettingsFile]] = []
    bind = status_data.bind_owner

    def capture(
        runtime: BrainRuntime, base: Settings, files: SettingsFile, root: Path
    ) -> tuple[status_data.StatusOwnerData, BrainAdmin]:
        captured.append((base, files))
        return bind(runtime, base, files, root)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(status_data, "bind_owner", capture)
        with pool_data.world(directory, monkeypatch, defer=True, omit="weight") as w:
            assert len(captured) == 1
            base, files = captured[0]
            path = directory / "owned-status-settings-DATA"
            original = OriginalSettings(
                base,
                path,
                (path / "settings.json").read_bytes(),
                files.generation,
                files.record_hash,
                files.current_digest,
            )
            assert original.generation > 0
            patch.undo()
            yield w, original


async def connect_restarted(
    owner_data: status_data.StatusOwnerData, channel: Channel
) -> status_data.CompletedData:
    """Use the persisted active account and existing current-STATUS exchange."""
    runtime = owner_data.runtime
    active = AccountBook.of(runtime.journal).current(P, runtime.clock.now_utc_ns())
    assert active is not None
    account = active.account_id
    session = runtime.attach(1131, hello(), channel)
    reply = status_data._applied(
        owner_data.controller.handle(status_data._action(AdminVerb.SIGNIN_START, account=account))
    )
    sid = reply.session_id
    assert sid is not None
    await runtime._flush()
    start = await asyncio.wait_for(channel.sent.get(), WAIT_S)
    assert start.verb is bw.LinkVerb.SIGNIN_START
    assert type(start.body) is bw.SignInStart
    assert (start.body.session_id, start.body.account_id) == (sid, account)
    await owner_data.report_current(session, sid, account, channel)
    runtime.signin_event(
        session,
        bw.SignInEvent(
            session_id=sid,
            provider_id=P,
            account_id=account,
            state=bw.SignInState.DONE_OK,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        ),
    )
    runtime.check_context_retirement()
    assert not (owner_data.root / "status" / f"{P.value}.json").exists()
    assert not (owner_data.root / "login" / f"{P.value}.json").exists()
    assert AccountBook.of(runtime.journal).current(P, runtime.clock.now_utc_ns()) == active
    return status_data.CompletedData(session, account)


async def cycle_frame(channel: Channel, running: asyncio.Task[CycleRun]) -> bw.LinkFrame:
    """Observe the original cycle's terminal error before waiting for a frame."""
    incoming = asyncio.create_task(channel.sent.get())
    try:
        ready, _pending = await asyncio.wait(
            (incoming, running), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
        )
        assert ready, "Neither original cycle nor call frame completed within functional wait"
        if running in ready:
            result = running.result()
            pytest.fail(f"Original cycle ended before call frame: {result.state}")
        return incoming.result()
    finally:
        incoming.cancel()
        await asyncio.gather(incoming, return_exceptions=True)


async def close_cycle(
    engine: BrainCycleEngine, runtime: BrainRuntime, running: asyncio.Task[CycleRun] | None
) -> None:
    try:
        await engine.close()
    finally:
        try:
            if running is not None:
                await asyncio.gather(running, return_exceptions=True)
        finally:
            await runtime.close()


async def target_cycle(
    w: pool_data.World,
    directory: Path,
    original: OriginalSettings,
    *,
    after_dispatch: Callable[[], None] | None = None,
    horizons_s: tuple[int, ...] = (3600, 14400),
) -> str:
    runtime = owner(w.journal, w.clock, charter=True)
    channel = Channel(w.journal)
    frozen_policy = replace(policy(), horizons_s=horizons_s)

    def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
        assert cut == due
        pack = pack_builders.evidence_pack(as_of_ms=cut)
        assert pack.symbol_names() == symbols
        w.store.put(pack)
        return PackBuild(pack, ())

    engine = BrainCycleEngine(
        runtime,
        w.clock,
        build_pack=build,
        exchange_ms=lambda: w.clock.now_utc_ns() // NS_PER_MS,
        policy=lambda: frozen_policy,
        prepare=compile_forecast_call,
        pool=w.pool,
    )
    # Reuse the actual scheduler's validated offset/window. Align before fresh
    # STATUS/probe capture so those original facts are at the same owned point.
    due, boundary = engine._next_boundary(w.clock.now_utc_ns() // NS_PER_MS, frozen_policy)
    advance = due * NS_PER_MS - w.clock.now_utc_ns()
    assert advance >= 0
    w.clock.advance_ns(advance)
    running: asyncio.Task[CycleRun] | None = None
    prefix = tuple(entry.line() for entry in w.journal.replay())
    with (
        pytest.MonkeyPatch.context() as patch,
        closing(SettingsFile(original.directory, w.journal, original.base)) as files,
    ):
        root = status_data.provision_owned_status_files(directory, patch)
        try:
            original.assert_preserved(files)
            owner_data, _controller = status_data.bind_owner(runtime, original.base, files, root)
            original.assert_preserved(files)
            assert tuple(entry.line() for entry in w.journal.replay()) == prefix
            connected = await connect_restarted(owner_data, channel)
            await runtime.start()
            # The first actual fixture lifetime used probe index0. This
            # is a distinct real request, not replay of that completed call.
            canary = connected.probe(w.clock, index=1)
            future = runtime.submit(canary)
            await asyncio.wait_for(channel.sent.get(), WAIT_S)
            assert runtime.receive(connected.session, connected.answer(w.clock, canary)) is not None
            await asyncio.wait_for(future, WAIT_S)
            running = asyncio.create_task(engine.run_boundary(boundary))
            frame = await cycle_frame(channel, running)
            assert isinstance(frame.body, BrainCallRequest)
            request = frame.body
            assert request.pack_sha256 is not None
            pack = w.store.get(request.pack_sha256)
            assert pack is not None
            if after_dispatch is not None:
                after_dispatch()
            job = BrainJob(P, request, None, None, 0, 0, pack, None)
            raw = pack_builders.text(pack_builders.forecast_answer(pack))
            assert (
                runtime.receive(
                    connected.session,
                    connected.answer(
                        w.clock,
                        job,
                        output_json=raw,
                        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                    ),
                )
                is not None
            )
            result = await asyncio.wait_for(running, WAIT_S)
            assert result.state == "COMPLETE"
            return result.cycle_id
        finally:
            try:
                await close_cycle(engine, runtime, running)
            finally:
                original.assert_preserved(files)


def original_daily(
    w: pool_data.World,
) -> tuple[PreparedDailySnapshots, DailySnapshots]:
    latest = max(
        [w.clock.now_utc_ns() // NS_PER_MS, w.pack.as_of_exch_ms]
        + [
            e.record.snapshot.as_of_ms
            for e in w.journal.replay()
            if isinstance(e.record, (WeightSnapshotRecord, CalibrationSnapshotRecord))
        ]
    )
    # One exchange millisecond is the existing envelope resolution, not a
    # production retry interval. Every original snapshot stays unchanged.
    old_cut = latest + 1
    w.clock.advance_ns(old_cut * NS_PER_MS - w.clock.now_utc_ns())
    old_books = WeightBook(w.journal, w.clock, load_pack=w.store.get, policy=lambda: POLICY)
    earlier = old_books.prepare_daily(w.journal.replay(), old_cut)
    assert len(earlier.weights) == 2
    assert earlier.calibration is not None
    assert all(row.snapshot.w_clim == POLICY.weights.w_clim_initial for row in earlier.weights)
    w.clock.advance_ns(DUE_NS - w.clock.now_utc_ns())
    changed_policy = replace(POLICY, weights=replace(POLICY.weights, w_clim_initial=FRESH_SHARE))
    books = WeightBook(w.journal, w.clock, load_pack=w.store.get, policy=lambda: changed_policy)
    observations = Observations(w.clock)
    return earlier, DailySnapshots(w.journal, w.clock, books=books, observe=observations.observe)


def append_late_original_v1(w: pool_data.World, prepared: PreparedDailySnapshots) -> None:
    """The same legitimate delayed V1 publication used by existing daily notice controls."""
    for row in prepared.weights:
        w.journal.append(
            WeightSnapshotRecord(
                at_utc_ns=w.clock.now_utc_ns(),
                snapshot=row.snapshot,
                snapshot_sha256=row.snapshot_sha256,
            )
        )
    assert prepared.calibration is not None
    calibration = prepared.calibration
    w.journal.append(
        CalibrationSnapshotRecord(
            at_utc_ns=w.clock.now_utc_ns(),
            snapshot=calibration.snapshot,
            snapshot_sha256=calibration.snapshot_sha256,
        )
    )


def target_rows(journal: BrainJournal, cycle_id: str) -> tuple[PoolRecord, ...]:
    return tuple(
        entry.record
        for entry in journal.replay()
        if isinstance(entry.record, PoolRecord) and entry.record.cycle_id == cycle_id
    )


def assert_physical_reopen(
    w: pool_data.World, directory: Path, cycle_id: str, reason: str | None
) -> None:
    before = tuple(entry.line() for entry in w.journal.replay())
    w.journal.close()
    with BrainJournal.open(directory, w.clock, state_digest=provider_state_digest) as reopened:
        restored = ForecastPool(reopened, w.clock, load_pack=w.store.get, minimum_ok=lambda: 9)
        result = restored.persist(cycle_id)
        assert result.reason == reason
        assert tuple(entry.line() for entry in reopened.replay()) == before


def test_complete_daily_batch_beats_later_publication_of_older_v1_payloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original_world(tmp_path / "source", monkeypatch) as (w, original):
        earlier, daily = original_daily(w)
        completed = daily.tick()
        assert completed.state == "COMPLETE"
        (batch,) = daily_batches(w.journal.replay())
        assert batch.complete
        assert batch.reason is None
        assert len(batch.outputs) == 3
        assert len(batch.plan.expected_weights) == 2
        assert batch.plan.calibration_sha256 is not None
        fresh_asof = batch.plan.as_of_ms
        original_batch = tuple(entry.line() for entry in (batch.entry, *batch.outputs))
        append_late_original_v1(w, earlier)
        directory = tmp_path / "target"
        directory.mkdir(mode=0o700)
        cycle_id = asyncio.run(target_cycle(w, directory, original))
        assert w.pool.persist(cycle_id).reason is None
        rows = target_rows(w.journal, cycle_id)
        assert len(rows) == 4
        cycle = pool_kernel._cycle(w.journal.replay(), cycle_id, w.store.get)
        weight, global_calibration = pool_kernel._snapshots(cycle, 3600)
        actual = {
            "pool_shares": tuple(sorted({row.pool.w_clim for row in rows})),
            "weight_asof": weight.as_of_ms,
            "global_calibration_asof": global_calibration.as_of_ms,
        }
        expected = {
            "pool_shares": (FRESH_SHARE,),
            "weight_asof": fresh_asof,
            "global_calibration_asof": fresh_asof,
        }
        assert (
            tuple(
                entry.line()
                for entry in w.journal.replay()
                if entry.record_hash in {e.record_hash for e in (batch.entry, *batch.outputs)}
            )
            == original_batch
        )
        assert_physical_reopen(w, tmp_path / "source" / "journal", cycle_id, None)
        assert actual == expected


def test_daily_completion_after_actual_start_cannot_fill_its_partial_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with original_world(tmp_path / "source", monkeypatch) as (w, original):
        _earlier, daily = original_daily(w)
        append = w.journal.append
        attempts = 0

        def interrupted(record: JournalRecord) -> JournalEntry:
            nonlocal attempts
            if isinstance(record, (WeightSnapshotRecordV2, CalibrationSnapshotRecordV2)):
                attempts += 1
                if attempts == 2:
                    raise OSError("declared second daily publication interruption")
            return append(record)

        with monkeypatch.context() as patch:
            patch.setattr(w.journal, "append", interrupted)
            with pytest.raises(OSError, match="second daily publication interruption"):
                daily.tick()
        (partial,) = daily_batches(w.journal.replay())
        assert not partial.complete
        assert len(partial.outputs) == 1
        eligible = eligible_snapshot_entries(
            w.journal.replay(), as_of_ms=w.clock.now_utc_ns() // NS_PER_MS
        )
        # This fixture intentionally has no older weight fallback. Its existing
        # GLOBAL calibration cannot make the partial V2 H1 weight eligible.
        assert any(isinstance(entry.record, CalibrationSnapshotRecord) for entry in eligible)
        assert not any(
            isinstance(entry.record, (WeightSnapshotRecord, WeightSnapshotRecordV2))
            for entry in eligible
        )
        completed: list[str] = []

        def finish_original() -> None:
            result = daily.tick()
            assert result.state == "COMPLETE"
            completed.append(result.plan_record_hash or "")

        directory = tmp_path / "target"
        directory.mkdir(mode=0o700)
        cycle_id = asyncio.run(
            target_cycle(w, directory, original, after_dispatch=finish_original, horizons_s=(3600,))
        )
        assert completed == [partial.entry.record_hash]
        entries = w.journal.replay()
        starts = [
            index
            for index, entry in enumerate(entries)
            if isinstance(entry.record, CycleStartedRecordV2) and entry.record.cycle_id == cycle_id
        ]
        assert len(starts) == 1
        target_start = entries[starts[0]].record
        assert isinstance(target_start, CycleStartedRecordV2)
        assert target_start.horizons_s == (3600,)
        before_start = daily_batches(entries[: starts[0]])
        assert len(before_start) == 1
        assert not before_start[0].complete
        (whole,) = daily_batches(entries)
        assert whole.complete
        assert (
            sum(
                isinstance(entry.record, CycleFinishedRecord) and entry.record.cycle_id == cycle_id
                for entry in entries
            )
            == 1
        )
        assert w.pool.persist(cycle_id).reason == "POOL_SNAPSHOT_UNAVAILABLE"
        assert target_rows(w.journal, cycle_id) == ()
        assert_physical_reopen(
            w, tmp_path / "source" / "journal", cycle_id, "POOL_SNAPSHOT_UNAVAILABLE"
        )
