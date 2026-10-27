"""P12 BT7 properties; repository profile, separate from P14's three property files."""

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.lab_stats import CandidateBlocks, dsr, pbo_cscv

D = Decimal


@given(st.integers(min_value=2, max_value=100), st.integers(min_value=-20, max_value=30))
def test_dsr_never_increases_when_the_recorded_search_gets_larger(trials: int, signal: int) -> None:
    args = {"variance": D("0.01"), "effective_t": D(100), "skewness": D(0), "kurtosis": D(3)}
    first = dsr(D(signal) / 100, trials=trials, **args)
    later = dsr(D(signal) / 100, trials=trials + 1, **args)
    assert first is not None
    assert later is not None
    assert later.probability <= first.probability


@given(st.integers(min_value=0, max_value=100_000))
def test_symmetric_independent_null_ensemble_has_pbo_near_half(seed: int) -> None:
    stream = SplitMix64Stream(seed)
    probabilities = []
    for _ in range(32):
        rows = tuple(
            CandidateBlocks(
                candidate_ref=f"candidate-{j:02d}",
                scores=tuple(D(stream.next_uint64() % 2001 - 1000) / 1000 for _ in range(4)),
            )
            for j in range(16)
        )
        probabilities.append(
            pbo_cscv(rows, minimum_candidates=16, cash_dominance_max=D("0.5")).probability
        )
    average = sum(probabilities, D(0)) / len(probabilities)
    # Finite synthetic ensemble diagnostic, not confidence/false-positive calibration.
    assert D("0.25") < average < D("0.75")


@given(st.integers(min_value=0, max_value=100_000))
def test_planted_uniform_edge_beats_cash_and_noise_in_every_oos_half(seed: int) -> None:
    stream = SplitMix64Stream(seed)
    rows = tuple(
        CandidateBlocks(
            candidate_ref=f"noise-{j:02d}",
            scores=tuple(D(stream.next_uint64() % 2001 - 1000) / 1000 for _ in range(4)),
        )
        for j in range(15)
    )
    edge = CandidateBlocks(candidate_ref="planted", scores=(D(2),) * 4)
    estimate = pbo_cscv((*rows, edge), minimum_candidates=16, cash_dominance_max=D("0.5"))
    assert estimate.probability == 0
    assert estimate.cash_selection_share == 0
    assert all(fold.selected == "planted" for fold in estimate.folds)
