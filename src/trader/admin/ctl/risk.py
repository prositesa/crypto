"""The ``risk`` command group: offline limits and a public, effect-free ``risk check``.

Owner document: the Phase 4 plan of 2026-10-15 (.cache/p4-design/PLAN.md, task R12: what
    ``risk limits`` prints, the ``--limits FILE`` overlay, the exit codes, ASCII output, no Vault,
    signed read or write verb; AMENDMENT 8 section 6 R12: the ceilings and steps from the mirror
    with their sha256 and the line "enforced by the safe box", --limits may only tighten on top of
    the mirror, no ctl command writes a ceiling; AMENDMENT 8 M1: the offline copy serves every book
    but LIVE), master-prompt M§77 (what the LIVE TRADING CONFIRMATION shows), GLOSSARY.md 2.14
    (``risk.limits.*``: class H, the user's, AI reach NEVER).
Filled in: Phase 4 (AR-P-04), task R12 parts 1 and 2 (``risk limits`` and ``risk check``).
    ``risk_wiring`` composes the public hub, native virtual account and actual R11 preview.

WHAT YOU RUN (the USER, in the router container through the wrapper ``trader-ctl``; on the laptop
``python -I -m trader.admin.ctl risk limits``. The Linux runner,
``python -I scripts/linux_gate.py run -- python -I -m trader.admin.ctl risk limits``, reaches the
group once ``python -m trader.admin.ctl`` no longer imports the Windows vault first: a route of
``risk`` in ``__main__`` to ``main`` of this module before ``entry`` is imported (lead decision
D-R12-2), or the Linux port's lazy vault factory, task L6)::

    # The limit set in force: its label, status and sha256; every risk.limits.* key (a fraction
    # also as a percent); the M77 block; the line "valid for SIMULATION and PAPER only"; his
    # ceilings and the guard steps with their sha256, "enforced by the safe box".
    trader-ctl risk limits
    trader-ctl risk limits --json

    # The same with your own file laid over the registry defaults: one JSON object, key -> value,
    # every number a decimal string ("0.004", "3"), a list or a name in the registry's own form
    # (["CRYPTO_PERPETUAL"], "FLATTEN", false). It is checked by the registry's types, the
    # ordering rules of the hard limits and his ceilings (tighten only). A refusal exits 2 and
    # names the key, never the value. Nothing is stored: the file only says what the set would be.
    trader-ctl risk limits --limits tests/integration/risk/data/limits_user_example.json

Exit codes (``trader.admin.ctl.exit_codes``): 0 shown and checked against his ceilings; 2 usage,
or the --limits file is refused (nothing typed and no value is echoed; the refused keys are named);
3 shown, but his ceilings could not be read as bounds, so nothing was checked against them (not
verified is never a pass); 4 the command could not run (the limit set of the registry could not
be built, or an unexpected fault; only its type name is shown).

The group builds no Vault, reads no key, signs nothing and sends nothing. ``main`` is its route:
two masked output streams of its own (``StreamConsole``; nothing of ``trader.admin.vault`` is
imported) and the offline wiring, then ``run_risk``. A test runs it in a fresh interpreter and
lists what it loaded: no Vault, key, store, adapter or signing module. ``trader.admin.ctl.entry``
routes the group there before it builds a Vault. The limits come from
``LimitsWiring.limit_values`` (the registry defaults, the values in force until Phase 5 stores
rows) and his ceilings and the guard steps from ``LimitsWiring.ceiling_copy`` (core's offline
copy now; the safe-box mirror, read only, once SI9's client exists). The offline copy is the
profile of the PAPER virtual guard (``trader.risk.paper_guard``), pinned by a test: the same
values, the same ``sha256``. Like that guard, it repeats the liquidity numbers, spreads and
allowed families of the limit set in force (a --limits file's, when one is given), so offline
only its ten fixed ceilings bound a file; the mirror's own numbers bound every key of the same
meaning. No command of this group writes a ceiling or a limit.
"""

import asyncio
import json
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Final, Never, Protocol, cast

from pydantic import ValidationError

from trader.admin.ctl import output
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_OK, EXIT_UNVERIFIED, EXIT_USAGE
from trader.admin.ctl.risk_render import check_lines, limits_json, limits_lines, refusal_lines
from trader.config.consistency import check_consistency
from trader.config.errors import ConfigError, ConfigIssue, IssueKind, single_issue
from trader.config.keys import default_registry
from trader.config.registry import AnyKey, DefaultKind, Registry
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, MarginType
from trader_domain.guard_wire import (
    B3Steps,
    BandToleranceRule,
    CeilingKey,
    CeilingView,
    GlobalSteps,
    LiquidityLimits,
    MarginMode,
    StepsPending,
    VenueSteps,
)
from trader_domain.risk_ceilings import PaperSteps
from trader_domain.risk_inputs import HeldPosition
from trader_domain.risk_intent import RiskBook, TradeIntent, parse_intent_json
from trader_domain.risk_limits import (
    LIMIT_DIRECTIONS,
    LIMIT_FAMILIES,
    LIMIT_KEYS,
    LIMIT_PREFIX,
    LimitDirection,
    LimitSetStatus,
    RiskLimitSet,
    family_key,
)
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.risk_records import content_hash
from trader_domain.venues import VenueId
from trader_domain.virtual_account import VirtualStaticPosition

