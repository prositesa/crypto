"""The limit set, its hash, its tighter direction and the method constants (plan task R2).

The values come from the registry defaults (``tests/unit/risk/support.py``). The expected
direction of every key is typed in below from the plan (task R2, ``tighter_or_equal``): smaller
is tighter for caps and counts; larger for the ``min_*`` keys, the delivery and pre-close cutoffs,
the listing cooldown and the loss-velocity window (a longer window sees more of a fall); a subset
for the allowed lists; false for the closed-session permission; FLATTEN before BLOCK_ONLY. The hash
oracle is ``json`` and ``hashlib`` over sorted keys; the EWMA oracle is exact ``Fraction`` power.
"""

import hashlib
import json
import math
from collections.abc import Mapping
from decimal import Context, Decimal
from fractions import Fraction
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.risk.strategies import LimitDraw, limit_values
from tests.unit.risk.support import (
    LIMIT_VALUES,
    METHOD_VALUES,
    PER_TRADE_KEY,
    REGISTRY_VALUES,
    fresh_market,
    make_limits,
    make_method,
)
from trader.config.consistency import check_consistency
from trader.config.keys import RISK_INV_KEYS, RISK_LIMIT_KEYS
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType
from trader_domain.market_quality import entry_gate_open
from trader_domain.risk_limits import (
    LIMIT_DIRECTIONS,
    LIMIT_KEYS,
    LIMIT_LABEL,
    METHOD_KEYS,
    DrawdownAction,
    LimitDirection,
    LimitSetStatus,
    RiskLimitSet,
    RiskMethod,
    ewma_lambda_for,
    limit_set_record,
    looser_keys,
    tighter_or_equal,
)
from trader_domain.risk_records import RecordIntegrityError

EXACT: Final = Context(prec=60)
PLAN_LABEL: Final = "proposed default, not financial advice, to be calibrated"
HIGHER_IS_TIGHTER: Final = frozenset(
    {
        "min_liq_buffer_ratio",
        "min_liq_sigma_multiple",
        "min_liq_distance_fraction",
        "min_time_to_delivery_s",
        "tradfi_pre_close_cutoff_s",
        "loss_velocity_window_s",
        "min_quote_volume_24h",
        "new_listing_cooldown_hours",
    }
)
SUBSET_IS_TIGHTER: Final = frozenset({"allowed_families", "allowed_margin_types"})
FALSE_IS_TIGHTER: Final = frozenset({"tradfi_closed_session_entries"})
FLATTEN_IS_TIGHTER: Final = frozenset({"drawdown_breach_action"})
SHARE_KEY: Final = "risk.limits.max_drawdown_fraction"


def _name(key: str) -> str:
    """The limit name of a key: ``max_leverage`` of ``risk.limits.family.<f>.max_leverage``."""
    return key.rsplit(".", 1)[-1]


def _expected(key: str) -> LimitDirection:
    name = _name(key)
    if name in HIGHER_IS_TIGHTER:
        return LimitDirection.HIGHER_IS_TIGHTER
    if name in SUBSET_IS_TIGHTER:
        return LimitDirection.SUBSET_IS_TIGHTER
    if name in FALSE_IS_TIGHTER:
        return LimitDirection.FALSE_IS_TIGHTER
    if name in FLATTEN_IS_TIGHTER:
        return LimitDirection.FLATTEN_IS_TIGHTER
    return LimitDirection.LOWER_IS_TIGHTER


def _step(value: object, *, up: bool) -> object:
    """``value`` doubled or halved (a decimal), one more or one less (an int)."""
    if isinstance(value, Decimal):
        two = Decimal(2)
        return EXACT.multiply(value, two) if up else EXACT.divide(value, two)
    assert isinstance(value, int)
    return value + 1 if up else value - 1


def _consistent(key: str, value: object) -> bool:
    return check_consistency({**REGISTRY_VALUES, key: value}) == []


