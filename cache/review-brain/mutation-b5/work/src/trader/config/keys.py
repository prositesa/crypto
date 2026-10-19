"""The keys of Step 1b: every default cites the document id that fixes it.

Owner document: the document named in each key's ``source`` (GLOSSARY.md 2.14 maps namespaces to
    owners); the user's answers in ``spec/readme-answers.md`` win over README defaults.
Filled in: Phase 1 (AR-P-01, Step 1b); Phase 2 (AR-P-02) added ``PHASE_2_KEYS`` (the exchange read
    path: ``exec.recv_window_ms``, ``rate.ip_weight_fraction``, ``rate.order_fraction``,
    ``time.offset_alarm_ms``, ``time.resync_interval_s``); the Phase 2 follow-up of 2026-10-10 added
    ``sec.exchange_key.model`` to the same tuple (the key model of SECURITY SC-D03). This registry
    has no "frozen while LIVE" flag, so the new key has none either. Phase 3 (AR-P-03, task T9)
    added ``PHASE_3_KEYS``: the ``data.*`` thresholds of the market data quality model; task T10
    added ``PHASE_3_HUB_KEYS`` (``data.exchange_info.refresh_s``; task T11 added the nine
    ``stream.*`` keys of the connection supervisor; task T12 added the eight ``book.*`` keys of the
    local order books); task T14 added ``PHASE_3_HISTORY_KEYS`` (the three ``intel.history.*`` keys
    of the candle history bootstrap). The Linux port (task L5, 2026-10-15; the user dropped
    Windows) removed ``runtime.power.hold_awake``, ``runtime.power.live_requires_ac`` and
    ``runtime.harness.wsl_memory_gib`` and redefined ``runtime.harness.identity`` and
    ``runtime.harness.root`` as the Linux account and directory of the AI tools (GLOSSARY 2.14,
    the Linux port line). The early brain (brain plan task B0, 2026-10-15) added the
    ``provider.<id>.enabled`` keys of the five new provider ids, refused as true until their
    adapter task or the user's opt-in, and let ``agy_cli`` be enabled. A later phase adds the keys
    it owns here
    and nowhere else (GL 4.1 single-definition rule), and removes their rows from
    ``trader.config.deferred`` in the same change. Keys of a later phase are NOT registered yet, so
    they are refused as unknown until their phase adds them. The documented keys of EXECUTION
    section 13, DEPLOYMENT_DESKTOP section 6 and SECURITY SC-14.2 that are still unregistered are
    listed, with owner phase, default and source id, in ``trader.config.deferred.DEFERRED_KEYS`` (a
    test checks that each is refused until registered). The numeric bounds that no document id
    fixes are listed in docs/evidence/step-1b/config-deferred-keys-and-bounds.md (EB-nn).

"proposed default - to be calibrated by evidence" (GL 0.1 rule 4) applies to every number below
except the ones a user answer or an invariant fixes. A default is validated against its own type
when the registry is built, so a wrong default cannot ship.
"""

import re
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal

from pydantic import BeforeValidator, Field

from trader.config.bootstrap import HARNESS_ACCOUNT, HARNESS_HOME, check_directory
from trader.config.registry import (
    AnyKey,
    Key,
    KeyFamily,
    Registry,
    ValueCheck,
    unset,
    with_default,
)
from trader.config.vocab import (
    BookSnapshotLimit,
    ConfirmPolicy,
    DepthSpeed,
    ExchangeEnv,
    IsolationLevel,
    KeyClass,
    MarkPriceSpeed,
    PlanClass,
    PositionPolicy,
    ProviderId,
)
from trader_domain.clock import (
    DEFAULT_MAX_SAMPLE_AGE_S,
    DEFAULT_OFFSET_ALARM_MS,
    DEFAULT_RESYNC_INTERVAL_S,
)
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.market_models import StreamHost

# --- shared bounds ---------------------------------------------------------------------------
# The largest integer every JSON implementation reads back exactly (I-JSON, RFC 7493). GL 0.5 keeps
# hashed and id-forming fields to strings and integers, so an integer key never needs more.
MAX_SAFE_INT: Final = (1 << 53) - 1
# sqlite3_busy_timeout() takes a C int; the largest value it can hold bounds the busy timeout.
SQLITE_INT_MAX: Final = (1 << 31) - 1
# Free-text key values are short identifiers and paths; a bound stops absurd rows (fail closed).
# No document id fixes it: accepted engineering bound EB-03.
MAX_TEXT_CHARS: Final = 256

# --- phase gate (ARCHITECTURE.md AR-P-00, AR-P-01, AR-D-04; RD-Q-03) -------------------------
# GO LIVE and live writes stay refused until phase_gate holds passed rows for phases 1..19.
LIVE_LOCK_PHASE: Final = 19
# M§84: twenty phases. A user cannot make the lock stricter than the roadmap is long.
PHASE_COUNT: Final = 20
# AR-P-01 exit names, then the three every phase needs (AR-P-00).
#
# These are the NAMES of the exit checks and, below, the value each must have for the gate to
# pass. They are code, not configuration (SWSC-02 of the Step 1b review): a config key that
# defaults to true reads as "the gate passed" in ``Settings.values`` and in the defaults export,
# while the only record of a result is a ``phase_gate`` row (AR-P-00: "results go to
# ``phase_gate``"), and configuration cannot represent "not passed". AR-P-00 calls the exit keys
# class H keys `phase.<nn>.exit.<name>`; Step 1b departs from that wording (recorded in
# docs/evidence/step-1b/config-deferred-keys-and-bounds.md section 4): the identifier below still
# names the check in a ``phase_gate`` row, but the registry holds no such key, so the name is
# refused as unknown and ``Settings`` never carries a value that reads as a passed gate.
PHASE_1_EXIT_NAMES: Final = (
    "vp07_recorded",
    "ar_vp01_pass",
    "vp08_pass",
    "boundary_test",
    "single_writer_test",
)
COMMON_EXIT_NAMES: Final = ("regression_green", "docs_updated", "user_approval")
PHASE_EXIT_NAMES: Final = MappingProxyType({1: (*PHASE_1_EXIT_NAMES, *COMMON_EXIT_NAMES)})
# The result an exit check must record for its phase to pass: "= true" in AR-P-01 and AR-P-00. A
# REQUIRED value compared with a recorded result; never a result and never a default.
REQUIRED_EXIT_RESULT: Final = True


def phase_exit_key_name(phase: int, name: str) -> str:
    """``phase.<nn>.exit.<name>`` (AR-P-00), ``nn`` zero-padded to two digits.

    The identifier of an exit check, as a ``phase_gate`` row names it. It is not a config key.
    """
    return f"phase.{phase:02d}.exit.{name}"


# --- factories ------------------------------------------------------------------------------
def bool_key(
    name: str, *, default: bool, source: str, check: ValueCheck | None = None
) -> Key[bool]:
    """A class H boolean."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[bool, Field(strict=True)],
        type_name="bool",
        default=with_default(default),
        source=source,
        check=check,
    )


def int_key(
    name: str,
    *,
    default: int,
    source: str,
    ge: int = 1,
    le: int = MAX_SAFE_INT,
) -> Key[int]:
    """A class H strict integer, positive by default (durations and counts)."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[int, Field(strict=True, ge=ge, le=le)],
        type_name="int",
        default=with_default(default),
        source=source,
    )


