"""Synthetic original R/T2 inputs exercise public P13 finance and next P4 decisions.

No fixture is a measured model, registered production seed or qualified job.
"""

from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE, sample
from tests.unit.lab.test_recorded_job import decode, packet
from tests.unit.risk.engine_support import registered_for
from tests.unit.risk.support import make_intent
from tests.unit.sim import profile as sim_profile
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.guard_wire import GuardFacts
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import DataTier
from trader_domain.latency_model import Profile
from trader_domain.paper_queue import QueuePolicy
from trader_domain.replay_events import AggTradePrint, FundingSettled, event_order_key
from trader_domain.risk_ceilings import PaperSteps
from trader_domain.risk_evaluate import decide
from trader_domain.risk_inputs import CanarySource
from trader_domain.risk_intent import RiskBook, TimeInForce
from trader_domain.risk_money import FundingModel
from trader_domain.risk_records import GENESIS_HASH, content_hash
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_state import RiskObservation, RiskPolicy, RiskState
from trader_domain.venue_core import LiquidityLevel, MarketFrame, VenueCore
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import VenueId
from trader_domain.virtual_account import VirtualAccountConfig, VirtualSeedOrigin
from trader_lab.finance import ReferenceBook, ReferenceFinanceInput
from trader_lab.job import RecordedJobInput, recorded_wire
from trader_lab.runner import (
    AddressedCase,
    BacktestMode,
    BacktestRunner,
    KernelOperands,
    RunnerCancelledError,
    RunnerDeadlineError,
    RunnerExecutionError,
)

D = Decimal


def finance_case(
    *,
    stress_latency_ns: int = 0,
) -> tuple[JobSpec, AggTradePrint, KernelOperands, ReferenceFinanceInput]:
    job, event, operands = sample()
    job = job.model_copy(
        update={"context": job.context.model_copy(update={"data_tier": DataTier.T2})}
    )
    top = operands.inputs.markets[0].liquidity.top
    assert top is not None
    # A new declared manual IOC request uses the original captured ask before
    # Risk sizes it. The native book and all source timestamps stay unchanged.
    intent = make_intent(
        book=RiskBook.BACKTEST,
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        entry_price=top.best_ask,
        time_in_force=TimeInForce.IOC,
        created_utc_ns=event.available_ns,
        sizing=operands.intent.sizing,
        protection=operands.intent.protection,
    )
    operands = replace(
        operands,
        intent=intent,
        execution=replace(
            operands.execution,
            dispatch_key=replace(operands.execution.dispatch_key, intent_id=intent.intent_id),
        ),
    )
    assert operands.policy is not None
    assert operands.state is not None
    answer = decide(
        operands.intent,
        operands.inputs,
        operands.limits,
        operands.state,
        operands.derived,
        operands.policy,
    )
    assert answer.approval is not None
    guard = operands.policy.guard
    assert isinstance(guard, GuardFacts)
    spec, fees = operands.inputs.instruments[0], operands.inputs.fees[0]
    original = sim_profile()
    base = VenueProfile.model_validate(
        {
            **original.model_dump(),
            "key": spec.key,
            "family": spec.family,
            "capabilities": original.capabilities.model_copy(
                update={"scope": operands.execution.scope}
            ),
            "quantity_step": spec.step,
            "price_tick": spec.tick,
            "maker_fee": fees.maker_rate,
            "taker_fee": fees.taker_rate,
            "maker_queue": QueuePolicy("BASE", D(1), spec.step),
        },
        strict=True,
    )
    stress = base.model_copy(
        update={
            "maker_queue": QueuePolicy("STRESS", D(1), spec.step),
            "latency_ns": stress_latency_ns,
        }
    )
    seed = operands.inputs.accounts[0].pools[0].wallet_balance
    assert isinstance(seed, Decimal)
    start = job.experiment.window.start_ns
    state = RiskState.start(
        book=RiskBook.BACKTEST, scope=operands.state.scope, equity=seed, durable=False, now_ns=start
    )
    mark = operands.inputs.markets[0].mark
    assert mark is not None
    frame = MarketFrame(
        1,
        event.available_ns,
        mark.mark_price,
        event.price,
        (LiquidityLevel(event.price - spec.tick, D(1)),),
        (LiquidityLevel(event.price, D(1)),),
    )
    finance = ReferenceFinanceInput(
        seed=VirtualAccountConfig(
            book=RiskBook.BACKTEST,
            starting_equity_usd=seed,
            origin=VirtualSeedOrigin(
                key="synthetic.r.seed",
                version=1,
                source="CONFIG_ROW",
                row_timestamp_utc_ns=start,
                actor_kind="SYSTEM",
            ),
        ),
        base=base,
        stress=stress,
        isolated_collateral=D(100),
        leverage=answer.approval.target_leverage,
        initial_state=state,
        steps=PaperSteps(
            venues={VenueId.BINANCE: guard.venues[VenueId.BINANCE].steps}, fast=guard.steps
        ),
        risk_policy=RiskPolicy(),
        canary=None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
        books=(ReferenceBook(event_order_key(event), frame, 500),),
    )
    observation = RiskObservation(
        now_ns=event.available_ns,
        equity=seed,
        clock_usable=True,
        reconciled=operands.inputs.accounts[0].reconciled,
    )
    return job, event, replace(operands, observation=observation), finance


