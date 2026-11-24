"""Portal pairing codes and the device lifecycle (P17 PLAN FN2 "Pairing and devices"); pure L0.

Owner document: .cache/p17-design/PLAN.md FN2 "Pairing and devices" (it extends the Linux plan
L12 "Pairing", .cache/linux-design/PLAN.md) and the keys runtime.dash.pair_code_ttl_s,
pair_max_failures, pair_lockout_s, device_idle_days, device_max_days and max_devices. The later
trader_dash devices adapter (once LX-L12 opens that package) does the I/O: it draws the random
bytes, keeps the records (SHA-256 digests only, in /data/portal, mode 0600), reads its clock and
raises the SECURITY_EVENT. This module only decides: no I/O, no randomness, no host-clock read, no
configuration read and no authority. Every time is an integer millisecond INPUT; the only
libraries are the standard hashlib (as canonical_json) and hmac.compare_digest.

Pairing code. ``pair_code_from_bytes`` turns 5 random bytes drawn by the caller into exactly 8 RFC
4648 base32 characters (40 bits, no padding). ``parse_pair_code`` is strict: exactly 8 characters
of the RFC 4648 alphabet. CHOICE (the plan is silent on case): ASCII lower case letters are
accepted and folded to upper case, because RFC 4648 section 6 designs base32 to be case
insensitive and a phone keyboard capitalises at will; everything else (padding, a separator, white
space, the digits 0, 1, 8 and 9, a non-ASCII letter whose upper case is an ASCII letter) is
refused, never repaired. ``code_digest`` is the SHA-256 hex of the upper case code; only the digest
is stored.

Pairing state. ONE ``PairingState`` per pairing endpoint: the digest of its one live code, when that
code was issued, whether it was consumed, the failures counted and the end of the lockout.
``attempt`` checks, in this order, and answers:

* LOCKED_OUT before ``lockout_until_ms``, even for the right code;
* REPLAYED when the code was already consumed (single use);
* EXPIRED from ``issued_ms + pair_code_ttl_ms`` on (the boundary itself is expired);
* ACCEPTED for the right code: the code is consumed and the failure count restarts;
* WRONG otherwise, a malformed presentation included: one failure is counted, and the
  ``pair_max_failures``-th starts a ``pair_lockout_ms`` lockout and restarts the count.

The digests are compared with ``hmac.compare_digest``. Every answer but ACCEPTED raises a
SECURITY_EVENT (``PairingAttempt.security_event``). CHOICE (the plan is silent on the lockout
scope): GLOBAL to the pairing endpoint (``LOCKOUT_SCOPE``). ``attempt`` takes no client identity,
so the failures of every client count toward one lockout that refuses every client, and
``issue_pairing`` carries the endpoint's failures and lockout over to a newly issued code, so a new
code never lifts a lockout. A per-client count would let a guesser with several source addresses
multiply his attempts, and the allow-list holds two clients only.

Devices. ``device_token_from_bytes`` turns 32 random bytes drawn by the caller (256 bits) into 43
base64url characters without padding; ``parse_device_token`` accepts exactly that canonical form
and ``token_digest`` is the SHA-256 hex of the token text, the only form stored. ``DeviceRecord``
holds that digest, ``paired_ms``, ``last_seen_ms`` and ``revoked``. ``device_status`` answers, in
this order, REVOKED, MAX_EXPIRED (from ``paired_ms + device_max_ms`` on), IDLE_EXPIRED (from
``last_seen_ms + device_idle_ms`` on) or ACTIVE. ``admit_new_device`` refuses a new device while
``max_devices`` devices are active; it never evicts one (the plan names no eviction).

Cookie. ``set_cookie_header`` answers exactly ``__Host-trader_dev=<token>; HttpOnly; Secure;
SameSite=Strict; Path=/``. CHOICE: neither Max-Age nor Expires, as in the plan's attribute list;
the server's record (idle 30 days, at most 180 days, revoke) is the only authority on a device's
life, and a browser that drops the session cookie only costs a new pairing. The iOS fallback
without the ``__Host-`` prefix is UNVERIFIED: ``UNVERIFIED_IOS_FALLBACK_COOKIE_NAME`` names it,
and nothing here selects or accepts it. The name differs from the safe-box device cookie
(.cache/si-design/PLAN.md 4.8 and its note that cookies are not isolated by port).
``device_cookie_from_header`` reads the one device cookie of a Cookie request header (RFC 6265
section 4.2.1) and refuses a missing, repeated or malformed one, naming only the reason.

No repr, str or error text holds a raw code or token: the state types hold digests only, and the
raw values never enter them.
"""

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final

