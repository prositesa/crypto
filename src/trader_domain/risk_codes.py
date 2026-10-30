"""The reason codes of the risk engine: one closed, append-only set in catalogue order (L0).

Owner document: GLOSSARY.md 2.12 (the closed sets of reason codes: ``NTC.*`` no-trade conditions,
    ``RISK.*`` with their kind R reject, C clip, I information, ``MODE.*`` and ``SYS.*``);
    RISK_PORTFOLIO.md section 3 (which code each step of the evaluation gives); the Phase 4 plan of
    2026-10-15 (task R2, decisions D-03 and D-25, amendments 1 and 3); the multi-venue plan of
    2026-10-16 (.cache/mv-design/PLAN.md, task MV1: the venue codes); the Kraken plan of
    2026-10-16 (.cache/kr-design/PLAN.md, task KR1; P4 AMENDMENT 10, R10: the settlement and
    venue-cap codes).
Filled in: Phase 4 (AR-P-04), task R2; multi-venue task MV1 appended the venue codes; Kraken task
    KR1 appended five codes (after those of P4 amendments 8 and 9); Phase 10 task OP2
    (.cache/p10-design/PLAN.md, OP2 item 4) appended ``RISK.FAST_POSITIONS_MAX`` (a new FAST trade
    while the open FAST trades are at the limit, and any risk-increasing FAST intent while that
    limit is 0) and ``RISK.FAST_DAILY_LOSS`` (a FAST entry while
    the realised FAST loss of the UTC day is at the cap; it holds until the next UTC day), both
    rejections of risk-increasing FAST intents only.

``RiskCode`` is every code the risk engine can put into a verdict, and nothing else. Its order is
the catalogue order: GLOSSARY 2.12 lists the no-trade conditions first, then the other domains, so
the engine lists ``NTC`` before ``RISK``, ``MODE`` and ``SYS``; inside a domain the order of the
GLOSSARY, then the Phase 4 codes in the order of the plan. A verdict lists its codes in this order
(``catalogue_order``), so two runs that find the same failures write the same list.

The set is closed and APPEND-ONLY: a code is never renamed, re-spelled or moved, and a later phase
adds its codes at the end whatever their domain (a test pins the list). The multi-venue codes of
task MV1 follow the ``SYS`` codes, ``NTC.VENUE_STATE_UNKNOWN`` included: the catalogue order is the
order in which the codes were listed, never re-sorted by domain. ``RISK.ACCOUNT_MODE_UNSUPPORTED``,
which the multi-venue plan lists among its codes, existed already (Phase 4, decision D-10) and keeps
its meaning: an account mode the engine does not trade under, now on the account of any venue. The
four market-data codes take their values from
``trader_domain.market_quality.NoTradeCode``, the single definition of those four names (Phase 3,
decision D16). The GLOSSARY RISK codes that the Phase 4 engine never gives are not members:
``LIMIT_WEEKLY_LOSS`` and ``LIMIT_SYMBOL_CAP`` (plan decision D-09: no weekly loss and no per-symbol
cap in Phase 4), ``LIMIT_AAL_MULTIPLIER`` (D-08: the AAL factor has no producer yet) and
``STOP_LOOSENING_REFUSED`` (a widening stop runs the whole chain instead; the order manager of
Phase 5 adds that code).

Kraken task KR1 appended, in the order of the plan and with their meanings fixed there:
``RISK.SETTLEMENT_BASIS_EXTREME`` (the USD/USDT basis is EXTREME: no new entry on a USD-settled
venue), ``NTC.SETTLEMENT_FX_UNKNOWN`` (the USDT price in USD is stale or missing: such entries and
new mixed two-legs wait), ``NTC.SETTLEMENT_BASIS_TWO_LEG`` (no new two-leg plan that mixes USD and
USDT legs), ``RISK.INSTRUMENT_DISLOCATED`` (the venue reports the instrument as experiencing a
dislocation; entries only) and ``RISK.VENUE_POSITION_CAP`` (the venue's position or open-interest
cap clips or refuses the quantity, kind R/C). ``RISK.ACCOUNT_MODE_UNSUPPORTED`` keeps its meaning
(an account mode the engine does not trade under), now also for the modes of a multi-collateral
wallet (P4 AMENDMENT 10: other collateral, a unified wallet, a symbol whose PnL currency is not
USD).

Each code has a kind (``code_kind``) and one fixed sentence (``message``) that carries no value: a
number, a name or a limit never enters the text, so the text can be shown to anyone. No I/O, no
clock.
"""

