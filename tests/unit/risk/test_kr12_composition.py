"""KR12 native consumer controls; no evaluator/verifier result supplies its oracle."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.risk.engine_support import EngineCase, entry_case
from tests.unit.risk.input_support import make_venue_operating
from tests.unit.risk.test_engine_aggregate import agg_policy
from tests.unit.risk.test_kr12_aggregate import LIMITS, component_pool, with_settlement
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import AggregateContext, evaluate, evaluate_gates
from trader_domain.risk_state import RiskState
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

D=Decimal


def settlement_case(*, price: str='.99864', stale: bool=False, usd: str='200') -> tuple[EngineCase, AggregateContext]:
    case=entry_case()
    inputs=with_settlement(case[1],component_pool(quantity='0',usd=usd),price=price,stale=stale)
    inputs=inputs.model_copy(update={'venue_operating':(*inputs.venue_operating,make_venue_operating(venue_id=VenueId.KRAKEN))})
    policy=replace(case[5],settlement_limits=LIMITS,settlement_total_loss_fraction=D('.4'))
    kraken=RiskState.start(book=inputs.book,scope=RiskScope.of_venue(VenueId.KRAKEN),equity=D(usd),durable=False,now_ns=inputs.now_utc_ns)
    aggregate=RiskState.start(book=inputs.book,scope=RiskScope.aggregate(),equity=D(10_000)+D(usd),durable=False,now_ns=inputs.now_utc_ns)
    scope=AggregateContext(policy=agg_policy(),venues=(VenueId.BINANCE,VenueId.KRAKEN),states=(case[3],kraken,aggregate))
    return (case[0],inputs,case[2],case[3],case[4],policy),scope


@pytest.mark.parametrize('price',['.975','.95','1.025','1.05'])
def test_extreme_only_blocks_the_usd_entry_scope_not_the_usdt_entry(price: str) -> None:
    case,scope=settlement_case(price=price)
    plain=evaluate(*entry_case())
    answer=evaluate(*case,aggregate=scope)
    assert plain.approval is not None
    assert answer.approval is not None,answer.verdict.reason_codes
    assert answer.approval.quantity==plain.approval.quantity
    assert verify_approval(*case,answer,aggregate=scope)
    assert RiskCode.SETTLEMENT_BASIS_EXTREME not in answer.verdict.reason_codes


def test_unknown_quote_still_allows_usdt_when_conservative_headroom_is_positive() -> None:
    case,scope=settlement_case(stale=True)
    answer=evaluate(*case,aggregate=scope)
    assert answer.approval is not None,answer.verdict.reason_codes
    assert verify_approval(*case,answer,aggregate=scope)


@pytest.mark.parametrize('missing',['limits','history','components','basis'])
def test_missing_or_forged_kraken_conversion_facts_never_borrow_parity(missing: str) -> None:
    case,scope=settlement_case()
    inputs,policy=case[1],case[5]
    if missing=='limits':
        policy=replace(policy,settlement_limits=None)
    elif missing=='history':
        inputs=inputs.model_copy(update={'settlement_history':None})
    elif missing=='basis':
        from trader_domain.settlement import BasisState

        inputs=inputs.model_copy(update={'basis':BasisState.EXTREME})
    else:
        inputs=inputs.model_copy(update={'accounts':(inputs.accounts[0],inputs.accounts[1].model_copy(update={'settlement_pool':None}))})
    altered=(case[0],inputs,case[2],case[3],case[4],policy)
    answer=evaluate(*altered,aggregate=scope)
    assert answer.approval is None


def test_independent_verifier_rejects_same_approval_under_wrong_original_basis() -> None:
    case,scope=settlement_case()
    answer=evaluate(*case,aggregate=scope)
    assert answer.approval is not None
    from trader_domain.settlement import BasisState

    inputs=case[1].model_copy(update={'basis':BasisState.EXTREME})
    assert not verify_approval(case[0],inputs,*case[2:],answer,aggregate=scope)


@pytest.mark.parametrize(('usd','blocked'),[('190',True),('192',False)])
def test_actual_entry_gate_uses_worst_case_only_for_stale_headroom(usd: str,blocked: bool) -> None:
    case,scope=settlement_case(stale=True,usd=usd)
    account=case[1].accounts[0]
    pool=account.pools[0].model_copy(update={'wallet_balance':D(292),'margin_balance':D(292)})
    inputs=case[1].model_copy(update={'accounts':(account.model_copy(update={'pools':(pool,)}),case[1].accounts[1])})
    total=next(s for s in scope.states if s.scope.venue is None)
    total=total.model_copy(update={'ledger':total.ledger.model_copy(update={'reference_capital':D(800)})})
    scope=replace(scope,states=tuple(total if s.scope.venue is None else s for s in scope.states))
    gates=evaluate_gates(case[0],inputs,case[2],case[3],case[5],aggregate=scope)
    assert (RiskCode.SETTLEMENT_FX_UNKNOWN in gates.codes) is blocked


@pytest.mark.parametrize('after_usd',['200','50'])
def test_split_flow_keeps_booked_worst_reference_and_trip_nav_purposes(after_usd: str) -> None:
    from fractions import Fraction

    from trader.risk.settlement import SettlementFlow, flow_amounts
    from trader_domain.risk_aggregate import pool_equity_agg
    from trader_domain.risk_state import NavLedger, RiskObservation, RiskPolicy, evaluate_trips

    before=component_pool(quantity='0',usd='100')
    after=component_pool(quantity='0',usd=after_usd)
    inputs=with_settlement(entry_case()[1],after,price='1',last='1',stale=True)
    flow=SettlementFlow(inputs.book,'flow-original-1',before,after)
    amounts=flow_amounts(flow,inputs,LIMITS)
    initial=pool_equity_agg(before,inputs.settlement,D(1),inputs.now_utc_ns//1_000_000,LIMITS)
    final=pool_equity_agg(after,inputs.settlement,D(1),inputs.now_utc_ns//1_000_000,LIMITS)
    assert amounts.unit_flow==D(after_usd)-100
    assert amounts.reference_flow==final-initial
    ledger=NavLedger.model_validate({**NavLedger.start(D(100)).model_dump(),'reference_capital':initial})
    moved=ledger.flow(amounts.unit_flow,reference_delta=amounts.reference_flow)
    assert moved.nav==ledger.nav
    assert moved.drawdown==ledger.drawdown
    assert Fraction(moved.reference_capital)-Fraction(final)==Fraction(ledger.reference_capital)-Fraction(initial)
    assert Fraction(moved.reference_capital)-Fraction(moved.equity)-(Fraction(ledger.reference_capital)-Fraction(ledger.equity))==Fraction(amounts.reference_flow)-Fraction(amounts.unit_flow)
    state=RiskState.start(book=inputs.book,scope=RiskScope.aggregate(),equity=D(100),durable=False,now_ns=inputs.now_utc_ns)
    state=RiskState.model_validate({**state.model_dump(),'ledger':ledger})
    observation=RiskObservation(now_ns=inputs.now_utc_ns,equity=D(after_usd),flow=amounts.unit_flow,reference_flow=amounts.reference_flow,flow_id=flow.flow_id)
    first=evaluate_trips(state,observation,RiskPolicy()).state
    replay=evaluate_trips(first,observation,RiskPolicy()).state
    assert first.ledger==replay.ledger==moved
    assert first.flow_ids==replay.flow_ids==(flow.flow_id,)
    assert 'reference_flow' not in RiskObservation(now_ns=0,equity=D(100)).model_dump_json()


def test_original_same_amount_native_flow_law_and_bytes_stay_unchanged() -> None:
    from fractions import Fraction

    from trader_domain.risk_state import NavLedger

    ledger=NavLedger.start(D(1000)).mark(D(900))
    old=ledger.flow(D(123))
    explicit=ledger.flow(D(123),reference_delta=None)
    assert old.model_dump_json()==explicit.model_dump_json()
    assert old.nav==ledger.nav
    assert Fraction(old.reference_capital)-Fraction(old.equity)==Fraction(ledger.reference_capital)-Fraction(ledger.equity)


def test_fresh_negative_kraken_equity_is_kept_in_the_total_trip_projection() -> None:
    from trader_domain.risk_aggregate import aggregate_valuation

    case,scope=settlement_case()
    inputs=with_settlement(case[1].model_copy(update={'accounts':(case[1].accounts[0],)}),component_pool(quantity='0',usd='100',loss='101'),stale=True,last='1')
    values=aggregate_valuation(inputs,case[5].book_terms,LIMITS,max_state_age_ns=10_000_000_000)
    assert values.trip_equity==D(9999)
    assert not values.estimated_account
    assert values.approval_equity<=D(9999)
