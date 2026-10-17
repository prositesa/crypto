"""The key-permission and account-mode verdicts of the multi-venue build (L0).

"May this key trade futures for the program, can it move funds out, and is the account in the
modes the program trades under?" Each venue reports a key's permissions in its own words (Bybit
``GET /v5/user/query-api``, OKX ``GET /api/v5/account/config``; the Binance row wraps the existing
``ExchangeKeyModel`` and lives in ``trader_domain.binance_keys``). The adapters parse those answers
into the fact models below (tasks MV9 and MV10) and the judges here turn them into ONE
``KeyPermissions`` verdict per venue, listing every problem at once (the readme row "Connecting or
renewing a key runs a full check first").

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md section 4.6, conflict
    C4 (the modes are written once at activation while flat), C26 (a withdrawal permission found
    ON), task MV2 and the UNVERIFIED item U-3), checked against the saved OKX documentation copy
    (.cache/mv-design/okx-v5/okx-docs-v5-en.txt, "Get account configuration").
Filled in: multi-venue task MV2.

The verdict is the WORST of its findings: FAIL, then UNKNOWN, then WARN, then PASS; no finding is
PASS. A fact the venue did not report is a NOT_REPORTED finding (UNKNOWN): UNKNOWN is never PASS,
and ``KeyPermissions`` itself refuses a PASS while ``trade``, ``withdraw`` or ``transfer`` is not
known. Every finding names its SCOPE, which tells the venue state machine (task MV3) what follows:

* KEY: the key's own permissions, binding or lifetime; a FAIL needs his new key (BLOCKED_PERMISSION).
* FUNDS: the key can withdraw or transfer funds; a FAIL is HUMAN-only, HALTs that venue and pauses
  new entries on every venue until he confirms (plan C26, his answer Q14).
* ACCOUNT: the account's level, type or role, which only he can change (the program never writes
  the account level: plan C4); a FAIL blocks that venue until his fix passes (BLOCKED_MODE).
* SETUP: a mode the program writes ONCE at activation while the account is flat (plan C4, his
  answer Q6): a WARN, never a reason to refuse the key.

Bybit (``judge_bybit``): ``readOnly`` must be 0; ``ContractTrade`` must hold ``Order`` and
``Position`` OR ``Derivatives`` must hold ``DerivativesTrade`` (which one a unified account needs is
UNVERIFIED, U-3, so either is enough); anything in ``Wallet`` is a FUNDS FAIL (``Withdraw``,
``AccountTransfer``, ``SubMemberTransfer`` and any other entry of the funds group); every other
group (Spot, Options, Exchange, Earn, CopyTrading, ...) must be empty; ``isFixApi`` true is a FAIL;
``uta`` must be 1 (an ACCOUNT fact the same read reports); no bound IP (``ips`` empty or ``*``) is
a WARN; the expiry is the earlier of ``expiredAt`` and the read moment plus ``deadlineDay`` days,
and a key past it FAILs.

OKX (``judge_okx``): ``perm`` split on "," (exact tokens, never a substring) must contain
``trade``; ``withdraw`` is a FUNDS FAIL; a token this code does not know is a FAIL; ``acctLv`` must
be "2" (Futures mode), ``type`` "0" or "1" (main or standard sub-account) and ``roleType`` "0" (no
lead or copy trader): ACCOUNT facts; ``posMode`` ``net_mode`` and ``ctIsoMode`` ``automatic`` are
SETUP items; ``ip`` "" is a WARN. OKX lists no transfer permission (``perm`` holds ``read_only``,
``trade`` and ``withdraw`` only), so ``transfer`` is False there; whether ``trade`` lets a key move
funds between its own funding and trading accounts is UNVERIFIED (the documentation of the funds
transfer speaks of a "Transfer privilege"), and the program has no transfer path at all (plan
section 5.1, law 6).

The account modes (``bybit_account_modes``, ``okx_account_modes``) map each venue's mode facts onto
the venue-neutral ``AccountModes`` of the risk inputs (task MV1) and list the one-time SETUP
writes. Whether the venue has locked the account's trading is not in these reads; the caller
passes what it knows (None when it does not, which the engine refuses).

No I/O, no clock (the read moment is data), no configuration value.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, model_validator

from trader_domain.risk_inputs import AccountModes
from trader_domain.venues import VenueId

__all__ = [
    "DAY_MS",
    "SUBJECT_MAX_CHARS",
    "AccountModeCheck",
    "BybitAccountFacts",
    "BybitKeyFacts",
    "FindingScope",
    "KeyFinding",
    "KeyPermissions",
    "KeyReason",
    "KeyRights",
    "KeyVerdict",
    "ModeSetting",
    "OkxConfigFacts",
    "PermissionGroup",
    "bybit_account_modes",
    "finding",
    "judge_bybit",
    "judge_okx",
    "okx_account_modes",
    "unreported",
    "worst_verdict",
]

DAY_MS: Final = 86_400_000
SUBJECT_MAX_CHARS: Final = 96
"""The longest subject of a finding (engineering bound, no document id: a display name)."""
"""Milliseconds in a day: Bybit ``deadlineDay`` counts whole days."""
_TimeMs = Annotated[StrictInt, Field(ge=0)]


# ---------------------------------------------------------------------------------------------
# The verdict vocabulary
# ---------------------------------------------------------------------------------------------


class KeyVerdict(StrEnum):
    """The verdict of a key check. UNKNOWN is never PASS."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


