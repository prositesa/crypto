"""Learning property file1/3; uses the repository's profile, no per-file example limit."""

from decimal import Decimal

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


@given(st.integers(min_value=-1_000_000, max_value=1_000_000))
def test_single_observation_cannot_cross_clipped_cusum(value: int) -> None:
    state = CusumState.register(mu_ref=D("0.1"), mu_bad=D("-0.05"), sigma_ref=D("1.3"), arl0=D(600))
    assert state.update(D(value)).alarm is False


@given(st.lists(st.integers(min_value=0, max_value=1000), max_size=30))
def test_eb_e_process_is_nonnegative_for_every_bounded_prefix(values: list[int]) -> None:
    state = EbEProcess(alpha=D("0.05"))
    for value in values:
        state = state.update(D(value) / 1000)
        e_value = state.e_value()
        assert e_value is None or e_value >= 0
