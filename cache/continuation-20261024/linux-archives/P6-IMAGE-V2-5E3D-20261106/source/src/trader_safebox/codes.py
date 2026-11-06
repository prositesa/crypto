"""The GUARD.* refusal codes of the ceiling guard, each with its kind CATEGORICAL or RACE.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1: the checks G1-G18, G6F, G6K, G9g, the
    snapshot rule "Categorical means wrong against the facts core was shown" and the fail-closed
    table), section 6.D (the Kraken codes) and section 6.A (P4 AMENDMENT 8, task R8: which codes
    count toward GUARD_DISAGREE and which never count); task SI0 ("codes: GuardCode (the GUARD.*
    codes of 4.5, the _RACE codes included), each with its kind CATEGORICAL or RACE").
Filled in: task SI0 of the SAFE BOX plan (before Phase 4 task R8 and Phase 5 task E0).

A CATEGORICAL refusal is a bug of the requesting release: core trips GUARD_DISAGREE on the venue
and sbox marks the release SUSPECT. A RACE refusal is still a refusal (zero bytes are sent) but it
never counts. The snapshot rule turns a failure of G4 (STOP_SIDE), G5, G6, G7, G14's entry block
or G15's flat state that passes against the cited GuardFacts snapshot into ``<CODE>_RACE``; every
such twin is a member here. The set is closed and APPEND-ONLY: a code is never renamed or moved
and its kind never changes (a frozen test pins both). The mirror is
``trader_domain.guard_wire`` (tests/safebox/test_wire_parity.py keeps the two equal).

Pure: no I/O, no clock, no import outside the standard library.
"""

from enum import StrEnum
from types import MappingProxyType
from typing import Final


class RefusalKind(StrEnum):
    """Whether a refusal counts against the requesting release (si-design 4.5, 6.A R8)."""

    CATEGORICAL = "CATEGORICAL"
    RACE = "RACE"