_SEVERITY: Final = (KeyVerdict.FAIL, KeyVerdict.UNKNOWN, KeyVerdict.WARN, KeyVerdict.PASS)
"""The worst wins: FAIL, then UNKNOWN, then WARN, then PASS (the preflight's order)."""


def worst_verdict(verdicts: Iterable[KeyVerdict]) -> KeyVerdict:
    """The worst of ``verdicts``; PASS when there is none."""
    return min(verdicts, key=_SEVERITY.index, default=KeyVerdict.PASS)


class FindingScope(StrEnum):
    """What a finding is about, and so what follows from it (module docstring)."""

    KEY = "KEY"
    FUNDS = "FUNDS"
    ACCOUNT = "ACCOUNT"
    SETUP = "SETUP"


class KeyReason(StrEnum):
    """Why a key check found something (appended only). ``_REASON_RULES`` is total over it.

    WITHDRAW_ENABLED, TRANSFER_ENABLED: the key can move funds out. TRADE_NOT_ENABLED: the key
    lacks the futures trading permission. READ_ONLY_KEY: the venue says the key reads only.
    PERMISSION_NOT_ALLOWED: a permission the program has no use for is on. PERMISSION_HELD: a
    permission is on and held by the user's decision (the Binance key model of 2026-10-10).
    PERMISSION_UNDECIDED: a permission no decision names is on. PERMISSION_UNKNOWN: a permission
    name this code does not know. READ_KEY_CAN_TRADE: the READ key of the two-key model can trade.
    SINGLE_KEY_MODEL: one key carries trading permissions (a recorded departure). FIX_API_KEY: a
    FIX API key. IP_NOT_BOUND: the key works from any address. KEY_EXPIRED: the key is past its
    expiry. ACCOUNT_NOT_UNIFIED, ACCOUNT_LEVEL_UNSUPPORTED, ACCOUNT_TYPE_UNSUPPORTED,
    ACCOUNT_ROLE_UNSUPPORTED: the account is not of a kind the program trades. POSITION_MODE_SETUP,
    MARGIN_MODE_SETUP: a mode the one-time setup writes. NOT_REPORTED: the venue did not say.
    """

    WITHDRAW_ENABLED = "WITHDRAW_ENABLED"
    TRANSFER_ENABLED = "TRANSFER_ENABLED"
    TRADE_NOT_ENABLED = "TRADE_NOT_ENABLED"
    READ_ONLY_KEY = "READ_ONLY_KEY"
    PERMISSION_NOT_ALLOWED = "PERMISSION_NOT_ALLOWED"
    PERMISSION_HELD = "PERMISSION_HELD"
    PERMISSION_UNDECIDED = "PERMISSION_UNDECIDED"
    PERMISSION_UNKNOWN = "PERMISSION_UNKNOWN"
    READ_KEY_CAN_TRADE = "READ_KEY_CAN_TRADE"
    SINGLE_KEY_MODEL = "SINGLE_KEY_MODEL"
    FIX_API_KEY = "FIX_API_KEY"
    IP_NOT_BOUND = "IP_NOT_BOUND"
    KEY_EXPIRED = "KEY_EXPIRED"
    ACCOUNT_NOT_UNIFIED = "ACCOUNT_NOT_UNIFIED"
    ACCOUNT_LEVEL_UNSUPPORTED = "ACCOUNT_LEVEL_UNSUPPORTED"
    ACCOUNT_TYPE_UNSUPPORTED = "ACCOUNT_TYPE_UNSUPPORTED"
    ACCOUNT_ROLE_UNSUPPORTED = "ACCOUNT_ROLE_UNSUPPORTED"
    POSITION_MODE_SETUP = "POSITION_MODE_SETUP"
    MARGIN_MODE_SETUP = "MARGIN_MODE_SETUP"
    NOT_REPORTED = "NOT_REPORTED"


