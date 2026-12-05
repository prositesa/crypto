"""One original default PAPER IOC/FULL/reopen path inside the pre-factory observer lifetime.

The existing fixture supplies the actual settings, Store, public peers and native PAPER graph.
Only the original Bootstrap runtime call is delegated with its optional metadata observer.
This control creates no ACK, fill, risk reader, financial source or recovery snapshot.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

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
from trader_domain.clock import NS_PER_MS
from trader_domain.phase13_exit import MAX_COUNT
from trader_domain.phase13_exit_facts import RequestOrigin
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager
    from pathlib import Path

    from trader.admin.ctl.market_wiring import MarketRuntime
    from trader_domain.clock import Clock
    from trader_domain.market_models import StreamHost


def test_original_default_paper_ioc_full_reopens_with_pre_factory_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            peer.serve_rest(rig)
            async with input_cases._offloop_actual_core(tmp_path, rig.clock) as (
                settings,
                store,
                _core,
            ):
                initial = (rig, streams, settings, store)
                exchange = actor_cases._declared_native_exchange(rig.futures.server_time_ms())
                # Reuse the recorder's original count bound; add no fixture history quota.
                spy = TransportSpy(max_requests=MAX_COUNT)
                original_runtime = ProductionExecutionBootstrap.runtime
                deadline = rig.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS

                def observed_runtime(
                    owner: ProductionExecutionBootstrap,
                    clock: Clock,
                    *,
                    coinm_host: StreamHost | None = None,
                ) -> AbstractAsyncContextManager[MarketRuntime]:
                    # The helper still constructs the original Bootstrap and enters the
                    # original runtime. Its original physical factory receives this spy.
                    assert clock is rig.clock is store.clock
                    return original_runtime(
                        owner, clock, coinm_host=coinm_host, transport_spy=spy
                    )

                async def actual_session(original_deadline: int) -> str:
                    assert original_deadline == deadline
                    with full_path._one_listed_contract(rig):
                        async with full_path._default_runtime(initial, patch) as (owner, _public):
                            selector = owner.paper_service_selector()
                            assert selector(owner) is None
                            with full_path._startup_primary_peer(owner, initial, exchange=exchange):
                                runtime = await owner.start_paper()
                                assert runtime is not None
                                service = selector(owner)
                                assert service is not None
                                assert runtime is service.runtime
                                preview = service.preview_inputs
                                assert preview is not None
                                assert service.execution == (True, 0)
                                document = plain_object(on_book(entry_case(), RiskBook.PAPER)[0])
                                document["created_utc_ns"] = rig.clock.now_utc_ns()
                                document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}
                                document["time_in_force"] = "IOC"
                                intent = TradeIntent.model_validate_json(
                                    canonical_bytes(document), strict=True
                                )
                                settings_result = await owner.prepare_paper_settings(
                                    intent, deadline_ns=original_deadline
                                )
                                assert settings_result.verdict is SettingsVerdict.READY
                                assert settings_result.code is None
                                assert settings_result.leverage is not None
                                assert WriteOperation.LEVERAGE in settings_result.writes
                                report = await owner.submit_paper(
                                    intent, deadline_ns=original_deadline
                                )
                                assert report.intent_id == intent.intent_id
                                assert report.code is None
                                assert report.order_state is not None
                                assert report.order_state.value == "ACKED"
                                terminal = await full_path._actual_ioc_terminal(
                                    rig.clock, service, intent, report, original_deadline
                                )
                                # Read the original, once-opened native paper repository.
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
                    # The original helper closes Store and opens the same physical files;
                    # it compares the restored financial history and machine identities.
                    await full_path._restart_same_files(
                        initial, patch, before_close, machine, exchange=exchange
                    )
                    return terminal.client_id

                with monkeypatch.context() as patch:
                    patch.setattr(ProductionExecutionBootstrap, "runtime", observed_runtime)
                    operation = spy.native_operation(
                        RequestOrigin.PAPER,
                        clock=rig.clock,
                        deadline_ns=deadline,
                        operation=actual_session,
                    )
                    # H is passed unchanged. Original run_async/runtime/helper waits
                    # remain responsible for their own cancellation and retirement.
                    client_id = await operation.run()
                assert client_id
                assert operation.result == client_id
                assert operation.error is None
                audit = spy.audit_requests(WRITE_TABLE)
                paper_audit = audit.for_origin(RequestOrigin.PAPER)
                assert audit.observed(RequestOrigin.PAPER)
                assert paper_audit.requests > 0
                assert paper_audit.non_get == 0
                assert paper_audit.non_allowlisted == 0
                assert not audit.observed(RequestOrigin.SHADOW)
                assert not audit.observed(RequestOrigin.CALIBRATION)

    run_async(scenario())
