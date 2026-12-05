"""Current-source causal controls for the retained OP15 mutation catalogue.

The incorporated SIMPLIFY-PROPOSAL-20261126 OP15-MUT correction requires Linux kills after
the bindings. OPE-15.json fix.mutations summarizes the historical payload/golden map.
Its fix.open_issues points to mut/ope15-r2/mutations.py in the recorded
project-status-remaining-dd262f worktree: 83 explicit rows, source SHA256
70bcc38b2b2a388805282ffbcb2a747b19f06559446fcefbc218eccde3d915e6.
Those host mutation results are not Linux proof.
Each case below runs the ordinary literal golden, compiles one uniquely matched change in
the actual current financial function/declaration, then requires that same oracle to fail.
Compilation, fixtures and product errors cannot count as an oracle failure.

Reuse, without another mutation campaign: QUAL-P11-CURRENT-6FA196-B on
6fa19600a54806c071c3d82cb3c43b51844b4a69 selected all tests/unit/position, deselected zero,
and passed these causal subjects; its eight unrelated failures remain RED. The relevant
product and test blobs are unchanged on cf0658bc9a7ab083f05586e315a15f28cc5c92b1:
* M10-43: test_facts_assembly::test_mutant_m10_43_skipped_recompute_turns_the_funding_golden_red
  and test_mutant_m10_43_skipped_recompute_turns_the_manager_golden_red;
  test_liquidation_binding::test_m10_43_a_variant_without_the_recompute_fails_the_same_check;
  test_position_properties_bound::test_the_known_case_holds_and_the_m10_43_mutant_turns_it_red.
* KR per-payment: test_continuous_funding::test_sampled_near_net_cost_golden_kills_per_payment_rule.
* KR capped absolute: test_continuous_funding::
  test_capped_absolute_rate_mutation_is_killed_with_known_cost_headroom.
Archive SHA256 fa35d1cb34c891f3325e6727617dee74fef855fb77eee9bbfb349da1909ed096.

PM7-1/2/3 are cancelled by K19, closing PLAN:3094, approved readme-answers:2432-2434.
Review REDUCE, BTC/cluster tightening and the review request remain tested. The inverse-only
PM6-5 role is cancelled by COIN-M-REMOVED/FUTURES-ONLY, readme-answers:2464-2470; this does
not claim its legacy helper branch is removed. PM8-3 directly checks the retained largest-
reduction assembly contract with constructor-built synthetic candidates and max-to-min;
it does not claim that the current decision producer emits competing reductions or that the
historical precedence-only edit was rerun. M10-42c/d/e retain the actual version payloads.
No test reads canonical cache, changes source files, adds a gate or constructs counterfeit DATA.
"""

import ast
import inspect
import re
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from types import CodeType, FunctionType, ModuleType

import pytest

from tests.unit.position.support import (
    FILL_NS,
    HOLD_NS,
    HOUR_NS,
    TICK,
    funding,
    level_target,
    make_facts,
    make_filters,
    make_profile,
    make_short,
    make_state,
    r_target,
    reading,
)
from trader_domain import manage_eval as evaluator
from trader_domain import manage_vocab as vocabulary
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_vocab import (
    BreakEvenSpec,
    EvidenceKind,
    ExitCategory,
    ExitProfile,
    ExitStyle,
    HoldNote,
    LiquidationFacts,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManageReason,
    ManageState,
    ManageStep,
    ReviewDirective,
    ReviewOutcome,
    TrailSpec,
    Truth,
)
from trader_domain.risk_intent import IntentAction

D = Decimal


class _MutationSetupError(RuntimeError):
    """A missing/ambiguous source fault is a setup failure, never a killed mutant."""


class _OracleBreachError(AssertionError):
    """Only a disagreement with the independent literal outcome is a kill."""


def _expect(actual: object, expected: object, role: str) -> None:
    if actual != expected:
        raise _OracleBreachError(f"{role}: expected {expected!r}; observed {actual!r}")


def _function_mutant(original: object, old: str, new: str) -> FunctionType:
    """The existing source-compile/FunctionType pattern, bounded to current OP15 functions."""
    if not isinstance(original, FunctionType):
        raise _MutationSetupError("the actual current financial function is required")
    name = original.__name__
    lines, first = inspect.getsourcelines(original)
    source = textwrap.dedent("".join(lines))
    count = source.count(old)
    if count != 1:
        raise _MutationSetupError(f"{name}: mutation matched {count} times")
    filename = inspect.getsourcefile(original)
    if filename is None:
        raise _MutationSetupError(f"{name}: current source filename is unavailable")
    compiled = compile("\n" * (first - 1) + source.replace(old, new, 1), filename, "exec")
    codes = [
        value
        for value in compiled.co_consts
        if isinstance(value, CodeType) and value.co_name == name
    ]
    if len(codes) != 1 or codes[0].co_freevars:
        raise _MutationSetupError(f"{name}: expected one closure-free current function")
    changed = FunctionType(codes[0], original.__globals__, name, original.__defaults__)
    changed.__kwdefaults__ = original.__kwdefaults__
    return changed


def _declaration_mutant(module: ModuleType, name: str, old: str, new: str) -> object:
    """Compile just one actual action/style declaration or financial minimum, not DATA."""
    source = inspect.getsource(module)
    nodes = [
        node
        for node in ast.parse(source).body
        if (isinstance(node, ast.ClassDef) and node.name == name)
        or (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
        )
    ]
    if len(nodes) != 1:
        raise _MutationSetupError(f"{name}: expected one current financial declaration")
    statement = ast.get_source_segment(source, nodes[0])
    if statement is None or statement.count(old) != 1:
        raise _MutationSetupError(f"{name}: financial mutation does not match exactly once")
    filename = inspect.getsourcefile(module)
    if filename is None:
        raise _MutationSetupError(f"{name}: current source filename is unavailable")
    compiled = compile(statement.replace(old, new, 1), filename, "exec")
    namespace = vars(module).copy()
    namespace["__annotations__"] = {}
    exec(compiled, namespace)  # noqa: S102 -- Only the selected actual financial declaration.
    return namespace[name]


def _decision(
    *,
    profile: ExitProfile | None = None,
    state: ManageState | None = None,
    facts: ManageFacts | None = None,
) -> ManageDecision:
    selected = profile or make_profile()
    return evaluator.decide_manage(
        selected, state or make_state(selected), facts or make_facts(), make_filters()
    )


