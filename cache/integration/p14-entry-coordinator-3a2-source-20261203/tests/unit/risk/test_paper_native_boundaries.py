"""Original native PAPER boundary sources, without SQL or runtime authority.

Every event is produced by the original VenueCore and financial derivation.
The literal fractions check preservation of the existing exact source graph;
these fixtures are neither audited Store captures nor RESTORED Risk issuers.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from fractions import Fraction
from hashlib import sha256

import pytest

from tests.unit.risk.test_paper_native_inputs import native_source, paper_native_case
from tests.unit.sim import frame, profile
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.paper_cash import PaperCashAmount, PaperCashScalarUnavailableError
from trader_domain.paper_financial import (
    PaperCashFlow,
    PaperFinancialCut,
    PaperFinancialInputs,
    PaperFinancialPolicy,
    PaperFundingForecast,
    PaperInstrumentGenesis,
    PaperIntentFinancial,
    PaperPoolGenesis,
    PaperPoolPrice,
    decode_financial,
    derive_financial,
    encode_financial,
    native_paper_projection,
)
from trader_domain.paper_ports import (
    Operation,
    PaperBudget,
    PaperEngineRecord,
    PaperIntentContext,
    PaperState,
    PaperTransition,
    encode_state,
    native_facts,
)
from trader_domain.risk_book import BookError, ExposureKind, RiskScope, _matched, book_exposures
from trader_domain.risk_ceilings import (
    PaperNativeGuardFacts,
    native_guard_from_record,
    native_guard_record,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import (
    NativePaperSource,
    NativeWorkingEntry,
    PaperAccountState,
    PaperWorkingEntry,
    ReservationView,
    RiskInputs,
    working_price,
)
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.risk_records import GENESIS_HASH, canonical_json
from trader_domain.risk_replay import (
    DecisionContextV3,
    capture_decision_context,
    decode_decision_context,
)
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venue_core import CoreOrder, VenueCore
from trader_domain.venue_models import (
    OrderRequest,
    RespType,
    StpMode,
    VenueCapabilities,
    VenueScope,
)
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
RELEASE = "e" * 64  # An explicit public fixture reference, never a measured release.


def _paper_profile(*, inverse: bool, latency_ns: int = 0) -> VenueProfile:
    original = profile(inverse=inverse, latency_ns=latency_ns)
    scope = VenueScope(book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=original.key.segment)
    caps = VenueCapabilities.model_validate(
        {**dict(original.capabilities), "scope": scope}, strict=True
    )
    return VenueProfile.model_validate({**dict(original), "capabilities": caps}, strict=True)


def _second_profile(original: VenueProfile) -> VenueProfile:
    """The existing public pooled witness's second explicit inverse instrument."""
    bracket = type(original.brackets).model_validate(
        {**dict(original.brackets), "symbol": "ETHUSDT"}, strict=True
    )
    return VenueProfile.model_validate(
        {
            **dict(original),
            "key": InstrumentKey(original.key.segment, "ETHUSDT"),
            "profile_id": "PUBLIC-E15-SECOND-INSTRUMENT",
            "brackets": bracket,
        },
        strict=True,
    )


def _paper_order(
    p: VenueProfile,
    *,
    serial: int = 1,
    price: str | None = None,
    tif: TimeInForce | None = None,
) -> OrderRequest:
    """The shared synthetic request shape under the PAPER profile's own book.

    The dispatch key is the shared public synthetic one. The client id comes from
    the original producer with the PAPER book letter, so OrderRequest's same-book
    rule holds; the SIMULATION helper's id is never reused under a PAPER scope.
    """
    dispatch = DispatchKey("ti_" + "0" * 25 + str(serial), DispatchPurpose.PRIMARY, 0, 0)
    return OrderRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=client_id(dispatch, ClientIdRole.ENT, BookLetter.PAPER, p.key.segment, 0),
        side=Side.BUY,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        order_type=OrderKind.MARKET if price is None else OrderKind.LIMIT,
        quantity=D(1),
        price=None if price is None else D(price),
        tif=tif,
        good_till_date_ms=None,
        reduce_only=False,
    )