def next_case(
    event: AggTradePrint, operands: KernelOperands
) -> tuple[AggTradePrint, KernelOperands]:
    now = event.available_ns + NS_PER_S
    event = event.model_copy(
        update={
            "available_ns": now,
            "exchange_ns": now,
            "seq": event.seq + 1,
            "trade_id": "original-next-print",
        }
    )
    top = operands.inputs.markets[0].liquidity.top
    assert top is not None
    intent = make_intent(
        book=RiskBook.BACKTEST,
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        entry_price=top.best_ask,
        time_in_force=TimeInForce.IOC,
        created_utc_ns=now,
        trigger_ref="original-next-risk-request",
        sizing=operands.intent.sizing,
        protection=operands.intent.protection,
    )
    assert operands.observation is not None
    elapsed_ns = now - operands.execution.now_utc_ns
    execution = replace(
        operands.execution,
        now_utc_ns=now,
        now_mono_ns=operands.execution.now_mono_ns + elapsed_ns,
        protection_deadline_mono_ns=operands.execution.protection_deadline_mono_ns + elapsed_ns,
        dispatch_key=replace(operands.execution.dispatch_key, intent_id=intent.intent_id),
    )
    return event, replace(
        operands,
        intent=intent,
        inputs=operands.inputs.model_copy(update={"now_utc_ns": now}),
        execution=execution,
        observation=operands.observation.model_copy(update={"now_ns": now}),
    )


