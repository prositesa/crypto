"""The key registry: GL 2.14 classes and AI reach, unknown keys, defects of the registry itself."""

import json
import re
from decimal import Decimal
from typing import Annotated

import pytest
from pydantic import Field

from tests.unit.config.support import HUMAN_ROWS_ONLY_NAMESPACES
from trader.config import ConfigError, IssueKind, Registry
from trader.config.keys import PHASE_2_KEYS, REGISTERED_KEYS, STEP_1B_KEYS, default_registry
from trader.config.registry import (
    NAMESPACE_RULES,
    AnyKey,
    Key,
    KeyFamily,
    NamespaceRule,
    unset,
    with_default,
)
from trader.config.vocab import AiReach, KeyClass

H, A, C = KeyClass.H, KeyClass.A, KeyClass.C
NEVER, READ, WRITE = AiReach.NEVER, AiReach.READ, AiReach.WRITE

# GL 2.14, typed in again here on purpose: the test must not derive its expectation from the
# table it checks. Each row: a sample key name under the namespace, class, AI reach.
GL_2_14_SAMPLES = [
    ("sec.isolation.level", H, NEVER),
    ("privacy.external_absolute_values", H, NEVER),
    ("exchange.env", H, NEVER),
    ("exec.recv_window_ms", H, NEVER),
    ("stream.rotate_after_h", H, NEVER),
    ("recon.poll_s.positions", H, NEVER),
    ("protect.verify_deadline_ms", H, NEVER),
    ("deadman.enabled", H, NEVER),
    ("rate.ip_weight_fraction", H, NEVER),
    ("book.snapshot_limit", H, NEVER),
    ("time.offset_alarm_ms", H, NEVER),
    ("data.max_age_ms", H, NEVER),
    ("trigger.scan_interval_s", H, NEVER),
    ("intel.history.min_days", H, NEVER),
    ("universe.eligible.quote_assets", C, READ),
    ("universe.active_set", A, WRITE),
    ("risk.limits.max_leverage", H, NEVER),  # Phase 4 task R1: the hard limits are the user's
    ("risk.inv.sizing_function", C, READ),
    ("inv.evidence.min_n_floor", C, NEVER),
    # VOID 2026-10-15 for the AI-approved promotion policy (RULES-PRECEDENCE void rows 1 and 4;
    # brain plan B0): the promotion criteria are the user's, class H, and no AI path reaches them.
    ("promo.gate.vs_champion", H, NEVER),
    ("strategy.version.1", A, READ),
    ("learn.schedule", H, NEVER),
    ("lab.job_limit", H, NEVER),
    ("paper.fill_model", H, NEVER),
    ("sim.fill_model", H, NEVER),
    ("ai.plan_class.claude_cli", H, NEVER),
    ("ai_outage.position_policy", H, NEVER),
    ("episode.decision_ttl_s", H, NEVER),
    ("ensemble.default_level", H, NEVER),
    ("debate.max_rounds", H, NEVER),
    ("routing.mode", H, NEVER),
    ("router.explore_fraction", H, NEVER),
    ("budget.user_reserve_fraction", H, NEVER),
    ("provider.claude_cli.enabled", H, NEVER),
    ("runtime.db.busy_timeout_ms", H, NEVER),
    ("notify.toast.enabled", H, NEVER),
    ("ui.locale", H, NEVER),
    ("bench.daily_usd", H, NEVER),
    # Not in GL 2.14: AR-P-00 and DP section 6 say class H. Reported as vocabulary additions.
    ("phase.live_requires", H, NEVER),
    ("setup.complete", H, NEVER),
]


@pytest.fixture(scope="module")
def registry() -> Registry:
    return default_registry()


@pytest.mark.parametrize(("name", "cls", "reach"), GL_2_14_SAMPLES)
def test_namespace_rows_equal_gl_2_14(
    registry: Registry, name: str, cls: KeyClass, reach: AiReach
) -> None:
    rule = registry.rule_for(name)
    assert rule is not None, name
    assert (rule.cls, rule.ai_reach) == (cls, reach)


def test_namespace_prefixes_are_unique() -> None:
    prefixes = [rule.prefix for rule in NAMESPACE_RULES]
    assert len(prefixes) == len(set(prefixes))


def test_a_name_in_no_namespace_has_no_rule(registry: Registry) -> None:
    assert registry.rule_for("mystery.key") is None
    assert registry.rule_for("universe.other") is None  # universe.* is not a namespace by itself


