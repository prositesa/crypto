"""The permission checks of the preflight under each key model (answer "Key model 2026-10-10").

The expected verdicts below are typed in from the decision, flag by flag and model by model. They
are NOT read back from ``checks._STANCES``: a changed stance must fail here. The rules under test:

* Under every model: ``enableWithdrawals``, ``enableInternalTransfer`` and
  ``enablePortfolioMarginTrading`` ON is a FAIL; a flag that is missing or null is UNKNOWN, never
  PASS; a restrictions read that failed is UNKNOWN.
* SEPARATE_READ_TRADE (the original design): everything ON is a FAIL, exactly as before.
* SINGLE_KEY_FUTURES: ``enableFutures`` ON is expected (PASS, with a note), OFF is a WARN; spot,
  margin and universal transfer ON are FAIL.
* SINGLE_KEY_FULL_TRADING: ``enableFutures``, spot and margin trading, margin and universal
  transfer ON are each a WARN that says the software has no code for the capability and that the
  permission is held by the user's decision; OFF is information (PASS), not a judgement, except
  ``enableFutures`` OFF, which is a WARN too: the product trades futures only (decision G5).
* ``enableVanillaOptions`` and ``enableFixApiTrade`` (``BX-DC-14.other_trading_permissions``): ON is
  a FAIL under SEPARATE_READ_TRADE and SINGLE_KEY_FUTURES and a WARN under SINGLE_KEY_FULL_TRADING
  (no code, named by no decision, to be seen and decided); OFF is PASS; a field the exchange did not
  send is an information note and never UNKNOWN; a non-boolean value fails the read, which makes
  every key check UNKNOWN (decision G6).
"""

import inspect
import itertools
from collections.abc import Callable, Mapping
from typing import Final

import pytest

from tests.unit.binance_read.fixtures import restrictions_body
from tests.unit.ctl.support import clean_facts, read_failure
from tests.unit.exchange_core.support import restrictions_fields
from trader.adapters.binance.parse_account import parse_api_restrictions
from trader.adapters.binance.parsing import ParseFailure
from trader.sys.preflight import checks
from trader.sys.preflight.facts import ExchangeFacts
from trader.sys.preflight.model import MAX_TEXT_CHARS, CheckResult, CheckStatus
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel

SEPARATE = ExchangeKeyModel.SEPARATE_READ_TRADE
FUTURES_ONLY = ExchangeKeyModel.SINGLE_KEY_FUTURES
FULL = ExchangeKeyModel.SINGLE_KEY_FULL_TRADING
MODELS = (SEPARATE, FUTURES_ONLY, FULL)
SINGLE_KEY_MODELS = (FUTURES_ONLY, FULL)

PASS, WARN, FAIL, UNKNOWN = (
    CheckStatus.PASS,
    CheckStatus.WARN,
    CheckStatus.FAIL,
    CheckStatus.UNKNOWN,
)
UNREAD = "AUTH_OR_CLOCK (test), HTTP 401, code -2015"

CheckFunction = Callable[[ExchangeFacts, ExchangeKeyModel], CheckResult]
TRANSFER = checks.check_key_transfer_flags
SCOPE = checks.check_key_trading_scope
FUTURES = checks.check_key_futures_permission

# attribute of ApiRestrictions -> (the exchange's name, the check that judges it)
FLAGS: Final[Mapping[str, tuple[str, CheckFunction, str]]] = {
    "enable_withdrawals": ("enableWithdrawals", TRANSFER, "BX-DC-14.no_withdrawal_or_transfer"),
    "enable_internal_transfer": (
        "enableInternalTransfer",
        TRANSFER,
        "BX-DC-14.no_withdrawal_or_transfer",
    ),
    "permits_universal_transfer": (
        "permitsUniversalTransfer",
        TRANSFER,
        "BX-DC-14.no_withdrawal_or_transfer",
    ),
    "enable_spot_and_margin_trading": (
        "enableSpotAndMarginTrading",
        SCOPE,
        "BX-DC-14.trading_scope",
    ),
    "enable_margin": ("enableMargin", SCOPE, "BX-DC-14.trading_scope"),
    "enable_portfolio_margin_trading": (
        "enablePortfolioMarginTrading",
        SCOPE,
        "BX-DC-14.trading_scope",
    ),
    "enable_futures": ("enableFutures", FUTURES, "BX-DC-14.futures_permission"),
}

OTHER = checks.check_key_other_trading_permissions
OTHER_ID = "BX-DC-14.other_trading_permissions"
# attribute of ApiRestrictions -> (the exchange's name, the check that judges it): the two flags
# outside the core set, which the exchange may leave unsaid without an UNKNOWN.
OTHER_FLAGS: Final[Mapping[str, tuple[str, CheckFunction, str]]] = {
    "enable_vanilla_options": ("enableVanillaOptions", OTHER, OTHER_ID),
    "enable_fix_api_trade": ("enableFixApiTrade", OTHER, OTHER_ID),
}

