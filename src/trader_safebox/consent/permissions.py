"""G2's permission states per venue (SI6).

Owner document: .cache/si-design/PLAN.md section 4.5 ("Permission states", PLAT-04, CA-13,
    ADV-07, PC2-30, ATK-10, PC2-29: the read outcomes (a) ON, (b) OFF, (c) READ_FAILED with the
    last OFF valid for 1,800 s, (d) an auth refusal and (e) an unparseable answer or unknown token
    making that venue alone UNKNOWN at once; the one re-read cadence; ON blocks every venue and is
    HUMAN-only for its venue, the others resume on his "the other exchanges are fine" tap, a later
    ON voids that record; UNKNOWN blocks that venue only and clears on the next OFF read, with one
    e-mail after 3,600 s and every 6 h; RELAY_PATH when every connected venue fails within 60 s;
    KEY_REJECTED(v) after 3,600 s of one venue rejected while the others read fine; a fingerprint
    that differs from his baseline blocks that venue until account.approve; GO LIVE needs a fresh
    OFF read on every connected venue; the key's IP allow-list must be RELAY_IPS as /32), section
    6.D (KRAKEN G2 from api-keys/v3/check: general FULL_ACCESS, transfer NO_ACCESS,
    allowedCidrBlocks; NOT_CONNECTED is excluded from G2) and task SI6.
Filled in: task SI6 of the SAFE BOX plan.

The cause of a failed read is found by pattern, not by error code: ``classify`` maps the HTTP
status and the venue's own code into READ_FAILED or AUTH_REFUSED; ``PermissionBook`` decides from
the run of outcomes. Pure: time is an input; the shell sends the reads this book says are due.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Final
from uuid import UUID

from trader_safebox.wire import HumanResume, HumanResumeKind, PermissionState, Venue

if TYPE_CHECKING:
    from trader_safebox.vault.keys import HmacSigningKey, SigningKey

NS_PER_SECOND: Final = 1_000_000_000
OFF_VALID_NS: Final = 1_800 * NS_PER_SECOND
FAST_RETRY_NS: Final = 30 * NS_PER_SECOND
FAST_WINDOW_NS: Final = 120 * NS_PER_SECOND
SLOW_RETRY_NS: Final = 60 * NS_PER_SECOND
SLOW_WINDOW_NS: Final = 1_800 * NS_PER_SECOND
NORMAL_NS: Final = 900 * NS_PER_SECOND
RELAY_WINDOW_NS: Final = 60 * NS_PER_SECOND
KEY_REJECTED_NS: Final = 3_600 * NS_PER_SECOND
UNKNOWN_MAIL_NS: Final = 3_600 * NS_PER_SECOND
UNKNOWN_MAIL_EVERY_NS: Final = 6 * 3_600 * NS_PER_SECOND
FRESH_OFF_NS: Final = NORMAL_NS
"""A "fresh" OFF read for GO LIVE and activation: one taken within the normal cadence."""

RELAY_IPS: Final = frozenset({"84.8.101.215"})
"""The pinned relay addresses (today only FIXED_IP); changed only by his act (PC2-29)."""

KEY_FINGERPRINT_HEX: Final = 64

HTTP_OK: Final = 200
HTTP_UNAUTHORIZED: Final = 401
HTTP_FORBIDDEN: Final = 403
HTTP_TEAPOT: Final = 418
HTTP_TOO_MANY: Final = 429
HTTP_SERVER_ERROR: Final = 500


class Outcome(StrEnum):
    """How one permission read ended (4.5 (a) to (e))."""

    ON = "ON"
    OFF = "OFF"
    READ_FAILED = "READ_FAILED"
    AUTH_REFUSED = "AUTH_REFUSED"
    UNPARSEABLE = "UNPARSEABLE"


class Reason(StrEnum):
    """Why a venue is blocked (NTC.GUARD_BLOCKED reasons and the e-mail kinds)."""

    PERMISSION_UNKNOWN = "PERMISSION_UNKNOWN"
    VENUE_KEY_INVALID = "VENUE_KEY_INVALID"
    VENUE_SCHEMA_DRIFT = "VENUE_SCHEMA_DRIFT"
    WITHDRAW_PERMISSION = "WITHDRAW_PERMISSION"
    RELAY_PATH = "RELAY_PATH"
    KEY_REJECTED = "KEY_REJECTED"
    FINGERPRINT = "FINGERPRINT"
    IP_ALLOWLIST = "IP_ALLOWLIST"


@dataclass(frozen=True, slots=True, kw_only=True)
class PermissionRead:
    """One read's outcome; ``ip_bound`` is the IP allow-list check (all entries RELAY_IPS /32)."""

    outcome: Outcome
    ip_bound: bool = True
    fingerprint: str | None = None
    signing_fingerprint_sha256: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Notice:
    """An event the shell turns into a record and, where the plan says so, an e-mail."""

    kind: str
    venue: Venue | None
    reason: Reason | None


