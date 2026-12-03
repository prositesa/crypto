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
from fractions import Fraction
from types import MappingProxyType
from typing import Final, cast

from trader_safebox import venues as allow
from trader_safebox import wire
from trader_safebox.codes import GuardCode, RefusalKind, kind_of
from trader_safebox.consent.permissions import PermissionBook
from trader_safebox.gate.journal import WriteKey
from trader_safebox.gate.server import OrderFacts
from trader_safebox.guard.accounting import (
    ArmingDay,
    FastHeld,
    KrakenFlex,
    Leg,
    PoolBalance,
    adverse_rate_exact,
    daily_headroom,
    drawdown_headroom,
    fast_used,
    leg_notional,
    venue_equity,
    venue_total_headroom,
    w_exact_legs,
)
from trader_safebox.guard.canary import CanaryBook
from trader_safebox.guard.closed_results import Instrument as EconomicInstrument
from trader_safebox.guard.cover import (
    Conditional,
    HeldPosition,
    StopExecution,
    StopKind,
    TriggerSource,
    x_pos,
)
from trader_safebox.guard.latches import LatchMachine, VenueCondition
from trader_safebox.guard.leverage import LeverageBook, LeverageEvent
from trader_safebox.guard.market import MarketBook
from trader_safebox.guard.money import GuardInputError, Side, exact_decimal, rational, up, whole
from trader_safebox.guard.nav import NavLedger
from trader_safebox.guard.position_risk import ProtectionTerms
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
from trader_safebox.guard.steps import LadderState, VenueLoss
from trader_safebox.wire import (
    AuthorityKind,
    CeilingKey,
    CeilingView,
    Family,
    GateEffect,
    Ladder,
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
"""A state push of the private stream within this long counts for the cadence (G3: 5 s)."""
RESTORE_APART_NS: Final = 10 * NS_PER_SECOND
"""G3: after an unclean restart, two full reads of THAT venue at least 10 s apart."""
EQUITY_EXPOSED_NS: Final = 10 * NS_PER_SECOND
EQUITY_FLAT_NS: Final = 120 * NS_PER_SECOND
MAKER_QUIET_NS: Final = 150_000_000
"""6.D G15: no KR-W4/KR-W5 within 150 ms of an own request or trigger on a protected market."""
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
    mark: Decimal | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EquityRead:
    """The collateral pools (or the Kraken flex record) and any other asset seen."""

    pools: tuple[PoolBalance, ...]
    flex: KrakenFlex | None
    other_assets: frozenset[str]


@dataclass(frozen=True, slots=True)
class AccountValuation:
    """The guard's own wallet and marked equity in one accepted native read."""

    at_ns: int
    wallet: Fraction
    equity: Decimal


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


def parse_positions(venue: Venue, body: bytes | str) -> tuple[PositionRead, ...]:  # noqa: C901, PLR0912 -- Validate each of the four original venue formats in one complete position read.
    """The open positions of one venue from its own signed read (zero rows dropped)."""
    fields = POSITION_FIELDS[venue]
    document = _document(body)
    if venue is Venue.BYBIT:
        result = _walk(document, ("result",))
        if not isinstance(result, dict) or result.get("nextPageCursor") != "":
            raise ViewError("the position read is not a complete native page")
    found: list[PositionRead] = []
    symbols: set[str] = set()
    for row in _rows(document, fields.rows):
        symbol = row.get(fields.symbol)
        if not isinstance(symbol, str) or not symbol:
            raise ViewError("a position names its symbol")
        if venue is Venue.BINANCE and row.get("positionSide") != "BOTH":
            raise ViewError("the position side is not one-way")
        if venue is Venue.BYBIT and (
            type(row.get("positionIdx")) is not int or row["positionIdx"] != 0
        ):
            raise ViewError("the position index is not one-way")
        if venue is Venue.OKX and row.get("posSide") != "net":
            raise ViewError("the position side is not net")
        qty = _required(row, fields.qty)
        if fields.side is not None and qty < 0:
            raise ViewError("a position's unsigned size is negative")
        side = _side(fields, row, qty)
        if qty == 0 or side is None:
            continue
        if symbol in symbols:
            raise ViewError("a position read repeats an open symbol")
        symbols.add(symbol)
        entry = _required(row, fields.entry)
        if entry <= 0:
            raise ViewError("an open position needs a positive entry")
        leverage = _number(row, fields.leverage)
        mode_text = None if fields.margin_mode is None else row.get(fields.margin_mode)
        mode = None
        if fields.margin_mode is not None:
            mode = MarginMode.ISOLATED if mode_text == fields.isolated else MarginMode.CROSSED
        liquidation = _number(row, fields.liquidation)
        mark_field = {
            Venue.BINANCE: "markPrice",
            Venue.BYBIT: "markPrice",
            Venue.OKX: "markPx",
        }.get(venue)
        mark = _number(row, mark_field)
        if mark is not None and mark <= 0:
            raise ViewError("a position mark is positive")
        found.append(
            PositionRead(
                symbol=symbol,
                side=side,
                qty=abs(qty),
                entry=entry,
                liquidation=None if liquidation is None or liquidation <= 0 else liquidation,
                margin_usd=_number(row, fields.margin) or Decimal(0),
                leverage=None if leverage is None else int(leverage),
                margin_mode=mode,
                mark=mark,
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
# The Kraken guard inputs of 6.D (sbox's own reads and its own balances feed)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExecutionFields:
    """Where the Kraken executions read keeps each field (data; U10 field facts)."""

    rows: tuple[str | int, ...] = ("elements",)
    execution: tuple[str | int, ...] = ("event", "execution", "execution")
    timestamp: str = "timestamp"
    orders: tuple[str, ...] = ("takerOrder", "makerOrder")
    client: str = "clientId"
    fee_info: str = "feeCalculationInfo"
    percentage: str = "percentageFee"
    fee: str = "fee"
    quantity: str = "quantity"
    price: str = "price"


KRAKEN_EXECUTION_FIELDS: Final = ExecutionFields()
"""GET /api/history/v3/executions (history pool): one row per execution."""
FEE_CROSS_CHECK: Final = Decimal("0.00001")
"""6.D G6K: percentageFee cross-checked against abs(fee) / (qty x price) within 0.1 bps."""
KRAKEN_LOG_FIELDS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "rows": "logs",
        "id": "id",
        "info": "info",
        "account": "margin_account",
        "asset": "asset",
        "old": "old_balance",
        "new": "new_balance",
    }
)
"""GET /api/history/v3/account-log (sort=asc, from = last booked id + 1, count 25)."""
KRAKEN_FLEX_ACCOUNT: Final = "flex"
KRAKEN_SPOT_SIDE: Final = frozenset(
    {"spot trade", "spot fee credit", "margin trade", "margin position settlement",
     "loan transfer"}
)  # fmt: skip
"""6.D SPOT-SIDE rows: on the flex wallet, a second trigger of the Unified Wallet rule."""
KRAKEN_FX_SYMBOL: Final = "PF_USDTUSD"
KRAKEN_INSTRUMENT_FIELDS: Final[Mapping[str, str]] = MappingProxyType(
    {"rows": "instruments", "symbol": "symbol", "maker": "makerProtectionMillis"}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AccountLogRow:
    """One Kraken account-log row as the guard's ledger reads it."""

    row_id: int
    info: str
    margin_account: str
    asset: str
    change: Decimal


def _own_client_id(client_id: str) -> bool:
    """A client id sbox signed (P5's OWN_CLIENT_ID_RE, the guard roles included)."""
    return allow.OWN_CLIENT_ID_RE.fullmatch(client_id) is not None


def _own_fill(execution: Mapping[str, object], own: Callable[[str], bool]) -> bool:
    names = KRAKEN_EXECUTION_FIELDS
    for side in names.orders:
        order = execution.get(side)
        client = order.get(names.client) if isinstance(order, dict) else None
        if isinstance(client, str) and own(client):
            return True
    return False


def parse_kraken_fee(body: bytes | str, own: Callable[[str], bool]) -> Decimal | None:
    """G6K: the fee rate of the newest sbox-signed Kraken fill (its own executions read), the
    stricter of percentageFee and abs(fee) / (qty x price) when they differ by more than 0.1 bps.
    None when the read holds no fill of ours. Never core's data."""
    names = KRAKEN_EXECUTION_FIELDS
    newest: tuple[Decimal, Decimal] | None = None
    for row in _rows(_document(body), names.rows):
        try:
            execution = _walk(row, names.execution)
        except ViewError:
            continue  # another event kind of the history feed
        if not isinstance(execution, dict) or not _own_fill(execution, own):
            continue
        info = execution.get(names.fee_info)
        if not isinstance(info, dict):
            raise ViewError("an own Kraken fill carries feeCalculationInfo")
        rate = abs(_required(info, names.percentage))
        fee = _number(execution, names.fee)
        quantity = _number(execution, names.quantity)
        price = _number(execution, names.price)
        if fee is not None and quantity and price:
            measured = abs(fee) / (abs(quantity) * price)
            if abs(measured - rate) > FEE_CROSS_CHECK:
                rate = max(rate, measured)
        stamp = _required(execution, names.timestamp)
        if newest is None or stamp >= newest[0]:
            newest = (stamp, rate)
    return None if newest is None else newest[1]


def parse_kraken_account_log(body: bytes | str) -> tuple[AccountLogRow, ...]:
    """The account-log rows of one page, in id order."""
    names = KRAKEN_LOG_FIELDS
    found: list[AccountLogRow] = []
    for row in _rows(_document(body), (names["rows"],)):
        row_id, info = row.get(names["id"]), row.get(names["info"])
        account, asset = row.get(names["account"]), row.get(names["asset"])
        if isinstance(row_id, bool) or not isinstance(row_id, int):
            raise ViewError("an account-log row has an integer id")
        if not (isinstance(info, str) and isinstance(account, str) and isinstance(asset, str)):
            raise ViewError("an account-log row names its info, account and asset")
        change = (_number(row, names["new"]) or Decimal(0)) - (
            _number(row, names["old"]) or Decimal(0)
        )
        found.append(
            AccountLogRow(
                row_id=row_id, info=info, margin_account=account, asset=asset, change=change
            )
        )
    return tuple(sorted(found, key=lambda r: r.row_id))


def parse_kraken_fx(body: bytes | str) -> Decimal:
    """p: the guard's own read of PF_USDTUSD indexPrice (GET /derivatives/api/v3/tickers)."""
    for row in _rows(_document(body), ("tickers",)):
        if row.get("symbol") == KRAKEN_FX_SYMBOL:
            price = _required(row, "indexPrice")
            if price <= 0:
                raise ViewError("indexPrice is positive")
            return price
    raise ViewError("the tickers read carries PF_USDTUSD")


def parse_kraken_maker_protected(body: bytes | str) -> frozenset[str]:
    """The maker-protected markets (makerProtectionMillis > 0) of the instruments read."""
    names = KRAKEN_INSTRUMENT_FIELDS
    found: set[str] = set()
    for row in _rows(_document(body), (names["rows"],)):
        symbol = row.get(names["symbol"])
        if not isinstance(symbol, str):
            raise ViewError("an instrument names its symbol")
        millis = _number(row, names["maker"])
        if millis is not None and millis > 0:
            found.add(symbol)
    return frozenset(found)


def parse_kraken_pnl_usd(body: bytes | str) -> frozenset[str]:
    """The symbols of the PnL-preference read whose pnlCurrency is USD."""
    found: set[str] = set()
    for row in _rows(_document(body), ("preferences",)):
        symbol, currency = row.get("symbol"), row.get("pnlCurrency")
        if not isinstance(symbol, str) or not isinstance(currency, str):
            raise ViewError("a PnL preference names its symbol and currency")
        if currency == "USD":
            found.add(symbol)
    return frozenset(found)


def kraken_unified(frame: bytes | str) -> bool | None:
    """sbox's own Kraken balances feed: unified_balances at the top level or inside
    flex_futures (None: the frame does not show the field)."""
    try:
        document: object = json.loads(frame)
    except ValueError:
        return None
    if not isinstance(document, dict) or document.get("feed") not in {
        "balances",
        "balances_snapshot",
    }:
        return None
    for holder in (document, document.get("flex_futures")):
        if isinstance(holder, dict) and isinstance(holder.get("unified_balances"), bool):
            return bool(holder["unified_balances"])
    return None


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


@dataclass(frozen=True, slots=True, kw_only=True)
class RealizedClose:
    """One independently owned partial or full exit, net of its allocated fees/funding."""

    row_id: str
    closed_ns: int
    net_usd: Decimal
    arming: bool = False

    def __post_init__(self) -> None:
        if type(self.row_id) is not str or not self.row_id:
            raise ViewError("a realized close has a nonempty identity")
        whole(self.closed_ns, "closed_ns")
        rational(self.net_usd, "closed net")
        if type(self.arming) is not bool:
            raise ViewError("the close's ARMING ownership is boolean")


# ---------------------------------------------------------------------------------------------
# One venue
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolMeta:
    """The guard's own instrument facts of one symbol beyond the rules' Instrument row."""

    family: Family
    coin: str
    instrument: Instrument
    economic: EconomicInstrument | None = None


@dataclass(slots=True)
class OrderRecord:
    """One client id of ours in sbox's own view (signed responses and its private stream)."""

    symbol: str
    state: str
    risk_increasing_entry: bool
    reduce_only: bool


OPEN_ORDER_STATES: Final = frozenset({"NEW", "PARTIALLY_FILLED", "OPEN", "UNTRIGGERED"})


def _scaled(entry: Pending, share: Decimal) -> Pending:
    """A pending entry at ``share`` of its signed quantity (the unfilled remainder)."""
    return replace(
        entry,
        w_usd=entry.w_usd * share,
        f_next_usd=entry.f_next_usd * share,
        notional_usd=entry.notional_usd * share,
    )


@dataclass(slots=True)
class VenueRuntime:
    """One venue's guard state, from sbox's own reads and streams only."""

    venue: Venue
    unrestored: bool = True
    """GV-0: after an unclean start, until two full reads (equity and positions) of this venue
    at least 10 s apart (G3)."""
    restore_first_ns: int | None = None
    round_equity_ns: int | None = None
    round_positions_ns: int | None = None
    switch: VenueSwitchState = VenueSwitchState.STARTED
    switch_reason: str | None = None
    """SI7's durable venue switch, bound by sbx after every act of his consent book: STOPPED
    carries NOT_CONNECTED, HIS_STOP or HUMAN_ONLY_TRIP; STARTED carries None."""
    equity_at_ns: int | None = None
    positions_at_ns: int | None = None
    protect_at_ns: int | None = None
    stream_at_ns: int | None = None
    kraken_margin_at_ns: int | None = None
    pools: tuple[PoolBalance, ...] = ()
    flex: KrakenFlex | None = None
    other_assets: frozenset[str] = frozenset()
    positions: dict[str, PositionRead] = field(default_factory=dict)
    position_revision: int = 0
    ours: set[str] = field(default_factory=set)
    declared: dict[str, Decimal] = field(default_factory=dict)
    stars: dict[str, Decimal] = field(default_factory=dict)
    stops: dict[str, tuple[Conditional, ...]] = field(default_factory=dict)
    uncertain_protect: set[str] = field(default_factory=set)
    grew_at: dict[str, int] = field(default_factory=dict)
    arming: set[str] = field(default_factory=set)
    orders: dict[str, OrderRecord] = field(default_factory=dict)
    unresolved: dict[str, str] = field(default_factory=dict)
    pending: dict[str, Pending] = field(default_factory=dict)
    pending_signed: dict[str, Pending] = field(default_factory=dict)
    """Each pending entry as signed (whole quantity); ``pending`` holds its unfilled share."""
    meta: dict[str, SymbolMeta] = field(default_factory=dict)
    protection_terms: dict[str, ProtectionTerms] = field(default_factory=dict)
    margin_modes: dict[str, MarginMode] = field(default_factory=dict)
    flows: FlowBook = field(default_factory=FlowBook)
    nav: NavLedger | None = None
    day_start_usd: Decimal | None = None
    day_index: int | None = None
    day_unbuilt: bool = False
    """GV-0 rule 5: the venue was not fresh at 00:00, so E_v^day waits for the ledger rebuild by
    time window (``day_rebuilt``); meanwhile the venue counts as not restored (G3 blocked)."""
    last_fresh_ns: int | None = None
    last_fresh_equity_usd: Decimal | None = None
    reference_usd: Decimal | None = None
    realized_day_net_usd: Decimal | None = None
    """Closed net stays unknown until sbox's own complete UTC-day history is rebuilt."""
    realized_closes: dict[str, RealizedClose] = field(default_factory=dict)
    economic_tracking: bool = False
    economic_pending: bool = False
    economic_generation: int = 0
    economic_source_revision: int = 0
    before_wallet_change: AccountValuation | None = None
    economic_start_seq: int = 0
    economic_genesis_allowed: bool = True
    economic_source_pending: bool = False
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
    star_writable: bool = True
    fee_sample: Decimal | None = None
    """G6K: the newest percentageFee of an sbox-signed Kraken fill (its own executions read)."""
    p_last: Decimal | None = None
    p_at_ns: int | None = None
    unified_balances: bool | None = None
    """6.D: sbox's own Kraken balances stream (None: the field was never shown)."""
    separate_wallet_confirmed: bool = False
    """His recorded separate-wallet confirmation (KR19 A5)."""
    spot_side_seen: bool = False
    """A SPOT-SIDE account-log row on the flex wallet (6.D, a second Unified Wallet trigger)."""
    maker_protected: frozenset[str] | None = None
    """The maker-protected Kraken markets from sbox's own instruments read (None: not read)."""
    request_end_ns: int | None = None
    """When an own request or trigger on a maker-protected market last resolved."""
    ledger_last_id: int | None = None
    pnl_usd: set[str] = field(default_factory=set)
    """Kraken symbols whose effective PnL currency is USD (sbox's own read or its KR-W5)."""
    stream_state_at_ns: int | None = None
    """The newest private-stream push that changed pools or positions (ACCOUNT_UPDATE)."""

    @property
    def unified_wallet_clear(self) -> bool:
        """6.D: clear only when the balances stream showed unified_balances false (or he
        confirmed separate wallets) and no SPOT-SIDE row was seen; strict until then."""
        shown_clear = self.unified_balances is False or (
            self.unified_balances is None and self.separate_wallet_confirmed
        )
        return shown_clear and not self.spot_side_seen

    def maker_protected_busy(self, now_ns: int) -> bool:
        """6.D G15: an own request or trigger on ANY maker-protected market is unresolved, or
        resolved within 150 ms; strict (busy) until the instruments read names those markets."""
        if self.venue is not Venue.KRAKEN:
            return False
        markets = self.maker_protected
        if markets is None:
            return True
        if any(symbol in markets for symbol in self.unresolved.values()):
            return True
        if any(r.symbol in markets and r.state in OPEN_ORDER_STATES for r in self.orders.values()):
            return True
        return self.request_end_ns is not None and now_ns - self.request_end_ns < MAKER_QUIET_NS

    # --- reads ---------------------------------------------------------------------------------

    def equity_read(self, read: EquityRead, at_ns: int) -> None:
        self.set_equity(read, at_ns)
        self.round_equity_ns = at_ns
        if read.flex is not None:
            self.kraken_margin_at_ns = at_ns
        self._after_fresh(at_ns)

    def set_equity(self, read: EquityRead, at_ns: int) -> None:
        """Install accepted native balances and invalidate history on wallet changes."""
        before = self._wallet_terms()
        previous = (
            None
            if self.equity_at_ns is None or not self.economic_tracking
            else AccountValuation(self.equity_at_ns, self.wallet_total(), self.equity_basis())
        )
        self.pools, self.flex, self.other_assets = read.pools, read.flex, read.other_assets
        if previous is not None and before != self._wallet_terms():
            self.before_wallet_change = previous
            self.require_economic_source()
        self.equity_at_ns = at_ns

    def positions_read(self, read: tuple[PositionRead, ...], at_ns: int) -> None:
        self.set_positions({item.symbol: item for item in read}, at_ns)
        self.round_positions_ns = at_ns
        self._after_fresh(at_ns)

    def set_positions(self, positions: dict[str, PositionRead], at_ns: int) -> None:
        """Install accepted native positions and invalidate history on inventory changes."""
        before = {(name, row.side, row.qty, row.entry) for name, row in self.positions.items()}
        self.positions = positions
        after = {(name, row.side, row.qty, row.entry) for name, row in self.positions.items()}
        if before != after:
            self.position_revision += 1
        if self.economic_tracking and self.positions_at_ns is not None and before != after:
            self.require_economic_source()
        for symbol in list(self.ours):
            if symbol not in self.positions:
                self.ours.discard(symbol)
                self.grew_at.pop(symbol, None)
        self.positions_at_ns = at_ns

    def protect_read(self, stops: Mapping[str, tuple[Conditional, ...]], at_ns: int) -> None:
        self.stops = dict(stops)
        self.protect_at_ns = at_ns

    def stream_alive(self, at_ns: int) -> None:
        """Any decoded frame of the private stream: the connection lives (never freshness)."""
        self.stream_at_ns = at_ns

    def stream_state(self, at_ns: int) -> None:
        """A push that changed pools or positions: their ages restart from its own time."""
        self.stream_state_at_ns = at_ns

    def _restored(self) -> None:
        """G3: one full round is one equity and one positions read after the previous round;
        UNRESTORED clears at the second round completed at least 10 s after the first."""
        if self.round_equity_ns is None or self.round_positions_ns is None:
            return
        done = max(self.round_equity_ns, self.round_positions_ns)
        self.round_equity_ns = self.round_positions_ns = None
        if self.restore_first_ns is None:
            self.restore_first_ns = done
        elif done - self.restore_first_ns >= RESTORE_APART_NS:
            self.unrestored = False

    def _fresh_limit_ns(self) -> int:
        return EQUITY_EXPOSED_NS if (self.ours or self.pending) else EQUITY_FLAT_NS

    def _wallet_terms(self) -> tuple[object, ...]:
        if self.flex is not None:
            return (self.flex.balance_value,)
        return tuple(sorted((pool.pool_id, pool.wallet_usd) for pool in self.pools))

    def require_economic_source(self) -> None:
        """A real fill, cash or position change awaits its own independent history result."""
        self.economic_source_revision += 1
        self.economic_source_pending = True
        self.realized_day_net_usd = None
        self.mark_economic()

    def _advance_nav(self, equity: Decimal) -> bool:
        if self.economic_source_pending:
            return False
        if self.nav is None:
            if not self.economic_genesis_allowed:
                return False
            self.nav = NavLedger.activate(equity)
        else:
            self.nav = self.nav.read(equity)
        return True

    def _after_fresh(self, at_ns: int) -> None:
        if self.equity_at_ns is None or self.positions_at_ns is None:
            return
        if self.unrestored:
            self._restored()
        # E_v as the guard counts it: an unclassified deposit stays held back (never PnL).
        equity = self.equity_basis() - self.flows.held_usd
        if at_ns - min(self.equity_at_ns, self.positions_at_ns) > self._fresh_limit_ns():
            return
        before = (self.nav, self.day_index, self.day_start_usd, self.reference_usd)
        if not self._advance_nav(equity):
            return  # existing signed placements without their economic checkpoint stay unknown
        if self.reference_usd is None:
            self.reference_usd = equity
        day = at_ns // DAY_NS
        if self.day_index is None:
            self.day_index, self.day_start_usd = day, equity
        elif self.day_index != day:
            midnight = day * DAY_NS
            previous = self.last_fresh_ns
            spanned = (
                previous is not None
                and not self.unrestored
                and 0 < midnight - previous <= self._fresh_limit_ns()
                and at_ns - midnight <= self._fresh_limit_ns()
            )
            self.day_index = day
            self.realized_day_net_usd = None
            self.arming_day = ArmingDay(
                realized_pnl_usd=Decimal(0), fees_usd=Decimal(0), funding_usd=Decimal(0)
            )
            self.realized_closes = {
                key: row
                for key, row in self.realized_closes.items()
                if row.closed_ns // DAY_NS == day
            }
            if spanned and self.last_fresh_equity_usd is not None:
                # Fresh across 00:00: E_v^day is the last read before it (never later, so a
                # loss after that read counts today).
                self.day_start_usd, self.day_unbuilt = self.last_fresh_equity_usd, False
            else:
                self.day_start_usd, self.day_unbuilt = None, True
        # A missed midnight keeps that day's base unknown. Its later fresh reads
        # still provide the original pre-midnight observation for the following day.
        if self.last_fresh_ns is None or at_ns >= self.last_fresh_ns:
            self.last_fresh_ns, self.last_fresh_equity_usd = at_ns, equity
        if before != (self.nav, self.day_index, self.day_start_usd, self.reference_usd):
            self.mark_economic()

    def mark_economic(self) -> None:
        """A real economic state change waits for its external FULL owner before admission."""
        if self.economic_tracking:
            self.economic_generation += 1
            self.economic_pending = True

    def day_rebuilt(self, day_index: int, day_start_usd: Decimal) -> None:
        """GV-0 rule 5: the ledger rebuilt E_v^day of ``day_index`` by time window."""
        if self.day_index == day_index:
            self.day_start_usd, self.day_unbuilt = day_start_usd, False
            self.mark_economic()

    def restore_realized_day(
        self, day_index: int, rows: tuple[RealizedClose, ...], *, covered_through_ns: int
    ) -> None:
        """Apply a complete own-ledger UTC-day prefix, retaining newer completed exits.

        The venue reader must prove complete pagination and ownership before calling this.
        A partial page or a wallet delta cannot establish that a missing closed result is zero.
        """
        whole(day_index, "day_index")
        whole(covered_through_ns, "covered_through_ns")
        if covered_through_ns // DAY_NS != day_index or self.day_index != day_index:
            raise ViewError("realized history belongs to the current UTC day")
        combined: dict[str, RealizedClose] = {}
        for row in rows:
            if row.closed_ns // DAY_NS != day_index or row.closed_ns > covered_through_ns:
                raise ViewError("a close lies outside the proven history prefix")
            if row.row_id in combined and combined[row.row_id] != row:
                raise ViewError("a close identity changed in history")
            combined[row.row_id] = row
        for key, previous in self.realized_closes.items():
            if previous.closed_ns // DAY_NS != day_index:
                continue
            if previous.closed_ns <= covered_through_ns:
                if combined.get(key) != previous:
                    raise ViewError("complete history omitted or changed an observed close")
            else:
                combined[key] = previous
        self.realized_closes = combined
        self._sum_realized()
        self.mark_economic()

    def record_realized_close(self, row: RealizedClose) -> None:
        """One own completed partial/full exit; replay is idempotent and conflicts stay visible."""
        if self.day_index is None or row.closed_ns // DAY_NS != self.day_index:
            raise ViewError("the realized close belongs to the current UTC day")
        prior = self.realized_closes.get(row.row_id)
        if prior is not None and prior != row:
            raise ViewError("the realized close identity changed")
        self.realized_closes[row.row_id] = row
        if self.realized_day_net_usd is not None:
            self._sum_realized()
        self.mark_economic()

    def _sum_realized(self) -> None:
        self.realized_day_net_usd = exact_decimal(
            sum((Fraction(row.net_usd) for row in self.realized_closes.values()), Fraction(0))
        )

    # --- the Kraken guard inputs (6.D) ---------------------------------------------------------

    def kraken_fee_read(self, body: bytes | str) -> None:
        """G6K from sbox's own executions read: the newest fill of OURS sets the sample."""
        sample = parse_kraken_fee(body, _own_client_id)
        if sample is not None:
            self.fee_sample = sample

    def kraken_log_read(self, body: bytes | str) -> int:
        """The account-log ledger: rows after the last booked id; a SPOT-SIDE row on the flex
        wallet trips the Unified Wallet rule. Returns how many new rows were booked."""
        booked = 0
        for row in parse_kraken_account_log(body):
            if self.ledger_last_id is not None and row.row_id <= self.ledger_last_id:
                continue
            if row.margin_account == KRAKEN_FLEX_ACCOUNT and row.info in KRAKEN_SPOT_SIDE:
                self.spot_side_seen = True
                if row.change > 0:
                    self.flows.unclassified(f"kr-log-{row.row_id}", row.change)
            self.ledger_last_id = row.row_id
            booked += 1
        return booked

    def kraken_fx_read(self, body: bytes | str, at_ns: int) -> None:
        self.p_last, self.p_at_ns = parse_kraken_fx(body), at_ns

    def kraken_instruments_read(self, body: bytes | str) -> None:
        self.maker_protected = parse_kraken_maker_protected(body)

    def kraken_pnl_read(self, body: bytes | str) -> None:
        """GET /derivatives/api/v3/pnlpreferences: the symbols whose PnL currency is USD."""
        self.pnl_usd = set(parse_kraken_pnl_usd(body))

    def kraken_pnl_acked(self, symbol: str) -> None:
        """sbox's own KR-W5 (pnlPreference=USD for ``symbol``) was acknowledged."""
        self.pnl_usd.add(symbol)

    def kraken_balances(self, frame: bytes | str) -> None:
        shown = kraken_unified(frame)
        if shown is not None:
            self.unified_balances = shown

    def request_resolved(self, client_id: str, at_ns: int) -> None:
        """An own request's answer arrived (its maker-protection hold, 6.D G15)."""
        self.unresolved.pop(client_id, None)
        self.request_end_ns = at_ns

    def equity_basis(self) -> Decimal:
        """E_v before any adjustment (KRAKEN min(collateralValue, marginEquity))."""
        if self.flex is not None:
            return min(self.flex.collateral_value, self.flex.margin_equity)
        return venue_equity(self.pools)

    def wallet_total(self) -> Fraction:
        """Own native cash, independently of unrealized position valuation."""
        if self.flex is not None:
            return Fraction(self.flex.balance_value)
        return sum((Fraction(pool.wallet_usd) for pool in self.pools), Fraction(0))

    def flow(self, amount_usd: Decimal) -> None:
        """A classified deposit (+) or withdrawal (-): NAV units, E_v^day and R_v move with it."""
        equity = self.equity_basis()
        if self.nav is not None:
            self.nav = self.nav.flow(amount_usd, equity - amount_usd)
        if self.day_start_usd is not None:
            self.day_start_usd += amount_usd
        if self.reference_usd is not None:
            self.reference_usd += amount_usd
        self.mark_economic()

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
        if client_id in self.pending_signed:
            return  # one entry per client id: a second call never counts it twice
        new_pair = entry.symbol not in self.ours and all(
            p.symbol != entry.symbol for p in self.pending.values()
        )
        self.pending[client_id] = entry
        self.pending_signed[client_id] = entry
        self.since = SignedSince(
            w_usd=self.since.w_usd + entry.w_usd,
            arming_w_usd=self.since.arming_w_usd + (entry.w_usd if entry.arming else Decimal(0)),
            new_pairs=self.since.new_pairs + int(new_pair),
        )
        self.journal_pairs += int(new_pair)

    def filled(
        self,
        client_id: str,
        symbol: str,
        *,
        grew: bool,
        at_ns: int,
        unfilled: Decimal | None = None,
    ) -> None:
        """A fill of our own client id (the position becomes ours; a growth restarts B1's 10 s).

        ``unfilled`` is the order's unfilled share after this fill (0..1; None: wholly filled).
        A partial fill keeps the entry pending at its unfilled share until a terminal state, so
        the resting remainder's W and F_next stay in A_v, G8 and the gap terms."""
        entry = self.pending_signed.get(client_id)
        self.ours.add(symbol)
        if entry is not None:
            self.declared[symbol] = entry.declared_stop
            if entry.arming:
                self.arming.add(symbol)
            if unfilled is None or unfilled <= 0:
                self._drop_pending(client_id)
            else:
                self.pending[client_id] = _scaled(entry, min(unfilled, Decimal(1)))
        if grew:
            self.grew_at[symbol] = at_ns

    def _drop_pending(self, client_id: str) -> None:
        self.pending.pop(client_id, None)
        self.pending_signed.pop(client_id, None)

    def entry_unsent(self, client_id: str) -> None:
        """The signed entry was definitively not placed (NOT_SENT or a venue refusal)."""
        self._drop_pending(client_id)

    def order_state(self, client_id: str, record: OrderRecord) -> None:
        self.orders[client_id] = record
        self.unresolved.pop(client_id, None)
        if record.state not in OPEN_ORDER_STATES:
            self._drop_pending(client_id)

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


ROW_FORMS: Final = _FORMS
"""How each placement row names its parts (the guard shell reads its protect rows with it)."""
PLACE_FORMS: Final = _PLACE_FORMS


def conditional_of(form_key: str, params: Mapping[str, str], order_side: Side) -> Conditional:
    """A conditional order in a placement row's own parameter names (MapGapError if not one)."""
    return _conditional(_FORMS[form_key], params, order_side)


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
# sbox's own private-stream pushes (Binance user stream): field maps as data
# ---------------------------------------------------------------------------------------------


class NoticeKind(StrEnum):
    GREW = "GREW"
    """A fill of ours grew a position (B1's 10 s restart and its cover check)."""
    STOP_ENDED = "STOP_ENDED"
    """One of our stops reported a terminal status (B1 trigger (b))."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Notice:
    """What the event view tells the guard shell (B1's triggers)."""

    kind: NoticeKind
    venue: Venue
    symbol: str
    client_id: str | None = None
    status: str | None = None


BINANCE_ACCOUNT_FIELDS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "account": "a",
        "balances": "B",
        "asset": "a",
        "wallet": "wb",
        "positions": "P",
        "symbol": "s",
        "amount": "pa",
        "entry": "ep",
        "isolated_wallet": "iw",
        "margin_type": "mt",
        "position_side": "ps",
    }
)
"""ACCOUNT_UPDATE (USD-M user stream): the changed balances (B) and positions (P)."""
BINANCE_ALGO_FIELDS: Final[Mapping[str, str]] = MappingProxyType(
    {"order": "o", "client": "caid", "symbol": "s", "status": "X"}
)
"""ALGO_UPDATE (the algo service's conditional orders): one of our stops' status."""
ALGO_TERMINAL: Final[Mapping[str, str]] = MappingProxyType(
    {
        "CANCELED": "CANCELED",
        "EXPIRED": "EXPIRED",
        "REJECTED": "REJECTED",
        "TRIGGERED_NOT_FILLED": "TRIGGERED_NOT_FILLED",
    }
)


def _decimal_field(row: Mapping[str, object], name: str) -> Decimal | None:
    value = row.get(name)
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _unfilled_share(order: Mapping[str, object]) -> Decimal:
    """(q - z) / q of an ORDER_TRADE_UPDATE; the whole order when either is missing (strict)."""
    quantity, done = _decimal_field(order, "q"), _decimal_field(order, "z")
    if quantity is None or done is None or quantity <= 0:
        return Decimal(1)
    return max(Decimal(0), (quantity - done) / quantity)


def _binance_account(item: VenueRuntime, document: Mapping[str, object], at_ns: int) -> None:
    """ACCOUNT_UPDATE: apply the changed balances and positions, each stamped with this push.

    A row that does not decode leaves the whole push unapplied (the poll then decides)."""
    names = BINANCE_ACCOUNT_FIELDS
    account = document.get(names["account"])
    if not isinstance(account, dict):
        return
    balances, positions = account.get(names["balances"], []), account.get(names["positions"], [])
    if not isinstance(balances, list) or not isinstance(positions, list):
        return
    pooled = _pushed_balances(item, balances)
    held = _pushed_positions(item, positions)
    if pooled is None or held is None:
        return
    if balances:
        pools, assets = pooled
        item.set_equity(EquityRead(pools=pools, flex=item.flex, other_assets=assets), at_ns)
    if positions:
        item.set_positions(held, at_ns)
    if balances or positions:
        item.stream_state(at_ns)


def _pushed_balances(
    item: VenueRuntime, balances: list[object]
) -> tuple[tuple[PoolBalance, ...], frozenset[str]] | None:
    names = BINANCE_ACCOUNT_FIELDS
    pools = {pool.pool_id: pool for pool in item.pools}
    others = set(item.other_assets)
    for row in balances:
        asset = row.get(names["asset"]) if isinstance(row, dict) else None
        wallet = None if not isinstance(row, dict) else _decimal_field(row, names["wallet"])
        if not isinstance(asset, str) or wallet is None:
            return None
        if asset not in STABLE_POOLS:
            (others.add if wallet != 0 else others.discard)(asset)
            continue
        pool_id = f"{item.venue.value}.{asset}"
        old = pools.get(pool_id)
        unrealized = Decimal(0) if old is None else old.margin_balance_usd - old.wallet_usd
        pools[pool_id] = PoolBalance(
            pool_id=pool_id, wallet_usd=wallet, margin_balance_usd=wallet + unrealized
        )
    return tuple(pools.values()), frozenset(others)


def _pushed_positions(
    item: VenueRuntime, positions: list[object]
) -> dict[str, PositionRead] | None:
    names = BINANCE_ACCOUNT_FIELDS
    held = dict(item.positions)
    for row in positions:
        if not isinstance(row, dict) or row.get(names["position_side"], "BOTH") != "BOTH":
            return None
        symbol, amount = row.get(names["symbol"]), _decimal_field(row, names["amount"])
        entry = _decimal_field(row, names["entry"])
        if not isinstance(symbol, str) or amount is None or entry is None:
            return None
        if amount == 0:
            held.pop(symbol, None)
            continue
        side = Side.LONG if amount > 0 else Side.SHORT
        old_read = held.get(symbol)
        mode_text = str(row.get(names["margin_type"], "")).lower()
        held[symbol] = PositionRead(
            symbol=symbol,
            side=side,
            qty=abs(amount),
            entry=entry,
            liquidation=old_read.liquidation if old_read and old_read.side is side else None,
            margin_usd=_decimal_field(row, names["isolated_wallet"]) or Decimal(0),
            leverage=None,
            margin_mode=MarginMode.ISOLATED if mode_text == "isolated" else MarginMode.CROSSED,
        )
    return held


def _binance_algo(
    item: VenueRuntime, document: Mapping[str, object], notices: list[Notice]
) -> None:
    """ALGO_UPDATE of one of OUR stops: a terminal status removes it from the stops and is B1's
    trigger (b). A new stop is not added from a push (the protect poll adds it with its terms)."""
    names = BINANCE_ALGO_FIELDS
    order = document.get(names["order"])
    if not isinstance(order, dict):
        return
    client, symbol, status = (
        order.get(names["client"]),
        order.get(names["symbol"]),
        order.get(names["status"]),
    )
    if not (isinstance(client, str) and isinstance(symbol, str) and isinstance(status, str)):
        return
    stops = item.stops.get(symbol, ())
    known_stop = any(stop.client_id == client for stop in stops)
    guard_stop = symbol in item.ours and client.startswith("gps") and _own_client_id(client)
    terminal = ALGO_TERMINAL.get(status)
    if terminal is None or not (known_stop or guard_stop):
        return
    item.order_state(
        client,
        OrderRecord(symbol=symbol, state=terminal, risk_increasing_entry=False, reduce_only=True),
    )
    item.stops[symbol] = tuple(stop for stop in stops if stop.client_id != client)
    notices.append(
        Notice(
            kind=NoticeKind.STOP_ENDED,
            venue=item.venue,
            symbol=symbol,
            client_id=client,
            status=terminal,
        )
    )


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
        self.notices: list[Notice] = []
        self._clock = clock
        self._human_start_sequences: dict[Venue, int] = {}
        self._human_switch_sequences: dict[Venue, int] = {}
        self._entry_recorder: Callable[[wire.WriteRequest, Pending], None] | None = None

    # --- the view ------------------------------------------------------------------------------

    def view_clock(self) -> CorrectedClock:
        """The guard's one time base (exchange-corrected UTC)."""
        return self._clock()

    def locked(self) -> threading.RLock:
        """The runtime's lock, for a shell applying a read to a venue's state."""
        return self._lock

    def note_user_start(self, venue: Venue, sequence: int) -> None:
        """An explicit committed START intent, retained until the FULL economic owner applies it."""
        whole(sequence, "start sequence")
        with self._lock:
            if sequence >= self._human_switch_sequences.get(venue, 0):
                self._human_start_sequences[venue] = sequence
                self._human_switch_sequences[venue] = sequence

    def cancel_user_start(self, venue: Venue, sequence: int) -> None:
        """A later durable STOP/switch replaces any uncompleted earlier START intent."""
        whole(sequence, "switch sequence")
        with self._lock:
            if sequence >= self._human_switch_sequences.get(venue, 0):
                self._human_start_sequences[venue] = 0
                self._human_switch_sequences[venue] = sequence

    def pending_user_start(self, venue: Venue) -> int:
        with self._lock:
            return self._human_start_sequences.get(venue, 0)

    def bind_entry_recorder(self, recorder: Callable[[wire.WriteRequest, Pending], None]) -> None:
        """The existing signed-entry owner commits original lineage before the socket send."""
        self._entry_recorder = recorder

    def _freshness(self, item: VenueRuntime, symbol: str | None, now_ns: int) -> VenueFreshness:
        exposed = bool(item.ours or item.pending)
        # Each state's age is that of its own newest refresh: a poll, or a stream push that
        # actually changed it (ACCOUNT_UPDATE for pools and positions). A live connection alone
        # never makes a state fresh, and stops keep their poll age (no sequence on the stream).
        equity_age = _age_ms(item.equity_at_ns, now_ns)
        positions_age = _age_ms(item.positions_at_ns, now_ns)
        protect_age = _age_ms(item.protect_at_ns, now_ns)
        mark, funding = self._venue_marks(item, symbol, now_ns)
        return VenueFreshness(
            equity_age_ms=equity_age,
            positions_age_ms=positions_age,
            protect_age_ms=protect_age,
            exposed=exposed,
            mark=mark,
            funding_age_ms=funding,
            needs_funding=True,
            unrestored=(
                item.unrestored
                or item.day_unbuilt
                or item.economic_pending
                or item.economic_source_pending
                or (
                    item.economic_tracking
                    and symbol is not None
                    and (symbol not in item.meta or item.meta[symbol].economic is None)
                )
            ),
            journal_writable=item.journal_writable and item.star_writable,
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
            and not item.day_unbuilt
            and not item.economic_pending
            and not item.economic_source_pending
            and item.nav is not None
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
                maker_protected_busy=item.maker_protected_busy(now),
                pnl_usd_symbols=frozenset(item.pnl_usd),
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
            switch_reason=item.switch_reason,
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
            realized_day_net_usd=item.realized_day_net_usd,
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
            if self._observe_controls(venues, clock):
                venues = {
                    v: self._venue_view(self.venues[v], symbol if v is venue else None, clock)
                    for v in venues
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

    def _observe_controls(self, venues: Mapping[Venue, VenueView], clock: CorrectedClock) -> bool:
        """Observe each venue's actual fresh terms under the runtime lock, without I/O."""
        if not clock.trusted():
            return False
        conditions: dict[Venue, VenueCondition] = {}
        losses: dict[Venue, VenueLoss | None] = {}
        for venue, item in venues.items():
            if not item.fresh:
                continue
            equity = exact_decimal(
                Fraction(self.venues[venue].equity_basis()) + Fraction(item.equity_adjustment_usd)
            )
            net = item.realized_day_net_usd
            daily = (
                None
                if net is None
                else daily_headroom(
                    step=min(
                        self.steps.step(venue, Ladder.DAILY_LOSS),
                        cast("Decimal", self.ceilings.values[CeilingKey.DAILY_LOSS]),
                    ),
                    day_start=item.day_start_usd,
                    realized_net=net,
                )
            )
            drawdown = drawdown_headroom(
                equity=equity,
                step=min(
                    self.steps.step(venue, Ladder.DRAWDOWN),
                    cast("Decimal", self.ceilings.values[CeilingKey.DRAWDOWN_FLATTEN]),
                ),
                hwm_nav=item.nav.hwm_nav,
                units=item.nav.units,
            )
            held = tuple(
                FastHeld(
                    x_pos_usd=x_pos(
                        holding.position,
                        f_v=self.ceilings.f_v[venue],
                        a=self.ceilings.slippage_allowance,
                        now_ns=clock.now_ns,
                    ),
                    arming=holding.arming,
                )
                for holding in item.holdings
            )
            fast_step = min(
                self.steps.step(venue, Ladder.FAST),
                cast("Decimal", self.ceilings.values[CeilingKey.FAST_DAILY_LOSS]),
            )
            fast = Fraction(fast_step) * Fraction(item.day_start_usd)
            fast -= Fraction(fast_used(day=item.arming_day, held=held))
            conditions[venue] = VenueCondition(
                daily_headroom=daily,
                drawdown_headroom=drawdown,
                total_headroom=venue_total_headroom(
                    equity=equity,
                    high_equity=item.nav.total_hwm_equity(),
                    total_loss=cast("Decimal", self.ceilings.values[CeilingKey.TOTAL_LOSS]),
                ),
                fast_headroom=exact_decimal(fast),
                fresh=True,
                estimated=item.estimated,
                flat=not item.holdings and not item.pending and not item.unresolved,
            )
            losses[venue] = (
                None
                if net is None or item.day_start_usd <= 0
                else VenueLoss(
                    day_loss=up(max(Fraction(0), -Fraction(net)) / Fraction(item.day_start_usd)),
                    drawdown=item.nav.drawdown(equity),
                )
            )
        observed, fired = self.latches.observe(
            conditions=conditions,
            total_headroom=Decimal(0),
            fast_total_headroom=Decimal(0),
            every_venue_fresh=False,
            any_without_snapshot=False,
            now_ns=clock.now_ns,
            rest_s=int(self.ceilings.values[CeilingKey.DRAWDOWN_REST_S]),
        )
        observed, rebased = observed.expire(clock, conditions=conditions)
        changed = observed != self.latches
        previous_latches = self.latches
        self.latches = observed
        for event in fired:
            self.steps = self.steps.reset(event.reset, event.venue, losses, clock.now_ns)
        for venue in rebased:
            runtime = self.venues[venue]
            if runtime.nav is not None:
                runtime.nav = runtime.nav.rebase(
                    exact_decimal(
                        Fraction(runtime.equity_basis()) - Fraction(runtime.flows.held_usd)
                    )
                )
        for venue, runtime in self.venues.items():
            if previous_latches.venues.get(venue) != observed.venues.get(venue) or venue in rebased:
                runtime.mark_economic()
        return changed or bool(fired) or bool(rebased)

    def resume_total(self, venue: Venue) -> bool:
        """His explicit per-venue resume; fresh own facts and a trusted clock are required."""
        clock = self._clock()
        with self._lock:
            runtime = self.venues.get(venue)
            if runtime is None or runtime.nav is None or not clock.trusted():
                return False
            view = self._venue_view(runtime, None, clock)
            if not view.fresh:
                return False
            latches, accepted = self.latches.clear_total(clock, venue=venue)
            if not accepted:
                return False
            equity = exact_decimal(
                Fraction(runtime.equity_basis()) - Fraction(runtime.flows.held_usd)
            )
            runtime.nav = runtime.nav.resume_total(equity)
            self.latches = latches
            runtime.mark_economic()
            return True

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

    # --- the gate's SignedEntries (journal first, then this, then the signature) ----------------

    def pending_of(
        self, request: wire.WriteRequest, canonical: allow.CanonicalRequest
    ) -> Pending | None:
        """The PENDING term of an admitted RISK_INCREASING entry: W of the new leg at its
        declared stop, F_next at the guard's own mark and rates, the entry notional. None for a
        write that adds no pending entry (a reduce-only order, a stop, a cancel, a setting)."""
        envelope = request.envelope
        if envelope is None or envelope.effect is not GateEffect.RISK_INCREASING:
            return None
        with self._lock:
            try:
                ctx = self._context(request)
                mapped = map_request(request, canonical, ctx)
            except (MapGapError, GuardInputError):
                return None
            if mapped.action is not Action.ENTRY or mapped.reduce_only or mapped.side is None:
                return None
            if mapped.price is None or mapped.size is None or envelope.declared_stop is None:
                return None
            item = self.venues[request.venue]
            meta = item.meta.get(mapped.symbol)
            contract = None if meta is None else meta.instrument.contract_size
            leg = Leg(price=mapped.price, size=mapped.size, contract_size=contract)
            f_v = self.ceilings.f_v.get(request.venue, Decimal(0))
            w = w_exact_legs(
                (leg,),
                stop=envelope.declared_stop,
                f_v=f_v,
                a=self.ceilings.slippage_allowance,
            )
            market = self.market.market(request.venue, mapped.symbol, self._clock().now_ns)
            if market is None:
                raise GuardInputError("no guard market view of the symbol")  # nothing is signed
            notional = leg_notional(leg, Fraction(market.mark))
            rate = adverse_rate_exact(mapped.side, market.predicted_rate, market.last_rate)
            leverage = (
                envelope.target_leverage
                or self.leverage.in_force(request.venue, mapped.symbol).value
                or 1
            )
            return Pending(
                symbol=mapped.symbol,
                side=mapped.side,
                pool_id=item._pool_of(),  # noqa: SLF001 - the venue's own pool rule
                w_usd=up(w),
                f_next_usd=up(notional * rate),
                notional_usd=up(notional),
                leverage=leverage,
                arming=envelope.authority_kind is AuthorityKind.ARMING,
                declared_stop=envelope.declared_stop,
                inverse=contract is not None,
            )

    def entry_signing(self, request: wire.WriteRequest, canonical: allow.CanonicalRequest) -> None:
        """The gate journaled an admitted write and is about to sign it: an entry is PENDING in
        A_v from now on (GV-0 "since" included), before any byte leaves."""
        entry = self.pending_of(request, canonical)
        if entry is None:
            return
        with self._lock:
            self.venues[request.venue].entry_signed(request.client_id, entry)
        try:
            if self._entry_recorder is not None:
                self._entry_recorder(request, entry)
        except BaseException:
            with self._lock:
                self.venues[request.venue].entry_unsent(request.client_id)
            raise

    def entry_answered(self, request: wire.WriteRequest, *, placed: bool | None) -> None:
        """The signed write's answer: False (NOT_SENT or a venue refusal) drops the pending
        entry; True or None (indeterminate) keeps it until sbox's own view resolves it."""
        if placed is not False:
            return
        with self._lock:
            item = self.venues.get(request.venue)
            if item is not None:
                item.entry_unsent(request.client_id)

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
                self._binance_order(item, document, at_ns, self.notices)
            elif kind == "ACCOUNT_UPDATE":
                _binance_account(item, document, at_ns)
            elif kind == "ALGO_UPDATE":
                _binance_algo(item, document, self.notices)
        return None

    def drain(self) -> tuple["Notice", ...]:
        """The event view's notices for the guard shell (B1 triggers), oldest first."""
        with self._lock:
            found = tuple(self.notices)
            self.notices.clear()
            return found

    def _binance_config(self, document: Mapping[str, object], at_ns: int) -> LeverageEvent | None:
        config = document.get("ac")
        if not isinstance(config, dict):
            return None
        symbol, value = config.get("s"), config.get("l")
        if not isinstance(symbol, str) or isinstance(value, bool) or not isinstance(value, int):
            return None
        return self.leverage.push(Venue.BINANCE, symbol, value, at_ns)

    @staticmethod
    def _binance_order(
        item: VenueRuntime,
        document: Mapping[str, object],
        at_ns: int,
        notices: list["Notice"],
    ) -> None:
        order = document.get("o")
        if not isinstance(order, dict):
            return
        client, symbol, state = order.get("c"), order.get("s"), order.get("X")
        if not (isinstance(client, str) and isinstance(symbol, str) and isinstance(state, str)):
            return
        known = item.orders.get(client)
        reduce_only = order.get("R") is True or order.get("cp") is True
        if known is None and client not in item.pending_signed:
            if (
                symbol in item.ours
                and reduce_only
                and client.startswith("gfl")
                and _own_client_id(client)
                and state not in OPEN_ORDER_STATES
            ):
                # A terminal private report can arrive before the signed close response.
                item.order_state(
                    client,
                    OrderRecord(
                        symbol=symbol, state=state, risk_increasing_entry=False, reduce_only=True
                    ),
                )
            return
        record = OrderRecord(
            symbol=symbol,
            state=state,
            risk_increasing_entry=not reduce_only and order.get("o") == "LIMIT",
            reduce_only=reduce_only,
        )
        filled = order.get("x") == "TRADE"
        if filled:
            unfilled = _unfilled_share(order) if state == "PARTIALLY_FILLED" else None
            item.filled(client, symbol, grew=not reduce_only, at_ns=at_ns, unfilled=unfilled)
            if not reduce_only:
                notices.append(Notice(kind=NoticeKind.GREW, venue=item.venue, symbol=symbol))
        item.order_state(client, record)
