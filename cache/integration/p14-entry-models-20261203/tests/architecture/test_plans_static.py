"""OP0 fixtures prove PLN-1..10 bite before the actual source tree is scanned.

Future exact leaves are optional until present. No fixture opens account material,
starts a product process or changes the source/grant policy being inspected.
"""

from typing import Final

import pytest

from tests.architecture.rules.plans_static import (
    ENUM_PINS,
    L0_PLAN_FILES,
    TRADE_INTENT_HOMES,
    EnumPin,
    scan_plans_static,
)
from tests.architecture.rules.sources import (
    label_of,
    python_files,
    rules_of,
    scan_files,
    scan_text,
)

PLAN: Final = "src/trader_domain/plan_eval.py"
FEATURES: Final = "src/trader_domain/scan_features.py"
TRIGGER: Final = "src/trader/plans/trigger.py"
EXITS: Final = "src/trader/plans/exits.py"
FAST: Final = "src/trader/plans/fast_lane.py"
INTEL: Final = "src/trader/intel/opp_engine.py"


def _rules(source: str, label: str = PLAN) -> set[str]:
    return rules_of(scan_text(scan_plans_static, source, label))


@pytest.mark.parametrize(
    "module",
    [
        "socket",
        "httpx2",
        "subprocess",
        "multiprocessing",
        "asyncio.subprocess",
        "random",
        "secrets",
        "uuid",
        "numpy",
        "scipy",
    ],
)
def test_l0_rejects_every_forbidden_import_family(module: str) -> None:
    assert "PLN-1" in _rules(f"import {module} as hidden")


@pytest.mark.parametrize(
    "source",
    [
        "from socket import socket as make",
        "from os import system as run\nrun('x')",
        "import os\nentropy = os.urandom\nentropy(4)",
        "import asyncio as a\na.create_subprocess_exec('x')",
        "import importlib as i\ni.import_module('numpy')",
        "import importlib\nimportlib.import_module(dynamic_name)",
        "from helpers import *",
    ],
)
def test_aliases_dynamic_imports_and_lower_process_doors_cannot_hide_l0_io(source: str) -> None:
    assert "PLN-1" in _rules(source)


@pytest.mark.parametrize(
    "source",
    [
        "import time as t\nt.time()",
        "from time import monotonic_ns as now\nnow()",
        "import time\nread = time.time\nread()",
        "from datetime import datetime as d\nd.now()",
    ],
)
def test_l0_host_clock_reads_are_refused(source: str) -> None:
    assert "PLN-2" in _rules(source)


def test_injected_clock_and_exact_values_are_clean() -> None:
    source = (
        "from decimal import Decimal\ndef f(clock):\n    return clock.now_utc_ns(), Decimal('1')"
    )
    assert _rules(source) == set()


@pytest.mark.parametrize(
    "source",
    [
        "entry_price: float",
        "quantity = 0.25",
        "def f(stop: float): pass",
        "def price() -> float: return 1",
        "value = float(balance)",
        "from decimal import Decimal\nfee = Decimal(0.1)",
        "from builtins import float as F\nprice: F",
        "convert = float\nquantity = convert('1')",
    ],
)
def test_money_float_forms_and_aliases_are_refused(source: str) -> None:
    assert "PLN-3" in _rules(source, FEATURES)


@pytest.mark.parametrize(
    "name", ["r_5s", "sigma_1m", "vr_60", "ti_60", "basis_bps", "funding_rate"]
)
def test_only_explicit_dimensionless_feature_names_may_hold_floats(name: str) -> None:
    assert _rules(f"{name}: float = 0.0", FEATURES) == set()
    assert "PLN-3" in _rules(f"{name}: float = 0.0", PLAN)


@pytest.mark.parametrize(
    "name", ["close", "quote_volume", "taker_buy_quote", "new_alpha", "entry_price"]
)
def test_scan_file_is_not_a_blanket_float_exemption(name: str) -> None:
    assert "PLN-3" in _rules(f"{name}: float = 0.0", FEATURES)


def test_documented_float_math_support_is_scoped_to_its_helper() -> None:
    source = (
        "def _log_ratio(numerator: float, denominator: float) -> float:\n"
        "    return numerator / denominator"
    )
    assert _rules(source, FEATURES) == set()
    assert "PLN-3" in _rules(source, PLAN)


