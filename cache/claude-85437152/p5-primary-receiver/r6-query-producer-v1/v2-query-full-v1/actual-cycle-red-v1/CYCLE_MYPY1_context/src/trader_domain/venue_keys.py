"""The key-permission and account-mode verdicts of the multi-venue build (L0).

"May this key trade futures for the program, can it move funds out, and is the account in the
modes the program trades under?" Each venue reports a key's permissions in its own words (Bybit
``GET /v5/user/query-api``, OKX ``GET /api/v5/account/config``; the Binance row wraps the existing
``ExchangeKeyModel`` and lives in ``trader_domain.binance_keys``: a recorded departure from the MV2
and FV5 plan texts, which name this module, because the static rule VEN-4 keeps the lower-case
venue word out of every ``venue*.py`` module, and a Kraken judge of task KR3 meets the same rule).
The adapters parse those answers into the fact models below (tasks MV9 and MV10) and the judges
here turn them into ONE ``KeyPermissions`` verdict per venue, listing every problem at once (the
readme row "Connecting or renewing a key runs a full check first"). The verdict is the
futures-only one: every permission beyond futures trading must be off until the FV task FV5 and the
safe box's G2 change TOGETHER (MV AMENDMENT FV; FV plan conflict C-FV2).

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md section 4.6, conflict
    C4 (the modes are written once at activation while flat), C26 (a withdrawal permission found
    ON), task MV2, the MV AMENDMENT FV with its hand-off H-FV4 (2026-10-23), and the lane D
    verification of 2026-10-23 with its review corrections (MV-06, U-3)), checked against the saved
    OKX documentation copy (.cache/mv-design/okx-v5/okx-docs-v5-en.txt, "Get account
    configuration") and the FV research (.cache/fv-design/research/okx.md section 4).
Filled in: multi-venue task MV2.

The verdict is the WORST of its findings: FAIL, then UNKNOWN, then WARN, then PASS; no finding is
PASS. A fact the venue did not report is a NOT_REPORTED finding (UNKNOWN): UNKNOWN is never PASS,
and ``KeyPermissions`` itself refuses a PASS while ``trade``, ``withdraw`` or ``transfer`` is not
known. Every finding names its SCOPE, which tells the venue state machine (task MV3) what follows:

* KEY: the key's own permissions, binding or lifetime; a FAIL needs his new key
  (BLOCKED_PERMISSION).
* FUNDS: the key can withdraw or transfer funds; a FAIL is HUMAN-only, HALTs that venue and pauses
  new entries on every venue until he confirms (plan C26, his answer Q14).
* ACCOUNT: the account's level, type or role, which only he can change (the program never writes
  the account level: plan C4); a FAIL blocks that venue until his fix passes (BLOCKED_MODE).
* SETUP: a mode the program writes ONCE at activation while the account is flat (plan C4, his
  answer Q6): a WARN, never a reason to refuse the key.

Bybit (``judge_bybit``): ``readOnly`` must be 0. ``ContractTrade`` must hold ``Order`` and
``Position``: the requestable contract permission, while Bybit sets ``Derivatives`` by itself
(its request parameter was withdrawn on 2023-09-18), so ``Derivatives`` is neither required nor a
FAIL (lane D MV-06). That rule rests on the documentation by inference: a FAIL for a missing
``ContractTrade`` is PROVISIONAL until the A2 read-back of his key and the drill step D2 (error
10005 names the missing group) confirm it, and it stays a FAIL meanwhile (the conservative branch,
plan law 13). Anything in ``Wallet`` is a FUNDS FAIL (``Withdraw``, ``AccountTransfer``,
``SubMemberTransfer`` and any other entry of the funds group); every other group (Spot, Options,
Exchange, Earn, CopyTrading, ...) must be empty; ``isFixApi`` true is a FAIL; ``uta`` must be 1
(an ACCOUNT fact the same read reports); no bound IP (``ips`` empty or ``*``) is a WARN; the expiry
is the earlier of ``expiredAt`` and the read moment plus ``deadlineDay`` whole days (the earliest
moment the remaining days allow), and a key at or past it FAILs. A key with no bound IP expires
after 90 days and ``query-api`` reports its ``expiredAt`` and ``deadlineDay`` (lane D MV-13), so
such a key whose read gives no expiry moment is NOT_REPORTED (``expiredAt``), never "no expiry".

OKX (``judge_okx``): ``perm`` split on "," (exact tokens, never a substring) must contain
``trade``; ``withdraw`` and ``transfer`` are FUNDS FAILs (a Transfer key can move the trading
balance to a sub-account); ``loan`` and ``earn`` are FAILs; a token this code does not know is a
FAIL. OKX granted Transfer, Loan and Earn by itself to every key that had Trade (hand-off H-FV4),
so his key must be a NEW one with Read and Trade only. Whether ``perm`` reports those three at
all, and with these token strings, is UNVERIFIED (U-OKX-1; the documentation still lists
``read_only``, ``trade`` and ``withdraw`` only), so while ``OKX_PERM_REPORTS_NEW_PERMISSIONS`` is
False an absent token proves nothing: ``transfer`` is not known (a FUNDS NOT_REPORTED, beside KEY
ones for ``loan`` and ``earn``; never PASS) unless he confirmed at connect that the key holds Read
and Trade only (``confirmed_read_trade_only``: task MV22 asks, and every transfer bill raises an
alarm). A token that IS there wins over his confirmation, and a token this code does not know
voids it: it may be one of the three under a spelling U-OKX-1 has not seen, so ``transfer`` stays
not known. ``acctLv`` must be "2" (Futures mode), ``type`` "0" or "1" (main or standard
sub-account) and ``roleType`` "0" (no lead or copy trader): ACCOUNT facts; ``posMode``
``net_mode`` and ``ctIsoMode`` ``automatic`` are SETUP items; ``ip`` "" is a WARN.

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
    "OKX_PERM_REPORTS_NEW_PERMISSIONS",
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
"""Milliseconds in a day: Bybit ``deadlineDay`` counts whole days."""
SUBJECT_MAX_CHARS: Final = 96
"""The longest subject of a finding (engineering bound, no document id: a display name)."""
_TimeMs = Annotated[StrictInt, Field(ge=0)]


# ---------------------------------------------------------------------------------------------
# The verdict vocabulary
# ---------------------------------------------------------------------------------------------


class KeyVerdict(StrEnum):
    """The verdict of a key check. UNKNOWN is never PASS."""

    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential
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


@dataclass(frozen=True, slots=True)
class KeyRights:
    """The four rights a judge derived from a venue's answer (None: not known)."""

    trade: bool | None
    read_only: bool | None
    withdraw: bool | None
    transfer: bool | None


