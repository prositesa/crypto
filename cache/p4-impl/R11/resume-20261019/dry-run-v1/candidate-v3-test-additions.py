"""Append-only test proposal for candidate-v2/test_engine_app.py; NOT EXECUTED.

Move the imports below to the target's import block when adopting this proposal.
The names Source, FamilyCase, _world, _witness, _preview, _unchanged, D,
APPROVED, evaluate, verify_approval, PreviewPacket, GateAnswer, RiskCode,
VerdictDecision, dataclass, replace, pytest and Any come from that target.

These tests reuse the original arithmetic fixture's explicit synthetic historical
bars and actual unchanged derive_inputs computation. Constructing NativeStageA
here does not prove native acquisition, live chronology, currentness, source
custody, complete admission or an executable trading approval. Existing native
collector tests establish their own separately bounded claims.
"""

from tests.unit.risk import test_stage_a as stage_a_fixtures
from trader.risk.inputs import NativeStageA
from trader.risk.stage_a import DecisionBars
from trader_domain.candles import Timeframe
from trader_domain.risk_evaluate import DerivedInputs, derive_inputs


# Re-export the existing pytest fixture under an unambiguous local name. Its
# module-scoped 2160-hour/400-day BTC+ETH originals are computed once and reused.
stage_a_original = stage_a_fixtures.original


@dataclass(frozen=True, slots=True)
class _HistoricalAssociation:
    original: stage_a_fixtures._Fixture
    retained: NativeStageA
    alternate: DerivedInputs


@pytest.fixture(scope="module")
def historical_association(stage_a_original: stage_a_fixtures._Fixture) -> _HistoricalAssociation:
    """Keep real derived values from the existing explicit historical originals."""
    original = stage_a_original
    case = original.case
    references = tuple((row.key, row.key) for row in original.series)
    actual = derive_inputs(
        original.series,
        decision_bars=original.decision_bars,
        timeframe=Timeframe.H1,
        clock=original.bar_clock,
        method=case[5].method,
        instrument_references=dict(references),
    )
    assert actual == case[4]
    retained = NativeStageA(
        series=original.series,
        decision_bars=tuple(
            DecisionBars(key=key, bars=bars) for key, bars in original.decision_bars.items()
        ),
        instrument_references=references,
        mappings=case[1].coin_mappings,
        bar_clock=original.bar_clock,
        timeframe=Timeframe.H1,
        method=case[5].method,
        derived=actual,
        now_utc_ns=case[1].now_utc_ns,
    )
    # A second genuine computation changes only the original BTC decision-bar
    # ranges. It is not an invented DerivedInputs/hash or a patched calculator.
    decision = dict(original.decision_bars)
    key = original.series[0].key
    decision[key] = tuple(replace(bar, high=bar.high + D(".02")) for bar in decision[key])
    alternate = derive_inputs(
        original.series,
        decision_bars=decision,
        timeframe=Timeframe.H1,
        clock=original.bar_clock,
        method=case[5].method,
        instrument_references=dict(references),
    )
    assert alternate.derived_hash != actual.derived_hash
    assert alternate.cvar_model == actual.cvar_model
    assert alternate.scenario_set_hash == actual.scenario_set_hash
    assert alternate.instrument(key) is not None
    assert actual.instrument(key) is not None
    assert alternate.instrument(key) != actual.instrument(key)
    return _HistoricalAssociation(original, retained, alternate)


@pytest.mark.parametrize("separate_derived", [False, True])
def test_optional_stage_a_retains_real_historical_preview_math_without_authority(
    historical_association: _HistoricalAssociation,
    *,
    separate_derived: bool,
) -> None:
    """A valid association uses original math and still returns no executable object."""
    original, retained = historical_association.original, historical_association.retained
    case = original.case
    baseline = evaluate(*case)
    assert baseline.approval is not None
    assert verify_approval(*case, baseline)
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    source = Source(
        case,
        change=lambda packet: replace(
            packet, stage_a=retained, derived=case[4] if separate_derived else None
        ),
    )
    answer = _preview(repository, source, case[0])
    assert answer.verdict.decision in APPROVED
    assert answer.verdict.derived_hash == retained.derived.derived_hash == case[4].derived_hash
    omitted = {"dry_run", "reservation_id", "policy_hash"}
    assert answer.verdict.model_dump(exclude=omitted) == baseline.verdict.model_dump(
        exclude=omitted
    )
    assert source.calls == 1
    _unchanged(before, repository, clock, time_source)


@pytest.mark.parametrize(
    "mismatch", ["now", "timeframe", "method", "mapping-missing", "mapping-content", "derived"]
)
def test_optional_stage_a_rejects_misassociated_originals_before_kernel_evaluation(
    historical_association: _HistoricalAssociation,
    mismatch: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Change one actual packet association, with a positive control from the same originals."""
    original, retained = historical_association.original, historical_association.retained
    case = original.case
    baseline = evaluate(*case)
    assert baseline.approval is not None
    assert verify_approval(*case, baseline)
    repository, clock, time_source = _world(case)
    before = _witness(repository, clock, time_source)
    calls: list[object] = []
    actual_evaluate = evaluate

    def observed(*args: Any, **kwargs: Any) -> GateAnswer:
        calls.append(args)
        return actual_evaluate(*args, **kwargs)

    def changed(packet: PreviewPacket) -> PreviewPacket:
        stage = retained
        inputs = packet.inputs
        derived = packet.derived
        if mismatch == "now":
            stage = replace(stage, now_utc_ns=retained.now_utc_ns + 1)
        elif mismatch == "timeframe":
            stage = replace(stage, timeframe=Timeframe.M15)
        elif mismatch == "method":
            # The original helper changes only kelly_recent_trades. Even a
            # method difference inactive in these statistics cannot disappear.
            stage = replace(stage, method=stage_a_fixtures._inactive_method(original))
        elif mismatch in {"mapping-missing", "mapping-content"}:
            # ETH is retained in Stage A but unused by this BTC-only flat book.
            # Omitting/changing it would not be caught just by entry-key gates.
            key = retained.mappings[-1].key
            rows = tuple(
                row.model_copy(update={"multiplier": D(10)}) if row.key == key else row
                for row in inputs.coin_mappings
                if not (mismatch == "mapping-missing" and row.key == key)
            )
            inputs = inputs.model_copy(update={"coin_mappings": rows})
        else:
            assert mismatch == "derived"
            derived = historical_association.alternate
        return replace(packet, inputs=inputs, stage_a=stage, derived=derived)

    monkeypatch.setattr(app, "evaluate", observed)
    source = Source(case, change=changed)
    answer = _preview(repository, source, case[0])
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.verdict.derived_hash is None
    assert answer.verdict.gates is not None
    assert any("DRY_RUN_FAULT/evaluation" in note for note in answer.verdict.gates.notes)
    assert calls == []
    assert source.calls == 1
    _unchanged(before, repository, clock, time_source)