GROUP: Final = "risk"
COMMAND_LIMITS: Final = "limits"
COMMAND_CHECK: Final = "check"
FLAG_LIMITS: Final = "--limits"
FLAG_JSON: Final = "--json"
_FLAG_MARK: Final = "--"
USAGE_COLUMN: Final = 28
LIMITS_FILE_MAX_BYTES: Final = 65_536
"""Engineering bound, no document id: every key of the set takes about 4 KiB of JSON, so a larger
file is refused before it is parsed."""
DEFAULT_CHECK_WAIT_S: Final = 30
MAX_CHECK_WAIT_S: Final = 600
MAX_STATIC_POSITIONS: Final = 100
"""R12 bounded public-data wait: default 30 seconds, at most ten minutes per command."""
_CHECK_FLAGS: Final = frozenset(
    {"--intent", "--limits", "--book", "--equity", "--mode", "--wait-s"}
)
_EQUITY_TEXT: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")
_STATIC_DECIMAL_TEXT: Final = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_EQUITY_TEXT_MAX_CHARS: Final = 64
"""Bound parsing work before Decimal conversion; the configured equity type checks the value."""
_WAIT_TEXT_MAX_DIGITS: Final = len(str(MAX_CHECK_WAIT_S))
_WHOLE_TEXT_MAX_DIGITS: Final = 18
"""Engineering bound, no document id: a whole number of a key is far below 10**18 (the registry's
own bounds are checked afterwards); a longer text is not turned into an int at all."""
OFFLINE_SOURCE: Final = (
    "offline ceiling copy (core's copy of his numbers; the safe-box mirror replaces it once "
    "SI9's client exists)"
)
"""How the report names the ceilings and steps of ``offline_ceiling_copy``."""
STEPS_HASH_DOMAIN: Final = "trader.ctl.risk.guard-steps/v1"
"""The domain of ``steps_sha256``: the guard steps have no hash of their own on the wire."""
FILE_KEY: Final = FLAG_LIMITS
"""The name a refusal of the whole file gives (it concerns no single key)."""

# The offline ceiling profile of the PAPER and SIMULATION virtual guards (trader.risk.paper_guard,
# the profile builder): his numbers as core's offline copy holds them. A test pins every value and
# the sha256 to the profile that module builds; change both together or neither.
_OFFLINE_HASH_DOMAIN: Final = "trader.paper.offline-ceiling-profile/v1"
_OFFLINE_BOOKS: Final = (RiskBook.PAPER, RiskBook.SIMULATION)
_OFFLINE_VERSION: Final = 1
_OFFLINE_CAPS: Final[Mapping[CeilingKey, Decimal | MarginMode]] = MappingProxyType(
    {
        CeilingKey.RISK_PER_TRADE: Decimal("0.10"),
        CeilingKey.DAILY_LOSS: Decimal("0.20"),
        CeilingKey.DRAWDOWN_FLATTEN: Decimal("0.25"),
        CeilingKey.DRAWDOWN_REST_S: Decimal(86400),
        CeilingKey.TOTAL_LOSS: Decimal("0.40"),
        CeilingKey.LEVERAGE: Decimal(50),
        CeilingKey.LIQ_BUFFER_MULT: Decimal(3),
        CeilingKey.FAST_DAILY_LOSS: Decimal("0.10"),
        CeilingKey.OPEN_POSITIONS: Decimal(10),
        CeilingKey.MARGIN_MODE: MarginMode.ISOLATED,
    }
)
_OFFLINE_SLIPPAGE_BPS: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: Decimal(15),
        ContractFamily.QUARTERLY_DELIVERY: Decimal(25),
        ContractFamily.TRADIFI_PERPETUAL: Decimal(30),
        ContractFamily.COIN_M_PERPETUAL: Decimal(20),
        ContractFamily.COIN_M_DELIVERY: Decimal(20),
    }
)
# The venues of the offline profile, each with its taker fee rate f_v and its guard steps: one
# mapping per venue, so a venue the profile gains is one row in each (no venue is assumed).
_OFFLINE_FEE_RATES: Final = MappingProxyType({VenueId.BINANCE: Decimal("0.0006")})
_OFFLINE_VENUE_STEPS: Final = MappingProxyType(
    {
        VenueId.BINANCE: VenueSteps(
            risk_per_trade=Decimal("0.005"),
            daily_loss=Decimal("0.20"),
            drawdown=Decimal("0.25"),
            last_up_ns=None,
        )
    }
)
_OFFLINE_B3_STEPS: Final = MappingProxyType(
    {VenueId.BINANCE: B3Steps(daily_loss=Decimal("0.20"), drawdown=Decimal("0.25"))}
)
_OFFLINE_FAST_STEP: Final = Decimal("0.02")
_OFFLINE_SLIPPAGE_ALLOWANCE: Final = Decimal("0.002")
_OFFLINE_M_MIN: Final = Decimal("0.005")
_OFFLINE_BAND_MIN_BPS: Final = Decimal(5)
_OFFLINE_BAND_MIN_TICKS: Final = 2

# AMENDMENT 8 M1: the ceilings that bound a risk.limits.* key of the same meaning (the table of
# trader.risk.inputs, which a test pins). The leverage ceiling also bounds every family's cap
# (lead decision D11), the margin mode the allowed margin types, and his liquidity numbers the
# keys of the same name.
_DECIMAL_CEILING_KEYS: Final = (
    (CeilingKey.RISK_PER_TRADE, LIMIT_PREFIX + "max_risk_per_trade_fraction"),
    (CeilingKey.DAILY_LOSS, LIMIT_PREFIX + "daily_loss_fraction"),
    (CeilingKey.DRAWDOWN_FLATTEN, LIMIT_PREFIX + "max_drawdown_fraction"),
    (CeilingKey.LIQ_BUFFER_MULT, LIMIT_PREFIX + "min_liq_buffer_ratio"),
)
_WHOLE_CEILING_KEYS: Final = (
    (CeilingKey.LEVERAGE, LIMIT_PREFIX + "max_leverage"),
    (CeilingKey.OPEN_POSITIONS, LIMIT_PREFIX + "max_open_positions"),
)
_MARGIN_TYPES_KEY: Final = LIMIT_PREFIX + "allowed_margin_types"
_FAMILIES_KEY: Final = LIMIT_PREFIX + "allowed_families"
_NUMBER_TYPES: Final = frozenset({"decimal", "int"})
_EXAMPLE: Final = '"0.004"'
_WHOLE_EXAMPLE: Final = '"3"'


