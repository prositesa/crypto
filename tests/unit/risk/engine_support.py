"""Explicit one-coin R9 snapshots; no engine arithmetic supplies expected outcomes."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

from tests.safebox import samples
from tests.unit.risk.input_support import (
    LVA_ID,
    NOW_UTC_NS,
    make_inputs,
    make_position,
    make_vau,
)
from tests.unit.risk.support import TRADE_ID, make_intent, make_limits, make_method
from trader_domain.canonical_json import canonical_sha256
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import AuthorityKind as GuardAuthorityKind
from trader_domain.guard_wire import (
    AuthoritySide,
    CeilingView,
    GlobalSteps,
    GuardFacts,
    PositionFact,
    RegisteredAuthority,
    VenueGuardFacts,
    VenueSteps,
    decode,
)
from trader_domain.risk_book import BookTerms, RiskScope
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_evaluate import (
    DerivedInputs,
    EvaluationPolicy,
    GatePolicy,
    InstrumentDerived,
)
from trader_domain.risk_inputs import (
    BracketSource,
    CanarySource,
    CoinMappingFacts,
    CoinMatch,
    FundingSample,
    GuardLeverageBound,
    GuardOrigin,
    GuardSource,
    LiveAuthorization,
    RiskInputs,
    VenueActivationFacts,
    VenueStateName,
)
from trader_domain.risk_intent import LiveStage, RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import (
    AtrEstimate,
    CorrelationMatrix,
    CvarModel,
    ScenarioSet,
    VolEstimate,
    VolQuality,
)
from trader_domain.venues import VenueId
from trader_safebox import wire

D = Decimal
type EngineCase = tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy
]


def entry_case() -> tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy
]:
    """A small request on a fully described virtual wallet, below every account cap."""
    intent = make_intent(
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        sizing={"basis": "RISK_FRACTION", "value": "0.00015"},
    )
    inputs, limits, method = make_inputs(), make_limits(), make_method()
    inputs = mapped_inputs(inputs)
    spec = inputs.instruments[0]
    moves = {("BTC", side): D("0.3") for side in (PositionDirection.LONG, PositionDirection.SHORT)}
    terms = BookTerms(
        max_account_age_ns=10_000_000_000,
        max_price_age_ns=10_000_000_000,
        stress_moves=moves,
        clusters=(("BTC",),),
    )
    scenarios = ScenarioSet(
        coins=("BTC",),
        days=(1, 2),
        moves=((D("-0.01"),), (D("0.01"),)),
        sigmas={"BTC": D("0.005")},
        short_history=(),
    )
    matrix = CorrelationMatrix(coins=("BTC",), groups={"BTC": "CRYPTO"}, values={})
    derived = DerivedInputs(
        instruments=(
            InstrumentDerived(
                key=spec.key,
                volatility=VolEstimate(
                    coin="BTC",
                    quality=VolQuality.OK,
                    sigma_now=D("0.005"),
                    sigma_ref=D("0.005"),
                    sigma_1h=D("0.005"),
                    sigma_1d=D("0.005"),
                    sigma_floor=D("0.005"),
                    floored=False,
                    readings=720,
                ),
                atr=AtrEstimate(quality=VolQuality.OK, atr=D(100), bars=20),
            ),
        ),
        cvar_model=CvarModel(scenarios=scenarios, matrix=matrix, method=method),
        scenario_set_hash=scenarios.scenario_set_hash,
        stress_moves=moves,
    )
    ceiling = decode(CeilingView, wire.encode(samples.ceiling_view()))
    snapshot, origin = paper_guard_snapshot(
        PaperAccount(
            book=RiskBook.PAPER,
            venues=(
                PaperVenueAccount(
                    venue=VenueId.BINANCE,
                    pools=(
                        PaperPool(
                            pool_id="USDT",
                            wallet_balance=D(10_000),
                            margin_balance=D(10_000),
                            usd_price=D(1),
                        ),
                    ),
                    positions=(),
                    pending_entries=(),
                    day_start_equity_usd=D(10_000),
                    hwm_nav=D(1),
                    nav_units=D(10_000),
                    reference_capital_usd=D(10_000),
                    fast_realized_pnl_usd=D(0),
                    realized_day_pnl_usd=D(0),
                    total_hwm_nav=D(1),
                ),
            ),
            as_of_ns=NOW_UTC_NS,
            facts_seq=1,
        ),
        ceiling,
        PaperSteps(
            venues={
                VenueId.BINANCE: VenueSteps(
                    risk_per_trade=D("0.005"),
                    daily_loss=D("0.1"),
                    drawdown=D("0.15"),
                    last_up_ns=None,
                )
            },
            fast=GlobalSteps(fast=D("0.02"), last_up_ns=None),
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    policy = EvaluationPolicy(
        method=method,
        book_terms=terms,
        intent_ttl_ns=60_000_000_000,
        verdict_max_age_ns=5_000_000_000,
        max_guard_age_ns=3_000_000_000,
        authority_margin_ns=2_000_000_000,
        stop_slippage_bps=D(0),
        entry_slippage_bps=D(20),
        funding_intervals=3,
        funding=(
            FundingSample(
                symbol=spec.symbol,
                venue=spec.venue,
                predicted_rate=D(0),
                last_rate=D(0),
                as_of_utc_ns=NOW_UTC_NS,
            ),
        ),
        live_stage=LiveStage.FULL,
        reference_equity=None,
        gate_codes=(),
        downward_multipliers=(),
        ceiling=ceiling,
        guard=snapshot,
        guard_origin=origin,
        gate_policy=test_gate_policy(),
        guard_leverage=GuardLeverageBound(
            symbol=spec.symbol,
            venue=spec.venue,
            m_eff=D("0.010"),
            bracket_sha256=canonical_sha256(inputs.brackets[0].model_dump()),
            max_leverage=50,
            as_of_utc_ns=NOW_UTC_NS,
        ),
        fence_margin=D("0.02"),
        fast=False,
        dry_run=False,
        reservation_id=None,
        venue_terms=None,
        engine_version="p4-r10",
    )
    current = RiskState.start(
        book=inputs.book,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(10_000),
        durable=False,
        now_ns=NOW_UTC_NS,
    )
    return intent, inputs, limits, current, derived, policy


def test_gate_policy() -> GatePolicy:
    """Explicit synthetic metadata ages; production settings remain producer inputs."""
    return GatePolicy(
        instrument_max_age_ns=120_000_000_000,
        depth_snapshot_max_age_ns=5_000_000_000,
        operating_max_age_ns=10_000_000_000,
        fee_max_age_ns=120_000_000_000,
        bracket_max_age_ns=120_000_000_000,
        schedule_max_age_ns=120_000_000_000,
        integrity_enabled=False,
        integrity_max_age_ns=None,
    )


def mapped_inputs(inputs: RiskInputs) -> RiskInputs:
    """Fixture-only explicit identity mappings for these synthetic one-unit contracts."""
    return inputs.model_copy(
        update={
            "coin_mappings": tuple(
                CoinMappingFacts(
                    venue=spec.venue,
                    symbol=spec.symbol,
                    match=CoinMatch.MATCHED,
                    coin=spec.base_asset,
                    multiplier=D(1),
                    reference_symbol=f"{spec.base_asset}USDT",
                    as_of_ms=inputs.now_utc_ns // 1_000_000,
                )
                for spec in inputs.instruments
            )
        }
    )


def without_guard(policy: EvaluationPolicy) -> EvaluationPolicy:
    return replace(policy, guard=None, guard_leverage=None)


def management_case() -> tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy
]:
    """An existing fully funded .001 BTC long with a proposed wider stop."""
    entry, inputs, limits, state, derived, policy = entry_case()
    held = make_position(
        quantity=D("0.001"), leverage=1, isolated_wallet=D("82.76"), stop_price=D(82000)
    )
    account = inputs.accounts[0].model_copy(update={"positions": (held,)})
    inputs = inputs.model_copy(update={"accounts": (account,)})
    intent = make_intent(
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        action="MOVE_PROTECTION",
        trade_ref=TRADE_ID,
        order_kind=None,
        entry_price=None,
        time_in_force=None,
        sizing=None,
        invalidation_price=None,
        leverage_request=None,
        margin_type_pref=None,
    )
    assert policy.guard is not None
    if not isinstance(policy.guard, GuardFacts):
        raise TypeError("the original management fixture requires legacy wire guard facts")
    venue = policy.guard.venues[VenueId.BINANCE]
    venue = replace(
        venue,
        positions=(
            PositionFact(
                symbol=entry.symbol,
                s_star=D(82000),
                whole_cover=True,
                x_pos_usd=D(1),
                f_next_usd=D(0),
            ),
        ),
        leverage_in_force={entry.symbol: 1},
    )
    snapshot = replace(policy.guard, venues={VenueId.BINANCE: venue}, open_count=1)
    return intent, inputs, limits, state, derived, replace(policy, guard=snapshot)


def registered_for(intent: TradeIntent, **changes: Any) -> RegisteredAuthority:
    """The registered, attested row (AMD8 M2) that matches every authority field of ``intent``,
    with ``changes``. The guard has no kind for the lab's assumed arming: it is an ARMING (H-5)."""
    scope, kind = intent.authority_scope, intent.authority_kind
    until = intent.authority_valid_until_utc_ns
    assert scope is not None
    assert kind is not None
    assert until is not None
    members = (
        *scope.symbols,
        *(symbol for cluster in scope.clusters for symbol in cluster.symbols),
    )
    row = RegisteredAuthority(
        kind={
            "PLAN": GuardAuthorityKind.PLAN,
            "ARMING": GuardAuthorityKind.ARMING,
            "LAB_ASSUMED_ARMED": GuardAuthorityKind.ARMING,
        }[kind.value],
        symbols=tuple(dict.fromkeys(members)),
        families=scope.families,
        excluded_symbols=scope.excluded_symbols,
        exclude_venues=(),
        sides=tuple(AuthoritySide(side.value) for side in scope.sides),
        size_factor=D(1),
        valid_until_utc_ns=until,
    )
    return replace(row, **changes)