_UNKNOWN_RIGHTS: Final = KeyRights(trade=None, read_only=None, withdraw=None, transfer=None)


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
        facts: KeyRights,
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
    ``deadline_day`` ``deadlineDay``, the whole days left (0: the key expires at the read moment;
    a negative value: none; the adapter of task MV9 maps Bybit's own "no expiry" form to None or a
    negative value, never to 0); ``as_of_ms`` the read moment in exchange time.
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
_BYBIT_TRADE_GROUP: Final = "ContractTrade"
_BYBIT_TRADE_NEEDS: Final = frozenset({"Order", "Position"})
"""``ContractTrade`` must hold both (more entries inside it are allowed). PROVISIONAL (lane D
MV-06, by inference): a FAIL for their absence becomes final with the A2 read-back and D2."""
_BYBIT_TRADE_SUBJECT: Final = "ContractTrade.Order+Position"
_BYBIT_SELF_SET_GROUP: Final = "Derivatives"
"""Bybit sets ``Derivatives`` by itself (request parameter withdrawn 2023-09-18): neither required
nor a FAIL, whatever it holds (lane D MV-06)."""
_BYBIT_FUNDS_GROUP: Final = "Wallet"
_BYBIT_WITHDRAW: Final = "Withdraw"
_ANY_ADDRESS: Final = "*"
_BYBIT_TOLERATED_GROUPS: Final = frozenset(
    {_BYBIT_TRADE_GROUP, _BYBIT_SELF_SET_GROUP, _BYBIT_FUNDS_GROUP}
)
"""The groups that are not "another permission": the trade group, the self-set group, and the
funds group, which has its own FUNDS findings."""


@dataclass(frozen=True, slots=True)
class _BybitGroups:
    trade: bool
    withdraw: bool
    transfer: bool
    others: tuple[str, ...]
    findings: tuple[KeyFinding, ...]


