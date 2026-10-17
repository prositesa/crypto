"""Enumerations the configuration layer needs.

Owner document: GLOSSARY.md 2.14 (key classes and AI reach), 2.3 (rungs), 2.5 (provider ids),
    SECURITY.md SC-14.2 (isolation levels, confirm policy), DEPLOYMENT_DESKTOP.md section 6.
Filled in: Phase 1 (AR-P-01, Step 1b).

These names are GL-owned vocabulary. L0 (``trader_domain``) is their natural home; they are kept
here only because Step 1b gives the configuration package its own vocabulary file and no other
package needs them yet. They move to ``trader_domain`` when a second package needs the same
enumeration (single-definition rule, GL 4.1). Values are exact, upper or lower case as in the
documents; nothing is parsed case-insensitively.
"""

from enum import StrEnum


class KeyClass(StrEnum):
    """GL 2.14: who may change a key."""

    H = "H"  # human or installer, through AdminApi
    A = "A"  # AI-owned, written only through the audited governance tool named in the row
    C = "C"  # code constant, changed only by a software release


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


class HoldAwake(StrEnum):
    """``runtime.power.hold_awake`` (DEPLOYMENT_DESKTOP.md section 6, DP-10)."""

    AC_ALWAYS = "AC_ALWAYS"
    LIVE_OR_POSITION = "LIVE_OR_POSITION"


class PlanClass(StrEnum):
    """``ai.plan_class.<provider_id>`` (AI_AGENT.md AG-15, CB-5). UNKNOWN counts as ENTRY."""

    UNKNOWN = "UNKNOWN"
    ENTRY = "ENTRY"
    HIGH = "HIGH"


class ProviderId(StrEnum):
    """GL 2.5 ``provider_id`` values that exist in v1 (future providers are plugins, M§68)."""

    CLAUDE_CLI = "claude_cli"
    CODEX_CLI = "codex_cli"
    AGY_CLI = "agy_cli"
    OLLAMA = "ollama"
    ANTHROPIC_API = "anthropic_api"
    OPENAI_API = "openai_api"
    GEMINI_API = "gemini_api"


class IpcKind(StrEnum):
    """``bootstrap.toml`` ``[ipc] kind`` (DEPLOYMENT_DESKTOP.md section 6, SECURITY.md SC-D01)."""

    NAMED_PIPE = "named_pipe"
    LOOPBACK_TCP = "loopback_tcp"


class ExchangeEnv(StrEnum):
    """``exchange.env`` (GL 2.3 Rules). ``demo`` does not exist: no demo account (RD-Q-29)."""

    LIVE = "live"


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