def enum_key[E: StrEnum](name: str, enum_type: type[E], *, default: E, source: str) -> Key[E]:
    """A class H key whose value is exactly one member of ``enum_type`` (case-sensitive)."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=enum_type,
        type_name=f"enum:{enum_type.__name__}",
        default=with_default(default),
        source=source,
    )


_DECIMAL_TEXT: Final = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


def _decimal_from_text(value: object) -> Decimal:
    """Accept only a plain decimal string (GL 0.5): never a JSON number, never an exponent."""
    if not isinstance(value, str) or _DECIMAL_TEXT.fullmatch(value) is None:
        raise ValueError('a decimal is a plain decimal string such as "1.50"')
    return Decimal(value)


def decimal_key(
    name: str,
    *,
    default: Decimal,
    source: str,
    ge: Decimal | None = None,
    cls: KeyClass = KeyClass.H,
) -> Key[Decimal]:
    """A strict ``Decimal`` key for money and quantities (code rule: never a float).

    The JSON form is a decimal STRING (GL 0.5). No Step 1b key is money; the mechanism exists so
    that the phase that owns the first money key (for example ``bench.*``) cannot use a float.
    """
    return Key(
        name=name,
        cls=cls,
        annotation=Annotated[
            Decimal,
            BeforeValidator(_decimal_from_text),
            Field(strict=True, ge=ge, allow_inf_nan=False),
        ],
        type_name="decimal",
        default=with_default(default),
        source=source,
    )


def text_key(
    name: str,
    *,
    default: str,
    source: str,
    max_length: int = MAX_TEXT_CHARS,
    check: ValueCheck | None = None,
) -> Key[str]:
    """A class H free-text key (identifiers and paths), bounded in length."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[str, Field(strict=True, max_length=max_length)],
        type_name="str",
        default=with_default(default),
        source=source,
        check=check,
    )


def fraction_key(name: str, *, default: float, source: str) -> Key[float]:
    """A class H ratio in (0, 1]: GL 0.5 writes ratios and fractions as floats, never money."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)],
        type_name="float",
        default=with_default(default),
        source=source,
    )


def subset_check(allowed: frozenset[str]) -> ValueCheck:
    """A restriction check: a non-empty subset of ``allowed`` without duplicates."""

    def check(value: object) -> str | None:
        if not isinstance(value, tuple) or not value:
            return "a restriction must keep at least one entry"
        if len(set(value)) != len(value):
            return "duplicate entry"
        if not set(value) <= allowed:
            return "a human may only narrow this class C key; it cannot add entries"
        return None

    return check


# --- value domains --------------------------------------------------------------------------
# The character classes come from the documents (GL 0.5 upper case, D-31 ASCII); the LENGTH bounds
# in the four patterns below fix no document id and are accepted engineering bounds EB-06 to EB-09
# (docs/evidence/step-1b/config-deferred-keys-and-bounds.md): a bound only stops an absurd row.
_SYMBOL: Final = r"^[A-Z0-9]{3,20}$"  # EB-06
_ENUM_NAME: Final = r"^[A-Z][A-Z_]{1,31}$"  # EB-07
_WINDOW: Final = r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]$"
SESSION_WINDOW_RE: Final = re.compile(_WINDOW)
_TARGET_NAME: Final = r"^[a-z][a-z0-9_]{1,40}$"  # EB-08
_QUOTE_ASSET: Final = r"^[A-Z0-9]{2,10}$"  # EB-09


def _distinct_windows(value: object) -> str | None:
    if not isinstance(value, tuple):
        return "expected a list of windows"
    for window in value:
        start, _, end = str(window).partition("-")
        if start == end:
            return "a window must not start and end at the same minute"
    if len(set(value)) != len(value):
        return "duplicate window"
    return None


def _symbols_distinct(value: object) -> str | None:
    if not isinstance(value, tuple) or len(set(value)) != len(value):
        return "duplicate symbol"
    return None


def _never_true(reason: str) -> ValueCheck:
    def check(value: object) -> str | None:
        return reason if value is True else None

    return check


_API_RESERVED: Final = "API-key adapters are reserved and not built in v1 (GL 2.5, D-05, UD-02)"
# The providers added on 2026-10-15 (trader_domain.brain_catalog) cannot be enabled before the task
# that builds their adapter, which removes its own check (brain plan B13, B14), or before the
# user's opt-in (B15: Mistral stores a vendor-generated API key, DeepSeek is prepaid).
_ADAPTER_IN_B13: Final = "the adapter of this provider arrives in task B13 of the brain plan"
_ADAPTER_IN_B14: Final = "the adapter of this provider arrives in task B14 of the brain plan"
_USER_DECISION_B15: Final = "user decision pending (B15 of the brain plan): not enabled before it"

# --- phase gate keys ----------------------------------------------------------------------
PHASE_LIVE_REQUIRES: Final = int_key(
    "phase.live_requires",
    default=LIVE_LOCK_PHASE,
    ge=LIVE_LOCK_PHASE,
    le=PHASE_COUNT,
    source="AR-D-04, RD-Q-03 (software live lock confirmed by the user; no departure touches it)",
)

# --- security and privacy (SECURITY.md SC-14.2) ----------------------------------------------
SEC_ISOLATION_LEVEL: Final = enum_key(
    "sec.isolation.level",
    IsolationLevel,
    default=IsolationLevel.L1,
    source="SC-14.2, GL D-27: GO LIVE at the lowest level L1 (RD-Q-17/18/19 resolution)",
)
SEC_KEYCHECK_INTERVAL_MIN: Final = int_key(
    "sec.keycheck.interval_min", default=60, source="SC-14.2, SC-D03 (6)"
)
SEC_GOV_LOOSEN_MIN_INTERVAL_S: Final = int_key(
    "sec.gov.loosen_min_interval_s", default=3600, source="SC-14.2, SC-D04 rule 6"
)
SEC_GOV_LOOSEN_EFFECT_DELAY_S: Final = int_key(
    "sec.gov.loosen_effect_delay_s",
    default=1800,
    source="SC-14.2, SC-D04 rule 3 (must exceed episode.decision_ttl_s once episode.* exists)",
)
SEC_GOV_CONFIRM_POLICY: Final = enum_key(
    "sec.gov.confirm_policy",
    ConfirmPolicy,
    default=ConfirmPolicy.WHEN_AVAILABLE,
    source="SC-14.2, SC-D04 rule 5",
)
SEC_GOV_MAX_LOOSEN_STEP_FRACTION: Final[Key[str | float]] = Key(
    name="sec.gov.max_loosen_step_fraction",
    cls=KeyClass.H,
    annotation=Literal["OFF"] | Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)],
    type_name="off_or_float",
    default=with_default("OFF"),
    source="SC-14.2, SC-D04 rule 7: OFF (RD-Q-06, RD-Q-10: no numeric cap on the AI's authority)",
)
SEC_AUTHORITY_RECHECK_INTERVAL_S: Final = int_key(
    "sec.authority.recheck_interval_s", default=60, source="SC-14.2, SC 6.4"
)
SEC_EPISODE_MAX_DENIED_CALLS: Final = int_key(
    "sec.episode.max_denied_calls", default=3, source="SC-14.2"
)
SEC_LOCKDOWN_MAX_VIOLATIONS: Final = int_key(
    "sec.lockdown.max_violations", default=2, source="SC-14.2, SC 13"
)
SEC_LOCKDOWN_WINDOW_H: Final = int_key("sec.lockdown.window_h", default=24, source="SC-14.2, SC 13")
SEC_AUDIT_FULL_VERIFY_INTERVAL_H: Final = int_key(
    "sec.audit.full_verify_interval_h", default=24, source="SC-14.2, SC 9.1"
)
SEC_LOG_FAILED_EPISODE_RETENTION_H: Final = int_key(
    "sec.log.failed_episode_retention_h", default=72, source="SC-14.2, SC 12 (5)"
)
PRIVACY_EXTERNAL_ABSOLUTE_VALUES: Final = bool_key(
    "privacy.external_absolute_values",
    default=False,
    source="SC-14.2, SC 12, GL D-28; RD-Q-21: Claude and ChatGPT see fractions and R only",
)

# sec.target.<name>: the NAMES of vault entries, never values (SC 4). No concrete name is
# registered in Step 1b: the Vault (Phase 2) owns them.
TARGET_NAME_PREFIX: Final = "sec.target."


def target_name_key(name: str) -> AnyKey:
    """The key ``sec.target.<name>``: optional, no seed, value is a target name."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[str, Field(strict=True, pattern=_TARGET_NAME)],
        type_name="secret_ref",
        default=unset(),
        source="SC 4, SC-14.2: target names only, never values",
        secret_reference=True,
    )


