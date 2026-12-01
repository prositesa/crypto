"""OP18 record fields: ``manage_record`` maps one finished trade's management observations to the
LE2 ``TradePath``, the entry-to-stop window and the exit summary.

Hand goldens for a long and a short (the numbers are worked by hand in each docstring), the
barrier-label control with a mutant that swaps the TP and stop touches and turns it RED, the
refusal of times out of order and of touches that disagree with the extremes, and the round trip
through the ``TradePath`` validators. All numbers are SYNTHETIC; this is HOST evidence only.
"""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any

import pytest

from tests.unit.position.support import (
    FILL_NS,
    HOUR_NS,
    make_profile,
    make_short,
    make_state,
)
from trader_domain import manage_record as module
from trader_domain.clock import NS_PER_S
from trader_domain.learn_records import CashEvent, ExactRatio, TradePath
from trader_domain.manage_record import (
    SCHEMA_GAPS,
    ExitFill,
    ExitSource,
    ManageObservation,
    ManageRecordFields,
    PostExitMark,
    barrier_label,
    entry_to_stop_window_ms,
    manage_record,
    record_r,
    trade_path,
)
from trader_domain.manage_vocab import ExitProfile, TpKind, TpTarget

MIN_NS = 60 * NS_PER_S
D = Decimal


def _long_profile() -> ExitProfile:
    """Entry 100.00, stop 98.00 (one R is 2.00), 10 units, TP1 at 1.5 R (103.00) for half."""
    return make_profile(
        take_profits=(TpTarget(kind=TpKind.R_MULTIPLE, value=D("1.5"), fraction=D("0.5")),)
    )


def _long_observation(**changes: Any) -> ManageObservation:
    """A long that touched TP1 at +20 min, peaked at 104.00 (+2 R) at +30 min, dipped to 99.00
    (-0.5 R) at +10 min, sold 5 at 103.00 (+1.5 R) at +20 min and 5 at 102.50 (+1.25 R) at +2 h;
    protection VERIFIED 1.234567 ms after the fill; funding paid 0.40 and received 0.15 USDT;
    post-exit marks 103.50, 101.50 and 105.70 (+0.5, -0.5, +1.6 R from the final 102.50)."""
    profile = _long_profile()
    exit_ns = FILL_NS + 2 * HOUR_NS
    base = ManageObservation(
        profile=profile,
        state=make_state(
            profile,
            quantity=D("5.000"),
            best_mark=D("104.00"),
            best_at_ns=FILL_NS + 30 * MIN_NS,
            worst_mark=D("99.00"),
            worst_at_ns=FILL_NS + 10 * MIN_NS,
            tp_filled=1,
        ),
        mark_path_complete=True,
        tp_touch_ns=FILL_NS + 20 * MIN_NS,
        stop_touch_ns=None,
        protection_verified_ns=FILL_NS + 1_234_567,
        exit_source=ExitSource.CODE_RULE,
        exit_fills=(
            ExitFill(
                event_ref="fill_tp1",
                quantity=D("5.000"),
                price=D("103.00"),
                at_ns=FILL_NS + 20 * MIN_NS,
            ),
            ExitFill(event_ref="fill_exit", quantity=D("5.000"), price=D("102.50"), at_ns=exit_ns),
        ),
        funding=(
            CashEvent(
                event_ref="fund_1",
                asset="USDT",
                amount=D("-0.40"),
                at_ns=FILL_NS + HOUR_NS,
                liquidity="FUNDING",
            ),
            CashEvent(
                event_ref="fund_2",
                asset="USDT",
                amount=D("0.15"),
                at_ns=FILL_NS + 90 * MIN_NS,
                liquidity="FUNDING",
            ),
        ),
        protection_incident_refs=("inc_1",),
        post_exit=(
            PostExitMark(at_ns=exit_ns + HOUR_NS, mark=D("103.50")),
            PostExitMark(at_ns=exit_ns + 4 * HOUR_NS, mark=D("101.50")),
            PostExitMark(at_ns=exit_ns + 24 * HOUR_NS + MIN_NS, mark=D("105.70")),
        ),
    )
    return replace(base, **changes)