class GuardCode(StrEnum):
    """Every refusal code of the ceiling guard (si-design 4.5 and 6.D). Append-only."""

    # --- categorical (6.A R8: the kinds that trip GUARD_DISAGREE) ---
    ALLOWLIST = "GUARD.ALLOWLIST"
    ENVELOPE_MISMATCH = "GUARD.ENVELOPE_MISMATCH"
    FORM = "GUARD.FORM"
    ISOLATED_ONLY = "GUARD.ISOLATED_ONLY"
    STOP_SIDE = "GUARD.STOP_SIDE"
    NO_BRAIN_AUTHORITY = "GUARD.NO_BRAIN_AUTHORITY"
    AUTHORITY_UNATTESTED = "GUARD.AUTHORITY_UNATTESTED"
    AUTHORITY_VETOED = "GUARD.AUTHORITY_VETOED"
    AUTHORITY_REUSED = "GUARD.AUTHORITY_REUSED"
    RISK_PER_TRADE = "GUARD.RISK_PER_TRADE"
    LEVERAGE = "GUARD.LEVERAGE"
    LIQUIDATION_BUFFER = "GUARD.LIQUIDATION_BUFFER"
    PROTECTION_FLOOR = "GUARD.PROTECTION_FLOOR"
    SETTING = "GUARD.SETTING"
    CANCEL_UNKNOWN = "GUARD.CANCEL_UNKNOWN"
    # --- the _RACE twins of the snapshot rule (4.5: "<CODE>_RACE") ---
    STOP_SIDE_RACE = "GUARD.STOP_SIDE_RACE"
    NO_BRAIN_AUTHORITY_RACE = "GUARD.NO_BRAIN_AUTHORITY_RACE"
    AUTHORITY_UNATTESTED_RACE = "GUARD.AUTHORITY_UNATTESTED_RACE"
    AUTHORITY_VETOED_RACE = "GUARD.AUTHORITY_VETOED_RACE"
    RISK_PER_TRADE_RACE = "GUARD.RISK_PER_TRADE_RACE"
    LEVERAGE_RACE = "GUARD.LEVERAGE_RACE"
    LIQUIDATION_BUFFER_RACE = "GUARD.LIQUIDATION_BUFFER_RACE"
    PROTECTION_FLOOR_RACE = "GUARD.PROTECTION_FLOOR_RACE"
    SETTING_RACE = "GUARD.SETTING_RACE"
    # --- race kinds (6.A R8: "Race kinds never count") ---
    VIEW_STALE = "GUARD.VIEW_STALE"
    UNRESTORED = "GUARD.UNRESTORED"
    RATE = "GUARD.RATE"
    WEIGHT = "GUARD.WEIGHT"
    CANCEL_TERMINAL = "GUARD.CANCEL_TERMINAL"
    FEE_ABOVE_CEILING = "GUARD.FEE_ABOVE_CEILING"
    HEADROOM_DAILY = "GUARD.HEADROOM_DAILY"
    HEADROOM_DRAWDOWN = "GUARD.HEADROOM_DRAWDOWN"
    HEADROOM_TOTAL = "GUARD.HEADROOM_TOTAL"
    HEADROOM_GAP = "GUARD.HEADROOM_GAP"
    FAST_BUDGET = "GUARD.FAST_BUDGET"
    FUNDING_RESERVE = "GUARD.FUNDING_RESERVE"
    LATCHED = "GUARD.LATCHED"
    OPEN_POSITIONS = "GUARD.OPEN_POSITIONS"
    PRICE_BAND = "GUARD.PRICE_BAND"
    LIQUIDITY = "GUARD.LIQUIDITY"
    CANARY = "GUARD.CANARY"
    CLIMB_STEP = "GUARD.CLIMB_STEP"
    LIVE_OFF = "GUARD.LIVE_OFF"
    HALT = "GUARD.HALT"
    VENUE_STOPPED = "GUARD.VENUE_STOPPED"
    PERMISSION = "GUARD.PERMISSION"
    STOP_SIDE_MARK = "GUARD.STOP_SIDE_MARK"
    AUTHORITY_EXPIRED = "GUARD.AUTHORITY_EXPIRED"
    SETTING_NOT_FLAT = "GUARD.SETTING_NOT_FLAT"
    LEVERAGE_UNKNOWN = "GUARD.LEVERAGE_UNKNOWN"
    LEVERAGE_CHANGED = "GUARD.LEVERAGE_CHANGED"
    BRACKET_CHANGED = "GUARD.BRACKET_CHANGED"
    ENVELOPE_STALE = "GUARD.ENVELOPE_STALE"
    VIEW_UNEXPECTED_COLLATERAL = "GUARD.VIEW_UNEXPECTED_COLLATERAL"


_CATEGORICAL: Final = frozenset(
    {
        GuardCode.ALLOWLIST,
        GuardCode.ENVELOPE_MISMATCH,
        GuardCode.FORM,
        GuardCode.ISOLATED_ONLY,
        GuardCode.STOP_SIDE,
        GuardCode.NO_BRAIN_AUTHORITY,
        GuardCode.AUTHORITY_UNATTESTED,
        GuardCode.AUTHORITY_VETOED,
        GuardCode.AUTHORITY_REUSED,
        GuardCode.RISK_PER_TRADE,
        GuardCode.LEVERAGE,
        GuardCode.LIQUIDATION_BUFFER,
        GuardCode.PROTECTION_FLOOR,
        GuardCode.SETTING,
        GuardCode.CANCEL_UNKNOWN,
    }
)

GUARD_CODE_KINDS: Final = MappingProxyType(
    {
        code: RefusalKind.CATEGORICAL if code in _CATEGORICAL else RefusalKind.RACE
        for code in GuardCode
    }
)
"""The kind of every code: the 14 categorical codes of 6.A R8 (plus AUTHORITY_REUSED, a
registration refusal of 4.7 rule 8) are CATEGORICAL; every other code, the _RACE twins included,
is RACE."""


def kind_of(code: GuardCode) -> RefusalKind:
    """The kind of ``code`` (``GUARD_CODE_KINDS``)."""
    return GUARD_CODE_KINDS[code]