from collections.abc import Iterable
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.market_quality import NoTradeCode


class CodeKind(StrEnum):
    """What a code does to an intent (GLOSSARY 2.12): R rejects, C clips, I informs."""

    R = "R"
    C = "C"
    I = "I"  # noqa: E741 - the GLOSSARY 2.12 letter of an information code


class CodeDomain(StrEnum):
    """The domain part of a code (``DOMAIN.CODE``, GLOSSARY 2.12)."""

    NTC = "NTC"
    RISK = "RISK"
    MODE = "MODE"
    SYS = "SYS"
    EXCH = "EXCH"


class RiskCode(StrEnum):
    """Every code a risk verdict can carry, in catalogue order (closed, append-only)."""

    # --- NTC: the no-trade conditions (GLOSSARY 2.12 table order) ---------------------------------
    STALE_MARKET_DATA = NoTradeCode.STALE_MARKET_DATA.value
    INVALID_PRICE = NoTradeCode.INVALID_PRICE.value
    MISSING_ORDER_BOOK = NoTradeCode.MISSING_ORDER_BOOK.value
    ABNORMAL_LATENCY = NoTradeCode.ABNORMAL_LATENCY.value
    EXCHANGE_INCONSISTENT = "NTC.EXCHANGE_INCONSISTENT"
    EXCHANGE_DEGRADED = "NTC.EXCHANGE_DEGRADED"
    NETWORK_DOWN = "NTC.NETWORK_DOWN"
    RECONCILIATION_PENDING = "NTC.RECONCILIATION_PENDING"
    RECONCILIATION_FAILED = "NTC.RECONCILIATION_FAILED"
    UNKNOWN_POSITION_STATE = "NTC.UNKNOWN_POSITION_STATE"
    SYMBOL_REDUCE_ONLY = "NTC.SYMBOL_REDUCE_ONLY"
    CLOCK_SKEW = "NTC.CLOCK_SKEW"
    DB_CORRUPTION = "NTC.DB_CORRUPTION"
    AUDIT_UNWRITABLE = "NTC.AUDIT_UNWRITABLE"
    WITHDRAWAL_PERMISSION_DETECTED = "NTC.WITHDRAWAL_PERMISSION_DETECTED"
    AI_UNAVAILABLE = "NTC.AI_UNAVAILABLE"
    MALFORMED_AI_RESPONSE = "NTC.MALFORMED_AI_RESPONSE"
    LIVE_NOT_AUTHORIZED = "NTC.LIVE_NOT_AUTHORIZED"
    # --- RISK: the GLOSSARY 2.12 codes the engine gives (GLOSSARY order) -------------------------
    LIMIT_LEVERAGE = "RISK.LIMIT_LEVERAGE"
    LIMIT_POSITION_NOTIONAL = "RISK.LIMIT_POSITION_NOTIONAL"
    LIMIT_ACCOUNT_EXPOSURE = "RISK.LIMIT_ACCOUNT_EXPOSURE"
    LIMIT_RISK_PER_TRADE = "RISK.LIMIT_RISK_PER_TRADE"
    LIMIT_DAILY_LOSS = "RISK.LIMIT_DAILY_LOSS"
    LIMIT_DRAWDOWN = "RISK.LIMIT_DRAWDOWN"
    LIMIT_OPEN_POSITIONS = "RISK.LIMIT_OPEN_POSITIONS"
    LIMIT_CORRELATION = "RISK.LIMIT_CORRELATION"
    LIMIT_LIQUIDATION_BUFFER = "RISK.LIMIT_LIQUIDATION_BUFFER"
    LIMIT_OPEN_RISK = "RISK.LIMIT_OPEN_RISK"
    LIMIT_STAGE_ALLOCATION = "RISK.LIMIT_STAGE_ALLOCATION"
    INSUFFICIENT_MARGIN = "RISK.INSUFFICIENT_MARGIN"
    POSITION_CONFLICT = "RISK.POSITION_CONFLICT"
    STOP_ALREADY_CROSSED = "RISK.STOP_ALREADY_CROSSED"
    NO_STOP = "RISK.NO_STOP"
    STOP_WRONG_SIDE = "RISK.STOP_WRONG_SIDE"
    STOP_BEYOND_LIQUIDATION = "RISK.STOP_BEYOND_LIQUIDATION"
    REDUCE_ONLY_REQUIRED = "RISK.REDUCE_ONLY_REQUIRED"
    SYMBOL_NOT_ACTIVE = "RISK.SYMBOL_NOT_ACTIVE"
    SIZE_BELOW_MINIMUM = "RISK.SIZE_BELOW_MINIMUM"
    SIZE_CLIPPED = "RISK.SIZE_CLIPPED"
    INV_NO_MARTINGALE = "RISK.INV_NO_MARTINGALE"
    INV_LOSS_CHASING = "RISK.INV_LOSS_CHASING"
    DUPLICATE_INTENT = "RISK.DUPLICATE_INTENT"
    STALE_INTENT = "RISK.STALE_INTENT"
    CALC_FAILURE = "RISK.CALC_FAILURE"
    # --- RISK: the codes Phase 4 adds (plan task R2, in the order of its table) ------------------
    LIMIT_CVAR = "RISK.LIMIT_CVAR"
    LIMIT_STRESS_LOSS = "RISK.LIMIT_STRESS_LOSS"
    LIMIT_FAMILY = "RISK.LIMIT_FAMILY"
    LIMIT_SECTOR = "RISK.LIMIT_SECTOR"
    LIMIT_UNDERLYING = "RISK.LIMIT_UNDERLYING"
    LIMIT_MARGIN_BUDGET = "RISK.LIMIT_MARGIN_BUDGET"
    LIMIT_LOSS_VELOCITY = "RISK.LIMIT_LOSS_VELOCITY"
    LIMIT_CONSECUTIVE_LOSSES = "RISK.LIMIT_CONSECUTIVE_LOSSES"
    STOP_TOO_TIGHT = "RISK.STOP_TOO_TIGHT"
    STATS_UNAVAILABLE = "RISK.STATS_UNAVAILABLE"
    KELLY_NO_EDGE = "RISK.KELLY_NO_EDGE"
    KILL_SWITCH_ACTIVE = "RISK.KILL_SWITCH_ACTIVE"
    DELIVERY_TOO_CLOSE = "RISK.DELIVERY_TOO_CLOSE"
    SESSION_CLOSED = "RISK.SESSION_CLOSED"
    FAMILY_NOT_ALLOWED = "RISK.FAMILY_NOT_ALLOWED"
    ACCOUNT_MODE_UNSUPPORTED = "RISK.ACCOUNT_MODE_UNSUPPORTED"
    STATE_NOT_RESTORED = "RISK.STATE_NOT_RESTORED"
    PRICE_OUT_OF_BAND = "RISK.PRICE_OUT_OF_BAND"
    TAKE_PROFIT_WRONG_SIDE = "RISK.TAKE_PROFIT_WRONG_SIDE"
    # plan amendment 1 (the bot trades every pair: per-pair liquidity limits)
    LIQUIDITY_UNKNOWN = "RISK.LIQUIDITY_UNKNOWN"
    VOLUME_TOO_LOW = "RISK.VOLUME_TOO_LOW"
    SPREAD_TOO_WIDE = "RISK.SPREAD_TOO_WIDE"
    DEPTH_TOO_THIN = "RISK.DEPTH_TOO_THIN"
    LISTING_COOLDOWN = "RISK.LISTING_COOLDOWN"
    # plan amendment 3 (nothing opens or adds to a position without the brains)
    NO_BRAIN_AUTHORITY = "RISK.NO_BRAIN_AUTHORITY"
    # --- MODE and SYS (GLOSSARY 2.12 order) -------------------------------------------------------
    STAGE_NOT_ELIGIBLE = "MODE.STAGE_NOT_ELIGIBLE"
    BOOK_DISABLED = "MODE.BOOK_DISABLED"
    INTERNAL_FAULT = "SYS.INTERNAL_FAULT"
    CONFIG_INVALID = "SYS.CONFIG_INVALID"
    CLASS_VIOLATION = "SYS.CLASS_VIOLATION"
    AUDIT_WRITE_FAILED = "SYS.AUDIT_WRITE_FAILED"
    # --- the multi-venue codes (multi-venue plan task MV1, in the order of the plan) -------------
    UNDERLYING_HELD_ON_OTHER_VENUE = "RISK.UNDERLYING_HELD_ON_OTHER_VENUE"
    VENUE_NOT_ACTIVE = "RISK.VENUE_NOT_ACTIVE"
    VENUE_HALTED = "RISK.VENUE_HALTED"
    VENUE_MISMATCH = "RISK.VENUE_MISMATCH"
    INSTRUMENT_UNMAPPED = "RISK.INSTRUMENT_UNMAPPED"
    ROUTE_NO_ELIGIBLE_VENUE = "RISK.ROUTE_NO_ELIGIBLE_VENUE"
    ROUTE_DISLOCATED = "RISK.ROUTE_DISLOCATED"
    VENUE_STATE_UNKNOWN = "NTC.VENUE_STATE_UNKNOWN"
    # Phase 4 plan amendments 8 and 9, appended without moving earlier catalogue members.
    GUARD_UNAVAILABLE = "NTC.GUARD_UNAVAILABLE"
    GUARD_BLOCKED = "NTC.GUARD_BLOCKED"
    CEILING_HEADROOM = "RISK.CEILING_HEADROOM"
    LIMIT_COIN_COLLATERAL = "RISK.LIMIT_COIN_COLLATERAL"
    # Kraken plan task KR1 (P4 AMENDMENT 10, R10), appended in the order of the plan.
    SETTLEMENT_BASIS_EXTREME = "RISK.SETTLEMENT_BASIS_EXTREME"
    SETTLEMENT_FX_UNKNOWN = "NTC.SETTLEMENT_FX_UNKNOWN"
    SETTLEMENT_BASIS_TWO_LEG = "NTC.SETTLEMENT_BASIS_TWO_LEG"
    INSTRUMENT_DISLOCATED = "RISK.INSTRUMENT_DISLOCATED"
    VENUE_POSITION_CAP = "RISK.VENUE_POSITION_CAP"
    # Phase 5 E1 and AMEND5, append-only after all Phase 4 / Kraken members.
    SYMBOL_LOCKED_MANUAL = "RISK.SYMBOL_LOCKED_MANUAL"
    STOP_LOOSENING_REFUSED = "RISK.STOP_LOOSENING_REFUSED"
    MISSING_PROTECTION = "NTC.MISSING_PROTECTION"
    SYMBOL_FROZEN = "NTC.SYMBOL_FROZEN"
    STOP_LIVE_ACTIVE = "NTC.STOP_LIVE_ACTIVE"
    EMERGENCY_ACTIVE = "NTC.EMERGENCY_ACTIVE"
    EXCESSIVE_SLIPPAGE = "NTC.EXCESSIVE_SLIPPAGE"
    REJECTED_FILTER = "EXCH.REJECTED_FILTER"
    REJECTED_MARGIN = "EXCH.REJECTED_MARGIN"
    REJECTED_REDUCE_ONLY = "EXCH.REJECTED_REDUCE_ONLY"
    REJECTED_OTHER = "EXCH.REJECTED_OTHER"
    RETRYABLE_FAILURE = "EXCH.RETRYABLE_FAILURE"
    RATE_LIMITED = "EXCH.RATE_LIMITED"
    AUTH_OR_CLOCK = "EXCH.AUTH_OR_CLOCK"
    STATE_CONFLICT = "EXCH.STATE_CONFLICT"
    INDETERMINATE = "EXCH.INDETERMINATE"
    SYMBOL_RESTRICTED = "EXCH.SYMBOL_RESTRICTED"
    ACCOUNT_RESTRICTED = "EXCH.ACCOUNT_RESTRICTED"
    WIND_DOWN_REDUCE_ONLY = "MODE.WIND_DOWN_REDUCE_ONLY"
    GATE_REFUSED = "EXCH.GATE_REFUSED"
    GATE_DOWN = "NTC.GATE_DOWN"
    SAFEBOX_KEY_MISSING = "NTC.SAFEBOX_KEY_MISSING"
    GUARD_BACKSTOP = "NTC.GUARD_BACKSTOP"
    RELAY_PATH = "NTC.RELAY_PATH"
    # Phase 10 task OP2 (the FAST hard limits risk.limits.fast.*), append-only.
    FAST_POSITIONS_MAX = "RISK.FAST_POSITIONS_MAX"
    FAST_DAILY_LOSS = "RISK.FAST_DAILY_LOSS"

    @property
    def domain(self) -> CodeDomain:
        """The domain part of the value (``RISK`` of ``RISK.NO_STOP``)."""
        return CodeDomain(self.value.split(".", 1)[0])

    @property
    def message(self) -> str:
        """The fixed sentence of this code; it carries no value, name or number."""
        return _MESSAGES[self]

    @property
    def catalogue_index(self) -> int:
        """The position of this code in the catalogue (0 is the first)."""
        return _INDEX[self]