NEVER_ALLOWED = dict.fromkeys(MODELS, (FAIL, PASS))
"""(verdict when true, verdict when false): withdrawals, internal transfer, portfolio margin."""
HELD_IN_FULL = {SEPARATE: (FAIL, PASS), FUTURES_ONLY: (FAIL, PASS), FULL: (WARN, PASS)}
"""Universal transfer, spot and margin trading, margin."""
VERDICTS: Final[Mapping[str, Mapping[ExchangeKeyModel, tuple[CheckStatus, CheckStatus]]]] = {
    "enable_withdrawals": NEVER_ALLOWED,
    "enable_internal_transfer": NEVER_ALLOWED,
    "enable_portfolio_margin_trading": NEVER_ALLOWED,
    "permits_universal_transfer": HELD_IN_FULL,
    "enable_spot_and_margin_trading": HELD_IN_FULL,
    "enable_margin": HELD_IN_FULL,
    "enable_futures": {SEPARATE: (FAIL, PASS), FUTURES_ONLY: (PASS, WARN), FULL: (WARN, WARN)},
}
OTHER_VERDICTS: Final[Mapping[ExchangeKeyModel, tuple[CheckStatus, CheckStatus]]] = {
    SEPARATE: (FAIL, PASS),
    FUTURES_ONLY: (FAIL, PASS),
    FULL: (WARN, PASS),
}
"""(verdict when true, verdict when false) of enableVanillaOptions and enableFixApiTrade. A flag
the exchange did not send is PASS with a note here (information), never UNKNOWN."""
RANK = {PASS: 0, WARN: 1, UNKNOWN: 2, FAIL: 3}
"""The worst verdict of the flags of one check wins."""


def _flags(**overrides: bool | None) -> dict[str, bool | None]:
    """Every judged flag explicitly false, then the overrides."""
    flags: dict[str, bool | None] = dict.fromkeys(FLAGS, False)
    flags.update(overrides)
    return flags


def _facts(flags: Mapping[str, bool | None]) -> ExchangeFacts:
    return clean_facts(restrictions=ApiRestrictions(**restrictions_fields(**flags)))


def _expected(
    model: ExchangeKeyModel, attributes: tuple[str, ...], values: tuple[bool | None, ...]
) -> CheckStatus:
    """The worst of the documented verdicts of the given flags."""
    statuses = []
    for attribute, value in zip(attributes, values, strict=True):
        on, off = VERDICTS[attribute][model]
        statuses.append(UNKNOWN if value is None else (on if value else off))
    return max(statuses, key=RANK.__getitem__)


# --- the matrix: key model x flag x value -------------------------------------------------------


@pytest.mark.parametrize("value", [True, False, None], ids=["true", "false", "null"])
@pytest.mark.parametrize("attribute", sorted(FLAGS))
@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
def test_a_flag_has_the_documented_verdict_under_each_model(
    model: ExchangeKeyModel, attribute: str, value: bool | None
) -> None:
    _name, check, check_id = FLAGS[attribute]
    result = check(_facts(_flags(**{attribute: value})), model)
    on, off = VERDICTS[attribute][model]
    expected = UNKNOWN if value is None else (on if value else off)
    assert result.check_id == check_id
    assert result.status is expected, (model.value, attribute, value, result)


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
@pytest.mark.parametrize("attribute", sorted(FLAGS))
def test_a_flag_missing_from_the_answer_is_unknown_never_pass(
    model: ExchangeKeyModel, attribute: str
) -> None:
    """A flag the exchange did not send, and a flag it sent as null, are both ``None``."""
    name, check, _ = FLAGS[attribute]
    for how in ("missing", "null"):
        body = dict(restrictions_body())
        if how == "missing":
            del body[name]
        else:
            body[name] = None
        restrictions = parse_api_restrictions(body)
        assert getattr(restrictions, attribute) is None, (how, name)
        result = check(clean_facts(restrictions=restrictions), model)
        assert result.status is UNKNOWN, (how, model.value, name, result)
        assert result.status is not PASS
        assert name in result.observed
        assert result.detail.strip()


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
def test_restrictions_that_could_not_be_read_make_all_three_checks_unknown(
    model: ExchangeKeyModel,
) -> None:
    facts = clean_facts(
        restrictions=None, failures={"api_permissions": read_failure("api_permissions", UNREAD)}
    )
    for check in (TRANSFER, SCOPE, FUTURES, OTHER):
        result = check(facts, model)
        assert result.status is UNKNOWN
        assert result.observed == "not read"
        assert UNREAD in result.detail
        assert "BX-PROBE-15" in result.detail


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
@pytest.mark.parametrize(
    ("check", "attributes"),
    [
        (
            TRANSFER,
            ("enable_withdrawals", "enable_internal_transfer", "permits_universal_transfer"),
        ),
        (
            SCOPE,
            ("enable_spot_and_margin_trading", "enable_margin", "enable_portfolio_margin_trading"),
        ),
    ],
    ids=["transfer", "scope"],
)
def test_the_worst_flag_decides_the_check_for_every_combination(
    model: ExchangeKeyModel, check: CheckFunction, attributes: tuple[str, ...]
) -> None:
    """FAIL beats UNKNOWN beats WARN beats PASS: a held permission cannot hide a missing flag."""
    for values in itertools.product((False, True, None), repeat=len(attributes)):
        flags = _flags(**dict(zip(attributes, values, strict=True)))
        result = check(_facts(flags), model)
        assert result.status is _expected(model, attributes, values), (model.value, values)


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
@pytest.mark.parametrize(
    "attribute",
    ["enable_withdrawals", "enable_internal_transfer", "enable_portfolio_margin_trading"],
)
def test_withdrawals_internal_transfer_and_portfolio_margin_fail_even_when_all_else_is_held(
    model: ExchangeKeyModel, attribute: str
) -> None:
    """M§56, not changed by the user: everything else ON, as on the user's key, changes nothing."""
    everything_else_on = _flags(
        enable_futures=True,
        enable_margin=True,
        enable_spot_and_margin_trading=True,
        permits_universal_transfer=True,
        **{attribute: True},
    )
    _name, check, _ = FLAGS[attribute]
    result = check(_facts(everything_else_on), model)
    assert result.status is FAIL
    assert FLAGS[attribute][0] in result.observed


