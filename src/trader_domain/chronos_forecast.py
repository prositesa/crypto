"""Chronos-Bolt Small causal numeric contracts (P10), never a brain vote or trade authority.

Only closed, contiguous TRADE candles available at the supplied exchange cutoff are inputs.
The dimensionless input series is close / the final observed close, so each output minus1 is
a marginal price-move quantile relative to that observed price. These are not path samples,
joint probabilities or a calibrated probability of profit. No price is converted to float here.

2048 observations,64 steps and nine trained quantiles are the pinned model's own limits.
Context length/horizon/deadline are caller choices; no timeout or statistical warm-up is
invented. P12 compares the frozen pipeline out of sample against persistence/no-change and
seasonal naive, without leakage; losing or tying removes the model without failing the phase.
That deferred comparison is not implemented as an unspecified metric gate in P10.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Final, cast

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import canonical_bytes
from trader_domain.contract_family import ContractFamily, QuantityUnit, quantity_unit_of
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT, to_decimal
from trader_domain.market_models import MAX_INT64
from trader_domain.venues import InstrumentKey

MODEL_ID: Final = "amazon/chronos-bolt-small"
MODEL_REVISION: Final = "772f3d25d38aec6d914c8949dab4462e2d46f5d8"
MODEL_SHA256: Final = "06a6a19bbe74bc10a9cd193bd4bf2bf638ae07f7e0d51653ae7ab8ea968a21dd"
MODEL_BYTES: Final = 190_888_824
LIBRARY_VERSION: Final = "2.3.2"
LIBRARY_SHA256: Final = "0f0d9a1972f252d6cf584b9fa749bd1b389b3c1cf05a889c4130cb10652c2117"
MAX_CONTEXT: Final = 2048
MAX_HORIZON: Final = 64
QUANTILES: Final = tuple(Decimal(index) / 10 for index in range(1, 10))
STAT_QUANTUM: Final = Decimal("1E-9")
STAT_PLACES: Final = 9
SHA256_LENGTH: Final = 64
REQUEST_SCHEMA: Final = "chronos.request.v1"
RESULT_SCHEMA: Final = "chronos.forecast.v1"


def nonnegative_int(value: object, name: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError(f"{name} must be a bounded non-negative int")
    return value


def sha256_text(value: object, name: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != SHA256_LENGTH
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise ValueError(f"{name} must be a lowercase SHA-256")
    return value


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or not value.isascii() or not value.isprintable():
        raise ValueError(f"{name} must be non-empty printable ASCII")
    return value


def _wire_record(value: object, fields: set[str]) -> dict[str, object]:
    if type(value) is not dict or set(value) != fields:
        raise ValueError("Chronos record requires exactly its named fields")
    return cast("dict[str, object]", value)


def _wire_text(value: object) -> str:
    if type(value) is not str:
        raise TypeError("Chronos wire text must be native text")
    return value


def _wire_array(value: object) -> list[object]:
    if type(value) is not list:
        raise TypeError("Chronos wire arrays must be native arrays")
    return value


def _wire_decimal(value: object) -> Decimal:
    return to_decimal(_wire_text(value))


def _candle_from_record(value: object) -> Candle:
    # Decode Candle.to_record itself, preserving all source values rather than
    # manufacturing OHLC/volume from the close used by the numeric model.
    row = _wire_record(
        value,
        {
            "kind",
            "candle_kind",
            "symbol",
            "timeframe",
            "source",
            "open_time_ms",
            "close_time_ms",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "quote_volume",
            "trades",
            "taker_buy_volume",
            "taker_buy_quote_volume",
            "closed",
        },
    )
    if row["kind"] != "candle" or type(row["closed"]) is not int or row["closed"] not in (0, 1):
        raise ValueError("wire candle kind or closed flag differs")
    return Candle(
        symbol=_wire_text(row["symbol"]),
        timeframe=Timeframe(_wire_text(row["timeframe"])),
        kind=CandleKind(_wire_text(row["candle_kind"])),
        source=CandleSource(_wire_text(row["source"])),
        open_time_ms=nonnegative_int(row["open_time_ms"], "open_time_ms"),
        close_time_ms=nonnegative_int(row["close_time_ms"], "close_time_ms"),
        open=_wire_decimal(row["open"]),
        high=_wire_decimal(row["high"]),
        low=_wire_decimal(row["low"]),
        close=_wire_decimal(row["close"]),
        volume=_wire_decimal(row["volume"]),
        quote_volume=_wire_decimal(row["quote_volume"]),
        trades=nonnegative_int(row["trades"], "trades"),
        taker_buy_volume=_wire_decimal(row["taker_buy_volume"]),
        taker_buy_quote_volume=_wire_decimal(row["taker_buy_quote_volume"]),
        closed=bool(row["closed"]),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ChronosObservation:
    """One immutable source observation, carrying its actual receipt rather than a restamp.

    The producer preserves the original receive timestamp of each revision. A candle's exchange
    close timestamp alone does not establish when that revision became available to the bot.
    """

    bar: Candle
    received_at_utc_ns: int

    def __post_init__(self) -> None:
        value: object = self.bar
        if not isinstance(value, Candle):
            raise TypeError("bar must be a Candle")
        nonnegative_int(self.received_at_utc_ns, "received_at_utc_ns")


def closed_context(
    key: InstrumentKey,
    timeframe: Timeframe,
    observations: tuple[ChronosObservation, ...],
    *,
    as_of_exch_ms: int,
    cutoff_utc_ns: int,
    context_length: int,
) -> tuple[ChronosObservation, ...]:
    """Select the requested causal suffix; subsequent request validation checks its quality.

    A future row is ignored before checking its series/closed flag. A forming or bad row that
    was already due by the cutoff stays in the suffix and is refused, never silently filled.
    For each bar select the maximum visible receive timestamp first. Differing revisions tied
    at that latest timestamp are ambiguous; superseded ties do not override a newer revision.
    Both selection and refusal are independent of input iteration order.
    """
    nonnegative_int(as_of_exch_ms, "as_of_exch_ms")
    nonnegative_int(cutoff_utc_ns, "cutoff_utc_ns")
    if type(context_length) is not int or not 1 <= context_length <= MAX_CONTEXT:
        raise ValueError("context_length must lie in1..2048")
    key_value: object = key
    frame_value: object = timeframe
    if not isinstance(key_value, InstrumentKey) or not isinstance(frame_value, Timeframe):
        raise TypeError("key and timeframe need their existing domain types")
    if not all(isinstance(row, ChronosObservation) for row in observations):
        raise TypeError("observations must contain ChronosObservation values")
    known = [
        row
        for row in observations
        if row.bar.close_time_ms <= as_of_exch_ms and row.received_at_utc_ns <= cutoff_utc_ns
    ]
    latest: dict[int, ChronosObservation] = {}
    for row in known:
        previous = latest.get(row.bar.open_time_ms)
        if previous is None or row.received_at_utc_ns > previous.received_at_utc_ns:
            latest[row.bar.open_time_ms] = row
    for row in known:
        selected = latest[row.bar.open_time_ms]
        if row.received_at_utc_ns == selected.received_at_utc_ns and row.bar != selected.bar:
            raise ValueError("ambiguous revisions share one receive timestamp")
    return tuple(latest[moment] for moment in sorted(latest))[-context_length:]


@dataclass(frozen=True, slots=True, kw_only=True)
class ChronosRequest:
    key: InstrumentKey
    family: ContractFamily
    timeframe: Timeframe
    cycle_ref: str
    as_of_exch_ms: int
    cutoff_utc_ns: int
    deadline_monotonic_ns: int
    horizon: int
    context: tuple[ChronosObservation, ...]
    model_id: str = MODEL_ID
    model_revision: str = MODEL_REVISION

    def __post_init__(self) -> None:
        key: object = self.key
        frame: object = self.timeframe
        family: object = self.family
        if not isinstance(key, InstrumentKey) or not isinstance(frame, Timeframe):
            raise TypeError("key and timeframe need their existing domain types")
        if not isinstance(family, ContractFamily):
            raise TypeError("family must be a ContractFamily")
        # The canonical quantity contract distinguishes linear base/contract
        # quantities from inverse fixed-USD contracts on every listing segment.
        if quantity_unit_of(key.segment) not in (
            QuantityUnit.BASE,
            QuantityUnit.CONTRACT_LINEAR,
        ) or self.family not in (
            ContractFamily.CRYPTO_PERPETUAL,
            ContractFamily.TRADIFI_PERPETUAL,
        ):
            raise ValueError("Chronos input is limited to retained perpetual families")
        _text(self.cycle_ref, "cycle_ref")
        nonnegative_int(self.as_of_exch_ms, "as_of_exch_ms")
        nonnegative_int(self.cutoff_utc_ns, "cutoff_utc_ns")
        nonnegative_int(self.deadline_monotonic_ns, "deadline_monotonic_ns")
        if type(self.horizon) is not int or not 1 <= self.horizon <= MAX_HORIZON:
            raise ValueError("horizon must lie in1..64")
        if self.model_id != MODEL_ID or self.model_revision != MODEL_REVISION:
            raise ValueError("the model identity must be the pinned Chronos-Bolt Small")
        rows: object = self.context
        if not isinstance(rows, tuple) or not 1 <= len(rows) <= MAX_CONTEXT:
            raise ValueError("context must be an immutable non-empty suffix of at most2048 bars")
        if not all(isinstance(row, ChronosObservation) for row in rows):
            raise TypeError("context must contain ChronosObservation values")
        if any(
            not row.bar.closed
            or row.bar.kind is not CandleKind.TRADE
            or row.bar.low <= 0
            or row.bar.symbol != key.symbol
            or row.bar.timeframe is not frame
            or row.bar.close_time_ms > self.as_of_exch_ms
            or row.received_at_utc_ns > self.cutoff_utc_ns
            for row in self.context
        ):
            raise ValueError("context must be closed positive causal TRADE bars of this instrument")
        if any(
            right.bar.open_time_ms != left.bar.open_time_ms + frame.milliseconds
            for left, right in pairwise(self.context)
        ):
            raise ValueError("context must be ascending and contiguous without gaps")

    def to_record(self) -> dict[str, object]:
        """Lossless transport of actual candles and their original receive timestamps."""
        return {
            "schema": "chronos.worker.request.v1",
            "instrument": self.key.text,
            "family": self.family,
            "timeframe": self.timeframe,
            "cycle_ref": self.cycle_ref,
            "as_of_exch_ms": self.as_of_exch_ms,
            "cutoff_utc_ns": self.cutoff_utc_ns,
            "deadline_monotonic_ns": self.deadline_monotonic_ns,
            "horizon": self.horizon,
            "model_id": self.model_id,
            "model_revision": self.model_revision,
            "context": [
                {"bar": row.bar.to_record(), "received_at_utc_ns": row.received_at_utc_ns}
                for row in self.context
            ],
        }

    @classmethod
    def from_record(cls, value: object) -> ChronosRequest:
        row = _wire_record(
            value,
            {
                "schema",
                "instrument",
                "family",
                "timeframe",
                "cycle_ref",
                "as_of_exch_ms",
                "cutoff_utc_ns",
                "deadline_monotonic_ns",
                "horizon",
                "model_id",
                "model_revision",
                "context",
            },
        )
        if row["schema"] != "chronos.worker.request.v1":
            raise ValueError("Chronos request schema differs")
        context = []
        for item in _wire_array(row["context"]):
            observation = _wire_record(item, {"bar", "received_at_utc_ns"})
            context.append(
                ChronosObservation(
                    bar=_candle_from_record(observation["bar"]),
                    received_at_utc_ns=nonnegative_int(
                        observation["received_at_utc_ns"], "received_at_utc_ns"
                    ),
                )
            )
        return cls(
            key=InstrumentKey.parse(_wire_text(row["instrument"])),
            family=ContractFamily(_wire_text(row["family"])),
            timeframe=Timeframe(_wire_text(row["timeframe"])),
            cycle_ref=_wire_text(row["cycle_ref"]),
            as_of_exch_ms=nonnegative_int(row["as_of_exch_ms"], "as_of_exch_ms"),
            cutoff_utc_ns=nonnegative_int(row["cutoff_utc_ns"], "cutoff_utc_ns"),
            deadline_monotonic_ns=nonnegative_int(
                row["deadline_monotonic_ns"], "deadline_monotonic_ns"
            ),
            horizon=nonnegative_int(row["horizon"], "horizon"),
            context=tuple(context),
            model_id=_wire_text(row["model_id"]),
            model_revision=_wire_text(row["model_revision"]),
        )

    @property
    def input_sha256(self) -> str:
        """Identity of the exact values and coordinates used for inference, including its cycle."""
        return hashlib.sha256(
            canonical_bytes(
                {
                    "schema": REQUEST_SCHEMA,
                    "instrument": self.key.text,
                    "family": self.family,
                    "timeframe": self.timeframe,
                    "cycle": self.cycle_ref,
                    "as_of_exch_ms": self.as_of_exch_ms,
                    "deadline_ns": self.deadline_monotonic_ns,
                    "cutoff_utc_ns": self.cutoff_utc_ns,
                    "horizon": self.horizon,
                    "model": self.model_id,
                    "revision": self.model_revision,
                    "context": [
                        (
                            row.bar.open_time_ms,
                            row.bar.close_time_ms,
                            row.bar.close,
                            row.received_at_utc_ns,
                        )
                        for row in self.context
                    ],
                }
            )
        ).hexdigest()

    @property
    def scaled_context(self) -> tuple[Fraction, ...]:
        """Exact price indices with final observation1; inference performs the float32 boundary."""
        anchor = Fraction(self.context[-1].bar.close)
        return tuple(Fraction(row.bar.close) / anchor for row in self.context)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChronosForecast:
    request: ChronosRequest
    runtime_sha256: str
    move_quantiles: tuple[tuple[Decimal, ...], ...]

    def __post_init__(self) -> None:
        request: object = self.request
        if not isinstance(request, ChronosRequest):
            raise TypeError("forecast request must be a ChronosRequest")
        sha256_text(self.runtime_sha256, "runtime_sha256")
        values: object = self.move_quantiles
        if not isinstance(values, tuple) or len(values) != len(QUANTILES):
            raise ValueError("move_quantiles must contain the nine trained quantiles")
        for row in self.move_quantiles:
            candidate: object = row
            if not isinstance(candidate, tuple) or len(candidate) != self.request.horizon:
                raise ValueError("each quantile must cover the requested horizon exactly")
            for value in row:
                _statistic(value)
        if any(
            lower[index] > higher[index]
            for lower, higher in pairwise(self.move_quantiles)
            for index in range(self.request.horizon)
        ):
            raise ValueError("quantile crossing is invalid; outputs are never silently sorted")

    def to_record(self) -> dict[str, object]:
        return {
            "schema": RESULT_SCHEMA,
            "instrument": self.request.key.text,
            "cycle_ref": self.request.cycle_ref,
            "as_of_exch_ms": self.request.as_of_exch_ms,
            "cutoff_utc_ns": self.request.cutoff_utc_ns,
            "timeframe": self.request.timeframe,
            "horizon": self.request.horizon,
            "input_sha256": self.request.input_sha256,
            "runtime_sha256": self.runtime_sha256,
            "model_id": MODEL_ID,
            "model_revision": MODEL_REVISION,
            "quantile_levels": QUANTILES,
            "move_quantiles": self.move_quantiles,
        }

    @classmethod
    def from_record(cls, value: object, *, request: ChronosRequest) -> ChronosForecast:
        row = _wire_record(
            value,
            {
                "schema",
                "instrument",
                "cycle_ref",
                "as_of_exch_ms",
                "cutoff_utc_ns",
                "timeframe",
                "horizon",
                "input_sha256",
                "runtime_sha256",
                "model_id",
                "model_revision",
                "quantile_levels",
                "move_quantiles",
            },
        )
        expected = {
            "schema": RESULT_SCHEMA,
            "instrument": request.key.text,
            "cycle_ref": request.cycle_ref,
            "as_of_exch_ms": request.as_of_exch_ms,
            "cutoff_utc_ns": request.cutoff_utc_ns,
            "timeframe": request.timeframe.value,
            "horizon": request.horizon,
            "input_sha256": request.input_sha256,
            "model_id": request.model_id,
            "model_revision": request.model_revision,
        }
        if any(
            type(row[name]) is not type(item) or row[name] != item
            for name, item in expected.items()
        ):
            raise ValueError("forecast differs from its original request coordinates")
        if (
            tuple(_wire_decimal(level) for level in _wire_array(row["quantile_levels"]))
            != QUANTILES
        ):
            raise ValueError("forecast quantile levels differ")
        return cls(
            request=request,
            runtime_sha256=_wire_text(row["runtime_sha256"]),
            move_quantiles=tuple(
                tuple(_wire_decimal(item) for item in _wire_array(values))
                for values in _wire_array(row["move_quantiles"])
            ),
        )


def _statistic(value: object) -> None:
    if not (
        isinstance(value, Decimal)
        and value.is_finite()
        and value > -1
        and len(value.as_tuple().digits) <= DECIMAL_MAX_DIGITS
        and abs(value.adjusted()) <= DECIMAL_MAX_EXPONENT
    ):
        raise ValueError("a move quantile must be a bounded finite Decimal above-1 at1E-9")
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -STAT_PLACES:
        raise ValueError("a move quantile must be represented at1E-9 or coarser")


class ForecastStatus(StrEnum):
    READY = "READY"
    EXPIRED = "EXPIRED"
    LATE = "LATE"


@dataclass(frozen=True, slots=True, kw_only=True)
class ForecastOutcome:
    """Late completed numeric results stay recorded, but only READY may enter a current pack."""

    status: ForecastStatus
    request: ChronosRequest
    observed_monotonic_ns: int
    forecast: ChronosForecast | None

    def __post_init__(self) -> None:
        status: object = self.status
        request: object = self.request
        forecast: object = self.forecast
        if not isinstance(status, ForecastStatus):
            raise TypeError("status must be the closed ForecastStatus enum")
        if not isinstance(request, ChronosRequest):
            raise TypeError("outcome request must be a ChronosRequest")
        if forecast is not None and not isinstance(forecast, ChronosForecast):
            raise TypeError("completed forecast must be a ChronosForecast")
        moment = nonnegative_int(self.observed_monotonic_ns, "observed_monotonic_ns")
        if self.status is ForecastStatus.EXPIRED:
            valid = self.forecast is None and moment >= self.request.deadline_monotonic_ns
        else:
            valid = self.forecast is not None and self.forecast.request == self.request
            valid = (
                valid
                and (
                    (moment < self.request.deadline_monotonic_ns)
                    == (self.status is ForecastStatus.READY)
                )
                and self.status in (ForecastStatus.READY, ForecastStatus.LATE)
            )
        if not valid:
            raise ValueError("outcome status, request, deadline and completed forecast disagree")

    def to_record(self) -> dict[str, object]:
        return {
            "schema": "chronos.outcome.v1",
            "request_ref": self.request.input_sha256,
            "status": self.status,
            "observed_monotonic_ns": self.observed_monotonic_ns,
            "forecast": None if self.forecast is None else self.forecast.to_record(),
        }

    @classmethod
    def from_record(cls, value: object, *, request: ChronosRequest) -> ForecastOutcome:
        row = _wire_record(
            value,
            {
                "schema",
                "request_ref",
                "status",
                "observed_monotonic_ns",
                "forecast",
            },
        )
        if row["schema"] != "chronos.outcome.v1" or row["request_ref"] != request.input_sha256:
            raise ValueError("Chronos outcome belongs to another request")
        return cls(
            status=ForecastStatus(_wire_text(row["status"])),
            request=request,
            observed_monotonic_ns=nonnegative_int(
                row["observed_monotonic_ns"], "observed_monotonic_ns"
            ),
            forecast=None
            if row["forecast"] is None
            else ChronosForecast.from_record(row["forecast"], request=request),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ChronosWorkerReady:
    """Loaded numeric worker declaration; authoritative UID/PID still comes from Root."""

    model_id: str
    model_revision: str
    runtime_sha256: str
    worker_uid: int
    worker_pid: int
    max_request_bytes: int
    max_response_bytes: int

    def __post_init__(self) -> None:
        if (self.model_id, self.model_revision) != (MODEL_ID, MODEL_REVISION):
            raise ValueError("Chronos readiness must name the pinned model")
        sha256_text(self.runtime_sha256, "runtime_sha256")
        for name in ("worker_uid", "worker_pid", "max_request_bytes", "max_response_bytes"):
            if nonnegative_int(getattr(self, name), name) == 0:
                raise ValueError("worker UID/PID and frame bounds must be positive")

    def to_record(self) -> dict[str, object]:
        return {
            "kind": "chronos.worker.ready.v1",
            "model_id": self.model_id,
            "model_revision": self.model_revision,
            "runtime_sha256": self.runtime_sha256,
            "worker_uid": self.worker_uid,
            "worker_pid": self.worker_pid,
            "max_request_bytes": self.max_request_bytes,
            "max_response_bytes": self.max_response_bytes,
        }

    @classmethod
    def from_record(cls, value: object) -> ChronosWorkerReady:
        row = _wire_record(
            value,
            {
                "kind",
                "model_id",
                "model_revision",
                "runtime_sha256",
                "worker_uid",
                "worker_pid",
                "max_request_bytes",
                "max_response_bytes",
            },
        )
        if row["kind"] != "chronos.worker.ready.v1":
            raise ValueError("Chronos readiness kind differs")
        return cls(
            model_id=_wire_text(row["model_id"]),
            model_revision=_wire_text(row["model_revision"]),
            runtime_sha256=_wire_text(row["runtime_sha256"]),
            worker_uid=nonnegative_int(row["worker_uid"], "worker_uid"),
            worker_pid=nonnegative_int(row["worker_pid"], "worker_pid"),
            max_request_bytes=nonnegative_int(row["max_request_bytes"], "max_request_bytes"),
            max_response_bytes=nonnegative_int(row["max_response_bytes"], "max_response_bytes"),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ChronosResultAudit:
    """Actual worker completion plus actual Core receipt, including completed late DATA."""

    outcome: ForecastOutcome
    returned_utc_ns: int
    returned_monotonic_ns: int

    def __post_init__(self) -> None:
        if type(self.outcome) is not ForecastOutcome:
            raise TypeError("audit requires an actual numeric outcome")
        nonnegative_int(self.returned_utc_ns, "returned_utc_ns")
        if (
            nonnegative_int(self.returned_monotonic_ns, "returned_monotonic_ns")
            < self.outcome.observed_monotonic_ns
        ):
            raise ValueError("Core receipt precedes the worker completion")

    @property
    def current(self) -> bool:
        return (
            self.outcome.status is ForecastStatus.READY
            and self.returned_monotonic_ns < self.outcome.request.deadline_monotonic_ns
        )