MAX_MS: Final = 2**63 - 1
MAX_COUNT: Final = 2**31 - 1
"""Engineering bound, no document id: the largest failure count or device count a policy names."""
DAY_MS: Final = 86_400_000

PAIR_CODE_BYTES: Final = 5
PAIR_CODE_CHARS: Final = 8
DEVICE_TOKEN_BYTES: Final = 32
DEVICE_TOKEN_CHARS: Final = 43
MAX_COOKIE_HEADER_CHARS: Final = 8_192
"""Engineering bound, no document id: the longest Cookie request header read (8 KiB)."""

DEVICE_COOKIE_NAME: Final = "__Host-trader_dev"
UNVERIFIED_IOS_FALLBACK_COOKIE_NAME: Final = "trader_dev"
"""FN2: the same attributes without the ``__Host-`` prefix if iOS refuses the prefix on an IP
host. UNVERIFIED: named only, never selected by ``set_cookie_header`` nor accepted by
``device_cookie_from_header``."""
_COOKIE_ATTRIBUTES: Final = "HttpOnly; Secure; SameSite=Strict; Path=/"

_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_PAIR_CODE: Final = re.compile(r"[A-Z2-7a-z]{8}")
_DEVICE_TOKEN: Final = re.compile(r"[A-Za-z0-9_-]{43}")
_COOKIE_NAME_CHARS: Final = r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+"
_COOKIE_OCTETS: Final = r"[\x21\x23-\x2B\x2D-\x3A\x3C-\x5B\x5D-\x7E]*"
_COOKIE_PAIR: Final = re.compile(
    "(?P<name>"
    + _COOKIE_NAME_CHARS
    + ")=(?P<value>"
    + _COOKIE_OCTETS
    + '|"'
    + _COOKIE_OCTETS
    + '")'
)
_OPTIONAL_WHITESPACE: Final = " \t"


def _natural(value: object, what: str, *, minimum: int = 0, maximum: int = MAX_MS) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{what} must be a native integer in [{minimum}, {maximum}]")
    return value


