"""Adversarial review probes for P4 R0/R1 (review copy only, never in the real tree).

Every test asserts the SAFE outcome (refusal). A failing test is a planted case that was accepted.
"""

import json
from decimal import Decimal

import pytest

from tests.unit.config.support import ANALYST, GOVERNOR, HUMAN, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings, default_registry
from trader.config import keys as k
from trader.config.registry import NAMESPACE_RULES
from trader.config.rows import ActorRef
from trader.config.vocab import ActorKind, KeyClass
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet

REG = default_registry()
LIMIT_KEYS = [key for key in REG.keys if key.name.startswith("risk.limits.")]
BOOT = valid_bootstrap()


def _refused(rows, kind=None):
    with pytest.raises(ConfigError) as info:
        build_settings(BOOT, rows)
    if kind is not None:
        assert kind in {issue.kind for issue in info.value.issues}, info.value.issues
    return info.value


# --- AI reach: every tool and role named anywhere in NAMESPACE_RULES -----------------------------
TOOLS = sorted(
    {r.write_tool for r in NAMESPACE_RULES if r.write_tool}
    | {t for r in NAMESPACE_RULES for t in r.read_tools}
    | {"set_risk_limits", "get_risk_limits", ""}
)
ROLES = sorted({ro for r in NAMESPACE_RULES for ro in r.write_roles} | {"RISK_GOVERNOR", ""})


@pytest.mark.parametrize("key", LIMIT_KEYS, ids=lambda key: key.name)
def test_ai_write_and_read_refused_for_every_tool_and_role(key):
    for tool in TOOLS:
        with pytest.raises(ConfigError):
            REG.check_ai_read(key.name, tool=tool)
        for role in ROLES:
            with pytest.raises(ConfigError):
                REG.check_ai_write(key.name, tool=tool, role=role)
    with pytest.raises(ConfigError):
        REG.check_ai_read(key.name, tool=None)


@pytest.mark.parametrize("key", LIMIT_KEYS, ids=lambda key: key.name)
def test_rule_is_h_never_human_only(key):
    rule = REG.rule_for(key.name)
    assert rule is not None and rule.prefix == "risk.limits."
    assert key.cls is KeyClass.H
    assert rule.human_rows_only
    assert not rule.write_tool and not rule.read_tools and not rule.write_roles


# --- row actors ----------------------------------------------------------------------------------
OTHER_AI = ActorRef(kind=ActorKind.AI, role="FINAL_DECISION", episode_id="ep_x")


@pytest.mark.parametrize("actor", [GOVERNOR, ANALYST, OTHER_AI, SYSTEM], ids=str)
@pytest.mark.parametrize("key_class", [KeyClass.H, KeyClass.A, KeyClass.C])
def test_non_human_row_refused_even_with_a_forged_class(actor, key_class):
    _refused([row(k.RISK_MAX_LEVERAGE, "4", actor=actor, key_class=key_class)])


def test_system_v1_then_human_v2_refused():
    _refused(
        [
            row(k.RISK_MAX_LEVERAGE, "4", actor=SYSTEM, version=1),
            row(k.RISK_MAX_LEVERAGE, "3", actor=HUMAN, version=2),
        ],
        IssueKind.CLASS_VIOLATION,
    )


def test_human_v1_then_ai_v2_refused():
    _refused(
        [
            row(k.RISK_MAX_LEVERAGE, "4", actor=HUMAN, version=1),
            row(k.RISK_MAX_LEVERAGE, "5", actor=GOVERNOR, version=2),
        ],
        IssueKind.CLASS_VIOLATION,
    )


def test_human_rows_with_a_gap_or_duplicate_refused():
    _refused([row(k.RISK_MAX_LEVERAGE, "4", version=2)])
    _refused([row(k.RISK_MAX_LEVERAGE, "4", version=1), row(k.RISK_MAX_LEVERAGE, "3", version=1)])