# --- providers and AI outage ----------------------------------------------------------------
# One row per ``ProviderId`` (a missing row fails at import). Gemini (``agy_cli``) may be enabled
# since the user's amendment of M§4 and M§80 (2026-10-15, spec/RULES-PRECEDENCE.md): RD-Q-24 and
# DEP-04 are superseded, and its terms status is shown in the portal, not used as a gate.
_PROVIDER_ENABLE_CHECKS: Final = MappingProxyType(
    {
        ProviderId.CLAUDE_CLI: None,
        ProviderId.CODEX_CLI: None,
        ProviderId.OLLAMA: None,
        ProviderId.AGY_CLI: None,
        ProviderId.GEMINI_API: _never_true(_API_RESERVED),
        ProviderId.ANTHROPIC_API: _never_true(_API_RESERVED),
        ProviderId.OPENAI_API: _never_true(_API_RESERVED),
        ProviderId.GROK_CLI: _never_true(_ADAPTER_IN_B13),
        ProviderId.COPILOT_CLI: _never_true(_ADAPTER_IN_B13),
        ProviderId.KIMI_CLI: _never_true(_ADAPTER_IN_B14),
        ProviderId.VIBE_CLI: _never_true(_USER_DECISION_B15),
        ProviderId.DSH_CLI: _never_true(_USER_DECISION_B15),
    }
)


def provider_enabled_name(provider: ProviderId) -> str:
    """``provider.<id>.enabled`` (AI_PROVIDERS.md section 13)."""
    return f"provider.{provider.value}.enabled"


def plan_class_name(provider: ProviderId) -> str:
    """``ai.plan_class.<provider_id>`` (AI_AGENT.md AG-15)."""
    return f"ai.plan_class.{provider.value}"


PROVIDER_ENABLED_KEYS: Final[tuple[Key[bool], ...]] = tuple(
    bool_key(
        provider_enabled_name(provider),
        default=False,
        source="AI_PROVIDERS.md section 13, GL 2.5: DISABLED until the user enables it",
        check=_PROVIDER_ENABLE_CHECKS[provider],
    )
    for provider in ProviderId
)
# RD-Q-25: Claude Max is the HIGH class, ChatGPT Plus the ENTRY class. The tier-to-model mapping
# and the exact Max tier (5x or 20x) are open (Amendments P-1) and NOT decided here.
# RD-Q-25 superseded for terms by the per-account plan: the vendor plan of each account lives in
# the brain journal (trader_domain.brain_catalog.VendorPlan, brain plan B0); this table is
# informational only.
_PLAN_DEFAULTS: Final = (
    (ProviderId.CLAUDE_CLI, PlanClass.HIGH),
    (ProviderId.CODEX_CLI, PlanClass.ENTRY),
    (ProviderId.AGY_CLI, PlanClass.UNKNOWN),
)
PLAN_CLASS_KEYS: Final[tuple[Key[PlanClass], ...]] = tuple(
    enum_key(
        plan_class_name(provider),
        PlanClass,
        default=plan,
        source="AI_AGENT.md AG-15, CB-5; RD-Q-25 (Claude Max, ChatGPT Plus)",
    )
    for provider, plan in _PLAN_DEFAULTS
)
AI_OUTAGE_POSITION_POLICY: Final = enum_key(
    "ai_outage.position_policy",
    PositionPolicy,
    default=PositionPolicy.HOLD_PROTECTED,
    source="GL D-13, AI_AGENT.md, ARCHITECTURE.md AR-M-05; RD-Q-14",
)
AI_OUTAGE_FLATTEN_AFTER_S: Final = int_key(
    "ai_outage.flatten_after_s",
    default=14_400,
    source="AI_AGENT.md: used only when position_policy is FLATTEN_AFTER",
)

# --- notifications, UI, setup, triggers, exchange --------------------------------------------
NOTIFY_TOAST_ENABLED: Final = bool_key(
    "notify.toast.enabled", default=True, source="DP section 6, GL D-38"
)
NOTIFY_TELEGRAM_ENABLED: Final = bool_key(
    "notify.telegram.enabled", default=False, source="DP section 6; RD-Q-44: no off-PC alerts"
)
NOTIFY_EMAIL_ENABLED: Final = bool_key(
    "notify.email.enabled", default=False, source="DP section 6; RD-Q-44: no off-PC alerts"
)
NOTIFY_OFFPC_ACCEPTED: Final = bool_key(
    "notify.offpc.accepted",
    default=False,
    source="DP section 6: false until recorded in step DP-W9 (RD-Q-44: no off-PC alerts)",
)
UI_LOCALE: Final[Key[str]] = Key(
    name="ui.locale",
    cls=KeyClass.H,
    annotation=Literal["en"],
    type_name="str",
    default=with_default("en"),
    source="DP section 6, RD-Q-40: English now; Arabic right-to-left follows later",
)
SETUP_COMPLETE: Final = bool_key(
    "setup.complete",
    default=False,
    source="DP section 6, AR-M-06: core stays in STARTING until RUN",
)
WIZARD_STEPS: Final = 10  # DP section 3: the 10-step wizard
SETUP_STEP: Final = int_key(
    "setup.step", default=0, ge=0, le=WIZARD_STEPS, source="DP section 3 and 6"
)
TRIGGER_SESSION_FILTER_ENABLED: Final = bool_key(
    "trigger.session_filter.enabled",
    default=False,
    source="UD-03 (optional session filter, OFF by default), MI-W8, GL 2.14 (trigger.*)",
)
TRIGGER_SESSION_FILTER_WINDOWS: Final[Key[tuple[str, ...]]] = Key(
    name="trigger.session_filter.windows_utc",
    cls=KeyClass.H,
    annotation=Annotated[
        tuple[Annotated[str, Field(strict=True, pattern=_WINDOW)], ...], Field(strict=True)
    ],
    type_name="list[str]",
    default=with_default(()),
    source="UD-03, MI-W8, GL 0.5 (UTC only): HH:MM-HH:MM windows, quoted strings",
    check=_distinct_windows,
)
EXCHANGE_ENV: Final = enum_key(
    "exchange.env",
    ExchangeEnv,
    default=ExchangeEnv.LIVE,
    source="GL 2.3 Rules: live; no demo anywhere (RD-Q-29). Authorizes nothing",
)

