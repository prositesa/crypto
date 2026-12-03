"""The loader refuses to start on every bad input (fail closed): one test per refusal path.

Each ``pytest.raises(ConfigError)`` also checks the issue kind, so a refusal for the wrong reason
fails. Where a value is involved the test checks that the message does not repeat it.
"""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import pytest
from pydantic import Field

from tests.unit.config.support import (
    ANALYST,
    GOVERNOR,
    HUMAN,
    HUMAN_ROWS_ONLY_NAMESPACES,
    SYSTEM,
    Justification,
    bootstrap_text,
    raw_row,
    required_int_key,
    row,
    valid_bootstrap,
)
from trader.config import (
    ConfigError,
    ConfigRow,
    IssueKind,
    Registry,
    Settings,
    build_settings,
    load_settings,
)
from trader.config import keys as k
from trader.config.keys import default_registry, subset_check
from trader.config.registry import Key, with_default
from trader.config.rows import ActorRef
from trader.config.vocab import ActorKind, KeyClass


def refused(rows: Sequence[ConfigRow], registry: Registry | None = None) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), rows, registry=registry)
    return caught.value


# --- the happy path, so that "refused" is not the only thing ever seen ----------------------------
def test_no_rows_gives_the_defaults() -> None:
    settings = build_settings(valid_bootstrap())
    assert settings.get(k.SEC_ISOLATION_LEVEL).value == "L1"
    assert settings.version_of(k.SEC_ISOLATION_LEVEL) == 0


def test_a_valid_human_row_overrides_the_default_and_records_its_version() -> None:
    settings = build_settings(valid_bootstrap(), [row(k.SEC_KEYCHECK_INTERVAL_MIN, "15")])
    assert settings.get(k.SEC_KEYCHECK_INTERVAL_MIN) == 15
    assert settings.version_of(k.SEC_KEYCHECK_INTERVAL_MIN) == 1


def test_the_highest_version_is_in_force_whatever_the_input_order() -> None:
    rows = [
        row(k.SEC_KEYCHECK_INTERVAL_MIN, "30", version=2),
        row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", version=1),
        row(k.SEC_KEYCHECK_INTERVAL_MIN, "45", version=3),
    ]
    settings = build_settings(valid_bootstrap(), rows)
    assert settings.get(k.SEC_KEYCHECK_INTERVAL_MIN) == 45
    assert settings.version_of(k.SEC_KEYCHECK_INTERVAL_MIN) == 3


def test_a_system_actor_may_write_a_class_h_key() -> None:
    settings = build_settings(
        valid_bootstrap(), [row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", actor=SYSTEM)]
    )
    assert settings.get(k.SEC_KEYCHECK_INTERVAL_MIN) == 15


# --- unknown key ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name", ["sec.isolation.levl", "mystery.key", "risk.limits.max_leverag", "provider.x.enabled"]
)
def test_an_unknown_key_refuses_the_start(name: str) -> None:
    assert refused([raw_row(name, "1")]).kinds == {IssueKind.UNKNOWN_KEY}


def test_forbidden_and_reserved_names_refuse_the_start() -> None:
    assert refused([raw_row("live_authorized", "true")]).kinds == {IssueKind.FORBIDDEN_KEY}
    assert refused([raw_row("exchange.withdraw_enabled", "true")]).kinds == {
        IssueKind.FORBIDDEN_KEY
    }
    assert refused([raw_row("sec.stepup.lockout_s", "300")]).kinds == {IssueKind.RESERVED_KEY}


@pytest.mark.parametrize(
    "name", ["live_authorized", "startup.rung", "sys.ceiling", "mode", "sys.mode"]
)
def test_no_configuration_name_can_select_a_rung_or_authorize_live(name: str) -> None:
    """The posture is authority state, never a row (D-14, D-15, SC-D09): all spellings fail."""
    error = refused([raw_row(name, '"FULL_LIVE"')])
    assert error.kinds <= {IssueKind.FORBIDDEN_KEY, IssueKind.UNKNOWN_KEY}


