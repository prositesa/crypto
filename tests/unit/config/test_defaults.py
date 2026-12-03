"""Every default equals the user's decision or the document that fixes it (readme-answers.md).

Each row names the decision it checks. The expected values are typed in here from the documents,
not read back from ``keys.py``, so a changed default fails the test.
"""

import re
from collections.abc import Mapping
from decimal import Decimal

import pytest

from tests.unit.config.support import valid_bootstrap
from tests.unit.config.test_brain_keys import BRAIN_DEFAULTS, BRAIN_UNSET
from tests.unit.config.test_e11_control_keys import DEFAULTS as PHASE_5_CONTROL_DEFAULTS
from tests.unit.config.test_execution_keys import DEFAULTS as PHASE_5_ENTRY_DEFAULTS
from tests.unit.config.test_journal_keys import EXPECTED as PHASE_5_JOURNAL_DEFAULTS
from tests.unit.config.test_kraken_keys import KR1_DEFAULTS
from tests.unit.config.test_map_keys import MAP_DEFAULTS
from tests.unit.config.test_portal_keys import PORTAL_DEFAULTS
from tests.unit.config.test_protection_keys import DEFAULTS as PHASE_5_PROTECTION_DEFAULTS
from tests.unit.config.test_recon_keys import EXPECTED as PHASE_5_RECON_DEFAULTS
from tests.unit.config.test_risk_keys import AGGREGATE_DEFAULTS, PHASE_4_DEFAULTS
from tests.unit.config.test_stream_keys import EXPECTED as PHASE_5_STREAM_DEFAULTS
from tests.unit.config.test_tool_keys import DEFAULTS as PHASE_5_TOOL_DEFAULTS
from trader.config import ConfigError, IssueKind, Settings, build_settings, default_registry
from trader.config import keys as k
from trader.config.posture import CODE_CONSTANTS, START_POSTURE
from trader.config.registry import DefaultKind
from trader.config.vocab import (
    AiReach,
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
    Rung,
)
from trader_domain.brain_catalog import PLANS_OF, TermsStatus, VendorPlan, terms_of
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.market_models import StreamHost


@pytest.fixture(scope="module")
def settings() -> Settings:
    return build_settings(valid_bootstrap())