def _record(core: VenueCore, now: int) -> PaperEngineRecord:
    original = core.export_state()
    return PaperEngineRecord(
        profile=original.profile,
        wallet=original.wallet,
        collateral=original.collateral,
        leverage=original.leverage,
        quantity=original.quantity,
        entry_price=original.entry_price,
        frame=original.frame,
        orders=original.orders,
        algos=original.algos,
        fills=original.fills,
        income=original.income,
        budget=tuple(
            PaperBudget(side="BUY" if side is Side.BUY else "SELL", price=price, quantity=quantity)
            for side, price, quantity in original.budget
        ),
        funding_ids=original.funding_ids,
        serial=original.serial,
        last_time_ns=original.last_time_ns,
        captured_utc_ns=now,
        book_update_id=None,
        mark_event_ms=None,
        contract_event_ms=None,
    )


@dataclass
class _Scenario:
    policy: PaperFinancialPolicy
    cores: tuple[VenueCore, ...]
    clock: ManualClock
    cut: PaperFinancialCut | None = None
    contexts: tuple[PaperIntentContext, ...] = ()
    intents: tuple[PaperIntentFinancial, ...] = ()
    flows: tuple[PaperCashFlow, ...] = ()

    def capture(self, operation: Operation) -> NativePaperSource:
        now = self.clock.now_utc_ns()
        revision = 0 if self.cut is None else self.cut.revision
        state = PaperState(
            format_version=1,
            fill_model_version=1,
            calibration="UNCALIBRATED",
            scope=self.cores[0].profile.capabilities.scope,
            engines=tuple(_record(core, now) for core in self.cores),
            contexts=self.contexts,
            wire_counter=revision,
        )
        orders, fills = native_facts(state)
        transition = PaperTransition(
            format_version=1,
            scope=state.scope,
            operation_id="PUBLIC-NATIVE-BOUNDARY-" + str(revision),
            operation=operation,
            input_digest=sha256(encode_state(state)).hexdigest(),
            expected_revision=revision,
            utc_ns=now,
            state=state,
            orders=orders,
            fills=fills,
            events=(),
            wire_fault="NONE",
            reply_kind="NONE",
            reply_json="null",
        )
        inputs = PaperFinancialInputs(
            utc_ns=now,
            source="PUBLIC-NATIVE-BOUNDARY-DOMAIN-EVENTS",
            prices=tuple(
                PaperPoolPrice(
                    venue=pool.venue,
                    pool_id=pool.pool_id,
                    usd_price=pool.usd_price,
                    utc_ns=now,
                    source="PUBLIC-ORIGINAL-POOL-INDEX",
                )
                for pool in self.policy.pools
            ),
            funding=tuple(
                PaperFundingForecast(
                    key=entry.profile.key,
                    predicted_rate=D(0),
                    last_rate=D(0),
                    utc_ns=now,
                    source="PUBLIC-EXPLICIT-ZERO-FORECAST",
                )
                for entry in self.policy.instruments
            ),
            intents=self.intents,
            reservation_ledger=ReservationLedger(RiskBook.PAPER),
            flows=self.flows,
            day_openings=(),
            registered_authorities={},
        )
        self.cut = derive_financial(self.policy, self.cut, transition, inputs)
        return NativePaperSource(
            version=1,
            cut_json=encode_financial(self.cut).decode("utf-8"),
            policy_json=encode_financial(self.policy).decode("utf-8"),
        )

    def submit(self, index: int, payload: OrderRequest, stop: Decimal) -> CoreOrder:
        self.contexts += (
            PaperIntentContext(
                dispatch_key=payload.dispatch_key,
                origin="MANUAL",
                limit_set_hash=None,
                verdict_id=None,
                reservation_id=None,
                strategy_version_id=None,
                decision_id=None,
            ),
        )
        self.intents += (
            PaperIntentFinancial(
                dispatch_key=payload.dispatch_key, is_fast=False, declared_stop=stop
            ),
        )
        result = self.cores[index].accept(payload)
        self.capture("SUBMIT_ORDER")
        return result