# --- the user's real key of 2026-10-10 under each model ----------------------------------------

USERS_KEY = _flags(
    enable_futures=True,
    enable_spot_and_margin_trading=True,
    enable_margin=True,
    permits_universal_transfer=True,
)
"""Reading, Futures, Spot and Margin trading, Margin and Universal Transfer on; withdrawals,
internal transfer and portfolio margin off: what the first real run found."""


@pytest.mark.parametrize(
    ("model", "transfer", "scope", "futures"),
    [
        (SEPARATE, FAIL, FAIL, FAIL),
        (FUTURES_ONLY, FAIL, FAIL, PASS),
        (FULL, WARN, WARN, WARN),
    ],
    ids=lambda value: value.value if isinstance(value, ExchangeKeyModel) else None,
)
def test_the_users_key_under_each_model(
    model: ExchangeKeyModel, transfer: CheckStatus, scope: CheckStatus, futures: CheckStatus
) -> None:
    facts = _facts(USERS_KEY)
    assert TRANSFER(facts, model).status is transfer
    assert SCOPE(facts, model).status is scope
    assert FUTURES(facts, model).status is futures
    assert OTHER(facts, model).status is PASS  # the user's key holds neither options nor FIX


# --- what a held or expected permission says (the words are part of the decision) -------------


@pytest.mark.parametrize(
    "attribute",
    [
        "enable_futures",
        "enable_spot_and_margin_trading",
        "enable_margin",
        "permits_universal_transfer",
    ],
)
def test_a_held_permission_is_a_warn_that_names_the_flag_the_missing_code_and_the_decision(
    attribute: str,
) -> None:
    name, check, _ = FLAGS[attribute]
    result = check(_facts(_flags(**{attribute: True})), FULL)
    assert result.status is WARN
    assert f"{name} is ON" in result.detail
    assert "has no code for that capability" in result.detail
    assert "held by the user's decision" in result.detail
    assert "Key model 2026-10-10" in result.detail
    assert f"{name} true (held by the user's decision)" in result.observed


@pytest.mark.parametrize(
    "attribute",
    ["enable_spot_and_margin_trading", "enable_margin", "permits_universal_transfer"],
)
def test_a_held_permission_that_is_off_is_an_information_line_without_judgement(
    attribute: str,
) -> None:
    name, check, _ = FLAGS[attribute]
    result = check(_facts(_flags()), FULL)
    assert result.status is PASS
    assert f"{name} false (info: not held)" in result.observed
    assert "is ON" not in result.detail
    assert "WARN" not in result.detail


def test_under_the_full_model_futures_off_is_a_warn_not_an_information_line() -> None:
    """Decision G5: the product trades futures only, so a key without the permission is not fine."""
    result = FUTURES(_facts(_flags(enable_futures=False)), FULL)
    assert result.status is WARN
    assert result.title == "API key futures permission (the product trades futures only)"
    assert result.required == (
        "enableFutures: ON is held by the user's decision (a WARN); OFF is a WARN too, the "
        "product trades futures only (Key model 2026-10-10)"
    )
    assert "enableFutures false (needed, but off)" in result.observed
    assert result.detail == (
        "enableFutures is OFF: this key cannot place futures orders once an order path exists; "
        "the product trades futures only. Turn 'Enable Futures' on at the exchange (API "
        "Management) before that path exists."
    )
    assert "info" not in result.observed


def test_two_held_permissions_in_one_check_are_both_named() -> None:
    result = SCOPE(_facts(_flags(enable_margin=True, enable_spot_and_margin_trading=True)), FULL)
    assert result.status is WARN
    assert "enableSpotAndMarginTrading is ON" in result.detail
    assert "enableMargin is ON" in result.detail