@dataclass(frozen=True, slots=True)
class _ReasonRule:
    scopes: frozenset[FindingScope]
    verdicts: frozenset[KeyVerdict]


def _rule(scopes: Iterable[FindingScope], verdicts: Iterable[KeyVerdict]) -> _ReasonRule:
    return _ReasonRule(frozenset(scopes), frozenset(verdicts))


_KEY: Final = (FindingScope.KEY,)
_FAIL: Final = (KeyVerdict.FAIL,)
_WARN: Final = (KeyVerdict.WARN,)
_REASON_RULES: Final = MappingProxyType(
    {
        KeyReason.WITHDRAW_ENABLED: _rule((FindingScope.FUNDS,), _FAIL),
        KeyReason.TRANSFER_ENABLED: _rule((FindingScope.FUNDS,), _FAIL),
        KeyReason.TRADE_NOT_ENABLED: _rule(_KEY, (KeyVerdict.FAIL, KeyVerdict.WARN)),
        KeyReason.READ_ONLY_KEY: _rule(_KEY, _FAIL),
        KeyReason.PERMISSION_NOT_ALLOWED: _rule(_KEY, _FAIL),
        KeyReason.PERMISSION_HELD: _rule(_KEY, _WARN),
        KeyReason.PERMISSION_UNDECIDED: _rule(_KEY, _WARN),
        KeyReason.PERMISSION_UNKNOWN: _rule(_KEY, _FAIL),
        KeyReason.READ_KEY_CAN_TRADE: _rule(_KEY, _FAIL),
        KeyReason.SINGLE_KEY_MODEL: _rule(_KEY, _WARN),
        KeyReason.FIX_API_KEY: _rule(_KEY, _FAIL),
        KeyReason.IP_NOT_BOUND: _rule(_KEY, _WARN),
        KeyReason.KEY_EXPIRED: _rule(_KEY, _FAIL),
        KeyReason.ACCOUNT_NOT_UNIFIED: _rule((FindingScope.ACCOUNT,), _FAIL),
        KeyReason.ACCOUNT_LEVEL_UNSUPPORTED: _rule((FindingScope.ACCOUNT,), _FAIL),
        KeyReason.ACCOUNT_TYPE_UNSUPPORTED: _rule((FindingScope.ACCOUNT,), _FAIL),
        KeyReason.ACCOUNT_ROLE_UNSUPPORTED: _rule((FindingScope.ACCOUNT,), _FAIL),
        KeyReason.POSITION_MODE_SETUP: _rule((FindingScope.SETUP,), _WARN),
        KeyReason.MARGIN_MODE_SETUP: _rule((FindingScope.SETUP,), _WARN),
        KeyReason.NOT_REPORTED: _rule(tuple(FindingScope), (KeyVerdict.UNKNOWN,)),
    }
)
"""Each reason's allowed scopes and verdicts (TOTAL over ``KeyReason``; a test pins it): a funds
permission is always a FAIL, an unreported fact always UNKNOWN, a setup item always a WARN."""