def test_exact_rule_beats_prefix_rule() -> None:
    reg = Registry(
        [],
        rules=[
            NamespaceRule("universe.", H, NEVER, "t"),
            NamespaceRule("universe.active_set", A, WRITE, "t"),
        ],
    )
    rule = reg.rule_for("universe.active_set")
    assert rule is not None
    assert rule.cls is A


def test_class_a_keys_carry_no_seed_value(registry: Registry) -> None:
    for key in registry.keys:
        if key.cls is KeyClass.A:
            assert key.default.kind.value == "OPTIONAL_UNSET", key.name


def test_every_step_1b_key_has_a_namespace_row_with_the_same_class(registry: Registry) -> None:
    for key in registry.keys:
        rule = registry.rule_for(key.name)
        assert rule is not None, key.name
        assert rule.cls is key.cls, key.name


def test_the_registry_has_the_expected_number_of_keys_and_no_duplicates(
    registry: Registry,
) -> None:
    names = [key.name for key in REGISTERED_KEYS]
    assert len(names) == len(set(names))
    assert len(registry.keys) == len(names)
    assert {key.name for key in PHASE_2_KEYS} <= set(names)
    assert not {key.name for key in PHASE_2_KEYS} & {key.name for key in STEP_1B_KEYS}


def test_key_names_are_lower_case_dotted(registry: Registry) -> None:
    pattern = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
    assert all(pattern.match(key.name) for key in registry.keys)


# --- unknown, forbidden and reserved names -------------------------------------------------------
@pytest.mark.parametrize(
    "name",
    [
        "mystery.key",
        "sec.keycheck.interval_mi",  # a typo of a real key
        "SEC.KEYCHECK.INTERVAL_MIN",  # case matters
        "sec.keycheck.interval_min ",  # trailing blank
        "risk.limits.max_leverag",  # a typo of a real hard limit (Phase 4 task R1)
        "promo.gate.vs_champion",
        "strategy.version.1",
        "exec.recv_window_millis",  # a typo of a real key
        "provider.gemini_cli.enabled",  # not a GL 2.5 provider id
        "provider.claude_cli.cli_path",  # later phase
        "phase.02.exit.stream_soak_h",  # a later phase's exit check: code, not a config key
        "phase.01.exit.invented",
        "phase.01.exit.user_approval",  # SWSC-02: gate results are phase_gate rows, not keys
        "phase.01.exit.docs_updated",
        "phase.01.exit.vp07_recorded",
        "universe.eligible.min_spread",
        "sec.target.",  # empty family member
        "sec.target.Bad-Name",
        "exchange.demo",
        "",
    ],
)
def test_unknown_keys_are_refused(registry: Registry, name: str) -> None:
    with pytest.raises(ConfigError) as caught:
        registry.resolve(name)
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}
    assert caught.value.reason_codes == ("SYS.CONFIG_INVALID",)


@pytest.mark.parametrize(
    "name",
    [
        "live_authorized",
        "sec.live_authorized",
        "startup.live_authorized",
        "sys.live_authorization.lva_id",
        "runtime.ceiling",
        "exchange.withdraw_enabled",
        "exchange.enable_withdrawals",
        "exchange.internal_transfer",
        "sec.permits_universal_transfer",
        "exchange.margin_type",
        "exchange.position_mode",
        "exchange.asset_mode",
    ],
)
def test_names_that_must_never_be_configuration_are_forbidden(
    registry: Registry, name: str
) -> None:
    with pytest.raises(ConfigError) as caught:
        registry.resolve(name)
    assert caught.value.kinds == {IssueKind.FORBIDDEN_KEY}


@pytest.mark.parametrize(
    "name",
    [
        "sec.stepup.max_failures",
        "sec.stepup.lockout_s",
        "sec.stepup.anything",
        "sec.totp.seed",
        "runtime.dash.passkey",
        "sec.second_factor.required",
        "sec.mfa.enabled",
    ],
)
def test_second_factor_names_are_reserved_not_applicable(registry: Registry, name: str) -> None:
    with pytest.raises(ConfigError) as caught:
        registry.resolve(name)
    assert caught.value.kinds == {IssueKind.RESERVED_KEY}