_INDEX: Final = MappingProxyType({code: index for index, code in enumerate(RiskCode)})

_R: Final = frozenset({CodeKind.R})
_C: Final = frozenset({CodeKind.R, CodeKind.C})
_I: Final = frozenset({CodeKind.I})
_R_OR_I: Final = frozenset({CodeKind.R, CodeKind.I})

_REJECT_OR_CLIP: Final = frozenset(
    {
        RiskCode.LIMIT_LEVERAGE,
        RiskCode.LIMIT_POSITION_NOTIONAL,
        RiskCode.LIMIT_ACCOUNT_EXPOSURE,
        RiskCode.LIMIT_RISK_PER_TRADE,
        RiskCode.LIMIT_CORRELATION,
        RiskCode.LIMIT_OPEN_RISK,
        RiskCode.LIMIT_STAGE_ALLOCATION,
        RiskCode.INSUFFICIENT_MARGIN,
        RiskCode.INV_NO_MARTINGALE,
        RiskCode.INV_LOSS_CHASING,
        RiskCode.LIMIT_CVAR,
        RiskCode.LIMIT_STRESS_LOSS,
        RiskCode.LIMIT_FAMILY,
        RiskCode.LIMIT_SECTOR,
        RiskCode.LIMIT_UNDERLYING,
        RiskCode.LIMIT_MARGIN_BUDGET,
        RiskCode.VOLUME_TOO_LOW,
        RiskCode.DEPTH_TOO_THIN,
        RiskCode.CEILING_HEADROOM,
        RiskCode.LIMIT_COIN_COLLATERAL,
        RiskCode.VENUE_POSITION_CAP,
    }
)
_INFORMATION: Final = frozenset({RiskCode.SIZE_CLIPPED, RiskCode.DUPLICATE_INTENT})