@pytest.mark.parametrize(
    "name",
    [
        "Risk.limits.max_leverage",
        "risk.limits.max_leverage ",
        " risk.limits.max_leverage",
        "risk.limits..max_leverage",
        "risk.limits.max_leverage.",
        "risk.limits.MAX_LEVERAGE",
        "risk.limits.max_leveragе",  # Cyrillic e
        "risk.limits.family.CRYPTO_PERPETUAL.max_leverage",
        "risk.limits.family.unknown.max_leverage",
        "risk.limits.family.crypto_perpetual.max_risk_per_trade_fraction",
        "risk.limits.max_total_loss_fraction",
        "risk.limits.working.max_leverage",
        "risk.limit.max_leverage",
        "risk.limits",
    ],
)
def test_lookalike_names_refused(name):
    with pytest.raises(ConfigError):
        REG.resolve(name)
    with pytest.raises(ConfigError):
        REG.check_ai_write(name, tool="set_active_universe", role="RISK_GOVERNOR")


# --- values --------------------------------------------------------------------------------------
SHARE = k.RISK_MAX_RISK_PER_TRADE_FRACTION
BAD_DECIMAL = [
    "NaN", "Infinity", "-Infinity", '"NaN"', '"Infinity"', '"inf"', '"-inf"', '"sNaN"',
    '"unlimited"', '"none"', "null", "true", "false", "0.005", "1", '"1e-3"', '"5E-3"',
    '"0"', '"0.0"', '"-0"', '"-0.005"', '"1.0000000001"', '"2"', '""', '" 0.005"',
    '"0.005 "', '"0.005\\n"', '"+0.005"', '".005"', '"0,005"', '"0x1"', '"1_0"',
    '"٠.٠٠٥"', '"０.005"', '["0.005"]', '{"v": "0.005"}',
]  # fmt: skip


@pytest.mark.parametrize("value", BAD_DECIMAL)
def test_share_values_refused(value):
    _refused([row(SHARE, value)])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (k.RISK_KELLY_FRACTION, '"0.5000000001"'),
        (k.RISK_KELLY_FRACTION, '"1"'),
        (k.RISK_MIN_LIQ_BUFFER_RATIO, '"1"'),
        (k.RISK_MIN_LIQ_BUFFER_RATIO, '"0.9"'),
        (k.RISK_MAX_GROSS_EXPOSURE_FRACTION, '"125.0000001"'),
        (k.RISK_MAX_GROSS_EXPOSURE_FRACTION, '"0"'),
        (k.RISK_MIN_LIQ_SIGMA_MULTIPLE, '"0"'),
        (k.RISK_MIN_LIQ_SIGMA_MULTIPLE, '"-4"'),
        (k.RISK_MIN_QUOTE_VOLUME_24H, '"0"'),
        (k.RISK_MIN_QUOTE_VOLUME_24H, '"-1"'),
        (k.FAMILY_MAX_SPREAD_KEYS[0], '"0"'),
        (k.FAMILY_MAX_SPREAD_KEYS[0], '"-15"'),
    ],
)
def test_edges_refused(key, value):
    _refused([row(key, value)])


BAD_INT = ["0", "-1", "1.0", "5.0", "true", "null", '"5"', "NaN", "Infinity", "1e2",
           "9007199254740992", "1" + "0" * 400, "[5]"]  # fmt: skip


@pytest.mark.parametrize("value", BAD_INT)
@pytest.mark.parametrize(
    "key",
    [k.RISK_MAX_LEVERAGE, k.RISK_MAX_OPEN_POSITIONS, k.RISK_MAX_CONSECUTIVE_LOSSES,
     k.FAMILY_MAX_LEVERAGE_KEYS[0]],
    ids=lambda key: key.name,
)  # fmt: skip
def test_int_values_refused(key, value):
    _refused([row(key, value)])


