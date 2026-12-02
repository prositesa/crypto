"""Native staged registry composition uses the original engine and account owner."""

import asyncio
import importlib
import importlib.util
import inspect
from pathlib import Path

import pytest

from tests.unit.adapters.binance.test_user_stream import MemoryOpener
from tests.unit.execution.e12_support import KEYS
from tests.unit.recon.e13_support import Permissions, Rate, Terms, Voids
from tests.unit.recon.test_h4_defects import Sbox
from tests.unit.recon.test_recon_fakebinance import _actual_scoped_repair_graph
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_native_venue_stream import ScopedMemoryLink
from tests.unit.service.test_order_records import compose_records
from tests.unit.store.test_order_machine import native_machine_risk
from tests.unit.sys.venues.mv21_support import make_world, stage_spec
from trader.adapters.base.sbox_verbs import StreamHub
from trader.adapters.binance.user_stream import Attribution, BinanceUserStream
from trader.config.keys import RECON_ACCOUNT_MAX_AGE_MS
from trader.execution.engine import ExecEngine
from trader.execution.guard import Guard
from trader.execution.protection import ProtectionDesk
from trader.recon.recon import LinkState
from trader.sys.service.native_listing_attribution import NativeAttributionRecheck
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader.sys.service.recon_runtime import NativeLocalStateSource
from trader.sys.service.runtime_inputs import NativeBinanceProjection
from trader.sys.venues.registry import FinalizeFault, stage_registry
from trader.sys.venues.start import ReconStartLane
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId


class _UnknownCorrectedTime:
    def corrected_utc_ns(self) -> None:
        return None


@pytest.mark.parametrize("wrong_desk", [False, True])
def test_actual_staged_registry_finishes_native_engine_with_original_owners(  # noqa: PLR0915 -- One actual registry and stream lifetime.
    tmp_path: Path, wrong_desk: bool
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:

        async def scenario() -> None:  # noqa: PLR0915 -- Keep the actual owners in one lifecycle.
            async with (
                compose_records(settings, risk, evaluate=False) as current,
                _actual_scoped_repair_graph(current, settings) as graph,
            ):
                repairs, children, reads, _calls = graph
                assert len(children) == 1
                clock = risk.runtime.clock
                assert isinstance(clock, ManualClock)
                world = make_world(clock=clock, book=RiskBook.LIVE)
                registry = stage_registry(
                    (stage_spec(world, VenueId.BINANCE),),
                    clock=clock,
                    account_max_age_ms=settings.get(RECON_ACCOUNT_MAX_AGE_MS),
                )
                before = risk.durable.repository.financial_snapshot()
                engine = children[0]._writer
                assert type(engine) is ExecEngine
                scope = engine._writes.scope
                hub = StreamHub(MemoryOpener(ScopedMemoryLink()), clock)
                stream = BinanceUserStream(scope, hub=hub, clock=clock, attribution=Attribution({}))
                attribution_recheck = NativeAttributionRecheck(
                    {scope.segment: stream}, required=frozenset({scope.segment})
                )
                rate = Rate()
                rate.ban = True
                permissions, terms, live_void, sent_status = Permissions(), Terms(), Voids(), Sbox()
                history_start_ms = 1_700_000_000_000
                stream_failures: list[BaseException] = []
                stream_owner = NativeVenueStreams(
                    {scope: stream}, on_failure=stream_failures.append
                )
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
                        stream_args: dict[str, object] = (
                            {"streams": {scope.segment: stream}}
                            if "streams" in inspect.signature(owner.NativeVenueFinisher).parameters
                            else {}
                        )
                        if "rate" in inspect.signature(owner.NativeVenueFinisher).parameters:
                            stream_args.update(
                                rate=rate,
                                permissions=permissions,
                                terms=terms,
                                live_void=live_void,
                                sent_status=sent_status,
                                history_start_ms=history_start_ms,
                            )
                        stream_args["attribution_recheck"] = attribution_recheck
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
                            **stream_args,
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
                    assert type(lane) is ReconStartLane
                    assert bundle.guard is guard
                    local = lane._recon._async_local
                    assert type(local) is NativeLocalStateSource
                    assert local._account is bundle.accounts
                    assert local._store is risk.runtime
                    assert local._financial is risk.durable
                    stream_owner.bind(scope, lane._recon)
                    assert lane._recon._streams[scope.segment] is stream
                    assert lane._recon._attribution_recheck is attribution_recheck
                    # Static-only attribution is not current listing evidence.
                    assert not attribution_recheck(None)
                    assert stream_failures == []
                    assert lane._recon.state() is LinkState.BANNED
                    assert lane._recon._permissions is permissions
                    assert lane._recon._terms is terms
                    assert lane._recon._live_void is live_void
                    assert lane._recon._sent_status is sent_status
                    assert lane._recon._history_start_ms == history_start_ms
                    assert risk.durable.repository.financial_snapshot() == before
                finally:
                    await stream_owner.close()
                    registry.close()

        asyncio.run(scenario())
