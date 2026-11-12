"""One genuine non-send MARKET refresh; scheduled events remain unreceived DATA."""

from __future__ import annotations

import asyncio
import faulthandler
import os
import sys
import threading
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_financial_source as defining_source
from trader.sys.service.paper_financial_source import NativePaperFinancialUnavailableError
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_machine import OrderState
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_intent import IntentOrigin, RiskBook

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperSaved

initial_inputs = system_cases.initial_inputs
__all__ = ["initial_inputs"]

_CALL_ONLY_COST_PROBE = False


@asynccontextmanager
async def _actual_primary(
    inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    *,
    observe_cost: bool = True,
    observe_pages: bool = False,
) -> AsyncIterator[system_cases._ActualSettingChain]:
    async with (
        read_cases._active_case(inputs, monkeypatch) as active,
        system_cases._actual_setting_chain(
            active, inputs, observe_cost=observe_cost, observe_pages=observe_pages
        ) as actual,
    ):
        original, case = actual.original, active.case
        assert original.intent.origin is IntentOrigin.MANUAL
        deadline = case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
        intake = await original.intake.evaluate(
            original.intent,
            actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
        )
        assert intake.answer is not None, ("BEFORE_MARKET_P4", intake.refusal)
        assert intake.answer.approval is not None
        intake.answer.approval.verify()
        setting = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
        assert setting.verdict is SettingsVerdict.READY
        report = await actual.engine.submit(original.intent, deadline_ns=deadline)
        assert report.status is ExecStatus.RECORDED, (report.status, report.code)
        assert report.order_state is OrderState.ACKED
        saved = actual.original.plans._owned().venue._saved
        assert saved is not None
        assert saved.transition.operation == "SUBMIT_ORDER"
        assert saved.transition.fills == ()
        rows = tuple(row for engine in saved.transition.state.engines for row in engine.orders)
        assert rows
        assert all(row.status is OrderStatus.NEW for row in rows)
        assert all(row.ready_ns > saved.transition.utc_ns for row in rows)
        try:
            yield actual
        finally:
            # Actual Source tasks are a separate physical owner from Runtime._job.
            await case.financial.quiesce_economic()


def _deadline(actual: system_cases._ActualSettingChain) -> int:
    return (
        actual.original.active.case.paper.owner.clock.monotonic_ns()
        + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
    )


@contextmanager
def _original_market_horizon(
    actual: system_cases._ActualSettingChain, requested: int
) -> Iterator[list[int]]:
    source = actual.original.active.case.financial
    origin, binding = defining_source._economic_bound(source)
    original = defining_source._market_current
    code = original.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    seen: list[int] = []

    def entered(actual_code: CodeType, offset: int) -> None:
        del offset
        if actual_code is code:
            assert binding.economic is not None
            rows = tuple(binding.economic.operations.values())
            assert len(rows) == 1
            operation = rows[0]
            assert type(operation) is defining_source._MarketOperation
            remaining = operation.deadline_ns - origin.clock.monotonic_ns()
            assert 0 < remaining <= origin.read_wait_ns
            assert operation.deadline_ns <= requested
            assert operation.pending.deadline_ns == operation.deadline_ns
            assert operation.phase.clock is operation.clock
            assert operation.phase.funding is operation.funding
            assert len(seen) < 128
            seen.append(operation.deadline_ns)

    sys.monitoring.use_tool_id(tool, "actual-market-once-original-read-ceiling")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield seen
        assert len(set(seen)) == 1
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert defining_source._market_current is original