# ---------------------------------------------------------------------------------------------
# Parsing (field maps as data)
# ---------------------------------------------------------------------------------------------

BINANCE_RISKY: Final = frozenset(
    {
        "enableWithdrawals", "enableInternalTransfer", "permitsUniversalTransfer",
        "enableMargin", "enableSpotAndMarginTrading", "enableVanillaOptions",
        "enablePortfolioMarginTrading", "enableFixApiTrade",
    }
)  # fmt: skip
BINANCE_SAFE: Final = frozenset({"enableReading", "enableFutures", "enableFixReadOnly"})
BINANCE_INFO: Final = frozenset({"ipRestrict", "createTime", "tradingAuthorityExpirationTime"})
BYBIT_SAFE: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {"ContractTrade": frozenset({"Order", "Position"})}
)
BYBIT_GROUPS: Final = frozenset(
    {
        "ContractTrade", "Spot", "Wallet", "Options", "Derivatives", "CopyTrading",
        "BlockTrade", "Exchange", "NFT", "Affiliate", "Earn", "FiatP2P",
        "FiatConvertBroker", "FiatBitPay", "BitCard", "ByXPost", "Compliance", "FiatGlobalPay",
    }
)  # fmt: skip
OKX_SAFE: Final = frozenset({"read_only", "trade"})
OKX_RISKY: Final = frozenset({"withdraw"})
KRAKEN_GENERAL: Final = frozenset({"FULL_ACCESS", "READ_ONLY", "NO_ACCESS"})
KRAKEN_TRANSFER_OFF: Final = "NO_ACCESS"

AUTH_CODES: Final[Mapping[Venue, frozenset[str]]] = MappingProxyType(
    {
        Venue.BINANCE: frozenset({"-2014", "-2015", "-1022"}),
        Venue.BYBIT: frozenset({"10003", "10004", "10005", "10010", "33004"}),
        Venue.OKX: frozenset({"50100", "50110", "50111", "50113", "50114"}),
        Venue.KRAKEN: frozenset({"authenticationError", "apiKeyExpired", "invalidKey"}),
    }
)
"""Auth refusals: key rejected, IP not on the key's list, a persistent signature error."""
BUSY_CODES: Final[Mapping[Venue, frozenset[str]]] = MappingProxyType(
    {
        Venue.BINANCE: frozenset({"-1001", "-1003", "-1008", "-1021"}),
        Venue.BYBIT: frozenset({"10006", "10016", "10018"}),
        Venue.OKX: frozenset({"50001", "50011", "50013", "50026"}),
        Venue.KRAKEN: frozenset({"apiLimitExceeded", "serviceUnavailable"}),
    }
)
"""Transport-like refusals: rate, busy, a clock that a re-sync fixes (READ_FAILED)."""


def _ip_bound(entries: object) -> bool:
    if not isinstance(entries, list) or not entries:
        return False
    for entry in entries:
        if not isinstance(entry, str):
            return False
        address, _, prefix = entry.strip().partition("/")
        if address not in RELAY_IPS or prefix not in {"", "32"}:
            return False
    return True


def _venue_code(venue: Venue, document: object) -> str | None:
    if not isinstance(document, dict):
        return None
    names = {
        Venue.BINANCE: "code",
        Venue.BYBIT: "retCode",
        Venue.OKX: "code",
        Venue.KRAKEN: "error",
    }
    value = document.get(names[venue])
    if value is None or value in (0, "0"):
        return None
    return str(value)


def _binance(document: object) -> PermissionRead:
    if not isinstance(document, dict) or "enableWithdrawals" not in document:
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    known = BINANCE_RISKY | BINANCE_SAFE | BINANCE_INFO
    risky = False
    for name, value in document.items():
        if name not in known:
            if name.startswith(("enable", "permits")) and value is True:
                return PermissionRead(outcome=Outcome.UNPARSEABLE)  # an unknown permission token
            continue
        if name in BINANCE_RISKY | BINANCE_SAFE and not isinstance(value, bool):
            return PermissionRead(outcome=Outcome.UNPARSEABLE)
        risky = risky or (name in BINANCE_RISKY and value is True)
    bound = document.get("ipRestrict") is True
    return PermissionRead(outcome=Outcome.ON if risky else Outcome.OFF, ip_bound=bound)