def on_book(case: EngineCase, book: RiskBook) -> EngineCase:
    """``case`` (a virtual PAPER case of the Binance venue) moved to ``book``.

    A virtual book keeps its virtual-account guard snapshot; only the book moves. LIVE is a
    consented, activated venue over quiet safe-box facts with ample headroom, which keep the case's
    registry, position facts, leverage in force and open count; the bracket becomes a signed read.
    """
    intent, inputs, limits, state, derived, policy = case
    guard, origin, bound = policy.guard, policy.guard_origin, policy.guard_leverage
    assert guard is not None
    assert origin is not None
    assert bound is not None
    current = RiskState.start(
        book=book,
        scope=state.scope,
        equity=state.ledger.equity,
        durable=state.durable,
        now_ns=state.last_observed_ns,
    )
    intent = intent.model_copy(update={"book": book})
    if book is not RiskBook.LIVE:
        policy = replace(policy, guard_origin=origin.model_copy(update={"book": book}))
        return intent, inputs.model_copy(update={"book": book}), limits, current, derived, policy
    ceiling = policy.ceiling
    assert ceiling is not None
    virtual = guard.venues[VenueId.BINANCE]
    table = inputs.brackets[0].model_copy(
        update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": inputs.now_utc_ns}
    )
    facts = replace(
        decode(VenueGuardFacts, wire.encode(samples.venue_guard_facts(quiet=True))),
        equity_guard_usd=D(10_000),
        day_start_equity_usd=D(10_000),
        hwm_nav=D(1),
        nav_units=D(10_000),
        headroom_daily_usd=D(1000),
        headroom_drawdown_usd=D(1500),
        headroom_fast_usd=D(200),
        funding_reserve_usd=D(0),
        permission_read_at_ns=inputs.now_utc_ns,
        positions=virtual.positions,
        leverage_in_force=virtual.leverage_in_force,
    )
    snapshot = replace(
        decode(GuardFacts, wire.encode(samples.guard_facts())),
        venues={VenueId.BINANCE: facts},
        headroom_total_usd=D(4000),
        headroom_fast_total_usd=D(200),
        open_count=guard.open_count,
        human_resumes=(),
        registered_authorities=dict(guard.registered_authorities),
        gap_exposure_usd=D(0),
        headroom_gap_usd=D(4000),
        release_suspect=None,
        ceiling_set_sha256=ceiling.sha256,
        consent_id=LVA_ID,
        facts_seq=guard.facts_seq,
        as_of_ns=inputs.now_utc_ns,
    )
    policy = replace(
        policy,
        guard=snapshot,
        guard_origin=GuardOrigin(
            book=RiskBook.LIVE,
            source=GuardSource.SBOX_CLIENT,
            virtual_account_hash=None,
            canary_source=CanarySource.SBOX_LAST,
            canary_other_venues=None,
        ),
        guard_leverage=bound.model_copy(
            update={"bracket_sha256": canonical_sha256(table.model_dump())}
        ),
    )
    inputs = inputs.model_copy(
        update={
            "book": RiskBook.LIVE,
            "brackets": (table, *inputs.brackets[1:]),
            "venue_operating": tuple(
                row.model_copy(update={"live_lock_passed": True}) for row in inputs.venue_operating
            ),
            "venue_activations": (
                VenueActivationFacts(
                    venue_id=VenueId.BINANCE,
                    state=VenueStateName.ACTIVE,
                    as_of_utc_ns=inputs.now_utc_ns,
                ),
            ),
            "live_authorization": LiveAuthorization(
                confirmation_id=LVA_ID,
                limit_set_hash=ceiling.sha256,
                stage=LiveStage.FULL,
                confirmed_utc_ns=inputs.now_utc_ns,
            ),
            "venue_authorizations": (make_vau(limit_set_hash=ceiling.sha256),),
        }
    )
    return intent, inputs, limits, current, derived, policy