def test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(
            initial_inputs, monkeypatch, observe_cost=_CALL_ONLY_COST_PROBE, observe_pages=True
        ) as actual:
            active = actual.original.active
            case, venue = active.case, actual.original.plans._owned().venue
            before = venue._saved
            assert before is not None
            machine = case.owner.machine_snapshot()
            root = case.owner._capture_root()
            epoch = case.owner._configuration
            debts = await actual.records.pending_primary_effects(deadline_ns=_deadline(actual))
            assert debts
            source = case.financial
            _origin, _binding = defining_source._economic_bound(source)
            requested = case.paper.owner.clock.monotonic_ns() + 2 * _origin.read_wait_ns
            with _original_market_horizon(actual, requested) as seen:
                saved = await source.refresh_market(case.runtime, deadline_ns=requested)
            assert seen
            assert saved is venue._saved
            assert saved.transition.operation == "MARKET"
            assert saved.revision == before.revision + 1
            assert saved.transition.fills
            assert any(
                row.fill.commission is not None and row.fill.commission > 0
                for row in saved.transition.fills
            )
            assert all(row.fill.quantity > 0 for row in saved.transition.fills)
            assert saved.transition.utc_ns > before.transition.utc_ns
            assert all(
                row.status is OrderStatus.FILLED
                for engine in saved.transition.state.engines
                for row in engine.orders
            )
            assert case.owner._configuration is epoch
            assert case.owner.machine_snapshot().orders == machine.orders
            assert (
                case.owner._capture_root().books[RiskBook.PAPER].ledger
                is root.books[RiskBook.PAPER].ledger
            )
            assert (
                await actual.records.pending_primary_effects(deadline_ns=_deadline(actual)) == debts
            )
            # Scheduled deliveries are not STREAM reception, cursor acknowledgement or E2 proof.
            assert saved.transition.events
            financial = (await case.paper.native_flat_history()).financial
            assert financial is not None
            assert financial.inputs.intents
            assert financial.fill_ids
            assert len(financial.fill_ids) == len(set(financial.fill_ids))
            assert case.owner.machine_snapshot().risk_digest == machine.risk_digest
            assert case.owner.machine_snapshot().publication_id != machine.publication_id
            await _assert_actual_market_repeat(actual, saved, financial)

    asyncio.run(scenario())


async def _assert_actual_market_repeat(
    actual: system_cases._ActualSettingChain, saved: PaperSaved, financial: PaperFinancialCut
) -> None:
    case, venue = actual.original.active.case, actual.original.plans._owned().venue
    source = case.financial
    again = await source.refresh_market(case.runtime, deadline_ns=_deadline(actual))
    assert again.revision == saved.revision + 1
    assert again.transition.fills == saved.transition.fills
    assert venue._saved is again
    history = await case.paper.native_flat_history()
    assert history.latest == (again,)
    assert history.financial is not None
    assert history.financial.fill_ids == financial.fill_ids
    assert history.risk is not None
    assert history.risk.risk_publication_id == case.owner.machine_snapshot().publication_id
    assert encode_transition(history.latest[0].transition) == encode_transition(again.transition)
    assert not venue._lock.locked()
    _origin, binding = defining_source._economic_bound(source)
    assert binding.economic is not None
    assert not binding.economic.operations
    assert not binding.economic.issued
    assert not binding.economic.failures


@contextmanager
def _cancel_original_market_pre_effect() -> Iterator[None]:
    original = defining_source._market_current
    code = original.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    seen = False

    def started(actual: CodeType, offset: int) -> None:
        nonlocal seen
        del offset
        if actual is code and not seen:
            seen = True
            raise asyncio.CancelledError

    sys.monitoring.use_tool_id(tool, "actual-market-pre-effect-cancel")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield
        assert seen
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert defining_source._market_current is original
        assert original.__code__ is code