# --- universe (GL 2.14, D-31, MI-D12; RD-Q-37) ------------------------------------------------
_ELIGIBLE_CONTRACT_TYPES: Final = frozenset({"PERPETUAL"})
_ELIGIBLE_QUOTE_ASSETS: Final = frozenset({"USDT"})
UNIVERSE_ELIGIBLE_CONTRACT_TYPES: Final[Key[tuple[str, ...]]] = Key(
    name="universe.eligible.contract_types",
    cls=KeyClass.C,
    annotation=Annotated[
        tuple[Annotated[str, Field(strict=True, pattern=_ENUM_NAME)], ...], Field(strict=True)
    ],
    type_name="list[str]",
    default=with_default(("PERPETUAL",)),
    source="BX-CFG-16, GL 2.14, D-31; RD-Q-37: TradFi perpetuals and quarterlies excluded",
    check=subset_check(_ELIGIBLE_CONTRACT_TYPES),
    restrictable=True,
)
UNIVERSE_ELIGIBLE_QUOTE_ASSETS: Final[Key[tuple[str, ...]]] = Key(
    name="universe.eligible.quote_assets",
    cls=KeyClass.C,
    annotation=Annotated[
        tuple[Annotated[str, Field(strict=True, pattern=_QUOTE_ASSET)], ...],
        Field(strict=True),
    ],
    type_name="list[str]",
    default=with_default(("USDT",)),
    source="BX-CFG-16, GL 2.14, D-31; RD-Q-37: non-USDT quotes excluded",
    check=subset_check(_ELIGIBLE_QUOTE_ASSETS),
    restrictable=True,
)
UNIVERSE_ELIGIBLE_REQUIRE_STATUS: Final[Key[str]] = Key(
    name="universe.eligible.require_status",
    cls=KeyClass.C,
    annotation=Literal["TRADING"],
    type_name="str",
    default=with_default("TRADING"),
    source="BX-CFG-16, GL D-31; RD-Q-37: SETTLING symbols excluded. A pure code constant",
)
UNIVERSE_ACTIVE_SET: Final[Key[tuple[str, ...]]] = Key(
    name="universe.active_set",
    cls=KeyClass.A,
    annotation=Annotated[
        tuple[Annotated[str, Field(strict=True, pattern=_SYMBOL)], ...],
        Field(strict=True, min_length=1),
    ],
    type_name="list[str]",
    default=unset(),
    source="GL 2.14, MI-D12: class A, no seed; unset means every admissible symbol (RD-Q-37)",
    check=_symbols_distinct,
)

# --- runtime (DEPLOYMENT_DESKTOP.md section 6, research/runtime.md 9.2) -----------------------
RUNTIME_DB_BUSY_TIMEOUT_MS: Final = int_key(
    "runtime.db.busy_timeout_ms",
    default=5000,
    le=SQLITE_INT_MAX,
    source="research/runtime.md 9.2 (proposed default - to be calibrated by evidence)",
)
RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES: Final = int_key(
    "runtime.db.wal_autocheckpoint_pages",
    default=1000,
    le=SQLITE_INT_MAX,
    source="research/runtime.md 9.2, DB-03 (SQLite default)",
)
# The harness (the AI command-line tools) runs under its own Linux account on the router, never as
# root and never as an account of the program: core holds the vault key, portal serves the web
# page, deploy installs releases (Linux port plan, section 0: trader 1000, core 1001, portal 1002,
# deploy 1003). The portable user name of useradd(8): a lower-case letter or "_", then lower-case
# letters, digits, "_" or "-"; at most 32 characters, the user field of utmp (UT_NAMESIZE of glibc).
_LINUX_ACCOUNT: Final = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
_PROGRAM_ACCOUNTS: Final = frozenset({"root", "core", "portal", "deploy"})


def _harness_account(value: object) -> str | None:
    if not isinstance(value, str) or _LINUX_ACCOUNT.fullmatch(value) is None:
        return (
            "a Linux account name: a lower-case letter or '_', then lower-case letters, digits, "
            "'_' or '-', at most 32 characters"
        )
    if value in _PROGRAM_ACCOUNTS:
        return (
            "the AI tools never run as root or as an account of the program (core, portal, deploy)"
        )
    return None


def _harness_directory(value: object) -> str | None:
    if not isinstance(value, str):
        return "an absolute directory"
    try:
        check_directory(value)
    except ValueError as exc:
        return f"an absolute directory in canonical spelling: {exc}"
    return None


RUNTIME_HARNESS_IDENTITY: Final = text_key(
    "runtime.harness.identity",
    default=HARNESS_ACCOUNT,
    source=(
        "DP section 6, redefined by the Linux port (2026-10-15): the Linux account that runs the "
        "AI tools on the router (trader, uid 1000; never root, core, portal or deploy)"
    ),
    check=_harness_account,
)
RUNTIME_HARNESS_ROOT: Final = text_key(
    "runtime.harness.root",
    default=HARNESS_HOME,
    source=(
        "DP section 6, redefined by the Linux port (2026-10-15): the directory the AI tools can "
        "write (the home of their account); no directory of bootstrap.toml may lie in it"
    ),
    check=_harness_directory,
)

# --- the exchange read path (Phase 2, AR-P-02) -----------------------------------------------
# One definition each (GL 4.1). The Binance read adapter takes its defaults from here
# (``trader.adapters.binance.settings``) and the composition root builds its settings from the
# configuration (``trader.admin.ctl.real_wiring``), so a changed value reaches the signed request.
RECV_WINDOW_DEFAULT_MS: Final = 5000
RECV_WINDOW_MAX_MS: Final = 60_000  # BX-TIME-01: the largest recvWindow the account endpoints list
RATE_IP_WEIGHT_FRACTION_DEFAULT: Final = 0.5
RATE_ORDER_FRACTION_DEFAULT: Final = 0.5

EXEC_RECV_WINDOW_MS: Final = int_key(
    "exec.recv_window_ms",
    default=RECV_WINDOW_DEFAULT_MS,
    le=RECV_WINDOW_MAX_MS,
    source="EX section 13, BX-CFG-02, BX-TIME-01: Binance recommends 5000 or less",
)
RATE_IP_WEIGHT_FRACTION: Final = fraction_key(
    "rate.ip_weight_fraction",
    default=RATE_IP_WEIGHT_FRACTION_DEFAULT,
    source="EX section 13, BX-CFG-14: the share of the live IP weight pool the governor may spend",
)
RATE_ORDER_FRACTION: Final = fraction_key(
    "rate.order_fraction",
    default=RATE_ORDER_FRACTION_DEFAULT,
    source="EX section 13, BX-CFG-14: the share of the live order-count pool (read by Phase 5)",
)
TIME_OFFSET_ALARM_MS: Final = int_key(
    "time.offset_alarm_ms",
    default=DEFAULT_OFFSET_ALARM_MS,
    source=(
        "BX-CFG-03 (default 500, amended from 300 on 2026-10-10: on a 291 ms round trip a 300 ms "
        "alarm reads OK only while the PC is within about 150 ms, and the PC was further off; "
        "500 is safe because signing is offset-corrected and the exchange refuses 1000 ms "
        "ahead): an offset above the alarm blocks new intents (RC-S10)"
    ),
)
# The estimator refuses a sample age below the resync interval (``ClockOffsetPolicy``), so the
# interval is bounded by the default sample age: a larger value could not be built (fail closed
# here, at validation, rather than at the first command).
TIME_RESYNC_INTERVAL_S: Final = int_key(
    "time.resync_interval_s",
    default=DEFAULT_RESYNC_INTERVAL_S,
    le=DEFAULT_MAX_SAMPLE_AGE_S,
    source="BX-CFG-03: how often the clock offset is measured again",
)

