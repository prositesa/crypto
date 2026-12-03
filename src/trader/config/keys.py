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
    the Linux port line). Phase 4 (AR-P-04, task R1, 2026-10-15) added ``PHASE_4_KEYS``: the
    user-owned hard limits ``risk.limits.*`` (class H, AI reach NEVER, HUMAN rows only), the method
    constants ``risk.inv.*`` (class C) and the paper, data, reconciliation and execution keys the
    risk engine reads, all with the proposed defaults of section 5 of the Phase 4 plan; it moved
    ``exec.intent.ttl_s`` and ``exec.risk.max_verdict_age_ms`` here from the deferred table with
    their documented defaults. Phase 5 E2 registers PHASE_5_ENTRY_KEYS and removes the three
    promoted entry policy defaults from deferred; MARKET capping remains a fixed invariant.
    Phase 5 E14 registers PHASE_5_TOOL_KEYS (the four ``exec.twap.*`` keys, C-26).
    Phase 5 E15 registers PHASE_5_PAPER_KEYS (the five original keyless model defaults).
    The early brain (brain plan task B0, 2026-10-15) added the
    ``provider.<id>.enabled`` keys of the five new provider ids, refused as true until their
    adapter task or the user's opt-in, and let ``agy_cli`` be enabled; the user's decision of
    2026-10-23 removed one of those ids, and its key, completely. Multi-venue task MV2 added
    ``MV_KEYS``: four class C ``map.*`` values (AI reach NEVER). Multi-venue task MV14 added
    ``AGGREGATE_LAYER_KEYS``: the one-bet rule ``risk.limits.agg.one_venue_per_underlying`` (a hard
    limit held outside the hashed limit set), ``exec.manual.lock_scope`` and the user's switch of
    each venue ``venue.<venue>.trading_enabled`` (the new GL 2.14 row ``venue.*``), all class H with
    AI reach NEVER. Kraken task KR1 (.cache/kr-design/PLAN.md; P4 AMENDMENT 10) added
    ``SETTLEMENT_KEYS``: the two settlement limits ``risk.limits.settlement.*`` and the Kraken
    taker-fee cap and fixed IP (class H, AI reach NEVER), and the settlement method constants
    ``risk.inv.settlement.*`` and four Kraken venue constants (class C, AI reach NEVER, their own
    GL 2.14 rows). A later phase adds the keys it
    owns here and nowhere else (GL 4.1 single-definition rule), and removes their rows from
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

import ipaddress
import re
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal

from pydantic import BeforeValidator, Field

from trader.config.bootstrap import HARNESS_ACCOUNT, HARNESS_HOME, check_directory
from trader.config.brain_keys import BRAIN_KEYS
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
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.market_models import StreamHost
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import (
    MANUAL_LOCK_SCOPE_KEY,
    ONE_VENUE_PER_UNDERLYING_KEY,
    DrawdownAction,
    LockScope,
    venue_fee_cap_key,
    venue_switch_key,
)
from trader_domain.settlement import (
    CLEAR_S_KEY,
    MAX_BASIS_HIGH,
    MAX_BASIS_KEY,
    MAX_BASIS_LOW,
    QUOTE_MAX_AGE_KEY,
    TWO_LEG_MAX_BASIS_KEY,
)
from trader_domain.venues import VenueId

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
PHASE_4_EXIT_NAMES: Final = ("invariants_green", "property_cases")
# AR-P-05, in the order of its exit cell. A name records ``passed`` true only when the measured
# value is the AR-P-05 target: `duplicate_orders` 0; `unprotected_after_recovery` 0;
# `live_writes_enabled` false, measured by the transport spy on the PRODUCTION wiring (and, after
# the safe-box switch-over, at the gate's egress spy): zero non-GET requests to any non-loopback
# origin (P5 plan E19); `required_sim_contracts` every SIM case of AR-DEMO-02 for this phase. A
# ``phase_gate`` row is (name, passed), so ``passed`` true for `live_writes_enabled` says the
# check "live writes are off" passed; it never says that live writes are on.
PHASE_5_AR_EXIT_NAMES: Final = (
    "duplicate_orders",
    "unprotected_after_recovery",
    "live_writes_enabled",
    "required_sim_contracts",
)
# The Phase 5 plan's own acceptance on top of AR-P-05 (.cache/p5-design/PLAN.md sections 9, 10,
# 15 and AMENDMENT 5). Registering them makes the gate stricter, never weaker.
PHASE_5_PLAN_EXIT_NAMES: Final = (
    # AMENDMENT 5, E19: zero categorical safe-box gate refusals in every campaign.
    "categorical_gate_refusals",
    # E2 P-file 1 under 3 s and E11 P-file 2 at or under 3 s at the dev profile; the examples are
    # never lowered to meet them.
    "p_file_limits",
    # The arm64 legs of E4, E5, E7-E9 and E16-E19 run on the router itself, never emulated
    # (readme-answers 2026-10-29, "Tests on the router itself").
    "router_arm64_green",
    # The container checks of E16-E19, C1-C4 re-run with core.sock and tool.sock (H3), and the
    # safe-box checks C-SB1..C-SB10.
    "container_checks_green",
    # Section 10 and AMENDMENT 5: the four adversaries, the mutation round and the read-only
    # final verifier V, each with AMENDMENT 5's safe-box write-path scope: H1 through
    # gate.write; H2 with CP-SBX, CP-PWR and write.status UNKNOWN across a boot-id change; H3
    # with the gate adversary and peer spoofing; H4 with sbox view differences and
    # GUARD_BACKSTOP; H5 with the gate mutations; V with the scan "no signer, no vault and no
    # listenKey in any core module; core sends no signed or non-GET request to an exchange
    # host".
    "hardening_h1_pass",
    "hardening_h2_pass",
    "hardening_h3_pass",
    "hardening_h4_pass",
    "hardening_h5_pass",
    "verifier_v_pass",
    # Section 15: the user-run acceptance checks after V (the approval itself is user_approval).
    "user_acceptance_checks",
)
PHASE_5_EXIT_NAMES: Final = (*PHASE_5_AR_EXIT_NAMES, *PHASE_5_PLAN_EXIT_NAMES)
# Effective Phase 6 report rows P6-01..11, in report order; Boolean results, not config defaults.
# P6-08 passes only after the ENTIRE native role/image/install/release evidence is accepted AND
# actual lockdown violations are zero. The raw count 0 is not a passed Boolean result.
# ARCHITECTURE AR-P-06/391 and RULES-PRECEDENCE void the old probe/soak gates. No auth_soak_days
# or early real-account gate: SIGNIN-AT-P7-P8-ACCEPTANCE defers accounts, not these mechanisms.
PHASE_6_EXIT_NAMES: Final = (
    "phase5_default_path_pass",  # P6-01
    "shared_203_206_prerequisites_pass",  # P6-02
    "schema_startup_binding_pass",  # P6-03
    "early_portal_security_reads_pass",  # P6-04
    "trade_market_streams_pass",  # P6-05
    "provider_mechanisms_pass",  # P6-06
    "version_cohort_schema_release_pass",  # P6-07
    "lockdown_violations",  # P6-08
    "selected_projects_reconciled",  # P6-09
    "final_train_integrated_acceptance_pass",  # P6-10
    "deployment_run_sync_pass",  # P6-11
)
# AR-P-07: names of required results only; registration records no passed phase_gate row.
PHASE_7_EXIT_NAMES: Final = (
    "claude_parser_scenarios_green",
    "runner_scenarios_green",
    "os_no_tools_secrets_green",
    "genuine_mutations_green",
    "approved_tree_install_green",
    "install_restart_activation_rollback_green",
    "official_portal_account_canary_status_green",
    "router_native_container_green",
    "b12_claude_read_only_cycle_green",
)
PHASE_17_EXIT_NAMES: Final = ("vp10_pass",)