def test_actual_market_pre_effect_cancel_has_no_full_and_releases_only_after_barrier(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            saved = venue._saved
            events = await actor_cases._actual_paper_risk_events(actual.original.active)
            with _cancel_original_market_pre_effect(), pytest.raises(asyncio.CancelledError):
                await case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
            await case.financial.quiesce_economic()
            assert venue._saved is saved
            assert await actor_cases._actual_paper_risk_events(actual.original.active) == events
            assert not venue._lock.locked()
            healthy = await case.financial.refresh_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            assert healthy.transition.operation == "MARKET"

    asyncio.run(scenario())


def test_actual_market_observer_cancel_after_full_retains_install_lock_and_accounting(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            before = venue._saved
            with system_cases._pause_actual_setting_full() as (entered, release):
                pending = asyncio.create_task(
                    case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
                )
                try:
                    if not await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await pending
                        pytest.fail("actual original MARKET FULL was not reached")
                    assert venue._lock.locked()
                    pending.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                    assert venue._lock.locked()
                    _origin, binding = defining_source._economic_bound(case.financial)
                    assert binding.economic is not None
                    assert binding.economic.operations
                    issued = next(iter(binding.economic.operations.values()))
                    assert type(issued) is defining_source._MarketOperation
                    copied = replace(issued)
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match="PAPER_MARKET_OPERATION_ORIGIN_CHANGED",
                    ):
                        defining_source._market_issued(case.financial, case.paper, copied)
                    assert (
                        defining_source._market_issued(case.financial, case.paper, issued) is issued
                    )
                    pending_copy = replace(issued.pending)
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match="PAPER_MARKET_PENDING_ORIGIN_CHANGED",
                    ):
                        defining_source._market_pending_issued(case.financial, pending_copy)
                    clock_values = object.__getattribute__(issued.clock, "__dict__")
                    original_mono = clock_values["mono_ns"]
                    try:
                        clock_values["mono_ns"] = original_mono + 1
                        with pytest.raises(
                            NativePaperFinancialUnavailableError,
                            match="PAPER_MARKET_ORIGINAL_CLOCK_CHANGED",
                        ):
                            defining_source._market_issued(case.financial, case.paper, issued)
                    finally:
                        clock_values["mono_ns"] = original_mono
                    assert (
                        defining_source._market_issued(case.financial, case.paper, issued) is issued
                    )
                finally:
                    release.set()
                    if not pending.done():
                        pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
            await case.financial.quiesce_economic()
            assert venue._saved is not before
            assert venue._saved is not None
            assert venue._saved.transition.operation == "MARKET"
            assert (await case.paper.native_flat_history()).latest == (venue._saved,)
            assert not venue._lock.locked()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "boundary",
    [
        "unissued",
        "foreign",
        "holder_binding",
        "holder_property",
        "pending_binding",
        "pending_property",
        "expired",
        "runtime",
    ],
)
def test_actual_bound_source_refuses_market_donors_before_effect_and_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            original = (
                defining_source._MarketPending
                if boundary.startswith("pending_")
                else defining_source._MarketOperation
            )
            calls = 0

            def donor(*args: object, **kwargs: object) -> object:
                nonlocal calls
                del args, kwargs
                calls += 1
                raise AssertionError("market donor executed")

            before = venue._saved
            if boundary == "expired":
                with pytest.raises(
                    NativePaperFinancialUnavailableError, match="PAPER_MARKET_HORIZON_REQUIRED"
                ):
                    await case.financial.refresh_market(case.runtime, deadline_ns=0)
            elif boundary == "runtime":

                class ForeignRuntime:
                    _paper = property(donor)

                with pytest.raises(
                    NativePaperFinancialUnavailableError, match="PAPER_MARKET_BOUND_CALLER_REQUIRED"
                ):
                    await case.financial.refresh_market(
                        cast("NativePaperRuntime", ForeignRuntime()), deadline_ns=_deadline(actual)
                    )
            elif boundary in {
                "holder_binding",
                "holder_property",
                "pending_binding",
                "pending_property",
            }:
                with monkeypatch.context() as patch:
                    if boundary.endswith("_binding"):
                        name = (
                            "_MarketPending"
                            if boundary.startswith("pending_")
                            else "_MarketOperation"
                        )
                        patch.setattr(defining_source, name, donor)
                    else:
                        patch.setattr(original, "binding", property(donor))
                    with pytest.raises(
                        NativePaperFinancialUnavailableError,
                        match="PAPER_ECONOMIC_ORIGINAL_HOLDER_REQUIRED",
                    ):
                        await case.financial.refresh_market(
                            case.runtime, deadline_ns=_deadline(actual)
                        )
            elif boundary == "foreign":

                class Foreign:
                    source = property(donor)

                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match="PAPER_MARKET_ISSUED_OPERATION_REQUIRED",
                ):
                    defining_source._market_issued(case.financial, case.paper, Foreign())
            else:
                foreign = object.__new__(original)
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match="PAPER_MARKET_OPERATION_ORIGIN_CHANGED",
                ):
                    defining_source._market_issued(case.financial, case.paper, foreign)
            assert calls == 0
            assert venue._saved is before
            healthy = await case.financial.refresh_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            assert healthy.transition.operation == "MARKET"

    asyncio.run(scenario())


@contextmanager
def _change_current_digest(actual: system_cases._ActualSettingChain) -> Iterator[None]:
    source = actual.original.active.case.financial
    repository = actual.original.active.case.owner
    before = repository._digest
    original = defining_source._market_current
    code = original.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    changed = False

    def entered(actual_code: CodeType, offset: int) -> None:
        nonlocal changed
        del offset
        if actual_code is code and not changed:
            _origin, binding = defining_source._economic_bound(source)
            assert binding.economic is not None
            assert binding.economic.operations
            repository._digest = "0" * 64
            changed = True

    sys.monitoring.use_tool_id(tool, "actual-market-current-digest-refusal")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield
        assert changed
    finally:
        repository._digest = before
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert defining_source._market_current is original