def test_a_fail_in_a_check_with_held_permissions_names_only_the_forbidden_flag() -> None:
    flags = _flags(enable_margin=True, enable_portfolio_margin_trading=True)
    result = SCOPE(_facts(flags), FULL)
    assert result.status is FAIL
    assert result.detail.endswith("Not allowed: enablePortfolioMarginTrading.")
    assert "enableMargin true (held by the user's decision)" in result.observed
    assert "enablePortfolioMarginTrading true (NOT ALLOWED)" in result.observed


def test_an_unreported_flag_next_to_a_held_one_is_unknown_and_named() -> None:
    result = SCOPE(_facts(_flags(enable_margin=True, enable_spot_and_margin_trading=None)), FULL)
    assert result.status is UNKNOWN
    assert "Not reported: enableSpotAndMarginTrading." in result.detail
    assert "enableSpotAndMarginTrading not reported" in result.observed


def test_under_the_futures_only_model_futures_on_is_expected_and_says_what_it_means() -> None:
    result = FUTURES(_facts(_flags(enable_futures=True)), FUTURES_ONLY)
    assert result.status is PASS
    assert "enableFutures true (expected)" in result.observed
    assert "the exchange reports that the key can place futures orders" in result.detail
    assert "once an order path exists" in result.detail
    assert "places no order today" in result.detail


def test_under_the_futures_only_model_futures_off_is_a_warn_that_says_what_will_be_needed() -> None:
    result = FUTURES(_facts(_flags(enable_futures=False)), FUTURES_ONLY)
    assert result.status is WARN
    assert "reads may still work" in result.detail
    assert "the later order path will need it" in result.detail
    assert "Enable Futures" in result.detail


def test_the_single_key_models_record_the_answer_in_the_sources_of_every_key_check() -> None:
    facts = _facts(_flags())
    for model in SINGLE_KEY_MODELS:
        for check in (TRANSFER, SCOPE, FUTURES, OTHER):
            assert checks.ANSWER_KEY_MODEL in check(facts, model).sources
    for check in (TRANSFER, SCOPE, FUTURES, OTHER):
        assert checks.ANSWER_KEY_MODEL not in check(facts, SEPARATE).sources


def test_no_key_check_of_a_single_key_model_calls_the_key_a_read_key() -> None:
    for model in SINGLE_KEY_MODELS:
        for values in ({}, USERS_KEY):
            facts = _facts(_flags(**values))
            for check in (TRANSFER, SCOPE, FUTURES, OTHER):
                result = check(facts, model)
                text = f"{result.title} {result.required} {result.observed} {result.detail}"
                assert "READ key" not in text, (model.value, result.check_id)
                assert "read key" not in text, (model.value, result.check_id)


def test_every_combination_of_every_flag_builds_a_valid_result_within_the_text_bounds() -> None:
    """``CheckResult`` refuses a text above its bound and a non-PASS without a reason."""
    attributes = tuple(FLAGS)
    for model in MODELS:
        for values in itertools.product((False, True, None), repeat=len(attributes)):
            facts = _facts(_flags(**dict(zip(attributes, values, strict=True))))
            for check in (TRANSFER, SCOPE, FUTURES, OTHER):
                result = check(facts, model)
                assert len(result.detail) <= MAX_TEXT_CHARS
                assert len(result.observed) <= MAX_TEXT_CHARS
                assert result.status is PASS or result.detail.strip()
    # The two flags outside the core set, in every state, in every model.
    for model in MODELS:
        for values in itertools.product((False, True, None), repeat=len(OTHER_FLAGS)):
            facts = _facts(_flags(**dict(zip(OTHER_FLAGS, values, strict=True))))
            result = OTHER(facts, model)
            assert len(result.detail) <= MAX_TEXT_CHARS
            assert len(result.observed) <= MAX_TEXT_CHARS
            assert result.status is PASS or result.detail.strip()


def test_every_model_has_a_stance_for_every_flag() -> None:
    """The matrix is total: a new model or a new flag cannot be left without a verdict."""
    assert set(checks._STANCES) == set(ExchangeKeyModel)
    judged = {name for name, _, _ in (*FLAGS.values(), *OTHER_FLAGS.values())}
    assert len(judged) == len(FLAGS) + len(OTHER_FLAGS) == 9
    for model in ExchangeKeyModel:
        assert {flag.name for flag in checks._STANCES[model]} == judged


def test_the_named_stances_are_pairwise_different_so_no_text_table_can_confuse_two() -> None:
    """``_SUFFIX`` and ``_SENTENCES`` are keyed by stance; two equal stances would share a row."""
    named = (
        checks._MUST_BE_OFF,
        checks._HELD,
        checks._EXPECTED_ON,
        checks._FUTURES_NEEDED,
        checks._OFF_IF_SENT,
        checks._UNDECIDED,
    )
    assert len(set(named)) == len(named)
    for stance in named:
        for value in (True, False):
            assert (stance, value) in checks._SUFFIX


# --- BX-DC-14.other_trading_permissions: enableVanillaOptions, enableFixApiTrade ----------------


