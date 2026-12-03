"""Synthetic native DATA through the actual CRP3, P10, P4, P5 and FM2 kernels.

This fixture does not attest a production registry, captured quality, isolation or
qualification. Its declared registration, healthy source observations and native
prices are synthetic DATA. No FIRE, risk answer, sizing, order or fill is supplied
by a callback. The original kernels must produce each of those results.
"""

from collections.abc import Callable
<<<<<<< HEAD
from dataclasses import asdict, dataclass, replace
=======
from dataclasses import dataclass, replace
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from decimal import Decimal
from hashlib import sha256

from tests.unit.domain.quality_support import make_global, symbol_verdict
from tests.unit.lab import FAMILY, KEY, make_candle, make_job
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_crp3_plan import MINUTES, ComposerCase, composer_case
from tests.unit.lab.test_generated_driver import source_manifest
from tests.unit.lab.test_generated_intent import declared_strategy, family_bytes
<<<<<<< HEAD
from tests.unit.lab.test_generated_worker import generated_batch
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from tests.unit.learn.test_adapt import changed
from tests.unit.plans.test_crp3_economics import selected_case
from tests.unit.plans.test_plan_intent import fresh_intent_case
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.family_support import flat_table
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_limits
from tests.unit.sim import profile as sim_profile
from tests.unit.trigger.support.bridge import PASSING_COST
from trader_domain.candles import CandleKind, Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.crp3_economics import Crp3Economics, Crp3ExitObservation, build_crp3_economics
<<<<<<< HEAD
from trader_domain.crp3_entry import Crp3EntryQuote, select_crp3_maker_entry
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_domain.crp3_plan import Crp3Setup, compose_crp3_plan
from trader_domain.data_manifest import DataManifest
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.exec_plan import PlanFacts, RemainderPolicy
from trader_domain.guard_wire import GuardFacts
<<<<<<< HEAD
from trader_domain.lab_input import (
    GeneratedExecutionSeed,
    GeneratedStrategyNamespace,
    RiskSourcePublication,
)
from trader_domain.lab_spec import RegistrationSource, TimeWindow
=======
from trader_domain.lab_input import GeneratedExecutionSeed, RiskSourcePublication
from trader_domain.lab_spec import TimeWindow
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_domain.lab_vocab import DataTier, LabLabel
from trader_domain.latency_model import Profile
from trader_domain.market_quality import GlobalState
from trader_domain.paper_cash import scalar400_exact
from trader_domain.paper_queue import QueuePolicy
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CoverageFacts,
    DecisionKind,
    GuardName,
    GuardUpdate,
    PlanContext,
    StateUpdate,
    Tri,
    TriggerEvent,
    TriggerParams,
    VirtualRuleAuthority,
)
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds
from trader_domain.plan_vocab import RULE_PLAN_MAX_LIFE_MS, BarFrame, PredicateKind
from trader_domain.replay_events import (
    AggTradePrint,
    BarClosed,
    CandleData,
    ReplayEvent,
    event_order_key,
)
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_ceilings import PaperSteps, paper_guard_snapshot
from trader_domain.risk_evaluate import InstrumentDerived, decide
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    CanarySource,
    CoinMappingFacts,
    CoinMatch,
    FeeRates,
    FundingSample,
    GlobalQuality,
    GuardLeverageBound,
    LiquidityFacts,
    LiquiditySource,
    MarketFacts,
    MarkSample,
    OperatingFacts,
    ReconciliationStatus,
    RiskInputs,
    SeriesCompleteness,
    SymbolQuality,
    TopSample,
    VenueOperatingFacts,
    VolumeSample,
    depth_sample,
)
from trader_domain.risk_intent import AuthorityKind, RiskBook, SizingBasis, SizingSpec, WorkingType
from trader_domain.risk_records import content_hash
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.risk_state import RiskObservation, RiskPolicy, RiskState
from trader_domain.risk_stats import AtrEstimate, VolQuality
from trader_domain.rule_materialize import prepare_rule
from trader_domain.rule_specs import CRP3_LINEAGE, K_F, Crp3RuleSpec
from trader_domain.scan_features import ATR_WINDOW_BARS
from trader_domain.venue_core import LiquidityLevel, MarketFrame
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import VenueId
from trader_domain.virtual_account import (
    VirtualAccountConfig,
    VirtualSeedOrigin,
    build_flat_virtual_genesis,
    paper_account_of,
    virtual_account_state,
)
<<<<<<< HEAD
from trader_lab.episode_source import EpisodeSourceRegistration, capture_episode_decision
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_lab.finance import ReferenceBook, ReferenceFinanceInput
from trader_lab.generate import (
    FreshKernelFacts,
    ProducedPlanIntent,
    address_generated_intent,
    produce_generated_intent,
)
from trader_lab.management import (
    ManagementRiskDecision,
    ProducedManagementIntent,
    evaluate_management,
    management_intents_of_exit,
)
from trader_lab.plan_source import (
    GeneratedPlanFire,
    NativeReferenceBinding,
    OriginalFeatureAtBoundary,
    PreparedCrp3Binding,
    RawPlanSource,
)
<<<<<<< HEAD
from trader_lab.risk_source import CausalRiskSource, NativeRiskSnapshot, decode_risk_publications
from trader_lab.runner import AddressedCase, BacktestMode, BacktestRunner, KernelResult

# Independent product-contract pin for the original setup/authority horizon.
=======
from trader_lab.risk_source import CausalRiskSource, decode_risk_publications
from trader_lab.runner import AddressedCase, BacktestMode, BacktestRunner, KernelResult

# Independent product-contract pins for the original fixture operands.
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
assert RULE_PLAN_MAX_LIFE_MS == 3_600_000

D = Decimal
CAPITAL = D(10_000)
FRAME = Timeframe.M15
ORIGIN = "synthetic-original-management-crp3-setup"
BAR_CAPACITY = (ATR_WINDOW_BARS + 1) * Timeframe.H1.one_minute_bars
# Independent caller allocation for the later seven M15 exit observations. This
# counts native input minutes, not financial calls or an assumed processing time.
EXIT_MINUTES = 7 * FRAME.one_minute_bars


@dataclass(frozen=True, slots=True)
class ManagementEntryCase:
    source: RawPlanSource
    setup: Crp3Setup
    composer: ComposerCase
    produced: ProducedPlanIntent
    economics: Crp3Economics
    facts: FreshKernelFacts
    addressed: AddressedCase
    runner: BacktestRunner
    completed: tuple[KernelResult, ...]
    fired_at: AggTradePrint
    filled_at: AggTradePrint
    manifest: DataManifest


