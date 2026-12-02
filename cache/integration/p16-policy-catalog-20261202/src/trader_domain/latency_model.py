"""BT9 pure, versioned latency scenarios and explicit empirical inverse-CDF sampling.

P12 PLAN4.4 table supplies unmeasured BASE/STRESS budgets, not fitted distributions
or an adopted H4 transport. PREOPENED_SINGLE_USE remains a counterfactual scenario.
Actual write-path producer/peer checks belong to P5/SI; no wire or actor lives here.
The explicit empirical curve is a step CDF: smallest knot with p>=u, endpoints0/1.
Nanoseconds are exact integer durations. SplitMix is reused, never host entropy.
"""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from trader_domain.clock import NS_PER_S
from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.lab_vocab import INT64_MAX, UINT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_records import ExactRatio, LearningRawDecimal

MS_NS = NS_PER_S // 1000
MAX_KNOTS = 1024
LATENCY_CURVE_NS = (0, 5 * MS_NS, 300 * MS_NS, 510 * MS_NS, NS_PER_S, 5 * NS_PER_S, 60 * NS_PER_S)


class Profile(StrEnum):
    BASE = "BASE"
    STRESS = "STRESS"


class WritePath(StrEnum):
    FRESH = "FRESH"
    PREOPENED_SINGLE_USE = "PREOPENED_SINGLE_USE"


class StreamCadence(StrEnum):
    DEPTH_100MS = "DEPTH_100MS"
    MARK_1S = "MARK_1S"
    AGG_TRADE = "AGG_TRADE"
    BOOK_TICKER = "BOOK_TICKER"


class LatencyBudget(LabModel):
    """Explicit model durations, not measured performance or transport availability."""

    model_version: Ref
    profile: Profile
    path: WritePath
    source: Literal["PLANNED_UNMEASURED", "COUNTERFACTUAL_PREOPENED"]
    see_ns: Nanoseconds
    decision_ns: Nanoseconds
    order_ns: Nanoseconds
    ack_ns: Nanoseconds
    algo_ns: Nanoseconds
    algo_source: Literal["UNVERIFIED"]

    @model_validator(mode="after")
    def _scenario(self) -> Self:
        if (self.source == "COUNTERFACTUAL_PREOPENED") != (
            self.path is WritePath.PREOPENED_SINGLE_USE
        ):
            raise ValueError(
                "preopened path is explicitly counterfactual until its actual supplier is qualified"
            )
        return self


def planned_budget(*, version: str, profile: Profile, path: WritePath) -> LatencyBudget:
    """The planned table as labelled method data; no distribution is inferred from two points."""
    if type(profile) is not Profile or type(path) is not WritePath:
        raise TypeError("profile/write path are native closed enums")
    see, decision, ack, algo = (
        (150, 5, 144, 50) if profile is Profile.BASE else (400, 50, 400, 3000)
    )
    if path is WritePath.FRESH:
        order = 354 if profile is Profile.BASE else 900
    else:
        order = 144 if profile is Profile.BASE else 400
    return LatencyBudget(
        model_version=version,
        profile=profile,
        path=path,
        source="PLANNED_UNMEASURED" if path is WritePath.FRESH else "COUNTERFACTUAL_PREOPENED",
        see_ns=see * MS_NS,
        decision_ns=decision * MS_NS,
        order_ns=order * MS_NS,
        ack_ns=ack * MS_NS,
        algo_ns=algo * MS_NS,
        algo_source="UNVERIFIED",
    )


@dataclass(frozen=True, slots=True)
class DelayEstimate:
    delay_ns: int
    model_version: str
    source: str
    algo_source: str | None


def _native_bool(value: object) -> bool:
    if type(value) is not bool:
        raise ValueError("trigger kind is a strict native boolean")
    return value