def _review(
    action: ManageAction,
    *,
    category: ExitCategory = ExitCategory.THESIS_INVALIDATED,
    version: int = 0,
    stop: Decimal | None = None,
    share: Decimal | None = None,
) -> ReviewDirective:
    return ReviewDirective(
        action=action,
        category=category,
        state_ver=version,
        stop=stop,
        reduce_fraction=share,
    )


def _merge(
    review: ReviewDirective,
    *,
    profile: ExitProfile | None = None,
    state: ManageState | None = None,
    facts: ManageFacts | None = None,
    filters: ManageFilters | None = None,
) -> ManageDecision:
    selected = profile or make_profile()
    current, observed = state or make_state(selected), facts or make_facts()
    limits = filters or make_filters()
    code = evaluator.decide_manage(selected, current, observed, limits)
    return evaluator.manage_merge(
        code, review, profile=selected, state=current, facts=observed, filters=limits
    )


def _actions(decision: ManageDecision) -> tuple[ManageAction, ...]:
    return tuple(step.action for step in decision.steps)


def _hard_deadline() -> object:
    return _actions(_decision(facts=make_facts(now_ns=FILL_NS + HOLD_NS, mark=D("100.50"))))


def _received_funding() -> object:
    at = FILL_NS + 90 * 60 * NS_PER_S
    facts = make_facts(
        now_ns=at - 600 * NS_PER_S,
        funding=funding("0.005", at_ns=at, following_ns=FILL_NS + 3 * HOUR_NS),
    )
    return _actions(_decision(profile=make_short(), facts=facts))


def _safe_buffer() -> object:
    return evaluator.stop_beyond_liquidation(PositionDirection.LONG, D("98"), D("97.61"), D("0.40"))


def _wrong_side_of_liquidation() -> object:
    return evaluator.stop_beyond_liquidation(PositionDirection.LONG, D("98"), D("98.50"), D("0.40"))


def _lower_chandelier() -> object:
    decision = _decision(
        state=make_state(stop=D("102"), best_mark=D("103.20")),
        facts=make_facts(mark=D("102.90"), atr=D("0.5")),
    )
    return decision.is_hold, decision.stop_after


def _tightest_stop() -> object:
    return _decision(facts=make_facts(mark=D("103"), atr=D("0.5"))).stop_after


def _round_toward_entry() -> object:
    return evaluator.toward_entry(Fraction(D("100.2749")), Fraction(100), Fraction(TICK), 1)


def _break_even_gap() -> object:
    decision = _decision(
        state=make_state(best_mark=D("102.50")), facts=make_facts(mark=D("100.50"))
    )
    return decision.is_hold, decision.stop_after


def _dust_ladder() -> object:
    profile = make_profile(
        quantity=D("0.105"), take_profits=(r_target("1", "0.03"), r_target("2", "0.53"))
    )
    return tuple(
        (step.price, step.quantity, step.through)
        for step in evaluator.tp_ladder(
            profile, make_filters(), atr=D("1.5"), quantity=D("0.105"), filled=0
        )
    )


def _review_reduction_cover() -> object:
    decision = _merge(
        _review(ManageAction.REDUCE, share=D("0.5")), facts=make_facts(mark=D("102.50"))
    )
    return decision.cover_quantity, tuple((step.action, step.quantity) for step in decision.steps)


def _largest_reduction() -> object:
    """PM8 unit algorithm: two valid reducing candidates; no production-route assertion."""
    profile = make_profile()
    state, facts, filters = make_state(profile), make_facts(), make_filters()
    context = evaluator._context(profile, state, facts, filters)
    candidates = [
        ManageStep(
            action=ManageAction.REDUCE,
            reason=ManageReason.REVIEW_INVALIDATED,
            category=ExitCategory.THESIS_INVALIDATED,
            style=ExitStyle.REDUCE_ONLY_MARKET,
            stop=None,
            quantity=quantity,
            activate_price=None,
            callback_rate=None,
        )
        for quantity in (D(2), D(5))
    ]
    decision = evaluator._assemble(
        context,
        candidates,
        notes=set(),
        review=ReviewOutcome.APPLIED,
        requested=None,
        deadline_ns=state.hard_deadline_ns,
    )
    return tuple((step.action, step.quantity) for step in decision.steps), decision.cover_quantity


def _close_during_btc_shock() -> object:
    return _actions(
        _decision(facts=make_facts(now_ns=FILL_NS + HOLD_NS, mark=D("100.50"), btc_shock_down=True))
    )


def _review_loosening() -> object:
    merged = _merge(_review(ManageAction.TIGHTEN_STOP, stop=D("97.90")))
    return merged.review, merged.is_hold, merged.stop_after


def _state_loosening() -> object:
    try:
        changed = evaluator.tighten_state_stop(make_state(), make_profile(), D("97.90"))
    except ValueError as error:
        if str(error) != "a stop only tightens":
            raise
        return "REFUSED"
    return "ACCEPTED", changed.stop


def _stale_review() -> object:
    merged = _merge(_review(ManageAction.CLOSE, version=3))
    return merged.review, _actions(merged)


def _stop_version() -> object:
    return evaluator.tighten_state_stop(make_state(), make_profile(), D("99")).state_ver


def _deadline_version() -> object:
    return evaluator.shorten_hold(make_state(), deadline_ns=FILL_NS + HOLD_NS - 1).state_ver


def _trail_version() -> object:
    return evaluator.trail_placed(evaluator.start_state(make_profile(), fill_ns=FILL_NS)).state_ver


def _reduction_version() -> object:
    return evaluator.after_reduce(make_state(), quantity=D(1), take_profit=None).state_ver


def _mark_version() -> object:
    return evaluator.observe_mark(
        make_state(), make_profile(), mark=D("101"), at_ns=FILL_NS + HOUR_NS
    ).state_ver


def _additional_trail() -> object:
    decision = _decision(
        state=make_state(exchange_trail_placed=False), facts=make_facts(mark=D("102.50"))
    )
    return _actions(decision), decision.stop_after


def _ordinary_review_close() -> object:
    merged = _merge(_review(ManageAction.CLOSE, category=ExitCategory.REVERSAL))
    return merged.review, _actions(merged)


def _btc_one_r_floor() -> object:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    return _decision(
        profile=profile, facts=make_facts(mark=D("102"), btc_shock_down=True, cluster_longs=2)
    ).stop_after