# Phase 12 BT16: measured targets become bool result rows, never Settings defaults.
PHASE_12_EXIT_NAMES: Final = (
    "leakage_flags",
    "rerun_hash_equal",
    "shell_equivalence",
    "sim_parity",
    "survivorship_gap",
    "trials_without_ledger_row",
    "crash_suite_complete",
    "mutation_survivors",
)
# Phase 14 closing amendment: result names only, never measured results or defaults.
PHASE_14_EXIT_NAMES: Final = (
    "autopsy_coverage",
    "live_parameter_write_paths_outside_adapt_activator",
    "adapt_rows_to_class_h_or_c",
    "adapt_upward_without_gate",
)
PHASE_EXIT_NAMES: Final = MappingProxyType(
    {
        1: (*PHASE_1_EXIT_NAMES, *COMMON_EXIT_NAMES),
        4: (*PHASE_4_EXIT_NAMES, *COMMON_EXIT_NAMES),
        5: (*PHASE_5_EXIT_NAMES, *COMMON_EXIT_NAMES),
        6: (*PHASE_6_EXIT_NAMES, *COMMON_EXIT_NAMES),
        7: (*PHASE_7_EXIT_NAMES, *COMMON_EXIT_NAMES),
        12: (*PHASE_12_EXIT_NAMES, *COMMON_EXIT_NAMES),
        14: (*PHASE_14_EXIT_NAMES, *COMMON_EXIT_NAMES),
        17: (*PHASE_17_EXIT_NAMES, *COMMON_EXIT_NAMES),
    }
)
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
    cls: KeyClass = KeyClass.H,
) -> Key[int]:
    """A strict integer, positive by default (durations and counts); class H unless ``cls``."""
    return Key(
        name=name,
        cls=cls,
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
    gt: Decimal | None = None,
    le: Decimal | None = None,
    cls: KeyClass = KeyClass.H,
) -> Key[Decimal]:
    """A strict ``Decimal`` key for money, quantities and hard limits (code rule: never a float).

    The JSON form is a decimal STRING (GL 0.5). No Step 1b key is money; the mechanism exists so
    that the phase that owns the first money key (for example ``bench.*``) cannot use a float.
    Phase 4 (task R1) added the optional ``gt`` and ``le`` bounds: the hard limits are compared
    exactly in the clip chain, so they are decimals with a technical range (plan decision D-21).
    """
    return Key(
        name=name,
        cls=cls,
        annotation=Annotated[
            Decimal,
            BeforeValidator(_decimal_from_text),
            Field(strict=True, ge=ge, gt=gt, le=le, allow_inf_nan=False),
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
# user's opt-in (B15: Mistral stores a vendor-generated API key). Kimi, approved by the user on
# 2026-10-23 with its account risk accepted, waits only for its adapter (B14); then his switch.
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
# The B13 Grok adapter permits a HUMAN enable row; its default remains false. Account readiness
# is checked separately by the runner, not inferred from an enabled configuration row.
_PROVIDER_ENABLE_CHECKS: Final = MappingProxyType(
    {
        ProviderId.CLAUDE_CLI: None,
        ProviderId.CODEX_CLI: None,
        ProviderId.OLLAMA: None,
        ProviderId.AGY_CLI: None,
        ProviderId.GEMINI_API: _never_true(_API_RESERVED),
        ProviderId.ANTHROPIC_API: _never_true(_API_RESERVED),
        ProviderId.OPENAI_API: _never_true(_API_RESERVED),
        ProviderId.GROK_CLI: None,
        ProviderId.COPILOT_CLI: _never_true(_ADAPTER_IN_B13),
        ProviderId.KIMI_CLI: _never_true(_ADAPTER_IN_B14),
        ProviderId.VIBE_CLI: _never_true(_USER_DECISION_B15),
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
AI_AAL_RECOVER_HOLD_S: Final = int_key(
    "ai.aal.recover_hold_s",
    default=300,
    source="AI_AGENT.md AG-14, GL O-01: a brain counts only after it was READY this long",
)
AI_HEALTH_EVIDENCE_MAX_AGE_S: Final = int_key(
    "ai.health.evidence_max_age_s",
    default=90_000,
    source="readme-answers AI-HEALTH-PRODUCER-20261121: age limit of a brain's last good answer",
)

# --- notifications, UI, setup, triggers, exchange --------------------------------------------
NOTIFY_TOAST_ENABLED: Final = bool_key(
    "notify.toast.enabled", default=True, source="P17 FN12: local notices; e-mail setup is separate"
)
NOTIFY_TELEGRAM_ENABLED: Final = bool_key(
    "notify.telegram.enabled", default=False, source="20261021: required e-mail replaces Telegram"
)
NOTIFY_EMAIL_ENABLED: Final = bool_key(
    "notify.email.enabled",
    default=False,
    source=(
        "P17 FN0/FN12: e-mail off until safe-box setup; MONITOR-ALERT-EARLY heartbeat is separate"
    ),
)
NOTIFY_OFFPC_ACCEPTED: Final = bool_key(
    "notify.offpc.accepted",
    default=False,
    source="legacy flag; router e-mail/external heartbeat setup is separate; no GO LIVE consent",
)
type LocaleLiteral = Literal["ar", "en"]

UI_LOCALE: Final[Key[LocaleLiteral]] = Key(
    name="ui.locale",
    cls=KeyClass.H,
    annotation=LocaleLiteral,
    type_name="str",
    default=with_default("ar"),
    source="P17 PHASE-1-4-GAPS-20261126; PORTAL-DESIGN-CONTINUITY-20261108: Arabic RTL first",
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
# L8 promotes this existing runtime key; its explicit five-second heartbeat supersedes
# the older deferred DEPLOYMENT_DESKTOP ten-second proposal. No watchdog/restart key moves.
RUNTIME_HEARTBEAT_INTERVAL_S: Final = int_key(
    "runtime.heartbeat.interval_s",
    default=5,
    ge=1,
    source=".cache/linux-design/PLAN.md L8:407 (heartbeat every 5 s; existing key promoted)",
)
LINUX_SERVICE_KEYS: Final = (RUNTIME_HEARTBEAT_INTERVAL_S,)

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

# --- the risk engine (Phase 4, AR-P-04, task R1) --------------------------------------------------
# The hard limits are the user's (master prompt M§10, M§25, M§38; RULES-PRECEDENCE void row 1 and
# resolved item 2): ``risk.limits.*`` is class H with AI reach NEVER and no governance tool, and the
# loader accepts its rows from a HUMAN actor only (``trader.config.settings``, plan decision D-23).
# The user delegated the STARTING numbers to the assistant; they are the proposed defaults of
# section 5 of the Phase 4 plan (2026-10-15), every one labelled as below and valid for BACKTEST,
# SIMULATION and PAPER only: real money uses a limit set only after the user's M§77 LIVE TRADING
# CONFIRMATION binds its hash. The hard limits are decimals compared exactly in the clip chain (plan
# decision D-21); the ranges below are technical only (plan task R1): the user owns the values.
# The engine (L0, ``trader_domain``) holds no default of its own: it receives these values from the
# composition root. Cross-key rules are in ``trader.config.consistency``.
PROPOSED_LIMIT_LABEL: Final = (
    "proposed default, not financial advice, to be calibrated; SIMULATION and PAPER only "
    "(RULES-PRECEDENCE resolved 2)"
)
"""The source text that every Phase 4 key starts with (lower case: an upper-case PROPOSED would
mean a name that no document defines, ``test_documented_names.py``)."""
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
LEVERAGE_MAX: Final = 125
"""Phase 4 plan, task R1: leverage is an integer from 1 to 125, an exposure fraction lies in
(0, 125]."""
EXPOSURE_MAX: Final = Decimal(LEVERAGE_MAX)
KELLY_FRACTION_MAX: Final = Decimal("0.5")
"""Phase 4 plan, task R1: the Kelly fraction lies in (0, 0.5]; full Kelly is forbidden."""
LIQ_BUFFER_RATIO_FLOOR: Final = Decimal(1)
"""Phase 4 plan, task R1: the liquidation buffer ratio is greater than 1 (the liquidation price lies
beyond the stop)."""


def _labelled(reason: str) -> str:
    """The source of a Phase 4 key: the label, then why the number is what it is."""
    return f"{PROPOSED_LIMIT_LABEL}. {reason}"


def _share_key(name: str, *, default: str, reason: str, cls: KeyClass = KeyClass.H) -> Key[Decimal]:
    """A decimal in (0, 1]: a share of equity or of a market quantity, a probability, a factor."""
    return decimal_key(
        name, default=Decimal(default), source=_labelled(reason), gt=_ZERO, le=_ONE, cls=cls
    )


def _exposure_key(name: str, *, default: str, reason: str) -> Key[Decimal]:
    """A notional as a fraction of equity, in (0, 125]."""
    return decimal_key(
        name, default=Decimal(default), source=_labelled(reason), gt=_ZERO, le=EXPOSURE_MAX
    )


def _positive_decimal_key(
    name: str, *, default: str, reason: str, cls: KeyClass = KeyClass.H
) -> Key[Decimal]:
    """A decimal greater than zero (a multiple, an amount, a spread in basis points)."""
    return decimal_key(name, default=Decimal(default), source=_labelled(reason), gt=_ZERO, cls=cls)


def _positive_int_key(
    name: str, *, default: int, reason: str, cls: KeyClass = KeyClass.H
) -> Key[int]:
    """An integer of at least 1 (a count, seconds, milliseconds, bars, days)."""
    return int_key(name, default=default, source=_labelled(reason), cls=cls)


def _leverage_key(name: str, *, default: int, reason: str) -> Key[int]:
    """A leverage cap: an integer from 1 to 125."""
    return int_key(name, default=default, source=_labelled(reason), ge=1, le=LEVERAGE_MAX)


def _member_list_check(allowed: frozenset[str]) -> ValueCheck:
    """A list key: at least one entry, no duplicate, every entry one of ``allowed``."""

    def check(value: object) -> str | None:
        if not isinstance(value, tuple) or not value:
            return "the list must keep at least one entry"
        if len(set(value)) != len(value):
            return "duplicate entry"
        if not set(value) <= allowed:
            return "an entry is not one of the members this list may hold"
        return None

    return check


# The five families of ``ContractFamily`` (the user's four groups: COIN-M has a perpetual and a
# delivery member); UNKNOWN is never a family a limit can allow.
RISK_FAMILIES: Final[tuple[ContractFamily, ...]] = tuple(
    family for family in ContractFamily if family.is_known
)
RISK_MARGIN_TYPES: Final[tuple[MarginType, ...]] = (MarginType.ISOLATED, MarginType.CROSSED)


def family_limit_name(family: ContractFamily, limit: str) -> str:
    """``risk.limits.family.<family>.<limit>``, the family in lower case (``tradifi_perpetual``)."""
    return f"risk.limits.family.{family.value.lower()}.{limit}"


# Per trade (plan section 5).
RISK_MAX_RISK_PER_TRADE_FRACTION: Final = _share_key(
    "risk.limits.max_risk_per_trade_fraction",
    default="0.10",
    reason="P4 AMENDMENT 7: HUMAN ceiling; the per-venue working ladder starts at 0.5%",
)
RISK_INITIAL_RISK_FRACTION: Final = _share_key(
    "risk.limits.initial_risk_fraction",
    default="0.0025",
    reason=(
        "The bootstrap size until 50 closed trades show a positive 90% lower-bound edge (M44); "
        "the 10% drawdown is then 40R"
    ),
)
RISK_PROBE_RISK_FRACTION: Final = _share_key(
    "risk.limits.probe_risk_fraction",
    default="0.001",
    reason=(
        "The NO_EDGE size in SIMULATION and PAPER only, so learning continues (M52); LIVE uses 0"
    ),
)
RISK_KELLY_FRACTION: Final = decimal_key(
    "risk.limits.kelly_fraction",
    default=Decimal("0.25"),
    source=_labelled(
        "Quarter Kelly on the lower bound of the edge; at most 0.5 (full Kelly is forbidden): "
        "naive full Kelly exceeded twice the true Kelly in 14-39% of simulated samples"
    ),
    gt=_ZERO,
    le=KELLY_FRACTION_MAX,
)
RISK_VOL_MULTIPLIER_FLOOR: Final = _share_key(
    "risk.limits.vol_multiplier_floor",
    default="0.25",
    reason="Four times normal volatility cuts the risk to a quarter, never lower",
)

# Exposure.
RISK_MAX_POSITION_NOTIONAL_FRACTION: Final = _exposure_key(
    "risk.limits.max_position_notional_fraction",
    default="0.25",
    reason="The smaller of the two analysts' proposals",
)
RISK_MAX_UNDERLYING_NOTIONAL_FRACTION: Final = _exposure_key(
    "risk.limits.max_underlying_notional_fraction",
    default="0.25",
    reason="One underlying across the families is one position (M43)",
)
RISK_MAX_GROSS_EXPOSURE_FRACTION: Final = _exposure_key(
    "risk.limits.max_gross_exposure_fraction",
    default="1.5",
    reason="Both analysts",
)
RISK_MAX_NET_EXPOSURE_FRACTION: Final = _exposure_key(
    "risk.limits.max_net_exposure_fraction",
    default="1.0",
    reason="Directional exposure never above equity",
)
RISK_MAX_COIN_COLLATERAL_FRACTION: Final = decimal_key(
    "risk.limits.max_coin_collateral_fraction",
    default=Decimal("1.0"),
    source=_labelled(
        "Plan amendment 9: a separate allowance per coin for COIN-M collateral and same-sign "
        "additions on that underlying; hedges and other underlyings are exempt"
    ),
    gt=_ZERO,
    le=Decimal(10),
)
RISK_MAX_OPEN_RISK_FRACTION: Final = _share_key(
    "risk.limits.max_open_risk_fraction",
    default="0.015",
    reason="Below the 2% daily limit, so stops filling as planned cannot trip the latch",
)
RISK_MAX_CLUSTER_RISK_FRACTION: Final = _share_key(
    "risk.limits.max_cluster_risk_fraction",
    default="0.010",
    reason="LIVE crypto correlations 0.66-0.91; four equal longs have 1.18 effective bets",
)
RISK_MAX_SECTOR_RISK_FRACTION: Final = _share_key(
    "risk.limits.max_sector_risk_fraction",
    default="0.0075",
    reason="Half the open risk in one sector",
)
RISK_ALLOWED_FAMILIES: Final[Key[tuple[ContractFamily, ...]]] = Key(
    name="risk.limits.allowed_families",
    cls=KeyClass.H,
    annotation=Annotated[tuple[ContractFamily, ...], Field(strict=True, min_length=1)],
    type_name="list[enum:ContractFamily]",
    default=with_default(RISK_FAMILIES),
    source=_labelled(
        "All the families: the bot trades every pair of the four groups (user decisions of "
        "2026-10-10 and 2026-10-15); a non-empty subset, never UNKNOWN"
    ),
    check=_member_list_check(frozenset(RISK_FAMILIES)),
)
RISK_MAX_OPEN_POSITIONS: Final = _positive_int_key(
    "risk.limits.max_open_positions",
    default=10,
    reason="P4 AMENDMENT 7: ten open positions per venue",
)
RISK_MAX_PORTFOLIO_CVAR_FRACTION: Final = _share_key(
    "risk.limits.max_portfolio_cvar_fraction",
    default="0.04",
    reason="alpha 0.975, one day, filtered historical simulation over up to 499 days",
)
RISK_MAX_STRESS_LOSS_FRACTION: Final = _share_key(
    "risk.limits.max_stress_loss_fraction",
    default="0.12",
    reason=(
        "If every stop failed on a 2025-10-10-type day the book loses at most 12%: beyond the "
        "drawdown trip, far from ruin"
    ),
)
RISK_MAX_POSITION_STRESS_FRACTION: Final = _share_key(
    "risk.limits.max_position_stress_fraction",
    default="0.03",
    reason="One failed stop costs at most 6R at full size",
)
RISK_MAX_MARGIN_FRACTION: Final = _share_key(
    "risk.limits.max_margin_fraction",
    default="0.60",
    reason="At least 40% of equity stays free",
)

# The family caps.
_FAMILY_RISK: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: ("0.015", "Equals the open risk"),
        ContractFamily.QUARTERLY_DELIVERY: ("0.005", "BTC and ETH only; delivery mechanics"),
        ContractFamily.TRADIFI_PERPETUAL: (
            "0.0075",
            "48 h weekend NO_TRADING; LIVE worst one-day moves of 11.9-12.9%",
        ),
        ContractFamily.COIN_M_PERPETUAL: (
            "0.0075",
            "The inverse liquidation formula is UNVERIFIED; the coin collateral is itself long",
        ),
        ContractFamily.COIN_M_DELIVERY: ("0.005", "Inverse and delivery mechanics together"),
    }
)
_GLOBAL_CAP_REASON: Final = "P4 AMENDMENT 7: HUMAN ceiling; the engine chooses leverage per trade"
_FAMILY_LEVERAGE: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: (50, _GLOBAL_CAP_REASON),
        ContractFamily.QUARTERLY_DELIVERY: (50, _GLOBAL_CAP_REASON),
        ContractFamily.TRADIFI_PERPETUAL: (
            50,
            _GLOBAL_CAP_REASON,
        ),
        ContractFamily.COIN_M_PERPETUAL: (50, _GLOBAL_CAP_REASON),
        ContractFamily.COIN_M_DELIVERY: (50, _GLOBAL_CAP_REASON),
    }
)
# Plan amendment 1 (the bot trades every pair): no entry above the spread of the family group.
_FAMILY_SPREAD_BPS: Final = MappingProxyType(
    {
        ContractFamily.CRYPTO_PERPETUAL: "15",
        ContractFamily.QUARTERLY_DELIVERY: "25",
        ContractFamily.TRADIFI_PERPETUAL: "30",
        ContractFamily.COIN_M_PERPETUAL: "20",
        ContractFamily.COIN_M_DELIVERY: "20",
    }
)
FAMILY_MAX_RISK_KEYS: Final[tuple[Key[Decimal], ...]] = tuple(
    _share_key(
        family_limit_name(family, "max_risk_fraction"),
        default=_FAMILY_RISK[family][0],
        reason=_FAMILY_RISK[family][1],
    )
    for family in RISK_FAMILIES
)
FAMILY_MAX_LEVERAGE_KEYS: Final[tuple[Key[int], ...]] = tuple(
    _leverage_key(
        family_limit_name(family, "max_leverage"),
        default=_FAMILY_LEVERAGE[family][0],
        reason=_FAMILY_LEVERAGE[family][1],
    )
    for family in RISK_FAMILIES
)
FAMILY_MAX_SPREAD_KEYS: Final[tuple[Key[Decimal], ...]] = tuple(
    _positive_decimal_key(
        family_limit_name(family, "max_spread_bps"),
        default=_FAMILY_SPREAD_BPS[family],
        reason=(
            "Plan amendment 1: no entry above this best bid and ask spread (15 crypto "
            "perpetuals, 25 quarterly, 30 TradFi, 20 COIN-M)"
        ),
    )
    for family in RISK_FAMILIES
)

# Leverage and liquidation.
RISK_MAX_LEVERAGE: Final = _leverage_key(
    "risk.limits.max_leverage",
    default=50,
    reason=(
        "P4 AMENDMENT 7: HUMAN ceiling; choose the lowest leverage fitting the trade and "
        "the unchanged liquidation-distance protections"
    ),
)
RISK_MIN_LIQ_BUFFER_RATIO: Final = decimal_key(
    "risk.limits.min_liq_buffer_ratio",
    default=Decimal("3.0"),
    source=_labelled("Liquidation at least 3 stop distances away, slippage included"),
    gt=LIQ_BUFFER_RATIO_FLOOR,
)
RISK_MIN_LIQ_SIGMA_MULTIPLE: Final = _positive_decimal_key(
    "risk.limits.min_liq_sigma_multiple",
    default="4.0",
    reason="Liquidation at least 4 daily sigmas away (BTC about 7.2%)",
)
RISK_MIN_LIQ_DISTANCE_FRACTION: Final = _share_key(
    "risk.limits.min_liq_distance_fraction",
    default="0.08",
    reason="Liquidation at least 8% of the price away",
)
RISK_ALLOWED_MARGIN_TYPES: Final[Key[tuple[MarginType, ...]]] = Key(
    name="risk.limits.allowed_margin_types",
    cls=KeyClass.H,
    annotation=Annotated[tuple[MarginType, ...], Field(strict=True, min_length=1)],
    type_name="list[enum:MarginType]",
    default=with_default((MarginType.ISOLATED,)),
    source=_labelled(
        "A liquidated isolated position loses only its margin; CROSSED lets one wick drain the "
        "pool. The user may widen it (readme-answers 'Phase 4 plan and its defaults')"
    ),
    check=_member_list_check(frozenset(RISK_MARGIN_TYPES)),
)

# Loss limits and the kill switch.
RISK_DAILY_LOSS_FRACTION: Final = _share_key(
    "risk.limits.daily_loss_fraction",
    default="0.20",
    reason="RISK-LIMITS-USER-20261127: per-venue closed net results only; UTC-day latch",
)
RISK_MAX_DRAWDOWN_FRACTION: Final = _share_key(
    "risk.limits.max_drawdown_fraction",
    default="0.25",
    reason="RISK-LIMITS-USER-20261127: per-venue flow-adjusted high-water mark",
)
RISK_DRAWDOWN_BREACH_ACTION: Final = enum_key(
    "risk.limits.drawdown_breach_action",
    DrawdownAction,
    default=DrawdownAction.BLOCK_ONLY,
    source=_labelled(
        "RISK-LIMITS-USER-20261127: block new risk; retain open positions and their protection"
    ),
)
RISK_LOSS_VELOCITY_FRACTION: Final = _share_key(
    "risk.limits.loss_velocity_fraction",
    default="0.015",
    reason="Within risk.limits.loss_velocity_window_s; catches a cascade before the daily limit",
)
RISK_LOSS_VELOCITY_WINDOW_S: Final = _positive_int_key(
    "risk.limits.loss_velocity_window_s",
    default=3600,
    reason="The window of the loss velocity trip",
)
RISK_MAX_CONSECUTIVE_LOSSES: Final = _positive_int_key(
    "risk.limits.max_consecutive_losses",
    default=10,
    reason=(
        "A run of 10 or more in 100 trades has a chance of 0.04-0.10 at a 50-55% loss rate; 8 "
        "would trip falsely 31% of the time"
    ),
)
RISK_DATA_OUTAGE_TRIP_S: Final = _positive_int_key(
    "risk.limits.data_outage_trip_s",
    default=1800,
    reason="Global NO_TRADE or UNKNOWN market data this long with positions open trips",
)
RISK_DATA_OUTAGE_TRIP_EPISODES: Final = _positive_int_key(
    "risk.limits.data_outage_trip_episodes",
    default=6,
    reason="Data outage episodes per 24 h that trip",
)
RISK_AI_INVALID_TRIP_COUNT: Final = _positive_int_key(
    "risk.limits.ai_invalid_trip_count",
    default=5,
    reason="Technically invalid intents per hour that trip (limit rejections do not count)",
)
RISK_AI_MALFORMED_TRIP_COUNT: Final = _positive_int_key(
    "risk.limits.ai_malformed_trip_count",
    default=3,
    reason="Malformed AI responses in a row that trip",
)
RISK_ENGINE_FAULT_TRIP_COUNT: Final = _positive_int_key(
    "risk.limits.engine_fault_trip_count",
    default=20,
    reason="Calculation or verifier failures per 600 s that trip",
)

# Families and time.
RISK_MIN_TIME_TO_DELIVERY_S: Final = _positive_int_key(
    "risk.limits.min_time_to_delivery_s",
    default=172_800,
    reason=(
        "No entry within 48 h of delivery: the last 10 minutes are reduce-only and settlement is "
        "the 07:30-08:00 UTC index average"
    ),
)
RISK_TRADFI_CLOSED_SESSION_ENTRIES: Final = bool_key(
    "risk.limits.tradfi_closed_session_entries",
    default=False,
    source=_labelled(
        "No TradFi entry while the underlying market is closed or its session is unknown "
        "(readme-answers 'Phase 4 plan and its defaults')"
    ),
)
RISK_TRADFI_PRE_CLOSE_CUTOFF_S: Final = _positive_int_key(
    "risk.limits.tradfi_pre_close_cutoff_s",
    default=1800,
    reason="No TradFi entry within 30 minutes of the close (readme-answers, Phase 4 defaults)",
)
RISK_CONTROLLED_LIVE_CAPITAL_FRACTION: Final = _share_key(
    "risk.limits.controlled_live_capital_fraction",
    default="0.10",
    reason="Used only after the M77 confirmation: CONTROLLED LIVE sizes on at most 10% of equity",
)

# Liquidity (plan amendment 1: the bot trades every pair, so thin pairs and sudden pumps are in
# scope; an unknown input never passes for an entry).
RISK_MIN_QUOTE_VOLUME_24H: Final = _positive_decimal_key(
    "risk.limits.min_quote_volume_24h",
    default="5000000",
    reason=(
        "Plan amendment 1: no new entry below this 24 h quote volume (quote currency of the pair; "
        "COIN-M converted to USD)"
    ),
)
RISK_MAX_NOTIONAL_SHARE_OF_VOLUME_24H: Final = _share_key(
    "risk.limits.max_notional_share_of_volume_24h",
    default="0.001",
    reason="Plan amendment 1: a position's notional is at most 0.1% of the pair's 24 h volume",
)
RISK_MAX_NOTIONAL_SHARE_OF_DEPTH: Final = _share_key(
    "risk.limits.max_notional_share_of_depth",
    default="0.10",
    reason=(
        "Plan amendment 1: an entry's notional is at most 10% of the visible depth on its side "
        "within 0.5% of the mid price"
    ),
)
RISK_NEW_LISTING_COOLDOWN_HOURS: Final = _positive_int_key(
    "risk.limits.new_listing_cooldown_hours",
    default=72,
    reason="Plan amendment 1: no entry earlier after the exchange's onboard date",
)

RISK_LIMIT_KEYS: Final[tuple[AnyKey, ...]] = (
    RISK_MAX_RISK_PER_TRADE_FRACTION,
    RISK_INITIAL_RISK_FRACTION,
    RISK_PROBE_RISK_FRACTION,
    RISK_KELLY_FRACTION,
    RISK_VOL_MULTIPLIER_FLOOR,
    RISK_MAX_POSITION_NOTIONAL_FRACTION,
    RISK_MAX_UNDERLYING_NOTIONAL_FRACTION,
    RISK_MAX_GROSS_EXPOSURE_FRACTION,
    RISK_MAX_NET_EXPOSURE_FRACTION,
    RISK_MAX_COIN_COLLATERAL_FRACTION,
    RISK_MAX_OPEN_RISK_FRACTION,
    RISK_MAX_CLUSTER_RISK_FRACTION,
    RISK_MAX_SECTOR_RISK_FRACTION,
    RISK_ALLOWED_FAMILIES,
    RISK_MAX_OPEN_POSITIONS,
    RISK_MAX_PORTFOLIO_CVAR_FRACTION,
    RISK_MAX_STRESS_LOSS_FRACTION,
    RISK_MAX_POSITION_STRESS_FRACTION,
    RISK_MAX_MARGIN_FRACTION,
    *FAMILY_MAX_RISK_KEYS,
    *FAMILY_MAX_LEVERAGE_KEYS,
    *FAMILY_MAX_SPREAD_KEYS,
    RISK_MAX_LEVERAGE,
    RISK_MIN_LIQ_BUFFER_RATIO,
    RISK_MIN_LIQ_SIGMA_MULTIPLE,
    RISK_MIN_LIQ_DISTANCE_FRACTION,
    RISK_ALLOWED_MARGIN_TYPES,
    RISK_DAILY_LOSS_FRACTION,
    RISK_MAX_DRAWDOWN_FRACTION,
    RISK_DRAWDOWN_BREACH_ACTION,
    RISK_LOSS_VELOCITY_FRACTION,
    RISK_LOSS_VELOCITY_WINDOW_S,
    RISK_MAX_CONSECUTIVE_LOSSES,
    RISK_DATA_OUTAGE_TRIP_S,
    RISK_DATA_OUTAGE_TRIP_EPISODES,
    RISK_AI_INVALID_TRIP_COUNT,
    RISK_AI_MALFORMED_TRIP_COUNT,
    RISK_ENGINE_FAULT_TRIP_COUNT,
    RISK_MIN_TIME_TO_DELIVERY_S,
    RISK_TRADFI_CLOSED_SESSION_ENTRIES,
    RISK_TRADFI_PRE_CLOSE_CUTOFF_S,
    RISK_CONTROLLED_LIVE_CAPITAL_FRACTION,
    RISK_MIN_QUOTE_VOLUME_24H,
    RISK_MAX_NOTIONAL_SHARE_OF_VOLUME_24H,
    RISK_MAX_NOTIONAL_SHARE_OF_DEPTH,
    RISK_NEW_LISTING_COOLDOWN_HOURS,
)

# The method constants (plan section 5): class C (a code constant, changed only by a software
# release), AI reach READ (the ``risk.inv.`` row of GL 2.14). Numbers that are not whole are
# decimals here; the statistics turn them into floats once (plan decision D-21).
_C: Final = KeyClass.C
RISK_INV_STATS_TIMEFRAME: Final[Key[str]] = Key(
    name="risk.inv.stats_timeframe",
    cls=_C,
    annotation=Literal["1h"],
    type_name="str",
    default=with_default("1h"),
    source=_labelled("The statistics run on closed 1h bars (and 1d bars for the daily views)"),
)
RISK_INV_KEYS: Final[tuple[AnyKey, ...]] = (
    RISK_INV_STATS_TIMEFRAME,
    # Volatility.
    _positive_int_key(
        "risk.inv.vol_half_life_bars", default=24, reason="EWMA half-life in 1h bars", cls=_C
    ),
    _positive_int_key(
        "risk.inv.vol_reference_days",
        default=30,
        reason="The reference volatility is the median of the last 30 daily readings",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.min_1h_bars",
        default=720,
        reason="Fewer complete 1h bars give no sigma (STATS_UNAVAILABLE)",
        cls=_C,
    ),
    _share_key(
        "risk.inv.max_zero_range_share",
        default="0.20",
        reason="At most this share of zero-range bars among the last 168",
        cls=_C,
    ),
    _share_key(
        "risk.inv.sigma_floor.crypto",
        default="0.005",
        reason="The daily volatility floor of a crypto underlying",
        cls=_C,
    ),
    _share_key(
        "risk.inv.sigma_floor.tradfi",
        default="0.003",
        reason="The daily volatility floor of a TradFi underlying",
        cls=_C,
    ),
    # Correlation.
    _positive_int_key(
        "risk.inv.corr_1h_bars", default=720, reason="The 1h correlation window", cls=_C
    ),
    _positive_int_key(
        "risk.inv.corr_1h_min_bars",
        default=500,
        reason="The fewest 1h bars of a usable correlation",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.corr_1d_bars", default=180, reason="The 1d correlation window", cls=_C
    ),
    _positive_int_key(
        "risk.inv.corr_1d_min_bars",
        default=120,
        reason="The fewest 1d bars of a usable correlation",
        cls=_C,
    ),
    _share_key(
        "risk.inv.cluster_rho",
        default="0.60",
        reason="Two symbols are one cluster at this absolute correlation (LIVE AVAX-BTC 0.66)",
        cls=_C,
    ),
    # CVaR.
    _share_key("risk.inv.cvar_alpha", default="0.975", reason="The CVaR confidence level", cls=_C),
    _positive_int_key(
        "risk.inv.cvar_max_days",
        default=499,
        reason="The most aligned days of the scenario window",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.cvar_min_days",
        default=250,
        reason="Fewer aligned days add the no-diversification charge (plan decision D-18)",
        cls=_C,
    ),
    _share_key(
        "risk.inv.lambda_d",
        default="0.94",
        reason="The EWMA factor of the daily returns",
        cls=_C,
    ),
    _positive_decimal_key(
        "risk.inv.cvar_tail_multiplier",
        default="1.4",
        reason="The CVaR is at least this multiple of the normal CVaR",
        cls=_C,
    ),
    # Stress floors by underlying.
    _share_key(
        "risk.inv.stress_floor.crypto",
        default="0.30",
        reason="The adverse one-day move a crypto position is stressed with at least",
        cls=_C,
    ),
    _share_key(
        "risk.inv.stress_floor.equity",
        default="0.12",
        reason="The same for a TradFi equity (HK, KR and CN included)",
        cls=_C,
    ),
    _share_key(
        "risk.inv.stress_floor.commodity",
        default="0.10",
        reason="The same for a commodity",
        cls=_C,
    ),
    _share_key(
        "risk.inv.stress_floor.fx",
        default="0.10",
        reason="The same for FX (UNVERIFIED, no measurement)",
        cls=_C,
    ),
    _share_key(
        "risk.inv.stress_floor.premarket",
        default="0.30",
        reason="The same for a PREMARKET symbol",
        cls=_C,
    ),
    # Costs.
    _positive_decimal_key(
        "risk.inv.slippage_k",
        default="2.0",
        reason="The stop fill is moved by this multiple of the stop slippage to the loss side",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.funding_intervals",
        default=3,
        reason="Adverse funding intervals counted in the loss per unit",
        cls=_C,
    ),
    # Stop sanity.
    _positive_decimal_key(
        "risk.inv.stop_min_atr_multiple",
        default="1.5",
        reason="A stop nearer than this multiple of ATR14 is STOP_TOO_TIGHT",
        cls=_C,
    ),
    _positive_decimal_key(
        "risk.inv.stop_min_cost_multiple",
        default="4",
        reason="A stop nearer than this multiple of the round-trip cost is STOP_TOO_TIGHT",
        cls=_C,
    ),
    # Kelly.
    _positive_int_key(
        "risk.inv.kelly_n_min",
        default=50,
        reason="Closed trades before the Kelly cap replaces the bootstrap size",
        cls=_C,
    ),
    _share_key(
        "risk.inv.kelly_confidence",
        default="0.90",
        reason="The confidence of the lower bound of the edge",
        cls=_C,
    ),
    _share_key(
        "risk.inv.kelly_step_up_fraction",
        default="0.25",
        reason="The largest rise of the Kelly cap per step-up period",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.kelly_step_up_period_s",
        default=604_800,
        reason="The Kelly cap may rise once per week",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.kelly_recent_trades",
        default=100,
        reason="The recent window of the Kelly decay",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.martingale_window_s",
        default=86_400,
        reason="A re-entry after a loss on the same symbol within this window is clipped",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.verdict_max_age_ms",
        default=3000,
        reason="The oldest market data verdict an entry may rely on (plan decision D-16)",
        cls=_C,
    ),
    # Brakes (each only lowers the size).
    _share_key(
        "risk.inv.brake.drawdown_start",
        default="0.03",
        reason="The drawdown brake starts at this drawdown",
        cls=_C,
    ),
    _share_key(
        "risk.inv.brake.drawdown_floor",
        default="0.25",
        reason="The drawdown brake falls linearly to this factor at the limit",
        cls=_C,
    ),
    _share_key(
        "risk.inv.brake.day_multiplier",
        default="0.5",
        reason="The factor once the day has lost the trigger share of the daily limit",
        cls=_C,
    ),
    _share_key(
        "risk.inv.brake.day_trigger_share",
        default="0.5",
        reason="The share of the daily limit that starts the day brake",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.brake.streak_losses",
        default=5,
        reason="Consecutive losses that start the streak brake",
        cls=_C,
    ),
    _share_key(
        "risk.inv.brake.streak_multiplier",
        default="0.5",
        reason="The factor of the streak brake",
        cls=_C,
    ),
    _share_key(
        "risk.inv.brake.resume_multiplier",
        default="0.5",
        reason="The factor after a release of the latch or a resume",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.brake.resume_trades",
        default=5,
        reason="Closed trades the resume factor applies to",
        cls=_C,
    ),
    _share_key(
        "risk.inv.brake.session_multiplier",
        default="0.5",
        reason="The factor near a TradFi session transition",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.brake.session_window_s",
        default=3600,
        reason="The time around a TradFi session transition the session factor applies",
        cls=_C,
    ),
    # Trip windows.
    _positive_int_key(
        "risk.inv.trip.ai_window_s",
        default=3600,
        reason="The window of risk.limits.ai_invalid_trip_count",
        cls=_C,
    ),
    _positive_int_key(
        "risk.inv.trip.engine_window_s",
        default=600,
        reason="The window of risk.limits.engine_fault_trip_count",
        cls=_C,
    ),
)

# Other namespaces the engine reads (plan section 5): class H, AI reach NEVER (the rows paper.,
# data., recon. and exec. of GL 2.14).
PAPER_STARTING_EQUITY_USD: Final = _positive_decimal_key(
    "paper.starting_equity_usd",
    default="10000",
    reason="The equity of a new virtual account (readme-answers 'Phase 4 plan and its defaults')",
)
_FEE_REASON: Final = (
    "The example rate of the exchange FAQ; the real tier comes from commissionRate in Phase 5; no "
    "BNB discount is assumed"
)
PAPER_FEE_TAKER_RATE: Final = decimal_key(
    "paper.fee.taker_rate",
    default=Decimal("0.0005"),
    source=_labelled(_FEE_REASON),
    ge=_ZERO,
    le=_ONE,
)
PAPER_FEE_MAKER_RATE: Final = decimal_key(
    "paper.fee.maker_rate",
    default=Decimal("0.0002"),
    source=_labelled(_FEE_REASON),
    ge=_ZERO,
    le=_ONE,
)
DATA_MAX_AGE_DEPTH_SNAPSHOT_MS: Final = _positive_int_key(
    "data.max_age_ms.depth_snapshot",
    default=5000,
    reason=(
        "A depth sample an entry relies on when the book is not judged is at most this old, not "
        "older than a verdict's life (plan decision D-16)"
    ),
)
DATA_MAX_AGE_INSTRUMENT_SPEC_MS: Final = _positive_int_key(
    "data.max_age_ms.instrument_spec",
    default=3_600_000,
    reason="An instrument's filters are at most this old for an entry",
)
RECON_ACCOUNT_MAX_AGE_MS: Final = _positive_int_key(
    "recon.account_max_age_ms",
    default=10_000,
    reason="An account state older than this gives CALC_FAILURE for an entry",
)
EXEC_RISK_MAX_VERDICT_AGE_MS: Final = _positive_int_key(
    "exec.risk.max_verdict_age_ms",
    default=30_000,
    reason=(
        "User decision APPROVAL-VALIDITY-30S-20261122 (supersedes APPROVAL-VALIDITY-15S): a "
        "risk verdict (an approval) is valid this long, 30 s (it moved from the deferred table "
        "at 5000 ms, EX section 13, EX-03); every other freshness bound, the slippage cap and "
        "the current-state checks at commit, TX1 and TX2 are unchanged"
    ),
)
EXEC_INTENT_TTL_S: Final = _positive_int_key(
    "exec.intent.ttl_s",
    default=60,
    reason=(
        "Moved unchanged from the deferred table: EX section 13, GL 2.11; an older intent is "
        "STALE_INTENT"
    ),
)

RISK_GUARD_FACTS_MAX_AGE_MS: Final = _positive_int_key(
    "risk.guard.facts_max_age_ms",
    default=10_000,
    reason=(
        "User decision GUARD-AGE-10S-20261121: the oldest guard snapshot an entry may cite, "
        "10 s (plan amendment 8 set 3000 ms); every hard limit, every other freshness bound, "
        "the slippage cap and the current-state checks at commit, TX1 and TX2 are unchanged"
    ),
)
RISK_GUARD_FENCE_MARGIN: Final[Key[Decimal]] = Key(
    name="risk.guard.fence_margin",
    cls=KeyClass.H,
    annotation=Annotated[
        Decimal,
        BeforeValidator(_decimal_from_text),
        Field(strict=True, ge=_ZERO, lt=_ONE, allow_inf_nan=False),
    ],
    type_name="decimal",
    default=with_default(Decimal("0.02")),
    source=_labelled("Plan amendment 8: the discount applied to every guard headroom figure"),
)
RISK_GUARD_AUTHORITY_MARGIN_MS: Final = int_key(
    "risk.guard.authority_margin_ms",
    default=2000,
    source=_labelled("Plan amendment 8: stop relying on an authority this long before expiry"),
    ge=0,
)
RISK_GUARD_KEYS: Final[tuple[AnyKey, ...]] = (
    RISK_GUARD_FACTS_MAX_AGE_MS,
    RISK_GUARD_FENCE_MARGIN,
    RISK_GUARD_AUTHORITY_MARGIN_MS,
)

PHASE_4_KEYS: Final[tuple[AnyKey, ...]] = (
    *RISK_LIMIT_KEYS,
    *RISK_INV_KEYS,
    *RISK_GUARD_KEYS,
    PAPER_STARTING_EQUITY_USD,
    PAPER_FEE_TAKER_RATE,
    PAPER_FEE_MAKER_RATE,
    DATA_MAX_AGE_DEPTH_SNAPSHOT_MS,
    DATA_MAX_AGE_INSTRUMENT_SPEC_MS,
    RECON_ACCOUNT_MAX_AGE_MS,
    EXEC_RISK_MAX_VERDICT_AGE_MS,
    EXEC_INTENT_TTL_S,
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
    AI_AAL_RECOVER_HOLD_S,
    AI_HEALTH_EVIDENCE_MAX_AGE_S,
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


# --- the multi-venue coin map (.cache/mv-design/PLAN.md, task MV2) --------------------------------
# Class C, AI reach NEVER (the plan's section 5.1, law 3; GL 2.14 row ``map.*``): the four numbers
# of ``trader_domain.coin_map.CoinMapPolicy``, which the composition root builds from them. The
# ranges are technical only (the deviation is at most 0.5, beyond which the power-of-ten search of
# the alias check is no longer complete; a confirmation needs two reads and a gap of a second).
_MAP_LABEL: Final = (
    "proposed default, not financial advice, to be calibrated (multi-venue task MV2)"
)
MAP_PRICE_DEV_MAX: Final = Decimal("0.5")
MAP_CONFIRM_READS_MAX: Final = 100
MAP_CONFIRM_GAP_S_MAX: Final = 86_400
MAP_MAX_PRICE_DEV: Final = decimal_key(
    "map.max_price_dev",
    default=Decimal("0.02"),
    source=(
        f"{_MAP_LABEL}. Two venues' prices per coin agree within this share before a name match "
        "or a multiplier counts; the alias check's distance to a power of ten"
    ),
    gt=_ZERO,
    le=MAP_PRICE_DEV_MAX,
    cls=KeyClass.C,
)
MAP_CONFIRM_READS: Final = int_key(
    "map.confirm_reads",
    default=2,
    source=f"{_MAP_LABEL}. Agreeing price reads a cross-venue match needs",
    ge=2,
    le=MAP_CONFIRM_READS_MAX,
    cls=KeyClass.C,
)
MAP_CONFIRM_GAP_S: Final = int_key(
    "map.confirm_gap_s",
    default=60,
    source=f"{_MAP_LABEL}. The first and the last agreeing read are at least this far apart",
    le=MAP_CONFIRM_GAP_S_MAX,
    cls=KeyClass.C,
)
MAP_ALIAS_RHO: Final = decimal_key(
    "map.alias_rho",
    default=Decimal("0.95"),
    source=(
        f"{_MAP_LABEL}. A coin listed off Binance whose 1-minute returns over 1440 bars correlate "
        "this much with a Binance coin's, at a price near a power of ten of it, is an alias suspect"
    ),
    gt=_ZERO,
    le=_ONE,
    cls=KeyClass.C,
)
MV_KEYS: Final[tuple[AnyKey, ...]] = (
    MAP_MAX_PRICE_DEV,
    MAP_CONFIRM_READS,
    MAP_CONFIRM_GAP_S,
    MAP_ALIAS_RHO,
)


# --- the aggregate layer across venues (.cache/mv-design/PLAN.md, task MV14) ---------------------
# The values of ``trader_domain.risk_aggregate.AggregatePolicy``, which reads each by its exact
# name; the names and their tighter directions are defined in ``trader_domain.risk_limits``
# (``AGGREGATE_KEYS``, ``AGGREGATE_DIRECTIONS``). The one-bet rule is the user's hard limit (GL 2.14
# row ``risk.limits.*``: HUMAN rows only) held OUTSIDE the hashed limit set, so the limit set's hash
# and the Phase 4 goldens stay as they were. The escalation and contagion keys of the task are not
# registered: P4 AMENDMENT 7 removed those rules (each exchange stops alone).
_AGG_LABEL: Final = (
    "proposed default, not financial advice, to be calibrated (multi-venue task MV14)"
)
RISK_AGG_ONE_VENUE_PER_UNDERLYING: Final = bool_key(
    ONE_VENUE_PER_UNDERLYING_KEY,
    default=True,
    source=(
        f"{_AGG_LABEL}. One bet per coin across the venues (plan conflict C8, question Q10): a "
        "position, entry or reservation of a coin on one venue refuses an entry on that coin on "
        "any other venue, whatever its side; true is tighter"
    ),
)
EXEC_MANUAL_LOCK_SCOPE: Final = enum_key(
    MANUAL_LOCK_SCOPE_KEY,
    LockScope,
    default=LockScope.UNDERLYING,
    source=(
        f"{_AGG_LABEL}. What a manual trade of the user locks for the bot (question Q11): "
        "UNDERLYING, the tighter, locks its coin on every venue; SYMBOL its instrument only"
    ),
)
VENUE_SWITCH_KEYS: Final[tuple[Key[bool], ...]] = tuple(
    bool_key(
        venue_switch_key(venue),
        default=True,
        source=(
            f"{_AGG_LABEL}. The user's switch of the venue {venue.value} (the portal's TRADING "
            "switch, plan section 4.4): OFF stops new entries on that venue only, its positions "
            "stay protected and managed; a venue that is not connected and active never trades "
            "whatever the switch; false is tighter"
        ),
    )
    for venue in VenueId
)
"""One switch per ``VenueId`` member, in member order (a venue appended to ``VenueId`` gets its
switch here and its direction row in ``risk_limits.AGGREGATE_DIRECTIONS``)."""
AGGREGATE_LAYER_KEYS: Final[tuple[AnyKey, ...]] = (
    RISK_AGG_ONE_VENUE_PER_UNDERLYING,
    EXEC_MANUAL_LOCK_SCOPE,
    *VENUE_SWITCH_KEYS,
)

VENUE_KRAKEN_WS_PING_S: Final = int_key(
    "venue.kraken.ws_ping_s",
    default=30,
    ge=1,
    le=50,
    cls=KeyClass.C,
    source=(
        "Kraken plan KR4: seconds between the WebSocket protocol Ping frames of a Kraken "
        "Derivatives stream connection (StreamSettings.protocol_ping_s); 1 to 50 seconds leaves "
        "a 10-second margin before Kraken's 60-second disconnect limit"
    ),
)


# --- the settlement and Kraken keys (.cache/kr-design/PLAN.md, task KR1; P4 AMENDMENT 10) -------
# ``trader_domain.settlement.SettlementLimits`` reads the four settlement keys by their exact names;
# their tighter directions, and the fee cap's, are ``risk_limits.SETTLEMENT_DIRECTIONS``. The two
# settlement limits are the user's hard limits (GL 2.14 row ``risk.limits.*``: HUMAN rows only),
# held outside the hashed limit set, whose hash is unchanged. The method constants and the four
# Kraken venue constants are class C with AI reach NEVER (the plan's law 5: no AI path and no
# learning layer reads or writes a settlement threshold or a venue setting), so they have their
# own GL 2.14 rows. The fee cap and the fixed IP are class H under ``venue.*``. The loader holds the
# fee cap at or below the safe box's fee ceiling and the basis limit at or below its basis ceiling
# (``trader.config.consistency.ceiling_issues``).
_KR_LABEL: Final = "proposed default, not financial advice, to be calibrated (Kraken plan task KR1)"
_C_KR: Final = KeyClass.C
COLLAR_MARGIN_MAX: Final = Decimal("0.2")
"""The emergency close limits at mark +- (0.20 - collar margin): the margin lies in (0, 0.2)."""
TRAILING_MAX_CAP: Final = 50
"""Kraken allows at most 50 active trailing stops per account (DOC trailing-stop-orders)."""
FEE_CAP_MAX_BPS: Final = Decimal(10_000)
"""A taker fee in basis points lies in (0, 10000]: the technical range only."""


def _ipv4(value: object) -> str | None:
    """A dotted-quad IPv4 address in its canonical spelling."""
    try:
        address = ipaddress.IPv4Address(value) if isinstance(value, str) else None
    except ValueError:
        address = None
    if address is None or str(address) != value:
        return "an IPv4 address in dotted-quad form"
    return None


RISK_SETTLEMENT_MAX_BASIS: Final = decimal_key(
    MAX_BASIS_KEY,
    default=Decimal("0.02"),
    source=(
        f"{_KR_LABEL}. The USD/USDT basis at which the state is EXTREME (no new entry on the "
        "USD-settled venue, plan 4.4) and the worst case of a stale quote; at most the safe box's "
        "basis ceiling; smaller is tighter"
    ),
    ge=MAX_BASIS_LOW,
    le=MAX_BASIS_HIGH,
)
RISK_SETTLEMENT_TWO_LEG_MAX_BASIS: Final = decimal_key(
    TWO_LEG_MAX_BASIS_KEY,
    default=Decimal("0.01"),
    source=(
        f"{_KR_LABEL}. The basis at which a new two-leg plan mixing USD and USDT legs is refused "
        "(TWO_LEG_BLOCKED); at most risk.limits.settlement.max_usdt_usd_basis; smaller is tighter"
    ),
    gt=_ZERO,
    le=MAX_BASIS_HIGH,
)
RISK_INV_SETTLEMENT_QUOTE_MAX_AGE_MS: Final = int_key(
    QUOTE_MAX_AGE_KEY,
    default=120_000,
    source=f"{_KR_LABEL}. A USDT price in USD older than this is stale (UNKNOWN)",
    cls=_C_KR,
)
RISK_INV_SETTLEMENT_CLEAR_S: Final = int_key(
    CLEAR_S_KEY,
    default=3600,
    source=(
        f"{_KR_LABEL}. How long the basis stays below half a held level before the level clears, "
        "one level at a time"
    ),
    cls=_C_KR,
)
VENUE_KRAKEN_FEE_MAX_TAKER_BPS: Final = decimal_key(
    venue_fee_cap_key(VenueId.KRAKEN),
    default=Decimal(10),
    source=(
        f"{_KR_LABEL}. A measured Kraken taker fee above this, in basis points, blocks Kraken "
        "(KC26); at most the safe box's fee ceiling f_v(KRAKEN) x 10000; smaller is tighter"
    ),
    gt=_ZERO,
    le=FEE_CAP_MAX_BPS,
)
VENUE_KRAKEN_FUNDING_RESERVE_H: Final = int_key(
    "venue.kraken.funding_reserve_h",
    default=24,
    source=(
        f"{_KR_LABEL}. Hours of adverse hourly funding kept back from the available balance for "
        "each open Kraken position (R9: isolated funding is paid from the general wallet)"
    ),
    cls=_C_KR,
)
VENUE_KRAKEN_FUNDING_RISK_H: Final = int_key(
    "venue.kraken.funding_risk_h",
    default=24,
    source=(
        f"{_KR_LABEL}. The hours of adverse funding in the loss per unit on the CONTINUOUS_HOURLY "
        "row (the wall-clock horizon of 3 x 8 h; risk.inv.funding_intervals is for DISCRETE rows)"
    ),
    cls=_C_KR,
)
VENUE_KRAKEN_COLLAR_MARGIN: Final[Key[Decimal]] = Key(
    name="venue.kraken.collar_margin",
    cls=_C_KR,
    annotation=Annotated[
        Decimal,
        BeforeValidator(_decimal_from_text),
        Field(strict=True, gt=_ZERO, lt=COLLAR_MARGIN_MAX, allow_inf_nan=False),
    ],
    type_name="decimal",
    default=with_default(Decimal("0.02")),
    source=(
        f"{_KR_LABEL}. The distance the emergency close keeps inside Kraken's 20 percent price "
        "collar (its limit at mark +- 0.20 minus this)"
    ),
)
VENUE_KRAKEN_TRAILING_MAX: Final = int_key(
    "venue.kraken.trailing_max",
    default=30,
    source=f"{_KR_LABEL}. The most trailing stops the bot keeps on Kraken (Kraken allows 50)",
    le=TRAILING_MAX_CAP,
    cls=_C_KR,
)
VENUE_FIXED_IP: Final = text_key(
    "venue.fixed_ip",
    default="84.8.101.215",
    source=(
        f"{_KR_LABEL}. The fixed IP the Kraken key is bound to alone (readme-answers :160), "
        "consumed by the key verdict judge_kraken; the safe box holds its own copy"
    ),
    max_length=15,
    check=_ipv4,
)
SETTLEMENT_KEYS: Final[tuple[AnyKey, ...]] = (
    RISK_SETTLEMENT_MAX_BASIS,
    RISK_SETTLEMENT_TWO_LEG_MAX_BASIS,
    RISK_INV_SETTLEMENT_QUOTE_MAX_AGE_MS,
    RISK_INV_SETTLEMENT_CLEAR_S,
    VENUE_KRAKEN_FEE_MAX_TAKER_BPS,
    VENUE_KRAKEN_FUNDING_RESERVE_H,
    VENUE_KRAKEN_FUNDING_RISK_H,
    VENUE_KRAKEN_COLLAR_MARGIN,
    VENUE_KRAKEN_TRAILING_MAX,
    VENUE_FIXED_IP,
)
"""The keys of the Kraken task KR1, in the order of the plan."""

# --- Phase 5 execution entry planning (E2; EX-32/34, RD-Q-33) -------------------------------
# MARKET entry capping is a fixed plan invariant (P5 amendment 6); it has no config switch.
EXEC_ENTRY_RESTING_ALLOWED: Final = bool_key(
    "exec.entry.resting_allowed",
    default=True,
    source="EXECUTION EX-34, RD-Q-33; P5 E2: resting entries allowed in every book",
)
EXEC_ENTRY_GTD_S: Final = int_key(
    "exec.entry.gtd_s",
    default=900,
    ge=601,
    source="EXECUTION EX-34; P5 E2: goodTillDate must exceed now plus 600 seconds",
)
EXEC_ENTRY_GTX_TTL_S: Final = int_key(
    "exec.entry.gtx_ttl_s",
    default=900,
    source="P5 E2, C-12/C-13: GTX stays GTX; guard cancels by id after this positive TTL",
)
EXEC_ENTRY_REMAINDER_POLICY: Final[Key[str]] = Key(
    name="exec.entry.remainder_policy",
    cls=KeyClass.H,
    annotation=Literal["CANCEL_AFTER_FIRST_FILL", "KEEP_UNTIL_EXPIRY"],
    type_name="str",
    default=with_default("CANCEL_AFTER_FIRST_FILL"),
    source="EXECUTION EX-32; P5 E2: KEEP_UNTIL_EXPIRY requires WHOLE_POSITION stop cover",
)
PHASE_5_ENTRY_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_ENTRY_RESTING_ALLOWED,
    EXEC_ENTRY_GTD_S,
    EXEC_ENTRY_GTX_TTL_S,
    EXEC_ENTRY_REMAINDER_POLICY,
)
"""The entry policy keys registered by E2; no duplicate defaults remain deferred."""

# E11 promotes the existing EX-03 wait; native publication may finish after a caller timeout.
EXEC_REPORT_WAIT_MS: Final = int_key(
    "exec.report_wait_ms",
    default=8000,
    source=(
        "EXECUTION EX-03; P5 E11: report caller wait below shim deadline, not transaction rollback"
    ),
)
PHASE_5_REPORT_KEYS: Final[tuple[AnyKey, ...]] = (EXEC_REPORT_WAIT_MS,)

EXEC_INTAKE_AI_MAX_PER_MIN: Final = int_key(
    "exec.intake.ai_max_per_min",
    default=10,
    source="P5 E18: per-service AI intent intake per minute; HUMAN-owned, AI NEVER",
)
PHASE_5_INTAKE_KEYS: Final[tuple[AnyKey, ...]] = (EXEC_INTAKE_AI_MAX_PER_MIN,)


# E11/N3-N4: registration alone never authorizes a retry or dispatch.
_E11: Final = "P5 E11: proposed default, to be calibrated by evidence"
EXEC_INTENT_MAX_REVISIONS: Final = int_key(
    "exec.intent.max_revisions", default=3, ge=0, source=f"GL 2.11; {_E11}"
)
EXEC_SETTLE_WINDOW_MS: Final = int_key(
    "exec.settle_window_ms", default=5000, source=f"EXECUTION section 13 BX-CFG-04; {_E11}"
)
EXEC_INDETERMINATE_RECHECK_MS: Final = int_key(
    "exec.indeterminate.recheck_ms", default=1000, source=f"EXECUTION EX-44; {_E11}"
)
EXEC_INDETERMINATE_MAX_WAIT_S: Final = int_key(
    "exec.indeterminate.max_wait_s", default=60, source=f"EXECUTION EX-44; {_E11}"
)
EXEC_RETRY_ENTRY_ATTEMPTS: Final = int_key(
    "exec.retry.entry_attempts",
    default=0,
    ge=0,
    le=0,
    source="P5 E11/N3: entries never retry automatically; a new entry is a new decision",
)
EXEC_RETRY_REDUCE_ONLY_ATTEMPTS: Final = int_key(
    "exec.retry.reduce_only_attempts",
    default=3,
    ge=0,
    le=99,  # AMEND4 physical client-id attempt is exactly two decimal digits.
    source=f"EXECUTION EX-42; {_E11}",
)
EXEC_RETRY_BACKOFF_MS: Final[Key[tuple[int, ...]]] = Key(
    name="exec.retry.backoff_ms",
    cls=KeyClass.H,
    annotation=Annotated[
        tuple[Annotated[int, Field(strict=True, ge=1, le=MAX_SAFE_INT)], ...], Field(strict=True)
    ],
    type_name="list[int]",
    default=with_default((200, 400, 800)),
    source=f"EXECUTION EX-42; {_E11}",
)
EXEC_FAULT_UNKNOWN_TRIP_COUNT: Final = int_key(
    "exec.fault.unknown_trip_count", default=3, source=f"{_E11}; section 8.2(f)"
)
EXEC_FAULT_UNKNOWN_TRIP_WINDOW_S: Final = int_key(
    "exec.fault.unknown_trip_window_s", default=3600, source=f"{_E11}; section 8.2(f)"
)
EXEC_MANUAL_SYMBOL_LOCK: Final = bool_key(
    "exec.manual.symbol_lock", default=True, source="P5 E11: HUMAN rows only, AI reach NEVER"
)
PHASE_5_CONTROL_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_INTENT_MAX_REVISIONS,
    EXEC_SETTLE_WINDOW_MS,
    EXEC_INDETERMINATE_RECHECK_MS,
    EXEC_INDETERMINATE_MAX_WAIT_S,
    EXEC_RETRY_ENTRY_ATTEMPTS,
    EXEC_RETRY_REDUCE_ONLY_ATTEMPTS,
    EXEC_RETRY_BACKOFF_MS,
    EXEC_FAULT_UNKNOWN_TRIP_COUNT,
    EXEC_FAULT_UNKNOWN_TRIP_WINDOW_S,
    EXEC_MANUAL_SYMBOL_LOCK,
)