class _Model(BaseModel):
    """Frozen, strict, no unknown field."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class KeyFinding(_Model):
    """One problem a key check found: why, how bad, about what, and the venue's own word for the
    field or permission (``subject``; a name, never a secret or an address)."""

    reason: KeyReason
    verdict: KeyVerdict
    scope: FindingScope
    subject: StrictStr = Field(min_length=1, max_length=SUBJECT_MAX_CHARS)

    @model_validator(mode="after")
    def _allowed(self) -> Self:
        rule = _REASON_RULES[self.reason]
        if self.scope not in rule.scopes or self.verdict not in rule.verdicts:
            raise ValueError("this reason does not take that scope or verdict")
        return self


def finding(
    reason: KeyReason, verdict: KeyVerdict, scope: FindingScope, subject: str
) -> KeyFinding:
    """A finding (the judges' shorthand). A subject is a display name: a longer one (an unknown
    permission name the venue sent) is cut to ``SUBJECT_MAX_CHARS``."""
    return KeyFinding(
        reason=reason, verdict=verdict, scope=scope, subject=subject[:SUBJECT_MAX_CHARS]
    )


def unreported(scope: FindingScope, subject: str) -> KeyFinding:
    """The venue did not report ``subject``: UNKNOWN, never PASS."""
    return finding(KeyReason.NOT_REPORTED, KeyVerdict.UNKNOWN, scope, subject)


class KeyPermissions(_Model):
    """What one venue's key may do, and the verdict (plan task MV2).

    ``trade``: the key can place futures orders. ``read_only``: the venue says it can only read.
    ``withdraw``, ``transfer``: it can move funds out (withdrawals; internal, universal or
    sub-account transfers). ``other_groups``: the venue's names of other permissions found on.
    ``ip_bound``: it works only from listed addresses. ``expires_at_ms``: its expiry (exchange
    time), None when the venue reports none. ``verdict``: the worst of ``reasons``. None in a fact
    means the venue did not say.

    Raises (on construction):
        ValueError: the verdict is not the worst finding, a finding repeats, the verdict is PASS
            while ``trade``, ``withdraw`` or ``transfer`` is unknown, or ``withdraw`` is True
            without a FUNDS FAIL.
    """

    venue: VenueId
    trade: StrictBool | None
    read_only: StrictBool | None
    withdraw: StrictBool | None
    transfer: StrictBool | None
    other_groups: tuple[StrictStr, ...]
    ip_bound: StrictBool | None
    expires_at_ms: _TimeMs | None
    verdict: KeyVerdict
    reasons: tuple[KeyFinding, ...]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.verdict is not worst_verdict(item.verdict for item in self.reasons):
            raise ValueError("the verdict is the worst of the findings")
        pairs = [(item.reason, item.subject) for item in self.reasons]
        if len(set(pairs)) != len(pairs) or len(set(self.other_groups)) != len(self.other_groups):
            raise ValueError("a finding or a permission name repeats")
        unknown = None in (self.trade, self.withdraw, self.transfer)
        if unknown and self.verdict is KeyVerdict.PASS:
            raise ValueError("UNKNOWN is never PASS: a key whose rights are not known cannot pass")
        if self.withdraw is True and not self.funds_access:
            raise ValueError("a key that can withdraw is a FUNDS FAIL")
        return self

    @classmethod
    def of_findings(
        cls,
        venue: VenueId,
        *,
        facts: "KeyRights",
        other_groups: Iterable[str],
        ip_bound: bool | None,
        expires_at_ms: int | None,
        reasons: Iterable[KeyFinding],
    ) -> Self:
        """The verdict of a venue's findings: the worst of them (the judges build it this way)."""
        found = tuple(reasons)
        return cls(
            venue=venue,
            trade=facts.trade,
            read_only=facts.read_only,
            withdraw=facts.withdraw,
            transfer=facts.transfer,
            other_groups=tuple(other_groups),
            ip_bound=ip_bound,
            expires_at_ms=expires_at_ms,
            verdict=worst_verdict(item.verdict for item in found),
            reasons=found,
        )

    @property
    def funds_access(self) -> bool:
        """True when a finding says the key can move funds out (a FUNDS FAIL: HUMAN only, C26)."""
        return any(
            item.scope is FindingScope.FUNDS and item.verdict is KeyVerdict.FAIL
            for item in self.reasons
        )

    def findings_of(self, scope: FindingScope) -> tuple[KeyFinding, ...]:
        """The findings of one scope, in order."""
        return tuple(item for item in self.reasons if item.scope is scope)


@dataclass(frozen=True, slots=True)
class KeyRights:
    """The four rights a judge derived from a venue's answer (None: not known)."""

    trade: bool | None
    read_only: bool | None
    withdraw: bool | None
    transfer: bool | None


# ---------------------------------------------------------------------------------------------
# Bybit
# ---------------------------------------------------------------------------------------------


class PermissionGroup(_Model):
    """One group of Bybit ``permissions``: its name and the permissions granted in it."""

    name: StrictStr = Field(min_length=1, max_length=64)
    granted: tuple[StrictStr, ...]