# --- wrong type ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("key", "text", "kind"),
    [
        (k.PRIVACY_EXTERNAL_ABSOLUTE_VALUES, '"NO"', IssueKind.WRONG_TYPE),
        (k.PRIVACY_EXTERNAL_ABSOLUTE_VALUES, '"false"', IssueKind.WRONG_TYPE),
        (k.PRIVACY_EXTERNAL_ABSOLUTE_VALUES, "0", IssueKind.WRONG_TYPE),
        (k.PRIVACY_EXTERNAL_ABSOLUTE_VALUES, "null", IssueKind.WRONG_TYPE),
        (k.SEC_KEYCHECK_INTERVAL_MIN, '"60"', IssueKind.WRONG_TYPE),
        (k.SEC_KEYCHECK_INTERVAL_MIN, "60.0", IssueKind.WRONG_TYPE),
        (k.SEC_KEYCHECK_INTERVAL_MIN, "true", IssueKind.WRONG_TYPE),
        (k.SEC_KEYCHECK_INTERVAL_MIN, "[60]", IssueKind.WRONG_TYPE),
        (k.SEC_KEYCHECK_INTERVAL_MIN, "1e2", IssueKind.WRONG_TYPE),
        (k.SEC_ISOLATION_LEVEL, "1", IssueKind.INVALID_VALUE),
        (k.TRIGGER_SESSION_FILTER_WINDOWS, '"13:00-21:00"', IssueKind.WRONG_TYPE),
        (k.TRIGGER_SESSION_FILTER_WINDOWS, "[1300]", IssueKind.WRONG_TYPE),
        (k.UI_LOCALE, "true", IssueKind.INVALID_VALUE),
        (k.NOTIFY_TOAST_ENABLED, "1", IssueKind.WRONG_TYPE),
        (k.NOTIFY_TOAST_ENABLED, '"true"', IssueKind.WRONG_TYPE),
    ],
)
def test_a_value_of_the_wrong_type_refuses_the_start_without_coercion(
    key: Key[object], text: str, kind: IssueKind
) -> None:
    assert refused([row(key, text)]).kinds == {kind}


@pytest.mark.parametrize(
    ("key", "text"),
    [
        (k.SEC_ISOLATION_LEVEL, '"l1"'),  # case matters
        (k.SEC_ISOLATION_LEVEL, '"L4"'),
        (k.SEC_ISOLATION_LEVEL, '" L1"'),
        (k.SEC_GOV_CONFIRM_POLICY, '"when_available"'),
        (k.AI_OUTAGE_POSITION_POLICY, '"HOLD"'),
        (k.EXCHANGE_ENV, '"demo"'),  # no demo anywhere (RD-Q-29)
        (k.EXCHANGE_ENV, '"testnet"'),
        (k.UI_LOCALE, '"fr"'),  # P17 accepts only Arabic/English, case-sensitive.
        (k.SEC_KEYCHECK_INTERVAL_MIN, "0"),
        (k.SEC_KEYCHECK_INTERVAL_MIN, "-5"),
        (k.RUNTIME_DB_BUSY_TIMEOUT_MS, "2147483648"),  # does not fit a C int
        (k.SETUP_STEP, "11"),
        (k.TRIGGER_SESSION_FILTER_WINDOWS, '["13:00"]'),
        (k.TRIGGER_SESSION_FILTER_WINDOWS, '["13:00-13:00"]'),
        (k.TRIGGER_SESSION_FILTER_WINDOWS, '["24:00-25:00"]'),
        (k.TRIGGER_SESSION_FILTER_WINDOWS, '["13:00-21:00", "13:00-21:00"]'),
        (k.SEC_GOV_MAX_LOOSEN_STEP_FRACTION, '"off"'),
        (k.SEC_GOV_MAX_LOOSEN_STEP_FRACTION, "0"),
        (k.SEC_GOV_MAX_LOOSEN_STEP_FRACTION, "-0.5"),
    ],
)
def test_a_value_outside_its_domain_refuses_the_start(key: Key[object], text: str) -> None:
    error = refused([row(key, text)])
    assert error.kinds <= {IssueKind.INVALID_VALUE, IssueKind.WRONG_TYPE}


@pytest.mark.parametrize(
    "text", ["", "   ", "{", "[1,", "nope", "NaN", "Infinity", "-Infinity", '{"a":1,"a":2}', "1 2"]
)
def test_malformed_json_refuses_the_start(text: str) -> None:
    error = refused([row(k.SEC_KEYCHECK_INTERVAL_MIN, text)])
    assert error.kinds == {IssueKind.MALFORMED_ROW}


def test_an_over_long_value_text_refuses_the_start() -> None:
    error = refused([row(k.RUNTIME_HARNESS_IDENTITY, '"' + "a " * 40_000 + '"')])
    assert error.kinds == {IssueKind.MALFORMED_ROW}


def test_a_message_never_repeats_the_offending_value() -> None:
    sentinel = "SENTINEL-VALUE-42"
    for text in (f'"{sentinel}"', f'["{sentinel}"]', f'{{"x":"{sentinel}"}}'):
        for key in (
            k.SEC_KEYCHECK_INTERVAL_MIN,
            k.SEC_ISOLATION_LEVEL,
            k.TRIGGER_SESSION_FILTER_WINDOWS,
        ):
            error = refused([row(key, text)])
            assert sentinel not in str(error)
            assert all(sentinel not in issue.detail for issue in error.issues)


