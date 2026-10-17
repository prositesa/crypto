"""The Binance row of the key-permission verdicts (L0): ``judge_binance``.

"May this Binance key serve the program?" Binance reports a key's rights in
``GET /sapi/v1/account/apiRestrictions`` (``exchange_models.ApiRestrictions``), and the user's key
model (``key_model.ExchangeKeyModel``, SECURITY.md SC-D03 and the answer "Key model 2026-10-10")
decides how each flag is judged. The preflight judges the same flags for ``ctl exchange status``
(``trader.sys.preflight.checks``, the key checks of BX-DC-14); this module WRAPS that judgement in
the multi-venue ``KeyPermissions`` (``trader_domain.venue_keys``), flag for flag:

* under every model: withdrawals, internal transfer and portfolio-margin trading must be off (a
  FAIL when on); a core flag the exchange did not send is UNKNOWN, never "off";
* SEPARATE_READ_TRADE (the original design; the key judged is the READ key): universal transfer,
  spot and margin trading, margin and futures must be off too; options and FIX API trading must
  be off when reported;
* SINGLE_KEY_FUTURES: as above, except that futures is expected ON (OFF is a WARN);
* SINGLE_KEY_FULL_TRADING (the user's decision of 2026-10-10, the default): universal transfer,
  spot and margin trading and margin are HELD by that decision (ON is a WARN, never a silent PASS);
  futures ON is held and OFF is a WARN (the product trades futures only); options and FIX API
  trading ON are a WARN (named by no decision);
* both single-key models carry the WARN that one key holds trading rights (``SINGLE_KEY_MODEL``),
  which nothing silences.

tests/unit/venues/test_venue_keys.py proves that the verdict equals the worst of the preflight's
key checks for every combination of the flags under every model.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV2: "Binance
    wraps the existing ExchangeKeyModel"); SECURITY.md SC-D03; research/binance.md BX-DC-14 and
    BX-SEC-05. The name ``judge_binance`` lives here and not in ``venue_keys`` because the
    multi-venue static rule VEN-4 (tests/architecture/test_venue_static.py, task MV0) keeps the
    lower-case word out of every ``venue*.py`` module.
Filled in: multi-venue task MV2.

No I/O, no clock, no configuration value (the key model is passed in).
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.venue_keys import (
    FindingScope,
    KeyFinding,
    KeyPermissions,
    KeyReason,
    KeyRights,
    KeyVerdict,
    finding,
    unreported,
)
from trader_domain.venues import VenueId

__all__ = ["RESTRICTIONS_READ", "judge_binance"]

RESTRICTIONS_READ: Final = "apiRestrictions"
"""The subject of the finding when the restrictions read gave no answer."""


class _Stance(StrEnum):
    """How one flag is judged under one key model (the preflight's stances, by name)."""

    MUST_BE_OFF = "MUST_BE_OFF"
    HELD = "HELD"
    EXPECTED_ON = "EXPECTED_ON"
    FUTURES_NEEDED = "FUTURES_NEEDED"
    OFF_IF_SENT = "OFF_IF_SENT"
    UNDECIDED = "UNDECIDED"


@dataclass(frozen=True, slots=True)
class _Flag:
    """One field of ``ApiRestrictions``: its exchange name, how to read it, the reason it gives
    when it is on and must not be, and whether it is a trading right."""

    name: str
    read: Callable[[ApiRestrictions], bool | None]
    forbidden: KeyReason
    trading: bool


_WITHDRAWALS: Final = _Flag(
    "enableWithdrawals", lambda r: r.enable_withdrawals, KeyReason.WITHDRAW_ENABLED, trading=False
)
_INTERNAL_TRANSFER: Final = _Flag(
    "enableInternalTransfer",
    lambda r: r.enable_internal_transfer,
    KeyReason.TRANSFER_ENABLED,
    trading=False,
)
_UNIVERSAL_TRANSFER: Final = _Flag(
    "permitsUniversalTransfer",
    lambda r: r.permits_universal_transfer,
    KeyReason.TRANSFER_ENABLED,
    trading=False,
)
_SPOT_AND_MARGIN: Final = _Flag(
    "enableSpotAndMarginTrading",
    lambda r: r.enable_spot_and_margin_trading,
    KeyReason.PERMISSION_NOT_ALLOWED,
    trading=True,
)
_MARGIN: Final = _Flag(
    "enableMargin", lambda r: r.enable_margin, KeyReason.PERMISSION_NOT_ALLOWED, trading=True
)
_PORTFOLIO_MARGIN: Final = _Flag(
    "enablePortfolioMarginTrading",
    lambda r: r.enable_portfolio_margin_trading,
    KeyReason.PERMISSION_NOT_ALLOWED,
    trading=True,
)
_FUTURES: Final = _Flag(
    "enableFutures", lambda r: r.enable_futures, KeyReason.READ_KEY_CAN_TRADE, trading=True
)
_VANILLA_OPTIONS: Final = _Flag(
    "enableVanillaOptions",
    lambda r: r.enable_vanilla_options,
    KeyReason.PERMISSION_NOT_ALLOWED,
    trading=True,
)
_FIX_API_TRADE: Final = _Flag(
    "enableFixApiTrade",
    lambda r: r.enable_fix_api_trade,
    KeyReason.PERMISSION_NOT_ALLOWED,
    trading=True,
)
_FLAGS: Final = (
    _WITHDRAWALS,
    _INTERNAL_TRANSFER,
    _UNIVERSAL_TRANSFER,
    _SPOT_AND_MARGIN,
    _MARGIN,
    _PORTFOLIO_MARGIN,
    _FUTURES,
    _VANILLA_OPTIONS,
    _FIX_API_TRADE,
)
_FUNDS_FLAGS: Final = frozenset({_WITHDRAWALS, _INTERNAL_TRANSFER, _UNIVERSAL_TRANSFER})
_OTHER_FLAGS: Final = (
    _SPOT_AND_MARGIN,
    _MARGIN,
    _PORTFOLIO_MARGIN,
    _VANILLA_OPTIONS,
    _FIX_API_TRADE,
)


def _stances(
    *, held: _Stance, futures: _Stance, other: _Stance
) -> MappingProxyType[_Flag, _Stance]:
    """The stance of every flag under one model; the first three never change (M 56, INV-15)."""
    return MappingProxyType(
        {
            _WITHDRAWALS: _Stance.MUST_BE_OFF,
            _INTERNAL_TRANSFER: _Stance.MUST_BE_OFF,
            _PORTFOLIO_MARGIN: _Stance.MUST_BE_OFF,
            _UNIVERSAL_TRANSFER: held,
            _SPOT_AND_MARGIN: held,
            _MARGIN: held,
            _FUTURES: futures,
            _VANILLA_OPTIONS: other,
            _FIX_API_TRADE: other,
        }
    )


_STANCES: Final = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: _stances(
            held=_Stance.MUST_BE_OFF, futures=_Stance.MUST_BE_OFF, other=_Stance.OFF_IF_SENT
        ),
        ExchangeKeyModel.SINGLE_KEY_FUTURES: _stances(
            held=_Stance.MUST_BE_OFF, futures=_Stance.EXPECTED_ON, other=_Stance.OFF_IF_SENT
        ),
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: _stances(
            held=_Stance.HELD, futures=_Stance.FUTURES_NEEDED, other=_Stance.UNDECIDED
        ),
    }
)
"""The verdict matrix, key model by flag: the preflight's ``_STANCES``, row for row."""

