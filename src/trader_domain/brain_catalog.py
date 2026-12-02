"""The brain's provider vocabulary and the provider terms register (brain plan task B0).

Owner document: AI_PROVIDERS.md (providers, M§3-M§5, M§80) and GLOSSARY.md 2.5 (``provider_id``);
    the user's amendment of M§4 and M§80 of 2026-10-15 (spec/RULES-PRECEDENCE.md: every provider
    with an official sign-in is connected on his responsibility, its terms status is SHOWN, not a
    gate); the terms facts of research/ai-providers.md (decision matrix and section 5, checked
    2026-10-15).
Filled in: Phase 1 (``ProviderId``, GL 2.5, first in ``trader.config.vocab``); the early brain
    (brain plan task B0, 2026-10-15) moved ``ProviderId`` here, because the brain's own L0 modules
    need it (single-definition rule, GL 4.1), and added five provider ids, the provider families,
    the brain roles, the vendor plans and the terms register. The user's decision of 2026-10-23
    (spec/readme-answers.md) removed one of those five completely, with its family, its plan, its
    register row and its uid; every other value and uid is unchanged. The same decision approved
    Kimi with its account risk accepted (its register row says so).

``trader.config.vocab.ProviderId`` IS this class (a re-export), so a configuration key and a brain
record name a provider with the same member. Existing values are never renamed: a value is the
middle part of a key name (``provider.<id>.enabled``) and a field of every journal record.

The terms register is a versioned data table, released with the code (brain plan Q13). Each row
gives the status the portal shows as a chip next to the provider's Enable switch, a one-line
reason, a source, the check date and the re-check dates. The chip is NOT a gate: the provider
terms gate AP-40 is void (RULES-PRECEDENCE). Enabling a provider whose status is UNCLEAR or NOT
ALLOWED is the user's explicit act, journaled with the status shown at that moment (task B7).

Gemini official citations (observed 2026-10-26; display references, not network endpoints):
    https://antigravity.google/docs/faq/
    https://antigravity.google/docs/cli/headless/
    https://antigravity.google/schemas/v1/settings.json

Pure L0: no I/O, no clock read; ``recheck_due`` takes the day it judges as an argument.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class CallPurpose(StrEnum):
    """A DECISION call works on an evidence pack; a PROBE call (the canary) has no pack."""

    DECISION = "DECISION"
    PROBE = "PROBE"


class ProviderId(StrEnum):
    """GL 2.5 ``provider_id``: one service channel. The first seven are the Phase 1 values."""

    CLAUDE_CLI = "claude_cli"
    CODEX_CLI = "codex_cli"
    AGY_CLI = "agy_cli"
    OLLAMA = "ollama"
    ANTHROPIC_API = "anthropic_api"
    OPENAI_API = "openai_api"
    GEMINI_API = "gemini_api"
    # Added 2026-10-15 (readme rows "All providers, connected from the portal" and "AI tool
    # downloads approved"): the official CLIs of xAI, GitHub, Moonshot and Mistral.
    GROK_CLI = "grok_cli"
    COPILOT_CLI = "copilot_cli"
    KIMI_CLI = "kimi_cli"
    VIBE_CLI = "vibe_cli"


class ProviderFamily(StrEnum):
    """GL 2.5 "Family (M§3 class)": the model family behind a provider.

    Two providers of one family (``claude_cli`` and ``anthropic_api``) are one family for the
    separation rules of the discussion (BULL and BEAR, RISK and FINAL from different families).
    """

    CLAUDE = "claude"
    CHATGPT = "chatgpt"
    GEMINI = "gemini"
    GROK = "grok"
    COPILOT = "copilot"
    KIMI = "kimi"
    MISTRAL = "mistral"
    LOCAL = "local"


class Role(StrEnum):
    """The roles a brain answers in (brain plan C6, readme row "The brains talk to each other")."""

    FORECASTER = "FORECASTER"
    BULL = "BULL"
    BEAR = "BEAR"
    RISK = "RISK"
    PORTFOLIO = "PORTFOLIO"
    FINAL = "FINAL"
    SCREENER = "SCREENER"


# The local model fills screening roles only (readme row "A brain that is down must not cost the
# opportunity"; brain plan C21): never BULL, BEAR, RISK, PORTFOLIO or FINAL.
LOCAL_ROLES: Final[frozenset[Role]] = frozenset({Role.FORECASTER, Role.SCREENER})


class VendorPlan(StrEnum):
    """The vendor plan an account is on: a closed list per provider (``PLANS_OF``).

    The plan of each account is recorded with the account (brain journal, task B7); the terms
    status depends on it. ``API_KEY`` is the one plan of the three reserved API-key adapters.
    """

    CLAUDE_FREE = "CLAUDE_FREE"
    CLAUDE_PRO = "CLAUDE_PRO"
    CLAUDE_MAX = "CLAUDE_MAX"
    CLAUDE_TEAM = "CLAUDE_TEAM"
    CLAUDE_ENTERPRISE = "CLAUDE_ENTERPRISE"
    GEMINI_FREE = "GEMINI_FREE"
    GEMINI_AI_PLUS = "GEMINI_AI_PLUS"
    GEMINI_AI_PRO = "GEMINI_AI_PRO"
    GEMINI_AI_ULTRA = "GEMINI_AI_ULTRA"
    CHATGPT_FREE = "CHATGPT_FREE"
    CHATGPT_GO = "CHATGPT_GO"
    CHATGPT_PLUS = "CHATGPT_PLUS"
    CHATGPT_PRO = "CHATGPT_PRO"
    GROK_FREE = "GROK_FREE"
    GROK_PLUS = "GROK_PLUS"
    GROK_PREMIUM = "GROK_PREMIUM"
    COPILOT_FREE = "COPILOT_FREE"
    COPILOT_PRO = "COPILOT_PRO"
    COPILOT_PRO_PLUS = "COPILOT_PRO_PLUS"
    COPILOT_MAX = "COPILOT_MAX"
    KIMI_PLUS = "KIMI_PLUS"
    MISTRAL_FREE = "MISTRAL_FREE"
    MISTRAL_PRO = "MISTRAL_PRO"
    LOCAL = "LOCAL"
    API_KEY = "API_KEY"


class TermsStatus(StrEnum):
    """The terms chip of a provider and plan (brain plan section 4)."""

    ALLOWED = "ALLOWED"
    UNCLEAR = "UNCLEAR"
    NOT_ALLOWED = "NOT_ALLOWED"
    UNAVAILABLE = "UNAVAILABLE"


# M§4, quoted exactly; M§80 and the user's amendment of 2026-10-15 show it for a provider that
# has no officially supported route. Never reworded.
UNAVAILABLE_SENTENCE: Final = (
    "Subscription integration unavailable through an officially supported mechanism."
)

FAMILY_OF: Final[Mapping[ProviderId, ProviderFamily]] = MappingProxyType(
    {
        ProviderId.CLAUDE_CLI: ProviderFamily.CLAUDE,
        ProviderId.CODEX_CLI: ProviderFamily.CHATGPT,
        ProviderId.AGY_CLI: ProviderFamily.GEMINI,
        ProviderId.OLLAMA: ProviderFamily.LOCAL,
        ProviderId.ANTHROPIC_API: ProviderFamily.CLAUDE,
        ProviderId.OPENAI_API: ProviderFamily.CHATGPT,
        ProviderId.GEMINI_API: ProviderFamily.GEMINI,
        ProviderId.GROK_CLI: ProviderFamily.GROK,
        ProviderId.COPILOT_CLI: ProviderFamily.COPILOT,
        ProviderId.KIMI_CLI: ProviderFamily.KIMI,
        ProviderId.VIBE_CLI: ProviderFamily.MISTRAL,
    }
)

# The reserved API-key adapters (GL 2.5, D-05, UD-02): never built, because the user refuses API
# keys for AI (readme row "No API keys for AI", 2026-10-15). They run nowhere, so they have no uid.
API_KEY_PROVIDERS: Final[frozenset[ProviderId]] = frozenset(
    {ProviderId.ANTHROPIC_API, ProviderId.OPENAI_API, ProviderId.GEMINI_API}
)

# One Linux account per provider in the trader-brain container (brain plan C23: ai-claude 1101,
# ai-agy 1102, ai-codex 1103, ai-grok 1104, ai-copilot 1105, ai-kimi 1106, ai-vibe 1107, ai-local
# 1109; all nologin). The kernel attests the uid of a runner (SO_PEERCRED), so the uid is how core
# knows which provider is speaking (brain plan C2). The account removed by the user's decision of
# 2026-10-23 leaves its uid unused; no other uid moves.
UID_OF: Final[Mapping[ProviderId, int]] = MappingProxyType(
    {
        ProviderId.CLAUDE_CLI: 1101,
        ProviderId.AGY_CLI: 1102,
        ProviderId.CODEX_CLI: 1103,
        ProviderId.GROK_CLI: 1104,
        ProviderId.COPILOT_CLI: 1105,
        ProviderId.KIMI_CLI: 1106,
        ProviderId.VIBE_CLI: 1107,
        ProviderId.OLLAMA: 1109,
    }
)

PLANS_OF: Final[Mapping[ProviderId, tuple[VendorPlan, ...]]] = MappingProxyType(
    {
        ProviderId.CLAUDE_CLI: (
            VendorPlan.CLAUDE_TEAM,
            VendorPlan.CLAUDE_ENTERPRISE,
            VendorPlan.CLAUDE_PRO,
            VendorPlan.CLAUDE_MAX,
            VendorPlan.CLAUDE_FREE,
        ),
        ProviderId.AGY_CLI: (
            VendorPlan.GEMINI_FREE,
            VendorPlan.GEMINI_AI_PLUS,
            VendorPlan.GEMINI_AI_PRO,
            VendorPlan.GEMINI_AI_ULTRA,
        ),
        ProviderId.CODEX_CLI: (
            VendorPlan.CHATGPT_PLUS,
            VendorPlan.CHATGPT_PRO,
            VendorPlan.CHATGPT_FREE,
            VendorPlan.CHATGPT_GO,
        ),
        ProviderId.GROK_CLI: (VendorPlan.GROK_FREE, VendorPlan.GROK_PLUS, VendorPlan.GROK_PREMIUM),
        ProviderId.COPILOT_CLI: (
            VendorPlan.COPILOT_FREE,
            VendorPlan.COPILOT_PRO,
            VendorPlan.COPILOT_PRO_PLUS,
            VendorPlan.COPILOT_MAX,
        ),
        ProviderId.KIMI_CLI: (VendorPlan.KIMI_PLUS,),
        ProviderId.OLLAMA: (VendorPlan.LOCAL,),
        ProviderId.VIBE_CLI: (VendorPlan.MISTRAL_FREE, VendorPlan.MISTRAL_PRO),
        ProviderId.ANTHROPIC_API: (VendorPlan.API_KEY,),
        ProviderId.OPENAI_API: (VendorPlan.API_KEY,),
        ProviderId.GEMINI_API: (VendorPlan.API_KEY,),
    }
)


@dataclass(frozen=True, slots=True)
class TermsRecord:
    """One row of the terms register: the chip of one provider on one vendor plan."""

    provider: ProviderId
    plan: VendorPlan
    status: TermsStatus
    reason: str
    """One line, shown next to the chip."""
    source: str
    checked_utc: date
    """The day the source was read."""
    recheck_on: tuple[date, ...] = ()
    """Days on which the vendor's text is known to change; the chip warns from that day."""
    recheck_note: str = ""
    """A re-check that has no date (an FAQ change, the user's opt-in)."""