# --- unset REQUIRED_NO_DEFAULT -----------------------------------------------------------------
def test_an_unset_required_key_refuses_the_start() -> None:
    reg = Registry([required_int_key()])
    error = refused([], reg)
    assert error.kinds == {IssueKind.MISSING_REQUIRED}
    assert [issue.key for issue in error.issues] == ["sec.test.required"]


def test_a_supplied_required_key_starts() -> None:
    reg = Registry([required_int_key()])
    settings = build_settings(valid_bootstrap(), [row(required_int_key(), "7")], registry=reg)
    assert settings.values["sec.test.required"] == 7


def test_every_unset_required_key_is_reported_together() -> None:
    reg = Registry([required_int_key("sec.test.one"), required_int_key("sec.test.two")])
    error = refused([], reg)
    assert {issue.key for issue in error.issues} == {"sec.test.one", "sec.test.two"}


def test_a_required_key_with_an_invalid_value_is_refused_not_defaulted() -> None:
    reg = Registry([required_int_key()])
    error = refused([row(required_int_key(), "0")], reg)
    assert IssueKind.MISSING_REQUIRED not in error.kinds
    assert error.kinds <= {IssueKind.INVALID_VALUE}


def test_a_class_a_key_unset_is_a_legal_state_not_an_error() -> None:
    settings = build_settings(valid_bootstrap())
    assert settings.get_optional(k.UNIVERSE_ACTIVE_SET) is None
    with pytest.raises(ConfigError) as caught:
        settings.get(k.UNIVERSE_ACTIVE_SET)
    assert caught.value.kinds == {IssueKind.MISSING_REQUIRED}


# --- collect all, deterministic -----------------------------------------------------------------
def test_all_problems_are_reported_together_and_in_a_stable_order() -> None:
    rows = [
        raw_row("mystery.key", "1"),
        row(k.SEC_KEYCHECK_INTERVAL_MIN, '"x"'),
        row(k.SEC_ISOLATION_LEVEL, '"L9"'),
        raw_row("live_authorized", "true"),
    ]
    first = refused(rows)
    second = refused(list(reversed(rows)))
    assert first.kinds == {
        IssueKind.UNKNOWN_KEY,
        IssueKind.WRONG_TYPE,
        IssueKind.INVALID_VALUE,
        IssueKind.FORBIDDEN_KEY,
    }
    assert [str(i) for i in first.issues] == [str(i) for i in second.issues]