# The key model of SECURITY SC-D03 (exchange key policy), Phase 2 follow-up of 2026-10-10. Class H,
# AI reach NEVER (the ``sec.`` row of GL 2.14, owner SECURITY). The default is the user's decision
# ("Key model 2026-10-10", spec/readme-answers.md): ONE key that keeps all its trading permissions,
# a recorded departure from the two keys of SC-D03. It authorizes nothing: it only decides how the
# preflight judges the permission flags. Withdrawals, internal transfer and portfolio margin are
# FAIL under every value and the software live lock (RD-Q-03) refuses every order under every value.
# An unknown value refuses to load (fail closed), like every enumeration key.
SEC_EXCHANGE_KEY_MODEL: Final = enum_key(
    "sec.exchange_key.model",
    ExchangeKeyModel,
    default=ExchangeKeyModel.SINGLE_KEY_FULL_TRADING,
    source="SC-D03 and its Amendments row 'Key model 2026-10-10' (user departure from two keys)",
)

PHASE_2_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_RECV_WINDOW_MS,
    RATE_IP_WEIGHT_FRACTION,
    RATE_ORDER_FRACTION,
    TIME_OFFSET_ALARM_MS,
    TIME_RESYNC_INTERVAL_S,
    SEC_EXCHANGE_KEY_MODEL,
)

