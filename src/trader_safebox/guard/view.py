"""The guard view: sbox's own reads, the venue state, and the guard at the gate (SI6).

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Data" item 1: sbox's own signed reads,
    private streams and the responses to its own writes, never core.db or a core number; G3's
    freshness and QR-19's cadence; GV-0 "Stale or UNRESTORED venues in cross-venue sums"; G2 via
    consent/permissions.py; L_g via leverage.py; G18's GUARD lane, Binance at most 240 a minute),
    section 6.D (the Kraken guard inputs: margin view, FX latch, Unified Wallet, the fee sample of
    G6K measured from sbox's own fills), the U20 and V32 field facts (Binance leverage only from
    symbolConfig, never positionRisk v3) and task SI6 ("own reads, with field maps as data",
    the cadence, UNRESTORED per venue after an unclean start, GV-0 snapshots, "Must NOT: read
    core.db or any core number").
Filled in: task SI6 of the SAFE BOX plan.

Parts:
* field maps (data) and the parsers of the position, equity and leverage reads;
* ``ReadSchedule`` (the cadence) and ``GuardLane`` (G18's GUARD lane cap);
* ``FlowBook``: a deposit is held back from E_v until the ledger classifies it as a flow, and a
  classified flow moves the NAV units and E_v^day, never the PnL;
* ``VenueRuntime``: one venue's state; ``GuardRuntime``: every venue, the market view, L_g, G2,
  the canary, the latches and the steps, assembled into ``rules.GuardView`` for ``rules.check``.
  It is the gate's ``Guard``, ``OrderView`` and ``MoveGuard`` (server.py and verbs.py seams).

The request map (``map_request``) turns an allow-listed write into the venue-neutral
``rules.GuardRequest``. A write the map cannot judge is refused VIEW_STALE (race, fail closed; a
code gap recorded for adoption, never blamed on the release). Time is an input everywhere; the
I/O shell sends the reads this module says are due and hands their bodies back.
"""

import json
import threading
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_safebox import venues as allow
from trader_safebox import wire
from trader_safebox.codes import GuardCode, RefusalKind, kind_of
from trader_safebox.consent.permissions import PermissionBook
from trader_safebox.gate.journal import WriteKey
from trader_safebox.gate.server import OrderFacts
from trader_safebox.guard.accounting import ArmingDay, KrakenFlex, PoolBalance
from trader_safebox.guard.canary import CanaryBook
from trader_safebox.guard.cover import (
    Conditional,
    HeldPosition,
    StopExecution,
    StopKind,
    TriggerSource,
)
from trader_safebox.guard.latches import LatchMachine
from trader_safebox.guard.leverage import LeverageBook, LeverageEvent
from trader_safebox.guard.market import MarketBook
from trader_safebox.guard.money import GuardInputError, Side
from trader_safebox.guard.nav import NavLedger
from trader_safebox.guard.rules import (
    GUARD_LANE_MAX,
    WINDOW_MS,
    Action,
    CitedFacts,
    GuardRequest,
    GuardState,
    GuardView,
    Holding,
    Instrument,
    KrakenView,
    ManualSession,
    ModeTarget,
    OrderType,
    OwnOrder,
    Pending,
    Role,
    VenueView,
    Verdict,
    WeightUse,
    check,
    venue_at_risk,
)
from trader_safebox.guard.staleness import (
    NS_PER_MS,
    CorrectedClock,
    MarkAge,
    SignedSince,
    VenueFreshness,
    VenueSnapshot,
    freshness_refusal,
)
from trader_safebox.guard.steps import LadderState
from trader_safebox.wire import (
    CeilingView,
    Family,
    GateEffect,
    MarginMode,
    PermissionState,
    RegisteredAuthority,
    Venue,
    VenueSwitchState,
)

NS_PER_SECOND: Final = 1_000_000_000
EXPOSED_READ_NS: Final = 5 * NS_PER_SECOND
"""With exposure: half of the 10 s equity and position limits, unless the stream is fresh."""
FLAT_READ_NS: Final = 30 * NS_PER_SECOND
PROTECT_READ_NS: Final = 15 * NS_PER_SECOND
LEDGER_READ_NS: Final = 300 * NS_PER_SECOND
LEVERAGE_READ_NS: Final = 600 * NS_PER_SECOND
BRACKETS_READ_NS: Final = 900 * NS_PER_SECOND
STREAM_FRESH_NS: Final = 5 * NS_PER_SECOND
DAY_NS: Final = 86_400 * NS_PER_SECOND
STABLE_POOLS: Final = frozenset({"USDT", "USDC", "USD"})
"""Collateral counted at par in E_v; any other asset is reported, never silently added."""


class ViewError(ValueError):
    """A read that does not decode against its field map (VENUE_SCHEMA_DRIFT)."""


# ---------------------------------------------------------------------------------------------
# Field maps (data)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionFields:
    """Where one venue's position read keeps each field (None: not carried; U20)."""

    rows: tuple[str | int, ...]
    symbol: str
    qty: str
    side: str | None
    sides: Mapping[str, Side]
    entry: str
    liquidation: str | None
    margin: str | None
    leverage: str | None
    margin_mode: str | None
    isolated: str | None


POSITION_FIELDS: Final[Mapping[Venue, PositionFields]] = MappingProxyType(
    {
        # GET /fapi/v3/positionRisk: leverage is NOT a v3 field (V32); symbolConfig carries it.
        Venue.BINANCE: PositionFields(
            rows=(),
            symbol="symbol",
            qty="positionAmt",
            side=None,
            sides=MappingProxyType({}),
            entry="entryPrice",
            liquidation="liquidationPrice",
            margin="isolatedWallet",
            leverage=None,
            margin_mode=None,
            isolated=None,
        ),
        # GET /v5/position/list (margin mode from account info, never tradeMode: V33).
        Venue.BYBIT: PositionFields(
            rows=("result", "list"),
            symbol="symbol",
            qty="size",
            side="side",
            sides=MappingProxyType({"Buy": Side.LONG, "Sell": Side.SHORT}),
            entry="avgPrice",
            liquidation="liqPrice",
            margin="positionIM",
            leverage="leverage",
            margin_mode=None,
            isolated=None,
        ),
        # GET /api/v5/account/positions (net mode: pos is signed).
        Venue.OKX: PositionFields(
            rows=("data",),
            symbol="instId",
            qty="pos",
            side=None,
            sides=MappingProxyType({}),
            entry="avgPx",
            liquidation="liqPx",
            margin="margin",
            leverage="lever",
            margin_mode="mgnMode",
            isolated="isolated",
        ),
        # GET /derivatives/api/v3/openpositions (liquidation from the margin view, 6.D B4).
        Venue.KRAKEN: PositionFields(
            rows=("openPositions",),
            symbol="symbol",
            qty="size",
            side="side",
            sides=MappingProxyType({"long": Side.LONG, "short": Side.SHORT}),
            entry="price",
            liquidation=None,
            margin=None,
            leverage=None,
            margin_mode=None,
            isolated=None,
        ),
    }
)


@dataclass(frozen=True, slots=True, kw_only=True)
class EquityFields:
    """Where one venue's equity read keeps its collateral rows."""

    rows: tuple[str | int, ...]
    asset: str
    wallet: str
    margin: str


