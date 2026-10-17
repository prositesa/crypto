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
  permission is held by the user's decision; OFF is information (PASS), not a judgement.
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
    "enable_futures": {SEPARATE: (FAIL, PASS), FUTURES_ONLY: (PASS, WARN), FULL: (WARN, PASS)},
}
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
    for check in (TRANSFER, SCOPE, FUTURES):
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
    [
        "enable_futures",
        "enable_spot_and_margin_trading",
        "enable_margin",
        "permits_universal_transfer",
    ],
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
        for check in (TRANSFER, SCOPE, FUTURES):
            assert checks.ANSWER_KEY_MODEL in check(facts, model).sources
    for check in (TRANSFER, SCOPE, FUTURES):
        assert checks.ANSWER_KEY_MODEL not in check(facts, SEPARATE).sources


def test_no_key_check_of_a_single_key_model_calls_the_key_a_read_key() -> None:
    for model in SINGLE_KEY_MODELS:
        for values in ({}, USERS_KEY):
            facts = _facts(_flags(**values))
            for check in (TRANSFER, SCOPE, FUTURES):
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
            for check in (TRANSFER, SCOPE, FUTURES):
                result = check(facts, model)
                assert len(result.detail) <= MAX_TEXT_CHARS
                assert len(result.observed) <= MAX_TEXT_CHARS
                assert result.status is PASS or result.detail.strip()


def test_every_model_has_a_stance_for_every_flag() -> None:
    """The matrix is total: a new model or a new flag cannot be left without a verdict."""
    assert set(checks._STANCES) == set(ExchangeKeyModel)
    for model in ExchangeKeyModel:
        assert {flag.name for flag in checks._STANCES[model]} == {
            name for name, _, _ in FLAGS.values()
        }


# --- BX-DC-14.key_model: one key carries trading permissions -----------------------------------


def test_the_key_model_check_is_absent_under_the_separate_design() -> None:
    assert checks.check_key_model(SEPARATE) is None


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_the_key_model_check_is_always_a_warn_under_a_single_key_model(
    model: ExchangeKeyModel,
) -> None:
    result = checks.check_key_model(model)
    assert result is not None
    assert result.check_id == "BX-DC-14.key_model" == checks.CHECK_KEY_MODEL
    assert result.status is WARN
    assert result.status not in {PASS, FAIL, UNKNOWN}
    assert model.value in result.observed
    assert len(result.detail) <= MAX_TEXT_CHARS


@pytest.mark.parametrize("model", SINGLE_KEY_MODELS, ids=lambda model: model.value)
def test_the_key_model_warning_says_the_four_plain_things(model: ExchangeKeyModel) -> None:
    result = checks.check_key_model(model)
    assert result is not None
    detail = result.detail
    assert "One key carries trading permissions" in detail
    assert (
        "any process that can read the Vault can place orders at the exchange once an order "
        "path exists"
    ) in detail
    assert "spot, margin and transfer capabilities" in detail.lower()
    assert "this software never uses" in detail
    assert "The software live lock (RD-Q-03) still refuses every order" in detail
    assert "cannot be silenced" in detail
    assert "never a PASS" in detail
    assert "Key model 2026-10-10" in detail
    assert "SC-D03" in detail


def test_the_key_model_warning_differs_by_what_the_other_permissions_may_be() -> None:
    futures_only = checks.check_key_model(FUTURES_ONLY)
    full = checks.check_key_model(FULL)
    assert futures_only is not None
    assert full is not None
    assert "must stay off on this key" in futures_only.detail
    assert "This key also holds spot, margin and transfer capabilities" in full.detail
    assert "must stay off on this key" not in full.detail


def test_the_key_model_check_takes_the_model_alone_so_no_fact_and_no_option_reaches_it() -> None:
    assert list(inspect.signature(checks.check_key_model).parameters) == ["key_model"]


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