# --- market data quality (Phase 3, AR-P-03, task T9) -------------------------------------------
# The thresholds of the data-quality model (``trader_domain.market_quality``, rules MD-01 to MD-54
# of the Phase 3 design of 2026-10-10). All class H, AI reach NEVER (the ``data.`` row of GL 2.14):
# the AI neither reads nor writes them. Every number is measured: the figures in the sources are
# LIVE readings of Saturday 2026-10-10 from the user's PC (a quiet weekend baseline) or the document
# that fixes the number, and each stays "to be calibrated by evidence" (GL 0.1 rule 4). The layer
# below (L0) holds NO default of its own: ``QualityPolicy.from_values`` takes these values, and a
# key that is missing is refused. Cross-key rules are in ``trader.config.consistency``.
DATA_MAX_AGE_BOOK_TOP_MS: Final = int_key(
    "data.max_age_ms.book_top",
    default=2000,
    source=(
        "MI-Q01 (2000). Since 2026-10-10 the silence FLOOR of a real-time book top, no longer an "
        "age limit: silence beyond the adaptive timeout asks for a REST proof instead of a verdict "
        "(Phase 3 decision D10: half the market is unchanged for more than 2 s)"
    ),
)
DATA_MAX_AGE_BOOK_TOP_THROTTLED_MS: Final = int_key(
    "data.max_age_ms.book_top_throttled",
    default=12_000,
    source=(
        "Phase 3 decision D10: the silence floor for the throttled all-symbol !bookTicker stream "
        "(at most one row per symbol every 5 s, LIVE 2026-10-10)"
    ),
)
DATA_MAX_AGE_MARK_MS: Final = int_key(
    "data.max_age_ms.mark",
    default=4000,
    source=(
        "MI-Q01 (7000 for the 3 s push), amended 2026-10-10 to 4000 for the 1 s push (Phase 3 "
        "decision D9, LIVE max gap 1.10 s); 7000 is required when stream.markprice_speed_s is 3"
    ),
)
DATA_MAX_AGE_MARK_REST_MS: Final = int_key(
    "data.max_age_ms.mark_rest",
    default=6000,
    source=(
        "Phase 3 rule MD-10: a REST fallback mark row is up to 2.03 s old by construction "
        "(LIVE 2026-10-10)"
    ),
)
DATA_MAX_AGE_BAR_CLOSE_MS: Final = int_key(
    "data.max_age_ms.bar_close",
    default=8000,
    source=(
        "MI-Q01 (5000), amended 2026-10-10 to 8000: LIVE closed 1m bars arrive 0.007 s to 3.0 s "
        "after the bar end, plus a lag of up to 1.0 s"
    ),
)
DATA_MAX_MSG_AGE_MS: Final = int_key(
    "data.max_msg_age_ms",
    default=10_000,
    source="Phase 3 rule MD-10: a stream element older than this at receipt is dropped and counted",
)
DATA_CONN_SILENCE_MS: Final = int_key(
    "data.conn_silence_ms",
    default=3000,
    source=(
        "Phase 3 rule MD-01: no frame of a connection's canary for this long means DISCONNECTED "
        "(LIVE max gaps: 0.69 s arrays, 0.42 s !bookTicker, 1.10 s per-symbol mark)"
    ),
)
DATA_FIRST_MSG_DEADLINE_MS: Final = int_key(
    "data.first_msg_deadline_ms",
    default=10_000,
    source=(
        "Phase 3 rule MD-02: no data frame this long after a subscription acknowledgement means "
        "the subscription is unproven (LIVE first data 505 to 517 ms after SUBSCRIBE)"
    ),
)
DATA_RECONNECT_STORM_N: Final = int_key(
    "data.reconnect_storm_n",
    default=5,
    source="Phase 3 rule MD-03: reconnects in the window that make NO_TRADE (BX-RL-06 IP-ban risk)",
)
DATA_RECONNECT_STORM_WINDOW_S: Final = int_key(
    "data.reconnect_storm_window_s",
    default=600,
    source="Phase 3 rule MD-03: the window in which unplanned reconnects are counted",
)
DATA_LAG_WINDOW_S: Final = int_key(
    "data.lag_window_s",
    default=30,
    source="MI-Q06 (p95 of the lag), Phase 3 rules MD-05 and MD-06: the window of the percentiles",
)
DATA_LAG_WARN_MS: Final = int_key(
    "data.lag_warn_ms",
    default=1500,
    source=(
        "MI-Q06, Phase 3 decision D13: WARN above this p95 of lag plus clock uncertainty (the "
        "clock offset is known only to about +/-147 ms on the user's link)"
    ),
)
DATA_MAX_LAG_MS: Final = int_key(
    "data.max_lag_ms",
    default=3000,
    source=(
        "MI-Q06 (names the key without a number), Phase 3 decision D13: FAIL above this p95 of lag "
        "plus clock uncertainty, held for data.enter_hold_ms.lag"
    ),
)
DATA_ENTER_HOLD_LAG_MS: Final = int_key(
    "data.enter_hold_ms.lag",
    default=5000,
    source="Phase 3 decision D13: how long the p95 must stay above data.max_lag_ms before FAIL",
)
DATA_LAG_BASELINE_S: Final = int_key(
    "data.lag_baseline_s",
    default=600,
    source=(
        "Phase 3 rule MD-06: the span over which the minimum of the 30 s median lag is kept (the "
        "offset-free excess test)"
    ),
)
DATA_LAG_EXCESS_WARN_MS: Final = int_key(
    "data.lag_excess_warn_ms",
    default=800,
    source="Phase 3 rule MD-06: WARN when the 30 s median lag exceeds its baseline minimum by this",
)
DATA_LAG_EXCESS_FAIL_MS: Final = int_key(
    "data.lag_excess_fail_ms",
    default=2500,
    source="Phase 3 rule MD-06: FAIL when the 30 s median lag exceeds its baseline minimum by this",
)
DATA_REST_RTT_WARN_MS: Final = int_key(
    "data.rest_rtt_warn_ms",
    default=1000,
    source="Phase 3 rule MD-07: WARN above this median round trip of small REST reads (LIVE 292)",
)
DATA_REST_RTT_FAIL_MS: Final = int_key(
    "data.rest_rtt_fail_ms",
    default=4000,
    source="Phase 3 rule MD-07: FAIL above this median round trip of small REST reads",
)
DATA_LOOP_LAG_WARN_MS: Final = int_key(
    "data.loop_lag_warn_ms",
    default=500,
    source="Phase 3 rule MD-08: WARN above this p99 scheduling delay of a 100 ms ticker task",
)
DATA_LOOP_LAG_FAIL_MS: Final = int_key(
    "data.loop_lag_fail_ms",
    default=2000,
    source="Phase 3 rule MD-08: FAIL above this p99 scheduling delay of a 100 ms ticker task",
)
DATA_SILENCE_K: Final = int_key(
    "data.silence_k",
    default=12,
    source=(
        "Phase 3 rule MD-11: the adaptive silence timeout is k / rate; k = 12 gives a false "
        "timeout chance of e^-12 for a Poisson source"
    ),
)
DATA_SILENCE_CAP_S: Final = int_key(
    "data.silence_cap_s",
    default=180,
    source="Phase 3 rule MD-11: the longest silence a book top may have before it needs a proof",
)
DATA_ACTIVITY_WINDOW_S: Final = int_key(
    "data.activity_window_s",
    default=300,
    source="Phase 3 rule MD-11: the time constant of the per-symbol change-rate average",
)
DATA_VERIFY_INTERVAL_S: Final = int_key(
    "data.verify_interval_s",
    default=60,
    source=(
        "Phase 3 decision D11: how often the all-symbol REST bookTicker is compared with the "
        "local state (10 weight per minute for both hosts)"
    ),
)
DATA_VERIFY_MAX_AGE_S: Final = int_key(
    "data.verify_max_age_s",
    default=180,
    source="Phase 3 decision D11: how long a REST proof keeps a silent symbol QUIET",
)
DATA_VERIFY_GRACE_MS: Final = int_key(
    "data.verify_grace_ms",
    default=2000,
    source=(
        "Phase 3 decision D12: a REST row newer than the local state counts as a gap only after "
        "this grace, for real-time streams"
    ),
)
DATA_VERIFY_GRACE_THROTTLED_MS: Final = int_key(
    "data.verify_grace_throttled_ms",
    default=30000,
    source=(
        "Phase 3 decision D12: the same grace for the throttled !bookTicker stream; 8000 until "
        "2026-10-15, raised to twice the longest catch-up of the captures (14.4 s, hardening "
        "H1-01 and H4-F2)"
    ),
)
DATA_WARN_DEV_BPS: Final = int_key(
    "data.warn_dev_bps",
    default=50,
    source=(
        "MI-Q02 (50 as the one limit), split on 2026-10-10 (Phase 3 decision D14): WARN above "
        "this deviation of the book mid from the mark price"
    ),
)
DATA_MAX_DEV_BPS: Final = int_key(
    "data.max_dev_bps",
    default=100,
    source=(
        "MI-Q02 (50), amended 2026-10-10 to 100 (Phase 3 decision D14, LIVE worst symbol 44.5 "
        "bps): FAIL above this deviation, held for data.enter_hold_ms.dev"
    ),
)
DATA_ENTER_HOLD_DEV_MS: Final = int_key(
    "data.enter_hold_ms.dev",
    default=3000,
    source="Phase 3 decision D14: how long a price deviation or a band breach must last for FAIL",
)
DATA_CLEAR_HOLD_S: Final = int_key(
    "data.clear_hold_s",
    default=30,
    source="MI-Q01 and the paragraph after MI-Q09: an NTC clears after this long of good data",
)
DATA_GLOBAL_WARN_FRAC: Final = fraction_key(
    "data.global_warn_frac",
    default=0.2,
    source="MI-Q08, Phase 3 rule MD-52: the stale share at which the global state is DEGRADED",
)
DATA_GLOBAL_STALE_FRAC: Final = fraction_key(
    "data.global_stale_frac",
    default=0.5,
    source="MI-Q08 (0.5), Phase 3 rule MD-52: the stale share at which a feed fault is declared",
)
DATA_CANDLE_VOL_TOL_FRAC: Final = fraction_key(
    "data.candle_vol_tol_frac",
    default=0.001,
    source="MI-D03 and MI-Q05: a REST bar replaces a streamed bar above this volume difference",
)
DATA_BACKFILL_DEADLINE_S: Final = int_key(
    "data.backfill_deadline_s",
    default=30,
    source="MI-Q05, Phase 3 rule MD-41: a bar hole unresolved after this long marks the series bad",
)

PHASE_3_KEYS: Final[tuple[AnyKey, ...]] = (
    DATA_MAX_AGE_BOOK_TOP_MS,
    DATA_MAX_AGE_BOOK_TOP_THROTTLED_MS,
    DATA_MAX_AGE_MARK_MS,
    DATA_MAX_AGE_MARK_REST_MS,
    DATA_MAX_AGE_BAR_CLOSE_MS,
    DATA_MAX_MSG_AGE_MS,
    DATA_CONN_SILENCE_MS,
    DATA_FIRST_MSG_DEADLINE_MS,
    DATA_RECONNECT_STORM_N,
    DATA_RECONNECT_STORM_WINDOW_S,
    DATA_LAG_WINDOW_S,
    DATA_LAG_WARN_MS,
    DATA_MAX_LAG_MS,
    DATA_ENTER_HOLD_LAG_MS,
    DATA_LAG_BASELINE_S,
    DATA_LAG_EXCESS_WARN_MS,
    DATA_LAG_EXCESS_FAIL_MS,
    DATA_REST_RTT_WARN_MS,
    DATA_REST_RTT_FAIL_MS,
    DATA_LOOP_LAG_WARN_MS,
    DATA_LOOP_LAG_FAIL_MS,
    DATA_SILENCE_K,
    DATA_SILENCE_CAP_S,
    DATA_ACTIVITY_WINDOW_S,
    DATA_VERIFY_INTERVAL_S,
    DATA_VERIFY_MAX_AGE_S,
    DATA_VERIFY_GRACE_MS,
    DATA_VERIFY_GRACE_THROTTLED_MS,
    DATA_WARN_DEV_BPS,
    DATA_MAX_DEV_BPS,
    DATA_ENTER_HOLD_DEV_MS,
    DATA_CLEAR_HOLD_S,
    DATA_GLOBAL_WARN_FRAC,
    DATA_GLOBAL_STALE_FRAC,
    DATA_CANDLE_VOL_TOL_FRAC,
    DATA_BACKFILL_DEADLINE_S,
)