class RiskUsageError(Exception):
    """The arguments do not fit the command. Carries no text: nothing typed is echoed."""


LineSink = output.LineSink
StreamSink = output.StreamSink


class RiskConsole(Protocol):
    """What a ``risk`` handler may use: two output streams. No Vault, no key, no console guard
    (``StreamConsole`` is one, and so is ``trader.admin.ctl.market_wiring.MarketContext``)."""

    @property
    def out(self) -> LineSink:
        """Standard output."""
        ...

    @property
    def err(self) -> LineSink:
        """Standard error."""
        ...


@dataclass(frozen=True, slots=True)
class StreamConsole:
    """The two masked output streams of ``main`` (a ``RiskConsole`` without the Vault)."""

    out: StreamSink
    err: StreamSink


@dataclass(frozen=True, slots=True, kw_only=True)
class CeilingCopy:
    """His ceilings and the guard steps a report shows, and where they were read.

    ``source`` names the copy: core's offline copy (``OFFLINE_SOURCE``) or, once SI9's client
    exists, the read-only mirror of his safe box.
    """

    ceilings: CeilingView
    steps: PaperSteps
    source: str


class LimitsWiring(Protocol):
    """What ``risk limits`` needs from the outside (the composition root hands it in)."""

    def limit_values(self) -> Mapping[str, object]:
        """Every ``risk.limits.*`` key in force -> its value (the registry defaults until
        Phase 5 stores rows)."""
        ...

    def ceiling_copy(self, offline: RiskLimitSet) -> CeilingCopy:
        """His ceilings and the guard steps. ``offline`` is the limit set in force (the
        registry's, or a --limits file's over it): the offline copy repeats its liquidity
        numbers, spreads and allowed families, as the PAPER virtual guard repeats the configured
        set; the safe-box mirror holds his own numbers and does not read it.

        Raises:
            GuardUnavailable: no view can be read (never replaced by a favourable default).
        """
        ...


@dataclass(frozen=True, slots=True)
class CheckArguments:
    """Validated command options; no file or public runtime has been opened yet."""

    intent_file: str
    limits_file: str | None = None
    book_file: str | None = None
    equity: Decimal | None = None
    mode: RiskBook | None = None
    wait_s: int = DEFAULT_CHECK_WAIT_S


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckRequest:
    """Validated, detached scenario data; the wiring constructs its own native account."""

    intent: TradeIntent
    limits_document: Mapping[str, object]
    static_positions: tuple[VirtualStaticPosition, ...]
    equity: Decimal | None
    wait_s: int


@dataclass(frozen=True, slots=True)
class LimitsArguments:
    """The parsed arguments of ``risk limits``: the path text of ``--limits`` (None: no file)
    and whether ``--json`` was given."""

    limits_file: str | None
    as_json: bool


@dataclass(frozen=True, slots=True)
class CeilingBound:
    """The bound one ceiling puts on one ``risk.limits.*`` key, and the name of that ceiling."""

    value: object
    ceiling: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LimitsReport:
    """Everything ``risk limits`` shows.

    ``outside`` holds the ``risk.limits.*`` keys in force that the limit set does not hold (the
    aggregate layer reads them; they are not in its sha256). ``copy`` is None when his ceilings
    could not be read (``copy_note`` says why). ``checked`` is True when they could be read as
    bounds; ``above`` names, in ``LIMIT_KEYS`` order, the keys of the set that allow more than
    his ceiling (his ceiling binds there; a key of a --limits file is refused instead).
    """

    limits: RiskLimitSet
    outside: tuple[tuple[str, object], ...]
    from_file: bool
    copy: CeilingCopy | None
    copy_note: str | None
    steps_sha256: str | None
    checked: bool
    above: tuple[str, ...]


# ---------------------------------------------------------------------------------------------
# The offline ceiling copy and the production wiring
# ---------------------------------------------------------------------------------------------


