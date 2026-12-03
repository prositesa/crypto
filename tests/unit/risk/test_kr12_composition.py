"""KR12 native consumer controls; no evaluator/verifier result supplies its oracle."""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.engine_support import EngineCase, entry_case, management_case
from tests.unit.risk.fakes import (
    FakeAccountReader,
    FakeOperatingReader,
    FixedClock,
    venue_sources_of,
)
from tests.unit.risk.input_support import (
    make_account,
    make_pool,
    make_position,
    make_venue_operating,
)
from tests.unit.risk.support import make_intent
from tests.unit.risk.test_collector import (
    _book_stage_a,
    _collect,
    _collector,
    _guards,
    _stage_a,
    _terms,
)
from tests.unit.risk.test_engine_aggregate import agg_policy
from tests.unit.risk.test_engine_app import _world
from tests.unit.risk.test_engine_rules import protective
from tests.unit.risk.test_kr12_aggregate import LIMITS, component_pool, with_settlement
from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import MemoryRiskRepository
from trader.risk.settlement import SettlementDriver, SettlementFlow, SettlementNotice, flow_amounts
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_aggregate import aggregate_valuation, pool_equity_agg
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import AggregateContext, evaluate, evaluate_gates
from trader_domain.risk_inputs import SettlementSourceView, VenueActivationFacts, VenueStateName
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_state import (
    KillCommand,
    NavLedger,
    RiskObservation,
    RiskPolicy,
    RiskState,
    TripKind,
    evaluate_trips,
    mark_pre_flow_equity,
)
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import _RawGates, verify_approval
from trader_domain.settlement import BasisState
from trader_domain.venues import VenueId

D = Decimal


@pytest.mark.parametrize("estimated", [False, True])
def test_r8_pre_flow_mark_preserves_working_limits_and_every_non_ledger_field(
    estimated: bool,
) -> None:
    original = RiskState.start(
        book=RiskBook.PAPER,
        scope=RiskScope.aggregate(),
        equity=D(1000),
        durable=False,
        now_ns=0,
    )
    before = original.model_dump()
    marked = mark_pre_flow_equity(original, D(250), estimated=estimated)
    assert original.model_dump() == before
    assert marked.model_dump(exclude={"ledger"}) == original.model_dump(exclude={"ledger"})
    assert marked.ledger.equity == D(250)
    assert marked.ledger.reference_capital == D(1000)
    assert marked.ledger.units.fraction == Fraction(1000)
    assert marked.ledger.nav.fraction == Fraction(1, 4)
    assert marked.ledger.estimated is estimated