# --- market data hub (Phase 3, AR-P-03, task T10) ------------------------------------------------
# Keys of the hub (``trader.marketdata``) rather than of the quality model, so they stay apart from
# ``PHASE_3_KEYS`` (whose tests pin the 36 thresholds of ``QualityPolicy``). Class H, AI reach NEVER
# (the ``data.`` row of GL 2.14). The hub imports no configuration: ``MarketSettings.from_values``
# takes these values from the composition root and holds no default of its own. The ``stream.*``
# keys (task T11) and ``book.*`` keys (task T12) join this group.
DATA_EXCHANGE_INFO_REFRESH_S: Final = int_key(
    "data.exchange_info.refresh_s",
    default=300,
    ge=60,
    le=3600,
    source=(
        "BX-CFG-17 (900, named exchange_info.refresh_s, a name that GL 2.14 never had), amended "
        "2026-10-10 to 300 under the data. namespace (Phase 3 decision D15: weight 1 per host, 17 "
        "symbols were listed in 14 days, and a status change matters for the entry gate); a "
        "listing older than three times this value makes admission UNKNOWN"
    ),
)

# --- the stream connections of the hub (Phase 3, AR-P-03, task T11) -------------------------------
# Class H, AI reach NEVER (the ``stream.`` row of GL 2.14). ``MarketSettings.from_values`` takes
# them like the key above. ``stream.silence_timeout_s`` of the documents belongs to the USER stream
# (Phase 5) and is not registered here: the canary watchdog of the public connections has its own
# key, ``stream.silence_abort_s``.
STREAM_COINM_HOST: Final = enum_key(
    "stream.coinm_host",
    StreamHost,
    default=StreamHost.DSTREAM,
    source=(
        "Phase 3 decision D7: the host that serves the per-symbol COIN-M streams, fstream or "
        "dstream. LIVE 2026-10-10: dstream with a dapi snapshot is the only pairing verified end "
        "to end with a local book (597 and 258 events, no pu break); fstream also delivered COIN-M "
        "streams"
    ),
)
STREAM_MARKPRICE_SPEED_S: Final = enum_key(
    "stream.markprice_speed_s",
    MarkPriceSpeed,
    default=MarkPriceSpeed.ONE_SECOND,
    source=(
        "Phase 3 decision D9: seconds between two mark price pushes, 1 or 3. The 1 s speed is "
        "used (LIVE max gap 1.10 s); 3 s needs data.max_age_ms.mark of 7000 (MI-Q01) and "
        "data.conn_silence_ms of 3500"
    ),
)
STREAM_DEPTH_SPEED_MS: Final = enum_key(
    "stream.depth_speed_ms",
    DepthSpeed,
    default=DepthSpeed.MS_100,
    source=(
        "Phase 3 plan section 1.2: milliseconds between two diff depth pushes, 100, 250 or 500. "
        "LIVE 2026-10-10: 100 and 500 deliver, the 250 speed is the default of the exchange and "
        "has no name suffix"
    ),
)
STREAM_COMPRESSION: Final = bool_key(
    "stream.compression",
    default=True,
    source=(
        "Phase 3 decision D5: per-message compression on the stream connections. LIVE 2026-10-10: "
        "28.6 KB/s on the wire against 163 KB/s of payload for the mark price arrays"
    ),
)
STREAM_ROTATE_AFTER_H: Final = int_key(
    "stream.rotate_after_h",
    default=23,
    ge=1,
    le=24,
    source=(
        "BX-CFG-09 (23): hours before a connection is replaced make-before-break; the exchange "
        "cuts a connection after 24 hours, so the value is at most 24"
    ),
)
STREAM_RECONNECT_BACKOFF_INITIAL_MS: Final = int_key(
    "stream.reconnect.backoff_initial_ms",
    default=1000,
    source=(
        "Phase 3 plan task T11: the first wait after a failed connection (it doubles up to "
        "stream.reconnect.backoff_max_ms, jittered to 0.5 to 1 of its value)"
    ),
)
STREAM_RECONNECT_BACKOFF_MAX_MS: Final = int_key(
    "stream.reconnect.backoff_max_ms",
    default=60_000,
    source="Phase 3 plan task T11: the longest ordinary wait between two connection attempts",
)
STREAM_RECONNECT_MAX_PER_H: Final = int_key(
    "stream.reconnect.max_per_h",
    default=30,
    source=(
        "BX-RL-06 (repeated disconnects can lead to an IP ban): connection attempts per host per "
        "hour; beyond it the hub waits for the window to slide"
    ),
)
STREAM_SILENCE_ABORT_S: Final = int_key(
    "stream.silence_abort_s",
    default=15,
    source=(
        "Phase 3 decision D6 and task T11: a connection whose canary stream is silent this long "
        "is aborted and reconnected (the library keepalive is off); it must exceed "
        "data.conn_silence_ms"
    ),
)

# --- the local order books of the hub (Phase 3, AR-P-03, task T12) --------------------------------
# Class H, AI reach NEVER (the ``book.`` row of GL 2.14). ``MarketSettings.from_values`` takes them
# like the keys above; ``book.snapshot_limit`` is an ENUM key like the speeds (its members are the
# texts of the limits the exchange accepts).
BOOK_SNAPSHOT_LIMIT: Final = enum_key(
    "book.snapshot_limit",
    BookSnapshotLimit,
    default=BookSnapshotLimit.LEVELS_1000,
    source=(
        "MI section 4 and MI-F14 (named, no number): levels per side of the REST depth snapshot "
        "that starts a local book. 1000 costs 20 weight and covers about 16 bps below and 14.6 bps "
        "above the touch of BTCUSDT (LIVE 2026-10-10); a smaller limit is cheaper and shallower "
        "and must stay at least twice book.min_levels"
    ),
)
BOOK_MAX_SYMBOLS: Final = int_key(
    "book.max_symbols",
    default=25,
    ge=1,
    le=100,
    source=(
        "MI section 3.3 (N_M of 25 to 30 symbols, Phase 3 plan task T12): the most symbols that "
        "keep a local order book. 25 books cost 500 weight to build; the upper bound of 100 is an "
        "engineering bound (2000 weight to build, 300 streams on one connection)"
    ),
)
BOOK_MAX_RESYNCS_PER_HOUR: Final = int_key(
    "book.max_resyncs_per_hour",
    default=6,
    source=(
        "MI-Q03 (named, no number), Phase 3 plan task T12: rebuilds of one book after an anomaly "
        "per hour; one more leaves that book out (MISSING_ORDER_BOOK) until the window slides"
    ),
)
BOOK_RESYNC_COOLOFF_S: Final = int_key(
    "book.resync_cooloff_s",
    default=600,
    source=(
        "Phase 3 plan task T12: the shortest time a book stays out after book.max_resyncs_per_hour "
        "was exceeded; it stays out longer until the hour window has room again"
    ),
)
BOOK_ALIGN_DEADLINE_S: Final = int_key(
    "book.align_deadline_s",
    default=30,
    source=(
        "Phase 3 plan task T12: the time a book has, from its first snapshot request, to join the "
        "snapshot to the event stream (refetching a snapshot that is older than the buffer) "
        "before the attempt counts as failed"
    ),
)
BOOK_VERIFY_MAX_AGE_S: Final = int_key(
    "book.verify_max_age_s",
    default=180,
    source=(
        "MI-Q03, Phase 3 rule MD-35: a book that has not been verified (snapshot, passed top "
        "check or REST proof) for this long is UNKNOWN. The REST proof of a quiet book arrives "
        "every data.verify_interval_s, so keep this value longer than that interval"
    ),
)
BOOK_MIN_LEVELS: Final = int_key(
    "book.min_levels",
    default=10,
    le=1000,
    source=(
        "MI-Q03 (empty side), Phase 3 plan task T4: fewer levels than this on a side after a "
        "snapshot or an event make the book THIN (DESYNC); a snapshot limit below twice this "
        "value cannot hold a book"
    ),
)
BOOK_WATCH_SYMBOLS: Final = text_key(
    "book.watch_symbols",
    default="",
    max_length=512,
    source=(
        "Phase 3 plan task T12: the symbols that keep a local book, comma separated; empty means "
        "the reference set found by role (BTC and ETH perpetuals, gold, the BTC quarterly, the "
        "COIN-M BTC perpetual, BTCUSDC). At most book.max_symbols; 512 characters is an "
        "engineering bound (25 symbols of at most 17 characters)"
    ),
)