@pytest.mark.parametrize("label", [TRIGGER, EXITS])
def test_only_the_two_owned_plan_entry_sites_may_submit(label: str) -> None:
    assert _rules("intake.submit(intent)", label) == set()


@pytest.mark.parametrize(
    "source",
    [
        "intake.submit(intent)",
        "send = intake.submit\nlater = send\nlater(intent)",
        (
            "from trader_domain.plan_ports import PlanIntake as Port\n"
            "def f(route: Port):\n    route.submit(intent)"
        ),
        "def f(route: PlanIntake):\n    self.sink = route\n    self.sink.submit(intent)",
    ],
)
def test_fast_lane_and_other_plan_files_cannot_submit(source: str) -> None:
    assert "PLN-4" in _rules(source, FAST)


def test_risk_increasing_literal_cannot_use_the_exit_submission_site() -> None:
    assert "PLN-4" in _rules("intake.submit(action=IntentAction.ADD)", EXITS)


@pytest.mark.parametrize("home", sorted(TRADE_INTENT_HOMES))
def test_intent_construction_stays_in_exact_documented_homes(home: str) -> None:
    source = "from trader_domain.risk_intent import TradeIntent as Make\nMake(value)"
    assert "PLN-5" not in _rules(source, home)
    assert "PLN-5" in _rules(source, INTEL)


@pytest.mark.parametrize(
    "source",
    [
        "TradeIntent(value)",
        "from trader_domain.risk_intent import TradeIntent as T\nT.model_validate(value)",
        "import trader_domain.risk_intent as r\nmake = r.TradeIntent.model_construct\nmake()",
        (
            "from trader_domain.risk_intent import TradeIntent\n"
            "def f(intent: TradeIntent):\n    return intent.model_copy()"
        ),
    ],
)
def test_constructor_aliases_and_unchecked_constructor_methods_are_guarded(source: str) -> None:
    assert "PLN-5" in _rules(source, "src/trader/plans/not_an_owner.py")


@pytest.mark.parametrize(
    "source", ["intake.submit(intent)", "send = plan_intake.submit\nsend(intent)"]
)
def test_intelligence_never_calls_the_intake(source: str) -> None:
    assert "PLN-6" in _rules(source, INTEL)


@pytest.mark.parametrize("prefix", ["risk.limits", "bench", "promo.", "learn."])
@pytest.mark.parametrize("label", [INTEL, FAST])
def test_protected_configuration_write_strings_are_refused(prefix: str, label: str) -> None:
    source = f"settings.set('{prefix}setting', value)"
    assert "PLN-7" in _rules(source, label)


@pytest.mark.parametrize(
    "source",
    [
        "key = 'risk.' + 'limits.max'\nsettings[key] = value",
        "settings.update({'learn.weight': value})",
        "settings.write(f'promo.{name}', value)",
        "key = 'bench.target'\ndel settings[key]",
        "write_config('risk.limits.leverage', value)",
    ],
)
def test_aliases_dicts_fstrings_and_subscript_writes_do_not_hide_protected_keys(
    source: str,
) -> None:
    assert "PLN-7" in _rules(source, INTEL)


def test_reading_configuration_does_not_become_a_write() -> None:
    assert _rules("limit = settings.get('risk.limits.max')", INTEL) == set()


def _enum_source(name: str, members: tuple[tuple[str, str], ...]) -> str:
    body = "\n".join(f"    {key} = {value!r}" for key, value in members)
    return f"from enum import StrEnum\nclass {name}(StrEnum):\n{body or '    pass'}\n"


def _pinned_enum_module(pin: EnumPin, members: tuple[tuple[str, str], ...]) -> str:
    """Keep each other pinned enum in this module while changing only the subject."""
    return "\n".join(
        _enum_source(other.name, members if other.name == pin.name else other.members)
        for other in ENUM_PINS
        if other.path == pin.path
    )


