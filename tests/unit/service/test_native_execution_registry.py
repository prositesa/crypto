"""Native staged registry composition uses the original engine and account owner."""

import asyncio
import importlib
import importlib.util
from pathlib import Path

import pytest

from tests.unit.execution.e12_support import KEYS
from tests.unit.recon.test_recon_fakebinance import _actual_scoped_repair_graph
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_order_records import compose_records
from tests.unit.store.test_order_machine import native_machine_risk
from tests.unit.sys.venues.mv21_support import make_world, stage_spec
from trader.config.keys import RECON_ACCOUNT_MAX_AGE_MS
from trader.execution.guard import Guard
from trader.execution.protection import ProtectionDesk
from trader.sys.service.runtime_inputs import NativeBinanceProjection
from trader.sys.venues.registry import FinalizeFault, stage_registry
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


class _UnknownCorrectedTime:
    def corrected_utc_ns(self) -> None:
        return None


@pytest.mark.parametrize("wrong_desk", [False, True])
def test_actual_staged_registry_finishes_native_engine_with_original_owners(
    tmp_path: Path, wrong_desk: bool
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:

        async def scenario() -> None:
            async with (
                compose_records(settings, risk, evaluate=False) as current,
                _actual_scoped_repair_graph(current, settings) as graph,
            ):
                repairs, children, reads, _calls = graph
                assert len(children) == 1
                clock = risk.runtime.clock
                world = make_world(clock=clock, book=RiskBook.LIVE)
                registry = stage_registry(
                    (stage_spec(world, VenueId.BINANCE),),
                    clock=clock,
                    account_max_age_ms=settings.get(RECON_ACCOUNT_MAX_AGE_MS),
                )
                before = risk.durable.repository.financial_snapshot()
                try:
                    desk = repairs.desk
                    if wrong_desk:
                        desk = ProtectionDesk(
                            clock=clock,
                            writer=children[0]._writer,
                            reads=next(iter(reads.values())),
                            keys=KEYS,
                        )
                    guard = Guard(clock=clock, desk=desk, writer=children[0]._writer, keys=KEYS)
                    module = "trader.sys.service.native_execution_registry"
                    finishers = {}
                    if importlib.util.find_spec(module) is not None:
                        owner = importlib.import_module(module)
                        projection = NativeBinanceProjection(
                            settings, risk.runtime, risk.durable, book=RiskBook.LIVE, reads=reads
                        )
                        finisher = owner.NativeVenueFinisher(
                            settings=settings,
                            store=risk.runtime,
                            financial=risk.durable,
                            machine=current.records._machine,
                            book=RiskBook.LIVE,
                            reads=reads,
                            corrected=_UnknownCorrectedTime(),
                            boot_id=current.records._kernel_boot,
                            repairs=repairs,
                            guard=guard,
                            projection=projection,
                        )
                        finishers = {VenueId.BINANCE: finisher}
                    result = registry.finalize(finishers)
                    if wrong_desk and finishers:
                        assert result.ready == ()
                        assert result.failed[VenueId.BINANCE].fault is FinalizeFault.FINISH_RAISED
                        assert result.failed[VenueId.BINANCE].error == "NativeReconHeldError"
                        assert risk.durable.repository.financial_snapshot() == before
                        return
                    assert result.ready == (VenueId.BINANCE,), result.failed
                    bundle = registry.bundle(VenueId.BINANCE)
                    lane = bundle.lanes[RiskBook.LIVE]
                    assert bundle.guard is guard
                    assert lane._recon._async_local._account is bundle.accounts
                    assert lane._recon._async_local._store is risk.runtime
                    assert lane._recon._async_local._financial is risk.durable
                    assert risk.durable.repository.financial_snapshot() == before
                finally:
                    registry.close()

        asyncio.run(scenario())