EXEC_GATE_READ_TIMEOUT_MS: Final = int_key(
    "exec.gate.read_timeout_ms",
    default=6000,
    source="P5 AMENDMENT 5 section 6: proposed default, to be calibrated by evidence",
)
EXEC_GATE_WRITE_TIMEOUT_MS: Final = int_key(
    "exec.gate.write_timeout_ms",
    default=6000,
    source="P5 AMENDMENT 5 section 6: proposed default, to be calibrated by evidence",
)
PHASE_5_GATE_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_GATE_READ_TIMEOUT_MS,
    EXEC_GATE_WRITE_TIMEOUT_MS,
)

EXEC_RECV_WINDOW_WRITE_MS: Final = int_key(
    "exec.recv_window_write_ms",
    default=3000,
    source="P5 C-04/E3 section 13: write acceptance window, no longer than exec.recv_window_ms",
)
EXEC_ACCEPTANCE_MARGIN_MS: Final = int_key(
    "exec.acceptance_margin_ms",
    default=1000,
    ge=0,
    source="P5 E3 section 6/13: proposed acceptance margin, to be calibrated by evidence",
)
PHASE_5_EXECUTION_TIMING_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_RECV_WINDOW_WRITE_MS,
    EXEC_ACCEPTANCE_MARGIN_MS,
)