def _short_observation(**changes: Any) -> ManageObservation:
    """A short (entry 100.00, stop 102.00, TP1 at 98.00 = 1 R) that fell to 97.00 (+1.5 R) at
    +40 min after rising to 101.00 (-0.5 R) at +5 min, touched TP1 at +35 min, closed all 10
    units at 98.40 (+0.8 R) at +1 h by a review; protection never verified; funding and incidents
    unknown; post-exit marks 99.00 (-0.3 R) and 97.40 (+0.5 R), the 24 h mark unknown."""
    profile = make_short(
        take_profits=(TpTarget(kind=TpKind.R_MULTIPLE, value=D(1), fraction=D("0.5")),)
    )
    exit_ns = FILL_NS + HOUR_NS
    base = ManageObservation(
        profile=profile,
        state=make_state(
            profile,
            best_mark=D("97.00"),
            best_at_ns=FILL_NS + 40 * MIN_NS,
            worst_mark=D("101.00"),
            worst_at_ns=FILL_NS + 5 * MIN_NS,
        ),
        mark_path_complete=True,
        tp_touch_ns=FILL_NS + 35 * MIN_NS,
        stop_touch_ns=None,
        protection_verified_ns=None,
        exit_source=ExitSource.REVIEW,
        exit_fills=(
            ExitFill(event_ref="fill_exit", quantity=D("10.000"), price=D("98.40"), at_ns=exit_ns),
        ),
        funding=None,
        protection_incident_refs=None,
        post_exit=(
            PostExitMark(at_ns=exit_ns + HOUR_NS, mark=D("99.00")),
            PostExitMark(at_ns=exit_ns + 4 * HOUR_NS, mark=D("97.40")),
            None,
        ),
    )
    return replace(base, **changes)


# ---------------------------------------------------------------------------------------------
# Hand goldens
# ---------------------------------------------------------------------------------------------


def test_long_golden() -> None:
    fields = manage_record(_long_observation())
    path = fields.path
    assert path.mfe_r == D(2)
    assert path.mfe_at_ns == FILL_NS + 30 * MIN_NS
    assert path.mae_r == D("-0.5")
    assert path.mae_at_ns == FILL_NS + 10 * MIN_NS
    assert path.barrier_label == "TP_FIRST"
    assert (path.post_exit_1h_r, path.post_exit_4h_r, path.post_exit_24h_r) == (
        D("0.5"),
        D("-0.5"),
        D("1.6"),
    )
    assert path.path_complete is True
    assert fields.entry_to_stop_window_ms == D("1.234567")
    summary = fields.exit
    assert summary.exit_source is ExitSource.CODE_RULE
    assert summary.exit_ns == FILL_NS + 2 * HOUR_NS
    assert [(p.event_ref, p.quantity, p.price, p.r) for p in summary.partials] == [
        ("fill_tp1", D(5), D(103), D("1.5"))
    ]
    assert (summary.final_exit.event_ref, summary.final_exit.r) == ("fill_exit", D("1.25"))
    assert summary.funding is not None
    assert [(t.asset, t.paid, t.received) for t in summary.funding] == [
        ("USDT", D("0.40"), D("0.15"))
    ]
    assert summary.protection_incident_refs == ("inc_1",)


def test_short_golden() -> None:
    fields = manage_record(_short_observation())
    path = fields.path
    assert path.mfe_r == D("1.5")
    assert path.mfe_at_ns == FILL_NS + 40 * MIN_NS
    assert path.mae_r == D("-0.5")
    assert path.mae_at_ns == FILL_NS + 5 * MIN_NS
    assert path.barrier_label == "TP_FIRST"
    assert (path.post_exit_1h_r, path.post_exit_4h_r) == (D("-0.3"), D("0.5"))
    assert path.post_exit_24h_r is None
    assert path.path_complete is False
    assert fields.entry_to_stop_window_ms is None
    summary = fields.exit
    assert summary.exit_source is ExitSource.REVIEW
    assert summary.partials == ()
    assert summary.final_exit.r == D("0.8")
    assert summary.funding is None
    assert summary.protection_incident_refs is None