def test_actual_market_changed_current_digest_refuses_before_full_then_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            saved = venue._saved
            events = await actor_cases._actual_paper_risk_events(actual.original.active)
            with (
                _change_current_digest(actual),
                pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match="PAPER_MARKET_PREEFFECT_CURRENTNESS_LOST",
                ),
            ):
                await case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
            assert venue._saved is saved
            assert await actor_cases._actual_paper_risk_events(actual.original.active) == events
            assert not venue._lock.locked()
            healthy = await case.financial.refresh_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            assert healthy.transition.operation == "MARKET"

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "boundary", ["constructor_alias", "clock_getter", "require_alias", "completion"]
)
def test_cold_defining_clock_donation_refuses_before_constructor_or_getter(
    boundary: str,
) -> None:
    script = r"""
import sys
import threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from trader.adapters.paper import state
original_kind = state.PaperOperationClock
original_getter = vars(original_kind)["now_utc_ns"]
original_require = state._require_native_paper_operation_clock
original_completion = state._NATIVE_PAPER_OPERATION_CLOCK_COMPLETION
calls = 0
def donor(*args, **kwargs):
    global calls
    calls += 1
    raise AssertionError("clock donor executed")
boundary = sys.argv[2]
if boundary == "constructor_alias":
    state.PaperOperationClock = donor
elif boundary == "clock_getter":
    original_kind.now_utc_ns = property(donor)
elif boundary == "require_alias":
    state._require_native_paper_operation_clock = donor
else:
    class Foreign:
        values = property(donor)
    state._NATIVE_PAPER_OPERATION_CLOCK_COMPLETION = Foreign()
from trader.sys.service import paper_financial_source as source
expected = {
    "constructor_alias": "PAPER_MARKET_ORIGINAL_CLOCK_DEFINITION_REQUIRED",
    "clock_getter": "PAPER_MARKET_ORIGINAL_CLOCK_DEFINITION_REQUIRED",
    "require_alias": "PAPER_MARKET_CLOCK_DEFINITION_REQUIRED",
    "completion": "PAPER_MARKET_UNISSUED_CLOCK_DEFINITION",
}[boundary]
try:
    source._market_clock_definition()
except ValueError as error:
    assert str(error) == expected, type(error).__name__
else:
    raise AssertionError("donated clock definition accepted")
assert calls == 0
state.PaperOperationClock = original_kind
original_kind.now_utc_ns = original_getter
state._require_native_paper_operation_clock = original_require
state._NATIVE_PAPER_OPERATION_CLOCK_COMPLETION = original_completion
source.PaperOperationClock = original_kind
assert source._market_clock_definition() is original_kind
clock = original_kind(123, 456)
assert clock.now_utc_ns() == 123 and clock.monotonic_ns() == 456
assert calls == 0
"""
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            script,
            str(Path(__file__).resolve().parents[3] / "src"),
            boundary,
        ],
        cwd=Path.cwd(),
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stderr


@contextmanager
def _pause_original_market_read() -> Iterator[tuple[threading.Event, threading.Event]]:
    original = PaperRepository._capture_native_work
    code = original.__code__
    entered, release = threading.Event(), threading.Event()
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]

    def started(actual: CodeType, offset: int) -> None:
        del offset
        if actual is code and not entered.is_set():
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    sys.monitoring.use_tool_id(tool, "actual-market-initial-read-observer-loss")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield entered, release
    finally:
        release.set()
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert PaperRepository._capture_native_work is original


