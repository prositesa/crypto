"""Actual PAPER schedule FULL/cancel/continuation/restart on original database files."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.config.support import row
from tests.unit.marketdata.support import run_async
from tests.unit.service import test_default_paper_execution as cases
from tests.unit.service import test_native_paper_financial_source as financial_cases
from trader.config.keys import (
    EXEC_ENTRY_GTX_TTL_S,
    EXEC_TWAP_DEPTH_FRACTION_TRIGGER,
    EXEC_TWAP_INTERVAL_S,
    EXEC_TWAP_MAX_SLICES,
)
from trader.execution.settings_writes import SettingsVerdict
from trader.store import core_database_settings
from trader.store.repos.paper_risk import PaperRiskEvent
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_reservations import schedule_view
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.config.rows import ConfigRow
    from trader.config.settings import Settings
    from trader.execution.engine import ExecutionReport
    from trader.risk.memory_store import AdmissionStamp
    from trader.store.connection import WriterConnection
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.clock import Clock
    from trader_domain.exec_plan import PlanFacts, Refusal, TwapSlice
    from trader_domain.risk_inputs import InstrumentRiskSpec, NativePaperSourceV2
    from trader_domain.risk_verdict import ApprovedOrderIntent
    from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult
    from trader_domain.venue_ports import DispatchToken


@contextmanager
def _maker_configuration(monkeypatch: pytest.MonkeyPatch, *, ttl_s: int = 1) -> Iterator[None]:
    """Real validated/seeded H rows; tiny fixture TTL is not a production recommendation."""
    original = financial_cases._core

    @contextmanager
    def core(
        directory: Path,
        clock: Clock,
        rows: tuple[ConfigRow, ...] = (),
        *,
        journal_timeout_ms: int = FUNCTIONAL_JOURNAL_WAIT_MS,
    ) -> Iterator[tuple[Settings, ExecutionStoreRuntime]]:
        configured = (
            row(EXEC_ENTRY_GTX_TTL_S, str(ttl_s)),
            row(EXEC_TWAP_DEPTH_FRACTION_TRIGGER, '"0.0002"'),
            row(EXEC_TWAP_MAX_SLICES, "2"),
            row(EXEC_TWAP_INTERVAL_S, "1"),
        )
        with original(
            directory, clock, (*rows, *configured), journal_timeout_ms=journal_timeout_ms
        ) as value:
            yield value

    with monkeypatch.context() as patch:
        patch.setattr(financial_cases, "_core", core)
        yield


def _maker_intent(owner: NativePaperExecution) -> TradeIntent:
    # The original judge measured 0.001 at 0.0003; visible share 0.0010606
    # correctly sent that whole. This fixture requests two lots under the
    # unchanged real limits, so it actually reaches schedule OPEN/child TX1.
    intent = cases._actual_new_intent(owner, risk_fraction="0.0006")
    value = loads_strict(canonical_bytes(intent.model_dump(mode="json")))
    value["time_in_force"] = "GTX"
    return TradeIntent.model_validate_json(canonical_bytes(value), strict=True)


def _source_facts(owner: NativePaperExecution) -> dict[str, object]:
    repository = owner._repository
    return {
        "closed": repository._closed,
        "publisher_type": type(repository._publisher).__name__,
        "active_work": [work._kind.value for work in repository._works],
        "observation_error": owner.observation_error,
        "observation_error_detail": None if owner._last_error is None else str(owner._last_error),
    }


def _observe_native_execution(
    owner: NativePaperExecution,
    patch: pytest.MonkeyPatch,
) -> dict[str, object]:
    """Observe original calls without substituting a plan, source or outcome."""
    schedules: list[dict[str, object]] = []
    captures: list[dict[str, object]] = []
    writes: list[dict[str, object]] = []
    schedule = owner._twap.runner.schedule
    capture = owner._repository.capture_source_async
    venue = owner._plans._owned().venue
    submit_order = venue.submit_order
    admission = owner._repository.admission(RiskBook.PAPER)
    assert isinstance(admission, asyncio.Lock)
    acquire, release = admission.acquire, admission.release
    lock_owner: asyncio.Task[object] | None = None

    async def observed_acquire() -> bool:
        nonlocal lock_owner
        task = asyncio.current_task()
        if task is not None and task is lock_owner and admission.locked():
            raise AssertionError("NATIVE_MAKER_SAME_TASK_REACQUIRED_ORIGINAL_ADMISSION")
        result = await acquire()
        lock_owner = task
        return result

    def observed_release() -> None:
        nonlocal lock_owner
        release()
        lock_owner = None

    async def observed_schedule(
        approved: ApprovedOrderIntent,
        spec: InstrumentRiskSpec,
        facts: PlanFacts,
        *,
        deadline_ns: int,
    ) -> tuple[TwapSlice, ...] | Refusal | None:
        book = owner._hub.view.book(approved.symbol, 1)
        result = await schedule(approved, spec, facts, deadline_ns=deadline_ns)
        schedules.append(
            {
                "approved_quantity": str(approved.quantity),
                "step": str(spec.step),
                "best_opposite": str(facts.best_opposite),
                "bids": None if book is None else [(str(p), str(q)) for p, q in book.bids],
                "asks": None if book is None else [(str(p), str(q)) for p, q in book.asks],
                "depth_fraction": str(owner._twap.runner._config.depth_fraction_trigger),
                "result": repr(result),
            }
        )
        return result

    async def observed_capture(
        expected: AdmissionStamp,
        *,
        deadline_ns: int | None = None,
    ) -> NativePaperSourceV2:
        before = _source_facts(owner)
        try:
            return await capture(expected, deadline_ns=deadline_ns)
        except BaseException as error:
            failure = {
                "before": before,
                "after": _source_facts(owner),
                "error": type(error).__name__ + ":" + str(error),
            }
            captures.append(failure)
            error.add_note("NATIVE-MAKER-SOURCE-FACTS " + repr(failure))
            raise

    async def observed_submit(
        token: DispatchToken,
        request: OrderRequest,
        *,
        deadline_ns: int,
    ) -> VenueResult[VenueOrder]:
        before = _source_facts(owner)
        try:
            return await submit_order(token, request, deadline_ns=deadline_ns)
        except BaseException as error:
            failure = {
                "before": before,
                "after": _source_facts(owner),
                "error": type(error).__name__ + ":" + str(error),
            }
            writes.append(failure)
            error.add_note("NATIVE-MAKER-WRITE-FACTS " + repr(failure))
            raise

    patch.setattr(owner._twap.runner, "schedule", observed_schedule)
    patch.setattr(owner._repository, "capture_source_async", observed_capture)
    patch.setattr(venue, "submit_order", observed_submit)
    patch.setattr(admission, "acquire", observed_acquire)
    patch.setattr(admission, "release", observed_release)
    return {"schedules": schedules, "capture_failures": captures, "write_failures": writes}


def _native_diagnostic(
    owner: NativePaperExecution,
    report: ExecutionReport | None,
    observed: dict[str, object],
) -> dict[str, object]:
    snapshot = owner._repository.read(RiskBook.PAPER)
    machine = owner._repository._machine_snapshot
    return {
        "report": None
        if report is None
        else {
            "status": report.status.value,
            "code": None if report.code is None else report.code.value,
            "order_state": None if report.order_state is None else report.order_state.value,
        },
        "source": _source_facts(owner),
        "orders": []
        if machine is None
        else [
            {
                "key": str(key),
                "state": str(order.state),
                "quantity": str(order.quantity),
                "order_id_present": order.order_id is not None,
                "cumulative_quantity": str(order.cumulative_quantity),
            }
            for key, text in machine.orders
            for order in (TypeAdapter(OrderRecord).validate_json(text, strict=True),)
        ],
        "schedule_events": []
        if snapshot is None
        else [
            {
                "kind": event.kind.value,
                "units": str(event.units),
                "client_id": event.binding.client_order_id,
            }
            for item in snapshot.ledger.items
            for event in item.events
        ],
        "observed": observed,
    }


async def _abort_owned_submission(
    owner: NativePaperExecution,
    submission: asyncio.Task[ExecutionReport],
    before: frozenset[asyncio.Task[object]],
    failure: BaseException,
) -> None:
    """Functional-test teardown cancels only this subject's retained Tasks and reaps them."""
    owned = tuple(
        task for task in owner._requests if task not in before and task is not owner._closing
    )
    for task in (*owned, submission):
        if not task.done():
            task.cancel("native maker functional observer expired")
    results = await asyncio.gather(*owned, submission, return_exceptions=True)
    errors = [
        result
        for result in results
        if isinstance(result, BaseException)
        and not isinstance(result, asyncio.CancelledError)
        and result is not failure
    ]
    if errors:
        raise BaseExceptionGroup(
            "native maker functional timeout and retained failures", [failure, *errors]
        )
    raise failure


