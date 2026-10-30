"""Shared E13 rig: the real Recon over SimExchange (both Binance segments), the E12 desk and the
real ExecEngine system path.

No LIVE authority, network or exchange truth. The USD-M segment is the E12 rig (a filled
SIMULATION entry, its ExecEngine and its ProtectionDesk); the COIN-M segment is a second
SimExchange on the same virtual clock, so every read packet holds both listing segments of the
venue as recon_model requires. The local side (``RigLocal``) is the journal's view built from
the rig's own records (the entry order, the desk's trade and stop, the journal's client ids);
the venue's request log (``SimExchange.log``) and the executor's log are the oracles.
"""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import cast

from tests.unit.execution.e12_support import KEYS, TRADE_ID, E12Rig, filled_rig
from tests.unit.sim import frame, profile
from tests.unit.venues.test_venue_keys import permissions
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.execution.protection import ProtectionError, TradeBinding
from trader.recon.account import ReconAccountReader
from trader.recon.recon import Recon, ReconKeys, ReconPass
from trader.recon.repairs import RepairExecutor
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import ClientIdRole, Ownership, classify_client_id
from trader_domain.exec_machine import AlgoRecord, OrderRecord, OrderState
from trader_domain.recon_model import (
    ClientBinding,
    IntentExposure,
    Quarantine,
    ReconLocalState,
    ReconVerdicts,
)
from trader_domain.risk_inputs import PoolBalance
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_keys import KeyPermissions
from trader_domain.venue_models import VenueConfig, VenueFill, VenueScope
from trader_domain.venue_ports import VenueReads
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
NS = 1_000_000_000
COIN_KEY = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")