def test_no_registered_key_mentions_withdrawal_transfer_or_a_second_factor(
    registry: Registry,
) -> None:
    banned = re.compile(r"withdraw|transfer|stepup|totp|passkey|second_factor|mfa|live_authori")
    assert [key.name for key in registry.keys if banned.search(key.name)] == []


# --- families -----------------------------------------------------------------------------
def test_secret_target_family_resolves_names_only(registry: Registry) -> None:
    key = registry.resolve("sec.target.binance_trade")
    assert key.secret_reference
    assert key.cls is KeyClass.H
    assert key.default.kind.value == "OPTIONAL_UNSET"


@pytest.mark.parametrize("name", ["sec.target.a", "sec.target.1x", "sec.target.x" + "y" * 41])
def test_secret_target_family_refuses_malformed_names(registry: Registry, name: str) -> None:
    with pytest.raises(ConfigError):
        registry.resolve(name)


# --- the registry refuses to be built when its own definitions are inconsistent -------
def _int_key(name: str, *, cls: KeyClass = H, seeded: bool = True) -> AnyKey:
    return Key(
        name=name,
        cls=cls,
        annotation=Annotated[int, Field(strict=True)],
        type_name="int",
        default=with_default(1) if seeded else unset(),
        source="test",
    )


def _build_fails(*keys: AnyKey, **kwargs: object) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        Registry(keys, **kwargs)  # type: ignore[arg-type]
    assert caught.value.kinds == {IssueKind.REGISTRY_INVALID}
    return caught.value


def test_registry_refuses_a_key_whose_class_differs_from_its_namespace() -> None:
    error = _build_fails(_int_key("sec.test.x", cls=A, seeded=False))
    assert "differs from the namespace row" in str(error)


def test_registry_refuses_a_class_a_key_with_a_seed_value() -> None:
    # strategy.* is a class A namespace (GL 2.14); promo.* is class H since brain plan B0, so a
    # seeded class A key there would be refused for its class first (merge of 2026-10-16).
    error = _build_fails(_int_key("strategy.test", cls=A))
    assert "no seed value" in str(error)
    assert "differs from the namespace row" not in str(error)


def test_registry_refuses_a_class_c_key_without_a_value() -> None:
    key = Key(
        name="inv.test",
        cls=C,
        annotation=Annotated[int, Field(strict=True)],
        type_name="int",
        default=unset(),
        source="test",
    )
    assert "code constant" in str(_build_fails(key))


def test_registry_refuses_a_key_in_no_namespace() -> None:
    assert "no GL 2.14 namespace" in str(_build_fails(_int_key("mystery.key")))


def test_registry_refuses_a_duplicate_name() -> None:
    assert "defined twice" in str(_build_fails(_int_key("sec.test.x"), _int_key("sec.test.x")))


@pytest.mark.parametrize("name", ["sec.Test.x", "sec", "sec..x", "sec.test x"])
def test_registry_refuses_a_malformed_name(name: str) -> None:
    _build_fails(_int_key(name))


@pytest.mark.parametrize(
    "name", ["sec.test.live_authorized", "exchange.withdraw_all", "sec.stepup.test", "sec.totp.x"]
)
def test_registry_refuses_forbidden_and_reserved_definitions(name: str) -> None:
    _build_fails(_int_key(name))


def test_registry_refuses_a_default_that_fails_its_own_type() -> None:
    key = Key(
        name="sec.test.x",
        cls=H,
        annotation=Annotated[int, Field(strict=True, ge=10)],
        type_name="int",
        default=with_default(5),
        source="test",
    )
    assert "default fails its own type" in str(_build_fails(key))


def test_registry_refuses_a_default_that_looks_like_a_secret() -> None:
    key = Key(
        name="sec.test.x",
        cls=H,
        annotation=Annotated[str, Field(strict=True)],
        type_name="str",
        default=with_default("A" * 64),
        source="test",
    )
    assert "looks like a secret" in str(_build_fails(key))


def test_registry_refuses_a_default_that_fails_its_own_check() -> None:
    key = Key(
        name="sec.test.x",
        cls=H,
        annotation=Annotated[int, Field(strict=True)],
        type_name="int",
        default=with_default(1),
        source="test",
        check=lambda _value: "never fine",
    )
    assert "fails its own check" in str(_build_fails(key))