def _bybit_groups(groups: tuple[PermissionGroup, ...]) -> _BybitGroups:
    """What Bybit's permission groups say, with every finding they owe."""
    granted = {group.name: frozenset(group.granted) for group in groups}
    trade = granted.get(_BYBIT_TRADE_GROUP, frozenset()) >= _BYBIT_TRADE_NEEDS
    funds = sorted(granted.get(_BYBIT_FUNDS_GROUP, frozenset()))
    found: list[KeyFinding] = []
    if not trade:
        found.append(
            finding(
                KeyReason.TRADE_NOT_ENABLED, KeyVerdict.FAIL, FindingScope.KEY, _BYBIT_TRADE_SUBJECT
            )
        )
    for name in funds:
        reason = (
            KeyReason.WITHDRAW_ENABLED if name == _BYBIT_WITHDRAW else KeyReason.TRANSFER_ENABLED
        )
        found.append(finding(reason, KeyVerdict.FAIL, FindingScope.FUNDS, f"Wallet.{name}"))
    others = tuple(
        sorted(
            name for name, names in granted.items() if names and name not in _BYBIT_TOLERATED_GROUPS
        )
    )
    found.extend(
        finding(KeyReason.PERMISSION_NOT_ALLOWED, KeyVerdict.FAIL, FindingScope.KEY, name)
        for name in others
    )
    return _BybitGroups(
        trade=trade,
        withdraw=_BYBIT_WITHDRAW in funds,
        transfer=any(name != _BYBIT_WITHDRAW for name in funds),
        others=others,
        findings=tuple(found),
    )


