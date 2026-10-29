"""Seeded synthetic dimensionless R worlds, never measured trade or account evidence.

Learning PLAN section 8 (Tests): entropy comes only from ``random.Random(seed).random()``, the
one method the Python ``random`` docs keep reproducible across versions for an integer seed.
Each (seed, trial, purpose) gets its own integer seed from SHA-256 of a fixed text, never from
Python ``hash()``. Only tests use NormalDist/float to draw Gaussian worlds; product arithmetic
stays Decimal, and every drawn value enters it as exact decimal text.
"""

import hashlib
import random
from collections.abc import Iterator
from decimal import Decimal
from math import sqrt
from statistics import NormalDist

D = Decimal
_ZERO = D(0)
_ONE = D(1)
_NORMAL = NormalDist()
_NAMESPACE = "LE1-worlds-v2"


def stream_seed(seed: int, *, trial: str, purpose: str) -> int:
    """An integer seed of 256 bits from the canonical text; hash randomisation cannot reach it."""
    if type(seed) is not int or seed < 0 or not trial or not purpose:
        raise ValueError("a world stream needs a nonnegative integer seed, a trial and a purpose")
    text = f"{_NAMESPACE}|{seed}|{trial}|{purpose}".encode()
    return int.from_bytes(hashlib.sha256(text).digest(), "big")


def uniform(seed: int, *, trial: str, purpose: str) -> Iterator[float]:
    """Open-interval uniforms: the rare exact 0.0 of ``random()`` is redrawn, never clamped."""
    source = random.Random(stream_seed(seed, trial=trial, purpose=purpose))  # noqa: S311 -- seeded synthetic test world, never a key or an id
    while True:
        value = source.random()
        if value > 0:
            yield value


def gaussian(
    seed: int, *, trial: str, mean: Decimal = _ZERO, sd: Decimal = _ONE
) -> Iterator[Decimal]:
    location, scale = float(mean), float(sd)
    for u in uniform(seed, trial=trial, purpose="gaussian"):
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
