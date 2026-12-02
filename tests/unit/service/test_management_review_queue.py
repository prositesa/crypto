"""Original Core FULL/CAS and review scheduling on declared manager/context DATA.

No provider advice, financial intake/effect, native PAPER or phase acceptance is
supplied. The original Writer is real; state snapshots and a clock port are DATA.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.unit.brain.management_builders import (
    management_pack,
    management_position,
    management_request,
)
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_management_runtime import management_owner
from tests.unit.brain.test_management_slot_publication import BOOT, DOMAIN
from tests.unit.config.support import valid_bootstrap
from tests.unit.position import test_review_due as legacy
from tests.unit.position.support import FILL_NS
from tests.unit.position.test_manager_runtime import _trade
from tests.unit.service.test_management_runtime import WAIT_NS, _logical, _Pause, _runtime
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewDelivery
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob
from trader.config import build_settings
from trader.plans.review import (
    DAY_NS,
    ReviewBatch,
    ReviewPosition,
    ReviewQueueState,
    ReviewUnavailableError,
)
from trader.plans.review_view import review_rows
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.sys.service.brain import _CoreContextIdentityReader
from trader.sys.service.management_review_journal import (
    QUEUE_ACTION,
    QUEUE_PREFIX,
    NativeReviewQueueOwner,
    _CallbackStore,
    review_queue_bytes,
    review_queue_from_bytes,
)
from trader.sys.service.management_reviews import (
    NativePaperManagementReviews,
    _bound_job,
    _finish_management,
)
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_management import management_scope_of
from trader_domain.brain_management_context import PreparedManagementContext, management_result_of
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_wire import ManagementCallRequest
from trader_domain.canonical_json import canonical_bytes, content_id, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.manage_review import ReviewV2
from trader_domain.manage_view import ReviewBatchRow
from trader_domain.management_horizon import ManagementOperationHorizonV1

if TYPE_CHECKING:
    from pathlib import Path

    from trader.plans.review import ReviewDue
    from trader.positions.manager import ManagementRecord
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentity


def _horizon(*, boot: str = BOOT, domain: str = DOMAIN) -> ManagementOperationHorizonV1:
    return ManagementOperationHorizonV1(
        original_request_ref="recover:17:review:1",
        issued_utc_ns=FILL_NS,
        deadline_utc_ns=FILL_NS + legacy.TIMEOUT_NS,
        issued_mono_ns=0,
        deadline_mono_ns=legacy.TIMEOUT_NS,
        boot_id=boot,
        time_namespace=domain,
    )


def _reserved() -> tuple[ReviewQueueState, ReviewBatch]:
    due, clock, _store, _producer, _sink = legacy._queue()
    state = ReviewQueueState(
        revision=0, last_clock_ns=clock.now, source_sequence=-1, day_index=clock.now // DAY_NS
    )
    state = due._observed(state, legacy._position(), 0, clock.now)
    state = due._observed(state, legacy._position(trade_ref=legacy.OTHER_TRADE), 1, clock.now)
    state, batch = due._begin_management(state, clock.now, _horizon())
    assert batch is not None
    return state, batch


def test_old_batch_and_view_bytes_omit_only_absent_additions() -> None:
    state, batch = _reserved()
    old = replace(batch, operation_horizon=None, deadline_ns=batch.created_ns + legacy.TIMEOUT_NS)
    data = loads_strict(TypeAdapter(ReviewBatch).dump_json(old))
    assert type(data) is dict
    assert set(data) == {
        "batch_ref",
        "book",
        "positions",
        "wake_reasons",
        "purpose",
        "created_ns",
        "deadline_ns",
    }
    old_state = replace(state, pending=(replace(state.pending[0], batch=old),))
    (book,), _positions = review_rows(old_state, max_per_day=24, interval_ns=legacy.INTERVAL_NS)
    row = book.batches[0]
    assert TypeAdapter(ReviewBatchRow).dump_json(row) == (
        b'{"batch_ref":"'
        + old.batch_ref.encode("ascii")
        + b'","purpose":"FAST_REVIEW","deadline_ns":'
        + str(old.deadline_ns).encode("ascii")
        + b',"prepared":false}'
    )


def test_v2_horizon_does_not_become_exchange_deadline_and_view_keeps_original_utc() -> None:
    state, batch = _reserved()
    assert batch.deadline_ns is None
    assert batch.operation_horizon == _horizon()
    with pytest.raises(ValueError, match="original native horizon"):
        replace(batch, deadline_ns=batch.created_ns + legacy.TIMEOUT_NS)
    with pytest.raises(ValueError, match="legacy batch"):
        replace(batch, operation_horizon=None)
    (book,), positions = review_rows(state, max_per_day=24, interval_ns=legacy.INTERVAL_NS)
    assert len(positions) == 2
    assert book.reserved_today == 1
    assert book.batches[0].deadline_ns == _horizon().deadline_utc_ns
    assert book.batches[0].deadline_clock == "CORE_UTC"
    assert b'"deadline_clock":"CORE_UTC"' in TypeAdapter(ReviewBatchRow).dump_json(book.batches[0])


@pytest.mark.parametrize("attack", ["outer", "nested", "coercion", "duplicate"])
def test_queue_codec_rejects_extra_coercion_and_duplicate_keys(attack: str) -> None:
    state, _batch = _reserved()
    raw = review_queue_bytes(state)
    assert review_queue_from_bytes(raw) == state
    value = loads_strict(raw)
    assert type(value) is dict
    assert type(value["state"]) is dict
    if attack == "outer":
        value["unknown"] = 1
    elif attack == "nested":
        value["state"]["unknown"] = 1
    elif attack == "coercion":
        value["state"]["revision"] = "0"
    else:
        raw = raw.replace(b'"revision":0', b'"revision":0,"revision":0')
    if attack != "duplicate":
        raw = canonical_bytes(value)
    with pytest.raises((AuditIntegrityError, ValueError)):
        review_queue_from_bytes(raw)


@pytest.mark.parametrize(
    "measurement", ["exchange_step", "other_boot", "other_namespace", "expired"]
)
def test_only_actual_original_mono_domain_expires_v2(measurement: str) -> None:
    due, clock, _store, _producer, _sink = legacy._queue()
    state, batch = _reserved()
    horizon = batch.operation_horizon
    assert horizon is not None
    clock.now += 2 * DAY_NS
    not_expired, _new = due._begin_management(state, clock.now, horizon)
    assert len(not_expired.pending) == 1
    boot = "11234567-0123-4567-89ab-0123456789ab" if measurement == "other_boot" else BOOT
    domain = "time:[1]" if measurement == "other_namespace" else DOMAIN
    mono = horizon.issued_mono_ns if measurement == "exchange_step" else horizon.deadline_mono_ns
    after = due._expire_management(state, monotonic_ns=mono, boot_id=boot, time_namespace=domain)
    assert bool(after.pending) is (measurement != "expired")
    assert bool(after.alerts) is (measurement == "expired")


def test_legacy_pending_original_is_unknown_in_native_scheduler_without_backfill() -> None:
    due, clock, _store, _producer, _sink = legacy._queue()
    state, batch = _reserved()
    old = replace(batch, operation_horizon=None, deadline_ns=batch.created_ns + legacy.TIMEOUT_NS)
    state = replace(state, pending=(replace(state.pending[0], batch=old),))
    clock.now = old.created_ns + legacy.TIMEOUT_NS + 1
    held, selected = due._begin_management(state, clock.now, _horizon())
    assert selected is None
    assert held.pending == state.pending
    assert held.reserved_today == state.reserved_today
    assert not held.alerts


def _job(batch: ReviewBatch) -> BrainJob:
    horizon = batch.operation_horizon
    assert horizon is not None
    pack = management_pack(
        positions=tuple(
            management_position(
                trade_ref=row.trade_ref,
                state_ver=row.state.state_ver,
                instrument=row.key,
                side=row.profile.side,
                quantity=row.state.quantity,
                current_stop=row.state.stop,
            )
            for row in sorted(batch.positions, key=lambda item: item.trade_ref)
        )
    )
    scope = management_scope_of(
        pack,
        original_request_ref=horizon.original_request_ref,
        deadline_utc_ns=horizon.deadline_utc_ns,
    )
    request = management_request(
        pack,
        scope=scope,
        cycle_id=scope.review_id,
        request_id=management_request_id_of(scope.review_id, P),
        deadline_utc_ns=horizon.deadline_utc_ns,
    )
    return BrainJob(
        P,
        request,
        scope.episode_id,
        None,
        0,
        0,
        None,
        None,
        InvocationIntent(InvocationKind.FINAL, probe_only=False),
        PreparedManagementContext(request, pack, operation_horizon=horizon),
    )


def test_actual_request_id_is_prepared_ref_and_every_position_is_bound() -> None:
    _state, batch = _reserved()
    job = _job(batch)
    assert isinstance(job.request, ManagementCallRequest)
    prepared = _bound_job(batch, job)
    assert prepared.request_ref == job.request.request_id
    assert prepared.request_ref != _horizon().original_request_ref
    assert prepared.deadline_ns is None
    with pytest.raises(ReviewUnavailableError, match="full management batch"):
        _bound_job(
            replace(batch, positions=batch.positions[:1], wake_reasons=batch.wake_reasons[:1]), job
        )
    changed = replace(
        batch.positions[0],
        state=replace(batch.positions[0].state, quantity=batch.positions[0].state.quantity / 2),
    )
    with pytest.raises(ReviewUnavailableError, match="full management batch"):
        _bound_job(replace(batch, positions=(changed, *batch.positions[1:])), job)
    with pytest.raises(ReviewUnavailableError, match="actual management context"):
        _bound_job(batch, replace(job, invocation=None))


def test_same_core_full_reservation_strict_cas_rollback_and_reopen(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock, exchange = ManualClock(FILL_NS), legacy._Clock()
        settings = build_settings(valid_bootstrap())
        saved: ReviewQueueState | None = None
        async with _runtime(
            tmp_path, clock, identity_factory=lambda _writer: _CoreContextIdentityReader()
        ) as (core, _store, writer):
            identity = await writer.run(lambda _handle: core._measured_identity())
            horizon = _horizon(boot=identity.boot_id, domain=identity.time_namespace)
            queue = NativeReviewQueueOwner(core=core, clock=exchange, settings=settings)

            def reserve(
                due: ReviewDue,
                state: ReviewQueueState,
                now: int,
                _mono: int,
                _identity: ContextIdentity | None,
                _writer: WriterConnection,
            ) -> ReviewQueueState:
                state = due._observed(state, legacy._position(), 0, now)
                return due._begin_management(state, now, horizon)[0]

            saved = await queue.transact(
                ("reserve-test",), reserve, deadline_ns=WAIT_NS, operation_horizon=horizon
            )
            assert saved.reserved_today == 1
            assert saved.pending[0].batch.operation_horizon == horizon
            rows = await writer.run(
                lambda handle: AuditLog(handle, clock).rows_with_prefix(QUEUE_PREFIX)
            )
            assert len(rows) == 1
            assert rows[0][0] == QUEUE_ACTION

            def conflict(handle: WriterConnection) -> None:
                assert saved is not None
                with handle.transaction(), pytest.raises(AuditIntegrityError, match="CAS_REFUSED"):
                    _CallbackStore(handle, core).commit(None, saved)

            await writer.run(conflict)

            def rollback(
                due: ReviewDue,
                state: ReviewQueueState,
                now: int,
                _mono: int,
                _identity: ContextIdentity | None,
                _writer: WriterConnection,
            ) -> ReviewQueueState:
                due._save(
                    replace(state, reserved_today=state.reserved_today + 1), state.revision, now
                )
                raise OSError("explicit callback rollback")

            with pytest.raises(OSError, match="explicit callback rollback"):
                await queue.transact(("rollback-test",), rollback, deadline_ns=WAIT_NS)
            assert (
                await writer.run(
                    lambda handle: AuditLog(handle, clock).rows_with_prefix(QUEUE_PREFIX)
                )
                == rows
            )
        async with _runtime(
            tmp_path, clock, identity_factory=lambda _writer: _CoreContextIdentityReader()
        ) as (core, _store, _writer):
            queue = NativeReviewQueueOwner(core=core, clock=exchange, settings=settings)

            def read(
                _due: ReviewDue,
                state: ReviewQueueState,
                _now: int,
                _mono: int,
                _identity: ContextIdentity | None,
                _writer: WriterConnection,
            ) -> ReviewQueueState:
                return state

            restored = await queue.transact(("reopen-test",), read, deadline_ns=WAIT_NS)
            assert restored == saved
            exchange.now -= DAY_NS
            clock.step_utc_ns(DAY_NS)
            assert await queue.transact(("clock-step-test",), read, deadline_ns=WAIT_NS) == saved

    asyncio.run(scenario())


def test_re_study_without_actual_same_full_intake_receipt_remains_pending() -> None:
    state, batch = _reserved()
    due, _clock, _store, _producer, _sink = legacy._queue()
    job = _job(batch)
    assert isinstance(job.request, ManagementCallRequest)
    assert job.management is not None
    prepared = _bound_job(batch, job)
    raw = canonical_bytes(
        {
            "schema": "review.v2",
            "pack_ref": prepared.pack_ref,
            "positions": [
                {
                    "trade_ref": row.trade_ref,
                    "state_ver": row.state.state_ver,
                    "action": "RE_STUDY",
                    "reduce_fraction": "0",
                    "stop_price": "NONE",
                    "trail_callback_pct": "NONE",
                    "reason": "THESIS_INVALIDATED",
                    "data_used": [],
                }
                for row in batch.positions
            ],
        }
    )
    parsed = management_result_of(job.management.pack, raw)
    assert isinstance(parsed, Parsed)
    assert isinstance(parsed.answer, ReviewV2)
    # Explicit unit DATA, not a production normalized outbox or intake grant.
    delivery = ManagementReviewDelivery(
        content_id("rvd_", {"request_record_hash": "a" * 64, "result_record_hash": "d" * 64}),
        job.request.scope,
        job.request.request_id,
        "a" * 64,
        "b" * 64,
        "c" * 64,
        "d" * 64,
        job.management.pack.document,
        parsed.answer,
        None,
        batch.operation_horizon,
    )
    assert _finish_management(due, state, batch, prepared, delivery, None) == state
    assert not state.deliveries
    assert not state.alerts


def test_cancelled_queue_observer_preserves_one_original_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        clock, exchange = ManualClock(FILL_NS), legacy._Clock()
        async with _runtime(
            tmp_path, clock, identity_factory=lambda _writer: _CoreContextIdentityReader()
        ) as (core, _store, writer):
            identity = await writer.run(lambda _handle: core._measured_identity())
            horizon = _horizon(boot=identity.boot_id, domain=identity.time_namespace)
            queue = NativeReviewQueueOwner(
                core=core, clock=exchange, settings=build_settings(valid_bootstrap())
            )

            def reserve(
                due: ReviewDue,
                state: ReviewQueueState,
                now: int,
                _mono: int,
                _identity: ContextIdentity | None,
                _writer: WriterConnection,
            ) -> ReviewQueueState:
                state = due._observed(state, legacy._position(), 0, now)
                return due._begin_management(state, now, horizon)[0]

            pause = _Pause(monkeypatch, writer, "after")
            original = asyncio.create_task(
                queue.transact(
                    ("cancel-test",), reserve, deadline_ns=WAIT_NS, operation_horizon=horizon
                )
            )
            try:
                await pause.started()
                original.cancel()
            finally:
                pause.release.set()
            with pytest.raises(asyncio.CancelledError):
                await original
            assert core.release_ready
            rows = await writer.run(
                lambda handle: AuditLog(handle, clock).rows_with_prefix(QUEUE_PREFIX)
            )
            assert len(rows) == 1
            saved = review_queue_from_bytes(canonical_bytes(rows[0][1]))
            assert saved.reserved_today == 1
            assert saved.pending[0].batch.operation_horizon == horizon

    asyncio.run(scenario())


class _FactsData:
    """A declared unit snapshot; no production FAST-origin claim."""

    def position(self, record: ManagementRecord) -> ReviewPosition:
        return ReviewPosition(
            book=record.trade.entry.book,
            trade_ref=record.trade.trade_ref,
            key=record.trade.entry.instrument_key,
            profile=record.trade.profile,
            funding_model=record.trade.funding_model,
            state=record.state,
            fast_entry=True,
            closed=record.closed,
        )


class _MissingContext:
    def __init__(self) -> None:
        self.calls = 0

    async def prepare(
        self, batch: ReviewBatch, horizon: ManagementOperationHorizonV1
    ) -> BrainJob | None:
        assert batch.operation_horizon == horizon
        self.calls += 1
        return None


class _NoIntake:
    async def deliver(self, delivery: ManagementReviewDelivery) -> None:
        raise AssertionError(f"empty actual P9 journal has no delivery: {delivery.delivery_ref}")


@pytest.mark.parametrize("has_horizon", [False, True])
def test_actual_scheduler_projects_core_data_and_never_calls_for_missing_context_or_origin(
    tmp_path: Path, has_horizon: bool
) -> None:
    async def scenario() -> None:
        clock, exchange = ManualClock(FILL_NS), legacy._Clock()
        settings, contexts = build_settings(valid_bootstrap()), _MissingContext()
        with BrainJournal.open(
            tmp_path / "brain", clock, state_digest=provider_state_digest
        ) as journal:
            brain = management_owner(journal, clock)
            async with _runtime(
                tmp_path / "core",
                clock,
                identity_factory=lambda _writer: _CoreContextIdentityReader(),
            ) as (core, _store, writer):
                management, _port = _logical(core)
                await management.open(_trade(), journal_deadline_ns=WAIT_NS)
                identity = await writer.run(lambda _handle: core._measured_identity())
                horizon = (
                    _horizon(boot=identity.boot_id, domain=identity.time_namespace)
                    if has_horizon
                    else None
                )

                def scheduler() -> NativePaperManagementReviews:
                    return NativePaperManagementReviews(
                        core=core,
                        management=management,
                        brain=brain,
                        exchange_clock=exchange,
                        settings=settings,
                        facts=_FactsData(),
                        contexts=contexts,
                        intake=_NoIntake(),
                    )

                original = scheduler()
                batch = await original.tick(operation_horizon=horizon, journal_deadline_ns=WAIT_NS)
                assert (batch is not None) is has_horizon
                saved = await writer.run(lambda handle: _CallbackStore(handle, core).load())
                assert saved is not None
                assert len(saved.slots) == 1
                assert saved.reserved_today == int(has_horizon)
                assert bool(saved.alerts) is has_horizon
                assert contexts.calls == int(has_horizon)
                await original.close(journal_deadline_ns=WAIT_NS)

                restarted = scheduler()
                assert (
                    await restarted.tick(operation_horizon=horizon, journal_deadline_ns=WAIT_NS)
                    is None
                )
                restored = await writer.run(lambda handle: _CallbackStore(handle, core).load())
                assert restored == saved
                assert contexts.calls == int(has_horizon)
                assert not journal.replay()
                await restarted.close(journal_deadline_ns=WAIT_NS)
                await management.close()

    asyncio.run(scenario())