def matching_delay(
    budget: LatencyBudget, *, exchange_triggered_stop: bool, cadence_ns: int
) -> DelayEstimate:
    """Ordinary event-to-match includes see+cadence+decision+order; stops pay only algo."""
    data = LatencyBudget.model_validate(budget)
    trigger = _native_bool(exchange_triggered_stop)
    if type(cadence_ns) is not int or not 0 <= cadence_ns <= INT64_MAX:
        raise ValueError("trigger kind and sampled cadence are strict native facts")
    delay = data.algo_ns if trigger else data.see_ns + cadence_ns + data.decision_ns + data.order_ns
    if delay > INT64_MAX:
        raise ValueError("model delay exceeds the timestamp allocation range")
    return DelayEstimate(
        delay,
        data.model_version,
        data.source,
        data.algo_source if trigger else None,
    )


def protection_activation_delay(budget: LatencyBudget) -> DelayEstimate:
    data = LatencyBudget.model_validate(budget)
    delay = data.ack_ns + data.decision_ns + data.order_ns
    if delay > INT64_MAX:
        raise ValueError("protection activation exceeds the timestamp allocation range")
    return DelayEstimate(delay, data.model_version, data.source, None)


class LatencyKnot(LabModel):
    probability: Annotated[LearningRawDecimal, Field(ge=0, le=1)]
    duration_ns: Nanoseconds


class EmpiricalLatencyCurve(LabModel):
    """Caller-supplied complete empirical CDF and provenance, not fabricated calibration."""

    curve_ref: Ref
    model_version: Ref
    measurement_ref: Ref
    knots: Annotated[tuple[LatencyKnot, ...], Field(min_length=2, max_length=MAX_KNOTS)]

    @model_validator(mode="after")
    def _monotone(self) -> Self:
        if self.knots[0].probability != 0 or self.knots[-1].probability != 1:
            raise ValueError("empirical curve explicitly covers probabilities0 and1")
        for left, right in pairwise(self.knots):
            if left.probability >= right.probability or left.duration_ns > right.duration_ns:
                raise ValueError("CDF probabilities increase and durations never decrease")
        return self


def inverse_latency(curve: EmpiricalLatencyCurve, probability: Fraction) -> int:
    data = EmpiricalLatencyCurve.model_validate(curve)
    if type(probability) is not Fraction:
        raise ValueError("inverse CDF takes an exact normalized probability in[0,1]")
    probability = ExactRatio.of(probability).fraction()
    if not 0 <= probability <= 1:
        raise ValueError("inverse CDF takes an exact normalized probability in[0,1]")
    return next(
        knot.duration_ns for knot in data.knots if Fraction(knot.probability) >= probability
    )


@dataclass(frozen=True, slots=True)
class LatencySample:
    curve_ref: str
    model_version: str
    seed: int
    counter: int
    raw_word: int
    duration_ns: int


def sample_latency(curve: EmpiricalLatencyCurve, stream: SplitMix64Stream) -> LatencySample:
    data = EmpiricalLatencyCurve.model_validate(curve)
    if type(stream) is not SplitMix64Stream:
        raise TypeError("latency reuses the actual counter-addressable stream")
    counter = stream.counter
    word = stream.next_uint64()
    duration = inverse_latency(data, Fraction(word, UINT64_MAX + 1))
    return LatencySample(data.curve_ref, data.model_version, stream.seed, counter, word, duration)


def sample_cadence(kind: StreamCadence, stream: SplitMix64Stream) -> int:
    """Planned U(0,cadence) discretised upwards to ns; zero-cadence consumes no random word."""
    if type(kind) is not StreamCadence or type(stream) is not SplitMix64Stream:
        raise TypeError("cadence and stream are native typed inputs")
    maximum = {
        StreamCadence.DEPTH_100MS: 100 * MS_NS,
        StreamCadence.MARK_1S: NS_PER_S,
        StreamCadence.AGG_TRADE: 0,
        StreamCadence.BOOK_TICKER: 0,
    }[kind]
    if maximum == 0:
        return 0
    numerator = maximum * stream.next_uint64()
    return (numerator + UINT64_MAX) // (UINT64_MAX + 1)