def offline_ceiling_copy(
    limits: RiskLimitSet, *, book: RiskBook = RiskBook.PAPER, as_of_ns: int = 0
) -> CeilingCopy:
    """Core's offline copy of his ceilings and the guard steps (AMENDMENT 8 M1), as the virtual
    guard of ``book`` holds them: the ten ceilings, slippage, fee rates and steps of the offline
    profile, and his liquidity numbers, spreads and allowed families repeated from ``limits`` (the
    limit set in force, as the guard repeats the configured set). The ``sha256`` is the profile's:
    the same logical object, the same hash.
    ``as_of_ns`` is the view's time (0: a code constant, never read as fresh).

    Raises:
        TypeError: ``limits`` is not exactly a ``RiskLimitSet``.
        ValueError: ``book`` is not PAPER or SIMULATION (LIVE reads his mirror only, M1), or
            ``as_of_ns`` is not a non-negative int.
    """
    if type(limits) is not RiskLimitSet:
        raise TypeError("the offline ceiling copy repeats an exact RiskLimitSet")
    if book not in _OFFLINE_BOOKS:
        raise ValueError("the offline ceiling copy serves PAPER and SIMULATION only (M1)")
    if type(as_of_ns) is not int or as_of_ns < 0:
        raise ValueError("as_of_ns is a non-negative int")
    spreads = MappingProxyType({entry.family: entry.max_spread_bps for entry in limits.families})
    liquidity = LiquidityLimits(
        min_quote_volume_24h=limits.min_quote_volume_24h,
        max_notional_share_of_volume_24h=limits.max_notional_share_of_volume_24h,
        new_listing_cooldown_hours=limits.new_listing_cooldown_hours,
        max_spread_bps=spreads,
    )
    rule = BandToleranceRule(min_bps=_OFFLINE_BAND_MIN_BPS, min_ticks=_OFFLINE_BAND_MIN_TICKS)
    allowed = tuple(limits.allowed_families)
    logical = {
        "domain": _OFFLINE_HASH_DOMAIN,
        "book": book.value,
        "venues": tuple(venue.value for venue in _OFFLINE_FEE_RATES),
        "values": {key.value: value for key, value in _OFFLINE_CAPS.items()},
        "liquidity": {
            "min_quote_volume_24h": liquidity.min_quote_volume_24h,
            "max_notional_share_of_volume_24h": liquidity.max_notional_share_of_volume_24h,
            "new_listing_cooldown_hours": liquidity.new_listing_cooldown_hours,
            "max_spread_bps": {family.value: spread for family, spread in spreads.items()},
        },
        "max_slippage_bps": {family.value: bps for family, bps in _OFFLINE_SLIPPAGE_BPS.items()},
        "allowed_families": tuple(family.value for family in allowed),
        "gap_budget_on": True,
        "f_v": {venue.value: rate for venue, rate in _OFFLINE_FEE_RATES.items()},
        "slippage_allowance": _OFFLINE_SLIPPAGE_ALLOWANCE,
        "m_min": _OFFLINE_M_MIN,
        "band_tol_bps": {"min_bps": rule.min_bps, "min_ticks": rule.min_ticks},
    }
    ceilings = CeilingView(
        values=_OFFLINE_CAPS,
        liquidity=liquidity,
        max_slippage_bps=_OFFLINE_SLIPPAGE_BPS,
        allowed_families=allowed,
        gap_budget_on=True,
        f_v=_OFFLINE_FEE_RATES,
        slippage_allowance=_OFFLINE_SLIPPAGE_ALLOWANCE,
        m_min=_OFFLINE_M_MIN,
        band_tol_bps=rule,
        version=_OFFLINE_VERSION,
        sha256=content_hash(logical),
        as_of_ns=as_of_ns,
    )
    steps = PaperSteps(
        venues=_OFFLINE_VENUE_STEPS,
        fast=GlobalSteps(fast=_OFFLINE_FAST_STEP, last_up_ns=None),
        fast_by_venue=MappingProxyType(
            {
                venue: GlobalSteps(fast=_OFFLINE_FAST_STEP, last_up_ns=None)
                for venue in _OFFLINE_VENUE_STEPS
            }
        ),
        pending=MappingProxyType(
            {venue: StepsPending(daily=None, drawdown=None) for venue in _OFFLINE_VENUE_STEPS}
        ),
        b3=_OFFLINE_B3_STEPS,
    )
    return CeilingCopy(ceilings=ceilings, steps=steps, source=OFFLINE_SOURCE)


def steps_sha256(steps: PaperSteps) -> str:
    """The SHA-256 of the canonical object of ``steps`` under ``STEPS_HASH_DOMAIN``: every venue's
    steps, reset floors and B3 steps, and the global fast step, with the times they last rose."""
    return content_hash(
        {
            "domain": STEPS_HASH_DOMAIN,
            "venues": {
                venue.value: {
                    "risk_per_trade": step.risk_per_trade,
                    "daily_loss": step.daily_loss,
                    "drawdown": step.drawdown,
                    "last_up_ns": step.last_up_ns,
                }
                for venue, step in steps.venues.items()
            },
            "fast": {"fast": steps.fast.fast, "last_up_ns": steps.fast.last_up_ns},
            "pending": {
                venue.value: {"daily": floor.daily, "drawdown": floor.drawdown}
                for venue, floor in steps.pending.items()
            },
            "b3": {
                venue.value: {"daily_loss": b3.daily_loss, "drawdown": b3.drawdown}
                for venue, b3 in steps.b3.items()
            },
        }
    )


def registry_limit_values(registry: Registry) -> Mapping[str, object]:
    """Every ``risk.limits.*`` key of ``registry`` at its default value, in registry order."""
    return MappingProxyType(
        {
            key.name: key.default.value
            for key in registry.keys
            if key.name.startswith(LIMIT_PREFIX) and key.default.kind is DefaultKind.VALUE
        }
    )


class OfflineLimitsWiring:
    """The production wiring of ``risk limits`` until Phase 5 rows and SI9's mirror exist: the
    registry defaults and core's offline ceiling copy. Reads no file, clock, network or Vault."""

    def limit_values(self) -> Mapping[str, object]:
        """Every ``risk.limits.*`` key of the registry at its default."""
        return registry_limit_values(default_registry())

    def ceiling_copy(self, offline: RiskLimitSet) -> CeilingCopy:
        """Core's offline copy for the PAPER book (``offline_ceiling_copy``)."""
        return offline_ceiling_copy(offline)


# ---------------------------------------------------------------------------------------------
# The --limits file
# ---------------------------------------------------------------------------------------------


def _refuse_constant(_name: str) -> Never:
    raise ValueError("NaN and Infinity are not JSON")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate object key")
        result[name] = value
    return result


def _file_refusal(kind: IssueKind, detail: str) -> ConfigError:
    return single_issue(kind, FILE_KEY, detail)


def read_limits_file(path: Path) -> Mapping[str, object]:
    """The JSON object of a limits file, read as UTF-8 strict JSON (numbers as Decimals).

    Raises:
        ConfigError: the file cannot be read, is larger than ``LIMITS_FILE_MAX_BYTES``, is not
            UTF-8, is not strict JSON (NaN, an infinity or a duplicate key) or is not one object.
            The issue names ``--limits``; nothing of the file's text is quoted.
    """
    try:
        with path.open("rb") as handle:
            data = handle.read(LIMITS_FILE_MAX_BYTES + 1)
    except (OSError, ValueError) as error:
        raise _file_refusal(
            IssueKind.UNREADABLE, f"the file cannot be read ({type(error).__name__})"
        ) from error
    if len(data) > LIMITS_FILE_MAX_BYTES:
        raise _file_refusal(
            IssueKind.MALFORMED_ROW, f"the file is larger than {LIMITS_FILE_MAX_BYTES} bytes"
        )
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise _file_refusal(IssueKind.PARSE, "the file is not UTF-8 text") from error
    try:
        document = json.loads(
            text,
            parse_float=Decimal,
            parse_constant=_refuse_constant,
            object_pairs_hook=_unique_object,
        )
    except (ValueError, RecursionError) as error:
        raise _file_refusal(
            IssueKind.PARSE, "the file is not strict JSON (no NaN, no infinity, no repeated key)"
        ) from error
    if type(document) is not dict:
        raise _file_refusal(
            IssueKind.MALFORMED_ROW, "the file holds one JSON object of key -> value"
        )
    return MappingProxyType(document)


