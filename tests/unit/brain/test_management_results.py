"""Actual result outbox replay into a durable test intake, never a Risk/OMS adapter."""

import asyncio
import sqlite3
from pathlib import Path

import pytest

from tests.unit.brain.management_builders import TRADE, management_reply
from tests.unit.brain.test_management_runtime import (
    WAIT_S,
    management_job,
    management_owner,
    management_runtime,
)
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit actual STATUS file fixture.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewDelivery, ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer
from trader_domain.brain_wire import ManagementCallRequest
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.manage_review import ReviewV2Action


class DurableIntakeFixture:
    """A synthetic position owner's atomic version/result ACK, with no order effects.

    This SQLite transaction is only the test port. It makes retries observable
    across a real close/reopen; it does not stand in for production Risk/OMS.
    """

    def __init__(self, path: Path, clock: ManualClock, original: ManagementReviewDelivery) -> None:
        self.clock = clock
        self.database = sqlite3.connect(path)
        with self.database:
            self.database.execute(
                "CREATE TABLE IF NOT EXISTS position "
                "(trade_ref TEXT PRIMARY KEY, state_ver INTEGER NOT NULL)"
            )
            self.database.execute(
                "CREATE TABLE IF NOT EXISTS scope (request_id TEXT PRIMARY KEY, "
                "pack_ref TEXT NOT NULL, evidence_ref TEXT NOT NULL, deadline_ns INTEGER NOT NULL)"
            )
            self.database.execute(
                "CREATE TABLE IF NOT EXISTS intake (delivery_ref TEXT PRIMARY KEY, "
                "result_hash TEXT UNIQUE NOT NULL, request_id TEXT NOT NULL, "
                "versions TEXT NOT NULL, disposition TEXT NOT NULL)"
            )
            for position in original.scope.positions:
                self.database.execute(
                    "INSERT OR IGNORE INTO position VALUES (?, ?)",
                    (position.trade_ref, position.state_ver),
                )
            self.database.execute(
                "INSERT OR IGNORE INTO scope VALUES (?, ?, ?, ?)",
                (
                    original.request_id,
                    original.scope.pack_ref,
                    original.scope.evidence_ref,
                    original.scope.deadline_utc_ns,
                ),
            )

    async def deliver(self, delivery: ManagementReviewDelivery) -> None:
        # BEGIN IMMEDIATE serializes the compare and durable disposition together.
        self.database.execute("BEGIN IMMEDIATE")
        try:
            previous = self.database.execute(
                "SELECT result_hash FROM intake WHERE delivery_ref = ?",
                (delivery.delivery_ref,),
            ).fetchone()
            if previous is not None:
                assert previous == (delivery.result_record_hash,)
                self.database.commit()
                return
            held = self.database.execute(
                "SELECT pack_ref, evidence_ref, deadline_ns FROM scope WHERE request_id = ?",
                (delivery.request_id,),
            ).fetchone()
            assert held == (
                delivery.scope.pack_ref,
                delivery.scope.evidence_ref,
                delivery.scope.deadline_utc_ns,
            )
            assert self.clock.now_utc_ns() <= delivery.scope.deadline_utc_ns
            for position in delivery.scope.positions:
                current = self.database.execute(
                    "SELECT state_ver FROM position WHERE trade_ref = ?",
                    (position.trade_ref,),
                ).fetchone()
                assert current == (position.state_ver,)
            versions = canonical_bytes(
                tuple((row.trade_ref, row.state_ver) for row in delivery.scope.positions)
            ).decode("ascii")
            action = (
                "REFUSED" if delivery.answer is None else delivery.answer.positions[0].action.value
            )
            self.database.execute(
                "INSERT INTO intake VALUES (?, ?, ?, ?, ?)",
                (
                    delivery.delivery_ref,
                    delivery.result_record_hash,
                    delivery.request_id,
                    versions,
                    action,
                ),
            )
            self.database.commit()
        except BaseException:
            self.database.rollback()
            raise

    def rows(self) -> list[tuple[str, str, str, str, str]]:
        return self.database.execute(
            "SELECT delivery_ref, result_hash, request_id, versions, disposition "
            "FROM intake ORDER BY delivery_ref"
        ).fetchall()

    def close(self) -> None:
        self.database.close()