def _bybit(document: object) -> PermissionRead:
    result = document.get("result") if isinstance(document, dict) else None
    groups = result.get("permissions") if isinstance(result, dict) else None
    if not isinstance(result, dict) or not isinstance(groups, dict):
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    risky = False
    for group, tokens in groups.items():
        if group not in BYBIT_GROUPS or not isinstance(tokens, list):
            return PermissionRead(outcome=Outcome.UNPARSEABLE)
        allowed = BYBIT_SAFE.get(group, frozenset())
        if any(not isinstance(token, str) for token in tokens):
            return PermissionRead(outcome=Outcome.UNPARSEABLE)
        risky = risky or any(token not in allowed for token in tokens)
    uid = result.get("userID")
    identity = f"account:{uid}" if type(uid) is int and uid > 0 else None
    return PermissionRead(
        outcome=Outcome.ON if risky else Outcome.OFF,
        ip_bound=_ip_bound(result.get("ips")),
        fingerprint=identity,
    )


def _okx(document: object) -> PermissionRead:
    data = document.get("data") if isinstance(document, dict) else None
    row = data[0] if isinstance(data, list) and data and isinstance(data[0], dict) else None
    perm = None if row is None else row.get("perm")
    if row is None or not isinstance(perm, str):
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    tokens = {token.strip() for token in perm.split(",") if token.strip()}
    if tokens - OKX_SAFE - OKX_RISKY:
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    ips = row.get("ip")
    entries = [item for item in ips.split(",") if item] if isinstance(ips, str) else None
    uid = row.get("uid")
    identity = (
        f"account:{uid}" if type(uid) is str and uid and uid.isascii() and uid.isdecimal() else None
    )
    return PermissionRead(
        outcome=Outcome.ON if tokens & OKX_RISKY else Outcome.OFF,
        ip_bound=_ip_bound(entries),
        fingerprint=identity,
    )


def _kraken(document: object) -> PermissionRead:
    if not isinstance(document, dict):
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    permissions = document.get("permissions")
    if not isinstance(permissions, dict) or set(permissions) != {"general", "transfer"}:
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    general, transfer = permissions.get("general"), permissions.get("transfer")
    if (
        type(general) is not str
        or type(transfer) is not str
        or general not in KRAKEN_GENERAL
        or transfer not in KRAKEN_GENERAL
    ):
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    uid = document.get("accountUid")
    try:
        identity = f"account:{UUID(uid)}" if type(uid) is str else None
    except ValueError:
        identity = None
    legacy = document.get("allowedCidrBlock")
    bound = _ip_bound(document.get("allowedCidrBlocks"))
    if legacy is not None:
        bound = bound and _ip_bound([legacy])
    return PermissionRead(
        outcome=Outcome.ON if transfer != KRAKEN_TRANSFER_OFF else Outcome.OFF,
        ip_bound=bound,
        fingerprint=identity,
    )


_PARSERS: Final = MappingProxyType(
    {Venue.BINANCE: _binance, Venue.BYBIT: _bybit, Venue.OKX: _okx, Venue.KRAKEN: _kraken}
)


def classify(
    venue: Venue,
    status: int | None,
    body: bytes | str,
    *,
    key_fingerprint_sha256: str | None = None,
) -> PermissionRead:
    """Prefer the signed account UID; a public SPKI fallback is only a key baseline."""
    if status is None or status >= HTTP_SERVER_ERROR or status in {HTTP_TOO_MANY, HTTP_TEAPOT}:
        return PermissionRead(outcome=Outcome.READ_FAILED)
    try:
        document: object = json.loads(body)
    except ValueError:
        document = None
    code = _venue_code(venue, document)
    if status in {HTTP_UNAUTHORIZED, HTTP_FORBIDDEN} or code in AUTH_CODES[venue]:
        return PermissionRead(outcome=Outcome.AUTH_REFUSED)
    if code in BUSY_CODES[venue]:
        return PermissionRead(outcome=Outcome.READ_FAILED)
    if status != HTTP_OK or code is not None:
        return PermissionRead(outcome=Outcome.UNPARSEABLE)
    read = _PARSERS[venue](document)
    if key_fingerprint_sha256 is not None:
        valid = (
            type(key_fingerprint_sha256) is str
            and len(key_fingerprint_sha256) == KEY_FINGERPRINT_HEX
            and all(letter in "0123456789abcdef" for letter in key_fingerprint_sha256)
        )
        read = replace(
            read,
            fingerprint=(
                (read.fingerprint or f"key:sha256:{key_fingerprint_sha256}") if valid else None
            ),
            signing_fingerprint_sha256=key_fingerprint_sha256 if valid else None,
        )
    return read


