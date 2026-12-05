"""P5 E16 the GO LIVE package: ONE L0-backed function, core's display copy (AMENDMENT 5).

The package shows EXACTLY the eight M§77 items, in this order, with per-venue sub-rows (P5
AMENDMENT 4, C12): the exchange; the masked account (the key id masked, plus the account and key
fingerprints); the balance (reconciled, per asset, total at mark); risk per trade, maximum
exposure and leverage (his ceilings and the current guard steps); the daily loss ceiling and step;
the withdrawal permission from a FRESH read made for this page. Core's reconciliation state is a
labelled core fact beside the items, never a ninth item. While ``phase_gate`` lacks a passed row
for any phase 1..``phase.live_requires`` the function answers ``GoLiveLocked`` ("locked until
all phases pass") and builds no package at all.

The press itself happens on the safe-box page (AMENDMENT 5); there is no typed phrase (AMENDMENT
3, RULES-PRECEDENCE M§77). ``press_blockers`` lists why a press would be refused: recon not MATCH,
a policy profile other than PRODUCTION, a withdrawal permission that is not a fresh OFF. The
SHA-256 of the canonical package is what the consent and the lva_ bind. The safe box's own
package (task SI8) must equal this one (parity test there); nothing here reads the vault or signs.
"""

from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader.config import keys
from trader.config.phase_gate import live_lock_open
from trader_domain.canonical_json import canonical_sha256
from trader_domain.risk_codes import RiskCode
from trader_domain.venues import VenueId

GOLIVE_ITEMS: Final = (
    "exchange",
    "masked_account",
    "balance",
    "risk_per_trade",
    "maximum_exposure",
    "leverage",
    "daily_loss_limit",
    "withdrawal_permission",
)
LOCKED_MESSAGE: Final = "Live trading is locked until all phases pass."
PRODUCTION_PROFILE: Final = "PRODUCTION"
_SHA256_HEX: Final = 64
_MASK_KEEP: Final = 4
_MASK_MIN: Final = 8
_FINGERPRINT_SHOWN: Final = 16


class GoLiveError(ValueError):
    """Malformed package input; nothing is displayed or bound from it."""


class PermissionRead(StrEnum):
    """The withdrawal permission as read; a stale or failed read is UNKNOWN (fail closed)."""

    OFF = "OFF"
    ON = "ON"
    UNKNOWN = "UNKNOWN"


class ReconFact(StrEnum):
    """Core's reconciliation state, shown as a labelled core fact."""

    MATCH = "MATCH"
    NOT_MATCH = "NOT_MATCH"
    UNKNOWN = "UNKNOWN"


class PressBlocker(StrEnum):
    """Why a GO LIVE press on this package would be refused."""

    NO_VENUE = "NO_VENUE"
    RECON_NOT_MATCH = "RECON_NOT_MATCH"
    POLICY_NOT_PRODUCTION = "POLICY_NOT_PRODUCTION"
    WITHDRAWAL_PERMISSION_NOT_OFF = "WITHDRAWAL_PERMISSION_NOT_OFF"