def _limit_key(name: str, registry: Registry) -> AnyKey:
    if not name.startswith(LIMIT_PREFIX):
        raise single_issue(
            IssueKind.UNKNOWN_KEY, name, "only a risk.limits.* key of the registry is set here"
        )
    return registry.resolve(name)


def _no_number(_value: object) -> Never:
    raise TypeError("a JSON number in a value that is not a number")


def _value_json(key: AnyKey, raw: object) -> str:
    """The registry's JSON text of ``raw`` for ``key``: a number is a decimal string in the file
    (a whole number for an int key); anything else is the registry's own form, unchanged."""
    if key.type_name in _NUMBER_TYPES:
        whole = key.type_name != "decimal"
        if type(raw) is not str:
            raise single_issue(
                IssueKind.WRONG_TYPE,
                key.name,
                f"a number is written as a string such as {_WHOLE_EXAMPLE if whole else _EXAMPLE}"
                " (never a JSON number)",
            )
        if not whole:
            return json.dumps(raw)
        if not raw.isascii() or not raw.isdigit() or len(raw) > _WHOLE_TEXT_MAX_DIGITS:
            raise single_issue(
                IssueKind.WRONG_TYPE,
                key.name,
                f"a whole number is written as a string of digits such as {_WHOLE_EXAMPLE}",
            )
        return str(int(raw))
    try:
        return json.dumps(raw, default=_no_number)
    except TypeError as error:
        raise single_issue(
            IssueKind.WRONG_TYPE, key.name, "not the registry's form of this key"
        ) from error


def overlay_limits(
    values: Mapping[str, object], document: Mapping[str, object], registry: Registry
) -> dict[str, object]:
    """``values`` (the keys in force) with every key of ``document`` laid over them.

    Each key must be a ``risk.limits.*`` key of ``registry``; each value is validated by the
    registry's strict type and checks; then the cross-key rules of the configuration
    (``trader.config.consistency``: the ordering rules of the hard limits) judge the result.
    Every problem is collected.

    Raises:
        ConfigError: one issue per refused key or broken rule; each names its key, none its value.
    """
    issues: list[ConfigIssue] = []
    merged = dict(values)
    for name, raw in document.items():
        try:
            key = _limit_key(name, registry)
            merged[key.name] = registry.parse_value(key, _value_json(key, raw))
        except ConfigError as error:
            issues.extend(error.issues)
    if not issues:
        issues.extend(check_consistency(merged))
    if issues:
        raise ConfigError(issues)
    return merged


# ---------------------------------------------------------------------------------------------
# His ceilings as bounds (AMENDMENT 8 M1; --limits may only tighten on top of them)
# ---------------------------------------------------------------------------------------------


def _whole(value: object) -> int | None:
    if type(value) is not Decimal or not value.is_finite() or value != value.to_integral_value():
        return None
    return int(value)


def _finite(value: object) -> Decimal | None:
    return value if type(value) is Decimal and value.is_finite() else None


def ceiling_bounds(view: CeilingView) -> Mapping[str, CeilingBound] | None:
    """The bound each of his ceilings puts on a ``risk.limits.*`` key (AMENDMENT 8 M1): the four
    decimal ceilings and the two whole ones on their keys, LEVERAGE on every family's cap too
    (D11), MARGIN_MODE on the allowed margin types, his allowed families, his liquidity numbers,
    and the spread of each family he allows. None when the view is not well formed (a ceiling
    or a liquidity number that is not a finite Decimal, a whole ceiling with a fraction, a
    listing cooldown that is not an exact non-negative int, no spread for an allowed family): it
    is then no bound at all, never a favourable one (the engine refuses such a view too).
    """
    if type(view) is not CeilingView or type(view.liquidity) is not LiquidityLimits:
        return None
    bounds: dict[str, CeilingBound] = {}
    for ceiling, key in _DECIMAL_CEILING_KEYS:
        value = _finite(view.values.get(ceiling))
        if value is None:
            return None
        bounds[key] = CeilingBound(value, ceiling.value)
    for ceiling, key in _WHOLE_CEILING_KEYS:
        whole = _whole(view.values.get(ceiling))
        if whole is None:
            return None
        bounds[key] = CeilingBound(whole, ceiling.value)
    leverage = bounds[LIMIT_PREFIX + "max_leverage"]
    for family in LIMIT_FAMILIES:
        bounds[family_key(family, "max_leverage")] = leverage
    mode = view.values.get(CeilingKey.MARGIN_MODE)
    if type(mode) is not MarginMode:
        return None
    bounds[_MARGIN_TYPES_KEY] = CeilingBound(
        (MarginType(mode.value),), CeilingKey.MARGIN_MODE.value
    )
    allowed = tuple(view.allowed_families)
    bounds[_FAMILIES_KEY] = CeilingBound(allowed, "allowed_families")
    liquid = _liquidity_bounds(view.liquidity, allowed)
    if liquid is None:
        return None
    bounds.update(liquid)
    return MappingProxyType(bounds)


