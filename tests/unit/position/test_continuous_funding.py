"""KR PM6 typed normalized facts, exact Fraction comparisons and UNKNOWN boundaries.

Synthetic normalized net USD costs (positive debit, negative credit) exercise KR
PLAN453-461/2347-2353. No wire
read, account authentication, live NEAR replay or venue producer is claimed.
The existing discrete helpers/goldens remain source-identical outside dispatch.
The hourly rates and caps are risk_money's HourlyFunding and FundingCaps. A rate
given as a float, a bool, a non-finite or an out-of-range Decimal is refused at
this consumer (by HourlyFunding itself or by the facts' own range check); decimal
text is risk_money's record contract and is read as its exact Decimal.
"""

from dataclasses import replace
from decimal import Decimal, localcontext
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
from trader_domain import manage_eval as management
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import continuous_funding_close_due, decide_manage, funding_close_due
from trader_domain.manage_vocab import (
    ContinuousFundingFacts,
    ExitProfile,
    HoldNote,
    ManageAction,
    ManageFacts,
    ManageFilters,
    ManageReason,
    ManageState,
    TrailSpec,
    Truth,
)
from trader_domain.risk_money import FundingCaps, HourlyFunding, adverse_hourly_rate

D = Decimal
NOW = FILL_NS + HOUR_NS
MAX_RATE = D("0.005")
MIN_RATE = D("-0.005")

# Public capture: kr-design/quant-xarb/hist/kr_fund_NEAR.json, original rates index398 onward.
# SHA256 f1578a8fd69897fc7909f8c66b01d03a312d4871e153a2ee2922f2ca5112531c.
# These are 24 OBSERVED hourly rate rows, not account-log observations. The missing 2025-11-01
# 16:00Z/17:00Z intervals are not zero-filled. The model holds notional constant and settles only
# these sampled rows; 24 observed one-hour intervals lie inside a 26-hour calendar span. The
# retained plan's "hour20" is zero-based row20 (2025-11-01T20:00Z), not elapsed hour20.
NEAR_ROWS = (
    (0, "2025-10-31T22:00:00Z", "-0.000000992065277778"),
    (1, "2025-10-31T23:00:00Z", "-0.000008321268055556"),
    (2, "2025-11-01T00:00:00Z", "0.000033101851388889"),
    (3, "2025-11-01T01:00:00Z", "0.000015331519444444"),
    (4, "2025-11-01T02:00:00Z", "-0.000043114798611111"),
    (5, "2025-11-01T03:00:00Z", "0.000020489591666667"),
    (6, "2025-11-01T04:00:00Z", "-0.000060002330555556"),
    (7, "2025-11-01T05:00:00Z", "0.000023499091666667"),
    (8, "2025-11-01T06:00:00Z", "0.000002362679166667"),
    (9, "2025-11-01T07:00:00Z", "0.000009116640277778"),
    (10, "2025-11-01T08:00:00Z", "-0.000002579834722222"),
    (11, "2025-11-01T09:00:00Z", "0.000011357633333333"),
    (12, "2025-11-01T10:00:00Z", "-0.000020755384722222"),
    (13, "2025-11-01T11:00:00Z", "0.000002701554166667"),
    (14, "2025-11-01T12:00:00Z", "0.000009976431944444"),
    (15, "2025-11-01T13:00:00Z", "0.000015393768055556"),
    (16, "2025-11-01T14:00:00Z", "-0.000016535747222222"),
    (17, "2025-11-01T15:00:00Z", "-0.000017693391666667"),
    (20, "2025-11-01T18:00:00Z", "0.0025"),
    (21, "2025-11-01T19:00:00Z", "0.0025"),
    (22, "2025-11-01T20:00:00Z", "0.0025"),
    (23, "2025-11-01T21:00:00Z", "0.0025"),
    (24, "2025-11-01T22:00:00Z", "0.0025"),
    (25, "2025-11-01T23:00:00Z", "0.0025"),
)
NEAR_START_NS = 1_761_948_000_000_000_000
NEAR_NOTIONAL = D("49.6825")  # Original refuter: E198.73 x0.25, before display rounding.
NEAR_RISK = D("0.99365")  # Original refuter: E198.73 x0.005.
NEAR_CUMULATIVE = "the sampled NEAR cumulative rule first closes at row20 net of credits"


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
            paid_since_entry_usd=D(0),
            unrealised_usd=D(0),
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
    facts = _funding(paid_since_entry_usd=D("4.9"))
    assert Fraction("4.9") + Fraction("0.0001") * 1000 == Fraction(5)
    assert _reading(facts) is Truth.TRUE
    assert (
        _reading(replace(facts, paid_since_entry_usd=D("4.899999999999999999999999999999")))
        is Truth.FALSE
    )
    assert (
        _reading(replace(facts, paid_since_entry_usd=D("4.900000000000000000000000000001")))
        is Truth.TRUE
    )