class BybitKeyFacts(_Model):
    """``GET /v5/user/query-api`` as the adapter read it (task MV9 wires it); None: not reported.

    ``read_only`` is ``readOnly`` (0 read and write, 1 read only); ``permissions`` the groups;
    ``ips`` the bound addresses (``*`` is any); ``is_fix_api`` ``isFixApi``; ``uta`` (1 a unified
    trade account); ``expired_at_ms`` ``expiredAt`` in milliseconds (None: none given);
    ``deadline_day`` ``deadlineDay`` (a negative value: none); ``as_of_ms`` the read moment in
    exchange time.
    """

    read_only: StrictInt | None
    permissions: tuple[PermissionGroup, ...] | None
    ips: tuple[StrictStr, ...] | None
    is_fix_api: StrictBool | None
    uta: StrictInt | None
    expired_at_ms: _TimeMs | None
    deadline_day: StrictInt | None
    as_of_ms: _TimeMs

    @model_validator(mode="after")
    def _distinct_groups(self) -> Self:
        names = [group.name for group in self.permissions or ()]
        if len(set(names)) != len(names):
            raise ValueError("a permission group repeats")
        return self


_BYBIT_READ_WRITE: Final = 0
_BYBIT_READ_ONLY: Final = 1
_BYBIT_UNIFIED: Final = 1
_BYBIT_TRADE_GROUPS: Final = MappingProxyType(
    {
        "ContractTrade": frozenset({"Order", "Position"}),
        "Derivatives": frozenset({"DerivativesTrade"}),
    }
)
"""Either group, holding these, lets a unified account trade USDT perpetuals (U-3: which one it
needs is UNVERIFIED, so either is enough). More permissions inside them are allowed."""
_BYBIT_FUNDS_GROUP: Final = "Wallet"
_BYBIT_WITHDRAW: Final = "Withdraw"
_ANY_ADDRESS: Final = "*"


def _bybit_groups(
    groups: tuple[PermissionGroup, ...],
) -> tuple[bool, bool, bool, list[str], list[KeyFinding]]:
    """(trade groups, withdraw, transfer, other groups on, findings) of Bybit's groups."""
    granted = {group.name: frozenset(group.granted) for group in groups}
    trade = any(
        needed <= granted.get(name, frozenset()) for name, needed in _BYBIT_TRADE_GROUPS.items()
    )
    funds = sorted(granted.get(_BYBIT_FUNDS_GROUP, frozenset()))
    withdraw = _BYBIT_WITHDRAW in funds
    transfer = any(name != _BYBIT_WITHDRAW for name in funds)
    found: list[KeyFinding] = []
    if not trade:
        found.append(
            finding(
                KeyReason.TRADE_NOT_ENABLED,
                KeyVerdict.FAIL,
                FindingScope.KEY,
                "ContractTrade.Order+Position or Derivatives.DerivativesTrade",
            )
        )
    for name in funds:
        reason = (
            KeyReason.WITHDRAW_ENABLED if name == _BYBIT_WITHDRAW else KeyReason.TRANSFER_ENABLED
        )
        found.append(finding(reason, KeyVerdict.FAIL, FindingScope.FUNDS, f"Wallet.{name}"))
    allowed = {*_BYBIT_TRADE_GROUPS, _BYBIT_FUNDS_GROUP}
    others = sorted(name for name, names in granted.items() if names and name not in allowed)
    found.extend(
        finding(KeyReason.PERMISSION_NOT_ALLOWED, KeyVerdict.FAIL, FindingScope.KEY, name)
        for name in others
    )
    return trade, withdraw, transfer, others, found


def _bybit_expiry(facts: BybitKeyFacts) -> int | None:
    """The earlier of ``expiredAt`` and the read moment plus ``deadlineDay`` days; None if
    neither is given (a negative ``deadlineDay`` gives none)."""
    moments = []
    if facts.expired_at_ms is not None:
        moments.append(facts.expired_at_ms)
    if facts.deadline_day is not None and facts.deadline_day >= 0:
        moments.append(facts.as_of_ms + facts.deadline_day * DAY_MS)
    return min(moments, default=None)


def _bybit_read_only(value: int | None, found: list[KeyFinding]) -> bool | None:
    if value is None or value not in {_BYBIT_READ_WRITE, _BYBIT_READ_ONLY}:
        found.append(unreported(FindingScope.KEY, "readOnly"))
        return None
    if value == _BYBIT_READ_ONLY:
        found.append(
            finding(KeyReason.READ_ONLY_KEY, KeyVerdict.FAIL, FindingScope.KEY, "readOnly")
        )
        return True
    return False