@pytest.mark.parametrize("pin", ENUM_PINS, ids=lambda pin: pin.name)
def test_enum_pin_deletion_change_and_reordering_all_bite(pin: EnumPin) -> None:
    # Literal source mutations below exercise the rule, not a product enum import.
    expected = pin.members
    name = pin.name
    label = pin.path
    assert "PLN-8" not in _rules(_pinned_enum_module(pin, expected), label)
    changed = ((expected[0][0], "CHANGED"), *expected[1:])
    variants = [expected[1:], changed]
    if len(expected) > 1:
        variants.append((expected[1], expected[0], *expected[2:]))
    for members in variants:
        assert "PLN-8" in _rules(_pinned_enum_module(pin, members), label)
    assert "PLN-8" in _rules("", label)
    plain_class = _pinned_enum_module(pin, expected).replace(
        f"class {name}(StrEnum)", f"class {name}(object)"
    )
    assert "PLN-8" in _rules(plain_class, label)


def test_append_only_enum_extension_is_allowed_after_the_pinned_prefix() -> None:
    pin = ENUM_PINS[0]
    source = _pinned_enum_module(pin, (*pin.members, ("REVIEWED_APPEND", "REVIEWED_APPEND")))
    assert "PLN-8" not in _rules(source, pin.path)


@pytest.mark.parametrize(
    "name", ["ADD", "ENTER_LONG", "LOOSEN_STOP", "REMOVE_STOP", "CHANGE_MARGIN"]
)
def test_management_has_no_risk_increasing_action(name: str) -> None:
    source = _enum_source("ManageAction", ((name, name),))
    assert "PLN-9" in _rules(source, "src/trader_domain/manage_vocab.py")


@pytest.mark.parametrize(
    "source",
    [
        "import trader.agent.brain as agent",
        "from trader import agent",
        "from trader.agent import brain",
        "import importlib as i\ni.import_module('trader.agent.brain')",
        "from ..agent import brain",
    ],
)
def test_plans_never_import_the_agent_even_through_alias_or_literal_dynamic_import(
    source: str,
) -> None:
    assert "PLN-10" in _rules(source, TRIGGER)


def test_the_exact_future_module_list_is_not_a_prefix_exemption() -> None:
    assert "src/trader_domain/plan_ports.py" in L0_PLAN_FILES
    assert "src/trader_domain/manage_eval.py" in L0_PLAN_FILES
    assert _rules("import numpy", "src/trader_domain/plan_unrelated.py") == set()
    assert "PLN-1" in _rules("import numpy", "src/trader_domain/plan_ports.py")


def test_absent_future_enum_modules_are_vacuous_but_present_fixture_is_not() -> None:
    future = "src/trader_domain/exec_machine.py"
    assert future not in L0_PLAN_FILES
    assert "PLN-8" in _rules("class ExitReason: pass", future)
    assert _rules("pass", "src/trader/unrelated.py") == set()


@pytest.mark.parametrize("label", [PLAN, FEATURES])
@pytest.mark.parametrize(
    ("source", "field", "line"),
    [
        ("type Price = float\nprice: Price", "price", 2),
        ("type Base = float\ntype Price = Base\nquantity: list[Price]", "quantity", 3),
        (
            (
                "type Base = float\ntype Prices = tuple[Base, ...]\n"
                "type Wrapped = list[Prices]\nentry_price: Wrapped"
            ),
            "entry_price",
            4,
        ),
    ],
)
def test_pep695_aliases_do_not_hide_the_unit_bearing_annotation(
    label: str, source: str, field: str, line: int
) -> None:
    findings = scan_text(scan_plans_static, source, label)
    assert any(row.rule == "PLN-3" and row.line == line and field in row.detail for row in findings)


def test_pep695_alias_of_an_exact_dimensionless_feature_stays_dimensionless() -> None:
    source = "type r_5s = float\nz_5s: r_5s = 0.0"
    assert _rules(source, FEATURES) == set()


@pytest.mark.parametrize("label", [PLAN, FEATURES])
def test_pep695_decimal_alias_chain_is_not_a_float(label: str) -> None:
    source = "from decimal import Decimal\ntype Base = Decimal\ntype Price = Base\nprice: Price"
    assert _rules(source, label) == set()


def test_allowed_outer_feature_does_not_own_nested_money_fields() -> None:
    source = "r_5s = {'price': 1.0, 'quote_volume': 2.0}"
    findings = scan_text(scan_plans_static, source, FEATURES)
    assert any(row.rule == "PLN-3" and ":price" in row.detail for row in findings)
    assert any(row.rule == "PLN-3" and ":quote_volume" in row.detail for row in findings)