@dataclass(frozen=True, slots=True)
class ActivationPermissionCheck:
    """Connect-time public facts only; G2's original periodic classifier is unchanged."""

    problems: tuple[str, ...]
    reported_expiry: str | None


def check_activation_permissions(  # noqa: C901, PLR0912, PLR0915 -- Collect every native venue-specific connect-time grant problem.
    venue: Venue, status: int, body: bytes, *, now_ns: int
) -> ActivationPermissionCheck:
    """Check trading ON and unused grants OFF on the original signed response.

    Native field types are documented at Binance Wallet Get API Key Permission,
    Bybit v5 Get API Key Information, and OKX Get Account Configuration.
    Binance Futures symbol-whitelist is not applicable by the explicit user decision.
    """
    problems: list[str] = []
    expiry: str | None = None
    try:
        document: object = json.loads(body)
    except ValueError:
        return ActivationPermissionCheck(("TRADING_PERMISSION_UNPROVEN",), None)
    if status != HTTP_OK or not isinstance(document, dict):
        return ActivationPermissionCheck(("TRADING_PERMISSION_UNPROVEN",), None)
    if venue is Venue.BINANCE:
        if document.get("enableReading") is not True or document.get("enableFutures") is not True:
            problems.append("TRADING_PERMISSION_REQUIRED")
        if any(document.get(name) is not False for name in BINANCE_RISKY | {"enableFixReadOnly"}):
            problems.append("UNUSED_PERMISSIONS_NOT_OFF")
        # Futures whitelist is not applicable; unused Spot/Margin grants still must be OFF.
        reported = document.get("tradingAuthorityExpirationTime")
        if reported is not None:
            if type(reported) is not int or reported < 0:
                problems.append("KEY_EXPIRY_UNPROVEN")
            elif reported > 0:
                expiry = str(reported)
                if reported * 1_000_000 <= now_ns:
                    problems.append("KEY_EXPIRED")
    elif venue is Venue.BYBIT:
        row = document.get("result")
        if not isinstance(row, dict):
            return ActivationPermissionCheck(("TRADING_PERMISSION_UNPROVEN",), None)
        readonly = row.get("readOnly")
        groups = row.get("permissions")
        contracts = groups.get("ContractTrade") if isinstance(groups, dict) else None
        if not (
            type(readonly) is int
            and readonly == 0
            and isinstance(contracts, list)
            and len(contracts) == len(BYBIT_SAFE["ContractTrade"])
            and all(type(item) is str for item in contracts)
            and set(contracts) == BYBIT_SAFE["ContractTrade"]
        ):
            problems.append("TRADING_PERMISSION_REQUIRED")
        if _bybit(document).outcome is not Outcome.OFF:
            problems.append("UNUSED_PERMISSIONS_NOT_OFF")
        reported = row.get("expiredAt")
        if reported is not None:
            if type(reported) is str:
                expiry = reported
            else:
                problems.append("KEY_EXPIRY_UNPROVEN")
    elif venue is Venue.OKX:
        data = document.get("data")
        row = data[0] if isinstance(data, list) and len(data) == 1 else None
        perm = row.get("perm") if isinstance(row, dict) else None
        tokens = {word.strip() for word in perm.split(",")} if type(perm) is str else set()
        if "trade" not in tokens:
            problems.append("TRADING_PERMISSION_REQUIRED")
        if not tokens or tokens - OKX_SAFE:
            problems.append("UNUSED_PERMISSIONS_NOT_OFF")
    else:
        grants = document.get("permissions")
        if not isinstance(grants, dict) or grants.get("general") != "FULL_ACCESS":
            problems.append("TRADING_PERMISSION_REQUIRED")
        if _kraken(document).outcome is not Outcome.OFF:
            problems.append("UNUSED_PERMISSIONS_NOT_OFF")
    return ActivationPermissionCheck(tuple(dict.fromkeys(problems)), expiry)