EQUITY_FIELDS: Final[Mapping[Venue, EquityFields]] = MappingProxyType(
    {
        Venue.BINANCE: EquityFields(
            rows=("assets",), asset="asset", wallet="walletBalance", margin="marginBalance"
        ),
        Venue.BYBIT: EquityFields(
            rows=("result", "list", 0, "coin"),
            asset="coin",
            wallet="walletBalance",
            margin="equity",
        ),
        Venue.OKX: EquityFields(
            rows=("data", 0, "details"), asset="ccy", wallet="cashBal", margin="eq"
        ),
    }
)
KRAKEN_FLEX_FIELDS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "collateral_value": "collateralValue",
        "margin_equity": "marginEquity",
        "portfolio_value": "portfolioValue",
        "balance_value": "balanceValue",
        "total_unrealized": "totalUnrealized",
        "unrealized_funding": "unrealizedFunding",
    }
)
"""GET /derivatives/api/v3/accounts accounts.flex (6.D: E_kr = min(collateralValue,
marginEquity))."""

LEVERAGE_FIELDS: Final[Mapping[Venue, tuple[tuple[str | int, ...], str, str, str | None]]] = (
    MappingProxyType(
        {
            # GET /fapi/v1/symbolConfig: (rows, symbol, leverage, marginType) (V32).
            Venue.BINANCE: ((), "symbol", "leverage", "marginType"),
            Venue.BYBIT: (("result", "list"), "symbol", "leverage", None),
            Venue.OKX: (("data",), "instId", "lever", "mgnMode"),
            Venue.KRAKEN: (("leveragePreferences",), "symbol", "maxLeverage", None),
        }
    )
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionRead:
    """One open position as sbox's own signed read shows it."""

    symbol: str
    side: Side
    qty: Decimal
    entry: Decimal
    liquidation: Decimal | None
    margin_usd: Decimal
    leverage: int | None
    margin_mode: MarginMode | None


@dataclass(frozen=True, slots=True, kw_only=True)
class EquityRead:
    """The collateral pools (or the Kraken flex record) and any other asset seen."""

    pools: tuple[PoolBalance, ...]
    flex: KrakenFlex | None
    other_assets: frozenset[str]


def _document(body: bytes | str) -> object:
    try:
        return json.loads(body)
    except ValueError as error:
        raise ViewError("a read is not JSON") from error


def _walk(document: object, path: tuple[str | int, ...]) -> object:
    for step in path:
        if isinstance(step, int):
            if not isinstance(document, list) or len(document) <= step:
                raise ViewError("a read misses a row")
            document = document[step]
        else:
            if not isinstance(document, dict) or step not in document:
                raise ViewError("a read misses a field")
            document = document[step]
    return document


def _number(row: Mapping[str, object], name: str | None) -> Decimal | None:
    if name is None:
        return None
    value = row.get(name)
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ViewError(f"{name} is not a number")
    try:
        number = Decimal(str(value))
    except InvalidOperation as error:
        raise ViewError(f"{name} is not a number") from error
    if not number.is_finite():
        raise ViewError(f"{name} is not finite")
    return number


def _required(row: Mapping[str, object], name: str) -> Decimal:
    number = _number(row, name)
    if number is None:
        raise ViewError(f"{name} is missing")
    return number


def _rows(document: object, path: tuple[str | int, ...]) -> list[Mapping[str, object]]:
    rows = _walk(document, path)
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ViewError("a read's rows are not a list of objects")
    return rows


def _side(fields: PositionFields, row: Mapping[str, object], qty: Decimal) -> Side | None:
    if fields.side is None:
        return Side.LONG if qty > 0 else Side.SHORT
    text = row.get(fields.side)
    if text in {None, "", "None"} and qty == 0:
        return None
    if not isinstance(text, str) or text not in fields.sides:
        raise ViewError("a position side is unknown")
    return fields.sides[text]


def parse_positions(venue: Venue, body: bytes | str) -> tuple[PositionRead, ...]:
    """The open positions of one venue from its own signed read (zero rows dropped)."""
    fields = POSITION_FIELDS[venue]
    found: list[PositionRead] = []
    for row in _rows(_document(body), fields.rows):
        symbol = row.get(fields.symbol)
        if not isinstance(symbol, str) or not symbol:
            raise ViewError("a position names its symbol")
        qty = _required(row, fields.qty)
        side = _side(fields, row, qty)
        if qty == 0 or side is None:
            continue
        leverage = _number(row, fields.leverage)
        mode_text = None if fields.margin_mode is None else row.get(fields.margin_mode)
        mode = None
        if fields.margin_mode is not None:
            mode = MarginMode.ISOLATED if mode_text == fields.isolated else MarginMode.CROSSED
        liquidation = _number(row, fields.liquidation)
        found.append(
            PositionRead(
                symbol=symbol,
                side=side,
                qty=abs(qty),
                entry=_required(row, fields.entry),
                liquidation=None if liquidation is None or liquidation <= 0 else liquidation,
                margin_usd=_number(row, fields.margin) or Decimal(0),
                leverage=None if leverage is None else int(leverage),
                margin_mode=mode,
            )
        )
    return tuple(found)


def parse_equity(venue: Venue, body: bytes | str) -> EquityRead:
    """The collateral of one venue from its own signed read."""
    document = _document(body)
    if venue is Venue.KRAKEN:
        flex = _walk(document, ("accounts", "flex"))
        if not isinstance(flex, dict):
            raise ViewError("the Kraken flex record is an object")
        values = {name: _required(flex, key) for name, key in KRAKEN_FLEX_FIELDS.items()}
        return EquityRead(pools=(), flex=KrakenFlex(**values), other_assets=frozenset())
    fields = EQUITY_FIELDS[venue]
    pools: list[PoolBalance] = []
    others: set[str] = set()
    for row in _rows(document, fields.rows):
        asset = row.get(fields.asset)
        if not isinstance(asset, str):
            raise ViewError("a collateral row names its asset")
        wallet = _required(row, fields.wallet)
        margin = _number(row, fields.margin)
        if asset not in STABLE_POOLS:
            if wallet != 0:
                others.add(asset)
            continue
        if wallet == 0 and not margin:
            continue
        pools.append(
            PoolBalance(
                pool_id=f"{venue.value}.{asset}",
                wallet_usd=wallet,
                margin_balance_usd=wallet if margin is None else margin,
            )
        )
    return EquityRead(pools=tuple(pools), flex=None, other_assets=frozenset(others))


def parse_leverage(venue: Venue, body: bytes | str) -> dict[str, tuple[int, MarginMode | None]]:
    """L_g and the margin mode per symbol from sbox's own leverage read (Binance symbolConfig)."""
    path, symbol_name, leverage_name, mode_name = LEVERAGE_FIELDS[venue]
    found: dict[str, tuple[int, MarginMode | None]] = {}
    for row in _rows(_document(body), path):
        symbol = row.get(symbol_name)
        value = _number(row, leverage_name)
        if not isinstance(symbol, str) or value is None:
            raise ViewError("a leverage row names its symbol and value")
        mode = None
        if mode_name is not None:
            text = str(row.get(mode_name, "")).upper()
            mode = MarginMode.ISOLATED if text == "ISOLATED" else MarginMode.CROSSED
        found[symbol] = (int(value), mode)
    return found


# ---------------------------------------------------------------------------------------------
# The cadence and G18's GUARD lane
# ---------------------------------------------------------------------------------------------


class ReadKind(StrEnum):
    EQUITY = "EQUITY"
    POSITIONS = "POSITIONS"
    PROTECT = "PROTECT"
    LEDGER = "LEDGER"
    LEVERAGE = "LEVERAGE"
    BRACKETS = "BRACKETS"


def read_interval_ns(kind: ReadKind, *, exposed: bool, stream_fresh: bool) -> int:
    """The cadence of 4.5 and task SI6 (permissions keep their own, in consent/permissions.py)."""
    if kind in {ReadKind.EQUITY, ReadKind.POSITIONS}:
        return EXPOSED_READ_NS if exposed and not stream_fresh else FLAT_READ_NS
    return {
        ReadKind.PROTECT: PROTECT_READ_NS,
        ReadKind.LEDGER: LEDGER_READ_NS,
        ReadKind.LEVERAGE: LEVERAGE_READ_NS,
        ReadKind.BRACKETS: BRACKETS_READ_NS,
    }[kind]


class GuardLane:
    """G18's GUARD lane: the guard's own reads on Binance at most 240 weight a minute."""

    def __init__(self, cap: Mapping[Venue, int] | None = None) -> None:
        self._cap = dict(cap or {Venue.BINANCE: GUARD_LANE_MAX})
        self._spent: dict[Venue, deque[tuple[int, int]]] = {}

    def admit(self, venue: Venue, cost: int, now_ms: int) -> bool:
        cap = self._cap.get(venue)
        if cap is None:
            return True
        window = self._spent.setdefault(venue, deque())
        while window and now_ms - window[0][0] >= WINDOW_MS:
            window.popleft()
        if sum(weight for _, weight in window) + cost > cap:
            return False
        window.append((now_ms, cost))
        return True


class ReadSchedule:
    """Which of the guard's own reads are due per venue (weight-capped by the GUARD lane)."""

    def __init__(self, lane: GuardLane, weights: Mapping[ReadKind, int] | None = None) -> None:
        self._lane = lane
        self._weights = dict(weights or {})
        self._last: dict[tuple[Venue, ReadKind], int] = {}
        self._forced: set[tuple[Venue, ReadKind]] = set()

    def force(self, venue: Venue, kind: ReadKind) -> None:
        """A bks event (BRACKETS), a FOREIGN leverage change (POSITIONS), a failure."""
        self._forced.add((venue, kind))

    def due(
        self, venue: Venue, now_ns: int, *, exposed: bool, stream_fresh: bool
    ) -> tuple[ReadKind, ...]:
        found: list[ReadKind] = []
        for kind in ReadKind:
            last = self._last.get((venue, kind))
            interval = read_interval_ns(kind, exposed=exposed, stream_fresh=stream_fresh)
            forced = (venue, kind) in self._forced
            if not forced and last is not None and now_ns - last < interval:
                continue
            if not self._lane.admit(venue, self._weights.get(kind, 1), now_ns // NS_PER_MS):
                continue  # deferred: the GUARD lane is spent for this minute
            self._forced.discard((venue, kind))
            self._last[venue, kind] = now_ns
            found.append(kind)
        return tuple(found)


# ---------------------------------------------------------------------------------------------
# Flows: a deposit is held back until the ledger classifies it
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class FlowBook:
    """Unclassified balance changes are held back from E_v (never PnL); a classified FLOW moves
    the NAV units, E_v^day and R_v."""

    held_usd: Decimal = Decimal(0)
    seen: set[str] = field(default_factory=set)

    def unclassified(self, entry_id: str, amount_usd: Decimal) -> None:
        """A balance change the ledger has not classified yet: a deposit is held back."""
        if entry_id in self.seen:
            return
        self.seen.add(entry_id)
        if amount_usd > 0:
            self.held_usd += amount_usd

    def classified(self, entry_id: str, amount_usd: Decimal, *, was_held: bool) -> Decimal:
        """The ledger classified the change as a FLOW: returns the flow to book."""
        self.seen.add(entry_id)
        if was_held and amount_usd > 0:
            self.held_usd = max(Decimal(0), self.held_usd - amount_usd)
        return amount_usd


# ---------------------------------------------------------------------------------------------
# One venue
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolMeta:
    """The guard's own instrument facts of one symbol beyond the rules' Instrument row."""

    family: Family
    coin: str
    instrument: Instrument


@dataclass(slots=True)
class OrderRecord:
    """One client id of ours in sbox's own view (signed responses and its private stream)."""

    symbol: str
    state: str
    risk_increasing_entry: bool
    reduce_only: bool


OPEN_ORDER_STATES: Final = frozenset({"NEW", "PARTIALLY_FILLED", "OPEN", "UNTRIGGERED"})


@dataclass(slots=True)
class VenueRuntime:
    """One venue's guard state, from sbox's own reads and streams only."""

    venue: Venue
    unrestored: bool = True
    """GV-0: after an unclean start, until the first fresh position and equity reads."""
    switch: VenueSwitchState = VenueSwitchState.STARTED
    equity_at_ns: int | None = None
    positions_at_ns: int | None = None
    protect_at_ns: int | None = None
    stream_at_ns: int | None = None
    kraken_margin_at_ns: int | None = None
    pools: tuple[PoolBalance, ...] = ()
    flex: KrakenFlex | None = None
    other_assets: frozenset[str] = frozenset()
    positions: dict[str, PositionRead] = field(default_factory=dict)
    ours: set[str] = field(default_factory=set)
    declared: dict[str, Decimal] = field(default_factory=dict)
    stars: dict[str, Decimal] = field(default_factory=dict)
    stops: dict[str, tuple[Conditional, ...]] = field(default_factory=dict)
    grew_at: dict[str, int] = field(default_factory=dict)
    arming: set[str] = field(default_factory=set)
    orders: dict[str, OrderRecord] = field(default_factory=dict)
    unresolved: dict[str, str] = field(default_factory=dict)
    pending: dict[str, Pending] = field(default_factory=dict)
    meta: dict[str, SymbolMeta] = field(default_factory=dict)
    margin_modes: dict[str, MarginMode] = field(default_factory=dict)
    flows: FlowBook = field(default_factory=FlowBook)
    nav: NavLedger | None = None
    day_start_usd: Decimal | None = None
    day_index: int | None = None
    reference_usd: Decimal | None = None
    arming_day: ArmingDay = field(
        default_factory=lambda: ArmingDay(
            realized_pnl_usd=Decimal(0), fees_usd=Decimal(0), funding_usd=Decimal(0)
        )
    )
    snapshot: VenueSnapshot | None = None
    since: SignedSince = field(
        default_factory=lambda: SignedSince(w_usd=Decimal(0), arming_w_usd=Decimal(0), new_pairs=0)
    )
    gap_snapshot_usd: Decimal | None = None
    journal_pairs: int = 0
    journal_writable: bool = True
    fee_sample: Decimal | None = None
    p_last: Decimal | None = None
    p_at_ns: int | None = None
    unified_wallet_clear: bool = True
    maker_protected_busy: bool = False

    # --- reads ---------------------------------------------------------------------------------

    def equity_read(self, read: EquityRead, at_ns: int) -> None:
        self.pools, self.flex, self.other_assets = read.pools, read.flex, read.other_assets
        self.equity_at_ns = at_ns
        if read.flex is not None:
            self.kraken_margin_at_ns = at_ns
        self._after_fresh(at_ns)

    def positions_read(self, read: tuple[PositionRead, ...], at_ns: int) -> None:
        self.positions = {item.symbol: item for item in read}
        for symbol in list(self.ours):
            if symbol not in self.positions:
                self.ours.discard(symbol)
                self.grew_at.pop(symbol, None)
        self.positions_at_ns = at_ns
        self._after_fresh(at_ns)

    def protect_read(self, stops: Mapping[str, tuple[Conditional, ...]], at_ns: int) -> None:
        self.stops = dict(stops)
        self.protect_at_ns = at_ns

    def stream_alive(self, at_ns: int) -> None:
        self.stream_at_ns = at_ns

    def _after_fresh(self, at_ns: int) -> None:
        if self.equity_at_ns is None or self.positions_at_ns is None:
            return
        self.unrestored = False
        equity = self.equity_basis()
        if self.nav is None:
            self.nav = NavLedger.activate(equity)
        if self.reference_usd is None:
            self.reference_usd = equity
        day = at_ns // DAY_NS
        if self.day_index != day:
            self.day_index, self.day_start_usd = day, equity

    def equity_basis(self) -> Decimal:
        """E_v before any adjustment (KRAKEN min(collateralValue, marginEquity))."""
        if self.flex is not None:
            return min(self.flex.collateral_value, self.flex.margin_equity)
        return sum((pool.wallet_usd for pool in self.pools), Decimal(0))

    def flow(self, amount_usd: Decimal) -> None:
        """A classified deposit (+) or withdrawal (-): NAV units, E_v^day and R_v move with it."""
        equity = self.equity_basis()
        if self.nav is not None:
            self.nav = self.nav.flow(amount_usd, equity - amount_usd)
        if self.day_start_usd is not None:
            self.day_start_usd += amount_usd
        if self.reference_usd is not None:
            self.reference_usd += amount_usd

    def journal_snapshot(self, at_risk_usd: Decimal, fast_used_usd: Decimal, at_ns: int) -> None:
        """GV-0 rule 2: at each fresh read sbox journals v's snapshot."""
        if self.day_start_usd is None or self.reference_usd is None:
            return
        self.snapshot = VenueSnapshot(
            equity_usd=self.equity_basis() - self.flows.held_usd,
            day_start_usd=self.day_start_usd,
            reference_usd=self.reference_usd,
            at_risk_usd=at_risk_usd,
            open_pairs=len(self.ours | {p.symbol for p in self.pending.values()}),
            fast_used_usd=fast_used_usd,
            as_of_ns=at_ns,
        )
        self.since = SignedSince(w_usd=Decimal(0), arming_w_usd=Decimal(0), new_pairs=0)

    # --- sbox's own event view -----------------------------------------------------------------

    def entry_signed(self, client_id: str, entry: Pending) -> None:
        """An entry sbox signed: pending until it fills or is cancelled (and GV-0 "since")."""
        new_pair = entry.symbol not in self.ours and all(
            p.symbol != entry.symbol for p in self.pending.values()
        )
        self.pending[client_id] = entry
        self.since = SignedSince(
            w_usd=self.since.w_usd + entry.w_usd,
            arming_w_usd=self.since.arming_w_usd + (entry.w_usd if entry.arming else Decimal(0)),
            new_pairs=self.since.new_pairs + int(new_pair),
        )
        self.journal_pairs += int(new_pair)

    def filled(self, client_id: str, symbol: str, *, grew: bool, at_ns: int) -> None:
        """A fill of our own client id (the position becomes ours; a growth restarts B1's 10 s)."""
        entry = self.pending.pop(client_id, None)
        self.ours.add(symbol)
        if entry is not None:
            self.declared[symbol] = entry.declared_stop
            if entry.arming:
                self.arming.add(symbol)
        if grew:
            self.grew_at[symbol] = at_ns

    def order_state(self, client_id: str, record: OrderRecord) -> None:
        self.orders[client_id] = record
        self.unresolved.pop(client_id, None)
        if record.state not in OPEN_ORDER_STATES:
            self.pending.pop(client_id, None)

    def _pool_of(self) -> str:
        """The pool a position draws on: KRAKEN's one flex pool, else the first USD pool."""
        if self.flex is not None or self.venue is Venue.KRAKEN:
            return "KRAKEN.FLEX"
        return self.pools[0].pool_id if self.pools else f"{self.venue.value}.USD"

    def holdings(self, markets: Mapping[str, Decimal], f_v: Decimal) -> tuple[Holding, ...]:
        """Our positions with the terms the guard keeps beside them. The entry fee and the
        liquidation fee are each booked at f_v x the entry notional (the 2 f_v x q x P of a
        pending entry carried over), until sbox's own fill and the venue's clearance-fee read
        replace them."""
        found: list[Holding] = []
        for symbol in sorted(self.ours):
            read = self.positions.get(symbol)
            mark = markets.get(symbol)
            declared = self.declared.get(symbol)
            if read is None or mark is None or declared is None:
                continue
            meta = self.meta.get(symbol)
            contract = None if meta is None else meta.instrument.contract_size
            fee = f_v * read.qty * (contract if contract is not None else read.entry)
            position = HeldPosition(
                symbol=symbol,
                side=read.side,
                qty=read.qty,
                entry=read.entry,
                contract_size=contract,
                declared_stop=declared,
                s_star=self.stars.get(symbol, declared),
                stops=self.stops.get(symbol, ()),
                mark=mark,
                isolated_margin_usd=read.margin_usd,
                liquidation_fee_usd=fee,
                grew_at_ns=self.grew_at.get(symbol, 0),
                whole_close_in_flight=False,
            )
            found.append(
                Holding(
                    position=position,
                    pool_id=self._pool_of(),
                    arming=symbol in self.arming,
                    liquidation_price=read.liquidation,
                    entry_fee_usd=fee,
                    funding_reserve_usd=Decimal(0),
                )
            )
        return tuple(found)


def _age_ms(at_ns: int | None, now_ns: int) -> int | None:
    return None if at_ns is None else max(0, (now_ns - at_ns) // NS_PER_MS)


# ---------------------------------------------------------------------------------------------
# The request map: an allow-listed write as a venue-neutral GuardRequest
# ---------------------------------------------------------------------------------------------


class MapGapError(ValueError):
    """A write the guard has no map for (refused VIEW_STALE: fail closed, a code gap)."""


_BUY: Final = frozenset({"BUY", "Buy", "buy"})
_SELL: Final = frozenset({"SELL", "Sell", "sell"})
_TRUE: Final = frozenset({"true", "TRUE", "True"})


def _flag(params: Mapping[str, str], name: str) -> bool:
    return params.get(name) in _TRUE


def _dec(params: Mapping[str, str], name: str) -> Decimal | None:
    value = params.get(name)
    if value is None or value == "":
        return None
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise MapGapError(f"{name} is not a number") from error
    if not number.is_finite():
        raise MapGapError(f"{name} is not finite")
    return number


def _order_side(params: Mapping[str, str]) -> Side:
    side = params.get("side")
    if side in _BUY:
        return Side.LONG
    if side in _SELL:
        return Side.SHORT
    raise MapGapError("an order has a side")


def _closes(order_side: Side) -> Side:
    """The position a reduce-only order closes: a SELL closes a LONG."""
    return Side.SHORT if order_side is Side.LONG else Side.LONG


@dataclass(frozen=True, slots=True, kw_only=True)
class _RowForm:
    """How one venue names the parts of a placement (data)."""

    client: str
    qty: str
    price: str
    order_type: str
    limit: frozenset[str]
    trigger: str | None
    trigger_source: str | None
    mark_source: frozenset[str]
    close_whole: str | None
    stop_types: frozenset[str]
    tp_types: frozenset[str]
    trailing_types: frozenset[str]
    market_exec: frozenset[str]


_FORMS: Final[Mapping[str, _RowForm]] = MappingProxyType(
    {
        "BN-ORDER": _RowForm(
            client="newClientOrderId", qty="quantity", price="price", order_type="type",
            limit=frozenset({"LIMIT"}), trigger=None, trigger_source=None,
            mark_source=frozenset(), close_whole=None, stop_types=frozenset(),
            tp_types=frozenset(), trailing_types=frozenset(), market_exec=frozenset(),
        ),
        "BN-ALGO": _RowForm(
            client="clientAlgoId", qty="quantity", price="price", order_type="type",
            limit=frozenset({"LIMIT"}), trigger="triggerPrice", trigger_source="workingType",
            mark_source=frozenset({"MARK_PRICE"}), close_whole="closePosition",
            stop_types=frozenset({"STOP", "STOP_MARKET"}),
            tp_types=frozenset({"TAKE_PROFIT", "TAKE_PROFIT_MARKET"}),
            trailing_types=frozenset({"TRAILING_STOP_MARKET"}),
            market_exec=frozenset({"STOP_MARKET", "TAKE_PROFIT_MARKET", "TRAILING_STOP_MARKET"}),
        ),
        "BY-ORDER": _RowForm(
            client="orderLinkId", qty="qty", price="price", order_type="orderType",
            limit=frozenset({"Limit"}), trigger="triggerPrice", trigger_source="triggerBy",
            mark_source=frozenset({"MarkPrice"}), close_whole=None,
            stop_types=frozenset({"Market", "Limit"}), tp_types=frozenset(),
            trailing_types=frozenset(), market_exec=frozenset({"Market"}),
        ),
        "OK-ORDER": _RowForm(
            client="clOrdId", qty="sz", price="px", order_type="ordType",
            limit=frozenset({"limit", "post_only"}), trigger=None, trigger_source=None,
            mark_source=frozenset(), close_whole=None, stop_types=frozenset(),
            tp_types=frozenset(), trailing_types=frozenset(), market_exec=frozenset(),
        ),
        "OK-ALGO": _RowForm(
            client="algoClOrdId", qty="sz", price="slOrdPx", order_type="ordType",
            limit=frozenset(), trigger="slTriggerPx", trigger_source="slTriggerPxType",
            mark_source=frozenset({"mark"}), close_whole="closeFraction",
            stop_types=frozenset({"conditional", "oco"}), tp_types=frozenset(),
            trailing_types=frozenset({"move_order_stop"}), market_exec=frozenset(),
        ),
        "KR-ORDER": _RowForm(
            client="cliOrdId", qty="size", price="limitPrice", order_type="orderType",
            limit=frozenset({"lmt", "post"}), trigger="stopPrice", trigger_source="triggerSignal",
            mark_source=frozenset({"mark"}), close_whole=None,
            stop_types=frozenset({"stp"}), tp_types=frozenset({"take_profit"}),
            trailing_types=frozenset({"trailing_stop"}), market_exec=frozenset({"stp"}),
        ),
    }
)  # fmt: skip

_PLACE_FORMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "BN-UM-ORDER-NEW": "BN-ORDER",
        "BN-CM-ORDER-NEW": "BN-ORDER",
        "BN-UM-ALGO-NEW": "BN-ALGO",
        "BN-CM-ALGO-NEW": "BN-ALGO",
        "BY-ORDER-CREATE": "BY-ORDER",
        "OK-ORDER": "OK-ORDER",
        "OK-ALGO": "OK-ALGO",
        "KR-W1": "KR-ORDER",
    }
)
_CANCEL_TARGETS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "BN-UM-ORDER-CANCEL": "origClientOrderId",
        "BN-CM-ORDER-CANCEL": "origClientOrderId",
        "BN-UM-ALGO-CANCEL": "clientAlgoId",
        "BN-CM-ALGO-CANCEL": "clientAlgoId",
        "BY-ORDER-CANCEL": "orderLinkId",
        "OK-CANCEL": "clOrdId",
        "OK-CANCEL-ALGOS": "algoClOrdId",
        "KR-W3": "cliOrdId",
    }
)
_AMEND_TARGETS: Final[Mapping[str, tuple[str, str, str]]] = MappingProxyType(
    {
        "BN-UM-ORDER-AMEND": ("origClientOrderId", "price", "quantity"),
        "BN-CM-ORDER-AMEND": ("origClientOrderId", "price", "quantity"),
        "BY-ORDER-AMEND": ("orderLinkId", "price", "qty"),
        "OK-AMEND": ("clOrdId", "newPx", "newSz"),
        "KR-W2": ("cliOrdId", "limitPrice", "size"),
    }
)
_LEVERAGE_ROWS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "BN-UM-LEVERAGE": "leverage",
        "BN-CM-LEVERAGE": "leverage",
        "BY-SET-LEVERAGE": "buyLeverage",
        "OK-SET-LEVERAGE": "lever",
        "KR-W4": "maxLeverage",
    }
)
_KIND_OF: Final = ((0, StopKind.STOP), (1, StopKind.TAKE_PROFIT), (2, StopKind.TRAILING))