def test_stop_first_golden_long() -> None:
    """The long stopped at 98.00 (-1 R, worst 97.90 = -1.05 R) at +5 min, TP1 never touched."""
    stop_ns = FILL_NS + 5 * MIN_NS
    observation = _long_observation(
        state=make_state(
            _long_profile(),
            best_mark=D("100.50"),
            best_at_ns=FILL_NS + MIN_NS,
            worst_mark=D("97.90"),
            worst_at_ns=stop_ns,
        ),
        tp_touch_ns=None,
        stop_touch_ns=stop_ns,
        exit_source=ExitSource.GUARD,
        exit_fills=(
            ExitFill(event_ref="fill_stop", quantity=D("10.000"), price=D("98.00"), at_ns=stop_ns),
        ),
        funding=(),
        post_exit=(None, None, None),
    )
    path = trade_path(observation)
    assert (path.mfe_r, path.mae_r) == (D("0.25"), D("-1.05"))
    assert path.barrier_label == "STOP_FIRST"
    assert path.path_complete is False
    assert manage_record(observation).exit.funding == ()


def test_incomplete_mark_path_is_unknown_never_zero() -> None:
    path = trade_path(_long_observation(mark_path_complete=False))
    assert (path.mfe_r, path.mfe_at_ns, path.mae_r, path.mae_at_ns) == (None, None, None, None)
    assert path.barrier_label == "UNKNOWN"
    assert path.post_exit_24h_r == D("1.6")
    assert path.path_complete is False


def test_record_r_is_exact_display_never_float() -> None:
    third = Fraction(1, 3)
    assert record_r(third) == ExactRatio.of(third).display()
    assert record_r(Fraction(5, 4)) == D("1.25")
    with pytest.raises(TypeError, match="exact Fraction"):
        record_r(0.25)  # type: ignore[arg-type]


def test_entry_to_stop_window() -> None:
    assert entry_to_stop_window_ms(FILL_NS, FILL_NS) == D(0)
    assert entry_to_stop_window_ms(FILL_NS, FILL_NS + 2_500_000_001) == D("2500.000001")
    assert entry_to_stop_window_ms(FILL_NS, None) is None
    with pytest.raises(ValueError, match="verified after the first fill"):
        entry_to_stop_window_ms(FILL_NS, FILL_NS - 1)


def test_schema_gaps_recorded() -> None:
    assert SCHEMA_GAPS == ("exit_source", "partials")
    assert not set(SCHEMA_GAPS) & set(TradePath.model_fields)


# ---------------------------------------------------------------------------------------------
# The barrier-label control and its mutant
# ---------------------------------------------------------------------------------------------

LabelFn = Callable[..., str]
_BARRIER_CASES = (
    ((True, 10, 20), "TP_FIRST"),
    ((True, 20, 10), "STOP_FIRST"),
    ((True, 10, 10), "STOP_FIRST"),
    ((True, 10, None), "TP_FIRST"),
    ((True, None, 10), "STOP_FIRST"),
    ((True, None, None), "NONE"),
    ((False, 10, 20), "UNKNOWN"),
)


def _barrier_mismatches(label: LabelFn) -> list[tuple[tuple[bool, int | None, int | None], str]]:
    """Run ``label`` on every case; return the cases whose actual label is not the golden."""
    wrong = []
    for (complete, tp_ns, stop_ns), expected in _BARRIER_CASES:
        actual = label(complete=complete, tp_touch_ns=tp_ns, stop_touch_ns=stop_ns)
        if actual != expected:
            wrong.append(((complete, tp_ns, stop_ns), actual))
    return wrong


def _swapped(*, complete: bool, tp_touch_ns: int | None, stop_touch_ns: int | None) -> str:
    """MUTANT: the TP and stop touches exchanged."""
    return barrier_label(complete=complete, tp_touch_ns=stop_touch_ns, stop_touch_ns=tp_touch_ns)


def test_barrier_label_golden() -> None:
    assert _barrier_mismatches(barrier_label) == []


def test_barrier_label_mutant_turns_red() -> None:
    assert _barrier_mismatches(_swapped) != []