# name -> (expected default, decision it comes from)
USER_DECISION_DEFAULTS: Mapping[str, tuple[object, str]] = {
    "adapt.active_set": ("genesis", "learning PLAN LE0"),
    "exec.recv_window_write_ms": (3000, "P5 C-04/E3 sections 6/13"),
    "exec.acceptance_margin_ms": (1000, "P5 E3 sections 6/13"),
    "exec.report_wait_ms": (8000, "P5 E11, EX-03"),
    "exec.intake.ai_max_per_min": (10, "P5 E18: per-service AI intent intake per minute"),
    "exec.gate.read_timeout_ms": (6000, "P5 AMENDMENT 5 section 6"),
    "exec.gate.write_timeout_ms": (6000, "P5 AMENDMENT 5 section 6"),
    # RD-Q-17/18/19 resolution: GO LIVE at the lowest level, L1
    "sec.isolation.level": (IsolationLevel.L1, "RD-Q-17/18/19 resolution, SC-14.2"),
    # "Key model 2026-10-10": ONE key that keeps all its trading permissions (departure from SC-D03)
    "sec.exchange_key.model": (
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING,
        "Key model 2026-10-10 (spec/readme-answers.md), SC-D03",
    ),
    # RD-Q-14: hold under exchange-side protection
    "ai_outage.position_policy": (PositionPolicy.HOLD_PROTECTED, "RD-Q-14"),
    "ai_outage.flatten_after_s": (14_400, "AI_AGENT.md (used only with FLATTEN_AFTER)"),
    # AI-HEALTH-PRODUCER-20261121: a brain counts after 300 s READY (AI_AGENT.md AG-14) and while
    # its last good answer is at most 25 h old
    "ai.aal.recover_hold_s": (300, "AI_AGENT.md AG-14, GL O-01"),
    "ai.health.evidence_max_age_s": (90_000, "readme-answers AI-HEALTH-PRODUCER-20261121"),
    # RD-Q-21: data minimisation toward external providers
    "privacy.external_absolute_values": (False, "RD-Q-21, SC 12"),
    # Every provider starts DISABLED (GL 2.5) until the user enables it. Gemini may be enabled since
    # the user's amendment of M§4 and M§80 (2026-10-15; RD-Q-24 superseded); the providers added
    # that day stay refused as true until their adapter task or his opt-in (brain plan B0). DeepSeek
    # was removed completely by his decision of 2026-10-23 (readme-answers), key and all.
    "provider.agy_cli.enabled": (False, "GL 2.5; user amendment of M§4 and M§80, 2026-10-15"),
    "provider.gemini_api.enabled": (False, "GL 2.5: reserved"),
    "provider.anthropic_api.enabled": (False, "GL 2.5: reserved"),
    "provider.openai_api.enabled": (False, "GL 2.5: reserved"),
    "provider.claude_cli.enabled": (False, "GL 2.5: DISABLED until the user enables it"),
    "provider.codex_cli.enabled": (False, "GL 2.5: DISABLED until the user enables it"),
    "provider.ollama.enabled": (False, "GL 2.5: DISABLED until the user enables it"),
    "provider.grok_cli.enabled": (False, "brain plan B0: adapter in task B13"),
    "provider.copilot_cli.enabled": (False, "brain plan B0: adapter in task B13"),
    "provider.kimi_cli.enabled": (False, "brain plan B0: adapter in task B14"),
    "provider.vibe_cli.enabled": (False, "brain plan B0: user decision pending, B15"),
    # RD-Q-25: Claude Max is the HIGH class, ChatGPT Plus the ENTRY class
    "ai.plan_class.claude_cli": (PlanClass.HIGH, "RD-Q-25"),
    "ai.plan_class.codex_cli": (PlanClass.ENTRY, "RD-Q-25"),
    "ai.plan_class.agy_cli": (PlanClass.UNKNOWN, "AG-15: UNKNOWN counts as ENTRY"),
    # UD-03: no mandatory session window; the optional filter is OFF
    "trigger.session_filter.enabled": (False, "UD-03, MI-W8"),
    "trigger.session_filter.windows_utc": ((), "UD-03, MI-W8"),
    # Latest P17 decisions supersede RD-Q-40 and RD-Q-44.
    "ui.locale": ("ar", "PHASE-1-4-GAPS-20261126; PORTAL-DESIGN-CONTINUITY-20261108"),
    "notify.toast.enabled": (True, "P17 FN12: local notices"),
    "notify.telegram.enabled": (False, "user20261021: e-mail replaces Telegram"),
    "notify.email.enabled": (False, "P17 FN0/FN12: off until safe-box e-mail setup"),
    "notify.offpc.accepted": (
        False,
        "legacy flag; router e-mail/external heartbeat; no LIVE consent",
    ),
    # RD-Q-37 and D-31: the universe gates
    "universe.eligible.contract_types": (("PERPETUAL",), "RD-Q-37, BX-CFG-16"),
    "universe.eligible.quote_assets": (("USDT",), "RD-Q-37, BX-CFG-16"),
    "universe.eligible.require_status": ("TRADING", "RD-Q-37, BX-CFG-16"),
    # GL 2.3: no demo anywhere
    "exchange.env": (ExchangeEnv.LIVE, "GL 2.3, RD-Q-29"),
    # RD-Q-03: the software live lock
    "phase.live_requires": (19, "RD-Q-03, AR-D-04"),
    # RD-Q-06, RD-Q-10: procedural guardrails only, slew cap OFF
    "sec.gov.max_loosen_step_fraction": ("OFF", "RD-Q-06, RD-Q-10"),
    "sec.gov.confirm_policy": (ConfirmPolicy.WHEN_AVAILABLE, "SC-14.2"),
    # DP section 6 setup context
    "setup.complete": (False, "DP section 6, AR-M-06"),
    "setup.step": (0, "DP section 6"),
    "venue.kraken.ws_ping_s": (30, "Kraken plan KR4: WebSocket protocol ping interval"),
}