def settlement_case(
    *, price: str = ".99864", stale: bool = False, usd: str = "200"
) -> tuple[EngineCase, AggregateContext]:
    case = entry_case()
    inputs = with_settlement(
        case[1], component_pool(quantity="0", usd=usd), price=price, stale=stale
    )
    inputs = inputs.model_copy(
        update={
            "venue_operating": (
                *inputs.venue_operating,
                make_venue_operating(venue_id=VenueId.KRAKEN),
            )
        }
    )
    policy = replace(case[5], settlement_limits=LIMITS, settlement_total_loss_fraction=D(".4"))
    kraken = RiskState.start(
        book=inputs.book,
        scope=RiskScope.of_venue(VenueId.KRAKEN),
        equity=D(usd),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    aggregate = RiskState.start(
        book=inputs.book,
        scope=RiskScope.aggregate(),
        equity=D(10_000) + D(usd),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    scope = AggregateContext(
        policy=agg_policy(),
        venues=(VenueId.BINANCE, VenueId.KRAKEN),
        states=(case[3], kraken, aggregate),
    )
    return (case[0], inputs, case[2], case[3], case[4], policy), scope


@pytest.mark.parametrize("price", [".975", ".95", "1.025", "1.05"])
def test_extreme_only_blocks_the_usd_entry_scope_not_the_usdt_entry(price: str) -> None:
    case, scope = settlement_case(price=price)
    plain = evaluate(*entry_case())
    answer = evaluate(*case, aggregate=scope)
    assert plain.approval is not None
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == plain.approval.quantity
    assert verify_approval(*case, answer, aggregate=scope)
    assert RiskCode.SETTLEMENT_BASIS_EXTREME not in answer.verdict.reason_codes


def test_unknown_quote_still_allows_usdt_when_conservative_headroom_is_positive() -> None:
    case, scope = settlement_case(stale=True)
    answer = evaluate(*case, aggregate=scope)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert verify_approval(*case, answer, aggregate=scope)


@pytest.mark.parametrize("missing", ["limits", "history", "components", "basis"])
def test_missing_or_forged_kraken_conversion_facts_never_borrow_parity(missing: str) -> None:
    case, scope = settlement_case()
    inputs, policy = case[1], case[5]
    if missing == "limits":
        policy = replace(policy, settlement_limits=None)
    elif missing == "history":
        inputs = inputs.model_copy(update={"settlement_history": None})
    elif missing == "basis":
        inputs = inputs.model_copy(update={"basis": BasisState.EXTREME})
    else:
        inputs = inputs.model_copy(
            update={
                "accounts": (
                    inputs.accounts[0],
                    inputs.accounts[1].model_copy(update={"settlement_pool": None}),
                )
            }
        )
    altered = (case[0], inputs, case[2], case[3], case[4], policy)
    answer = evaluate(*altered, aggregate=scope)
    assert answer.approval is None


def test_independent_verifier_rejects_same_approval_under_wrong_original_basis() -> None:
    case, scope = settlement_case()
    answer = evaluate(*case, aggregate=scope)
    assert answer.approval is not None

    inputs = case[1].model_copy(update={"basis": BasisState.EXTREME})
    assert not verify_approval(case[0], inputs, *case[2:], answer, aggregate=scope)


@pytest.mark.parametrize(("usd", "blocked"), [("190", True), ("192", False)])
def test_actual_entry_gate_uses_worst_case_only_for_stale_headroom(usd: str, blocked: bool) -> None:
    case, scope = settlement_case(stale=True, usd=usd)
    account = case[1].accounts[0]
    pool = account.pools[0].model_copy(update={"wallet_balance": D(292), "margin_balance": D(292)})
    inputs = case[1].model_copy(
        update={"accounts": (account.model_copy(update={"pools": (pool,)}), case[1].accounts[1])}
    )
    total = next(s for s in scope.states if s.scope.venue is None)
    total = total.model_copy(
        update={"ledger": total.ledger.model_copy(update={"reference_capital": D(800)})}
    )
    scope = replace(
        scope, states=tuple(total if s.scope.venue is None else s for s in scope.states)
    )
    gates = evaluate_gates(case[0], inputs, case[2], case[3], case[5], aggregate=scope)
    assert (RiskCode.SETTLEMENT_FX_UNKNOWN in gates.codes) is blocked


@pytest.mark.parametrize("after_usd", ["200", "50"])
def test_split_flow_keeps_booked_worst_reference_and_trip_nav_purposes(after_usd: str) -> None:

    before = component_pool(quantity="0", usd="100")
    after = component_pool(quantity="0", usd=after_usd)
    inputs = with_settlement(entry_case()[1], after, price="1", last="1", stale=True)
    flow = SettlementFlow(inputs.book, "flow-original-1", before, after)
    amounts = flow_amounts(flow, inputs, LIMITS)
    initial = pool_equity_agg(
        before, inputs.settlement, D(1), inputs.now_utc_ns // 1_000_000, LIMITS
    )
    final = pool_equity_agg(after, inputs.settlement, D(1), inputs.now_utc_ns // 1_000_000, LIMITS)
    assert amounts.unit_flow == D(after_usd) - 100
    assert amounts.reference_flow == final - initial
    ledger = NavLedger.model_validate(
        {**NavLedger.start(D(100)).model_dump(), "reference_capital": initial}
    )
    moved = ledger.flow(amounts.unit_flow, reference_delta=amounts.reference_flow)
    assert moved.nav == ledger.nav
    assert moved.drawdown == ledger.drawdown
    assert Fraction(moved.reference_capital) - Fraction(final) == Fraction(
        ledger.reference_capital
    ) - Fraction(initial)
    assert Fraction(moved.reference_capital) - Fraction(moved.equity) - (
        Fraction(ledger.reference_capital) - Fraction(ledger.equity)
    ) == Fraction(amounts.reference_flow) - Fraction(amounts.unit_flow)
    state = RiskState.start(
        book=inputs.book,
        scope=RiskScope.aggregate(),
        equity=D(100),
        durable=False,
        now_ns=inputs.now_utc_ns,
    )
    state = RiskState.model_validate({**state.model_dump(), "ledger": ledger})
    observation = RiskObservation(
        now_ns=inputs.now_utc_ns,
        equity=D(after_usd),
        flow=amounts.unit_flow,
        reference_flow=amounts.reference_flow,
        flow_id=flow.flow_id,
    )
    first = evaluate_trips(state, observation, RiskPolicy()).state
    replay = evaluate_trips(first, observation, RiskPolicy()).state
    assert first.ledger == replay.ledger == moved
    assert first.flow_ids == replay.flow_ids == (flow.flow_id,)
    assert "reference_flow" not in RiskObservation(now_ns=0, equity=D(100)).model_dump_json()


def test_original_same_amount_native_flow_law_and_bytes_stay_unchanged() -> None:

    ledger = NavLedger.start(D(1000)).mark(D(900))
    old = ledger.flow(D(123))
    explicit = ledger.flow(D(123), reference_delta=None)
    assert old.model_dump_json() == explicit.model_dump_json()
    assert old.nav == ledger.nav
    assert Fraction(old.reference_capital) - Fraction(old.equity) == Fraction(
        ledger.reference_capital
    ) - Fraction(ledger.equity)


def test_fresh_negative_kraken_equity_is_kept_in_the_total_trip_projection() -> None:

    case, _scope = settlement_case()
    inputs = with_settlement(
        case[1].model_copy(update={"accounts": (case[1].accounts[0],)}),
        component_pool(quantity="0", usd="100", loss="101"),
        stale=True,
        last="1",
    )
    values = aggregate_valuation(
        inputs, case[5].book_terms, LIMITS, max_state_age_ns=10_000_000_000
    )
    assert values.trip_equity == D(9999)
    assert not values.estimated_account
    assert values.approval_equity <= D(9999)


@pytest.mark.parametrize(
    ("price", "code"),
    [
        (".975", RiskCode.SETTLEMENT_BASIS_EXTREME),
        (None, RiskCode.SETTLEMENT_FX_UNKNOWN),
        ("1", None),
    ],
)
def test_actual_kraken_entry_gate_consumes_the_native_basis(
    price: str | None, code: RiskCode | None
) -> None:

    case = entry_case()
    inputs = with_settlement(case[1], component_pool(quantity="0", usd="200"), price=price)
    intent = make_intent(venue=ContractVenue.KRAKEN_PF, symbol="PF_XBTUSD")
    policy = replace(case[5], settlement_limits=LIMITS, settlement_total_loss_fraction=D(".4"))
    gates = evaluate_gates(intent, inputs, case[2], case[3], policy)
    basis_codes = {RiskCode.SETTLEMENT_BASIS_EXTREME, RiskCode.SETTLEMENT_FX_UNKNOWN} & set(
        gates.codes
    )
    assert basis_codes == (set() if code is None else {code})


@pytest.mark.parametrize("price", [".975", None])
def test_extreme_or_unknown_settlement_never_blocks_an_actual_valid_reduction(
    price: str | None,
) -> None:

    case = management_case()
    inputs = with_settlement(case[1], component_pool(), price=price)
    answer = evaluate(protective("REDUCE"), inputs, None, None, None, None)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING


@dataclass
class RecordedMail:
    notices: list[SettlementNotice] = field(default_factory=list)

    def send(self, notice: SettlementNotice) -> None:
        self.notices.append(notice)


@dataclass
class RecordedFx:
    view: SettlementSourceView

    def settlement(self, _book: RiskBook) -> SettlementSourceView:
        return self.view


def native_driver(
    case: EngineCase, scope: AggregateContext
) -> tuple[SettlementDriver, MemoryRiskRepository, RiskCollector, RecordedMail, RecordedFx]:
    """Real collector/repository/driver, offline ports retaining original domain records."""

    repository = _world(case, states=scope.states)[0]
    fx = RecordedFx(
        SettlementSourceView(quote=case[1].settlement, history=case[1].settlement_history)
    )
    sources = {venue: venue_sources_of(case[1], venue, case[5].funding) for venue in scope.venues}
    terms = _terms(case[5], settlement_limits=LIMITS, settlement_total_loss_fraction=D(".4"))
    collector = RiskCollector(
        repository,
        venues=sources,
        operating=FakeOperatingReader(case[1].operating, case[1].global_quality),
        clock=FixedClock((case[1].now_utc_ns,)),
        terms=terms,
        offline_limits=case[2],
        guards=_guards(case),
        stage_a=_stage_a(case),
        book_stage_a=_book_stage_a(case),
        aggregate=scope.policy,
        settlement=fx,
    )
    mail = RecordedMail()
    return (
        SettlementDriver(repository, collector, LIMITS, RiskPolicy(), mail),
        repository,
        collector,
        mail,
        fx,
    )


@pytest.mark.parametrize(("usd", "email"), [("190", True), ("192", False)])
def test_native_cas_uses_p_last_and_only_then_sends_the_fixed_stale_notice(
    usd: str, email: bool
) -> None:

    case, scope = settlement_case(stale=True, usd=usd)
    account = case[1].accounts[0]
    pool = account.pools[0].model_copy(update={"wallet_balance": D(292), "margin_balance": D(292)})
    inputs = case[1].model_copy(
        update={"accounts": (account.model_copy(update={"pools": (pool,)}), case[1].accounts[1])}
    )
    total = next(s for s in scope.states if s.scope.venue is None)
    total = RiskState.model_validate(
        {
            **total.model_dump(),
            "ledger": total.ledger.model_copy(update={"reference_capital": D(800)}),
        }
    )
    scope = replace(
        scope, states=tuple(total if s.scope.venue is None else s for s in scope.states)
    )
    changed = (case[0], inputs, *case[2:])
    driver, repository, _, mail, _ = native_driver(changed, scope)
    before = repository.read(inputs.book)
    publication = asyncio.run(driver.observe(inputs.book))
    after = repository.read(inputs.book)
    assert before is not None
    assert after is not None
    assert after.stamp.revision == before.stamp.revision + 1
    aggregate = next(s for s in after.states if s.scope.venue is None)
    assert aggregate.ledger.equity == D(292) + D(usd)
    assert aggregate.trip(TripKind.TOTAL_LOSS) is None
    assert bool(mail.notices) is email
    assert publication.notices == tuple(mail.notices)
    if email:
        assert mail.notices[0].template == "KR_FX_UNKNOWN_BLOCK"
        assert mail.notices[0].fields["p_last"] == D(".99864")


@pytest.mark.parametrize("price", [".975", "1.025"])
def test_native_extreme_notice_uses_fixed_fields_and_deduplicates_condition(price: str) -> None:

    case, scope = settlement_case(price=price)
    driver, repository, _, mail, _ = native_driver(case, scope)
    first = asyncio.run(driver.observe(case[1].book))
    again = asyncio.run(driver.observe(case[1].book))
    assert first.notices
    assert again.notices == ()
    assert len(mail.notices) == 1
    notice = mail.notices[0]
    assert notice.template == "KR_BASIS_EXTREME"
    assert notice.condition_key == "KRAKEN_BASIS"
    assert set(notice.fields) == {
        "p",
        "p_age_s",
        "usdt_binance",
        "usd_binance",
        "usdt_kraken",
        "usd_kraken",
    }
    assert notice.fields["p"] == D(price)
    assert repository.read(case[1].book) is not None


def test_native_flow_publication_keeps_reference_and_units_exactly_once() -> None:

    case, scope = settlement_case(stale=True, price="1", usd="200")
    before_pool = component_pool(quantity="0", usd="100")
    after_pool = case[1].accounts[1].settlement_pool
    assert after_pool is not None
    flow = SettlementFlow(case[1].book, "original-deposit-1", before_pool, after_pool)
    amounts = flow_amounts(flow, case[1], LIMITS)
    initial = pool_equity_agg(
        before_pool, case[1].settlement, D(1), case[1].now_utc_ns // 1_000_000, LIMITS
    )
    total = next(s for s in scope.states if s.scope.venue is None)
    total = RiskState.model_validate(
        {
            **total.model_dump(),
            "ledger": NavLedger.start(D(10_100)).model_copy(
                update={"reference_capital": D(10_000) + initial}
            ),
        }
    )
    kraken = next(s for s in scope.states if s.scope.venue is VenueId.KRAKEN)
    kraken = RiskState.model_validate({**kraken.model_dump(), "ledger": NavLedger.start(D(100))})
    scope = replace(
        scope,
        states=tuple(
            total if s.scope.venue is None else kraken if s.scope.venue is VenueId.KRAKEN else s
            for s in scope.states
        ),
    )
    driver, _repository, _, _, _ = native_driver(case, scope)
    first = asyncio.run(driver.observe(case[1].book, flow=flow))
    replay = asyncio.run(driver.observe(case[1].book, flow=flow))
    a = next(s for s in first.committed.states_after if s.scope.venue is None)
    b = next(s for s in replay.committed.states_after if s.scope.venue is None)
    assert a.ledger == b.ledger
    assert a.ledger.nav == total.ledger.nav
    assert a.ledger.reference_capital == total.ledger.reference_capital + amounts.reference_flow
    assert a.flow_ids == b.flow_ids == (flow.flow_id,)


def test_signed_negative_equity_counts_in_the_aggregate_but_stops_only_its_own_venue() -> None:
    """TOTAL-LOSS-PER-VENUE-HWM-20261127 and RISK-CALCULATIONS-PER-VENUE-20261130: every
    exchange has its own total-loss stop, which closes nothing, and combined figures are no stop
    authority. The Kraken account's signed margin equity (100 - 101 = -1 USD) still counts in
    the aggregate (600 - 1 = 599 USD, not 600), but only the Kraken venue, which lost its whole
    100 USD start, trips TOTAL_LOSS; the aggregate at 599 of 1,000 USD never stops or flattens."""

    case, scope = settlement_case(stale=True, price="1", usd="100")
    account = case[1].accounts[0]
    pool = account.pools[0].model_copy(update={"wallet_balance": D(600), "margin_balance": D(600)})
    bare = case[1].model_copy(update={"accounts": (account.model_copy(update={"pools": (pool,)}),)})
    inputs = with_settlement(
        bare, component_pool(quantity="0", usd="100", loss="101"), stale=True, price="1", last="1"
    )
    total = next(s for s in scope.states if s.scope.venue is None)
    total = RiskState.model_validate({**total.model_dump(), "ledger": NavLedger.start(D(1000))})
    scope = replace(
        scope, states=tuple(total if s.scope.venue is None else s for s in scope.states)
    )
    kraken_scope = RiskScope.of_venue(VenueId.KRAKEN)
    started = next(s for s in scope.states if s.scope == kraken_scope)
    assert started.ledger.equity == D(100)
    driver, repository, _, _, _ = native_driver((case[0], inputs, *case[2:]), scope)
    published = asyncio.run(driver.observe(inputs.book))
    after = published.committed.states_after
    aggregate = next(s for s in after if s.scope.venue is None)
    assert aggregate.ledger.equity == D(599)
    assert aggregate.trip(TripKind.TOTAL_LOSS) is None
    # The venue stop: the Kraken venue measures its own loss (the observation floors -1 at 0).
    kraken = next(s for s in after if s.scope == kraken_scope)
    assert kraken.ledger.equity == D(0)
    stop = kraken.trip(TripKind.TOTAL_LOSS)
    assert stop is not None
    assert stop.scope == kraken_scope
    commands = [command for transition in published.transitions for command in transition.commands]
    assert any(
        command.kind is KillCommand.CANCEL_ENTRIES
        and command.scope == kraken_scope
        and command.trip_id == stop.trip_id
        for command in commands
    )
    assert not any(command.kind is KillCommand.FLATTEN for command in commands)
    assert repository.read(inputs.book) is not None


@pytest.mark.parametrize("kind", ["AI_FAULT", "EXCHANGE_FAULT", "DATA_OUTAGE"])
def test_settlement_only_observation_does_not_clear_an_unrelated_held_fault(kind: str) -> None:

    case, scope = settlement_case()
    account = (
        case[1]
        .accounts[0]
        .model_copy(update={"positions": (make_position(),), "reconciled": False})
    )
    inputs = case[1].model_copy(update={"accounts": (account, case[1].accounts[1])})
    old = RiskState.start(
        book=inputs.book,
        scope=RiskScope.aggregate(),
        equity=D(10_200),
        durable=False,
        now_ns=inputs.now_utc_ns - 901_000_000_000,
    )
    fault = TripKind(kind)
    transition = evaluate_trips(
        old,
        RiskObservation(
            now_ns=old.last_observed_ns,
            equity=D(10_200),
            active_conditions=(fault,),
            positions_open=True,
            data_bad=fault is TripKind.DATA_OUTAGE,
        ),
        RiskPolicy(),
    )
    scope = replace(
        scope, states=tuple(transition.state if s.scope.venue is None else s for s in scope.states)
    )
    driver, _, _, _, _ = native_driver((case[0], inputs, *case[2:]), scope)
    publication = asyncio.run(driver.observe(inputs.book))
    aggregate = next(s for s in publication.committed.states_after if s.scope.venue is None)
    trip = aggregate.trip(fault)
    assert trip is not None
    assert trip.condition_holds
    assert trip.clean_since_ns is None


def test_globally_configured_fx_reader_preserves_no_kraken_packet_bytes() -> None:

    case = entry_case()
    aggregate = RiskState.start(
        book=case[1].book,
        scope=RiskScope.aggregate(),
        equity=D(10_000),
        durable=False,
        now_ns=case[1].now_utc_ns,
    )
    scope = AggregateContext(
        policy=agg_policy(), venues=(VenueId.BINANCE,), states=(case[3], aggregate)
    )
    driver, repository, configured, mail, fx = native_driver(case, scope)
    supplied = settlement_case(price=".975")[0][1]
    fx.view = SettlementSourceView(quote=supplied.settlement, history=supplied.settlement_history)
    original = _collect(repository, _collector(repository, case), case[0])
    observed = _collect(repository, configured, case[0])
    assert observed.inputs.model_dump_json() == original.inputs.model_dump_json()
    assert observed.policy is not None
    assert original.policy is not None
    assert observed.policy.policy_hash == original.policy.policy_hash
    assert observed == original

    publication = asyncio.run(driver.observe(case[1].book))
    assert publication.notices
    assert len(mail.notices) == 1
    assert set(mail.notices[0].fields) == {"p", "p_age_s", "usdt_binance", "usd_binance"}


@pytest.mark.parametrize("activation", ["missing", "unknown", "stale"])
def test_independent_stale_threshold_excludes_unknown_other_venue_equity(activation: str) -> None:

    case, scope = settlement_case(stale=True, usd="190")
    account = case[1].accounts[0]
    pool = account.pools[0].model_copy(update={"wallet_balance": D(292), "margin_balance": D(292)})
    other = make_account(
        venue_id=VenueId.BYBIT,
        pools=(
            make_pool(
                venue=ContractVenue.BYBIT_LINEAR, wallet_balance=D(100), margin_balance=D(100)
            ),
        ),
    )
    active = tuple(
        VenueActivationFacts(
            venue_id=venue, state=VenueStateName.ACTIVE, as_of_utc_ns=case[1].now_utc_ns
        )
        for venue in (VenueId.BINANCE, VenueId.KRAKEN)
    )
    if activation != "missing":
        active += (
            VenueActivationFacts(
                venue_id=VenueId.BYBIT,
                state=VenueStateName.UNKNOWN if activation == "unknown" else VenueStateName.ACTIVE,
                as_of_utc_ns=case[1].now_utc_ns if activation == "unknown" else 0,
            ),
        )
    inputs = case[1].model_copy(
        update={
            "book": RiskBook.LIVE,
            "accounts": (account.model_copy(update={"pools": (pool,)}), case[1].accounts[1], other),
            "venue_activations": active,
        }
    )
    total = next(s for s in scope.states if s.scope.venue is None)
    total = RiskState.model_validate(
        {
            **total.model_dump(),
            "ledger": total.ledger.model_copy(update={"reference_capital": D(800)}),
        }
    )
    scope = replace(
        scope, states=tuple(total if s.scope.venue is None else s for s in scope.states)
    )
    with pytest.raises(ValueError, match="independent approval constraint"):
        _RawGates(case[0], inputs, case[2], case[5], scope)._settlement()


@pytest.mark.parametrize("ownership", ["both", "configured_only", "stored_only"])
def test_missing_other_connected_account_is_estimated_and_never_proves_total_loss(
    ownership: str,
) -> None:
    case, scope = settlement_case(price="1", usd="200")
    if ownership == "configured_only":
        scope = replace(
            scope, states=tuple(s for s in scope.states if s.scope.venue is not VenueId.BINANCE)
        )
    elif ownership == "stored_only":
        scope = replace(scope, venues=(VenueId.KRAKEN,))
    driver, repository, collector, mail, _ = native_driver(case, scope)
    if VenueId.BINANCE in collector._venues:
        reader = collector._venues[VenueId.BINANCE].account
        assert isinstance(reader, FakeAccountReader)
        reader.accounts = {}
    publication = asyncio.run(driver.observe(case[1].book))
    aggregate = next(s for s in publication.committed.states_after if s.scope.venue is None)
    assert aggregate.ledger.estimated is True
    assert aggregate.trip(TripKind.TOTAL_LOSS) is None
    assert not any(
        command.kind is KillCommand.FLATTEN
        for transition in publication.transitions
        for command in transition.commands
    )
    assert not mail.notices
    assert repository.read(case[1].book) is not None


@pytest.mark.parametrize("fault", ["raises", "malformed"])
def test_no_kraken_collection_never_calls_an_irrelevant_unavailable_fx_port(
    fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = entry_case()
    aggregate = RiskState.start(
        book=case[1].book,
        scope=RiskScope.aggregate(),
        equity=D(10_000),
        durable=False,
        now_ns=case[1].now_utc_ns,
    )
    scope = AggregateContext(
        policy=agg_policy(), venues=(VenueId.BINANCE,), states=(case[3], aggregate)
    )
    _, repository, configured, _, fx = native_driver(case, scope)
    calls: list[RiskBook] = []

    def unavailable(book: RiskBook) -> object:
        calls.append(book)
        if fault == "raises":
            raise RuntimeError("offline FX port unavailable")
        return object()

    monkeypatch.setattr(fx, "settlement", unavailable)
    original = _collect(repository, _collector(repository, case), case[0])
    observed = _collect(repository, configured, case[0])
    assert calls == []
    assert observed == original
    assert observed.inputs.model_dump_json() == original.inputs.model_dump_json()


def test_usdt_wallet_flow_books_collateral_usd_and_aggregate_units_not_face_quantity() -> None:
    case, scope = settlement_case()
    bare = case[1].model_copy(update={"accounts": (case[1].accounts[0],)})
    inputs = with_settlement(bare, component_pool(quantity="400"))
    before_pool = component_pool(quantity="200")
    after_pool = inputs.accounts[1].settlement_pool
    assert after_pool is not None
    flow = SettlementFlow(inputs.book, "recorded-usdt-deposit", before_pool, after_pool)
    amounts = flow_amounts(flow, inputs, LIMITS)
    assert amounts.venue_usd == D("198.72936")
    assert amounts.reference_flow == amounts.unit_flow == D(199)
    assert amounts.venue_usd != D(200)
    total = next(s for s in scope.states if s.scope.venue is None)
    kraken = next(s for s in scope.states if s.scope.venue is VenueId.KRAKEN)
    total = RiskState.model_validate({**total.model_dump(), "ledger": NavLedger.start(D(10_199))})
    kraken = RiskState.model_validate(
        {**kraken.model_dump(), "ledger": NavLedger.start(D("198.72936"))}
    )
    scope = replace(
        scope,
        states=tuple(
            total if s.scope.venue is None else kraken if s.scope.venue is VenueId.KRAKEN else s
            for s in scope.states
        ),
    )
    driver, _, _, _, _ = native_driver((case[0], inputs, *case[2:]), scope)
    publication = asyncio.run(driver.observe(inputs.book, flow=flow))
    aggregate_after = next(s for s in publication.committed.states_after if s.scope.venue is None)
    kraken_after = next(
        s for s in publication.committed.states_after if s.scope.venue is VenueId.KRAKEN
    )
    assert aggregate_after.ledger.reference_capital == D(10_398)
    assert aggregate_after.ledger.nav.fraction == 1
    assert kraken_after.ledger.reference_capital == D("397.45872")
    assert kraken_after.ledger.nav.fraction == 1


@pytest.mark.parametrize("price", [".95", "1.05"])
def test_quote_move_never_revalues_previously_booked_reference_capital(price: str) -> None:
    case, scope = settlement_case(price=price)
    original = next(s for s in scope.states if s.scope.venue is None)
    driver, _, _, _, _ = native_driver(case, scope)
    publication = asyncio.run(driver.observe(case[1].book))
    aggregate = next(s for s in publication.committed.states_after if s.scope.venue is None)
    assert aggregate.ledger.reference_capital == original.ledger.reference_capital == D(10_200)
    assert aggregate.flow_ids == original.flow_ids == ()


@pytest.mark.parametrize("price", [".95", "1.05"])
def test_usd_flow_uses_equity_conversion_without_borrowing_the_inverse_upside(price: str) -> None:
    case, _ = settlement_case(price=price, usd="200")
    before = component_pool(quantity="0", usd="100")
    after = case[1].accounts[1].settlement_pool
    assert after is not None
    amounts = flow_amounts(
        SettlementFlow(case[1].book, "usd-equity-flow", before, after), case[1], LIMITS
    )
    factor = min(Fraction(1), 1 / Fraction(price))
    expected_after = (Fraction(200) * factor * 100_000_000).__floor__()
    expected_before = (Fraction(100) * factor * 100_000_000).__floor__()
    expected = Fraction(expected_after - expected_before, 100_000_000)
    assert Fraction(amounts.reference_flow) == expected
    assert amounts.venue_usd == D(100)
    assert Fraction(amounts.unit_flow) == expected


def test_empty_kraken_account_without_usd_exposure_keeps_the_native_other_venue_entry() -> None:
    case, scope = settlement_case()
    empty = case[1].accounts[1].model_copy(update={"pools": (), "settlement_pool": None})
    inputs = type(case[1]).model_validate(
        {
            **case[1].model_dump(),
            "accounts": (case[1].accounts[0], empty),
            "settlement": None,
            "settlement_history": None,
            "basis": None,
        }
    )
    policy = replace(case[5], settlement_limits=None, settlement_total_loss_fraction=None)
    control = evaluate(*entry_case())
    answer = evaluate(case[0], inputs, case[2], case[3], case[4], policy, aggregate=scope)
    assert control.approval is not None
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == control.approval.quantity
    assert verify_approval(
        case[0], inputs, case[2], case[3], case[4], policy, answer, aggregate=scope
    )