# ---------------------------------------------------------------------------------------------
# The book
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _SignedUidObservation:
    """One successful same-key UID read; only resource continuity avoids another GET."""

    identity: str
    source: "SigningKey | HmacSigningKey" = field(repr=False, compare=False)
    generation: int
    signing_fingerprint: str


@dataclass(slots=True)
class _Slot:
    connected: bool
    ladder_ns: int
    """Start of the re-read ladder: boot, or the first failure of a run."""
    next_read_ns: int
    last_read_ns: int | None = None
    last_off_ns: int | None = None
    on: bool = False
    off_after_on: bool = False
    hard_unknown: bool = False
    reason: Reason | None = None
    failing: bool = False
    last_fail_ns: int | None = None
    rejected_since_ns: int | None = None
    key_rejected: bool = False
    unknown_since_ns: int | None = None
    mailed_ns: int | None = None
    fingerprint: str | None = None
    observed_fingerprint: str | None = None
    observed_signing_fingerprint_sha256: str | None = None
    identity_read_ns: int | None = None
    fingerprint_ok: bool = False
    candidate_fingerprint: str | None = None
    candidate_read_ns: int | None = None
    activation_pending: bool = False
    ip_bound: bool = True
    uid_observation: _SignedUidObservation | None = field(default=None, repr=False, compare=False)