def test_unrealised_adverse_funding_is_part_of_the_budget_before_settlement() -> None:
    assert _reading(_funding(paid_since_entry_usd=D("4.7"), unrealised_usd=D("0.2"))) is Truth.TRUE
    assert _reading(_funding(paid_since_entry_usd=D("4.7"))) is Truth.FALSE


def test_cumulative_hourly_cost_cannot_be_replaced_by_a_single_payment_test() -> None:
    readings = [_reading(_funding(paid_since_entry_usd=D("0.245") * hour)) for hour in range(1, 21)]
    assert readings[:-1] == [Truth.FALSE] * 19
    assert readings[-1] is Truth.TRUE
    assert _reading(_funding(paid_since_entry_usd=D("0.245"))) is Truth.FALSE


@pytest.mark.parametrize("short", [False, True])
def test_next_hour_uses_the_larger_adverse_capped_relative_rate(short: bool) -> None:
    sign = -1 if short else 1
    rate = D("0.0001") * sign
    predicted = D("0.0003") * sign
    facts = _funding(hourly=_hourly(rate, predicted), paid_since_entry_usd=D("4.7"))
    assert _reading(facts, short=short) is Truth.TRUE
    assert _reading(replace(facts, hourly=_hourly(rate, rate)), short=short) is Truth.FALSE


@pytest.mark.parametrize("short", [False, True])
def test_a_missing_prediction_uses_the_relative_rate_alone(short: bool) -> None:
    # risk_money's rule: a REST row without the prediction is read by its rate alone.
    sign = -1 if short else 1
    facts = _funding(hourly=_hourly(D("0.0003") * sign, None), paid_since_entry_usd=D("4.7"))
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
    assert _reading(replace(facts, paid_since_entry_usd=D("4.8")), short=short) is Truth.TRUE


def test_a_missing_instrument_minimum_bounds_the_rate_at_minus_the_maximum() -> None:
    # risk_money FundingCaps.lower: only pre-IPO perpetuals publish a minimum.
    facts = _funding(hourly=_hourly(D("-0.1"), D("-0.2")), caps=_caps(D("0.0002"), None))
    assert _reading(facts, short=True) is Truth.FALSE
    assert _reading(replace(facts, paid_since_entry_usd=D("4.8")), short=True) is Truth.TRUE


def test_received_funding_is_not_an_adverse_next_hour_cost() -> None:
    assert _reading(_funding(hourly=_hourly(D("-0.1"), D("-0.2")))) is Truth.FALSE
    assert _reading(_funding(hourly=_hourly(D("0.1"), D("0.2"))), short=True) is Truth.FALSE


@pytest.mark.parametrize(
    "field",
    [
        "paid_since_entry_usd",
        "unrealised_usd",
        "hourly",
        "caps",
        "published_ns",
        "next_publication_ns",
    ],
)
def test_every_missing_normalized_member_stays_unknown_and_is_logged(field: str) -> None:
    funding = replace(_funding(paid_since_entry_usd=D(10)), **{field: None})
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
                paid_since_entry_usd=D(10),
                published_ns=published,
                next_publication_ns=next_publication,
            )
        )
        is Truth.UNKNOWN
    )


