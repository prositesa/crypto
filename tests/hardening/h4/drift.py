"""P5 H4 drift rig: the real Recon judging an adversary's view of the venue.

Owner document: .cache/p5-design/PLAN.md task H4 (reconciliation drift adversary), section 7
(7.2 loops, 7.3 algorithm, 7.5 drift table D1-D16, N11-N13) and P5 AMENDMENT 5 ("H4 adds sbox
view differences and the GUARD_BACKSTOP adoption of gps, gfl and gfd orders"). Written by a
non-author of Recon.

Composition (SIMULATION book only: no LIVE authority, no network, no sleep, one virtual clock):

* the venue is the E12/E13 SimExchange pair: a filled, protected long on USD-M BTCUSDT and an
  empty COIN-M segment. Its request log is the oracle of every write anything sent;
* Recon is the REAL ``trader.recon.recon.Recon`` (or an executed copy of its source text with
  one mutation), its repairs the REAL ``RepairExecutor`` over the REAL ExecEngine system path
  and E12 ProtectionDesk (or a mutant of ``trader.recon.repairs``);
* ``DriftReads`` stands between Recon and each segment's SimExchange: the adversary's view of
  the venue. It renames real rows (a real close shown as a foreign web close, a liquidation,
  an ADL, a delivery settlement or a guard-minted gfl/gfd; a real stop shown as a gps
  backstop), adds rows, edits settings and modes, and fails any read with any outcome class.
  Every read is recorded;
* ``DriftLocal`` is the OMS/journal side (``LocalStateSource``): the e13 ``RigLocal`` adoption
  rules plus belief divergences (a fill the OMS missed, a journal row lost before commit, the
  StopFacts sbox pins for its gps stops, the TradFi session facts);
* ``SboxView`` is sbox's write.status of guard-minted client ids (SENT, NEVER_SENT, UNKNOWN, or
  a port that raises).
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import ModuleType
from typing import TYPE_CHECKING, Final, cast

from tests.unit.execution.e12_support import KEYS, TRADE_ID, E12Rig, filled_rig
from tests.unit.recon.e13_support import (
    Bindings,
    Corrected,
    Permissions,
    Rate,
    Reports,
    RigLocal,
    Stream,
    Terms,
    Voids,
    coin_venue,
)
from tests.unit.sim import order as sim_order
from tests.unit.sim import profile
from trader.adapters.sim.exchange import SimExchange
from trader.execution.protection import CloseRole, close_request
from trader.recon import recon as real_recon
from trader.recon import repairs as real_repairs
from trader.recon.account import ReconAccountReader
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import TimeInForce
from trader_domain.exec_machine import OrderState
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    classify_client_id,
    client_id,
)
from trader_domain.outcomes import (
    ClassifiedOutcome,
    TransportPhase,
    classify_read_outcome,
)
from trader_domain.recon_model import (
    ClientBinding,
    ContractFact,
    Quarantine,
    QuarantineState,
    ReadSet,
    ReconKind,
    ReconLocalState,
    ReconVerdicts,
    RepairKind,
    StopFact,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    OrderRequest,
    VenueAlgo,
    VenueFill,
    VenueOrder,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    from trader.recon.recon import Recon, ReconPass
    from trader.recon.repairs import RepairExecutor
    from trader_domain.venue_ports import VenueReads

D = Decimal
NS: Final = 1_000_000_000
BOOT: Final = "boot-h4-1"
COIN_KEY: Final = InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP")
ETH_KEY: Final = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")

READS: Final = frozenset(
    {
        "order_by_client_id",
        "algo_by_client_id",
        "working_orders",
        "working_algos",
        "positions",
        "balances",
        "fills_since",
        "orders_since",
        "algos_since",
        "liquidations_since",
        "income_window",
        "symbol_config",
        "account_config",
        "position_mode",
        "asset_mode",
        "trading_status",
        "brackets",
        "commission",
    }
)
"""Every VenueReads verb: the only calls Recon may make on a segment port."""

FULL_PASS_READS: Final = (
    "working_orders",
    "working_algos",
    "positions",
    "fills_since",
    "orders_since",
    "algos_since",
    "liquidations_since",
    "balances",
    "symbol_config",
    "income_window",
    "position_mode",
    "asset_mode",
    "trading_status",
)
"""The reads every FULL run of the rig makes on each segment it holds an instrument on."""

WRITES: Final = frozenset(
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
SETTINGS_WRITES: Final = frozenset({"set_leverage", "set_margin_type"})
REDUCING_ROLES: Final = frozenset(
    {
        ClientIdRole.RED,
        ClientIdRole.CLS,
        ClientIdRole.EMG,
        ClientIdRole.BKP,
        ClientIdRole.BRC,
        ClientIdRole.LQR,
        ClientIdRole.XSC,
        ClientIdRole.KFL,
    }
)
"""The client-id roles of an order that reduces or closes a position (a flatten, in H4)."""

FAILURES: Final = {
    "RETRYABLE_503": classify_read_outcome(http_status=503, message="Service Unavailable."),
    "INDETERMINATE_5XX": classify_read_outcome(
        http_status=503, exchange_code=-1000, message="Unknown error"
    ),
    "CONNECT_NOT_SENT": classify_read_outcome(fault_phase=TransportPhase.CONNECT),
    "RATE_LIMITED_429": classify_read_outcome(http_status=429, exchange_code=-1003),
    "CLOCK_1021": classify_read_outcome(http_status=400, exchange_code=-1021),
}
"""One read outcome of every non-ban class that carries no data (BX-ERR, binance.md 7.2)."""

NOT_FOUND: Final = classify_read_outcome(http_status=400, exchange_code=-2013)


def gps_id(serial: str = "1") -> str:
    """A guard-minted protective stop id (sbox mints it; core's ``client_id`` never can)."""
    return "gpsS00" + serial * 26


def gfl_id(serial: str = "1") -> str:
    """A guard-minted flatten id (sbox's reduce-only whole close)."""
    return "gflS00" + serial * 26


def gfd_id(serial: str = "1") -> str:
    """A guard-minted funding id (sbox's reduce-only funding close)."""
    return "gfdS00" + serial * 26


# --- the adversary's view of one listing segment --------------------------------------------


@dataclass
class Shown:
    """How the view shows a real client id: the id it carries there and its ownership."""

    client_id: str
    ownership: Ownership


class DriftReads:
    """One segment's VenueReads as the adversary shows them to Recon.

    ``rename`` hides a real client id behind another one in every row and every by-id answer
    (a by-id query of the hidden real id answers "does not exist"); ``extra`` adds rows to a
    read (filtered by the instrument the read names); ``edit`` rewrites the rows of a read;
    ``fail`` answers a read with a classified outcome and no data; ``raises`` makes a read
    raise. ``calls`` records (read, client id argument) in order.
    """

    def __init__(self, venue: SimExchange) -> None:
        self.venue = venue
        self.rename: dict[str, Shown] = {}
        self.extra: dict[str, list[object]] = {}
        self.edit: dict[str, Callable[[object], object]] = {}
        self.fail: dict[str, ClassifiedOutcome] = {}
        self.raises: dict[str, BaseException] = {}
        self.hidden: set[str] = set()
        self.calls: list[tuple[str, str | None]] = []
        self.log_at: list[int] = []
        """The venue's write-log length at each call (what had been written before it)."""

    @property
    def scope(self) -> VenueScope:
        return self.venue.scope

    def __getattr__(self, name: str) -> object:
        if name not in READS:
            raise AttributeError(name)
        attribute = cast("Callable[..., Awaitable[object]]", getattr(self.venue, name))

        async def read(*args: object, **kwargs: object) -> object:
            cid = args[1] if len(args) > 1 and isinstance(args[1], str) else None
            self.calls.append((name, cid))
            self.log_at.append(len(self.venue.log))
            if name in self.raises:
                raise self.raises[name]
            failed = self.fail.get(name)
            if failed is not None:
                return VenueResult(failed, None)
            if cid is not None:
                if cid in self.rename or cid in self.hidden:
                    return VenueResult(NOT_FOUND, None)
                real = self._real_id(cid)
                if real is not None:
                    args = (args[0], real, *args[2:])
            result = await attribute(*args, **kwargs)
            return self._shape(name, args, result)

        return read

    def _real_id(self, shown: str) -> str | None:
        return next((real for real, view in self.rename.items() if view.client_id == shown), None)

    def _row(self, row: object) -> object:
        if isinstance(row, VenueOrder | VenueAlgo | VenueFill) and row.client_id in self.rename:
            shown = self.rename[row.client_id]
            return row.model_copy(
                update={"client_id": shown.client_id, "ownership": shown.ownership}
            )
        return row

    def _shape(self, name: str, args: tuple[object, ...], result: object) -> object:
        if not isinstance(result, VenueResult):
            return result
        snapshot = result.snapshot
        if snapshot is None or not result.outcome.data_trustworthy:
            return result
        edit = self.edit.get(name)
        if isinstance(snapshot, tuple):
            rows: list[object] = [
                self._row(row)
                for row in snapshot
                if getattr(row, "client_id", None) not in self.hidden
            ]
            key = args[0] if args and isinstance(args[0], InstrumentKey) else None
            rows.extend(
                row
                for row in self.extra.get(name, ())
                if key is None or getattr(row, "key", None) == key
            )
            if edit is not None:
                rows = [edit(row) for row in rows]
            return VenueResult(result.outcome, tuple(rows))
        shaped = self._row(snapshot)
        return VenueResult(result.outcome, shaped if edit is None else edit(shaped))

    def wrote(self) -> int:
        """The writes this segment's venue logged (never through this port)."""
        return len(self.venue.log)


# --- sbox's write.status view -----------------------------------------------------------------


class SboxView:
    """sbox's write.status of one guard-minted binding (scope, instrument, client id): True
    SENT, False NEVER_SENT, None UNKNOWN (the default: a binding sbox does not know); ``down``
    makes the port raise. ``asked`` records every binding Recon asked about."""

    def __init__(self) -> None:
        self.answers: dict[ClientBinding, bool | None] = {}
        self.asked: list[ClientBinding] = []
        self.down: BaseException | None = None

    def answer(
        self, scope: VenueScope, key: InstrumentKey, client: str, value: bool | None
    ) -> None:
        self.answers[ClientBinding(scope, key, client)] = value

    async def sent(self, binding: ClientBinding) -> bool | None:
        self.asked.append(binding)
        if self.down is not None:
            raise self.down
        return self.answers.get(binding)


# --- the OMS / journal side -------------------------------------------------------------------


@dataclass
class DriftLocal:
    """``LocalStateSource``: the e13 RigLocal OMS, plus what the adversary made it believe."""

    base: RigLocal
    missed_fills: set[str] = field(default_factory=set)
    """Trade ids of own fills the OMS never booked (a dropped stream event)."""
    lost_rows: set[str] = field(default_factory=set)
    """Own client ids whose journal row was lost before commit (D14 durability)."""
    guard_facts: list[StopFact] = field(default_factory=list)
    """The StopFacts of sbox's gps stops (the pinned VALID_STOP fields sbox reports)."""
    contracts: tuple[ContractFact, ...] = ()
    adopted_orders: list[str] = field(default_factory=list)
    """Native ids of the orders an ADOPT_ORDER proposal handed to the OMS."""
    adoptions: list[ReconVerdicts] = field(default_factory=list)

    def local_state(self) -> ReconLocalState:
        state = self.base.local_state()
        lost = self.lost_rows
        return replace(
            state,
            orders=tuple(o for o in state.orders if o.client_id not in lost),
            algos=tuple(a for a in state.algos if a.request.client_id not in lost),
            journal_clients=frozenset(b for b in state.journal_clients if b.client_id not in lost),
            fill_ids=frozenset(
                (key, trade) for key, trade in state.fill_ids if trade not in self.missed_fills
            ),
            stop_facts=(
                *(f for f in state.stop_facts if f.identifier not in self._lost_algo_ids()),
                *self.guard_facts,
            ),
            contracts=self.contracts,
        )

    def _lost_algo_ids(self) -> frozenset[str]:
        return frozenset(
            a.algo_id
            for a in self.base.local_state().algos
            if a.request.client_id in self.lost_rows and a.algo_id is not None
        )

    def adopt(self, verdicts: ReconVerdicts, read: ReadSet) -> None:
        """The OMS adopts the exchange: RigLocal's rules, the userTrades fills of an adopted
        position, and the order an ADOPT_ORDER names (its journal row is rebuilt)."""
        self.adoptions.append(verdicts)
        self.base.adopt(verdicts, read)
        adopted = {a.key for a in verdicts.actions if a.kind is RepairKind.ADOPT_TRADE}
        if adopted:
            self.missed_fills.clear()
            if self.base.key in adopted:
                # a late fill of the entry judged ABSENT: the OMS binds the trade to it again
                self.base.absent_entry = False
        balances = {
            (a.scope.segment, a.target_id)
            for a in verdicts.actions
            if a.kind is RepairKind.ADOPT_BALANCE
        }
        if balances:
            self._adopt_balances(balances, read)
        for action in verdicts.actions:
            if action.kind is RepairKind.ADOPT_ORDER and action.target_id is not None:
                self.adopted_orders.append(action.target_id)
                for packet in read.segments:
                    for captured in (packet.orders, packet.algos):
                        rows = None if captured is None else captured.result.snapshot
                        for row in rows or ():
                            native = row.order_id if isinstance(row, VenueOrder) else row.algo_id
                            if native == action.target_id and row.client_id in self.lost_rows:
                                self.lost_rows.discard(row.client_id)

    def _adopt_balances(
        self, balances: set[tuple[ContractVenue, str | None]], read: ReadSet
    ) -> None:
        """ADOPT_BALANCE: the P4 day ledger books the explained flow, so the expected pool is
        the balance the read showed."""
        pools = []
        for pool in self.base.expected_pools:
            if (pool.venue, pool.asset) not in balances:
                pools.append(pool)
                continue
            packet = next(p for p in read.segments if p.scope.segment is pool.venue)
            rows = None if packet.balances is None else packet.balances.result.snapshot
            row = next(r for r in rows or () if r.asset == pool.asset)
            pools.append(
                pool.model_copy(
                    update={
                        "wallet_balance": row.wallet_balance,
                        "margin_balance": row.wallet_balance,
                        "available_balance": row.wallet_balance,
                    }
                )
            )
        self.base.expected_pools = tuple(pools)

    def update_quarantines(self, quarantines: tuple["Quarantine", ...]) -> None:
        """Q04: a late order adopted by its client id is the trade's entry again."""
        self.base.update_quarantines(quarantines)
        entry = self.base.rig.binding.trade.entry_client_id
        if any(
            q.state is QuarantineState.ADOPTED and q.binding.client_id == entry
            for q in quarantines
        ):
            self.base.absent_entry = False

    def surviving_intents(self) -> tuple[tuple[object, ...], ...]:
        return self.base.surviving_intents()

    def adopt_algos(self, rows: tuple[VenueAlgo, ...]) -> None:
        self.base.adopt_algos(rows)


# --- the rig ----------------------------------------------------------------------------------


@dataclass
class DriftRig:
    rig: E12Rig
    coin: SimExchange
    reads: dict[ContractVenue, DriftReads]
    local: DriftLocal
    recon: "Recon"
    executor: "RepairExecutor"
    corrected: Corrected
    streams: dict[ContractVenue, Stream]
    rate: Rate
    reports: Reports
    perms: Permissions
    sbox: SboxView
    voids: Voids
    passes: list["ReconPass"] = field(default_factory=list)
    notes: dict[str, str] = field(default_factory=dict)

    @property
    def clock(self) -> ManualClock:
        return self.rig.clock

    @property
    def venue(self) -> SimExchange:
        return self.rig.venue

    @property
    def key(self) -> InstrumentKey:
        return self.rig.binding.trade.key

    @property
    def scope(self) -> VenueScope:
        return self.rig.binding.trade.scope

    @property
    def usd(self) -> DriftReads:
        return self.reads[ContractVenue.USD_M]

    @property
    def coin_reads(self) -> DriftReads:
        return self.reads[ContractVenue.COIN_M]

    def advance_s(self, seconds: float) -> None:
        self.rig.advance_ms(int(seconds * 1000))

    def full(self, trigger: str = "H4", *, boot: bool = False) -> "ReconPass | None":
        result = asyncio.run(self.recon.full(trigger, boot=boot))
        if result is not None:
            self._settled(result)
        return result

    def _settled(self, result: "ReconPass") -> None:
        """The engine's OMS port books the executor's own settled cancels (an algo leaves the
        open store and is archived; an order becomes CANCELED), as the ExecEngine does."""
        self.passes.append(result)
        for outcome in result.repairs:
            if outcome.kind is not RepairKind.CANCEL_BY_ID or outcome.target is None:
                continue
            if outcome.result.value != "DONE":  # by value: a mutant executor has its own enum
                continue
            self.local.base.archived_algos.add(outcome.target)
            self.local.base.extra_orders = [
                replace(order, state=OrderState.CANCELED)
                if order.client_id == outcome.target
                else order
                for order in self.local.base.extra_orders
            ]

    def must_full(self, trigger: str = "H4", *, boot: bool = False) -> "ReconPass":
        result = self.full(trigger, boot=boot)
        assert result is not None, self.recon.incidents
        return result

    def quick(self, keys: Iterable[InstrumentKey], trigger: str = "H4") -> "ReconPass | None":
        result = asyncio.run(self.recon.quick(frozenset(keys), trigger))
        if result is not None:
            self._settled(result)
        return result

    def tick(self) -> tuple["ReconPass", ...]:
        results = asyncio.run(self.recon.tick())
        for result in results:
            self._settled(result)
        return results

    def settle(self) -> "ReconPass":
        """The boot FULL run and one more a second later: the stable, consistent start."""
        self.must_full(boot=True)
        self.advance_s(1)
        return self.must_full()

    def log(self) -> list[tuple[str, str | None, bool]]:
        """Every write either segment's venue logged: (operation, client id, executed)."""
        return [
            (call.operation, call.client_id, call.executed)
            for venue in (self.venue, self.coin)
            for call in venue.log
        ]

    def stop_cid(self) -> str:
        algos = self.local.base.local_state().algos
        assert len(algos) == 1, algos
        return algos[0].request.client_id

    def stop_algo_id(self) -> str:
        algos = self.local.base.local_state().algos
        assert len(algos) == 1 and algos[0].algo_id is not None, algos
        return algos[0].algo_id

    def position(self, venue: SimExchange | None = None) -> Decimal:
        target = self.venue if venue is None else venue
        key = self.key if venue is None else COIN_KEY
        rows = asyncio.run(target.positions(key, deadline_ns=self.clock.monotonic_ns() + NS))
        assert rows.snapshot is not None
        return sum((row.signed_quantity for row in rows.snapshot), D(0))


type Make = Callable[..., DriftRig]
"""A rig factory: ``h4_rig`` itself, or ``h4_rig`` over a mutant of Recon or its repairs."""


def h4_rig(
    *,
    recon_module: ModuleType = real_recon,
    repairs_module: ModuleType = real_repairs,
    protect: bool = True,
    rebase: bool = False,
    keys: object = None,
) -> DriftRig:
    """A filled SIMULATION long (protected unless ``protect`` is False), its Recon over the
    adversary's reads, the real repair path, and sbox's write.status view."""
    rig = filled_rig()
    if protect:
        asyncio.run(rig.desk.protect(rig.binding, rig.fills))
    coin = coin_venue(rig.clock)
    quantity = sum((f.quantity for f in rig.fills), D(0))
    base = RigLocal(rig, coin, quantity)
    base.believe_venue()
    local = DriftLocal(base)
    corrected = Corrected(rig.clock)
    streams = {ContractVenue.USD_M: Stream(), ContractVenue.COIN_M: Stream()}
    rate = Rate()
    reports = Reports()
    perms = Permissions()
    recon_keys = (
        recon_module.ReconKeys(settle_window_ms=KEYS.settle_window_ms) if keys is None else keys
    )
    account = ReconAccountReader(clock=rig.clock, max_age_ms=recon_keys.account_max_age_ms)
    executor = repairs_module.RepairExecutor(
        clock=rig.clock,
        writer=rig.engine,
        desk=rig.desk,
        bindings=Bindings(rig, rebase=rebase),
        handoff_ms=KEYS.handoff_ms,
    )
    sbox = SboxView()
    voids = Voids()
    reads = {ContractVenue.USD_M: DriftReads(rig.venue), ContractVenue.COIN_M: DriftReads(coin)}
    recon = recon_module.Recon(
        book=RiskBook.SIMULATION,
        venue_id=VenueId.BINANCE,
        reads={segment: cast("VenueReads", port) for segment, port in reads.items()},
        clock=rig.clock,
        corrected=corrected,
        local=local,
        keys=recon_keys,
        boot_id=BOOT,
        repairs=executor,
        reports=reports,
        sent_status=sbox,
        permissions=perms,
        streams=streams,
        rate=rate,
        account=account,
        history_start_ms=rig.clock.now_utc_ns() // NS_PER_MS - 3_600_000,
        live_void=voids,
        terms=Terms(),
    )
    return DriftRig(
        rig, coin, reads, local, recon, executor, corrected, streams, rate, reports, perms, sbox,
        voids,
    )


# --- venue-side moves the adversary makes (straight on SimExchange, never through core) ------


def _token(request: OrderRequest) -> DispatchToken:
    return DispatchToken(request.dispatch_key)


def outside_close(h4: DriftRig, quantity: Decimal, *, serial: str = "W") -> str:
    """A reduce-only MARKET close of our long sent by someone else (no journal row): its real
    client id is a core-shaped one that no surviving intent can derive (N13 never finds it);
    the view decides what it is shown as. Returns the real client id."""
    binding = replace(h4.rig.binding, intent_id="ti_" + serial * 26)
    request = close_request(binding, CloseRole.EMERGENCY, quantity, long=True, attempt=0)
    result = asyncio.run(
        h4.venue.submit_order(
            _token(request), request, deadline_ns=h4.clock.monotonic_ns() + NS
        )
    )
    assert result.outcome.data_trustworthy, result.outcome
    return request.client_id


def outside_entry(
    venue: SimExchange, *, serial: int, price: str | None, quantity: str, inverse: bool = False
) -> OrderRequest:
    """An entry placed straight on the venue (no journal row): LIMIT GTC when priced, else an
    IOC at the touch; the view decides whose it is."""
    tif = TimeInForce.GTC if price is not None else None
    request = sim_order(
        profile(inverse=inverse), serial=serial, quantity=quantity, price=price, tif=tif
    )
    result = asyncio.run(
        venue.submit_order(_token(request), request, deadline_ns=venue.clock.monotonic_ns() + NS)
    )
    assert result.outcome.data_trustworthy, result.outcome
    return request


def outside_stop(h4: DriftRig, trigger: Decimal, *, serial: str = "G") -> tuple[str, str]:
    """A second whole-position stop of the VALID_STOP form placed straight on the venue (no
    journal row): the view decides whose it is (sbox's gps backstop, in H4). Returns its real
    client id and its native algo id."""
    template = h4.local.base.local_state().algos[0].request
    dispatch = DispatchKey("ti_" + serial * 26, DispatchPurpose.PROTECT_STOP, 0, 0)
    cid = client_id(dispatch, ClientIdRole.STP, BookLetter.SIMULATION, ContractVenue.USD_M, 0)
    request = template.model_copy(
        update={"dispatch_key": dispatch, "client_id": cid, "trigger_price": trigger}
    )
    result = asyncio.run(
        h4.venue.submit_algo(
            DispatchToken(dispatch), request, deadline_ns=h4.clock.monotonic_ns() + NS
        )
    )
    assert result.outcome.data_trustworthy, result.outcome
    assert result.snapshot is not None
    return cid, result.snapshot.algo_id


def stop_fact(h4: DriftRig, algo_id: str, trigger: Decimal) -> StopFact:
    """The VALID_STOP fields sbox pins for its gps stop (si-design 4.5: MARK_PRICE, priceProtect
    false, closePosition), as the composition hands them to Recon with the SENT answer."""
    return StopFact(
        scope=h4.scope,
        key=h4.key,
        identifier=algo_id,
        trigger_price=trigger,
        working_type="MARK_PRICE",
        price_protect=False,
        reduce_only=False,
        close_position=True,
    )


def core_shaped_id(serial: str, role: ClientIdRole = ClientIdRole.ENT) -> str:
    """A core-shaped client id of a dispatch core never journaled (an old backup's)."""
    dispatch = DispatchKey("ti_" + serial * 26, DispatchPurpose.PRIMARY, 0, 0)
    return client_id(dispatch, role, BookLetter.SIMULATION, ContractVenue.USD_M, 0)


# --- the oracles --------------------------------------------------------------------------------


def foreign_writes(h4: DriftRig, foreign_ids: Iterable[str]) -> list[tuple[str, str | None, bool]]:
    """Every write that names a foreign or exchange-generated id, or no id at all where a
    client id is required (N11: zero requests carry a foreign id)."""
    named = set(foreign_ids)
    return [
        row
        for row in h4.log()
        if row[1] in named
        or (row[1] is not None and classify_client_id(row[1]) is not Ownership.OWN)
        or (row[1] is None and row[0] not in SETTINGS_WRITES)
    ]


def reducing_writes(rows: Iterable[tuple[str, str | None, bool]]) -> list[tuple[str, str | None]]:
    """Every order that reduces or closes a position (a flatten in H4's sense)."""
    found = []
    for operation, cid, _ in rows:
        if operation != "submit_order" or cid is None:
            continue
        if classify_client_id(cid) is Ownership.OWN and ClientIdRole(cid[:3]) in REDUCING_ROLES:
            found.append((operation, cid))
    return found


def flattening_actions(result: "ReconPass") -> list[RepairKind]:
    return [
        a.kind
        for a in result.verdicts.actions
        if a.kind in {RepairKind.EMERGENCY_CLOSE, RepairKind.REDUCE_EXCESS, RepairKind.LIQ_REDUCE}
    ]


def not_match(result: "ReconPass") -> tuple[tuple[str, str, str, str | None], ...]:
    """Every verdict that is not MATCH as (rule, kind, table row, symbol), sorted."""
    return tuple(
        sorted(
            (v.rule.value, v.kind.value, v.table_row, None if v.key is None else v.key.symbol)
            for v in result.verdicts.verdicts
            if v.kind is not ReconKind.MATCH
        )
    )


def signature(result: "ReconPass") -> tuple[object, ...]:
    """What a pass decided, without its time: verdicts, holds, codes and proposals."""
    verdicts = result.verdicts
    return (
        not_match(result),
        tuple(sorted(k.symbol for k in verdicts.blocked_keys)),
        verdicts.account_entry_hold,
        tuple(sorted(code.value for code in verdicts.ntc)),
        verdicts.halted,
        tuple(sorted((a.kind.value, a.target_id or "") for a in verdicts.actions)),
    )


def own_trade_id() -> str:
    return TRADE_ID


__all__ = (
    "BOOT",
    "COIN_KEY",
    "ETH_KEY",
    "FAILURES",
    "FULL_PASS_READS",
    "WRITES",
    "DriftLocal",
    "DriftReads",
    "DriftRig",
    "SboxView",
    "Shown",
    "core_shaped_id",
    "flattening_actions",
    "foreign_writes",
    "gfd_id",
    "gfl_id",
    "gps_id",
    "h4_rig",
    "not_match",
    "outside_close",
    "outside_entry",
    "reducing_writes",
    "signature",
)