def test_actual_market_initial_read_observer_loss_retains_read_work_until_barrier(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with _actual_primary(initial_inputs, monkeypatch) as actual:
            case, venue = actual.original.active.case, actual.original.plans._owned().venue
            before = venue._saved
            with _pause_original_market_read() as (entered, release):
                observer = asyncio.create_task(
                    case.financial.refresh_market(case.runtime, deadline_ns=_deadline(actual))
                )
                try:
                    if not await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await observer
                        pytest.fail("actual original MARKET READ was not reached")
                    assert case.owner._works
                    observer.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await observer
                    _origin, binding = defining_source._economic_bound(case.financial)
                    assert binding.economic is not None
                    assert binding.economic.market_pending
                    assert not binding.economic.operations
                    assert case.owner._works
                    assert not case.owner._closed
                    assert venue._saved is before
                finally:
                    release.set()
                    if not observer.done():
                        observer.cancel()
                    await asyncio.gather(observer, return_exceptions=True)
            await case.financial.quiesce_economic()
            assert not case.owner._closed
            assert not case.owner._works
            assert venue._saved is before
            assert not venue._lock.locked()
            healthy = await case.financial.refresh_market(
                case.runtime, deadline_ns=_deadline(actual)
            )
            assert healthy.transition.operation == "MARKET"

    asyncio.run(scenario())


def test_actual_positive_rtt_market_call_cost_diagnostic(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The original scenario with explicit inclusive call timing, never acceptance."""
    try:
        with monkeypatch.context() as mode:
            mode.setitem(globals(), "_CALL_ONLY_COST_PROBE", value=True)
            test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt(
                initial_inputs, monkeypatch
            )
    finally:
        assert _CALL_ONLY_COST_PROBE is False


def test_actual_positive_rtt_market_copy_contributor_diagnostic(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same original scenario; bounded type/caller costs are diagnostic DATA only."""
    try:
        with monkeypatch.context() as mode:
            mode.setitem(globals(), "_CALL_ONLY_COST_PROBE", value=True)
            mode.setattr(actor_cases, "_COPY_CONTRIBUTOR_PROBE", True)
            test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt(
                initial_inputs, monkeypatch
            )
    finally:
        assert _CALL_ONLY_COST_PROBE is False
        assert actor_cases._COPY_CONTRIBUTOR_PROBE is False


def test_actual_positive_rtt_market_stack_location_diagnostic(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Bounded Python stack locations around the unchanged cost-OFF original case."""
    stop = threading.Event()
    output = tmp_path / "paper-stack-locations.txt"
    errors: list[str] = []
    snapshots: list[int] = []
    byte_bound, snapshot_bound = 131_072, 24

    def sample() -> None:
        try:
            # This thread alone owns the descriptor, including exceptional exit.
            with output.open("wb") as stream:
                for ordinal in range(1, snapshot_bound + 1):
                    if stop.wait(2.0):
                        break
                    stream.write(f"PAPER-STACK-SNAPSHOT {ordinal}\n".encode("ascii"))
                    stream.flush()
                    faulthandler.dump_traceback(file=stream, all_threads=True)
                    stream.flush()
                    snapshots.append(ordinal)
                    if stream.tell() > byte_bound:
                        break
        except Exception as error:  # noqa: BLE001 - observer cannot replace original failure
            errors.append(type(error).__name__)

    worker = threading.Thread(target=sample, name="paper-stack-observer", daemon=True)
    try:
        worker.start()
    except RuntimeError as error:
        errors.append(type(error).__name__)
    try:
        assert _CALL_ONLY_COST_PROBE is False
        assert actor_cases._COPY_CONTRIBUTOR_PROBE is False
        test_actual_positive_rtt_market_full_fills_once_and_retains_original_oms_debt(
            initial_inputs, monkeypatch
        )
    finally:
        stop.set()
        if worker.ident is not None:
            worker.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        original_error = sys.exception()
        try:
            if worker.is_alive():
                sys.stdout.write("PAPER-STACK-UNKNOWN retirement_unconfirmed\n")
            elif errors:
                sys.stdout.write(f"PAPER-STACK-UNKNOWN observer_error {tuple(errors)!r}\n")
            else:
                with output.open("rb") as stream:
                    payload = stream.read(byte_bound + 1)
                overflow = len(payload) > byte_bound or len(snapshots) == snapshot_bound
                sys.stdout.write(
                    f"PAPER-STACK-BEGIN {len(snapshots)} overflow_UNKNOWN {overflow}\n"
                    + payload[:byte_bound].decode("utf-8", errors="replace")
                    + "\nPAPER-STACK-END\n"
                )
        except Exception as error:
            if original_error is None:
                raise
            with suppress(Exception):
                sys.stdout.write(f"PAPER-STACK-UNKNOWN output_error {type(error).__name__}\n")