# SECURITY.md SC-14.2, typed in again.
SECURITY_TABLE_DEFAULTS: Mapping[str, int] = {
    "sec.keycheck.interval_min": 60,
    "sec.gov.loosen_min_interval_s": 3600,
    "sec.gov.loosen_effect_delay_s": 1800,
    "sec.authority.recheck_interval_s": 60,
    "sec.episode.max_denied_calls": 3,
    "sec.lockdown.max_violations": 2,
    "sec.lockdown.window_h": 24,
    "sec.audit.full_verify_interval_h": 24,
    "sec.log.failed_episode_retention_h": 72,
}


# The exchange read path (Phase 2): typed in from the documents, not read back from keys.py.
EXCHANGE_READ_DEFAULTS: Mapping[str, object] = {
    "exec.recv_window_ms": 5000,  # EXECUTION section 13, BX-CFG-02
    "rate.ip_weight_fraction": 0.5,  # EXECUTION section 13, BX-CFG-14
    "rate.order_fraction": 0.5,  # EXECUTION section 13, BX-CFG-14
    "time.offset_alarm_ms": 500,  # BX-CFG-03, amended from the proposed 300 on 2026-10-10
    "time.resync_interval_s": 300,  # BX-CFG-03
}


# The data quality thresholds (Phase 3, task T9): typed in from the Phase 3 design of 2026-10-10
# (Appendix A) and MARKET_INTELLIGENCE section 11, not read back from keys.py. Each number is a LIVE
# weekend reading or a document value (the sources are in keys.py); a changed default fails here.
MARKET_DATA_DEFAULTS: Mapping[str, object] = {
    "data.max_age_ms.book_top": 2000,  # MI-Q01, now the silence floor of a real-time top (D10)
    "data.max_age_ms.book_top_throttled": 12_000,  # D10: the throttled !bookTicker floor
    "data.max_age_ms.mark": 4000,  # D9: 4000 for the 1 s push (MI-Q01 had 7000 for the 3 s push)
    "data.max_age_ms.mark_rest": 6000,  # MD-10: a REST fallback row is up to 2.03 s old
    "data.max_age_ms.bar_close": 8000,  # MI-Q01 had 5000; LIVE closes arrive up to 3.0 s late
    "data.max_msg_age_ms": 10_000,
    "data.conn_silence_ms": 3000,
    "data.first_msg_deadline_ms": 10_000,
    "data.reconnect_storm_n": 5,
    "data.reconnect_storm_window_s": 600,
    "data.lag_window_s": 30,
    "data.lag_warn_ms": 1500,
    "data.max_lag_ms": 3000,
    "data.enter_hold_ms.lag": 5000,
    "data.lag_baseline_s": 600,
    "data.lag_excess_warn_ms": 800,
    "data.lag_excess_fail_ms": 2500,
    "data.rest_rtt_warn_ms": 1000,
    "data.rest_rtt_fail_ms": 4000,
    "data.loop_lag_warn_ms": 500,
    "data.loop_lag_fail_ms": 2000,
    "data.silence_k": 12,
    "data.silence_cap_s": 180,
    "data.activity_window_s": 300,
    "data.verify_interval_s": 60,
    "data.verify_max_age_s": 180,
    "data.verify_grace_ms": 2000,
    "data.verify_grace_throttled_ms": 30000,  # D12 had 8000; captured catch-up up to 14.4 s (H1-01)
    "data.warn_dev_bps": 50,
    "data.max_dev_bps": 100,  # MI-Q02 had 50 as the one limit; 50 is now the WARN limit (D14)
    "data.enter_hold_ms.dev": 3000,
    "data.clear_hold_s": 30,  # the paragraph after MI-Q09
    "data.global_warn_frac": 0.2,
    "data.global_stale_frac": 0.5,  # MI-Q08
    "data.candle_vol_tol_frac": 0.001,
    "data.backfill_deadline_s": 30,
}


@pytest.mark.parametrize("name", sorted(MARKET_DATA_DEFAULTS))
def test_market_data_defaults_equal_the_phase_3_design(settings: Settings, name: str) -> None:
    assert settings.values[name] == MARKET_DATA_DEFAULTS[name]
    assert type(settings.values[name]) is type(MARKET_DATA_DEFAULTS[name])
    assert settings.versions[name] == 0