_UNSAID_IS_UNKNOWN: Final = frozenset(
    {
        _Stance.MUST_BE_OFF,
        _Stance.HELD,
        _Stance.EXPECTED_ON,
        _Stance.FUTURES_NEEDED,
    }
)
"""A flag of the core set that the exchange did not send is UNKNOWN; outside it (options and FIX
trading) an unsaid flag is information only, as in the preflight."""


def _scope(flag: _Flag) -> FindingScope:
    return FindingScope.FUNDS if flag in _FUNDS_FLAGS else FindingScope.KEY


def _flag_finding(flag: _Flag, value: bool | None, stance: _Stance) -> KeyFinding | None:
    """The finding one flag owes under its stance, or None."""
    if value is None:
        return unreported(_scope(flag), flag.name) if stance in _UNSAID_IS_UNKNOWN else None
    if stance in {_Stance.MUST_BE_OFF, _Stance.OFF_IF_SENT}:
        return finding(flag.forbidden, KeyVerdict.FAIL, _scope(flag), flag.name) if value else None
    if stance is _Stance.EXPECTED_ON:
        return (
            None
            if value
            else finding(KeyReason.TRADE_NOT_ENABLED, KeyVerdict.WARN, FindingScope.KEY, flag.name)
        )
    if stance is _Stance.FUTURES_NEEDED and not value:
        return finding(KeyReason.TRADE_NOT_ENABLED, KeyVerdict.WARN, FindingScope.KEY, flag.name)
    if not value:
        return None
    reason = (
        KeyReason.PERMISSION_UNDECIDED
        if stance is _Stance.UNDECIDED
        else (KeyReason.PERMISSION_HELD)
    )
    return finding(reason, KeyVerdict.WARN, FindingScope.KEY, flag.name)


def _any(values: tuple[bool | None, ...]) -> bool | None:
    """True if one is True, False if all are False, None otherwise."""
    if True in values:
        return True
    return False if all(value is False for value in values) else None


def _rights(restrictions: ApiRestrictions) -> KeyRights:
    trading = tuple(flag.read(restrictions) for flag in _FLAGS if flag.trading)
    any_trading = _any(trading)
    return KeyRights(
        trade=restrictions.enable_futures,
        read_only=None if any_trading is None else not any_trading,
        withdraw=restrictions.enable_withdrawals,
        transfer=_any(
            (restrictions.enable_internal_transfer, restrictions.permits_universal_transfer)
        ),
    )


def judge_binance(
    restrictions: ApiRestrictions | None, key_model: ExchangeKeyModel
) -> KeyPermissions:
    """The verdict of a Binance key under ``key_model`` (module docstring); ``restrictions`` None
    means the read gave no answer, which is UNKNOWN for every right."""
    model_warning = (
        [finding(KeyReason.SINGLE_KEY_MODEL, KeyVerdict.WARN, FindingScope.KEY, key_model.value)]
        if key_model.is_single_key
        else []
    )
    if restrictions is None:
        return KeyPermissions.of_findings(
            VenueId.BINANCE,
            facts=KeyRights(trade=None, read_only=None, withdraw=None, transfer=None),
            other_groups=(),
            ip_bound=None,
            expires_at_ms=None,
            reasons=[unreported(FindingScope.KEY, RESTRICTIONS_READ), *model_warning],
        )
    stances = _STANCES[key_model]
    found = [
        item
        for flag in _FLAGS
        if (item := _flag_finding(flag, flag.read(restrictions), stances[flag])) is not None
    ]
    return KeyPermissions.of_findings(
        VenueId.BINANCE,
        facts=_rights(restrictions),
        other_groups=[flag.name for flag in _OTHER_FLAGS if flag.read(restrictions) is True],
        ip_bound=restrictions.ip_restrict,
        expires_at_ms=None,
        reasons=[*found, *model_warning],
    )