def test_registry_refuses_a_restrictable_key_without_a_check() -> None:
    key = Key(
        name="universe.eligible.test",
        cls=C,
        annotation=Annotated[int, Field(strict=True)],
        type_name="int",
        default=with_default(1),
        source="test",
        restrictable=True,
    )
    assert "needs a check" in str(_build_fails(key))


def test_registry_refuses_a_restrictable_key_that_is_not_class_c() -> None:
    key = Key(
        name="sec.test.x",
        cls=H,
        annotation=Annotated[int, Field(strict=True)],
        type_name="int",
        default=with_default(1),
        source="test",
        restrictable=True,
        check=lambda _value: None,
    )
    assert "class C" in str(_build_fails(key))


def test_registry_refuses_a_dangling_forward_reference() -> None:
    key = Key(
        name="sec.test.x",
        cls=H,
        annotation="NoSuchName",
        type_name="int",
        default=unset(),
        source="test",
    )
    assert "annotation rejected" in str(_build_fails(key))


def test_registry_refuses_an_unbuildable_annotation() -> None:
    key = Key(
        name="sec.test.x",
        cls=H,
        annotation=object(),  # not a type expression
        type_name="int",
        default=with_default(1),
        source="test",
    )
    assert "annotation rejected" in str(_build_fails(key))


def test_a_family_that_builds_a_defective_key_is_refused_at_resolution() -> None:
    family = KeyFamily(
        prefix="sec.fam.",
        name_re=re.compile(r"^sec\.fam\.[a-z]+$"),
        build=lambda name: _int_key(name, cls=A, seeded=False),
    )
    reg = Registry([], families=[family])
    key = reg.resolve("sec.fam.abc")
    with pytest.raises(ConfigError) as caught:
        reg.adapter(key)
    assert caught.value.kinds == {IssueKind.REGISTRY_INVALID}


# --- AI access (GL 2.14) ----------------------------------------------------------------------
def test_an_ai_read_of_every_registered_class_h_key_is_refused(registry: Registry) -> None:
    h_keys = [key for key in registry.keys if key.cls is H]
    assert h_keys
    for key in h_keys:
        with pytest.raises(ConfigError) as caught:
            registry.check_ai_read(key.name)
        assert caught.value.kinds == {IssueKind.CLASS_VIOLATION}, key.name
        assert caught.value.reason_codes == ("SYS.CLASS_VIOLATION",)


def test_an_ai_write_to_every_registered_class_h_and_c_key_is_refused(registry: Registry) -> None:
    keys = [key for key in registry.keys if key.cls in {H, C}]
    assert keys
    for key in keys:
        with pytest.raises(ConfigError) as caught:
            # the one AI write tool left (Phase 4 R1 voided set_risk_limits, brain B0
            # set_promotion_policy): even it reaches no class H or C key
            registry.check_ai_write(key.name, tool="set_active_universe", role="RISK_GOVERNOR")
        assert caught.value.reason_codes == ("SYS.CLASS_VIOLATION",), key.name


def test_an_ai_may_read_the_class_c_universe_gates(registry: Registry) -> None:
    registry.check_ai_read("universe.eligible.quote_assets")  # READ, no named tool
    registry.check_ai_read("universe.eligible.contract_types")


def test_an_ai_may_never_write_the_universe_gates(registry: Registry) -> None:
    with pytest.raises(ConfigError) as caught:
        registry.check_ai_write(
            "universe.eligible.quote_assets", tool="set_active_universe", role="RISK_GOVERNOR"
        )
    assert caught.value.reason_codes == ("SYS.CLASS_VIOLATION",)


def test_the_active_set_is_writable_only_through_its_tool_by_the_governor(
    registry: Registry,
) -> None:
    registry.check_ai_write("universe.active_set", tool="set_active_universe", role="RISK_GOVERNOR")
    for tool, role in [
        ("set_risk_limits", "RISK_GOVERNOR"),  # another governance tool
        ("set_active_universe", "MARKET_ANALYST"),  # another role
        ("set_active_universe", ""),
        ("", "RISK_GOVERNOR"),
    ]:
        with pytest.raises(ConfigError) as caught:
            registry.check_ai_write("universe.active_set", tool=tool, role=role)
        assert caught.value.reason_codes == ("SYS.CLASS_VIOLATION",)