def runner(
    job: JobSpec,
    operands: KernelOperands,
    finance: ReferenceFinanceInput,
    *,
    financial_boundary_limit: int | None = 32,
) -> BacktestRunner:
    assert operands.intent.sizing is not None
    return BacktestRunner(
        job,
        BacktestMode.REFERENCE,
        ManualClock(0),
        bar_capacity=60,
        reference_risk_fraction=D(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
        finance=finance,
        financial_boundary_limit=financial_boundary_limit,
    )


def test_actual_fees_and_pending_exposure_feed_independent_next_risk_decisions() -> None:
    job, event, operands, finance = finance_case(stress_latency_ns=2 * NS_PER_S)
    following, later = next_case(event, operands)
    result = runner(job, operands, finance).replay(
        ((event, following),),
        (
            AddressedCase(event_order_key(event), operands),
            AddressedCase(event_order_key(following), later),
        ),
    )
    assert tuple(row.profile for row in result.cases) == (
        Profile.BASE,
        Profile.STRESS,
        Profile.BASE,
        Profile.STRESS,
    )
    base, stress = result.cases[2].financial, result.cases[3].financial
    assert base is not None
    assert stress is not None
    assert base.engine.fills
    assert not stress.engine.fills
    assert base.engine.wallet < finance.seed.starting_equity_usd
    assert stress.engine.wallet == finance.seed.starting_equity_usd
    assert base.decision_account is not None
    assert stress.decision_account is not None
    assert base.decision_account.positions
    assert stress.decision_account.working_entries
    actual_inputs = later.inputs.model_copy(update={"accounts": (base.decision_account,)})
    assert result.cases[2].answer.verdict.inputs_hash == content_hash(actual_inputs)
    first_approval = result.cases[0].answer.approval
    assert first_approval is not None
    assert base.accepted[0].approval.approval_hash == first_approval.approval_hash
    assert all(fill.utc_ns <= following.available_ns for fill in base.engine.fills)


def test_original_funding_and_actual_stop_pnl_change_the_following_account() -> None:
    job, event, operands, finance = finance_case()
    following, later = next_case(event, operands)
    following, later = next_case(following, later)
    funding = FundingSettled(
        exchange_ns=event.exchange_ns + NS_PER_S,
        available_ns=event.available_ns + NS_PER_S,
        key=event.key,
        family=event.family,
        epoch_id=event.epoch_id,
        source_ref="original-funding-row",
        seq=event.seq + 1,
        rate=D("0.001"),
        interval_ns=8 * 3600 * NS_PER_S,
        funding_model=FundingModel.DISCRETE,
    )
    assert operands.intent.protection is not None
    assert operands.intent.protection.stop is not None
    stop = operands.intent.protection.stop.trigger_price
    tick = finance.base.price_tick
    closed = MarketFrame(
        2,
        following.available_ns,
        stop - tick,
        stop - tick,
        (LiquidityLevel(stop - 2 * tick, D(1)),),
        (LiquidityLevel(stop, D(1)),),
    )
    finance = replace(
        finance, books=(*finance.books, ReferenceBook(event_order_key(following), closed, 501))
    )
    result = runner(job, operands, finance).replay(
        ((event, funding, following),),
        (
            AddressedCase(event_order_key(event), operands),
            AddressedCase(event_order_key(following), later),
        ),
    )
    source = result.cases[2].financial
    assert source is not None
    assert source.decision_account is not None
    assert source.engine.income
    assert source.engine.income[0].amount < 0
    assert any(fill.realized_pnl < 0 for fill in source.engine.fills)
    assert source.decision_account.pools[0].wallet_balance < finance.seed.starting_equity_usd
    assert source.state.ledger.equity < finance.seed.starting_equity_usd
    assert source.accepted[0].intent == operands.intent
    # Native financial conservation, from the actual engine's monetary records.
    expected = (
        Fraction(finance.seed.starting_equity_usd)
        + sum(
            (
                Fraction(fill.realized_pnl) - Fraction(fill.commission)
                for fill in source.engine.fills
            ),
            Fraction(0),
        )
        + sum((Fraction(income.amount) for income in source.engine.income), Fraction(0))
    )
    assert Fraction(source.engine.wallet) == expected
    funding_boundary = next(
        row
        for row in source.boundaries
        if row.kind == "PUBLIC_EVENT" and row.source_event_kind == "FUNDING_SETTLED"
    )
    assert funding_boundary.event_ns == funding.exchange_ns
    assert funding_boundary.available_ns == funding.available_ns
    assert funding_boundary.income_count == 1
    assert source.boundaries[-1].fill_count == len(source.engine.fills)
    assert source.boundaries[-1].income_count == len(source.engine.income)


def financial_packet() -> tuple[RecordedJobInput, KernelOperands]:
    """Original recorded FIRE with an explicit actual R/T2 financial recipe."""
    value, original = packet()
    _, _, operands, finance = finance_case()
    assert operands.observation is not None
    assert original.intent.authority_ref is not None
    assert original.policy is not None
    assert isinstance(original.policy.guard, GuardFacts)
    assert original.limits is not None
    assert original.state is not None
    assert original.derived is not None
    policy = replace(
        original.policy,
        guard=replace(
            original.policy.guard,
            registered_authorities={original.intent.authority_ref: registered_for(original.intent)},
        ),
    )
    assert isinstance(policy.guard, GuardFacts)
    context = DecisionContextV2.capture(
        original.intent,
        original.inputs,
        original.limits,
        original.state,
        original.derived,
        policy,
        original_ceiling=policy.ceiling,
        original_guard=policy.guard,
        expected_answer=decide(
            original.intent,
            original.inputs,
            original.limits,
            original.state,
            original.derived,
            policy,
        ),
        release_sha256=content_hash("synthetic recorded finance release"),
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=original.inputs.now_utc_ns,
    )
    finance = replace(
        finance,
        books=(replace(finance.books[0], before_event=value.cases[0].event_key),),
    )
    value = value.model_copy(
        update={
            "job": value.job.model_copy(
                update={"context": value.job.context.model_copy(update={"data_tier": DataTier.T2})}
            ),
            "finance_wire": recorded_wire(TypeAdapter(ReferenceFinanceInput), finance),
            "cases": (
                value.cases[0].model_copy(
                    update={
                        "context_hash": context.context_hash,
                        "decision_context_wire": context.to_bytes().decode("ascii"),
                        "observation_wire": recorded_wire(
                            TypeAdapter(RiskObservation),
                            operands.observation,
                        ),
                    }
                ),
            ),
        }
    )
    return value, replace(original, observation=operands.observation, policy=policy)


def test_financial_recording_reuses_existing_canonical_types_without_new_intents() -> None:
    value, operands = financial_packet()
    decoded = decode(value)
    assert decoded.finance is not None
    assert decoded.finance.books[0].before_event == value.cases[0].event_key
    assert decoded.cases[0].observation == operands.observation


def test_future_original_book_is_refused_before_any_financial_effect() -> None:
    job, event, operands, finance = finance_case()
    book = finance.books[0]
    finance = replace(
        finance,
        books=(
            replace(
                book,
                frame=replace(
                    book.frame,
                    utc_ns=event.available_ns + 1,
                ),
            ),
        ),
    )
    with pytest.raises(RunnerExecutionError, match="future book") as caught:
        runner(job, operands, finance).replay(
            ((event,),), (AddressedCase(event_order_key(event), operands),)
        )
    assert caught.value.completed == ()
    assert len(caught.value.finance) == 2
    assert all(
        not row.engine.fills and row.engine.wallet == finance.seed.starting_equity_usd
        for row in caught.value.finance
    )


def test_source_failure_retains_actual_financial_prefix_and_completed_decisions() -> None:
    job, event, operands, finance = finance_case()
    cause = OSError("original recorded tape unavailable")

    def events() -> Iterator[AggTradePrint]:
        yield event
        raise cause

    with pytest.raises(RunnerExecutionError) as caught:
        runner(job, operands, finance).replay(
            (events(),), (AddressedCase(event_order_key(event), operands),)
        )
    assert caught.value.cause is cause
    assert len(caught.value.completed) == 2
    assert len(caught.value.finance) == 2
    assert all(row.engine.fills and len(row.accepted) == 1 for row in caught.value.finance)


@pytest.mark.parametrize("stop", ["mono", "utc", "cancel"])
def test_each_original_financial_observation_checks_the_same_lifetime_and_keeps_its_prefix(
    stop: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    job, event, operands, finance = finance_case()
    following, _ = next_case(event, operands)
    frame = replace(finance.books[0].frame, sequence=2, utc_ns=following.available_ns)
    finance = replace(
        finance,
        books=(
            *finance.books,
            ReferenceBook(event_order_key(following), frame, 501),
            ReferenceBook(event_order_key(following), replace(frame, sequence=3), 502),
        ),
    )
    clock = ManualClock(0)
    cancelled = False
    assert operands.intent.sizing is not None
    bounded = BacktestRunner(
        job,
        BacktestMode.REFERENCE,
        clock,
        bar_capacity=60,
        reference_risk_fraction=D(operands.intent.sizing.value),
        deadline_mono_ns=PROCESSING_DEADLINE,
        deadline_utc_ns=10 * PROCESSING_DEADLINE,
        cancelled=lambda: cancelled,
        finance=finance,
    )
    observed: list[tuple[int, str]] = []
    original = VenueCore.observe

    def after_observe(
        self: VenueCore, actual: MarketFrame, *, book_sequence: int | None = None
    ) -> None:
        nonlocal cancelled
        original(self, actual, book_sequence=book_sequence)
        assert self.profile.maker_queue is not None
        observed.append((actual.sequence, self.profile.maker_queue.profile))
        if actual.sequence == 2:
            if stop == "mono":
                clock.advance_ns(PROCESSING_DEADLINE)
            elif stop == "utc":
                clock.step_utc_ns(10 * PROCESSING_DEADLINE)
            else:
                cancelled = True

    monkeypatch.setattr(VenueCore, "observe", after_observe)
    expected = RunnerCancelledError if stop == "cancel" else RunnerDeadlineError
    with pytest.raises(expected) as caught:
        bounded.replay(((event, following),), (AddressedCase(event_order_key(event), operands),))
    assert observed == [(1, "BASE"), (1, "STRESS"), (2, "BASE")]
    error = caught.value
    assert isinstance(error, (RunnerCancelledError, RunnerDeadlineError))
    assert len(error.completed) == 2
    assert len(error.finance) == 2
    base, stress = error.finance
    assert base.engine.frame == frame
    assert stress.engine.frame == finance.books[0].frame
    assert base.engine.book_sequence == 501
    assert stress.engine.book_sequence == 500
    assert base.engine.fills
    assert stress.engine.fills


def test_financial_prefix_allocation_refuses_before_another_actual_engine_effect() -> None:
    job, event, operands, finance = finance_case()
    with pytest.raises(RunnerExecutionError, match="caller-admitted allocation") as caught:
        runner(job, operands, finance, financial_boundary_limit=1).replay(
            ((event,),), (AddressedCase(event_order_key(event), operands),)
        )
    assert caught.value.completed == ()
    base, stress = caught.value.finance
    assert base.boundary_limit == 1
    assert len(base.boundaries) == 1
    assert base.boundaries[0].kind == "BOOK_BOUNDARY"
    assert base.engine.frame == finance.books[0].frame
    assert base.engine.trade_sequence is None
    assert not base.engine.fills
    assert stress.boundary_limit == 1
    assert not stress.boundaries
    assert stress.engine.frame is None
    assert not stress.engine.fills


def test_failure_after_real_observation_retains_that_actual_prefix_and_original_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, event, operands, finance = finance_case()
    original = VenueCore.observe
    cause = OSError("synthetic transport observation failure after the real public operation")

    def after_observe(
        self: VenueCore, frame: MarketFrame, *, book_sequence: int | None = None
    ) -> None:
        original(self, frame, book_sequence=book_sequence)
        raise cause

    monkeypatch.setattr(VenueCore, "observe", after_observe)
    with pytest.raises(RunnerExecutionError) as caught:
        runner(job, operands, finance).replay(
            ((event,),), (AddressedCase(event_order_key(event), operands),)
        )
    assert caught.value.cause is cause
    base, stress = caught.value.finance
    assert base.engine.frame == finance.books[0].frame
    assert len(base.boundaries) == 1
    assert base.boundaries[0].error_type == "OSError"
    assert base.boundaries[0].event_ns == finance.books[0].frame.utc_ns
    assert base.boundaries[0].available_ns == event.available_ns
    assert not stress.boundaries
    assert stress.engine.frame is None