def test_continuous_rule_uses_no_discrete_lead_window_or_soft_hold_fraction() -> None:
    # This publication still has an hour left, well outside the discrete 600s window.
    assert _reading(_funding(paid_since_entry_usd=D("4.9"))) is Truth.TRUE
    assert _reading(_funding(paid_since_entry_usd=D("2.0"))) is Truth.FALSE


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
        _funding(paid_since_entry_usd=value)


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
    assert _reading(_funding(hourly=hourly, paid_since_entry_usd=D("4.7"))) is Truth.TRUE


@pytest.mark.parametrize("field", ["paid_since_entry_usd", "unrealised_usd"])
@pytest.mark.parametrize("credit", [D("-0.1"), D("-1e30")])
def test_signed_net_cost_retains_a_credit_through_the_equal_lower_bound(
    field: str, credit: Decimal
) -> None:
    funding = _funding(**{field: credit})
    assert getattr(funding, field) == credit
    assert _reading(funding) is Truth.FALSE


@pytest.mark.parametrize("field", ["paid_since_entry_usd", "unrealised_usd"])
@pytest.mark.parametrize(
    "credit",
    [
        D("-1e31"),
        D("-1e1000000000"),
        D("-1e-1000000000"),
        D("-1.1234567890123456789012345678901234567890"),
    ],
)
def test_signed_net_cost_rejects_credit_beyond_the_existing_allocation_bounds(
    field: str, credit: Decimal
) -> None:
    with pytest.raises(ValueError, match="range"):
        _funding(**{field: credit})


def test_shared_pm6_dispatch_emits_the_existing_close_category_without_widening() -> None:
    profile = make_profile(trail=TrailSpec(exchange_trail=False))
    facts = make_facts(now_ns=NOW, funding=_funding(paid_since_entry_usd=D("4.9")))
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
    assert _reading(_funding(paid_since_entry_usd=D("1e30"))) is Truth.TRUE
    assert _reading(_funding(hourly=_hourly(D("1e-30"), D("1e-30")))) is Truth.FALSE
    boundary = D("1.123456789012345678901234567890123456789")
    assert len(boundary.as_tuple().digits) == 40
    assert _reading(_funding(paid_since_entry_usd=boundary)) is Truth.FALSE


@pytest.mark.parametrize("field", ["paid_since_entry_usd", "unrealised_usd"])
def test_signed_net_funding_credit_is_retained_before_the_exit_check(field: str) -> None:
    """Synthetic normalized debits5 and credit0.2 net to4.8, before the next0.1 cost."""
    changes = {"paid_since_entry_usd": D(5), "unrealised_usd": D(5)}
    changes[field] = D("-0.2")
    funding = _funding(**changes)
    assert getattr(funding, field) == D("-0.2")
    assert Fraction(5) - Fraction("0.2") + Fraction("0.1") == Fraction("4.9")
    assert _reading(funding) is Truth.FALSE