def _btc_before_one_r() -> object:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    return _decision(
        profile=profile, facts=make_facts(mark=D("101.99"), btc_shock_down=True, cluster_longs=2)
    ).stop_after


def _first_target_before_one_r() -> object:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D("1.5")))
    return _decision(
        profile=profile, state=make_state(profile, tp_filled=1), facts=make_facts(mark=D("101.99"))
    ).stop_after


def _sample_before_one_r() -> object:
    return _decision(
        profile=make_profile(break_even=BreakEvenSpec(trigger_r=D(2))),
        facts=make_facts(
            mark=D("101.99"), invalidation=(reading(Truth.TRUE, EvidenceKind.SAMPLE),)
        ),
    ).stop_after


def _sample_after_price_retraced() -> object:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    return _decision(
        profile=profile,
        state=make_state(profile, best_mark=D("102.40")),
        facts=make_facts(mark=D("101"), invalidation=(reading(Truth.TRUE, EvidenceKind.SAMPLE),)),
    ).stop_after


def _review_before_one_r() -> object:
    merged = _merge(
        _review(ManageAction.TIGHTEN_STOP, category=ExitCategory.REVERSAL, stop=D("99")),
        facts=make_facts(mark=D("100.50")),
    )
    return merged.review, _actions(merged), merged.stop_after


def _review_beyond_rules() -> object:
    merged = _merge(
        _review(ManageAction.TIGHTEN_STOP, category=ExitCategory.REGIME_CHANGE, stop=D("100.28")),
        profile=make_profile(break_even=BreakEvenSpec(trigger_r=D(2))),
        facts=make_facts(mark=D("102.50")),
    )
    return merged.review, _actions(merged), merged.stop_after


def _review_just_before_one_r() -> object:
    merged = _merge(
        _review(ManageAction.TIGHTEN_STOP, category=ExitCategory.REVERSAL, stop=D("100.27")),
        profile=make_profile(break_even=BreakEvenSpec(trigger_r=D(2))),
        facts=make_facts(mark=D("101.99")),
    )
    return merged.review


def _review_after_price_retraced() -> object:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    merged = _merge(
        _review(ManageAction.TIGHTEN_STOP, category=ExitCategory.REVERSAL, stop=D("100.27")),
        profile=profile,
        state=make_state(profile, best_mark=D("102.20")),
        facts=make_facts(mark=D("101.50")),
    )
    return merged.review


def _review_at_chandelier() -> object:
    merged = _merge(
        _review(ManageAction.TIGHTEN_STOP, category=ExitCategory.REVERSAL, stop=D("101.50")),
        facts=make_facts(mark=D(103), atr=D("0.5")),
    )
    return merged.review


def _activation_rounding() -> object:
    return evaluator.trail_activation_level(make_profile(stop=D("98.01")), tick=TICK)


def _merged_targets_used() -> object:
    profile = make_profile(
        quantity=D(1),
        take_profits=(r_target("1", "0.003"), r_target("2", "0.5"), r_target("3", "0.497")),
    )
    first = evaluator.tp_ladder(profile, make_filters(), atr=D("1.5"), quantity=D(1), filled=0)
    changed = evaluator.after_reduce(
        make_state(profile), quantity=first[0].quantity, take_profit=first[0]
    )
    return changed.quantity, changed.tp_filled


def _clamped_target() -> object:
    profile = make_profile(take_profits=(r_target("1", "0.5"), level_target("102.10", "0.5")))
    return tuple(
        (step.price, step.quantity, step.through)
        for step in evaluator.tp_ladder(profile, make_filters(), atr=D(3), quantity=D(10), filled=0)
    )


def _close_fallback() -> object:
    decision = _decision(
        facts=make_facts(
            now_ns=FILL_NS + HOLD_NS,
            mark=D("100.50"),
            liquidation=LiquidationFacts(price=D("97.70"), buffer=D("0.40")),
        )
    )
    return tuple((step.action, step.stop, step.quantity) for step in decision.steps)


def _settlement_wait() -> object:
    at = FILL_NS + HOUR_NS
    return evaluator.funding_entry_wait(
        PositionDirection.LONG,
        bar_plan=True,
        rate=D("0.0005"),
        now_ns=at + NS_PER_S,
        funding_time_ns=at,
    )


def _remaining_after_reduction() -> object:
    return evaluator.after_reduce(make_state(), quantity=D(5), take_profit=None).quantity


def _activation_start() -> object:
    return evaluator.trail_activation_level(make_profile(trail=TrailSpec(start_r=D(2))), tick=TICK)


def _activation_reached() -> object:
    decision = _decision(
        state=make_state(exchange_trail_placed=False), facts=make_facts(mark=D(103))
    )
    return next(
        step.activate_price for step in decision.steps if step.action is ManageAction.ADD_TRAIL
    )


def _ladder_carry() -> object:
    profile = make_profile(
        take_profits=(r_target("1", "0.0001"), r_target("2", "0.3"), r_target("3", "0.3"))
    )
    return tuple(
        (step.price, step.quantity, step.through)
        for step in evaluator.tp_ladder(
            profile, make_filters(), atr=D("1.5"), quantity=D(10), filled=0
        )
    )


def _ladder_entry_shares() -> object:
    profile = make_profile(
        take_profits=(r_target("1", "0.3"), r_target("2", "0.3"), level_target("106", "0.4"))
    )
    return tuple(
        (step.price, step.quantity, step.through)
        for step in evaluator.tp_ladder(
            profile, make_filters(), atr=D("1.5"), quantity=D(7), filled=1
        )
    )


def _close_recorded_stop() -> object:
    return _decision(
        facts=make_facts(
            now_ns=FILL_NS + HOLD_NS,
            mark=D("100.50"),
            liquidation=LiquidationFacts(price=D("97.70"), buffer=D("0.40")),
        )
    ).stop_after


def _long_zero_buffer() -> object:
    return evaluator.liquidation_restore_level(PositionDirection.LONG, D("98.50"), D(0), TICK)


def _short_zero_buffer() -> object:
    return evaluator.liquidation_restore_level(PositionDirection.SHORT, D("101.50"), D(0), TICK)


def _unrestorable_buffer() -> object:
    return _actions(
        _decision(
            facts=make_facts(
                mark=D("98.30"),
                liquidation=LiquidationFacts(price=D("97.70"), buffer=D("0.40")),
            )
        )
    )