# E5 promotes existing EX-15/16/18 defaults; values remain H, AI reach NEVER.
PHASE_5_JOURNAL_KEYS: Final[tuple[AnyKey, ...]] = (
    int_key(
        "exec.journal.db_timeout_ms",
        default=500,
        source="EXECUTION EX-16; P5 E5: caller wait, not SQLite busy timeout",
    ),
    int_key(
        "exec.journal.db_retry_s",
        default=30,
        source="EXECUTION EX-16; P5 E5: sticky degraded safety routing",
    ),
    int_key(
        "exec.ejournal.prealloc_mb",
        default=16,
        source="EXECUTION EX-15; P5 E5: actual preallocated bytes",
    ),
    int_key(
        "exec.ejournal.spare_files", default=1, ge=0, source="EXECUTION EX-15; P5 E5: spare files"
    ),
    int_key(
        "exec.ejournal.retain_days", default=90, source="EXECUTION EX-18; P5 E5: archive retention"
    ),
)

# --- Phase 5 E12 protection, Guard and closes (class H, AI reach NEVER) ------------------------
_E12: Final = "P5 E12"
EXEC_STOP_LOOSEN_POLICY: Final[Key[str]] = Key(
    name="exec.stop.loosen_policy",
    cls=KeyClass.H,
    annotation=Literal["REFUSE", "RISK_ENGINE_DECIDES"],
    type_name="str",
    default=with_default("REFUSE"),
    source=f"EXECUTION EX-50; {_E12}: a looser stop is refused or needs the full Risk chain",
)
EXEC_TP_KIND: Final[Key[str]] = Key(
    name="exec.tp.kind",
    cls=KeyClass.H,
    annotation=Literal["REDUCE_ONLY_LIMIT", "TAKE_PROFIT_MARKET"],
    type_name="str",
    default=with_default("REDUCE_ONLY_LIMIT"),
    source=f"EXECUTION 5.1; {_E12}: reduce-only LIMIT GTC or a TAKE_PROFIT_MARKET algo",
)
EXEC_CLOSE_METHOD_DEFAULT: Final[Key[str]] = Key(
    name="exec.close.method_default",
    cls=KeyClass.H,
    annotation=Literal["MARKET", "LIMIT"],
    type_name="str",
    default=with_default("MARKET"),
    source=f"EXECUTION 13; {_E12}: a normal close; every safety close is a reduce-only MARKET",
)
EXEC_CLOSE_LIMIT_TTL_S: Final = int_key(
    "exec.close.limit_ttl_s",
    default=30,
    source=f"EXECUTION 13; {_E12}: a normal LIMIT close falls back to MARKET after this TTL",
)
PROTECT_VERIFY_DEADLINE_MS: Final = int_key(
    "protect.verify_deadline_ms",
    default=35_000,
    source=f"EXECUTION 9.2, C-02; {_E12}: verified within this of the first fill, else closed",
)
PROTECT_WORKING_TYPE: Final[Key[str]] = Key(
    name="protect.working_type",
    cls=KeyClass.H,
    annotation=Literal["MARK_PRICE"],
    type_name="str",
    default=with_default("MARK_PRICE"),
    source=f"si-design E12; {_E12}: a frozen mirror of the safe-box pin, not a HUMAN setting",
)
PROTECT_PRICE_PROTECT: Final = bool_key(
    "protect.price_protect",
    default=False,
    source=f"si-design E12; {_E12}: a frozen mirror of the safe-box pin, not a HUMAN setting",
    check=_never_true("a frozen mirror of the safe-box pin: changing it is a safe-box change"),
)
PROTECT_TRIGGER_STALL_MS: Final = int_key(
    "protect.trigger_stall_ms",
    default=3000,
    source=f"EXECUTION 9.4; {_E12}: a TRIGGERING stall this long escalates to the close",
)
PROTECT_BACKSTOP_ENABLED: Final = bool_key(
    "protect.backstop.enabled",
    default=True,
    source=f"EXECUTION 9.4; {_E12}: the local backstop supplements the exchange-side stop",
)
PROTECT_BACKSTOP_BREACH_HOLD_S: Final = int_key(
    "protect.backstop.breach_hold_s",
    default=5,
    source=f"EXECUTION 9.4; {_E12}: the mark beyond the trigger this long with no progress",
)
PROTECT_REPLACE_MAX_GAP_MS: Final = int_key(
    "protect.replace.max_gap_ms",
    default=2000,
    source=f"EXECUTION 9.4; {_E12}: the verification window of a protection move",
)
PROTECT_LIQ_REDUCE_FRACTION: Final = decimal_key(
    "protect.liq.reduce_fraction",
    default=Decimal("0.5"),
    gt=Decimal(0),
    le=Decimal(1),
    source=f"RISK H5-07; {_E12} (new): the reduce-only share of a LIQ_REDUCE job",
)
RECON_POLL_S_COINM_ALGO: Final = int_key(
    "recon.poll_s.coinm_algo",
    default=10,
    source=f"BX-CFG-11; {_E12} (new): COIN-M protection is polled, not trusted to the stream",
)
PHASE_5_PROTECTION_KEYS: Final[tuple[AnyKey, ...]] = (
    PROTECT_VERIFY_DEADLINE_MS,
    PROTECT_WORKING_TYPE,
    PROTECT_PRICE_PROTECT,
    PROTECT_TRIGGER_STALL_MS,
    PROTECT_BACKSTOP_ENABLED,
    PROTECT_BACKSTOP_BREACH_HOLD_S,
    PROTECT_REPLACE_MAX_GAP_MS,
    EXEC_STOP_LOOSEN_POLICY,
    EXEC_TP_KIND,
    EXEC_CLOSE_METHOD_DEFAULT,
    EXEC_CLOSE_LIMIT_TTL_S,
    PROTECT_LIQ_REDUCE_FRACTION,
    RECON_POLL_S_COINM_ALGO,
)
"""The class H keys of P5 E12, in the order of the plan; their deferred rows are removed. The
inert deadman.* rows stay deferred (no code path reads them, BX-DC-15)."""

