"""BT1 deterministic SplitMix64 counter streams, no host entropy or Python hash().

The uint64 mixer is Sebastiano Vigna's public-domain 2015 SplitMix implementation:
https://prng.di.unimi.it/splitmix.c (primary source observed 2026-10-27).
The stream namespace is engineering format v1: SHA256 of canonical
["lab-splitmix64-v1", seed, experiment, trial, purpose], first eight bytes big endian.
Counter zero is the first output after the standard increment, not the seed itself.
"""

import hashlib
from dataclasses import dataclass

from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_vocab import MAX_REF_CHARS, UINT64_MAX

_INCREMENT = 0x9E3779B97F4A7C15
_MIX_FIRST = 0xBF58476D1CE4E5B9
_MIX_SECOND = 0x94D049BB133111EB
_SHIFT_FIRST = 30
_SHIFT_SECOND = 27
_SHIFT_LAST = 31
_WORD_BYTES = 8


def _uint64(value: int) -> None:
    if type(value) is not int or not 0 <= value <= UINT64_MAX:
        raise ValueError("SplitMix64 seed/counter must be a uint64")


@dataclass(slots=True)
class SplitMix64Stream:
    """Counter-addressable outputs; separate purposes never share a mutable cursor."""

    seed: int
    counter: int = 0

    def __post_init__(self) -> None:
        _uint64(self.seed)
        _uint64(self.counter)

    @classmethod
    def for_trial(
        cls, *, seed: int, experiment: str, trial: str, purpose: str
    ) -> "SplitMix64Stream":
        _uint64(seed)
        for text in (experiment, trial, purpose):
            if type(text) is not str or not 0 < len(text) <= MAX_REF_CHARS:
                raise ValueError("experiment, trial and purpose are explicit bounded text")
        digest = hashlib.sha256(
            canonical_bytes(["lab-splitmix64-v1", seed, experiment, trial, purpose])
        ).digest()
        return cls(int.from_bytes(digest[:_WORD_BYTES], "big"))

    def at(self, counter: int) -> int:
        """Read a counter without changing the stream or using ambient arithmetic state."""
        _uint64(self.seed)
        _uint64(counter)
        word = (self.seed + _INCREMENT * (counter + 1)) & UINT64_MAX
        word = ((word ^ (word >> _SHIFT_FIRST)) * _MIX_FIRST) & UINT64_MAX
        word = ((word ^ (word >> _SHIFT_SECOND)) * _MIX_SECOND) & UINT64_MAX
        return word ^ (word >> _SHIFT_LAST)

    def next_uint64(self) -> int:
        """Refuse exhaustion instead of silently repeating a counter."""
        _uint64(self.counter)
        result = self.at(self.counter)
        self.counter += 1
        return result