@dataclass(frozen=True, slots=True)
class NoRouteProvider:
    """A provider of the register that has no ``ProviderId``: shown UNAVAILABLE, never run."""

    name: str
    status: TermsStatus
    reason: str
    source: str
    checked_utc: date


# Bumped with every row change (brain plan Q13). Version 2 removed one provider and recorded
# Kimi's approval; version 3 refreshes only Gemini's vendor-support facts, observed 2026-10-26.
TERMS_REGISTER_VERSION: Final = 3
# The portal warns when a row was checked more than this many days ago (brain plan Q13).
TERMS_MAX_AGE_DAYS: Final = 30

_CHECKED: Final = date(2026, 10, 15)
# research/ai-providers.md section 5, "Dates already announced, to re-check".
_ANTHROPIC_USAGE_POLICY_DAY: Final = date(2026, 11, 12)
_OPENAI_PRO_GRANDFATHERING_END: Final = date(2026, 10, 29)
_MATRIX: Final = "research/ai-providers.md, decision matrix row "

_CLAUDE_SOURCE: Final = _MATRIX + "Anthropic Claude; section 5 re-check dates"
_TEAM_REASON: Final = (
    "Commercial Terms allow it; from 2026-11-12 the Usage Policy asks a qualified person to "
    "review high-risk recommendations, so unattended execution is UNCLEAR from that day"
)
_CONSUMER_REASON: Final = (
    "Consumer Terms s.3: no relying on the service to buy or sell, or for advice about "
    "securities, commodities or derivatives"
)
_GEMINI_CHECKED: Final = date(2026, 10, 26)
_GEMINI_SOURCE: Final = (
    "DOC antigravity.google/docs/faq/; "
    "antigravity.google/docs/cli/headless/; "
    "antigravity.google/schemas/v1/settings.json"
)
# NOT_ALLOWED classifies current vendor support for this consumer application wrapper. The
# user's terms-risk decision and the informational, non-gating AP-40 rule above remain in force.
_GEMINI_REASON: Final = (
    "Official Google agy supports account sign-in and direct headless scripts; the current FAQ "
    "says wrapping agy in third-party applications is unsupported on consumer plans. "
    "Vendor-support fact; user accepts terms risk (2026-10-15)."
)
_GEMINI_NOTE: Final = (
    "Recheck on an Antigravity FAQ or settings-schema change; checked date is observation, "
    "not the restriction's start. Current schema ignores enableTelemetry in settings.json; "
    "1.3.5 behavior is unverified."
)
_CODEX_SOURCE: Final = _MATRIX + "OpenAI ChatGPT; section 5 re-check dates"
_CODEX_REASON: Final = (
    "Terms of Use forbid programmatically extracting Output; the Usage Policies ask for human "
    "review of high-stakes financial automation"
)
_CODEX_NONE_REASON: Final = "Free and Go get Codex in the desktop app only"
_GROK_SOURCE: Final = _MATRIX + "xAI Grok"
_GROK_REASON: Final = (
    "automation ALLOWED (headless mode is documented for bots); trading UNCLEAR: the AUP names "
    "advice about derivatives and the Terms ask for human review of Output"
)
_COPILOT_SOURCE: Final = _MATRIX + "GitHub Copilot"
_COPILOT_REASON: Final = (
    "-p is documented for automated workflows; the AUP forbids automated excessive bulk activity"
)
_COPILOT_FREE_REASON: Final = (
    _COPILOT_REASON + "; Free picks its model automatically, so it is never FINAL"
)
# The user approved Kimi on 2026-10-23 knowing its guidelines exclude unattended automation on a
# personal subscription (readme-answers, brain plan amendment of 2026-10-23). The chip still states
# the vendor's terms (it is never a gate); the reason carries his approval, and the enable switch
# waits only for the adapter of task B14 (trader.config.keys).
_KIMI_APPROVAL: Final = "approved by the user 2026-10-23, account risk accepted"
_KIMI_REASON: Final = (
    _KIMI_APPROVAL + "; Community Guidelines: no non-interactive automation; ToS s.2(c) bans "
    "scripts and s.2(h) financial decisions without human review"
)
_KIMI_SOURCE: Final = (
    _MATRIX + "Moonshot Kimi; approval: spec/readme-answers.md, 2026-10-23 Kimi approved"
)
_LOCAL_REASON: Final = (
    "open model under Apache-2.0, nothing leaves the router; roles FORECASTER (weight at most "
    "0.15) and SCREENER only"
)
_OPT_IN_NOTE: Final = "on the user's opt-in (brain plan B15)"
_MISTRAL_REASON: Final = (
    "user decision pending (B15): its sign-in stores a vendor-generated Mistral API key; terms "
    "UNCLEAR, leaning ALLOWED"
)
_API_SOURCE: Final = "spec/readme-answers.md row 'No API keys for AI' (2026-10-15); GL 2.5"
_API_REASON: Final = "needs an official API key, and the user refuses API keys for AI"