def _scenario(
    *,
    wallet: str,
    collateral: str,
    inverse: bool = False,
    pooled: bool = False,
    latency_ns: int = 0,
) -> _Scenario:
    original = native_source()
    template = PaperFinancialPolicy.model_validate_json(original.policy_json, strict=True)
    now = decode_financial(original.cut_json.encode("utf-8")).inputs.utc_ns
    first = _paper_profile(inverse=inverse, latency_ns=latency_ns)
    profiles = (first, _second_profile(first)) if pooled else (first,)
    financial = PaperFinancialPolicy(
        version=1,
        policy_id="PUBLIC-NATIVE-BOUNDARY-ORIGINAL-CORPUS",
        pools=(
            PaperPoolGenesis(
                venue=VenueId.BINANCE,
                segment=first.key.segment,
                asset=first.margin_asset,
                seed_id="PUBLIC-E15-SINGLE-POOL-SEED",
                wallet=D(wallet),
                usd_price=D(20000) if inverse else D(1),
            ),
        ),
        instruments=tuple(
            PaperInstrumentGenesis(
                profile=item,
                initial_wallet=D(wallet),
                isolated_collateral=D(collateral),
                leverage=10,
            )
            for item in profiles
        ),
        ceilings=template.ceilings,
        steps=template.steps,
    )
    clock = ManualClock(now)
    result = _Scenario(
        financial,
        tuple(
            VenueCore(item, clock, wallet=D(wallet), isolated_collateral=D(collateral), leverage=10)
            for item in profiles
        ),
        clock,
    )
    result.capture("GENESIS")
    return result


def _roundtrip(
    source: NativePaperSource, *, target_key: InstrumentKey | None = None
) -> DecisionContextV3:
    projection = native_paper_projection(source)
    case = paper_native_case(source, target_key=target_key)
    intent, inputs, _, _, _, policy = case
    assert inputs.native_paper == source
    assert inputs.accounts == projection.accounts
    assert (
        RiskInputs.model_validate_json(
            canonical_json(inputs.model_dump(exclude_computed_fields=True, warnings="error")),
            strict=True,
        )
        == inputs
    )
    assert inputs.canonical_snapshot() == inputs
    for account in inputs.accounts:
        assert type(account) is PaperAccountState
        assert account.native_version == 1
        assert account.source_sha256 == source.sha256
        assert account.as_of_utc_ns == projection.cut.inputs.utc_ns
        assert account.durable is True
        assert account.reconciled is True
        assert account.modes.one_way is True
        assert account.modes.single_asset_ok is True
        assert account.modes.trading_locked is False
        for pool in account.pools:
            for amount in (pool.wallet_balance, pool.margin_balance, pool.available_balance):
                assert type(amount) is PaperCashAmount
                assert amount.root_sha256 == projection.cut.transition_sha256
                assert amount.utc_ns == projection.cut.inputs.utc_ns
                assert amount.unit == pool.asset
    assert type(policy.guard) is PaperNativeGuardFacts
    guard_record = native_guard_record(policy.guard)
    assert native_guard_record(native_guard_from_record(guard_record)) == guard_record
    answer = evaluate(*case)
    context = capture_decision_context(
        *case,
        original_ceiling=policy.ceiling,
        original_guard=policy.guard,
        expected_answer=answer,
        release_sha256=RELEASE,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=inputs.now_utc_ns,
    )
    assert type(context) is DecisionContextV3
    record = context.cited_record()
    data = context.to_bytes()
    restored = decode_decision_context(data, expected_context_hash=context.context_hash)
    assert type(restored) is DecisionContextV3
    assert restored.to_bytes() == data
    assert restored.payload.native_paper == source
    assert restored.payload.decision.inputs == inputs
    restored_guard = restored.evaluation_policy().guard
    assert type(restored_guard) is PaperNativeGuardFacts
    assert native_guard_record(restored_guard) == guard_record
    replayed = restored.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256=RELEASE,
        expected_record_bytes=record.to_json().encode("ascii"),
    )
    assert replayed.answer == answer
    assert replayed.record == record
    assert record.intent_id == intent.intent_id
    assert record.facts_seq == projection.cut.revision
    return restored