def _other(**flags: bool | None) -> ExchangeFacts:
    return _facts(_flags(**flags))


@pytest.mark.parametrize("value", [True, False], ids=["true", "false"])
@pytest.mark.parametrize("attribute", sorted(OTHER_FLAGS))
@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
def test_an_other_trading_flag_has_the_documented_verdict_under_each_model(
    model: ExchangeKeyModel, attribute: str, value: bool
) -> None:
    _name, check, check_id = OTHER_FLAGS[attribute]
    result = check(_other(**{attribute: value}), model)
    on, off = OTHER_VERDICTS[model]
    assert result.check_id == check_id
    assert result.status is (on if value else off), (model.value, attribute, value, result)


@pytest.mark.parametrize("attribute", sorted(OTHER_FLAGS))
@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
def test_an_other_trading_flag_the_exchange_did_not_send_is_a_note_never_unknown(
    model: ExchangeKeyModel, attribute: str
) -> None:
    """It is outside the core set of flags: information, so it can never make the exit code 3."""
    name, check, _ = OTHER_FLAGS[attribute]
    for how in ("missing", "null"):
        body = dict(restrictions_body())
        if how == "missing":
            body.pop(name, None)
        else:
            body[name] = None
        restrictions = parse_api_restrictions(body)
        assert getattr(restrictions, attribute) is None, (how, name)
        result = check(clean_facts(restrictions=restrictions), model)
        assert result.status is PASS, (how, model.value, name, result)
        assert result.status is not UNKNOWN
        assert f"{name} not reported (info: outside the core set)" in result.observed
        assert result.detail == (
            f"{name} was not reported by the exchange. It is outside the core set of flags that "
            "are judged, so this is information and not a verdict."
        )


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
def test_the_two_other_flags_together_the_worst_one_decides_and_a_note_never_hides_a_verdict(
    model: ExchangeKeyModel,
) -> None:
    on, off = OTHER_VERDICTS[model]
    rank = {PASS: 0, WARN: 1, FAIL: 3}
    for options, fix in itertools.product((False, True, None), repeat=2):
        result = OTHER(_other(enable_vanilla_options=options, enable_fix_api_trade=fix), model)
        verdicts = [PASS if value is None else (on if value else off) for value in (options, fix)]
        assert result.status is max(verdicts, key=rank.__getitem__), (model.value, options, fix)
        assert result.status is not UNKNOWN


@pytest.mark.parametrize("attribute", sorted(OTHER_FLAGS))
@pytest.mark.parametrize("model", [SEPARATE, FUTURES_ONLY], ids=lambda model: model.value)
def test_an_other_trading_permission_that_is_on_fails_and_names_only_that_flag(
    model: ExchangeKeyModel, attribute: str
) -> None:
    name, check, _ = OTHER_FLAGS[attribute]
    result = check(_other(**{attribute: True}), model)
    assert result.status is FAIL
    assert f"{name} true (NOT ALLOWED)" in result.observed
    assert result.detail == (
        "Remove these permissions at the exchange (API Management): this software has no code "
        "for them, and this key model allows no trading permission beyond the ones it names. "
        f"Not allowed: {name}."
    )
    assert result.required == (
        "enableVanillaOptions and enableFixApiTrade false when the exchange reports them (other "
        "trading permissions must be off)"
    )


@pytest.mark.parametrize("attribute", sorted(OTHER_FLAGS))
def test_under_the_full_model_an_other_trading_permission_is_a_warn_to_be_seen_and_decided(
    attribute: str,
) -> None:
    name, check, _ = OTHER_FLAGS[attribute]
    capability = {
        "enableVanillaOptions": "trade vanilla options",
        "enableFixApiTrade": "trade through the FIX API",
    }[name]
    result = check(_other(**{attribute: True}), FULL)
    assert result.status is WARN
    assert f"{name} true (named by no decision)" in result.observed
    assert result.detail == (
        f"{name} is ON: the exchange reports that the key can {capability}. This software has no "
        "code for that capability and no decision of the user names it (Key model 2026-10-10), "
        "so it is to be seen and decided."
    )
    assert "held by the user's decision" not in result.detail


def test_under_the_full_model_other_trading_permissions_that_are_off_are_information() -> None:
    result = OTHER(_other(), FULL)
    assert result.status is PASS
    assert result.observed == (
        "enableVanillaOptions false (info: not held); enableFixApiTrade false (info: not held)"
    )
    assert result.detail == ""


def test_the_other_trading_check_is_a_fail_beside_a_note_and_names_only_the_forbidden_flag() -> (
    None
):
    """Under the futures-only model options trading is a FAIL even while FIX is merely unsaid."""
    result = OTHER(_other(enable_vanilla_options=True, enable_fix_api_trade=None), FUTURES_ONLY)
    assert result.status is FAIL
    assert result.observed == (
        "enableVanillaOptions true (NOT ALLOWED); "
        "enableFixApiTrade not reported (info: outside the core set)"
    )
    assert result.detail.endswith("Not allowed: enableVanillaOptions.")