def test_the_market_data_table_names_exactly_the_phase_3_keys() -> None:
    assert set(MARKET_DATA_DEFAULTS) == {key.name for key in k.PHASE_3_KEYS}
    assert len(MARKET_DATA_DEFAULTS) == len(k.PHASE_3_KEYS) == 36


# The keys of the market data hub (Phase 3, tasks T10 and T11): typed in from the Phase 3 design
# (decisions D5 to D9 and D15, Appendix A), not read back from keys.py. The book.* keys of task T12
# are in it as well.
MARKET_HUB_DEFAULTS: Mapping[str, object] = {
    "data.exchange_info.refresh_s": 300,  # D15: BX-CFG-17 had 900 under another name
    "stream.coinm_host": StreamHost.DSTREAM,  # D7: the only pairing proven end to end
    "stream.markprice_speed_s": MarkPriceSpeed.ONE_SECOND,  # D9: LIVE max gap 1.10 s
    "stream.depth_speed_ms": DepthSpeed.MS_100,  # plan 1.2: 250 is silent by name
    "stream.compression": True,  # D5: 28.6 KB/s instead of 163 KB/s
    "stream.rotate_after_h": 23,  # BX-CFG-09; the exchange limit is 24 hours
    "stream.reconnect.backoff_initial_ms": 1000,  # task T11
    "stream.reconnect.backoff_max_ms": 60_000,  # task T11
    "stream.reconnect.max_per_h": 30,  # BX-RL-06: repeated disconnects can lead to an IP ban
    "stream.silence_abort_s": 15,  # D6: the library keepalive is off, the canary watchdog aborts
    "book.snapshot_limit": BookSnapshotLimit.LEVELS_1000,  # 20 weight, about 16 bps of BTCUSDT
    "book.max_symbols": 25,  # task T12: 25 books cost 500 weight to build
    "book.max_resyncs_per_hour": 6,  # MI-Q03: the seventh rebuild in an hour leaves the book out
    "book.resync_cooloff_s": 600,
    "book.align_deadline_s": 30,
    "book.verify_max_age_s": 180,  # MD-35
    "book.min_levels": 10,
    "book.watch_symbols": "",  # empty: the reference set found by role
}


@pytest.mark.parametrize("name", sorted(MARKET_HUB_DEFAULTS))
def test_market_hub_defaults_equal_the_phase_3_design(settings: Settings, name: str) -> None:
    assert settings.values[name] == MARKET_HUB_DEFAULTS[name]
    assert type(settings.values[name]) is type(MARKET_HUB_DEFAULTS[name])
    assert settings.versions[name] == 0


def test_the_market_hub_table_names_exactly_the_phase_3_hub_keys() -> None:
    assert set(MARKET_HUB_DEFAULTS) == {key.name for key in k.PHASE_3_HUB_KEYS}
    assert not set(MARKET_HUB_DEFAULTS) & set(MARKET_DATA_DEFAULTS)


# The keys of the candle history (Phase 3, task T14): typed in from the Phase 3 design (task T14,
# MARKET_INTELLIGENCE section 5.1), not read back from keys.py.
MARKET_HISTORY_DEFAULTS: Mapping[str, object] = {
    "intel.history.min_days": 30,  # MI-D15: 30 days of closed bars on the decision frames
    "intel.history.weight_per_min": 600,  # a quarter of the 2400 pool; the universe takes 8.2 min
    "intel.history.concurrency": 4,  # series read at the same time
}


@pytest.mark.parametrize("name", sorted(MARKET_HISTORY_DEFAULTS))
def test_market_history_defaults_equal_the_phase_3_design(settings: Settings, name: str) -> None:
    assert settings.values[name] == MARKET_HISTORY_DEFAULTS[name]
    assert type(settings.values[name]) is type(MARKET_HISTORY_DEFAULTS[name])
    assert settings.versions[name] == 0


def test_the_market_history_table_names_exactly_the_phase_3_history_keys() -> None:
    assert set(MARKET_HISTORY_DEFAULTS) == {key.name for key in k.PHASE_3_HISTORY_KEYS}
    assert not set(MARKET_HISTORY_DEFAULTS) & set(MARKET_HUB_DEFAULTS)
    assert not set(MARKET_HISTORY_DEFAULTS) & set(MARKET_DATA_DEFAULTS)