def test_priced_inverse_pending_preserves_exact403_available_cash_and_working_identity() -> None:
    scenario = _scenario(wallet="1", collateral="0.01", inverse=True)
    core = scenario.cores[0]
    core.observe(
        frame(
            now=scenario.clock.now_utc_ns(),
            mark="20000",
            contract="20000",
            bids=(("19999", "100"),),
            asks=(("20000", "100"),),
        )
    )
    payload = _paper_order(core.profile, price="19000", tif=TimeInForce.GTC)
    pending = scenario.submit(0, payload, D(18000))
    assert pending.status is OrderStatus.NEW
    assert pending.executed_quantity == 0
    assert scenario.cut is not None
    source = scenario.capture("MARKET")
    cut = scenario.cut
    original_pending = Context(prec=400).divide(D(1), D(1900))
    expected = Fraction(1) - Fraction(original_pending)
    assert cut.pools[0].pending_margin == original_pending
    assert len(str(abs(expected.numerator))) == 403
    assert cut.pools[0].available_cash_terms.fraction() == expected
    with pytest.raises(PaperCashScalarUnavailableError):
        _ = cut.pools[0].available_cash
    account = native_paper_projection(source).accounts[0]
    assert account.positions == ()
    assert len(account.working_entries) == 1
    working = account.working_entries[0]
    assert working.key == payload.key
    assert working.client_order_id == payload.client_id
    assert working.quantity == 1
    assert working.price == 19000
    assert working.stop_price == 18000
    assert account.pools[0].available_balance.fraction() == expected
    restored = _roundtrip(source)
    assert type(restored.payload.decision.inputs.accounts[0]) is PaperAccountState
    assert (
        restored.payload.decision.inputs.accounts[0].pools[0].available_balance.fraction()
        == expected
    )


def _coefficient_digits(value: Fraction) -> int:
    denominator, twos, fives = value.denominator, 0, 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    assert denominator == 1
    scale = max(twos, fives)
    coefficient = value.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    while coefficient and coefficient % 10 == 0:
        coefficient //= 10
    return len(str(abs(coefficient)))


def test_two_original_inverse_wallets_preserve_rawpooled403_graph_through_v3() -> None:
    scenario = _scenario(wallet="0.01", collateral="0.01", inverse=True, pooled=True)
    for index, core in enumerate(scenario.cores):
        core.observe(
            frame(
                now=scenario.clock.now_utc_ns(),
                mark="20000",
                contract="20000",
                bids=(("19999", "100"),),
                asks=(("20000", "100"),),
            )
        )
        assert (
            scenario.submit(
                index, _paper_order(core.profile, serial=index + 1), D(18000)
            ).executed_quantity
            == 1
        )
    for index, core in enumerate(scenario.cores):
        # Whole milliseconds: the shared risk fixture retimes only on an exact ms clock.
        scenario.clock.advance_ns(1_000_000)
        income = core.funding(
            "PUBLIC-POOLED-FUNDING-" + str(index + 1),
            D("1.9995"),
            utc_ns=scenario.clock.now_utc_ns(),
        )
        assert income.amount == D("-0.0099975")
        assert core.quantity == 0
        assert core.fills[-1].liquidation
        scenario.capture("FUNDING")
    assert scenario.cut is not None
    source = scenario.capture("MARKET")
    expected = sum((Fraction(core.wallet) for core in scenario.cores), Fraction(0)) - Fraction(
        ".01"
    )
    assert all(len(core.wallet.as_tuple().digits) == 400 for core in scenario.cores)
    assert _coefficient_digits(expected) == 403
    assert scenario.cut.pools[0].wallet_terms.fraction() == expected
    with pytest.raises(PaperCashScalarUnavailableError):
        _ = scenario.cut.pools[0].wallet
    projection = native_paper_projection(source)
    assert len(projection.policy.instruments) == 2
    assert projection.accounts[0].positions == ()
    assert projection.accounts[0].working_entries == ()
    assert projection.accounts[0].pools[0].wallet_balance.fraction() == expected
    assert (
        sum(
            part.component_id.startswith("SEED:")
            for part in scenario.cut.pools[0].wallet_terms.parts
        )
        == 1
    )
    restored = _roundtrip(source)
    assert type(restored.payload.decision.inputs.accounts[0]) is PaperAccountState
    assert (
        restored.payload.decision.inputs.accounts[0].pools[0].wallet_balance.fraction() == expected
    )