def _check_sampled_near_net_cost() -> None:
    """Modelled payments on captured rows only; never account-log or missing-hour evidence."""
    profile = make_profile(
        entry_price=NEAR_NOTIONAL,
        stop=NEAR_NOTIONAL - NEAR_RISK,
        quantity=D(1),
        trail=TrailSpec(exchange_trail=False),
    )
    state = management.start_state(profile, fill_ns=NEAR_START_NS)
    net_paid = Fraction(0)
    results: list[Truth] = []
    close: tuple[int, str, Fraction] | None = None
    for index, (elapsed_hours, timestamp, rate_text) in enumerate(NEAR_ROWS):
        rate = D(rate_text)
        published = NEAR_START_NS + elapsed_hours * HOUR_NS
        # The actual expected cost is kept as an exact Fraction. This conversion terminates
        # exactly and does not depend on the ambient Decimal context or product arithmetic.
        with localcontext() as context:
            context.prec = 50
            paid = D(net_paid.numerator) / D(net_paid.denominator)
        assert Fraction(paid) == net_paid
        funding = _funding(
            paid_since_entry_usd=paid,
            unrealised_usd=D(0),
            hourly=_hourly(rate, None),
            published_ns=published,
            next_publication_ns=published + HOUR_NS,
        )
        facts = make_facts(now_ns=published, mark=NEAR_NOTIONAL, funding=funding)
        result = management.continuous_funding_close_due(profile, state, facts, make_filters())
        results.append(result)
        if result is Truth.TRUE:
            close = (index, timestamp, net_paid / Fraction(NEAR_RISK))
            break
        # Only the completed modelled interval enters the next publication's cost. The
        # just-published coming-hour rate is not paid yet, and no next row is inspected here.
        net_paid += Fraction(rate) * Fraction(NEAR_NOTIONAL)
    assert results == [Truth.FALSE] * 20 + [Truth.TRUE], NEAR_CUMULATIVE
    assert close == (
        20,
        "2025-11-01T20:00:00Z",
        Fraction("0.2486667970138889"),
    ), NEAR_CUMULATIVE
    payments_r = [
        Fraction(rate) * Fraction(NEAR_NOTIONAL) / Fraction(NEAR_RISK) for _, _, rate in NEAR_ROWS
    ]
    assert max(payments_r) == Fraction("0.125")
    assert sum(payments_r, Fraction(0)) == Fraction("0.7486667970138889")


def test_sampled_near_net_cost_golden_kills_per_payment_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _check_sampled_near_net_cost()
    original = management.continuous_funding_close_due

    def per_payment(
        profile: ExitProfile, state: ManageState, facts: ManageFacts, filters: ManageFilters
    ) -> Truth:
        assert isinstance(facts.funding, ContinuousFundingFacts)
        funding = replace(facts.funding, paid_since_entry_usd=D(0), unrealised_usd=D(0))
        return original(profile, state, replace(facts, funding=funding), filters)

    monkeypatch.setattr(management, "continuous_funding_close_due", per_payment)
    with pytest.raises(AssertionError, match=NEAR_CUMULATIVE):
        _check_sampled_near_net_cost()


def test_capped_absolute_rate_mutation_is_killed_with_known_cost_headroom(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The captured rate units plus a SYNTHETIC net-paid0.01 distinguish even a capped error."""
    profile = make_profile(
        entry_price=D(49), stop=D("48.01"), quantity=D(1), trail=TrailSpec(exchange_trail=False)
    )
    hourly = HourlyFunding(
        relative_rate=D("0.0000191"),
        relative_prediction=D("0.0000191"),
        absolute_rate=D("1.5668"),
        absolute_prediction=D("1.5668"),
    )
    funding = _funding(hourly=hourly, paid_since_entry_usd=D("0.01"))
    facts = make_facts(now_ns=NOW, mark=D(49), funding=funding)
    assert Fraction("0.01") + Fraction("0.0000191") * 49 == Fraction("0.0109359")
    assert Fraction("0.01") + Fraction("0.005") * 49 == Fraction("0.255")
    assert Fraction("0.0109359") < Fraction("0.2475") < Fraction("0.255")
    message = "a capped absolute funding amount must not become the relative rate"

    def control() -> None:
        actual = management.continuous_funding_close_due(
            profile, make_state(profile), facts, make_filters()
        )
        assert actual is Truth.FALSE, message

    control()
    original_rate = adverse_hourly_rate

    def absolute_as_relative(
        side: PositionDirection, hourly: HourlyFunding, caps: FundingCaps
    ) -> Decimal:
        assert hourly.absolute_rate is not None
        assert hourly.absolute_prediction is not None
        wrong = HourlyFunding(
            relative_rate=hourly.absolute_rate,
            relative_prediction=hourly.absolute_prediction,
            absolute_rate=hourly.absolute_rate,
            absolute_prediction=hourly.absolute_prediction,
        )
        return original_rate(side, wrong, caps)

    monkeypatch.setattr(management, "adverse_hourly_rate", absolute_as_relative)
    with pytest.raises(AssertionError, match=message):
        control()