def _sha(value: object, name: str) -> str:
    if (
        type(value) is not str
        or len(value) != _SHA256_HEX
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise GoLiveError(f"{name} must be a lower-case SHA-256 hex digest")
    return value


def _decimal(value: object, name: str, *, signed: bool = False) -> Decimal:
    if type(value) is not Decimal or not value.is_finite() or (not signed and value < 0):
        raise GoLiveError(f"{name} must be a finite Decimal")
    return value


def _token(value: object, name: str) -> str:
    if type(value) is not str or not value or not value.isascii() or not value.isprintable():
        raise GoLiveError(f"{name} must be printable ASCII text")
    return value


def mask_key_id(key_id: str) -> str:
    """Only the last four characters of a key id are ever shown (never the whole id)."""
    _token(key_id, "key_id")
    if len(key_id) < _MASK_MIN:
        return "****"
    return "****" + key_id[-_MASK_KEEP:]


@dataclass(frozen=True, slots=True, kw_only=True)
class AssetBalance:
    """One reconciled asset balance of a venue account."""

    asset: str
    amount: Decimal

    def __post_init__(self) -> None:
        _token(self.asset, "asset")
        _decimal(self.amount, "amount", signed=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueFigures:
    """What one venue contributes: account identity, balances, the fresh permission read."""

    venue: VenueId
    key_id: str
    account_fingerprint: str
    key_fingerprint: str
    balances: tuple[AssetBalance, ...]
    total_at_mark_usd: Decimal
    withdrawal_permission: PermissionRead
    permission_read_utc_ns: int

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId:
            raise GoLiveError("venue must be a VenueId")
        _token(self.key_id, "key_id")
        _sha(self.account_fingerprint, "account_fingerprint")
        _sha(self.key_fingerprint, "key_fingerprint")
        if type(self.balances) is not tuple or any(
            type(row) is not AssetBalance for row in self.balances
        ):
            raise GoLiveError("balances must be a tuple of AssetBalance")
        if len({row.asset for row in self.balances}) != len(self.balances):
            raise GoLiveError("one balance row per asset")
        _decimal(self.total_at_mark_usd, "total_at_mark_usd", signed=True)
        if type(self.withdrawal_permission) is not PermissionRead:
            raise GoLiveError("withdrawal_permission must be a PermissionRead")
        if type(self.permission_read_utc_ns) is not int or self.permission_read_utc_ns < 0:
            raise GoLiveError("permission_read_utc_ns must be a native non-negative int")


@dataclass(frozen=True, slots=True, kw_only=True)
class LimitFigure:
    """His ceiling and the guard's current step of one number (AMENDMENT 5)."""

    ceiling: Decimal
    step: Decimal

    def __post_init__(self) -> None:
        _decimal(self.ceiling, "ceiling")
        _decimal(self.step, "step")
        if self.step > self.ceiling:
            raise GoLiveError("a guard step never exceeds its ceiling")


@dataclass(frozen=True, slots=True, kw_only=True)
class LimitFigures:
    """Risk per trade, maximum exposure, leverage and the daily loss limit."""

    risk_per_trade: LimitFigure
    maximum_exposure: LimitFigure
    leverage: LimitFigure
    daily_loss_limit: LimitFigure
    ceiling_set_sha256: str

    def __post_init__(self) -> None:
        for figure in (
            self.risk_per_trade,
            self.maximum_exposure,
            self.leverage,
            self.daily_loss_limit,
        ):
            if type(figure) is not LimitFigure:
                raise GoLiveError("every limit is a LimitFigure")
        _sha(self.ceiling_set_sha256, "ceiling_set_sha256")


@dataclass(frozen=True, slots=True, kw_only=True)
class GoLiveInputs:
    """The L0 facts the one package function reads; it reads nothing else."""

    passed_phases: tuple[int, ...]
    live_requires: int
    venues: tuple[VenueFigures, ...]
    limits: LimitFigures
    recon: ReconFact
    policy_profile: str
    page_opened_utc_ns: int

    def __post_init__(self) -> None:
        if type(self.passed_phases) is not tuple or any(
            type(phase) is not int for phase in self.passed_phases
        ):
            raise GoLiveError("passed_phases must be a tuple of native ints")
        if type(self.live_requires) is not int:
            raise GoLiveError("live_requires must be a native int")
        if type(self.venues) is not tuple or any(
            type(row) is not VenueFigures for row in self.venues
        ):
            raise GoLiveError("venues must be a tuple of VenueFigures")
        if len({row.venue for row in self.venues}) != len(self.venues):
            raise GoLiveError("one row per venue")
        if type(self.limits) is not LimitFigures:
            raise GoLiveError("limits must be LimitFigures")
        if type(self.recon) is not ReconFact:
            raise GoLiveError("recon must be a ReconFact")
        _token(self.policy_profile, "policy_profile")
        if type(self.page_opened_utc_ns) is not int or self.page_opened_utc_ns < 0:
            raise GoLiveError("page_opened_utc_ns must be a native non-negative int")


@dataclass(frozen=True, slots=True, kw_only=True)
class PackageItem:
    """One M§77 item; ``rows`` are its display sub-rows (one per venue where it is per venue)."""

    name: str
    rows: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _PackageBody:
    items: tuple[PackageItem, ...]
    venues: tuple[VenueId, ...]
    recon: ReconFact
    policy_profile: str
    withdrawal_permissions: tuple[tuple[VenueId, PermissionRead], ...]
    account_fingerprints: tuple[tuple[VenueId, str, str], ...]
    ceiling_set_sha256: str


@dataclass(frozen=True, slots=True, kw_only=True)
class GoLivePackage:
    """Exactly the eight items, the labelled core facts and the hash a consent binds."""

    items: tuple[PackageItem, ...]
    venues: tuple[VenueId, ...]
    recon: ReconFact
    policy_profile: str
    withdrawal_permissions: tuple[tuple[VenueId, PermissionRead], ...]
    account_fingerprints: tuple[tuple[VenueId, str, str], ...]
    ceiling_set_sha256: str
    sha256: str

    def __post_init__(self) -> None:
        if type(self.items) is not tuple or any(
            type(item) is not PackageItem for item in self.items
        ):
            raise GoLiveError("items must be a tuple of PackageItem")
        if tuple(item.name for item in self.items) != GOLIVE_ITEMS:
            raise GoLiveError("a GO LIVE package holds exactly the eight M§77 items")
        if canonical_sha256(_hash_body(self)) != self.sha256:
            raise GoLiveError("GO LIVE package hash mismatch")


@dataclass(frozen=True, slots=True, kw_only=True)
class GoLiveLocked:
    """The answer while any phase 1..live_requires lacks a passed phase_gate row."""

    missing_phases: tuple[int, ...]
    code: RiskCode = RiskCode.LIVE_NOT_AUTHORIZED
    message: str = LOCKED_MESSAGE


def _hash_body(package: GoLivePackage | _PackageBody) -> dict[str, object]:
    return {
        "v": 1,
        "items": [{"name": item.name, "rows": list(item.rows)} for item in package.items],
        "venues": [venue.value for venue in package.venues],
        "recon": package.recon.value,
        "policy_profile": package.policy_profile,
        "withdrawal_permissions": [
            [venue.value, read.value] for venue, read in package.withdrawal_permissions
        ],
        "account_fingerprints": [list(row) for row in package.account_fingerprints],
        "ceiling_set_sha256": package.ceiling_set_sha256,
    }


def missing_phases(passed: Collection[int], live_requires: int) -> tuple[int, ...]:
    """Phases 1..live_requires without a passed row; any value outside the roadmap is all."""
    if not keys.LIVE_LOCK_PHASE <= live_requires <= keys.PHASE_COUNT:
        return tuple(range(1, keys.LIVE_LOCK_PHASE + 1))
    if live_lock_open(passed, live_requires):
        return ()
    return tuple(phase for phase in range(1, live_requires + 1) if phase not in passed)


def _permission(row: VenueFigures, page_opened_utc_ns: int) -> PermissionRead:
    """A read made before this page opened is not FRESH: it is shown and treated as UNKNOWN."""
    if row.permission_read_utc_ns < page_opened_utc_ns:
        return PermissionRead.UNKNOWN
    return row.withdrawal_permission


def _figure(figure: LimitFigure) -> tuple[str, ...]:
    return (f"ceiling {figure.ceiling}", f"step {figure.step}")


def build_golive_package(inputs: GoLiveInputs) -> GoLivePackage | GoLiveLocked:
    """The ONE package function shared by the portal and ctl (exactly eight items)."""
    if type(inputs) is not GoLiveInputs:
        raise GoLiveError("inputs must be GoLiveInputs")
    missing = missing_phases(inputs.passed_phases, inputs.live_requires)
    if missing:
        return GoLiveLocked(missing_phases=missing)
    venues = tuple(sorted(inputs.venues, key=lambda row: list(VenueId).index(row.venue)))
    permissions = tuple((row.venue, _permission(row, inputs.page_opened_utc_ns)) for row in venues)
    limits = inputs.limits
    items = (
        PackageItem(name="exchange", rows=tuple(row.venue.value for row in venues)),
        PackageItem(
            name="masked_account",
            rows=tuple(
                f"{row.venue.value}: key {mask_key_id(row.key_id)}"
                f" account {row.account_fingerprint[:_FINGERPRINT_SHOWN]}"
                f" key-fp {row.key_fingerprint[:_FINGERPRINT_SHOWN]}"
                for row in venues
            ),
        ),
        PackageItem(
            name="balance",
            rows=tuple(
                f"{row.venue.value}: "
                + ", ".join(f"{bal.asset} {bal.amount}" for bal in row.balances)
                + f"; total at mark {row.total_at_mark_usd} USD"
                for row in venues
            ),
        ),
        PackageItem(name="risk_per_trade", rows=_figure(limits.risk_per_trade)),
        PackageItem(name="maximum_exposure", rows=_figure(limits.maximum_exposure)),
        PackageItem(name="leverage", rows=_figure(limits.leverage)),
        PackageItem(name="daily_loss_limit", rows=_figure(limits.daily_loss_limit)),
        PackageItem(
            name="withdrawal_permission",
            rows=tuple(f"{venue.value}: {read.value}" for venue, read in permissions),
        ),
    )
    body = _PackageBody(
        items=items,
        venues=tuple(row.venue for row in venues),
        recon=inputs.recon,
        policy_profile=inputs.policy_profile,
        withdrawal_permissions=permissions,
        account_fingerprints=tuple(
            (row.venue, row.account_fingerprint, row.key_fingerprint) for row in venues
        ),
        ceiling_set_sha256=limits.ceiling_set_sha256,
    )
    return GoLivePackage(
        items=body.items,
        venues=body.venues,
        recon=body.recon,
        policy_profile=body.policy_profile,
        withdrawal_permissions=body.withdrawal_permissions,
        account_fingerprints=body.account_fingerprints,
        ceiling_set_sha256=body.ceiling_set_sha256,
        sha256=canonical_sha256(_hash_body(body)),
    )


def press_blockers(package: GoLivePackage) -> tuple[PressBlocker, ...]:
    """Why a press on ``package`` is refused; empty means the package itself allows it."""
    if type(package) is not GoLivePackage:
        raise GoLiveError("package must be a GoLivePackage")
    blockers: list[PressBlocker] = []
    if not package.venues:
        blockers.append(PressBlocker.NO_VENUE)
    if package.recon is not ReconFact.MATCH:
        blockers.append(PressBlocker.RECON_NOT_MATCH)
    if package.policy_profile != PRODUCTION_PROFILE:
        blockers.append(PressBlocker.POLICY_NOT_PRODUCTION)
    if any(read is not PermissionRead.OFF for _venue, read in package.withdrawal_permissions):
        blockers.append(PressBlocker.WITHDRAWAL_PERMISSION_NOT_OFF)
    return tuple(blockers)
