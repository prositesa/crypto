"""Real FM2-to-P13 accounting, with modeled fills applied only at their replay instant.

Synthetic registered identities remain explicit fixture data. These controls do not
establish full protection, mark-only liquidation or whole-phase acceptance.
"""

from dataclasses import replace
from decimal import Decimal
from typing import Literal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_backtest_runner import window
from tests.unit.lab.test_reference_finance import finance_case, next_case, runner
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.fill_model import marketable_arrival_ns
from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import DataTier
from trader_domain.latency_model import Profile
from trader_domain.replay_events import AggTradePrint, event_order_key
from trader_domain.venue_profile import ExternalMatchPolicy
from trader_lab.finance import (
    ReferenceFinanceInput,
    ReferenceMatchIdentity,
)
from trader_lab.job import recorded_wire
from trader_lab.runner import AddressedCase, FillWindow, KernelOperands, RunnerExecutionError

D = Decimal


def matched_case(
    tier: DataTier,
) -> tuple[
    JobSpec, AggTradePrint, KernelOperands, ReferenceFinanceInput, tuple[AggTradePrint, ...]
]:
    job, event, operands, finance = finance_case()
    job = job.model_copy(update={"context": job.context.model_copy(update={"data_tier": tier})})
    future = window(operands, event.price)
    future = replace(
        future,
        policy=replace(
            future.policy,
            base=future.policy.base.model_copy(
                update={"model_version": job.context.models.latency_model_version}
            ),
            stress=future.policy.stress.model_copy(
                update={"model_version": job.context.models.latency_model_version}
            ),
        ),
        match_identity=ReferenceMatchIdentity(
            "synthetic-original-pair", ("synthetic-original-base",), ("synthetic-original-stress",)
        ),
    )
    if tier is DataTier.T1:
        opened = event.exchange_ns // (60 * NS_PER_S) * 60 * NS_PER_S
        future = replace(
            future,
            impact_bps=D("0.1"),
            trades=(
                future.trades[0].model_copy(
                    update={
                        "open_time_ms": opened // NS_PER_MS,
                        "close_time_ms": (opened + 60 * NS_PER_S) // NS_PER_MS - 1,
                    }
                ),
            ),
        )
        prints = tuple(
            event.model_copy(
                update={
                    "seq": event.seq + 2 * index + 1,
                    "exchange_ns": event.exchange_ns + delay,
                    "available_ns": event.available_ns + delay,
                    "trade_id": f"synthetic-original-match-{index}",
                }
            )
            for index, delay in enumerate((NS_PER_S // 2, NS_PER_S + NS_PER_S // 2))
        )
        future = replace(future, prints=prints)
    else:
        match_ns = future.trades[0].open_time_ms * NS_PER_MS
        prints = (
            event.model_copy(
                update={
                    "seq": event.seq + 1,
                    "exchange_ns": match_ns,
                    "available_ns": match_ns,
                    "trade_id": "synthetic-original-t0-replay-boundary",
                }
            ),
        )
    selected_tier: Literal["T0", "T1"] = "T0" if tier is DataTier.T0 else "T1"
    profiles = tuple(
        original.model_copy(
            update={
                "maker_queue": None,
                "external_match": ExternalMatchPolicy(tier=selected_tier, profile=selected.value),
            }
        )
        for original, selected in ((finance.base, Profile.BASE), (finance.stress, Profile.STRESS))
    )
    finance = replace(finance, base=profiles[0], stress=profiles[1], books=())
    return job, event, replace(operands, fill=future), finance, prints


@pytest.mark.parametrize("tier", [DataTier.T0, DataTier.T1])
def test_actual_fm2_prices_fees_and_original_arrival_are_booked_only_when_replay_reaches_them(
    tier: DataTier,
) -> None:
    job, event, operands, finance, prints = matched_case(tier)
    bounded = runner(job, operands, finance)
    result = bounded.replay(((event, *prints),), (AddressedCase(event_order_key(event), operands),))
    assert len(result.cases) == 2
    for selected, case, final in zip(
        (Profile.BASE, Profile.STRESS), result.cases, result.financial, strict=True
    ):
        assert case.financial is not None
        assert not case.financial.engine.fills
        assert case.financial.engine.wallet == finance.seed.starting_equity_usd
        assert len(case.financial.pending_matches) == 1
        assert case.entry_match is not None
        expected = case.entry_match.outcome(selected).fills[0]
        assert operands.fill is not None
        budget = operands.fill.policy.budget(selected)
        audit = final.engine.matched_fill_audits[0]
        actual = final.engine.fills[0]
        assert actual.price == expected.price
        assert actual.quantity == expected.quantity
        assert actual.utc_ns == expected.match_ns
        assert actual.commission > 0
        assert final.engine.wallet < finance.seed.starting_equity_usd
        assert audit.matched.arrival_ns == marketable_arrival_ns(event.available_ns, budget)
        assert audit.matched.match_ns == expected.match_ns
        assert audit.matched.source_event_ref == expected.source_event_ref
        assert audit.matched.cost_model_version == job.context.models.cost_model_version
        assert audit.matched.latency_source == budget.source
        assert audit.matched.paired_result_ref == "synthetic-original-pair"
        assert not final.pending_matches
        assert final.engine.frame is None
        assert final.engine.book_sequence is None
    assert recorded_wire(TypeAdapter(type(result)), result)


def test_original_modeled_future_fill_does_not_change_the_next_real_pending_risk_projection() -> (
    None
):
    job, event, operands, finance, prints = matched_case(DataTier.T1)
    following, later = next_case(event, operands)
    following = following.model_copy(update={"seq": event.seq + 2})
    # BASE matched at 0.5 s; STRESS is still a real dispatched request at 1 s.
    later = replace(later, fill=None)
    result = runner(job, operands, finance).replay(
        ((event, prints[0], following, prints[1]),),
        (
            AddressedCase(event_order_key(event), operands),
            AddressedCase(event_order_key(following), later),
        ),
    )
    base, stress = result.cases[2:]
    assert base.financial is not None
    assert stress.financial is not None
    assert base.financial.decision_account is not None
    assert stress.financial.decision_account is not None
    assert base.financial.decision_account.positions
    assert not stress.financial.decision_account.positions
    assert stress.financial.decision_account.working_entries
    assert (
        stress.financial.decision_account.pools[0].wallet_balance
        == finance.seed.starting_equity_usd
    )
    assert (
        base.financial.decision_account.pools[0].wallet_balance < finance.seed.starting_equity_usd
    )
    assert base.answer.verdict.inputs_hash != stress.answer.verdict.inputs_hash


def test_unreached_original_match_and_missing_recorded_identity_remain_visible_errors() -> None:
    job, event, operands, finance, _ = matched_case(DataTier.T0)
    with pytest.raises(RunnerExecutionError, match="has not reached replay time") as caught:
        runner(job, operands, finance).replay(
            ((event,),), (AddressedCase(event_order_key(event), operands),)
        )
    assert len(caught.value.completed) == 2
    assert all(row.pending_matches and not row.engine.fills for row in caught.value.finance)
    assert operands.fill is not None
    operands = replace(operands, fill=replace(operands.fill, match_identity=None))
    with pytest.raises(RunnerExecutionError, match="original per-profile match identities"):
        runner(job, operands, finance).replay(
            ((event,),), (AddressedCase(event_order_key(event), operands),)
        )


def test_arrival_public_wrapper_keeps_native_validation_and_timestamp_overflow() -> None:
    _, _, operands, _, _ = matched_case(DataTier.T0)
    assert isinstance(operands.fill, FillWindow)
    budget = operands.fill.policy.base
    assert marketable_arrival_ns(1, budget) == 1 + budget.decision_ns + budget.order_ns
    with pytest.raises(ValueError, match="decision time"):
        marketable_arrival_ns(decision_ns=True, budget=budget)
    with pytest.raises(ValueError, match="timestamp range"):
        marketable_arrival_ns((1 << 63) - 1, budget)