# --- Phase 5 execution tools (E14; C-26 TWAP default) ---------------------------------------
# The slippage caps exec.entry.max_slippage_bps.<family> are not registered here: they are his
# class-H numbers held by the safe box (si-design CeilingView) and reach core through it.
TWAP_BOOKS_ALLOWED: Final[tuple[RiskBook, ...]] = (RiskBook.SIMULATION, RiskBook.PAPER)


def _twap_books_check(value: object) -> str | None:
    """No duplicate, and never the LIVE (or BACKTEST) book: C-26, P5 E14 "Must not"."""
    if not isinstance(value, tuple):
        return "the books are a list"
    if len(set(value)) != len(value):
        return "duplicate entry"
    if not set(value) <= set(TWAP_BOOKS_ALLOWED):
        return "TWAP runs in the SIMULATION and PAPER books only"
    return None


_P5_E14: Final = "P5 E14, C-26: proposed default, to be calibrated by evidence"
EXEC_TWAP_BOOKS: Final[Key[tuple[RiskBook, ...]]] = Key(
    name="exec.twap.books",
    cls=KeyClass.H,
    annotation=Annotated[tuple[RiskBook, ...], Field(strict=True)],
    type_name="list[enum:RiskBook]",
    default=with_default(TWAP_BOOKS_ALLOWED),
    source=f"{_P5_E14}. The books whose capped IOC entries may be sliced; never LIVE",
    check=_twap_books_check,
)
EXEC_TWAP_DEPTH_FRACTION_TRIGGER: Final = decimal_key(
    "exec.twap.depth_fraction_trigger",
    default=Decimal("0.10"),
    gt=Decimal(0),
    le=Decimal(1),
    source=(
        f"{_P5_E14}. An entry is sliced when its quantity exceeds this share of the visible "
        "depth inside its slippage cap; each slice takes at most this share"
    ),
)
EXEC_TWAP_MAX_SLICES: Final = int_key(
    "exec.twap.max_slices",
    default=10,
    le=100,
    source=f"{_P5_E14}. The most slices of one entry",
)
EXEC_TWAP_INTERVAL_S: Final = int_key(
    "exec.twap.interval_s",
    default=10,
    le=3600,
    source=f"{_P5_E14}. Seconds between two slices",
)
PHASE_5_TOOL_KEYS: Final[tuple[AnyKey, ...]] = (
    EXEC_TWAP_BOOKS,
    EXEC_TWAP_DEPTH_FRACTION_TRIGGER,
    EXEC_TWAP_MAX_SLICES,
    EXEC_TWAP_INTERVAL_S,
)
"""The execution tool keys registered by E14, in the order of the plan."""