def _loose_and_tight(key: str) -> tuple[object, object]:
    """Two values of ``key`` (oracle): the first allows more than the second.

    Both keep the set consistent (rules 1 to 9 hold in every limit set): the default and a value
    one step tighter, or, where the default already sits on an ordering (a family risk cap equal
    to the risk per trade, the leverage cap equal to a family's), a value one step looser and the
    default.
    """
    value = LIMIT_VALUES[key]
    name = _name(key)
    if name == "allowed_families":
        return value, (ContractFamily.CRYPTO_PERPETUAL,)
    if name == "allowed_margin_types":
        return (MarginType.ISOLATED, MarginType.CROSSED), (MarginType.ISOLATED,)
    if name in FALSE_IS_TIGHTER:
        return True, False
    if name in FLATTEN_IS_TIGHTER:
        return DrawdownAction.BLOCK_ONLY, DrawdownAction.FLATTEN
    higher = name in HIGHER_IS_TIGHTER
    tighter = _step(value, up=higher)
    if _consistent(key, tighter):
        return value, tighter
    looser = _step(value, up=not higher)
    assert _consistent(key, looser), key
    return looser, value


def _canonical(value: object) -> object:
    """The oracle's JSON form of a limit value."""
    if isinstance(value, Decimal):
        text = format(value, "f")
        return (text.rstrip("0").rstrip(".") if "." in text else text) or "0"
    if isinstance(value, tuple):
        return [str(item) for item in value]
    if isinstance(value, bool | int):
        return value
    return str(value)


def _oracle_hash(values: Mapping[str, object]) -> str:
    limits = {key: _canonical(values[key]) for key in LIMIT_VALUES}
    text = json.dumps({"v": 1, "limits": limits}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


# --- the keys ------------------------------------------------------------------------------------


def test_the_set_holds_exactly_the_registered_hard_limits() -> None:
    assert set(LIMIT_KEYS) == {key.name for key in RISK_LIMIT_KEYS}
    assert len(LIMIT_KEYS) == len(set(LIMIT_KEYS)) == len(RISK_LIMIT_KEYS)


def test_a_direction_exists_for_every_key_and_for_nothing_else() -> None:
    assert set(LIMIT_DIRECTIONS) == set(LIMIT_KEYS)


@pytest.mark.parametrize("key", LIMIT_KEYS)
def test_the_direction_of_every_key_is_the_plans(key: str) -> None:
    assert LIMIT_DIRECTIONS[key] is _expected(key)


@pytest.mark.parametrize("key", LIMIT_KEYS)
def test_a_tighter_value_of_one_key_is_tighter_and_never_looser(key: str) -> None:
    loose, tight = _loose_and_tight(key)
    reference = make_limits({key: loose})
    tighter = make_limits({key: tight})
    assert tighter_or_equal(tighter, reference)
    assert not tighter_or_equal(reference, tighter)
    assert looser_keys(reference, tighter) == (key,)
    assert looser_keys(tighter, reference) == ()
    assert tighter.content_hash != reference.content_hash


def test_a_set_is_tighter_or_equal_to_itself() -> None:
    limits = make_limits()
    assert tighter_or_equal(limits, limits)
    assert looser_keys(limits, limits) == ()
    # every boolean at its looser value is still equal to itself (True vs True is not looser)
    allowing = make_limits({"risk.limits.tradfi_closed_session_entries": True})
    assert tighter_or_equal(allowing, allowing)
    assert looser_keys(allowing, allowing) == ()


# --- building the set ----------------------------------------------------------------------------


def test_the_registry_defaults_build_a_set_and_other_namespaces_are_ignored() -> None:
    limits = RiskLimitSet.from_values(REGISTRY_VALUES, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert limits == make_limits()
    assert limits.to_values() == dict(LIMIT_VALUES)
    assert (
        limits.family_limits(ContractFamily.TRADIFI_PERPETUAL).max_leverage
        == (LIMIT_VALUES["risk.limits.family.tradifi_perpetual.max_leverage"])
    )


def test_a_missing_key_is_named_and_nothing_is_defaulted() -> None:
    values = dict(LIMIT_VALUES)
    del values["risk.limits.max_open_positions"]
    with pytest.raises(ValueError, match=r"risk\.limits\.max_open_positions"):
        RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)


def test_collateral_allowance_is_required_hashed_and_independent_of_other_caps() -> None:
    key = "risk.limits.max_coin_collateral_fraction"
    baseline = make_limits()
    changed = make_limits({key: Decimal(10)})
    assert changed.max_coin_collateral_fraction == Decimal(10)
    assert changed.content_hash != baseline.content_hash
    assert RiskLimitSet.from_record(changed.to_record()) == changed
    assert {
        name for name in LIMIT_KEYS if baseline.to_values()[name] != changed.to_values()[name]
    } == {key}
    values = dict(LIMIT_VALUES)
    del values[key]
    with pytest.raises(ValueError, match=r"risk\.limits\.max_coin_collateral_fraction"):
        RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)


