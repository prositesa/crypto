"""Real Phase3 aggregates projected as keyed R10 quality facts."""

from collections.abc import Mapping
from dataclasses import replace

from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import NOW, make_global, verdict
from tests.unit.risk.family_support import FamilyCase
from trader_domain.contract_family import ContractRecord
from trader_domain.market_quality import (
    SYMBOL_KINDS,
    Admission,
    DataState,
    GlobalState,
    GlobalVerdict,
    InputKind,
    SymbolRequirements,
    aggregate_symbol,
)
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import GlobalQuality, RiskInputs, SymbolQuality
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval


def approved_case(case: FamilyCase) -> GateAnswer:
    """Prove every gate and the full verifier-backed positive control are open."""
    intent, inputs, limits, state, _, policy = case
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert report.open, report.codes
    assert report.codes == ()
    answer = evaluate(*case)
    assert answer.verdict.decision in {
        VerdictDecision.APPROVED,
        VerdictDecision.APPROVED_CLIPPED,
    }, answer.verdict.reason_codes
    assert answer.approval is not None
    assert answer.protection_approval is None
    assert verify_approval(*case, answer)
    return answer


def global_verdict(state: GlobalState, *, monotonic_ns: int = NOW) -> GlobalVerdict:
    """Select real global input facts, including a NO_TRADE without a symbol floor."""
    if state is GlobalState.OK:
        return make_global(now=monotonic_ns)
    if state is GlobalState.DEGRADED:
        return make_global(verdict(InputKind.LOOP_LAG, DataState.LAGGING), now=monotonic_ns)
    if state is GlobalState.NO_TRADE:
        return make_global(verdict(InputKind.RECONNECTS, DataState.STALE), now=monotonic_ns)
    if state is GlobalState.UNKNOWN:
        return make_global(verdict(InputKind.RESUME, DataState.UNKNOWN), now=monotonic_ns)
    raise AssertionError("every GlobalState needs explicit raw facts")


def projected_quality(  # noqa: PLR0913 - each independent gate fact is explicit at the call site
    *,
    judged_utc_ns: int,
    record: ContractRecord | None = None,
    states: Mapping[InputKind, DataState] | None = None,
    global_state: GlobalState = GlobalState.OK,
    global_override: GlobalVerdict | None = None,
    admission: Admission = Admission.SCORED,
    provisional: bool = False,
    book_judged: bool = True,
    candles_judged: bool = True,
    omit: tuple[InputKind, ...] = (),
    forged_gate_open: bool | None = None,
) -> tuple[SymbolQuality, GlobalQuality]:
    """Project an actual aggregate, with an explicitly named adversarial flag override.

    judged_utc_ns belongs to the aggregate's original judgment moment, not the
    eventual risk evaluation moment. The paired monotonic judgment is fixed NOW;
    callers vary risk now or this projected UTC value for freshness boundaries.
    """
    chosen = make_record() if record is None else record
    wanted = {} if states is None else states
    feed = global_verdict(global_state) if global_override is None else global_override
    inputs = [
        verdict(kind, wanted.get(kind, DataState.FRESH))
        for kind in SYMBOL_KINDS
        if kind not in omit
    ]
    aggregate = aggregate_symbol(
        chosen,
        admission,
        inputs,
        SymbolRequirements(book=book_judged, candles=candles_judged),
        None if provisional else feed,
        NOW,
    )
    if forged_gate_open is not None:
        aggregate = replace(aggregate, gate_open=forged_gate_open)
    return (
        SymbolQuality.of(aggregate, venue=chosen.venue, as_of_utc_ns=judged_utc_ns),
        GlobalQuality.of(feed, as_of_utc_ns=judged_utc_ns),
    )


def with_candidate_quality(
    inputs: RiskInputs,
    symbol: SymbolQuality,
    feed: GlobalQuality,
) -> RiskInputs:
    """Replace matching keyed facts without accidentally replacing another segment."""
    assert any(market.key == symbol.key for market in inputs.markets)
    return inputs.model_copy(
        update={
            "global_quality": feed,
            "markets": tuple(
                market.model_copy(update={"quality": symbol})
                if market.key == symbol.key
                else market
                for market in inputs.markets
            ),
        }
    )