def _claude(plan: VendorPlan, status: TermsStatus, reason: str) -> TermsRecord:
    return TermsRecord(
        ProviderId.CLAUDE_CLI,
        plan,
        status,
        reason,
        _CLAUDE_SOURCE,
        _CHECKED,
        recheck_on=(_ANTHROPIC_USAGE_POLICY_DAY,),
    )


def _gemini(plan: VendorPlan) -> TermsRecord:
    return TermsRecord(
        ProviderId.AGY_CLI,
        plan,
        TermsStatus.NOT_ALLOWED,
        _GEMINI_REASON,
        _GEMINI_SOURCE,
        _GEMINI_CHECKED,
        recheck_note=_GEMINI_NOTE,
    )


def _codex(plan: VendorPlan, status: TermsStatus, reason: str) -> TermsRecord:
    return TermsRecord(
        ProviderId.CODEX_CLI,
        plan,
        status,
        reason,
        _CODEX_SOURCE,
        _CHECKED,
        recheck_on=(_OPENAI_PRO_GRANDFATHERING_END,),
    )


def _plain(
    provider: ProviderId,
    plan: VendorPlan,
    status: TermsStatus,
    reason: str,
    source: str,
    recheck_note: str = "",
) -> TermsRecord:
    return TermsRecord(provider, plan, status, reason, source, _CHECKED, recheck_note=recheck_note)