def _bybit_expiry(facts: BybitKeyFacts) -> int | None:
    """The earlier of ``expiredAt`` and the read moment plus ``deadlineDay`` whole days; None if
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
    facts: BybitKeyFacts, found: list[KeyFinding], *, read_only: bool | None
) -> tuple[KeyRights, tuple[str, ...]]:
    if facts.permissions is None:
        found.append(unreported(FindingScope.KEY, "permissions"))
        return KeyRights(trade=None, read_only=read_only, withdraw=None, transfer=None), ()
    groups = _bybit_groups(facts.permissions)
    found.extend(groups.findings)
    trade: bool | None = None
    if read_only is True or not groups.trade:
        trade = False
    elif read_only is False:
        trade = True
    rights = KeyRights(
        trade=trade, read_only=read_only, withdraw=groups.withdraw, transfer=groups.transfer
    )
    return rights, groups.others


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
    rights, others = _bybit_rights(facts, found, read_only=read_only)
    _bybit_flags(facts, found)
    ip_bound = _bybit_binding(facts, found)
    expires = _bybit_expiry(facts)
    if expires is None and ip_bound is False:
        found.append(unreported(FindingScope.KEY, "expiredAt"))
    elif expires is not None and expires <= facts.as_of_ms:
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


OKX_PERM_REPORTS_NEW_PERMISSIONS: Final = False
"""UNVERIFIED capability flag (U-OKX-1, FV plan U-FV-15; plan law 13): whether ``account/config``
``perm`` reports the Transfer, Loan and Earn permissions with the tokens ``transfer``, ``loan`` and
``earn``. False, the conservative branch: an absent token proves nothing. Settled by the connect
read of a key made with known ticks (tasks MV10 and MV22); set to True only with that evidence."""

_OKX_READ: Final = "read_only"
_OKX_TRADE: Final = "trade"
_OKX_WITHDRAW: Final = "withdraw"
_OKX_TRANSFER: Final = "transfer"
_OKX_REFUSED: Final = ("earn", "loan")
"""Never used by the program, so on is a FAIL (H-FV4): Loan borrows and repays, Earn subscribes
and redeems Earn products."""
_OKX_GRANTED_WITH_TRADE: Final = (_OKX_TRANSFER, *_OKX_REFUSED)
"""The permissions OKX turned on by itself for every key that had Trade (FV research okx.md 4)."""
_OKX_TOKENS: Final = frozenset({_OKX_READ, _OKX_TRADE, _OKX_WITHDRAW, *_OKX_GRANTED_WITH_TRADE})
"""The permission tokens of ``perm`` this code knows (DOC "Get account configuration": read_only,
trade, withdraw; the three new ones are UNVERIFIED spellings); any other token FAILs."""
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


@dataclass(frozen=True, slots=True)
class _OkxPermissions:
    rights: KeyRights
    others: tuple[str, ...]
    findings: tuple[KeyFinding, ...]


def _okx_permissions(perm: str | None, *, reports_new: bool, confirmed: bool) -> _OkxPermissions:
    """What ``perm`` says, with every finding it owes. An absent new token means "off" with the
    capability flag's evidence (``reports_new``), or with his confirmation at connect while no
    token this code does not know is there (such a token may be one of the three, U-OKX-1)."""
    if perm is None:
        return _OkxPermissions(_UNKNOWN_RIGHTS, (), (unreported(FindingScope.KEY, "perm"),))
    held = frozenset(perm.split(","))
    unknown = sorted(held - _OKX_TOKENS)
    read_trade_only = reports_new or (confirmed and not unknown)
    found: list[KeyFinding] = []
    trade = _OKX_TRADE in held
    if not trade:
        found.append(
            finding(KeyReason.TRADE_NOT_ENABLED, KeyVerdict.FAIL, FindingScope.KEY, "perm")
        )
    withdraw = _OKX_WITHDRAW in held
    if withdraw:
        found.append(
            finding(
                KeyReason.WITHDRAW_ENABLED, KeyVerdict.FAIL, FindingScope.FUNDS, "perm.withdraw"
            )
        )
    transfer: bool | None = None
    if _OKX_TRANSFER in held:
        transfer = True
        found.append(
            finding(
                KeyReason.TRANSFER_ENABLED, KeyVerdict.FAIL, FindingScope.FUNDS, "perm.transfer"
            )
        )
    elif read_trade_only:
        transfer = False
    found.extend(
        finding(
            KeyReason.PERMISSION_NOT_ALLOWED, KeyVerdict.FAIL, FindingScope.KEY, f"perm.{token}"
        )
        for token in _OKX_REFUSED
        if token in held
    )
    if not read_trade_only:
        found.extend(
            unreported(
                FindingScope.FUNDS if token == _OKX_TRANSFER else FindingScope.KEY, f"perm.{token}"
            )
            for token in _OKX_GRANTED_WITH_TRADE
            if token not in held
        )
    found.extend(
        finding(KeyReason.PERMISSION_UNKNOWN, KeyVerdict.FAIL, FindingScope.KEY, f"perm.{token}")
        for token in unknown
    )
    rights = KeyRights(trade=trade, read_only=not trade, withdraw=withdraw, transfer=transfer)
    others = tuple(sorted({*unknown, *(token for token in _OKX_REFUSED if token in held)}))
    return _OkxPermissions(rights, others, tuple(found))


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


def judge_okx(facts: OkxConfigFacts, *, confirmed_read_trade_only: bool) -> KeyPermissions:
    """The verdict of an OKX key (module docstring), every problem listed at once.

    ``confirmed_read_trade_only``: he confirmed at connect that the key holds Read and Trade only
    (H-FV4; task MV22 asks). It stands in for the tokens ``perm`` may not report (U-OKX-1), never
    outweighs a token that is there, and counts for nothing while ``perm`` holds a token this code
    does not know.

    Raises:
        TypeError: ``confirmed_read_trade_only`` is not a bool.
    """
    confirmed: object = confirmed_read_trade_only
    if not isinstance(confirmed, bool):
        raise TypeError("his confirmation is True or False")
    permissions = _okx_permissions(
        facts.perm, reports_new=OKX_PERM_REPORTS_NEW_PERMISSIONS, confirmed=confirmed
    )
    found = [*permissions.findings, *_okx_account(facts)]
    ip_bound: bool | None = None
    if facts.ip is None:
        found.append(unreported(FindingScope.KEY, "ip"))
    else:
        ip_bound = facts.ip != ""
        if not ip_bound:
            found.append(finding(KeyReason.IP_NOT_BOUND, KeyVerdict.WARN, FindingScope.KEY, "ip"))
    return KeyPermissions.of_findings(
        VenueId.OKX,
        facts=permissions.rights,
        other_groups=permissions.others,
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
    """True when every row is one-way (0), False when a row is a hedge side (1 or 2), None when
    there is no row or a row says something else."""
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