class Corrected:
    """The exchange-corrected clock of the rig: the virtual clock itself (offset zero), or None
    while a test declares the offset unusable."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.usable = True

    def corrected_utc_ns(self) -> int | None:
        return self.clock.now_utc_ns() if self.usable else None


class Permissions:
    def __init__(self) -> None:
        self.value: KeyPermissions | None = permissions(venue=VenueId.BINANCE)

    async def permissions(self) -> KeyPermissions | None:
        return self.value


class Stream:
    """The release half of a stream (E9): epochs and the releases recon made."""

    def __init__(self) -> None:
        self.epoch = 1
        self.released: list[int] = []

    def release(self, epoch: int) -> bool:
        if epoch != self.epoch:
            return False
        self.released.append(epoch)
        return True


class Rate:
    def __init__(self) -> None:
        self.ban = False
        self.throttle = False

    def banned(self) -> bool:
        return self.ban

    def throttled(self) -> bool:
        return self.throttle


class Reports:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, ReconVerdicts]] = []

    def record(self, identity: object, local: object, read: object, verdicts: ReconVerdicts) -> None:
        del local, read
        self.rows.append((identity.report_id, identity.trigger, verdicts))  # type: ignore[attr-defined]


class SentStatus:
    def __init__(self, venue: SimExchange) -> None:
        self.venue = venue
        self.asked: list[str] = []

    async def sent(self, binding: ClientBinding) -> bool | None:
        self.asked.append(binding.client_id)
        status = self.venue.write_status(binding.client_id)
        return {"SENT": True, "NEVER_SENT": False}.get(status.value)


def coin_venue(clock: ManualClock) -> SimExchange:
    p = profile(inverse=True)
    settings = SimSettings(
        scope=p.capabilities.scope,
        profiles=(p,),
        capital=(SimCapital(key=p.key, wallet=D(10), isolated_collateral=D(1), leverage=10),),
        dual_side_position=False,
        multi_assets_margin=False,
        closed_client_id_reusable=False,
    )
    venue = SimExchange(settings, clock, FaultScript(()))
    venue.observe(p.key, frame(now=clock.now_utc_ns(), mark="100"))
    return venue


@dataclass
class RigLocal:
    """The journal's view (``LocalStateSource``) of the rig: the entry order, the desk's trade
    and its stop, the journal's own client ids, the intent's exposure."""

    rig: E12Rig
    coin: SimExchange
    entry_quantity: Decimal
    extra_orders: list[OrderRecord] = field(default_factory=list)
    extra_clients: set[ClientBinding] = field(default_factory=set)
    forget_entry: bool = False
    quarantines: list[Quarantine] = field(default_factory=list)
    expected_pools: tuple[PoolBalance, ...] = ()
    expected_configs: tuple[VenueConfig, ...] = ()
    adopted: list[ReconVerdicts] = field(default_factory=list)
    track_coin: bool = False

    @property
    def scope(self) -> VenueScope:
        return self.rig.binding.trade.scope

    @property
    def key(self) -> InstrumentKey:
        return self.rig.binding.trade.key

    def entry_order(self) -> OrderRecord:
        fills = self.rig.fills
        return OrderRecord(
            scope=self.scope,
            key=self.key,
            family=self.rig.binding.trade.family,
            client_id=self.rig.binding.trade.entry_client_id,
            quantity=self.entry_quantity,
            settle_window_ns=KEYS.settle_window_ms * NS_PER_MS,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.FILLED,
            cumulative_quantity=sum((f.quantity for f in fills), D(0)),
            order_id=fills[0].order_id,
        )

    def _algos(self) -> tuple[AlgoRecord, ...]:
        try:
            cover = self.rig.desk.cover(TRADE_ID)
        except ProtectionError:
            return ()
        return () if cover.algo is None else (cover.algo,)

    def _trade(self) -> tuple[object, ...]:
        try:
            return (self.rig.desk.cover(TRADE_ID).trade,)
        except ProtectionError:
            return (self.rig.binding.trade,)

    def journal_clients(self) -> frozenset[ClientBinding]:
        ids: set[ClientBinding] = set(self.extra_clients)
        for record in self.rig.sink.journal.records.values():
            cid = record.client_id
            if cid is None or classify_client_id(cid) is not Ownership.OWN:
                continue
            if self.forget_entry and cid == self.rig.binding.trade.entry_client_id:
                continue
            ids.add(ClientBinding(record.scope, record.instrument, cid))
        return frozenset(ids)

    def local_state(self) -> ReconLocalState:
        trade = self.rig.binding.trade
        orders = () if self.forget_entry else (self.entry_order(),)
        keys = frozenset({self.key, COIN_KEY} if self.track_coin else {self.key})
        return ReconLocalState(
            book=RiskBook.SIMULATION,
            venue_id=VenueId.BINANCE,
            orders=(*orders, *self.extra_orders),
            algos=self._algos(),
            trades=cast("tuple", self._trade()),
            fill_ids=frozenset((self.key, f.trade_id) for f in self.rig.fills),
            journal_clients=self.journal_clients(),
            tracked_keys=keys,
            held_keys=frozenset({self.key}),
            expected_pools=self.expected_pools,
            expected_configs=self.expected_configs,
            permissions=permissions(venue=VenueId.BINANCE),
            equity=D(100000),
            quarantines=tuple(self.quarantines),
            intent_exposures=()
            if self.forget_entry
            else (
                IntentExposure(
                    intent_id=self.rig.binding.intent_id,
                    scope=self.scope,
                    key=self.key,
                    side=Side.BUY,
                    approved_quantity=self.entry_quantity,
                    client_ids=frozenset({trade.entry_client_id}),
                ),
            ),
        )

    def adopt(self, verdicts: ReconVerdicts) -> None:
        self.adopted.append(verdicts)

    def surviving_intents(
        self,
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]:
        trade = self.rig.binding.trade
        return ((trade.scope, trade.key, trade.family, self.rig.binding.intent_id),)


class Bindings:
    """``TradeBindings`` over the rig: the one own trade, its fills, its entry's intent."""

    def __init__(self, rig: E12Rig) -> None:
        self.rig = rig

    def binding(self, scope: VenueScope, key: InstrumentKey) -> TradeBinding | None:
        trade = self.rig.binding.trade
        return self.rig.binding if (trade.scope, trade.key) == (scope, key) else None

    def fills(self, trade_id: str) -> tuple[VenueFill, ...]:
        return self.rig.fills if trade_id == TRADE_ID else ()

    def entry_intent(self, scope: VenueScope, key: InstrumentKey, client_id: str) -> str | None:
        if client_id == self.rig.binding.trade.entry_client_id:
            return self.rig.binding.intent_id
        return None


