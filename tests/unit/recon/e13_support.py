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
from typing import TYPE_CHECKING, Literal, cast

from tests.unit.execution.e11_support import RowOrders
from tests.unit.execution.e12_support import KEYS, TRADE_ID, E12Rig, filled_rig
from tests.unit.sim import frame, profile
from tests.unit.sim import order as sim_order
from tests.unit.venues.test_venue_keys import permissions
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.execution.protection import ProtectionError, TradeBinding
from trader.recon.account import ReconAccountReader
from trader.recon.recon import Recon, ReconKeys, ReconPass, stop_facts
from trader.recon.repairs import RepairExecutor
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.exec_ids import (
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    classify_client_id,
)
from trader_domain.exec_machine import AlgoRecord, OrderRecord, OrderState, TradeRecord
from trader_domain.outcomes import TransportPhase, classify_read_outcome
from trader_domain.recon_model import (
    ClientBinding,
    IntentExposure,
    Quarantine,
    ReadSet,
    ReconLocalState,
    ReconVerdicts,
    RepairKind,
)
from trader_domain.risk_inputs import BracketTable, PoolBalance
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import EventStamp, StreamState, StreamStateCause
from trader_domain.venue_keys import KeyPermissions
from trader_domain.venue_models import (
    OrderRequest,
    VenueAlgo,
    VenueConfig,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken, VenueReads
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable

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
        self.reads_at_release: list[int] = []
        self.probe: Callable[[], int] | None = None

    def release(self, epoch: int) -> bool:
        if epoch != self.epoch:
            return False
        self.released.append(epoch)
        if self.probe is not None:
            self.reads_at_release.append(self.probe())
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

    def record(
        self, identity: object, local: object, read: object, verdicts: ReconVerdicts
    ) -> None:
        del local, read
        self.rows.append((identity.report_id, identity.trigger, verdicts))  # type: ignore[attr-defined]


class Voids:
    """The authority's durable LiveAuthorization void (journalled there before effect)."""

    def __init__(self) -> None:
        self.calls: list[tuple[VenueId, str, str]] = []

    def void(self, *, venue_id: VenueId, report_id: str, reason: str) -> None:
        self.calls.append((venue_id, report_id, reason))


class Terms:
    """H5-09: the bracket and commission reloads Recon hands on."""

    def __init__(self) -> None:
        self.brackets_seen: list[tuple[BracketTable, bool]] = []
        self.commissions: list[InstrumentKey] = []

    def brackets(self, table: BracketTable, *, continuous: bool) -> None:
        self.brackets_seen.append((table, continuous))

    def commission(self, key: InstrumentKey, config: VenueConfig) -> None:
        del config
        self.commissions.append(key)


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
    absent_entry: bool = False
    entry_settled: bool = False
    """The OMS archives a terminal order once a read matched it (it leaves the recon set)."""
    trade_id: str | None = None
    quarantines: list[Quarantine] = field(default_factory=list)
    expected_pools: tuple[PoolBalance, ...] = ()
    expected_configs: tuple[VenueConfig, ...] = ()
    adopted: list[ReconVerdicts] = field(default_factory=list)
    track_coin: bool = False
    positions: list[VenuePosition] = field(default_factory=list)
    stepped: list[tuple[Quarantine, ...]] = field(default_factory=list)
    saved_algos: tuple[AlgoRecord, ...] = ()
    saved_trade: TradeRecord | None = None
    """The journal's records of the trade and its stop across a restart (the new desk has
    no in-memory cover until recovery protects or verifies the trade)."""
    archived_algos: set[str] = field(default_factory=set)
    extra_held: set[InstrumentKey] = field(default_factory=set)
    exposure_clients: set[str] = field(default_factory=set)
    """Further own entry client ids the dispatch owner bound to the trade's intent."""
    """Own algos the OMS archived after a read found them out of the open store."""
    algo_rows: list[VenueAlgo] = field(default_factory=list)

    @property
    def scope(self) -> VenueScope:
        return self.rig.binding.trade.scope

    @property
    def key(self) -> InstrumentKey:
        return self.rig.binding.trade.key

    def entry_order(self) -> OrderRecord:
        fills = self.rig.fills
        if not fills:
            current = RowOrders(self.rig.sink.journal).order(
                DispatchKey(self.rig.binding.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            )
            assert current is not None
            return current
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
            algos = self.saved_algos
        else:
            algos = () if cover.algo is None else (cover.algo,)
        return tuple(a for a in algos if a.request.client_id not in self.archived_algos)

    def _trade(self) -> tuple[TradeRecord, ...]:
        try:
            trade = self.rig.desk.cover(TRADE_ID).trade
        except ProtectionError:
            trade = self.saved_trade or self.rig.binding.trade
        if self.trade_id is not None:
            trade = replace(trade, trade_id=self.trade_id)
        return (trade,)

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
        orders = (
            ()
            if self.forget_entry or self.absent_entry or self.entry_settled
            else (self.entry_order(),)
        )
        keys = frozenset({self.key, COIN_KEY} if self.track_coin else {self.key})
        return ReconLocalState(
            book=RiskBook.SIMULATION,
            venue_id=VenueId.BINANCE,
            orders=(*orders, *self.extra_orders),
            algos=self._algos(),
            trades=() if self.absent_entry else self._trade(),
            fill_ids=frozenset()
            if self.absent_entry
            else frozenset((self.key, f.trade_id) for f in self.rig.fills),
            journal_clients=self.journal_clients(),
            tracked_keys=keys,
            held_keys=frozenset({self.key, *self.extra_held}),
            positions=tuple(self.positions),
            stop_facts=stop_facts(self._algos()),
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
                    client_ids=frozenset({trade.entry_client_id, *self.exposure_clients}),
                ),
            ),
        )

    def adopt(self, verdicts: ReconVerdicts, read: ReadSet) -> None:
        """The OMS adopts the exchange: positions where an ADOPT_TRADE was proposed."""
        self.adopted.append(verdicts)
        entry = self.rig.binding.trade.entry_client_id
        if any(
            v.client_id == entry and v.table_row == "RC-D01" and v.kind.value == "MATCH"
            for v in verdicts.verdicts
        ):
            self.entry_settled = True
        for update in verdicts.order_updates:
            self.extra_orders = [
                update if order.client_id == update.client_id else order
                for order in self.extra_orders
            ]
        keys = {a.key for a in verdicts.actions if a.kind is RepairKind.ADOPT_TRADE}
        for packet in read.segments:
            rows = packet.positions
            if rows is None or not rows.complete or rows.result.snapshot is None:
                continue
            for row in rows.result.snapshot:
                if row.key in keys:
                    self.positions = [p for p in self.positions if p.key != row.key]
                    if row.signed_quantity:
                        self.positions.append(row)

    def update_quarantines(self, quarantines: tuple[Quarantine, ...]) -> None:
        self.stepped.append(quarantines)
        self.quarantines = list(quarantines)

    def adopt_algos(self, rows: tuple[VenueAlgo, ...]) -> None:
        """The OMS archives an own algo a read found out of the open store."""
        self.algo_rows.extend(rows)
        self.archived_algos.update(row.client_id for row in rows if row.client_id)

    def believe_venue(self) -> None:
        """The journal's belief is the venue's current position (a settled OMS)."""
        rows = asyncio.run(
            self.rig.venue.positions(None, deadline_ns=self.rig.clock.monotonic_ns() + NS)
        )
        assert rows.snapshot is not None
        self.positions = [row for row in rows.snapshot if row.signed_quantity]

    def surviving_intents(
        self,
    ) -> tuple[tuple[VenueScope, InstrumentKey, ContractFamily, str], ...]:
        trade = self.rig.binding.trade
        records = tuple(self.rig.sink.journal.records.values())
        # Native inventory keeps older terminal intent/order history too, not
        # only the fixture's currently selected trade (Source4 read model).
        survivors = {
            (record.scope, record.instrument, record.family, record.key.intent_id)
            for record in records
            if record.key.purpose is DispatchPurpose.PRIMARY
        }
        if any(record.key.intent_id == self.rig.binding.intent_id for record in records):
            survivors.add((trade.scope, trade.key, trade.family, self.rig.binding.intent_id))
        return tuple(
            sorted(survivors, key=lambda item: (item[1].segment.value, item[1].symbol, item[3]))
        )