class PausedIntake:
    """Pause immediately before or after the actual atomic durable test intake."""

    def __init__(self, sink: DurableIntakeFixture, *, after_commit: bool) -> None:
        self.sink, self.after_commit = sink, after_commit
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.seen: list[ManagementReviewDelivery] = []

    async def deliver(self, delivery: ManagementReviewDelivery) -> None:
        self.seen.append(delivery)
        if self.after_commit:
            await self.sink.deliver(delivery)
        self.entered.set()
        await self.release.wait()
        if not self.after_commit:
            await self.sink.deliver(delivery)


@pytest.mark.parametrize("action", ["HOLD", "RE_STUDY"])
def test_completed_result_replays_after_restart_into_one_durable_intake(
    tmp_path: Path,
    owned_status_files: Path,
    action: str,
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            receipt = rig.runtime.receive(
                rig.connected.session,
                rig.answer(job, management_reply(request.pack_ref, action=action)),
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            (original,) = ManagementReviewResults(rig.journal).pending()
            assert receipt is not None
            assert original.result_record_hash == receipt.journal_hash
            assert original.answer is not None
            assert original.answer.positions[0].action is ReviewV2Action(action)
            assert job.management is not None
            assert original.pack.document == job.management.pack.document
            clock = rig.clock
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            results = ManagementReviewResults(journal)
            assert results.pending() == (original,)
            runtime = management_owner(journal, clock)
            runtime.bind_invocations(CoreInvocationProducer(journal, clock))
            event = asyncio.Event()
            runtime.bind_management_result_event(event)
            try:
                assert event.is_set()
                replay = await runtime.submit_management_review_job(job)
                assert replay.journal_hash == original.result_record_hash
                assert replay.parsed == receipt.parsed
                assert runtime.budget.view(job.provider_id).hour == 2
                sink = DurableIntakeFixture(tmp_path / "intake.sqlite", clock, original)
                try:
                    await asyncio.gather(results.drain(sink), results.drain(sink))
                    rows = sink.rows()
                    assert rows == [
                        (
                            original.delivery_ref,
                            original.result_record_hash,
                            original.request_id,
                            canonical_bytes(((TRADE, 7),)).decode("ascii"),
                            action,
                        )
                    ]
                finally:
                    sink.close()
                # The outbox retains bytes; only the durable external intake knows its ACK.
                assert results.pending() == (original,)
                reopened = DurableIntakeFixture(tmp_path / "intake.sqlite", clock, original)
                try:
                    await results.drain(reopened)
                    assert reopened.rows() == rows
                finally:
                    reopened.close()
            finally:
                await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("after_commit", [False, True])
def test_cancelled_drain_retains_result_identity_and_retries_durable_intake(
    tmp_path: Path,
    owned_status_files: Path,
    after_commit: bool,
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job = management_job(rig.clock, rig.connected.account)
            request = job.request
            assert isinstance(request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            await rig.frame()
            receipt = rig.runtime.receive(
                rig.connected.session, rig.answer(job, management_reply(request.pack_ref))
            )
            assert receipt is await asyncio.wait_for(future, WAIT_S)
            results = ManagementReviewResults(rig.journal)
            (original,) = results.pending()
            sink = DurableIntakeFixture(tmp_path / "intake.sqlite", rig.clock, original)
            try:
                paused = PausedIntake(sink, after_commit=after_commit)
                task = asyncio.create_task(results.drain(paused))
                try:
                    await asyncio.wait_for(paused.entered.wait(), WAIT_S)
                    assert paused.seen == [original]
                    assert len(sink.rows()) == int(after_commit)
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                finally:
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                assert results.pending() == (original,)
                assert rig.runtime.budget.view(job.provider_id).hour == 2
                assert rig.channel.sent.empty()
                clock = rig.clock
            finally:
                sink.close()
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            results = ManagementReviewResults(journal)
            assert results.pending() == (original,)
            reopened = DurableIntakeFixture(tmp_path / "intake.sqlite", clock, original)
            try:
                await results.drain(reopened)
                await results.drain(reopened)
                (row,) = reopened.rows()
                assert row[:3] == (
                    original.delivery_ref,
                    original.result_record_hash,
                    original.request_id,
                )
                assert row[-1] == "RE_STUDY"
            finally:
                reopened.close()

    asyncio.run(run())