def _conditional(form: _RowForm, params: Mapping[str, str], order_side: Side) -> Conditional:
    order_type = params.get(form.order_type, "")
    groups = (form.stop_types, form.tp_types, form.trailing_types)
    kind = next((k for i, k in _KIND_OF if order_type in groups[i]), None)
    if kind is None:
        raise MapGapError("a conditional of an unknown type")
    whole = form.close_whole is not None and (
        _flag(params, form.close_whole) or params.get(form.close_whole) == "1"
    )
    quantity = None if whole else _dec(params, form.qty)
    if not whole and quantity is None:
        raise MapGapError("a conditional has a quantity or the whole flag")
    execution = (
        StopExecution.MARKET
        if order_type in form.market_exec or params.get(form.price) == "-1"
        else StopExecution.LIMIT
    )
    source = params.get(form.trigger_source or "", "")
    return Conditional(
        client_id=params.get(form.client, ""),
        closes=_closes(order_side),
        kind=kind,
        execution=execution,
        trigger_source=TriggerSource.MARK if source in form.mark_source else TriggerSource.LAST,
        trigger=_dec(params, form.trigger or ""),
        quantity=quantity,
        whole=whole,
        reduce_only=_flag(params, "reduceOnly") or whole,
        price_protect=_flag(params, "priceProtect"),
        activation=params.get("activatePrice") is not None,
        expires=params.get("timeInForce") == "GTD",
        one_way=params.get("positionSide", "BOTH") == "BOTH"
        and params.get("posSide", "net") == "net"
        and params.get("positionIdx", "0") == "0",
        acknowledged=False,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MapContext:
    """What the map needs from the guard's own view of the symbol."""

    family: Family
    coin: str
    holding_side: Side | None
    target_reduce_only: bool | None


def _base(request: wire.WriteRequest, symbol: str, ctx: MapContext, weight: int) -> GuardRequest:
    return GuardRequest(
        venue=request.venue,
        symbol=symbol,
        coin=ctx.coin,
        product=ctx.family.value,
        action=Action.CANCEL,
        role=Role.CORE,
        side=ctx.holding_side,
        order_type=None,
        price=None,
        size=None,
        reduce_only=False,
        attached_stop=None,
        conditional=None,
        target=None,
        leverage=None,
        margin_mode=None,
        mode_target=None,
        pnl_currency=None,
        weight=weight,
    )


def _place(request: wire.WriteRequest, row_id: str, base: GuardRequest) -> GuardRequest:
    form = _FORMS[_PLACE_FORMS[row_id]]
    params = request.params
    order_side = _order_side(params)
    reduce_only = _flag(params, "reduceOnly") or (
        form.close_whole is not None and _flag(params, form.close_whole)
    )
    trigger = None if form.trigger is None else params.get(form.trigger)
    if trigger is not None or row_id in {"BN-UM-ALGO-NEW", "BN-CM-ALGO-NEW", "OK-ALGO"}:
        conditional = _conditional(form, params, order_side)
        side = conditional.closes if conditional.reduce_only else order_side
        return replace(base, action=Action.CONDITIONAL, side=side, conditional=conditional)
    order_type = OrderType.LIMIT if params.get(form.order_type) in form.limit else OrderType.MARKET
    return replace(
        base,
        action=Action.ENTRY,
        side=_closes(order_side) if reduce_only else order_side,
        order_type=order_type,
        price=_dec(params, form.price),
        size=_dec(params, form.qty),
        reduce_only=reduce_only,
        attached_stop=_dec(params, "stopLoss"),
    )


def _setting(request: wire.WriteRequest, row_id: str, base: GuardRequest) -> GuardRequest:
    params = request.params
    if row_id in _LEVERAGE_ROWS:
        value = _dec(params, _LEVERAGE_ROWS[row_id])
        if row_id == "BY-SET-LEVERAGE" and params.get("sellLeverage") != params.get("buyLeverage"):
            raise MapGapError("Bybit buy and sell leverage differ")
        if row_id == "OK-SET-LEVERAGE" and params.get("mgnMode") != "isolated":
            return replace(base, action=Action.MARGIN_TYPE, margin_mode=MarginMode.CROSSED)
        if value is None or value != value.to_integral_value():
            raise MapGapError("a leverage write has a whole value")
        return replace(base, action=Action.LEVERAGE, leverage=int(value))
    if row_id in {"BN-UM-MARGIN-TYPE", "BN-CM-MARGIN-TYPE"}:
        mode = (
            MarginMode.ISOLATED if params.get("marginType") == "ISOLATED" else (MarginMode.CROSSED)
        )
        return replace(base, action=Action.MARGIN_TYPE, margin_mode=mode)
    modes = {
        ("BY-SWITCH-MODE", "0"): ModeTarget.ONE_WAY,
        ("BY-SWITCH-MODE", "3"): ModeTarget.HEDGE,
        ("BY-SET-MARGIN-MODE", "ISOLATED_MARGIN"): ModeTarget.ISOLATED_MARGIN,
        ("BY-SET-MARGIN-MODE", "REGULAR_MARGIN"): ModeTarget.CROSS_MARGIN,
        ("BY-SET-MARGIN-MODE", "PORTFOLIO_MARGIN"): ModeTarget.PORTFOLIO_MARGIN,
        ("OK-SET-POSITION-MODE", "net_mode"): ModeTarget.NET,
        ("OK-SET-POSITION-MODE", "long_short_mode"): ModeTarget.HEDGE,
    }
    word = params.get("mode") or params.get("setMarginMode") or params.get("posMode") or ""
    if (row_id, word) in modes:
        return replace(base, action=Action.MODE, mode_target=modes[row_id, word])
    if row_id == "KR-W5":
        return replace(base, action=Action.PNL_CURRENCY, pnl_currency=params.get("pnlPreference"))
    raise MapGapError("a write the guard has no map for")


def map_request(
    request: wire.WriteRequest, canonical: allow.CanonicalRequest, ctx: MapContext
) -> GuardRequest:
    """The venue-neutral GuardRequest of one allow-listed write."""
    row_id = canonical.row_id or ""
    symbol = request.params.get("symbol") or request.params.get("instId") or ""
    base = _base(request, symbol, ctx, canonical.weight)
    params = request.params
    if row_id in _PLACE_FORMS:
        return _place(request, row_id, base)
    if row_id in _CANCEL_TARGETS:
        return replace(base, action=Action.CANCEL, target=params.get(_CANCEL_TARGETS[row_id]))
    if row_id in _AMEND_TARGETS:
        target, price, qty = _AMEND_TARGETS[row_id]
        return replace(
            base,
            action=Action.AMEND,
            target=params.get(target),
            price=_dec(params, price),
            size=_dec(params, qty),
            reduce_only=bool(ctx.target_reduce_only),
        )
    return _setting(request, row_id, base)


# ---------------------------------------------------------------------------------------------
# The runtime: every venue, assembled for rules.check, and the gate's seams
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class Switches:
    """LIVE consent, HALT and the global knobs the guard reads from his acts (SI7 fills LIVE)."""

    live_on: bool = False
    halt: bool = False
    fx_basis: Decimal = Decimal("0.02")
    q24_usd: bool = False
    facts_max_age_ms: int = 5_000
    backstops_on: bool = True


CitedLookup = Callable[[str | None, int | None], CitedFacts | None]


def _no_citation(sha: str | None, seq: int | None) -> CitedFacts | None:
    del sha, seq
    return None


class GuardRuntime:
    """The guard's whole view, and the gate's ``Guard``, ``OrderView`` and ``MoveGuard``."""

    def __init__(  # noqa: PLR0913 - every part of the guard, each explicit
        self,
        *,
        venues: Mapping[Venue, VenueRuntime],
        market: MarketBook,
        leverage: LeverageBook,
        permissions: PermissionBook,
        canary: CanaryBook,
        ceilings: CeilingView,
        steps: LadderState,
        latches: LatchMachine,
        clock: Callable[[], CorrectedClock],
        switches: Switches | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self.venues = dict(venues)
        self.market = market
        self.leverage = leverage
        self.permissions = permissions
        self.canary = canary
        self.ceilings = ceilings
        self.steps = steps
        self.latches = latches
        self.switches = switches or Switches()
        self.authorities: dict[str, RegisteredAuthority] = {}
        self.manual: ManualSession | None = None
        self.weight: dict[Venue, WeightUse] = {
            v: WeightUse(used=0, core_reduce_used=0, hold_until_ms=None) for v in self.venues
        }
        self.cited: CitedLookup = _no_citation
        self._clock = clock

    # --- the view ------------------------------------------------------------------------------

    def _freshness(self, item: VenueRuntime, symbol: str | None, now_ns: int) -> VenueFreshness:
        exposed = bool(item.ours or item.pending)
        stream = item.stream_at_ns is not None and now_ns - item.stream_at_ns <= STREAM_FRESH_NS
        equity_age = _age_ms(item.equity_at_ns, now_ns)
        positions_age = _age_ms(item.positions_at_ns, now_ns)
        protect_age = _age_ms(item.protect_at_ns, now_ns)
        if stream:
            equity_age = positions_age = protect_age = 0
        mark, funding = self._venue_marks(item, symbol, now_ns)
        return VenueFreshness(
            equity_age_ms=equity_age,
            positions_age_ms=positions_age,
            protect_age_ms=protect_age,
            exposed=exposed,
            mark=mark,
            funding_age_ms=funding,
            needs_funding=True,
            unrestored=item.unrestored,
            journal_writable=item.journal_writable,
            kraken_margin_view_age_ms=_age_ms(item.kraken_margin_at_ns, now_ns),
        )

    def _venue_marks(
        self, item: VenueRuntime, symbol: str | None, now_ns: int
    ) -> tuple[MarkAge | None, int | None]:
        """G3's mark and funding ages: of the request symbol, or (for the published facts) the
        oldest over the symbols with exposure, else the freshest authorized symbol."""
        if symbol is not None:
            return (
                self.market.mark_age(item.venue, symbol, now_ns),
                self.market.funding_age_ms(item.venue, symbol, now_ns),
            )
        exposed = set(item.ours) | {p.symbol for p in item.pending.values()}
        names = sorted(exposed or set(item.meta))
        marks = [self.market.mark_age(item.venue, name, now_ns) for name in names]
        fundings = [self.market.funding_age_ms(item.venue, name, now_ns) for name in names]
        if not names or (exposed and any(m is None for m in marks)):
            return None, None
        known = [m for m in marks if m is not None]
        ages = [f for f in fundings if f is not None]
        if not known or not ages:
            return None, None
        pick = max if exposed else min
        return pick(known, key=lambda m: m.age_ms), pick(ages)

    def _venue_view(
        self, item: VenueRuntime, symbol: str | None, clock: CorrectedClock
    ) -> VenueView:
        now = clock.now_ns
        symbols = set(item.meta) | set(item.ours)
        markets = {}
        for name in symbols:
            market = self.market.market(item.venue, name, now)
            if market is not None:
                markets[name] = market
        instruments = {name: meta.instrument for name, meta in item.meta.items()}
        leverage = {name: self.leverage.in_force(item.venue, name) for name in symbols}
        freshness = self._freshness(item, symbol, now)
        # GV-0: a venue counts with its live terms only while its own reads are within G3's
        # limits; otherwise its journaled snapshot (or nothing) stands in, never stale numbers.
        fresh = (
            not item.unrestored
            and item.equity_at_ns is not None
            and item.positions_at_ns is not None
            and freshness_refusal(item.venue, self._freshness(item, None, now)) is None
        )
        equity = item.equity_basis() if item.equity_at_ns is not None else Decimal(0)
        kraken = None
        if item.venue is Venue.KRAKEN:
            flex = item.flex or KrakenFlex(
                collateral_value=Decimal(0),
                margin_equity=Decimal(0),
                portfolio_value=Decimal(0),
                balance_value=Decimal(0),
                total_unrealized=Decimal(0),
                unrealized_funding=Decimal(0),
            )
            kraken = KrakenView(
                flex=flex,
                p_last=item.p_last,
                p_age_ms=_age_ms(item.p_at_ns, now),
                unified_wallet_clear=item.unified_wallet_clear,
                unexpected_collateral=bool(item.other_assets),
                fee_sample=item.fee_sample,
                maker_protected_busy=item.maker_protected_busy,
            )
        resting = frozenset(r.symbol for r in item.orders.values() if r.state in OPEN_ORDER_STATES)
        own = {
            cid: OwnOrder(
                open=r.state in OPEN_ORDER_STATES, risk_increasing_entry=r.risk_increasing_entry
            )
            for cid, r in item.orders.items()
        }
        nav = item.nav or NavLedger.activate(equity if equity > 0 else Decimal(1))
        pools = item.pools or (
            PoolBalance(
                pool_id=f"{item.venue.value}.USD",
                wallet_usd=Decimal(0),
                margin_balance_usd=Decimal(0),
            ),
        )
        return VenueView(
            venue=item.venue,
            switch=item.switch,
            permission=self.permissions.state(item.venue, now),
            fingerprint_approved=self.permissions.approved(item.venue),
            freshness=freshness,
            pools=pools,
            coin_pools=MappingProxyType({}),
            kraken=kraken,
            equity_adjustment_usd=-item.flows.held_usd,
            estimated=False,
            day_start_usd=item.day_start_usd if item.day_start_usd is not None else equity,
            nav=nav,
            reference_usd=item.reference_usd if item.reference_usd is not None else equity,
            arming_day=item.arming_day,
            holdings=item.holdings(
                {k: v.mark for k, v in markets.items()},
                self.ceilings.f_v.get(item.venue, Decimal(0)),
            ),
            pending=tuple(item.pending.values()),
            markets=MappingProxyType(markets),
            instruments=MappingProxyType(instruments),
            leverage=MappingProxyType(leverage),
            margin_modes=MappingProxyType(dict(item.margin_modes)),
            resting=resting,
            unresolved=frozenset(item.unresolved.values()),
            own_orders=MappingProxyType(own),
            fresh=fresh,
            snapshot=item.snapshot,
            since=item.since,
            gap_snapshot_usd=item.gap_snapshot_usd,
            journal_pairs=item.journal_pairs,
        )

    def view(self, symbol: str | None = None, venue: Venue | None = None) -> GuardView:
        """The rules' GuardView now (``symbol`` on ``venue``: the request symbol for G3)."""
        clock = self._clock()
        with self._lock:
            venues = {
                v: self._venue_view(item, symbol if v is venue else None, clock)
                for v, item in self.venues.items()
                if self.permissions.state(v, clock.now_ns) is not PermissionState.NOT_CONNECTED
                or v is venue
            }
            return GuardView(
                venues=MappingProxyType(venues),
                live_on=self.switches.live_on,
                halt=self.switches.halt,
                clock=clock,
                fx_basis=self.switches.fx_basis,
                q24_usd=self.switches.q24_usd,
                human_resumes=self.permissions.human_resumes(),
                authorities=MappingProxyType(dict(self.authorities)),
            )

    def state(self) -> GuardState:
        with self._lock:
            return GuardState(
                latches=self.latches,
                weight=MappingProxyType(dict(self.weight)),
                manual=self.manual,
                facts_max_age_ms=self.switches.facts_max_age_ms,
            )

    # --- the gate's Guard ----------------------------------------------------------------------

    def _context(self, request: wire.WriteRequest) -> MapContext:
        item = self.venues.get(request.venue)
        if item is None:
            raise MapGapError("no guard view of the venue")
        symbol = request.params.get("symbol") or request.params.get("instId") or ""
        meta = item.meta.get(symbol)
        if meta is None and symbol:
            raise MapGapError("no guard instrument row of the symbol")
        held = item.positions.get(symbol) if symbol in item.ours else None
        target = None
        for name in ("origClientOrderId", "orderLinkId", "clOrdId", "cliOrdId"):
            record = item.orders.get(request.params.get(name, ""))
            if record is not None:
                target = record.reduce_only
        return MapContext(
            family=Family.CRYPTO_PERPETUAL if meta is None else meta.family,
            coin="" if meta is None else meta.coin,
            holding_side=None if held is None else held.side,
            target_reduce_only=target,
        )

    def judge(
        self, guard_request: GuardRequest, envelope: wire.GateEnvelope | None
    ) -> tuple[GateEffect, GuardCode | None]:
        """rules.check on the live view; a categorical refusal marks the release SUSPECT."""
        view = self.view(guard_request.symbol, guard_request.venue)
        cited = self.cited(
            None if envelope is None else envelope.guard_facts_sha256,
            None if envelope is None else envelope.facts_seq,
        )
        try:
            decision = check(
                guard_request,
                envelope=envelope,
                view=view,
                state=self.state(),
                ceilings=self.ceilings,
                steps=self.steps,
                canary=self.canary.state(),
                cited_facts=cited,
                mark_history=self.market.history(),
            )
        except (GuardInputError, KeyError):
            return GateEffect.RISK_INCREASING, GuardCode.VIEW_STALE
        if decision.verdict is Verdict.PASS:
            return decision.effect, None
        code = decision.code or GuardCode.VIEW_STALE
        if kind_of(code) is RefusalKind.CATEGORICAL:
            self.canary.refusal(code, view.clock.now_ns)
        return decision.effect, code

    def decide(
        self, request: wire.WriteRequest, canonical: allow.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        """The gate's Guard seam (server.py): GR-1's verdict on one of core's writes."""
        try:
            guard_request = map_request(request, canonical, self._context(request))
        except (MapGapError, GuardInputError):
            return GateEffect.RISK_INCREASING, GuardCode.VIEW_STALE
        return self.judge(guard_request, request.envelope)

    def decide_move(
        self, new_stop: wire.WriteRequest, cancel_client_id: str
    ) -> tuple[GateEffect, GuardCode | None]:
        """The gate's MoveGuard seam (verbs.py): G14 (6) on the whole move, once."""
        try:
            ctx = self._context(new_stop)
            canonical = allow.build(
                new_stop.venue,
                new_stop.segment,
                new_stop.endpoint_id,
                new_stop.params,
                minter=allow.Minter.CORE,
            )
            placed = map_request(new_stop, canonical, ctx)
        except (
            MapGapError,
            GuardInputError,
            allow.AllowlistRefusedError,
            allow.AllowlistDataError,
        ):
            return GateEffect.RISK_INCREASING, GuardCode.VIEW_STALE
        if placed.conditional is None:
            return GateEffect.RISK_INCREASING, GuardCode.FORM
        # The move is judged with new_stop as it will stand: gate.replace_stop cancels the old
        # stop only after the new one is ACKED (G14 (6)), so it counts as acknowledged here.
        move = replace(
            placed,
            action=Action.REPLACE_STOP,
            target=cancel_client_id,
            side=ctx.holding_side,
            conditional=replace(placed.conditional, acknowledged=True),
        )
        return self.judge(move, new_stop.envelope)

    # --- the gate's OrderView ------------------------------------------------------------------

    def order(self, key: WriteKey) -> OrderFacts | None:
        with self._lock:
            item = self.venues.get(Venue(key.venue))
            record = None if item is None else item.orders.get(key.client_id)
            if record is None:
                return None
            return OrderFacts(
                state=record.state, risk_increasing_entry=record.risk_increasing_entry
            )

    # --- events --------------------------------------------------------------------------------

    def leverage_push(
        self, venue: Venue, symbol: str, value: int, at_ns: int
    ) -> LeverageEvent | None:
        """A private-stream leverage push (Binance ACCOUNT_CONFIG_UPDATE ac.l)."""
        with self._lock:
            return self.leverage.push(venue, symbol, value, at_ns)

    def reads_landed(self, venue: Venue) -> bool:
        """GV-0 rule 2: after a fresh read sbox journals v's snapshot (E_v, E_v^day, R_v, A_v at
        the read's mark, the open count, F_used). Returns False (nothing journaled) while the
        venue is not fresh."""
        clock = self._clock()
        with self._lock:
            item = self.venues[venue]
            view = self._venue_view(item, None, clock)
            if not view.fresh:
                return False
            f_v = self.ceilings.f_v.get(venue, Decimal(0))
            at_risk = venue_at_risk(
                view,
                f_v=f_v,
                a=self.ceilings.slippage_allowance,
                now_ns=clock.now_ns,
                q24_usd=self.switches.q24_usd,
            )
            fast = sum((p.w_usd for p in view.pending if p.arming), Decimal(0))
            item.journal_snapshot(at_risk, fast, clock.now_ns)
            return True

    def binance_event(self, payload: bytes | str, at_ns: int) -> LeverageEvent | None:
        """One frame of sbox's own Binance user stream (its own listenKey), the event view:
        ACCOUNT_CONFIG_UPDATE ac.l feeds L_g (a FOREIGN change asks for a position read);
        ORDER_TRADE_UPDATE of one of OUR client ids feeds the order view and the fills (a fill
        that is not reduce-only grows the position and restarts B1's 10 s). A frame that does
        not decode is dropped: the view then ages and G3 fails closed."""
        try:
            document: object = json.loads(payload)
        except ValueError:
            return None
        if not isinstance(document, dict):
            return None
        item = self.venues.get(Venue.BINANCE)
        if item is None:
            return None
        with self._lock:
            item.stream_alive(at_ns)
            kind = document.get("e")
            if kind == "ACCOUNT_CONFIG_UPDATE":
                return self._binance_config(document, at_ns)
            if kind == "ORDER_TRADE_UPDATE":
                self._binance_order(item, document, at_ns)
        return None

    def _binance_config(self, document: Mapping[str, object], at_ns: int) -> LeverageEvent | None:
        config = document.get("ac")
        if not isinstance(config, dict):
            return None
        symbol, value = config.get("s"), config.get("l")
        if not isinstance(symbol, str) or isinstance(value, bool) or not isinstance(value, int):
            return None
        return self.leverage.push(Venue.BINANCE, symbol, value, at_ns)

    @staticmethod
    def _binance_order(item: VenueRuntime, document: Mapping[str, object], at_ns: int) -> None:
        order = document.get("o")
        if not isinstance(order, dict):
            return
        client, symbol, state = order.get("c"), order.get("s"), order.get("X")
        if not (isinstance(client, str) and isinstance(symbol, str) and isinstance(state, str)):
            return
        known = item.orders.get(client)
        if known is None and client not in item.pending:
            return  # not one of ours: foreign orders are never adopted here
        reduce_only = order.get("R") is True or order.get("cp") is True
        record = OrderRecord(
            symbol=symbol,
            state=state,
            risk_increasing_entry=not reduce_only and order.get("o") == "LIMIT",
            reduce_only=reduce_only,
        )
        filled = order.get("x") == "TRADE"
        if filled:
            item.filled(client, symbol, grew=not reduce_only, at_ns=at_ns)
        item.order_state(client, record)