PHASE_3_HUB_KEYS: Final[tuple[AnyKey, ...]] = (
    DATA_EXCHANGE_INFO_REFRESH_S,
    STREAM_COINM_HOST,
    STREAM_MARKPRICE_SPEED_S,
    STREAM_DEPTH_SPEED_MS,
    STREAM_COMPRESSION,
    STREAM_ROTATE_AFTER_H,
    STREAM_RECONNECT_BACKOFF_INITIAL_MS,
    STREAM_RECONNECT_BACKOFF_MAX_MS,
    STREAM_RECONNECT_MAX_PER_H,
    STREAM_SILENCE_ABORT_S,
    BOOK_SNAPSHOT_LIMIT,
    BOOK_MAX_SYMBOLS,
    BOOK_MAX_RESYNCS_PER_HOUR,
    BOOK_RESYNC_COOLOFF_S,
    BOOK_ALIGN_DEADLINE_S,
    BOOK_VERIFY_MAX_AGE_S,
    BOOK_MIN_LEVELS,
    BOOK_WATCH_SYMBOLS,
)

# --- the candle history of the hub (Phase 3, AR-P-03, task T14) -----------------------------------
# Class H, AI reach NEVER (the ``intel.`` row of GL 2.14). ``HistorySettings.from_values`` of
# ``trader.marketdata.history`` takes them like the hub keys above and holds no default of its own.
# They stay apart from ``PHASE_3_HUB_KEYS`` (whose tests pin the keys of ``MarketSettings``).
INTEL_HISTORY_MIN_DAYS: Final = int_key(
    "intel.history.min_days",
    default=30,
    le=90,
    source=(
        "MI-D15 and MARKET_INTELLIGENCE section 5.1 (30 days of closed bars on the decision "
        "frames before a symbol is admissible; 30 days of 15m are 2,880 bars, 6 pages of 499 "
        "bars, 12 weight). The upper bound of 90 is an engineering bound: 90 days of 15m are "
        "about 8,980 bars in memory per symbol"
    ),
)
INTEL_HISTORY_WEIGHT_PER_MIN: Final = int_key(
    "intel.history.weight_per_min",
    default=600,
    le=2400,
    source=(
        "Phase 3 plan task T14: the pace of the history bootstrap, a quarter of the shared pool "
        "of 2400 per minute so that the hub keeps room (3 frames of the whole universe cost "
        "4,914 weight and take 8.2 minutes at 600, all 8 frames cost 13,104 and take 22 "
        "minutes). The shared budget still refuses beyond rate.ip_weight_fraction; 2400 is the "
        "whole pool, an engineering bound"
    ),
)
INTEL_HISTORY_CONCURRENCY: Final = int_key(
    "intel.history.concurrency",
    default=4,
    le=16,
    source=(
        "Phase 3 plan task T14: how many series the bootstrap reads at the same time (the pages "
        "of one series are fetched one after the other, newest first). 16 is an engineering "
        "bound"
    ),
)

PHASE_3_HISTORY_KEYS: Final[tuple[AnyKey, ...]] = (
    INTEL_HISTORY_MIN_DAYS,
    INTEL_HISTORY_WEIGHT_PER_MIN,
    INTEL_HISTORY_CONCURRENCY,
)

STEP_1B_KEYS: Final[tuple[AnyKey, ...]] = (
    PHASE_LIVE_REQUIRES,
    SEC_ISOLATION_LEVEL,
    SEC_KEYCHECK_INTERVAL_MIN,
    SEC_GOV_LOOSEN_MIN_INTERVAL_S,
    SEC_GOV_LOOSEN_EFFECT_DELAY_S,
    SEC_GOV_CONFIRM_POLICY,
    SEC_GOV_MAX_LOOSEN_STEP_FRACTION,
    SEC_AUTHORITY_RECHECK_INTERVAL_S,
    SEC_EPISODE_MAX_DENIED_CALLS,
    SEC_LOCKDOWN_MAX_VIOLATIONS,
    SEC_LOCKDOWN_WINDOW_H,
    SEC_AUDIT_FULL_VERIFY_INTERVAL_H,
    SEC_LOG_FAILED_EPISODE_RETENTION_H,
    PRIVACY_EXTERNAL_ABSOLUTE_VALUES,
    *PROVIDER_ENABLED_KEYS,
    *PLAN_CLASS_KEYS,
    AI_OUTAGE_POSITION_POLICY,
    AI_OUTAGE_FLATTEN_AFTER_S,
    NOTIFY_TOAST_ENABLED,
    NOTIFY_TELEGRAM_ENABLED,
    NOTIFY_EMAIL_ENABLED,
    NOTIFY_OFFPC_ACCEPTED,
    UI_LOCALE,
    SETUP_COMPLETE,
    SETUP_STEP,
    TRIGGER_SESSION_FILTER_ENABLED,
    TRIGGER_SESSION_FILTER_WINDOWS,
    EXCHANGE_ENV,
    UNIVERSE_ELIGIBLE_CONTRACT_TYPES,
    UNIVERSE_ELIGIBLE_QUOTE_ASSETS,
    UNIVERSE_ELIGIBLE_REQUIRE_STATUS,
    UNIVERSE_ACTIVE_SET,
    RUNTIME_DB_BUSY_TIMEOUT_MS,
    RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES,
    RUNTIME_HARNESS_IDENTITY,
    RUNTIME_HARNESS_ROOT,
)

STEP_1B_FAMILIES: Final = (
    KeyFamily(
        prefix=TARGET_NAME_PREFIX,
        name_re=re.compile(r"^sec\.target\.[a-z][a-z0-9_]{1,40}$"),
        build=target_name_key,
    ),
)


REGISTERED_KEYS: Final[tuple[AnyKey, ...]] = (
    *STEP_1B_KEYS,
    *PHASE_2_KEYS,
    *PHASE_3_KEYS,
    *PHASE_3_HUB_KEYS,
    *PHASE_3_HISTORY_KEYS,
)


def default_registry() -> Registry:
    """Build the registry of every registered key. Pure: a new, validated object on every call."""
    return Registry(REGISTERED_KEYS, families=STEP_1B_FAMILIES)