def test_original_flow_retains_nonterminating_nav_without_scalar_proxy_in_gr1_and_v3() -> None:
    scenario = _scenario(wallet="100000", collateral="20")
    core = scenario.cores[0]
    core.observe(frame(now=scenario.clock.now_utc_ns()))
    assert scenario.submit(0, _paper_order(core.profile), D(90)).executed_quantity == 1
    scenario.flows = (
        PaperCashFlow(
            flow_id="PUBLIC-NONTERMINATING-NAV-FLOW",
            venue=VenueId.BINANCE,
            pool_id=scenario.policy.pools[0].pool_id,
            amount=D(100),
            usd_price=D(1),
            utc_ns=scenario.clock.now_utc_ns(),
            source="PUBLIC-ORIGINAL-EXACT-FLOW",
        ),
    )
    source = scenario.capture("MARKET")
    assert scenario.cut is not None
    expected = Fraction(100000) + Fraction(100) / (Fraction("99998.9495") / Fraction(100000))
    venue = scenario.cut.account_graph.venues[0]
    assert type(venue.nav_units) is PaperCashAmount
    assert venue.nav_units.fraction() == expected
    assert scenario.cut.pools[0].wallet == D("100099.9495")
    with pytest.raises(PaperCashScalarUnavailableError):
        venue.nav_units.scalar400_exact()
    context = _roundtrip(source)
    guard = context.evaluation_policy().guard
    assert type(guard) is PaperNativeGuardFacts
    assert guard.venues[VenueId.BINANCE].nav_units == expected


def test_original_healthy_negative_collateral_and_complete_position_survive_native_v3() -> None:
    scenario = _scenario(wallet="10.1", collateral="10.1")
    core = scenario.cores[0]
    core.observe(frame(now=scenario.clock.now_utc_ns(), asks=(("100", "100"),)))
    assert scenario.submit(0, _paper_order(core.profile), D(90)).executed_quantity == 1
    core.observe(
        frame(
            sequence=2,
            now=scenario.clock.now_utc_ns(),
            mark="200",
            contract="200",
            bids=(("199", "100"),),
            asks=(("201", "100"),),
        )
    )
    scenario.capture("MARKET")
    income = core.funding(
        "PUBLIC-HEALTHY-DEBT-FUNDING", D("0.1"), utc_ns=scenario.clock.now_utc_ns()
    )
    assert income.amount == -20
    assert core.quantity == 1
    assert core.wallet == core.collateral == D("-9.95")
    source = scenario.capture("FUNDING")
    assert scenario.cut is not None
    assert scenario.cut.instruments[0].signed_collateral == D("-9.95")
    assert scenario.cut.instruments[0].isolated_debt == D("9.95")
    account = native_paper_projection(source).accounts[0]
    position = account.positions[0]
    assert position.key == core.profile.key
    assert position.quantity == 1
    assert position.entry_price == 100
    assert position.isolated_wallet == D("-9.95")
    assert position.leverage == 10
    assert position.margin_asset == "USDT"
    assert position.liquidation_price == core.liquidation_price()
    assert account.pools[0].wallet_balance.fraction() == Fraction("-9.95")
    restored = _roundtrip(source)
    assert restored.payload.decision.inputs.accounts[0].positions == account.positions