def test_barrier_mutant_turns_long_golden_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same mutant inside the real mapping makes the long golden STOP_FIRST (RED)."""
    observation = _long_observation()
    assert trade_path(observation).barrier_label == "TP_FIRST"
    monkeypatch.setattr(module, "barrier_label", _swapped)
    assert trade_path(observation).barrier_label == "STOP_FIRST"


# ---------------------------------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------------------------------


def _fills(*times: int) -> tuple[ExitFill, ...]:
    return tuple(
        ExitFill(event_ref=f"f{i}", quantity=D("5.000"), price=D("102.00"), at_ns=at_ns)
        for i, at_ns in enumerate(times)
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"exit_fills": _fills(FILL_NS + HOUR_NS, FILL_NS + MIN_NS)}, "in time order"),
        ({"exit_fills": _fills(FILL_NS - 1, FILL_NS + HOUR_NS)}, "before the entry fill"),
        ({"exit_fills": _fills(FILL_NS + 20 * MIN_NS, FILL_NS + 25 * MIN_NS)}, "best mark lies"),
        ({"protection_verified_ns": FILL_NS - 1}, "verified after the first fill"),
        ({"tp_touch_ns": FILL_NS + 3 * HOUR_NS}, "TP1 touch lies between"),
        ({"stop_touch_ns": FILL_NS - 1}, "stop touch lies between"),
        (
            {"post_exit": (PostExitMark(at_ns=FILL_NS + 3 * HOUR_NS - 1, mark=D(1)), None, None)},
            "before the end of its window",
        ),
        (
            {
                "funding": (
                    CashEvent(
                        event_ref="late",
                        asset="USDT",
                        amount=D("-0.1"),
                        at_ns=FILL_NS + 3 * HOUR_NS,
                        liquidity="FUNDING",
                    ),
                )
            },
            "funding event lies between",
        ),
    ],
)
def test_times_out_of_order_refused(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _long_observation(**changes)


_EXIT_NS = FILL_NS + 2 * HOUR_NS
"""The long observation's final exit time."""


def test_post_exit_marks_out_of_order_refused() -> None:
    """The review probe: a 1 h mark taken at exit+30 h, after the 4 h (exit+5 h) and 24 h marks,
    was accepted as the 1 h excursion with path_complete True; it is now refused by the order
    check itself (the message names the order, not the later staleness check)."""
    marks = (
        PostExitMark(at_ns=_EXIT_NS + 30 * HOUR_NS, mark=D(90)),
        PostExitMark(at_ns=_EXIT_NS + 5 * HOUR_NS, mark=D("101.5")),
        PostExitMark(at_ns=_EXIT_NS + 24 * HOUR_NS, mark=D("105.7")),
    )
    with pytest.raises(ValueError, match=r"post-exit marks are in time order"):
        _long_observation(post_exit=marks)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_stale_post_exit_mark_refused(index: int) -> None:
    """Each window: a mark one ns past its window end plus the lag bound is refused."""
    marks = list(_long_observation().post_exit)
    window = module.POST_EXIT_WINDOWS_NS[index]
    marks[index] = PostExitMark(
        at_ns=_EXIT_NS + window + module.POST_EXIT_MARK_MAX_LAG_NS + 1, mark=D(100)
    )
    with pytest.raises(ValueError, match=r"post-exit mark is stale"):
        _long_observation(post_exit=tuple(marks))


def test_post_exit_mark_at_the_lag_bound_accepted() -> None:
    """The bound is closed: a mark exactly at window end plus the lag still measures the window."""
    marks = list(_long_observation().post_exit)
    marks[0] = PostExitMark(
        at_ns=_EXIT_NS + HOUR_NS + module.POST_EXIT_MARK_MAX_LAG_NS, mark=D("103.50")
    )
    path = trade_path(_long_observation(post_exit=tuple(marks)))
    assert path.post_exit_1h_r == D("0.5")
    assert path.path_complete is True