@dataclass(slots=True)
class PermissionBook:
    """The permission state of every venue and the resume records of his taps."""

    _slots: dict[Venue, _Slot]
    _resumes: list[HumanResume] = field(default_factory=list)
    _relay_path: bool = False

    @classmethod
    def boot(cls, connected: Mapping[Venue, bool], boot_ns: int) -> "PermissionBook":
        """At boot every connected venue is UNKNOWN until its first good read (30 s cadence)."""
        return cls(
            _slots={
                venue: _Slot(connected=on, ladder_ns=boot_ns, next_read_ns=boot_ns)
                for venue, on in connected.items()
            }
        )

    def connect(self, venue: Venue, at_ns: int) -> None:
        self._slots[venue] = _Slot(connected=True, ladder_ns=at_ns, next_read_ns=at_ns)

    def baseline_identity(self, venue: Venue) -> str | None:
        """Existing approved identity DATA; reading it never supplies approval."""
        slot = self._slots.get(venue)
        return None if slot is None else slot.fingerprint

    def cached_account_uid(
        self,
        venue: Venue,
        *,
        source: "SigningKey | HmacSigningKey | None",
        generation: int | None,
        signing_fingerprint: str | None,
    ) -> str | None:
        """A changed resource only misses this cache; it never denies an identity."""
        slot = self._slots.get(venue)
        observed = None if slot is None else slot.uid_observation
        if (
            source is not None
            and type(generation) is int
            and generation > 0
            and observed is not None
            and observed.source is source
            and observed.generation == generation
            and observed.signing_fingerprint == signing_fingerprint
        ):
            return observed.identity
        return None

    def remember_account_uid(
        self,
        venue: Venue,
        identity: str,
        *,
        source: "SigningKey | HmacSigningKey | None",
        generation: int | None,
        signing_fingerprint: str | None,
    ) -> None:
        """Cache observed UID DATA without changing the original HUMAN baseline."""
        slot = self._slots.get(venue)
        if (
            slot is not None
            and source is not None
            and type(generation) is int
            and generation > 0
            and signing_fingerprint is not None
        ):
            slot.uid_observation = _SignedUidObservation(
                identity, source, generation, signing_fingerprint
            )

    def baseline(self, venue: Venue, fingerprint: str) -> None:
        """His approved key or account fingerprint (account.approve)."""
        slot = self._slots.get(venue)
        if slot is None:
            return
        slot.fingerprint = fingerprint
        slot.fingerprint_ok = (
            slot.observed_fingerprint is not None and slot.observed_fingerprint == fingerprint
        )

    def offer_candidate(self, venue: Venue, read: PermissionRead, at_ns: int) -> None:
        """Retain a real signed candidate identity without replacing active permission facts."""
        slot = self._slots.get(venue)
        if slot is None:
            slot = _Slot(connected=False, ladder_ns=at_ns, next_read_ns=at_ns)
            self._slots[venue] = slot
        if read.outcome not in {Outcome.ON, Outcome.OFF} or read.fingerprint is None:
            slot.candidate_fingerprint, slot.candidate_read_ns = None, None
            return
        slot.candidate_fingerprint = read.fingerprint
        slot.candidate_read_ns = at_ns

    def clear_candidate(self, venue: Venue) -> None:
        slot = self._slots.get(venue)
        if slot is not None:
            slot.candidate_fingerprint, slot.candidate_read_ns = None, None

    def begin_activation(self, venue: Venue, at_ns: int) -> None:
        """The native pending act blocks entries, never the old key's protection."""
        slot = self._slots.get(venue)
        if slot is None:
            slot = _Slot(connected=False, ladder_ns=at_ns, next_read_ns=at_ns)
            self._slots[venue] = slot
        slot.activation_pending = True

    def abort_activation(self, venue: Venue) -> None:
        """Only before a durable-intent attempt; preserve original connected state."""
        slot = self._slots.get(venue)
        if slot is not None:
            slot.activation_pending = False

    def end_activation(self, venue: Venue, at_ns: int) -> None:
        slot = self._slots.get(venue)
        if slot is not None:
            slot.connected = True
            slot.activation_pending = False
            slot.uid_observation = None
            slot.candidate_fingerprint, slot.candidate_read_ns = None, None
            slot.next_read_ns = at_ns

    # --- reads -------------------------------------------------------------------------------

    def observe(self, venue: Venue, read: PermissionRead, at_ns: int) -> tuple[Notice, ...]:
        slot = self._slots[venue]
        if not slot.connected:
            return ()
        slot.last_read_ns = at_ns
        notices: list[Notice] = []
        if read.outcome in {Outcome.ON, Outcome.OFF}:
            notices.extend(self._good(venue, slot, read, at_ns))
        else:
            notices.extend(self._failed(venue, slot, read.outcome, at_ns))
        notices.extend(self.tick(at_ns))
        return tuple(notices)

    def _good(self, venue: Venue, slot: _Slot, read: PermissionRead, at_ns: int) -> list[Notice]:
        notices: list[Notice] = []
        slot.failing, slot.rejected_since_ns, slot.hard_unknown = False, None, False
        if slot.key_rejected:
            slot.key_rejected = False
            notices.append(Notice(kind="KEY_REJECTED_CLEARED", venue=venue, reason=None))
        slot.next_read_ns = at_ns + NORMAL_NS
        slot.ip_bound = read.ip_bound
        slot.observed_fingerprint = read.fingerprint or None
        slot.observed_signing_fingerprint_sha256 = read.signing_fingerprint_sha256
        slot.identity_read_ns = at_ns
        slot.fingerprint_ok = (
            slot.fingerprint is not None
            and read.fingerprint is not None
            and read.fingerprint == slot.fingerprint
        )
        if read.outcome is Outcome.ON:
            notices.extend(self._on(venue, slot))
        else:
            slot.last_off_ns = at_ns
            slot.off_after_on = slot.on
            slot.reason = Reason.WITHDRAW_PERMISSION if slot.on else None
        if self._relay_path:
            self._relay_path = False
            notices.append(Notice(kind="RELAY_PATH_CLEARED", venue=None, reason=None))
        return notices

    def _on(self, venue: Venue, slot: _Slot) -> list[Notice]:
        new = not slot.on
        slot.on, slot.off_after_on, slot.reason = True, False, Reason.WITHDRAW_PERMISSION
        if not new:
            return []
        self._resumes.clear()  # a later ON voids every "others are fine" record
        return [Notice(kind="WITHDRAW_PERMISSION", venue=venue, reason=Reason.WITHDRAW_PERMISSION)]

    def _failed(self, venue: Venue, slot: _Slot, outcome: Outcome, at_ns: int) -> list[Notice]:
        if not slot.failing:
            slot.failing, slot.ladder_ns = True, at_ns
        slot.last_fail_ns = at_ns
        slot.next_read_ns = at_ns + self._interval(slot, at_ns)
        if outcome is Outcome.READ_FAILED:
            slot.rejected_since_ns = None
            return []
        slot.hard_unknown = True
        if outcome is Outcome.UNPARSEABLE:
            slot.reason = Reason.VENUE_SCHEMA_DRIFT
            return [Notice(kind="GUARD_BLOCKED", venue=venue, reason=slot.reason)]
        if slot.rejected_since_ns is None:
            slot.rejected_since_ns = at_ns
        slot.reason = Reason.VENUE_KEY_INVALID
        return [Notice(kind="GUARD_BLOCKED", venue=venue, reason=slot.reason)]

    @staticmethod
    def _interval(slot: _Slot, at_ns: int) -> int:
        elapsed = at_ns - slot.ladder_ns
        if elapsed < FAST_WINDOW_NS:
            return FAST_RETRY_NS
        if elapsed < SLOW_WINDOW_NS:
            return SLOW_RETRY_NS
        return NORMAL_NS

    def failed_to_send(self, venue: Venue, at_ns: int) -> tuple[Notice, ...]:
        """A read that never left (no route, no answer): READ_FAILED."""
        return self.observe(venue, PermissionRead(outcome=Outcome.READ_FAILED), at_ns)

    def risky_permission_event(self, venue: Venue) -> tuple[Notice, ...]:
        """A WITHDRAW event on the venue's stream: ON at once (SG5)."""
        slot = self._slots[venue]
        return tuple(self._on(venue, slot)) if slot.connected else ()

    # --- time ----------------------------------------------------------------------------------

    def tick(self, now_ns: int) -> tuple[Notice, ...]:
        """The time-driven parts: RELAY_PATH, KEY_REJECTED and the UNKNOWN e-mails."""
        notices: list[Notice] = []
        connected = [(v, s) for v, s in self._slots.items() if s.connected]
        recent = [
            s.failing and s.last_fail_ns is not None and now_ns - s.last_fail_ns < RELAY_WINDOW_NS
            for _, s in connected
        ]
        if connected and all(recent) and not self._relay_path:
            self._relay_path = True
            notices.append(Notice(kind="RELAY_PATH", venue=None, reason=Reason.RELAY_PATH))
        others_fine = {
            v: all(not s.failing for w, s in connected if w is not v) for v, _ in connected
        }
        for venue, slot in connected:
            since = slot.rejected_since_ns
            if (
                since is not None
                and not slot.key_rejected
                and now_ns - since >= KEY_REJECTED_NS
                and others_fine[venue]
            ):
                slot.key_rejected = True
                notices.append(Notice(kind="KEY_REJECTED", venue=venue, reason=Reason.KEY_REJECTED))
            notices.extend(self._unknown_mail(venue, slot, now_ns))
        return tuple(notices)

    def _unknown_mail(self, venue: Venue, slot: _Slot, now_ns: int) -> list[Notice]:
        if self.state(venue, now_ns) is not PermissionState.UNKNOWN:
            slot.unknown_since_ns, slot.mailed_ns = None, None
            return []
        if slot.unknown_since_ns is None:
            slot.unknown_since_ns = now_ns
        due = (
            slot.unknown_since_ns + UNKNOWN_MAIL_NS
            if slot.mailed_ns is None
            else slot.mailed_ns + UNKNOWN_MAIL_EVERY_NS
        )
        if now_ns < due:
            return []
        slot.mailed_ns = now_ns
        return [Notice(kind="PERMISSION_UNKNOWN_MAIL", venue=venue, reason=self._reason(slot))]

    # --- his acts ------------------------------------------------------------------------------

    def others_fine(self, venue: Venue, resume_id: str, at_ns: int) -> HumanResume | None:
        """His one tap "the other exchanges are fine" for an ON venue: every other venue."""
        slot = self._slots.get(venue)
        if slot is None or not slot.on:
            return None
        resume = HumanResume(
            resume_id=resume_id,
            kind=HumanResumeKind.WITHDRAW_PERMISSION_OTHERS,
            scope=tuple(v for v in Venue if v is not venue),
            at_ns=at_ns,
        )
        self._resumes.append(resume)
        return resume

    def start(self, venue: Venue) -> bool:
        """His START of an ON venue: admitted only after a fresh OFF read since the ON."""
        slot = self._slots[venue]
        if not slot.on or not slot.off_after_on:
            return False
        slot.on, slot.off_after_on, slot.reason = False, False, None
        return True

    def approve(self, venue: Venue, fingerprint: str) -> None:
        """account.approve: the new fingerprint becomes his baseline."""
        self.baseline(venue, fingerprint)

    # --- answers -------------------------------------------------------------------------------

    def state(self, venue: Venue, now_ns: int) -> PermissionState:  # noqa: PLR0911 -- Preserve each original state plus the real native pending act.
        slot = self._slots.get(venue)
        if slot is None:
            return PermissionState.NOT_CONNECTED
        if slot.on:
            return PermissionState.ON
        if slot.activation_pending:
            return PermissionState.UNKNOWN
        if not slot.connected:
            return PermissionState.NOT_CONNECTED
        if slot.hard_unknown or slot.last_off_ns is None:
            return PermissionState.UNKNOWN
        if now_ns - slot.last_off_ns >= OFF_VALID_NS:
            return PermissionState.UNKNOWN
        return PermissionState.OFF

    def observed_identity(self, venue: Venue, now_ns: int) -> str | None:
        """A good signed read's identity, no older than the original activation cadence."""
        slot = self._slots.get(venue)
        if (
            slot is not None
            and slot.candidate_read_ns is not None
            and 0 <= now_ns - slot.candidate_read_ns <= FRESH_OFF_NS
        ):
            return slot.candidate_fingerprint
        if (
            slot is None
            or not slot.connected
            or slot.identity_read_ns is None
            or now_ns - slot.identity_read_ns > FRESH_OFF_NS
        ):
            return None
        return slot.observed_fingerprint

    def identity_change(self, venue: Venue, now_ns: int) -> Mapping[str, str] | None:
        """Public identities for his existing account.approve control; never a credential."""
        observed = self.observed_identity(venue, now_ns)
        slot = self._slots.get(venue)
        if slot is None or observed is None or slot.fingerprint == observed:
            return None
        return {"old": slot.fingerprint or "", "new": observed}

    def approved(self, venue: Venue) -> bool:
        """The fingerprint matches his baseline and the key is bound to RELAY_IPS only."""
        slot = self._slots.get(venue)
        return slot is None or (
            not slot.activation_pending
            and (not slot.connected or (slot.fingerprint_ok and slot.ip_bound))
        )

    def _reason(self, slot: _Slot) -> Reason:
        if self._relay_path:
            return Reason.RELAY_PATH
        if slot.key_rejected:
            return Reason.KEY_REJECTED
        return slot.reason or Reason.PERMISSION_UNKNOWN

    def reason(self, venue: Venue, now_ns: int) -> Reason | None:
        """Why ``venue`` is blocked by G2 now, or None."""
        slot = self._slots.get(venue)
        if slot is None or not slot.connected:
            return None
        if not slot.fingerprint_ok:
            return Reason.FINGERPRINT
        if not slot.ip_bound:
            return Reason.IP_ALLOWLIST
        state = self.state(venue, now_ns)
        if state is PermissionState.OFF:
            return None
        if state is PermissionState.ON:
            return Reason.WITHDRAW_PERMISSION
        return self._reason(slot)

    def due(self, venue: Venue, now_ns: int) -> bool:
        slot = self._slots.get(venue)
        return slot is not None and slot.connected and now_ns >= slot.next_read_ns

    def next_read_ns(self, venue: Venue) -> int | None:
        slot = self._slots.get(venue)
        return None if slot is None or not slot.connected else slot.next_read_ns

    def read_at_ns(self, venue: Venue) -> int | None:
        slot = self._slots.get(venue)
        return None if slot is None else slot.last_read_ns

    def human_resumes(self) -> tuple[HumanResume, ...]:
        return tuple(self._resumes)

    @property
    def relay_path(self) -> bool:
        return self._relay_path

    def fresh_off(self, venue: Venue, now_ns: int) -> bool:
        """A fresh OFF read on ``venue`` (activation)."""
        slot = self._slots.get(venue)
        return (
            slot is not None
            and slot.connected
            and self.state(venue, now_ns) is PermissionState.OFF
            and slot.last_off_ns is not None
            and now_ns - slot.last_off_ns <= FRESH_OFF_NS
            and self.approved(venue)
        )

    def start_ready(self, venue: Venue, now_ns: int) -> bool:
        """His START of ``venue`` may go ahead: a fresh OFF read on it; for a venue that read ON,
        a fresh OFF read taken after the ON (his START then clears the ON through ``start``)."""
        slot = self._slots.get(venue)
        if slot is None or not slot.on:
            return self.fresh_off(venue, now_ns)
        return (
            slot.connected
            and slot.off_after_on
            and slot.last_off_ns is not None
            and now_ns - slot.last_off_ns <= FRESH_OFF_NS
            and self.approved(venue)
        )

    def go_live_ready(self, now_ns: int) -> bool:
        """GO LIVE: a fresh OFF read on every connected venue (and at least one connected)."""
        connected = [v for v, s in self._slots.items() if s.connected]
        return bool(connected) and all(self.fresh_off(v, now_ns) for v in connected)