def test_the_other_trading_check_titles_and_sources_follow_the_model() -> None:
    facts = _other()
    strict = "API key has no options or FIX trading permission"
    assert OTHER(facts, SEPARATE).title == strict
    assert OTHER(facts, FUTURES_ONLY).title == strict
    assert OTHER(facts, FULL).title == (
        "API key options and FIX trading permissions (named by no decision)"
    )
    assert OTHER(facts, SEPARATE).sources == ("BX-DC-14", "BX-SEC-05", "BX-PROBE-15")
    for model in SINGLE_KEY_MODELS:
        assert OTHER(facts, model).sources == (
            "BX-DC-14",
            "BX-SEC-05",
            "BX-PROBE-15",
            "Key model 2026-10-10",
        )


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.value)
def test_restrictions_that_could_not_be_read_make_the_other_trading_check_unknown(
    model: ExchangeKeyModel,
) -> None:
    facts = clean_facts(
        restrictions=None, failures={"api_permissions": read_failure("api_permissions", UNREAD)}
    )
    result = OTHER(facts, model)
    assert result.status is UNKNOWN
    assert result.observed == "not read"
    assert UNREAD in result.detail


@pytest.mark.parametrize("name", ["enableVanillaOptions", "enableFixApiTrade"])
@pytest.mark.parametrize("bad", ["true", "yes", 1, 0, [], {}], ids=repr)
def test_an_other_flag_with_a_value_that_is_not_a_boolean_fails_the_read(
    name: str, bad: object
) -> None:
    """No text is guessed at: the whole read fails, so every key check is UNKNOWN (fail closed)."""
    body = dict(restrictions_body())
    body[name] = bad
    with pytest.raises(ParseFailure) as caught:
        parse_api_restrictions(body)
    assert name in str(caught.value)


def test_a_parsed_answer_with_both_other_flags_carries_them() -> None:
    body = dict(restrictions_body())
    body["enableVanillaOptions"] = True
    body["enableFixApiTrade"] = False
    restrictions = parse_api_restrictions(body)
    assert restrictions.enable_vanilla_options is True
    assert restrictions.enable_fix_api_trade is False


# --- BX-DC-14.key_model: one key carries trading permissions -----------------------------------

ONE_KEY = (
    "One key carries trading permissions: any process that can read the Vault can place orders "
    "at the exchange once an order path exists (Phase 5)."
)
POSSIBLE_FUTURES = (
    "This key may hold spot, margin and transfer capabilities that this software never uses "
    "(see the flags above); under this model they must stay off on this key."
)
POSSIBLE_FULL = (
    "This key may hold spot, margin and transfer capabilities that this software never uses "
    "(see the flags above)."
)
LIVE_LOCK = (
    "The software live lock (RD-Q-03) still refuses every order. A user departure from SC-D03, "
    "answer 'Key model 2026-10-10'. This WARN cannot be silenced and is never a PASS."
)
ANY_IP = (
    "ipRestrict is false: the key works from any IP address. The private key stays in the "
    "Vault; an IP allow-list is optional."
)
KEY_MODEL_DETAIL = {
    FUTURES_ONLY: f"{ONE_KEY} {POSSIBLE_FUTURES} {LIVE_LOCK}",
    FULL: f"{ONE_KEY} {POSSIBLE_FULL} {LIVE_LOCK}",
}
"""The whole detail of ``BX-DC-14.key_model`` typed in, sentence by sentence, with no reference to
the constants of ``checks``."""
IP_STATES = (True, False, None)


def test_the_key_model_check_is_absent_under_the_separate_design() -> None:
    for ip_restrict in IP_STATES:
        assert checks.check_key_model(SEPARATE, ip_restrict=ip_restrict) is None


@pytest.mark.parametrize("ip_restrict", IP_STATES, ids=repr)
@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_the_key_model_check_is_always_a_warn_under_a_single_key_model(
    model: ExchangeKeyModel, ip_restrict: bool | None
) -> None:
    result = checks.check_key_model(model, ip_restrict=ip_restrict)
    assert result is not None
    assert result.check_id == "BX-DC-14.key_model" == checks.CHECK_KEY_MODEL
    assert result.status is WARN
    assert result.status not in {PASS, FAIL, UNKNOWN}
    assert model.value in result.observed
    assert len(result.detail) <= MAX_TEXT_CHARS


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_the_key_model_warning_is_exactly_these_words(model: ExchangeKeyModel) -> None:
    result = checks.check_key_model(model, ip_restrict=True)
    assert result is not None
    assert result.title == "One API key carries trading permissions"
    assert result.observed == (
        f"key model {model.value}: one key reads and carries trading permissions"
    )
    assert result.required == (
        "separate READ and TRADE keys (SC-D03); one key is a recorded user departure"
    )
    assert result.detail == KEY_MODEL_DETAIL[model]
    assert result.sources == ("SC-D03", "BX-DC-14", "RD-Q-03", "Key model 2026-10-10")


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_the_key_model_warning_says_the_plain_things_as_a_possibility_not_a_fact(
    model: ExchangeKeyModel,
) -> None:
    result = checks.check_key_model(model, ip_restrict=None)
    assert result is not None
    detail = result.detail
    assert "One key carries trading permissions" in detail
    assert (
        "any process that can read the Vault can place orders at the exchange once an order "
        "path exists"
    ) in detail
    assert "This key may hold spot, margin and transfer capabilities" in detail
    assert "this software never uses (see the flags above)" in detail
    assert "This key also holds" not in detail  # no longer stated as a fact about the key
    assert "exist at the exchange" not in detail
    assert "The software live lock (RD-Q-03) still refuses every order" in detail
    assert "cannot be silenced" in detail
    assert "never a PASS" in detail
    assert "Key model 2026-10-10" in detail
    assert "SC-D03" in detail