@pytest.mark.parametrize(
    "source",
    [
        "r_5s = [{'nested': [{'quantity': 1.0}]}]",
        "_ATANH_COEFF = {'price': [1.0]}",
        "def scan_log(value: float) -> float:\n    return {'price': 1.0}",
        "key = 'price'\nr_5s = {key: 1.0}",
        "r_5s = {key: 1.0 for key in ('price',)}",
    ],
)
def test_nested_containers_cannot_inherit_feature_or_helper_permission(source: str) -> None:
    assert "PLN-3" in _rules(source, FEATURES)


def test_existing_dimensionless_coefficient_container_remains_accepted() -> None:
    assert _rules("_ATANH_COEFF = (1.0, 1.0 / 3.0)", FEATURES) == set()


@pytest.mark.parametrize("extra", ["ADD", "LOOSEN_STOP"])
def test_annotated_extra_management_member_fails_its_own_no_increase_rule(extra: str) -> None:
    members = (
        ("TIGHTEN_STOP", "TIGHTEN_STOP"),
        ("ADD_TRAIL", "ADD_TRAIL"),
        ("REDUCE", "REDUCE"),
        ("CLOSE", "CLOSE"),
        ("CANCEL_ENTRY", "CANCEL_ENTRY"),
    )
    source = _enum_source("ManageAction", members) + f"    {extra}: str = {extra!r}\n"
    rules = _rules(source, "src/trader_domain/manage_vocab.py")
    assert "PLN-9" in rules
    assert "PLN-8" not in rules


@pytest.mark.parametrize("mutation", ["changed", "alias"])
def test_annotated_enum_values_still_obey_pins_and_unique_values(mutation: str) -> None:
    pin = next(pin for pin in ENUM_PINS if pin.name == "ManageAction")
    source = _enum_source(pin.name, pin.members)
    if mutation == "changed":
        source = source.replace("TIGHTEN_STOP = 'TIGHTEN_STOP'", "TIGHTEN_STOP: str = 'CHANGED'")
    else:
        source += "    ALIAS: str = 'CLOSE'\n"
    assert "PLN-8" in _rules(source, pin.path)


def test_plain_annotation_without_value_does_not_create_a_management_member() -> None:
    pin = next(pin for pin in ENUM_PINS if pin.name == "ManageAction")
    source = _enum_source(pin.name, pin.members) + "    ADD: str\n"
    assert _rules(source, pin.path) == set()


def test_initialized_annotated_existing_management_members_keep_the_same_pins() -> None:
    pin = next(pin for pin in ENUM_PINS if pin.name == "ManageAction")
    source = _enum_source(pin.name, pin.members)
    for key, value in pin.members:
        source = source.replace(f"{key} = {value!r}", f"{key}: str = {value!r}")
    assert _rules(source, pin.path) == set()


def test_reviewed_annotated_extension_of_another_enum_stays_append_only() -> None:
    pin = ENUM_PINS[0]
    source = _enum_source(pin.name, pin.members) + "    REVIEWED_APPEND: str = 'REVIEWED_APPEND'\n"
    assert "PLN-8" not in _rules(source, pin.path)


@pytest.mark.parametrize(
    "source",
    [
        "price = {'r_5s': 1.0}",
        "r_5s = {'price': {'r_5s': 1.0}}",
        "quote_volume = {'r_5s': 1.0}",
        "p = {'r_5s': 1.0}",
        "i = {'r_5s': 1.0}",
        "close = {'r_5s': [1.0]}",
        "data['quote_volume'] = {'r_5s': 1.0}",
        "consume(price={'r_5s': 1.0})",
    ],
)
def test_a_financial_ancestor_cannot_borrow_an_inner_feature_permission(source: str) -> None:
    assert "PLN-3" in _rules(source, FEATURES)


def test_an_inner_dimensionless_field_does_not_hide_money_from_a_math_helper() -> None:
    source = "def _ratio_float(ratio):\n    return {'price': {'r_5s': 1.0}}"
    assert "PLN-3" in _rules(source, FEATURES)


def test_an_input_model_of_a_callable_is_not_the_callables_own_type() -> None:
    source = (
        "from collections.abc import Callable\n"
        "from trader_domain.risk_intent import TradeIntent\n"
        "def collect(producer: Callable[[TradeIntent], object], intent: TradeIntent):\n"
        "    return producer(intent)"
    )
    assert "PLN-5" not in _rules(source, "src/trader/risk/inputs.py")