@dataclass(frozen=True, slots=True)
class ManagementExitCase:
    """Held native positions through original exit DATA and the reducing risk answer."""

    entry: ManagementEntryCase
    events: tuple[ReplayEvent, ...]
    boundary: ReplayEvent
    risk_source: CausalRiskSource
    observations: tuple[Crp3ExitObservation, ...]
    produced: tuple[ProducedManagementIntent, ...]
    decisions: tuple[ManagementRiskDecision, ...]


def _composer(*, s_atr: Decimal) -> ComposerCase:
    """Declare M15 volume inputs before replay; never relabel H1 setup operands."""
    original = selected_case(
        composer_case(timeframe=FRAME, warm=False), n_x=D(5), hold_max_bars=D(20), s_atr=s_atr
    )
    events: list[ReplayEvent] = []
    for event in original.events:
        native = event
        if isinstance(event, BarClosed):
            # The native DATA contains elevated volume in the last setup frame.
            # composer_case's H1 fixture elevates an entire hour; M15 needs its
            # own declared minute prefix, not a copied H1 volume verdict.
            quote = D(2) if event.seq > MINUTES - FRAME.one_minute_bars else D(1)
            candle = event.candle.model_copy(
                update={
                    "volume": quote / D(100),
                    "quote_volume": quote,
                    "taker_buy_volume": quote / D(200),
                    "taker_buy_quote_volume": quote / D(2),
                }
            )
            native = event.model_copy(
                update={"candle": candle, "source_ref": "synthetic-original-m15-management-bars"}
            )
        events.append(native)
    return replace(original, events=tuple(events))


def _publications(raw: AggTradePrint, created_ms: int) -> tuple[OriginalFeatureAtBoundary, ...]:
    """Explicit synthetic source observations, never a P4 acceptance function."""
    observed_ms = raw.available_ns // NS_PER_MS
    guards = (
        ("GLOBAL", GuardName.DATA_OK),
        (KEY.symbol, GuardName.DATA_OK),
        (KEY.symbol, GuardName.EXEC_OK),
        (KEY.symbol, GuardName.FLAT),
        (KEY.symbol, GuardName.LIQ_OK),
        (KEY.symbol, GuardName.TF_OK),
    )
    features: list[TriggerEvent] = [
        GuardUpdate(seq, created_ms, observed_ms, symbol, name, holds=True)
        for seq, (symbol, name) in enumerate(guards)
    ]
    features.extend(
        (
            StateUpdate(
                len(features),
                created_ms,
                observed_ms,
                KEY.symbol,
                PredicateKind.REGIME_IS,
                BarFrame.NONE,
                "TREND_UP",
            ),
            StateUpdate(
                len(features) + 1,
                created_ms,
                observed_ms,
                "GLOBAL",
                PredicateKind.BTC_SHOCK,
                BarFrame.NONE,
                "NORMAL",
            ),
        )
    )
    return tuple(
        OriginalFeatureAtBoundary(
            event_order_key(raw),
            f"synthetic-original-management-feature-{event.seq}",
            raw.available_ns,
            event,
        )
        for event in features
    )


