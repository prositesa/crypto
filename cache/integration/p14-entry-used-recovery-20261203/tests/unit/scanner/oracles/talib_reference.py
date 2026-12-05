"""Actual TA-Lib C 0.6.4, used only by the scanner comparison tests.

The two public shared libraries and their parent-wheel/source/licence provenance
live in ../data/talib. No Python TA-Lib extension, installation, network lookup,
host library search or phase cache is used. Windows never loads either ELF.

``Envelope`` propagates exact rational intervals through binary64 operations.
Each operation rounds both endpoints outwards by one adjacent float. Its width
is a computed arithmetic bound, not an empirically selected fuzzy tolerance.
The recurrences below bound the native evaluation order; they do not supply the
native answer, which must come from the actual C ABI.
"""

from __future__ import annotations

import ctypes
import hashlib
import itertools
import json
import math
import platform
import sys
from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


@dataclass(frozen=True)
class NativeSeries:
    """Native outBegIdx plus exactly outNBElement outputs (no fabricated NaNs)."""

    begin: int
    values: tuple[float, ...]


class TalibReference:
    """One initialized local C library, shut down by the owning test fixture."""

    def __init__(self, directory: Path) -> None:
        if sys.platform != "linux":
            raise RuntimeError("the actual TA-Lib oracle runs only on Linux")
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        architecture = platform.machine()
        artifacts = [row for row in manifest["artifacts"] if row["architecture"] == architecture]
        if len(artifacts) != 1:
            raise RuntimeError(f"no pinned TA-Lib oracle for {architecture}")
        artifact = artifacts[0]
        library = (directory / artifact["path"]).resolve(strict=True)
        if not library.is_relative_to(directory.resolve()):
            raise RuntimeError("TA-Lib library is outside its fixture directory")
        raw = library.read_bytes()
        if len(raw) != artifact["bytes"] or hashlib.sha256(raw).hexdigest() != artifact["sha256"]:
            raise RuntimeError("the external TA-Lib shared-library artifact differs")
        self._library = ctypes.CDLL(str(library))
        self._closed = False
        self._declare()
        self._check(int(self._library.TA_Initialize()), "initialize")
        try:
            self._check_contract()
        except BaseException:
            self.close()
            raise

    def _declare(self) -> None:
        double_pointer = ctypes.POINTER(ctypes.c_double)
        int_pointer = ctypes.POINTER(ctypes.c_int)
        for name in ("EMA", "RSI", "MAX", "MIN"):
            function = getattr(self._library, "TA_" + name)
            function.argtypes = [
                ctypes.c_int,
                ctypes.c_int,
                double_pointer,
                ctypes.c_int,
                int_pointer,
                int_pointer,
                double_pointer,
            ]
            function.restype = ctypes.c_int
        for name in ("ATR", "ADX"):
            function = getattr(self._library, "TA_" + name)
            function.argtypes = [
                ctypes.c_int,
                ctypes.c_int,
                double_pointer,
                double_pointer,
                double_pointer,
                ctypes.c_int,
                int_pointer,
                int_pointer,
                double_pointer,
            ]
            function.restype = ctypes.c_int
        for name in ("TA_Initialize", "TA_Shutdown"):
            function = getattr(self._library, name)
            function.argtypes = []
            function.restype = ctypes.c_int
        self._library.TA_SetCompatibility.argtypes = [ctypes.c_int]
        self._library.TA_SetCompatibility.restype = ctypes.c_int
        for name in ("EMA", "ATR", "RSI", "ADX"):
            function = getattr(self._library, "TA_" + name + "_Lookback")
            function.argtypes = [ctypes.c_int]
            function.restype = ctypes.c_int

    def _check_contract(self) -> None:
        components = []
        for name in ("Major", "Minor", "Patch"):
            function = getattr(self._library, "TA_GetVersion" + name)
            function.argtypes = []
            function.restype = ctypes.c_char_p
            value = function()
            if not isinstance(value, bytes):
                raise TypeError("TA-Lib returned no version")
            components.append(value.decode("ascii"))
        self.version = ".".join(components)
        if self.version != "0.6.4":
            raise RuntimeError("the external TA-Lib C version differs")
        # ta_defs.h: DEFAULT compatibility is zero. Initialization resets
        # all unstable periods to zero; assert the relevant actual lookbacks.
        self._check(int(self._library.TA_SetCompatibility(0)), "compatibility")
        if tuple(
            self.lookback(name, period)
            for name, period in (("EMA", 20), ("ATR", 14), ("RSI", 14), ("ADX", 14))
        ) != (19, 14, 14, 27):
            raise RuntimeError("TA-Lib indicator lookbacks differ")

    @staticmethod
    def _check(code: int, name: str) -> None:
        if code != 0:
            raise RuntimeError(f"TA-Lib {name} returned {code}")

    def _open(self) -> None:
        if self._closed:
            raise RuntimeError("the TA-Lib oracle is closed")

    def close(self) -> None:
        if not self._closed:
            self._check(int(self._library.TA_Shutdown()), "shutdown")
            self._closed = True

    def lookback(self, name: str, period: int) -> int:
        self._open()
        if name not in ("EMA", "ATR", "RSI", "ADX"):
            raise ValueError("unsupported lookback")
        return int(getattr(self._library, "TA_" + name + "_Lookback")(period))

    @staticmethod
    def _result(
        begin: ctypes.c_int, count: ctypes.c_int, output: ctypes.Array[ctypes.c_double], size: int
    ) -> NativeSeries:
        if not 0 <= begin.value <= size or not 0 <= count.value <= size - begin.value:
            raise RuntimeError("TA-Lib returned an invalid output extent")
        return NativeSeries(begin.value, tuple(output[index] for index in range(count.value)))

    def series(self, name: str, values: Sequence[float], period: int) -> NativeSeries:
        self._open()
        if name not in ("EMA", "RSI", "MAX", "MIN"):
            raise ValueError("unsupported indicator")
        if not values:
            raise ValueError("an oracle input must be nonempty")
        array = (ctypes.c_double * len(values))(*values)
        output = (ctypes.c_double * len(values))()
        begin, count = ctypes.c_int(), ctypes.c_int()
        self._check(
            int(
                getattr(self._library, "TA_" + name)(
                    0,
                    len(values) - 1,
                    array,
                    period,
                    ctypes.byref(begin),
                    ctypes.byref(count),
                    output,
                )
            ),
            name,
        )
        return self._result(begin, count, output, len(values))

    def atr(
        self,
        highs: Sequence[float],
        lows: Sequence[float],
        closes: Sequence[float],
        period: int = 14,
    ) -> NativeSeries:
        return self._ohlc("ATR", highs, lows, closes, period)

    def adx(
        self,
        highs: Sequence[float],
        lows: Sequence[float],
        closes: Sequence[float],
        period: int = 14,
    ) -> NativeSeries:
        return self._ohlc("ADX", highs, lows, closes, period)

    def _ohlc(
        self,
        name: str,
        highs: Sequence[float],
        lows: Sequence[float],
        closes: Sequence[float],
        period: int,
    ) -> NativeSeries:
        self._open()
        size = len(closes)
        if not size or len(highs) != size or len(lows) != size:
            raise ValueError("an OHLC oracle needs equal nonempty arrays")
        array = ctypes.c_double * size
        high, low, close = array(*highs), array(*lows), array(*closes)
        output = array()
        begin, count = ctypes.c_int(), ctypes.c_int()
        self._check(
            int(
                getattr(self._library, "TA_" + name)(
                    0,
                    size - 1,
                    high,
                    low,
                    close,
                    period,
                    ctypes.byref(begin),
                    ctypes.byref(count),
                    output,
                )
            ),
            name,
        )
        return self._result(begin, count, output, size)