def _flag(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{what} must be a native bool")
    return value


def _digest(value: object, what: str) -> str:
    if type(value) is not str or _DIGEST.fullmatch(value) is None:
        raise ValueError(f"{what} must be 64 lower case hex characters")
    return value


def _elapsed(since_ms: int, now_ms: object, what: str) -> int:
    now = _natural(now_ms, "now_ms")
    if now < since_ms:
        raise ValueError(f"now_ms precedes {what}")
    return now - since_ms


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


@dataclass(frozen=True, slots=True)
class DevicePolicy:
    """Pairing and device limits (ms and counts), validated."""

    pair_code_ttl_ms: int = 600_000
    pair_max_failures: int = 5
    pair_lockout_ms: int = 900_000
    device_idle_ms: int = 30 * DAY_MS
    device_max_ms: int = 180 * DAY_MS
    max_devices: int = 4

    def __post_init__(self) -> None:
        for what in ("pair_code_ttl_ms", "pair_lockout_ms", "device_idle_ms", "device_max_ms"):
            _natural(getattr(self, what), what, minimum=1)
        _natural(self.pair_max_failures, "pair_max_failures", minimum=1, maximum=MAX_COUNT)
        _natural(self.max_devices, "max_devices", minimum=1, maximum=MAX_COUNT)
        if self.device_idle_ms > self.device_max_ms:
            raise ValueError("device_idle_ms must not exceed device_max_ms")


DEFAULT_DEVICE_POLICY: Final = DevicePolicy()
"""The plan values of FN2 and of the keys runtime.dash.pair_code_ttl_s (600),
pair_max_failures (5), pair_lockout_s (900), device_idle_days (30), device_max_days (180) and
max_devices (4), in milliseconds; a registered key replaces its default here."""


def _policy(value: object) -> DevicePolicy:
    if type(value) is not DevicePolicy:
        raise ValueError("policy must be a DevicePolicy")
    return value


# --- the pairing code -----------------------------------------------------------------------------


def pair_code_from_bytes(raw: bytes) -> str:
    """The 8 RFC 4648 base32 characters of exactly 5 random bytes drawn by the caller."""
    if type(raw) is not bytes or len(raw) != PAIR_CODE_BYTES:
        raise ValueError("a pair code is made of exactly 5 bytes")
    return base64.b32encode(raw).decode("ascii")


def parse_pair_code(text: object) -> str:
    """The upper case pair code, or ValueError; ASCII lower case letters are folded."""
    if type(text) is not str or _PAIR_CODE.fullmatch(text) is None:
        raise ValueError("pair code outside its grammar")
    return text.upper()


def code_digest(code: str) -> str:
    """The SHA-256 hex of the upper case pair code: the only form stored."""
    return _sha256_hex(parse_pair_code(code))


class LockoutScope(StrEnum):
    """Who a lockout refuses. One member on purpose: the whole pairing endpoint."""

    GLOBAL = "GLOBAL"


LOCKOUT_SCOPE: Final = LockoutScope.GLOBAL


class PairOutcome(StrEnum):
    ACCEPTED = "ACCEPTED"
    WRONG = "WRONG"
    EXPIRED = "EXPIRED"
    LOCKED_OUT = "LOCKED_OUT"
    REPLAYED = "REPLAYED"


@dataclass(frozen=True, slots=True)
class PairingState:
    """The pairing endpoint: its live code (digest only), failures and lockout."""

    code_digest: str
    issued_ms: int
    consumed: bool = False
    failures: int = 0
    lockout_until_ms: int = 0
    """0 is no lockout; a lockout ends AT this instant (the boundary is no longer locked)."""

    def __post_init__(self) -> None:
        _digest(self.code_digest, "code_digest")
        _natural(self.issued_ms, "issued_ms")
        _flag(self.consumed, "consumed")
        _natural(self.failures, "failures", maximum=MAX_COUNT)
        _natural(self.lockout_until_ms, "lockout_until_ms")


@dataclass(frozen=True, slots=True)
class PairingAttempt:
    """The answer to one presented code and the endpoint's state after it."""

    outcome: PairOutcome
    state: PairingState

    def __post_init__(self) -> None:
        if type(self.outcome) is not PairOutcome or type(self.state) is not PairingState:
            raise ValueError("an attempt holds a PairOutcome and a PairingState")

    @property
    def security_event(self) -> bool:
        """Every answer but ACCEPTED raises a SECURITY_EVENT (FN2: a refusal raises one)."""
        return self.outcome is not PairOutcome.ACCEPTED


def issue_pairing(digest: str, now_ms: int, previous: PairingState | None = None) -> PairingState:
    """The endpoint with a newly issued code; GLOBAL scope keeps its failures and lockout."""
    if previous is None:
        return PairingState(digest, now_ms)
    if type(previous) is not PairingState:
        raise ValueError("previous must be a PairingState")
    _elapsed(previous.issued_ms, now_ms, "the previous issued_ms")
    return PairingState(
        digest,
        now_ms,
        failures=previous.failures,
        lockout_until_ms=previous.lockout_until_ms,
    )


def _code_matches(presented: object, stored_digest: str) -> bool:
    """A malformed presentation never matches; a well-formed one is compared in constant time."""
    try:
        canonical = parse_pair_code(presented)
    except ValueError:
        return False
    return hmac.compare_digest(_sha256_hex(canonical), stored_digest)


def _wrong(state: PairingState, now_ms: int, policy: DevicePolicy) -> PairingAttempt:
    failures = state.failures + 1
    if failures >= policy.pair_max_failures:
        until = min(now_ms + policy.pair_lockout_ms, MAX_MS)
        return PairingAttempt(PairOutcome.WRONG, replace(state, failures=0, lockout_until_ms=until))
    return PairingAttempt(PairOutcome.WRONG, replace(state, failures=failures))


def attempt(
    state: PairingState,
    presented: object,
    now_ms: int,
    policy: DevicePolicy = DEFAULT_DEVICE_POLICY,
) -> PairingAttempt:
    """Judge one presented code at ``now_ms`` (order: lockout, replay, expiry, the code)."""
    if type(state) is not PairingState:
        raise ValueError("state must be a PairingState")
    checked = _policy(policy)
    age = _elapsed(state.issued_ms, now_ms, "issued_ms")
    if now_ms < state.lockout_until_ms:
        return PairingAttempt(PairOutcome.LOCKED_OUT, state)
    if state.consumed:
        return PairingAttempt(PairOutcome.REPLAYED, state)
    if age >= checked.pair_code_ttl_ms:
        return PairingAttempt(PairOutcome.EXPIRED, state)
    if _code_matches(presented, state.code_digest):
        return PairingAttempt(PairOutcome.ACCEPTED, replace(state, consumed=True, failures=0))
    return _wrong(state, now_ms, checked)


# --- the device token and record --------------------------------------------------------------


def _base64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def device_token_from_bytes(raw: bytes) -> str:
    """The 43 base64url characters (no padding) of exactly 32 random bytes drawn by the caller."""
    if type(raw) is not bytes or len(raw) != DEVICE_TOKEN_BYTES:
        raise ValueError("a device token is made of exactly 32 bytes")
    return _base64url(raw)


def parse_device_token(text: object) -> str:
    """The token itself when it is the canonical text of 32 bytes, else ValueError."""
    if type(text) is not str or _DEVICE_TOKEN.fullmatch(text) is None:
        raise ValueError("device token outside its grammar")
    if _base64url(base64.urlsafe_b64decode(text + "=")) != text:
        raise ValueError("device token is not canonical")
    return text


def token_digest(token: str) -> str:
    """The SHA-256 hex of the device token text: the only form stored."""
    return _sha256_hex(parse_device_token(token))


class DeviceStatus(StrEnum):
    ACTIVE = "ACTIVE"
    IDLE_EXPIRED = "IDLE_EXPIRED"
    MAX_EXPIRED = "MAX_EXPIRED"
    REVOKED = "REVOKED"


@dataclass(frozen=True, slots=True)
class DeviceRecord:
    """One paired device: its token digest, when it paired and was last seen, and revocation."""

    token_digest: str
    paired_ms: int
    last_seen_ms: int
    revoked: bool = False

    def __post_init__(self) -> None:
        _digest(self.token_digest, "token_digest")
        _natural(self.paired_ms, "paired_ms")
        _natural(self.last_seen_ms, "last_seen_ms")
        _flag(self.revoked, "revoked")
        if self.last_seen_ms < self.paired_ms:
            raise ValueError("last_seen_ms precedes paired_ms")


def device_status(
    record: DeviceRecord, now_ms: int, policy: DevicePolicy = DEFAULT_DEVICE_POLICY
) -> DeviceStatus:
    """The device's state at ``now_ms`` (order: revoked, maximum life, idle)."""
    if type(record) is not DeviceRecord:
        raise ValueError("record must be a DeviceRecord")
    checked = _policy(policy)
    idle = _elapsed(record.last_seen_ms, now_ms, "last_seen_ms")
    if record.revoked:
        return DeviceStatus.REVOKED
    if now_ms - record.paired_ms >= checked.device_max_ms:
        return DeviceStatus.MAX_EXPIRED
    if idle >= checked.device_idle_ms:
        return DeviceStatus.IDLE_EXPIRED
    return DeviceStatus.ACTIVE


def admit_new_device(active_count: int, policy: DevicePolicy = DEFAULT_DEVICE_POLICY) -> bool:
    """True while fewer than ``max_devices`` devices are active; nothing is ever evicted."""
    checked = _policy(policy)
    return _natural(active_count, "active_count") < checked.max_devices


# --- the device cookie -------------------------------------------------------------------------


def set_cookie_header(token: str) -> str:
    """The Set-Cookie value that hands a device its token (no Max-Age: see the module text)."""
    return f"{DEVICE_COOKIE_NAME}={parse_device_token(token)}; {_COOKIE_ATTRIBUTES}"


class CookieRefusal(StrEnum):
    MISSING = "MISSING"
    DUPLICATE = "DUPLICATE"
    MALFORMED = "MALFORMED"


class DeviceCookieError(ValueError):
    """The Cookie header holds no single well-formed device cookie; names the reason only."""

    def __init__(self, reason: CookieRefusal) -> None:
        super().__init__(f"device cookie refused: {reason.value}")
        self.reason = reason


def device_cookie_from_header(cookie_header: object) -> str:
    """The device token of the one ``__Host-trader_dev`` pair of a Cookie request header."""
    if type(cookie_header) is not str or not 0 < len(cookie_header) <= MAX_COOKIE_HEADER_CHARS:
        raise DeviceCookieError(CookieRefusal.MALFORMED)
    values: list[str] = []
    for pair in cookie_header.split(";"):
        match = _COOKIE_PAIR.fullmatch(pair.strip(_OPTIONAL_WHITESPACE))
        if match is None:
            raise DeviceCookieError(CookieRefusal.MALFORMED)
        if match["name"] == DEVICE_COOKIE_NAME:
            values.append(match["value"])
    if not values:
        raise DeviceCookieError(CookieRefusal.MISSING)
    if len(values) > 1:
        raise DeviceCookieError(CookieRefusal.DUPLICATE)
    try:
        token = parse_device_token(values[0])
    except ValueError:
        raise DeviceCookieError(CookieRefusal.MALFORMED) from None
    return token
