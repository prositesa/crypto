"""Original default PAPER IOC/FULL/reopen under the pre-factory observation lifetime.

Helpers split the original assertions and calls. They supply no ACK, fill, risk source,
recovery snapshot, extra clock or replacement horizon.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service import test_default_paper_full_path as full_path
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.paper.transport_spy import TransportSpy
from trader.execution.settings_writes import SettingsVerdict
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, SystemClock
from trader_domain.phase13_exit import MAX_COUNT
from trader_domain.phase13_exit_facts import RequestOrigin
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractAsyncContextManager
    from pathlib import Path

    import pytest

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from tests.unit.service.test_native_paper_order_records import _DeclaredNativeExchange
    from trader.adapters.paper.transport_spy import NativeSpyOperation
    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader.execution.engine import ExecutionReport
    from trader.risk.native_paper import NativePaperMachineSnapshot
    from trader.store.repos.paper import _NativeFlatHistory
    from trader.sys.service.paper_service import NativePaperService
    from trader_domain.clock import Clock
    from trader_domain.market_models import StreamHost


@dataclass(frozen=True)
class _SavedIoc:
    history: _NativeFlatHistory
    machine: NativePaperMachineSnapshot
    client_id: str


@dataclass(frozen=True)
class _PositiveNativeCase:
    initial: InitialInputs
    clock: SystemClock
    exchange: _DeclaredNativeExchange
    spy: TransportSpy
    deadline: int
    patch: pytest.MonkeyPatch

    def install_observation(self) -> None:
        rig, _streams, _settings, store = self.initial
        original_runtime = ProductionExecutionBootstrap.runtime

        def observed_runtime(
            owner: ProductionExecutionBootstrap,
            clock: Clock,
            *,
            coinm_host: StreamHost | None = None,
        ) -> AbstractAsyncContextManager[MarketRuntime]:
            assert clock is rig.clock is store.clock
            return original_runtime(
                owner, clock, coinm_host=coinm_host, transport_spy=self.spy
            )

        self.patch.setattr(ProductionExecutionBootstrap, "runtime", observed_runtime)

    def original_intent(self) -> TradeIntent:
        rig = self.initial[0]
        document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
        document["created_utc_ns"] = rig.clock.now_utc_ns()
        document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}
        document["time_in_force"] = "IOC"
        return TradeIntent.model_validate_json(canonical_bytes(document), strict=True)

    async def prepare_and_submit(
        self, owner: ProductionExecutionBootstrap, intent: TradeIntent, original_deadline: int
    ) -> ExecutionReport:
        settings_result = await owner.prepare_paper_settings(
            intent, deadline_ns=original_deadline
        )
        assert settings_result.verdict is SettingsVerdict.READY
        assert settings_result.code is None
        assert settings_result.leverage is not None
        assert WriteOperation.LEVERAGE in settings_result.writes
        report = await owner.submit_paper(intent, deadline_ns=original_deadline)
        assert report.intent_id == intent.intent_id
        assert report.code is None
        assert report.order_state is not None
        assert report.order_state.value == "ACKED"
        return report

    async def enter_and_save(
        self,
        owner: ProductionExecutionBootstrap,
        selector: Callable[[object], NativePaperService | None],
        original_deadline: int,
    ) -> _SavedIoc:
        runtime = await owner.start_paper()
        assert runtime is not None
        service = selector(owner)
        assert service is not None
        assert runtime is service.runtime
        preview = service.preview_inputs
        assert preview is not None
        assert service.execution == (True, 0)
        intent = self.original_intent()
        report = await self.prepare_and_submit(owner, intent, original_deadline)
        terminal = await full_path._actual_ioc_terminal(
            self.clock, service, intent, report, original_deadline
        )
        paper = runtime._paper
        assert paper is not None
        before_close = await paper.native_flat_history()
        assert before_close.financial is not None
        full_path._assert_actual_ioc_terminal_saved(before_close, terminal)
        machine = runtime.require_started_repository().machine_snapshot()
        assert machine.orders
        assert machine.dispatches
        same_preview = service.preview_inputs
        assert same_preview is not None
        assert preview.risk is same_preview.risk
        assert owner.inputs is None
        return _SavedIoc(before_close, machine, terminal.client_id)

    async def actual_session(self, original_deadline: int) -> str:
        assert original_deadline == self.deadline
        rig = self.initial[0]
        with full_path._one_listed_contract(rig):
            async with full_path._default_runtime(self.initial, self.patch) as (owner, _public):
                selector = owner.paper_service_selector()
                assert selector(owner) is None
                with full_path._startup_primary_peer(
                    owner, self.initial, exchange=self.exchange
                ):
                    saved = await self.enter_and_save(owner, selector, original_deadline)
        await full_path._restart_same_files(
            self.initial,
            self.patch,
            saved.history,
            saved.machine,
            exchange=self.exchange,
        )
        return saved.client_id

    async def run(self) -> tuple[NativeSpyOperation[str], str]:
        operation = self.spy.native_operation(
            RequestOrigin.PAPER,
            clock=self.clock,
            deadline_ns=self.deadline,
            operation=self.actual_session,
        )
        # Original run_async/runtime/helper waits keep their own retirement semantics.
        client_id = await operation.run()
        return operation, client_id

    def assert_observation(self, operation: NativeSpyOperation[str], client_id: str) -> None:
        assert client_id
        assert operation.result == client_id
        assert operation.error is None
        audit = self.spy.audit_requests(WRITE_TABLE)
        paper_audit = audit.for_origin(RequestOrigin.PAPER)
        assert audit.observed(RequestOrigin.PAPER)
        assert paper_audit.requests > 0
        assert paper_audit.non_get == 0
        assert paper_audit.non_allowlisted == 0
        assert not audit.observed(RequestOrigin.SHADOW)
        assert not audit.observed(RequestOrigin.CALIBRATION)


async def _positive_scenario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with loopback_rig() as rig, peer.LoopbackStreams() as streams:
        clock = rig.clock
        assert isinstance(clock, SystemClock)
        peer.serve_rest(rig)
        async with input_cases._offloop_actual_core(tmp_path, clock) as (
            settings,
            store,
            _core,
        ):
            initial = (rig, streams, settings, store)
            exchange = actor_cases._declared_native_exchange(rig.futures.server_time_ms())
            spy = TransportSpy(max_requests=MAX_COUNT)
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            with monkeypatch.context() as patch:
                case = _PositiveNativeCase(initial, clock, exchange, spy, deadline, patch)
                case.install_observation()
                operation, client_id = await case.run()
            case.assert_observation(operation, client_id)


def test_original_default_paper_ioc_full_reopens_with_pre_factory_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_async(_positive_scenario(tmp_path, monkeypatch))