def _bybit_rights(
    facts: BybitKeyFacts, read_only: bool | None, found: list[KeyFinding]
) -> tuple[KeyRights, list[str]]:
    if facts.permissions is None:
        found.append(unreported(FindingScope.KEY, "permissions"))
        return KeyRights(trade=None, read_only=read_only, withdraw=None, transfer=None), []
    groups_trade, withdraw, transfer, others, group_findings = _bybit_groups(facts.permissions)
    found.extend(group_findings)
    trade: bool | None = None
    if read_only is True or not groups_trade:
        trade = False
    elif read_only is False:
        trade = True
    rights = KeyRights(trade=trade, read_only=read_only, withdraw=withdraw, transfer=transfer)
    return rights, others


def _bybit_flags(facts: BybitKeyFacts, found: list[KeyFinding]) -> None:
    if facts.is_fix_api is None:
        found.append(unreported(FindingScope.KEY, "isFixApi"))
    elif facts.is_fix_api:
        found.append(finding(KeyReason.FIX_API_KEY, KeyVerdict.FAIL, FindingScope.KEY, "isFixApi"))
    if facts.uta is None:
        found.append(unreported(FindingScope.ACCOUNT, "uta"))
    elif facts.uta != _BYBIT_UNIFIED:
        found.append(
            finding(KeyReason.ACCOUNT_NOT_UNIFIED, KeyVerdict.FAIL, FindingScope.ACCOUNT, "uta")
        )


def _bybit_binding(facts: BybitKeyFacts, found: list[KeyFinding]) -> bool | None:
    if facts.ips is None:
        found.append(unreported(FindingScope.KEY, "ips"))
        return None
    bound = bool(facts.ips) and _ANY_ADDRESS not in facts.ips
    if not bound:
        found.append(finding(KeyReason.IP_NOT_BOUND, KeyVerdict.WARN, FindingScope.KEY, "ips"))
    return bound


def judge_bybit(facts: BybitKeyFacts) -> KeyPermissions:
    """The verdict of a Bybit key (module docstring), every problem listed at once."""
    found: list[KeyFinding] = []
    read_only = _bybit_read_only(facts.read_only, found)
    rights, others = _bybit_rights(facts, read_only, found)
    _bybit_flags(facts, found)
    ip_bound = _bybit_binding(facts, found)
    expires = _bybit_expiry(facts)
    if expires is not None and expires <= facts.as_of_ms:
        found.append(finding(KeyReason.KEY_EXPIRED, KeyVerdict.FAIL, FindingScope.KEY, "expiredAt"))
    return KeyPermissions.of_findings(
        VenueId.BYBIT,
        facts=rights,
        other_groups=others,
        ip_bound=ip_bound,
        expires_at_ms=expires,
        reasons=found,
    )


# ---------------------------------------------------------------------------------------------
# OKX
# ---------------------------------------------------------------------------------------------


class OkxConfigFacts(_Model):
    """``GET /api/v5/account/config`` as the adapter read it (task MV10 wires it); None: not
    reported. The fields keep OKX's own text: ``perm``, ``acctLv``, ``posMode``, ``ctIsoMode``,
    ``type`` (``account_type``), ``roleType`` and ``ip``."""

    perm: StrictStr | None
    acct_lv: StrictStr | None
    pos_mode: StrictStr | None
    ct_iso_mode: StrictStr | None
    account_type: StrictStr | None
    role_type: StrictStr | None
    ip: StrictStr | None


_OKX_READ: Final = "read_only"
_OKX_TRADE: Final = "trade"
_OKX_WITHDRAW: Final = "withdraw"
_OKX_TOKENS: Final = frozenset({_OKX_READ, _OKX_TRADE, _OKX_WITHDRAW})
"""The permission tokens of ``perm`` (DOC "Get account configuration": read_only, trade,
withdraw); any other token is unknown and FAILs."""
_OKX_FUTURES_MODE: Final = "2"
_OKX_ACCOUNT_TYPES: Final = frozenset({"0", "1"})
"""Main account and standard sub-account; managed and custody sub-accounts are not his to run."""
_OKX_GENERAL_USER: Final = "0"
_OKX_NET_MODE: Final = "net_mode"
_OKX_HEDGE_MODE: Final = "long_short_mode"
_OKX_AUTOMATIC: Final = "automatic"
_OKX_ONE_WAY: Final = MappingProxyType({_OKX_NET_MODE: True, _OKX_HEDGE_MODE: False})
_OKX_SINGLE_ASSET_LEVELS: Final = MappingProxyType({"1": False, "2": True, "3": False, "4": False})
"""``acctLv`` to "one pool's margin cannot be taken by another asset": Futures mode (2) keeps each
currency apart; spot (1) cannot trade swaps; multi-currency (3) and portfolio margin (4) share."""


