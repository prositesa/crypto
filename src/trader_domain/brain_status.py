"""The five statuses a provider shows (master prompt M§80), and what each parsed CLI state means (L0).

M§80: "Connect ChatGPT, Claude, Gemini independently. Each shows Connected / Authentication
Required / Unavailable / Rate Limited / Error. Do not expose secrets in logs." This module is the
one mapping from what the brain learned about a provider to those five words; it reads no text a
CLI wrote (``brain_cli`` parses that) and keeps no state (core's provider book does, task B7).

* ``ProviderDisplay`` holds the five statuses (GLOSSARY 2.5: CONNECTED, AUTH_REQUIRED, UNAVAILABLE,
  RATE_LIMITED, ERROR) and ``DISPLAY_WORDS`` their exact M§80 words.
* ``book_display(state)`` is the tile of core's provider book, brain plan B7: "OK = Connected;
  QUOTA = Rate Limited; SIGN_IN_NEEDED = Authentication Required; DISABLED, NOT_INSTALLED,
  UNAVAILABLE and CHECKING = Unavailable; ERROR = Error". B7 names no tile for three book states;
  they follow GLOSSARY 2.5: OK_WARN is Connected (a soft-limit warning, WARN), SIGNING_IN is
  Authentication Required (the sign-in the status asks for is under way), NEW is Unavailable
  (not verified yet).
* ``outcome_display(reason)`` is the status one classified CLI outcome points to (the reason of a
  ``BrainCallResult``, of a status probe or of a canary), through the reason's B1 state effect:
  an answer is Connected, QUOTA Rate Limited, SIGN_IN_NEEDED Authentication Required, DISABLE
  Unavailable, FAULT Error. A server throttle is a FAULT, never Rate Limited (mutation M31), and a
  text in no table is CLI_ERROR, so Error, never a guessed Rate Limited or Authentication Required
  (brain plan B5, evidence order). ``None`` means the outcome says nothing about the provider's
  health (effect NONE: our own pacing, a busy slot, a cancel, a bad answer): the shown status
  stays. How often a FAULT turns the tile to Error is the book's rule (three in a row, B7).
* ``probe_display(report)`` is what a runner's L0/L1 probe (``status.report``) points to: a
  reason gives its outcome status (a NONE-effect reason leaves the provider unverified), a missing
  CLI is Unavailable, a signed-out CLI is Authentication Required, and everything else is
  Unavailable: a probe alone never shows Connected, the book stays CHECKING until the canary
  passes (brain plan B6, "L1 status probe, then one canary").
* ``canary_display(reason, fault)`` is what the canary points to: a canary that passed
  (``brain_canary.parse_canary`` gave no fault) is Connected; an abstention is its outcome status;
  an answer that is not the canary leaves the status as it is (``None``) and the canary backs off
  (brain plan B6). For agy, which has no status command, this is the only way to Connected.

Owner document: master prompt M§80; GLOSSARY.md 2.5 (display statuses); the brain plan of
    2026-10-15, tasks B1 (state effects), B5 (evidence order), B6 (probes and canary) and B7 (the
    tile mapping); the P78-1 exit-name proposal ``m80_statuses_mapped``.
Filled in: Phases 7 and 8 (P78-3, 2026-10-29), the runtime pieces Claude owns.

Pure L0: no I/O, no clock, no process.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.brain_canary import CanaryFault
from trader_domain.brain_records import ProviderBookState
from trader_domain.brain_wire import BrainReason, ProviderStatusReport, StateEffect


class ProviderDisplay(StrEnum):
    """The five statuses of master prompt M§80 (GLOSSARY 2.5)."""

    CONNECTED = "CONNECTED"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    UNAVAILABLE = "UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"
    ERROR = "ERROR"


DISPLAY_WORDS: Final[Mapping[ProviderDisplay, str]] = MappingProxyType(
    {
        ProviderDisplay.CONNECTED: "Connected",
        ProviderDisplay.AUTH_REQUIRED: "Authentication Required",
        ProviderDisplay.UNAVAILABLE: "Unavailable",
        ProviderDisplay.RATE_LIMITED: "Rate Limited",
        ProviderDisplay.ERROR: "Error",
    }
)
"""The words M§80 shows, exactly."""

_S = ProviderBookState
_D = ProviderDisplay

BOOK_DISPLAY: Final[Mapping[ProviderBookState, ProviderDisplay]] = MappingProxyType(
    {
        _S.NEW: _D.UNAVAILABLE,
        _S.CHECKING: _D.UNAVAILABLE,
        _S.OK: _D.CONNECTED,
        _S.OK_WARN: _D.CONNECTED,
        _S.QUOTA: _D.RATE_LIMITED,
        _S.SIGN_IN_NEEDED: _D.AUTH_REQUIRED,
        _S.SIGNING_IN: _D.AUTH_REQUIRED,
        _S.ERROR: _D.ERROR,
        _S.DISABLED: _D.UNAVAILABLE,
        _S.NOT_INSTALLED: _D.UNAVAILABLE,
        _S.UNAVAILABLE: _D.UNAVAILABLE,
    }
)
"""The tile of every provider-book state (brain plan B7; a state without a row fails a test)."""

EFFECT_DISPLAY: Final[Mapping[StateEffect, ProviderDisplay | None]] = MappingProxyType(
    {
        StateEffect.QUOTA: _D.RATE_LIMITED,
        StateEffect.SIGN_IN_NEEDED: _D.AUTH_REQUIRED,
        StateEffect.DISABLE: _D.UNAVAILABLE,
        StateEffect.FAULT: _D.ERROR,
        StateEffect.NONE: None,
    }
)
"""The status each B1 state effect points to; NONE says nothing about the provider's health."""


def book_display(state: ProviderBookState) -> ProviderDisplay:
    """The M§80 tile of a provider-book state (brain plan B7)."""
    return BOOK_DISPLAY[state]


def outcome_display(reason: BrainReason | None) -> ProviderDisplay | None:
    """The status one classified outcome points to: ``None`` (an answer) is Connected; a reason
    goes through its state effect, and a NONE effect leaves the shown status as it is."""
    if reason is None:
        return ProviderDisplay.CONNECTED
    return EFFECT_DISPLAY[reason.state_effect]


def probe_display(report: ProviderStatusReport) -> ProviderDisplay:
    """The status a runner's L0/L1 probe points to; a probe alone never shows Connected."""
    if report.reason is not None:
        return outcome_display(report.reason) or ProviderDisplay.UNAVAILABLE
    if not report.installed or report.version_ok is False:
        return ProviderDisplay.UNAVAILABLE
    if report.signed_in is False:
        return ProviderDisplay.AUTH_REQUIRED
    return ProviderDisplay.UNAVAILABLE


def canary_display(reason: BrainReason | None, fault: CanaryFault | None) -> ProviderDisplay | None:
    """The status a canary points to: Connected only when it answered and passed.

    ``reason`` is the canary call's classified reason (``None``: it answered) and ``fault`` what
    ``brain_canary.parse_canary`` said of that answer (``None``: it passed).

    Raises:
        ValueError: a fault for a call that gave no answer (an abstention has nothing to judge).
    """
    if reason is not None:
        if fault is not None:
            raise ValueError("an abstention has no canary answer to fault")
        return outcome_display(reason)
    return ProviderDisplay.CONNECTED if fault is None else None