# Brain plan section 4, in its order (waves 1.1, 1.2, 2.1, 2.2, 2.3, 3.1, 3.2, C1; row C2 was
# removed by the user's decision of 2026-10-23), then the three reserved API-key adapters. One row
# per (provider, plan) of ``PLANS_OF``.
TERMS_REGISTER: Final[tuple[TermsRecord, ...]] = (
    _claude(VendorPlan.CLAUDE_TEAM, TermsStatus.ALLOWED, _TEAM_REASON),
    _claude(VendorPlan.CLAUDE_ENTERPRISE, TermsStatus.ALLOWED, _TEAM_REASON),
    _claude(VendorPlan.CLAUDE_PRO, TermsStatus.NOT_ALLOWED, _CONSUMER_REASON),
    _claude(VendorPlan.CLAUDE_MAX, TermsStatus.NOT_ALLOWED, _CONSUMER_REASON),
    _claude(
        VendorPlan.CLAUDE_FREE,
        TermsStatus.UNAVAILABLE,
        "the Free plan does not include Claude Code",
    ),
    _gemini(VendorPlan.GEMINI_FREE),
    _gemini(VendorPlan.GEMINI_AI_PLUS),
    _gemini(VendorPlan.GEMINI_AI_PRO),
    _gemini(VendorPlan.GEMINI_AI_ULTRA),
    _codex(VendorPlan.CHATGPT_PLUS, TermsStatus.UNCLEAR, _CODEX_REASON),
    _codex(VendorPlan.CHATGPT_PRO, TermsStatus.UNCLEAR, _CODEX_REASON),
    _codex(VendorPlan.CHATGPT_FREE, TermsStatus.UNAVAILABLE, _CODEX_NONE_REASON),
    _codex(VendorPlan.CHATGPT_GO, TermsStatus.UNAVAILABLE, _CODEX_NONE_REASON),
    _plain(
        ProviderId.GROK_CLI, VendorPlan.GROK_FREE, TermsStatus.UNCLEAR, _GROK_REASON, _GROK_SOURCE
    ),
    _plain(
        ProviderId.GROK_CLI, VendorPlan.GROK_PLUS, TermsStatus.UNCLEAR, _GROK_REASON, _GROK_SOURCE
    ),
    _plain(
        ProviderId.GROK_CLI,
        VendorPlan.GROK_PREMIUM,
        TermsStatus.UNCLEAR,
        _GROK_REASON,
        _GROK_SOURCE,
    ),
    _plain(
        ProviderId.COPILOT_CLI,
        VendorPlan.COPILOT_FREE,
        TermsStatus.ALLOWED,
        _COPILOT_FREE_REASON,
        _COPILOT_SOURCE,
    ),
    _plain(
        ProviderId.COPILOT_CLI,
        VendorPlan.COPILOT_PRO,
        TermsStatus.ALLOWED,
        _COPILOT_REASON,
        _COPILOT_SOURCE,
    ),
    _plain(
        ProviderId.COPILOT_CLI,
        VendorPlan.COPILOT_PRO_PLUS,
        TermsStatus.ALLOWED,
        _COPILOT_REASON,
        _COPILOT_SOURCE,
    ),
    _plain(
        ProviderId.COPILOT_CLI,
        VendorPlan.COPILOT_MAX,
        TermsStatus.ALLOWED,
        _COPILOT_REASON,
        _COPILOT_SOURCE,
    ),
    _plain(
        ProviderId.KIMI_CLI,
        VendorPlan.KIMI_PLUS,
        TermsStatus.NOT_ALLOWED,
        _KIMI_REASON,
        _KIMI_SOURCE,
    ),
    _plain(
        ProviderId.OLLAMA,
        VendorPlan.LOCAL,
        TermsStatus.ALLOWED,
        _LOCAL_REASON,
        _MATRIX + "Local open-weight models",
    ),
    _plain(
        ProviderId.VIBE_CLI,
        VendorPlan.MISTRAL_FREE,
        TermsStatus.UNAVAILABLE,
        _MISTRAL_REASON,
        _MATRIX + "Mistral",
        _OPT_IN_NOTE,
    ),
    _plain(
        ProviderId.VIBE_CLI,
        VendorPlan.MISTRAL_PRO,
        TermsStatus.UNAVAILABLE,
        _MISTRAL_REASON,
        _MATRIX + "Mistral",
        _OPT_IN_NOTE,
    ),
    _plain(
        ProviderId.ANTHROPIC_API,
        VendorPlan.API_KEY,
        TermsStatus.UNAVAILABLE,
        _API_REASON,
        _API_SOURCE,
    ),
    _plain(
        ProviderId.OPENAI_API, VendorPlan.API_KEY, TermsStatus.UNAVAILABLE, _API_REASON, _API_SOURCE
    ),
    _plain(
        ProviderId.GEMINI_API, VendorPlan.API_KEY, TermsStatus.UNAVAILABLE, _API_REASON, _API_SOURCE
    ),
)