def _okx_account(facts: OkxConfigFacts) -> list[KeyFinding]:
    found: list[KeyFinding] = []
    checks = (
        (facts.acct_lv, "acctLv", KeyReason.ACCOUNT_LEVEL_UNSUPPORTED, {_OKX_FUTURES_MODE}),
        (facts.account_type, "type", KeyReason.ACCOUNT_TYPE_UNSUPPORTED, _OKX_ACCOUNT_TYPES),
        (facts.role_type, "roleType", KeyReason.ACCOUNT_ROLE_UNSUPPORTED, {_OKX_GENERAL_USER}),
    )
    for value, subject, reason, allowed in checks:
        if value is None:
            found.append(unreported(FindingScope.ACCOUNT, subject))
        elif value not in allowed:
            found.append(finding(reason, KeyVerdict.FAIL, FindingScope.ACCOUNT, subject))
    setups = (
        (facts.pos_mode, "posMode", KeyReason.POSITION_MODE_SETUP, _OKX_NET_MODE),
        (facts.ct_iso_mode, "ctIsoMode", KeyReason.MARGIN_MODE_SETUP, _OKX_AUTOMATIC),
    )
    for value, subject, reason, wanted in setups:
        if value is None:
            found.append(unreported(FindingScope.SETUP, subject))
        elif value != wanted:
            found.append(finding(reason, KeyVerdict.WARN, FindingScope.SETUP, subject))
    return found


def judge_okx(facts: OkxConfigFacts) -> KeyPermissions:
    """The verdict of an OKX key (module docstring), every problem listed at once."""
    found: list[KeyFinding] = []
    trade: bool | None = None
    withdraw: bool | None = None
    transfer: bool | None = None
    others: list[str] = []
    if facts.perm is None:
        found.append(unreported(FindingScope.KEY, "perm"))
    else:
        tokens = facts.perm.split(",")
        trade = _OKX_TRADE in tokens
        withdraw = _OKX_WITHDRAW in tokens
        transfer = False
        others = sorted({token for token in tokens if token not in _OKX_TOKENS})
        if not trade:
            found.append(
                finding(KeyReason.TRADE_NOT_ENABLED, KeyVerdict.FAIL, FindingScope.KEY, "perm")
            )
        if withdraw:
            found.append(
                finding(
                    KeyReason.WITHDRAW_ENABLED, KeyVerdict.FAIL, FindingScope.FUNDS, "perm.withdraw"
                )
            )
        found.extend(
            finding(
                KeyReason.PERMISSION_UNKNOWN, KeyVerdict.FAIL, FindingScope.KEY, f"perm.{token}"
            )
            for token in others
        )
    found.extend(_okx_account(facts))
    ip_bound: bool | None = None
    if facts.ip is None:
        found.append(unreported(FindingScope.KEY, "ip"))
    else:
        ip_bound = facts.ip != ""
        if not ip_bound:
            found.append(finding(KeyReason.IP_NOT_BOUND, KeyVerdict.WARN, FindingScope.KEY, "ip"))
    return KeyPermissions.of_findings(
        VenueId.OKX,
        facts=KeyRights(
            trade=trade,
            read_only=None if trade is None else not trade,
            withdraw=withdraw,
            transfer=transfer,
        ),
        other_groups=others,
        ip_bound=ip_bound,
        expires_at_ms=None,
        reasons=found,
    )


# ---------------------------------------------------------------------------------------------
# The account modes and the one-time setup
# ---------------------------------------------------------------------------------------------


class ModeSetting(StrEnum):
    """A mode the program writes ONCE at activation, while the account is flat and only after the
    live lock and the venue licence exist (plan C4, answer Q6; task MV22 does the write).

    ONE_WAY_POSITIONS: Bybit one-way mode for USDT contracts, OKX ``net_mode``.
    ISOLATED_MARGIN: Bybit margin mode ``ISOLATED_MARGIN``.
    AUTOMATIC_ISOLATED_TRANSFERS: OKX ``ctIsoMode`` ``automatic``.
    """

    ONE_WAY_POSITIONS = "ONE_WAY_POSITIONS"
    ISOLATED_MARGIN = "ISOLATED_MARGIN"
    AUTOMATIC_ISOLATED_TRANSFERS = "AUTOMATIC_ISOLATED_TRANSFERS"