@dataclass(frozen=True)
class Envelope:
    """Closed exact interval containing every binary64 result of an operation."""

    low: Fraction
    high: Fraction

    @classmethod
    def point(cls, value: float | Fraction) -> Envelope:
        exact = Fraction(value)
        return cls(exact, exact)

    @classmethod
    def rounded(cls, low: Fraction, high: Fraction) -> Envelope:
        lower = math.nextafter(float(low), -math.inf)
        upper = math.nextafter(float(high), math.inf)
        if not math.isfinite(lower) or not math.isfinite(upper):
            raise ValueError("comparison fixture exceeds finite binary64 bounds")
        return cls(Fraction(lower), Fraction(upper))

    def add(self, other: Envelope) -> Envelope:
        return self.rounded(self.low + other.low, self.high + other.high)

    def subtract(self, other: Envelope) -> Envelope:
        return self.rounded(self.low - other.high, self.high - other.low)

    def multiply(self, other: Envelope) -> Envelope:
        ends = [left * right for left in (self.low, self.high) for right in (other.low, other.high)]
        return self.rounded(min(ends), max(ends))

    def divide(self, other: Envelope) -> Envelope:
        if other.low <= 0 <= other.high:
            raise ValueError("the comparison denominator includes zero")
        ends = [left / right for left in (self.low, self.high) for right in (other.low, other.high)]
        return self.rounded(min(ends), max(ends))

    def contains(self, value: float | Fraction) -> bool:
        return self.low <= Fraction(value) <= self.high

    def absolute(self) -> Envelope:
        return Envelope(
            Fraction(0) if self.low <= 0 <= self.high else min(abs(self.low), abs(self.high)),
            max(abs(self.low), abs(self.high)),
        )


