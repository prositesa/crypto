"""His ceilings and his other class-H numbers: the ceiling store of sbox.db (task SI7).

Owner document: .cache/si-design/PLAN.md task SI7 ("the ceiling store and his other numbers:
    versioned, hashed, with history; written only by web.sock actions; a receipt for each change;
    a Save rebinds consent.ceiling_set_sha256 in the same sbox.db transaction (CA-05)"), 4.8 (row
    :170's Save: old and new values, one confirmation, applies at once in both directions), 6.A
    section 2 (CeilingView; his numbers, the guard constants) and 6.B section 4 (LiveGate (3):
    CeilingView.sha256 == GuardFacts.ceiling_set_sha256 == the consent record's hash).

The store is the guard's ONE production source of his hard limits: sbox composes the guard's
CeilingView from ``CeilingStore.current`` and nothing else. Version 1 is seeded once from the image
defaults (data/ceilings.default.json and data/numbers.default.json, actor SYSTEM_DEFAULTS). Every
later version is his Save on the safe-box page (actor HUMAN_SAFEBOX), written with its CEILING_SET
ledger row in one transaction by consent/live.py, which rebinds the consent and queues the receipt
in that same transaction. At every start each stored version is checked against its CEILING_SET
row of the hash-chained ledger (the notary): a version with no matching row (a raised ceiling with
no consent record of his) refuses the start (``CeilingError``), so it never reaches the guard.
Each version keeps the guard constants it was hashed with (f_v, m_min, band_tol,
slippage_allowance), and is attested against that stored copy: a release that changes a constant
never makes his stored versions unattested. When the image's constants differ from those of the
version in force, ``release`` writes a SYSTEM_RELEASE version (his numbers unchanged, the image's
constants) inside consent/live.py's start transaction, which also voids his LIVE consent (a new GO
LIVE press binds the new hash) and queues the release notice.
Image hard limits bound even his Save (``HARD_LIMITS``): loss fractions in (0, 1], leverage a whole
number up to HARD_LEVERAGE_MAX, ISOLATED margin only, families only the futures families built.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Final

from trader_safebox import wire
from trader_safebox.guard.accounting import HARD_LEVERAGE_MAX
from trader_safebox.guard.money import GuardInputError
from trader_safebox.guard.rules import FUTURES_FAMILIES, CeilingDefaults, parse_ceiling_defaults
from trader_safebox.guard.steps import strict_json
from trader_safebox.ledger import GENESIS, Ledger, LedgerKind, LedgerTransaction, LedgerTx
from trader_safebox.vault.clock import Clock
from trader_safebox.wire import (
    BandToleranceRule,
    CeilingKey,
    CeilingView,
    Family,
    LiquidityLimits,
    MarginMode,
    Venue,
)

DATA: Final = Path(__file__).resolve().parents[1] / "data"
NUMBERS_FORMAT: Final = 1
DECIMAL_TEXT_MAX: Final = 32
COOLDOWN_MAX_H: Final = 24 * 365
CHARTER_DEFAULT_BYTES: Final = 3 * 1024
CHARTER_MIN_BYTES: Final = 1024
CHARTER_MAX_BYTES: Final = 16 * 1024
# Existing strict int_key / I-JSON interoperability bound, not a new policy ceiling.
KEY_INTAKE_MAX_INT: Final = (1 << 53) - 1
ACTOR_DEFAULTS: Final = "SYSTEM_DEFAULTS"
ACTOR_HIM: Final = "HUMAN_SAFEBOX"
ACTOR_RELEASE: Final = "SYSTEM_RELEASE"
FRACTION_KEYS: Final = frozenset(
    {
        CeilingKey.RISK_PER_TRADE,
        CeilingKey.DAILY_LOSS,
        CeilingKey.DRAWDOWN_FLATTEN,
        CeilingKey.TOTAL_LOSS,
        CeilingKey.FAST_DAILY_LOSS,
    }
)
WHOLE_KEYS: Final = frozenset(
    {
        CeilingKey.DRAWDOWN_REST_S,
        CeilingKey.LEVERAGE,
        CeilingKey.LIQ_BUFFER_MULT,
        CeilingKey.OPEN_POSITIONS,
    }
)
LOOSER_WHEN_HIGHER: Final = frozenset(
    {
        CeilingKey.RISK_PER_TRADE,
        CeilingKey.DAILY_LOSS,
        CeilingKey.DRAWDOWN_FLATTEN,
        CeilingKey.TOTAL_LOSS,
        CeilingKey.FAST_DAILY_LOSS,
        CeilingKey.LEVERAGE,
        CeilingKey.OPEN_POSITIONS,
    }
)
"""A higher value of these widens what the bot may do; for the other whole keys (the rest after a
drawdown, the liquidation buffer) a LOWER value is the looser one."""
HARD_LIMITS: Final = MappingProxyType(
    {
        CeilingKey.LEVERAGE: (Decimal(1), Decimal(HARD_LEVERAGE_MAX)),
        CeilingKey.LIQ_BUFFER_MULT: (Decimal(1), Decimal(100)),
        CeilingKey.OPEN_POSITIONS: (Decimal(1), Decimal(100)),
        CeilingKey.DRAWDOWN_REST_S: (Decimal(0), Decimal(30 * 86_400)),
    }
)
"""The image's own bounds of the whole keys; every fraction key lies in (0, 1]."""