# --- class and actor rules (GL 2.14, DP section 6) -----------------------------------------------
def test_an_ai_actor_on_a_class_h_key_gives_class_violation() -> None:
    error = refused([row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", actor=GOVERNOR)])
    assert error.kinds == {IssueKind.CLASS_VIOLATION}
    assert error.reason_codes == ("SYS.CLASS_VIOLATION",)


def test_an_ai_actor_on_the_class_c_restriction_gives_class_violation() -> None:
    error = refused([row(k.UNIVERSE_ELIGIBLE_QUOTE_ASSETS, '["USDT"]', actor=GOVERNOR)])
    assert error.kinds == {IssueKind.CLASS_VIOLATION}


def test_a_row_class_tag_must_equal_the_registry_class() -> None:
    error = refused([row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", key_class=KeyClass.A)])
    assert error.kinds == {IssueKind.CLASS_MISMATCH}
    error = refused([row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", key_class=KeyClass.C)])
    assert error.kinds == {IssueKind.CLASS_MISMATCH}


def test_a_row_type_label_must_equal_the_registry_type() -> None:
    error = refused([row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", type_name="bool")])
    assert error.kinds == {IssueKind.MALFORMED_ROW}


def test_a_class_c_code_constant_accepts_no_row_from_anyone() -> None:
    error = refused([row(k.UNIVERSE_ELIGIBLE_REQUIRE_STATUS, '"TRADING"')])
    assert error.kinds == {IssueKind.CONSTANT_ROW}
    error = refused([row(k.UNIVERSE_ELIGIBLE_REQUIRE_STATUS, '"TRADING"', actor=SYSTEM)])
    assert error.kinds == {IssueKind.CONSTANT_ROW}


def test_a_human_may_only_narrow_the_class_c_universe_gates() -> None:
    reg = default_registry()
    # a subset of the code constant is allowed (here: the same single entry)
    settings = build_settings(
        valid_bootstrap(), [row(k.UNIVERSE_ELIGIBLE_QUOTE_ASSETS, '["USDT"]')]
    )
    assert settings.get(k.UNIVERSE_ELIGIBLE_QUOTE_ASSETS) == ("USDT",)
    for text in ('["USDT", "USDC"]', '["USDC"]', "[]", '["BUSD"]'):
        error = refused([row(k.UNIVERSE_ELIGIBLE_QUOTE_ASSETS, text)])
        assert error.kinds <= {IssueKind.INVALID_VALUE}
    for text in ('["PERPETUAL", "CURRENT_QUARTER"]', '["TRADIFI_PERPETUAL"]', "[]"):
        assert refused([row(k.UNIVERSE_ELIGIBLE_CONTRACT_TYPES, text)]).kinds == {
            IssueKind.INVALID_VALUE
        }
    assert reg.rule_for(k.UNIVERSE_ELIGIBLE_QUOTE_ASSETS.name) is not None


def test_subset_check_narrowing_is_proper() -> None:
    check = subset_check(frozenset({"A", "B"}))
    assert check(("A",)) is None
    assert check(("A", "B")) is None
    assert check(("C",)) is not None
    assert check(()) is not None
    assert check(("A", "A")) is not None
    assert check("A") is not None


# --- class A (AI-owned) --------------------------------------------------------------------------
GOOD_A: Justification = {
    "rationale": "widen the set after the liquidity review",
    "evidence_refs": ("tc:1",),
}


def test_the_governor_may_write_the_active_set_with_rationale_and_evidence() -> None:
    settings = build_settings(
        valid_bootstrap(),
        [row(k.UNIVERSE_ACTIVE_SET, '["BTCUSDT", "ETHUSDT"]', actor=GOVERNOR, **GOOD_A)],
    )
    assert settings.get(k.UNIVERSE_ACTIVE_SET) == ("BTCUSDT", "ETHUSDT")


@pytest.mark.parametrize(
    ("rationale", "evidence"),
    [(None, ("tc:1",)), ("", ("tc:1",)), ("   ", ("tc:1",)), ("why", ()), (None, ())],
)
def test_class_a_without_rationale_or_evidence_gives_evidence_required(
    rationale: str | None, evidence: tuple[str, ...]
) -> None:
    error = refused(
        [
            row(
                k.UNIVERSE_ACTIVE_SET,
                '["BTCUSDT"]',
                actor=GOVERNOR,
                rationale=rationale,
                evidence_refs=evidence,
            )
        ]
    )
    assert error.kinds == {IssueKind.EVIDENCE_REQUIRED}
    assert error.reason_codes == ("SYS.EVIDENCE_REQUIRED",)


@pytest.mark.parametrize("actor", [HUMAN, SYSTEM, ANALYST])
def test_class_a_is_written_only_by_the_named_ai_role(actor: ActorRef) -> None:
    error = refused([row(k.UNIVERSE_ACTIVE_SET, '["BTCUSDT"]', actor=actor, **GOOD_A)])
    assert error.kinds == {IssueKind.ACTOR_NOT_ALLOWED}


@pytest.mark.parametrize(
    "text",
    [
        "[]",
        '["btcusdt"]',
        '["BTC-USDT"]',
        '["BTCUSDT", "BTCUSDT"]',
        '"BTCUSDT"',
        "[1]",
        '["BTCUSDT "]',
    ],
)
def test_the_active_set_holds_distinct_upper_case_ascii_symbols(text: str) -> None:
    error = refused([row(k.UNIVERSE_ACTIVE_SET, text, actor=GOVERNOR, **GOOD_A)])
    assert error.kinds <= {IssueKind.INVALID_VALUE, IssueKind.WRONG_TYPE}


def test_an_ai_actor_needs_a_role_and_an_episode() -> None:
    with pytest.raises(ValueError, match="role and an episode"):
        ActorRef(kind=ActorKind.AI)
    with pytest.raises(ValueError, match="only an AI actor"):
        ActorRef(kind=ActorKind.HUMAN, role="RISK_GOVERNOR")


# --- version sequence (insert-only table) ------------------------------------------------------
def test_two_rows_with_one_version_refuse_the_start() -> None:
    rows = [row(k.SEC_KEYCHECK_INTERVAL_MIN, "15"), row(k.SEC_KEYCHECK_INTERVAL_MIN, "20")]
    assert refused(rows).kinds == {IssueKind.DUPLICATE_VERSION}


@pytest.mark.parametrize("versions", [[2], [1, 3], [2, 3], [1, 2, 4]])
def test_a_gap_in_the_versions_refuses_the_start(versions: list[int]) -> None:
    rows = [row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", version=v) for v in versions]
    assert refused(rows).kinds == {IssueKind.VERSION_GAP}


def test_a_superseded_row_is_still_held_to_the_actor_rules() -> None:
    """History is evidence: an AI write to a class H key is refused even when later overwritten."""
    rows = [
        row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", version=1, actor=GOVERNOR),
        row(k.SEC_KEYCHECK_INTERVAL_MIN, "30", version=2),
    ]
    assert refused(rows).kinds == {IssueKind.CLASS_VIOLATION}


def test_a_row_for_a_version_below_one_cannot_be_built() -> None:
    with pytest.raises(ValueError, match="greater than or equal to 1"):
        row(k.SEC_KEYCHECK_INTERVAL_MIN, "15", version=0)


# --- secrets never enter the configuration -----------------------------------------------
SECRET_LOOKING = [
    "A" * 64,  # a Binance key is 64 alphanumeric characters
    "k" * 41,
    "-----BEGIN PRIVATE KEY-----",
    "https://example.test/x?signature=abc",
    "Bearer abcdefgh12345678",
    "api_key=abc",
    "password: hunter2",
    "sk-" + "a" * 24,
]


@pytest.mark.parametrize("secret", SECRET_LOOKING)
def test_a_secret_looking_value_refuses_the_start_and_is_not_echoed(secret: str) -> None:
    error = refused([row(k.RUNTIME_HARNESS_IDENTITY, f'"{secret}"')])
    assert error.kinds == {IssueKind.CREDENTIAL_SHAPED}
    assert secret not in str(error)


def test_a_secret_inside_a_list_value_is_found() -> None:
    error = refused([row(k.TRIGGER_SESSION_FILTER_WINDOWS, f'["13:00-14:00", "{"B" * 50}"]')])
    assert IssueKind.CREDENTIAL_SHAPED in error.kinds


def test_a_secret_target_family_key_holds_a_name_not_a_value() -> None:
    reg = default_registry()
    key = reg.resolve("sec.target.binance_trade")
    name_row = row(key, '"binance_trade_key"')
    settings = build_settings(valid_bootstrap(), [name_row], registry=reg)
    assert settings.values["sec.target.binance_trade"] == "binance_trade_key"
    for bad in ('"' + "a" * 64 + '"', '"Has Space"', '"UPPER"', '""', "1"):
        assert refused([row(key, bad)]).kinds <= {
            IssueKind.CREDENTIAL_SHAPED,
            IssueKind.INVALID_VALUE,
            IssueKind.WRONG_TYPE,
        }


def test_no_configuration_value_in_the_defaults_looks_like_a_secret() -> None:
    from trader.config.secret_scan import tree_has_secret  # noqa: PLC0415

    settings = build_settings(valid_bootstrap())
    assert not tree_has_secret(dict(settings.values))


# --- contradictions between valid values ---------------------------------------------------------
# The Linux port (task L5, 2026-10-15): the AI tools always run under their own Linux account on
# the router, so the Step 1b rule "empty at L1, set at L2 and L3" left; both keys are always set
# and each has its own value rule. These tests replace the three isolation tests of Step 1b.
@pytest.mark.parametrize("level", ['"L1"', '"L2"', '"L3"'])
def test_every_isolation_level_takes_the_harness_account_and_directory(level: str) -> None:
    rows = [
        row(k.SEC_ISOLATION_LEVEL, level),
        row(k.RUNTIME_HARNESS_IDENTITY, '"harness"'),
        row(k.RUNTIME_HARNESS_ROOT, '"/srv/harness"'),
    ]
    settings = build_settings(valid_bootstrap(), rows)
    assert settings.get(k.SEC_ISOLATION_LEVEL).value == level.strip('"')
    assert settings.get(k.RUNTIME_HARNESS_IDENTITY) == "harness"


@pytest.mark.parametrize("level", ['"L1"', '"L2"', '"L3"'])
@pytest.mark.parametrize(
    ("key", "value"),
    [(k.RUNTIME_HARNESS_IDENTITY, '""'), (k.RUNTIME_HARNESS_ROOT, '""')],
    ids=["identity", "root"],
)
def test_an_empty_harness_account_or_directory_is_refused_at_every_level(
    level: str, key: Key[str], value: str
) -> None:
    error = refused([row(k.SEC_ISOLATION_LEVEL, level), row(key, value)])
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == [key.name]


@pytest.mark.parametrize(
    "name",
    ["root", "core", "portal", "deploy", "Trader", "1trader", "tr ader", "a" * 33, "trader$", "-x"],
)
def test_the_harness_account_is_a_linux_name_and_never_an_account_of_the_program(
    name: str,
) -> None:
    error = refused([row(k.RUNTIME_HARNESS_IDENTITY, json.dumps(name))])
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == [k.RUNTIME_HARNESS_IDENTITY.name]


@pytest.mark.parametrize("name", ["trader", "ai", "_harness", "harness-2", "a" * 32])
def test_a_portable_linux_account_name_is_accepted(name: str) -> None:
    settings = build_settings(
        valid_bootstrap(), [row(k.RUNTIME_HARNESS_IDENTITY, json.dumps(name))]
    )
    assert settings.get(k.RUNTIME_HARNESS_IDENTITY) == name


@pytest.mark.parametrize(
    "root", ["home/trader", "/home/trader/", "/home//trader", "/home/../trader", "/", "C:/x"]
)
def test_the_harness_root_is_an_absolute_canonical_directory(root: str) -> None:
    error = refused([row(k.RUNTIME_HARNESS_ROOT, json.dumps(root))])
    assert error.kinds == {IssueKind.INVALID_VALUE}
    assert [issue.key for issue in error.issues] == [k.RUNTIME_HARNESS_ROOT.name]


def test_no_bootstrap_directory_may_lie_in_the_configured_harness_root() -> None:
    """The bootstrap rule names /home/trader; the key may move the AI tools elsewhere, and the
    loader then holds the four directories out of that directory as well (Linux port, task L5)."""
    error = refused([row(k.RUNTIME_HARNESS_ROOT, '"/data"')])
    assert error.kinds == {IssueKind.CONTRADICTION}
    assert {issue.key for issue in error.issues} == {
        "paths.data_dir",
        "paths.backups_dir",
        "paths.logs_dir",
        "paths.run_dir",
    }
    one = refused([row(k.RUNTIME_HARNESS_ROOT, '"/data/logs"')])
    assert [issue.key for issue in one.issues] == ["paths.logs_dir"]
    elsewhere = build_settings(valid_bootstrap(), [row(k.RUNTIME_HARNESS_ROOT, '"/data2"')])
    assert elsewhere.get(k.RUNTIME_HARNESS_ROOT) == "/data2"  # a sibling name is not a parent


def test_a_session_filter_that_is_on_needs_a_window() -> None:
    assert refused([row(k.TRIGGER_SESSION_FILTER_ENABLED, "true")]).kinds == {
        IssueKind.CONTRADICTION
    }
    rows = [
        row(k.TRIGGER_SESSION_FILTER_ENABLED, "true"),
        row(k.TRIGGER_SESSION_FILTER_WINDOWS, '["13:00-21:00", "22:00-04:00"]'),
    ]
    settings = build_settings(valid_bootstrap(), rows)
    assert settings.get(k.TRIGGER_SESSION_FILTER_WINDOWS) == ("13:00-21:00", "22:00-04:00")


def test_windows_stay_strings_not_times() -> None:
    """The "13:00" problem of YAML 1.1: a window is a quoted string and stays one (UD-03)."""
    settings = build_settings(
        valid_bootstrap(), [row(k.TRIGGER_SESSION_FILTER_WINDOWS, '["13:00-21:00"]')]
    )
    (window,) = settings.get(k.TRIGGER_SESSION_FILTER_WINDOWS)
    assert type(window) is str
    assert window == "13:00-21:00"


# --- the live lock and the gates cannot be loosened by a row -------------------------------
@pytest.mark.parametrize("text", ["18", "1", "0", "21", "19.0", '"19"'])
def test_the_software_live_lock_cannot_be_lowered_or_replaced(text: str) -> None:
    assert refused([row(k.PHASE_LIVE_REQUIRES, text)]).kinds <= {
        IssueKind.INVALID_VALUE,
        IssueKind.WRONG_TYPE,
    }


@pytest.mark.parametrize("text", ["19", "20"])
def test_the_live_lock_may_be_kept_or_made_stricter(text: str) -> None:
    assert build_settings(valid_bootstrap(), [row(k.PHASE_LIVE_REQUIRES, text)]).get(
        k.PHASE_LIVE_REQUIRES
    ) == int(text)


@pytest.mark.parametrize("value", ["true", "false"])
def test_a_row_can_neither_pass_nor_fail_a_phase_gate(value: str) -> None:
    """SWSC-02: gate results are ``phase_gate`` rows, never config rows, in either direction.

    A row that says ``true`` must not be able to make a gate read as passed, and a row that says
    ``false`` is not "switching a gate off": both name a key that does not exist.
    """
    for phase, names in k.PHASE_EXIT_NAMES.items():
        for name in names:
            gate_row = raw_row(
                k.phase_exit_key_name(phase, name), value, key_class=KeyClass.H, type_name="bool"
            )
            error = refused([gate_row])
            assert error.kinds == {IssueKind.UNKNOWN_KEY}, name


def test_reserved_adapters_and_pending_providers_cannot_be_enabled_by_a_row() -> None:
    """The API-key adapters stay reserved; the providers of 2026-10-15 wait for their task (B13,
    B14; Kimi is approved by the user since 2026-10-23 but its adapter is B14) or the user's
    opt-in (B15) of the brain plan."""
    for name in (
        "gemini_api",
        "anthropic_api",
        "openai_api",
        "copilot_cli",
        "kimi_cli",
        "vibe_cli",
    ):
        key = default_registry().resolve(f"provider.{name}.enabled")
        assert refused([row(key, "true")]).kinds == {IssueKind.INVALID_VALUE}, name


@pytest.mark.parametrize("value", ["true", "false"])
def test_a_row_of_the_removed_deepseek_switch_names_no_key(value: str) -> None:
    """The user removed DeepSeek completely on 2026-10-23 (readme-answers): its switch is no
    longer a key, so a stored row of it fails closed like any unknown name, in either direction."""
    removed = raw_row("provider.dsh_cli.enabled", value, key_class=KeyClass.H, type_name="bool")
    assert refused([removed]).kinds == {IssueKind.UNKNOWN_KEY}


def test_a_human_row_enables_gemini() -> None:
    """The user's amendment of M§4 and M§80 (2026-10-15): Gemini is connected on his choice."""
    key = default_registry().resolve("provider.agy_cli.enabled")
    settings = build_settings(valid_bootstrap(), [row(key, "true")])
    assert settings.values["provider.agy_cli.enabled"] is True
    assert settings.version_of(key) == 1


def test_a_human_row_enables_grok_without_changing_its_default() -> None:
    """B13 permits the configured adapter; an account subscription is a later runtime check."""
    key = default_registry().resolve("provider.grok_cli.enabled")
    defaults = build_settings(valid_bootstrap(), [])
    assert defaults.values[key.name] is False
    settings = build_settings(valid_bootstrap(), [row(key, "true")])
    assert settings.values[key.name] is True
    assert settings.version_of(key) == 1


# --- promo.*: the user's promotion criteria, HUMAN rows only (brain plan B0) -------------------
def _promotion_key() -> Key[int]:
    return Key(
        name="promo.test.min_trades",
        cls=KeyClass.H,
        annotation=Annotated[int, Field(strict=True, ge=1)],
        type_name="int",
        default=with_default(100),
        source="test",
    )


@pytest.mark.parametrize(
    "actor", [GOVERNOR, ANALYST, SYSTEM], ids=["governor", "analyst", "system"]
)
def test_only_the_user_may_write_a_promotion_key(actor: ActorRef) -> None:
    """RULES-PRECEDENCE void rows 1 and 4: no AI approves the promotion policy, and no SYSTEM
    actor sets the user's criteria either (an AI or SYSTEM row is SYS.CLASS_VIOLATION)."""
    key = _promotion_key()
    error = refused([row(key, "50", actor=actor)], Registry([key]))
    assert error.kinds == {IssueKind.CLASS_VIOLATION}
    assert error.reason_codes == ("SYS.CLASS_VIOLATION",)
    assert len(error.issues) == 1


def test_a_human_row_sets_a_promotion_key() -> None:
    key = _promotion_key()
    settings = build_settings(valid_bootstrap(), [row(key, "50")], registry=Registry([key]))
    assert settings.get(key) == 50
    assert settings.version_of(key) == 1


def test_a_superseded_system_row_of_a_promotion_key_still_refuses_the_start() -> None:
    key = _promotion_key()
    rows = [row(key, "50", actor=SYSTEM), row(key, "60", version=2)]
    assert refused(rows, Registry([key])).kinds == {IssueKind.CLASS_VIOLATION}


# --- the namespaces only the user sets: one mechanism, one table (merge of 2026-10-16) -----------
def _human_only_key(prefix: str) -> Key[int]:
    return Key(
        name=f"{prefix}test.min_trades",
        cls=KeyClass.H,
        annotation=Annotated[int, Field(strict=True, ge=1)],
        type_name="int",
        default=with_default(100),
        source="test",
    )


@pytest.mark.parametrize("prefix", HUMAN_ROWS_ONLY_NAMESPACES)
@pytest.mark.parametrize(
    "actor", [GOVERNOR, ANALYST, SYSTEM], ids=["governor", "analyst", "system"]
)
def test_every_human_only_namespace_refuses_a_row_of_another_actor(
    prefix: str, actor: ActorRef
) -> None:
    """The hard limits (Phase 4 D-23) and the promotion criteria (brain B0) through the one flag
    ``NamespaceRule.human_rows_only``: an AI or SYSTEM row is SYS.CLASS_VIOLATION, once."""
    key = _human_only_key(prefix)
    error = refused([row(key, "50", actor=actor)], Registry([key]))
    assert error.kinds == {IssueKind.CLASS_VIOLATION}
    assert error.reason_codes == ("SYS.CLASS_VIOLATION",)
    assert len(error.issues) == 1


@pytest.mark.parametrize("prefix", HUMAN_ROWS_ONLY_NAMESPACES)
def test_every_human_only_namespace_takes_a_human_row(prefix: str) -> None:
    key = _human_only_key(prefix)
    settings = build_settings(valid_bootstrap(), [row(key, "50")], registry=Registry([key]))
    assert settings.get(key) == 50
    assert settings.version_of(key) == 1


def test_a_class_h_namespace_outside_the_table_still_takes_a_system_row() -> None:
    """The rule is the table's alone: ``paper.*`` (class H) keeps SYSTEM rows."""
    key = _human_only_key("paper.")
    settings = build_settings(
        valid_bootstrap(), [row(key, "50", actor=SYSTEM)], registry=Registry([key])
    )
    assert settings.get(key) == 50


# --- immutability -------------------------------------------------------------------------
def test_settings_are_immutable() -> None:
    settings: Settings = build_settings(valid_bootstrap())
    with pytest.raises(TypeError):
        settings.values["sec.isolation.level"] = "L3"  # type: ignore[index]
    with pytest.raises(AttributeError):
        settings.values = {}  # type: ignore[misc]
    with pytest.raises(TypeError):
        settings.versions["sec.isolation.level"] = 9  # type: ignore[index]


def test_a_custom_class_h_key_with_a_check_reports_its_own_text() -> None:
    key = Key(
        name="sec.test.even",
        cls=KeyClass.H,
        annotation=Annotated[int, Field(strict=True)],
        type_name="int",
        default=with_default(2),
        source="test",
        check=lambda v: None if v % 2 == 0 else "must be even",  # type: ignore[operator]
    )
    reg = Registry([key])
    error = refused([row(key, "3")], reg)
    assert error.issues[0].detail == "must be even"


# --- from a file on disk -------------------------------------------------------------------------
def test_load_settings_reads_the_bootstrap_file_and_applies_rows(tmp_path: Path) -> None:
    path = tmp_path / "bootstrap.toml"
    path.write_bytes(bootstrap_text().encode("utf-8"))
    settings = load_settings(path, [row(k.SEC_KEYCHECK_INTERVAL_MIN, "15")])
    assert settings.bootstrap.dashboard.port == 8765
    assert settings.get(k.SEC_KEYCHECK_INTERVAL_MIN) == 15


def test_load_settings_refuses_a_bad_bootstrap_before_looking_at_rows(tmp_path: Path) -> None:
    path = tmp_path / "bootstrap.toml"
    path.write_bytes(b"port = NO\n")
    with pytest.raises(ConfigError) as caught:
        load_settings(path, [row(k.SEC_KEYCHECK_INTERVAL_MIN, "15")])
    assert caught.value.kinds == {IssueKind.PARSE}


def test_load_settings_refuses_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_settings(tmp_path / "absent.toml")
    assert caught.value.kinds == {IssueKind.UNREADABLE}


def test_load_settings_refuses_bad_rows_after_a_good_bootstrap(tmp_path: Path) -> None:
    path = tmp_path / "bootstrap.toml"
    path.write_bytes(bootstrap_text().encode("utf-8"))
    with pytest.raises(ConfigError) as caught:
        load_settings(path, [raw_row("mystery.key", "1")])
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


def test_get_optional_returns_the_value_of_a_key_that_was_set() -> None:
    row_ = row(k.UNIVERSE_ACTIVE_SET, '["BTCUSDT"]', actor=GOVERNOR, **GOOD_A)
    settings = build_settings(valid_bootstrap(), [row_])
    assert settings.get_optional(k.UNIVERSE_ACTIVE_SET) == ("BTCUSDT",)
    assert settings.version_of(k.UNIVERSE_ACTIVE_SET) == 1


def test_a_huge_integer_or_a_deeply_nested_value_is_refused_not_a_crash() -> None:
    assert refused([row(k.SEC_KEYCHECK_INTERVAL_MIN, "1" * 5000)]).kinds == {
        IssueKind.MALFORMED_ROW
    }
    nested = "[" * 50_000 + "]" * 50_000
    assert refused([row(k.SEC_KEYCHECK_INTERVAL_MIN, nested)]).kinds == {IssueKind.MALFORMED_ROW}