# E9: the private user-data stream (class H, AI reach NEVER). sbox owns the session and the key
# (AMENDMENT 5); core judges silence on every relayed message, keepalive bounds sbox's renewal.
PHASE_5_STREAM_KEYS: Final[tuple[AnyKey, ...]] = (
    int_key(
        "stream.user.keepalive_s",
        default=1500,
        le=3599,
        source="P5 E9, L-G: listenKey keepalive PUT period; the key lapses after 60 minutes",
    ),
    int_key(
        "stream.user.silence_s",
        default=200,
        le=3599,
        source="P5 E9, L-F: no relayed message at all for this long is a stream gap",
    ),
)

# --- Phase 5 E13 reconciliation (class H, AI reach NEVER; P5 PLAN E13 "Keys", section 13) ------
_E13: Final = "P5 E13"


def _recon_int(name: str, default: int, why: str, *, ge: int = 1) -> Key[int]:
    return int_key(name, default=default, ge=ge, source=f"{why}; {_E13} (proposed default)")


def _recon_fraction(name: str, default: str, why: str) -> Key[Decimal]:
    return decimal_key(
        name,
        default=Decimal(default),
        ge=_ZERO,
        le=_ONE,
        source=f"{why}; {_E13} (proposed default)",
    )


RECON_MAX_RESOLVE_S: Final[Key[int]] = _recon_int(
    "recon.max_resolve_s", 120, "PLAN 7.2 L-B: unresolved this long, the venue HALTS"
)
RECON_STABLE_READS_REQUIRED: Final[Key[int]] = _recon_int(
    "recon.stable_reads_required", 2, "PLAN 7.3: agreeing reads that release a freeze"
)
RECON_FLAT_READS: Final[Key[int]] = _recon_int(
    "recon.flat_reads", 2, "PLAN 7.7: flat reads before leftover protection is cancelled"
)
RECON_ABSENT_QUARANTINE_S: Final[Key[int]] = _recon_int(
    "recon.absent.quarantine_s", 60, "N8, Q01: an ABSENT entry holds its symbol this long"
)
RECON_ABSENT_RECHECK_S: Final[Key[int]] = _recon_int(
    "recon.absent.recheck_s", 10, "PLAN 7.2 L-I: the quarantine recheck period"
)
RECON_PERIODIC_FULL_S: Final[Key[int]] = _recon_int(
    "recon.periodic_full_s", 900, "PLAN 7.2 L-E: the periodic FULL run"
)
RECON_POLL_S_POSITIONS: Final[Key[int]] = _recon_int(
    "recon.poll_s.positions", 30, "PLAN 7.2 L-D: positions light poll"
)
RECON_POLL_S_WORKING_ORDERS: Final[Key[int]] = _recon_int(
    "recon.poll_s.working_orders", 30, "PLAN 7.2 L-D: working orders light poll"
)
RECON_POLL_S_ALGO_ORDERS: Final[Key[int]] = _recon_int(
    "recon.poll_s.algo_orders", 30, "PLAN 7.2 L-D: algo orders light poll"
)
RECON_POLL_S_BALANCE: Final[Key[int]] = _recon_int(
    "recon.poll_s.balance", 60, "PLAN 7.2 L-D: balance light poll"
)
RECON_POLL_S_SYMBOL_CONFIG: Final[Key[int]] = _recon_int(
    "recon.poll_s.symbol_config", 600, "PLAN 7.2 L-D: symbolConfig poll"
)
RECON_POLL_S_MODE_FLAGS: Final[Key[int]] = _recon_int(
    "recon.poll_s.mode_flags", 900, "PLAN 7.2 L-D: account mode flags poll"
)
RECON_POLL_S_API_TRADING_STATUS: Final[Key[int]] = _recon_int(
    "recon.poll_s.api_trading_status", 300, "PLAN 7.2 L-D: apiTradingStatus poll"
)
RECON_NET_RECOVER_HOLD_S: Final[Key[int]] = _recon_int(
    "recon.net.recover_hold_s", 30, "PLAN 7.2 L-F, M66: hold after a gap or outage"
)
RECON_TOL_QTY_STEPS: Final[Key[int]] = _recon_int(
    "recon.tol.qty_steps", 0, "PLAN 7.5 D2: position tolerance in steps", ge=0
)
RECON_TOL_PRICE_TICKS: Final[Key[int]] = _recon_int(
    "recon.tol.price_ticks", 1, "PLAN 7.5: price tolerance in ticks", ge=0
)
RECON_TOL_BALANCE_FRACTION: Final[Key[Decimal]] = _recon_fraction(
    "recon.tol.balance_fraction", "0.0005", "PLAN 7.5 D5: of equity"
)
RECON_TOL_BALANCE_MIN_UNITS: Final[Key[Decimal]] = decimal_key(
    "recon.tol.balance_min_units",
    default=Decimal("0.01"),
    ge=_ZERO,
    source=f"PLAN 7.5 D5: the balance tolerance floor in units; {_E13} (proposed default)",
)
RECON_TOL_LIQ_PRICE_FRACTION: Final[Key[Decimal]] = _recon_fraction(
    "recon.tol.liq_price_fraction", "0.005", "PLAN 7.5 D4: liquidation price"
)
RECON_UNFILTERED_READS_ABOVE_SYMBOLS: Final[Key[int]] = _recon_int(
    "recon.unfiltered_reads_above_symbols",
    8,
    "PLAN E13: beyond this many held symbols one unfiltered read (weight 40) is cheaper",
)
PHASE_5_RECON_KEYS: Final[tuple[AnyKey, ...]] = (
    RECON_MAX_RESOLVE_S,
    RECON_STABLE_READS_REQUIRED,
    RECON_FLAT_READS,
    RECON_ABSENT_QUARANTINE_S,
    RECON_ABSENT_RECHECK_S,
    RECON_PERIODIC_FULL_S,
    RECON_POLL_S_POSITIONS,
    RECON_POLL_S_WORKING_ORDERS,
    RECON_POLL_S_ALGO_ORDERS,
    RECON_POLL_S_BALANCE,
    RECON_POLL_S_SYMBOL_CONFIG,
    RECON_POLL_S_MODE_FLAGS,
    RECON_POLL_S_API_TRADING_STATUS,
    RECON_NET_RECOVER_HOLD_S,
    RECON_TOL_QTY_STEPS,
    RECON_TOL_PRICE_TICKS,
    RECON_TOL_BALANCE_FRACTION,
    RECON_TOL_BALANCE_MIN_UNITS,
    RECON_TOL_LIQ_PRICE_FRACTION,
    RECON_UNFILTERED_READS_ABOVE_SYMBOLS,
)
"""The class H keys of P5 E13 (recon.account_max_age_ms and recon.poll_s.coinm_algo were
registered earlier; recon.poll_s.api_permissions and exec.perm.* stay deferred)."""