async def _bounded_submit(
    service: NativePaperService,
    owner: NativePaperExecution,
    intent: TradeIntent,
    observed: dict[str, object],
    *,
    deadline_ns: int,
) -> ExecutionReport:
    before = frozenset(owner._requests)
    submission = asyncio.create_task(
        service.submit(
            intent,
            deadline_ns=deadline_ns,
        )
    )
    done, _pending = await asyncio.wait((submission,), timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    if submission not in done:
        failure = AssertionError(
            "native maker functional observer expired: "
            + repr(
                {
                    "source": _source_facts(owner),
                    "observed": observed,
                }
            )
        )
        await _abort_owned_submission(owner, submission, before, failure)
    try:
        return await submission
    except BaseException as error:
        error.add_note(
            "NATIVE-MAKER-FAILED-STATE " + repr(_native_diagnostic(owner, None, observed))
        )
        raise


async def _prepare_maker_settings(
    service: NativePaperService,
    owner: NativePaperExecution,
    intent: TradeIntent,
    *,
    deadline_ns: int,
) -> None:
    """Use the existing native SYSTEM owner; never seed a synthetic allocation."""
    outcome = await service.prepare_settings(intent, deadline_ns=deadline_ns)
    assert outcome.verdict is SettingsVerdict.READY, outcome
    assert outcome.writes == (WriteOperation.LEVERAGE,), outcome
    assert outcome.leverage is not None
    key = DispatchKey(intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
    assert owner._records.dispatch_state(key) == "OUTCOME"
    assert owner._records.order(key) is None


def test_actual_maker_children_cancel_terminal_before_next_and_replay_same_files(  # noqa: PLR0915 -- One actual native FULL and same-files reopen lifecycle.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved: dict[str, object] = {}

    async def first() -> None:
        with _maker_configuration(monkeypatch):
            async with cases._owner_case(
                tmp_path, monkeypatch, declared=True, healthy_brain=True
            ) as (service, owner):
                await service.start_execution()
                intent = _maker_intent(owner)
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                await _prepare_maker_settings(service, owner, intent, deadline_ns=deadline)
                observed = _observe_native_execution(owner, monkeypatch)
                report = await _bounded_submit(
                    service, owner, intent, observed, deadline_ns=deadline
                )
                assert report.code is None, _native_diagnostic(owner, report, observed)
                primary = [
                    key
                    for key in owner._records.load_keys()
                    if key.purpose is DispatchPurpose.PRIMARY
                ]
                assert [key.slice for key in primary] == [0, 1], _native_diagnostic(
                    owner, report, observed
                )
                for key in primary:
                    order = owner._records.order(key)
                    assert order is not None
                    assert order.state is OrderState.CANCELED
                    assert order.cumulative_quantity == 0
                snapshot = owner._repository.read(RiskBook.PAPER)
                assert snapshot is not None
                schedules = [
                    schedule_view(item)
                    for item in snapshot.ledger.items
                    if item.spec.original.intent_id == intent.intent_id
                ]
                assert len(schedules) == 1
                assert schedules[0] is not None
                assert schedules[0].ended
                machine = owner._repository.machine_snapshot()
                paper = owner._runtime._paper
                assert paper is not None

                def events(writer: WriterConnection) -> tuple[PaperRiskEvent, ...]:
                    return tuple(
                        PaperRiskEvent.from_bytes(
                            canonical_bytes(loads_strict(raw.encode("ascii")))
                        )
                        for (raw,) in writer.query(
                            "SELECT payload_json FROM event_outbox "
                            "WHERE kind='PAPER_RISK_PUBLICATION_V2' ORDER BY seq"
                        )
                    )

                evidence = await paper.owner.run(events)
                origins = [
                    loads_strict(event.plan_origin_json.encode("ascii"))["format"]
                    for event in evidence
                    if event.plan_origin_json is not None
                ]
                assert "trader.native-plan-origin.v1" in origins
                assert "trader.native-paper-slice-plan-origin.v1" in origins
                assert "trader.native-paper-maker-cancel-origin.v1" in origins
                assert not owner._engine._reservations
                assert not owner._records._owner.state.slices
                assert not owner._lock.locked()
                saved.update(
                    settings=owner._runtime._settings,
                    machine=machine,
                    intent=intent,
                    evidence=evidence,
                )

    run_async(first())
    settings = saved["settings"]
    directory = settings.bootstrap.data_path()
    with cases.loopback_rig() as rig, cases.peer.LoopbackStreams() as streams:
        store = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            store.open_writer(
                core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )

            async def reopen() -> None:
                async with cases._reopened_recovery_service(
                    (rig, streams, settings, store), monkeypatch
                ) as service:
                    assert await service.start() is service.runtime
                    owner = service._execution
                    assert owner is not None
                    machine = owner._repository.machine_snapshot()
                    original = saved["machine"]
                    assert machine.dispatches == original.dispatches
                    assert machine.orders == original.orders
                    assert machine.dispatch_states == original.dispatch_states
                    assert not owner._engine._reservations

            run_async(reopen())
        finally:
            store.close()
    for value in saved["evidence"]:
        assert PaperRiskEvent.from_bytes(value.to_bytes()).to_bytes() == value.to_bytes()
        if value.plan_origin_json is not None:
            origin = loads_strict(value.plan_origin_json.encode("ascii"))
            if origin["format"] in {
                "trader.native-plan-origin.v1",
                "trader.native-paper-slice-plan-origin.v1",
                "trader.native-paper-maker-cancel-origin.v1",
            }:
                origin["format"] = "trader.unknown-origin.v99"
                changed = value.model_dump(mode="json")
                changed["plan_origin_json"] = canonical_bytes(origin).decode("ascii")
                with pytest.raises(ValueError, match="PAPER_RISK_ORIGINAL_PLAN_BINDING_REQUIRED"):
                    PaperRiskEvent.from_bytes(canonical_bytes(changed))


async def _wait_until_resting(
    resting: asyncio.Event,
    submission: asyncio.Task[ExecutionReport],
    owner: NativePaperExecution,
    observed: dict[str, object],
    before: frozenset[asyncio.Task[object]],
) -> None:
    """Race the real worker; a failed worker cannot be mistaken for a slow event."""
    observer = asyncio.create_task(resting.wait())
    try:
        done, _pending = await asyncio.wait(
            (observer, submission),
            return_when=asyncio.FIRST_COMPLETED,
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
        )
        if not done:
            failure = AssertionError(
                "native maker did not reach its resting observer: "
                + repr(
                    {
                        "source": _source_facts(owner),
                        "observed": observed,
                    }
                )
            )
            await _abort_owned_submission(owner, submission, before, failure)
        if submission in done:
            report = await submission
            pytest.fail(
                "actual maker submit completed before its resting wait: "
                + repr(_native_diagnostic(owner, report, observed))
            )
        await observer
    finally:
        observer.cancel()
        await asyncio.gather(observer, return_exceptions=True)


async def _reap_submission(
    owner: NativePaperExecution, submission: asyncio.Task[object], primary: BaseException | None
) -> None:
    failures: list[BaseException] = []
    if not submission.done():
        try:
            await owner.close()
        except BaseException as cleanup:  # noqa: BLE001 -- Reap the facade even when original physical close fails; retain every error.
            failures.append(cleanup)
    result = (await asyncio.gather(submission, return_exceptions=True))[0]
    if (
        isinstance(result, BaseException)
        and result is not primary
        and all(result is not error for error in failures)
    ):
        failures.append(result)
    failures = [error for error in failures if error is not primary]
    if failures:
        if primary is not None:
            failures.insert(0, primary)
        if len(failures) == 1:
            raise failures[0]
        raise BaseExceptionGroup("native maker observer and physical cleanup failed", failures)


def test_market_and_stop_remain_responsive_during_real_maker_wait(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        with _maker_configuration(monkeypatch, ttl_s=900):
            async with cases._owner_case(
                tmp_path, monkeypatch, declared=True, healthy_brain=True
            ) as (service, owner):
                await service.start_execution()
                intent = _maker_intent(owner)
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                await _prepare_maker_settings(service, owner, intent, deadline_ns=deadline)
                resting = asyncio.Event()
                original_wait = asyncio.Event.wait

                async def observed_wait(event: asyncio.Event) -> bool:
                    if event is owner._twap.wake:
                        assert not owner._lock.locked()
                        resting.set()
                    return await original_wait(event)

                with monkeypatch.context() as patch:
                    observed = _observe_native_execution(owner, patch)
                    patch.setattr(asyncio.Event, "wait", observed_wait)
                    before = frozenset(owner._requests)
                    submission = asyncio.create_task(
                        service.submit(
                            intent,
                            deadline_ns=deadline,
                        )
                    )
                    primary: BaseException | None = None
                    try:
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            await _wait_until_resting(resting, submission, owner, observed, before)
                            assert not submission.done()
                            assert owner._records._owner.state.tasks
                            # Another original market/protection stage can acquire
                            # its physical owner while the submitting lease rests.
                            await owner._observe_stage(
                                owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                            )
                            assert not owner._lock.locked()
                            await owner.close()
                            await submission
                        machine = owner._repository.machine_snapshot()
                        primary = [
                            key
                            for key, _body in machine.dispatches
                            if key.purpose is DispatchPurpose.PRIMARY
                        ]
                        assert [key.slice for key in primary] == [0]
                        order = TypeAdapter(OrderRecord).validate_json(
                            dict(machine.orders)[primary[0]], strict=True
                        )
                        assert order.state is OrderState.CANCELED
                        snapshot = owner._repository.read(RiskBook.PAPER)
                        assert snapshot is not None
                        assert all(
                            view.ended
                            for item in snapshot.ledger.items
                            if (view := schedule_view(item)) is not None
                        )
                    except BaseException as failure:
                        failure.add_note(
                            "NATIVE-MAKER-FAILED-STATE "
                            + repr(_native_diagnostic(owner, None, observed))
                        )
                        primary = failure
                        raise
                    finally:
                        # Native close retains the real submit and cancel jobs;
                        # a failed observer must not abandon them on test teardown.
                        await _reap_submission(owner, submission, primary)

    run_async(scenario())