def _spread_inside_limit() -> object:
    return _decision(facts=make_facts(mark=D("102.50"), spread=D("0.007"))).stop_after


def _spread_outside_limit() -> object:
    return _decision(facts=make_facts(mark=D("102.50"), spread=D("0.0073"))).stop_after


def _break_even_after_retracement() -> object:
    return _decision(
        state=make_state(best_mark=D("102.10")), facts=make_facts(mark=D("101.50"))
    ).stop_after


def _btc_category() -> object:
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=D(2)))
    decision = _decision(
        profile=profile, facts=make_facts(mark=D("102.40"), btc_shock_down=True, cluster_longs=2)
    )
    return decision.steps[0].category


def _five_tick_minimum() -> object:
    decision = _decision(
        state=make_state(best_mark=D(103), stop=D("102.66")),
        facts=make_facts(mark=D("102.90"), atr=D("0.1")),
    )
    return decision.is_hold, decision.stop_after, HoldNote.TRAIL_STEP_TOO_SMALL in decision.notes


def _disabled_trail() -> object:
    profile = make_profile(trail=TrailSpec(exchange_trail=False))
    return _actions(
        _decision(profile=profile, state=make_state(profile, exchange_trail_placed=False))
    )


def _trail_after_retracement() -> object:
    decision = _decision(
        state=make_state(best_mark=D("103.20")), facts=make_facts(mark=D("101.75"), atr=D("0.5"))
    )
    return HoldNote.TRAIL_GAP in decision.notes


def _soft_stop_after_sufficient_mfe() -> object:
    return _actions(
        _decision(
            state=make_state(best_mark=D(101)),
            facts=make_facts(now_ns=FILL_NS + 2 * HOUR_NS, mark=D("99.90")),
        )
    )


def _short_entry_wait() -> object:
    at = FILL_NS + HOUR_NS
    return evaluator.funding_entry_wait(
        PositionDirection.SHORT,
        bar_plan=True,
        rate=D("-0.0005"),
        now_ns=at - NS_PER_S,
        funding_time_ns=at,
    )


def _discrete_funding(
    *, rate: str, mark: str, following: int, now: int | None = None
) -> ManageFacts:
    at = FILL_NS + 90 * 60 * NS_PER_S
    return make_facts(
        mark=D(mark),
        now_ns=at - 600 * NS_PER_S if now is None else now,
        funding=funding(rate, at_ns=at, following_ns=following),
    )


def _funding_mark_notional() -> object:
    return evaluator.funding_close_due(
        make_profile(),
        make_state(),
        _discrete_funding(rate="0.00499", mark="101", following=FILL_NS + 3 * HOUR_NS),
        make_filters(),
    )


def _funding_remaining_risk() -> object:
    return evaluator.funding_close_due(
        make_profile(),
        evaluator.after_reduce(make_state(), quantity=D(5), take_profit=None),
        _discrete_funding(rate="0.005", mark="100", following=FILL_NS + 3 * HOUR_NS),
        make_filters(),
    )


def _funding_equal_exit() -> object:
    return evaluator.funding_close_due(
        make_profile(),
        make_state(),
        _discrete_funding(rate="0.002", mark="100", following=FILL_NS + HOLD_NS),
        make_filters(),
    )


def _funding_at_payment() -> object:
    return evaluator.funding_close_due(
        make_profile(),
        make_state(),
        _discrete_funding(
            rate="0.005",
            mark="100",
            following=FILL_NS + 3 * HOUR_NS,
            now=FILL_NS + 90 * 60 * NS_PER_S,
        ),
        make_filters(),
    )


def _funding_entry_open_bound() -> object:
    at = FILL_NS
    return evaluator.funding_entry_cost(
        PositionDirection.LONG,
        rate=D("0.0001"),
        notional=D(1000),
        funding_times_ns=(at, at + HOUR_NS, at + 9 * HOUR_NS, at + 16 * HOUR_NS),
        start_ns=at,
        hold_ns=16 * HOUR_NS,
    )


def _close_precedence() -> object:
    decision = _decision(
        facts=make_facts(
            now_ns=FILL_NS + HOLD_NS,
            mark=D("98.30"),
            liquidation=LiquidationFacts(price=D("97.70"), buffer=D("0.40")),
        )
    )
    return decision.steps[0].reason


def _stop_tie_precedence() -> object:
    return (
        _decision(
            facts=make_facts(mark=D("102.50"), btc_shock_down=True, cluster_longs=2),
        )
        .steps[0]
        .reason
    )


def _merged_notes() -> object:
    return _merge(
        _review(ManageAction.TIGHTEN_STOP, stop=D(99)), facts=make_facts(cluster_cap_drift=True)
    ).notes


def _merged_review_request() -> object:
    return _merge(
        _review(ManageAction.TIGHTEN_STOP, stop=D(99)), facts=make_facts(cluster_cap_drift=True)
    ).review_requested


def _smallest_reduction() -> object:
    decision = _merge(
        _review(ManageAction.REDUCE, share=D("0.0001")), filters=make_filters(min_qty=D("0.010"))
    )
    return decision.steps[0].quantity


def _review_tick_rounding() -> object:
    return _merge(
        _review(ManageAction.TIGHTEN_STOP, stop=D("100.805")),
        facts=make_facts(mark=D("102.50")),
    ).stop_after


def _sample_is_not_a_close() -> object:
    return _actions(
        _decision(facts=make_facts(invalidation=(reading(Truth.TRUE, EvidenceKind.SAMPLE),)))
    )


@dataclass(frozen=True, slots=True)
class _FunctionCase:
    role: str
    function: str
    old: str
    new: str
    observe: Callable[[], object]
    expected: object