@pytest.mark.parametrize("kind", ["Callable[[], TradeIntent]", "type[TradeIntent]"])
def test_real_typed_intent_factories_remain_constructors_outside_their_homes(kind: str) -> None:
    source = (
        "from collections.abc import Callable\n"
        "from trader_domain.risk_intent import TradeIntent\n"
        f"def collect(producer: {kind}):\n    return producer()"
    )
    assert "PLN-5" in _rules(source, "src/trader/risk/inputs.py")


def test_only_the_reviewed_math_bindings_are_licensed_in_their_exact_scopes() -> None:
    source = (
        "from fractions import Fraction\n"
        "_LOG_SERIES = (1.0, 1.0 / 3.0)\n"
        "def _ratio_float(ratio: Fraction) -> float:\n    value = float(ratio)\n    return value\n"
        "class MarkScan:\n"
        "    def __init__(self):\n        self._ring: list[float] = []\n"
        "    def update(self, r: float): pass\n"
        "    def features(self):\n        basis = 1.0\n        return basis\n"
        "class OpenInterestScan:\n"
        "    def change(self):\n        changes: list[float] = []\n"
        "        changes.append(1.0)\n        return changes\n"
        "def _share(value: float, low, high):\n"
        "    bottom, top = float(low), float(high)\n"
        "    return min(1.0, max(0.0, (value-bottom)/(top-bottom)))"
    )
    assert "PLN-3" not in _rules(source, FEATURES)
    assert "PLN-3" in _rules(source, PLAN)
    assert "PLN-3" in _rules(source.replace("class MarkScan:", "class ForeignScan:"), FEATURES)


@pytest.mark.parametrize(
    "source",
    [
        "data['price']['r_5s'] = 1.0",
        "data[key]['r_5s'] = 1.0",
        "data[key].r_5s = 1.0",
        "data[key]['r_5s']: float = 1.0",
        "price['r_5s'] = 1.0",
        "data.price.r_5s = 1.0",
        "data['quote_volume']['r_5s']: float = 1.0",
        "data.price.r_5s: float = 1.0",
        "r_5s, new_alpha = 1.0, 2.0",
        "new_alpha, r_5s = 1.0, 2.0",
    ],
)
def test_target_chains_and_every_unpack_binding_keep_their_own_units(source: str) -> None:
    assert "PLN-3" in _rules(source, FEATURES)


@pytest.mark.parametrize(
    "source",
    [
        "data['r_5s'] = 1.0",
        "data.r_5s = 1.0",
        "r_5s, sigma_1m = 1.0, 2.0",
    ],
)
def test_exact_dimensionless_subscript_and_unpack_bindings_remain_licensed(source: str) -> None:
    assert "PLN-3" not in _rules(source, FEATURES)


def test_actual_tree_obeys_plan_guardrails_after_the_breaking_fixtures() -> None:
    findings = scan_files(scan_plans_static, python_files("src"))
    assert findings == [], "\n".join(row.render() for row in findings)


def test_actual_present_l0_sources_are_part_of_the_declared_scan() -> None:
    files = {label_of(path) for path in python_files("src")}
    retained = {
        "src/trader_domain/plan_vocab.py",
        "src/trader_domain/plan_eval.py",
        "src/trader_domain/plan_intent.py",
        "src/trader_domain/plan_fire.py",
        "src/trader_domain/plan_params.py",
        "src/trader_domain/scan_features.py",
        "src/trader_domain/scan_vocab.py",
        "src/trader_domain/scan_rank.py",
        "src/trader_domain/regime_v1.py",
        "src/trader_domain/surge.py",
        "src/trader_domain/manage_vocab.py",
        "src/trader_domain/manage_eval.py",
        "src/trader_domain/swing_pivots.py",
        "src/trader_domain/weis_waves.py",
        "src/trader_domain/trading_range.py",
        "src/trader_domain/pattern_context.py",
        "src/trader_domain/chronos_forecast.py",
        "src/trader_domain/news_sentiment.py",
        "src/trader_domain/management_command.py",
        "src/trader_domain/management_horizon.py",
    }
    assert retained <= files
    assert retained <= L0_PLAN_FILES