class Bindings:
    """``TradeBindings`` over the rig: the one own trade, its fills, its entry's intent.

    ``rebase``: the trade is (re)bound in THIS process: its first fill is the moment this
    process observed it (a monotonic reading of another boot means nothing here), so its
    protection deadline runs from adoption (the journal's binding after a restart)."""

    def __init__(self, rig: E12Rig, *, rebase: bool = False) -> None:
        self.rig = rig
        self.rebase = rebase
        self.bound: TradeBinding | None = None

    def binding(self, scope: VenueScope, key: InstrumentKey) -> TradeBinding | None:
        trade = self.rig.binding.trade
        if not any(
            saved.intent_id == self.rig.binding.intent_id for saved in self.rig.sink.journal.records
        ):
            return None
        if (trade.scope, trade.key) != (scope, key):
            return None
        if not self.rebase:
            return self.rig.binding
        if self.bound is None:
            now = self.rig.clock.monotonic_ns()
            rebased = replace(
                trade,
                first_fill_mono_ns=now,
                protection_deadline_mono_ns=now + KEYS.verify_deadline_ms * NS_PER_MS,
            )
            self.bound = replace(self.rig.binding, trade=rebased)
        return self.bound

    def fills(self, trade_id: str) -> tuple[VenueFill, ...]:
        return self.rig.fills if trade_id == TRADE_ID else ()

    def entry_intent(self, scope: VenueScope, key: InstrumentKey, client_id: str) -> str | None:
        trade = self.rig.binding.trade
        if not any(
            saved.intent_id == self.rig.binding.intent_id for saved in self.rig.sink.journal.records
        ):
            return None
        if (scope, key, client_id) == (trade.scope, trade.key, trade.entry_client_id):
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
    voids: Voids
    terms: Terms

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

    def reader(self, segment: ContractVenue = ContractVenue.USD_M) -> "Wrapped":
        reader = self.recon._reads[segment]
        assert isinstance(reader, Wrapped)
        return reader

    def tick(self) -> tuple[ReconPass, ...]:
        return asyncio.run(self.recon.tick())

    def advance_s(self, seconds: float) -> None:
        self.rig.advance_ms(int(seconds * 1000))

    def requests(self) -> list[tuple[str, str | None]]:
        return [(call.operation, call.client_id) for call in self.venue.log]

    def reads(self) -> int:
        """Every read Recon sent to either segment (SimExchange logs only its writes)."""
        return len(self.reader().calls) + len(self.reader(ContractVenue.COIN_M).calls)

    def writes(self) -> list[tuple[str, str | None]]:
        return [(c.operation, c.client_id) for c in self.venue.log if c.operation in _WRITES]


