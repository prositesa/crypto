"""Portable floor8 controls; original command-to-floor integration is deferred."""

import pytest

from tests.safebox.vault.support import canary
from trader_safebox.vault.scrub import MIN_MASKED_BYTES, Masker
from trader_safebox.vault.secret import Secret

SENTENCE = "error: the value is shorter than 8 bytes; nothing was stored"


@pytest.mark.parametrize("length", range(MIN_MASKED_BYTES))
@pytest.mark.parametrize("character", ["e", " ", "7", "r"])
def test_a_value_below_the_floor_is_not_registered_whatever_its_type(
    character: str, length: int
) -> None:
    value = character * length
    candidates: list[bytes | bytearray | str | Secret] = [
        value,
        value.encode(),
        bytearray(value.encode()),
    ]
    if length:
        candidates.append(Secret.from_text(value))
    for candidate in candidates:
        masker = Masker()
        masker.add(candidate)
        assert masker.mask(SENTENCE) == SENTENCE


def test_a_multi_byte_value_is_counted_in_bytes() -> None:
    six_bytes = "€€"  # two characters, six bytes
    masker = Masker()
    masker.add(six_bytes)
    assert masker.mask(f"x{six_bytes}y") == f"x{six_bytes}y"


@pytest.mark.parametrize("character", ["e", "7", "x"])
def test_a_value_at_the_floor_is_still_masked(character: str) -> None:
    value = character * MIN_MASKED_BYTES
    masker = Masker()
    masker.add(value)
    assert masker.mask(f"a {value} b") == "a *** b"


def test_a_short_value_does_not_hide_the_long_one_registered_next_to_it() -> None:
    long_value = canary()
    masker = Masker()
    masker.add("e")
    masker.add(long_value)
    assert masker.mask(f"{SENTENCE} {long_value}") == f"{SENTENCE} ***"
