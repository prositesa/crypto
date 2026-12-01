"""Start posture and the code constants (class C) that no source may change.

Owner document: GLOSSARY.md D-14 and D-15 (RUN and every restart: ``live_authorized`` false,
    ceiling SHADOW), UD-01 (a first RUN starts OBSERVE), INV-14/INV-15 (no withdrawals, isolated
    margin, one-way mode), DP-02 (local web UI), RD-Q-19 (no second factor);
    SECURITY.md SC-D09 ("no persisted flag exists to forge").
Filled in: Phase 1 (AR-P-01, Step 1b) for the constants and the posture check. Enforcement at
    run time (the entry gate, GO LIVE) belongs to ``Sys`` in Phase 5.

``live_authorized`` and the ceiling are authority STATE, not configuration: no configuration key
exists for them and the registry refuses their names (``FORBIDDEN_KEY``). This module holds what
the posture must be at start and refuses anything else, so a contradictory posture read from
anywhere (a tampered row, a bug) stops the start instead of guiding it.
"""

from dataclasses import dataclass
from typing import Final

from trader.config.errors import IssueKind, single_issue
from trader.config.vocab import REAL_MONEY_RUNGS, Rung

_KEY: Final = "<posture>"


@dataclass(frozen=True, slots=True)
class CodeConstants:
    """Class C values. Changed only by a software release (GL 2.14)."""

    first_run_stage: Rung = Rung.OBSERVE  # UD-01, D-14: a version with no stage record starts here
    live_authorized_at_start: bool = False  # D-15: false after every start and restart
    ceiling_at_start: Rung = Rung.SHADOW  # D-14, AR-M-01
    withdrawals_permitted: bool = False  # INV-15, M§56: no code path for withdrawals or transfers
    second_factor_exists: bool = False  # one GO LIVE press; no typed phrase (M§77)
    primary_ui: str = "WEB_LOCAL"  # DP-02, RD-Q-40: local web UI; PySide6 is an optional shell
    dashboard_bind_host: str = "127.0.0.1"  # D-03, SC-D11 (1): loopback only, never 0.0.0.0
    margin_type: str = "ISOLATED"  # INV-14
    position_mode: str = "ONE_WAY"  # INV-14, GL 0.5


CODE_CONSTANTS: Final = CodeConstants()


@dataclass(frozen=True, slots=True)
class Posture:
    """The authority posture: whether GO LIVE is in force and the highest rung permitted."""

    live_authorized: bool
    ceiling: Rung


START_POSTURE: Final = Posture(
    live_authorized=CODE_CONSTANTS.live_authorized_at_start, ceiling=CODE_CONSTANTS.ceiling_at_start
)


def validate_posture(posture: Posture) -> None:
    """Refuse a posture that contradicts itself (GL 2.3: the ceiling is SHADOW unless authorized).

    Raises:
        ConfigError: ``CONTRADICTORY_MODE``.
    """
    if not posture.live_authorized and posture.ceiling is not Rung.SHADOW:
        raise single_issue(
            IssueKind.CONTRADICTORY_MODE,
            _KEY,
            "without live_authorized the ceiling is SHADOW (GL 2.3, D-14)",
        )
    if posture.live_authorized and posture.ceiling not in REAL_MONEY_RUNGS:
        raise single_issue(
            IssueKind.CONTRADICTORY_MODE,
            _KEY,
            "live_authorized is true but the ceiling reaches no real-money rung "
            "(STOP LIVE lowers both)",
        )


def verify_start_posture(*, live_authorized: bool, ceiling: Rung) -> Posture:
    """Return the posture if and only if it is the one every start must have (D-14, D-15).

    Raises:
        ConfigError: ``CONTRADICTORY_MODE`` for any other combination, including the self-consistent
            "authorized, real-money ceiling" one: a start never inherits authorization.
    """
    posture = Posture(live_authorized=live_authorized, ceiling=ceiling)
    validate_posture(posture)
    if posture != START_POSTURE:
        raise single_issue(
            IssueKind.CONTRADICTORY_MODE,
            _KEY,
            "a start has live_authorized false and ceiling SHADOW; authorization never survives a "
            "restart (D-15, SC-D09)",
        )
    return posture