def test_an_unknown_hard_limit_is_refused() -> None:
    with pytest.raises(ValueError, match=r"risk\.limits\.max_weekly_loss_fraction"):
        make_limits({"risk.limits.max_weekly_loss_fraction": Decimal("0.05")})


def test_unknown_is_not_a_family_a_limit_can_name() -> None:
    with pytest.raises(ValueError, match="UNKNOWN"):
        make_limits().family_limits(ContractFamily.UNKNOWN)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (SHARE_KEY, Decimal(0)),
        (SHARE_KEY, Decimal("1.0000001")),
        (SHARE_KEY, Decimal("NaN")),
        (SHARE_KEY, 0.1),
        (SHARE_KEY, 1),
        (SHARE_KEY, True),
        ("risk.limits.kelly_fraction", Decimal("0.5000001")),
        ("risk.limits.max_gross_exposure_fraction", Decimal("125.1")),
        ("risk.limits.max_coin_collateral_fraction", Decimal(0)),
        ("risk.limits.max_coin_collateral_fraction", Decimal("10.0000001")),
        ("risk.limits.max_coin_collateral_fraction", Decimal("NaN")),
        ("risk.limits.max_coin_collateral_fraction", Decimal("Infinity")),
        ("risk.limits.max_coin_collateral_fraction", 1),
        ("risk.limits.max_coin_collateral_fraction", 0.5),
        ("risk.limits.max_coin_collateral_fraction", True),
        ("risk.limits.max_leverage", 126),
        ("risk.limits.max_leverage", 0),
        ("risk.limits.family.coin_m_delivery.max_leverage", 126),
        ("risk.limits.min_liq_buffer_ratio", Decimal(1)),
        ("risk.limits.max_open_positions", 0),
        ("risk.limits.max_open_positions", True),
        ("risk.limits.min_quote_volume_24h", Decimal(0)),
        ("risk.limits.tradfi_closed_session_entries", 1),
        ("risk.limits.drawdown_breach_action", "flatten"),
        ("risk.limits.allowed_families", ()),
        ("risk.limits.allowed_families", (ContractFamily.UNKNOWN,)),
        ("risk.limits.allowed_families", (ContractFamily.CRYPTO_PERPETUAL,) * 2),
        ("risk.limits.allowed_margin_types", (MarginType.UNKNOWN,)),
    ],
)
def test_a_value_outside_the_technical_range_is_refused(key: str, value: object) -> None:
    with pytest.raises(ValidationError):
        make_limits({key: value})


MARGIN_BUDGET_AT_MOST: Final = {
    "risk.limits.max_leverage": 125,
    "risk.limits.max_margin_fraction": Decimal(1),
}
"""The largest margin budget: a gross cap of 125 is consistent only with it (rule 8)."""


@pytest.mark.parametrize(
    ("key", "value", "with_keys"),
    [
        (SHARE_KEY, Decimal(1), {}),
        ("risk.limits.kelly_fraction", Decimal("0.5"), {}),
        ("risk.limits.max_gross_exposure_fraction", Decimal(125), MARGIN_BUDGET_AT_MOST),
        ("risk.limits.max_coin_collateral_fraction", Decimal(10), {}),
        ("risk.limits.max_coin_collateral_fraction", Decimal("0.0000001"), {}),
        ("risk.limits.max_leverage", 125, {}),
        ("risk.limits.min_liq_buffer_ratio", Decimal("1.0001"), {}),
    ],
)
def test_the_edges_of_the_technical_range_are_accepted(
    key: str, value: object, with_keys: Mapping[str, object]
) -> None:
    assert make_limits({**with_keys, key: value}).to_values()[key] == value


def test_the_allowed_lists_are_stored_in_enumeration_order() -> None:
    key = "risk.limits.allowed_families"
    one = make_limits({key: (ContractFamily.COIN_M_DELIVERY, ContractFamily.CRYPTO_PERPETUAL)})
    other = make_limits({key: (ContractFamily.CRYPTO_PERPETUAL, ContractFamily.COIN_M_DELIVERY)})
    assert one.allowed_families == (ContractFamily.CRYPTO_PERPETUAL, ContractFamily.COIN_M_DELIVERY)
    assert one.content_hash == other.content_hash


# --- the hash ------------------------------------------------------------------------------------


def test_the_hash_is_the_sha256_of_the_sorted_canonical_values() -> None:
    assert make_limits().content_hash == _oracle_hash(LIMIT_VALUES)