def _liquidity_bounds(
    liquidity: LiquidityLimits, allowed: tuple[ContractFamily, ...]
) -> dict[str, CeilingBound] | None:
    """The bounds of his liquidity numbers and of the spread of each family he allows; None when
    one is not well formed (see ``ceiling_bounds``)."""
    volume = _finite(liquidity.min_quote_volume_24h)
    share = _finite(liquidity.max_notional_share_of_volume_24h)
    cooldown = liquidity.new_listing_cooldown_hours
    if volume is None or share is None or type(cooldown) is not int or cooldown < 0:
        return None
    bounds = {
        LIMIT_PREFIX + name: CeilingBound(value, f"liquidity.{name}")
        for name, value in (
            ("min_quote_volume_24h", volume),
            ("max_notional_share_of_volume_24h", share),
            ("new_listing_cooldown_hours", cooldown),
        )
    }
    for family in allowed:
        spread = _finite(liquidity.max_spread_bps.get(family))
        if spread is None:
            return None
        bounds[family_key(family, "max_spread_bps")] = CeilingBound(
            spread, f"liquidity.max_spread_bps.{family.value}"
        )
    return bounds


def _number(value: object) -> Fraction | None:
    if type(value) is int:
        return Fraction(value)
    finite = _finite(value)
    return None if finite is None else Fraction(finite)


def _looser(direction: LimitDirection, value: object, bound: object) -> bool:
    """True when ``value`` allows more than ``bound`` in ``direction``; a pair that cannot be
    compared counts as looser (fail closed)."""
    if direction is LimitDirection.SUBSET_IS_TIGHTER:
        return not (type(value) is tuple and type(bound) is tuple and set(value) <= set(bound))
    mine, his = _number(value), _number(bound)
    if mine is None or his is None:
        return True
    if direction is LimitDirection.LOWER_IS_TIGHTER:
        return mine > his
    if direction is LimitDirection.HIGHER_IS_TIGHTER:
        return mine < his
    return True


def above_ceilings(limits: RiskLimitSet, bounds: Mapping[str, CeilingBound]) -> tuple[str, ...]:
    """The keys of ``limits`` that allow more than his ceiling, in ``LIMIT_KEYS`` order."""
    values = limits.to_values()
    return tuple(
        key
        for key in LIMIT_KEYS
        if key in bounds and _looser(LIMIT_DIRECTIONS[key], values[key], bounds[key].value)
    )


def _ceiling_refusals(
    above: tuple[str, ...], document: Mapping[str, object], bounds: Mapping[str, CeilingBound]
) -> list[ConfigIssue]:
    return [
        ConfigIssue(
            IssueKind.CLASS_VIOLATION,
            key,
            f"looser than his {bounds[key].ceiling} ceiling; --limits may only tighten on top of "
            "his ceilings, and only the safe box changes a ceiling",
        )
        for key in above
        if key in document
    ]


# ---------------------------------------------------------------------------------------------
# The command
# ---------------------------------------------------------------------------------------------


def usage_lines() -> tuple[str, ...]:
    """The ``risk`` commands, for a usage message."""
    pad = " " * USAGE_COLUMN
    return (
        f"  {GROUP} {COMMAND_LIMITS} [{FLAG_LIMITS} FILE] [{FLAG_JSON}]",
        pad + "the limit set in force, the M77 block, his ceilings and the guard steps (no key);",
        pad + "--limits FILE lays your key -> decimal string file over the defaults (tighten only)",
        f"  {GROUP} {COMMAND_CHECK} --intent FILE [--limits FILE] [--book FILE]",
        pad + "[--equity USD] [--mode PAPER|SIMULATION] [--wait-s N] (offline dry run)",
    )


def parse_limits_arguments(args: Sequence[str]) -> LimitsArguments:
    """``[--limits FILE] [--json]``, each at most once; ``--limits=FILE`` works too.

    Raises:
        RiskUsageError: an unknown or repeated flag, a missing or empty FILE (a flag where FILE
            should be counts as missing: write ``--limits=FILE`` for a file named like a flag), a
            positional word.
    """
    limits_file: str | None = None
    as_json = False
    seen: set[str] = set()
    index = 0
    while index < len(args):
        name, equals, inline = args[index].partition("=")
        if name in seen:
            raise RiskUsageError
        seen.add(name)
        if name == FLAG_JSON and not equals:
            as_json = True
        elif name == FLAG_LIMITS:
            if not equals:
                index += 1
                if index >= len(args) or args[index].startswith(_FLAG_MARK):
                    raise RiskUsageError
                inline = args[index]
            if not inline:
                raise RiskUsageError
            limits_file = inline
        else:
            raise RiskUsageError
        index += 1
    return LimitsArguments(limits_file=limits_file, as_json=as_json)


def _check_equity(text: str | None) -> Decimal | None:
    if text is None:
        return None
    if len(text) > _EQUITY_TEXT_MAX_CHARS or _EQUITY_TEXT.fullmatch(text) is None:
        raise RiskUsageError
    equity = Decimal(text)
    if not equity.is_finite() or equity <= 0:
        raise RiskUsageError
    return equity


def parse_check_arguments(args: Sequence[str]) -> CheckArguments:
    """R12 check options, each once; validate everything before a file or runtime is read.

    ``--mode`` never admits LIVE or BACKTEST. Equity is positive finite decimal text, and the
    public-data wait is a whole second in 1..600. Both separated and equals flag forms work.
    """
    values: dict[str, str] = {}
    index = 0
    while index < len(args):
        name, equals, value = args[index].partition("=")
        if name not in _CHECK_FLAGS or name in values:
            raise RiskUsageError
        if not equals:
            index += 1
            if index >= len(args) or args[index].startswith(_FLAG_MARK):
                raise RiskUsageError
            value = args[index]
        if not value:
            raise RiskUsageError
        values[name] = value
        index += 1
    if "--intent" not in values:
        raise RiskUsageError
    equity = _check_equity(values.get("--equity"))
    mode_text = values.get("--mode")
    if mode_text is not None and mode_text not in {RiskBook.PAPER.value, RiskBook.SIMULATION.value}:
        raise RiskUsageError
    wait_text = values.get("--wait-s", str(DEFAULT_CHECK_WAIT_S))
    if (
        not wait_text.isascii()
        or not wait_text.isdecimal()
        or len(wait_text) > _WAIT_TEXT_MAX_DIGITS
    ):
        raise RiskUsageError
    wait_s = int(wait_text)
    if not 1 <= wait_s <= MAX_CHECK_WAIT_S:
        raise RiskUsageError
    return CheckArguments(
        intent_file=values["--intent"],
        limits_file=values.get("--limits"),
        book_file=values.get("--book"),
        equity=equity,
        mode=None if mode_text is None else RiskBook(mode_text),
        wait_s=wait_s,
    )