FUNCTION_CASES: tuple[_FunctionCase, ...] = (
    _FunctionCase(
        "M10-38",
        "time_stop_due",
        "if now_ns >= hard_deadline(profile, state):",
        "if now_ns > hard_deadline(profile, state):",
        _hard_deadline,
        (ManageAction.CLOSE,),
    ),
    _FunctionCase(
        "M10-39",
        "funding_payment",
        "return side_sign(side) * Fraction(rate) * notional",
        "return abs(Fraction(rate)) * notional",
        _received_funding,
        (),
    ),
    _FunctionCase(
        "M10-29",
        "stop_beyond_liquidation",
        "return gap > 0 and gap >= Fraction(buffer)",
        "return gap > 0 and gap <= Fraction(buffer)",
        _safe_buffer,
        expected=False,
    ),
    _FunctionCase(
        "M10-29b",
        "stop_beyond_liquidation",
        "return gap > 0 and gap >= Fraction(buffer)",
        "return gap != 0 and abs(gap) >= Fraction(buffer)",
        _wrong_side_of_liquidation,
        expected=False,
    ),
    _FunctionCase(
        "M10-30",
        "_protection_rules",
        "elif gain > 0 and _admissible(ctx, level):",
        "elif _admissible(ctx, level):",
        _lower_chandelier,
        (True, D("102")),
    ),
    _FunctionCase(
        "M10-30b",
        "_assemble",
        "tightest = max(stops, key=",
        "tightest = min(stops, key=",
        _tightest_stop,
        D("101.50"),
    ),
    _FunctionCase(
        "M10-31",
        "toward_entry",
        "if level > entry or (level == entry and sign > 0):",
        "if level < entry or (level == entry and sign > 0):",
        _round_toward_entry,
        Fraction(D("100.27")),
    ),
    _FunctionCase(
        "M10-32",
        "_break_even_candidate",
        "        return\n    if _admissible(ctx, level):",
        "        return\n    if True:",
        _break_even_gap,
        (True, D("98")),
    ),
    _FunctionCase(
        "M10-33",
        "tp_ladder",
        "if slices and remainder > 0 and _below_minimum(filters, remainder, slices[-1][0]):",
        "if False:",
        _dust_ladder,
        ((D("104"), D("0.105"), 2),),
    ),
    _FunctionCase(
        "M10-34",
        "_assemble",
        "cover = state.quantity - _amount(reduction.quantity)",
        "cover = state.quantity",
        _review_reduction_cover,
        (D(5), ((ManageAction.TIGHTEN_STOP, D(10)), (ManageAction.REDUCE, D(5)))),
    ),
    _FunctionCase(
        "M10-34b",
        "_assemble",
        "        chosen.append(reduction)\n",
        "        chosen = [replace(s, quantity=cover) for s in chosen]\n"
        "        chosen.append(reduction)\n",
        _review_reduction_cover,
        (D(5), ((ManageAction.TIGHTEN_STOP, D(10)), (ManageAction.REDUCE, D(5)))),
    ),
    _FunctionCase(
        "M10-37",
        "_time_rules",
        "if time_stop_due(profile, state, now_ns=facts.now_ns, mfe_r=ctx.mfe_r, r_now=ctx.r_now):",
        "if time_stop_due(profile, state, now_ns=facts.now_ns, mfe_r=ctx.mfe_r, r_now=ctx.r_now)"
        " and not facts.btc_shock_down:",
        _close_during_btc_shock,
        (ManageAction.CLOSE,),
    ),
    _FunctionCase(
        "M10-41",
        "_review_tightening",
        "if ctx.sign * (level - Fraction(ctx.state.stop)) <= 0:",
        "if False:",
        _review_loosening,
        (ReviewOutcome.NOT_TIGHTER, True, D(98)),
    ),
    _FunctionCase(
        "M10-41b",
        "tighten_state_stop",
        "if side_sign(profile.side) * (stop - state.stop) <= 0:",
        "if False:",
        _state_loosening,
        "REFUSED",
    ),
    _FunctionCase(
        "M10-42",
        "manage_merge",
        "if review.state_ver != state.state_ver:",
        "if False:",
        _stale_review,
        (ReviewOutcome.STALE, ()),
    ),
    _FunctionCase(
        "M10-42b",
        "tighten_state_stop",
        "state_ver=state.state_ver + 1",
        "state_ver=state.state_ver",
        _stop_version,
        1,
    ),
    _FunctionCase(
        "M10-42c",
        "shorten_hold",
        "state_ver=state.state_ver + 1",
        "state_ver=state.state_ver",
        _deadline_version,
        1,
    ),
    _FunctionCase(
        "M10-42d",
        "trail_placed",
        "state_ver=state.state_ver + 1",
        "state_ver=state.state_ver",
        _trail_version,
        1,
    ),
    _FunctionCase(
        "M10-42e",
        "after_reduce",
        "state_ver=state.state_ver + 1",
        "state_ver=state.state_ver",
        _reduction_version,
        1,
    ),
    _FunctionCase(
        "M10-42f",
        "observe_mark",
        "        worst_at_ns=at_ns if worse else state.worst_at_ns,\n",
        "        worst_at_ns=at_ns if worse else state.worst_at_ns,\n"
        "        state_ver=state.state_ver + 1,\n",
        _mark_version,
        0,
    ),
    _FunctionCase(
        "M10-44",
        "_assemble",
        "    if stops:\n        tightest = max(",
        "    if stops and not any(s.action is ManageAction.ADD_TRAIL for s in candidates):\n"
        "        tightest = max(",
        _additional_trail,
        ((ManageAction.TIGHTEN_STOP, ManageAction.ADD_TRAIL), D("100.27")),
    ),
    _FunctionCase(
        "A6-3",
        "_review_step",
        "elif action in _EXITS and review.category is not ExitCategory.THESIS_INVALIDATED:",
        "elif False:",
        _ordinary_review_close,
        (ReviewOutcome.NOT_INVALIDATED, ()),
    ),
    _FunctionCase(
        "A6-5b",
        "_cluster_rules",
        "at_one_r = ctx.r_now >= _ONE_R",
        "at_one_r = ctx.r_now > _ONE_R",
        _btc_one_r_floor,
        D("100.27"),
    ),
    _FunctionCase(
        "A6-4b",
        "_protection_rules",
        "early_target = state.tp_filled >= 1 and ctx.mfe_r >= _ONE_R",
        "early_target = state.tp_filled >= 1 and ctx.mfe_r >= Fraction(19, 20)",
        _first_target_before_one_r,
        D(98),
    ),
    _FunctionCase(
        "A6-5",
        "_cluster_rules",
        "at_one_r = ctx.r_now >= _ONE_R",
        "at_one_r = ctx.r_now >= Fraction(19, 20)",
        _btc_before_one_r,
        D(98),
    ),
    _FunctionCase(
        "A6-6",
        "_invalidation_rule",
        "        if ctx.r_now >= _ONE_R:\n"
        "            _break_even_candidate(ctx, ManageReason.INVALIDATION_TIGHTEN",
        "        if ctx.r_now >= Fraction(3, 5):\n"
        "            _break_even_candidate(ctx, ManageReason.INVALIDATION_TIGHTEN",
        _sample_before_one_r,
        D(98),
    ),
    _FunctionCase(
        "A6-6b",
        "_invalidation_rule",
        "        if ctx.r_now >= _ONE_R:\n"
        "            _break_even_candidate(ctx, ManageReason.INVALIDATION_TIGHTEN",
        "        if ctx.mfe_r >= _ONE_R:\n"
        "            _break_even_candidate(ctx, ManageReason.INVALIDATION_TIGHTEN",
        _sample_after_price_retraced,
        D(98),
    ),
    _FunctionCase(
        "A6-7",
        "_review_tightening",
        "        if ceiling is None:\n            return ReviewOutcome.BEFORE_ONE_R",
        "        if ceiling is None:\n            ceiling = Fraction(ctx.facts.mark)",
        _review_before_one_r,
        (ReviewOutcome.BEFORE_ONE_R, (), D(98)),
    ),
    _FunctionCase(
        "A6-7b",
        "rule_stop_ceiling",
        "    if mfe_r < _ONE_R:\n        return None",
        "    if mfe_r < Fraction(19, 20):\n        return None",
        _review_just_before_one_r,
        ReviewOutcome.BEFORE_ONE_R,
    ),
    _FunctionCase(
        "A6-7c",
        "_review_tightening",
        "ctx.profile, mfe_r=ctx.mfe_r, best=ctx.best,",
        "ctx.profile, mfe_r=ctx.r_now, best=ctx.best,",
        _review_after_price_retraced,
        ReviewOutcome.APPLIED,
    ),
    _FunctionCase(
        "A6-8",
        "_review_tightening",
        "if ctx.sign * (level - ceiling) > 0:",
        "if False:",
        _review_beyond_rules,
        (ReviewOutcome.TIGHTER_THAN_RULES, (), D(98)),
    ),
    _FunctionCase(
        "A6-8b",
        "rule_stop_ceiling",
        "    if mfe_r < Fraction(profile.trail.start_r):\n        return level",
        "    if True:\n        return level",
        _review_at_chandelier,
        ReviewOutcome.APPLIED,
    ),
    _FunctionCase(
        "A6-8c",
        "rule_stop_ceiling",
        "return max(level, chandelier) if side_sign(profile.side) > 0 else min(level, chandelier)",
        "return min(level, chandelier) if side_sign(profile.side) > 0 else max(level, chandelier)",
        _review_at_chandelier,
        ReviewOutcome.APPLIED,
    ),
    _FunctionCase(
        "A6-8d",
        "_review_tightening",
        "if review.category is not ExitCategory.THESIS_INVALIDATED:\n        ceiling",
        "if review.category is ExitCategory.THESIS_INVALIDATED:\n        ceiling",
        _review_before_one_r,
        (ReviewOutcome.BEFORE_ONE_R, (), D(98)),
    ),
    _FunctionCase(
        "A6-9",
        "trail_activation_level",
        "return (math.ceil(count) if sign > 0 else math.floor(count)) * Fraction(tick)",
        "return toward_entry(raw, Fraction(profile.entry_price), Fraction(tick), sign)",
        _activation_rounding,
        Fraction(D("102.99")),
    ),
    _FunctionCase(
        "LAD-1",
        "after_reduce",
        "used = take_profit.through",
        "used = used + 1",
        _merged_targets_used,
        (D("0.497"), 2),
    ),
    _FunctionCase(
        "LAD-3",
        "tp_prices",
        "if sign * (price - floor) <= 0:",
        "if False:",
        _clamped_target,
        ((D(102), D(5), 1), (D("102.01"), D(5), 2)),
    ),
    _FunctionCase(
        "PM1-1",
        "_assemble",
        "        if tightest is not None:\n            steps.append(tightest)\n",
        "",
        _close_fallback,
        ((ManageAction.CLOSE, None, D(10)), (ManageAction.TIGHTEN_STOP, D("98.10"), D(10))),
    ),
    _FunctionCase(
        "PM6-1",
        "funding_entry_wait",
        "near = -FUNDING_WAIT_AFTER_S * NS_PER_S < lead <= FUNDING_WAIT_WINDOW_S * NS_PER_S",
        "near = 0 < lead <= FUNDING_WAIT_WINDOW_S * NS_PER_S",
        _settlement_wait,
        FILL_NS + HOUR_NS + 5 * NS_PER_S,
    ),
)