class AccountModeCheck(_Model):
    """A venue account's modes (``AccountModes`` of the risk inputs) and the one-time writes that
    would bring it to the modes the program trades under (``setup``, empty when none)."""

    venue: VenueId
    modes: AccountModes
    setup: tuple[ModeSetting, ...]

    @model_validator(mode="after")
    def _distinct(self) -> Self:
        if len(set(self.setup)) != len(self.setup):
            raise ValueError("a setup item repeats")
        return self


class BybitAccountFacts(_Model):
    """The Bybit mode facts as the adapter read them (task MV9); None: not reported.

    ``unified_margin_status``: ``unifiedMarginStatus`` of ``GET /v5/account/info`` (5 or 6: a
    unified trade account); ``margin_mode``: its ``marginMode`` (ISOLATED_MARGIN, REGULAR_MARGIN or
    PORTFOLIO_MARGIN); ``position_indices``: every ``positionIdx`` of ``GET /v5/position/list``
    (0: one-way; 1 and 2: the two sides of hedge mode).
    """

    unified_margin_status: StrictInt | None
    margin_mode: StrictStr | None
    position_indices: tuple[StrictInt, ...] | None


_BYBIT_UNIFIED_STATUSES: Final = frozenset({5, 6})
_BYBIT_ISOLATED: Final = "ISOLATED_MARGIN"
_BYBIT_SHARED_MARGIN: Final = frozenset({"REGULAR_MARGIN", "PORTFOLIO_MARGIN"})
_BYBIT_ONE_WAY_INDEX: Final = 0
_BYBIT_HEDGE_INDICES: Final = frozenset({1, 2})


def _bybit_one_way(indices: tuple[int, ...] | None) -> bool | None:
    if not indices:
        return None
    if any(index in _BYBIT_HEDGE_INDICES for index in indices):
        return False
    if all(index == _BYBIT_ONE_WAY_INDEX for index in indices):
        return True
    return None


def _bybit_single_asset(facts: BybitAccountFacts) -> bool | None:
    status = facts.unified_margin_status
    if status is not None and status not in _BYBIT_UNIFIED_STATUSES:
        return False
    if facts.margin_mode in _BYBIT_SHARED_MARGIN:
        return False
    if status is None or facts.margin_mode != _BYBIT_ISOLATED:
        return None
    return True


def bybit_account_modes(
    facts: BybitAccountFacts, *, trading_locked: bool | None
) -> AccountModeCheck:
    """The modes of a Bybit account and its one-time setup: one-way from ``positionIdx`` 0 on
    every row (a 1 or 2 is hedge mode); single-asset only for a unified account (status 5 or 6)
    in ``ISOLATED_MARGIN``; ``trading_locked`` as the caller knows it."""
    one_way = _bybit_one_way(facts.position_indices)
    setup: list[ModeSetting] = []
    if one_way is not True:
        setup.append(ModeSetting.ONE_WAY_POSITIONS)
    if facts.margin_mode != _BYBIT_ISOLATED:
        setup.append(ModeSetting.ISOLATED_MARGIN)
    return AccountModeCheck(
        venue=VenueId.BYBIT,
        modes=AccountModes(
            one_way=one_way,
            single_asset_ok=_bybit_single_asset(facts),
            trading_locked=trading_locked,
        ),
        setup=tuple(setup),
    )


def okx_account_modes(facts: OkxConfigFacts, *, trading_locked: bool | None) -> AccountModeCheck:
    """The modes of an OKX account and its one-time setup: one-way for ``net_mode`` (hedge for
    ``long_short_mode``), single-asset for Futures mode (``acctLv`` 2), ``trading_locked`` as the
    caller knows it; setup writes ``net_mode`` and ``ctIsoMode`` ``automatic`` when not so."""
    one_way = _OKX_ONE_WAY.get(facts.pos_mode or "")
    setup: list[ModeSetting] = []
    if facts.pos_mode != _OKX_NET_MODE:
        setup.append(ModeSetting.ONE_WAY_POSITIONS)
    if facts.ct_iso_mode != _OKX_AUTOMATIC:
        setup.append(ModeSetting.AUTOMATIC_ISOLATED_TRANSFERS)
    return AccountModeCheck(
        venue=VenueId.OKX,
        modes=AccountModes(
            one_way=one_way,
            single_asset_ok=_OKX_SINGLE_ASSET_LEVELS.get(facts.acct_lv or ""),
            trading_locked=trading_locked,
        ),
        setup=tuple(setup),
    )