class CeilingError(ValueError):
    """A refused set of numbers, or a stored version the notary does not attest."""


class Direction(StrEnum):
    """What a Save did to the bot's room, for the receipt (it applies at once either way)."""

    SEED = "SEED"
    SAME = "SAME"
    TIGHTER = "TIGHTER"
    LOOSER = "LOOSER"
    MIXED = "MIXED"
    RELEASE = "RELEASE"
    """A release changed the guard constants; his numbers are unchanged (actor SYSTEM_RELEASE)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueKeyIntakePolicy:
    """Four HUMAN-owned values; this DATA grants no device or activation authority."""

    ttl_s: int
    max_per_10min: int
    max_failures: int
    lockout_s: int

    def __post_init__(self) -> None:
        _check_key_intake(self)


def _check_key_intake(policy: VenueKeyIntakePolicy) -> None:
    if any(
        type(value) is not int or not 1 <= value <= KEY_INTAKE_MAX_INT
        for value in (policy.ttl_s, policy.max_per_10min, policy.max_failures, policy.lockout_s)
    ):
        raise CeilingError("venue key intake policy holds four positive I-JSON integers")


def _key_intake_int(value: object) -> int:
    if type(value) is not int or not 1 <= value <= KEY_INTAKE_MAX_INT:
        raise CeilingError("venue key intake policy holds positive I-JSON integers")
    return value


def _key_intake_from(value: object) -> VenueKeyIntakePolicy:
    if not isinstance(value, dict) or set(value) != {
        "ttl_s",
        "max_per_10min",
        "max_failures",
        "lockout_s",
    }:
        raise CeilingError("venue key intake policy holds exactly its four values")
    return VenueKeyIntakePolicy(
        ttl_s=_key_intake_int(value["ttl_s"]),
        max_per_10min=_key_intake_int(value["max_per_10min"]),
        max_failures=_key_intake_int(value["max_failures"]),
        lockout_s=_key_intake_int(value["lockout_s"]),
    )


def _key_intake_document(policy: VenueKeyIntakePolicy) -> dict[str, int]:
    return {
        "ttl_s": policy.ttl_s,
        "max_per_10min": policy.max_per_10min,
        "max_failures": policy.max_failures,
        "lockout_s": policy.lockout_s,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class CeilingSet:
    """His numbers as he edits them on the safe-box page (the guard constants are the image's)."""

    values: Mapping[CeilingKey, Decimal | MarginMode]
    gap_budget_on: bool
    liquidity: LiquidityLimits
    max_slippage_bps: Mapping[Family, Decimal]
    allowed_families: tuple[Family, ...]
    # None preserves an older canonical document exactly; its effective default is 3 KiB.
    brain_charter_max_bytes: int | None = None
    # None preserves the exact legacy document; effective policy comes from this image.
    venue_key_intake: VenueKeyIntakePolicy | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Saved:
    """One Save: the views before and after, and its direction (for the receipt)."""

    old: CeilingView
    new: CeilingView
    direction: Direction


def _decimal(value: object, name: str) -> Decimal:
    if type(value) is not str or not value or len(value) > DECIMAL_TEXT_MAX:
        raise CeilingError(f"{name} is a decimal string")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise CeilingError(f"{name} is not a decimal") from None
    if not number.is_finite():
        raise CeilingError(f"{name} is not finite")
    return number


def _family_map(table: object, name: str) -> Mapping[Family, Decimal]:
    names = {family.value for family in FUTURES_FAMILIES}
    if not isinstance(table, dict) or set(table) != names:
        raise CeilingError(f"{name} holds exactly one value per built family")
    found: dict[Family, Decimal] = {}
    for family in sorted(FUTURES_FAMILIES):
        value = _decimal(table[family.value], f"{name} {family.value}")
        if value <= 0:
            raise CeilingError(f"{name} {family.value} is above zero")
        found[family] = value
    return MappingProxyType(found)


def _check_values(values: Mapping[CeilingKey, Decimal | MarginMode]) -> None:
    if set(values) != set(CeilingKey):
        raise CeilingError("values holds exactly the ten ceiling keys")
    for key, value in values.items():
        if key is CeilingKey.MARGIN_MODE:
            if value is not MarginMode.ISOLATED:
                raise CeilingError("MARGIN_MODE is ISOLATED")
            continue
        if not isinstance(value, Decimal) or not value.is_finite():
            raise CeilingError(f"{key.value} is a decimal")
        if key in FRACTION_KEYS and not Decimal(0) < value <= Decimal(1):
            raise CeilingError(f"{key.value} lies in (0, 1]")
        if key in WHOLE_KEYS:
            low, high = HARD_LIMITS[key]
            if value != value.to_integral_value() or not low <= value <= high:
                raise CeilingError(f"{key.value} is a whole number in [{low}, {high}]")


def _check_liquidity(liquidity: LiquidityLimits) -> None:
    if liquidity.min_quote_volume_24h < 0:
        raise CeilingError("min_quote_volume_24h is not negative")
    if not Decimal(0) < liquidity.max_notional_share_of_volume_24h <= Decimal(1):
        raise CeilingError("max_notional_share_of_volume_24h lies in (0, 1]")
    if type(liquidity.new_listing_cooldown_hours) is not int or not (
        0 <= liquidity.new_listing_cooldown_hours <= COOLDOWN_MAX_H
    ):
        raise CeilingError("new_listing_cooldown_hours is a whole number of hours")


def check(numbers: CeilingSet) -> CeilingSet:
    """The image's hard limits; any value outside them refuses the whole set."""
    _check_values(numbers.values)
    if type(numbers.gap_budget_on) is not bool:
        raise CeilingError("gap_budget is true or false")
    cap = numbers.brain_charter_max_bytes
    if cap is not None and (
        type(cap) is not int or not CHARTER_MIN_BYTES <= cap <= CHARTER_MAX_BYTES
    ):
        raise CeilingError("brain.charter.max_bytes is a whole number from 1024 to 16384")
    if numbers.venue_key_intake is not None:
        _check_key_intake(numbers.venue_key_intake)
    _check_liquidity(numbers.liquidity)
    for name, table in (
        ("max_spread_bps", numbers.liquidity.max_spread_bps),
        ("max_slippage_bps", numbers.max_slippage_bps),
    ):
        if set(table) != set(FUTURES_FAMILIES) or any(v <= 0 for v in table.values()):
            raise CeilingError(f"{name} holds a positive value per built family")
    families = numbers.allowed_families
    if len(set(families)) != len(families) or not set(families) <= FUTURES_FAMILIES:
        raise CeilingError("allowed_families are distinct built families")
    return numbers


def parse_numbers(values: object, gap_budget: object, document: bytes) -> CeilingSet:
    """His numbers: the ten values and the gap flag beside data/numbers.default.json's form."""
    try:
        loaded = strict_json(document)
    except GuardInputError as exc:
        raise CeilingError(str(exc)) from None
    expected = {"format", "document", "liquidity", "max_slippage_bps", "allowed_families"}
    if (
        set(loaded)
        not in (
            expected,
            expected | {"brain_charter_max_bytes"},
            expected | {"venue_key_intake"},
            expected | {"brain_charter_max_bytes", "venue_key_intake"},
        )
        or loaded["format"] != NUMBERS_FORMAT
    ):
        raise CeilingError("numbers.default.json has exactly its format-1 fields")
    return _numbers(values, gap_budget, loaded)


def _numbers(values: object, gap_budget: object, loaded: Mapping[str, object]) -> CeilingSet:
    charter_limit: int | None = None
    if "brain_charter_max_bytes" in loaded:
        raw_charter_limit = loaded["brain_charter_max_bytes"]
        if type(raw_charter_limit) is not int:
            raise CeilingError("brain.charter.max_bytes is a whole number")
        charter_limit = raw_charter_limit
    if not isinstance(values, dict) or set(values) != {key.value for key in CeilingKey}:
        raise CeilingError("values holds exactly the ten ceiling keys")
    parsed: dict[CeilingKey, Decimal | MarginMode] = {}
    for key in CeilingKey:
        raw = values[key.value]
        if key is CeilingKey.MARGIN_MODE:
            if raw != MarginMode.ISOLATED.value:
                raise CeilingError("MARGIN_MODE is ISOLATED")
            parsed[key] = MarginMode.ISOLATED
        else:
            parsed[key] = _decimal(raw, key.value)
    liquidity = loaded.get("liquidity")
    if not isinstance(liquidity, dict) or set(liquidity) != {
        "min_quote_volume_24h",
        "max_notional_share_of_volume_24h",
        "new_listing_cooldown_hours",
        "max_spread_bps",
    }:
        raise CeilingError("liquidity holds exactly its four limits")
    cooldown = liquidity["new_listing_cooldown_hours"]
    if type(cooldown) is not int:
        raise CeilingError("new_listing_cooldown_hours is a whole number")
    families = loaded.get("allowed_families")
    if not isinstance(families, list) or any(type(name) is not str for name in families):
        raise CeilingError("allowed_families is a list of family names")
    try:
        allowed = tuple(Family(name) for name in families)
    except ValueError:
        raise CeilingError("allowed_families names a family that does not exist") from None
    if type(gap_budget) is not bool:
        raise CeilingError("gap_budget is true or false")
    return check(
        CeilingSet(
            values=MappingProxyType(parsed),
            gap_budget_on=gap_budget,
            liquidity=LiquidityLimits(
                min_quote_volume_24h=_decimal(liquidity["min_quote_volume_24h"], "min_quote"),
                max_notional_share_of_volume_24h=_decimal(
                    liquidity["max_notional_share_of_volume_24h"], "max_notional_share"
                ),
                new_listing_cooldown_hours=cooldown,
                max_spread_bps=_family_map(liquidity["max_spread_bps"], "max_spread_bps"),
            ),
            max_slippage_bps=_family_map(loaded.get("max_slippage_bps"), "max_slippage_bps"),
            allowed_families=allowed,
            brain_charter_max_bytes=charter_limit,
            venue_key_intake=(
                _key_intake_from(loaded["venue_key_intake"])
                if "venue_key_intake" in loaded
                else None
            ),
        )
    )


def document_of(numbers: CeilingSet) -> dict[str, object]:
    """His numbers as the canonical object the store keeps (and a Save on web.sock sends)."""
    document: dict[str, object] = {
        "allowed_families": [family.value for family in numbers.allowed_families],
        "gap_budget": numbers.gap_budget_on,
        "liquidity": {
            "max_notional_share_of_volume_24h": str(
                numbers.liquidity.max_notional_share_of_volume_24h
            ),
            "max_spread_bps": {
                family.value: str(value)
                for family, value in sorted(numbers.liquidity.max_spread_bps.items())
            },
            "min_quote_volume_24h": str(numbers.liquidity.min_quote_volume_24h),
            "new_listing_cooldown_hours": numbers.liquidity.new_listing_cooldown_hours,
        },
        "max_slippage_bps": {
            family.value: str(value) for family, value in sorted(numbers.max_slippage_bps.items())
        },
        "values": {key.value: str(value) for key, value in sorted(numbers.values.items())},
    }
    if numbers.brain_charter_max_bytes is not None:
        document["brain_charter_max_bytes"] = numbers.brain_charter_max_bytes
    if numbers.venue_key_intake is not None:
        document["venue_key_intake"] = _key_intake_document(numbers.venue_key_intake)
    return document


def numbers_of(document: Mapping[str, object]) -> CeilingSet:
    """The inverse of ``document_of`` (a Save's args, or a stored row), checked strictly."""
    expected = {
        "allowed_families",
        "gap_budget",
        "liquidity",
        "max_slippage_bps",
        "values",
    }
    if set(document) not in (
        expected,
        expected | {"brain_charter_max_bytes"},
        expected | {"venue_key_intake"},
        expected | {"brain_charter_max_bytes", "venue_key_intake"},
    ):
        raise CeilingError("a ceiling set holds exactly its five parts")
    return _numbers(document["values"], document["gap_budget"], document)


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class GuardConstants:
    """The image's guard constants a ceiling version is hashed with (never his numbers)."""

    f_v: Mapping[Venue, Decimal]
    slippage_allowance: Decimal
    m_min: Decimal
    band_tol: BandToleranceRule


def constants_of(defaults: CeilingDefaults) -> GuardConstants:
    return GuardConstants(
        f_v=defaults.f_v,
        slippage_allowance=defaults.slippage_allowance,
        m_min=defaults.m_min,
        band_tol=defaults.band_tol,
    )


def _constants_document(constants: GuardConstants) -> dict[str, object]:
    return {
        "band_tol": {
            "min_bps": str(constants.band_tol.min_bps),
            "min_ticks": constants.band_tol.min_ticks,
        },
        "f_v": {venue.value: str(value) for venue, value in sorted(constants.f_v.items())},
        "m_min": str(constants.m_min),
        "slippage_allowance": str(constants.slippage_allowance),
    }


def _constants_from(document: object) -> GuardConstants:
    """A stored copy of the constants, checked strictly (CeilingError when out of shape)."""
    if not isinstance(document, dict) or set(document) != {
        "band_tol",
        "f_v",
        "m_min",
        "slippage_allowance",
    }:
        raise CeilingError("stored constants out of shape")
    band, f_v = document["band_tol"], document["f_v"]
    if not isinstance(band, dict) or set(band) != {"min_bps", "min_ticks"}:
        raise CeilingError("stored band_tol out of shape")
    if type(band["min_ticks"]) is not int:
        raise CeilingError("stored band_tol min_ticks is a whole number")
    if not isinstance(f_v, dict) or not set(f_v) <= {venue.value for venue in Venue}:
        raise CeilingError("stored f_v names a venue that does not exist")
    return GuardConstants(
        f_v=MappingProxyType(
            {Venue(name): _decimal(value, f"f_v {name}") for name, value in sorted(f_v.items())}
        ),
        slippage_allowance=_decimal(document["slippage_allowance"], "slippage_allowance"),
        m_min=_decimal(document["m_min"], "m_min"),
        band_tol=BandToleranceRule(
            min_bps=_decimal(band["min_bps"], "band_tol min_bps"), min_ticks=band["min_ticks"]
        ),
    )


def _set_sha256(constants: GuardConstants, numbers: CeilingSet) -> str:
    whole = {"constants": _constants_document(constants), "numbers": document_of(numbers)}
    return hashlib.sha256(_canonical(whole).encode("ascii")).hexdigest()


def ceiling_sha256(numbers: CeilingSet, defaults: CeilingDefaults) -> str:
    """The ceiling-set hash: his numbers and the guard constants, canonical JSON (6.A M5)."""
    return _set_sha256(constants_of(defaults), numbers)


def charter_max_bytes(numbers: CeilingSet) -> int:
    """The original default applies to old documents without changing their bytes or hash."""
    checked = check(numbers)
    value = checked.brain_charter_max_bytes
    return CHARTER_DEFAULT_BYTES if value is None else value


def direction(
    old: CeilingSet, new: CeilingSet, *, image_intake_policy: VenueKeyIntakePolicy | None = None
) -> Direction:
    """TIGHTER, LOOSER, MIXED or SAME, per value against the bot's room."""
    looser = tighter = False

    def compare(before: Decimal, after: Decimal, *, higher_is_looser: bool) -> None:
        nonlocal looser, tighter
        if before == after:
            return
        if (after > before) == higher_is_looser:
            looser = True
        else:
            tighter = True

    for key in CeilingKey:
        before, after = old.values[key], new.values[key]
        if isinstance(before, Decimal) and isinstance(after, Decimal):
            compare(before, after, higher_is_looser=key in LOOSER_WHEN_HIGHER)
    before_intake = (
        old.venue_key_intake if old.venue_key_intake is not None else image_intake_policy
    )
    after_intake = new.venue_key_intake if new.venue_key_intake is not None else image_intake_policy
    if before_intake is None or after_intake is None:
        looser = looser or (before_intake is None and after_intake is not None)
        tighter = tighter or (before_intake is not None and after_intake is None)
    else:
        for before_intake_value, after_intake_value, higher_is_looser in (
            (before_intake.ttl_s, after_intake.ttl_s, True),
            (before_intake.max_per_10min, after_intake.max_per_10min, True),
            (before_intake.max_failures, after_intake.max_failures, True),
            (before_intake.lockout_s, after_intake.lockout_s, False),
        ):
            compare(
                Decimal(before_intake_value),
                Decimal(after_intake_value),
                higher_is_looser=higher_is_looser,
            )
    compare(Decimal(charter_max_bytes(old)), Decimal(charter_max_bytes(new)), higher_is_looser=True)
    if old.gap_budget_on != new.gap_budget_on:
        looser, tighter = (True, tighter) if old.gap_budget_on else (looser, True)
    a, b = old.liquidity, new.liquidity
    compare(a.min_quote_volume_24h, b.min_quote_volume_24h, higher_is_looser=False)
    compare(
        a.max_notional_share_of_volume_24h,
        b.max_notional_share_of_volume_24h,
        higher_is_looser=True,
    )
    compare(
        Decimal(a.new_listing_cooldown_hours),
        Decimal(b.new_listing_cooldown_hours),
        higher_is_looser=False,
    )
    for family in FUTURES_FAMILIES:
        compare(a.max_spread_bps[family], b.max_spread_bps[family], higher_is_looser=True)
        compare(old.max_slippage_bps[family], new.max_slippage_bps[family], higher_is_looser=True)
    added = set(new.allowed_families) - set(old.allowed_families)
    removed = set(old.allowed_families) - set(new.allowed_families)
    looser = looser or bool(added)
    tighter = tighter or bool(removed)
    if looser and tighter:
        return Direction.MIXED
    if looser:
        return Direction.LOOSER
    return Direction.TIGHTER if tighter else Direction.SAME


def image_defaults() -> tuple[CeilingSet, CeilingDefaults]:
    """Version 1's numbers and the guard constants, from the image's data files."""
    try:
        defaults = parse_ceiling_defaults(
            (DATA / "ceilings.default.json").read_bytes(),
            (DATA / "allowlist" / "kraken.json").read_bytes(),
        )
        raw = strict_json((DATA / "ceilings.default.json").read_bytes())
    except GuardInputError as exc:
        raise CeilingError(str(exc)) from None
    guard = raw["guard"]
    gap = guard.get("gap_budget") if isinstance(guard, dict) else None
    numbers = parse_numbers(raw["values"], gap, (DATA / "numbers.default.json").read_bytes())
    return numbers, defaults


_TABLE: Final = (
    "CREATE TABLE IF NOT EXISTS ceiling_set ("
    "version INTEGER PRIMARY KEY, sha256 TEXT NOT NULL, document TEXT NOT NULL, "
    "constants TEXT NOT NULL, actor TEXT NOT NULL, at_ns INTEGER NOT NULL)"
)


def _view(
    numbers: CeilingSet, constants: GuardConstants, *, version: int, sha: str, at_ns: int
) -> CeilingView:
    return CeilingView(
        values=numbers.values,
        liquidity=numbers.liquidity,
        max_slippage_bps=numbers.max_slippage_bps,
        allowed_families=numbers.allowed_families,
        gap_budget_on=numbers.gap_budget_on,
        f_v=constants.f_v,
        slippage_allowance=constants.slippage_allowance,
        m_min=constants.m_min,
        band_tol_bps=constants.band_tol,
        version=version,
        sha256=sha,
        as_of_ns=at_ns,
    )


_Attested = tuple[tuple[CeilingView, CeilingSet], GuardConstants]


def _actor_attested(
    version: int,
    actor: str,
    numbers: CeilingSet,
    constants: GuardConstants,
    before: _Attested | None,
) -> bool:
    """Version 1 is the image defaults; a later one is his Save, or a SYSTEM_RELEASE that keeps
    his numbers exactly and changes only the constants."""
    if version == 1:
        return actor == ACTOR_DEFAULTS
    if actor == ACTOR_HIM:
        return True
    return (
        actor == ACTOR_RELEASE
        and before is not None
        and document_of(before[0][1]) == document_of(numbers)
        and before[1] != constants
    )


class CeilingStore:
    """sbox.db ceiling_set: every version with its hash, its constants and its actor; the newest
    is in force."""

    def __init__(
        self,
        ledger: Ledger,
        clock: Clock,
        *,
        seed: CeilingSet,
        defaults: CeilingDefaults,
    ) -> None:
        self._ledger = ledger
        self._clock = clock
        self._defaults = defaults
        self._image = constants_of(defaults)
        # Read the original manifest-bound image DATA once, before any ledger/actor lock.
        image_numbers, _image_defaults = image_defaults()
        self._image_intake_policy = image_numbers.venue_key_intake
        with ledger.atomic() as tx:
            tx.execute(_TABLE)
            if not tx.execute("SELECT version FROM ceiling_set LIMIT 1"):
                self._write(tx, check(seed), version=1, prev=GENESIS, actor=ACTOR_DEFAULTS,
                            way=Direction.SEED, consent_id="")  # fmt: skip
        self._current, self._constants = self._attested()
        self._pending = self._current

    @property
    def defaults(self) -> CeilingDefaults:
        return self._defaults

    @property
    def release_due(self) -> bool:
        """The image's guard constants differ from those of the version in force."""
        return self._constants != self._image

    def _write(
        self,
        tx: LedgerTx,
        numbers: CeilingSet,
        *,
        version: int,
        prev: str,
        actor: str,
        way: Direction,
        consent_id: str,
    ) -> CeilingView:
        sha = _set_sha256(self._image, numbers)
        at_ns = self._clock.now_utc_ns()
        tx.execute(
            "INSERT INTO ceiling_set (version, sha256, document, constants, actor, at_ns) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (version, sha, _canonical(document_of(numbers)),
             _canonical(_constants_document(self._image)), actor, at_ns),
        )  # fmt: skip
        tx.record(
            LedgerKind.CEILING_SET,
            {
                "version": version,
                "sha256": sha,
                "prev_sha256": prev,
                "actor": actor,
                "direction": way.value,
                "consent_rebound": consent_id,
            },
        )
        return _view(numbers, self._image, version=version, sha=sha, at_ns=at_ns)

    def _attested(self) -> _Attested:
        """Every stored version, each matched by its CEILING_SET ledger row (the notary) and
        hashed with the constants stored beside it."""
        rows = self._ledger.read(
            "SELECT version, sha256, document, constants, actor, at_ns FROM ceiling_set "
            "ORDER BY version"
        )
        notary = [
            (fields.get("version"), fields.get("sha256"), fields.get("actor"))
            for _seq, _kind, fields in self._ledger.timeline((LedgerKind.CEILING_SET,))
        ]
        if len(rows) != len(notary) or not rows:
            raise CeilingError("a ceiling version without its ledger record")
        found: _Attested | None = None
        for expected, (row, attest) in enumerate(zip(rows, notary, strict=True), start=1):
            version, sha, document, stored, actor, at_ns = row
            if not isinstance(document, str) or not isinstance(stored, str):
                raise CeilingError("a ceiling row out of shape")
            if type(at_ns) is not int:
                raise CeilingError("a ceiling row out of shape")
            numbers = numbers_of(json.loads(document))
            constants = _constants_from(json.loads(stored))
            if (
                version != expected
                or (version, sha, actor) != attest
                or _set_sha256(constants, numbers) != sha
                or not _actor_attested(expected, str(actor), numbers, constants, found)
            ):
                raise CeilingError("a ceiling version the notary does not attest")
            view = _view(numbers, constants, version=expected, sha=str(sha), at_ns=at_ns)
            found = ((view, numbers), constants)
        assert found is not None  # noqa: S101 - rows is not empty
        return found

    def release(self, tx: LedgerTx) -> Saved:
        """A SYSTEM_RELEASE version inside ``tx`` (consent/live.py's start transaction, which
        voids his LIVE consent and queues the notice): his numbers in force, hashed with the
        image's constants. Takes effect only after ``committed``."""
        if not self.release_due:
            raise CeilingError("the image's constants are those in force")
        old_view, numbers = self._current
        new_view = self._write(
            tx, numbers, version=old_view.version + 1, prev=old_view.sha256,
            actor=ACTOR_RELEASE, way=Direction.RELEASE, consent_id="",
        )  # fmt: skip
        self._pending = (new_view, numbers)
        return Saved(old=old_view, new=new_view, direction=Direction.RELEASE)

    def current(self) -> CeilingView:
        """The CeilingView in force (the guard's one production source)."""
        return self._current[0]

    def numbers(self) -> CeilingSet:
        return self._current[1]

    def _effective_key_intake(self, numbers: CeilingSet) -> VenueKeyIntakePolicy | None:
        policy = numbers.venue_key_intake
        if policy is None:
            policy = self._image_intake_policy
        if policy is not None:
            _check_key_intake(policy)
        return policy

    def venue_key_intake(self) -> VenueKeyIntakePolicy | None:
        """Current published policy; a legacy document's bytes/hash stay unchanged."""
        return self._effective_key_intake(self._current[1])

    def venue_key_intake_in(self, transaction: LedgerTransaction) -> VenueKeyIntakePolicy | None:
        """Actual committed policy inside the same owned ledger transaction."""
        self._ledger.require_transaction(transaction)
        self._ledger.verify()
        (_view, numbers), _constants = self._attested()
        return self._effective_key_intake(numbers)

    def charter_max_bytes(self) -> int:
        """Current committed SafeBox-owned value; legacy documents retain their old hash."""
        return charter_max_bytes(self._current[1])

    def charter_max_bytes_in(self, transaction: LedgerTransaction) -> int:
        """Attested database value inside the caller's actual owned ledger transaction.

        This deliberately reuses the existing history/notary verifier on the same connection;
        it never starts another transaction or reads the post-COMMIT memory publication.
        """
        self._ledger.require_transaction(transaction)
        self._ledger.verify()
        (view, numbers), _constants = self._attested()
        del view
        return charter_max_bytes(numbers)

    def view_document(self) -> dict[str, object]:
        """One original view and the exact ledger-hashed numbers and constants."""
        view, numbers = self._current
        band = view.band_tol_bps
        if type(band) is not BandToleranceRule:
            raise CeilingError("current ceiling constants unavailable")
        constants = GuardConstants(
            f_v=view.f_v,
            slippage_allowance=view.slippage_allowance,
            m_min=view.m_min,
            band_tol=band,
        )
        if _set_sha256(constants, numbers) != view.sha256:
            raise CeilingError("current ceiling hash differs from its original inputs")
        return {
            "view": json.loads(wire.encode(view)),
            "numbers": document_of(numbers),
            "constants": _constants_document(constants),
        }

    def save(self, tx: LedgerTx, numbers: CeilingSet, *, consent_id: str) -> Saved:
        """His Save inside ``tx`` (consent/live.py's transaction, which also rebinds his consent
        and queues the receipt). Takes effect for the guard only after ``committed``."""
        old_view, old_numbers = self._current
        if numbers.brain_charter_max_bytes is None:
            numbers = replace(numbers, brain_charter_max_bytes=old_numbers.brain_charter_max_bytes)
        if numbers.venue_key_intake is None:
            numbers = replace(numbers, venue_key_intake=old_numbers.venue_key_intake)
        checked = check(numbers)
        if charter_max_bytes(checked) > charter_max_bytes(old_numbers):
            raise CeilingError("brain.charter.max_bytes increase requires B12 latency evidence")
        new_view = self._write(
            tx,
            checked,
            version=old_view.version + 1,
            prev=old_view.sha256,
            actor=ACTOR_HIM,
            way=direction(old_numbers, checked, image_intake_policy=self._image_intake_policy),
            consent_id=consent_id,
        )
        self._pending = (new_view, checked)
        return Saved(
            old=old_view,
            new=new_view,
            direction=direction(
                old_numbers, checked, image_intake_policy=self._image_intake_policy
            ),
        )

    def committed(self) -> None:
        """The transaction of the last ``save`` or ``release`` committed: it is now in force."""
        self._current = self._pending
        self._constants = self._image

    def history(self) -> list[tuple[int, str, str, int]]:
        """(version, sha256, actor, at_ns) of every version, oldest first."""
        rows = self._ledger.read("SELECT version, sha256, actor, at_ns FROM ceiling_set")
        return [(int(str(v)), str(s), str(a), int(str(t))) for v, s, a, t in rows]