def _outside(values: Mapping[str, object]) -> tuple[tuple[str, object], ...]:
    known = frozenset(LIMIT_KEYS)
    return tuple(
        (key, value)
        for key, value in values.items()
        if key.startswith(LIMIT_PREFIX) and key not in known
    )


def _read_copy(wiring: LimitsWiring, limits: RiskLimitSet) -> tuple[CeilingCopy | None, str | None]:
    try:
        copy = wiring.ceiling_copy(limits)
    except GuardUnavailable as error:
        return None, f"not read: no view of his ceilings ({type(error).__name__})"
    if (
        type(copy) is not CeilingCopy
        or type(copy.ceilings) is not CeilingView
        or type(copy.steps) is not PaperSteps
    ):
        return None, "not read: the answer was not a view of his ceilings and steps"
    return copy, None


def _user_set(
    values: Mapping[str, object], document: Mapping[str, object]
) -> tuple[RiskLimitSet, dict[str, object]]:
    """The USER_SET limit set of ``document`` laid over ``values``, and the merged values.

    Raises:
        ConfigError: a key, a value or a rule is refused (``overlay_limits``).
    """
    merged = overlay_limits(values, document, default_registry())
    try:
        limits = RiskLimitSet.from_values(merged, status=LimitSetStatus.USER_SET)
    except ValueError as error:
        # The registry's checks above apply the same definitions; this is the last wall.
        raise single_issue(
            IssueKind.INVALID_VALUE,
            LIMIT_PREFIX + "*",
            "the limit set refuses these values (a range or an ordering rule)",
        ) from error
    return limits, merged


def _refused(ctx: RiskConsole, issues: Sequence[ConfigIssue]) -> int:
    for line in refusal_lines(issues):
        ctx.err.line(line)
    return EXIT_USAGE


def _limits(ctx: RiskConsole, wiring: LimitsWiring, arguments: LimitsArguments) -> int:
    """Build the set in force, read his ceilings for it, check a file against them, report.

    A --limits file is judged in two steps: the registry's types and rules first, then (with his
    ceilings read for the set it gives) tighten only: a key of the file that allows more than his
    ceiling is refused (SYS.CLASS_VIOLATION, AMENDMENT 8 R12 and A6).
    """
    try:
        values: Mapping[str, object] = dict(wiring.limit_values())
        limits = RiskLimitSet.from_values(values, status=LimitSetStatus.REGISTRY_DEFAULT)
    except (ConfigError, ValueError) as error:
        ctx.err.line(
            f"error: the limit set of the registry cannot be built ({type(error).__name__}); "
            "nothing was shown"
        )
        return EXIT_NOT_RUN
    document: Mapping[str, object] | None = None
    if arguments.limits_file is not None:
        try:
            document = read_limits_file(Path(arguments.limits_file))
            limits, values = _user_set(values, document)
        except ConfigError as error:
            return _refused(ctx, error.issues)
    copy, note = _read_copy(wiring, limits)
    bounds = None if copy is None else ceiling_bounds(copy.ceilings)
    if copy is not None and bounds is None:
        note = "his ceilings are not well formed: nothing was checked against them"
    above = () if bounds is None else above_ceilings(limits, bounds)
    if document is not None and bounds is not None:
        refused = _ceiling_refusals(above, document, bounds)
        if refused:
            return _refused(ctx, refused)
    report = LimitsReport(
        limits=limits,
        outside=_outside(values),
        from_file=document is not None,
        copy=copy,
        copy_note=note,
        steps_sha256=None if copy is None else steps_sha256(copy.steps),
        checked=bounds is not None,
        above=above,
    )
    for line in limits_json(report) if arguments.as_json else limits_lines(report):
        ctx.out.line(line)
    return EXIT_OK if report.checked else EXIT_UNVERIFIED


def _scenario_json(path: str) -> str:
    with Path(path).open("rb") as stream:
        body = stream.read(LIMITS_FILE_MAX_BYTES + 1)
    if len(body) > LIMITS_FILE_MAX_BYTES:
        raise ValueError("scenario file exceeds its bound")
    return body.decode("utf-8-sig")


def _static_decimal(value: object) -> Decimal:
    if (
        type(value) is not str
        or len(value) > DECIMAL_MAX_DIGITS + DECIMAL_MAX_EXPONENT + 3
        or _STATIC_DECIMAL_TEXT.fullmatch(value) is None
    ):
        raise ValueError("static financial fields are bounded decimal strings")
    number = Decimal(value)
    parts = number.as_tuple()
    if len(parts.digits) > DECIMAL_MAX_DIGITS or abs(int(parts.exponent)) > DECIMAL_MAX_EXPONENT:
        raise ValueError("static financial fields exceed decimal bounds")
    return number


def _static_row(raw: object) -> VirtualStaticPosition:
    fields = {
        "held",
        "contract_size",
        "margin_usd_price",
        "predicted_funding_rate",
        "last_funding_rate",
    }
    if type(raw) is not dict or set(raw) != fields or type(raw["held"]) is not dict:
        raise ValueError("a static row has its explicit native fields")
    held_raw = raw["held"]
    # Account DTOs accept native Decimal values. The file boundary accepts decimal strings only.
    held_numbers = {
        "quantity",
        "entry_price",
        "mark_price",
        "unrealized_pnl",
        "isolated_wallet",
        "liquidation_price",
        "stop_price",
    }
    for name in held_numbers & held_raw.keys():
        if held_raw[name] is not None:
            _static_decimal(held_raw[name])
    values: dict[str, Decimal | None] = {}
    for name in fields - {"held"}:
        value = raw[name]
        if value is None and name == "contract_size":
            values[name] = None
        elif type(value) is str:
            values[name] = _static_decimal(value)
        else:
            raise ValueError("static financial fields are decimal strings")
    # JSON mode validates enum strings; Decimal fields retain their explicit spelling.
    account_row = HeldPosition.model_validate_json(json.dumps(held_raw))
    return VirtualStaticPosition(
        held=account_row,
        contract_size=values["contract_size"],
        margin_usd_price=cast("Decimal", values["margin_usd_price"]),
        predicted_funding_rate=cast("Decimal", values["predicted_funding_rate"]),
        last_funding_rate=cast("Decimal", values["last_funding_rate"]),
    )