def test_the_hash_does_not_depend_on_the_order_of_the_keys() -> None:
    reversed_values = dict(reversed(list(LIMIT_VALUES.items())))
    built = RiskLimitSet.from_values(reversed_values, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert built.content_hash == make_limits().content_hash


def test_the_hash_names_the_numbers_not_their_spelling_or_the_status() -> None:
    value = LIMIT_VALUES[SHARE_KEY]
    assert isinstance(value, Decimal)
    padded = Decimal(format(value, "f") + "000")
    assert make_limits({SHARE_KEY: padded}).content_hash == make_limits().content_hash
    confirmed = make_limits(status=LimitSetStatus.LIVE_CONFIRMED)
    assert confirmed.content_hash == make_limits().content_hash


def test_the_record_reads_back_and_a_changed_value_is_detected() -> None:
    limits = make_limits(status=LimitSetStatus.USER_SET)
    record = limits.to_record()
    assert RiskLimitSet.from_record(record) == limits
    assert record["label"] == PLAN_LABEL
    values = record["limits"]
    assert isinstance(values, dict)
    tampered = {**record, "limits": {**values, SHARE_KEY: "0.5"}}
    with pytest.raises(RecordIntegrityError):
        RiskLimitSet.from_record(tampered)
    with pytest.raises(ValueError, match="version"):
        RiskLimitSet.from_record({**record, "v": 2})


def _oracle_object_hash(record: Mapping[str, object]) -> str:
    body = {key: value for key, value in record.items() if key != "object_hash"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _json_copy(record: Mapping[str, object]) -> dict[str, Any]:
    """The record as a store would hand it back: plain JSON data, freely editable."""
    copied = json.loads(json.dumps(record))
    assert isinstance(copied, dict)
    return copied


def test_the_object_hash_covers_the_status_the_label_and_the_values() -> None:
    record = make_limits(status=LimitSetStatus.USER_SET).to_record()
    assert set(record) == {"v", "status", "label", "limit_set_hash", "limits", "object_hash"}
    assert record["object_hash"] == _oracle_object_hash(record)
    assert record["limit_set_hash"] == _oracle_hash(LIMIT_VALUES)


@pytest.mark.parametrize(
    ("member", "value"),
    [
        ("status", LimitSetStatus.LIVE_CONFIRMED.value),
        ("status", LimitSetStatus.USER_SET.value),
    ],
)
def test_a_status_edited_in_a_stored_set_is_refused(member: str, value: str) -> None:
    """Review finding F2: a REGISTRY_DEFAULT object whose status was edited (to LIVE_CONFIRMED
    above all) no longer gives its object hash. A status alone never opens LIVE (plan D-15)."""
    record = _json_copy(make_limits().to_record())
    assert RiskLimitSet.from_record(record) == make_limits()
    record[member] = value
    with pytest.raises(RecordIntegrityError, match="object hash"):
        RiskLimitSet.from_record(record)


@pytest.mark.parametrize("edit", ["label", "no_object_hash", "extra_member"])
def test_a_set_object_with_another_label_or_shape_is_refused(edit: str) -> None:
    record = _json_copy(make_limits().to_record())
    if edit == "label":
        record["label"] = "confirmed"
    elif edit == "no_object_hash":
        del record["object_hash"]
    else:
        record["note"] = "x"
    with pytest.raises(ValueError, match="not a limit set record") as caught:
        RiskLimitSet.from_record(record)
    assert not isinstance(caught.value, RecordIntegrityError)


def test_a_set_object_with_the_object_hash_of_another_set_is_refused() -> None:
    record = _json_copy(make_limits().to_record())
    other = make_limits(status=LimitSetStatus.USER_SET).to_record()
    record["object_hash"] = other["object_hash"]
    with pytest.raises(RecordIntegrityError, match="object hash"):
        RiskLimitSet.from_record(record)


def test_the_chain_record_of_a_set_is_sealed() -> None:
    limits = make_limits()
    record = limit_set_record(limits, prev_hash="0" * 64, at_utc_ns=1)
    record.verify()
    assert record.limit_set_hash == limits.content_hash
    assert RiskLimitSet.from_record(record.limit_set) == limits


def test_the_live_summary_shows_the_m77_numbers_of_the_set() -> None:
    limits = make_limits()
    summary = limits.live_summary()
    assert summary.risk_per_trade_fraction == limits.max_risk_per_trade_fraction
    assert summary.max_exposure_fraction == limits.max_gross_exposure_fraction
    assert summary.leverage_cap == limits.max_leverage
    assert summary.daily_loss_fraction == limits.daily_loss_fraction
    assert summary.limit_set_hash == limits.content_hash
    assert summary.status is LimitSetStatus.REGISTRY_DEFAULT
    assert summary.label == LIMIT_LABEL == PLAN_LABEL


# --- the ordering rules hold in every set (review finding F1) -------------------------------------

CONTRADICTIONS: Final = {
    # (key, value, the rule and the key it is compared with): the review's probes, typed in
    "probe-above-initial": (
        "risk.limits.probe_risk_fraction", Decimal("0.9"), 1, "risk.limits.initial_risk_fraction",
    ),
    "daily-above-drawdown": (
        "risk.limits.daily_loss_fraction", Decimal("0.5"), 3, "risk.limits.max_drawdown_fraction",
    ),
    "net-above-gross": (
        "risk.limits.max_net_exposure_fraction", Decimal(100), 7,
        "risk.limits.max_gross_exposure_fraction",
    ),
    "family-leverage-above-cap": (
        "risk.limits.family.crypto_perpetual.max_leverage", 125, 9, "risk.limits.max_leverage",
    ),
    # Just beyond the registry's leverage 50 x margin 0.60 = 30 (RISK-LIMITS-USER-20261127).
    "gross-beyond-margin-budget": (
        "risk.limits.max_gross_exposure_fraction", Decimal("30.000000001"), 8,
        "risk.limits.max_leverage",
    ),
}  # fmt: skip


@pytest.mark.parametrize("case", list(CONTRADICTIONS))
def test_a_contradictory_set_is_refused_and_the_message_names_the_key(case: str) -> None:
    key, value, rule, other = CONTRADICTIONS[case]
    values = {**REGISTRY_VALUES, key: value}
    for status in LimitSetStatus:
        with pytest.raises(ValidationError) as caught:
            RiskLimitSet.from_values(values, status=status)
        text = str(caught.value)
        assert f"rule {rule} of the hard limits: {key} must not exceed {other}" in text


def test_a_contradictory_set_cannot_be_validated_from_its_fields_either() -> None:
    fields = make_limits().model_dump()
    fields["daily_loss_fraction"] = Decimal("0.5")
    with pytest.raises(ValidationError, match=r"risk\.limits\.daily_loss_fraction"):
        RiskLimitSet.model_validate(fields)


def test_a_stored_contradictory_set_with_recomputed_hashes_is_refused() -> None:
    """Review finding F1: a record whose daily loss was raised above the drawdown limit and whose
    two hashes were recomputed passes every hash check; the ordering rule refuses it."""
    record = _json_copy(make_limits(status=LimitSetStatus.USER_SET).to_record())
    limits = record["limits"]
    assert isinstance(limits, dict)
    limits["risk.limits.daily_loss_fraction"] = "0.5"
    record["limit_set_hash"] = hashlib.sha256(
        json.dumps({"v": 1, "limits": limits}, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    record["object_hash"] = _oracle_object_hash(record)
    with pytest.raises(ValidationError, match=r"rule 3 .*risk\.limits\.daily_loss_fraction"):
        RiskLimitSet.from_record(record)


def test_a_set_on_every_ordering_edge_is_accepted() -> None:
    """Equal is allowed: every ordering of rules 1 to 7 and 9 met with equality, and rule 8 met
    exactly (gross = leverage x margin), gives a set."""
    per_trade = Decimal("0.01")
    edge = {
        "risk.limits.probe_risk_fraction": per_trade,
        "risk.limits.initial_risk_fraction": per_trade,
        PER_TRADE_KEY: per_trade,
        "risk.limits.max_cluster_risk_fraction": per_trade,
        "risk.limits.max_open_risk_fraction": per_trade,
        "risk.limits.daily_loss_fraction": per_trade,
        "risk.limits.max_drawdown_fraction": per_trade,
        "risk.limits.max_position_stress_fraction": per_trade,
        "risk.limits.max_stress_loss_fraction": per_trade,
        "risk.limits.max_portfolio_cvar_fraction": per_trade,
        "risk.limits.max_position_notional_fraction": Decimal(3),
        "risk.limits.max_net_exposure_fraction": Decimal(3),
        "risk.limits.max_gross_exposure_fraction": Decimal(3),
        "risk.limits.max_leverage": 5,
        "risk.limits.max_margin_fraction": Decimal("0.6"),
        **{key: per_trade for key in LIMIT_KEYS if key.endswith(".max_risk_fraction")},
        **{key: 5 for key in LIMIT_KEYS if key.startswith("risk.limits.family.")
           and key.endswith(".max_leverage")},
    }  # fmt: skip
    limits = RiskLimitSet.from_values({**LIMIT_VALUES, **edge}, status=LimitSetStatus.USER_SET)
    assert limits.max_gross_exposure_fraction == Decimal(3)


# --- consistent sets by construction (the builder of the property files) -------------------------

DRAWS: Final = {
    "smallest": LimitDraw(1, 1, 1, 0, 0, 0, 0, 0, 0, 0, (0,) * 5, 1, 1, 1, 1, 1, 1, (0,) * 5),
    "largest": LimitDraw(
        10_000, 100, 100, 100, 100, 100, 100, 100, 100, 100, (100,) * 5, 125, 100, 100, 100,
        100, 100, (100,) * 5,
    ),
    "mixed": LimitDraw(
        37, 40, 25, 10, 50, 33, 66, 7, 90, 15, (1, 20, 40, 60, 80), 17, 45, 73, 12, 99, 50,
        (0, 25, 50, 75, 100),
    ),
}  # fmt: skip


@pytest.mark.parametrize("name", list(DRAWS))
def test_a_drawn_limit_set_is_consistent_by_construction(name: str) -> None:
    values = limit_values(DRAWS[name])
    assert check_consistency({**REGISTRY_VALUES, **values}) == []
    RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)


def test_the_support_market_is_open_for_entries() -> None:
    global_verdict, symbol = fresh_market()
    assert entry_gate_open(symbol.state, global_verdict.state)
    assert symbol.gate_open


# --- the method constants ------------------------------------------------------------------------


def test_the_method_holds_exactly_the_registered_constants() -> None:
    assert set(METHOD_KEYS) == {key.name for key in RISK_INV_KEYS}
    fields = set(RiskMethod.model_fields) - {"ewma_lambda"}
    assert set(METHOD_KEYS.values()) == fields
    method = make_method()
    for key, field in METHOD_KEYS.items():
        assert getattr(method, field) == METHOD_VALUES[key], key


def test_the_method_refuses_a_missing_or_unknown_constant() -> None:
    values = dict(METHOD_VALUES)
    del values["risk.inv.cluster_rho"]
    with pytest.raises(ValueError, match=r"risk\.inv\.cluster_rho"):
        RiskMethod.from_values(values)
    with pytest.raises(ValueError, match=r"risk\.inv\.extra"):
        make_method({"risk.inv.extra": 1})


def _lambda_error(value: float, half_life: int) -> Fraction:
    return abs(Fraction(value) ** half_life - Fraction(1, 2))


@pytest.mark.parametrize("half_life", [1, 2, 24, 168, 1000])
def test_the_ewma_factor_is_the_nearest_float_of_the_half_life(half_life: int) -> None:
    factor = ewma_lambda_for(half_life)
    error = _lambda_error(factor, half_life)
    assert error <= _lambda_error(math.nextafter(factor, 0.0), half_life)
    assert error <= _lambda_error(math.nextafter(factor, 1.0), half_life)


def test_the_method_stores_the_factor_of_its_half_life() -> None:
    method = make_method()
    assert method.ewma_lambda == ewma_lambda_for(method.vol_half_life_bars)
    assert make_method({"risk.inv.vol_half_life_bars": 1}).ewma_lambda == 0.5
    with pytest.raises(ValidationError):
        RiskMethod.model_validate({**method.model_dump(), "ewma_lambda": 0.97})


def test_a_test_may_build_the_method_with_fewer_bars() -> None:
    """Task R5 replays about 498 captured 1h bars with ``min_1h_bars`` 480."""
    assert make_method({"risk.inv.min_1h_bars": 480}).min_1h_bars == 480


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("risk.inv.stats_timeframe", "4h"),
        ("risk.inv.cvar_alpha", Decimal("1.5")),
        ("risk.inv.kelly_n_min", 0),
        ("risk.inv.slippage_k", 2.0),
    ],
)
def test_the_method_refuses_a_constant_out_of_range(key: str, value: object) -> None:
    with pytest.raises(ValidationError):
        make_method({key: value})


def test_the_method_refuses_a_half_life_that_is_not_a_count() -> None:
    with pytest.raises(ValueError, match="vol_half_life_bars"):
        make_method({"risk.inv.vol_half_life_bars": True})