class Wrapped:
    """A venue's reads with scripted read faults (FakeBinance's CONNECT_FAIL, QUERY_LAG,
    FOREIGN_ORDER and STREAM_DUP rows); writes and everything else delegate unchanged."""

    def __init__(self, venue: SimExchange) -> None:
        self.venue = venue
        self.down = False
        self.duplicate_fills = False
        self.extra_orders: list[VenueOrder] = []
        self.hidden: set[str] = set()
        """Client ids the venue's queries do not show yet (the REST query lag)."""
        self.hide_position = False
        self.calls: list[tuple[int, str, str | None]] = []
        """(the venue's write-log length at the call, the read, its client id argument)."""
        self.on_read: Callable[[str, str | None], None] | None = None

    @property
    def scope(self) -> VenueScope:
        return self.venue.scope

    def __getattr__(self, name: str) -> object:
        attribute = getattr(self.venue, name)
        if not callable(attribute):
            return attribute

        async def read(*args: object, **kwargs: object) -> object:
            cid = args[1] if len(args) > 1 and isinstance(args[1], str) else None
            self.calls.append((len(self.venue.log), name, cid))
            if self.on_read is not None:
                self.on_read(name, cid)
            if self.down:
                return VenueResult(classify_read_outcome(fault_phase=TransportPhase.CONNECT), None)
            result = await attribute(*args, **kwargs)
            return self._shape(name, result)

        return read

    def _shape(self, name: str, result: object) -> object:  # noqa: PLR0911
        if not isinstance(result, VenueResult) or result.snapshot is None:
            return result
        snapshot = result.snapshot
        if name == "order_by_client_id":
            if snapshot.client_id in self.hidden:
                return VenueResult(
                    classify_read_outcome(http_status=400, exchange_code=-2013), None
                )
            return result
        if name in {"working_orders", "orders_since"}:
            rows = tuple(r for r in snapshot if r.client_id not in self.hidden)
            if name == "working_orders":
                rows = (*rows, *self.extra_orders)
            return VenueResult(result.outcome, rows)
        if name == "fills_since":
            rows = tuple(r for r in snapshot if r.client_id not in self.hidden)
            if self.duplicate_fills:
                rows = (*rows, *rows)
            return VenueResult(result.outcome, rows)
        if name == "balances":
            # the exchange reports an available balance (SimExchange leaves it unknown)
            rows = tuple(
                row
                if row.available_balance is not None
                else row.model_copy(update={"available_balance": row.wallet_balance})
                for row in snapshot
            )
            return VenueResult(result.outcome, rows)
        if name == "positions":
            # the exchange reports its liquidation estimate at the price tick
            rows = tuple(
                row.model_copy(
                    update={
                        "liquidation_price": None
                        if row.liquidation_price is None
                        else row.liquidation_price.quantize(D("0.01"))
                    }
                )
                for row in snapshot
            )
            if self.hide_position:
                rows = tuple(
                    row.model_copy(update={"signed_quantity": D(0), "entry_price": None})
                    for row in rows
                )
            return VenueResult(result.outcome, rows)
        return result