# --- Phase 5 E15 keyless PAPER model (class H, AI reach NEVER) -----------------------------
_P5_E15: Final = "P5 E15, PLAN section 8: proposed default, to be calibrated by evidence"
PAPER_LATENCY_SOURCE: Final[Key[str]] = Key(
    name="paper.latency.source",
    cls=KeyClass.H,
    annotation=Literal["MEASURED_REST_RTT"],
    type_name="str",
    default=with_default("MEASURED_REST_RTT"),
    source=f"{_P5_E15}. Actual per-host measured REST RTT; no zero latency fallback",
)
PAPER_IMPACT_COEFFICIENT: Final = decimal_key(
    "paper.impact.coefficient",
    default=Decimal(0),
    ge=_ZERO,
    le=_ZERO,
    source=f"{_P5_E15}. PaperSettings v1 implements only zero impact (pure book walk)",
)
PAPER_QUEUE_AHEAD_FACTOR: Final = decimal_key(
    "paper.queue.ahead_factor",
    default=Decimal("1.0"),
    ge=_ONE,
    le=_ONE,
    source=f"{_P5_E15}. PaperSettings v1 implements only the unit queue factor",
)
PAPER_FAULT_RATE: Final = decimal_key(
    "paper.fault.rate",
    default=Decimal("0.002"),
    ge=_ZERO,
    le=_ONE,
    source=f"{_P5_E15}. Probability of lost replies and duplicated or delayed events",
)
PAPER_SEED: Final = int_key(
    "paper.seed",
    default=1,
    ge=0,
    source=f"{_P5_E15}. Deterministic keyless fill-model seed",
)
PHASE_5_PAPER_KEYS: Final[tuple[AnyKey, ...]] = (
    PAPER_LATENCY_SOURCE,
    PAPER_IMPACT_COEFFICIENT,
    PAPER_QUEUE_AHEAD_FACTOR,
    PAPER_FAULT_RATE,
    PAPER_SEED,
)