def test_stale_mark_guard_mutant_turns_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lesson 81 control: with the lag bound widened (the guard disabled), a 1 h mark taken at
    exit+3 h is accepted and reported as the 1 h excursion with path_complete True, the defect
    the review measured. The real bound refuses the same input."""
    marks = list(_long_observation().post_exit)
    marks[0] = PostExitMark(at_ns=_EXIT_NS + 3 * HOUR_NS, mark=D(90))
    with pytest.raises(ValueError, match=r"post-exit mark is stale"):
        _long_observation(post_exit=tuple(marks))
    monkeypatch.setattr(module, "POST_EXIT_MARK_MAX_LAG_NS", 100 * HOUR_NS)
    path = trade_path(_long_observation(post_exit=tuple(marks)))
    assert path.post_exit_1h_r == D("-6.25")
    assert path.path_complete is True


def test_worst_mark_after_exit_refused() -> None:
    state = replace(_long_observation().state, worst_at_ns=FILL_NS + 3 * HOUR_NS)
    with pytest.raises(ValueError, match="worst mark lies"):
        _long_observation(state=state)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"tp_touch_ns": None}, "TP1 touch and the best mark disagree"),
        ({"tp_touch_ns": FILL_NS + 31 * MIN_NS}, "after the best mark"),
        ({"stop_touch_ns": FILL_NS + 10 * MIN_NS}, "stop touch and the worst mark disagree"),
    ],
)
def test_touches_disagreeing_with_extremes_refused(changes: dict[str, Any], message: str) -> None:
    observation = _long_observation(**changes)
    with pytest.raises(ValueError, match=message):
        trade_path(observation)


def test_tp_touch_without_ladder_refused() -> None:
    observation = _long_observation(profile=make_profile())
    with pytest.raises(ValueError, match="without a take-profit ladder"):
        trade_path(observation)


def test_quantity_and_duplicates_refused() -> None:
    with pytest.raises(ValueError, match="exactly the entry quantity"):
        _long_observation(exit_fills=_fills(FILL_NS + HOUR_NS))
    duplicate = ExitFill(event_ref="f", quantity=D("5.000"), price=D(102), at_ns=FILL_NS + HOUR_NS)
    with pytest.raises(ValueError, match="once"):
        _long_observation(exit_fills=(duplicate, duplicate))


def test_non_native_members_refused() -> None:
    with pytest.raises(TypeError, match="exit source"):
        _long_observation(exit_source="GUARD")
    with pytest.raises(TypeError, match="mark_path_complete"):
        _long_observation(mark_path_complete=1)
    with pytest.raises(ValueError, match="tuple of three"):
        _long_observation(post_exit=(None, None))


def test_non_funding_cash_event_refused() -> None:
    fee = CashEvent(
        event_ref="fee", asset="USDT", amount=D("0.1"), at_ns=FILL_NS + MIN_NS, liquidity="TAKER"
    )
    with pytest.raises(ValueError, match="FUNDING liquidity"):
        _long_observation(funding=(fee,))


def test_extremes_on_the_wrong_side_refused() -> None:
    state = replace(_long_observation().state, best_mark=D("99.50"))
    with pytest.raises(ValueError, match="never worse"):
        trade_path(_long_observation(state=state, mark_path_complete=False))


# ---------------------------------------------------------------------------------------------
# Round trip through the real record validators
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("build", [_long_observation, _short_observation])
def test_round_trip_through_trade_path_validators(build: Callable[[], ManageObservation]) -> None:
    fields = manage_record(build())
    path = fields.path
    assert TradePath.model_validate(path.model_dump(mode="python")) == path
    assert TradePath.from_bytes(path.canonical_bytes()) == path
    assert ManageRecordFields.from_bytes(fields.canonical_bytes()) == fields


def test_trade_path_validator_refuses_a_float_r() -> None:
    path = manage_record(_long_observation()).path
    data = path.model_dump(mode="python")
    data["mfe_r"] = 2.0
    with pytest.raises(ValueError, match="Decimal"):
        TradePath.model_validate(data)


@pytest.mark.parametrize("precision", [6, 28, 60])
def test_exact_exit_quantities_do_not_depend_on_ambient_precision(precision: int) -> None:
    observation = _short_observation()
    quantity = D("10.000000000000000000000000000001")
    with localcontext() as context:
        context.prec = precision
        observation = replace(
            observation,
            profile=replace(observation.profile, quantity=quantity),
            state=replace(observation.state, quantity=quantity),
            exit_fills=(replace(observation.exit_fills[0], quantity=quantity),),
        )
    assert observation.exit_fills[0].quantity == quantity


@pytest.mark.parametrize("precision", [6, 28, 60])
def test_funding_amounts_remain_exact_under_ambient_precision(precision: int) -> None:
    observation = _short_observation()
    amount = D("0.123456789012345678901234567890")
    funding = (
        CashEvent(
            event_ref="precise-payment",
            asset="USDT",
            amount=amount.copy_negate(),
            at_ns=FILL_NS + 1,
            liquidity="FUNDING",
        ),
        CashEvent(
            event_ref="precise-credit",
            asset="USDT",
            amount=amount,
            at_ns=FILL_NS + 2,
            liquidity="FUNDING",
        ),
    )
    observation = replace(observation, funding=funding)
    with localcontext() as context:
        context.prec = precision
        fields = manage_record(observation)
    assert fields.exit.funding is not None
    assert [(item.paid, item.received) for item in fields.exit.funding] == [(amount, amount)], (
        "ambient Decimal context rounded recorded funding"
    )