def foreign_like(row: VenueOrder, *, client_id: str, order_id: str) -> VenueOrder:
    """A FOREIGN order with the shape of ``row`` (a manual web order on the same symbol)."""
    return row.model_copy(
        update={"client_id": client_id, "order_id": order_id, "ownership": Ownership.FOREIGN}
    )


def resting_entry(
    venue: SimExchange, *, serial: int, price: str, quantity: str = "0.010"
) -> OrderRequest:
    """An own resting LIMIT GTC entry placed straight on the venue (no journal row)."""
    request = sim_order(
        profile(), serial=serial, quantity=quantity, price=price, tif=TimeInForce.GTC
    )
    result = asyncio.run(
        venue.submit_order(
            DispatchToken(request.dispatch_key),
            request,
            deadline_ns=venue.clock.monotonic_ns() + NS,
        )
    )
    assert result.outcome.data_trustworthy, result.outcome
    return request


def own_resting(rig: ReconRig, *, serial: int = 9) -> str:
    """Our resting LIMIT entry with its journal row (an order core knows, ACKED)."""
    request = resting_entry(rig.venue, serial=serial, price="80000.00")
    rows = asyncio.run(rig.venue.working_orders(rig.key, deadline_ns=rig.clock.monotonic_ns() + NS))
    assert rows.snapshot is not None
    (native,) = (r for r in rows.snapshot if r.client_id == request.client_id)
    rig.local.extra_clients.add(ClientBinding(rig.venue.scope, rig.key, request.client_id))
    rig.local.extra_orders.append(
        OrderRecord(
            scope=rig.venue.scope,
            key=rig.key,
            family=native.family,
            client_id=request.client_id,
            quantity=request.quantity,
            settle_window_ns=KEYS.settle_window_ms * NS_PER_MS,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.ACKED,
            order_id=native.order_id,
        )
    )
    return request.client_id


