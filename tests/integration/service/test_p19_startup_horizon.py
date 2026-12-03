"""Original INITIAL startup horizon and completion boundaries, before any repair.

The existing rig owns the real clock, Core/PAPER SQLite writers and native work.
Only an original publication is paused; no producer, clock or result is replaced.
The existing positive and cancellation controls remain in their original modules.
"""

import asyncio
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from types import CodeType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_native_paper_initial_state import (
    InitialCase,
    InitialInputs,
    actual_initial_case,
    hold_original_publish,
    initial_inputs,
    physical_census,
)
from tests.unit.service.test_native_paper_inputs import _join_actual_core_worker
from tests.unit.service.test_native_paper_operating_recovery import (
    _assert_startup_unchanged,
    _observe_startup_route,
)
from trader.admin.ctl.market_real_wiring import AsyncioWaiter
from trader.risk.native_paper import NativePaperWorkKind
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import RiskState, StateStatus

__all__ = ["initial_inputs"]

type States = tuple[RiskState, ...]


async def _await_original_publication(
    producer: asyncio.Task[States], entered: asyncio.Event
) -> None:
    """Observe entry or its actual early failure, and always join the passive waiter."""
    observer = asyncio.create_task(entered.wait())
    try:
        completed, _pending = await asyncio.wait(
            (producer, observer),
            timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if producer in completed:
            await asyncio.shield(producer)
            raise AssertionError("INITIAL returned before the original publication was observed")
        assert observer in completed, "bounded original publication observer expired"
        await observer
    finally:
        if not observer.done():
            observer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observer


async def _join_original(producer: asyncio.Task[States]) -> States:
    """Keep the original producer alive through observer cancellation and expose errors."""
    cancellations: list[asyncio.CancelledError] = []
    try:
        result = await _join_actual_core_worker(producer, cancellations)
    except BaseException as error:
        if cancellations and error is not cancellations[0]:
            raise BaseExceptionGroup(
                "original INITIAL producer failed after observer cancellation",
                [cancellations[0], error],
            ) from None
        raise
    if cancellations:
        raise cancellations[0]
    return result


def test_expired_startup_horizon_refuses_before_pristine_initial_selection(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            history = await case.paper.native_flat_history()
            root, machine = case.owner._capture_root(), case.owner.machine_snapshot()
            deadline = case.runtime._clock.monotonic_ns()
            with (
                _observe_startup_route(case) as routes,
                pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match=r"^PAPER_RECOVERY_ORIGINAL_CAPTURE_REQUIRED$",
                ),
            ):
                await case.runtime.restore_startup_risk(deadline_ns=deadline)
            assert not routes
            await _assert_startup_unchanged(case, before, root, machine)
            after = await case.paper.native_flat_history()
            assert (after.latest, after.financial) == (history.latest, history.financial)

    asyncio.run(scenario())


def test_initial_publication_keeps_original_startup_horizon_after_selection(  # noqa: PLR0915 -- One real selection/publication/horizon/physical-retirement boundary.
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep measured horizons and every original worker error together.
        # This is the test caller's ONE functional budget. Setup consumes it too;
        # neither the native publisher nor this observer may renew it afterward.
        clock = initial_inputs[0].clock
        deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
        witness: dict[str, int | None] = {"caller_horizon_ns": deadline}
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            before = await physical_census(case)
            history = await case.paper.native_flat_history()
            root, machine = case.owner._capture_root(), case.owner.machine_snapshot()
            observed_error: BaseException | None = None
            producer_error: BaseException | None = None
            states: States | None = None
            with (
                _observe_startup_route(case) as routes,
                hold_original_publish() as (entered, release),
            ):
                producer = asyncio.create_task(
                    case.runtime.restore_startup_risk(deadline_ns=deadline)
                )
                try:
                    await _await_original_publication(producer, entered)
                    witness["publication_entered_ns"] = clock.monotonic_ns()
                    (work,) = case.owner._works
                    assert work._kind is NativePaperWorkKind.STATE
                    assert work._capture.initial_state is not None
                    witness["armed_horizon_ns"] = work._deadline_ns
                    witness["read_horizon_ns"] = work._capture.read_deadline_ns
                    witness["operating_horizon_ns"] = work._capture.operating_deadline_ns
                    await AsyncioWaiter(clock).wait_until(deadline)
                    witness["publication_released_ns"] = clock.monotonic_ns()
                except BaseException as error:  # noqa: BLE001 -- Re-raise this actual observer error after joining the original producer.
                    observed_error = error
                finally:
                    release.set()
                    try:
                        states = await _join_original(producer)
                    except BaseException as error:  # noqa: BLE001 -- Keep this actual producer error alongside any observer failure until both can be raised.
                        producer_error = error
                    # The original fixture checks this SAME actual retained error
                    # during close, rather than swallowing a failed physical join.
                    if case.runtime._failure is not None:
                        case.close_error = case.runtime._failure

            details = f"P19 INITIAL actual horizons: {witness!r}; routes={routes!r}"
            if observed_error is not None:
                observed_error.add_note(details)
                if producer_error is not None and producer_error is not observed_error:
                    producer_error.add_note(details)
                    raise BaseExceptionGroup(
                        "original INITIAL observation and producer failed",
                        [observed_error, producer_error],
                    ) from None
                raise observed_error
            assert routes == ["INITIAL"], details
            armed = witness["armed_horizon_ns"]
            released = witness["publication_released_ns"]
            assert armed is not None, details
            assert released is not None, details
            assert released >= deadline, details
            if producer_error is not None:
                producer_error.add_note(details)
                if armed > deadline:
                    producer_error.add_note(
                        "NONDISCRIMINATING_LOCAL_EXPIRY"
                        if released >= armed
                        else "OTHER_ORIGINAL_REFUSAL_WITH_LATER_NATIVE_HORIZON"
                    )
                    raise producer_error
                # After a physical timeout the original Runtime withdraws exposure;
                # inspect its retained Root/checkpoint without demanding READY again.
                binding = case.financial._origin.bound[0]
                assert not binding.initial_cuts
                assert not binding.operating_pending
                assert binding.task is None
                assert all(not venue._lock.locked() for venue in binding.venues)
                assert case.owner._capture_root() is root
                assert case.owner._machine_snapshot is machine
                assert not case.owner._works
                assert not case.paper._native_commits
                assert case.runtime._job.physical_reaped
                assert await physical_census(case) == before
                after = await case.paper.native_flat_history()
                assert (after.latest, after.financial) == (history.latest, history.financial)
                return
            assert states is not None, details
            actual = await physical_census(case)
            revision = case.owner._capture_root().books[RiskBook.PAPER].revision
            raise AssertionError(
                f"INITIAL completed after its caller horizon; {details}; "
                f"statuses={tuple(state.status.value for state in states)!r}; "
                f"revision={revision}; added_outbox_rows={len(actual[1]) - len(before[1])}"
            )

    asyncio.run(scenario())


@contextmanager
def _revoke_after_original_startup_return(
    case: InitialCase,
) -> Iterator[tuple[list[States], list[States], list[asyncio.Task[None]]]]:
    """Withdraw the actual owner only after its completed producer returns DATA."""
    original = NativePaperFinancialSource.restore_startup_state
    code = original.__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(i) for i in range(6))
    tool = next(i for i in range(6) if before[i] is None)
    completed: list[States] = []
    committed: list[States] = []
    retirements: list[asyncio.Task[None]] = []

    def returned(actual: CodeType, _offset: int, result: States) -> None:
        assert actual is code
        completed.append(result)
        committed.append(case.owner._capture_root().books[RiskBook.PAPER].states)
        case.runtime._revoke_exposure()
        retirements.append(case.runtime._begin_retirement())

    monitor.use_tool_id(tool, "p19-original-startup-return-owner-revocation")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
        yield completed, committed, retirements
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert NativePaperFinancialSource.restore_startup_state is original
        assert tuple(monitor.get_tool(i) for i in range(6)) == before


def test_completed_initial_full_remains_durable_when_original_owner_is_revoked(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with actual_initial_case(initial_inputs, monkeypatch) as case:
            binding = case.financial._origin.bound[0]
            before = await physical_census(case)
            history = await case.paper.native_flat_history()
            deadline = case.runtime._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            with _revoke_after_original_startup_return(case) as (
                completed,
                committed,
                retirements,
            ):
                with pytest.raises(RuntimeError, match=r"^PAPER_RUNTIME_LIFETIME_CHANGED$"):
                    await case.runtime.restore_startup_risk(deadline_ns=deadline)
                (retirement,) = retirements
                await asyncio.shield(retirement)
            (returned_states,) = completed
            assert committed == [returned_states]
            assert returned_states
            assert all(state.status is StateStatus.RESTORED for state in returned_states)
            assert case.runtime._job.physical_reaped
            assert case.runtime._retired
            assert case.runtime._failure is None
            actual = await physical_census(case)
            assert actual[1][:-1] == before[1]
            assert len(actual[1]) == len(before[1]) + 1
            assert actual[1][-1][1] == PAPER_RISK_EVENT_KIND
            assert actual[2:] == before[2:]
            after = await case.paper.native_flat_history()
            assert (after.latest, after.financial) == (history.latest, history.financial)
            assert not binding.initial_cuts
            assert not binding.operating_pending

    asyncio.run(scenario())
