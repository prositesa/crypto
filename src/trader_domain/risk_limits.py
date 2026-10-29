"""The user-owned hard limits of the risk engine and its method constants (L0).

Owner document: master-prompt M§10, M§25 and M§38 (hard limits are configurable by the user, the
    Risk Engine is authoritative, the AI cannot change them), M§77 (what the LIVE TRADING
    CONFIRMATION shows); RULES-PRECEDENCE, void row 1 and resolved item 2; GLOSSARY.md 2.14 (the
    rows ``risk.limits.*`` and ``risk.inv.*``); the Phase 4 plan of 2026-10-15 (section 5, tasks R1
    and R2, decisions D-15, D-21 and D-23).
Filled in: Phase 4 (AR-P-04): task R1 added ``DrawdownAction``, the value type of the key
    ``risk.limits.drawdown_breach_action``; task R2 added the limit set, its hash, the direction
    table of ``tighter_or_equal``, the M§77 summary and the method constants (``RiskMethod``).
    The fix of the chunk A review (2026-10-18, findings F1 and F2) moved the ordering rules 1 to 9
    of task R1 here (``HARD_LIMIT_ORDERINGS``, ``limit_contradictions``), so every set obeys them,
    and gave the canonical object of a set its ``object_hash``. Multi-venue task MV14a
    (.cache/mv-design/PLAN.md, task MV14: "tighter_or_equal direction rows for each") added the
    direction rows of the aggregate layer's keys (``AGGREGATE_DIRECTIONS``,
    ``aggregate_looser_keys``) with ``LockScope``, the value type of ``exec.manual.lock_scope``.
    Kraken task KR1 (.cache/kr-design/PLAN.md: "tighter_or_equal direction rows (P4 R2 law)")
    added the direction rows of its two settlement limits and of the venue fee cap
    (``SETTLEMENT_DIRECTIONS``, ``venue_fee_cap_key``, ``settlement_looser_keys``).

The aggregate layer's keys (task MV14) are NOT part of the limit set: ``risk.limits.agg.*``,
``exec.manual.lock_scope`` and ``venue.<venue>.trading_enabled`` are read by
``trader_domain.risk_aggregate.AggregatePolicy``. A field added to ``RiskLimitSet`` would change the
``content_hash`` of every set, and with it every recorded verdict and policy hash, while the plan
keeps the P4 goldens byte-identical with Binance alone. So ``from_values`` accepts the
``AGGREGATE_LIMIT_KEYS`` among its values and leaves them alone (any other unknown
``risk.limits.*`` key is still refused), and ``aggregate_looser_keys`` applies the P4 R2 law
(tighter or equal) to the aggregate keys beside ``looser_keys``. The two settlement limits of the
Kraken task KR1 (``risk.limits.settlement.*``, read by ``settlement.SettlementLimits``) are held
outside the set in the same way, with ``settlement_looser_keys`` for the same law.

The FAST hard limits ``risk.limits.fast.*`` (Phase 10 task OP2 item 2; brain plan AMENDMENT 4: risk
per fast trade at most half the normal risk, at most two open fast trades, a daily fast-path loss
cap; K25 makes them the user's hard limits, class H, AI reach NEVER, HUMAN rows only) are held
OUTSIDE the set, as ``FastLimits``, for the reason above and as the settlement limits are: a field
of ``RiskLimitSet`` would change every set's ``content_hash`` and the paper configuration's exact
model copy. ``from_values`` accepts the ``FAST_LIMIT_KEYS`` among its values and leaves them alone;
``FastLimits.from_values`` reads them; ``fast_limit_contradictions`` applies their two orderings
against a set (rules 11 and 12: at most ``max_open_positions`` fast trades, a fast daily cap at
most ``daily_loss_fraction``) and ``fast_looser_keys`` the P4 R2 law (smaller is tighter for all
three). The engine reads them through its policy (``EvaluationPolicy.fast_limits``, hashed into
the verdict's ``policy_hash``), and a FAST entry is refused while they are unknown. RECONCILED,
NEVER DUPLICATED: ``risk.limits.fast.daily_loss_fraction`` is the R1 key of his ceiling
``CeilingKey.FAST_DAILY_LOSS`` (P4 AMENDMENT 8 M1, which names it), so the engine caps the fast
day with min(this key, the working ``fast`` limit, his ceiling), as it caps the normal day with
min(``daily_loss_fraction``, the working daily limit); and the aggregate layer's ``FastBudget``
(multi-venue MV14) counts the same two limits across venues and is never looser than them.

The keys and their defaults are defined once, in the configuration registry (``trader.config.keys``,
GL 4.1); the registry checks each value's type and range and the orderings between them
(``trader.config.consistency``). This module holds NO default: ``RiskLimitSet.from_values`` takes
every ``risk.limits.*`` value from the composition root and refuses a missing or an unknown key.
Its field names are the key names without ``risk.limits.``; the per-family keys
``risk.limits.family.<family>.<limit>`` become one ``FamilyLimits`` per family. The ranges are
checked again here (a set that never went through the registry cannot hold a NaN, a negative
fraction or an unknown family), and so are the ordering rules 1 to 9 between the hard limits: they
are defined once, here, and the registry applies the same definition (trader_lab and PaperBroker
import only trader_domain, AR-R-01, and Phase 5 restores sets from records, so a contradictory set
must not exist even where the registry never ran). Rule 10 reads keys of other namespaces and
stays in the registry.

Every number of the shipped set is labelled ``LIMIT_LABEL`` and valid for BACKTEST, SIMULATION and
PAPER only: real money uses a set only after the user's M§77 confirmation binds its hash (D-15).
``content_hash`` names the numbers alone (not the status), so a confirmed set and a later set with
the same numbers have the same hash. No I/O, no clock.

Values are exact upper-case names; nothing is parsed case-insensitively.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    model_validator,
)

from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST
from trader_domain.risk_records import (
    LIMIT_SET_OBJECT_HASH,
    JsonObject,
    RecordIntegrityError,
    RecordKind,
    RiskLimitSetRecord,
    exact_decimal,
    limit_set_object_hash,
    limit_values_hash,
    plain_object,
)
from trader_domain.settlement import (
    MAX_BASIS_KEY,
    SETTLEMENT_LIMIT_KEYS,
    SETTLEMENT_METHOD_KEYS,
    TWO_LEG_MAX_BASIS_KEY,
)
from trader_domain.venues import VenueId


class DrawdownAction(StrEnum):
    """What the kill switch does when the drawdown limit is reached (Phase 4 plan, task R8).

    Every trip cancels the working entries and blocks every risk-increasing intent; FLATTEN also
    closes the open positions. FLATTEN is the stricter member (survival first, the recommended
    default the user took on 2026-10-15); the user may choose BLOCK_ONLY.
    """

    FLATTEN = "FLATTEN"
    BLOCK_ONLY = "BLOCK_ONLY"


class LockScope(StrEnum):
    """Which instruments a manual trade of the user locks for the bot (multi-venue plan Q11 and
    task MV14; the value type of the key ``exec.manual.lock_scope``).

    SYMBOL: his manual position or order locks its own instrument (segment and symbol), the Phase 5
    symbol lock. UNDERLYING: it locks every instrument of its coin on every venue ("a coin he trades
    by hand is locked for the bot on EVERY exchange", Q11). UNDERLYING is the stricter member and
    the plan's default.
    """

    SYMBOL = "SYMBOL"
    UNDERLYING = "UNDERLYING"


LIMIT_LABEL: Final = "proposed default, not financial advice, to be calibrated"
"""The label of every shipped hard-limit number (plan section 5); valid for SIMULATION and PAPER
only until the user confirms a set under M§77."""
LIMIT_PREFIX: Final = "risk.limits."
FAMILY_PREFIX: Final = "risk.limits.family."
METHOD_PREFIX: Final = "risk.inv."
LIMIT_SET_VERSION: Final = 1
"""The ``v`` member of the hashed object of a limit set."""
EXPOSURE_MAX: Final = Decimal(MAX_LEVERAGE_REQUEST)
"""An exposure fraction lies in (0, 125] (plan task R1)."""
KELLY_FRACTION_MAX: Final = Decimal("0.5")
"""The Kelly fraction lies in (0, 0.5]: full Kelly is forbidden (plan task R1)."""
LIMIT_FAMILIES: Final = tuple(family for family in ContractFamily if family.is_known)
"""The five families a limit can name, in ``ContractFamily`` order (never UNKNOWN)."""
FAMILY_LIMIT_NAMES: Final = ("max_risk_fraction", "max_leverage", "max_spread_bps")
"""The limits every family has: ``risk.limits.family.<family>.<name>``."""
_LAMBDA_CONTEXT: Final = Context(prec=34, rounding=ROUND_HALF_EVEN)
"""Engineering bound, no document id: 34 digits (decimal128) for the EWMA factor, far beyond the
53 bits of the float it is stored as."""
_HALF: Final = Decimal("0.5")


class LimitSetStatus(StrEnum):
    """Where a limit set comes from (plan task R2).

    REGISTRY_DEFAULT: the proposed defaults; USER_SET: the user changed at least the status by a
    HUMAN row or a limits file; LIVE_CONFIRMED: the set whose hash the user's M§77 confirmation
    binds (Phase 5 records the confirmation; nothing in Phase 4 makes one).
    """

    REGISTRY_DEFAULT = "REGISTRY_DEFAULT"
    USER_SET = "USER_SET"
    LIVE_CONFIRMED = "LIVE_CONFIRMED"


class LimitDirection(StrEnum):
    """Which way a key is tighter (plan task R2, ``tighter_or_equal``)."""

    LOWER_IS_TIGHTER = "LOWER_IS_TIGHTER"
    """Caps, counts, trip thresholds and size factors: a smaller value allows less."""
    HIGHER_IS_TIGHTER = "HIGHER_IS_TIGHTER"
    """Minimum distances, minimum volume, cutoffs, cooldowns and look-back windows."""
    SUBSET_IS_TIGHTER = "SUBSET_IS_TIGHTER"
    """The allowed lists: fewer members allow less."""
    FALSE_IS_TIGHTER = "FALSE_IS_TIGHTER"
    """A permission flag: false allows less."""
    FLATTEN_IS_TIGHTER = "FLATTEN_IS_TIGHTER"
    """The drawdown action: FLATTEN does more than BLOCK_ONLY."""
    TRUE_IS_TIGHTER = "TRUE_IS_TIGHTER"
    """A protection flag: true refuses more (the one-bet rule of the aggregate layer, MV14)."""
    UNDERLYING_IS_TIGHTER = "UNDERLYING_IS_TIGHTER"
    """The manual lock scope: UNDERLYING locks more than SYMBOL (MV14)."""


# ---------------------------------------------------------------------------------------------
# Value types (the technical ranges of plan task R1; the user owns the values)
# ---------------------------------------------------------------------------------------------


def _within(low: Decimal, high: Decimal | None) -> AfterValidator:
    """A check that a value lies in (``low``, ``high``], or above ``low`` when ``high`` is None."""

    def check(value: Decimal) -> Decimal:
        if value <= low or (high is not None and value > high):
            raise ValueError("the value lies outside the technical range of the key")
        return value

    return AfterValidator(check)


_FINITE = Field(allow_inf_nan=False)
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
Share = Annotated[Decimal, BeforeValidator(exact_decimal), _within(_ZERO, _ONE), _FINITE]
"""A share of equity or of a market quantity, a probability or a factor: (0, 1]."""
ExposureShare = Annotated[
    Decimal, BeforeValidator(exact_decimal), _within(_ZERO, EXPOSURE_MAX), _FINITE
]
"""A notional as a fraction of equity: (0, 125]."""
CoinCollateralShare = Annotated[
    Decimal, BeforeValidator(exact_decimal), _within(_ZERO, Decimal(10)), _FINITE
]
"""The separate per-coin COIN-M collateral allowance: (0, 10] (plan amendment 9)."""
KellyShare = Annotated[
    Decimal, BeforeValidator(exact_decimal), _within(_ZERO, KELLY_FRACTION_MAX), _FINITE
]
"""The Kelly fraction: (0, 0.5]."""
PositiveDecimal = Annotated[Decimal, BeforeValidator(exact_decimal), _within(_ZERO, None), _FINITE]
"""A multiple, an amount or a spread in basis points: above zero."""
BufferRatio = Annotated[Decimal, BeforeValidator(exact_decimal), _within(_ONE, None), _FINITE]
"""The liquidation buffer ratio: above 1 (the liquidation lies beyond the stop)."""
LeverageCap = Annotated[StrictInt, Field(ge=1, le=MAX_LEVERAGE_REQUEST)]
"""A leverage cap: an integer from 1 to 125."""
Count = Annotated[StrictInt, Field(ge=1)]
"""A count or a duration: an integer of at least 1."""


def _subset[E: StrEnum](allowed: tuple[E, ...]) -> AfterValidator:
    def check(value: tuple[E, ...]) -> tuple[E, ...]:
        if not value or len(set(value)) != len(value) or not set(value) <= set(allowed):
            raise ValueError("a non-empty list of distinct allowed members")
        return tuple(member for member in allowed if member in value)

    return AfterValidator(check)


FamilyList = Annotated[tuple[ContractFamily, ...], _subset(LIMIT_FAMILIES)]
"""A non-empty subset of the five families, stored in ``ContractFamily`` order."""
MarginTypeList = Annotated[
    tuple[MarginType, ...], _subset((MarginType.ISOLATED, MarginType.CROSSED))
]
"""A non-empty subset of ISOLATED and CROSSED, stored in that order."""


class _Limits(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class FamilyLimits(_Limits):
    """The limits of one contract family (``risk.limits.family.<family>.*``)."""

    family: ContractFamily
    max_risk_fraction: Share
    max_leverage: LeverageCap
    max_spread_bps: PositiveDecimal

    @model_validator(mode="after")
    def _known_family(self) -> Self:
        if not self.family.is_known:
            raise ValueError("UNKNOWN is not a family a limit can name")
        return self


def family_key(family: ContractFamily, limit: str) -> str:
    """``risk.limits.family.<family>.<limit>``, the family in lower case (``tradifi_perpetual``)."""
    return f"{FAMILY_PREFIX}{family.value.lower()}.{limit}"


# ---------------------------------------------------------------------------------------------
# The limit set
# ---------------------------------------------------------------------------------------------


class LiveSummary(_Limits):
    """What the M§77 LIVE TRADING CONFIRMATION shows of a limit set (plan task R2).

    Risk per trade, the maximum exposure (the gross cap), the leverage cap and the daily loss
    limit, with the set's hash, status and label. The exchange, the account, the balance and the
    withdrawal permission come from the exchange status (the Phase 2 preflight), not from here.
    """

    risk_per_trade_fraction: Decimal
    max_exposure_fraction: Decimal
    leverage_cap: int
    daily_loss_fraction: Decimal
    limit_set_hash: str
    status: LimitSetStatus
    label: str


class RiskLimitSet(_Limits):
    """The user-owned hard limits: one value per ``risk.limits.*`` key, no default (plan R2).

    Build it with ``from_values`` (key -> value from the registry) or ``from_record``.
    """

    status: LimitSetStatus
    # per trade
    max_risk_per_trade_fraction: Share
    initial_risk_fraction: Share
    probe_risk_fraction: Share
    kelly_fraction: KellyShare
    vol_multiplier_floor: Share
    # exposure
    max_position_notional_fraction: ExposureShare
    max_underlying_notional_fraction: ExposureShare
    max_gross_exposure_fraction: ExposureShare
    max_net_exposure_fraction: ExposureShare
    max_coin_collateral_fraction: CoinCollateralShare
    max_open_risk_fraction: Share
    max_cluster_risk_fraction: Share
    max_sector_risk_fraction: Share
    allowed_families: FamilyList
    max_open_positions: Count
    max_portfolio_cvar_fraction: Share
    max_stress_loss_fraction: Share
    max_position_stress_fraction: Share
    max_margin_fraction: Share
    families: tuple[FamilyLimits, ...]
    # leverage and liquidation
    max_leverage: LeverageCap
    min_liq_buffer_ratio: BufferRatio
    min_liq_sigma_multiple: PositiveDecimal
    min_liq_distance_fraction: Share
    allowed_margin_types: MarginTypeList
    # loss limits and the kill switch
    daily_loss_fraction: Share
    max_drawdown_fraction: Share
    drawdown_breach_action: DrawdownAction
    loss_velocity_fraction: Share
    loss_velocity_window_s: Count
    max_consecutive_losses: Count
    data_outage_trip_s: Count
    data_outage_trip_episodes: Count
    ai_invalid_trip_count: Count
    ai_malformed_trip_count: Count
    engine_fault_trip_count: Count
    # families and time
    min_time_to_delivery_s: Count
    tradfi_closed_session_entries: StrictBool
    tradfi_pre_close_cutoff_s: Count
    controlled_live_capital_fraction: Share
    # liquidity (plan amendment 1)
    min_quote_volume_24h: PositiveDecimal
    max_notional_share_of_volume_24h: Share
    max_notional_share_of_depth: Share
    new_listing_cooldown_hours: Count

    @model_validator(mode="after")
    def _one_entry_per_family(self) -> Self:
        if tuple(entry.family for entry in self.families) != LIMIT_FAMILIES:
            raise ValueError("families holds one entry per family, in ContractFamily order")
        return self

    @model_validator(mode="after")
    def _no_contradiction(self) -> Self:
        """Rules 1 to 9 of task R1 hold in every set, however it was built (``from_values``,
        ``from_record`` or ``model_validate``): a contradictory set never exists (finding F1 of
        the chunk A review; plan H1, "a contradictory limits file")."""
        found = limit_contradictions(self.to_values())
        if found:
            raise ValueError("; ".join(item.message for item in found))
        return self

    @classmethod
    def from_values(cls, values: Mapping[str, object], *, status: LimitSetStatus) -> Self:
        """Build the set from registry values (key name -> value); other namespaces are ignored,
        and so are the ``AGGREGATE_LIMIT_KEYS`` (the aggregate layer reads them, MV14), the
        ``SETTLEMENT_LIMIT_KEYS`` (``settlement.SettlementLimits`` reads them, Kraken task KR1)
        and the ``FAST_LIMIT_KEYS`` (``FastLimits`` reads them, Phase 10 task OP2).

        Raises:
            ValueError: a ``risk.limits.*`` key is missing or unknown, or a value is out of range
                (the message names the keys). Nothing is defaulted.
        """
        missing = [key for key in LIMIT_KEYS if key not in values]
        unknown = sorted(
            key for key in values if key.startswith(LIMIT_PREFIX) and key not in _KNOWN_KEYS
        )
        if missing or unknown:
            raise ValueError(
                "hard limits missing: " + ", ".join(missing) + "; unknown: " + ", ".join(unknown)
            )
        scalars = {name: values[LIMIT_PREFIX + name] for name in SCALAR_LIMIT_FIELDS}
        families = [
            {
                "family": family,
                **{name: values[family_key(family, name)] for name in FAMILY_LIMIT_NAMES},
            }
            for family in LIMIT_FAMILIES
        ]
        return cls.model_validate({**scalars, "families": families, "status": status})

    def family_limits(self, family: ContractFamily) -> FamilyLimits:
        """The limits of ``family``.

        Raises:
            ValueError: ``family`` is UNKNOWN.
        """
        for entry in self.families:
            if entry.family is family:
                return entry
        raise ValueError("UNKNOWN is not a family a limit can name")

    def to_values(self) -> dict[str, object]:
        """Every value under its key name (the inverse of ``from_values``)."""
        values: dict[str, object] = {
            LIMIT_PREFIX + name: getattr(self, name) for name in SCALAR_LIMIT_FIELDS
        }
        for entry in self.families:
            values.update(
                {
                    family_key(entry.family, name): getattr(entry, name)
                    for name in FAMILY_LIMIT_NAMES
                }
            )
        return values

    @property
    def content_hash(self) -> str:
        """The SHA-256 of the canonical ``{v, limits}``: the numbers alone, never the status."""
        return limit_values_hash(LIMIT_SET_VERSION, self.to_values())

    def to_record(self) -> JsonObject:
        """The canonical object of the set: version, status, label, hash, every value, and the
        ``object_hash`` of all of them (the status and the label included)."""
        body = plain_object(
            {
                "v": LIMIT_SET_VERSION,
                "status": self.status,
                "label": LIMIT_LABEL,
                "limit_set_hash": self.content_hash,
                "limits": self.to_values(),
            }
        )
        return {**body, LIMIT_SET_OBJECT_HASH: limit_set_object_hash(body)}

    @classmethod
    def from_record(cls, record: Mapping[str, object]) -> Self:
        """Read a set back from ``to_record`` and check both its hashes.

        The ``object_hash`` binds the status and the label to the numbers, so a status edited in
        a stored object is refused (finding F2 of the chunk A review). That is integrity, not
        authority: anyone can recompute it, and a status never opens LIVE by itself (plan D-15:
        LIVE needs a LiveAuthorization that binds the hash of a LIVE_CONFIRMED set).

        Raises:
            ValueError: the object is not a limit set of this version (a missing or unknown
                member, another label), or its values break a range or an ordering rule.
            RecordIntegrityError: the values do not give the recorded ``limit_set_hash``, or the
                members do not give the recorded ``object_hash``.
        """
        limits = record.get("limits")
        status = record.get("status")
        if (
            record.get("v") != LIMIT_SET_VERSION
            or set(record) != _RECORD_MEMBERS
            or not isinstance(limits, Mapping)
            or record.get("label") != LIMIT_LABEL
        ):
            raise ValueError("not a limit set record of this version")
        built = cls.from_values(limits, status=LimitSetStatus(str(status)))
        if built.content_hash != record.get("limit_set_hash"):
            raise RecordIntegrityError("the limit values do not give the recorded hash")
        if limit_set_object_hash(record) != record.get(LIMIT_SET_OBJECT_HASH):
            raise RecordIntegrityError("the limit set object does not give its object hash")
        return built

    def live_summary(self) -> LiveSummary:
        """The M§77 block of this set (risk per trade, maximum exposure, leverage, daily loss)."""
        return LiveSummary(
            risk_per_trade_fraction=self.max_risk_per_trade_fraction,
            max_exposure_fraction=self.max_gross_exposure_fraction,
            leverage_cap=self.max_leverage,
            daily_loss_fraction=self.daily_loss_fraction,
            limit_set_hash=self.content_hash,
            status=self.status,
            label=LIMIT_LABEL,
        )


SCALAR_LIMIT_FIELDS: Final = tuple(
    name for name in RiskLimitSet.model_fields if name not in {"status", "families"}
)
"""The fields of ``RiskLimitSet`` that are one key each (``risk.limits.<field>``)."""
LIMIT_KEYS: Final = (
    *(LIMIT_PREFIX + name for name in SCALAR_LIMIT_FIELDS),
    *(family_key(family, name) for family in LIMIT_FAMILIES for name in FAMILY_LIMIT_NAMES),
)
"""Every ``risk.limits.*`` key a set holds, scalars first, then the families."""

# The keys of the aggregate layer across venues (multi-venue task MV14). Their values are read by
# ``risk_aggregate.AggregatePolicy.from_values``; their direction rows are below.
ONE_VENUE_PER_UNDERLYING_KEY: Final = "risk.limits.agg.one_venue_per_underlying"
"""One bet per coin across the venues (plan conflict C8, question Q10): a hard limit of the user."""
MANUAL_LOCK_SCOPE_KEY: Final = "exec.manual.lock_scope"
"""What a manual trade of the user locks for the bot (``LockScope``, question Q11)."""
VENUE_SWITCH_PREFIX: Final = "venue."
VENUE_SWITCH_SUFFIX: Final = ".trading_enabled"


def venue_switch_key(venue: VenueId) -> str:
    """``venue.<venue>.trading_enabled``, the venue in lower case: the user's switch of that venue
    (the portal's TRADING switch, multi-venue plan 4.4 and task MV14). One key per ``VenueId``
    member, so a venue appended to ``VenueId`` has its switch without another table.

    Raises:
        TypeError: ``venue`` is not a ``VenueId``.
    """
    if not isinstance(venue, VenueId):
        raise TypeError("a venue switch names a VenueId")
    return f"{VENUE_SWITCH_PREFIX}{venue.value.lower()}{VENUE_SWITCH_SUFFIX}"


AGGREGATE_LIMIT_KEYS: Final = (ONE_VENUE_PER_UNDERLYING_KEY,)
"""The ``risk.limits.*`` keys held outside the limit set, by the aggregate layer (module
docstring): ``from_values`` accepts them among its values and does not read them."""
AGGREGATE_KEYS: Final = (
    ONE_VENUE_PER_UNDERLYING_KEY,
    MANUAL_LOCK_SCOPE_KEY,
    *(venue_switch_key(venue) for venue in VenueId),
)
"""Every key of the aggregate layer, in this order: the one-bet rule, the lock scope, then the
switch of each venue in ``VenueId`` order."""
FEE_CAP_SUFFIX: Final = ".fee_max_taker_bps"
FEE_CAP_VENUES: Final = (VenueId.KRAKEN,)
"""The venues with a taker-fee cap key (Kraken plan KC26: a measured taker fee above it blocks the
venue; the loader holds it at or below the guard's fee ceiling)."""


def venue_fee_cap_key(venue: VenueId) -> str:
    """``venue.<venue>.fee_max_taker_bps``, the venue in lower case: the user's cap on the venue's
    taker fee in basis points (Kraken plan task KR1).

    Raises:
        TypeError: ``venue`` is not a ``VenueId``.
        ValueError: ``venue`` has no fee cap (``FEE_CAP_VENUES``).
    """
    if not isinstance(venue, VenueId):
        raise TypeError("a fee cap names a VenueId")
    if venue not in FEE_CAP_VENUES:
        raise ValueError(f"{venue.value} has no taker-fee cap key")
    return f"{VENUE_SWITCH_PREFIX}{venue.value.lower()}{FEE_CAP_SUFFIX}"


SETTLEMENT_DIRECTION_KEYS: Final = (
    *SETTLEMENT_LIMIT_KEYS,
    *(venue_fee_cap_key(venue) for venue in FEE_CAP_VENUES),
)
"""The keys of the Kraken task KR1 that have a tighter direction: the two settlement limits, then
the fee cap of each venue that has one."""
FAST_PREFIX: Final = "risk.limits.fast."
FAST_RISK_FRACTION_KEY: Final = FAST_PREFIX + "risk_fraction_of_normal"
FAST_MAX_OPEN_POSITIONS_KEY: Final = FAST_PREFIX + "max_open_positions"
FAST_DAILY_LOSS_KEY: Final = FAST_PREFIX + "daily_loss_fraction"
FAST_LIMIT_KEYS: Final = (FAST_RISK_FRACTION_KEY, FAST_MAX_OPEN_POSITIONS_KEY, FAST_DAILY_LOSS_KEY)
"""The FAST hard limits (Phase 10 task OP2 item 2), held outside the set (module docstring)."""
FAST_MAX_OPEN_POSITIONS_MAX: Final = 6
"""The technical range of ``risk.limits.fast.max_open_positions`` is 0..6 (OP2 item 2; 0 closes
the fast path); its ordering keeps it at most ``risk.limits.max_open_positions`` too."""
_KNOWN_KEYS: Final = frozenset(
    (*LIMIT_KEYS, *AGGREGATE_LIMIT_KEYS, *SETTLEMENT_LIMIT_KEYS, *FAST_LIMIT_KEYS)
)
_RECORD_MEMBERS: Final = frozenset(
    {"v", "status", "label", "limit_set_hash", "limits", LIMIT_SET_OBJECT_HASH}
)


# ---------------------------------------------------------------------------------------------
# The ordering rules between the hard limits (plan task R1, rules 1 to 9)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LimitOrdering:
    """One ordering rule between two keys: ``smaller`` must not exceed ``larger``.

    ``rule`` is the number of the rule in task R1 of the Phase 4 plan (1 to 10); a chain such as
    "probe <= initial <= max_risk_per_trade" is two orderings of the same rule.
    """

    rule: int
    smaller: str
    larger: str


@dataclass(frozen=True, slots=True)
class LimitContradiction:
    """A broken rule: the key that breaks it and a message that names the keys, never a value."""

    rule: int
    key: str
    message: str


_PER_TRADE: Final = LIMIT_PREFIX + "max_risk_per_trade_fraction"
_GROSS: Final = LIMIT_PREFIX + "max_gross_exposure_fraction"
_LEVERAGE: Final = LIMIT_PREFIX + "max_leverage"
_MARGIN: Final = LIMIT_PREFIX + "max_margin_fraction"
_STRESS: Final = LIMIT_PREFIX + "max_position_stress_fraction"
HARD_LIMIT_ORDERINGS: Final[tuple[LimitOrdering, ...]] = (
    LimitOrdering(1, LIMIT_PREFIX + "probe_risk_fraction", LIMIT_PREFIX + "initial_risk_fraction"),
    LimitOrdering(1, LIMIT_PREFIX + "initial_risk_fraction", _PER_TRADE),
    LimitOrdering(2, _PER_TRADE, LIMIT_PREFIX + "max_cluster_risk_fraction"),
    LimitOrdering(
        2, LIMIT_PREFIX + "max_cluster_risk_fraction", LIMIT_PREFIX + "max_open_risk_fraction"
    ),
    LimitOrdering(3, _PER_TRADE, LIMIT_PREFIX + "daily_loss_fraction"),
    LimitOrdering(3, LIMIT_PREFIX + "daily_loss_fraction", LIMIT_PREFIX + "max_drawdown_fraction"),
    *(LimitOrdering(4, _PER_TRADE, family_key(f, "max_risk_fraction")) for f in LIMIT_FAMILIES),
    LimitOrdering(5, _PER_TRADE, _STRESS),
    LimitOrdering(5, _STRESS, LIMIT_PREFIX + "max_stress_loss_fraction"),
    LimitOrdering(6, _PER_TRADE, LIMIT_PREFIX + "max_portfolio_cvar_fraction"),
    LimitOrdering(7, LIMIT_PREFIX + "max_position_notional_fraction", _GROSS),
    LimitOrdering(7, LIMIT_PREFIX + "max_net_exposure_fraction", _GROSS),
    *(LimitOrdering(9, family_key(f, "max_leverage"), _LEVERAGE) for f in LIMIT_FAMILIES),
)
"""Rules 1 to 7 and 9 of task R1, over ``risk.limits.*`` keys only: the one definition that the
limit set and the configuration registry (``trader.config.consistency``) both apply. Rule 8 is a
product (``limit_contradictions``); rule 10 reads keys of other namespaces and stays in the
registry."""
MARGIN_RULE: Final = 8


def _exact(value: object) -> Fraction | None:
    """A number as an exact fraction: an int (never a bool) or a finite Decimal, else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, Decimal) and value.is_finite():
        return Fraction(value)
    return None


def ordering_contradictions(
    values: Mapping[str, object], orderings: tuple[LimitOrdering, ...]
) -> tuple[LimitContradiction, ...]:
    """The orderings that ``values`` (key name -> value) break, in the order given.

    An ordering is judged only when both its keys hold a number (an int or a finite Decimal): a
    registry without a key does not trip an unrelated rule, and a limit set, which holds every
    key, judges every rule. The comparison is exact: a limit is never rounded into consistency.
    """
    found: list[LimitContradiction] = []
    for ordering in orderings:
        smaller = _exact(values.get(ordering.smaller))
        larger = _exact(values.get(ordering.larger))
        if smaller is not None and larger is not None and smaller > larger:
            found.append(
                LimitContradiction(
                    ordering.rule,
                    ordering.smaller,
                    f"rule {ordering.rule} of the hard limits: {ordering.smaller} must not exceed "
                    f"{ordering.larger}",
                )
            )
    return tuple(found)


def limit_contradictions(values: Mapping[str, object]) -> tuple[LimitContradiction, ...]:
    """Rules 1 to 9 of task R1 that ``values`` (key name -> value) break.

    Rule 8: ``max_gross_exposure_fraction`` <= ``max_leverage`` x ``max_margin_fraction`` (a
    larger gross cap could never be used: the margin it needs would exceed the budget). Each rule
    is judged only when all the keys it reads hold numbers.
    """
    found = ordering_contradictions(values, HARD_LIMIT_ORDERINGS)
    gross = _exact(values.get(_GROSS))
    leverage = _exact(values.get(_LEVERAGE))
    margin = _exact(values.get(_MARGIN))
    if gross is None or leverage is None or margin is None or gross <= leverage * margin:
        return found
    return (
        *found,
        LimitContradiction(
            MARGIN_RULE,
            _GROSS,
            f"rule {MARGIN_RULE} of the hard limits: {_GROSS} must not exceed {_LEVERAGE} times "
            f"{_MARGIN}",
        ),
    )


_LOWER: Final = LimitDirection.LOWER_IS_TIGHTER
_HIGHER: Final = LimitDirection.HIGHER_IS_TIGHTER
_SUBSET: Final = LimitDirection.SUBSET_IS_TIGHTER
_SCALAR_DIRECTIONS: Final = MappingProxyType(
    {
        "max_risk_per_trade_fraction": _LOWER,
        "initial_risk_fraction": _LOWER,
        "probe_risk_fraction": _LOWER,
        "kelly_fraction": _LOWER,
        # the floor of a size factor: a lower floor lets high volatility cut the size further
        "vol_multiplier_floor": _LOWER,
        "max_position_notional_fraction": _LOWER,
        "max_underlying_notional_fraction": _LOWER,
        "max_gross_exposure_fraction": _LOWER,
        "max_net_exposure_fraction": _LOWER,
        "max_coin_collateral_fraction": _LOWER,
        "max_open_risk_fraction": _LOWER,
        "max_cluster_risk_fraction": _LOWER,
        "max_sector_risk_fraction": _LOWER,
        "allowed_families": _SUBSET,
        "max_open_positions": _LOWER,
        "max_portfolio_cvar_fraction": _LOWER,
        "max_stress_loss_fraction": _LOWER,
        "max_position_stress_fraction": _LOWER,
        "max_margin_fraction": _LOWER,
        "max_leverage": _LOWER,
        "min_liq_buffer_ratio": _HIGHER,
        "min_liq_sigma_multiple": _HIGHER,
        "min_liq_distance_fraction": _HIGHER,
        "allowed_margin_types": _SUBSET,
        "daily_loss_fraction": _LOWER,
        "max_drawdown_fraction": _LOWER,
        "drawdown_breach_action": LimitDirection.FLATTEN_IS_TIGHTER,
        "loss_velocity_fraction": _LOWER,
        # a longer window sees a fall that a shorter one splits in two, so it trips sooner
        "loss_velocity_window_s": _HIGHER,
        "max_consecutive_losses": _LOWER,
        "data_outage_trip_s": _LOWER,
        "data_outage_trip_episodes": _LOWER,
        "ai_invalid_trip_count": _LOWER,
        "ai_malformed_trip_count": _LOWER,
        "engine_fault_trip_count": _LOWER,
        "min_time_to_delivery_s": _HIGHER,
        "tradfi_closed_session_entries": LimitDirection.FALSE_IS_TIGHTER,
        "tradfi_pre_close_cutoff_s": _HIGHER,
        "controlled_live_capital_fraction": _LOWER,
        "min_quote_volume_24h": _HIGHER,
        "max_notional_share_of_volume_24h": _LOWER,
        "max_notional_share_of_depth": _LOWER,
        "new_listing_cooldown_hours": _HIGHER,
    }
)
_FAMILY_DIRECTIONS: Final = MappingProxyType(
    {"max_risk_fraction": _LOWER, "max_leverage": _LOWER, "max_spread_bps": _LOWER}
)
LIMIT_DIRECTIONS: Final = MappingProxyType(
    {
        **{LIMIT_PREFIX + name: way for name, way in _SCALAR_DIRECTIONS.items()},
        **{
            family_key(family, name): way
            for family in LIMIT_FAMILIES
            for name, way in _FAMILY_DIRECTIONS.items()
        },
    }
)
"""The tighter direction of every key (a test checks that it names exactly ``LIMIT_KEYS``)."""
AGGREGATE_DIRECTIONS: Final = MappingProxyType(
    {
        ONE_VENUE_PER_UNDERLYING_KEY: LimitDirection.TRUE_IS_TIGHTER,
        MANUAL_LOCK_SCOPE_KEY: LimitDirection.UNDERLYING_IS_TIGHTER,
        # his switch: OFF stops new entries on the venue
        **{venue_switch_key(venue): LimitDirection.FALSE_IS_TIGHTER for venue in VenueId},
    }
)
"""The tighter direction of every key of the aggregate layer (MV14: "tighter_or_equal direction
rows for each"; a test checks that it names exactly ``AGGREGATE_KEYS``)."""
SETTLEMENT_DIRECTIONS: Final = MappingProxyType(
    {
        # EXTREME sooner, and the worst case of a stale quote smaller
        MAX_BASIS_KEY: _LOWER,
        # a mixed two-leg refused sooner
        TWO_LEG_MAX_BASIS_KEY: _LOWER,
        # a smaller taker fee blocks the venue sooner (Kraken plan KC26)
        **{venue_fee_cap_key(venue): _LOWER for venue in FEE_CAP_VENUES},
    }
)
"""The tighter direction of the keys of the Kraken task KR1 that have one ("smaller is tighter"
for all three; a test checks that it names exactly ``SETTLEMENT_DIRECTION_KEYS``). Its class C
keys take no row from anyone, so they have no direction."""
_DRAWDOWN_RANK: Final = MappingProxyType({DrawdownAction.BLOCK_ONLY: 0, DrawdownAction.FLATTEN: 1})
_LOCK_SCOPE_RANK: Final = MappingProxyType({LockScope.SYMBOL: 0, LockScope.UNDERLYING: 1})


def _not_looser(direction: LimitDirection, candidate: object, reference: object) -> bool:
    """True when ``candidate`` is at least as tight as ``reference`` in ``direction``.

    Raises:
        TypeError: the two values are not of the kind the direction compares.
    """
    if direction is LimitDirection.SUBSET_IS_TIGHTER:
        if isinstance(candidate, tuple) and isinstance(reference, tuple):
            return set(candidate) <= set(reference)
    elif direction is LimitDirection.FALSE_IS_TIGHTER:
        if isinstance(candidate, bool) and isinstance(reference, bool):
            return reference or not candidate
    elif direction is LimitDirection.FLATTEN_IS_TIGHTER:
        if isinstance(candidate, DrawdownAction) and isinstance(reference, DrawdownAction):
            return _DRAWDOWN_RANK[candidate] >= _DRAWDOWN_RANK[reference]
    elif isinstance(candidate, Decimal | int) and isinstance(reference, Decimal | int):
        if direction is LimitDirection.LOWER_IS_TIGHTER:
            return candidate <= reference
        return candidate >= reference
    raise TypeError("the two values cannot be compared in this direction")


def looser_keys(candidate: RiskLimitSet, reference: RiskLimitSet) -> tuple[str, ...]:
    """The keys on which ``candidate`` allows more than ``reference``, in ``LIMIT_KEYS`` order."""
    mine = candidate.to_values()
    theirs = reference.to_values()
    return tuple(
        key for key in LIMIT_KEYS if not _not_looser(LIMIT_DIRECTIONS[key], mine[key], theirs[key])
    )


def tighter_or_equal(candidate: RiskLimitSet, reference: RiskLimitSet) -> bool:
    """True when ``candidate`` is at least as tight as ``reference`` on EVERY key (plan D-15:
    a LIVE set must be tighter than or equal to the set the user confirmed)."""
    return not looser_keys(candidate, reference)


def _aggregate_not_looser(direction: LimitDirection, candidate: object, reference: object) -> bool:
    """``_not_looser`` with the two directions only the aggregate keys use (MV14).

    Raises:
        TypeError: the two values are not of the kind the direction compares.
    """
    if direction is LimitDirection.TRUE_IS_TIGHTER:
        if isinstance(candidate, bool) and isinstance(reference, bool):
            return candidate or not reference
    elif direction is LimitDirection.UNDERLYING_IS_TIGHTER:
        if isinstance(candidate, LockScope) and isinstance(reference, LockScope):
            return _LOCK_SCOPE_RANK[candidate] >= _LOCK_SCOPE_RANK[reference]
    else:
        return _not_looser(direction, candidate, reference)
    raise TypeError("the two values cannot be compared in this direction")


def aggregate_looser_keys(
    candidate: Mapping[str, object], reference: Mapping[str, object]
) -> tuple[str, ...]:
    """The aggregate keys (``AGGREGATE_KEYS``) on which the values ``candidate`` allow more than
    ``reference``, in ``AGGREGATE_KEYS`` order (the P4 R2 law of ``tighter_or_equal`` for the keys
    the limit set does not hold, multi-venue task MV14). Other keys of the mappings are ignored.

    No caller yet: the aggregate keys are outside ``RiskLimitSet.content_hash``, so a
    ``LiveAuthorization`` (P4 D-15) does not cover them until the LIVE confirmation binds the
    aggregate values and refuses when this function names a key against them (the open hand-off
    of decision D-MV14a-1, to MV14b or the P5 LiveAuthorization).

    Raises:
        ValueError: either mapping lacks an aggregate key (nothing is defaulted).
        TypeError: a value is not of the kind its direction compares (a bool, a ``LockScope``).
    """
    missing = sorted(key for key in AGGREGATE_KEYS if key not in candidate or key not in reference)
    if missing:
        raise ValueError("aggregate keys missing: " + ", ".join(missing))
    return tuple(
        key
        for key in AGGREGATE_KEYS
        if not _aggregate_not_looser(AGGREGATE_DIRECTIONS[key], candidate[key], reference[key])
    )


def settlement_looser_keys(
    candidate: Mapping[str, object], reference: Mapping[str, object]
) -> tuple[str, ...]:
    """The keys of ``SETTLEMENT_DIRECTION_KEYS`` on which ``candidate`` allows more than
    ``reference``, in that order (the P4 R2 law for the keys of the Kraken task KR1, which the
    limit set does not hold). Other keys of the mappings are ignored. No caller yet: like the
    aggregate keys, the LIVE confirmation binds them later (the hand-off of D-MV14a-1).

    Raises:
        ValueError: either mapping lacks one of the keys (nothing is defaulted).
        TypeError: a value is not a number.
    """
    missing = sorted(
        key for key in SETTLEMENT_DIRECTION_KEYS if key not in candidate or key not in reference
    )
    if missing:
        raise ValueError("settlement keys missing: " + ", ".join(missing))
    return tuple(
        key
        for key in SETTLEMENT_DIRECTION_KEYS
        if not _not_looser(SETTLEMENT_DIRECTIONS[key], candidate[key], reference[key])
    )


# ---------------------------------------------------------------------------------------------
# The FAST hard limits (Phase 10 task OP2 item 2; held outside the set, module docstring)
# ---------------------------------------------------------------------------------------------

FastCount = Annotated[StrictInt, Field(ge=0, le=FAST_MAX_OPEN_POSITIONS_MAX)]
"""The fast trade limit: an integer from 0 to 6 (0 closes the fast path)."""


class FastLimits(_Limits):
    """The user's FAST hard limits ``risk.limits.fast.*`` (K25; brain plan AMENDMENT 4), one field
    per key without the prefix; no default (the registry owns the proposed ones: 0.5, 2 and
    0.005, each labelled ``LIMIT_LABEL``).

    ``risk_fraction_of_normal`` multiplies the effective risk fraction of a FAST entry (it can only
    shrink it); ``max_open_positions`` is the most FAST trades open, working or reserved at once;
    ``daily_loss_fraction`` is the realised FAST loss of the UTC day (exchange clock) as a share of
    the day-start equity at which FAST entries stop until the next UTC day. Build it with
    ``from_values``; its orderings against a set are ``fast_limit_contradictions``.
    """

    risk_fraction_of_normal: Share
    max_open_positions: FastCount
    daily_loss_fraction: Share

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> Self:
        """Read the three ``FAST_LIMIT_KEYS`` (key name -> value); other keys are ignored.

        Raises:
            ValueError: a fast key is missing or unknown, or a value is out of range (the message
                names the keys). Nothing is defaulted.
        """
        missing = [key for key in FAST_LIMIT_KEYS if key not in values]
        unknown = sorted(
            key for key in values if key.startswith(FAST_PREFIX) and key not in FAST_LIMIT_KEYS
        )
        if missing or unknown:
            raise ValueError(
                "fast limits missing: " + ", ".join(missing) + "; unknown: " + ", ".join(unknown)
            )
        return cls.model_validate(
            {key.removeprefix(FAST_PREFIX): values[key] for key in FAST_LIMIT_KEYS}
        )

    def to_values(self) -> dict[str, object]:
        """Every value under its key name (the inverse of ``from_values``)."""
        return {key: getattr(self, key.removeprefix(FAST_PREFIX)) for key in FAST_LIMIT_KEYS}


FAST_LIMIT_ORDERINGS: Final[tuple[LimitOrdering, ...]] = (
    LimitOrdering(11, FAST_MAX_OPEN_POSITIONS_KEY, LIMIT_PREFIX + "max_open_positions"),
    LimitOrdering(12, FAST_DAILY_LOSS_KEY, LIMIT_PREFIX + "daily_loss_fraction"),
)
"""OP2 item 2's two orderings of the FAST limits against the set: at most ``max_open_positions``
fast trades and a fast daily cap in (0, ``daily_loss_fraction``]. Kept apart from
``HARD_LIMIT_ORDERINGS`` (rules 1 to 9, which the registry pins), so the registry applies them
when it registers the fast keys."""
FAST_DIRECTIONS: Final = MappingProxyType(dict.fromkeys(FAST_LIMIT_KEYS, _LOWER))
"""The tighter direction of the FAST keys: smaller is tighter for all three (OP2 item 2)."""


def fast_limit_contradictions(
    fast: FastLimits, limits: RiskLimitSet
) -> tuple[LimitContradiction, ...]:
    """The ``FAST_LIMIT_ORDERINGS`` that ``fast`` breaks against ``limits``, in their order."""
    return ordering_contradictions(
        {**limits.to_values(), **fast.to_values()}, FAST_LIMIT_ORDERINGS
    )


def fast_looser_keys(
    candidate: FastLimits | None, reference: FastLimits | None
) -> tuple[str, ...]:
    """The FAST keys on which ``candidate`` allows more than ``reference``, in
    ``FAST_LIMIT_KEYS`` order (the P4 R2 law of ``tighter_or_equal``). None is "no fast limits":
    a FAST entry is then refused, so None is the tightest value of every key. No caller yet: the
    fast limits are outside ``RiskLimitSet.content_hash``, so the LIVE confirmation binds them
    when it binds the aggregate and settlement keys (the hand-off of D-MV14a-1)."""
    if candidate is None:
        return ()
    if reference is None:
        return FAST_LIMIT_KEYS
    mine, theirs = candidate.to_values(), reference.to_values()
    return tuple(
        key
        for key in FAST_LIMIT_KEYS
        if not _not_looser(FAST_DIRECTIONS[key], mine[key], theirs[key])
    )


def limit_set_record(limits: RiskLimitSet, *, prev_hash: str, at_utc_ns: int) -> RiskLimitSetRecord:
    """The sealed chain record of ``limits`` becoming current."""
    return RiskLimitSetRecord(
        record_kind=RecordKind.RISK_LIMIT_SET,
        prev_hash=prev_hash,
        at_utc_ns=at_utc_ns,
        limit_set_hash=limits.content_hash,
        limit_set=limits.to_record(),
    ).sealed()


# ---------------------------------------------------------------------------------------------
# The method constants (risk.inv.*, class C)
# ---------------------------------------------------------------------------------------------


def ewma_lambda_for(half_life_bars: int) -> float:
    """The EWMA decay factor of a half-life, ``0.5 ** (1 / half_life_bars)``.

    Computed once in decimal arithmetic with an explicit 34-digit context (the same bits on every
    platform: the decimal library uses integer arithmetic) and stored as the nearest float.
    """
    exponent = _LAMBDA_CONTEXT.divide(_ONE, Decimal(half_life_bars))
    return float(_LAMBDA_CONTEXT.power(_HALF, exponent))


def _hourly(value: Timeframe) -> Timeframe:
    if value is not Timeframe.H1:
        raise ValueError("the statistics run on 1h bars")
    return value


class RiskMethod(_Limits):
    """The method constants of the engine, ``risk.inv.*`` (class C: a software release changes
    them), one field per key (``METHOD_KEYS``), and the EWMA factor of the half-life.

    Build it with ``from_values``; ``ewma_lambda`` is computed there and checked here.
    """

    stats_timeframe: Annotated[Timeframe, AfterValidator(_hourly)]
    vol_half_life_bars: Count
    vol_reference_days: Count
    min_1h_bars: Count
    max_zero_range_share: Share
    sigma_floor_crypto: Share
    sigma_floor_tradfi: Share
    corr_1h_bars: Count
    corr_1h_min_bars: Count
    corr_1d_bars: Count
    corr_1d_min_bars: Count
    cluster_rho: Share
    cvar_alpha: Share
    cvar_max_days: Count
    cvar_min_days: Count
    lambda_d: Share
    cvar_tail_multiplier: PositiveDecimal
    stress_floor_crypto: Share
    stress_floor_equity: Share
    stress_floor_commodity: Share
    stress_floor_fx: Share
    stress_floor_premarket: Share
    slippage_k: PositiveDecimal
    funding_intervals: Count
    stop_min_atr_multiple: PositiveDecimal
    stop_min_cost_multiple: PositiveDecimal
    kelly_n_min: Count
    kelly_confidence: Share
    kelly_step_up_fraction: Share
    kelly_step_up_period_s: Count
    kelly_recent_trades: Count
    martingale_window_s: Count
    verdict_max_age_ms: Count
    brake_drawdown_start: Share
    brake_drawdown_floor: Share
    brake_day_multiplier: Share
    brake_day_trigger_share: Share
    brake_streak_losses: Count
    brake_streak_multiplier: Share
    brake_resume_multiplier: Share
    brake_resume_trades: Count
    brake_session_multiplier: Share
    brake_session_window_s: Count
    trip_ai_window_s: Count
    trip_engine_window_s: Count
    ewma_lambda: StrictFloat

    @model_validator(mode="after")
    def _lambda_of_the_half_life(self) -> Self:
        if self.ewma_lambda != ewma_lambda_for(self.vol_half_life_bars):
            raise ValueError("ewma_lambda is not the factor of vol_half_life_bars")
        return self

    @classmethod
    def from_values(cls, values: Mapping[str, object]) -> Self:
        """Build the constants from registry values (key name -> value); the
        ``SETTLEMENT_METHOD_KEYS`` (``risk.inv.settlement.*``, read by
        ``settlement.SettlementLimits``, Kraken task KR1) are left alone.

        Raises:
            ValueError: a ``risk.inv.*`` key is missing or unknown, or a value is out of range.
        """
        missing = [key for key in METHOD_KEYS if key not in values]
        unknown = sorted(
            key
            for key in values
            if key.startswith(METHOD_PREFIX)
            and key not in METHOD_KEYS
            and key not in SETTLEMENT_METHOD_KEYS
        )
        if missing or unknown:
            raise ValueError(
                "method constants missing: "
                + ", ".join(missing)
                + "; unknown: "
                + ", ".join(unknown)
            )
        fields = {field: values[key] for key, field in METHOD_KEYS.items()}
        half_life = fields["vol_half_life_bars"]
        if not isinstance(half_life, int) or isinstance(half_life, bool) or half_life < 1:
            raise ValueError("risk.inv.vol_half_life_bars is an integer of at least 1")
        return cls.model_validate({**fields, "ewma_lambda": ewma_lambda_for(half_life)})


METHOD_KEYS: Final = MappingProxyType(
    {
        "risk.inv.stats_timeframe": "stats_timeframe",
        "risk.inv.vol_half_life_bars": "vol_half_life_bars",
        "risk.inv.vol_reference_days": "vol_reference_days",
        "risk.inv.min_1h_bars": "min_1h_bars",
        "risk.inv.max_zero_range_share": "max_zero_range_share",
        "risk.inv.sigma_floor.crypto": "sigma_floor_crypto",
        "risk.inv.sigma_floor.tradfi": "sigma_floor_tradfi",
        "risk.inv.corr_1h_bars": "corr_1h_bars",
        "risk.inv.corr_1h_min_bars": "corr_1h_min_bars",
        "risk.inv.corr_1d_bars": "corr_1d_bars",
        "risk.inv.corr_1d_min_bars": "corr_1d_min_bars",
        "risk.inv.cluster_rho": "cluster_rho",
        "risk.inv.cvar_alpha": "cvar_alpha",
        "risk.inv.cvar_max_days": "cvar_max_days",
        "risk.inv.cvar_min_days": "cvar_min_days",
        "risk.inv.lambda_d": "lambda_d",
        "risk.inv.cvar_tail_multiplier": "cvar_tail_multiplier",
        "risk.inv.stress_floor.crypto": "stress_floor_crypto",
        "risk.inv.stress_floor.equity": "stress_floor_equity",
        "risk.inv.stress_floor.commodity": "stress_floor_commodity",
        "risk.inv.stress_floor.fx": "stress_floor_fx",
        "risk.inv.stress_floor.premarket": "stress_floor_premarket",
        "risk.inv.slippage_k": "slippage_k",
        "risk.inv.funding_intervals": "funding_intervals",
        "risk.inv.stop_min_atr_multiple": "stop_min_atr_multiple",
        "risk.inv.stop_min_cost_multiple": "stop_min_cost_multiple",
        "risk.inv.kelly_n_min": "kelly_n_min",
        "risk.inv.kelly_confidence": "kelly_confidence",
        "risk.inv.kelly_step_up_fraction": "kelly_step_up_fraction",
        "risk.inv.kelly_step_up_period_s": "kelly_step_up_period_s",
        "risk.inv.kelly_recent_trades": "kelly_recent_trades",
        "risk.inv.martingale_window_s": "martingale_window_s",
        "risk.inv.verdict_max_age_ms": "verdict_max_age_ms",
        "risk.inv.brake.drawdown_start": "brake_drawdown_start",
        "risk.inv.brake.drawdown_floor": "brake_drawdown_floor",
        "risk.inv.brake.day_multiplier": "brake_day_multiplier",
        "risk.inv.brake.day_trigger_share": "brake_day_trigger_share",
        "risk.inv.brake.streak_losses": "brake_streak_losses",
        "risk.inv.brake.streak_multiplier": "brake_streak_multiplier",
        "risk.inv.brake.resume_multiplier": "brake_resume_multiplier",
        "risk.inv.brake.resume_trades": "brake_resume_trades",
        "risk.inv.brake.session_multiplier": "brake_session_multiplier",
        "risk.inv.brake.session_window_s": "brake_session_window_s",
        "risk.inv.trip.ai_window_s": "trip_ai_window_s",
        "risk.inv.trip.engine_window_s": "trip_engine_window_s",
    }
)
"""Every ``risk.inv.*`` key and the ``RiskMethod`` field that holds it."""
