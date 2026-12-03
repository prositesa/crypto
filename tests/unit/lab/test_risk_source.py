"""Causal native operands after a real fixture FIRE; no risk or financial approval.

The existing generated-case producer performs raw replay, FIRE and original intent
construction. Quotes, fees and observation times below are new explicit synthetic
captures, not retimed recorded packets. Risk snapshots carry original typed DATA;
constructor controls use disclosed opaque policy metadata, while wire controls
exercise the owner-released public operand codecs. Accounts, operating facts and
quality remain absent or UNKNOWN throughout.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.lab import FAMILY, KEY, make_filters, make_job
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_generated_intent import fresh_facts, generated_case, produce
from tests.unit.risk.engine_support import entry_case
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose
from trader_domain.exec_plan import RemainderPolicy
from trader_domain.lab_input import GeneratedExecutionSeed, RiskSourcePublication
from trader_domain.lab_spec import TimeWindow
from trader_domain.market_quality import DataState, GlobalState
from trader_domain.replay_events import FilterSnapshot, event_order_key
from trader_domain.replay_merge import ReplayClock, ReplayLoop
from trader_domain.risk_aggregate import AggregatePolicy
from trader_domain.risk_book import RiskScope
from trader_domain.risk_evaluate import AggregateContext, DerivedInputs, EvaluationPolicy
from trader_domain.risk_inputs import (
    FeeRates,
    GlobalQuality,
    LiquidityFacts,
    LiquiditySource,
    MarketFacts,
    MarkSample,
    OperatingFacts,
    RiskInputs,
    SymbolQuality,
    TopSample,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_limits import LockScope
from trader_domain.risk_replay import (
    decode_derived_inputs,
    decode_evaluation_policy,
    encode_derived_inputs,
    encode_evaluation_policy,
)
from trader_domain.risk_state import RiskObservation, RiskState
from trader_domain.settlement import SettlementLimits
from trader_domain.venue_models import VenueCapabilities, VenueScope
from trader_domain.venues import VenueId, venue_of
from trader_lab.risk_source import (
    CausalRiskSource,
    NativeRiskSnapshot,
    RiskSourceUnavailableError,
    decode_risk_publications,
    require_aggregate,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.unit.lab.test_generated_intent import GeneratedCase
    from trader_domain.replay_merge import OrderKey
    from trader_lab.generate import FreshKernelFacts, ProducedPlanIntent

type MissingQuote = Literal["market", "mark", "top"] | None


def captured_inputs(
    observed_ns: int,
    *,
    missing: MissingQuote = None,
    future_quote: Literal["mark", "top"] | None = None,
    future_ns: int | None = None,
) -> RiskInputs:
    """A synthetic original capture, preserving every timestamp supplied here."""
    mark_at = future_ns if future_quote == "mark" else observed_ns
    top_at = future_ns if future_quote == "top" else observed_ns
    assert mark_at is not None
    assert top_at is not None
    market = MarketFacts(
        symbol=KEY.symbol,
        venue=KEY.segment,
        mark=None
        if missing == "mark"
        else MarkSample(
            mark_price=Decimal("102.90"),
            index_price=Decimal("102.88"),
            funding_rate=None,
            next_funding_ms=0,
            as_of_utc_ns=mark_at,
        ),
        last_price=None,
        last_price_as_of_utc_ns=None,
        quality=SymbolQuality(
            symbol=KEY.symbol,
            venue=KEY.segment,
            state=DataState.UNKNOWN,
            excluded=False,
            provisional=True,
            gate_open=False,
            book_judged=False,
            ntc_codes=(),
            as_of_utc_ns=observed_ns,
        ),
        liquidity=LiquidityFacts(
            symbol=KEY.symbol,
            source=LiquiditySource.MARKET_VIEW,
            volume=None,
            top=None
            if missing == "top"
            else TopSample(
                best_bid=Decimal("102.98"),
                best_ask=Decimal("103.04"),
                as_of_utc_ns=top_at,
            ),
            depth=None,
            impact=None,
        ),
        series=None,
        sessions=None,
        sessions_as_of_utc_ns=None,
        integrity=None,
    )
    return RiskInputs(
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
            state=GlobalState.UNKNOWN, ntc_codes=(), as_of_utc_ns=observed_ns
        ),
        instruments=(),
        brackets=(),
        fees=(
            FeeRates(
                symbol=KEY.symbol,
                venue=KEY.segment,
                maker_rate=Decimal("0.0002"),
                taker_rate=Decimal("0.0005"),
                as_of_utc_ns=observed_ns,
            ),
        ),
        markets=() if missing == "market" else (market,),
        reservations=(),
        outcomes=(),
        live_authorization=None,
        venue_activations=(),
        coin_mappings=(),
    )


def execution_seed() -> GeneratedExecutionSeed:
    scope = VenueScope(book=RiskBook.BACKTEST, venue_id=venue_of(KEY.segment), segment=KEY.segment)
    return GeneratedExecutionSeed(
        source_ref="synthetic:original-risk-source-execution-config",
        scope=scope,
        capabilities=VenueCapabilities(scope=scope),
        max_slippage_bps=Decimal(5),
        gtd_s=900,
        gtx_ttl_s=1200,
        resting_allowed=False,
        remainder_policy=RemainderPolicy.CANCEL_AFTER_FIRST_FILL,
        protection_window_ns=1_000_000_000,
        attempt=1,
        slice=2,
        revision=3,
    )


def snapshot(
    case: GeneratedCase,
    produced: ProducedPlanIntent,
    *,
    inputs: RiskInputs,
    before_event: OrderKey,
    available_ns: int,
    source_ref: str,
    observation: RiskObservation | None = None,
) -> NativeRiskSnapshot:
    partial = fresh_facts(case, produced)
    # This test has no historical guard/funding producer. Preserve their UNKNOWN
    # absence rather than attaching the fixture's current guard to an older cut.
    policy = replace(partial.policy, guard=None, guard_origin=None, guard_leverage=None, funding=())
    publication = RiskSourcePublication(
        before_event=before_event,
        source_ref=source_ref,
        available_ns=available_ns,
        inputs_json=canonical_bytes(inputs.model_dump()).decode("ascii"),
        policy_json=canonical_bytes(
            {
                "fixture": "opaque metadata; typed partial policy is supplied directly",
                "original_policy_hash": policy.policy_hash,
            }
        ).decode("ascii"),
        observation_json=None
        if observation is None
        else canonical_bytes(observation.model_dump()).decode("ascii"),
        derived_json=None,
        aggregate_json=None,
    )
    return NativeRiskSnapshot(
        publication=publication,
        inputs=inputs,
        policy=policy,
        observation=observation,
        derived=None,
        aggregate=None,
    )


def original_snapshot(case: GeneratedCase, produced: ProducedPlanIntent) -> NativeRiskSnapshot:
    now = case.source.clock.now_utc_ns()
    return snapshot(
        case,
        produced,
        inputs=captured_inputs(now - 2 * NS_PER_MS),
        before_event=case.fire.projection.replay_boundary,
        available_ns=now - NS_PER_MS,
        source_ref="synthetic:original-quote-publication",
    )


def source(
    case: GeneratedCase,
    snapshots: tuple[NativeRiskSnapshot, ...],
    *,
    max_publications: int = 3,
    max_publication_bytes: int = 1_048_576,
    checkpoint: Callable[[], None] = lambda: None,
) -> CausalRiskSource:
    return CausalRiskSource(
        case.source.job,
        case.limits,
        execution_seed(),
        snapshots,
        max_publications=max_publications,
        max_publication_bytes=max_publication_bytes,
        checkpoint=checkpoint,
    )


def current_facts(
    original: CausalRiskSource, case: GeneratedCase, produced: ProducedPlanIntent
) -> FreshKernelFacts:
    return original.facts(
        produced,
        case.source.clock,
        state=None,
        fill=None,
        statistics=None,
        deadline_mono_ns=PROCESSING_DEADLINE,
    )


def test_original_samples_keep_their_times_and_only_the_evaluation_clock_changes() -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    before = canonical_bytes(captured.inputs.model_dump())
    original = source(case, (captured,))
    facts = current_facts(original, case, produced)
    assert facts.inputs.now_utc_ns == case.source.clock.now_utc_ns()
    assert facts.inputs.now_utc_ns > captured.inputs.now_utc_ns
    assert facts.inputs.model_dump(exclude={"now_utc_ns"}) == captured.inputs.model_dump(
        exclude={"now_utc_ns"}
    )
    market = facts.inputs.market(KEY)
    assert market is not None
    assert market.mark is not None
    assert market.liquidity.top is not None
    observed_ns = case.source.clock.now_utc_ns() - 2 * NS_PER_MS
    assert market.mark.as_of_utc_ns == observed_ns
    assert market.liquidity.top.as_of_utc_ns == observed_ns
    assert market.quality.as_of_utc_ns == observed_ns
    assert facts.inputs.fees[0].as_of_utc_ns == observed_ns
    assert facts.inputs.operating.as_of_utc_ns == observed_ns
    assert facts.inputs.global_quality.as_of_utc_ns == observed_ns
    assert market.quality.state is DataState.UNKNOWN
    assert facts.inputs.global_quality.state is GlobalState.UNKNOWN
    assert facts.inputs.operating.db_ok is None
    assert facts.inputs.accounts == ()
    assert facts.policy is captured.policy
    assert facts.derived is None
    assert facts.aggregate is None
    assert facts.observation is None
    assert facts.state is None
    assert facts.fill is None
    assert facts.statistics is None
    assert facts.deadline_mono_ns == PROCESSING_DEADLINE
    assert canonical_bytes(captured.inputs.model_dump()) == before


def test_execution_facts_use_original_fire_mark_touch_and_explicit_replay_seed() -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    original = source(case, (captured,))
    facts = current_facts(original, case, produced)
    execution = facts.execution
    seed = execution_seed()
    assert execution.reference_price == Decimal("103.02")
    assert execution.reference_price == produced.seed.fire_ref_price
    assert execution.mark_price == Decimal("102.90")
    assert execution.best_opposite == Decimal("103.04")
    assert len({execution.reference_price, execution.mark_price, execution.best_opposite}) == 3
    assert execution.dispatch_key == DispatchKey(
        produced.intent.intent_id, DispatchPurpose.PRIMARY, 1, 2
    )
    assert execution.role is ClientIdRole.ENT
    assert execution.revision == 3
    assert execution.scope == seed.scope
    assert execution.capabilities == seed.capabilities
    assert execution.max_slippage_bps == Decimal(5)
    assert execution.gtd_s == 900
    assert execution.gtx_ttl_s == 1200
    assert not execution.resting_allowed
    assert execution.remainder_policy is RemainderPolicy.CANCEL_AFTER_FIRST_FILL
    assert execution.now_utc_ns == case.source.clock.now_utc_ns()
    assert execution.now_mono_ns == case.source.clock.monotonic_ns()
    assert execution.protection_deadline_mono_ns == (
        case.source.clock.monotonic_ns() + 1_000_000_000
    )


@pytest.mark.parametrize("future_coordinate", ["availability", "boundary"])
def test_future_publications_do_not_change_the_original_causal_prefix(
    future_coordinate: str,
) -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    now = case.source.clock.now_utc_ns()
    future = snapshot(
        case,
        produced,
        inputs=captured_inputs(now),
        before_event=case.fire.projection.replay_boundary
        if future_coordinate == "availability"
        else event_order_key(case.tail),
        available_ns=case.tail.available_ns if future_coordinate == "availability" else now,
        source_ref="synthetic:later-unrelated-publication",
    )
    prefix = source(case, (captured,))
    extended = source(case, (captured, future))
    boundary = produced.fire.projection.replay_boundary
    assert extended.at(boundary, now) is captured
    assert current_facts(extended, case, produced) == current_facts(prefix, case, produced)
    assert extended.at(event_order_key(case.tail), case.tail.available_ns) is future


def test_old_risk_observation_is_not_renewed_to_the_current_fire_clock() -> None:
    case = generated_case()
    produced = produce(case)
    now = case.source.clock.now_utc_ns()
    observation = RiskObservation(
        now_ns=now - NS_PER_MS,
        equity=Decimal(200),
        clock_usable=False,
        reconciled=False,
    )
    captured = snapshot(
        case,
        produced,
        inputs=captured_inputs(observation.now_ns),
        before_event=case.fire.projection.replay_boundary,
        available_ns=observation.now_ns,
        source_ref="synthetic:original-old-risk-observation",
        observation=observation,
    )
    before = canonical_bytes(observation.model_dump())
    with pytest.raises(
        RiskSourceUnavailableError, match="GENERATED_CURRENT_RISK_OBSERVATION_UNAVAILABLE"
    ):
        current_facts(source(case, (captured,)), case, produced)
    assert observation.now_ns == now - NS_PER_MS
    assert canonical_bytes(observation.model_dump()) == before


@pytest.mark.parametrize("missing", ["market", "mark", "top"])
def test_missing_original_native_quotes_refuse_instead_of_using_the_fire_price(
    missing: Literal["market", "mark", "top"],
) -> None:
    case = generated_case()
    produced = produce(case)
    now = case.source.clock.now_utc_ns()
    captured = snapshot(
        case,
        produced,
        inputs=captured_inputs(now - NS_PER_MS, missing=missing),
        before_event=case.fire.projection.replay_boundary,
        available_ns=now,
        source_ref="synthetic:missing-native-quote",
    )
    with pytest.raises(
        RiskSourceUnavailableError, match="GENERATED_NATIVE_MARK_OR_OPPOSITE_QUOTE_UNAVAILABLE"
    ):
        current_facts(source(case, (captured,)), case, produced)


@pytest.mark.parametrize("future_quote", ["mark", "top"])
def test_quote_capture_after_the_fire_is_not_yet_available(
    future_quote: Literal["mark", "top"],
) -> None:
    case = generated_case()
    produced = produce(case)
    now = case.source.clock.now_utc_ns()
    captured = snapshot(
        case,
        produced,
        inputs=captured_inputs(
            now - NS_PER_MS, future_quote=future_quote, future_ns=case.tail.available_ns
        ),
        before_event=case.fire.projection.replay_boundary,
        available_ns=now,
        source_ref="synthetic:quote-not-yet-captured",
    )
    with pytest.raises(
        RiskSourceUnavailableError, match="GENERATED_NATIVE_EXECUTION_QUOTE_NOT_YET_AVAILABLE"
    ):
        current_facts(source(case, (captured,)), case, produced)


def test_missing_original_publication_is_an_explicit_source_failure() -> None:
    case = generated_case()
    produced = produce(case)
    with pytest.raises(
        RiskSourceUnavailableError, match="GENERATED_RISK_PUBLICATION_UNAVAILABLE_AT_REPLAY_PREFIX"
    ):
        current_facts(source(case, (), max_publications=0, max_publication_bytes=0), case, produced)


def test_publication_count_and_bytes_have_independent_exact_admission_bounds() -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    later = snapshot(
        case,
        produced,
        inputs=captured_inputs(case.tail.available_ns),
        before_event=event_order_key(case.tail),
        available_ns=case.tail.available_ns,
        source_ref="synthetic:second-source-publication",
    )
    with pytest.raises(ValueError, match="publications exceed their admitted allocation"):
        source(case, (captured, later), max_publications=1)
    original_bytes = len(captured.publication.canonical_bytes())
    with pytest.raises(ValueError, match="publications exceed their byte allocation"):
        source(case, (captured,), max_publication_bytes=original_bytes - 1)
    admitted = source(case, (captured,), max_publications=1, max_publication_bytes=original_bytes)
    assert (
        admitted.at(case.fire.projection.replay_boundary, case.source.clock.now_utc_ns())
        is captured
    )


@pytest.mark.parametrize("stage", ["construction", "query"])
def test_original_checkpoint_failure_propagates_without_returning_facts(stage: str) -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    expired = stage == "construction"
    calls: list[None] = []
    failure = TimeoutError("synthetic original processing deadline expired")

    def checkpoint() -> None:
        calls.append(None)
        if expired:
            raise failure

    if stage == "construction":
        with pytest.raises(TimeoutError) as raised:
            source(case, (captured,), checkpoint=checkpoint)
    else:
        original = source(case, (captured,), checkpoint=checkpoint)
        expired = True
        with pytest.raises(TimeoutError) as raised:
            current_facts(original, case, produced)
    assert raised.value is failure
    assert calls


def original_wire_case() -> tuple[NativeRiskSnapshot, RiskSourcePublication]:
    """Capture complete native operands; synthetic state slots confer no approval."""
    case = generated_case()
    produced = produce(case)
    original = original_snapshot(case, produced)
    observed_ns = original.inputs.now_utc_ns
    _intent, _inputs, _limits, _state, derived, _policy = entry_case()
    policy = replace(
        original.policy,
        settlement_limits=SettlementLimits(
            max_usdt_usd_basis=Decimal("0.01"),
            two_leg_max_basis=Decimal("0.005"),
            quote_max_age_ms=2500,
            clear_s=60,
        ),
        settlement_total_loss_fraction=Decimal("0.6"),
    )
    observation = RiskObservation(
        now_ns=observed_ns,
        equity=Decimal(200),
        closed_equity=Decimal(190),
        flow=Decimal(3),
        reference_flow=Decimal(2),
        flow_id="synthetic:original-flow-observation",
        clock_usable=False,
        reconciled=False,
    )
    aggregate = AggregateContext(
        policy=AggregatePolicy(
            one_venue_per_underlying=True,
            lock_scope=LockScope.UNDERLYING,
            trading_enabled=dict.fromkeys(VenueId, False),
        ),
        venues=(VenueId.BINANCE,),
        states=tuple(
            RiskState.start(
                book=RiskBook.BACKTEST,
                scope=scope,
                equity=Decimal(200),
                durable=False,
                now_ns=observed_ns,
            )
            for scope in (RiskScope.aggregate(), RiskScope.of_venue(VenueId.BINANCE))
        ),
        manual=(),
        fast=None,
        pause_cleared=(),
    )
    expected = replace(
        original, policy=policy, observation=observation, derived=derived, aggregate=aggregate
    )
    publication = RiskSourcePublication.capture(
        before_event=original.publication.before_event,
        source_ref="synthetic:original-native-risk-wire-publication",
        available_ns=original.publication.available_ns,
        inputs=expected.inputs,
        policy=expected.policy,
        observation=expected.observation,
        derived=expected.derived,
        aggregate=expected.aggregate,
    )
    return expected, publication


def test_public_capture_retains_native_fields_and_defers_aggregate_state_to_its_owner() -> None:
    expected, publication = original_wire_case()
    (decoded,) = decode_risk_publications(
        (publication,),
        max_publications=1,
        max_publication_bytes=len(publication.canonical_bytes()),
        checkpoint=lambda: None,
    )
    assert decoded.publication == publication
    assert isinstance(decoded.inputs, RiskInputs)
    assert isinstance(decoded.policy, EvaluationPolicy)
    assert isinstance(decoded.observation, RiskObservation)
    assert isinstance(decoded.derived, DerivedInputs)
    assert decoded.aggregate is None
    assert decoded.inputs == expected.inputs
    assert decoded.policy == expected.policy
    assert decoded.observation == expected.observation
    assert decoded.inputs.now_utc_ns < publication.available_ns
    assert decoded.observation.now_ns == expected.inputs.now_utc_ns
    assert decoded.observation.reference_flow == Decimal(2)
    assert decoded.policy.guard is None
    assert decoded.policy.settlement_limits == expected.policy.settlement_limits
    assert decoded.policy.settlement_total_loss_fraction == Decimal("0.6")
    assert publication.policy_json.encode("ascii") == encode_evaluation_policy(expected.policy)
    assert decode_evaluation_policy(publication.policy_json.encode("ascii")) == expected.policy
    assert expected.derived is not None
    assert publication.derived_json is not None
    assert publication.derived_json.encode("ascii") == encode_derived_inputs(expected.derived)
    restored = decode_derived_inputs(publication.derived_json.encode("ascii"))
    assert restored.stress_moves == expected.derived.stress_moves
    assert decoded.derived.stress_moves == expected.derived.stress_moves
    assert decoded.derived.instruments == expected.derived.instruments
    assert decoded.derived.scenario_set_hash == expected.derived.scenario_set_hash
    assert encode_derived_inputs(decoded.derived) == encode_derived_inputs(expected.derived)
    assert decoded.derived.cvar_model.scenarios.moves == expected.derived.cvar_model.scenarios.moves
    assert decoded.derived.cvar_model.matrix.groups == expected.derived.cvar_model.matrix.groups
    assert expected.aggregate is not None
    assert publication.aggregate_json is not None
    assert publication.aggregate_json.encode("ascii") == canonical_bytes(
        expected.aggregate.to_record()
    )
    assert decoded.publication.aggregate_json == publication.aggregate_json
    raw = loads_strict(decoded.publication.aggregate_json.encode("ascii"))
    assert raw == loads_strict(canonical_bytes(expected.aggregate.to_record()))
    assert isinstance(raw, dict)
    states = raw["states"]
    assert isinstance(states, list)
    assert len(states) == 2
    assert all(
        isinstance(slot, dict) and slot["last_observed_ns"] == expected.inputs.now_utc_ns
        for slot in states
    )
    with pytest.raises(RiskSourceUnavailableError, match="AGGREGATE_FINANCIAL_OWNER_UNAVAILABLE"):
        require_aggregate(decoded)


def test_noncanonical_original_operand_json_is_refused_at_its_external_boundary() -> None:
    _expected, original = original_wire_case()
    for field in (
        "inputs_json",
        "policy_json",
        "observation_json",
        "derived_json",
        "aggregate_json",
    ):
        text = getattr(original, field)
        assert isinstance(text, str)
        publication = RiskSourcePublication.model_validate(
            original.model_dump() | {field: " " + text}
        )
        with pytest.raises(ValueError, match="original native source JSON is canonical"):
            decode_risk_publications(
                (publication,),
                max_publications=1,
                max_publication_bytes=len(publication.canonical_bytes()),
                checkpoint=lambda: None,
            )


def test_wire_count_and_first_document_bytes_refuse_before_native_json_parse() -> None:
    _expected, original = original_wire_case()
    # This generic transport allows opaque strings; native parsing this one
    # would fail. The independently exceeded allocations must refuse first.
    malformed = RiskSourcePublication.model_validate(original.model_dump() | {"inputs_json": "{"})
    with pytest.raises(ValueError, match="publication allocations are explicit and bounded"):
        decode_risk_publications(
            (malformed,),
            max_publications=0,
            max_publication_bytes=len(malformed.canonical_bytes()),
            checkpoint=lambda: None,
        )
    with pytest.raises(ValueError, match="publications exceed their byte allocation"):
        decode_risk_publications(
            (malformed,),
            max_publications=1,
            max_publication_bytes=len(malformed.canonical_bytes()) - 1,
            checkpoint=lambda: None,
        )


def query_snapshot_source(
    *, missing: MissingQuote, observation: RiskObservation | None
) -> tuple[CausalRiskSource, NativeRiskSnapshot, ReplayClock, OrderKey]:
    """A native non-FIRE event with independent synthetic risk captures, no intent/approval."""
    event = FilterSnapshot(
        exchange_ns=100 * NS_PER_MS,
        available_ns=100 * NS_PER_MS,
        key=KEY,
        family=FAMILY,
        epoch_id="synthetic-query-epoch",
        source_ref="synthetic-current-filter-event",
        seq=1,
        filters=make_filters(),
    )
    clock = ReplayClock(0)
    current = next(iter(ReplayLoop(((event,),), clock)))
    _intent, _inputs, limits, _state, _derived, policy = entry_case()
    # Only static native policy configuration is reused. Historical/live facts
    # stay absent, rather than being moved onto this independent synthetic cut.
    policy = replace(
        policy,
        guard=None,
        guard_origin=None,
        guard_leverage=None,
        ceiling=None,
        funding=(),
    )
    publication = RiskSourcePublication.capture(
        before_event=event_order_key(current),
        source_ref="synthetic-native-query-publication",
        available_ns=90 * NS_PER_MS,
        inputs=captured_inputs(90 * NS_PER_MS, missing=missing),
        policy=policy,
        observation=observation,
        derived=None,
        aggregate=None,
    )
    (captured,) = decode_risk_publications(
        (publication,),
        max_publications=1,
        max_publication_bytes=len(publication.canonical_bytes()),
        checkpoint=lambda: None,
    )
    template = make_job()
    context = type(template.context).model_validate(
        dict(template.context) | {"limit_set_hash": limits.content_hash}
    )
    experiment = type(template.experiment).model_validate(
        dict(template.experiment) | {"window": TimeWindow(start_ns=0, end_ns=300 * NS_PER_MS)}
    )
    job = type(template).model_validate(
        dict(template) | {"context": context, "experiment": experiment}
    )
    original = CausalRiskSource(
        job,
        limits,
        execution_seed(),
        (captured,),
        max_publications=1,
        max_publication_bytes=len(publication.canonical_bytes()),
        checkpoint=lambda: None,
    )
    return original, captured, clock, event_order_key(current)


@pytest.mark.parametrize("missing", ["market", "mark", "top"])
@pytest.mark.parametrize("incident", ["missing", "stale"])
def test_current_snapshot_keeps_missing_market_and_original_incident_visible(
    missing: Literal["market", "mark", "top"], incident: str
) -> None:
    observation = (
        None
        if incident == "missing"
        else RiskObservation(
            now_ns=90 * NS_PER_MS,
            equity=Decimal(200),
            clock_usable=False,
            reconciled=False,
            data_bad=True,
            no_brain=True,
            brain_delay=True,
        )
    )
    original, captured, clock, boundary = query_snapshot_source(
        missing=missing, observation=observation
    )

    current = original.current_snapshot(boundary, clock)

    assert current.inputs.now_utc_ns == 100 * NS_PER_MS
    assert captured.inputs.now_utc_ns == 90 * NS_PER_MS
    assert current.inputs.model_dump(exclude={"now_utc_ns"}) == captured.inputs.model_dump(
        exclude={"now_utc_ns"}
    )
    assert current.publication == captured.publication
    assert current.observation == observation
    if current.observation is not None:
        assert current.observation.now_ns == 90 * NS_PER_MS
        assert not current.observation.clock_usable
        assert not current.observation.reconciled
    market = current.inputs.market(KEY)
    if missing == "market":
        assert market is None
    else:
        assert market is not None
        if missing == "mark":
            assert market.mark is None
        else:
            assert market.liquidity.top is None
    assert current.policy == captured.policy
    assert current.policy.guard is None
    assert current.policy.funding == ()
    assert current.inputs.operating.as_of_utc_ns == 90 * NS_PER_MS
    assert current.inputs.operating.db_ok is None
    assert current.inputs.global_quality.state is GlobalState.UNKNOWN
    assert current.inputs.fees[0].as_of_utc_ns == 90 * NS_PER_MS
    assert current.inputs.accounts == ()
    assert current.derived is None
    assert current.aggregate is None


def test_current_snapshot_uses_original_causal_prefix_at_each_actual_nonfire_event() -> None:
    original, captured, clock, boundary = query_snapshot_source(missing="market", observation=None)
    later_event = FilterSnapshot(
        exchange_ns=200 * NS_PER_MS,
        available_ns=200 * NS_PER_MS,
        key=KEY,
        family=FAMILY,
        epoch_id="synthetic-query-epoch",
        source_ref="synthetic-later-filter-event",
        seq=2,
        filters=make_filters(),
    )
    publication = RiskSourcePublication.capture(
        before_event=event_order_key(later_event),
        source_ref="synthetic-later-query-publication",
        available_ns=190 * NS_PER_MS,
        inputs=captured_inputs(190 * NS_PER_MS, missing="market"),
        policy=captured.policy,
        observation=None,
        derived=None,
        aggregate=None,
    )
    (later,) = decode_risk_publications(
        (publication,),
        max_publications=1,
        max_publication_bytes=len(publication.canonical_bytes()),
        checkpoint=lambda: None,
    )
    extended = CausalRiskSource(
        original.job,
        original.limits,
        execution_seed(),
        (captured, later),
        max_publications=2,
        max_publication_bytes=len(captured.publication.canonical_bytes())
        + len(publication.canonical_bytes()),
        checkpoint=lambda: None,
    )

    first = extended.current_snapshot(boundary, clock)
    actual = next(iter(ReplayLoop(((later_event,),), clock)))
    second = extended.current_snapshot(event_order_key(actual), clock)

    assert first.publication == captured.publication
    assert first.inputs.now_utc_ns == 100 * NS_PER_MS
    assert second.publication == later.publication
    assert second.inputs.now_utc_ns == 200 * NS_PER_MS
    assert second.inputs.operating.as_of_utc_ns == 190 * NS_PER_MS
    assert first.observation is None
    assert second.observation is None


def test_entry_facts_reuse_the_same_query_snapshot_and_original_execution_builder() -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    original = source(case, (captured,))

    current = original.current_snapshot(case.fire.projection.replay_boundary, case.source.clock)
    facts = current_facts(original, case, produced)

    assert facts.inputs == current.inputs
    assert facts.policy == current.policy
    assert facts.observation == current.observation
    assert facts.derived == current.derived
    assert facts.aggregate == current.aggregate
    assert facts.execution.reference_price == Decimal("103.02")
    assert facts.execution.mark_price == Decimal("102.90")
    assert facts.execution.best_opposite == Decimal("103.04")
    assert facts.execution.role is ClientIdRole.ENT
    assert facts.execution.dispatch_key == DispatchKey(
        produced.intent.intent_id, DispatchPurpose.PRIMARY, 1, 2
    )


def test_selected_entry_aggregate_source_stays_unavailable_without_financial_owner() -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    expected, _ = original_wire_case()
    publication = RiskSourcePublication.capture(
        before_event=captured.publication.before_event,
        source_ref="synthetic-selected-original-aggregate-publication",
        available_ns=captured.publication.available_ns,
        inputs=captured.inputs,
        policy=captured.policy,
        observation=None,
        derived=None,
        aggregate=expected.aggregate,
    )
    (decoded,) = decode_risk_publications(
        (publication,),
        max_publications=1,
        max_publication_bytes=1_048_576,
        checkpoint=lambda: None,
    )
    original = source(case, (decoded,))
    assert (
        original.current_snapshot(
            case.fire.projection.replay_boundary, case.source.clock
        ).publication
        == publication
    )
    with pytest.raises(RiskSourceUnavailableError, match="AGGREGATE_FINANCIAL_OWNER_UNAVAILABLE"):
        current_facts(original, case, produced)
    assert decoded.aggregate is None
    assert decoded.publication.aggregate_json == publication.aggregate_json


@pytest.mark.parametrize("future_coordinate", ["availability", "boundary"])
def test_unselected_future_aggregate_does_not_refuse_the_current_entry_source(
    future_coordinate: str,
) -> None:
    case = generated_case()
    produced = produce(case)
    captured = original_snapshot(case, produced)
    expected, _ = original_wire_case()
    now = case.source.clock.now_utc_ns()
    earlier = RiskSourcePublication.capture(
        before_event=captured.publication.before_event,
        source_ref="synthetic-earlier-source-without-aggregate",
        available_ns=captured.publication.available_ns,
        inputs=captured.inputs,
        policy=captured.policy,
        observation=None,
        derived=None,
        aggregate=None,
    )
    future = RiskSourcePublication.capture(
        before_event=case.fire.projection.replay_boundary
        if future_coordinate == "availability"
        else event_order_key(case.tail),
        source_ref="synthetic-future-original-aggregate-publication",
        available_ns=case.tail.available_ns if future_coordinate == "availability" else now,
        inputs=captured_inputs(now),
        policy=captured.policy,
        observation=None,
        derived=None,
        aggregate=expected.aggregate,
    )
    earlier_snapshot, later_snapshot = decode_risk_publications(
        (earlier, future),
        max_publications=2,
        max_publication_bytes=1_048_576,
        checkpoint=lambda: None,
    )
    prefix = source(case, (earlier_snapshot,))
    extended = source(case, (earlier_snapshot, later_snapshot))
    assert current_facts(extended, case, produced) == current_facts(prefix, case, produced)
    selected_later = extended.at(event_order_key(case.tail), case.tail.available_ns)
    assert selected_later.publication == future
    assert selected_later.publication.aggregate_json == future.aggregate_json
    assert selected_later.aggregate is None
    with pytest.raises(RiskSourceUnavailableError, match="AGGREGATE_FINANCIAL_OWNER_UNAVAILABLE"):
        require_aggregate(selected_later)