@pytest.mark.parametrize("name", sorted(EXCHANGE_READ_DEFAULTS))
def test_exchange_read_defaults_equal_the_documents(settings: Settings, name: str) -> None:
    assert settings.values[name] == EXCHANGE_READ_DEFAULTS[name]
    assert type(settings.values[name]) is type(EXCHANGE_READ_DEFAULTS[name])
    assert settings.versions[name] == 0


@pytest.mark.parametrize("name", sorted(USER_DECISION_DEFAULTS))
def test_default_equals_the_user_decision(settings: Settings, name: str) -> None:
    expected, source = USER_DECISION_DEFAULTS[name]
    assert settings.values[name] == expected, source
    assert settings.versions[name] == 0  # no row: the value is the registry default


@pytest.mark.parametrize("name", sorted(SECURITY_TABLE_DEFAULTS))
def test_security_defaults_equal_sc_14_2(settings: Settings, name: str) -> None:
    assert settings.values[name] == SECURITY_TABLE_DEFAULTS[name]


def test_the_default_types_are_the_exact_python_types(settings: Settings) -> None:
    """A bool default is a bool, not 0/1; an enum default is the enum member."""
    assert settings.values["privacy.external_absolute_values"] is False
    assert settings.values["trigger.session_filter.enabled"] is False
    assert type(settings.values["sec.isolation.level"]) is IsolationLevel
    assert isinstance(settings.values["trigger.session_filter.windows_utc"], tuple)


def test_every_key_with_a_default_appears_in_the_settings(settings: Settings) -> None:
    reg = default_registry()
    with_value = {key.name for key in reg.keys if key.default.kind is DefaultKind.VALUE}
    assert with_value <= set(settings.values)
    unset = {key.name for key in reg.keys if key.default.kind is DefaultKind.OPTIONAL_UNSET}
    # Brain PLAN5.4: the models have no default and the local weekly call cap is "none".
    assert unset == {"universe.active_set"} | BRAIN_UNSET
    assert not (unset & set(settings.values))


# Typed independently from the five literals in P5 E15, not derived from the registry.
PHASE_5_PAPER_DEFAULTS: Mapping[str, object] = {
    "paper.latency.source": "MEASURED_REST_RTT",
    "paper.impact.coefficient": Decimal(0),
    "paper.queue.ahead_factor": Decimal("1.0"),
    "paper.fault.rate": Decimal("0.002"),
    "paper.seed": 1,
}


@pytest.mark.parametrize("name", sorted(PHASE_5_PAPER_DEFAULTS))
def test_paper_model_defaults_reach_settings_without_an_execution_owner(
    settings: Settings, name: str
) -> None:
    expected = PHASE_5_PAPER_DEFAULTS[name]
    assert settings.values[name] == expected
    assert type(settings.values[name]) is type(expected)
    assert {key.name for key in k.PHASE_5_PAPER_KEYS} == set(PHASE_5_PAPER_DEFAULTS)


