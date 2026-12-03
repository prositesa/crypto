"""The guard shell: SI6's runtime in sbox (own reads, own streams, GuardFacts, backstops).

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Data" item 1: sbox's own signed reads
    and private streams; G18's GUARD and BACKSTOP lanes; "Backstops"; the per-position protection
    lock QR2-08), 4.4 (rule 5 listen after protect; the journal row before any signature) and task
    SI6 ("Behaviour": the cadence, its own Binance user stream, its own public streams decoded in
    their own thread, the GUARD lane, GuardFacts every 1 s, backstops B1-B4 with the event-view
    triggers).
Filled in: task SI6 of the SAFE BOX plan (the composition the guard modules leave to their shell).

Parts:
* ``GUARD_READS`` (data): where each of the guard's own reads lives per venue, and
  ``SignedGuardReader``: one signed GET through the allow-list, costed on G18's GUARD lane;
* ``parse_protect``: the open conditional orders of OURS as ``Conditional`` rows (field maps);
* ``BackstopWriter``: a backstop ``Action`` as the venue's row with a role client id (gps, gfl,
  gfd), its journal row written BEFORE the signature, costed on the BACKSTOP lane, and the
  venue's answer as an ``Answer``;
* ``GuardShell``: one ``tick`` reads what the schedule says is due, drains sbox's own private
  streams (the relay) into the event view, runs B1-B4 and publishes GuardFacts every second; it
  is also gate.replace_stop's ``ReplaceObserver``.

Nothing here sends a byte while LIVE is off for core: backstops are risk-reducing by
construction (``Action``), and core's writes still go through the gate's guard.
"""

import hashlib
import json
import secrets
import sqlite3
import threading
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, Protocol

from trader_safebox import venues, wire
from trader_safebox.consent.permissions import (
    HTTP_OK,
    Outcome,
    PermissionBook,
    PermissionRead,
    check_activation_permissions,
    classify,
)
from trader_safebox.gate.clock import ClockError, ExchangeClocks
from trader_safebox.gate.decoder import DecodeError, decode_object
from trader_safebox.gate.journal import Journal, JournalError, WriteAction, WriteKey, WriteState
from trader_safebox.gate.relay import Relay, ScopedFrame, SessionStatus
from trader_safebox.gate.senders import CatalogReader
from trader_safebox.gate.server import (
    Delivered,
    Dispatcher,
    Events,
    ProtectError,
    Undelivered,
    VenueRestore,
)
from trader_safebox.gate.verbs import CANCEL_FOR, Reader
from trader_safebox.gate.weight import WeightBook, WeightReservation
from trader_safebox.guard.accounting import ArmingDay
from trader_safebox.guard.backstops import (
    B1_HOLDER,
    B4_HOLDER,
    Action,
    Answer,
    Attribution,
    B1Engine,
    B2Flatten,
    Backstop,
    ConfirmRead,
    Form,
    Protected,
    ProtectionLocks,
    ReplaceEnd,
    SqliteStars,
    StarProof,
    StarProofConflictError,
    StopStatus,
    Trigger,
    band_edge,
    replace_holder,
)
from trader_safebox.guard.canary import CanaryBook
from trader_safebox.guard.closed_results import (
    AllocationHoldError,
    AllocatorState,
    ClosedFill,
    Funding,
    SessionSettlement,
    apply_fill,
    apply_funding,
    apply_settlement,
    decode_state,
    encode_state,
    normalize_bybit_settlement,
    normalize_fill,
    normalize_funding,
    normalize_kraken_position_event,
)
from trader_safebox.guard.closed_results import (
    Instrument as EconomicInstrument,
)
from trader_safebox.guard.cover import Conditional, HeldPosition, has_whole_cover, valid_stop
from trader_safebox.guard.day_rebuild import adjusted_day_start, midnight_equity
from trader_safebox.guard.economic_metadata import normalize_instrument
from trader_safebox.guard.economic_state import (
    CashDelta,
    EconomicSnapshot,
    EconomicStateError,
    EconomicStore,
    SourceIdentity,
    control_of,
    restore_control,
)
from trader_safebox.guard.facts import FactsPublisher, Published
from trader_safebox.guard.latches import LatchMachine
from trader_safebox.guard.leverage import LeverageBook
from trader_safebox.guard.market import MarketBook, MarketThread
from trader_safebox.guard.money import GuardInputError, Side, down, exact_decimal, up
from trader_safebox.guard.position_risk import (
    PositionRiskFacts,
    ProtectionTerms,
    TemporaryStop,
    assess_temporary_price,
    protection_terms,
    temporary_price_valid,
    temporary_stop,
)
from trader_safebox.guard.rules import Lane, Pending, Role
from trader_safebox.guard.staleness import EQUITY_EXPOSED_MS, MARK_MS, CorrectedClock
from trader_safebox.guard.steps import LadderState
from trader_safebox.guard.view import (
    DAY_NS,
    OPEN_ORDER_STATES,
    PLACE_FORMS,
    ROW_FORMS,
    AccountValuation,
    GuardLane,
    GuardRuntime,
    MapGapError,
    NoticeKind,
    OrderRecord,
    PositionRead,
    ReadKind,
    ReadSchedule,
    Switches,
    SymbolMeta,
    VenueRuntime,
    ViewError,
    conditional_of,
    parse_equity,
    parse_leverage,
    parse_positions,
)
from trader_safebox.ledger import Ledger
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import CeilingKey, CeilingView, Family, Ladder, Venue

if TYPE_CHECKING:
    from trader_safebox.vault.keys import HmacSigningKey, SigningKey

NS_PER_MS: Final = 1_000_000
NS_PER_SECOND: Final = 1_000_000_000
PUBLISH_EVERY_S: Final = 1.0
"""GuardFacts every 1 s (task SI6); the loop also runs the reads and the backstops."""
MAX_FOLLOW_UPS: Final = 4
"""How many follow-up actions one answer may chain (a fallback form, then the close)."""
HISTORY_PAGE_ROWS: Final = 100
HISTORY_WINDOW_ROWS: Final = 1000
"""Bound memory while draining native pages; a full window is narrowed before any booking."""
_OK: Final = range(200, 300)
_CLIENT_ERROR: Final = range(400, 500)
CROCKFORD: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
BACKSTOP_BOOK: Final = "L"


# ---------------------------------------------------------------------------------------------
# The guard's own reads (data) and the signed reader on the GUARD lane
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ReadRow:
    """One of the guard's own signed GETs: its allow-list segment, path and query. ``path`` may
    instead name an exact READ row of the allow-list by its id (``venues.build_read`` takes both).
    """

    segment: str
    path: str
    params: Mapping[str, str]
    economic_catalog: bool = False


def _row(segment: str, path: str, **params: str) -> ReadRow:
    return ReadRow(segment=segment, path=path, params=MappingProxyType(dict(params)))


GUARD_READS: Final[Mapping[Venue, Mapping[ReadKind, ReadRow]]] = MappingProxyType(
    {
        Venue.BINANCE: MappingProxyType(
            {
                ReadKind.EQUITY: _row("USD_M", "/fapi/v3/account"),
                ReadKind.POSITIONS: _row("USD_M", "/fapi/v3/positionRisk"),
                ReadKind.PROTECT: _row("USD_M", "/fapi/v1/openAlgoOrders"),
                ReadKind.LEDGER: _row("USD_M", "/fapi/v1/income"),
                ReadKind.LEVERAGE: _row("USD_M", "/fapi/v1/symbolConfig"),
                ReadKind.BRACKETS: _row("USD_M", "/fapi/v1/leverageBracket"),
            }
        ),
        Venue.BYBIT: MappingProxyType(
            {
                ReadKind.EQUITY: _row(
                    "BYBIT_LINEAR", "/v5/account/wallet-balance", accountType="UNIFIED"
                ),
                ReadKind.POSITIONS: _row(
                    "BYBIT_LINEAR", "/v5/position/list", category="linear", settleCoin="USDT"
                ),
                ReadKind.PROTECT: _row(
                    "BYBIT_LINEAR",
                    "/v5/order/realtime",
                    category="linear",
                    orderFilter="StopOrder",
                    settleCoin="USDT",
                ),
                ReadKind.LEDGER: _row("BYBIT_LINEAR", "/v5/account/transaction-log"),
                ReadKind.LEVERAGE: _row(
                    "BYBIT_LINEAR", "/v5/position/list", category="linear", settleCoin="USDT"
                ),
                ReadKind.BRACKETS: _row("BYBIT_LINEAR", "/v5/market/risk-limit", category="linear"),
            }
        ),
        Venue.OKX: MappingProxyType(
            {
                ReadKind.EQUITY: _row("OKX_SWAP", "/api/v5/account/balance"),
                ReadKind.POSITIONS: _row("OKX_SWAP", "/api/v5/account/positions", instType="SWAP"),
                ReadKind.PROTECT: _row(
                    "OKX_SWAP", "/api/v5/trade/orders-algo-pending", ordType="conditional"
                ),
                ReadKind.LEDGER: _row("OKX_SWAP", "/api/v5/account/bills"),
                ReadKind.LEVERAGE: _row("OKX_SWAP", "/api/v5/account/positions", instType="SWAP"),
                ReadKind.BRACKETS: _row(
                    "OKX_SWAP", "/api/v5/public/position-tiers", instType="SWAP", tdMode="isolated"
                ),
            }
        ),
        Venue.KRAKEN: MappingProxyType(
            {
                ReadKind.EQUITY: _row("KRAKEN_PF", "/derivatives/api/v3/accounts"),
                ReadKind.POSITIONS: _row("KRAKEN_PF", "/derivatives/api/v3/openpositions"),
                ReadKind.PROTECT: _row("KRAKEN_PF", "/derivatives/api/v3/openorders"),
                ReadKind.LEDGER: _row(
                    "KRAKEN_PF", "/api/history/v3/account-log", sort="asc", count="25"
                ),
                ReadKind.LEVERAGE: _row("KRAKEN_PF", "/derivatives/api/v3/leveragepreferences"),
                ReadKind.BRACKETS: _row("KRAKEN_PF", "/derivatives/api/v3/instruments"),
            }
        ),
    }
)
"""4.5 / U20: the guard's own reads; LEDGER feeds the flow book, BRACKETS the G7 tables."""

PERMISSION_READS: Final[Mapping[Venue, ReadRow | None]] = MappingProxyType(
    {
        Venue.BINANCE: _row("USD_M", "BN-R-API-RESTRICTIONS"),
        # The one /v5/user read (4.6 G2), named by its exact READ row: AMD5 refuses every other
        # /v5/user path, so the path itself is never written in code (EXC-7).
        Venue.BYBIT: _row("BYBIT_LINEAR", "BY-R-QUERY-API"),
        Venue.OKX: _row("OKX_SWAP", "/api/v5/account/config"),
        Venue.KRAKEN: _row("KRAKEN_PF", "/api/auth/v1/api-keys/v3/check"),
    }
)
"""G2's key-permission read per venue (None: a path the allow-list does not admit, so the read
fails to send and the permission state machine fails closed)."""

BINANCE_UID_READ: Final = _row("USD_M", "BN-R-ACCOUNT-UID", omitZeroBalances="true")

KEY_OPEN_READS: Final[Mapping[Venue, ReadRow]] = MappingProxyType(
    {
        Venue.BINANCE: _row("USD_M", "/fapi/v1/openOrders"),
        Venue.BYBIT: _row(
            "BYBIT_LINEAR",
            "/v5/order/realtime",
            category="linear",
            settleCoin="USDT",
        ),
        Venue.OKX: _row("OKX_SWAP", "/api/v5/trade/orders-pending", instType="SWAP"),
        Venue.KRAKEN: _row("KRAKEN_PF", "/derivatives/api/v3/openorders"),
    }
)
"""Connect-time only; private candidate reads use the same original signed GUARD lane."""


def _key_open_rows(
    venue: Venue, body: bytes
) -> tuple[tuple[Mapping[str, object], ...], str | None]:
    document = _economic_json(body)
    rows: object
    cursor: str | None = None
    if venue is Venue.BINANCE:
        rows = document
    elif venue is Venue.BYBIT:
        if (
            not isinstance(document, dict)
            or type(document.get("retCode")) is not int
            or document.get("retCode") != 0
        ):
            raise ViewError("candidate open orders unavailable")
        result = document.get("result")
        if not isinstance(result, dict) or type(result.get("nextPageCursor")) is not str:
            raise ViewError("candidate open orders page incomplete")
        cursor = result["nextPageCursor"] or None
        rows = _economic_list(result, "list")
    elif venue is Venue.OKX:
        if not isinstance(document, dict) or document.get("code") != "0":
            raise ViewError("candidate open orders unavailable")
        rows = _economic_list(document, "data")
    else:
        if not isinstance(document, dict) or document.get("result") != "success":
            raise ViewError("candidate open orders unavailable")
        rows = _economic_list(document, "openOrders")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ViewError("candidate open orders unavailable")
    if venue is Venue.OKX and rows:
        native_cursor = rows[-1].get("ordId")
        if type(native_cursor) is not str or not native_cursor:
            raise ViewError("candidate open orders cursor unavailable")
        cursor = native_cursor
    return tuple(rows), cursor


def _key_reducing_order(
    venue: Venue, row: Mapping[str, object], positions: tuple[PositionRead, ...]
) -> bool:
    flag = row.get("reduceOnly")
    if flag is True or (venue is Venue.OKX and type(flag) is str and flag == "true"):
        return True
    if venue is not Venue.BINANCE or row.get("closePosition") is not True:
        return False
    form = ROW_FORMS["BN-ALGO"]
    native_type, side, symbol = row.get("type"), row.get("side"), row.get("symbol")
    if (
        type(native_type) is not str
        or native_type not in ((form.stop_types | form.tp_types) & form.market_exec)
        or side not in {"BUY", "SELL"}
        or type(symbol) is not str
        or not symbol
        or row.get("positionSide") != "BOTH"
    ):
        return False
    params = {
        target: text
        for source, target in PROTECT_FIELDS[Venue.BINANCE].params.items()
        if (text := _text(row.get(source))) is not None
    }
    # Legacy regular reads name these two fields differently; use the SAME original codec.
    params["triggerPrice"] = _text(row.get("stopPrice")) or ""
    params["clientAlgoId"] = _text(row.get("clientOrderId")) or ""
    try:
        conditional = conditional_of("BN-ALGO", params, Side.LONG if side == "BUY" else Side.SHORT)
    except (MapGapError, GuardInputError):
        return False
    held = next((position for position in positions if position.symbol == symbol), None)
    return (
        conditional.whole
        and conditional.one_way
        and conditional.trigger is not None
        and conditional.trigger > 0
        and (held is None or conditional.closes is held.side)
    )


KRAKEN_EXTRA_READS: Final[Mapping[str, ReadRow]] = MappingProxyType(
    {
        "executions": _row("KRAKEN_PF", "/api/history/v3/executions"),
        "tickers": _row("KRAKEN_PF", "/derivatives/api/v3/tickers"),
        "pnl": _row("KRAKEN_PF", "/derivatives/api/v3/pnlpreferences"),
    }
)


@dataclass(frozen=True, slots=True)
class ReadAnswer:
    status: int
    body: bytes
    headers: Mapping[str, str] = field(default_factory=dict)
    signing_fingerprint_sha256: str | None = None
    signing_load_generation: int | None = field(default=None, repr=False, compare=False)
    signing_source: "SigningKey | HmacSigningKey | None" = field(
        default=None, repr=False, compare=False
    )


def _signed_binance_uid(
    read: PermissionRead, permission: ReadAnswer, answer: ReadAnswer | None
) -> PermissionRead | None:
    """Bind the actual account UID without changing a single permission observation."""
    if answer is None or answer.status != HTTP_OK:
        return None
    fingerprint = permission.signing_fingerprint_sha256
    if fingerprint is not None:
        same_signer = (
            read.signing_fingerprint_sha256 is not None
            and answer.signing_fingerprint_sha256 == fingerprint
        )
    else:
        # Opaque HMAC has no public SPKI: both real reads must use the same native holder.
        generation = permission.signing_load_generation
        same_signer = (
            read.signing_fingerprint_sha256 is None
            and answer.signing_fingerprint_sha256 is None
            and permission.signing_source is not None
            and answer.signing_source is permission.signing_source
            and type(generation) is int
            and generation > 0
            and type(answer.signing_load_generation) is int
            and answer.signing_load_generation == generation
        )
    if not same_signer:
        return None
    try:
        document = decode_object(answer.body)
    except DecodeError:
        return None
    if "code" in document:
        code = document["code"]
        if type(code) is not int or code != 0:
            return None
    uid = document.get("uid")
    if type(uid) is not int or not 0 < uid <= (1 << 63) - 1:
        return None
    return replace(read, fingerprint=f"account:{uid}")


def _economic_bad_number(_text: str) -> object:
    raise ViewError("native economic JSON contains a non-finite number")


def _economic_json(body: bytes) -> object:
    try:
        return json.loads(body, parse_float=Decimal, parse_constant=_economic_bad_number)
    except (ValueError, UnicodeError):
        raise ViewError("native economic read is not exact JSON") from None


def _economic_list(value: object, key: str) -> list[dict[str, object]]:
    rows = value.get(key) if isinstance(value, dict) else None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ViewError("native economic read lacks its row list")
    return rows


def _native_text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key)
    if type(value) is int and value >= 0:
        return str(value)
    if type(value) is not str or not value:
        raise ViewError(f"native economic field is missing: {key}")
    return value


def _native_ms(row: Mapping[str, object], key: str) -> int:
    text = _native_text(row, key)
    if text.isascii() and text.isdigit():
        return int(text)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise ViewError(f"native economic timestamp is missing: {key}") from None
    if moment.tzinfo is None or moment.utcoffset() != timedelta(0):
        raise ViewError(f"native economic timestamp is not UTC: {key}")
    elapsed = moment - datetime(1970, 1, 1, tzinfo=UTC)
    return elapsed.days * 86_400_000 + elapsed.seconds * 1000 + elapsed.microseconds // 1000


def _native_amount(row: Mapping[str, object], key: str) -> Fraction:
    value = row.get(key)
    if not isinstance(value, (str, int, Decimal)) or isinstance(value, bool):
        raise ViewError(f"native economic amount is missing: {key}")
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError, OverflowError):
        raise ViewError(f"native economic amount is invalid: {key}") from None