def test_a_class_a_namespace_with_read_reach_is_not_writable_by_the_ai() -> None:
    key = _int_key("strategy.test", cls=A, seeded=False)
    reg = Registry([key])
    reg.check_ai_read("strategy.test", tool="get_playbook")
    with pytest.raises(ConfigError):
        reg.check_ai_write(
            "strategy.test", tool="propose_strategy_version", role="RESEARCH_ANALYST"
        )
    with pytest.raises(ConfigError):
        reg.check_ai_read("strategy.test", tool="get_risk_limits")  # not its read tool


# --- promo.*: the user's promotion criteria (brain plan B0) --------------------------------------
PROMOTION_TOOLS = ("set_promotion_policy", "get_promotion_policy", "")
PROMOTION_ROLES = ("RISK_GOVERNOR", "FINAL_DECISION", "")


def test_the_promotion_namespace_is_the_users_with_no_tool_and_human_rows_only(
    registry: Registry,
) -> None:
    rule = registry.rule_for("promo.gate.vs_champion")
    assert rule is not None
    assert rule.prefix == "promo."
    assert (rule.cls, rule.ai_reach) == (H, NEVER)
    assert (rule.write_tool, rule.write_roles, rule.read_tools) == (None, frozenset(), frozenset())
    assert rule.human_rows_only is True


@pytest.mark.parametrize("tool", PROMOTION_TOOLS)
@pytest.mark.parametrize("role", PROMOTION_ROLES)
def test_no_ai_path_reads_or_writes_a_promotion_key(tool: str, role: str) -> None:
    reg = Registry([_int_key("promo.test.min_trades")])
    with pytest.raises(ConfigError) as read:
        reg.check_ai_read("promo.test.min_trades", tool=tool)
    assert read.value.reason_codes == ("SYS.CLASS_VIOLATION",)
    with pytest.raises(ConfigError) as write:
        reg.check_ai_write("promo.test.min_trades", tool=tool, role=role)
    assert write.value.reason_codes == ("SYS.CLASS_VIOLATION",)


def test_no_namespace_rule_offers_a_promotion_policy_tool() -> None:
    tools = {rule.write_tool for rule in NAMESPACE_RULES}
    tools |= {tool for rule in NAMESPACE_RULES for tool in rule.read_tools}
    assert not tools & {"set_promotion_policy", "get_promotion_policy"}


def test_a_class_a_promotion_key_cannot_be_registered() -> None:
    error = _build_fails(_int_key("promo.test.min_trades", cls=A, seeded=False))
    assert "differs from the namespace row" in str(error)


def test_every_human_only_namespace_is_class_h_and_never_reached_by_an_ai() -> None:
    human_only = [rule for rule in NAMESPACE_RULES if rule.human_rows_only]
    assert "promo." in {rule.prefix for rule in human_only}
    # The original families plus the exact P5 E11 manual switch (not another prefix family) and
    # P5 AMENDMENT 5's HUMAN-only gate deadline namespace.
    expected = set(HUMAN_ROWS_ONLY_NAMESPACES) | {"exec.manual.symbol_lock", "exec.gate."}
    assert {rule.prefix for rule in human_only} == expected
    assert len(human_only) == len(expected)
    for rule in human_only:
        assert (rule.cls, rule.ai_reach, rule.write_tool) == (H, NEVER, None), rule.prefix
        assert not rule.write_roles, rule.prefix
        assert not rule.read_tools, rule.prefix


def test_ai_access_checks_refuse_unknown_and_forbidden_names(registry: Registry) -> None:
    for name in ("mystery.key", "live_authorized", "sec.stepup.x"):
        with pytest.raises(ConfigError):
            registry.check_ai_read(name)
        with pytest.raises(ConfigError):
            registry.check_ai_write(name, tool="set_active_universe", role="RISK_GOVERNOR")


def test_the_longest_namespace_prefix_wins_in_either_order() -> None:
    short = NamespaceRule("sec.", H, NEVER, "t")
    long = NamespaceRule("sec.gov.", A, WRITE, "t")
    for rules in ([short, long], [long, short]):
        reg = Registry([], rules=rules)
        match = reg.rule_for("sec.gov.x")
        assert match is not None
        assert match.prefix == "sec.gov."
        other = reg.rule_for("sec.other")
        assert other is not None
        assert other.prefix == "sec."


def test_registry_refuses_a_default_without_a_value() -> None:
    key = Key(
        name="sec.test.x",
        cls=H,
        annotation=Annotated[int, Field(strict=True)],
        type_name="int",
        default=with_default(None),
        source="test",
    )
    assert "default kind VALUE without a value" in str(_build_fails(key))