@pytest.mark.parametrize("value", ["126", "1000"])
def test_leverage_above_125_refused(value):
    _refused([row(k.RISK_MAX_LEVERAGE, value)])
    _refused([row(k.FAMILY_MAX_LEVERAGE_KEYS[0], value)])


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (k.RISK_ALLOWED_FAMILIES, "[]"),
        (k.RISK_ALLOWED_FAMILIES, '["UNKNOWN"]'),
        (k.RISK_ALLOWED_FAMILIES, '["CRYPTO_PERPETUAL","CRYPTO_PERPETUAL"]'),
        (k.RISK_ALLOWED_FAMILIES, '["crypto_perpetual"]'),
        (k.RISK_ALLOWED_FAMILIES, '"CRYPTO_PERPETUAL"'),
        (k.RISK_ALLOWED_FAMILIES, "null"),
        (k.RISK_ALLOWED_FAMILIES, '["SPOT"]'),
        (k.RISK_ALLOWED_MARGIN_TYPES, "[]"),
        (k.RISK_ALLOWED_MARGIN_TYPES, '["ISOLATED","ISOLATED"]'),
        (k.RISK_ALLOWED_MARGIN_TYPES, '["isolated"]'),
        (k.RISK_ALLOWED_MARGIN_TYPES, '["CROSS"]'),
        (k.RISK_ALLOWED_MARGIN_TYPES, '["UNKNOWN"]'),
        (k.RISK_DRAWDOWN_BREACH_ACTION, '"flatten"'),
        (k.RISK_DRAWDOWN_BREACH_ACTION, '"NONE"'),
        (k.RISK_DRAWDOWN_BREACH_ACTION, "null"),
        (k.RISK_TRADFI_CLOSED_SESSION_ENTRIES, "0"),
        (k.RISK_TRADFI_CLOSED_SESSION_ENTRIES, '"false"'),
        (k.RISK_TRADFI_CLOSED_SESSION_ENTRIES, "null"),
    ],
)
def test_list_enum_bool_refused(key, value):
    _refused([row(key, value)])


def test_duplicate_object_keys_and_long_text_refused():
    _refused([row(SHARE, '"0.00' + "0" * 70000 + '1"')])


# --- unlimited values inside the technical ranges -------------------------------------------------
@pytest.mark.parametrize(
    ("key", "value"),
    [
        (k.FAMILY_MAX_SPREAD_KEYS[0], '"1000000000000"'),
        (k.RISK_MAX_OPEN_POSITIONS, "9007199254740991"),
        (k.RISK_AI_INVALID_TRIP_COUNT, "9007199254740991"),
        (k.RISK_ENGINE_FAULT_TRIP_COUNT, "9007199254740991"),
        (k.RISK_DATA_OUTAGE_TRIP_S, "9007199254740991"),
        (k.RISK_MAX_CONSECUTIVE_LOSSES, "9007199254740991"),
    ],
)
def test_effectively_unlimited_values(key, value):
    _refused([row(key, value)])


# --- consistency rules via HUMAN rows ------------------------------------------------------------
@pytest.mark.parametrize(
    "rows",
    [
        [row(k.RISK_PROBE_RISK_FRACTION, '"0.003"')],
        [row(k.RISK_DAILY_LOSS_FRACTION, '"0.2"')],
        [row(k.RISK_MAX_NET_EXPOSURE_FRACTION, '"2"')],
        [row(k.RISK_MAX_GROSS_EXPOSURE_FRACTION, '"4"')],
        [row(k.FAMILY_MAX_LEVERAGE_KEYS[0], "6")],
        [row(k.DATA_MAX_AGE_DEPTH_SNAPSHOT_MS, "6000")],
    ],
)
def test_contradictions_refused(rows):
    _refused(rows, IssueKind.CONTRADICTION)


# --- the L0 limit set: partial, contradictory and status-forged sets -----------------------------
def _defaults():
    return build_settings(BOOT).values


