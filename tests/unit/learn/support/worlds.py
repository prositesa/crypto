"""Seeded synthetic dimensionless R worlds, never measured trade or account evidence.

Only tests use NormalDist/float to draw Gaussian worlds. Product arithmetic is Decimal.
Entropy comes solely from the existing tested SplitMix64 streams. No Python random/state.
"""

from collections.abc import Iterator
from decimal import Decimal
from math import sqrt
from statistics import NormalDist

from trader_domain.lab_rng import SplitMix64Stream

D = Decimal
_ZERO = D(0)
_ONE = D(1)
_NORMAL = NormalDist()
_MANTISSA_BITS = 53
_SHIFT_BITS = 64 - _MANTISSA_BITS
_DENOMINATOR = (1 << _MANTISSA_BITS) + 2


def gaussian(
    seed: int, *, trial: str, mean: Decimal = _ZERO, sd: Decimal = _ONE
) -> Iterator[Decimal]:
    stream = SplitMix64Stream.for_trial(
        seed=seed, experiment="LE1-worlds-v1", trial=trial, purpose="gaussian"
    )
    location, scale = float(mean), float(sd)
    while True:
        u = ((stream.next_uint64() >> _SHIFT_BITS) + 1) / _DENOMINATOR
        yield D(str(location + scale * _NORMAL.inv_cdf(u)))


def null_x(seed: int, *, trial: str) -> Iterator[Decimal]:
    for value in gaussian(seed, trial=trial, sd=D("1.3")):
        # Independent of product winsor; deleting the product clamp cannot fix this oracle.
        yield (max(D(-3), min(D(3), value)) + 3) / 6


def clustered(
    seed: int, *, groups: int, per_group: int, correlation: Decimal
) -> tuple[tuple[Decimal, ...], tuple[str, ...]]:
    common = gaussian(seed, trial="cluster-common")
    noise = gaussian(seed, trial="cluster-independent")
    shared = sqrt(float(correlation))
    individual = sqrt(1 - float(correlation))
    values: list[Decimal] = []
    labels: list[str] = []
    for group in range(groups):
        factor = float(next(common))
        for _ in range(per_group):
            values.append(D(str(shared * factor + individual * float(next(noise)))))
            labels.append(f"cluster-{group:04d}")
    return tuple(values), tuple(labels)