CODE_KINDS: Final = MappingProxyType(
    {
        code: (
            _C
            if code in _REJECT_OR_CLIP
            else _I
            if code in _INFORMATION
            else _R_OR_I
            if code is RiskCode.KELLY_NO_EDGE
            else _R
        )
        for code in RiskCode
    }
)
"""The kinds each code can have in some book, as GLOSSARY 2.12 writes them ("R/C" is {R, C}).
``KELLY_NO_EDGE`` is {R, I}: R in LIVE, I in the other books (``code_kind``)."""


def code_kind(code: RiskCode, *, live: bool) -> frozenset[CodeKind]:
    """The kinds ``code`` can have in a LIVE book (``live``) or in any other book.

    Only ``KELLY_NO_EDGE`` depends on the book (plan task R2): with no proven edge a LIVE intent
    is rejected (the probe size is zero in LIVE), while BACKTEST, SIMULATION and PAPER size it at
    the probe fraction and only report the code, so that learning continues (M52).
    """
    if code is RiskCode.KELLY_NO_EDGE:
        return _R if live else _I
    return CODE_KINDS[code]


def catalogue_order(codes: Iterable[RiskCode]) -> tuple[RiskCode, ...]:
    """``codes`` without repeats, in catalogue order (the order a verdict lists them in).

    Raises:
        TypeError: an item is not a ``RiskCode``.
    """
    chosen: set[RiskCode] = set()
    for code in codes:
        item: object = code
        if not isinstance(item, RiskCode):
            raise TypeError("a reason code must be a RiskCode member")
        chosen.add(code)
    return tuple(code for code in RiskCode if code in chosen)