def stream_state(scope: VenueScope, clock: ManualClock, *, connected: bool) -> StreamState:
    return StreamState(
        kind="STREAM_STATE",
        stamp=EventStamp(
            scope=scope,
            received_mono_ns=clock.monotonic_ns(),
            received_utc_ns=clock.now_utc_ns(),
            event_time_ms=None,
            transaction_time_ms=None,
        ),
        connected=connected,
        cause=StreamStateCause.OPENED if connected else StreamStateCause.SILENCE,
        fault_reason=None,
        close_info=None,
    )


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


def recon_rig(  # noqa: PLR0913 -- Explicit test DATA choices preserve every old default.
    *,
    protect: bool = True,
    keys: ReconKeys | None = None,
    with_sent_status: bool = False,
    wrap: bool = True,
    restart: bool = False,
    rebase: bool = False,
    closed_client_id_reusable: bool = False,
    entry_seed: Literal["filled", "resting", "flat"] = "filled",
) -> ReconRig:
    """A filled SIMULATION entry (protected unless ``protect`` is False) and its Recon."""
    assert entry_seed == "filled" or not protect
    rig = filled_rig(closed_client_id_reusable=closed_client_id_reusable, entry_seed=entry_seed)
    if protect:
        asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    coin = coin_venue(rig.clock)
    quantity = sum((f.quantity for f in rig.fills), D(0))
    if entry_seed == "resting":
        (primary,) = (
            row
            for key, row in rig.sink.journal.records.items()
            if key.purpose is DispatchPurpose.PRIMARY
        )
        assert primary.quantity is not None
        quantity = primary.quantity
    local = RigLocal(rig, coin, quantity)
    if entry_seed == "flat":
        local.absent_entry = local.forget_entry = True
    if restart:
        # core dies and starts again: a NEW engine and desk over the same journal and venue
        if protect:
            cover = rig.desk.cover(TRADE_ID)
            local.saved_algos = () if cover.algo is None else (cover.algo,)
            local.saved_trade = cover.trade
        rig.restart()
    local.believe_venue()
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
        bindings=Bindings(rig, rebase=rebase or restart),
        handoff_ms=KEYS.handoff_ms,
    )
    sent = SentStatus(rig.venue)
    voids = Voids()
    terms = Terms()
    recon = Recon(
        book=RiskBook.SIMULATION,
        venue_id=VenueId.BINANCE,
        reads={
            ContractVenue.USD_M: cast("VenueReads", Wrapped(rig.venue) if wrap else rig.venue),
            ContractVenue.COIN_M: cast("VenueReads", Wrapped(coin) if wrap else coin),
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
        live_void=voids,
        terms=terms,
    )
    made = ReconRig(
        rig,
        coin,
        local,
        recon,
        executor,
        corrected,
        streams,
        rate,
        reports,
        perms,
        account,
        sent,
        voids,
        terms,
    )
    for stream in streams.values():
        stream.probe = made.reads
    return made


def entry_role(cid: str) -> bool:
    return ClientIdRole(cid[:3]) in {ClientIdRole.ENT, ClientIdRole.ADD, ClientIdRole.RPL}


def not_match(result: ReconPass | None) -> list[tuple[str, str, str, str | None]]:
    """Every verdict that is not MATCH, as (rule, kind, row, symbol): the debugging view."""
    if result is None:
        return []
    return [
        (v.rule.value, v.kind.value, v.table_row, None if v.key is None else v.key.symbol)
        for v in result.verdicts.verdicts
        if v.kind.value != "MATCH"
    ]


def replace_keys(keys: ReconKeys, **changes: object) -> ReconKeys:
    return replace(keys, **changes)  # type: ignore[arg-type]
