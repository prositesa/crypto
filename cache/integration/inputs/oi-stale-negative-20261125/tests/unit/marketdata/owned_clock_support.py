"""Controlled fake-port facts through ACTUAL owned provider/service/probe/CAS.

This fixture preserves marketdata's virtual REST world and one actual meter.
It is not the native Binance bootstrap proof: no donor API or fake round/report
is introduced, and native construction identities are tested in ctl separately.
"""

from dataclasses import dataclass

from tests.unit.binance_read.scripted import ScriptedTransport
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.adapters.binance.client import ReadClient
from trader.admin.ctl import clock_service as native
from trader.marketdata.restmeter import MeteredRest
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import MemoryRiskRepository, OwnedClockController
from trader_domain.clock import ClockOffsetPolicy, ManualClock
from trader_domain.clock_service import OwnedClockService
from trader_domain.market_ports import MarketRest
from trader_domain.market_quality import RestRttWindow
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import RiskState
from trader_domain.venues import VenueId


@dataclass(frozen=True)
class OwnedTestClock:
    """Actual production graph with explicitly controlled typed REST inputs."""

    repository: MemoryRiskRepository
    owner: OwnedClockController
    service: OwnedClockService
    metered: MeteredRest
    window: RestRttWindow


def owned_test_clock(
    rest: MarketRest,
    clock: ManualClock,
    policy: ClockOffsetPolicy,
    *,
    states: tuple[RiskState, ...] = (),
    ledgers: tuple[ReservationLedger, ...] = (),
) -> OwnedTestClock:
    """Use one real provider/service; FakeRest remains facts, not a fake authority."""
    settings = BinanceReadSettings(
        futures_origin="https://controlled-clock.example.invalid",
        clock_policy=policy,
        sync_clock_on_connect=False,
    )
    provider = native._Provider()
    repository = MemoryRiskRepository(
        states=states,
        ledgers=ledgers,
        clock_config=OwnedClockConfig(
            source=VenueId.BINANCE,
            policy=policy,
            clock=clock,
            time_source=provider,
        ),
    )
    owner = repository.clock_source()
    reader = native._OwnedExchangeTime(owner, clock)
    window = RestRttWindow()
    metered = MeteredRest(rest, clock, window)
    provider.bind(owner, metered)
    transport = ScriptedTransport(clock)
    cell = native._InvalidationCell()
    cell.bind(owner)
    callback = cell.invalidate
    raw = ReadClient(
        settings=settings,
        transport=transport,
        budgets=default_budgets(settings, clock),
        signer=None,
        on_clock_refused=callback,
    )
    service = native._BinanceClockService(
        owner=owner,
        provider=provider,
        reader=reader,
        settings=settings,
        transport=transport,
        client=raw,
        clock_refused=callback,
    )
    return OwnedTestClock(repository, owner, service, metered, window)
