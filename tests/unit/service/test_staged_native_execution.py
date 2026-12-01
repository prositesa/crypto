"""A staged venue must construct its original native engine before finalization."""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.risk.fakes import venue_sources_of
from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data
from tests.unit.sys.venues.mv21_support import make_world, stage_spec
from trader.adapters.base.sbox_client import SignedVenueClient
from trader.config.keys import (
    EXEC_ACCEPTANCE_MARGIN_MS,
    EXEC_GATE_WRITE_TIMEOUT_MS,
    EXEC_RECV_WINDOW_WRITE_MS,
)
from trader.execution.engine import ExecEngine, ExecTiming, acceptance_bounds
from trader.sys.power.boot import read_boot_id
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.oms_runtime import ExecutionInputs
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.runtime_inputs import RuntimeInputs, RuntimeInputsUnavailableError
from trader.sys.service.sbox_channel import NativeImageRegistry
from trader.sys.venues.registry import RegistryPhase, stage_registry
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


def test_actual_staged_registry_builds_engine_but_keeps_entry_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual Store/OMS/Engine; public input fixtures do not create any trading actor."""
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with handoff_rig(directory) as current:
        _publish_data(monkeypatch)

        async def scenario() -> None:
            async with _native_parts(tmp_path / "market", current) as (capabilities, clock):
                bundle, source, hub = capabilities._bundle, capabilities._source, capabilities._hub
                metadata = capabilities._registry
                assert isinstance(metadata.source, NativeImageRegistry)
                settings = metadata.source._settings
                world = make_world(clock=clock, book=RiskBook.LIVE)
                registry = stage_registry(
                    (stage_spec(world, VenueId.BINANCE),),
                    clock=clock,
                )
                account = registry.account_port(VenueId.BINANCE)
                sources = replace(
                    venue_sources_of(current.world.inputs, VenueId.BINANCE), account=account
                )
                inputs = RuntimeInputs(
                    settings,
                    current.runtime,
                    bundle,
                    source,
                    hub,
                    registry_metadata={VenueId.BINANCE: metadata},
                    registry=registry,
                    venues={VenueId.BINANCE: sources},
                )
                scope = capabilities._scope
                boot = read_boot_id()
                gate = SignedVenueClient(clock, profile_source=None, live_lock=None)
                timing = ExecTiming(
                    recv_window_write_ms=settings.get(EXEC_RECV_WINDOW_WRITE_MS),
                    acceptance_margin_ms=settings.get(EXEC_ACCEPTANCE_MARGIN_MS),
                    gate_write_timeout_ms=settings.get(EXEC_GATE_WRITE_TIMEOUT_MS),
                    max_clock_uncertainty_ms=bundle.service.policy.max_uncertainty_ms,
                )
                face = compose_trade_face(
                    scope,
                    clock,
                    gate=gate,
                    registry=metadata,
                    contexts=StoreDispatchContexts(
                        current.runtime.journal, boot_id=boot, bounds=acceptance_bounds(timing)
                    ),
                    governor=registry.parts(VenueId.BINANCE).governor,
                )
                runtime = None
                try:
                    assert registry.phase is RegistryPhase.STAGED
                    before = bundle.repository.financial_snapshot()
                    # Construction runs on the genuine startup worker, as in production.
                    result = await asyncio.to_thread(
                        inputs.execution_inputs, scope=scope, writes=face, capabilities=capabilities
                    )
                    assert type(result) is ExecutionInputs
                    runtime = result.create(settings, current.runtime)
                    await runtime.start()
                    result.bind(runtime)
                    engine = runtime._engine
                    assert type(engine) is ExecEngine
                    assert engine._admission is inputs._admission
                    assert engine._intake is inputs.intake
                    assert sources.account is registry.account_port(VenueId.BINANCE)
                    with pytest.raises(
                        RuntimeInputsUnavailableError,
                        match="NATIVE_CURRENT_ENTRY_STARTUP_UNAVAILABLE",
                    ):
                        inputs.require_entry(current.world.intents[0])
                    assert bundle.repository.financial_snapshot() == before
                finally:
                    if runtime is not None:
                        await runtime.reap()
                        assert runtime.physical_reaped
                    await inputs.quiesce()
                    registry.close()

        asyncio.run(scenario())
