"""Original FAST history/guard/risk composition in independent synthetic R worlds.

These are supplied original-schema BACKTEST intents and native captures, not a
GEN producer/registration or isolation claim. Actual original P4/P5 kernels must
accept the first case; no approval, fill, FAST flag or cash result is stubbed.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.lab.test_reference_finance import finance_case, runner
from tests.unit.risk.engine_support import registered_for
from tests.unit.risk.support import ARMING_ID, make_intent
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.exec_ids import ClientIdRole
from trader_domain.guard_wire import CanaryFacts, CeilingView, GuardFacts
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import LabLabel
from trader_domain.latency_model import Profile
from trader_domain.paper_financial import CoreFastProjection
from trader_domain.replay_events import AggTradePrint, FundingSettled, event_order_key
from trader_domain.risk_ceilings import PaperAccount, PaperSteps, paper_guard_snapshot
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import decide
from trader_domain.risk_inputs import CanaryOtherVenues, CanarySource, GuardOrigin, RiskInputs
from trader_domain.risk_intent import AuthorityKind, IntentOrigin, TradeIntent
from trader_domain.risk_money import FundingModel
from trader_domain.risk_records import content_hash
from trader_domain.risk_state import RiskObservation
from trader_domain.venue_core import LiquidityLevel, MarketFrame
from trader_domain.venues import VenueId
from trader_lab import finance as finance_module
from trader_lab.finance import ReferenceBook, ReferenceFinanceInput
from trader_lab.runner import AddressedCase, BacktestRunner, KernelOperands


@dataclass(frozen=True, slots=True)
class FastCase:
    job: JobSpec
    event: AggTradePrint
    filled_at: AggTradePrint
    operands: KernelOperands
    original: ReferenceFinanceInput


def fast_case(*, stress_latency_ns: int = 0) -> FastCase:
    job, event, old, original = finance_case(stress_latency_ns=stress_latency_ns)
    scope = make_intent().authority_scope
    assert scope is not None
    price = event.price - original.base.price_tick
    intent = TradeIntent.model_validate(
        {
            **old.intent.model_dump(mode="json"),
            "origin": IntentOrigin.AI,
            "decision_id": ARMING_ID,
            "authority_ref": ARMING_ID,
            "authority_kind": AuthorityKind.LAB_ASSUMED_ARMED,
            "authority_valid_until_utc_ns": job.experiment.window.end_ns,
            "authority_scope": scope,
            "entry_price": format(price, "f"),
            "time_in_force": "GTX",
        }
    )
    assert intent.fast_budget
    assert old.policy is not None
    assert isinstance(old.policy.guard, GuardFacts)
    policy = replace(
        old.policy,
        fast=intent.fast_budget,
        guard=replace(old.policy.guard, registered_authorities={ARMING_ID: registered_for(intent)}),
    )
    execution = replace(
        old.execution,
        role=ClientIdRole.ENT,
        dispatch_key=replace(old.execution.dispatch_key, intent_id=intent.intent_id),
    )
    operands = replace(old, intent=intent, policy=policy, execution=execution)
    answer = decide(intent, old.inputs, old.limits, old.state, old.derived, policy)
    assert answer.approval is not None
    original = replace(original, leverage=answer.approval.target_leverage)
    labels = {*job.context.labels, LabLabel.ASSUMES_ARMING}
    job = job.model_copy(
        update={
            "context": job.context.model_copy(
                update={"labels": tuple(label for label in LabLabel if label in labels)}
            )
        }
    )
    # A real synthetic sell print reaches the resting bid before the original
    # immutable protection deadline. Its volume consumes the original queue.
    delay = (execution.protection_deadline_mono_ns - execution.now_mono_ns) // 2
    filled_at = event.model_copy(
        update={
            "available_ns": event.available_ns + delay,
            "exchange_ns": event.exchange_ns + delay,
            "seq": event.seq + 1,
            "trade_id": "synthetic-original-fast-maker-fill",
            "price": price,
            "quantity": original.books[0].frame.bids[0].quantity + answer.approval.quantity,
            "buyer_maker": True,
        }
    )
    return FastCase(job, event, filled_at, operands, original)


def prepare_current(
    bounded: BacktestRunner, case: FastCase, profile: Profile
) -> tuple[RiskInputs, CoreFastProjection]:
    assert bounded.finance is not None
    assert case.operands.policy is not None
    now = bounded.clock.now_utc_ns()
    capture = RiskObservation(
        now_ns=now,
        equity=case.original.seed.starting_equity_usd,
        clock_usable=True,
        reconciled=case.operands.inputs.accounts[0].reconciled,
    )
    # Only the evaluation time changes; every original native sample keeps its
    # own observation clock and the real owner decides its freshness.
    inputs = case.operands.inputs.model_copy(update={"now_utc_ns": now})
    inputs, state, policy = bounded.finance.prepare(profile, inputs, case.operands.policy, capture)
    answer = decide(
        case.operands.intent,
        inputs,
        case.operands.limits,
        state,
        case.operands.derived,
        policy,
    )
    assert answer.verdict.inputs_hash == content_hash(inputs)
    snapshot = next(row for row in bounded.finance.snapshots() if row.profile is profile)
    assert snapshot.fast_projection is not None
    return inputs, snapshot.fast_projection


def test_actual_fast_maker_fee_and_independent_pending_state_feed_original_next_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = fast_case(stress_latency_ns=2 * NS_PER_S)
    captured: list[PaperAccount] = []

    def capture(
        account: PaperAccount,
        ceilings: CeilingView,
        steps: PaperSteps,
        canary: CanaryFacts | Mapping[VenueId, CanaryFacts] | None,
        *,
        canary_source: CanarySource,
        canary_other_venues: CanaryOtherVenues | None,
    ) -> tuple[GuardFacts, GuardOrigin]:
        captured.append(account)
        return paper_guard_snapshot(
            account,
            ceilings,
            steps,
            canary,
            canary_source=canary_source,
            canary_other_venues=canary_other_venues,
        )

    monkeypatch.setattr(finance_module, "paper_guard_snapshot", capture)
    bounded = runner(case.job, case.operands, case.original)
    bounded.replay(
        ((case.event, case.filled_at),),
        (AddressedCase(event_order_key(case.event), case.operands),),
    )
    base, base_fast = prepare_current(bounded, case, Profile.BASE)
    stress, stress_fast = prepare_current(bounded, case, Profile.STRESS)
    assert bounded.finance is not None
    snapshots = bounded.finance.snapshots()
    assert base.accounts[0].positions
    assert stress.accounts[0].working_entries
    assert snapshots[0].engine.fills
    assert not snapshots[1].engine.fills
    assert base_fast.is_fast == ((case.event.key, True),)
    assert stress_fast.is_fast == ((case.event.key, False),)
    assert base_fast.root_sha256 == case.job.digest()
    assert base_fast.source == "ORIGINAL_VIRTUAL_USD_SEED_ACCOUNTING_UNIT"
    cash = dict(base_fast.fast_realized_pnl_usd)[case.operands.execution.scope.venue_id]
    assert cash.fraction() == -sum(Fraction(fill.commission) for fill in snapshots[0].engine.fills)
    assert cash.fraction() < 0
    actual_base, actual_stress = captured[-2:]
    assert actual_base.venues[0].positions[0].is_fast
    assert not actual_stress.venues[0].positions
    assert actual_base.venues[0].fast_realized_pnl_usd == cash.scalar400_exact()


def test_original_fast_funding_prefix_survives_actual_stop_close_and_final_flat() -> None:
    case = fast_case()
    intent = case.operands.intent
    assert intent.protection is not None
    assert intent.protection.stop is not None
    stop, tick = intent.protection.stop.trigger_price, case.original.base.price_tick
    funding = FundingSettled(
        available_ns=case.filled_at.available_ns + NS_PER_MS,
        exchange_ns=case.filled_at.exchange_ns + NS_PER_MS,
        key=case.event.key,
        family=case.event.family,
        epoch_id=case.event.epoch_id,
        source_ref="synthetic-original-fast-funding",
        seq=case.filled_at.seq + 1,
        rate=Decimal("0.001"),
        interval_ns=8 * 3600 * NS_PER_S,
        funding_model=FundingModel.DISCRETE,
    )
    closed_at = case.filled_at.model_copy(
        update={
            "available_ns": funding.available_ns + NS_PER_MS,
            "exchange_ns": funding.exchange_ns + NS_PER_MS,
            "seq": funding.seq + 1,
            "trade_id": "synthetic-original-fast-stop-boundary",
            "price": stop - tick,
        }
    )
    frame = MarketFrame(
        2,
        closed_at.available_ns,
        stop - tick,
        stop - tick,
        (LiquidityLevel(stop - 2 * tick, Decimal(1)),),
        (LiquidityLevel(stop, Decimal(1)),),
    )
    original = replace(
        case.original,
        books=(*case.original.books, ReferenceBook(event_order_key(closed_at), frame, 501)),
    )
    case = replace(case, original=original)
    bounded = runner(case.job, case.operands, original)
    bounded.replay(
        ((case.event, case.filled_at, funding, closed_at),),
        (AddressedCase(event_order_key(case.event), case.operands),),
    )
    _, fast = prepare_current(bounded, case, Profile.BASE)
    assert bounded.finance is not None
    actual = bounded.finance.snapshots()[0].engine
    assert actual.quantity == 0
    assert actual.income[0].fill_count_at_income == 1
    assert len(actual.fills) == 2
    assert fast.is_fast == ((case.event.key, False),)
    cash = dict(fast.fast_realized_pnl_usd)[case.operands.execution.scope.venue_id]
    expected = sum(
        (Fraction(fill.realized_pnl) - Fraction(fill.commission) for fill in actual.fills),
        Fraction(),
    ) + sum((Fraction(income.amount) for income in actual.income), Fraction())
    assert cash.fraction() == expected < 0


@pytest.mark.parametrize(
    "flag",
    [
        "halt",
        "sbox_unstable",
        "fast_latch",
        "daily_latch",
        "entry_blocked",
        "stale",
        "unrestored",
        "drawdown_rest_until_ns",
    ],
)
def test_actual_original_operational_refusal_survives_fast_financial_projection(flag: str) -> None:
    case = fast_case()
    policy = case.operands.policy
    assert policy is not None
    assert isinstance(policy.guard, GuardFacts)
    if flag == "halt":
        guard = replace(policy.guard, halt=True)
    elif flag == "sbox_unstable":
        guard = replace(policy.guard, sbox_unstable=True)
    else:
        venue = policy.guard.venues[VenueId.BINANCE]
        values = {
            "fast_latch": replace(venue, fast_latch=True),
            "daily_latch": replace(venue, daily_latch=True),
            "entry_blocked": replace(venue, entry_blocked=True),
            "stale": replace(venue, stale=True),
            "unrestored": replace(venue, unrestored=True),
            "drawdown_rest_until_ns": replace(
                venue, drawdown_rest_until_ns=case.event.available_ns + NS_PER_S
            ),
        }
        guard = replace(
            policy.guard,
            venues={
                **policy.guard.venues,
                VenueId.BINANCE: values[flag],
            },
        )
    policy = replace(policy, guard=guard)
    original = decide(
        case.operands.intent,
        case.operands.inputs,
        case.operands.limits,
        case.operands.state,
        case.operands.derived,
        policy,
    )
    assert original.approval is None
    assert RiskCode.GUARD_BLOCKED in original.verdict.reason_codes
    operands = replace(case.operands, policy=policy)
    result = runner(case.job, operands, case.original).replay(
        ((case.event,),), (AddressedCase(event_order_key(case.event), operands),)
    )
    assert all(row.answer.approval is None for row in result.cases)
    assert all(RiskCode.GUARD_BLOCKED in row.answer.verdict.reason_codes for row in result.cases)
    assert all(not row.engine.orders for row in result.financial)


def test_new_money_cut_does_not_renew_old_operational_guard_clock() -> None:
    case = fast_case()
    policy = case.operands.policy
    assert policy is not None
    assert isinstance(policy.guard, GuardFacts)
    assert not policy.guard.venues[VenueId.BINANCE].stale
    captured_at = case.event.available_ns - policy.max_guard_age_ns - 1
    policy = replace(policy, guard=replace(policy.guard, as_of_ns=captured_at))
    original = decide(
        case.operands.intent,
        case.operands.inputs,
        case.operands.limits,
        case.operands.state,
        case.operands.derived,
        policy,
    )
    assert original.approval is None
    assert RiskCode.CALC_FAILURE in original.verdict.reason_codes
    operands = replace(case.operands, policy=policy)
    result = runner(case.job, operands, case.original).replay(
        ((case.event,),), (AddressedCase(event_order_key(case.event), operands),)
    )
    assert all(row.answer.approval is None for row in result.cases)
    assert all(RiskCode.CALC_FAILURE in row.answer.verdict.reason_codes for row in result.cases)
    for snapshot in result.financial:
        assert not snapshot.engine.orders
        assert snapshot.guard is not None
        assert snapshot.guard.as_of_ns == captured_at
        assert snapshot.decision_account is not None
        assert snapshot.decision_account.as_of_utc_ns == case.event.available_ns
        assert snapshot.fast_projection is not None
        assert snapshot.fast_projection.utc_ns == case.event.available_ns