def test_every_registered_default_is_covered_by_a_decision_row() -> None:
    """A new key must come with a row in this file, so its default is a reviewed decision."""
    covered = set(USER_DECISION_DEFAULTS) | set(SECURITY_TABLE_DEFAULTS)
    covered |= set(EXCHANGE_READ_DEFAULTS)
    covered |= set(MARKET_DATA_DEFAULTS)
    covered |= set(MARKET_HUB_DEFAULTS)
    covered |= set(MARKET_HISTORY_DEFAULTS)
    covered |= set(PHASE_4_DEFAULTS)  # Phase 4 task R1: typed in from the plan in test_risk_keys.py
    covered |= set(MAP_DEFAULTS)  # multi-venue task MV2: typed in in test_map_keys.py
    covered |= set(AGGREGATE_DEFAULTS)  # multi-venue task MV14: typed in in test_risk_keys.py
    covered |= set(KR1_DEFAULTS)  # Kraken task KR1: typed in from the accepted plan
    covered |= set(PORTAL_DEFAULTS)  # P17 FN0 and later Arabic/design/benchmark amendments.
    covered |= set(BRAIN_DEFAULTS)  # brain B4/B6/B7/B8: typed in in test_brain_keys.py
    # Phase 5 tasks E2 and E5 (P5 plan: "move from deferred", EX-15/16/18/32/34, RD-Q-33): typed
    # in from the plan in test_execution_keys.py and test_journal_keys.py
    covered |= set(PHASE_5_ENTRY_DEFAULTS)
    covered |= set(PHASE_5_CONTROL_DEFAULTS)  # P5 E11: independently typed original plan defaults.
    covered |= set(PHASE_5_JOURNAL_DEFAULTS)
    covered |= set(PHASE_5_PROTECTION_DEFAULTS)  # P5 E12: typed in in test_protection_keys.py
    covered |= set(PHASE_5_TOOL_DEFAULTS)  # P5 E14 (C-26): typed in in test_tool_keys.py
    covered |= set(PHASE_5_PAPER_DEFAULTS)  # P5 E15: original fixed keyless model defaults.
    covered |= set(PHASE_5_STREAM_DEFAULTS)  # Phase 5 task E9: typed in test_stream_keys.py
    covered |= set(PHASE_5_PROTECTION_DEFAULTS)  # Phase 5 task E12: test_protection_keys.py
    covered |= set(PHASE_5_RECON_DEFAULTS)  # Phase 5 task E13: test_recon_keys.py
    covered |= {  # operational numbers of other documents, checked in test_other_defaults
        k.RUNTIME_DB_BUSY_TIMEOUT_MS.name,
        k.RUNTIME_HEARTBEAT_INTERVAL_S.name,
        k.RUNTIME_DB_WAL_AUTOCHECKPOINT_PAGES.name,
        k.RUNTIME_HARNESS_IDENTITY.name,
        k.RUNTIME_HARNESS_ROOT.name,
    }
    optional = {
        key.name for key in default_registry().keys if key.default.kind is not DefaultKind.VALUE
    }
    uncovered = {key.name for key in default_registry().keys} - covered - optional
    assert uncovered == set()


def test_other_defaults(settings: Settings) -> None:
    assert settings.values["runtime.db.busy_timeout_ms"] == 5000  # runtime.md 9.2
    assert settings.values["runtime.heartbeat.interval_s"] == 5  # Linux L8, default cadence
    assert settings.values["runtime.db.wal_autocheckpoint_pages"] == 1000  # runtime.md 9.2, DB-03
    # Linux port plan, section 0: the AI tools run as trader (uid 1000) with home /home/trader.
    assert settings.values["runtime.harness.identity"] == "trader"
    assert settings.values["runtime.harness.root"] == "/home/trader"


# The Linux port (task L5, 2026-10-15; the user dropped Windows) removed these keys: the laptop's
# power plan and AC state (RD-Q-42, DP-10) and the WSL memory cap (L3 only). Typed in again here,
# so a key that comes back without a decision fails.
REMOVED_BY_THE_LINUX_PORT = (
    "runtime.power.hold_awake",
    "runtime.power.live_requires_ac",
    "runtime.harness.wsl_memory_gib",
)


@pytest.mark.parametrize("name", REMOVED_BY_THE_LINUX_PORT)
def test_a_key_the_linux_port_removed_is_refused_as_unknown(settings: Settings, name: str) -> None:
    assert name not in settings.values
    with pytest.raises(ConfigError) as caught:
        default_registry().resolve(name)
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


def test_the_harness_defaults_are_the_single_definition_of_the_bootstrap_rule() -> None:
    """The bootstrap refuses /home/trader; the key's default names the same directory, once."""
    from trader.config.bootstrap import HARNESS_ACCOUNT, HARNESS_HOME  # noqa: PLC0415

    assert k.RUNTIME_HARNESS_IDENTITY.default.value == HARNESS_ACCOUNT == "trader"
    assert k.RUNTIME_HARNESS_ROOT.default.value == HARNESS_HOME == "/home/trader"


def test_database_defaults_equal_the_store_constants(settings: Settings) -> None:
    """One value, two homes: the Store names the same defaults (single-definition tripwire)."""
    from trader.store import constants  # noqa: PLC0415 - keeps a Store change local to this test

    assert settings.values["runtime.db.busy_timeout_ms"] == constants.DEFAULT_BUSY_TIMEOUT_MS
    assert (
        settings.values["runtime.db.wal_autocheckpoint_pages"]
        == constants.DEFAULT_WAL_AUTOCHECKPOINT_PAGES
    )


