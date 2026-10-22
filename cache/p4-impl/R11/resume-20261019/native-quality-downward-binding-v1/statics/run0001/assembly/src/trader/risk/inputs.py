"""Retained native Stage A originals; historical values, never ENTRY authority."""

from dataclasses import dataclass

from trader.risk.stage_a import DecisionBars, StageACapture, capture_stage_a_from_context
from trader_domain.candles import Timeframe
from trader_domain.risk_evaluate import DerivedInputs
from trader_domain.risk_inputs import CoinMappingFacts
from trader_domain.risk_limits import RiskMethod
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.risk_stats import BarClock, CoinSeries
from trader_domain.venues import InstrumentKey


class NativeStageAUnavailable(ValueError):  # noqa: N818 - same owned-source Unavailable vocabulary
    """An original native dependency is absent, unsupported or changed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeStageA:
    """Retained source originals and their derived graph; not an admission token."""

    series: tuple[CoinSeries, ...]
    decision_bars: tuple[DecisionBars, ...]
    instrument_references: tuple[tuple[InstrumentKey, InstrumentKey], ...]
    mappings: tuple[CoinMappingFacts, ...]
    bar_clock: BarClock
    timeframe: Timeframe
    method: RiskMethod
    derived: DerivedInputs
    now_utc_ns: int

    def capture_context(
        self,
        context_bytes: bytes,
        *,
        expected_context_hash: str,
        expected_release_sha256: str,
        expected_record_bytes: bytes,
    ) -> StageACapture:
        """Associate this same collection with a later real stored decision."""
        captured = capture_stage_a_from_context(
            context_bytes,
            expected_context_hash=expected_context_hash,
            expected_release_sha256=expected_release_sha256,
            expected_record_bytes=expected_record_bytes,
            series=self.series,
            decision_bars={row.key: row.bars for row in self.decision_bars},
            timeframe=self.timeframe,
            bar_clock=self.bar_clock,
            method=self.method,
            instrument_references=dict(self.instrument_references),
        )
        stored = DecisionContextV2.from_bytes(
            context_bytes, expected_context_hash=expected_context_hash
        ).payload.decision.inputs
        actual = {row.key: row for row in self.mappings}
        if stored.now_utc_ns != self.now_utc_ns or any(
            stored.coin_mapping(key) != value for key, value in actual.items()
        ):
            raise NativeStageAUnavailable("stored decision differs from native mapping/time")
        return captured