def test_the_key_model_warning_differs_by_what_the_other_permissions_may_be() -> None:
    futures_only = checks.check_key_model(FUTURES_ONLY, ip_restrict=None)
    full = checks.check_key_model(FULL, ip_restrict=None)
    assert futures_only is not None
    assert full is not None
    assert "must stay off on this key" in futures_only.detail
    assert "must stay off on this key" not in full.detail


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_an_open_ip_rule_adds_one_information_sentence_and_nothing_else_changes(
    model: ExchangeKeyModel,
) -> None:
    open_ip = checks.check_key_model(model, ip_restrict=False)
    assert open_ip is not None
    assert open_ip.detail == f"{KEY_MODEL_DETAIL[model]} {ANY_IP}"
    for other in (True, None):
        same = checks.check_key_model(model, ip_restrict=other)
        assert same is not None
        assert same.detail == KEY_MODEL_DETAIL[model]
        assert open_ip.model_copy(update={"detail": same.detail}) == same
    assert open_ip.status is WARN
    assert "optional" in open_ip.detail
    assert "any IP address" in open_ip.detail
    assert len(open_ip.detail) <= MAX_TEXT_CHARS  # the longest variant still fits the bound


def test_the_key_model_check_reads_the_model_and_the_ip_rule_and_the_rule_cannot_lift_it() -> None:
    parameters = inspect.signature(checks.check_key_model).parameters
    assert list(parameters) == ["key_model", "ip_restrict"]
    assert parameters["ip_restrict"].kind is inspect.Parameter.KEYWORD_ONLY
    for model in SINGLE_KEY_MODELS:
        statuses = set()
        for ip_restrict in IP_STATES:
            result = checks.check_key_model(model, ip_restrict=ip_restrict)
            assert result is not None
            statuses.add(result.status)
        assert statuses == {WARN}


# --- SEPARATE_READ_TRADE: the committed texts, pinned (regression) ------------------------------
# Typed in from the checks as they were committed (HEAD dd489ad). Every field of every verdict.

OLD_SOURCES = {
    "transfer": ("BX-DC-14", "BX-SEC-05", "BX-SEC-06", "BX-PROBE-15"),
    "scope": ("BX-DC-14", "BX-SEC-05", "BX-PROBE-15"),
    "futures": ("SC-D03", "BX-DC-14", "BX-SEC-04", "BX-PROBE-15"),
}
OLD_FUTURES_FAIL = (
    "A key with the futures permission could place futures orders; this program cannot send one "
    "(live lock), but a read key must not be able to. Remove 'Enable Futures' at the exchange "
    "(API Management), then repeat. If reads stop working without it (-2015), report that as the "
    "answer to BX-PROBE-15 instead of leaving the permission on."
)
OLD_EXPLICIT_FALSE = "Only an explicit false passes; a flag the exchange did not send is not 'off'."


def test_separate_transfer_check_is_word_for_word_the_committed_one() -> None:
    clean = TRANSFER(_facts(_flags()), SEPARATE)
    assert (clean.check_id, clean.status) == ("BX-DC-14.no_withdrawal_or_transfer", PASS)
    assert clean.title == "API key has no withdrawal or transfer permission"
    assert clean.required == (
        "enableWithdrawals, enableInternalTransfer, permitsUniversalTransfer all false"
    )
    assert clean.observed == "all three false"
    assert clean.detail == (
        "As the exchange reports them; the field semantics are not independently proven."
    )
    assert clean.sources == OLD_SOURCES["transfer"]
    failed = TRANSFER(
        _facts(_flags(enable_withdrawals=True, permits_universal_transfer=True)), SEPARATE
    )
    assert failed.status is FAIL
    assert failed.observed == "ON: enableWithdrawals, permitsUniversalTransfer"
    assert failed.detail == (
        "Remove the permission at the exchange (API Management) before any use. The program "
        "never changes it. accountConfig.canWithdraw is not evidence (BX-SEC-06)."
    )
    unknown = TRANSFER(_facts(_flags(enable_internal_transfer=None)), SEPARATE)
    assert unknown.status is UNKNOWN
    assert unknown.observed == "not reported: enableInternalTransfer"
    assert unknown.detail == OLD_EXPLICIT_FALSE
    assert unknown.required == clean.required
    assert unknown.title == clean.title