# --- AR-P-01 exit checks are not configuration (SWSC-02) -------------------------------------
PHASE_1_EXIT = [
    "vp07_recorded",
    "ar_vp01_pass",
    "vp08_pass",
    "boundary_test",
    "single_writer_test",
    "regression_green",
    "docs_updated",
    "user_approval",
]
GATE_STATE_NAME = re.compile(r"^phase\.\d+\.exit\.")


def test_a_fresh_start_exposes_no_value_that_reads_as_a_passed_gate(settings: Settings) -> None:
    """SWSC-02: ``user_approval`` is NOT RUN and ``docs_updated`` is PARTIAL in gates.md, so a fresh
    ``Settings`` must not carry ``phase.01.exit.user_approval = true`` or anything like it."""
    assert [name for name in settings.values if GATE_STATE_NAME.match(name)] == []
    for name in PHASE_1_EXIT:
        assert f"phase.01.exit.{name}" not in settings.values
        assert f"phase.01.exit.{name}" not in settings.versions


def test_the_registry_holds_no_gate_state_key() -> None:
    assert [key.name for key in default_registry().keys if GATE_STATE_NAME.match(key.name)] == []


def test_the_only_phase_key_in_the_settings_is_the_live_lock_height(settings: Settings) -> None:
    """``phase.live_requires`` is a required phase count (19), not a result."""
    assert {name for name in settings.values if name.startswith("phase.")} == {
        "phase.live_requires"
    }
    assert settings.values["phase.live_requires"] == k.LIVE_LOCK_PHASE


def test_the_defaults_export_says_it_states_no_gate_result() -> None:
    from tests.conftest import PROJECT_ROOT  # noqa: PLC0415

    text = (PROJECT_ROOT / "config" / "settings" / "defaults.export.toml").read_text(
        encoding="utf-8"
    )
    assert "Nothing here states that a phase gate passed" in text
    assert not [line for line in text.splitlines() if GATE_STATE_NAME.search(line)]


# --- code constants (class C, no source can change them) --------------------------------------
def test_code_constants_equal_the_decisions() -> None:
    assert CODE_CONSTANTS.first_run_stage is Rung.OBSERVE  # UD-01, D-14
    assert CODE_CONSTANTS.live_authorized_at_start is False  # D-15
    assert CODE_CONSTANTS.ceiling_at_start is Rung.SHADOW  # D-14
    assert CODE_CONSTANTS.withdrawals_permitted is False  # INV-15
    assert CODE_CONSTANTS.second_factor_exists is False  # RD-Q-19
    assert CODE_CONSTANTS.primary_ui == "WEB_LOCAL"  # DP-02, RD-Q-40
    assert CODE_CONSTANTS.dashboard_bind_host == "127.0.0.1"  # D-03
    assert CODE_CONSTANTS.margin_type == "ISOLATED"  # INV-14
    assert CODE_CONSTANTS.position_mode == "ONE_WAY"  # INV-14
    assert (START_POSTURE.live_authorized, START_POSTURE.ceiling) == (False, Rung.SHADOW)


def test_code_constants_cannot_be_reassigned() -> None:
    with pytest.raises(AttributeError):
        CODE_CONSTANTS.withdrawals_permitted = True  # type: ignore[misc]


def test_every_provider_id_has_an_enable_key_and_none_is_enabled_by_default(
    settings: Settings,
) -> None:
    for provider in ProviderId:
        assert settings.values[f"provider.{provider.value}.enabled"] is False


# What ``true`` does to ``provider.<id>.enabled``, typed in from the brain plan (task B0): None
# = accepted; otherwise a part of the refusal text. The reserved API-key adapters stay refused
# (GL 2.5, UD-02; the user refuses API keys for AI); the providers added on 2026-10-15 are refused
# until the task that builds their adapter (B13, B14) or the user's opt-in (B15); Gemini
# (agy_cli) is accepted since the user's amendment of M§4 and M§80 (RD-Q-24 superseded).
ENABLE_OUTCOME: Mapping[ProviderId, str | None] = {
    ProviderId.CLAUDE_CLI: None,
    ProviderId.CODEX_CLI: None,
    ProviderId.AGY_CLI: None,
    ProviderId.OLLAMA: None,
    ProviderId.ANTHROPIC_API: "API-key adapters are reserved",
    ProviderId.OPENAI_API: "API-key adapters are reserved",
    ProviderId.GEMINI_API: "API-key adapters are reserved",
    ProviderId.GROK_CLI: None,
    ProviderId.COPILOT_CLI: "arrives in task B13",
    ProviderId.KIMI_CLI: "arrives in task B14",
    ProviderId.VIBE_CLI: "user decision pending (B15",
}


