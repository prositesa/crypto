"""The keys of Step 1b: every default cites the document id that fixes it.

Owner document: the document named in each key's ``source`` (GLOSSARY.md 2.14 maps namespaces to
    owners); the user's answers in ``spec/readme-answers.md`` win over README defaults.
Filled in: Phase 1 (AR-P-01, Step 1b); Phase 2 (AR-P-02) added ``PHASE_2_KEYS`` (the exchange read
    path: ``exec.recv_window_ms``, ``rate.ip_weight_fraction``, ``rate.order_fraction``,
    ``time.offset_alarm_ms``, ``time.resync_interval_s``); the Phase 2 follow-up of 2026-10-10 added
    ``sec.exchange_key.model`` to the same tuple (the key model of SECURITY SC-D03). This registry
    has no "frozen while LIVE" flag, so the new key has none either. A later phase adds the keys it
    owns here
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
    ConfirmPolicy,
    ExchangeEnv,
    HoldAwake,
    IsolationLevel,
    KeyClass,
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
) -> Key[str]:
    """A class H free-text key (identifiers and paths), bounded in length."""
    return Key(
        name=name,
        cls=KeyClass.H,
        annotation=Annotated[str, Field(strict=True, max_length=max_length)],
        type_name="str",
        default=with_default(default),
        source=source,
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


_GEMINI_OFF: Final = "Gemini is DISABLED in v1 (RD-Q-24, DEP-04); the adapter interface is kept"
_API_RESERVED: Final = "API-key adapters are reserved and not built in v1 (GL 2.5, D-05, UD-02)"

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

# sec.target.<name>: Credential Manager target NAMES, never values (SC 4). No concrete name is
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
_PROVIDER_ENABLE_CHECKS: Final = MappingProxyType(
    {
        ProviderId.CLAUDE_CLI: None,
        ProviderId.CODEX_CLI: None,
        ProviderId.OLLAMA: None,
        ProviderId.AGY_CLI: _never_true(_GEMINI_OFF),
        ProviderId.GEMINI_API: _never_true(_GEMINI_OFF),
        ProviderId.ANTHROPIC_API: _never_true(_API_RESERVED),
        ProviderId.OPENAI_API: _never_true(_API_RESERVED),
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
RUNTIME_POWER_HOLD_AWAKE: Final = enum_key(
    "runtime.power.hold_awake",
    HoldAwake,
    default=HoldAwake.AC_ALWAYS,
    source="DP-10, GL D-24; RD-Q-42 (default adopted)",
)
RUNTIME_POWER_LIVE_REQUIRES_AC: Final = bool_key(
    "runtime.power.live_requires_ac", default=True, source="DP section 6, GL D-24; RD-Q-42"
)
RUNTIME_HARNESS_IDENTITY: Final = text_key(
    "runtime.harness.identity",
    default="",
    source="DP section 6: L2 account name and SID (never the password), L3 distro, empty at L1",
)
RUNTIME_HARNESS_ROOT: Final = text_key(
    "runtime.harness.root",
    default="",
    source="DP section 6: L2 harness directory, L3 path inside the distro, empty at L1",
)
WSL_MEMORY_GIB_DEFAULT: Final = 6
RUNTIME_HARNESS_WSL_MEMORY_GIB: Final = int_key(
    "runtime.harness.wsl_memory_gib",
    default=WSL_MEMORY_GIB_DEFAULT,
    source="DP section 6 (L3 only; memory= of .wslconfig)",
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
    RUNTIME_POWER_HOLD_AWAKE,
    RUNTIME_POWER_LIVE_REQUIRES_AC,
    RUNTIME_HARNESS_IDENTITY,
    RUNTIME_HARNESS_ROOT,
    RUNTIME_HARNESS_WSL_MEMORY_GIB,
)

STEP_1B_FAMILIES: Final = (
    KeyFamily(
        prefix=TARGET_NAME_PREFIX,
        name_re=re.compile(r"^sec\.target\.[a-z][a-z0-9_]{1,40}$"),
        build=target_name_key,
    ),
)


REGISTERED_KEYS: Final[tuple[AnyKey, ...]] = (*STEP_1B_KEYS, *PHASE_2_KEYS)


def default_registry() -> Registry:
    """Build the registry of every registered key. Pure: a new, validated object on every call."""
    return Registry(REGISTERED_KEYS, families=STEP_1B_FAMILIES)