def test_actual_inverse_weighted_entry_and_liquidation400_are_not_real40_coerced() -> None:
    scenario = _scenario(wallet="1", collateral="1", inverse=True)
    core = scenario.cores[0]
    core.observe(
        frame(
            now=scenario.clock.now_utc_ns(),
            mark="20000",
            contract="20000",
            bids=(("19999", "100"),),
            asks=(("20000", "100"),),
        )
    )
    assert scenario.submit(0, _paper_order(core.profile), D(18000)).executed_quantity == 1
    core.observe(
        frame(
            sequence=2,
            now=scenario.clock.now_utc_ns(),
            mark="21000",
            contract="21000",
            bids=(("20999", "100"),),
            asks=(("21000", "100"),),
        )
    )
    assert scenario.submit(0, _paper_order(core.profile, serial=2), D(18000)).executed_quantity == 1
    assert core.entry_price is not None
    arithmetic = Context(prec=400)
    expected_entry = arithmetic.divide(
        D(2),
        arithmetic.add(
            arithmetic.divide(D(1), D(20000)),
            arithmetic.divide(D(1), D(21000)),
        ),
    )
    assert core.entry_price == expected_entry
    assert len(core.entry_price.as_tuple().digits) == 400
    source = scenario.capture("MARKET")
    account = native_paper_projection(source).accounts[0]
    position = account.positions[0]
    assert position.quantity == 2
    assert position.entry_price == expected_entry
    assert position.liquidation_price == core.liquidation_price()
    assert position.liquidation_price is not None
    assert len(position.liquidation_price.as_tuple().digits) == 400
    restored = _roundtrip(source)
    assert restored.payload.decision.inputs.accounts[0].positions == account.positions


def _pending_market_source() -> tuple[_Scenario, OrderRequest, CoreOrder, NativePaperSource]:
    """The original pending native MARKET setup, shared without changing its payload.

    The pooled second instrument holds no order. It lets a risk-increasing intent on
    another symbol reach the calculation: an entry on the pending symbol itself is
    refused earlier by the target conflict (POSITION_CONFLICT), before any sizing.
    """
    scenario = _scenario(wallet="1", collateral="0.01", inverse=True, pooled=True, latency_ns=1000)
    for observed in scenario.cores:
        observed.observe(
            frame(
                now=scenario.clock.now_utc_ns(),
                mark="20000",
                contract="20000",
                bids=(("19999", "100"),),
                asks=(("20000", "100"),),
            )
        )
    core = scenario.cores[0]
    payload = _paper_order(core.profile)
    assert payload.price is None
    pending = scenario.submit(0, payload, D(18000))
    assert pending.ready_ns == scenario.clock.now_utc_ns() + 1000
    assert pending.status is OrderStatus.NEW
    assert pending.executed_quantity == 0
    source = scenario.capture("MARKET")
    return scenario, payload, pending, source