def test_the_enable_table_names_every_provider_id() -> None:
    assert set(ENABLE_OUTCOME) == set(ProviderId)


@pytest.mark.parametrize("provider", list(ProviderId), ids=str)
def test_true_enables_a_provider_or_is_refused_with_its_reason(provider: ProviderId) -> None:
    reg = default_registry()
    key = reg.resolve(f"provider.{provider.value}.enabled")
    expected = ENABLE_OUTCOME[provider]
    if expected is None:
        assert reg.parse_value(key, "true") is True
        return
    with pytest.raises(ConfigError) as caught:
        reg.parse_value(key, "true")
    assert caught.value.kinds == {IssueKind.INVALID_VALUE}
    assert [expected in issue.detail for issue in caught.value.issues] == [True]


@pytest.mark.parametrize("provider", list(ProviderId), ids=str)
def test_false_is_accepted_for_every_provider(provider: ProviderId) -> None:
    reg = default_registry()
    assert reg.parse_value(reg.resolve(f"provider.{provider.value}.enabled"), "false") is False


@pytest.mark.parametrize("provider", list(ProviderId), ids=str)
def test_a_provider_that_can_be_enabled_has_a_terms_chip_that_is_not_unavailable(
    provider: ProviderId,
) -> None:
    """The enable checks agree with the terms register of trader_domain.brain_catalog.

    A provider has a terms row on every plan it offers; a provider whose every row is UNAVAILABLE
    (no officially supported route, M§4) is never accepted as enabled.
    """
    records = [terms_of(provider, plan) for plan in PLANS_OF[provider]]
    assert None not in records, provider
    statuses = {record.status for record in records if record is not None}
    reg = default_registry()
    key = reg.resolve(f"provider.{provider.value}.enabled")
    if statuses == {TermsStatus.UNAVAILABLE}:
        with pytest.raises(ConfigError):
            reg.parse_value(key, "true")
    if ENABLE_OUTCOME[provider] is None:
        assert statuses - {TermsStatus.UNAVAILABLE}, provider


def test_kimi_is_approved_by_the_user_and_waits_only_for_its_adapter() -> None:
    """The user approved Kimi on 2026-10-23 with its account risk accepted (readme-answers).

    Its terms chip carries the approval and is not UNAVAILABLE; ``true`` stays refused with the
    one reason of the B14 adapter gate (never a terms or user-decision reason) until that task
    builds the adapter, and the key stays the user's switch (class H, no AI reach).
    """
    record = terms_of(ProviderId.KIMI_CLI, VendorPlan.KIMI_PLUS)
    assert record is not None
    assert record.status is not TermsStatus.UNAVAILABLE
    assert record.reason.startswith("approved by the user 2026-10-23, account risk accepted")
    reg = default_registry()
    key = reg.resolve("provider.kimi_cli.enabled")
    rule = reg.rule_for(key.name)
    assert rule is not None
    assert (key.cls, rule.ai_reach) == (KeyClass.H, AiReach.NEVER)
    with pytest.raises(ConfigError) as caught:
        reg.parse_value(key, "true")
    details = [issue.detail for issue in caught.value.issues]
    assert len(details) == 1
    assert "arrives in task B14" in details[0]
    assert "decision" not in details[0]
    assert "terms" not in details[0]


def test_the_settings_carry_the_start_posture_and_the_code_constants(settings: Settings) -> None:
    assert settings.start_posture == START_POSTURE
    assert settings.start_posture.live_authorized is False
    assert settings.start_posture.ceiling is Rung.SHADOW
    assert settings.code_constants is CODE_CONSTANTS
    assert settings.code_constants.first_run_stage is Rung.OBSERVE
