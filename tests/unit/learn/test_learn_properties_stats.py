"""Learning property file1/3; uses the repository's profile, no per-file example limit."""

from decimal import Decimal
from functools import cache

from hypothesis import given
from hypothesis import strategies as st

from trader_domain.learn_seq import CusumState, EbEProcess
from trader_domain.learn_stats import DecayedMoments, Observation

D = Decimal
DAY_NS = 86_400_000_000_000


@given(st.lists(st.integers(min_value=-3000, max_value=3000), min_size=1, max_size=20))
def test_equal_timestamp_batch_is_order_invariant_after_canonical_source_sort(
    values: list[int],
) -> None:
    items = tuple(
        Observation(1, f"sample-{index:04d}", D(value) / 1000) for index, value in enumerate(values)
    )
    original = DecayedMoments.build(
        items, now_ns=1, half_life_ns=DAY_NS, max_window_observations=30
    )
    reversed_state = DecayedMoments.build(
        reversed(items), now_ns=1, half_life_ns=DAY_NS, max_window_observations=30
    )
    assert original.snapshot() == reversed_state.snapshot()


# PLAN 5.3 design detectors at sigma 1.3R and mu_ref +0.10R: slow THROTTLE, slow OFF, fast OFF.
_DESIGN = ((D("-0.05"), D(600)), (D("-0.05"), D(2000)), (D("-0.5"), D(2000)))


@cache
def _registered(index: int, *, upper: bool, fir: bool) -> CusumState:
    mu_bad, arl0 = _DESIGN[index]
    return CusumState.register(
        mu_ref=D("0.1"), mu_bad=mu_bad, sigma_ref=D("1.3"), arl0=arl0, upper=upper, fir=fir
    )


@given(
    detector=st.sampled_from(range(len(_DESIGN))),
    upper=st.booleans(),
    fir=st.booleans(),
    value=st.integers(min_value=-10_000_000, max_value=10_000_000),
)
def test_single_observation_cannot_cross_any_clipped_design_cusum(
    detector: int, value: int, *, upper: bool, fir: bool
) -> None:
    # LE1 property "one observation never crosses ANY h": every design h, both sides, FIR or not.
    state = _registered(detector, upper=upper, fir=fir)
    assert state.update(D(value) / 1000).alarm is False


@given(st.lists(st.integers(min_value=0, max_value=1000), max_size=30))
def test_eb_e_process_is_nonnegative_for_every_bounded_prefix(values: list[int]) -> None:
    state = EbEProcess(alpha=D("0.05"))
    for value in values:
        state = state.update(D(value) / 1000)
        e_value = state.e_value()
        assert e_value is None or e_value >= 0