# The rows of brain plan section 4 that name no ``ProviderId``: no route exists, so the portal can
# only show them as UNAVAILABLE with ``UNAVAILABLE_SENTENCE``.
NO_ROUTE_PROVIDERS: Final[tuple[NoRouteProvider, ...]] = (
    NoRouteProvider(
        "Qwen",
        TermsStatus.UNAVAILABLE,
        "needs an API key, and the user refuses API keys for AI (RULES-PRECEDENCE)",
        _MATRIX + "Alibaba Qwen",
        _CHECKED,
    ),
    NoRouteProvider(
        "Tencent CodeBuddy",
        TermsStatus.UNAVAILABLE,
        "not planned until its terms and output checks are done (readme row 130)",
        _MATRIX + "Others scouted",
        _CHECKED,
    ),
    NoRouteProvider(
        "Ollama Cloud",
        TermsStatus.UNAVAILABLE,
        "not planned until its terms and output checks are done (readme row 130)",
        "research/ai-providers.md, notes on the matrix",
        _CHECKED,
    ),
)


def terms_of(provider: ProviderId, plan: VendorPlan) -> TermsRecord | None:
    """The register row of ``provider`` on ``plan``, or ``None`` when the register has none.

    ``None`` means the provider cannot be enabled on that plan (brain plan B7).
    """
    for record in TERMS_REGISTER:
        if record.provider is provider and record.plan is plan:
            return record
    return None


def recheck_due(record: TermsRecord, today: date) -> bool:
    """True when the portal shows the WARN chip for ``record`` on ``today`` (brain plan Q13).

    That is when the row was checked more than ``TERMS_MAX_AGE_DAYS`` days before ``today``, or
    when one of its re-check days has come. The caller passes the day from its injected clock.
    """
    if (today - record.checked_utc).days > TERMS_MAX_AGE_DAYS:
        return True
    return any(day <= today for day in record.recheck_on)