# --- Phase 17 portal settings (class H, AI reach NEVER) ------------------------------------
_P17: Final = "P17 FN0; SIMPLIFY-P17-P20-20261126"
_P17_TIMING: Final = (
    f"{_P17}. UNQUALIFIED calibration candidate; TIME-CALIBRATION-ALL-PHASES-20261127"
)


def _portal_clients(value: object) -> str | None:
    if not isinstance(value, tuple) or not value:
        return "at least one allowed portal client is required"
    if any(_ipv4(item) is not None for item in value):
        return "portal clients must be canonical dotted-quad IPv4 addresses"
    if len(set(value)) != len(value):
        return "duplicate portal client"
    return None


RUNTIME_DASH_ALLOWED_CLIENTS: Final[Key[tuple[str, ...]]] = Key(
    name="runtime.dash.allowed_clients",
    cls=KeyClass.H,
    annotation=Annotated[
        tuple[Annotated[str, Field(strict=True)], ...], Field(strict=True, min_length=1)
    ],
    type_name="list[str]",
    default=with_default(("192.168.0.100", "10.77.0.2")),
    source=f"{_P17}. FN2 exact client allow-list; never an unrestricted listener",
    check=_portal_clients,
)
RUNTIME_DASH_DEVICE_IDLE_DAYS: Final = int_key(
    "runtime.dash.device_idle_days", default=30, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_DEVICE_MAX_DAYS: Final = int_key(
    "runtime.dash.device_max_days", default=180, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_MAX_DEVICES: Final = int_key("runtime.dash.max_devices", default=4, ge=1, source=_P17)
RUNTIME_DASH_PAIR_CODE_TTL_S: Final = int_key(
    "runtime.dash.pair_code_ttl_s", default=600, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_PAIR_MAX_FAILURES: Final = int_key(
    "runtime.dash.pair_max_failures", default=5, ge=1, source=_P17
)
RUNTIME_DASH_PAIR_LOCKOUT_S: Final = int_key(
    "runtime.dash.pair_lockout_s", default=900, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_SSE_MAX_HZ_DESKTOP: Final = int_key(
    "runtime.dash.sse.max_hz_desktop", default=5, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_SSE_MAX_HZ_PHONE: Final = int_key(
    "runtime.dash.sse.max_hz_phone", default=2, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_SSE_HEARTBEAT_S: Final = int_key(
    "runtime.dash.sse.heartbeat_s", default=5, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_SSE_CLIENT_DEAD_S: Final = int_key(
    "runtime.dash.sse.client_dead_s", default=15, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_STALE_MS_MARK: Final = int_key(
    "runtime.dash.stale_ms.mark", default=3000, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_STALE_MS_BOOK: Final = int_key(
    "runtime.dash.stale_ms.book", default=2000, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_VIEW_WATCH_MAX_SYMBOLS: Final = int_key(
    "runtime.dash.view_watch.max_symbols", default=2, ge=1, source=_P17
)
RUNTIME_DASH_VIEW_WATCH_LEASE_S: Final = int_key(
    "runtime.dash.view_watch.lease_s", default=60, ge=1, source=_P17_TIMING
)
RUNTIME_DASH_CHART_WEIGHT_PER_MIN: Final = int_key(
    "runtime.dash.chart.weight_per_min", default=120, ge=1, source=_P17_TIMING
)
EXEC_MANUAL_CONFIRM_DIALOG: Final = bool_key(
    "exec.manual.confirm_dialog", default=True, source=f"{_P17}. FN6 preview confirmation"
)
EXEC_MANUAL_MAX_PER_MIN: Final = int_key(
    "exec.manual.max_per_min", default=20, ge=1, source=_P17_TIMING
)
UI_NUMERALS: Final[Key[str]] = Key(
    name="ui.numerals",
    cls=KeyClass.H,
    annotation=Literal["latn"],
    type_name="str",
    default=with_default("latn"),
    source=f"{_P17}. Latin numerals inside isolated financial text",
)
UI_TIMEZONE: Final[Key[str]] = Key(
    name="ui.timezone",
    cls=KeyClass.H,
    annotation=Literal["Asia/Riyadh"],
    type_name="str",
    default=with_default("Asia/Riyadh"),
    source=f"{_P17}. Display zone only; financial day boundaries remain UTC",
)
UI_THEME: Final[Key[str]] = Key(
    name="ui.theme",
    cls=KeyClass.H,
    annotation=Literal["light", "dark"],
    type_name="str",
    default=with_default("light"),
    source="PORTAL-DESIGN-CONTINUITY-20261108: selected light design; optional dark mode",
)
UI_TRADE_THEME: Final[Key[str]] = Key(
    name="ui.trade_theme",
    cls=KeyClass.H,
    annotation=Literal["light", "dark"],
    type_name="str",
    default=with_default("light"),
    source=(
        "PORTAL-DESIGN-CONTINUITY-20261108 supersedes FN0 dark default; same selected light design"
    ),
)
UI_COLOR_UP: Final[Key[str]] = Key(
    name="ui.color_up",
    cls=KeyClass.H,
    annotation=Literal["green"],
    type_name="str",
    default=with_default("green"),
    source=f"{_P17}. Preserve approved green/red trading safety colours",
)
BENCH_DAILY_PCT: Final = decimal_key(
    "bench.daily_pct",
    default=Decimal(10),
    ge=Decimal(0),
    source="BENCHMARK-PERCENT-30M-20261127; INV-17: display only, never Core/risk/AI authority",
)
BENCH_TARGET_EQUITY_USD: Final = decimal_key(
    "bench.target_equity_usd",
    default=Decimal(30_000_000),
    ge=Decimal(0),
    source="BENCHMARK-PERCENT-30M-20261127; INV-17: display only, never Core/risk/AI authority",
)
PHASE_17_KEYS: Final[tuple[AnyKey, ...]] = (
    RUNTIME_DASH_ALLOWED_CLIENTS,
    RUNTIME_DASH_DEVICE_IDLE_DAYS,
    RUNTIME_DASH_DEVICE_MAX_DAYS,
    RUNTIME_DASH_MAX_DEVICES,
    RUNTIME_DASH_PAIR_CODE_TTL_S,
    RUNTIME_DASH_PAIR_MAX_FAILURES,
    RUNTIME_DASH_PAIR_LOCKOUT_S,
    RUNTIME_DASH_SSE_MAX_HZ_DESKTOP,
    RUNTIME_DASH_SSE_MAX_HZ_PHONE,
    RUNTIME_DASH_SSE_HEARTBEAT_S,
    RUNTIME_DASH_SSE_CLIENT_DEAD_S,
    RUNTIME_DASH_STALE_MS_MARK,
    RUNTIME_DASH_STALE_MS_BOOK,
    RUNTIME_DASH_VIEW_WATCH_MAX_SYMBOLS,
    RUNTIME_DASH_VIEW_WATCH_LEASE_S,
    RUNTIME_DASH_CHART_WEIGHT_PER_MIN,
    EXEC_MANUAL_CONFIRM_DIALOG,
    EXEC_MANUAL_MAX_PER_MIN,
    UI_NUMERALS,
    UI_TIMEZONE,
    UI_THEME,
    UI_TRADE_THEME,
    UI_COLOR_UP,
    BENCH_DAILY_PCT,
    BENCH_TARGET_EQUITY_USD,
)


ADAPT_ACTIVE_SET_KEY: Final[Key[str]] = Key(
    name="adapt.active_set",
    cls=KeyClass.S,
    annotation=Annotated[
        str, Field(strict=True, pattern=r"^(genesis|ads_[0-9A-HJKMNP-TV-Z]{26})$")
    ],
    type_name="str",
    default=with_default("genesis"),
    source="learning PLAN LE0: immutable AdaptationSet pointer; SYSTEM via AdaptActivator or HUMAN",
)


REGISTERED_KEYS: Final[tuple[AnyKey, ...]] = (
    *STEP_1B_KEYS,
    *PHASE_2_KEYS,
    *PHASE_3_KEYS,
    *PHASE_3_HUB_KEYS,
    *PHASE_3_HISTORY_KEYS,
    *PHASE_4_KEYS,
    *PHASE_5_ENTRY_KEYS,
    *PHASE_5_REPORT_KEYS,
    *PHASE_5_INTAKE_KEYS,
    *PHASE_5_CONTROL_KEYS,
    *PHASE_5_GATE_KEYS,
    *PHASE_5_EXECUTION_TIMING_KEYS,
    *PHASE_5_JOURNAL_KEYS,
    *PHASE_5_PROTECTION_KEYS,
    *PHASE_5_TOOL_KEYS,
    *PHASE_5_PAPER_KEYS,
    *PHASE_5_STREAM_KEYS,
    *PHASE_5_RECON_KEYS,
    *MV_KEYS,
    *AGGREGATE_LAYER_KEYS,
    VENUE_KRAKEN_WS_PING_S,
    *SETTLEMENT_KEYS,
    *LINUX_SERVICE_KEYS,
    *BRAIN_KEYS,
    *PHASE_17_KEYS,
    ADAPT_ACTIVE_SET_KEY,
)


def default_registry() -> Registry:
    """Build the registry of every registered key. Pure: a new, validated object on every call."""
    return Registry(REGISTERED_KEYS, families=STEP_1B_FAMILIES)