def ema_envelopes(values: Sequence[float], period: int) -> list[Envelope]:
    """Bound native SMA seeding and ((x - previous) * k) + previous."""
    total = Envelope.point(0)
    for value in values[:period]:
        total = total.add(Envelope.point(value))
    level = total.divide(Envelope.point(period))
    weight = Envelope.point(2).divide(Envelope.point(period + 1))
    output = [level]
    for value in values[period:]:
        level = Envelope.point(value).subtract(level).multiply(weight).add(level)
        output.append(level)
    return output


def wilder_envelopes(values: Sequence[float], period: int) -> list[Envelope]:
    """Bound native sum/period seed and (previous * (period-1) + x) / period."""
    total = Envelope.point(0)
    for value in values[:period]:
        total = total.add(Envelope.point(value))
    level = total.divide(Envelope.point(period))
    output = [level]
    for value in values[period:]:
        level = (
            level.multiply(Envelope.point(period - 1))
            .add(Envelope.point(value))
            .divide(Envelope.point(period))
        )
        output.append(level)
    return output


def rsi_envelopes(values: Sequence[float], period: int = 14) -> list[Envelope]:
    """Bound RSI outside TA_IS_ZERO's deliberate near-zero policy.

    Fixture closes/differences are binary-exact. The native code computes
    100 * (gain / (gain + loss)); both Wilder streams are positive here.
    """
    changes = [after - before for before, after in itertools.pairwise(values)]
    gains = wilder_envelopes([max(change, 0.0) for change in changes], period)
    losses = wilder_envelopes([max(-change, 0.0) for change in changes], period)
    return [
        gain.divide(gain.add(loss)).multiply(Envelope.point(100))
        for gain, loss in zip(gains, losses, strict=True)
    ]


def adx_seed_envelopes(
    highs: Sequence[float], lows: Sequence[float], closes: Sequence[float], period: int = 14
) -> list[Envelope]:
    """Bound native ADX for the nonzero, binary-exact seed-difference fixture.

    C seeds13 movements, smooths before DX14, averages DX14..27, then
    Wilder-smooths ADX. Product seeds14 and requires29 bars. This is an
    arithmetic envelope for C, not an assertion that those policies agree.
    """
    ranges, plus, minus = [], [], []
    for index in range(1, len(closes)):
        up, down = highs[index] - highs[index - 1], lows[index - 1] - lows[index]
        ranges.append(
            max(
                highs[index] - lows[index],
                abs(highs[index] - closes[index - 1]),
                abs(lows[index] - closes[index - 1]),
            )
        )
        plus.append(up if up > down and up > 0 else 0.0)
        minus.append(down if down > up and down > 0 else 0.0)
    smooth = []
    for values in (ranges, plus, minus):
        total = Envelope.point(0)
        for value in values[: period - 1]:
            total = total.add(Envelope.point(value))
        smooth.append(total)
    movements = []
    for index in range(period - 1, len(ranges)):
        for offset, values in enumerate((ranges, plus, minus)):
            smooth[offset] = (
                smooth[offset]
                .subtract(smooth[offset].divide(Envelope.point(period)))
                .add(Envelope.point(values[index]))
            )
        upper = smooth[1].divide(smooth[0]).multiply(Envelope.point(100))
        lower = smooth[2].divide(smooth[0]).multiply(Envelope.point(100))
        movements.append(
            lower.subtract(upper).absolute().divide(lower.add(upper)).multiply(Envelope.point(100))
        )
    total = Envelope.point(0)
    for movement in movements[:period]:
        total = total.add(movement)
    level = total.divide(Envelope.point(period))
    output = [level]
    for movement in movements[period:]:
        level = (
            level.multiply(Envelope.point(period - 1)).add(movement).divide(Envelope.point(period))
        )
        output.append(level)
    return output