def test_the_window_check_refuses_a_value_that_is_not_a_tuple() -> None:
    check = default_registry().resolve("trigger.session_filter.windows_utc").check
    assert check is not None
    assert check("13:00-14:00") is not None
    assert check(("13:00-14:00",)) is None


# --- the exchange read keys of Phase 2: documented bounds, typed in from the documents -----------
# name -> (values the loader must accept, values it must refuse). Strict JSON text, as a row holds.
PHASE_2_VALUE_RULES = {
    # BX-CFG-02, BX-TIME-01: 1..60000 ms, a JSON integer
    "exec.recv_window_ms": (
        ["1", "5000", "60000"],
        ["0", "-1", "60001", "5000.0", '"5000"', "true"],
    ),
    # BX-CFG-14: a share of the pool, a number in (0, 1]
    "rate.ip_weight_fraction": (
        ["0.5", "1", "1.0", "0.0001"],
        ["0", "0.0", "-0.5", "1.01", '"0.5"', "true"],
    ),
    "rate.order_fraction": (["0.5", "1", "0.25"], ["0", "-1", "2", '"0.5"', "false"]),
    # BX-CFG-03: positive integers; the resync interval may not exceed the 900 s sample age
    "time.offset_alarm_ms": (["1", "300", "5000"], ["0", "-300", "300.5", '"300"']),
    "time.resync_interval_s": (["1", "300", "900"], ["0", "-1", "901", "300.5", '"300"']),
}


@pytest.mark.parametrize("name", sorted(PHASE_2_VALUE_RULES))
def test_the_phase_2_keys_accept_their_documented_range(registry: Registry, name: str) -> None:
    key = registry.resolve(name)
    for text in PHASE_2_VALUE_RULES[name][0]:
        registry.parse_value(key, text)


@pytest.mark.parametrize("name", sorted(PHASE_2_VALUE_RULES))
def test_the_phase_2_keys_refuse_a_value_outside_it(registry: Registry, name: str) -> None:
    key = registry.resolve(name)
    for text in PHASE_2_VALUE_RULES[name][1]:
        with pytest.raises(ConfigError):
            registry.parse_value(key, text)


def test_the_phase_2_keys_are_class_h_that_no_ai_can_reach(registry: Registry) -> None:
    for name in PHASE_2_VALUE_RULES:
        rule = registry.rule_for(name)
        assert rule is not None
        assert (rule.cls, rule.ai_reach) == (H, NEVER), name
        assert registry.resolve(name).cls is H


@pytest.mark.parametrize(
    ("name", "raw", "expected"),
    [
        ("paper.latency.source", "MEASURED_REST_RTT", "MEASURED_REST_RTT"),
        ("paper.impact.coefficient", "0", Decimal(0)),
        ("paper.queue.ahead_factor", "1.0", Decimal("1.0")),
        ("paper.fault.rate", "0.002", Decimal("0.002")),
        ("paper.seed", 1, 1),
    ],
)
def test_paper_model_keys_keep_original_native_types_and_no_ai_reach(
    name: str, raw: object, expected: object
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert key.cls is KeyClass.H
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    actual = registry.parse_value(key, json.dumps(raw))
    assert actual == expected
    assert type(actual) is type(expected)
    with pytest.raises(ConfigError) as read:
        registry.check_ai_read(name)
    assert read.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as write:
        registry.check_ai_write(name, tool="config.set", role="CONFIG")
    assert write.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("paper.latency.source", "ZERO"),
        ("paper.latency.source", None),
        ("paper.latency.source", 1),
        ("paper.impact.coefficient", "1"),
        ("paper.impact.coefficient", "-1"),
        ("paper.impact.coefficient", 0),
        ("paper.queue.ahead_factor", "0"),
        ("paper.queue.ahead_factor", "2"),
        ("paper.queue.ahead_factor", 1),
        ("paper.fault.rate", "-0.001"),
        ("paper.fault.rate", "1.001"),
        ("paper.fault.rate", 0.002),
        ("paper.fault.rate", True),
        ("paper.seed", -1),
        ("paper.seed", True),
        ("paper.seed", "1"),
        ("paper.seed", 1.0),
    ],
)
def test_paper_model_refuses_coercion_or_unsupported_v1_settings(name: str, raw: object) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), json.dumps(raw))
