"""BT1 published uint64 mixer vectors and explicit trial/purpose streams."""

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.lab_vocab import UINT64_MAX

GOLDEN_ZERO = (
    0xE220A8397B1DCDAF,
    0x6E789E6AA1B965F4,
    0x06C45D188009454F,
    0xF88BB8A8724C81EC,
    0x1B39896A51A8749B,
    0x53CB9F0C747EA2EA,
)


def test_splitmix64_published_mixer_has_literal_seed_zero_vectors() -> None:
    stream = SplitMix64Stream(0)
    assert tuple(stream.next_uint64() for _ in GOLDEN_ZERO) == GOLDEN_ZERO
    assert tuple(stream.at(index) for index in range(len(GOLDEN_ZERO))) == GOLDEN_ZERO


@given(st.integers(min_value=0, max_value=UINT64_MAX), st.integers(min_value=0, max_value=32))
@settings(max_examples=30)
def test_counter_addressing_matches_sequential_stream_without_consuming_it(
    seed: int, counter: int
) -> None:
    stream = SplitMix64Stream(seed)
    sequential = [stream.next_uint64() for _ in range(counter + 1)]
    old_cursor = stream.counter
    assert stream.at(counter) == sequential[-1]
    assert stream.counter == old_cursor


@pytest.mark.parametrize("bad", [True, -1, 1 << 64, 0.0, "0"])
def test_invalid_seed_or_counter_never_coerces(bad: Any) -> None:
    with pytest.raises(ValueError, match="uint64"):
        SplitMix64Stream(bad)
    with pytest.raises(ValueError, match="uint64"):
        SplitMix64Stream(0).at(bad)


def test_streams_are_stable_and_separated_by_every_explicit_namespace_component() -> None:
    base: dict[str, Any] = {"seed": 7, "experiment": "e", "trial": "t", "purpose": "fills"}
    expected = SplitMix64Stream.for_trial(**base).at(0)
    assert expected == SplitMix64Stream.for_trial(**base).at(0)
    assert all(
        SplitMix64Stream.for_trial(**{**base, key: value}).at(0) != expected
        for key, value in (
            ("seed", 8),
            ("experiment", "other"),
            ("trial", "other"),
            ("purpose", "latency"),
        )
    )


def test_maximum_counter_emits_once_then_refuses_repetition() -> None:
    stream = SplitMix64Stream(UINT64_MAX, UINT64_MAX)
    assert stream.next_uint64() == stream.at(UINT64_MAX)
    with pytest.raises(ValueError, match="uint64"):
        stream.next_uint64()