FUNCTION_CASES += (
    _FunctionCase(
        "M10-34c",
        "after_reduce",
        "quantity=state.quantity - quantity,",
        "quantity=state.quantity,",
        _remaining_after_reduction,
        D(5),
    ),
    _FunctionCase(
        "A6-4",
        "_protection_rules",
        "early_target = state.tp_filled >= 1 and ctx.mfe_r >= _ONE_R",
        "early_target = state.tp_filled >= 1",
        _first_target_before_one_r,
        D(98),
    ),
    _FunctionCase(
        "A6-9b",
        "trail_activation_level",
        "raw = Fraction(profile.entry_price) + sign * Fraction(profile.trail.start_r)"
        " * risk_distance(",
        "raw = Fraction(profile.entry_price) + sign * Fraction(3, 2) * risk_distance(",
        _activation_start,
        Fraction(104),
    ),
    _FunctionCase(
        "A6-9c",
        "_protection_rules",
        "reached = ctx.sign * (Fraction(facts.mark) - activation) >= 0",
        "reached = ctx.sign * (Fraction(facts.mark) - activation) > 0",
        _activation_reached,
        None,
    ),
    _FunctionCase(
        "LAD-2",
        "tp_ladder",
        "        slices.append((price, size, index + 1))\n        carry = _ZERO",
        "        slices.append((price, size, index + 1))",
        _ladder_carry,
        ((D(104), D("3.001"), 2), (D(106), D(3), 3)),
    ),
    _FunctionCase(
        "LAD-5",
        "tp_ladder",
        "floor_step(Fraction(profile.take_profits[index].fraction) * whole, step) + carry,",
        "floor_step(Fraction(profile.take_profits[index].fraction) * held, step) + carry,",
        _ladder_entry_shares,
        ((D(104), D(3), 2), (D("105.92"), D(4), 3)),
    ),
    _FunctionCase(
        "LAD-6",
        "tp_ladder",
        "if slices and remainder > 0 and _below_minimum(filters, remainder, slices[-1][0]):",
        "if slices and remainder > 0 and remainder < Fraction(filters.min_qty):",
        _dust_ladder,
        ((D(104), D("0.105"), 2),),
    ),
    _FunctionCase(
        "PM1-1b",
        "_assemble",
        "            stop_after=stop_after,\n            cover_quantity=Decimal(0),",
        "            stop_after=state.stop,\n            cover_quantity=Decimal(0),",
        _close_recorded_stop,
        D("98.10"),
    ),
    _FunctionCase(
        "PM1-2",
        "liquidation_restore_level",
        "return level + step if level <= Fraction(price) else level",
        "return level + step if level < Fraction(price) else level",
        _long_zero_buffer,
        Fraction(D("98.51")),
    ),
    _FunctionCase(
        "PM1-3",
        "liquidation_restore_level",
        "    if level >= Fraction(price):\n        level -= step",
        "    if level > Fraction(price):\n        level -= step",
        _short_zero_buffer,
        Fraction(D("101.49")),
    ),
    _FunctionCase(
        "PM1-4",
        "_liquidation_rule",
        "        and ctx.sign * (level - Fraction(ctx.state.stop)) > 0\n"
        "        and _admissible(ctx, level)\n",
        "        and ctx.sign * (level - Fraction(ctx.state.stop)) > 0\n",
        _unrestorable_buffer,
        (ManageAction.CLOSE,),
    ),
    _FunctionCase(
        "PM2-3",
        "_protection_rules",
        "if ctx.mfe_r >= Fraction(profile.break_even.trigger_r) or early_target:",
        "if ctx.r_now >= Fraction(profile.break_even.trigger_r) or early_target:",
        _break_even_after_retracement,
        D("100.27"),
    ),
    _FunctionCase(
        "PM2-4",
        "_break_even_candidate",
        "steps.append(_stop_step(ctx, reason, level, REASON_CATEGORY.get(reason)))",
        "steps.append(_stop_step(ctx, reason, level, None))",
        _btc_category,
        ExitCategory.RISK_INCREASE,
    ),
    _FunctionCase(
        "PM3-2",
        "trail_min_step",
        "return max(TRAIL_STEP_ATR_SHARE * Fraction(atr), TRAIL_STEP_TICKS * Fraction(tick))",
        "return TRAIL_STEP_ATR_SHARE * Fraction(atr)",
        _five_tick_minimum,
        (True, D("102.66"), True),
    ),
    _FunctionCase(
        "PM3-3",
        "_protection_rules",
        "if not profile.trail.exchange_trail or state.exchange_trail_placed:",
        "if state.exchange_trail_placed:",
        _disabled_trail,
        (),
    ),
    _FunctionCase(
        "PM3-4",
        "_protection_rules",
        "if ctx.mfe_r >= Fraction(profile.trail.start_r):",
        "if ctx.r_now >= Fraction(profile.trail.start_r):",
        _trail_after_retracement,
        expected=True,
    ),
    _FunctionCase(
        "PM4-1",
        "time_stop_due",
        "return now_ns >= soft and mfe_r < Fraction(spec.soft_mfe_r) and r_now <= 0",
        "return now_ns >= soft and r_now <= 0",
        _soft_stop_after_sufficient_mfe,
        (),
    ),
    _FunctionCase(
        "PM6-2",
        "funding_entry_wait",
        "abs(Fraction(rate)) >= FUNDING_WAIT_MIN_RATE",
        "Fraction(rate) >= FUNDING_WAIT_MIN_RATE",
        _short_entry_wait,
        FILL_NS + HOUR_NS + 5 * NS_PER_S,
    ),
    _FunctionCase(
        "PM6-3",
        "funding_close_due",
        "profile.side, funding.rate, notional_usd(filters, held, Fraction(facts.mark))",
        "profile.side, funding.rate, notional_usd(filters, held, Fraction(profile.entry_price))",
        _funding_mark_notional,
        expected=True,
    ),
    _FunctionCase(
        "PM6-4",
        "funding_close_due",
        "budget = risk_usd(profile, filters, held)",
        "budget = risk_usd(profile, filters, Fraction(profile.quantity))",
        _funding_remaining_risk,
        expected=True,
    ),
    _FunctionCase(
        "PM6-6",
        "funding_close_due",
        "planned_exit < funding.following_time_ns",
        "planned_exit <= funding.following_time_ns",
        _funding_equal_exit,
        expected=False,
    ),
    _FunctionCase(
        "PM6-7",
        "funding_close_due",
        "        < funding.funding_time_ns\n",
        "        <= funding.funding_time_ns\n",
        _funding_at_payment,
        expected=False,
    ),
    _FunctionCase(
        "PM6-8",
        "funding_entry_cost",
        "if start_ns < moment <= start_ns + hold_ns",
        "if start_ns <= moment <= start_ns + hold_ns",
        _funding_entry_open_bound,
        Fraction(3, 10),
    ),
    _FunctionCase(
        "PM8-1",
        "_assemble",
        "winner = min(closes, key=_precedence)",
        "winner = max(closes, key=_precedence)",
        _close_precedence,
        ManageReason.LIQUIDATION_BUFFER,
    ),
    _FunctionCase(
        "PM8-2",
        "_assemble",
        "key=lambda step: (ctx.sign * _amount(step.stop), -_precedence(step)))",
        "key=lambda step: (ctx.sign * _amount(step.stop), _precedence(step)))",
        _stop_tie_precedence,
        ManageReason.BTC_SHOCK_TIGHTEN,
    ),
    _FunctionCase(
        "PM8-3",
        "_assemble",
        "reduction = max(reduces, key=lambda step: (_amount(step.quantity), -_precedence(step)))",
        "reduction = min(reduces, key=lambda step: (_amount(step.quantity), -_precedence(step)))",
        _largest_reduction,
        (((ManageAction.REDUCE, D(5)),), D(5)),
    ),
    _FunctionCase(
        "PM8-4",
        "manage_merge",
        "notes=set(code.notes),",
        "notes=set(),",
        _merged_notes,
        (HoldNote.LIQUIDATION_UNKNOWN,),
    ),
    _FunctionCase(
        "PM8-5",
        "manage_merge",
        "requested=code.review_requested,",
        "requested=None,",
        _merged_review_request,
        ExitCategory.PORTFOLIO_RISK,
    ),
    _FunctionCase(
        "PM8-6",
        "_partial_exit",
        "size = max(rounded, smallest)",
        "size = max(rounded, step)",
        _smallest_reduction,
        D("0.010"),
    ),
    _FunctionCase(
        "PM8-7",
        "_review_tightening",
        "level = toward_entry(Fraction(stop), entry, Fraction(ctx.filters.tick), ctx.sign)",
        "level = Fraction(stop)",
        _review_tick_rounding,
        D("100.80"),
    ),
    _FunctionCase(
        "PM9-1",
        "_invalidation_rule",
        "if any(reading.evidence is EvidenceKind.DATA for reading in true):",
        "if true:",
        _sample_is_not_a_close,
        (),
    ),
)