_MESSAGES: Final = MappingProxyType(
    {
        RiskCode.STALE_MARKET_DATA: "Market data for this symbol is not fresh enough to trade.",
        RiskCode.INVALID_PRICE: "A price of this symbol failed its sanity checks.",
        RiskCode.MISSING_ORDER_BOOK: "The order book of this symbol is not available.",
        RiskCode.ABNORMAL_LATENCY: "The link to the exchange is too slow to trade.",
        RiskCode.EXCHANGE_INCONSISTENT: "The exchange gives answers that do not agree.",
        RiskCode.EXCHANGE_DEGRADED: "The exchange or the account is restricted or degraded.",
        RiskCode.NETWORK_DOWN: "The network to the exchange is down.",
        RiskCode.RECONCILIATION_PENDING: "The account is not reconciled with the exchange yet.",
        RiskCode.RECONCILIATION_FAILED: "The account could not be reconciled with the exchange.",
        RiskCode.UNKNOWN_POSITION_STATE: "The state of a position is not known.",
        RiskCode.SYMBOL_REDUCE_ONLY: "This symbol accepts reducing orders only.",
        RiskCode.CLOCK_SKEW: "The clock offset to the exchange is too large.",
        RiskCode.DB_CORRUPTION: "The database failed its integrity check.",
        RiskCode.AUDIT_UNWRITABLE: "The audit log cannot be written.",
        RiskCode.WITHDRAWAL_PERMISSION_DETECTED: "The exchange key has a withdrawal permission.",
        RiskCode.AI_UNAVAILABLE: "Not enough AI providers are available.",
        RiskCode.MALFORMED_AI_RESPONSE: "The AI response was malformed.",
        RiskCode.LIVE_NOT_AUTHORIZED: "Live trading is not authorized.",
        RiskCode.LIMIT_LEVERAGE: "The leverage limit applies.",
        RiskCode.LIMIT_POSITION_NOTIONAL: "The position notional limit applies.",
        RiskCode.LIMIT_ACCOUNT_EXPOSURE: "The account exposure limit applies.",
        RiskCode.LIMIT_RISK_PER_TRADE: "The risk per trade limit applies.",
        RiskCode.LIMIT_DAILY_LOSS: "The daily loss limit is reached; entries wait for a new day.",
        RiskCode.LIMIT_DRAWDOWN: "The drawdown limit is reached.",
        RiskCode.LIMIT_OPEN_POSITIONS: "The limit on open positions is reached.",
        RiskCode.LIMIT_CORRELATION: "The risk limit of a correlated cluster applies.",
        RiskCode.LIMIT_LIQUIDATION_BUFFER: "The liquidation price would be too close.",
        RiskCode.LIMIT_OPEN_RISK: "The open risk limit applies.",
        RiskCode.LIMIT_STAGE_ALLOCATION: "The capital allocation of the live stage applies.",
        RiskCode.INSUFFICIENT_MARGIN: "The margin pool does not hold enough free margin.",
        RiskCode.POSITION_CONFLICT: (
            "A position or entry already exists on this symbol; use ADD or close it first."
        ),
        RiskCode.STOP_ALREADY_CROSSED: "The mark has already crossed this stop; close instead.",
        RiskCode.NO_STOP: "A stop is mandatory.",
        RiskCode.STOP_WRONG_SIDE: "The stop must lie on the loss side of the mark price.",
        RiskCode.STOP_BEYOND_LIQUIDATION: "The stop must trigger before liquidation.",
        RiskCode.REDUCE_ONLY_REQUIRED: "Only a reducing order is valid here.",
        RiskCode.SYMBOL_NOT_ACTIVE: "This symbol is not trading.",
        RiskCode.SIZE_BELOW_MINIMUM: "The size is below the exchange minimum.",
        RiskCode.SIZE_CLIPPED: "The size was reduced to fit the limits.",
        RiskCode.INV_NO_MARTINGALE: "An invariant forbids this sizing.",
        RiskCode.INV_LOSS_CHASING: "An invariant forbids this sizing.",
        RiskCode.DUPLICATE_INTENT: "This intent exists; its state is returned.",
        RiskCode.STALE_INTENT: "The intent is too old.",
        RiskCode.CALC_FAILURE: "Risk could not be computed; treated as rejected.",
        RiskCode.LIMIT_CVAR: "The portfolio tail loss limit applies.",
        RiskCode.LIMIT_STRESS_LOSS: "The stress loss limit applies.",
        RiskCode.LIMIT_FAMILY: "The risk limit of the contract family applies.",
        RiskCode.LIMIT_SECTOR: "The risk limit of the sector applies.",
        RiskCode.LIMIT_UNDERLYING: "The notional limit of the underlying applies.",
        RiskCode.LIMIT_MARGIN_BUDGET: "The margin budget limit applies.",
        RiskCode.LIMIT_LOSS_VELOCITY: "Losses came too fast; entries are stopped.",
        RiskCode.LIMIT_CONSECUTIVE_LOSSES: "Too many losses in a row; entries are stopped.",
        RiskCode.STOP_TOO_TIGHT: "The stop is too close to the entry for the costs and noise.",
        RiskCode.STATS_UNAVAILABLE: "Volatility or correlation statistics are not available.",
        RiskCode.KELLY_NO_EDGE: "No proven edge yet for this strategy.",
        RiskCode.KILL_SWITCH_ACTIVE: "The kill switch is engaged; entries are stopped.",
        RiskCode.DELIVERY_TOO_CLOSE: "The contract delivers too soon.",
        RiskCode.SESSION_CLOSED: "The market of the underlying is closed or closes soon.",
        RiskCode.FAMILY_NOT_ALLOWED: "This contract family is not allowed.",
        RiskCode.ACCOUNT_MODE_UNSUPPORTED: "The account mode is not supported.",
        RiskCode.STATE_NOT_RESTORED: "The risk state is not restored yet.",
        RiskCode.PRICE_OUT_OF_BAND: "The order price lies outside the allowed band.",
        RiskCode.TAKE_PROFIT_WRONG_SIDE: "A take-profit must lie on the profit side.",
        RiskCode.LIQUIDITY_UNKNOWN: "The liquidity of this symbol is not known.",
        RiskCode.VOLUME_TOO_LOW: "The traded volume of this symbol is too low for this size.",
        RiskCode.SPREAD_TOO_WIDE: "The spread of this symbol is too wide.",
        RiskCode.DEPTH_TOO_THIN: "The visible book depth is too thin for this size.",
        RiskCode.LISTING_COOLDOWN: "This symbol was listed too recently.",
        RiskCode.NO_BRAIN_AUTHORITY: "No valid decision of the brains covers this entry.",
        RiskCode.STAGE_NOT_ELIGIBLE: "The strategy is not eligible for this book.",
        RiskCode.BOOK_DISABLED: "This book is disabled.",
        RiskCode.INTERNAL_FAULT: "An internal fault occurred.",
        RiskCode.CONFIG_INVALID: "The configuration is invalid.",
        RiskCode.CLASS_VIOLATION: "This setting cannot be changed by this actor.",
        RiskCode.AUDIT_WRITE_FAILED: "The audit record could not be written; nothing was done.",
        RiskCode.UNDERLYING_HELD_ON_OTHER_VENUE: (
            "This coin is already held or working on another exchange; one bet per coin."
        ),
        RiskCode.VENUE_NOT_ACTIVE: "This exchange is not active for new entries.",
        RiskCode.VENUE_HALTED: "This exchange is halted and waits for the user.",
        RiskCode.VENUE_MISMATCH: "This trade belongs to another exchange or listing segment.",
        RiskCode.INSTRUMENT_UNMAPPED: "This instrument has no confirmed coin mapping.",
        RiskCode.ROUTE_NO_ELIGIBLE_VENUE: "No exchange is eligible for this entry.",
        RiskCode.ROUTE_DISLOCATED: "The price on this exchange is too far from the signal price.",
        RiskCode.VENUE_STATE_UNKNOWN: "The state of this exchange account is not known.",
        RiskCode.GUARD_UNAVAILABLE: "The guard snapshot is unavailable or too old.",
        RiskCode.GUARD_BLOCKED: "The guard blocks new entries.",
        RiskCode.CEILING_HEADROOM: "The guard headroom limit applies.",
        RiskCode.LIMIT_COIN_COLLATERAL: "The separate coin collateral allowance applies.",
        RiskCode.SETTLEMENT_BASIS_EXTREME: (
            "The USD and USDT prices are too far apart for a new entry on this exchange."
        ),
        RiskCode.SETTLEMENT_FX_UNKNOWN: "The USDT price in USD is not fresh; such entries wait.",
        RiskCode.SETTLEMENT_BASIS_TWO_LEG: (
            "The USD and USDT prices are too far apart for a new mixed two-leg plan."
        ),
        RiskCode.INSTRUMENT_DISLOCATED: "The exchange reports this instrument as dislocated.",
        RiskCode.VENUE_POSITION_CAP: "The position or open interest cap of the exchange applies.",
        RiskCode.SYMBOL_LOCKED_MANUAL: "The symbol is locked by a human.",
        RiskCode.STOP_LOOSENING_REFUSED: "Loosening protection is refused.",
        RiskCode.MISSING_PROTECTION: "The position has no verified protection.",
        RiskCode.SYMBOL_FROZEN: "The symbol is frozen for reconciliation.",
        RiskCode.STOP_LIVE_ACTIVE: "The stop-live state blocks new entries.",
        RiskCode.EMERGENCY_ACTIVE: "Emergency mode blocks new entries.",
        RiskCode.EXCESSIVE_SLIPPAGE: "The slippage limit was exceeded.",
        RiskCode.REJECTED_FILTER: "The exchange refused a request parameter or filter.",
        RiskCode.REJECTED_MARGIN: "The exchange refused the available margin.",
        RiskCode.REJECTED_REDUCE_ONLY: "The exchange refused the reduce-only request.",
        RiskCode.REJECTED_OTHER: "The exchange definitively refused the request.",
        RiskCode.RETRYABLE_FAILURE: "The exchange reported that the request failed.",
        RiskCode.RATE_LIMITED: "The exchange rate limit applies.",
        RiskCode.AUTH_OR_CLOCK: "The exchange refused authentication or request time.",
        RiskCode.STATE_CONFLICT: "The exchange state must be reconciled.",
        RiskCode.INDETERMINATE: "Whether the request took effect is unknown.",
        RiskCode.SYMBOL_RESTRICTED: "The exchange restricts this symbol.",
        RiskCode.ACCOUNT_RESTRICTED: "The exchange restricts this account.",
        RiskCode.WIND_DOWN_REDUCE_ONLY: "Wind-down permits reductions only.",
        RiskCode.GATE_REFUSED: "The guard refused the request before sending.",
        RiskCode.GATE_DOWN: "The signing gate is unavailable.",
        RiskCode.SAFEBOX_KEY_MISSING: "The safe box has no active key for this exchange.",
        RiskCode.GUARD_BACKSTOP: "The guard supplied a verified backstop.",
        RiskCode.RELAY_PATH: "An execution relay path is reported.",
        RiskCode.FAST_POSITIONS_MAX: "The limit on open fast trades is reached.",
        RiskCode.FAST_DAILY_LOSS: (
            "The daily loss limit of the fast path is reached; fast entries wait for a new day."
        ),
    }
)
