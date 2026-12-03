"""Enumerations the configuration layer needs.

Owner document: GLOSSARY.md 2.14 (key classes and AI reach), 2.3 (rungs), 2.5 (provider ids),
    SECURITY.md SC-14.2 (isolation levels, confirm policy), DEPLOYMENT_DESKTOP.md section 6,
    MARKET_INTELLIGENCE.md section 11 (the stream speeds).
Filled in: Phase 1 (AR-P-01, Step 1b); Phase 3 (AR-P-03, task T11) added ``MarkPriceSpeed`` and
    ``DepthSpeed``; task T12 added ``BookSnapshotLimit``. The Linux port (task L5, 2026-10-15)
    removed ``HoldAwake`` with the Windows power keys and replaced the named pipe of ``IpcKind``.
    The early brain (brain plan task B0, 2026-10-15) moved ``ProviderId`` to
    ``trader_domain.brain_catalog`` and extended it; it is re-exported here unchanged.

These names are GL-owned vocabulary. L0 (``trader_domain``) is their natural home; they are kept
here only because Step 1b gives the configuration package its own vocabulary file and no other
package needs them yet. They move to ``trader_domain`` when a second package needs the same
enumeration (single-definition rule, GL 4.1). Values are exact, upper or lower case as in the
documents; nothing is parsed case-insensitively.
"""

from enum import StrEnum

# The second package that needs the provider ids is the brain's L0 vocabulary, so ``ProviderId``
# lives there now (GL 4.1); this name IS that class.
from trader_domain.brain_catalog import ProviderId


class KeyClass(StrEnum):
    """GL 2.14: who may change a key."""

    H = "H"  # human or installer, through AdminApi
    A = "A"  # AI-owned, written only through the audited governance tool named in the row
    C = "C"  # code constant, changed only by a software release
    S = "S"  # immutable adaptation pointer, SYSTEM or HUMAN, never AI


class AiReach(StrEnum):
    """GL 2.14: what an AI path may do with a key."""

    NEVER = "NEVER"  # neither readable nor writable by any AI path
    READ = "READ"  # readable through a named tool
    WRITE = "WRITE"  # writable through the named tool by the named role only


class ActorKind(StrEnum):
    """GL 2.14 and DEPLOYMENT_DESKTOP.md section 6: the actor column of a ``config`` row."""

    HUMAN = "HUMAN"
    AI = "AI"  # always with a role and an episode id
    SYSTEM = "SYSTEM"


class IsolationLevel(StrEnum):
    """SECURITY.md section 5. L1 is the default and is enough for GO LIVE (RD-Q-17/18/19)."""

    L1 = "L1"
    L2 = "L2"
    L3 = "L3"


class ConfirmPolicy(StrEnum):
    """SECURITY.md SC-14.2 ``sec.gov.confirm_policy``."""

    WHEN_AVAILABLE = "WHEN_AVAILABLE"
    ALWAYS = "ALWAYS"
    OFF = "OFF"


class PositionPolicy(StrEnum):
    """``ai_outage.position_policy`` (GL D-13, AI_AGENT.md; RD-Q-14)."""

    HOLD_PROTECTED = "HOLD_PROTECTED"
    FLATTEN_AFTER = "FLATTEN_AFTER"


class PlanClass(StrEnum):
    """``ai.plan_class.<provider_id>`` (AI_AGENT.md AG-15, CB-5). UNKNOWN counts as ENTRY."""

    UNKNOWN = "UNKNOWN"
    ENTRY = "ENTRY"
    HIGH = "HIGH"


class IpcKind(StrEnum):
    """``bootstrap.toml`` ``[ipc] kind`` (DEPLOYMENT_DESKTOP.md section 6, SECURITY.md SC-D01).

    The Linux port (task L5, 2026-10-15) replaced the Windows named pipe by a Unix socket, which
    lives in ``run_dir`` (``trader.config.bootstrap.IPC_SOCKET_NAME``).
    """

    UNIX_SOCKET = "unix_socket"
    LOOPBACK_TCP = "loopback_tcp"


class ExchangeEnv(StrEnum):
    """``exchange.env`` (GL 2.3 Rules). ``demo`` does not exist: no demo account (RD-Q-29)."""

    LIVE = "live"


class MarkPriceSpeed(StrEnum):
    """``stream.markprice_speed_s``: seconds between two mark price pushes (Phase 3, task T11).

    The exchange offers exactly these two speeds; the value is the text of the number so that the
    key reads ``"1"`` or ``"3"`` in a configuration row (research/binance.md BX-ENV-02, LIVE
    2026-10-10: the ``@3s`` name suffix is acknowledged and silent, the default has no suffix).
    """

    ONE_SECOND = "1"
    THREE_SECONDS = "3"


class DepthSpeed(StrEnum):
    """``stream.depth_speed_ms``: milliseconds between two diff depth pushes (Phase 3, task T11).

    The exchange offers exactly these three speeds (LIVE 2026-10-10: ``250`` is the default and has
    no name suffix); the value is the text of the number.
    """

    MS_100 = "100"
    MS_250 = "250"
    MS_500 = "500"


class BookSnapshotLimit(StrEnum):
    """``book.snapshot_limit``: levels per side of a REST depth snapshot (Phase 3, task T12).

    The exchange accepts exactly these limits for ``/fapi/v1/depth`` and ``/dapi/v1/depth`` (weight
    2 for 5 to 50, 5 for 100, 10 for 500, 20 for 1000; LIVE 2026-10-10 equal to the documents); the
    value is the text of the number, as for the speeds.
    """

    LEVELS_5 = "5"
    LEVELS_10 = "10"
    LEVELS_20 = "20"
    LEVELS_50 = "50"
    LEVELS_100 = "100"
    LEVELS_500 = "500"
    LEVELS_1000 = "1000"


class Rung(StrEnum):
    """GL 2.3 mode ladder, in ladder order. Rung names are used only for the name of a rung."""

    BACKTEST = "BACKTEST"
    SIMULATION = "SIMULATION"
    OBSERVE = "OBSERVE"
    PAPER = "PAPER"
    SHADOW = "SHADOW"
    CONTROLLED_LIVE = "CONTROLLED_LIVE"
    FULL_LIVE = "FULL_LIVE"


# Rungs that touch real money (ARCHITECTURE.md AR-M-01: only these two).
REAL_MONEY_RUNGS: frozenset[Rung] = frozenset({Rung.CONTROLLED_LIVE, Rung.FULL_LIVE})


__all__ = (
    "REAL_MONEY_RUNGS",
    "ActorKind",
    "AiReach",
    "BookSnapshotLimit",
    "ConfirmPolicy",
    "DepthSpeed",
    "ExchangeEnv",
    "IpcKind",
    "IsolationLevel",
    "KeyClass",
    "MarkPriceSpeed",
    "PlanClass",
    "PositionPolicy",
    "ProviderId",
    "Rung",
)