@pytest.mark.parametrize("case", FUNCTION_CASES, ids=[case.role for case in FUNCTION_CASES])
def test_current_function_golden_kills_the_actual_source_mutant(
    case: _FunctionCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    _expect(case.observe(), case.expected, case.role)
    changed = _function_mutant(getattr(evaluator, case.function), case.old, case.new)
    with monkeypatch.context() as mutation:
        mutation.setattr(evaluator, case.function, changed)
        with pytest.raises(_OracleBreachError, match=re.escape(f"{case.role}: expected")):
            _expect(case.observe(), case.expected, case.role)


def _action_values() -> object:
    return tuple(member.value for member in vocabulary.ManageAction)


def _reduction_mapping() -> object:
    return vocabulary.INTENT_ACTION_OF[ManageAction.REDUCE]


def _close_style() -> object:
    return vocabulary.STYLE_OF[ManageAction.CLOSE]


def _break_even_floor() -> object:
    try:
        BreakEvenSpec(trigger_r=D("0.99"))
    except ValueError as error:
        if "break-even" not in str(error):
            raise
        return "REFUSED"
    return "ACCEPTED"


def _trailing_floor() -> object:
    try:
        TrailSpec(start_r=D("1.49"))
    except ValueError as error:
        if "trailing start" not in str(error):
            raise
        return "REFUSED"
    return "ACCEPTED"


@dataclass(frozen=True, slots=True)
class _VocabularyCase:
    role: str
    name: str
    old: str
    new: str
    observe: Callable[[], object]
    expected: object
    namespace: ModuleType = vocabulary


VOCABULARY_CASES = (
    _VocabularyCase(
        "M10-35",
        "ManageAction",
        '    TIGHTEN_STOP = "TIGHTEN_STOP"\n',
        '    ADD = "ADD"\n    TIGHTEN_STOP = "TIGHTEN_STOP"\n',
        _action_values,
        ("TIGHTEN_STOP", "ADD_TRAIL", "REDUCE", "CLOSE", "CANCEL_ENTRY"),
    ),
    _VocabularyCase(
        "M10-36",
        "INTENT_ACTION_OF",
        "ManageAction.REDUCE: IntentAction.REDUCE,",
        "ManageAction.REDUCE: IntentAction.ADD,",
        _reduction_mapping,
        IntentAction.REDUCE,
    ),
    _VocabularyCase(
        "M10-40",
        "STYLE_OF",
        "ManageAction.CLOSE: ExitStyle.REDUCE_ONLY_MARKET,",
        "ManageAction.CLOSE: ExitStyle.STOP_MARKET,",
        _close_style,
        ExitStyle.REDUCE_ONLY_MARKET,
    ),
    _VocabularyCase(
        "A6-1",
        "BREAK_EVEN_MIN_R",
        "BREAK_EVEN_MIN_R: Final = Decimal(1)",
        'BREAK_EVEN_MIN_R: Final = Decimal("0.5")',
        _break_even_floor,
        "REFUSED",
    ),
    _VocabularyCase(
        "A6-2",
        "TRAIL_MIN_START_R",
        'TRAIL_MIN_START_R: Final = Decimal("1.5")',
        'TRAIL_MIN_START_R: Final = Decimal("1.0")',
        _trailing_floor,
        "REFUSED",
    ),
    _VocabularyCase(
        "PM2-1",
        "GAP_SPREAD_MULTIPLE",
        "GAP_SPREAD_MULTIPLE: Final = 3",
        "GAP_SPREAD_MULTIPLE: Final = 4",
        _spread_inside_limit,
        D("100.27"),
        evaluator,
    ),
    _VocabularyCase(
        "PM2-2",
        "GAP_SPREAD_MULTIPLE",
        "GAP_SPREAD_MULTIPLE: Final = 3",
        "GAP_SPREAD_MULTIPLE: Final = 2",
        _spread_outside_limit,
        D(98),
        evaluator,
    ),
    _VocabularyCase(
        "PM3-1",
        "TRAIL_STEP_TICKS",
        "TRAIL_STEP_TICKS: Final = 5",
        "TRAIL_STEP_TICKS: Final = 1",
        _five_tick_minimum,
        (True, D("102.66"), True),
        evaluator,
    ),
)


@pytest.mark.parametrize("case", VOCABULARY_CASES, ids=[case.role for case in VOCABULARY_CASES])
def test_current_financial_declaration_golden_kills_the_actual_source_mutant(
    case: _VocabularyCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    _expect(case.observe(), case.expected, case.role)
    changed = _declaration_mutant(case.namespace, case.name, case.old, case.new)
    with monkeypatch.context() as mutation:
        mutation.setattr(case.namespace, case.name, changed)
        with pytest.raises(_OracleBreachError, match=re.escape(f"{case.role}: expected")):
            _expect(case.observe(), case.expected, case.role)


def _misordered_ladder() -> object:
    try:
        make_profile(take_profits=(r_target("2", "0.5"), r_target("1", "0.5")))
    except ValueError as error:
        if "further than the one before" not in str(error):
            raise
        return "REFUSED"
    return "ACCEPTED"


def test_lad4_current_target_constructor_golden_kills_the_actual_source_mutant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    role = "LAD-4"
    _expect(_misordered_ladder(), "REFUSED", role)
    changed = _function_mutant(
        vocabulary.ExitProfile.__post_init__,
        "        raise ValueError(\n"
        '            "take-profit targets lie beyond the entry, each further than the one before"\n'
        "        )",
        "        pass",
    )
    with monkeypatch.context() as mutation:
        mutation.setattr(vocabulary.ExitProfile, "__post_init__", changed)
        with pytest.raises(_OracleBreachError, match="LAD-4: expected"):
            _expect(_misordered_ladder(), "REFUSED", role)