<<<<<<< HEAD
def _market(
    now: int,
    composer: ComposerCase,
    global_quality: GlobalQuality,
    *,
    mark_price: Decimal,
) -> MarketFacts:
=======
def _market(now: int, composer: ComposerCase, global_quality: GlobalQuality) -> MarketFacts:
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    """New declared native samples at their own publication, with original builders."""
    global_verdict = make_global(now=now)
    assert GlobalQuality.of(global_verdict, as_of_utc_ns=now) == global_quality
    quality = SymbolQuality.of(
        symbol_verdict(global_verdict=global_verdict, now=now),
        venue=KEY.segment,
        as_of_utc_ns=now,
    )
    depth = depth_sample(
        KEY.symbol,
        now,
        ((D("103.00"), D(100)), (D("102.50"), D(100))),
        ((D("103.04"), D(100)), (D("103.50"), D(100))),
        bids_whole=True,
        asks_whole=True,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert depth is not None
    rows = composer.facts.stamped_candles(
        KEY, CandleKind.TRADE, FRAME, MINUTES // FRAME.one_minute_bars, now
    )
    assert rows
    return MarketFacts(
        symbol=KEY.symbol,
        venue=KEY.segment,
        mark=MarkSample(
<<<<<<< HEAD
            mark_price=mark_price,
            index_price=mark_price,
=======
            mark_price=D("103.02"),
            index_price=D("103.02"),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            funding_rate=D(0),
            next_funding_ms=now // NS_PER_MS + Timeframe.H1.milliseconds,
            as_of_utc_ns=now,
        ),
        last_price=D("103.00"),
        last_price_as_of_utc_ns=now,
        quality=quality,
        liquidity=LiquidityFacts(
            symbol=KEY.symbol,
            source=LiquiditySource.MARKET_VIEW,
            volume=VolumeSample(quote_volume_24h=D("9000000000"), as_of_utc_ns=now),
            top=TopSample(best_bid=D("103.00"), best_ask=D("103.04"), as_of_utc_ns=now),
            depth=depth,
            impact=None,
        ),
        series=SeriesCompleteness(
            symbol=KEY.symbol,
            timeframe=FRAME,
            bar_count=len(rows),
            first_open_ms=rows[0].candle.open_time_ms,
            last_open_ms=rows[-1].candle.open_time_ms,
            gap_count=0,
            incomplete=False,
            as_of_utc_ns=now,
        ),
        sessions=None,
        sessions_as_of_utc_ns=None,
        integrity=None,
    )


def _kernel_facts(
    source: RawPlanSource,
<<<<<<< HEAD
=======
    composer: ComposerCase,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    produced: ProducedPlanIntent,
    economic: Crp3Economics,
    *,
    publication_ns: int,
    remainder_policy: RemainderPolicy,
<<<<<<< HEAD
    entry_market: MarketFacts,
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
) -> FreshKernelFacts:
    """No captured sample is retimed: every changing native operand is constructed here."""
    now, mono = source.clock.now_utc_ns(), source.clock.monotonic_ns()
    _, _, _, _, original_derived, original_policy = entry_case()
    assert original_policy.ceiling is not None
    assert isinstance(original_policy.guard, GuardFacts)
    genesis = build_flat_virtual_genesis(
        book=RiskBook.BACKTEST, starting_equity_usd=CAPITAL, as_of_utc_ns=0
    )
    steps = PaperSteps(
        venues={VenueId.BINANCE: original_policy.guard.venues[VenueId.BINANCE].steps},
        fast=original_policy.guard.steps,
    )
    account = virtual_account_state(genesis, (), publication_ns)
    paper = paper_account_of(genesis, (), ReservationLedger(RiskBook.BACKTEST), publication_ns)
    paper = replace(
        paper,
        registered_authorities={produced.authority.reference: produced.authority.registered},
    )
    guard, origin = paper_guard_snapshot(
        paper,
        original_policy.ceiling,
        steps,
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    spec = make_spec(
        tick=D(".01"),
        step=D(".001"),
        min_qty=D(".001"),
        max_qty=D(1000),
        market_step=D(".001"),
        market_min_qty=D(".001"),
        market_max_qty=D(1000),
        min_notional=D(5),
        percent_price_up=D("1.1"),
        percent_price_down=D(".9"),
        onboard_ms=0,
        as_of_utc_ns=publication_ns,
    )
    table = flat_table(spec)
    global_quality = GlobalQuality.of(make_global(now=publication_ns), as_of_utc_ns=publication_ns)
    inputs = RiskInputs(
        book=RiskBook.BACKTEST,
        now_utc_ns=now,
        accounts=(account,),
        operating=OperatingFacts(
            as_of_utc_ns=publication_ns,
            ai_available=True,
            db_ok=True,
            audit_ok=True,
            malformed_ai_response=False,
        ),
        venue_operating=(
            VenueOperatingFacts(
                as_of_utc_ns=publication_ns,
                venue_id=VenueId.BINANCE,
                network_down=False,
                exchange_degraded=False,
                exchange_inconsistent=False,
                reconciliation=ReconciliationStatus.CLEAN,
                unknown_position_symbols=(),
                clock_usable=True,
                withdrawal_permission_detected=False,
                live_lock_passed=False,
            ),
        ),
        venue_authorizations=(),
        global_quality=global_quality,
        instruments=(spec,),
        brackets=(table,),
        fees=(
            FeeRates(
                symbol=KEY.symbol,
                venue=KEY.segment,
                maker_rate=D(".0002"),
                taker_rate=D(".0005"),
                as_of_utc_ns=publication_ns,
            ),
        ),
<<<<<<< HEAD
        markets=(entry_market,),
=======
        markets=(_market(publication_ns, composer, global_quality),),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        reservations=(),
        outcomes=(),
        live_authorization=None,
        venue_activations=(),
        coin_mappings=(
            CoinMappingFacts(
                venue=KEY.segment,
                symbol=KEY.symbol,
                match=CoinMatch.MATCHED,
                coin="BTC",
                multiplier=D(1),
                reference_symbol=KEY.symbol,
                as_of_ms=publication_ns // NS_PER_MS,
            ),
        ),
    )
    # Statistics are separately declared synthetic native inputs. The ATR comes
    # from the actual setup's original economic producer, not a copied price.
    volatility = original_derived.instruments[0].volatility
    derived = replace(
        original_derived,
        instruments=(
            InstrumentDerived(
                key=KEY,
                volatility=volatility,
                atr=AtrEstimate(
                    quality=VolQuality.OK, atr=scalar400_exact(economic.atr_ref), bars=20
                ),
            ),
        ),
    )
    policy = replace(
        original_policy,
        guard=guard,
        guard_origin=origin,
        guard_leverage=GuardLeverageBound(
            symbol=KEY.symbol,
            venue=KEY.segment,
            m_eff=D(".010"),
            bracket_sha256=canonical_sha256(table.model_dump()),
            max_leverage=50,
            as_of_utc_ns=publication_ns,
        ),
        funding=(
            FundingSample(
                symbol=KEY.symbol,
                venue=KEY.segment,
                predicted_rate=D(0),
                last_rate=D(0),
                as_of_utc_ns=publication_ns,
            ),
        ),
        fast=produced.intent.fast_budget,
    )
    scope = sim_profile().capabilities.scope.model_copy(update={"book": RiskBook.BACKTEST})
<<<<<<< HEAD
    original_mark = entry_market.mark
    assert original_mark is not None
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    execution = PlanFacts(
        scope=scope,
        capabilities=sim_profile().capabilities.model_copy(update={"scope": scope}),
        dispatch_key=DispatchKey(produced.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0),
        role=ClientIdRole.ENT,
        revision=0,
        reference_price=produced.seed.fire_ref_price,
<<<<<<< HEAD
        mark_price=original_mark.mark_price,
=======
        mark_price=D("103.02"),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        liquidation_price=None,
        best_opposite=D("103.04"),
        max_slippage_bps=policy.entry_slippage_bps,
        now_utc_ns=now,
        now_mono_ns=mono,
        gtd_s=900,
        gtx_ttl_s=900,
        resting_allowed=True,
        remainder_policy=remainder_policy,
        protection_deadline_mono_ns=mono + NS_PER_S,
    )
    observation = RiskObservation(
        now_ns=now,
        equity=CAPITAL,
        closed_equity=CAPITAL,
        flow=D(0),
        reference_flow=None,
        flow_id=None,
        positions_open=False,
        data_bad=False,
        no_brain=False,
        exchange_fault=False,
        active_conditions=(),
        faults=(),
        outcomes=(),
        estimated=False,
        clock_usable=True,
        reconciled=True,
        brain_delay=False,
    )
    return FreshKernelFacts(
        inputs=inputs,
        limits=make_limits(),
        state=genesis.states[1],
        derived=derived,
        policy=policy,
        aggregate=None,
        execution=execution,
        fill=None,
        deadline_mono_ns=PROCESSING_DEADLINE,
        observation=observation,
    )


def _finance(
    facts: FreshKernelFacts,
    produced: ProducedPlanIntent,
    fired_at: AggTradePrint,
    *,
    future_books: tuple[ReferenceBook, ...],
    native_latency_ns: int,
) -> ReferenceFinanceInput:
    # Only the real original P4 answer selects leverage. The runner subsequently
    # computes the answer again on its own per-profile native account/guard.
    approval = decide(
        produced.intent,
        facts.inputs,
        facts.limits,
        facts.state,
        facts.derived,
        facts.policy,
    ).approval
    assert approval is not None
    assert isinstance(facts.policy.guard, GuardFacts)
    spec, fees = facts.inputs.instruments[0], facts.inputs.fees[0]
    original = sim_profile()
    base = VenueProfile.model_validate(
        {
            **original.model_dump(),
            "key": spec.key,
            "family": spec.family,
            "capabilities": facts.execution.capabilities,
            "quantity_step": spec.step,
            "price_tick": spec.tick,
            "minimum_quantity": spec.min_qty,
            "maximum_quantity": spec.max_qty,
            "minimum_notional": spec.min_notional,
            "maker_fee": fees.maker_rate,
            "latency_ns": native_latency_ns,
            "taker_fee": fees.taker_rate,
            "brackets": facts.inputs.brackets[0],
            "maker_queue": QueuePolicy("BASE", D(1), spec.step),
        },
        strict=True,
    )
    stress = base.model_copy(update={"maker_queue": QueuePolicy("STRESS", D(1), spec.step)})
    assert facts.state is not None
    state = RiskState.start(
        book=RiskBook.BACKTEST,
        scope=facts.state.scope,
        equity=CAPITAL,
        durable=False,
        now_ns=0,
    )
    return ReferenceFinanceInput(
        seed=VirtualAccountConfig(
            book=RiskBook.BACKTEST,
            starting_equity_usd=CAPITAL,
            origin=VirtualSeedOrigin(
                key="synthetic.management.genesis",
                version=1,
                source="CONFIG_ROW",
                row_timestamp_utc_ns=0,
                actor_kind="SYSTEM",
            ),
        ),
        base=base,
        stress=stress,
        isolated_collateral=D(100),
        leverage=approval.target_leverage,
        initial_state=state,
        steps=PaperSteps(
            venues={VenueId.BINANCE: facts.policy.guard.venues[VenueId.BINANCE].steps},
            fast=facts.policy.guard.steps,
        ),
        risk_policy=RiskPolicy(),
        canary=None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
        books=(
            ReferenceBook(
                event_order_key(fired_at),
                MarketFrame(
                    1,
                    fired_at.available_ns,
                    D("103.02"),
                    fired_at.price,
                    (LiquidityLevel(D("103.00"), D(10)),),
                    (LiquidityLevel(D("103.04"), D(10)),),
                ),
                500,
            ),
            *future_books,
        ),
    )


def _execute_entry(  # noqa: PLR0913 -- Actual original inputs, allocation and cancellation are independent.
    source: RawPlanSource,
    produced: ProducedPlanIntent,
    facts: FreshKernelFacts,
    prefix: tuple[ReplayEvent, ...],
<<<<<<< HEAD
    entry_events: tuple[AggTradePrint, ...],
=======
    filled_at: AggTradePrint,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    *,
    additional_financial_boundaries: int,
    future_books: tuple[ReferenceBook, ...],
    cancelled: Callable[[], bool] | None,
    native_latency_ns: int,
<<<<<<< HEAD
    setup: Crp3Setup,
    episode_registration: EpisodeSourceRegistration | None,
    episode_source_bytes: int | None,
    processing_clock: ManualClock | None,
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
) -> tuple[BacktestRunner, AddressedCase, tuple[KernelResult, ...]]:
    addressed = address_generated_intent(source, produced, facts)
    fired_at = prefix[-1]
    assert isinstance(fired_at, AggTradePrint)
    finance = _finance(
        facts,
        produced,
        fired_at,
        future_books=future_books,
        native_latency_ns=native_latency_ns,
    )
    # Separate finite financial-call budget: each declared input reaches two
    # worlds; one original book/world, one submit/world and one STOP ACK/world
    # are additional public calls. The later exit driver gets its own allocation.
<<<<<<< HEAD
    financial_calls = (
        2 * (len(prefix) + len(entry_events)) + 2 + 2 + 2 + additional_financial_boundaries
    )
    bounded = BacktestRunner(
        source.job,
        BacktestMode.REFERENCE,
        ManualClock(0) if processing_clock is None else processing_clock,
=======
    financial_calls = 2 * (len(prefix) + 1) + 2 + 2 + 2 + additional_financial_boundaries
    bounded = BacktestRunner(
        source.job,
        BacktestMode.REFERENCE,
        ManualClock(0),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        bar_capacity=BAR_CAPACITY,
        reference_risk_fraction=D(".001"),
        deadline_mono_ns=PROCESSING_DEADLINE,
        finance=finance,
        financial_boundary_limit=financial_calls,
        cancelled=cancelled,
    )
    bounded.begin_generated()
    for event in ReplayLoop((prefix,), bounded.clock):
        bounded.ingest_replay_event(event, ())
    completed: list[KernelResult] = []
<<<<<<< HEAD
    if episode_registration is not None and episode_source_bytes is not None:
        assert bounded.finance is not None
        bounded.finance.configure_episode_sources(
            episode_source_bytes, lambda: bounded.checkpoint(tuple(completed))
        )
    for profile in (Profile.BASE, Profile.STRESS):
        if episode_registration is not None and episode_source_bytes is not None:
            assert bounded.finance is not None
            publication = RiskSourcePublication.capture(
                before_event=event_order_key(fired_at),
                source_ref="synthetic-original-entry-risk-publication",
                available_ns=fired_at.available_ns,
                inputs=facts.inputs,
                policy=facts.policy,
                observation=facts.observation,
                derived=facts.derived,
                aggregate=facts.aggregate,
            )
            risk = NativeRiskSnapshot(
                publication=publication,
                inputs=facts.inputs,
                policy=facts.policy,
                observation=facts.observation,
                derived=facts.derived,
                aggregate=facts.aggregate,
            )
            captured = capture_episode_decision(
                episode_registration,
                profile,
                produced,
                setup,
                context_publication=None,
                risk=risk,
                pairing_ref=None,
                max_source_bytes=bounded.finance.remaining_episode_source_bytes(),
                checkpoint=lambda: bounded.checkpoint(tuple(completed)),
            )
            bounded.finance.retain_episode_decision(captured)
            bounded.finance.capture_report_decision(
                profile,
                produced.intent,
                risk,
                boundary=event_order_key(fired_at),
                query_utc_ns=fired_at.available_ns,
            )
        result = bounded.execute_profile_case(fired_at, addressed, profile, tuple(completed))
        assert result.answer.approval is not None
        completed.append(result)
    for event in ReplayLoop((entry_events,), bounded.clock):
        bounded.ingest_replay_event(event, tuple(completed))
    for event in ReplayLoop((entry_events,), source.clock):
=======
    for profile in (Profile.BASE, Profile.STRESS):
        result = bounded.execute_profile_case(fired_at, addressed, profile, tuple(completed))
        assert result.answer.approval is not None
        completed.append(result)
    for event in ReplayLoop(((filled_at,),), bounded.clock):
        bounded.ingest_replay_event(event, tuple(completed))
    for event in ReplayLoop(((filled_at,),), source.clock):
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        source.step(event)
    assert bounded.finance is not None
    return bounded, addressed, tuple(completed)


<<<<<<< HEAD
def _entry_observations(
    fired_at: AggTradePrint,
    *,
    price: Decimal,
    quantity: Decimal,
    ready_mark: Decimal | None,
    fill_mark: Decimal | None,
    fill_delay_ns: int,
    native_latency_ns: int,
) -> tuple[tuple[AggTradePrint, ...], tuple[ReferenceBook, ...]]:
    """Declare original prints and independent books before the job is built."""
    if type(fill_delay_ns) is not int or fill_delay_ns <= 0:
        raise ValueError("the original fixture entry print has an explicit positive delay")
    if ready_mark is not None and not 0 < native_latency_ns < fill_delay_ns:
        raise ValueError("the declared no-fill ready event precedes the actual entry print")
    filled_at = AggTradePrint(
        exchange_ns=fired_at.exchange_ns + fill_delay_ns,
        available_ns=fired_at.available_ns + fill_delay_ns,
        key=KEY,
        family=FAMILY,
        epoch_id="synthetic-original-epoch",
        source_ref="synthetic-original-management-maker-print",
        seq=MINUTES + 3 + int(ready_mark is not None),
        trade_id="synthetic-original-management-maker-print",
        # Original through-price/at-price evidence still decides actual fills.
        price=price,
        quantity=quantity,
        buyer_maker=True,
    )
    ready_at = (
        None
        if ready_mark is None
        else AggTradePrint(
            exchange_ns=fired_at.exchange_ns + native_latency_ns,
            available_ns=fired_at.available_ns + native_latency_ns,
            key=KEY,
            family=FAMILY,
            epoch_id="synthetic-original-epoch",
            source_ref="synthetic-original-management-arrival-print",
            seq=MINUTES + 3,
            trade_id="synthetic-original-management-arrival-print",
            price=D(104),
            quantity=D(1),
            buyer_maker=True,
        )
    )
    events = (filled_at,) if ready_at is None else (ready_at, filled_at)
    book_inputs = tuple(
        (event, mark)
        for event, mark in ((ready_at, ready_mark), (filled_at, fill_mark))
        if event is not None and mark is not None
    )
    books = tuple(
        ReferenceBook(
            event_order_key(event),
            MarketFrame(
                sequence,
                event.available_ns,
                mark,
                event.price,
                (LiquidityLevel(D("103.00"), D(10)),),
                (LiquidityLevel(D("103.04"), D(10)),),
            ),
            499 + sequence,
        )
        for sequence, (event, mark) in enumerate(book_inputs, start=2)
    )
    return events, books


def _validate_additional_financial_boundaries(value: int) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("additional caller financial allocation is a nonnegative count")


=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
def management_entry_case(  # noqa: PLR0913 -- Explicit synthetic native DATA and independent execution controls.
    *,
    additional_financial_boundaries: int = 0,
    future_events: tuple[ReplayEvent, ...] = (),
    future_books: tuple[ReferenceBook, ...] = (),
    s_atr: Decimal = Decimal(2),
    entry_print_price: Decimal = Decimal("102.99"),
    entry_print_quantity: Decimal = Decimal(100),
<<<<<<< HEAD
    entry_decision_mark: Decimal = Decimal("103.02"),
    entry_ready_mark: Decimal | None = None,
    entry_fill_mark: Decimal | None = None,
    entry_fill_delay_ns: int = NS_PER_MS,
    remainder_policy: RemainderPolicy = RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
    cancelled: Callable[[], bool] | None = None,
    native_latency_ns: int = 0,
    episode_source_bytes: int | None = None,
    processing_clock: ManualClock | None = None,
) -> ManagementEntryCase:
    """Actual M15 generated entry, retained at its first native fill and STOP ACK."""
    _validate_additional_financial_boundaries(additional_financial_boundaries)
=======
    remainder_policy: RemainderPolicy = RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
    cancelled: Callable[[], bool] | None = None,
    native_latency_ns: int = 0,
) -> ManagementEntryCase:
    """Actual M15 generated entry, retained at its first native fill and STOP ACK."""
    if type(additional_financial_boundaries) is not int or additional_financial_boundaries < 0:
        raise ValueError("additional caller financial allocation is a nonnegative count")
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    composer = _composer(s_atr=s_atr)
    definition, version = composer.definition, composer.version
    setup_ns = composer.events[-1].available_ns
    setup_ms = setup_ns // NS_PER_MS
    until_ms = setup_ms + RULE_PLAN_MAX_LIFE_MS
    _, original_authority, original_seed, _ = fresh_intent_case(
        book=RiskBook.BACKTEST, kind=AuthorityKind.LAB_ASSUMED_ARMED
    )
    authority = PlanAuthority(
        reference=original_authority.reference,
        registered=replace(
            original_authority.registered,
            symbols=(KEY.symbol,),
            valid_until_utc_ns=until_ms * NS_PER_MS,
        ),
        scope=original_authority.scope.model_copy(update={"symbols": (KEY.symbol,)}),
        coverage=None,
    )
    crossings = tuple(
        AggTradePrint(
            exchange_ns=setup_ns + (index + 1) * NS_PER_MS,
            available_ns=setup_ns + (index + 1) * NS_PER_MS,
            key=KEY,
            family=FAMILY,
            epoch_id="synthetic-original-epoch",
            source_ref="synthetic-original-management-crossing",
            seq=MINUTES + index + 1,
            trade_id=f"synthetic-original-management-crossing-{index}",
            price=price,
            quantity=D(1),
            buyer_maker=False,
        )
        for index, price in enumerate((D("103.00"), D("103.02")))
    )
    fired_at = crossings[-1]
<<<<<<< HEAD
    entry_events, entry_books = _entry_observations(
        fired_at,
        price=entry_print_price,
        quantity=entry_print_quantity,
        ready_mark=entry_ready_mark,
        fill_mark=entry_fill_mark,
        fill_delay_ns=entry_fill_delay_ns,
        native_latency_ns=native_latency_ns,
    )
    filled_at = entry_events[-1]
=======
    filled_at = AggTradePrint(
        exchange_ns=fired_at.exchange_ns + NS_PER_MS,
        available_ns=fired_at.available_ns + NS_PER_MS,
        key=KEY,
        family=FAMILY,
        epoch_id="synthetic-original-epoch",
        source_ref="synthetic-original-management-maker-print",
        seq=MINUTES + 3,
        trade_id="synthetic-original-management-maker-print",
        # The default through-price evidence fills both worlds by original
        # Rule A. Explicit at-price DATA can instead produce BASE partials
        # while leaving STRESS genuinely unfilled. The engine owns fills.
        price=entry_print_price,
        quantity=entry_print_quantity,
        buyer_maker=True,
    )
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    prefix = (*composer.events, *crossings)
    limits = make_limits()
    base = make_job()
    job = changed(
        base,
        parameters_sha256=content_hash(definition.param_values),
        experiment=changed(
            base.experiment,
            rule_spec_sha256=sha256(family_bytes(definition)).hexdigest(),
            param_spec_sha256=content_hash(definition.param_specs),
            window=TimeWindow(start_ns=0, end_ns=setup_ns + 6 * 3600 * NS_PER_S),
        ),
        context=changed(
            base.context,
            limit_set_hash=limits.content_hash,
            data_tier=DataTier.T2,
            labels=(*base.context.labels, LabLabel.ASSUMES_ARMING),
        ),
    )
    if any(
        not filled_at.available_ns < event.available_ns < job.experiment.window.end_ns
        for event in future_events
    ):
        raise ValueError("declared future fixture DATA lies after entry inside the original job")
<<<<<<< HEAD
    manifest = source_manifest(job, (*prefix, *entry_events, *future_events))
=======
    manifest = source_manifest(job, (*prefix, filled_at, *future_events))
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    job = changed(job, context=changed(job.context, data_manifest_hash=manifest.data_manifest_hash))
    publications = _publications(crossings[0], setup_ms)
    source = RawPlanSource(
        job,
        ReplayClock(0),
        bar_capacity=BAR_CAPACITY,
        plans=(),
        contexts={},
        bindings=(NativeReferenceBinding(KEY, KEY.symbol, (FRAME,)),),
        features=publications,
<<<<<<< HEAD
        max_events=len(prefix) + len(entry_events) + EXIT_MINUTES,
=======
        max_events=len(prefix) + 1 + EXIT_MINUTES,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        # Native closed minutes + M15 closes + explicit publications + one
        # admission clock + actual prints + independently allocated exit bars.
        max_projections=MINUTES
        + MINUTES // FRAME.one_minute_bars
        + len(publications)
        + 1
        + len(crossings)
<<<<<<< HEAD
        + len(entry_events)
=======
        + 1
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        + EXIT_MINUTES
        + EXIT_MINUTES // FRAME.one_minute_bars,
        checkpoint=lambda: None,
        max_rule_observations=1,
        max_plans=1,
    )
    for event in ReplayLoop((composer.events,), source.clock):
        source.step(event)
    composer = replace(composer, clock=source.clock, facts=source.facts)
    setup = compose_crp3_plan(
        definition,
        version,
        key=KEY,
        facts=source.facts,
        clock=source.clock,
        origin_id=ORIGIN,
        cell=composer.adaptation.cells[0].cell,
        family="CRYPTO",
        cluster="L1",
        valid_until_ms=until_ms,
        params=TriggerParams(),
    )
    assert setup.request is not None
    prepared = prepare_rule(
        setup.request,
        manifest=composer.adaptation,
        now_exch_ms=setup_ms,
        registrations=definition.param_specs,
        existing=None,
        records=(),
        max_records=1,
    )
    assert prepared.stored is not None
    record = prepared.stored
    assert record.adapt_set_id is not None
    source.add_prepared_rule(
        PreparedCrp3Binding(
            KEY,
            record,
            Crp3RuleSpec(
                plan=record.admitted.spec,
                version=version,
                registration=next(spec for spec in definition.param_specs if spec.name == K_F),
                timeframe=FRAME,
                tick=D(".01"),
            ),
        ),
        PlanContext(
            cell=AdaptCell(CellState.ON, record.adapt_set_id),
            cost=PASSING_COST,
            coverage=CoverageFacts((), frozenset({CRP3_LINEAGE}), "CRYPTO", "L1"),
            virtual_rule_authority=VirtualRuleAuthority(
                book=RiskBook.BACKTEST,
                kind=AuthorityKind.LAB_ASSUMED_ARMED,
                authority=authority,
                key=KEY,
                family=FAMILY,
            ),
        ),
    )
    fires: list[GeneratedPlanFire] = []
    for event in ReplayLoop((crossings,), source.clock):
        fires.extend(source.step(event))
    assert len(fires) == 1
    fire = fires[0]
    assert fire.decision.kind is DecisionKind.FIRE
<<<<<<< HEAD
    publication_ns = crossings[0].available_ns
    entry_quality = GlobalQuality.of(make_global(now=publication_ns), as_of_utc_ns=publication_ns)
    entry_market = _market(publication_ns, composer, entry_quality, mark_price=entry_decision_mark)
    _, _, _, _, _, entry_policy = entry_case()
    selected = select_crp3_maker_entry(
        entry_market,
        instrument=KEY,
        fire_available_ns=fired_at.available_ns,
        max_price_age_ns=entry_policy.book_terms.max_price_age_ns,
        source_ref="synthetic-original-management-measured-bbo",
    )
    assert isinstance(selected, Crp3EntryQuote)
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    economic = build_crp3_economics(
        setup,
        facts=source.facts,
        clock=source.clock,
<<<<<<< HEAD
        entry_anchor=selected.entry_price,
=======
        entry_anchor=D("103.00"),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        tick=D(".01"),
        sizing=SizingSpec.model_validate({"basis": SizingBasis.RISK_FRACTION, "value": "0.001"}),
        stop_working_type=WorkingType.MARK_PRICE,
        take_profits=(),
        trailing=None,
        policy_source_ref="synthetic-original-management-economic-policy",
    )
    seed = replace(
        original_seed,
        instrument=KEY,
        economics={
            **original_seed.economics,
            **economic.economic_fields(),
<<<<<<< HEAD
            "entry_price": format(selected.entry_price, "f"),
=======
            "entry_price": "103.00",
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            "invalidation_price": None,
            "timeframe": FRAME.value,
        },
        now_utc_ns=fired_at.available_ns,
        fire_ref_price=fired_at.price,
        adapt_set_id=fire.decision.adapt_set_id,
    )
    strategy = declared_strategy(job, definition)
    ids = PlanIntentIds(
        strategy_version_id=strategy.strategy_version_id,
        decision_id=authority.reference,
        opportunity_id=None,
        occurrence=fire.occurrence,
    )
    produced = produce_generated_intent(
        source,
        fire,
        definition=definition,
        family_rule_spec=family_bytes(definition),
        strategy=strategy,
        authority=authority,
        seed=seed,
        ids=ids,
    )
    facts = _kernel_facts(
        source,
<<<<<<< HEAD
        produced,
        economic,
        publication_ns=publication_ns,
        remainder_policy=remainder_policy,
        entry_market=entry_market,
=======
        composer,
        produced,
        economic,
        publication_ns=crossings[0].available_ns,
        remainder_policy=remainder_policy,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    )
    bounded, addressed, completed = _execute_entry(
        source,
        produced,
        facts,
        prefix,
<<<<<<< HEAD
        entry_events,
        additional_financial_boundaries=additional_financial_boundaries + 2 * len(entry_books),
        future_books=(*entry_books, *future_books),
        cancelled=cancelled,
        native_latency_ns=native_latency_ns,
        setup=setup,
        episode_registration=None
        if episode_source_bytes is None
        else EpisodeSourceRegistration(
            job=source.job,
            batch_id=generated_batch(source.job).batch_id,
            strategy=GeneratedStrategyNamespace(
                strategy_version_id=strategy.strategy_version_id,
                definition_sha256=strategy.definition_sha256,
                job_sha256=strategy.job_sha256,
                registration=RegistrationSource(**asdict(strategy.registration)),
            ),
            definition=definition,
        ),
        episode_source_bytes=episode_source_bytes,
        processing_clock=processing_clock,
=======
        filled_at,
        additional_financial_boundaries=additional_financial_boundaries,
        future_books=future_books,
        cancelled=cancelled,
        native_latency_ns=native_latency_ns,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    )
    return ManagementEntryCase(
        source,
        setup,
        composer,
        produced,
        economic,
        facts,
        addressed,
        bounded,
        completed,
        fired_at,
        filled_at,
        manifest,
    )


def _exit_minutes(
    shapes: tuple[tuple[Decimal, Decimal, Decimal], ...],
    *,
    source_ref: str,
    first_volume: Decimal,
    first_quote_volume: Decimal,
    first_taker_volume: Decimal,
    first_taker_quote: Decimal,
) -> tuple[ReplayEvent, ...]:
    """Construct declared native M1 DATA; the caller supplies every frame's OHLC."""
    events: list[ReplayEvent] = []
    for index in range(len(shapes) * FRAME.one_minute_bars):
        low, high, close = shapes[index // FRAME.one_minute_bars]
        opening = (MINUTES + index) * Timeframe.M1.milliseconds
        first = index == 0
        candle = replace(
            make_candle(),
            open_time_ms=opening,
            close_time_ms=opening + Timeframe.M1.milliseconds - 1,
            low=low,
            high=high,
            close=close,
            volume=first_volume if first else D(2),
            quote_volume=first_quote_volume if first else D(201),
            taker_buy_volume=first_taker_volume if first else D(1),
            taker_buy_quote_volume=first_taker_quote if first else D(100),
        )
        events.append(
            BarClosed(
                exchange_ns=candle.close_time_ms * NS_PER_MS,
                available_ns=(candle.close_time_ms + 1) * NS_PER_MS,
                key=KEY,
                family=FAMILY,
                epoch_id="synthetic-original-epoch",
                source_ref=source_ref,
                seq=MINUTES + 4 + index,
                candle=CandleData.from_candle(candle),
            )
        )
    return tuple(events)


def management_exit_events() -> tuple[ReplayEvent, ...]:
    """Declare seven original M15 frames as native M1 DATA before the job exists.

    The last close lies below five preceding lows. The first forming minute
    contains the declared entry prints, including their volume and high. These
    are new synthetic captures, never a shifted historical source or TRUE fact.
    """
    return _exit_minutes(
        (
            (D("99.25"), D(104), D(102)),
            *((D(100), D(103), D(102)),) * 5,
            (D("99.25"), D(102), D("99.50")),
        ),
        source_ref="synthetic-original-management-exit-minute-captures",
        first_volume=D(200),
        first_quote_volume=D(20200),
        first_taker_volume=D(100),
        first_taker_quote=D(10100),
    )


<<<<<<< HEAD
def management_risk_source(
    entry: ManagementEntryCase, *, markets: tuple[MarketFacts, ...] = ()
) -> CausalRiskSource:
    """Preserve an original partial publication made at the actual first-fill cut.

    Its missing entry-only observations are intentional native DATA. They are
    not filled with the entry's old market, guard or incident records. Explicit
    supplied markets remain unchanged DATA. The only later timestamp projection
    is RiskInputs.now_utc_ns in current_snapshot.
=======
def management_risk_source(entry: ManagementEntryCase) -> CausalRiskSource:
    """Preserve an original partial publication made at the actual first-fill cut.

    Its missing entry-only observations are intentional native DATA. They are
    not filled with the entry's old market, guard or incident records. The only
    later timestamp projection is RiskInputs.now_utc_ns in current_snapshot.
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    """
    observed_ns = entry.filled_at.available_ns
    inputs = RiskInputs(
        book=RiskBook.BACKTEST,
        now_utc_ns=observed_ns,
        accounts=(),
        operating=OperatingFacts(
            as_of_utc_ns=observed_ns,
            ai_available=None,
            db_ok=None,
            audit_ok=None,
            malformed_ai_response=None,
        ),
        venue_operating=(),
        venue_authorizations=(),
        global_quality=GlobalQuality(
            state=GlobalState.UNKNOWN,
            ntc_codes=(),
            as_of_utc_ns=observed_ns,
        ),
        instruments=(),
        brackets=(),
        fees=(),
<<<<<<< HEAD
        markets=markets,
=======
        markets=(),
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        reservations=(),
        outcomes=(),
        live_authorization=None,
        venue_activations=(),
        coin_mappings=(),
    )
    policy = replace(
        entry.facts.policy,
        guard=None,
        guard_origin=None,
        guard_leverage=None,
        ceiling=None,
        funding=(),
    )
    publication = RiskSourcePublication.capture(
        before_event=event_order_key(entry.filled_at),
        source_ref="synthetic-original-management-partial-risk-publication",
        available_ns=observed_ns,
        inputs=inputs,
        policy=policy,
        observation=None,
        derived=None,
        aggregate=None,
    )
    size = len(publication.canonical_bytes())
    snapshots = decode_risk_publications(
        (publication,),
        max_publications=1,
        max_publication_bytes=size,
        checkpoint=lambda: entry.runner.checkpoint(entry.completed),
    )
    # These are the original immutable execution configuration DATA. No current
    # PlanFacts, entry FIRE, price or dispatch identity is constructed or reused
    # for management; current_snapshot uses only the actual event and clock.
    assert entry.runner.finance is not None
    capabilities = entry.runner.finance.original.base.capabilities
    execution = GeneratedExecutionSeed(
        source_ref="synthetic-original-management-execution-configuration",
        scope=capabilities.scope,
        capabilities=capabilities,
        max_slippage_bps=entry.facts.policy.entry_slippage_bps,
        gtd_s=entry.facts.execution.gtd_s,
        gtx_ttl_s=entry.facts.execution.gtx_ttl_s,
        resting_allowed=entry.facts.execution.resting_allowed,
        remainder_policy=entry.facts.execution.remainder_policy,
        protection_window_ns=NS_PER_S,
        attempt=0,
        slice=0,
        revision=0,
    )
    return CausalRiskSource(
        entry.runner.job,
        entry.facts.limits,
        execution,
        snapshots,
        max_publications=1,
        max_publication_bytes=size,
        checkpoint=lambda: entry.runner.checkpoint(entry.completed),
    )


def management_exit_case(
    *,
    additional_financial_boundaries: int = 0,
    cancelled: Callable[[], bool] | None = None,
<<<<<<< HEAD
    episode_source_bytes: int | None = None,
    management_markets: tuple[MarketFacts, ...] = (),
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
) -> ManagementExitCase:
    """Real entry -> original channel exit -> original management factory -> P4.

    A separate native book/mark capture is explicitly supplied at the final
    boundary. Its prices/depth/sequence are declared synthetic book DATA, not a
    Bar-to-book conversion, liquidity proxy or invented production observation.
    No reducing request or native management close is constructed here.
    """
    events = management_exit_events()
    boundary = events[-1]
    book = ReferenceBook(
        event_order_key(boundary),
        MarketFrame(
            2,
            boundary.available_ns,
            D("99.75"),
            D("99.50"),
            (LiquidityLevel(D("99.74"), D(100)),),
            (LiquidityLevel(D("99.76"), D(100)),),
        ),
        501,
    )
    # Each future event reaches both original worlds, and the one independent
    # book capture is observed once per world. These are financial call units.
    entry = management_entry_case(
        future_events=events,
        future_books=(book,),
        additional_financial_boundaries=2 * len(events) + 2 + additional_financial_boundaries,
        cancelled=cancelled,
<<<<<<< HEAD
        episode_source_bytes=episode_source_bytes,
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    )
    assert entry.runner.finance is not None
    for snapshot in entry.runner.finance.snapshots():
        state = entry.runner.finance.management_state(snapshot.profile)
        assert state is not None
        assert book.frame.mark_price > state.stop
        assert all(
            isinstance(event, BarClosed) and event.candle.low > state.stop for event in events
        )
<<<<<<< HEAD
    source = management_risk_source(entry, markets=management_markets)
=======
    source = management_risk_source(entry)
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
    for event in ReplayLoop((events,), entry.runner.clock):
        entry.runner.ingest_replay_event(event, entry.completed)
    observations: list[Crp3ExitObservation] = []
    produced: list[ProducedManagementIntent] = []
    decisions: list[ManagementRiskDecision] = []
    for profile in (Profile.BASE, Profile.STRESS):
        state = entry.runner.finance.management_state(profile)
        assert state is not None
        snapshot = next(row for row in entry.runner.finance.snapshots() if row.profile is profile)
        assert snapshot.engine.quantity == state.quantity
        assert len(snapshot.engine.fills) == 1
        assert all(not fill.liquidation for fill in snapshot.engine.fills)
        observation = entry.economics.exit_condition.observe(
            facts=entry.runner.facts,
            clock=entry.runner.clock,
            initial_fill_ref=state.first_fill_sha256,
            initial_fill_ns=state.first_fill.utc_ns,
        )
        assert observation.channel is Tri.TRUE
        assert not observation.time_reached
        (original,) = management_intents_of_exit(
            state,
            observation,
            trigger_ref=boundary.digest(),
        )
        decision = evaluate_management(
            original,
            source,
            entry.runner,
            boundary,
            completed=entry.completed,
        )
        observations.append(observation)
        produced.append(original)
        decisions.append(decision)
    return ManagementExitCase(
        entry, events, boundary, source, tuple(observations), tuple(produced), tuple(decisions)
    )


def management_partial_exit_case(
    *,
    additional_financial_boundaries: int = 0,
    cancelled: Callable[[], bool] | None = None,
    native_latency_ns: int = 0,
    following_events: tuple[ReplayEvent, ...] = (),
) -> ManagementExitCase:
    """An original BASE queue partial emits CLOSE then CANCEL_ENTRY before GTX TTL.

    STRESS has no at-price fill or management state. The original registered
    s_atr=2.5 is selected before the full definition/job/namespace is produced;
    KEEP_UNTIL_EXPIRY is an original execution input before the first decision.
    No existing approval, stop, intent, state or timing fact is mutated.
    """
    events = _exit_minutes(
        ((D("98.25"), D(104), D("98.50")),),
        source_ref="synthetic-original-partial-management-exit-minutes",
        first_volume=D(20),
        first_quote_volume=D(2020),
        first_taker_volume=D(10),
        first_taker_quote=D(1010),
    )
    boundary = events[-1]
    book = ReferenceBook(
        event_order_key(boundary),
        MarketFrame(
            2,
            boundary.available_ns,
            D("98.75"),
            D("98.50"),
            (LiquidityLevel(D("98.74"), D(100)),),
            (LiquidityLevel(D("98.76"), D(100)),),
        ),
        501,
    )
    entry = management_entry_case(
        future_events=(*events, *following_events),
        future_books=(book,),
        s_atr=D("2.5"),
        entry_print_price=D("103.00"),
        entry_print_quantity=D("10.001"),
        remainder_policy=RemainderPolicy.KEEP_UNTIL_EXPIRY,
        additional_financial_boundaries=2 * len(events) + 2 + additional_financial_boundaries,
        cancelled=cancelled,
        native_latency_ns=native_latency_ns,
    )
    assert entry.runner.finance is not None
    state = entry.runner.finance.management_state(Profile.BASE)
    assert state is not None
    assert state.quantity == D(".001")
    assert state.quantity < state.entry.approval.quantity
    assert state.stop == D(98)
    assert all(isinstance(event, BarClosed) and event.candle.low > state.stop for event in events)
    assert book.frame.mark_price > state.stop
    source = management_risk_source(entry)
    for event in ReplayLoop((events,), entry.runner.clock):
        entry.runner.ingest_replay_event(event, entry.completed)
    state = entry.runner.finance.management_state(Profile.BASE)
    assert state is not None
    assert state.entry_working
    assert state.quantity == D(".001")
    assert entry.runner.finance.management_state(Profile.STRESS) is None
    observation = entry.economics.exit_condition.observe(
        facts=entry.runner.facts,
        clock=entry.runner.clock,
        initial_fill_ref=state.first_fill_sha256,
        initial_fill_ns=state.first_fill.utc_ns,
    )
    assert observation.channel is Tri.TRUE
    assert not observation.time_reached
    produced = management_intents_of_exit(state, observation, trigger_ref=boundary.digest())
    decisions = tuple(
        evaluate_management(original, source, entry.runner, boundary, completed=entry.completed)
        for original in produced
    )
    return ManagementExitCase(entry, events, boundary, source, (observation,), produced, decisions)