def _native_retention_start(venue: Venue, observed_ns: int) -> int | None:
    """Published calendar retention, anchored to an actual trusted own-read horizon.

    Binance userTrades/income and OKX fills-history/bills-archive expose three months;
    Bybit execution/list and UTA transaction-log expose two years. Kraken documents no
    equivalent truncation here. An empty page beyond a published horizon proves no zero.
    https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/Account-Trade-List
    https://bybit-exchange.github.io/docs/v5/account/transaction-log
    https://app.okx.com/docs-v5/en/#order-book-trading-trade-get-transaction-details-last-3-months
    """
    if venue is Venue.KRAKEN:
        return None
    months = 24 if venue is Venue.BYBIT else 3
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    moment = epoch + timedelta(microseconds=observed_ns // 1000)
    month_index = moment.year * 12 + moment.month - 1 - months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    first = datetime(year, month, 1, tzinfo=UTC)
    following = (first + timedelta(days=31)).replace(day=1)
    last_day = (following - timedelta(days=1)).day
    boundary = moment.replace(year=year, month=month, day=min(moment.day, last_day))
    span = boundary - epoch
    return (span.days * 86_400 + span.seconds) * NS_PER_SECOND + span.microseconds * 1000


def _economic_identity(
    events: tuple[ClosedFill | Funding | SessionSettlement, ...],
    origin: tuple[str, ...] = (),
) -> SourceIdentity:
    if not events:
        raise AllocationHoldError("EMPTY_NATIVE_BOOKING")
    event = events[0]
    if any(part.instrument.venue is not event.instrument.venue for part in events):
        raise AllocationHoldError("NATIVE_BOOKING_SCOPE_CHANGED")
    if len(events) == 1:
        digest = event.digest
        if origin:
            digest = hashlib.sha256(
                json.dumps([origin, digest], separators=(",", ":")).encode("ascii")
            ).hexdigest()
        return SourceIdentity(stream=event.stream, source_id=event.source_id, sha256=digest)
    if any(part.source_id != event.source_id for part in events):
        raise AllocationHoldError("NATIVE_BOOKING_ID_CHANGED")
    packet = (
        json.dumps([origin, [part.digest for part in events]], separators=(",", ":"))
        if origin
        else "".join(part.digest for part in events)
    )
    digest = hashlib.sha256(packet.encode("ascii")).hexdigest()
    return SourceIdentity(
        stream="NATIVE_COMPONENT_BOOKING", source_id=event.source_id, sha256=digest
    )


def _economic_allocate(
    state: AllocatorState,
    events: tuple[ClosedFill | Funding | SessionSettlement, ...],
) -> tuple[AllocatorState, tuple[CashDelta, ...], tuple[CashDelta, ...]]:
    closes: tuple[CashDelta, ...] = ()
    fast: tuple[CashDelta, ...] = ()
    for event in events:
        if isinstance(event, ClosedFill):
            result = apply_fill(state, event)
        elif isinstance(event, Funding):
            result = apply_funding(state, event)
        else:
            result = apply_settlement(state, event)
        state = result.state
        closes += tuple(CashDelta(at_ns=row.closed_ns, amount=row.net_usd) for row in result.closes)
        fast += tuple(CashDelta(at_ns=row.at_ns, amount=row.net_usd) for row in result.fast_costs)
        fast += tuple(
            CashDelta(at_ns=row.closed_ns, amount=row.fast_cash_usd)
            for row in result.closes
            if row.fast_cash_usd is not None
        )
    return state, closes, fast


@dataclass(frozen=True, slots=True)
class NativeFlow:
    source: SourceIdentity
    at_ns: int
    amount: Fraction


@dataclass(frozen=True, slots=True)
class EconomicHistoryCut:
    """Native observation times, valuation and changing content bound to one history window."""

    through_ms: int
    equity_at_ns: int
    equity: Decimal
    wallet: Fraction
    source_revision: int
    before_wallet_change: AccountValuation | None
    positions: Mapping[str, Fraction]


def _economic_positions(item: VenueRuntime) -> dict[str, Fraction] | None:
    """Express the signed native position book in the allocator's base quantities."""
    positions: dict[str, Fraction] = {}
    for name, position in item.positions.items():
        meta = item.meta.get(name)
        if meta is None or meta.economic is None:
            return None
        positions[name] = (
            Fraction(position.qty) * position.side.sign * meta.economic.quantity_multiplier
        )
    return positions


@dataclass(frozen=True, slots=True)
class NativeBooking:
    events: tuple[ClosedFill | Funding | SessionSettlement, ...]
    origin: tuple[str, ...] = ()
    source_packet: SourceIdentity | None = None
    declared_stop: Decimal | None = None


@dataclass(frozen=True, slots=True)
class NativeCashWindow:
    total: Fraction
    flows: tuple[NativeFlow, ...]
    costs: tuple[dict[str, object], ...]
    bybit_trades: Mapping[tuple[str, str], dict[str, object]]
    posted: tuple[CashDelta, ...]
    nonflow_at_ns: frozenset[int]


def _flow_valuations(
    cut: EconomicHistoryCut,
    cash: NativeCashWindow,
    pending: tuple[NativeFlow, ...],
    fills: Mapping[tuple[str, str, str], ClosedFill],
    final_state: AllocatorState,
    wallet: Fraction,
) -> tuple[tuple[Decimal, Decimal], ...]:
    """Reconstruct flat wallet valuations backwards from native cash and inventory."""
    equity_ms = cut.equity_at_ns // NS_PER_MS
    if any(flow.at_ns // NS_PER_MS > equity_ms for flow in pending):
        raise AllocationHoldError("NATIVE_FLOW_SUBSEQUENT_EQUITY_READ_REQUIRED")
    amounts: dict[int, Fraction] = {}
    for flow in pending:
        amounts[flow.at_ns] = amounts.get(flow.at_ns, Fraction(0)) + flow.amount
    posted: dict[int, Fraction] = {}
    for row in cash.posted:
        posted[row.at_ns] = posted.get(row.at_ns, Fraction(0)) + row.amount
    executions: dict[int, list[ClosedFill]] = {}
    for fill in fills.values():
        executions.setdefault(fill.utc_ns, []).append(fill)
    positions = {row.instrument.symbol: row.signed_qty for row in final_state.positions}
    values = []
    for at in sorted(amounts.keys() | posted.keys() | executions.keys(), reverse=True):
        if at in amounts:
            amount = amounts[at]
            if at in cash.nonflow_at_ns or executions.get(at):
                raise AllocationHoldError("NATIVE_FLOW_SAME_TIME_ECONOMIC_ORDER_REQUIRED")
            before = wallet - amount
            if any(positions.values()):
                original = cut.before_wallet_change
                if (
                    original is None
                    or original.at_ns // NS_PER_MS != at // NS_PER_MS
                    or original.wallet != before
                    or (
                        at // NS_PER_MS == equity_ms
                        and Fraction(cut.equity) - Fraction(original.equity) != cut.wallet - before
                    )
                ):
                    raise AllocationHoldError("NATIVE_FLOW_ORIGINAL_PRE_FLOW_EQUITY_REQUIRED")
                before = Fraction(original.equity)
            values.append((exact_decimal(amount), exact_decimal(before)))
        if at // NS_PER_MS <= equity_ms:
            wallet -= posted.get(at, Fraction(0))
        for fill in executions.get(at, ()):
            symbol = fill.instrument.symbol
            positions[symbol] = positions.get(symbol, Fraction(0)) - fill.signed_qty
    return tuple(reversed(values))


@dataclass(frozen=True, slots=True)
class ProtectionStamp:
    item: Protected
    position: HeldPosition
    exposure_revision: int
    placing_until_ns: int | None
    close_until_ns: int | None
    b4_until_ns: int | None
    holder: str


class _BoundProtectPermit:
    """One authorization for one journal INTENT and its exact canonical request."""

    def __init__(
        self,
        key: WriteKey,
        request: venues.CanonicalRequest,
        validate: Callable[[], bool],
        now_ms: Callable[[], int] | None = None,
    ) -> None:
        self._key = key
        self._request = request
        self._validate = validate
        self._now_ms = now_ms
        self._lock = threading.Lock()
        self._retired = False
        self.error: Exception | None = None
        self.accepted_at_ms: int | None = None

    def consume(self, venue: Venue, request: venues.CanonicalRequest) -> bool:
        with self._lock:
            if self._retired:
                return False
            self._retired = True
            if (
                venue.value != self._key.venue
                or request.segment != self._key.segment
                or request != self._request
            ):
                return False
            try:
                accepted = self._validate()
                if accepted and self._now_ms is not None:
                    self.accepted_at_ms = self._now_ms()
                return accepted  # noqa: TRY300 -- Keep the permit result inside its protected scope
            except Exception as error:  # noqa: BLE001 -- A guard error must not sign or vanish.
                self.error = error
                return False

    def retire(self) -> None:
        with self._lock:
            self._retired = True


@dataclass(frozen=True, slots=True)
class NativeRead:
    venue: Venue
    row: ReadRow


type EconomicWork[T] = Generator[NativeRead | None, ReadAnswer | None, T]


@dataclass(slots=True)
class HistoryCursor:
    work: EconomicWork[None]
    since_ns: int
    next_read: NativeRead | None = None
    started: bool = False
    completed_answer: ReadAnswer | None = None
    has_answer: bool = False
    day_index: int | None = None


def _new_native_row(
    seen: dict[tuple[str, ...], dict[str, object]], row: dict[str, object], names: tuple[str, ...]
) -> bool:
    key = tuple(_native_text(row, name) for name in names)
    previous = seen.get(key)
    if previous is None:
        seen[key] = row
        return True
    if previous != row:
        raise ViewError("native source identity changed within its history prefix")
    return False


def _cash_binance(row: Mapping[str, object]) -> tuple[Fraction, str]:
    if row.get("asset") not in {"USDT", "USDC"}:
        raise AllocationHoldError("NATIVE_CASH_USD_QUOTE_REQUIRED")
    kind = row.get("incomeType")
    if kind not in {"REALIZED_PNL", "COMMISSION", "FUNDING_FEE", "TRANSFER"}:
        raise AllocationHoldError("NATIVE_CASH_CLASSIFICATION_REQUIRED")
    return _native_amount(row, "income"), (
        "flow" if kind == "TRANSFER" else "cost" if kind == "FUNDING_FEE" else "trade"
    )


def _cash_bybit(row: Mapping[str, object]) -> tuple[Fraction, str]:
    if row.get("currency") not in {"USDT", "USDC"}:
        raise AllocationHoldError("NATIVE_CASH_USD_QUOTE_REQUIRED")
    kind = row.get("type")
    change = _native_amount(row, "change")
    if kind in {"TRANSFER_IN", "TRANSFER_OUT"}:
        return change, "flow"
    if kind not in {"TRADE", "SETTLEMENT"} or row.get("category") != "linear":
        raise AllocationHoldError("NATIVE_CASH_CLASSIFICATION_REQUIRED")
    if "funding" not in row:
        raise ViewError("Bybit native cash row lacks its funding component")
    funding = (
        Fraction(0) if row["funding"] == "" and kind == "TRADE" else _native_amount(row, "funding")
    )
    if change != _native_amount(row, "cashFlow") + funding - _native_amount(row, "fee"):
        raise AllocationHoldError("BYBIT_NATIVE_CASH_COMPONENTS_MISMATCH")
    if row.get("bonusChange") not in (None, "") and _native_amount(row, "bonusChange"):
        raise AllocationHoldError("BYBIT_NATIVE_BONUS_ALLOCATION_REQUIRED")
    return change, "cost" if kind == "SETTLEMENT" else "trade"


def _cash_okx(row: Mapping[str, object]) -> tuple[Fraction, str]:
    if row.get("ccy") not in {"USDT", "USDC"}:
        raise AllocationHoldError("NATIVE_CASH_USD_QUOTE_REQUIRED")
    subtype = str(row.get("subType"))
    amount = _native_amount(row, "balChg")
    if str(row.get("type")) == "1" and subtype in {"11", "12"}:
        return amount, "flow"
    if row.get("instType") != "SWAP":
        raise AllocationHoldError("NATIVE_CASH_PRODUCT_UNKNOWN")
    if subtype in {"173", "174"}:
        if amount != _native_amount(row, "pnl"):
            raise AllocationHoldError("OKX_NATIVE_FUNDING_COMPONENTS_MISMATCH")
        return amount, "cost"
    if subtype not in {"3", "4", "5", "6", "100", "101", "102", "103"}:
        raise AllocationHoldError("NATIVE_CASH_CLASSIFICATION_REQUIRED")
    if amount != _native_amount(row, "pnl") + _native_amount(row, "fee"):
        raise AllocationHoldError("OKX_NATIVE_TRADE_COMPONENTS_MISMATCH")
    return amount, "trade"


def _cash_kraken(row: Mapping[str, object]) -> tuple[Fraction, str]:
    if row.get("margin_account") != "flex":
        return Fraction(0), "outside"  # only flex funds the approved perpetual venue
    amount = _native_amount(row, "new_balance") - _native_amount(row, "old_balance")
    asset, kind = _native_text(row, "asset"), row.get("info")
    if asset.startswith("PF_"):
        return Fraction(0), "position"  # a native position delta is not cash
    if asset != "USD":
        raise AllocationHoldError("KRAKEN_NATIVE_FLOW_USD_QUOTE_REQUIRED")
    if kind in {
        "deposit",
        "withdrawal",
        "transfer",
        "admin transfer",
        "subaccount transfer",
        "cross-exchange transfer",
    }:
        return amount, "flow"
    if kind == "funding rate change":
        if amount != _native_amount(row, "realized_funding"):
            raise AllocationHoldError("KRAKEN_NATIVE_FUNDING_COMPONENTS_MISMATCH")
        return amount, "funding"
    if kind not in {
        "futures trade",
        "settlement",
        "futures partial liquidation",
        "futures liquidation",
    }:
        raise AllocationHoldError("NATIVE_CASH_CLASSIFICATION_REQUIRED")
    expected = (
        _native_amount(row, "realized_pnl")
        + _native_amount(row, "realized_funding")
        - _native_amount(row, "fee")
        - _native_amount(row, "liquidation_fee")
    )
    if amount != expected:
        raise AllocationHoldError("KRAKEN_NATIVE_TRADE_COMPONENTS_MISMATCH")
    return amount, "trade"


class GuardReader(Protocol):
    """One of the guard's own signed reads; None when nothing was read (refused or failed)."""

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None: ...


class SignedGuardReader:
    """The production reader: the allow-list builds the GET, G18's GUARD lane costs it, the
    venue clock signs it, sbox's read pool sends it. Never a WRITE row."""

    def __init__(
        self,
        *,
        reader: Reader,
        clocks: ExchangeClocks,
        weights: WeightBook,
        clock: Clock,
        catalog_reader: CatalogReader | None = None,
        catalog_bytes: Mapping[Venue, int | None] | None = None,
    ) -> None:
        self._reader = reader
        self._clocks = clocks
        self._weights = weights
        self._clock = clock
        self._catalog_reader = catalog_reader
        self._catalog_bytes = dict(catalog_bytes or {})

    def _now_ms(self) -> int:
        return self._clock.monotonic_ns() // NS_PER_MS

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
        try:
            canonical = venues.build_read(venue, row.segment, row.path, row.params)
        except (venues.AllowlistRefusedError, venues.AllowlistDataError):
            return None
        catalog_cap = self._catalog_bytes.get(venue)
        measured = self._catalog_reader is not None and type(catalog_cap) is int and catalog_cap > 0
        # The scheduled Kraken instruments read also serves G15. Its ordinary
        # bounded GET predates the separate economic catalog measurement.
        catalog = (
            row.economic_catalog
            or canonical.path
            in {
                "/fapi/v1/exchangeInfo",
                "/v5/market/instruments-info",
                "/api/v5/public/instruments",
            }
            or (canonical.path == "/derivatives/api/v3/instruments" and measured)
        )
        if canonical.kind is not venues.Kind.READ or not self._reader.ready(venue):
            return None
        if self._weights.guard_room(venue, now_ms=self._now_ms()) < canonical.weight:
            return None  # G18: the GUARD lane is spent for this minute (Binance 240)
        try:
            basis = self._clocks.sign_basis_ms(venue)
        except ClockError:
            return None
        self._weights.charge(venue, Lane.GUARD, canonical.weight, now_ms=self._now_ms())
        result = (
            self._catalog_reader.read_catalog(
                venue,
                canonical,
                sign_basis_ms=basis,
                body_cap_bytes=catalog_cap,
            )
            if catalog and measured and self._catalog_reader is not None
            else self._reader.read(venue, canonical, sign_basis_ms=basis)
        )
        if isinstance(result, Undelivered):
            return None
        self._weights.note_response(
            venue, status=result.status, headers=result.headers, now_ms=self._now_ms()
        )
        return ReadAnswer(
            status=result.status,
            body=result.body,
            headers=result.headers,
            signing_fingerprint_sha256=result.signing_fingerprint_sha256,
            signing_load_generation=result.signing_load_generation,
            signing_source=result.signing_source,
        )


# ---------------------------------------------------------------------------------------------
# The protect read: our open conditional orders (field maps as data)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ProtectFields:
    """How one venue's open-conditionals read names each part, as the placement row's params."""

    rows: tuple[str | int, ...]
    form: str
    symbol: str
    params: Mapping[str, str]
    """read field -> the placement row's parameter name (``view.ROW_FORMS``)."""


PROTECT_FIELDS: Final[Mapping[Venue, ProtectFields]] = MappingProxyType(
    {
        Venue.BINANCE: ProtectFields(
            rows=(),
            form="BN-ALGO",
            symbol="symbol",
            params=MappingProxyType(
                {
                    "clientAlgoId": "clientAlgoId",
                    "side": "side",
                    "orderType": "type",
                    "type": "type",
                    "triggerPrice": "triggerPrice",
                    "workingType": "workingType",
                    "closePosition": "closePosition",
                    "reduceOnly": "reduceOnly",
                    "quantity": "quantity",
                    "priceProtect": "priceProtect",
                    "positionSide": "positionSide",
                    "price": "price",
                }
            ),
        ),
        Venue.BYBIT: ProtectFields(
            rows=("result", "list"),
            form="BY-ORDER",
            symbol="symbol",
            params=MappingProxyType(
                {
                    "orderLinkId": "orderLinkId",
                    "side": "side",
                    "orderType": "orderType",
                    "triggerPrice": "triggerPrice",
                    "triggerBy": "triggerBy",
                    "qty": "qty",
                    "reduceOnly": "reduceOnly",
                    "positionIdx": "positionIdx",
                    "price": "price",
                }
            ),
        ),
        Venue.OKX: ProtectFields(
            rows=("data",),
            form="OK-ALGO",
            symbol="instId",
            params=MappingProxyType(
                {
                    "algoClOrdId": "algoClOrdId",
                    "side": "side",
                    "ordType": "ordType",
                    "sz": "sz",
                    "slTriggerPx": "slTriggerPx",
                    "slOrdPx": "slOrdPx",
                    "slTriggerPxType": "slTriggerPxType",
                    "reduceOnly": "reduceOnly",
                    "closeFraction": "closeFraction",
                    "posSide": "posSide",
                }
            ),
        ),
        Venue.KRAKEN: ProtectFields(
            rows=("openOrders",),
            form="KR-ORDER",
            symbol="symbol",
            params=MappingProxyType(
                {
                    "cliOrdId": "cliOrdId",
                    "side": "side",
                    "orderType": "orderType",
                    "stopPrice": "stopPrice",
                    "triggerSignal": "triggerSignal",
                    "unfilledSize": "size",
                    "reduceOnly": "reduceOnly",
                }
            ),
        ),
    }
)
_KRAKEN_ORDER_TYPES: Final = MappingProxyType({"stop": "stp", "take_profit": "take_profit"})


def _text(value: object) -> str | None:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    return None


def parse_protect(  # noqa: C901, PLR0912, PLR0915 -- Keep the bounded operation together
    venue: Venue, body: bytes | str, *, uncertain: set[str] | None = None
) -> dict[str, tuple[Conditional, ...]]:
    """Open conditional orders on the bot account, with their native exchange identity."""
    fields = PROTECT_FIELDS[venue]
    try:
        document: object = json.loads(body)
    except ValueError as error:
        raise ViewError("a protect read is not JSON") from error
    rows: object = document
    for step in fields.rows:
        if isinstance(step, int) or not isinstance(rows, dict) or step not in rows:
            raise ViewError("a protect read misses its rows")
        rows = rows[step]
    if not isinstance(rows, list):
        raise ViewError("a protect read's rows are a list")
    found: dict[str, list[Conditional]] = {}
    seen_ids: set[tuple[str, str]] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ViewError("a protect row is an object")
        symbol = row.get(fields.symbol)
        if not isinstance(symbol, str) or not symbol:
            raise ViewError("a protect row needs its instrument")

        def unproved() -> None:
            if uncertain is not None:
                uncertain.add(symbol)  # noqa: B023 -- The closure is called immediately for this row

        params = {
            target: text
            for source, target in fields.params.items()
            if (text := _text(row.get(source))) is not None
        }
        for name in ("activatePrice", "timeInForce"):
            if (text := _text(row.get(name))) is not None and text != "":
                params[name] = text
        if venue is Venue.BYBIT:
            # The endpoint reports original qty and remaining leavesQty separately.
            leaves = _text(row.get("leavesQty"))
            if leaves is None:
                unproved()
                continue
            try:
                remaining = Decimal(leaves)
            except InvalidOperation:
                unproved()
                continue
            if not remaining.is_finite() or remaining <= 0:
                unproved()
                continue
            params["qty"] = leaves
        if venue is Venue.KRAKEN:
            params["orderType"] = _KRAKEN_ORDER_TYPES.get(params.get("orderType", ""), "")
        client = params.get(ROW_FORMS[fields.form].client, "")
        order_id_field = {
            Venue.BINANCE: "algoId",
            Venue.BYBIT: "orderId",
            Venue.OKX: "algoId",
            Venue.KRAKEN: "order_id",
        }[venue]
        raw_id = row.get(order_id_field)
        exchange_id = str(raw_id) if type(raw_id) in {int, str} and str(raw_id) else None
        own_client = venues.OWN_CLIENT_ID_RE.fullmatch(client) is not None
        identity = (
            ("exchange", exchange_id)
            if exchange_id is not None
            else ("client", client)
            if own_client
            else None
        )
        if identity is not None:
            if identity in seen_ids:
                raise ViewError("a protect read repeats an order identity")
            seen_ids.add(identity)
        # Position mode is an exchange fact, never a consequence of our client-id prefix.
        # Kraken's current open-order schema has no independent one-way mode proof.
        one_way = (
            (venue is Venue.BINANCE and row.get("positionSide") == "BOTH")
            or (
                venue is Venue.BYBIT
                and type(row.get("positionIdx")) is int
                and row.get("positionIdx") == 0
            )
            or (venue is Venue.OKX and row.get("posSide") == "net")
        )
        if not one_way or (not own_client and exchange_id is None):
            unproved()
            continue
        side = params.get("side", "")
        if side.lower() not in {"buy", "sell"}:
            unproved()
            continue
        if venue is Venue.BINANCE:
            flag = row.get("priceProtect")
            if (
                row.get("algoStatus") != "NEW"
                or row.get("actualOrderId") != ""
                or row.get("timeInForce") != "GTC"
                or (flag is not False and not (type(flag) is str and flag.lower() == "false"))
            ):
                unproved()
                continue
        if venue is Venue.BYBIT:
            expected_direction = 2 if side.lower() == "sell" else 1
            if (
                row.get("orderStatus") != "Untriggered"
                or type(row.get("triggerDirection")) is not int
                or row.get("triggerDirection") != expected_direction
            ):
                unproved()
                continue
        order_side = Side.LONG if side.lower() == "buy" else Side.SHORT
        try:
            conditional = conditional_of(fields.form, params, order_side)
        except (MapGapError, GuardInputError):
            unproved()
            continue  # not a conditional the cover rule counts
        found.setdefault(symbol, []).append(
            replace(conditional, acknowledged=True, exchange_id=exchange_id)
        )
    return {symbol: tuple(items) for symbol, items in found.items()}


# ---------------------------------------------------------------------------------------------
# Backstop writes: journal first, BACKSTOP lane, role client ids
# ---------------------------------------------------------------------------------------------

ANSWER_CODES: Final[Mapping[Venue, Mapping[int, Answer]]] = MappingProxyType(
    {
        Venue.BINANCE: MappingProxyType(
            {
                -2021: Answer.WOULD_TRIGGER,
                -4137: Answer.CLOSE_POSITION_REFUSED,
                -4138: Answer.CLOSE_POSITION_REFUSED,
            }
        ),
        Venue.BYBIT: MappingProxyType({}),
        Venue.OKX: MappingProxyType({}),
        Venue.KRAKEN: MappingProxyType({}),
    }
)
"""The venue codes B1 acts on. The U8 uniqueness code is NOT here until U8 pins it (V20): an
unknown 4xx is FAILED, and B1 then decides from its next confirming read."""


def mint_client_id(role: str) -> str:
    """A client id of P5's grammar with a guard role (gps, gfl, gfd): never core's."""
    if role not in venues.GUARD_ROLES:
        raise ValueError("a backstop client id carries a guard role")
    tail = "".join(secrets.choice(CROCKFORD) for _ in range(26))
    return f"{role}{BACKSTOP_BOOK}01{tail}"


def _segment(venue: Venue, symbol: str) -> str:
    if venue is Venue.BINANCE:
        return "COIN_M" if symbol.endswith("_PERP") else "USD_M"
    return {Venue.BYBIT: "BYBIT_LINEAR", Venue.OKX: "OKX_SWAP", Venue.KRAKEN: "KRAKEN_PF"}[venue]


def _number(value: Decimal | None) -> str:
    if value is None:
        raise ValueError("a backstop order needs this number")
    return format(value.normalize(), "f")


def _closing_side(action: Action, venue: Venue) -> str:
    sell = action.closes is Side.LONG
    if venue is Venue.BINANCE:
        return "SELL" if sell else "BUY"
    if venue is Venue.BYBIT:
        return "Sell" if sell else "Buy"
    return "sell" if sell else "buy"


BINANCE_ROW_PREFIX: Final = MappingProxyType({"USD_M": "BN-UM", "COIN_M": "BN-CM"})
"""The allow-list row prefix of each Binance segment (Binance-scoped: any other segment is a
KeyError, never the USD-M rows)."""


def _binance_row(action: Action, cid: str, segment: str) -> tuple[str, dict[str, str]]:
    prefix = BINANCE_ROW_PREFIX[segment]
    side = _closing_side(action, Venue.BINANCE)
    if action.form in {Form.STOP_CLOSE_POSITION, Form.STOP_QUANTITY}:
        params = {
            "algoType": "CONDITIONAL", "symbol": action.symbol, "side": side,
            "type": "STOP_MARKET", "triggerPrice": _number(action.price),
            "workingType": "MARK_PRICE", "priceProtect": "FALSE", "clientAlgoId": cid,
        }  # fmt: skip
        if action.form is Form.STOP_CLOSE_POSITION:
            params["closePosition"] = "true"
        else:
            params["quantity"], params["reduceOnly"] = _number(action.qty), "true"
        return f"{prefix}-ALGO-NEW", params
    params = {
        "symbol": action.symbol, "side": side, "quantity": _number(action.qty),
        "reduceOnly": "true", "newClientOrderId": cid,
        "selfTradePreventionMode": "EXPIRE_MAKER",
    }  # fmt: skip
    if action.form is Form.CLOSE_IOC:
        params |= {"type": "LIMIT", "timeInForce": "IOC", "price": _number(action.price)}
    else:
        params["type"] = "MARKET"
    return f"{prefix}-ORDER-NEW", params


def _bybit_row(action: Action, cid: str) -> tuple[str, dict[str, str]]:
    params = {
        "category": "linear", "symbol": action.symbol,
        "side": _closing_side(action, Venue.BYBIT), "qty": _number(action.qty),
        "reduceOnly": "true", "orderLinkId": cid, "positionIdx": "0",
        "smpType": "CancelTaker",
    }  # fmt: skip
    if action.form is Form.STOP_QUANTITY:
        params |= {
            "orderType": "Market", "triggerPrice": _number(action.price),
            "triggerBy": "MarkPrice",
            "triggerDirection": "2" if action.closes is Side.LONG else "1",
        }  # fmt: skip
    elif action.form is Form.CLOSE_IOC:
        params |= {"orderType": "Limit", "timeInForce": "IOC", "price": _number(action.price)}
    else:
        params["orderType"] = "Market"
    return "BY-ORDER-CREATE", params


def _okx_row(action: Action, cid: str) -> tuple[str, dict[str, str]]:
    base = {
        "instId": action.symbol, "tdMode": "isolated",
        "side": _closing_side(action, Venue.OKX), "sz": _number(action.qty),
        "reduceOnly": "true",
    }  # fmt: skip
    if action.form is Form.STOP_QUANTITY:
        return "OK-ALGO", base | {
            "ordType": "conditional", "algoClOrdId": cid, "slTriggerPx": _number(action.price),
            "slOrdPx": "-1", "slTriggerPxType": "mark",
        }  # fmt: skip
    if action.form is Form.CLOSE_IOC:
        return "OK-ORDER", base | {
            "ordType": "ioc", "px": _number(action.price), "clOrdId": cid,
            "stpMode": "cancel_taker",
        }  # fmt: skip
    return "OK-ORDER", base | {"ordType": "market", "clOrdId": cid, "stpMode": "cancel_taker"}


def _kraken_row(action: Action, cid: str) -> tuple[str, dict[str, str]]:
    base = {
        "symbol": action.symbol, "side": _closing_side(action, Venue.KRAKEN),
        "size": _number(action.qty), "cliOrdId": cid, "reduceOnly": "true",
    }  # fmt: skip
    if action.form is Form.STOP_QUANTITY:
        return "KR-W1", base | {
            "orderType": "stp",
            "stopPrice": _number(action.price),
            "triggerSignal": "mark",
        }
    # Kraken's mkt is a 1%-protected IOC: every close is the 6.D ioc collar at its price.
    return "KR-W1", base | {"orderType": "ioc", "limitPrice": _number(action.price)}


def backstop_request(action: Action, client_id: str) -> tuple[str, str, dict[str, str]]:
    """The venue row of one backstop action: (segment, row id, params)."""
    segment = _segment(action.venue, action.symbol)
    if action.venue is Venue.BINANCE:
        row, params = _binance_row(action, client_id, segment)
    elif action.venue is Venue.BYBIT:
        row, params = _bybit_row(action, client_id)
    elif action.venue is Venue.OKX:
        row, params = _okx_row(action, client_id)
    else:
        row, params = _kraken_row(action, client_id)
    return segment, row, params


def _venue_code(body: bytes) -> int | None:
    try:
        document: object = json.loads(body)
    except ValueError:
        return None
    if not isinstance(document, dict):
        return None
    for name in ("code", "retCode", "sCode"):
        value = document.get(name)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.lstrip("-").isdigit():
            return int(value)
    return None


_BINANCE_SUCCESS_CODE: Final = 200
_OKX_CODE_DIGITS: Final = 6


def _matching_id(row: Mapping[str, object], client_id: str | None, *names: str) -> bool:
    return client_id is None or all(row[name] == client_id for name in names if name in row)


def _binance_placement_code(document: Mapping[str, object], client_id: str | None) -> int | None:
    code = document.get("code", _BINANCE_SUCCESS_CODE)
    if type(code) is not int or not _matching_id(
        document, client_id, "clientAlgoId", "clientOrderId"
    ):
        return None
    if code != _BINANCE_SUCCESS_CODE:
        return (
            code
            if not {"status", "algoStatus", "success"} & document.keys() and code != 0
            else None
        )
    if (
        document.get("algoStatus", "NEW") != "NEW"
        or document.get("status", "NEW") not in ("NEW", "PARTIALLY_FILLED", "FILLED")
        or document.get("success", True) is not True
    ):
        return None
    return 0


def _okx_code(value: object) -> int | None:
    if (
        isinstance(value, str)
        and len(value) <= _OKX_CODE_DIGITS
        and value.isascii()
        and value.isdecimal()
    ):
        return int(value)
    return None


def _okx_placement_code(document: Mapping[str, object], client_id: str | None) -> int | None:
    top = _okx_code(document.get("code"))
    if top not in (0, 1, 2):
        return top
    rows = document.get("data")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        return None
    row = rows[0]
    if not _matching_id(row, client_id, "algoClOrdId", "clOrdId"):
        return None
    item = _okx_code(row.get("sCode"))
    return item if (top == 0) == (item == 0) else None


def _placement_answer(
    venue: Venue, body: bytes, codes: Mapping[int, Answer], client_id: str | None
) -> Answer:
    try:
        document = decode_object(body)
    except DecodeError:
        return Answer.UNCONFIRMED
    if venue is Venue.KRAKEN:
        status = document.get("sendStatus")
        if not isinstance(status, dict) or not _matching_id(status, client_id, "cliOrdId"):
            return Answer.UNCONFIRMED
        return Answer.ACKED if status.get("status") == "placed" else Answer.FAILED
    if venue is Venue.BINANCE:
        code = _binance_placement_code(document, client_id)
    elif venue is Venue.OKX:
        code = _okx_placement_code(document, client_id)
    else:
        value = document.get("retCode")
        result = document.get("result", {})
        if (
            type(value) is not int
            or not isinstance(document.get("retMsg", ""), str)
            or not isinstance(result, dict)
            or not _matching_id(result, client_id, "orderLinkId")
        ):
            return Answer.UNCONFIRMED
        code = value
    if code == 0:
        return Answer.ACKED
    return Answer.UNCONFIRMED if code is None else codes.get(code, Answer.UNCONFIRMED)


def classify_answer(
    venue: Venue,
    result: Delivered | Undelivered,
    codes: Mapping[Venue, Mapping[int, Answer]] = ANSWER_CODES,
    *,
    client_id: str | None = None,
) -> Answer:
    """The venue's answer to a backstop placement, as B1-B4 read it."""
    if isinstance(result, Undelivered):
        return Answer.FAILED if result.phase is wire.FaultPhase.CONNECT else Answer.UNKNOWN
    if result.status in _OK:
        if result.status != _OK.start:
            return Answer.UNCONFIRMED
        return _placement_answer(venue, result.body, codes.get(venue, {}), client_id)
    if result.status in _CLIENT_ERROR:
        code = _venue_code(result.body)
        found = None if code is None else codes.get(venue, {}).get(code)
        return Answer.FAILED if found is None else found
    return Answer.UNKNOWN


class BackstopWriter:
    """Signs and sends one backstop action: journal row first, then the BACKSTOP lane, the clock
    and the dispatcher (protect=True). Every action is risk-reducing by construction."""

    def __init__(  # noqa: PLR0913 - every seam explicit
        self,
        *,
        journal: Journal,
        dispatcher: Dispatcher,
        clocks: ExchangeClocks,
        weights: WeightBook,
        events: Events,
        clock: Clock,
        codes: Mapping[Venue, Mapping[int, Answer]] = ANSWER_CODES,
        mint: Callable[[str], str] = mint_client_id,
    ) -> None:
        self._journal = journal
        self._dispatcher = dispatcher
        self._clocks = clocks
        self._weights = weights
        self._events = events
        self._clock = clock
        self._codes = codes
        self._mint = mint
        self._claim_lock = threading.Lock()
        self._claimed: set[str] = set()
        self.sent: list[tuple[Action, str]] = []

    def _now_ms(self) -> int:
        return self._clock.monotonic_ns() // NS_PER_MS

    def _refused(self, action: Action, why: str) -> Answer:
        self._events.record(
            "BACKSTOP_NOT_SENT",
            {"venue": action.venue.value, "backstop": action.backstop.value, "why": why},
        )
        return Answer.FAILED

    def place(
        self, action: Action, *, authorize: Callable[[], bool] | None = None
    ) -> tuple[Answer, str | None]:
        """(the answer, the client id it was sent under or None when nothing was signed)."""
        cid = self._mint(action.role.value.lower())
        with self._claim_lock:
            busy = cid in self._claimed
            if not busy:
                self._claimed.add(cid)
        if busy:
            return self._refused(action, "CLIENT_ID_BUSY"), None
        try:
            # The claim prevents a second guard placement racing this read, without holding
            # its lock across the journal lookup, append, signing, or network operations.
            try:
                exists = self._journal.placement_exists(cid)
            except (JournalError, OSError, sqlite3.Error):
                return self._refused(action, "JOURNAL"), None
            if exists:
                return self._refused(action, "CLIENT_ID_USED"), None
            return self._place_claimed(action, cid, authorize=authorize)
        finally:
            with self._claim_lock:
                self._claimed.remove(cid)

    def _place_claimed(  # noqa: C901, PLR0912 -- Keep the bounded operation together
        self, action: Action, cid: str, *, authorize: Callable[[], bool] | None
    ) -> tuple[Answer, str | None]:
        try:
            segment, row, params = backstop_request(action, cid)
            canonical = venues.build(action.venue, segment, row, params, minter=venues.Minter.GUARD)
        except (ValueError, KeyError, venues.AllowlistRefusedError, venues.AllowlistDataError):
            return self._refused(action, "FORM"), None
        if not self._dispatcher.ready(action.venue):
            return self._refused(action, "KEY_MISSING"), None
        key = WriteKey(action.venue.value, segment, action.symbol, cid)
        try:
            # Journal before effect: the row exists before any signature (4.4).
            self._journal.record(key, cid, WriteState.INTENT, action=WriteAction.PLACE)
        except (JournalError, OSError):
            return self._refused(action, "JOURNAL"), None
        try:
            basis = self._clocks.sign_basis_ms(action.venue)
        except ClockError:
            self._close(key, cid, WriteState.NOT_SENT)
            return self._refused(action, "CLOCK"), None
        authorization_error = False
        if authorize is None:
            for event in self._weights.charge(
                action.venue, Lane.BACKSTOP, canonical.weight, now_ms=self._now_ms()
            ):
                self._events.record(event.value, {"venue": action.venue.value})
            result = self._dispatcher.send(
                action.venue, canonical, sign_basis_ms=basis, protect=True
            )
        else:
            weight = self._weights.reserve(
                action.venue,
                Lane.BACKSTOP,
                canonical.weight,
                now_ms=self._now_ms(),
                open_entry_cancel=False,
                refusable=False,
            )
            if not isinstance(weight, WeightReservation):
                self._close(key, cid, WriteState.NOT_SENT)
                return self._refused(action, "WEIGHT_RESERVATION"), None
            permit = _BoundProtectPermit(key, canonical, authorize, self._now_ms)
            try:
                result = self._dispatcher.send_protected(
                    action.venue, canonical, sign_basis_ms=basis, permit=permit
                )
            except BaseException:
                # The dispatcher failed without a transport outcome: conservatively retain
                # the uncertain effect and charge; never manufacture NOT_SENT.
                accepted_at = permit.accepted_at_ms
                for event in self._weights.commit(
                    weight, now_ms=self._now_ms() if accepted_at is None else accepted_at
                ):
                    self._events.record(event.value, {"venue": action.venue.value})
                self._close(key, cid, WriteState.FAULT)
                raise
            if isinstance(result, Undelivered) and result.phase is wire.FaultPhase.CONNECT:
                self._weights.release(weight)
            else:
                accepted_at = permit.accepted_at_ms
                for event in self._weights.commit(
                    weight, now_ms=self._now_ms() if accepted_at is None else accepted_at
                ):
                    self._events.record(event.value, {"venue": action.venue.value})
            authorization_error = permit.error is not None
        self.sent.append((action, cid))
        if isinstance(result, Undelivered):
            state = (
                WriteState.NOT_SENT
                if result.phase is wire.FaultPhase.CONNECT
                else (WriteState.FAULT)
            )
            self._close(key, cid, state, phase=result.phase.value)
        else:
            body = result.body.decode("utf-8", errors="replace")
            self._close(key, cid, WriteState.SENT, status=result.status, body=body)
        if authorization_error:
            self._events.record("BACKSTOP_AUTHORIZATION_FAILED", {"venue": action.venue.value})
        answer = classify_answer(action.venue, result, self._codes, client_id=cid)
        self._events.record(
            "BACKSTOP_SENT",
            {
                "venue": action.venue.value,
                "backstop": action.backstop.value,
                "trigger": action.trigger.value,
                "attribution": action.attribution.value,
                "answer": answer.value,
            },
        )
        return answer, cid

    def _close(
        self,
        key: WriteKey,
        cid: str,
        state: WriteState,
        *,
        action: WriteAction = WriteAction.PLACE,
        status: int | None = None,
        body: str | None = None,
        phase: str | None = None,
    ) -> None:
        try:
            self._journal.record(
                key, cid, state, action=action, status=status, body=body, phase=phase
            )
        except (JournalError, OSError):
            self._events.record("JOURNAL_FAILED", {"venue": key.venue})

    def cancel(self, venue: Venue, symbol: str, client_id: str) -> bool:
        """Cancel one of sbox's own stops (the bridge's step (iv)); journal row first."""
        segment = _segment(venue, symbol)
        if venue is Venue.BINANCE:
            placement = f"{BINANCE_ROW_PREFIX[segment]}-ALGO-NEW"
        else:
            placement = {
                Venue.BYBIT: "BY-ORDER-CREATE",
                Venue.OKX: "OK-ALGO",
                Venue.KRAKEN: "KR-W1",
            }[venue]
        row, symbol_name, id_name = CANCEL_FOR[placement]
        params = {id_name: client_id}
        if symbol_name:
            params[symbol_name] = symbol
        if venue is Venue.BYBIT:
            params["category"] = "linear"
        try:
            canonical = venues.build(venue, segment, row, params, minter=venues.Minter.GUARD)
        except (venues.AllowlistRefusedError, venues.AllowlistDataError):
            return False
        if not self._dispatcher.ready(venue):
            return False
        key = WriteKey(venue.value, segment, symbol, client_id)
        try:
            self._journal.record(key, client_id, WriteState.INTENT, action=WriteAction.CANCEL)
        except (JournalError, OSError):
            return False
        try:
            basis = self._clocks.sign_basis_ms(venue)
        except ClockError:
            self._close(key, client_id, WriteState.NOT_SENT, action=WriteAction.CANCEL)
            return False
        self._weights.charge(venue, Lane.BACKSTOP, canonical.weight, now_ms=self._now_ms())
        result = self._dispatcher.send(venue, canonical, sign_basis_ms=basis, protect=True)
        if isinstance(result, Undelivered):
            self._close(
                key, client_id, WriteState.FAULT, action=WriteAction.CANCEL,
                phase=result.phase.value,
            )  # fmt: skip
            return False
        body = result.body.decode("utf-8", errors="replace")
        self._close(
            key, client_id, WriteState.SENT, action=WriteAction.CANCEL,
            status=result.status, body=body,
        )  # fmt: skip
        return result.status in _OK


class Writer(Protocol):
    def place(
        self, action: Action, *, authorize: Callable[[], bool] | None = None
    ) -> tuple[Answer, str | None]: ...

    def cancel(self, venue: Venue, symbol: str, client_id: str) -> bool: ...


# ---------------------------------------------------------------------------------------------
# The shell
# ---------------------------------------------------------------------------------------------


class Stream(Protocol):
    """A relay subscription (gate/relay.Subscription): drained frames, None for a gap."""

    def drain(self) -> Sequence[str | ScopedFrame | SessionStatus | None]: ...


@dataclass(slots=True)
class ShellState:
    published: Published | None = None
    reads: int = 0
    failed_reads: int = 0


@dataclass(frozen=True, slots=True)
class KeyReadCheck:
    """Actual signed observations; neither this DATA nor an empty problem list grants activation."""

    permission: PermissionRead | None
    positions: tuple[PositionRead, ...]
    problems: tuple[str, ...]
    observed_at_ns: int
    reported_expiry: str | None = None


class GuardShell:
    """SI6's runtime in sbox: reads, streams, B1-B4 and GuardFacts, one ``tick`` at a time."""

    def __init__(  # noqa: PLR0913 - every part explicit
        self,
        *,
        runtime: GuardRuntime,
        publisher: FactsPublisher,
        schedule: ReadSchedule,
        b1: B1Engine,
        b2: B2Flatten,
        reader: GuardReader,
        writer: Writer,
        market: MarketThread | None = None,
        streams: Mapping[Venue, Stream] | None = None,
        events: Events | None = None,
        uniqueness_codes: Mapping[Venue, frozenset[int]] | None = None,
        quantity_stop_coexists: frozenset[Venue] = frozenset({Venue.BINANCE}),
        economic_store: EconomicStore | None = None,
        ownership: Journal | None = None,
    ) -> None:
        self.events = events
        self.uniqueness_codes = dict(uniqueness_codes or {})
        """U8's pinned two-stops refusal per venue (empty until U8 pins it: V20)."""
        self.quantity_stop_coexists = quantity_stop_coexists
        self.runtime = runtime
        self.publisher = publisher
        self.schedule = schedule
        self.b1 = b1
        self.b2 = b2
        self.reader = reader
        self.writer = writer
        self.market = market
        self.streams = dict(streams or {})
        self.state = ShellState()
        self._facts_relay: Relay | None = None
        self.economic_store = economic_store
        self.ownership = ownership
        self._economic_snapshots: dict[Venue, EconomicSnapshot] = {}
        self._lock = threading.RLock()
        self._confirming: dict[tuple[Venue, str], ConfirmRead] = {}
        self._star_pending: dict[tuple[Venue, str], int] = {}
        self._star_active: set[tuple[Venue, str]] = set()
        self._star_purpose: dict[tuple[Venue, str], str] = {}
        self._star_sequence = 0
        self._history_work: dict[Venue, HistoryCursor] = {}
        self._protection_marks: dict[tuple[Venue, str], tuple[Decimal, int]] = {}
        self._temporary_risk: dict[tuple[Venue, str], tuple[PositionRiskFacts, TemporaryStop]] = {}
        self._temporary_versions: dict[
            tuple[Venue, str], tuple[int, int | None, int | None, int | None]
        ] = {}
        self._day_attempts: dict[
            Venue, tuple[int, int, int, int, tuple[tuple[str, Decimal], ...]]
        ] = {}
        self._metadata_work: dict[Venue, HistoryCursor] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        publisher.attach()
        if economic_store is not None:
            self._restore_economics()
            runtime.bind_entry_recorder(self._record_entry)

    def _record_entry(self, request: wire.WriteRequest, entry: Pending) -> None:
        store = self.economic_store
        if store is None:
            raise ValueError("guard economic owner is unavailable")
        store.entry_signing(
            request.venue,
            request.segment,
            entry.symbol,
            request.client_id,
            arming=entry.arming,
            declared_stop=entry.declared_stop,
        )

    def _apply_economic_metadata(self, venue: Venue, body: bytes) -> None:
        document = _economic_json(body)
        if venue is Venue.BINANCE:
            rows = _economic_list(document, "symbols")
        elif venue is Venue.BYBIT:
            if not isinstance(document, dict) or document.get("retCode") != 0:
                raise ViewError("Bybit metadata read failed")
            rows = _economic_list(document.get("result"), "list")
        elif venue is Venue.OKX:
            if not isinstance(document, dict) or document.get("code") != "0":
                raise ViewError("OKX metadata read failed")
            rows = _economic_list(document, "data")
        else:
            if not isinstance(document, dict) or document.get("result") != "success":
                raise ViewError("Kraken metadata read failed")
            rows = _economic_list(document, "instruments")
        parsed: dict[str, EconomicInstrument] = {}
        item = self.runtime.venues[venue]
        for row in rows:
            name = row.get("instId") if venue is Venue.OKX else row.get("symbol")
            if type(name) is not str or name not in item.meta:
                continue
            parsed[name] = normalize_instrument(venue, row)
        with self.runtime.locked():
            for name, instrument in parsed.items():
                original = item.meta[name]
                if original.family is not instrument.family:
                    raise ViewError("economic instrument family differs from the own risk metadata")
                if original.economic is not None and original.economic != instrument:
                    raise ViewError(
                        "an economic instrument changed while its inventory is retained"
                    )
                item.meta[name] = replace(original, economic=instrument)

    def _economic_instrument(self, venue: Venue, symbol: str) -> EconomicInstrument:
        with self.runtime.locked():
            meta = self.runtime.venues[venue].meta.get(symbol)
            instrument = None if meta is None else meta.economic
        if instrument is None:
            raise AllocationHoldError("NATIVE_ECONOMIC_METADATA_MISSING")
        return instrument

    def _economic_lineage(
        self, instrument: EconomicInstrument, client_id: str, signed_qty: Fraction
    ) -> bool:
        """An original entry is durably known; a reducer inherits only actual own carry."""
        store = self.economic_store
        if store is None:
            raise AllocationHoldError("NATIVE_FILL_OWNERSHIP_MISSING")
        self._economic_owned(instrument, client_id)
        original = store.entry_arming(
            instrument.venue, instrument.segment, instrument.symbol, client_id
        )
        if original is not None:
            return original
        snapshot = self._economic_snapshots.get(instrument.venue)
        if snapshot is not None and snapshot.allocator is not None:
            state = decode_state(dict(snapshot.allocator))
            prior = next((p for p in state.positions if p.instrument == instrument), None)
            if (
                prior is not None
                and signed_qty * prior.signed_qty < 0
                and abs(signed_qty) <= abs(prior.signed_qty)
            ):
                return prior.arming
        raise AllocationHoldError("ORIGINAL_ENTRY_LINEAGE_MISSING")

    def _economic_owned(self, instrument: EconomicInstrument, client_id: str) -> None:
        journal = self.ownership
        key = WriteKey(instrument.venue.value, instrument.segment, instrument.symbol, client_id)
        if journal is None or not client_id or not journal.may_be_live(key):
            raise AllocationHoldError("NATIVE_FILL_NOT_JOURNAL_OWNED")

    def _owned_fill_input(
        self,
        venue: Venue,
        row: Mapping[str, object],
        client_id: str,
        transaction: Mapping[str, object] | None = None,
    ) -> tuple[ClosedFill, tuple[str, ...]]:
        symbol = row.get("instId") if venue is Venue.OKX else row.get("symbol")
        if type(symbol) is not str:
            raise AllocationHoldError("NATIVE_FILL_SYMBOL_MISSING")
        instrument = self._economic_instrument(venue, symbol)
        self._economic_owned(instrument, client_id)
        origin = (
            symbol,
            _native_text(row, "ordId" if venue is Venue.OKX else "orderId"),
            client_id,
        )
        parsed = normalize_fill(
            venue,
            row,
            instrument=instrument,
            usd_price=Fraction(1),
            arming=False,
            client_id=client_id,
        )
        if venue is Venue.BYBIT:
            if transaction is None:
                raise AllocationHoldError("BYBIT_NATIVE_EXECUTION_CASH_JOIN_REQUIRED")
            parsed = self._economic_bybit_trade(parsed, row, transaction, client_id)
        return parsed, origin

    def _economic_fill(
        self,
        venue: Venue,
        row: Mapping[str, object],
        client_id: str,
        transaction: Mapping[str, object] | None = None,
    ) -> NativeBooking:
        parsed, origin = self._owned_fill_input(venue, row, client_id, transaction)
        instrument = parsed.instrument
        store = self.economic_store
        declared_stop = (
            None
            if store is None
            else store.entry_stop(venue, instrument.segment, instrument.symbol, client_id)
        )
        known = self._economic_known_group((parsed,), origin)
        if known is not None:
            return NativeBooking(known, origin, declared_stop=declared_stop)
        filled = replace(
            parsed,
            arming=self._economic_lineage(instrument, client_id, parsed.signed_qty),
        )
        return NativeBooking((filled,), origin, declared_stop=declared_stop)

    def _economic_bybit_trade(
        self,
        fill: ClosedFill,
        row: Mapping[str, object],
        cash: Mapping[str, object],
        client_id: str,
    ) -> ClosedFill:
        instrument = fill.instrument
        matching = (
            cash.get("type") == "TRADE"
            and cash.get("category") == "linear"
            and cash.get("symbol") == instrument.symbol
            and _native_text(cash, "tradeId") == _native_text(row, "execId")
            and _native_text(cash, "orderId") == _native_text(row, "orderId")
            and cash.get("orderLinkId") in ("", client_id)
            and str(cash.get("side")).upper() == str(row.get("side")).upper()
            and cash.get("currency") == instrument.settle_asset
            and _native_amount(cash, "qty") * instrument.quantity_multiplier == abs(fill.signed_qty)
            and _native_amount(cash, "tradePrice") == fill.price
            and -_native_amount(cash, "fee") == fill.fee
        )
        if not matching:
            raise AllocationHoldError("BYBIT_NATIVE_EXECUTION_CASH_JOIN_MISMATCH")
        if "funding" not in cash:
            raise ViewError("Bybit native trade lacks its funding component")
        if cash["funding"] != "" and _native_amount(cash, "funding"):
            raise AllocationHoldError("BYBIT_TRADE_FUNDING_ALLOCATION_REQUIRED")
        if cash.get("extraFees") not in (None, "", []) or cash.get("transSubType") not in (
            None,
            "",
        ):
            raise AllocationHoldError("BYBIT_TRADE_EXTRA_COMPONENTS_REQUIRED")
        gross = _native_amount(cash, "cashFlow")
        if _native_amount(cash, "change") != gross + fill.fee:
            raise AllocationHoldError("BYBIT_NATIVE_TRADE_CASH_COMPONENTS_MISMATCH")
        after = _native_amount(cash, "size") * instrument.quantity_multiplier
        return replace(fill, gross_realized_pnl=gross, position_before=after - fill.signed_qty)

    def _economic_known_group(
        self,
        events: tuple[ClosedFill | Funding | SessionSettlement, ...],
        origin: tuple[str, ...] = (),
    ) -> tuple[ClosedFill | Funding | SessionSettlement, ...] | None:
        """An overlap keeps proven original arming, even after its carry is fully closed."""
        store = self.economic_store
        if store is None:
            raise AllocationHoldError("ECONOMIC_OWNER_MISSING")
        identity = _economic_identity(events, origin)
        digest = store.source_digest(
            events[0].instrument.venue, identity.stream, identity.source_id
        )
        if digest is None:
            return None
        for arming in (False, True):
            candidate = tuple(
                replace(part, arming=arming) if isinstance(part, ClosedFill) else part
                for part in events
            )
            if _economic_identity(candidate, origin).sha256 == digest:
                return candidate
        raise AllocationHoldError("COMPLETED_NATIVE_SOURCE_CHANGED")

    def _economic_page(
        self, venue: Venue, row: ReadRow
    ) -> EconomicWork[tuple[list[dict[str, object]], str | None]]:
        answer = self._economic_read_answer((yield NativeRead(venue, row)))

        document = _economic_json(answer.body)
        if venue is Venue.BINANCE:
            if not isinstance(document, list) or any(not isinstance(r, dict) for r in document):
                raise ViewError("Binance economic read lacks its row list")
            return document, None
        return self._economic_page_document(venue, row, document, answer.headers)

    def _economic_read_answer(self, answer: ReadAnswer | None) -> ReadAnswer:
        if answer is None or answer.status not in _OK:
            self.state.failed_reads += 1
            raise AllocationHoldError("NATIVE_ECONOMIC_READ_INCOMPLETE")
        self.state.reads += 1
        return answer

    def _economic_page_document(
        self, venue: Venue, row: ReadRow, document: object, headers: Mapping[str, str]
    ) -> tuple[list[dict[str, object]], str | None]:
        token: object = None
        if venue is Venue.BYBIT:
            if not isinstance(document, dict) or document.get("retCode") != 0:
                raise ViewError("Bybit economic read failed")
            result = document.get("result")
            rows = _economic_list(result, "list")
            token = result.get("nextPageCursor") if isinstance(result, dict) else None
        elif venue is Venue.OKX:
            if not isinstance(document, dict) or document.get("code") != "0":
                raise ViewError("OKX economic read failed")
            rows = _economic_list(document, "data")
        else:
            rows = _economic_list(
                document, "logs" if row.path.endswith("/account-log") else "elements"
            )
            token = document.get("continuationToken") if isinstance(document, dict) else None
            header = next(
                (
                    value
                    for key, value in headers.items()
                    if key.lower() == "next-continuation-token"
                ),
                None,
            )
            if header is not None and token not in (None, "", header):
                raise ViewError("Kraken economic pagination token differs")
            token = header or token
        if token in (None, ""):
            return rows, None
        if type(token) is not str:
            raise ViewError("native economic pagination token is not text")
        return rows, token

    def _economic_pages(
        self,
        venue: Venue,
        row: ReadRow,
        *,
        after_key: str | None = None,
        identity_key: str = "billId",
    ) -> EconomicWork[list[dict[str, object]]]:
        """Drain one bounded complete source window, retaining original native row identities."""
        found: list[dict[str, object]] = []
        token: str | None = None
        while not self._stop.is_set():
            params = dict(row.params)
            if token is not None:
                if after_key is None:
                    raise ViewError("native source unexpectedly requires pagination")
                params[after_key] = token
            rows, following = yield from self._economic_page(venue, replace(row, params=params))
            found.extend(rows)
            if len(found) > HISTORY_WINDOW_ROWS:
                raise AllocationHoldError("NATIVE_HISTORY_WINDOW_FULL")
            page_rows = int(
                row.params.get("limit", row.params.get("count", str(HISTORY_PAGE_ROWS)))
            )
            if following is None and len(rows) >= page_rows:
                if venue is Venue.OKX:
                    value = rows[-1].get(identity_key)
                    if type(value) is not str or not value:
                        raise ViewError("OKX economic page lacks its native continuation id")
                    following = value
                elif venue is Venue.BINANCE:
                    raise AllocationHoldError("NATIVE_HISTORY_WINDOW_FULL")
                elif venue is Venue.KRAKEN and row.path.endswith("/account-log"):
                    following = str(_native_ms(rows[-1], "id") + 1)
            if following is None:
                return found
            if following == token:
                raise ViewError("native economic pagination made no progress")
            token = following
        raise AllocationHoldError("NATIVE_HISTORY_CANCELLED")

    def _economic_native_rows(
        self, venue: Venue, symbol: str, since_ms: int, until_ms: int
    ) -> EconomicWork[tuple[list[dict[str, object]], list[dict[str, object]]]]:
        """The independent guard reads actual fills and actual posted costs, never core outcomes."""
        start, end, count = str(since_ms), str(until_ms), str(HISTORY_PAGE_ROWS)
        if venue is Venue.BINANCE:
            fills = yield from self._economic_pages(
                venue,
                _row(
                    "USD_M",
                    "/fapi/v1/userTrades",
                    symbol=symbol,
                    startTime=start,
                    endTime=end,
                    limit=count,
                ),
            )
        elif venue is Venue.BYBIT:
            fills = yield from self._economic_pages(
                venue,
                _row(
                    "BYBIT_LINEAR",
                    "/v5/execution/list",
                    category="linear",
                    execType="Trade",
                    symbol=symbol,
                    startTime=start,
                    endTime=end,
                    limit=count,
                ),
                after_key="cursor",
            )
        elif venue is Venue.OKX:
            fills = yield from self._economic_pages(
                venue,
                _row(
                    "OKX_SWAP",
                    "/api/v5/trade/fills-history",
                    instType="SWAP",
                    instId=symbol,
                    begin=start,
                    end=end,
                    limit=count,
                ),
                after_key="after",
            )
        else:
            fills = yield from self._economic_pages(
                venue,
                _row(
                    "KRAKEN_PF",
                    "/api/history/v3/positions",
                    tradeable=symbol,
                    since=start,
                    before=end,
                    sort="asc",
                    count=count,
                ),
                after_key="continuation_token",
            )
        return fills, []  # Account-level posted cash is read once for the same complete window.

    def _economic_cash_rows(
        self, venue: Venue, since_ms: int, until_ms: int
    ) -> EconomicWork[list[dict[str, object]]]:
        start, end, count = str(since_ms), str(until_ms), str(HISTORY_PAGE_ROWS)
        if venue is Venue.BINANCE:
            return (
                yield from self._economic_pages(
                    venue,
                    _row(
                        "USD_M",
                        "/fapi/v1/income",
                        startTime=start,
                        endTime=end,
                        limit=count,
                    ),
                )
            )
        if venue is Venue.BYBIT:
            return (
                yield from self._economic_pages(
                    venue,
                    _row(
                        "BYBIT_LINEAR",
                        "/v5/account/transaction-log",
                        accountType="UNIFIED",
                        startTime=start,
                        endTime=end,
                        limit="50",
                    ),
                    after_key="cursor",
                )
            )
        if venue is Venue.OKX:
            return (
                yield from self._economic_pages(
                    venue,
                    _row(
                        "OKX_SWAP",
                        "/api/v5/account/bills-archive",
                        begin=start,
                        end=end,
                        limit=count,
                    ),
                    after_key="after",
                )
            )
        return (
            yield from self._economic_pages(
                venue,
                _row(
                    "KRAKEN_PF",
                    "/api/history/v3/account-log",
                    since=start,
                    before=end,
                    sort="asc",
                    count=count,
                ),
                after_key="from",
            )
        )

    def _economic_flow(self, venue: Venue, row: Mapping[str, object]) -> NativeFlow | None:
        fields = {
            Venue.BINANCE: ("incomeType", "asset", "income", "tranId", "time", {"TRANSFER"}),
            Venue.BYBIT: (
                "type",
                "currency",
                "change",
                "id",
                "transactionTime",
                {"TRANSFER_IN", "TRANSFER_OUT"},
            ),
            Venue.OKX: ("subType", "ccy", "balChg", "billId", "ts", {"11", "12"}),
            Venue.KRAKEN: (
                "info",
                "asset",
                "new_balance",
                "id",
                "date",
                {
                    "deposit",
                    "withdrawal",
                    "transfer",
                    "admin transfer",
                    "subaccount transfer",
                    "cross-exchange transfer",
                },
            ),
        }
        kind, asset, amount, identity, utc, accepted = fields[venue]
        if str(row.get(kind)) not in accepted:
            return None
        if row.get(asset) not in ({"USD"} if venue is Venue.KRAKEN else {"USDT", "USDC"}):
            raise AllocationHoldError("NATIVE_FLOW_USD_QUOTE_REQUIRED")
        value = _native_amount(row, amount)
        if venue is Venue.KRAKEN:
            if row.get("margin_account") != "flex":
                return None  # a holding-wallet movement does not fund the perpetual venue
            value -= _native_amount(row, "old_balance")
        at = _native_ms(row, utc) * NS_PER_MS
        native_id = _native_text(row, identity)
        digest = hashlib.sha256(
            json.dumps(
                [venue.value, str(row[kind]), native_id, at, str(value), row[asset]],
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("ascii")
        ).hexdigest()
        return NativeFlow(
            SourceIdentity(
                stream=f"{venue.value}_CASH_FLOW:{row[kind]}",
                source_id=native_id,
                sha256=digest,
            ),
            at,
            value,
        )

    def _economic_cash_window(
        self, venue: Venue, since_ms: int, until_ms: int, owners: Mapping[str, str]
    ) -> EconomicWork[NativeCashWindow]:
        parser = {
            Venue.BINANCE: _cash_binance,
            Venue.BYBIT: _cash_bybit,
            Venue.OKX: _cash_okx,
            Venue.KRAKEN: _cash_kraken,
        }[venue]
        stamp = {
            Venue.BINANCE: "time",
            Venue.BYBIT: "transactionTime",
            Venue.OKX: "ts",
            Venue.KRAKEN: "date",
        }[venue]
        total = Fraction(0)
        posted: list[CashDelta] = []
        nonflow_at_ns: set[int] = set()
        flows: list[NativeFlow] = []
        costs: list[dict[str, object]] = []
        trades: dict[tuple[str, str], dict[str, object]] = {}
        identities = {
            Venue.BINANCE: ("incomeType", "tranId"),
            Venue.BYBIT: ("id",),
            Venue.OKX: ("billId",),
            Venue.KRAKEN: ("id",),
        }
        native_rows = yield from self._economic_cash_rows(venue, since_ms, until_ms)
        seen: dict[tuple[str, ...], dict[str, object]] = {}
        for row in native_rows:
            if not since_ms <= _native_ms(row, stamp) <= until_ms:
                raise ViewError("native posted cash is outside its requested window")
            amount, kind = parser(row)
            if kind in {"outside", "position"} or not _new_native_row(seen, row, identities[venue]):
                continue
            total += amount
            at_ns = _native_ms(row, stamp) * NS_PER_MS
            posted.append(CashDelta(at_ns=at_ns, amount=amount))
            if kind != "flow":
                nonflow_at_ns.add(at_ns)
            if kind == "flow":
                flow = self._economic_flow(venue, row)
                if flow is None:
                    raise AllocationHoldError("NATIVE_FLOW_CLASSIFICATION_REQUIRED")
                flows.append(flow)
            elif kind == "cost":
                symbol = _native_text(row, "instId" if venue is Venue.OKX else "symbol")
                self._economic_instrument(venue, symbol)
                costs.append(row)
            elif kind == "trade":
                (yield from self._economic_cash_trade(venue, row, owners, trades))
        return NativeCashWindow(
            total,
            tuple(flows),
            tuple(costs),
            MappingProxyType(trades),
            tuple(posted),
            frozenset(nonflow_at_ns),
        )

    def _economic_cash_trade(
        self,
        venue: Venue,
        row: dict[str, object],
        owners: Mapping[str, str],
        trades: dict[tuple[str, str], dict[str, object]],
    ) -> EconomicWork[None]:
        if venue is Venue.KRAKEN:
            execution = row.get("execution")
            if type(execution) is str and execution:
                client = owners.get(execution)
                if client is None:
                    raise AllocationHoldError("KRAKEN_CASH_EXECUTION_ORDER_JOIN_MISSING")
                contract = _native_text(row, "contract")
                self._economic_owned(self._economic_instrument(venue, contract), client)
            elif row.get("info") != "settlement":
                raise AllocationHoldError("KRAKEN_CASH_EXECUTION_ORDER_JOIN_MISSING")
            return
        symbol = _native_text(row, "instId" if venue is Venue.OKX else "symbol")
        instrument = self._economic_instrument(venue, symbol)
        if venue is Venue.BYBIT:
            key = symbol, _native_text(row, "tradeId")
            if key in trades and trades[key] != row:
                raise ViewError("Bybit native trade cash identity changed")
            self._economic_owned(instrument, (yield from self._economic_client(venue, row)))
            trades[key] = row

    def _economic_window_cash(
        self, venue: Venue, rows: list[tuple[int, str, dict[str, object]]], cash: NativeCashWindow
    ) -> None:
        """Independently posted cash must account for actual native fills, costs and flows."""
        expected = sum((flow.amount for flow in cash.flows), Fraction(0))
        bybit_seen: set[tuple[str, str]] = set()
        for _at, kind, row in rows:
            if kind != "fill":
                continue
            if venue is Venue.BINANCE:
                expected += _native_amount(row, "realizedPnl") - _native_amount(row, "commission")
            elif venue is Venue.BYBIT:
                key = _native_text(row, "symbol"), _native_text(row, "execId")
                transaction = cash.bybit_trades.get(key)
                if transaction is None:
                    raise AllocationHoldError("BYBIT_NATIVE_EXECUTION_CASH_JOIN_REQUIRED")
                expected += _native_amount(transaction, "cashFlow") - _native_amount(row, "execFee")
                bybit_seen.add(key)
            elif venue is Venue.OKX:
                expected += _native_amount(row, "fillPnl") + _native_amount(row, "fee")
            else:
                event = row.get("event")
                position = event.get("PositionUpdate") if isinstance(event, dict) else None
                if not isinstance(position, dict):
                    raise ViewError("Kraken native cash lacks its position update")
                expected += (
                    _native_amount(position, "realizedPnL")
                    + _native_amount(position, "realizedFunding")
                    - _native_amount(position, "fee")
                )
        if venue is Venue.BYBIT and bybit_seen != set(cash.bybit_trades):
            raise AllocationHoldError("BYBIT_NATIVE_TRADE_EXECUTION_PREFIX_INCOMPLETE")
        for row in cash.costs:
            amount, _kind = {
                Venue.BINANCE: _cash_binance,
                Venue.BYBIT: _cash_bybit,
                Venue.OKX: _cash_okx,
            }[venue](row)
            expected += amount
        if expected != cash.total:
            raise AllocationHoldError("NATIVE_POSTED_CASH_PREFIX_MISMATCH")

    def _economic_client(self, venue: Venue, row: Mapping[str, object]) -> EconomicWork[str]:
        field = {Venue.BYBIT: "orderLinkId", Venue.OKX: "clOrdId"}.get(venue)
        if field is not None and type(row.get(field)) is str and row[field]:
            return str(row[field])
        symbol = _native_text(row, "instId" if venue is Venue.OKX else "symbol")
        order_id = _native_text(row, "ordId" if venue is Venue.OKX else "orderId")
        if venue is Venue.BINANCE:
            answer = self._economic_read_answer(
                (
                    yield NativeRead(
                        venue, _row("USD_M", "/fapi/v1/order", symbol=symbol, orderId=order_id)
                    )
                )
            )
            document = _economic_json(answer.body)
            if (
                not isinstance(document, dict)
                or str(document.get("orderId")) != order_id
                or document.get("symbol") != symbol
            ):
                raise ViewError("Binance fill order join is missing")
            return _native_text(document, "clientOrderId")
        if venue is Venue.BYBIT:
            rows, token = yield from self._economic_page(
                venue,
                _row(
                    "BYBIT_LINEAR",
                    "/v5/order/history",
                    category="linear",
                    orderId=order_id,
                ),
            )
        else:
            rows, token = yield from self._economic_page(
                venue,
                _row(
                    "OKX_SWAP",
                    "/api/v5/trade/order",
                    instId=symbol,
                    ordId=order_id,
                ),
            )
        id_key = "orderId" if venue is Venue.BYBIT else "ordId"
        matches = [native for native in rows if str(native.get(id_key)) == order_id]
        if token is not None or len(matches) != 1:
            raise ViewError("native fill order join is incomplete")
        return _native_text(matches[0], "orderLinkId" if venue is Venue.BYBIT else "clOrdId")

    def _economic_kraken_owners(
        self, symbol: str, since_ms: int, until_ms: int
    ) -> EconomicWork[dict[str, str]]:
        rows = yield from self._economic_pages(
            Venue.KRAKEN,
            _row(
                "KRAKEN_PF",
                "/api/history/v3/executions",
                tradeable=symbol,
                since=str(since_ms),
                before=str(until_ms),
                sort="asc",
                count=str(HISTORY_PAGE_ROWS),
            ),
            after_key="continuation_token",
        )
        owners: dict[str, str] = {}
        for row in rows:
            event = row.get("event")
            wrapper = event.get("execution") if isinstance(event, dict) else None
            execution = wrapper.get("execution") if isinstance(wrapper, dict) else None
            order = execution.get("order") if isinstance(execution, dict) else None
            if not isinstance(order, dict) or not isinstance(execution, dict):
                raise ViewError("Kraken native execution/order join is missing")
            if order.get("tradeable") != symbol:
                raise ViewError("Kraken native execution instrument differs")
            identity = _native_text(execution, "uid")
            client = _native_text(order, "clientId")
            if identity in owners and owners[identity] != client:
                raise ViewError("Kraken native execution ownership changed")
            owners[identity] = client
        return owners

    def _owned_kraken_inputs(
        self, wrapper: Mapping[str, object], owners: Mapping[str, str]
    ) -> tuple[NativeBooking, EconomicInstrument, str | None, Fraction]:
        event = wrapper.get("event")
        row = event.get("PositionUpdate") if isinstance(event, dict) else None
        if not isinstance(row, dict):
            raise ViewError("Kraken position update is missing")
        instrument = self._economic_instrument(Venue.KRAKEN, _native_text(row, "tradeable"))
        client: str | None = None
        delta = Fraction(0)
        origin: tuple[str, ...] = ()
        if row.get("updateReason") == "trade":
            client = owners.get(_native_text(row, "executionUid"))
            if client is None:
                raise AllocationHoldError("KRAKEN_EXECUTION_ORDER_JOIN_MISSING")
            self._economic_owned(instrument, client)
            origin = (instrument.symbol, _native_text(row, "executionUid"), client)
            delta = (
                _native_amount(row, "newPosition") - _native_amount(row, "oldPosition")
            ) * instrument.quantity_multiplier
        events = normalize_kraken_position_event(
            row,
            source_id=_native_text(wrapper, "uid"),
            instrument=instrument,
            usd_price=Fraction(1),
            arming=False,
            client_id=client,
        )
        return NativeBooking(events, origin), instrument, client, delta

    def _economic_kraken_group(
        self, wrapper: Mapping[str, object], owners: Mapping[str, str]
    ) -> NativeBooking:
        raw, instrument, client, delta = self._owned_kraken_inputs(wrapper, owners)
        events, origin = raw.events, raw.origin
        known = self._economic_known_group(events, origin)
        if known is not None:
            return NativeBooking(known, origin)
        if client is not None:
            arming = self._economic_lineage(instrument, client, delta)
            events = tuple(
                replace(part, arming=arming) if isinstance(part, ClosedFill) else part
                for part in events
            )
        store = self.economic_store
        stop = (
            None
            if client is None or store is None
            else store.entry_stop(Venue.KRAKEN, instrument.segment, instrument.symbol, client)
        )
        return NativeBooking(events, origin, declared_stop=stop)

    def _economic_bybit_settlement(
        self, row: Mapping[str, object]
    ) -> EconomicWork[SessionSettlement]:
        symbol = _native_text(row, "symbol")
        instrument = self._economic_instrument(Venue.BYBIT, symbol)
        positions, token = yield from self._economic_page(
            Venue.BYBIT,
            _row(
                "BYBIT_LINEAR",
                "/v5/position/list",
                category="linear",
                symbol=symbol,
            ),
        )
        matches = [p for p in positions if p.get("symbol") == symbol and p.get("positionIdx") == 0]
        if token is not None or len(matches) != 1:
            raise AllocationHoldError("SESSION_RESET_BASIS_JOIN_REQUIRED")
        basis = matches[0]
        side = basis.get("side")
        if side not in {"Buy", "Sell"}:
            raise AllocationHoldError("SESSION_RESET_POSITION_SIDE_MISSING")
        quantity = _native_amount(basis, "size") * instrument.quantity_multiplier
        return normalize_bybit_settlement(
            row,
            instrument=instrument,
            usd_price=Fraction(1),
            position_qty=quantity if side == "Buy" else -quantity,
            entry_price=_native_amount(basis, "avgPrice"),
            basis_utc_ns=_native_ms(basis, "updatedTime") * NS_PER_MS,
        )

    def _economic_cost(
        self, venue: Venue, row: Mapping[str, object]
    ) -> EconomicWork[Funding | SessionSettlement | None]:
        symbol = row.get("instId") if venue is Venue.OKX else row.get("symbol")
        if type(symbol) is not str:
            raise AllocationHoldError("NATIVE_POSTED_COST_INSTRUMENT_MISSING")
        instrument = self._economic_instrument(venue, symbol)
        if venue is Venue.BINANCE:
            if row.get("incomeType") in {"REALIZED_PNL", "COMMISSION"}:
                return None  # already allocated from the exact native execution and its fee
            if row.get("incomeType") != "FUNDING_FEE":
                raise AllocationHoldError("NATIVE_CASH_CLASSIFICATION_REQUIRED")
        elif venue is Venue.BYBIT:
            if _native_amount(row, "cashFlow") or _native_amount(row, "fee"):
                return (yield from self._economic_bybit_settlement(row))
        elif str(row.get("subType")) not in {"173", "174"}:
            if str(row.get("subType")) in {"3", "4", "5", "6", "100", "101", "102", "103"}:
                return None  # native fill carries gross close result plus its signed fee
            raise AllocationHoldError("NATIVE_CASH_CLASSIFICATION_REQUIRED")
        return normalize_funding(venue, row, instrument=instrument, usd_price=Fraction(1))

    def _economic_cost_booking(
        self, venue: Venue, row: Mapping[str, object]
    ) -> EconomicWork[NativeBooking]:
        """Keep original session-basis proof when an old posted cost is replayed after new fills."""
        fields = {
            Venue.BINANCE: ("tranId", "time", "symbol", "asset", "incomeType", "income"),
            Venue.BYBIT: (
                "id",
                "transactionTime",
                "symbol",
                "currency",
                "type",
                "category",
                "size",
                "cashFlow",
                "funding",
                "fee",
                "change",
            ),
            Venue.OKX: ("billId", "ts", "instId", "ccy", "type", "subType", "pnl", "fee", "balChg"),
        }[venue]
        if any(name not in row for name in fields):
            raise AllocationHoldError("NATIVE_POSTED_COST_FIELDS_MISSING")
        digest = hashlib.sha256(
            json.dumps(
                [venue.value, [(name, row[name]) for name in fields]],
                separators=(",", ":"),
                ensure_ascii=True,
                default=str,
            ).encode("ascii")
        ).hexdigest()
        identity = SourceIdentity(
            stream=f"{venue.value}_POSTED_COST_INPUT",
            source_id=_native_text(row, fields[0]),
            sha256=digest,
        )
        store = self.economic_store
        if store is None:
            raise AllocationHoldError("ECONOMIC_OWNER_MISSING")
        if store.seen(venue, identity):
            return NativeBooking(())
        cost = yield from self._economic_cost(venue, row)
        return NativeBooking(() if cost is None else (cost,), source_packet=identity)

    def _economic_symbols(self, venue: Venue, state: AllocatorState) -> list[str]:
        journal = self.ownership
        if journal is None:
            raise AllocationHoldError("NATIVE_HISTORY_OWNER_MISSING")
        symbols = {symbol for _segment, symbol in journal.attempted_instruments(venue.value)}
        symbols.update(p.instrument.symbol for p in state.positions)
        with self.runtime.locked():
            symbols.update(self.runtime.venues[venue].positions)
        return sorted(symbols)

    def _economic_history_rows(
        self, venue: Venue, state: AllocatorState, since_ms: int, until_ms: int
    ) -> EconomicWork[tuple[list[tuple[int, str, dict[str, object]]], dict[str, str]]]:
        rows: list[tuple[int, str, dict[str, object]]] = []
        owners: dict[str, str] = {}
        fill_time = {
            Venue.BINANCE: "time",
            Venue.BYBIT: "execTime",
            Venue.OKX: "fillTime",
            Venue.KRAKEN: "timestamp",
        }[venue]
        cost_time = {Venue.BINANCE: "time", Venue.BYBIT: "transactionTime", Venue.OKX: "ts"}.get(
            venue
        )
        for symbol in self._economic_symbols(venue, state):
            self._economic_instrument(venue, symbol)
            fills, costs = yield from self._economic_native_rows(venue, symbol, since_ms, until_ms)
            identity = {
                Venue.BINANCE: "id",
                Venue.BYBIT: "execId",
                Venue.OKX: "tradeId",
                Venue.KRAKEN: "uid",
            }[venue]
            seen: dict[tuple[str, ...], dict[str, object]] = {}
            rows.extend(
                (_native_ms(row, fill_time), "fill", row)
                for row in fills
                if _new_native_row(seen, row, (identity,))
            )
            if cost_time is not None:
                rows.extend((_native_ms(row, cost_time), "cost", row) for row in costs)
            if venue is Venue.KRAKEN:
                owners.update((yield from self._economic_kraken_owners(symbol, since_ms, until_ms)))
            if len(rows) > HISTORY_WINDOW_ROWS:
                raise AllocationHoldError("NATIVE_HISTORY_WINDOW_FULL")
        if any(at < since_ms or at > until_ms for at, _kind, _row_ in rows):
            raise ViewError("native history returned an event outside its requested window")
        return sorted(
            rows,
            key=lambda row: (
                row[0],
                row[1],
                str(
                    row[2].get(
                        "id", row[2].get("execId", row[2].get("tradeId", row[2].get("uid", "")))
                    )
                ),
            ),
        ), owners

    def _economic_history(self) -> None:
        """A complete own native prefix and matching actual position book can release the hold."""
        store = self.economic_store
        if store is None or not self.runtime.view_clock().trusted():
            return
        for venue, item in self.runtime.venues.items():
            previous = self._economic_snapshots.get(venue)
            with self.runtime.locked():
                needed = item.economic_source_pending or item.realized_day_net_usd is None
                if (
                    (not needed and not item.day_unbuilt and venue not in self._history_work)
                    or previous is None
                    or previous.allocator is None
                    or item.equity_at_ns is None
                    or item.positions_at_ns is None
                ):
                    continue
                positions = _economic_positions(item)
                if positions is None:
                    continue
                cut = EconomicHistoryCut(
                    max(item.equity_at_ns, item.positions_at_ns) // NS_PER_MS,
                    item.equity_at_ns,
                    item.equity_basis(),
                    item.wallet_total(),
                    item.economic_source_revision,
                    item.before_wallet_change,
                    MappingProxyType(positions),
                )
                positions_at = item.positions_at_ns
            cursor = self._history_work.get(venue)
            if cursor is not None and cursor.day_index is not None:
                if needed or cursor.day_index != self.now_ns() // DAY_NS or not item.day_unbuilt:
                    cursor.work.close()
                    del self._history_work[venue]
                else:
                    self._advance_history(venue, cursor)
                    continue
            if not needed:
                self._start_day_rebuild(venue, previous, cut, positions_at)
                continue
            since = previous.cursors.get("complete_ns", previous.cursors.get("genesis_ns"))
            if type(since) is not int:
                continue
            until = cut.through_ms
            start = since // NS_PER_MS
            if until < start:
                continue
            retention = _native_retention_start(venue, until * NS_PER_MS)
            if retention is not None and since < retention:
                self._history_failed(venue, "NATIVE_HISTORY_RETENTION_GAP")
                continue
            # The native seven-day query limit bounds each interval. Full bounded windows
            # are halved by data range, never by guessed timing or truncated pagination.
            until = min(until, start + 7 * DAY_NS // NS_PER_MS - 1)
            cursor = self._history_work.get(venue)
            if cursor is None:
                cursor = HistoryCursor(self._economic_window(venue, start, until, cut), since)
                self._history_work[venue] = cursor
            self._advance_history(venue, cursor)

    def _start_day_rebuild(
        self, venue: Venue, previous: EconomicSnapshot, cut: EconomicHistoryCut, positions_at: int
    ) -> None:
        day = self.now_ns() // DAY_NS
        midnight_ms = day * DAY_NS // NS_PER_MS
        history = self.runtime.market.history()
        marks = {
            symbol: mark
            for v, symbol in history.ticks
            if v is venue and (mark := history.at(venue, symbol, midnight_ms)) is not None
        }
        observed = (
            day,
            cut.source_revision,
            cut.equity_at_ns,
            positions_at,
            tuple(sorted(marks.items())),
        )
        if self._day_attempts.get(venue) == observed:
            return
        self._day_attempts[venue] = observed
        genesis = previous.cursors.get("genesis_ns")
        completed = previous.cursors.get("complete_ns")
        item = self.runtime.venues[venue]
        midnight = day * DAY_NS
        with self.runtime.locked():
            if (
                not item.day_unbuilt
                or item.day_index != day
                or positions_at // DAY_NS != day
                or cut.equity_at_ns // DAY_NS != day
                or type(genesis) is not int
                or type(completed) is not int
                or not genesis <= midnight <= completed
                or previous.allocator is None
                or item.other_assets
                or item.flows.held_usd
            ):
                return
            state = decode_state(dict(previous.allocator))
            positions = _economic_positions(item)
            if not state.inventory_complete or positions != {
                p.instrument.symbol: p.signed_qty for p in state.positions
            }:
                return
        scope = self._economic_symbols(venue, state)
        work = self._rebuild_day(venue, state, cut, positions_at, scope, marks)
        cursor = HistoryCursor(work, midnight, day_index=day)
        self._history_work[venue] = cursor
        self._advance_history(venue, cursor)

    def _rebuild_day(
        self,
        venue: Venue,
        state: AllocatorState,
        cut: EconomicHistoryCut,
        positions_at: int,
        scope: list[str],
        marks: Mapping[str, Decimal],
    ) -> EconomicWork[None]:
        store = self.economic_store
        if store is None:
            raise AllocationHoldError("ECONOMIC_OWNER_MISSING")
        day = cut.equity_at_ns // DAY_NS
        midnight = day * DAY_NS
        start = midnight // NS_PER_MS
        wallet = cut.wallet
        external = Fraction(0)
        fills: dict[tuple[str, str, str], ClosedFill] = {}
        reset_symbols: set[str] = set()
        boundary_events = False
        while start <= cut.through_ms:
            end, rows, owners, cash = yield from self._checked_economic_prefix(
                venue, state, start, cut.through_ms
            )
            if any(post.at_ns // NS_PER_MS > cut.equity_at_ns // NS_PER_MS for post in cash.posted):
                raise AllocationHoldError("NATIVE_MIDNIGHT_SUBSEQUENT_WALLET_REQUIRED")
            if any(not store.seen(venue, flow.source) for flow in cash.flows):
                raise AllocationHoldError("NATIVE_MIDNIGHT_FLOW_JOIN_REQUIRED")
            wallet -= cash.total
            external += sum((flow.amount for flow in cash.flows), Fraction(0))
            boundary_events |= any(post.at_ns == midnight for post in cash.posted)
            if venue is Venue.BYBIT:
                reset_symbols.update(
                    _native_text(row, "symbol")
                    for row in cash.costs
                    if _native_amount(row, "cashFlow") or _native_amount(row, "fee")
                )
            events = yield from self._midnight_fills(venue, rows, owners, cash, positions_at)
            for event in events:
                fills[event.source_key] = event
                boundary_events |= event.utc_ns == midnight
            start = end + 1
        original = cut.before_wallet_change
        if (
            original is not None
            and original.at_ns == midnight
            and original.wallet == wallet
            and not boundary_events
        ):
            value = adjusted_day_start(original.equity, external)
        else:
            if venue is Venue.KRAKEN:
                raise AllocationHoldError("NATIVE_MIDNIGHT_FLEX_COLLATERAL_VALUE_REQUIRED")
            value = midnight_equity(
                state,
                tuple(fills.values()),
                wallet=wallet,
                external=external,
                marks=marks,
                reset_symbols=reset_symbols,
            )
        if scope != self._economic_symbols(venue, state):
            raise AllocationHoldError("NATIVE_MIDNIGHT_SCOPE_CHANGED")
        self._commit_rebuilt_day(venue, day, cut, state, value)

    def _midnight_fills(
        self,
        venue: Venue,
        rows: list[tuple[int, str, dict[str, object]]],
        owners: dict[str, str],
        cash: NativeCashWindow,
        positions_at: int,
    ) -> EconomicWork[list[ClosedFill]]:
        store = self.economic_store
        if store is None:
            raise AllocationHoldError("ECONOMIC_OWNER_MISSING")
        for row in cash.costs:
            cost = yield from self._economic_cost_booking(venue, row)
            if cost.events and not store.seen(venue, _economic_identity(cost.events, cost.origin)):
                raise AllocationHoldError("NATIVE_MIDNIGHT_COST_JOIN_REQUIRED")
        fills: list[ClosedFill] = []
        for at, kind, row in rows:
            if kind != "fill":
                continue
            if at > positions_at // NS_PER_MS:
                raise AllocationHoldError("NATIVE_MIDNIGHT_SUBSEQUENT_POSITION_REQUIRED")
            booking = yield from self._economic_booking(venue, kind, row, owners, cash)
            if not booking.events or not store.seen(
                venue, _economic_identity(booking.events, booking.origin)
            ):
                raise AllocationHoldError("NATIVE_MIDNIGHT_FILL_JOIN_REQUIRED")
            fills.extend(event for event in booking.events if isinstance(event, ClosedFill))
            yield None
        return fills

    def _commit_rebuilt_day(
        self, venue: Venue, day: int, cut: EconomicHistoryCut, state: AllocatorState, value: Decimal
    ) -> None:
        store = self.economic_store
        if store is None:
            raise AllocationHoldError("ECONOMIC_OWNER_MISSING")
        item = self.runtime.venues[venue]
        previous = self._economic_snapshots[venue]
        with self.runtime.locked():
            if (
                not self.runtime.view_clock().trusted()
                or self.now_ns() // DAY_NS != day
                or item.day_index != day
                or not item.day_unbuilt
                or item.economic_source_pending
                or item.economic_source_revision != cut.source_revision
                or item.other_assets
                or item.flows.held_usd
                or item.wallet_total() != cut.wallet
                or previous.allocator != encode_state(state)
            ):
                return
            before = control_of(item, self.runtime.latches, self.runtime.steps)
            control = {**before, "day_start_usd": str(value), "day_unbuilt": False}
        committed = store.commit(
            venue,
            expected_revision=previous.revision,
            control=control,
            allocator=previous.allocator,
            cursors=previous.cursors,
        )
        with self.runtime.locked():
            if self._economic_snapshots[venue].revision > committed.revision:
                return
            self._economic_snapshots[venue] = committed
            if (
                item.economic_source_revision == cut.source_revision
                and self.runtime.view_clock().trusted()
                and self.now_ns() // DAY_NS == day
                and before == control_of(item, self.runtime.latches, self.runtime.steps)
            ):
                item.day_rebuilt(day, value)
                item.economic_pending = False

    def _history_failed(self, venue: Venue, reason: str, *, metadata: bool = False) -> None:
        jobs = self._metadata_work if metadata else self._history_work
        cursor = jobs.pop(venue, None)
        if cursor is not None:
            cursor.work.close()
        if self.events is not None:
            self.events.record(
                "VENUE_ECONOMIC_HISTORY_HOLD", {"venue": venue.value, "reason": reason}
            )

    def _advance_history(
        self, venue: Venue, cursor: HistoryCursor, *, metadata: bool = False
    ) -> None:
        """One native read or completed FULL result; B1/B4 run between every such step."""
        if self._stop.is_set():
            self._history_failed(venue, "NATIVE_HISTORY_CANCELLED", metadata=metadata)
            return
        try:
            if not cursor.started:
                cursor.next_read = next(cursor.work)
                cursor.started = True
            if cursor.next_read is None:
                cursor.next_read = cursor.work.send(None)
            else:
                if not cursor.has_answer:
                    request = cursor.next_read
                    cursor.completed_answer = self.reader.read(request.venue, request.row)
                    cursor.has_answer = True
                self._service_backstops()
                cursor.next_read = cursor.work.send(cursor.completed_answer)
                cursor.completed_answer = None
                cursor.has_answer = False
        except StopIteration:
            jobs = self._metadata_work if metadata else self._history_work
            jobs.pop(venue, None)
        except (AllocationHoldError, EconomicStateError, ViewError) as error:
            self._history_failed(venue, str(error), metadata=metadata)
        self._service_backstops()

    def _checked_economic_prefix(
        self, venue: Venue, state: AllocatorState, start: int, until: int
    ) -> EconomicWork[
        tuple[int, list[tuple[int, str, dict[str, object]]], dict[str, str], NativeCashWindow]
    ]:
        while True:
            try:
                rows, owners = yield from self._economic_history_rows(venue, state, start, until)
                cash = yield from self._economic_cash_window(venue, start, until, owners)
                self._economic_window_cash(venue, rows, cash)
            except AllocationHoldError as error:
                if str(error) != "NATIVE_HISTORY_WINDOW_FULL" or until <= start:
                    raise
                until = start + (until - start) // 2
            else:
                return until, rows, owners, cash

    def _economic_window(
        self, venue: Venue, start: int, until: int, cut: EconomicHistoryCut
    ) -> EconomicWork[None]:
        previous = self._economic_snapshots[venue]
        if previous.allocator is None:
            raise AllocationHoldError("ECONOMIC_CHECKPOINT_MISSING")
        state = decode_state(dict(previous.allocator))
        until, rows, owners, cash = yield from self._checked_economic_prefix(
            venue, state, start, until
        )
        stamp = {Venue.BINANCE: "time", Venue.BYBIT: "transactionTime", Venue.OKX: "ts"}.get(venue)
        if stamp is not None:
            rows.extend((_native_ms(row, stamp), "cost", row) for row in cash.costs)
            rows.sort(key=lambda row: (row[0], row[1]))
        fills: dict[tuple[str, str, str], ClosedFill] = {}
        for _at, kind, row in rows:
            if self._stop.is_set():
                raise AllocationHoldError("NATIVE_HISTORY_CANCELLED")
            booking = yield from self._economic_booking(venue, kind, row, owners, cash)
            if booking.events:
                fills.update(
                    (event.source_key, event)
                    for event in booking.events
                    if isinstance(event, ClosedFill)
                )
                self._apply_economic_group(
                    booking.events,
                    self._economic_snapshots[venue].cursors,
                    origin=booking.origin,
                    source_packet=booking.source_packet,
                    declared_stop=booking.declared_stop,
                )
                yield None  # the completed source result already survives cancellation/restart
        yield from self._economic_apply_flows(venue, cash, cut, fills, until)
        if cash.flows:
            yield None
        self._economic_complete(venue, until * NS_PER_MS, cut)

    def _economic_booking(
        self,
        venue: Venue,
        kind: str,
        row: dict[str, object],
        owners: Mapping[str, str],
        cash: NativeCashWindow,
    ) -> EconomicWork[NativeBooking]:
        if venue is Venue.KRAKEN:
            return self._economic_kraken_group(row, owners)
        if kind != "fill":
            return (yield from self._economic_cost_booking(venue, row))
        transaction = (
            cash.bybit_trades.get((_native_text(row, "symbol"), _native_text(row, "execId")))
            if venue is Venue.BYBIT
            else None
        )
        client = yield from self._economic_client(venue, row)
        return self._economic_fill(venue, row, client, transaction)

    def _wallet_at_history_end(
        self, venue: Venue, state: AllocatorState, end_ms: int, cut: EconomicHistoryCut
    ) -> EconomicWork[Fraction]:
        """Join a capped history prefix to its later wallet via complete native posted cash."""
        wallet = cut.wallet
        positions = {row.instrument.symbol: row.signed_qty for row in state.positions}
        seen: dict[tuple[str, str, str], ClosedFill] = {}
        start = end_ms + 1
        while start <= cut.through_ms:
            until = min(cut.through_ms, start + 7 * DAY_NS // NS_PER_MS - 1)
            until, rows, owners, cash = yield from self._checked_economic_prefix(
                venue, state, start, until
            )
            wallet -= sum(
                (r.amount for r in cash.posted if r.at_ns <= cut.equity_at_ns), Fraction(0)
            )
            for _at, kind, row in rows:
                if kind != "fill":
                    continue
                native = yield from self._suffix_fills(venue, row, owners, cash)
                for fill in native:
                    prior = seen.setdefault(fill.source_key, fill)
                    if prior is not fill:
                        if fill != prior:
                            raise AllocationHoldError("NATIVE_POSITION_HISTORY_PREFIX_MISMATCH")
                        continue
                    symbol = fill.instrument.symbol
                    positions[symbol] = positions.get(symbol, Fraction(0)) + fill.signed_qty
            start = until + 1
        if {symbol: qty for symbol, qty in positions.items() if qty} != cut.positions:
            raise AllocationHoldError("NATIVE_POSITION_HISTORY_PREFIX_MISMATCH")
        return wallet

    def _suffix_fills(
        self,
        venue: Venue,
        row: dict[str, object],
        owners: Mapping[str, str],
        cash: NativeCashWindow,
    ) -> EconomicWork[tuple[ClosedFill, ...]]:
        if venue is Venue.KRAKEN:
            packet, _instrument, _client, _delta = self._owned_kraken_inputs(row, owners)
            return tuple(event for event in packet.events if isinstance(event, ClosedFill))
        transaction = (
            cash.bybit_trades.get((_native_text(row, "symbol"), _native_text(row, "execId")))
            if venue is Venue.BYBIT
            else None
        )
        client = yield from self._economic_client(venue, row)
        fill, _origin = self._owned_fill_input(venue, row, client, transaction)
        return (fill,)

    def _economic_apply_flows(
        self,
        venue: Venue,
        cash: NativeCashWindow,
        cut: EconomicHistoryCut,
        fills: Mapping[tuple[str, str, str], ClosedFill],
        through_ms: int,
    ) -> EconomicWork[None]:
        store = self.economic_store
        if store is None:
            raise AllocationHoldError("ECONOMIC_OWNER_MISSING")
        pending = tuple(flow for flow in cash.flows if not store.seen(venue, flow.source))
        if not pending:
            return
        previous = self._economic_snapshots[venue]
        if previous.allocator is None:
            raise AllocationHoldError("ECONOMIC_CHECKPOINT_MISSING")
        state = decode_state(dict(previous.allocator))
        wallet = yield from self._wallet_at_history_end(venue, state, through_ms, cut)
        current = self._economic_snapshots[venue]
        if current.allocator != previous.allocator:
            raise AllocationHoldError("NATIVE_FLOW_ORIGINAL_POSITION_PREFIX_CHANGED")
        previous = current
        values = _flow_valuations(cut, cash, pending, fills, state, wallet)
        amount = exact_decimal(sum((flow.amount for flow in pending), Fraction(0)))
        with self.runtime.locked():
            item = self.runtime.venues[venue]
            if item.nav is None:
                raise AllocationHoldError("ECONOMIC_CHECKPOINT_MISSING")
            updated = item.nav
            for value, equity_before in values:
                updated = updated.flow(value, equity_before)
            day_start = None if item.day_start_usd is None else item.day_start_usd + amount
            reference = None if item.reference_usd is None else item.reference_usd + amount
            control = control_of(item, self.runtime.latches, self.runtime.steps)
            control["nav"] = {
                "units": str(updated.units),
                "hwm_nav": str(updated.hwm_nav),
                "total_hwm_nav": str(updated.total_hwm_nav),
            }
            control["day_start_usd"] = None if day_start is None else str(day_start)
            control["reference_usd"] = None if reference is None else str(reference)
            control["source_pending"] = True
            control["day_complete"] = False
        committed = store.commit(
            venue,
            expected_revision=previous.revision,
            control=control,
            allocator=previous.allocator,
            cursors=previous.cursors,
            events=tuple(flow.source for flow in pending),
        )
        with self.runtime.locked():
            self._economic_snapshots[venue] = committed
            item.nav, item.day_start_usd, item.reference_usd = updated, day_start, reference
            item.economic_source_pending = True
            item.realized_day_net_usd = None
            item.mark_economic()

    def _economic_complete(self, venue: Venue, through_ns: int, cut: EconomicHistoryCut) -> None:
        store = self.economic_store
        previous = self._economic_snapshots[venue]
        if store is None or previous.allocator is None:
            raise AllocationHoldError("ECONOMIC_CHECKPOINT_MISSING")
        state = decode_state(dict(previous.allocator))
        expected = {p.instrument.symbol: p.signed_qty for p in state.positions}
        with self.runtime.locked():
            item = self.runtime.venues[venue]
            caught_up = (
                through_ns >= cut.through_ms * NS_PER_MS
                and item.economic_source_revision == cut.source_revision
            )
            observed = _economic_positions(item)
            if caught_up and expected != observed:
                raise AllocationHoldError("NATIVE_POSITION_HISTORY_PREFIX_MISMATCH")
            generation = item.economic_generation
            current_day = self.now_ns() // DAY_NS
        closed, fast = store.day_result(venue, current_day)
        with self.runtime.locked():
            if item.economic_generation != generation:
                return
            item.economic_source_pending = not caught_up
            if caught_up:
                item._after_fresh(self.now_ns())  # noqa: SLF001 - the runtime's native read owner
            item.realized_day_net_usd = down(closed) if caught_up else None
            item.arming_day = ArmingDay(
                realized_pnl_usd=down(fast), fees_usd=Decimal(0), funding_usd=Decimal(0)
            )
            control = control_of(item, self.runtime.latches, self.runtime.steps)
            generation = item.economic_generation
            cursors = {**previous.cursors, "complete_ns": through_ns}
        committed = store.commit(
            venue,
            expected_revision=previous.revision,
            control=control,
            allocator=previous.allocator,
            cursors=cursors,
        )
        with self.runtime.locked():
            self._economic_snapshots[venue] = committed
            if (
                caught_up
                and item.economic_generation == generation
                and control == control_of(item, self.runtime.latches, self.runtime.steps)
            ):
                item.economic_pending = False

    def _economic_metadata(self) -> None:
        """Fill missing own instrument facts; one catalogue owner supplies later accounting."""
        for venue, item in self.runtime.venues.items():
            with self.runtime.locked():
                missing = [name for name, meta in item.meta.items() if meta.economic is None]
            if not missing:
                continue
            cursor = self._metadata_work.get(venue)
            if cursor is None:
                cursor = HistoryCursor(self._metadata_window(venue), 0)
                self._metadata_work[venue] = cursor
            self._advance_history(venue, cursor, metadata=True)

    def _metadata_window(self, venue: Venue) -> EconomicWork[None]:
        """Reuse a complete native catalog page rather than one request per allowed symbol."""
        if venue is Venue.BINANCE:
            query = _row("USD_M", "/fapi/v1/exchangeInfo")
        elif venue is Venue.KRAKEN:
            query = GUARD_READS[venue][ReadKind.BRACKETS]
        elif venue is Venue.OKX:
            query = _row("OKX_SWAP", "/api/v5/public/instruments", instType="SWAP")
        else:
            query = _row(
                "BYBIT_LINEAR", "/v5/market/instruments-info", category="linear", limit="1000"
            )
        token: str | None = None
        while not self._stop.is_set():
            params = dict(query.params)
            if token is not None:
                params["cursor"] = token
            answer = self._economic_read_answer(
                (yield NativeRead(venue, replace(query, params=params, economic_catalog=True)))
            )
            self._apply_economic_metadata(venue, answer.body)
            if venue is not Venue.BYBIT:
                return
            document = _economic_json(answer.body)
            result = document.get("result") if isinstance(document, dict) else None
            following = result.get("nextPageCursor") if isinstance(result, dict) else None
            if following in (None, ""):
                return
            if type(following) is not str or following == token:
                raise ViewError("Bybit catalog pagination made no progress")
            token = following
        raise AllocationHoldError("NATIVE_HISTORY_CANCELLED")

    def _restore_economics(self) -> None:
        store = self.economic_store
        if store is None:
            return
        for venue, item in self.runtime.venues.items():
            snapshot = store.load(venue)
            item.economic_tracking = True
            if snapshot is None:
                empty = self.ownership is not None and not self.ownership.has_placements(
                    venue.value
                )
                item.economic_genesis_allowed = empty
                item.economic_pending = True
                if not empty:
                    item.nav = None
                    item.realized_day_net_usd = None
                continue
            day = snapshot.control.get("day_index")
            closed, fast = (
                (Fraction(0), Fraction(0))
                if day is None
                else store.day_result(venue, int(str(day)))
            )
            self.runtime.latches, self.runtime.steps = restore_control(
                item,
                snapshot.control,
                self.runtime.latches,
                self.runtime.steps,
                closed_net=closed,
                fast_cash=fast,
            )
            item.economic_genesis_allowed = item.nav is not None
            # The saved high is authoritative; changes while this process was down must
            # first be classified by the guard's own native history, including cash flows.
            item.economic_source_pending = True
            item.economic_pending = True
            self._economic_snapshots[venue] = snapshot

    def note_user_start(self, venue: Venue, sequence: int) -> None:
        """An existing durable HUMAN_SAFEBOX_START receipt; GO LIVE never calls this."""
        self.runtime.note_user_start(venue, sequence)

    def _persist_economics(self) -> None:
        """Snapshot under the runtime lock, commit outside it, then acknowledge current data."""
        store = self.economic_store
        if store is None:
            return
        for venue, item in self.runtime.venues.items():
            with self.runtime.locked():
                previous = self._economic_snapshots.get(venue)
                if item.nav is None:
                    continue
                if previous is None and item.positions:
                    item.require_economic_source()
                    continue
                if (
                    previous is None
                    and item.economic_genesis_allowed
                    and not item.economic_source_pending
                ):
                    item.realized_day_net_usd = Decimal(0)
                start_sequence = self.runtime.pending_user_start(venue)
                if start_sequence > item.economic_start_seq and self.runtime.resume_total(venue):
                    item.economic_start_seq = start_sequence
                control = control_of(item, self.runtime.latches, self.runtime.steps)
                generation = item.economic_generation
                revision = 0 if previous is None else previous.revision
                allocator = (
                    encode_state(AllocatorState(venue=venue, inventory_complete=True))
                    if previous is None
                    else previous.allocator
                )
                cursors = (
                    {"genesis_ns": item.last_fresh_ns} if previous is None else previous.cursors
                )
            committed = store.commit(
                venue,
                expected_revision=revision,
                control=control,
                allocator=allocator,
                cursors=cursors,
            )
            with self.runtime.locked():
                self._economic_snapshots[venue] = committed
                current = control_of(item, self.runtime.latches, self.runtime.steps)
                if (
                    item.economic_generation == generation
                    and current == control
                    and not item.economic_source_pending
                ):
                    item.economic_pending = False

    def _apply_economic_event(
        self,
        event: ClosedFill | Funding | SessionSettlement,
        cursors: Mapping[str, object],
    ) -> None:
        """Commit the independent native result before installing its immutable projection."""
        self._apply_economic_group((event,), cursors)

    def _economic_position_origins(
        self,
        cursors: Mapping[str, object],
        before: AllocatorState,
        after: AllocatorState,
        events: tuple[ClosedFill | Funding | SessionSettlement, ...],
        stop: Decimal | None,
    ) -> dict[str, object]:
        updated = dict(cursors)
        raw = updated.get("position_origins", {})
        if not isinstance(raw, dict):
            raise AllocationHoldError("OWNED_POSITION_ORIGIN_UNKNOWN")
        origins = dict(raw)
        for event in events:
            if not isinstance(event, ClosedFill):
                continue
            symbol = event.instrument.symbol
            prior = next(
                (row for row in before.positions if row.instrument == event.instrument), None
            )
            current = next(
                (row for row in after.positions if row.instrument == event.instrument), None
            )
            if current is None:
                origins.pop(symbol, None)
                continue
            old_qty = Fraction(0) if prior is None else prior.signed_qty
            opens = (
                old_qty == 0
                or event.signed_qty * old_qty >= 0
                or abs(event.signed_qty) > abs(old_qty)
            )
            if not opens:
                continue
            original = origins.get(symbol)
            keep_epoch = isinstance(original, dict) and old_qty * current.signed_qty > 0
            epoch = (
                original.get("epoch")
                if keep_epoch and isinstance(original, dict)
                else json.dumps(event.source_key, separators=(",", ":"))
            )
            origins[symbol] = {
                "declared_stop": None if stop is None else str(stop),
                "grew_at_ns": event.utc_ns,
                "epoch": epoch,
            }
        updated["position_origins"] = origins
        return updated

    def _apply_economic_group(
        self,
        events: tuple[ClosedFill | Funding | SessionSettlement, ...],
        cursors: Mapping[str, object],
        *,
        origin: tuple[str, ...] = (),
        source_packet: SourceIdentity | None = None,
        declared_stop: Decimal | None = None,
    ) -> None:
        """One native booking and all its components share the same FULL transaction."""
        identity = _economic_identity(events, origin)
        store = self.economic_store
        event = events[0]
        venue = event.instrument.venue
        if store is None:
            raise AllocationHoldError("ECONOMIC_OWNER_MISSING")
        previous = self._economic_snapshots.get(venue)
        if previous is None or previous.allocator is None:
            raise AllocationHoldError("ECONOMIC_CHECKPOINT_MISSING")
        if store.seen(venue, identity):
            return
        before_state = decode_state(dict(previous.allocator))
        state, closes, fast = _economic_allocate(before_state, events)
        cursors = self._economic_position_origins(
            cursors, before_state, state, events, declared_stop
        )
        with self.runtime.locked():
            item = self.runtime.venues[venue]
            day = item.day_index
            control = control_of(item, self.runtime.latches, self.runtime.steps)
        if day is None:
            raise AllocationHoldError("ECONOMIC_DAY_UNKNOWN")
        _old_closed, old_fast = store.day_result(venue, day)
        current_fast = old_fast + sum(
            (delta.amount for delta in fast if delta.at_ns // DAY_NS == day), Fraction(0)
        )
        control["fast_day"] = {"realized": str(down(current_fast)), "fees": "0", "funding": "0"}
        control["day_complete"] = False
        control["source_pending"] = True
        committed = store.commit(
            venue,
            expected_revision=previous.revision,
            control=control,
            allocator=encode_state(state),
            cursors=cursors,
            event=identity,
            events=() if source_packet is None else (source_packet,),
            closes=closes,
            fast_cash=fast,
        )
        with self.runtime.locked():
            self._economic_snapshots[venue] = committed
            item.realized_day_net_usd = None
            item.arming_day = ArmingDay(
                realized_pnl_usd=down(current_fast), fees_usd=Decimal(0), funding_usd=Decimal(0)
            )
            item.economic_source_pending = True
            item.economic_pending = True

    def _record(self, kind: str, venue: Venue | None) -> None:
        if self.events is not None:
            self.events.record(kind, {} if venue is None else {"venue": venue.value})

    def bind_facts_relay(self, relay: Relay) -> None:
        """Bind the original in-process relay once before the shell starts."""
        if type(relay) is not Relay:
            raise TypeError("guard facts require the actual relay")
        with self._lock:
            if self._facts_relay is not None:
                raise ValueError("guard facts relay already bound")
            self._facts_relay = relay

    def key_safe_point(self, venue: Venue) -> tuple[str, ...]:
        """Inspect the original financial owners after the native IO hold drained.

        No IO occurs while the runtime lock is held. Existing risk reduction and
        old private-stream ownership continue throughout candidate checking.
        """
        problems: list[str] = []
        if self.ownership is None:
            problems.append("OWNERSHIP_UNAVAILABLE")
        elif any(key.venue == venue.value for key in self.ownership.unresolved()):
            problems.append("PLACEMENT_UNRESOLVED")
        with self.runtime.locked():
            item = self.runtime.venues[venue]
            if item.pending:
                problems.append("ENTRY_PENDING")
            if any(
                order.risk_increasing_entry and order.state in OPEN_ORDER_STATES
                for order in item.orders.values()
            ):
                problems.append("ENTRY_OPEN")
            if item.uncertain_protect:
                problems.append("PROTECTION_UNRESOLVED")
            held = self.held_positions(venue)
            shape = {(row.symbol, row.side, row.qty) for row in item.positions.values()}
        # covered() may read the original SQLite star owner; no runtime lock spans it.
        if any(
            not self.covered((venue, symbol), self.now_ns(), position)
            for symbol, position in held.items()
        ):
            problems.append("PROTECTION_UNPROVEN")
        with self.runtime.locked():
            current = self.runtime.venues[venue]
            if shape != {(row.symbol, row.side, row.qty) for row in current.positions.values()}:
                problems.append("POSITION_RECONCILIATION")
            if current.pending or any(
                order.risk_increasing_entry and order.state in OPEN_ORDER_STATES
                for order in current.orders.values()
            ):
                problems.append("ENTRY_PENDING")
            if current.uncertain_protect:
                problems.append("PROTECTION_UNRESOLVED")
        return tuple(dict.fromkeys(problems))

    def _candidate_orders(  # noqa: PLR0911 -- Keep each native incomplete/read/deadline/risk refusal distinct.
        self,
        venue: Venue,
        reader: GuardReader,
        *,
        clock: Clock,
        deadline_ns: int,
        protect_answer: ReadAnswer | None,
        positions: tuple[PositionRead, ...],
    ) -> tuple[str, ...]:
        request = KEY_OPEN_READS[venue]
        cursors: set[str] = set()
        while True:
            if clock.monotonic_ns() >= deadline_ns:
                return ("CHECK_DEADLINE",)
            # Kraken's original protect read already returns every native open order.
            answer = protect_answer if venue is Venue.KRAKEN else reader.read(venue, request)
            if answer is None or answer.status not in _OK:
                return ("OPEN_ORDERS_READ_FAILED",)
            if clock.monotonic_ns() >= deadline_ns:
                return ("CHECK_DEADLINE",)
            try:
                rows, cursor = _key_open_rows(venue, answer.body)
            except ViewError:
                return ("OPEN_ORDERS_UNPROVEN",)
            # Native reduce-only orders remain in force, independent of bot client IDs.
            if any(not _key_reducing_order(venue, row, positions) for row in rows):
                return ("CANDIDATE_ENTRY_OPEN",)
            if cursor is None:
                return ()
            if cursor in cursors:
                return ("OPEN_ORDERS_UNPROVEN",)
            cursors.add(cursor)
            field = "cursor" if venue is Venue.BYBIT else "after"
            request = replace(request, params={**request.params, field: cursor})

    def check_key_candidate(  # noqa: C901, PLR0912, PLR0915 -- Collect every original read problem in the one bounded read-only check.
        self, venue: Venue, reader: GuardReader, *, clock: Clock, deadline_ns: int
    ) -> KeyReadCheck:
        """Read through the original signed GUARD lane without mutating active facts."""
        from trader_safebox.guard.key_modes import check_account_modes  # noqa: PLC0415 -- One connect-time native checker; avoid the reader type cycle.

        problems: list[str] = []
        observed: dict[ReadKind, ReadAnswer] = {}
        permission: PermissionRead | None = None
        permission_answer: ReadAnswer | None = None
        reported_expiry: str | None = None
        positions: tuple[PositionRead, ...] = ()
        candidate_stops: dict[str, tuple[Conditional, ...]] = {}
        row = PERMISSION_READS.get(venue)
        if row is not None and clock.monotonic_ns() < deadline_ns:
            permission_answer = reader.read(venue, row)
        if permission_answer is None:
            problems.append("PERMISSION_READ_FAILED")
        else:
            permission = classify(
                venue,
                permission_answer.status,
                permission_answer.body,
                key_fingerprint_sha256=permission_answer.signing_fingerprint_sha256,
            )
            if venue is Venue.BINANCE and permission.outcome in {Outcome.ON, Outcome.OFF}:
                uid_answer = None
                if clock.monotonic_ns() < deadline_ns:
                    uid_answer = reader.read(venue, BINANCE_UID_READ)
                if clock.monotonic_ns() >= deadline_ns:
                    problems.append("CHECK_DEADLINE")
                    uid_answer = None
                # A candidate is always a fresh full operation, never an active-resource cache.
                permission = _signed_binance_uid(
                    permission, permission_answer, uid_answer
                ) or replace(permission, fingerprint=None)
            if permission.outcome is not Outcome.OFF:
                problems.append("PERMISSIONS_NOT_OFF")
            if not permission.ip_bound:
                problems.append("FIXED_IP_REQUIRED")
            if permission.fingerprint is None:
                problems.append("ACCOUNT_IDENTITY_UNPROVEN")
            extra = check_activation_permissions(
                venue, permission_answer.status, permission_answer.body, now_ns=self.now_ns()
            )
            problems.extend(extra.problems)
            reported_expiry = extra.reported_expiry
        for kind in (ReadKind.EQUITY, ReadKind.POSITIONS, ReadKind.PROTECT, ReadKind.LEVERAGE):
            if clock.monotonic_ns() >= deadline_ns:
                problems.append("CHECK_DEADLINE")
                continue
            answer = reader.read(venue, GUARD_READS[venue][kind])
            if answer is None or answer.status not in _OK:
                problems.append(kind.value + "_READ_FAILED")
                continue
            observed[kind] = answer
            try:
                if kind is ReadKind.EQUITY:
                    parse_equity(venue, answer.body)
                elif kind is ReadKind.POSITIONS:
                    positions = parse_positions(venue, answer.body)
                elif kind is ReadKind.PROTECT:
                    uncertain: set[str] = set()
                    candidate_stops = parse_protect(venue, answer.body, uncertain=uncertain)
                    if any(
                        not (order.reduce_only or order.whole)
                        for orders in candidate_stops.values()
                        for order in orders
                    ):
                        problems.append("CANDIDATE_ENTRY_OPEN")
                    if uncertain:
                        problems.append("CANDIDATE_PROTECTION_UNPROVEN")
                else:
                    parse_leverage(venue, answer.body)
            except ViewError:
                problems.append(kind.value + "_SCHEMA")
        problems.extend(
            self._candidate_orders(
                venue,
                reader,
                clock=clock,
                deadline_ns=deadline_ns,
                protect_answer=observed.get(ReadKind.PROTECT),
                positions=positions,
            )
        )
        with self.runtime.locked():
            mode_symbols = tuple(sorted(self.runtime.venues[venue].meta))
        problems.extend(
            check_account_modes(
                venue,
                reader,
                permission_answer=permission_answer,
                positions_answer=observed.get(ReadKind.POSITIONS),
                clock=clock,
                deadline_ns=deadline_ns,
                symbols=mode_symbols,
            )
        )
        with self.runtime.locked():
            item = self.runtime.venues[venue]
            active = {(row.symbol, row.side, row.qty) for row in item.positions.values()}
            candidate = {(row.symbol, row.side, row.qty) for row in positions}
            if candidate != active or any(row.symbol not in item.ours for row in positions):
                problems.append("POSITION_RECONCILIATION")
            held = self.held_positions(venue)
        # The native star store can perform IO. Candidate coverage stays outside the lock.
        if any(
            self.b1.get((venue, symbol)) is None
            or not has_whole_cover(
                position, self.b1.star((venue, symbol)), candidate_stops.get(symbol, ())
            )
            for symbol, position in held.items()
        ):
            problems.append("CANDIDATE_PROTECTION_UNPROVEN")
        problems.extend(self.key_safe_point(venue))
        if clock.monotonic_ns() >= deadline_ns:
            problems.append("CHECK_DEADLINE")
        return KeyReadCheck(
            permission, positions, tuple(dict.fromkeys(problems)), self.now_ns(), reported_expiry
        )

    # --- time ----------------------------------------------------------------------------------

    def now_ns(self) -> int:
        """The guard's one time base (exchange-corrected UTC), also the protection lock's."""
        return self.runtime.view_clock().now_ns

    # --- one pass ------------------------------------------------------------------------------

    def tick(self) -> Published:
        """Drain the streams, run the due reads, the backstops, then publish GuardFacts."""
        now = self.now_ns()
        self._drain_streams(now)
        self._service_backstops()
        for venue in tuple(self.runtime.venues):
            self._due_reads(venue, self.now_ns())
            self._permissions(venue, self.now_ns())
            self._service_backstops()
        if self.economic_store is not None:
            try:
                self._persist_economics()
                self._economic_metadata()
                self._economic_history()
            except sqlite3.Error:
                # The common economic store could not validate this pass. A booking
                # may have staged control before its FULL, so require its source again.
                with self.runtime.locked():
                    for venue, item in self.runtime.venues.items():
                        if venue in self._history_work:
                            item.require_economic_source()
                        else:
                            item.mark_economic()
                self._record_tick_failure()
        published = self.publisher.publish(self.now_ns())
        with self._lock:
            self.state.published = published
            relay = self._facts_relay
        if relay is not None:
            relay.publish_guard(published)
        return published

    def _service_backstops(self) -> None:
        self._sync_b1(self.now_ns())
        with self._lock, self.runtime.locked():
            now = self.now_ns()
            self._notices(now)
            self._marks(now)
            for read in self.b1.poll(now):
                self._confirming[read.venue, read.symbol] = read
        self._b4(self.now_ns())
        self._confirm_all(self.now_ns())

    def public_frame(self, venue: Venue, frame: bytes, recv_ns: int) -> None:
        """One frame of sbox's own public streams: decoded in the market thread."""
        if self.market is not None:
            self.market.put(venue, frame, recv_ns)
        else:
            self.runtime.market.feed(venue, frame, recv_ns)

    # --- streams -------------------------------------------------------------------------------

    def _drain_streams(self, now: int) -> None:
        for venue, stream in self.streams.items():
            for frame in stream.drain():
                if frame is None or isinstance(frame, SessionStatus | ScopedFrame):
                    continue  # A gap or relay metadata does not refresh Guard's data age.
                if venue is Venue.BINANCE:
                    event = self.runtime.binance_event(frame, now)
                    if event is not None and event.read_positions:
                        self.schedule.force(venue, ReadKind.POSITIONS)
                elif venue is Venue.KRAKEN:
                    with self.runtime.locked():
                        self.runtime.venues[venue].kraken_balances(frame)

    # --- reads ---------------------------------------------------------------------------------

    def _read(self, venue: Venue, row: ReadRow) -> bytes | None:
        answer = self.reader.read(venue, row)
        if answer is None or answer.status not in _OK:
            self.state.failed_reads += 1
            return None
        self.state.reads += 1
        return answer.body

    def _due_reads(self, venue: Venue, now: int) -> None:
        with self._lock, self.runtime.locked():
            item = self.runtime.venues[venue]
            exposed = bool(item.ours or item.pending)
            pushed = item.stream_state_at_ns
            stream_fresh = pushed is not None and now - pushed <= 5 * NS_PER_SECOND
            due = self.schedule.due(venue, now, exposed=exposed, stream_fresh=stream_fresh)
        for kind in due:
            self.read_kind(venue, kind, now)
            self._service_backstops()

    def read_kind(self, venue: Venue, kind: ReadKind, now: int) -> bool:
        """One of the guard's own reads, applied to the view; False when it did not land."""
        row = GUARD_READS[venue][kind]
        body = self._read(venue, row)
        if body is None:
            with self._lock:
                self.schedule.force(venue, kind)  # a failure asks for the read again
            return False
        now = self.now_ns()  # a completed own read is applied against current facts and time
        try:
            with self.runtime.locked():
                self._apply(venue, kind, body, now)
        except ViewError:
            self._record("VENUE_SCHEMA_DRIFT", venue)
            return False
        if venue is Venue.KRAKEN and kind is ReadKind.LEDGER:
            self._kraken_extras(now)
        if kind in {ReadKind.EQUITY, ReadKind.POSITIONS}:
            self.runtime.reads_landed(venue)
        return True

    def _apply(self, venue: Venue, kind: ReadKind, body: bytes, now: int) -> None:
        item = self.runtime.venues[venue]
        if kind is ReadKind.EQUITY:
            item.equity_read(parse_equity(venue, body), now)
        elif kind is ReadKind.POSITIONS:
            item.positions_read(parse_positions(venue, body), now)
        elif kind is ReadKind.PROTECT:
            uncertain: set[str] = set()
            item.protect_read(parse_protect(venue, body, uncertain=uncertain), now)
            item.uncertain_protect = uncertain
        elif kind is ReadKind.LEVERAGE:
            for symbol, (value, mode) in parse_leverage(venue, body).items():
                self.runtime.leverage.read(venue, symbol, value, now)
                if mode is not None:
                    item.margin_modes[symbol] = mode
        elif kind is ReadKind.LEDGER and venue is Venue.KRAKEN:
            item.kraken_log_read(body)
        elif kind is ReadKind.BRACKETS and venue is Venue.KRAKEN:
            item.kraken_instruments_read(body)

    def _kraken_extras(self, now: int) -> None:
        item = self.runtime.venues[Venue.KRAKEN]
        body = self._read(Venue.KRAKEN, KRAKEN_EXTRA_READS["executions"])
        try:
            if body is not None:
                item.kraken_fee_read(body)
            tickers = self._read(Venue.KRAKEN, KRAKEN_EXTRA_READS["tickers"])
            if tickers is not None:
                item.kraken_fx_read(tickers, now)
            pnl = self._read(Venue.KRAKEN, KRAKEN_EXTRA_READS["pnl"])
            if pnl is not None:
                item.kraken_pnl_read(pnl)
        except ViewError:
            self._record("VENUE_SCHEMA_DRIFT", Venue.KRAKEN)

    def _active_permission_identity(
        self, venue: Venue, answer: ReadAnswer, read: PermissionRead
    ) -> PermissionRead:
        if venue is not Venue.BINANCE or read.outcome not in {Outcome.ON, Outcome.OFF}:
            return read
        book = self.runtime.permissions
        with self.runtime.locked():
            baseline = book.baseline_identity(venue)
            cached = book.cached_account_uid(
                venue,
                source=answer.signing_source,
                generation=answer.signing_load_generation,
                signing_fingerprint=answer.signing_fingerprint_sha256,
            )
        original_spki = (
            baseline is not None
            and baseline.startswith("key:sha256:")
            and baseline == read.fingerprint
        )
        if cached is not None:
            return read if original_spki else replace(read, fingerprint=cached)
        # Exactly one fresh observation for a first/new actual loaded signer.
        uid_answer = self.reader.read(venue, BINANCE_UID_READ)
        bound = _signed_binance_uid(read, answer, uid_answer)
        if bound is None or uid_answer is None:
            with self.runtime.locked():
                baseline = book.baseline_identity(venue)
            # Preserve the original explicit public-SPKI alternative. A known account
            # identity cannot be relabeled as a different account when this GET failed.
            return (
                replace(read, fingerprint=None)
                if (baseline is not None and baseline.startswith("account:"))
                else read
            )
        with self.runtime.locked():
            book.remember_account_uid(
                venue,
                bound.fingerprint or "",
                source=uid_answer.signing_source,
                generation=uid_answer.signing_load_generation,
                signing_fingerprint=uid_answer.signing_fingerprint_sha256,
            )
        return read if original_spki else bound

    def _permissions(self, venue: Venue, now: int) -> None:
        book = self.runtime.permissions
        with self.runtime.locked():
            if not book.due(venue, now):
                return
        row = PERMISSION_READS.get(venue)
        answer = None if row is None else self.reader.read(venue, row)
        # Both signed GETs stay outside the runtime lock. Approval can race them;
        # observe recomputes the match against the baseline actually committed.
        read = (
            None
            if answer is None
            else self._active_permission_identity(
                venue,
                answer,
                classify(
                    venue,
                    answer.status,
                    answer.body,
                    key_fingerprint_sha256=answer.signing_fingerprint_sha256,
                ),
            )
        )
        with self.runtime.locked():
            if read is None:
                book.failed_to_send(venue, now)
                return
            book.observe(venue, read, now)

    # --- B1 ------------------------------------------------------------------------------------

    def held_positions(self, venue: Venue) -> dict[str, HeldPosition]:
        """Our positions as B1 sees them. Without the guard's own mark yet (a start before the
        public streams), the read's entry stands in: B1 still protects at S*_pos, and a venue
        answering would-trigger (-2021) turns it into the close."""
        item = self.runtime.venues[venue]
        now = self.now_ns()
        marks = {}
        for symbol in item.ours:
            market = self.runtime.market.market(venue, symbol, now)
            read = item.positions.get(symbol)
            key = venue, symbol
            observed = self._protection_marks.get(key)
            if key in self._temporary_risk and read is not None and read.mark is not None:
                marks[symbol] = read.mark
            elif key in self._temporary_risk and observed is not None:
                marks[symbol] = observed[0]
            elif market is not None:
                marks[symbol] = market.mark
            elif read is not None and read.mark is not None:
                marks[symbol] = read.mark
            elif observed is not None:
                marks[symbol] = observed[0]
            elif read is not None:
                marks[symbol] = read.entry
        f_v = self.runtime.ceilings.f_v.get(venue, Decimal(0))
        return {h.position.symbol: h.position for h in item.holdings(marks, f_v)}

    def _sync_b1(self, now: int) -> None:
        """Track every position of OURS (never a foreign one) with sbox's own terms."""
        del now
        with self._lock, self.runtime.locked():
            keys = tuple(
                (venue, symbol)
                for venue in self.runtime.venues
                for symbol in self.held_positions(venue)
            )
        for key in keys:
            self._sync_position(key)
        with self._lock:
            tracked = tuple(set(self.b1.tracked_keys()) | set(self._star_pending))
        for key in tracked:
            self._forget_flat(key)

    def _star_commit(
        self,
        key: tuple[Venue, str],
        expected: StarProof,
        *,
        price: Decimal | None,
        declared: Decimal | None,
        purpose: str = "declaration",
    ) -> tuple[int, StarProof] | None:
        """Only the existing FULL owner runs during this span; no runtime/B1 lock is held."""
        with self._lock, self.runtime.locked():
            if key in self._star_active:
                return None
            self._star_sequence += 1
            sequence = self._star_sequence
            self._star_pending[key] = sequence
            self._star_purpose[key] = purpose
            self._star_active.add(key)
            self.runtime.venues[key[0]].star_writable = False
        try:
            proof = self.b1.stars().change(*key, expected, price=price, declared=declared)
        except (sqlite3.Error, StarProofConflictError):
            self._record("GUARD_STAR_PROOF_HOLD", key[0])
            return None
        finally:
            with self._lock:
                self._star_active.discard(key)
        return sequence, proof

    def _star_ack(self, key: tuple[Venue, str], receipt: tuple[int, StarProof]) -> bool:
        sequence, proof = receipt
        with self._lock, self.runtime.locked():
            if (
                key in self._star_active
                or self._star_pending.get(key) != sequence
                or self.b1.stars().proof(*key) != proof
            ):
                return False
            self._star_pending.pop(key)
            self._star_purpose.pop(key, None)
            self.runtime.venues[key[0]].star_writable = not any(
                v is key[0] for v, _symbol in self._star_pending
            )
            return True

    def _sync_position(self, key: tuple[Venue, str]) -> None:
        venue, symbol = key
        with self._lock, self.runtime.locked():
            position = self.held_positions(venue).get(symbol)
            if position is None:
                return
            if key in self._star_active:
                if self.b1.get(key) is not None:
                    self.b1.refresh(key, position)
                return
            proof = self.b1.stars().proof(*key)
            needs_proof = proof.declared is None or (
                key in self._star_pending and self._star_purpose.get(key) != "price"
            )
        if needs_proof:
            proof = self.b1.stars().refresh(*key)
            with self._lock:
                if self.b1.get(key) is not None and proof.declared is None and proof.price is None:
                    return  # a tracked, still-open position cannot recreate retired ownership
        receipt = (
            self._star_commit(
                key,
                proof,
                price=proof.price,
                declared=position.declared_stop if proof.declared is None else proof.declared,
            )
            if needs_proof
            else None
        )
        if needs_proof and receipt is None:
            return
        with self._lock, self.runtime.locked():
            item = self.runtime.venues[venue]
            current = self.held_positions(venue).get(symbol)
            if current is None:
                return
            if self.b1.get(key) is None:
                meta = item.meta.get(symbol)
                terms = item.protection_terms.get(symbol)
                tick = (
                    terms.tick
                    if terms is not None
                    else meta.instrument.tick
                    if meta is not None
                    else None
                )
                if tick is None:
                    return
                self.b1.track(Protected(venue=venue, position=current, tick=tick), persist=False)
            else:
                self.b1.refresh(key, current)
            item.stars[symbol] = self.b1.star(key)
            if receipt is not None:
                self._star_ack(key, receipt)

    def _forget_flat(self, key: tuple[Venue, str]) -> bool:
        with self._lock, self.runtime.locked():
            item = self.runtime.venues.get(key[0])
            if item is not None and (key[1] in item.ours or key[1] in item.positions):
                return False
            before = self.b1.get(key)
            if key in self._star_active:
                return False
            if before is None and key not in self._star_pending:
                return True
            proof = self.b1.stars().proof(*key)
        receipt = self._star_commit(key, proof, price=None, declared=None, purpose="forget")
        if receipt is None:
            return False
        with self._lock, self.runtime.locked():
            item = self.runtime.venues.get(key[0])
            if self.b1.get(key) is not before or (
                item is not None and (key[1] in item.ours or key[1] in item.positions)
            ):
                return False
            self.b1.forget(key, persist=False)
            if item is not None:
                item.stars.pop(key[1], None)
            return self._star_ack(key, receipt)

    def _notices(self, now: int) -> None:
        for notice in self.runtime.drain():
            key = (notice.venue, notice.symbol)
            if notice.kind is NoticeKind.GREW:
                position = self.held_positions(notice.venue).get(notice.symbol)
                if position is not None and self.b1.get(key) is not None:
                    self.b1.grew(key, position)
            elif notice.client_id is not None and notice.status is not None:
                read = self.b1.stop_event(key, notice.client_id, StopStatus(notice.status), now)
                if read is not None:
                    self._confirming[key] = read

    def _marks(self, now: int) -> None:
        for key in self.b1.tracked_keys():
            market = self.runtime.market.market(key[0], key[1], now)
            if market is None:
                continue
            read = self.b1.mark(key, market.mark, now)
            if read is not None:
                self._confirming[key] = read

    def _confirm_all(self, now: int) -> None:
        with self._lock:
            pending = tuple(self._confirming.items())
        for key, read in pending:
            if self._confirm(read, now):
                with self._lock:
                    if self._confirming.get(key) is read:
                        del self._confirming[key]

    def _confirm(self, read: ConfirmRead, now: int) -> bool:  # noqa: PLR0911 -- Each refusal preserves its specific safety condition
        """ONE signed read of the position and its open conditionals, then B1 decides."""
        venue = read.venue
        key = venue, read.symbol
        with self._lock:
            pending = self._confirming.get(key)
            if pending is not None and pending is not read:
                return False
            self._confirming[key] = read
            price_pending = self._star_purpose.get(key) == "price" and key not in self._star_active
        proof_checked = not price_pending
        if price_pending:
            try:
                self.b1.stars().refresh(*key)
                proof_checked = True
            except sqlite3.Error:
                self._record("GUARD_STAR_PROOF_HOLD", venue)
        if not (
            self.read_kind(venue, ReadKind.POSITIONS, now)
            and self.read_kind(venue, ReadKind.PROTECT, now)
        ):
            return False  # retried at the next tick (the read is still the one read)
        with self.runtime.locked():
            if read.symbol in self.runtime.venues[venue].uncertain_protect:
                return False
        if not self._recheck_temporary(read):
            return False
        current, position = self._confirmation_position(read)
        if not current:
            return False
        if position is None and not self._forget_flat(key):
            return False
        with self._lock, self.runtime.locked():
            if self._confirming.get(key) is not read:
                return False
            position = self.held_positions(venue).get(read.symbol)
            actions = self.b1.confirmed(key, position, self.now_ns(), persist_star=False)
            if (
                proof_checked
                and key in self._star_pending
                and self._star_purpose.get(key) == "price"
                and position is not None
                and has_whole_cover(position, self.b1.star(key))
            ):
                self._star_ack(key, (self._star_pending[key], self.b1.stars().proof(*key)))
        for action in actions:
            self._execute(action, now, MAX_FOLLOW_UPS)
        return True

    def _temporary_policy(
        self, venue: Venue, symbol: str
    ) -> tuple[Decimal, Decimal, Decimal, Decimal, bool, Decimal, ProtectionTerms] | None:
        """Snapshot the exact limits and instrument terms while the runtime lock is held."""
        ceilings = self.runtime.ceilings
        cap = ceilings.values[CeilingKey.RISK_PER_TRADE]
        buffer = ceilings.values[CeilingKey.LIQ_BUFFER_MULT]
        fee = ceilings.f_v.get(venue)
        terms = self.runtime.venues[venue].protection_terms.get(symbol)
        if not isinstance(cap, Decimal) or not isinstance(buffer, Decimal) or buffer < 1:
            return None
        if fee is None or terms is None:
            return None
        return (
            cap,
            self.runtime.steps.step(venue, Ladder.RISK_PER_TRADE),
            fee,
            ceilings.slippage_allowance,
            self.runtime.canary.active,
            buffer,
            terms,
        )

    def _recheck_temporary(self, read: ConfirmRead) -> bool:  # noqa: C901, PLR0911, PLR0912, PLR0915 -- Keep the bounded operation together
        """Reprice an as-yet-unsent emergency stop against the confirming signed read."""
        key = read.venue, read.symbol
        saved = self._temporary_risk.get(key)
        if saved is None:
            return True
        facts, previous = saved
        now = self.now_ns()
        with self._lock, self.runtime.locked():
            item = self.runtime.venues[read.venue]
            position = item.positions.get(read.symbol)
            tracked = self.b1.get(key)
            if position is None:
                self._temporary_risk.pop(key, None)
                self._temporary_versions.pop(key, None)
                return True
            if tracked is None or item.equity_at_ns is None:
                return False
            if not 0 <= now - item.equity_at_ns <= EQUITY_EXPOSED_MS * NS_PER_MS:
                return False
            version = (
                item.position_revision,
                item.positions_at_ns,
                item.equity_at_ns,
                item.protect_at_ns,
            )
            if tracked.receipt is not None:
                # Never revise a declaration while a dispatched stop may be live.
                return True
            stops = item.stops.get(read.symbol, ())
            if stops:
                held = self.held_positions(read.venue).get(read.symbol)
                if held is not None and has_whole_cover(held, self.b1.star(key)):
                    # The signed read has confirmed the whole position is covered.
                    self._temporary_risk.pop(key, None)
                    self._temporary_versions.pop(key, None)
                    return True
            mark = position.mark
            if mark is None:
                observed = self._protection_marks.get(key)
                if observed is None or not 0 <= now - observed[1] <= MARK_MS * NS_PER_MS:
                    return False
                mark = observed[0]
            elif item.positions_at_ns is None or not (
                0 <= now - item.positions_at_ns <= MARK_MS * NS_PER_MS
            ):
                return False
            equity = exact_decimal(
                max(Fraction(0), Fraction(item.equity_basis()) - Fraction(item.flows.held_usd))
            )
            policy = self._temporary_policy(read.venue, read.symbol)
            if policy is None:
                return False
            cap, step, fee, slippage, canary, buffer, terms = policy
            same_entry_basis = (
                position.side is facts.side
                and position.entry == facts.entry
                and position.qty == facts.quantity
                and terms.quantity_multiplier == facts.quantity_multiplier
            )
            latest = replace(
                facts,
                side=position.side,
                entry=position.entry,
                mark=mark,
                quantity=position.qty,
                equity=equity,
                liquidation_price=position.liquidation,
                entry_basis_proven=facts.entry_basis_proven and same_entry_basis,
                single_leg_proven=facts.single_leg_proven and same_entry_basis,
                tick=terms.tick,
                quantity_multiplier=terms.quantity_multiplier,
                minimum_price=terms.minimum_price,
                maximum_price=terms.maximum_price,
                fee=fee,
                slippage=slippage,
                risk_fraction=min(cap, step),
                canary_step=step if canary else None,
                minimum_order_quantity=terms.minimum_order_quantity if canary else None,
                liquidation_buffer_mult=int(buffer) if position.liquidation is not None else None,
            )
            expected = self.b1.stars().proof(*key)
        try:
            selected = temporary_stop(latest)
        except GuardInputError:
            return False
        if selected.price != previous.price or self._star_purpose.get(key) == "temporary":
            receipt = self._star_commit(
                key, expected, price=None, declared=selected.price, purpose="temporary"
            )
            if receipt is None:
                return False
            with self._lock, self.runtime.locked():
                item = self.runtime.venues[read.venue]
                current = self._latest_temporary_facts(key, latest, self.now_ns())
                if (
                    item.position_revision != version[0]
                    or item.stops.get(read.symbol, ()) != stops
                    or current is None
                ):
                    return False
                try:
                    assessed = assess_temporary_price(current, selected.price)
                except GuardInputError:
                    return False
                if assessed is None:
                    return False
                latest, selected = current, assessed
                item.declared[read.symbol] = selected.price
                item.stars[read.symbol] = selected.price
                held = self.held_positions(read.venue).get(read.symbol)
                replacement_terms = item.protection_terms.get(read.symbol)
                if held is None or replacement_terms is None:
                    return False
                replacement = Protected(
                    venue=read.venue, position=held, tick=replacement_terms.tick
                )
                replacement.pending = read.trigger
                self.b1.track(replacement, persist=False)
                if not self._star_ack(key, receipt):
                    return False
        with self._lock, self.runtime.locked():
            current = self._latest_temporary_facts(key, latest, self.now_ns())
            if (
                item.position_revision != version[0]
                or item.stops.get(read.symbol, ()) != stops
                or current is None
            ):
                return False
            try:
                assessed = assess_temporary_price(current, selected.price)
            except GuardInputError:
                return False
            if assessed is None:
                return False
            latest, selected = current, assessed
            self._temporary_risk[key] = latest, selected
            self._temporary_versions[key] = version
        if self.events is not None:
            self.events.record(
                "GUARD_TEMP_STOP_RISK_RECHECK",
                {
                    "venue": read.venue.value,
                    "symbol": read.symbol,
                    "price": str(selected.price),
                    "w_estimate_usd": str(up(selected.w)),
                    "known_budget_usd": str(down(selected.budget)),
                    "within_known_budget": (
                        "UNKNOWN" if selected.within_budget is None else int(selected.within_budget)
                    ),
                    "history": "UNKNOWN",
                },
            )
        if selected.within_budget is False:
            self._record("GUARD_TEMP_STOP_W_OVER_BUDGET", read.venue)
        elif selected.within_budget is None:
            self._record("GUARD_TEMP_STOP_W_UNKNOWN", read.venue)
        if selected.within_liquidation_buffer is False:
            self._record("GUARD_TEMP_STOP_LIQ_BUFFER_BREACH", read.venue)
        return True

    def _confirmation_position(self, read: ConfirmRead) -> tuple[bool, HeldPosition | None]:
        with self._lock, self.runtime.locked():
            if self._confirming.get((read.venue, read.symbol)) is not read:
                return False, None
            position = self.held_positions(read.venue).get(read.symbol)
            known = position is not None or read.symbol not in self.runtime.venues[read.venue].ours
            return known, position

    def _priced(self, action: Action, now: int) -> Action | None:
        if action.form is not Form.CLOSE_IOC or action.price is not None:
            return action
        market = self.runtime.market.market(action.venue, action.symbol, now)
        meta = self.runtime.venues[action.venue].meta.get(action.symbol)
        if market is None or meta is None:
            return None
        price = band_edge(action.closes, market.mark, self._band_bps(), meta.instrument.tick)
        return replace(action, price=price)

    def _band_bps(self) -> Decimal:
        return self.runtime.ceilings.max_slippage_bps.get(Family.CRYPTO_PERPETUAL, Decimal(50))

    def _latest_temporary_facts(
        self, key: tuple[Venue, str], facts: PositionRiskFacts, now: int
    ) -> PositionRiskFacts | None:
        """Reconstruct current signed facts under the caller's runtime lock."""
        item = self.runtime.venues[key[0]]
        position = item.positions.get(key[1])
        policy = self._temporary_policy(*key)
        if (
            position is None
            or policy is None
            or item.equity_at_ns is None
            or not 0 <= now - item.equity_at_ns <= EQUITY_EXPOSED_MS * NS_PER_MS
            or position.side is not facts.side
            or position.qty != facts.quantity
            or position.entry != facts.entry
        ):
            return None
        mark = position.mark
        if mark is None:
            observed = self._protection_marks.get(key)
            if observed is None or not 0 <= now - observed[1] <= MARK_MS * NS_PER_MS:
                return None
            mark = observed[0]
        elif (
            item.positions_at_ns is None
            or not 0 <= now - item.positions_at_ns <= MARK_MS * NS_PER_MS
        ):
            return None
        cap, step, fee, slippage, canary, buffer, terms = policy
        same_basis = terms.quantity_multiplier == facts.quantity_multiplier
        return replace(
            facts,
            mark=mark,
            equity=exact_decimal(
                max(Fraction(0), Fraction(item.equity_basis()) - Fraction(item.flows.held_usd))
            ),
            liquidation_price=position.liquidation,
            tick=terms.tick,
            quantity_multiplier=terms.quantity_multiplier,
            minimum_price=terms.minimum_price,
            maximum_price=terms.maximum_price,
            entry_basis_proven=facts.entry_basis_proven and same_basis,
            single_leg_proven=facts.single_leg_proven and same_basis,
            fee=fee,
            slippage=slippage,
            risk_fraction=min(cap, step),
            canary_step=step if canary else None,
            minimum_order_quantity=terms.minimum_order_quantity if canary else None,
            liquidation_buffer_mult=int(buffer) if position.liquidation is not None else None,
        )

    def _temporary_current(self, action: Action, now: int) -> bool:  # noqa: PLR0911 -- Each refusal preserves its specific safety condition
        """Last in-memory input stamp before a temporary STOP leaves the process.

        The caller holds both locks; there is no I/O inside this check.
        """
        key = action.venue, action.symbol
        saved = self._temporary_risk.get(key)
        if saved is None:
            return True
        facts, selected = saved
        policy = self._temporary_policy(*key)
        item = self.runtime.venues[action.venue]
        position = item.positions.get(action.symbol)
        tracked = self.b1.get(key)
        if policy is None or position is None or tracked is None or item.equity_at_ns is None:
            return False
        if (
            action.symbol not in item.ours
            or (version := self._temporary_versions.get(key)) is None
            or version[0] != item.position_revision
        ):
            return False
        if (
            action.backstop is not Backstop.B1
            or action.form not in {Form.STOP_CLOSE_POSITION, Form.STOP_QUANTITY}
            or action.price != selected.price
            or action.closes is not position.side
            or (
                action.form is Form.STOP_QUANTITY
                and (action.qty is None or action.qty <= 0 or action.qty > position.qty)
            )
            or action.symbol in item.uncertain_protect
            or item.stops.get(action.symbol, ()) != tracked.position.stops
            or not 0 <= now - item.equity_at_ns <= EQUITY_EXPOSED_MS * NS_PER_MS
        ):
            return False
        latest = self._latest_temporary_facts(key, facts, now)
        if latest is None:
            return False
        try:
            return temporary_price_valid(latest, selected.price)
        except GuardInputError:
            return False

    def _execute(self, action: Action, now: int, budget: int) -> None:
        key = action.venue, action.symbol
        with self._lock, self.runtime.locked():
            now = self.now_ns()
            stamp = self._protection_stamp(action, now)
            if stamp is None:
                self._recheck_protection(key, now)
                return
            if action.backstop is Backstop.B1 and not self._temporary_current(action, now):
                self.b1.answered(key, action, Answer.FAILED, now)
                retry = self.b1.replace_ended(key, now)
                if retry is not None:
                    self._confirming[key] = retry
                return
            priced = self._priced(action, now)
            expected = self._temporary_risk.get(key) if action.backstop is Backstop.B1 else None
            expected_version = self._temporary_versions.get(key)

        def authorize() -> bool:
            # This runs on the sender worker after the journal INTENT, not in the caller's
            # earlier check. The lock is released before key access, signing or connection I/O.
            with self._lock, self.runtime.locked():
                current = self.now_ns()
                return (
                    expected is not None
                    and self._temporary_risk.get(key) == expected
                    and expected_version is not None
                    and (current_version := self._temporary_versions.get(key)) is not None
                    and current_version[0] == expected_version[0]
                    and self._matching_protection(action, stamp, current)
                    and self._temporary_current(action, current)
                )

        if priced is None:
            answer: Answer = Answer.FAILED
            cid = None
        else:
            answer, cid = (
                self.writer.place(priced, authorize=authorize)
                if expected is not None
                else self.writer.place(priced)
            )
        if cid is not None and answer is Answer.ACKED:
            with self.runtime.locked():
                item = self.runtime.venues[action.venue]
                if cid not in item.orders:
                    item.order_state(
                        cid,
                        OrderRecord(
                            symbol=action.symbol,
                            state="NEW",
                            risk_increasing_entry=False,
                            reduce_only=True,
                        ),
                    )
        with self._lock:
            self.runtime.canary.backstop(action.attribution, self.now_ns())
        follow_ups = self._complete_action(action, answer, cid, stamp)
        with self._lock:
            tracked = self.b1.get(key)
            if (
                answer is Answer.ACKED
                and cid is not None
                and tracked is not None
                and tracked.receipt is not None
                and tracked.receipt.client_id == cid
            ):
                self._temporary_risk.pop(key, None)
                self._temporary_versions.pop(key, None)
        for follow in follow_ups:
            if isinstance(follow, ConfirmRead):
                with self._lock:
                    self._confirming[key] = follow
            elif budget > 0:
                self._execute(follow, self.now_ns(), budget - 1)

    def _protection_stamp(self, action: Action, now: int) -> ProtectionStamp | None:
        key = action.venue, action.symbol
        item = self.b1.get(key)
        holder = B4_HOLDER if action.backstop is Backstop.B4 else B1_HOLDER
        if (
            item is None
            or item.position.side is not action.closes
            or self.b1.locks.holder(key, now) != holder
        ):
            return None
        return ProtectionStamp(
            item,
            item.position,
            item.exposure_revision,
            item.placing_until_ns,
            item.close_until_ns,
            item.b4_until_ns,
            holder,
        )

    def _matching_protection(self, action: Action, stamp: ProtectionStamp, now: int) -> bool:
        current = self._protection_stamp(action, now)
        return (
            current is not None
            and current.item is stamp.item
            and current.exposure_revision == stamp.exposure_revision
            and (
                current.placing_until_ns,
                current.close_until_ns,
                current.b4_until_ns,
                current.holder,
            )
            == (stamp.placing_until_ns, stamp.close_until_ns, stamp.b4_until_ns, stamp.holder)
        )

    def _recheck_protection(self, key: tuple[Venue, str], now: int) -> None:
        if key not in self._confirming:
            follow = self.b1.replace_ended(key, now)
            if follow is not None:
                self._confirming[key] = follow

    def _complete_action(
        self, action: Action, answer: Answer, cid: str | None, stamp: ProtectionStamp
    ) -> tuple[Action | ConfirmRead, ...]:
        key = action.venue, action.symbol
        receipt: tuple[int, StarProof] | None = None
        with self._lock:
            if not self._matching_protection(action, stamp, self.now_ns()):
                self._recheck_protection(key, self.now_ns())
                return ()
            proof = self.b1.stars().proof(*key)
            needs_star = (
                action.backstop is Backstop.B4
                and answer is Answer.ACKED
                and action.price is not None
                and action.form not in {Form.CLOSE_IOC, Form.CLOSE_MARKET}
            )
        if needs_star:
            receipt = self._star_commit(
                key, proof, price=action.price, declared=proof.declared, purpose="price"
            )
            if receipt is None:
                with self._lock:
                    self._recheck_protection(key, self.now_ns())
                return ()
        with self._lock:
            now = self.now_ns()
            if not self._matching_protection(action, stamp, now) or (
                receipt is not None
                and (key in self._star_active or self.b1.stars().proof(*key) != receipt[1])
            ):
                self._recheck_protection(key, now)
                return ()
            stamp.item.dispatched(stamp.position, action, answer, cid)
            if action.backstop is Backstop.B4:
                self.b1.b4_answered(key, action, answer, now, persist_star=False)
                if receipt is not None:
                    self._star_ack(key, receipt)
                return ()
            return self.b1.answered(key, action, answer, now)

    # --- B2 and B4 -----------------------------------------------------------------------------

    def _b4(self, now: int) -> None:
        with self._lock:
            keys = self.b1.tracked_keys()
        for key in keys:
            with self._lock, self.runtime.locked():
                now = self.now_ns()
                mult = int(self.runtime.ceilings.values[CeilingKey.LIQ_BUFFER_MULT])
                item = self.runtime.venues[key[0]]
                read = item.positions.get(key[1])
                action = self.b1.b4(
                    key,
                    liquidation_price=None if read is None else read.liquidation,
                    buffer_mult=mult,
                    now_ns=now,
                )
            if action is not None:
                self._execute(action, now, 0)

    # --- gate.replace_stop's observer (QR2-08) -------------------------------------------------

    def replace_finished(
        self,
        venue: Venue,
        symbol: str,
        cancel_client_id: str,
        new_stop: wire.WriteRequest,
        placed: wire.GateOutcome | None,
    ) -> None:
        """How a replace ended, before its lock is released: S*_pos moves to an ACKED new stop,
        -2021 sends the gfl close, and B1 re-runs its cover check with ONE read."""
        end, conditional = self._replace_end(venue, new_stop, placed)
        key = venue, symbol
        with self._lock:
            now = self.now_ns()
            before = self.b1.get(key)
            expected_holder = replace_holder(cancel_client_id)
            if self.b1.locks.holder(key, now) != expected_holder:
                self._recheck_protection(key, now)
                return
            target = self.b1.replacement_star(
                key, cancel_client_id=cancel_client_id, end=end, new_stop=conditional
            )
            proof = self.b1.stars().proof(*key)
        receipt = (
            None
            if target is None
            else self._star_commit(
                key, proof, price=target, declared=proof.declared, purpose="price"
            )
        )
        with self._lock:
            now = self.now_ns()
            current_target = self.b1.replacement_star(
                key, cancel_client_id=cancel_client_id, end=end, new_stop=conditional
            )
            if (
                self.b1.get(key) is not before
                or self.b1.locks.holder(key, now) != expected_holder
                or current_target != target
                or (
                    target is not None
                    and (
                        receipt is None
                        or key in self._star_active
                        or self.b1.stars().proof(*key) != receipt[1]
                    )
                )
            ):
                self._recheck_protection(key, now)
                return
            follow_ups = self.b1.replace_finished(
                key,
                cancel_client_id=cancel_client_id,
                end=end,
                new_stop=conditional,
                now_ns=now,
                persist_star=False,
            )
            if receipt is not None:
                self._star_ack(key, receipt)
        for follow in follow_ups:
            if isinstance(follow, ConfirmRead):
                with self._lock:
                    self._confirming[key] = follow
            else:
                self._execute(follow, self.now_ns(), MAX_FOLLOW_UPS)

    def _replace_end(
        self, venue: Venue, new_stop: wire.WriteRequest, placed: wire.GateOutcome | None
    ) -> tuple[ReplaceEnd, Conditional | None]:
        if placed is None or placed.sent is None:
            return ReplaceEnd.UNKNOWN, None
        result = Delivered(placed.sent.status, {}, placed.sent.body.encode())
        answer = classify_answer(venue, result, client_id=new_stop.client_id)
        if answer is Answer.WOULD_TRIGGER:
            return ReplaceEnd.WOULD_TRIGGER, None
        if answer is not Answer.ACKED:
            return ReplaceEnd.UNKNOWN, None
        form = PLACE_FORMS.get(new_stop.endpoint_id)
        if form is None:
            return ReplaceEnd.UNKNOWN, None
        side = new_stop.params.get("side", "")
        order_side = Side.LONG if side.lower() == "buy" else Side.SHORT
        try:
            conditional = conditional_of(form, new_stop.params, order_side)
        except MapGapError:
            return ReplaceEnd.UNKNOWN, None
        return ReplaceEnd.NEW_ACKED, replace(conditional, acknowledged=True)

    # --- the protect phase's hooks ---------------------------------------------------------------

    def locked(self) -> threading.RLock:
        return self._lock

    def sync(self, now: int) -> None:
        self._sync_b1(now)

    def forget_known_flat(self, venue: Venue, symbol: str) -> bool:
        """Drop a stale startup proof in its FULL owner, then acknowledge only current flatness."""
        key = venue, symbol
        with self._lock, self.runtime.locked():
            if symbol in self.runtime.venues[venue].positions:
                return False
            proof = self.b1.stars().proof(*key)
        receipt = self._star_commit(key, proof, price=None, declared=None, purpose="forget")
        if receipt is None:
            return False
        with self._lock, self.runtime.locked():
            return symbol not in self.runtime.venues[venue].positions and self._star_ack(
                key, receipt
            )

    def protect_now(self, read: ConfirmRead, now: int) -> None:
        """Listen after protect: B1's one confirming read and its action, at once."""
        key = read.venue, read.symbol
        with self._lock:
            self._confirming[read.venue, read.symbol] = read
        if self._confirm(read, now):
            with self._lock:
                if self._confirming.get(key) is read:
                    self._confirming.pop(key)

    def covered(self, key: tuple[Venue, str], now: int, position: HeldPosition) -> bool:
        tracked = self.b1.get(key)
        if tracked is None:
            return False
        star = self.b1.star(key)
        if has_whole_cover(position, star):
            return True
        return self._dispatched_cover(tracked, position, star, now)

    def _dispatched_cover(
        self, tracked: Protected, position: HeldPosition, star: Decimal, now: int
    ) -> bool:
        receipt = tracked.receipt
        if receipt is not None:
            order = self.runtime.venues[tracked.venue].orders.get(receipt.client_id)
            if order is not None and (
                order.symbol != position.symbol or order.state not in OPEN_ORDER_STATES
            ):
                return False
        return tracked.dispatched_cover(position, star, now)

    # --- gate.replace_stop's ReplaceBridge (G14 (6), QR2-08) --------------------------------------

    def two_stops_refused(self, venue: Venue, placed: wire.GateOutcome) -> bool:
        """The venue's pinned two-stops refusal (the U8 code; none is pinned until U8 is)."""
        if placed.sent is None:
            return False
        code = _venue_code(placed.sent.body.encode())
        return code is not None and code in self.uniqueness_codes.get(venue, frozenset())

    def quantity_coexists(self, venue: Venue) -> bool:
        """Whether a reduceOnly quantity stop may stand beside a closePosition stop (U8)."""
        return venue in self.quantity_stop_coexists

    def bridge_place(self, new_stop: wire.WriteRequest) -> str | None:
        """(i): a reduceOnly quantity stop at new_stop's trigger for abs(positionAmt) (gps)."""
        venue = new_stop.venue
        symbol = new_stop.params.get("symbol", "")
        trigger = new_stop.params.get("triggerPrice")
        with self._lock, self.runtime.locked():
            read = self.runtime.venues[venue].positions.get(symbol)
            if read is None or trigger is None:
                return None
            action = Action(
                backstop=Backstop.B1,
                trigger=Trigger.REPLACE,
                role=Role.GPS,
                venue=venue,
                symbol=symbol,
                closes=read.side,
                form=Form.STOP_QUANTITY,
                qty=read.qty,
                price=Decimal(trigger),
                attribution=Attribution.MARKET_BACKSTOP,
            )
        answer, cid = self.writer.place(action)
        return cid if answer is Answer.ACKED else None

    def bridge_cancel(self, venue: Venue, symbol: str, client_id: str) -> bool:
        return self.writer.cancel(venue, symbol, client_id)

    def adopt(self, venue: Venue, symbol: str) -> bool:
        """ONE read of the position and its open conditionals: True when one of OUR VALID_STOPs
        gives whole cover at or tighter than S*_pos (or the position is flat)."""
        if not (
            self.read_kind(venue, ReadKind.POSITIONS, self.now_ns())
            and self.read_kind(venue, ReadKind.PROTECT, self.now_ns())
        ):
            return False
        with self._lock, self.runtime.locked():
            held = self.held_positions(venue).get(symbol)
            if held is None:
                return symbol not in self.runtime.venues[venue].ours
            key = (venue, symbol)
            star = self.b1.star(key) if self.b1.get(key) is not None else held.declared_stop
            return has_whole_cover(held, star)

    def close_whole(self, venue: Venue, symbol: str) -> bool:
        """A reduce-only close of the whole position at once (gfl; KRAKEN the 6.D ioc)."""
        with self._lock, self.runtime.locked():
            now = self.now_ns()
            read = self.runtime.venues[venue].positions.get(symbol)
            if read is None:
                return True
            action = Action(
                backstop=Backstop.B1,
                trigger=Trigger.REPLACE,
                role=Role.GFL,
                venue=venue,
                symbol=symbol,
                closes=read.side,
                form=Form.CLOSE_IOC if venue is Venue.KRAKEN else Form.CLOSE_MARKET,
                qty=read.qty,
                price=None,
                attribution=Attribution.MARKET_BACKSTOP,
            )
            priced = self._priced(action, now)
            if priced is None:
                return False
            key = (venue, symbol)
            before = self.b1.get(key)
            original = self.held_positions(venue).get(symbol)
            revision = None if before is None else before.exposure_revision
            if before is not None:
                if before.close_until_ns is not None and now < before.close_until_ns:
                    return (
                        original is not None
                        and before.receipt is not None
                        and before.receipt.action.role is Role.GFL
                        and before.receipt.answer is Answer.ACKED
                        and self._dispatched_cover(before, original, self.b1.star(key), now)
                    )
                self.b1.close_sent(key, now)
            reserved = None if before is None else before.close_until_ns
        answer, cid = self.writer.place(priced)
        with self._lock:
            if (
                before is not None
                and self.b1.get(key) is before
                and before.close_until_ns == reserved
            ):
                if answer not in {Answer.ACKED, Answer.UNKNOWN, Answer.UNCONFIRMED}:
                    before.close_until_ns = None
                elif original is not None and before.exposure_revision == revision:
                    before.dispatched(original, action, answer, cid)
        return answer is Answer.ACKED

    # --- the loop ------------------------------------------------------------------------------

    def start(self) -> None:
        if self.market is not None:
            self.market.start()
        self._thread = threading.Thread(target=self._run, name="guard-shell", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(5.0)
        if self.market is not None:
            self.market.stop()

    def _run(self) -> None:
        while not self._stop.wait(PUBLISH_EVERY_S):
            try:
                self.tick()
            except (ValueError, KeyError, ArithmeticError, sqlite3.Error):
                # One bad pass never stops the guard: the view ages and G3 fails closed.
                self._record_tick_failure()

    def _record_tick_failure(self) -> None:
        # This diagnostic may share the unavailable database. It cannot authorize
        # a signature, confirm an exchange action or advance a financial checkpoint.
        with suppress(sqlite3.Error, ValueError):
            self._record("GUARD_TICK_FAILED", None)


# ---------------------------------------------------------------------------------------------
# Listen after protect (4.4 rule 5) with SI6's readers
# ---------------------------------------------------------------------------------------------

ORDER_STATUS_READS: Final[Mapping[Venue, tuple[tuple[str, str, str], ...]]] = MappingProxyType(
    {
        Venue.BINANCE: (
            ("USD_M", "/fapi/v1/order", "origClientOrderId"),
            ("USD_M", "/fapi/v1/algoOrder", "clientAlgoId"),
        ),
    }
)
"""Where an unresolved journal row's client id is looked up (others: not yet pinned)."""
BINANCE_UNKNOWN_ORDER: Final = frozenset({-2013})


class GuardProtectSteps:
    """Protect eligible positions before resolving uncertain writes, then verify before listen."""

    def __init__(self, shell: GuardShell) -> None:
        self._shell = shell

    def _terms(self, venue: Venue, symbol: str) -> None:
        shell = self._shell
        if venue is Venue.BINANCE:
            row = _row("USD_M", "/fapi/v1/exchangeInfo")
        elif venue is Venue.BYBIT:
            row = _row(
                "BYBIT_LINEAR", "/v5/market/instruments-info", category="linear", symbol=symbol
            )
        elif venue is Venue.OKX:
            row = _row("OKX_SWAP", "/api/v5/public/instruments", instType="SWAP", instId=symbol)
        else:
            row = GUARD_READS[venue][ReadKind.BRACKETS]
        body = shell._read(venue, row)  # noqa: SLF001 -- Guard steps share the same private lifecycle
        if body is None:
            raise ProtectError("the signed position has no instrument terms")
        try:
            terms = protection_terms(venue, symbol, body)
        except GuardInputError as error:
            raise ProtectError("the signed position has no instrument terms") from error
        with shell.runtime.locked():
            shell.runtime.venues[venue].protection_terms[symbol] = terms

    def _mark(self, venue: Venue, symbol: str) -> Decimal:
        shell = self._shell
        item = shell.runtime.venues[venue]
        with shell.runtime.locked():
            position = item.positions.get(symbol)
            mark = None if position is None else position.mark
        if mark is not None:
            return mark
        if venue is not Venue.KRAKEN:
            raise ProtectError("the signed position has no current mark")
        body = shell._read(venue, KRAKEN_EXTRA_READS["tickers"])  # noqa: SLF001 -- Guard steps share the same private lifecycle
        if body is None:
            raise ProtectError("the signed position has no current mark")
        try:
            document = _economic_json(body)
            if not isinstance(document, dict) or document.get("result") != "success":
                raise ValueError("ticker read failed")  # noqa: TRY301 -- Map each malformed native field to the same refusal
            rows = _economic_list(document, "tickers")
            matches = [row for row in rows if row.get("symbol") == symbol]
            if len(matches) != 1:
                raise ValueError("mark is missing or repeated")  # noqa: TRY301 -- Map each malformed native field to the same refusal
            value = matches[0].get("markPrice")
            if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
                raise ValueError("mark is missing")  # noqa: TRY004, TRY301 -- The parser translates this failure to ProtectError
            mark = Decimal(value)
            if not mark.is_finite() or mark <= 0:
                raise ValueError("mark is invalid")  # noqa: TRY301 -- Map each malformed native field to the same refusal
        except (ValueError, ViewError, InvalidOperation) as error:
            raise ProtectError("the signed position has no current mark") from error
        shell._protection_marks[venue, symbol] = (mark, shell.now_ns())  # noqa: SLF001 -- Guard steps share the same private lifecycle
        return mark

    def _live_stop(self, venue: Venue, symbol: str) -> Decimal | None:
        """A signed platform order, not a local declaration, proves whole cover."""
        shell = self._shell
        item = shell.runtime.venues[venue]
        with shell.runtime.locked():
            position = item.positions.get(symbol)
            orders = item.stops.get(symbol, ())
        if position is None or not orders:
            return None
        mark = self._mark(venue, symbol)
        prices = sorted(
            {order.trigger for order in orders if order.trigger is not None and order.trigger > 0},
            reverse=position.side is Side.LONG,
        )
        for price in prices:
            stops = tuple(
                order
                for order in orders
                if valid_stop(order, side=position.side, declared_stop=price, mark=mark)
            )
            if any(order.whole for order in stops) or sum(
                (Fraction(order.quantity) for order in stops if order.quantity is not None),
                Fraction(0),
            ) >= Fraction(position.qty):
                return price
        return None

    def _recovery_current(  # noqa: PLR0911 -- Each refusal preserves its specific safety condition
        self,
        venue: Venue,
        symbol: str,
        revision: int,
        declared: Decimal,
        live: Decimal | None,
        stops: tuple[Conditional, ...],
    ) -> bool:
        """Validate recovery facts under the runtime lock after any durable I/O."""
        shell = self._shell
        item = shell.runtime.venues[venue]
        position = item.positions.get(symbol)
        if (
            position is None
            or item.position_revision != revision
            or symbol in item.uncertain_protect
            or item.stops.get(symbol, ()) != stops
        ):
            return False
        if live is None:
            saved = shell._temporary_risk.get((venue, symbol))  # noqa: SLF001 -- Guard steps share the same private lifecycle
            if saved is None or saved[1].price != declared:
                return False
            current = shell._latest_temporary_facts((venue, symbol), saved[0], shell.now_ns())  # noqa: SLF001 -- Guard steps share the same private lifecycle
            if current is None:
                return False
            try:
                return temporary_price_valid(current, declared)
            except GuardInputError:
                return False
        now = shell.now_ns()
        mark = position.mark
        if mark is None:
            observed = shell._protection_marks.get((venue, symbol))  # noqa: SLF001 -- Guard steps share the same private lifecycle
            if observed is None or not 0 <= now - observed[1] <= MARK_MS * NS_PER_MS:
                return False
            mark = observed[0]
        elif (
            item.positions_at_ns is None
            or not 0 <= now - item.positions_at_ns <= MARK_MS * NS_PER_MS
        ):
            return False
        valid = tuple(
            order
            for order in stops
            if valid_stop(order, side=position.side, declared_stop=live, mark=mark)
        )
        return any(order.whole for order in valid) or sum(
            (Fraction(order.quantity) for order in valid if order.quantity is not None), Fraction(0)
        ) >= Fraction(position.qty)

    def _temporary(self, venue: Venue, symbol: str) -> Decimal:  # noqa: C901, PLR0912, PLR0915 -- Keep the bounded operation together
        shell = self._shell
        item = shell.runtime.venues[venue]
        with shell.runtime.locked():
            have_terms = symbol in item.protection_terms
        if not have_terms:
            self._terms(venue, symbol)
        with shell.runtime.locked():
            positions_at = item.positions_at_ns
        if (
            venue is not Venue.KRAKEN
            and (positions_at is None or shell.now_ns() - positions_at > MARK_MS * NS_PER_MS)
            and not shell.read_kind(venue, ReadKind.POSITIONS, shell.now_ns())
        ):
            raise ProtectError("the signed position mark is no longer fresh")
        mark = self._mark(venue, symbol)
        now = shell.now_ns()
        with shell.runtime.locked():
            position = item.positions.get(symbol)
            terms = item.protection_terms.get(symbol)
            if (
                position is None
                or terms is None
                or item.positions_at_ns is None
                or item.equity_at_ns is None
                or not 0 <= now - item.positions_at_ns <= EQUITY_EXPOSED_MS * NS_PER_MS
                or not 0 <= now - item.equity_at_ns <= EQUITY_EXPOSED_MS * NS_PER_MS
                or (
                    venue is not Venue.KRAKEN
                    and not 0 <= now - item.positions_at_ns <= MARK_MS * NS_PER_MS
                )
            ):
                raise ProtectError("position or equity is no longer fresh")
            if venue is not Venue.KRAKEN:
                if position.mark is None:
                    raise ProtectError("the signed position has no current mark")
                mark = position.mark
            user_cap = shell.runtime.ceilings.values[CeilingKey.RISK_PER_TRADE]
            if not isinstance(user_cap, Decimal):
                raise ProtectError("the risk ceiling is unavailable")
            step = shell.runtime.steps.step(venue, Ladder.RISK_PER_TRADE)
            fee = shell.runtime.ceilings.f_v.get(venue)
            if fee is None:
                raise ProtectError("the venue fee bound is unavailable")
            equity = exact_decimal(
                max(Fraction(0), Fraction(item.equity_basis()) - Fraction(item.flows.held_usd))
            )
            canary = shell.runtime.canary.active
            liquidation_buffer = shell.runtime.ceilings.values[CeilingKey.LIQ_BUFFER_MULT]
            if not isinstance(liquidation_buffer, Decimal) or liquidation_buffer < 1:
                raise ProtectError("the liquidation buffer is unavailable")
            version = (
                item.position_revision,
                item.positions_at_ns,
                item.equity_at_ns,
                item.protect_at_ns,
            )
            facts = PositionRiskFacts(
                side=position.side,
                entry=position.entry,
                mark=mark,
                quantity=position.qty,
                quantity_multiplier=terms.quantity_multiplier,
                tick=terms.tick,
                fee=fee,
                slippage=shell.runtime.ceilings.slippage_allowance,
                equity=equity,
                risk_fraction=min(user_cap, step),
                canary_step=step if canary else None,
                minimum_order_quantity=terms.minimum_order_quantity if canary else None,
                liquidation_price=position.liquidation,
                liquidation_buffer_mult=int(liquidation_buffer)
                if position.liquidation is not None
                else None,
                minimum_price=terms.minimum_price,
                maximum_price=terms.maximum_price,
            )
        try:
            selected = temporary_stop(facts)
        except GuardInputError as error:
            raise ProtectError("temporary position risk cannot be calculated") from error
        with shell.locked(), shell.runtime.locked():
            current = shell._latest_temporary_facts((venue, symbol), facts, shell.now_ns())  # noqa: SLF001 -- Guard steps share the same private lifecycle
            if item.position_revision != version[0] or current is None:
                raise ProtectError("position facts changed during temporary risk calculation")
            try:
                assessed = assess_temporary_price(current, selected.price)
            except GuardInputError as error:
                raise ProtectError("current temporary position risk is unavailable") from error
            if assessed is None:
                raise ProtectError("position risk changed during temporary risk calculation")
            facts, selected = current, assessed
            item.economic_pending = True
            shell._temporary_risk[venue, symbol] = facts, selected  # noqa: SLF001 -- Guard steps share the same private lifecycle
            shell._temporary_versions[venue, symbol] = version  # noqa: SLF001 -- Guard steps share the same private lifecycle
        shell._record("GUARD_TEMP_STOP_BRAIN_REVIEW", venue)  # noqa: SLF001 -- Guard steps share the same private lifecycle
        if shell.events is not None:
            shell.events.record(
                "GUARD_TEMP_STOP_RISK",
                {
                    "venue": venue.value,
                    "symbol": symbol,
                    "price": str(selected.price),
                    "w_estimate_usd": str(up(selected.w)),
                    "known_budget_usd": str(down(selected.budget)),
                    "within_known_budget": (
                        "UNKNOWN" if selected.within_budget is None else int(selected.within_budget)
                    ),
                    "history": "UNKNOWN",
                },
            )
        if selected.within_budget is False:
            shell._record("GUARD_TEMP_STOP_W_OVER_BUDGET", venue)  # noqa: SLF001 -- Guard steps share the same private lifecycle
        elif selected.within_budget is None:
            shell._record("GUARD_TEMP_STOP_W_UNKNOWN", venue)  # noqa: SLF001 -- Guard steps share the same private lifecycle
        if selected.within_liquidation_buffer is False:
            shell._record("GUARD_TEMP_STOP_LIQ_BUFFER_BREACH", venue)  # noqa: SLF001 -- Guard steps share the same private lifecycle
        return selected.price

    def restore(self, venue: Venue) -> VenueRestore:  # noqa: C901, PLR0912, PLR0915 -- Keep signed-position restoration and its durable proof checks in one operation.
        shell = self._shell
        now = shell.now_ns()
        landed = all(
            shell.read_kind(venue, kind, now)
            for kind in (ReadKind.EQUITY, ReadKind.POSITIONS, ReadKind.PROTECT)
        )
        if not landed:
            return VenueRestore.UNREACHABLE
        stars = shell.b1.stars()
        item = shell.runtime.venues[venue]
        known = {symbol for known_venue, symbol in stars.known() if known_venue is venue}
        with shell.runtime.locked():
            symbols = known | item.positions.keys()
        for symbol in sorted(symbols):
            key = venue, symbol
            try:
                proof = stars.refresh(*key)
            except sqlite3.Error as error:
                raise ProtectError("the durable position proof could not be read") from error
            declared = proof.declared or proof.price
            with shell.runtime.locked():
                original = item.positions.get(symbol)
                meta = item.meta.get(symbol)
                unknown_stop = symbol in item.uncertain_protect
                version = (
                    item.position_revision,
                    item.positions_at_ns,
                    item.equity_at_ns,
                    item.protect_at_ns,
                )
                observed_stops = item.stops.get(symbol, ())
            if original is not None and unknown_stop:
                with shell.runtime.locked():
                    # Keep the position in the census, but do not send or adopt a STOP while
                    # a signed row for this instrument cannot be classified safely.
                    item.ours.add(symbol)
                    item.economic_genesis_allowed = False
                    item.require_economic_source()
                    if venue not in shell._economic_snapshots:  # noqa: SLF001 -- Guard steps share the same private lifecycle
                        item.nav = None
                        item.day_start_usd = None
                        item.reference_usd = None
                continue
            if original is not None:
                if meta is None:
                    self._terms(venue, symbol)
                with shell.runtime.locked():
                    if item.positions_at_ns is None:
                        raise ProtectError("the signed position is unavailable")
                    positions_at = item.positions_at_ns
                if (
                    venue is not Venue.KRAKEN
                    and shell.now_ns() - positions_at > MARK_MS * NS_PER_MS
                    and not shell.read_kind(venue, ReadKind.POSITIONS, shell.now_ns())
                ):
                    raise ProtectError("the signed position mark is no longer fresh")
                with shell.runtime.locked():
                    original = item.positions.get(symbol)
                    version = (
                        item.position_revision,
                        item.positions_at_ns,
                        item.equity_at_ns,
                        item.protect_at_ns,
                    )
                    observed_stops = item.stops.get(symbol, ())
                if original is None:
                    raise ProtectError("the signed position changed during restore")
                live = self._live_stop(venue, symbol)
                with shell.runtime.locked():
                    if (
                        item.positions.get(symbol) is None
                        or item.stops.get(symbol, ()) != observed_stops
                        or item.position_revision != version[0]
                        or (
                            live is not None
                            and not self._recovery_current(
                                venue, symbol, version[0], live, live, observed_stops
                            )
                        )
                    ):
                        raise ProtectError("the signed facts changed during restore")
            else:
                live = None
            if original is not None:
                with shell.runtime.locked():
                    item.economic_genesis_allowed = False
                    item.require_economic_source()
                    if venue not in shell._economic_snapshots:  # noqa: SLF001 -- Guard steps share the same private lifecycle
                        # An unrecorded position disproves the empty-ledger genesis assumption.
                        item.nav = None
                        item.day_start_usd = None
                        item.reference_usd = None
            if original is not None and live is None:
                declared = self._temporary(venue, symbol)
                with shell.locked(), shell.runtime.locked():
                    calculated = shell._temporary_versions[key]  # noqa: SLF001 -- Guard steps share the same private lifecycle
                    if calculated[0] != version[0] or not self._recovery_current(
                        venue, symbol, version[0], declared, None, observed_stops
                    ):
                        raise ProtectError("the signed facts changed during recovery")
            elif live is not None:
                declared = live
            if (
                original is not None
                and declared is not None
                and (
                    proof.declared != declared
                    or (live is not None and proof.price != live)
                    or (live is None and proof.price is not None)
                )
            ):
                receipt = shell._star_commit(  # noqa: SLF001 -- Guard steps share the same private lifecycle
                    key, proof, price=live, declared=declared, purpose="recovery"
                )
                if receipt is None:
                    raise ProtectError("the recovered position proof could not be committed")
                with shell.locked(), shell.runtime.locked():
                    if not self._recovery_current(
                        venue, symbol, version[0], declared, live, observed_stops
                    ):
                        raise ProtectError("the signed position changed during recovery")
                    if not shell._star_ack(key, receipt):  # noqa: SLF001 -- Guard steps share the same private lifecycle
                        raise ProtectError("the recovered position proof changed")
                    proof = receipt[1]
            with shell.locked(), shell.runtime.locked():
                if stars.proof(*key) != proof:
                    raise ProtectError("the durable position proof changed during restore")
                if (original is None and item.positions.get(symbol) is not None) or (
                    original is not None
                    and (
                        declared is None
                        or not self._recovery_current(
                            venue, symbol, version[0], declared, live, observed_stops
                        )
                    )
                ):
                    raise ProtectError("the signed position changed during restore")
                if item.meta.get(symbol) != meta:
                    raise ProtectError("the instrument terms changed during restore")
                if symbol in item.positions:
                    if declared is not None:
                        item.ours.add(symbol)
                        item.declared[symbol] = declared
                    elif symbol in known or symbol in item.ours:
                        raise ProtectError("an open position lost its durable ownership proof")
                    continue
            if declared is not None and not shell.forget_known_flat(venue, symbol):
                raise ProtectError("a flat position proof could not be retired")
        with shell.runtime.locked():
            if item.positions.keys() - symbols:
                raise ProtectError("new positions appeared before restore completed")
        return VenueRestore.RESTORED

    def cover_early(self, venue: Venue, unresolved: tuple[WriteKey, ...]) -> None:
        """Protect other symbols while a proven entry's status is still unavailable.

        Only a durable GUARD_ENTRY receipt proves that an uncertain placement was an entry;
        a client-id role alone cannot distinguish it from a possible protective write.
        """
        shell = self._shell
        with shell.runtime.locked():
            blocked = set(shell.runtime.venues[venue].uncertain_protect)
        for key in unresolved:
            if key.venue != venue.value:
                continue
            store = shell.economic_store
            try:
                entry = (
                    None
                    if store is None
                    else store.entry_arming(venue, key.segment, key.symbol, key.client_id)
                )
            except (sqlite3.Error, EconomicStateError):
                entry = None
            if entry is None:
                if not key.symbol:
                    return  # its instrument is unknown, so no symbol is safe to duplicate
                blocked.add(key.symbol)
        shell.sync(shell.now_ns())
        with shell.locked():
            keys = [
                key for key in shell.b1.tracked_keys() if key[0] is venue and key[1] not in blocked
            ]
            reads = tuple(shell.b1.listen_after_protect(key) for key in keys)
        for read in reads:
            shell.protect_now(read, shell.now_ns())

    def resolve(self, key: WriteKey) -> bool | None:
        """True: the venue knows the client id; False: it does not; None: unknown (stop)."""
        venue = Venue(key.venue)
        rows = ORDER_STATUS_READS.get(venue)
        if rows is None:
            return None
        unknown = 0
        for segment, path, id_name in rows:
            params = {id_name: key.client_id}
            if path == "/fapi/v1/order":
                params["symbol"] = key.symbol
            answer = self._shell.reader.read(venue, _row(segment, path, **params))
            if answer is None:
                return None
            if answer.status in _OK:
                return True
            if _venue_code(answer.body) in BINANCE_UNKNOWN_ORDER:
                unknown += 1
        return False if unknown == len(rows) else None

    def cover(self, venue: Venue) -> bool:
        """Every position of OURS on ``venue`` has whole cover at S*_pos, a B1 placement of
        sbox acknowledged, or a whole-position close in flight; False stops the protect phase."""
        shell = self._shell
        shell.sync(shell.now_ns())
        with shell.runtime.locked():
            blocked = set(shell.runtime.venues[venue].uncertain_protect)
        with shell.locked():
            keys = [
                key for key in shell.b1.tracked_keys() if key[0] is venue and key[1] not in blocked
            ]
            reads = tuple(shell.b1.listen_after_protect(key) for key in keys)
        for read in reads:
            shell.protect_now(read, shell.now_ns())
        stars = shell.b1.stars()
        item = shell.runtime.venues[venue]
        with shell.locked(), shell.runtime.locked():
            expected = {symbol: stars.proof(venue, symbol) for symbol in item.positions}
        try:
            observed = {symbol: stars.refresh(venue, symbol) for symbol in expected}
        except sqlite3.Error as error:
            raise ProtectError("the durable position proof could not be read") from error
        with shell.locked(), shell.runtime.locked():
            if (
                not item.star_writable
                or item.positions.keys() & item.uncertain_protect
                or expected != observed
                or item.positions.keys() != observed.keys()
                or any(stars.proof(venue, symbol) != proof for symbol, proof in observed.items())
            ):
                return False
            owned = {
                symbol
                for symbol, proof in observed.items()
                if proof.declared is not None or proof.price is not None
            }
            # The trading account belongs to the bot. An unrecognized signed
            # position cannot disappear from the protect-phase census simply
            # because its local ownership/protection declaration was lost.
            if owned != item.positions.keys() or owned != item.ours & item.positions.keys():
                return False
            held = shell.held_positions(venue)
            now = shell.now_ns()
            return all(
                symbol in held
                and held[symbol].declared_stop
                == (observed[symbol].declared or observed[symbol].price)
                and shell.covered((venue, symbol), now, held[symbol])
                for symbol in owned
            )

    def drawdown_b2(self) -> bool:
        """BLOCK_ONLY has no flatten phase; protecting existing positions completes restore."""
        return True


# ---------------------------------------------------------------------------------------------
# The composition (sbx: Seams.guard_factory)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ShellParts:
    """What sbx's run hands the guard composition (its own journal, IO halves and books)."""

    journal: Journal
    dispatcher: Dispatcher
    reader: Reader
    clocks: ExchangeClocks
    weights: WeightBook
    events: Events
    clock: Clock
    streams: Mapping[Venue, Stream]
    economic_ledger: Ledger | None = None
    catalog_reader: CatalogReader | None = None


@dataclass(frozen=True, slots=True)
class GuardConfig:
    """His numbers and the guard's instrument rows, as the safe box holds them (SI7 fills the
    LIVE consent; until then ``Switches.live_on`` stays False and every entry is refused)."""

    ceilings: CeilingView
    steps: LadderState
    meta: Mapping[Venue, Mapping[str, SymbolMeta]]
    stars_path: Path
    clean_start: bool
    switches: Switches = field(default_factory=Switches)
    uniqueness_codes: Mapping[Venue, frozenset[int]] = field(default_factory=dict)
    economic_catalog_bytes: Mapping[Venue, int | None] = field(default_factory=dict)
    read_weights: Mapping[ReadKind, int] = field(
        default_factory=lambda: MappingProxyType(
            {
                ReadKind.EQUITY: 5,
                ReadKind.POSITIONS: 5,
                ReadKind.PROTECT: 40,
                ReadKind.LEDGER: 30,
                ReadKind.LEVERAGE: 5,
                ReadKind.BRACKETS: 1,
            }
        )
    )


def corrected_clock(clock: Clock, clocks: ExchangeClocks) -> Callable[[], CorrectedClock]:
    """The guard's time: local UTC beside Binance's corrected UTC when known (PLAT-20)."""

    def now() -> CorrectedClock:
        local = clock.now_utc_ns()
        exchange = (
            clocks.corrected_ms(Venue.BINANCE) * NS_PER_MS if clocks.known(Venue.BINANCE) else local
        )
        return CorrectedClock(local_ns=local, exchange_ns=exchange)

    return now


def compose_guard(config: GuardConfig, parts: ShellParts) -> GuardShell:
    """SI6's whole runtime over sbox's own IO: the gate's Guard, OrderView, MoveGuard and
    SignedEntries are its ``runtime``; gate.replace_stop's lock, observer and bridge its shell."""
    venues_ = {
        venue: VenueRuntime(
            venue=venue, unrestored=not config.clean_start, meta=dict(config.meta.get(venue, {}))
        )
        for venue in Venue
    }
    authorized = {venue: frozenset(config.meta.get(venue, {})) for venue in Venue}
    clock = corrected_clock(parts.clock, parts.clocks)
    runtime = GuardRuntime(
        venues=venues_,
        market=MarketBook(authorized),
        leverage=LeverageBook(),
        permissions=PermissionBook.boot(
            {venue: venue in parts.streams for venue in Venue}, clock().now_ns
        ),
        canary=CanaryBook(),
        ceilings=config.ceilings,
        steps=config.steps,
        latches=LatchMachine.clear(tuple(Venue)),
        clock=clock,
        switches=config.switches,
    )
    codes = {
        venue: MappingProxyType(
            {**ANSWER_CODES.get(venue, {}),
             **dict.fromkeys(config.uniqueness_codes.get(venue, frozenset()), Answer.UNIQUENESS)}
        )
        for venue in Venue
    }  # fmt: skip
    writer = BackstopWriter(
        journal=parts.journal,
        dispatcher=parts.dispatcher,
        clocks=parts.clocks,
        weights=parts.weights,
        events=parts.events,
        clock=parts.clock,
        codes=codes,
    )
    reader = SignedGuardReader(
        reader=parts.reader,
        clocks=parts.clocks,
        weights=parts.weights,
        clock=parts.clock,
        catalog_reader=parts.catalog_reader,
        catalog_bytes=config.economic_catalog_bytes,
    )
    return GuardShell(
        runtime=runtime,
        publisher=FactsPublisher(runtime),
        schedule=ReadSchedule(GuardLane(), config.read_weights),
        b1=B1Engine(SqliteStars(config.stars_path), ProtectionLocks(),
                    enabled=config.switches.backstops_on),
        b2=B2Flatten(enabled=config.switches.backstops_on),
        reader=reader,
        writer=writer,
        market=MarketThread(runtime.market),
        streams=parts.streams,
        events=parts.events,
        uniqueness_codes=config.uniqueness_codes,
        economic_store=(
            None if parts.economic_ledger is None else EconomicStore(parts.economic_ledger)
        ),
        ownership=parts.journal,
    )  # fmt: skip
