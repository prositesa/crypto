"""KR PM6 typed normalized facts, exact Fraction comparisons and UNKNOWN boundaries.

Synthetic normalized USD cost inputs exercise KR PLAN453-461/2347-2353. No wire
read, account authentication, live NEAR replay or venue producer is claimed.
The existing discrete helpers/goldens remain source-identical outside dispatch.
The hourly rates and caps are risk_money's HourlyFunding and FundingCaps. A rate
given as a float, a bool, a non-finite or an out-of-range Decimal is refused at
this consumer (by HourlyFunding itself or by the facts' own range check); decimal
text is risk_money's record contract and is read as its exact Decimal.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.position.support import (
    FILL_NS,
    HOUR_NS,
    make_facts,
    make_filters,
    make_profile,
    make_short,
    make_state,
)
from trader_domain.manage_eval import continuous_funding_close_due, decide_manage, funding_close_due
from trader_domain.manage_vocab import (
    ContinuousFundingFacts,
    HoldNote,
    ManageAction,
    ManageReason,
    TrailSpec,
    Truth,
)
from trader_domain.risk_money import FundingCaps, HourlyFunding

D = Decimal
NOW = FILL_NS + HOUR_NS
MAX_RATE = D("0.005")
MIN_RATE = D("-0.005")


def _hourly(rate: Decimal, prediction: Decimal | None) -> HourlyFunding:
    return HourlyFunding(
        relative_rate=rate,
        relative_prediction=prediction,
        absolute_rate=None,
        absolute_prediction=None,
    )


def _hourly_input(rate: object, prediction: object) -> HourlyFunding:
    # Untyped input on purpose: the refusal rows hand HourlyFunding a float, a bool or text.
    fields: dict[str, Any] = {
        "relative_rate": rate,
        "relative_prediction": prediction,
        "absolute_rate": None,
        "absolute_prediction": None,
    }
    return HourlyFunding(**fields)


def _caps(maximum: Decimal = MAX_RATE, minimum: Decimal | None = MIN_RATE) -> FundingCaps:
    return FundingCaps(max_rate=maximum, min_rate=minimum)


def _funding(**changes: Any) -> ContinuousFundingFacts:
    return replace(
        ContinuousFundingFacts(
            adverse_paid_since_entry_usd=D(0),
            adverse_unrealised_usd=D(0),
            hourly=_hourly(D("0.0001"), D("0.0001")),
            caps=_caps(),
            published_ns=NOW,
            next_publication_ns=NOW + HOUR_NS,
        ),
        **changes,
    )


def _reading(funding: ContinuousFundingFacts, *, short: bool = False) -> Truth:
    profile = make_short() if short else make_profile()
    return continuous_funding_close_due(
        profile, make_state(profile), make_facts(now_ns=NOW, funding=funding), make_filters()
    )


def test_cumulative_cost_and_next_hour_close_at_the_exact_hard_fraction() -> None:
    # N=1000, R_usd=20, hard budget=5; paid4.9 +next0.1 =5 exactly.
    facts = _funding(adverse_paid_since_entry_usd=D("4.9"))
    assert Fraction("4.9") + Fraction("0.0001") * 1000 == Fraction(5)
    assert _reading(facts) is Truth.TRUE
    assert (
        _reading(replace(facts, adverse_paid_since_entry_usd=D("4.899999999999999999999999999999")))
        is Truth.FALSE
    )
    assert (
        _reading(replace(facts, adverse_paid_since_entry_usd=D("4.900000000000000000000000000001")))
        is Truth.TRUE
    )


def test_unrealised_adverse_funding_is_part_of_the_budget_before_settlement() -> None:
    assert (
        _reading(_funding(adverse_paid_since_entry_usd=D("4.7"), adverse_unrealised_usd=D("0.2")))
        is Truth.TRUE
    )
    assert _reading(_funding(adverse_paid_since_entry_usd=D("4.7"))) is Truth.FALSE


def test_cumulative_hourly_cost_cannot_be_replaced_by_a_single_payment_test() -> None:
    readings = [
        _reading(_funding(adverse_paid_since_entry_usd=D("0.245") * hour)) for hour in range(1, 21)
    ]
    assert readings[:-1] == [Truth.FALSE] * 19
    assert readings[-1] is Truth.TRUE
    assert _reading(_funding(adverse_paid_since_entry_usd=D("0.245"))) is Truth.FALSE


@pytest.mark.parametrize("short", [False, True])
def test_next_hour_uses_the_larger_adverse_capped_relative_rate(short: bool) -> None:
    sign = -1 if short else 1
    rate = D("0.0001") * sign
    predicted = D("0.0003") * sign
    facts = _funding(hourly=_hourly(rate, predicted), adverse_paid_since_entry_usd=D("4.7"))
    assert _reading(facts, short=short) is Truth.TRUE
    assert _reading(replace(facts, hourly=_hourly(rate, rate)), short=short) is Truth.FALSE


@pytest.mark.parametrize("short", [False, True])
def test_a_missing_prediction_uses_the_relative_rate_alone(short: bool) -> None:
    # risk_money's rule: a REST row without the prediction is read by its rate alone.
    sign = -1 if short else 1
    facts = _funding(
        hourly=_hourly(D("0.0003") * sign, None), adverse_paid_since_entry_usd=D("4.7")
    )
    assert _reading(facts, short=short) is Truth.TRUE
    slower = replace(facts, hourly=_hourly(D("0.0001") * sign, None))
    assert _reading(slower, short=short) is Truth.FALSE


@pytest.mark.parametrize("short", [False, True])
def test_instrument_minimum_and_maximum_cap_both_observed_rates(short: bool) -> None:
    sign = -1 if short else 1
    facts = _funding(
        hourly=_hourly(D("0.1") * sign, D("0.2") * sign), caps=_caps(D("0.0002"), D("-0.0002"))
    )
    assert _reading(facts, short=short) is Truth.FALSE
    assert (
        _reading(replace(facts, adverse_paid_since_entry_usd=D("4.8")), short=short) is Truth.TRUE
    )


def test_a_missing_instrument_minimum_bounds_the_rate_at_minus_the_maximum() -> None:
    # risk_money FundingCaps.lower: only pre-IPO perpetuals publish a minimum.
    facts = _funding(hourly=_hourly(D("-0.1"), D("-0.2")), caps=_caps(D("0.0002"), None))
    assert _reading(facts, short=True) is Truth.FALSE
    assert _reading(replace(facts, adverse_paid_since_entry_usd=D("4.8")), short=True) is Truth.TRUE


def test_received_funding_is_not_an_adverse_next_hour_cost() -> None:
    assert _reading(_funding(hourly=_hourly(D("-0.1"), D("-0.2")))) is Truth.FALSE
    assert _reading(_funding(hourly=_hourly(D("0.1"), D("0.2"))), short=True) is Truth.FALSE


@pytest.mark.parametrize(
    "field",
    [
        "adverse_paid_since_entry_usd",
        "adverse_unrealised_usd",
        "hourly",
        "caps",
        "published_ns",
        "next_publication_ns",
    ],
)
def test_every_missing_normalized_member_stays_unknown_and_is_logged(field: str) -> None:
    funding = replace(_funding(adverse_paid_since_entry_usd=D(10)), **{field: None})
    assert _reading(funding) is Truth.UNKNOWN
    profile = make_profile(trail=TrailSpec(exchange_trail=False))
    decision = decide_manage(
        profile, make_state(profile), make_facts(now_ns=NOW, funding=funding), make_filters()
    )
    assert HoldNote.FUNDING_UNKNOWN in decision.notes
    assert ManageAction.CLOSE not in decision.action_set()


@pytest.mark.parametrize(
    ("published", "next_publication"), [(NOW + 1, NOW + HOUR_NS), (NOW - HOUR_NS, NOW)]
)
def test_a_future_or_expired_publication_is_unknown(published: int, next_publication: int) -> None:
    assert (
        _reading(
            _funding(
                adverse_paid_since_entry_usd=D(10),
                published_ns=published,
                next_publication_ns=next_publication,
            )
        )
        is Truth.UNKNOWN
    )


def test_continuous_rule_uses_no_discrete_lead_window_or_soft_hold_fraction() -> None:
    # This publication still has an hour left, well outside the discrete 600s window.
    assert _reading(_funding(adverse_paid_since_entry_usd=D("4.9"))) is Truth.TRUE
    assert _reading(_funding(adverse_paid_since_entry_usd=D("2.0"))) is Truth.FALSE


def test_explicit_observed_zero_is_known_and_not_a_missing_cost() -> None:
    assert _reading(_funding(hourly=_hourly(D(0), D(0)))) is Truth.FALSE
    assert _reading(_funding(hourly=None)) is Truth.UNKNOWN


@pytest.mark.parametrize(
    "value",
    [
        0.1,
        True,
        "0.1",
        D("NaN"),
        D("Infinity"),
        D("1e1000000000"),
        D("1e-1000000000"),
        D("1.1234567890123456789012345678901234567890"),
    ],
)
def test_native_money_rejects_coercion_or_unbounded_input(value: object) -> None:
    with pytest.raises((TypeError, ValueError), match=r"Decimal|range"):
        _funding(adverse_paid_since_entry_usd=value)


@pytest.mark.parametrize(
    "value",
    [
        0.1,
        True,
        D("NaN"),
        D("Infinity"),
        D("1e1000000000"),
        D("1e-1000000000"),
        D("1.1234567890123456789012345678901234567890"),
    ],
)
def test_relative_rates_reject_coercion_or_unbounded_input(value: object) -> None:
    # HourlyFunding refuses a float, a bool and a non-finite number (1e1000000000 is not
    # finite to pydantic); the facts refuse a finite Decimal outside the decimal range.
    with pytest.raises(ValueError, match=r"float|finite|range"):
        _funding(hourly=_hourly_input(value, None))
    with pytest.raises(ValueError, match=r"float|finite|range"):
        _funding(hourly=_hourly_input(D("0.0001"), value))


def test_a_relative_rate_given_as_decimal_text_is_read_as_its_exact_decimal() -> None:
    # risk_money's record contract: a Decimal or its text, never a float, a bool or an int.
    hourly = _hourly_input("0.0003", None)
    assert type(hourly.relative_rate) is Decimal
    assert hourly.relative_rate == D("0.0003")
    assert _reading(_funding(hourly=hourly, adverse_paid_since_entry_usd=D("4.7"))) is Truth.TRUE


@pytest.mark.parametrize("field", ["adverse_paid_since_entry_usd", "adverse_unrealised_usd"])
def test_normalized_adverse_cost_never_accepts_a_credit_as_negative_cost(field: str) -> None:
    with pytest.raises(ValueError, match="negative"):
        _funding(**{field: D("-0.1")})


def test_shared_pm6_dispatch_emits_the_existing_close_category_without_widening() -> None:
    profile = make_profile(trail=TrailSpec(exchange_trail=False))
    facts = make_facts(now_ns=NOW, funding=_funding(adverse_paid_since_entry_usd=D("4.9")))
    decision = decide_manage(profile, make_state(profile), facts, make_filters())
    assert funding_close_due(profile, make_state(profile), facts, make_filters())
    assert decision.steps[0].action is ManageAction.CLOSE
    assert decision.steps[0].reason is ManageReason.FUNDING_AVOIDANCE
    assert decision.steps[0].quantity == D(10)
    assert decision.stop_after == profile.stop


def test_actual_kr_relative_prediction_numeric_witness_does_not_use_absolute_rate() -> None:
    # KR PLAN2353: relative prediction 1.91e-5; absolute1.5668 is USD/contract,
    # not an accepted rate field. N49,R0.99 gives relative next cost0.0009359.
    profile = make_profile(
        entry_price=D(49), stop=D("48.01"), quantity=D(1), trail=TrailSpec(exchange_trail=False)
    )
    funding = _funding(hourly=_hourly(D("0.0000191"), D("0.0000191")))
    facts = make_facts(now_ns=NOW, mark=D(49), funding=funding)
    assert Fraction("0.0000191") * 49 == Fraction("0.0009359")
    assert (
        continuous_funding_close_due(profile, make_state(profile), facts, make_filters())
        is Truth.FALSE
    )


def test_normalized_decimal_input_limits_are_safe_at_the_equal_bounds() -> None:
    assert _reading(_funding(adverse_paid_since_entry_usd=D("1e30"))) is Truth.TRUE
    assert _reading(_funding(hourly=_hourly(D("1e-30"), D("1e-30")))) is Truth.FALSE
    boundary = D("1.123456789012345678901234567890123456789")
    assert len(boundary.as_tuple().digits) == 40
    assert _reading(_funding(adverse_paid_since_entry_usd=boundary)) is Truth.FALSE