def test_l0_partial_set_refused():
    values = {n: v for n, v in _defaults().items() if n != "risk.limits.max_leverage"}
    with pytest.raises(ValueError):
        RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("risk.limits.max_risk_per_trade_fraction", Decimal("NaN")),
        ("risk.limits.max_risk_per_trade_fraction", Decimal("Infinity")),
        ("risk.limits.max_risk_per_trade_fraction", Decimal("-0.01")),
        ("risk.limits.max_risk_per_trade_fraction", 0.005),
        ("risk.limits.max_risk_per_trade_fraction", "1e-3"),
        ("risk.limits.max_leverage", True),
        ("risk.limits.max_leverage", 5.0),
        ("risk.limits.max_leverage", 0),
        ("risk.limits.max_open_positions", -1),
        ("risk.limits.allowed_families", ()),
    ],
)
def test_l0_bad_values_refused(name, value):
    values = dict(_defaults())
    values[name] = value
    with pytest.raises(ValueError):
        RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)


def test_l0_unknown_limit_key_refused():
    values = dict(_defaults())
    values["risk.limits.max_total_loss_fraction"] = Decimal("0.3")
    with pytest.raises(ValueError):
        RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("risk.limits.probe_risk_fraction", Decimal("0.9")),  # rule 1
        ("risk.limits.daily_loss_fraction", Decimal("0.5")),  # rule 3
        ("risk.limits.max_net_exposure_fraction", Decimal("100")),  # rule 7
        ("risk.limits.family.crypto_perpetual.max_leverage", 125),  # rule 9
    ],
)
def test_l0_contradictory_set_refused(name, value):
    values = dict(_defaults())
    values[name] = value
    with pytest.raises(ValueError):
        RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)


def test_l0_record_with_contradiction_refused():
    good = RiskLimitSet.from_values(_defaults(), status=LimitSetStatus.USER_SET)
    values = good.to_values()
    values["risk.limits.daily_loss_fraction"] = Decimal("0.5")
    forged = RiskLimitSet.model_construct(**{**good.__dict__})  # noqa: F841
    record = json.loads(json.dumps(good.to_record()))
    record["limits"]["risk.limits.daily_loss_fraction"] = "0.5"
    rebuilt = RiskLimitSet.from_values(
        {kk: v for kk, v in record["limits"].items()}, status=LimitSetStatus.USER_SET
    )
    record["limit_set_hash"] = rebuilt.content_hash
    with pytest.raises(ValueError):
        RiskLimitSet.from_record(record)


def test_l0_record_status_is_bound_by_its_hash():
    good = RiskLimitSet.from_values(_defaults(), status=LimitSetStatus.REGISTRY_DEFAULT)
    record = json.loads(json.dumps(good.to_record()))
    record["status"] = "LIVE_CONFIRMED"
    with pytest.raises(ValueError):
        RiskLimitSet.from_record(record)


def test_l0_equal_numbers_give_equal_hashes():
    values = dict(_defaults())
    a = RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)
    values["risk.limits.max_margin_fraction"] = Decimal("0.6")  # default is "0.60"
    b = RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)
    assert a.content_hash == b.content_hash


def test_l0_chain_record_hash_field_matches_its_set():
    from trader_domain.risk_records import GENESIS_HASH, RecordKind, RiskLimitSetRecord, verify_chain

    confirmed = RiskLimitSet.from_values(_defaults(), status=LimitSetStatus.USER_SET)
    values = confirmed.to_values()
    values["risk.limits.max_leverage"] = 50
    looser = RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)
    record = RiskLimitSetRecord(
        record_kind=RecordKind.RISK_LIMIT_SET,
        prev_hash=GENESIS_HASH,
        at_utc_ns=1,
        limit_set_hash=confirmed.content_hash,  # claims the confirmed hash
        limit_set=looser.to_record(),  # carries the looser set
    ).sealed()
    verify_chain([record])
    assert RiskLimitSet.from_record(record.limit_set).max_leverage == 50
    pytest.fail("a sealed chain record names one hash and carries a different (looser) set")