def read_book_file(path: str) -> tuple[VirtualStaticPosition, ...]:
    """Strict explicit static rows, not intents or a donated account snapshot."""
    raw = json.loads(
        _scenario_json(path), object_pairs_hook=_unique_object, parse_constant=_refuse_constant
    )
    if type(raw) is not list or len(raw) > MAX_STATIC_POSITIONS:
        raise ValueError("a book is a bounded array of explicit static rows")
    return tuple(_static_row(row) for row in raw)


def _check_request(arguments: CheckArguments) -> CheckRequest:
    intent = parse_intent_json(_scenario_json(arguments.intent_file))
    # A LIVE input is refused even when a --mode override was supplied.
    if intent.book not in _OFFLINE_BOOKS:
        raise ValueError("risk check supports PAPER and SIMULATION only")
    if arguments.mode is not None:
        raw = json.loads(intent.model_dump_json())
        raw["book"] = arguments.mode.value
        intent = parse_intent_json(json.dumps(raw))
    document = (
        {} if arguments.limits_file is None else read_limits_file(Path(arguments.limits_file))
    )
    limits, _values = _user_set(registry_limit_values(default_registry()), document)
    copy = offline_ceiling_copy(limits)
    bounds = ceiling_bounds(copy.ceilings)
    if bounds is None or above_ceilings(limits, bounds):
        raise ValueError("the limit overlay exceeds the offline ceiling copy")
    return CheckRequest(
        intent=intent,
        limits_document=MappingProxyType(dict(document)),
        static_positions=() if arguments.book_file is None else read_book_file(arguments.book_file),
        equity=arguments.equity,
        wait_s=arguments.wait_s,
    )


def _check(ctx: RiskConsole, wiring: LimitsWiring, arguments: CheckArguments) -> int:
    # Parse every user file before any runtime/transport is constructed.
    try:
        request = _check_request(arguments)
    except (OSError, UnicodeError, ValueError, ValidationError, ConfigError):
        ctx.err.line("error: risk check scenario refused; file contents were not echoed")
        return EXIT_USAGE
    from trader.admin.ctl.risk_wiring import (  # noqa: PLC0415 - public route only
        BinanceRiskWiring,
        CheckResult,
    )

    selected = wiring if callable(getattr(wiring, "check", None)) else BinanceRiskWiring()
    result = asyncio.run(selected.check(request))  # type: ignore[union-attr]
    if not isinstance(result, CheckResult):
        raise TypeError("the check wiring must return a computed preview report")
    for line in check_lines(result):
        ctx.out.line(line)
    return result.exit_code


def _plan(ctx: RiskConsole, wiring: LimitsWiring, args: Sequence[str]) -> Callable[[], int]:
    """The action that ``args`` ask for, with its arguments already checked.

    Raises:
        RiskUsageError: no such command, or the arguments do not fit it.
    """
    command, rest = (args[0], args[1:]) if args else ("", ())
    if command == COMMAND_LIMITS:
        arguments = parse_limits_arguments(rest)
        return lambda: _limits(ctx, wiring, arguments)
    if command == COMMAND_CHECK:
        check_arguments = parse_check_arguments(rest)
        return lambda: _check(ctx, wiring, check_arguments)
    raise RiskUsageError


def run_risk(ctx: RiskConsole, wiring: LimitsWiring, args: Sequence[str]) -> int:
    """Run ``risk <command> ...`` (``args`` are the words after ``risk``).

    Returns the exit code of ``trader.admin.ctl.exit_codes``. A usage error prints the usage to
    stderr and returns 2 without touching the wiring and without echoing what was typed. An
    unexpected fault is a message with its type name and the code 4, never a traceback.
    """
    try:
        action = _plan(ctx, wiring, args)
    except RiskUsageError:
        for line in usage_lines():
            ctx.err.line(line)
        return EXIT_USAGE
    try:
        return action()
    except Exception as error:  # noqa: BLE001
        # Anything unforeseen: the message may hold a value, so only its type name is shown.
        ctx.err.line(f"error: unexpected {type(error).__name__}; nothing was stored or sent")
        return EXIT_NOT_RUN


def main(argv: Sequence[str] | None = None) -> int:
    """The route of ``python -m trader.admin.ctl risk ...``: no Vault or credential read.

    Builds two masked output streams over ``sys.stdout`` and ``sys.stderr`` (``StreamConsole``)
    and the production wiring (``OfflineLimitsWiring``: the registry's limit set and core's
    offline ceiling copy; the safe-box mirror replaces the copy once SI9's client exists), then
    runs ``run_risk``. The check route lazily builds public adapters and an ephemeral native
    account; the limits route remains local. ``argv`` starts with ``risk``
    (None means ``sys.argv[1:]``); anything else gets the usage of this group and 2.
    ``trader.admin.ctl.entry.main`` routes the group here; ``__main__`` may route it here before
    it imports ``entry`` (lead decision D-R12-2).
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    console = StreamConsole(out=StreamSink(sys.stdout), err=StreamSink(sys.stderr))
    if arguments[:1] != [GROUP]:
        for line in usage_lines():
            console.err.line(line)
        return EXIT_USAGE
    return run_risk(console, OfflineLimitsWiring(), arguments[1:])