@dataclass
class ReconRig:
    rig: E12Rig
    coin: SimExchange
    local: RigLocal
    recon: Recon
    executor: RepairExecutor
    corrected: Corrected
    streams: dict[ContractVenue, Stream]
    rate: Rate
    reports: Reports
    perms: Permissions
    account: ReconAccountReader
    sent: SentStatus

    @property
    def clock(self) -> ManualClock:
        return self.rig.clock

    @property
    def venue(self) -> SimExchange:
        return self.rig.venue

    @property
    def key(self) -> InstrumentKey:
        return self.local.key

    def full(self, trigger: str = "TEST", *, boot: bool = False, execute: bool = True) -> ReconPass:
        result = asyncio.run(self.recon.full(trigger, boot=boot, execute=execute))
        assert result is not None
        return result

    def tick(self) -> tuple[ReconPass, ...]:
        return asyncio.run(self.recon.tick())

    def advance_s(self, seconds: float) -> None:
        self.rig.advance_ms(int(seconds * 1000))

    def requests(self) -> list[tuple[str, str | None]]:
        return [(call.operation, call.client_id) for call in self.venue.log]

    def reads(self) -> int:
        return sum(1 for call in self.venue.log if call.operation not in _WRITES) + sum(
            1 for call in self.coin.log if call.operation not in _WRITES
        )

    def writes(self) -> list[tuple[str, str | None]]:
        return [(c.operation, c.client_id) for c in self.venue.log if c.operation in _WRITES]


_WRITES = frozenset(
    {
        "submit_order",
        "submit_algo",
        "cancel_order",
        "cancel_algo",
        "amend_order",
        "set_leverage",
        "set_margin_type",
    }
)


def recon_rig(
    *,
    protect: bool = True,
    keys: ReconKeys | None = None,
    with_sent_status: bool = False,
) -> ReconRig:
    """A filled SIMULATION entry (protected unless ``protect`` is False) and its Recon."""
    rig = filled_rig()
    if protect:
        asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    coin = coin_venue(rig.clock)
    quantity = sum((f.quantity for f in rig.fills), D(0))
    local = RigLocal(rig, coin, quantity)
    corrected = Corrected(rig.clock)
    streams = {ContractVenue.USD_M: Stream(), ContractVenue.COIN_M: Stream()}
    rate = Rate()
    reports = Reports()
    perms = Permissions()
    recon_keys = keys or ReconKeys(settle_window_ms=KEYS.settle_window_ms)
    account = ReconAccountReader(clock=rig.clock, max_age_ms=recon_keys.account_max_age_ms)
    executor = RepairExecutor(
        clock=rig.clock,
        writer=rig.engine,
        desk=rig.desk,
        bindings=Bindings(rig),
        handoff_ms=KEYS.handoff_ms,
    )
    sent = SentStatus(rig.venue)
    recon = Recon(
        book=RiskBook.SIMULATION,
        venue_id=VenueId.BINANCE,
        reads={
            ContractVenue.USD_M: cast("VenueReads", rig.venue),
            ContractVenue.COIN_M: cast("VenueReads", coin),
        },
        clock=rig.clock,
        corrected=corrected,
        local=local,
        keys=recon_keys,
        boot_id="boot-recon-1",
        repairs=executor,
        reports=reports,
        sent_status=sent if with_sent_status else None,
        permissions=perms,
        streams=streams,
        rate=rate,
        account=account,
        history_start_ms=rig.clock.now_utc_ns() // NS_PER_MS - 3_600_000,
    )
    return ReconRig(
        rig, coin, local, recon, executor, corrected, streams, rate, reports, perms, account, sent
    )


def entry_role(cid: str) -> bool:
    return ClientIdRole(cid[:3]) in {ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL}


def not_match(result: ReconPass) -> list[tuple[str, str, str, str | None]]:
    """Every verdict that is not MATCH, as (rule, kind, row, symbol): the debugging view."""
    return [
        (v.rule.value, v.kind.value, v.table_row, None if v.key is None else v.key.symbol)
        for v in result.verdicts.verdicts
        if v.kind.value != "MATCH"
    ]


def replace_keys(keys: ReconKeys, **changes: object) -> ReconKeys:
    return replace(keys, **changes)  # type: ignore[arg-type]