def test_actual_pending_market_keeps_none_order_price_and_binds_separate_native_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario, payload, pending, source = _pending_market_source()
    core = scenario.cores[0]
    projection = native_paper_projection(source)
    account = projection.accounts[0]
    working = account.working_entries[0]
    assert working.client_order_id == payload.client_id
    assert working.key == payload.key
    assert working.native_order_kind == "MARKET"
    assert working.price is None
    assert working.price_basis == "NATIVE_MARKET_BOUND"
    assert working.native_price_bound == 21000
    # For inverse q=1, CS=100, I=20000, HIGH is not an upper delta bound.
    assert Fraction(2_000_000, 21000) == Fraction(2000, 21)
    assert Fraction(2_000_000, 19000) == Fraction(2000, 19)
    assert Fraction(2000, 21) < Fraction(2000, 19)
    with pytest.raises(
        ValueError,
        match=r"^native PAPER MARKET has no original price for risk-increasing calculation$",
    ):
        working_price(working)
    assert projection.cut.pools[0].pending_margin == Context(prec=400).divide(D(1), D(1900))
    matcher_calls = 0

    def observed_matched(
        entries: Sequence[NativeWorkingEntry], reservations: Sequence[ReservationView]
    ) -> tuple[set[str], set[str]]:
        nonlocal matcher_calls
        matcher_calls += 1
        return _matched(entries, reservations)

    monkeypatch.setattr("trader_domain.risk_book._matched", observed_matched)
    case = paper_native_case(source)
    with pytest.raises(
        BookError,
        match="native PAPER MARKET has no original price for risk-increasing calculation",
    ) as refused:
        book_exposures(case[1], case[5].book_terms)
    assert refused.value.code is RiskCode.CALC_FAILURE
    assert matcher_calls == 0
    restored = _roundtrip(source, target_key=scenario.cores[1].profile.key)
    assert matcher_calls == 0
    assert RiskCode.CALC_FAILURE in restored.payload.expected_answer.verdict.reason_codes
    assert restored.payload.expected_answer.approval is None
    assert restored.payload.expected_answer.protection_approval is None
    assert restored.payload.decision.inputs.accounts[0].working_entries == (working,)
    changed = PaperWorkingEntry.model_validate(
        {**dict(working), "native_price_bound": D(21001)}, strict=True
    )
    altered_account = PaperAccountState.model_validate(
        {**dict(account), "working_entries": (changed,)}, strict=True
    )
    with pytest.raises(ValueError, match="native PAPER accounts/reservations differ"):
        RiskInputs.model_validate(
            {**dict(restored.payload.decision.inputs), "accounts": (altered_account,)}, strict=True
        )

    # Refusing an increasing calculation does not prevent the actual cancellation.
    cancelled = core.cancel(pending.order_id)
    assert cancelled.status is OrderStatus.CANCELED
    assert cancelled.executed_quantity == 0
    assert core.fills == []
    assert (
        native_paper_projection(scenario.capture("CANCEL_ORDER")).accounts[0].working_entries == ()
    )


def test_unpriced_native_market_refusal_is_limited_to_actual_calculation_scope() -> None:
    _, _, _, source = _pending_market_source()
    case = paper_native_case(source)
    inputs, terms = case[1], case[5].book_terms
    original_source = source.cut_json
    original_accounts = inputs.accounts
    original_inputs = canonical_json(
        inputs.model_dump(exclude_computed_fields=True, warnings="error")
    )
    assert tuple(account.venue_id for account in inputs.accounts) == (VenueId.BINANCE,)
    working = inputs.accounts[0].working_entries[0]
    assert type(working) is PaperWorkingEntry
    assert working.native_order_kind == "MARKET"
    assert working.price is None

    for scope in (RiskScope.of_venue(VenueId.BINANCE), RiskScope.aggregate()):
        with pytest.raises(
            BookError,
            match="native PAPER MARKET has no original price for risk-increasing calculation",
        ) as refused:
            book_exposures(inputs, terms, native_scope=scope)
        assert refused.value.code is RiskCode.CALC_FAILURE

    # BYBIT has no account in this source; this is only a scope-isolation control.
    rows = book_exposures(inputs, terms, native_scope=RiskScope.of_venue(VenueId.BYBIT))
    assert all(row.kind is not ExposureKind.WORKING_ENTRY for row in rows)
    assert all(row.venue is not VenueId.BYBIT for row in rows)
    assert source.cut_json == original_source
    assert native_paper_projection(source).accounts == original_accounts
    assert inputs.accounts == original_accounts
    assert inputs.accounts[0].working_entries == (working,)
    assert (
        canonical_json(inputs.model_dump(exclude_computed_fields=True, warnings="error"))
        == original_inputs
    )