def test_separate_scope_check_is_word_for_word_the_committed_one() -> None:
    clean = SCOPE(_facts(_flags()), SEPARATE)
    assert (clean.check_id, clean.status) == ("BX-DC-14.trading_scope", PASS)
    assert clean.title == "API key has no spot, margin or portfolio-margin trading"
    assert clean.required == (
        "enableSpotAndMarginTrading, enableMargin, enablePortfolioMarginTrading all false"
    )
    assert clean.observed == "all three false"
    assert clean.detail == ""
    assert clean.sources == OLD_SOURCES["scope"]
    failed = SCOPE(
        _facts(_flags(enable_margin=True, enable_spot_and_margin_trading=True)), SEPARATE
    )
    assert failed.status is FAIL
    assert failed.observed == "ON: enableSpotAndMarginTrading, enableMargin"
    assert failed.detail == "Remove these permissions at the exchange (API Management)."
    unknown = SCOPE(_facts(_flags(enable_margin=None)), SEPARATE)
    assert unknown.status is UNKNOWN
    assert unknown.observed == "not reported: enableMargin"
    assert unknown.detail == OLD_EXPLICIT_FALSE


def test_separate_futures_check_is_word_for_word_the_committed_one() -> None:
    clean = FUTURES(_facts(_flags()), SEPARATE)
    assert (clean.check_id, clean.status) == ("BX-DC-14.futures_permission", PASS)
    assert clean.title == "READ key has no futures permission"
    assert clean.required == "enableFutures false (a read key reads only, SC-D03 (2))"
    assert clean.observed == "enableFutures false"
    assert clean.detail == ""
    assert clean.sources == OLD_SOURCES["futures"]
    failed = FUTURES(_facts(_flags(enable_futures=True)), SEPARATE)
    assert failed.status is FAIL
    assert failed.observed == "ON: enableFutures"
    assert failed.detail == OLD_FUTURES_FAIL
    unknown = FUTURES(_facts(_flags(enable_futures=None)), SEPARATE)
    assert unknown.status is UNKNOWN
    assert unknown.observed == "not reported: enableFutures"
    assert unknown.detail == OLD_EXPLICIT_FALSE


def test_separate_unread_restrictions_say_what_they_said_before() -> None:
    facts = clean_facts(
        restrictions=None, failures={"api_permissions": read_failure("api_permissions", UNREAD)}
    )
    result = FUTURES(facts, SEPARATE)
    assert result.status is UNKNOWN
    assert result.title == "READ key has no futures permission"
    assert result.detail == (
        f"api_permissions: {UNREAD}. Whether a futures key may call this endpoint is unproven "
        "(BX-PROBE-15); UNKNOWN is never read as 'no permission'."
    )


# --- the internal guards fail closed -----------------------------------------------------------


def test_the_strict_verdict_refuses_a_flag_that_this_model_holds() -> None:
    """A held flag judged as "must be off" would turn a permission into a FAIL or a PASS by
    accident; the strict renderer refuses it, so a wrong table cannot go unnoticed."""
    frame = checks._Frame("X.guard", "title", "required", ())
    held = checks._Reading(flag=checks._MARGIN, value=False, stance=checks._HELD)
    with pytest.raises(ValueError, match="needs the listed verdict"):
        checks._all_off_result(frame, [held], clean_observed="o", fail_detail="f")
    expected_on = checks._Reading(flag=checks._FUTURES, value=True, stance=checks._EXPECTED_ON)
    with pytest.raises(ValueError, match="needs the listed verdict"):
        checks._all_off_result(frame, [expected_on], clean_observed="o", fail_detail="f")


def test_nothing_judged_is_an_error_never_a_pass() -> None:
    with pytest.raises(ValueError, match="empty"):
        checks._worst([])


def test_the_futures_fail_text_that_no_single_key_model_could_reach_is_gone() -> None:
    """Decision G2: under the two single-key models ``enableFutures`` has no FAIL stance."""
    assert not hasattr(checks, "_FUTURES_FAIL_DETAIL_OTHER")
    for model in SINGLE_KEY_MODELS:
        stance = checks._STANCES[model][checks._FUTURES]
        assert FAIL not in {stance.on, stance.off, stance.unsaid}
        for value in (True, False, None):
            assert FUTURES(_facts(_flags(enable_futures=value)), model).status is not FAIL


def test_a_fail_with_no_text_that_says_how_to_fix_it_is_an_error_not_a_bare_fail() -> None:
    frame = checks._Frame("X.guard", "title", "required", ())
    reading = checks._Reading(flag=checks._VANILLA_OPTIONS, value=True, stance=checks._OFF_IF_SENT)
    with pytest.raises(ValueError, match="needs the text"):
        checks._listed_result(frame, [reading])
    assert checks._listed_result(frame, [reading], fail_detail="Fix it.").status is FAIL
