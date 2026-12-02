"""Original raw partial snapshots and hand-calculated depth/freshness controls.

Clock/source records are explicit unit DATA, not native admission or load evidence.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest

from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.marketdata.events import (
    NativeDataKey,
    NativeDataKind,
    NativeFrameOrigin,
    NativeGap,
    NativeGapReason,
)
from trader.marketdata.ingest import IngestSource, LinkCounters
from trader.marketdata.state import Receipt
from trader.marketdata.warm import WarmBooks
from trader_domain.clock import (
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetSample,
)
from trader_domain.market_models import StreamHost
from trader_domain.market_ports import PartialDepthEvent
from trader_domain.stream_seam import StreamFrame

if TYPE_CHECKING:
    from trader_domain.market_ports import DecodedFrame
    from trader_domain.risk_inputs import DepthSample

EPOCH_MS = 1_792_000_000_000
UTC_NS = EPOCH_MS * 1_000_000
MONO_NS = 7_000_000_000
UNCERTAINTY_NS = 1_000_000
MAX_AGE_NS = 1_000_000_000
CONNECTION = "fstream/public/warm"
BTC_KEY = NativeDataKey(NativeDataKind.PARTIAL_DEPTH, "BTCUSDT")
ETH_KEY = NativeDataKey(NativeDataKind.PARTIAL_DEPTH, "ETHUSDT")


class CountingDecoder:
    """Counts calls to the unchanged original strict Binance decoder."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.original = BinanceStreamDecoder()

    def decode(self, text: str) -> DecodedFrame:
        self.calls.append(text)
        return self.original.decode(text)


def clock_snapshot(*, offset_ns: int = 0) -> ClockOffsetSnapshot:
    return ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(drift_bound_ppm=0),
        samples=(
            OffsetSample(
                offset_ns,
                2_000_000,
                UNCERTAINTY_NS,
                UTC_NS,
                MONO_NS,
                EPOCH_MS + offset_ns // 1_000_000,
            ),
        ),
        invalidated=False,
    )


def frame_origin(
    clock: ClockOffsetSnapshot | None,
    *,
    symbol: str = "BTCUSDT",
    speed: int = 500,
    generation: int = 1,
    delta_ns: int = 0,
    changes: dict[str, Any] | None = None,
) -> NativeFrameOrigin:
    data: dict[str, Any] = {
        "e": "depthUpdate",
        "s": symbol,
        "E": EPOCH_MS,
        "T": EPOCH_MS - 3,
        "U": 100,
        "u": 108,
        "pu": 71,
        "b": [["99", "2"], ["98", "3"], ["90", "7"]],
        "a": [["101", "4"], ["102", "5"], ["110", "11"]],
    }
    data.update(changes or {})
    text = json.dumps({"stream": f"{symbol.lower()}@depth20@{speed}ms", "data": data})
    frame = StreamFrame(text, MONO_NS + delta_ns, UTC_NS + delta_ns, 1, len(text.encode("utf-8")))
    return NativeFrameOrigin(
        frame=frame,
        receipt=Receipt.from_frame(frame),
        connection=CONNECTION,
        generation=generation,
        host=StreamHost.FSTREAM,
        clock=clock,
    )


def warm_case() -> tuple[WarmBooks, CountingDecoder, list[NativeGap], ClockOffsetSnapshot]:
    decoder, clock = CountingDecoder(), clock_snapshot()
    gaps: list[NativeGap] = []
    warm = WarmBooks(
        catalog=BinanceStreamCatalog(), decoder=decoder, max_age_ns=MAX_AGE_NS, on_gap=gaps.append
    )
    warm.set_interest(warm_symbols=("BTCUSDT", "ETHUSDT"), hot_symbols=(), at_mono_ns=MONO_NS)
    return warm, decoder, gaps, clock


def read_sample(
    warm: WarmBooks,
    clock: ClockOffsetSnapshot | None,
    *,
    symbol: str = "BTCUSDT",
    delta_ns: int = 0,
    band: Decimal = Decimal("0.02"),
    contract_value: Decimal | None = None,
) -> DepthSample | None:
    return warm.read(
        symbol,
        now_mono_ns=MONO_NS + delta_ns,
        now_utc_ns=UTC_NS + delta_ns,
        current_clock=clock,
        band_fraction=band,
        contract_size=None,
        contract_value=contract_value,
    )


def test_raw_latest_is_retained_untouched_and_original_decode_runs_only_on_demand() -> None:
    warm, decoder, gaps, clock = warm_case()
    first = frame_origin(clock)
    warm.accept_raw("btcusdt@depth20@500ms", first)
    assert decoder.calls == []
    assert warm.latest_origin("BTCUSDT") is first
    sample = read_sample(warm, clock)
    assert sample is not None
    assert decoder.calls == [first.frame.text]
    assert sample.as_of_utc_ns == UTC_NS
    assert read_sample(warm, clock) == sample
    assert decoder.calls == [first.frame.text]
    newest = frame_origin(
        clock,
        delta_ns=2_000_000,
        changes={"b": [["99", "4"], ["98", "3"], ["90", "7"]]},
    )
    warm.accept_raw("btcusdt@depth20@500ms", newest)
    assert warm.latest_origin("BTCUSDT") is newest
    assert decoder.calls == [first.frame.text]
    latest = read_sample(warm, clock, delta_ns=2_000_000)
    assert latest is not None
    assert latest.bid_notional == Decimal(690)
    assert decoder.calls == [first.frame.text, newest.frame.text]
    assert gaps == []


def test_actual_band_sum_and_frontiers_reuse_the_original_depth_sample_math() -> None:
    warm, _decoder, _gaps, clock = warm_case()
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock))
    sample = read_sample(warm, clock)
    assert sample is not None
    assert (sample.best_bid, sample.best_ask) == (Decimal(99), Decimal(101))
    assert (sample.bid_quantity, sample.ask_quantity) == (Decimal(5), Decimal(9))
    assert (sample.bid_notional, sample.ask_notional) == (Decimal(492), Decimal(914))
    assert (sample.bid_complete, sample.ask_complete) == (True, True)
    limited = frame_origin(clock, changes={"b": [["99", "2"]], "a": [["101", "4"]]})
    warm.accept_raw("btcusdt@depth20@500ms", limited)
    lower = read_sample(warm, clock)
    assert lower is not None
    assert (lower.bid_notional, lower.ask_notional) == (Decimal(198), Decimal(404))
    assert (lower.bid_complete, lower.ask_complete) == (False, False)
    valued = read_sample(warm, clock, contract_value=Decimal("0.01"))
    assert valued is not None
    assert (valued.bid_notional, valued.ask_notional) == (Decimal("1.98"), Decimal("4.04"))


def test_already_strict_event_is_retained_without_a_second_decode_or_inferred_join() -> None:
    warm, decoder, _gaps, clock = warm_case()
    origin = frame_origin(clock, changes={"U": 20, "u": 20, "pu": 900})
    event = BinanceStreamDecoder().decode(origin.frame.text)
    assert isinstance(event, PartialDepthEvent)
    warm.accept(event, origin)
    assert read_sample(warm, clock) is not None
    assert decoder.calls == []
    assert (event.snapshot.first_id, event.snapshot.last_id, event.snapshot.prev_id) == (
        20,
        20,
        900,
    )
    assert event.snapshot.tx_ms == EPOCH_MS - 3
    assert warm.latest_origin("BTCUSDT") is origin


def test_max_age_equality_uses_actual_current_uncertainty_and_one_more_ns_is_unknown() -> None:
    warm, _decoder, gaps, clock = warm_case()
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock))
    boundary = MAX_AGE_NS - UNCERTAINTY_NS
    assert read_sample(warm, clock, delta_ns=boundary) is not None
    assert read_sample(warm, clock, delta_ns=boundary + 1) is None
    assert gaps == []  # Age is availability, not an observed loss.


def test_event_time_above_actual_exchange_upper_is_unknown_without_future_slack() -> None:
    warm, _decoder, gaps, clock = warm_case()
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock, changes={"E": EPOCH_MS + 2}))
    assert read_sample(warm, clock) is None
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock, changes={"E": EPOCH_MS + 1}))
    boundary = read_sample(warm, clock)
    assert boundary is not None
    assert boundary.as_of_utc_ns == UTC_NS + UNCERTAINTY_NS
    assert gaps == []


@pytest.mark.parametrize("unknown", ["origin", "current", "invalidated", "backstep"])
def test_original_and_current_clock_evidence_are_required_without_a_time_substitute(
    unknown: str,
) -> None:
    warm, _decoder, gaps, clock = warm_case()
    original = None if unknown == "origin" else clock
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(original))
    current: ClockOffsetSnapshot | None = clock
    if unknown == "current":
        current = None
    elif unknown == "invalidated":
        current = ClockOffsetSnapshot(policy=clock.policy, samples=(), invalidated=True)
    assert read_sample(warm, current, delta_ns=-1 if unknown == "backstep" else 0) is None
    assert gaps == []


@pytest.mark.parametrize("fault", ["decimal", "symbol", "levels", "crossed", "empty"])
def test_bad_original_payload_invalidates_read_but_keeps_exact_gap_origin_metadata(
    fault: str,
) -> None:
    warm, decoder, gaps, clock = warm_case()
    changes: dict[str, Any] = {
        "decimal": {"b": [["not_decimal", "1"]]},
        "symbol": {"s": "ETHUSDT"},
        "levels": {"b": [["98", "2"], ["99", "3"]]},
        "crossed": {"b": [["102", "2"]]},
        "empty": {"a": []},
    }
    origin = frame_origin(clock, changes=changes[fault])
    warm.accept_raw("btcusdt@depth20@500ms", origin)
    assert read_sample(warm, clock) is None
    assert len(gaps) == 1
    gap = gaps[0]
    assert gap.key == BTC_KEY
    assert gap.reason is NativeGapReason.DECODE_DROP
    assert gap.origin is origin
    assert (gap.connection, gap.generation, gap.at_mono_ns) == (CONNECTION, 1, MONO_NS)
    assert warm.latest_origin("BTCUSDT") is origin
    assert warm.source_keys(CONNECTION, 1) == {BTC_KEY}
    assert read_sample(warm, clock) is None
    assert len(decoder.calls) == 1
    assert len(gaps) == 1


def test_caller_economic_validation_does_not_fabricate_a_decode_loss() -> None:
    warm, _decoder, gaps, clock = warm_case()
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock))
    with pytest.raises(ValueError, match="band_fraction"):
        read_sample(warm, clock, band=Decimal(0))
    assert read_sample(warm, clock) is not None
    assert gaps == []


def test_late_original_source_retirement_cannot_invalidate_the_new_generation() -> None:
    warm, _decoder, gaps, clock = warm_case()
    old = frame_origin(clock)
    warm.accept_raw("btcusdt@depth20@500ms", old)
    warm.adopted(CONNECTION, 2, MONO_NS + 1)
    assert read_sample(warm, clock) is None
    assert warm.latest_origin("BTCUSDT") is old
    assert tuple(gaps)[-1].reason is NativeGapReason.SOURCE_REPLACED
    assert tuple(gaps)[-1].origin is None
    new = frame_origin(clock, generation=2, delta_ns=2)
    warm.accept_raw("btcusdt@depth20@500ms", new)
    warm.lost(CONNECTION, 1, MONO_NS + 3)
    stale = IngestSource(CONNECTION, 1, "!bookTicker", frozenset(), LinkCounters())
    warm.failed(stale, MONO_NS + 3)
    assert warm.latest_origin("BTCUSDT") is new
    assert warm.source_keys(CONNECTION, 1) == set()
    assert read_sample(warm, clock, delta_ns=3) is not None
    warm.lost(CONNECTION, 2, MONO_NS + 4)
    assert read_sample(warm, clock, delta_ns=4) is None
    assert warm.latest_origin("BTCUSDT") is new
    assert tuple(gaps)[-1].reason is NativeGapReason.SOURCE_LOST
    assert tuple(gaps)[-1].origin is None


def test_symbol_and_connection_lifecycle_invalidate_only_actual_known_keys() -> None:
    warm, _decoder, gaps, clock = warm_case()
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock))
    warm.accept_raw("ethusdt@depth20@500ms", frame_origin(clock, symbol="ETHUSDT"))
    warm.invalidate_symbol("BTCUSDT", MONO_NS + 1, NativeGapReason.RESUBSCRIBED)
    assert read_sample(warm, clock, delta_ns=1) is None
    assert read_sample(warm, clock, symbol="ETHUSDT", delta_ns=1) is not None
    warm.invalidate_source(CONNECTION, 1, MONO_NS + 2, NativeGapReason.FRAME_SEQUENCE)
    assert {gap.key for gap in gaps if gap.reason is NativeGapReason.FRAME_SEQUENCE} == {
        BTC_KEY,
        ETH_KEY,
    }
    assert all(gap.origin is None for gap in gaps)
    source = IngestSource(CONNECTION, 1, "!bookTicker", frozenset(), LinkCounters())
    warm.failed(source, MONO_NS + 3)
    assert tuple(gaps)[-1].reason is NativeGapReason.SINK_FAILURE
    warm.stopped(CONNECTION, MONO_NS + 4)
    assert tuple(gaps)[-1].reason is NativeGapReason.SOURCE_LOST
    assert warm.source_keys(CONNECTION, None) == {BTC_KEY, ETH_KEY}


def test_interest_maps_hot_and_warm_exactly_and_demotion_emits_actual_gap() -> None:
    warm, _decoder, gaps, clock = warm_case()
    warm.set_interest(
        warm_symbols=("BTCUSDT", "ETHUSDT"), hot_symbols=("BTCUSDT",), at_mono_ns=MONO_NS
    )
    assert warm.raw_symbol("btcusdt@depth20@100ms") == "BTCUSDT"
    assert warm.raw_symbol("btcusdt@depth20@500ms") is None
    assert warm.raw_symbol("ethusdt@depth20@500ms") == "ETHUSDT"
    original = frame_origin(clock, speed=100)
    warm.accept_raw("btcusdt@depth20@100ms", original)
    warm.set_interest(warm_symbols=("BTCUSDT",), hot_symbols=(), at_mono_ns=MONO_NS + 1)
    assert read_sample(warm, clock, delta_ns=1) is None
    assert warm.latest_origin("BTCUSDT") is original
    gap = gaps[-1]
    assert gap.reason is NativeGapReason.HOT_DEMOTED
    assert (gap.key, gap.at_mono_ns, gap.origin) == (BTC_KEY, MONO_NS + 1, None)
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock, delta_ns=2))
    assert read_sample(warm, clock, delta_ns=2) is not None
    # Re-observation gives a current partial point, not a claim that broker history was repaired.
    assert gaps[-1] is gap


def test_interest_is_the_only_cache_bound_and_leaving_symbols_are_dropped() -> None:
    warm, _decoder, gaps, clock = warm_case()
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock))
    warm.accept_raw("ethusdt@depth20@500ms", frame_origin(clock, symbol="ETHUSDT"))
    warm.accept_raw("unselected@depth20@500ms", frame_origin(clock, symbol="UNSELECTED"))
    assert warm.latest_origin("UNSELECTED") is None
    assert warm.source_keys(CONNECTION, None) == {BTC_KEY, ETH_KEY}
    warm.set_interest(warm_symbols=("BTCUSDT",), hot_symbols=(), at_mono_ns=MONO_NS + 1)
    assert warm.latest_origin("ETHUSDT") is None
    assert warm.raw_symbol("ethusdt@depth20@500ms") is None
    assert warm.source_keys(CONNECTION, None) == {BTC_KEY}
    assert gaps == []


def test_disabled_interest_never_retains_a_frame_or_invokes_the_strict_decoder() -> None:
    decoder = CountingDecoder()
    gaps: list[NativeGap] = []
    warm = WarmBooks(
        catalog=BinanceStreamCatalog(), decoder=decoder, max_age_ns=MAX_AGE_NS, on_gap=gaps.append
    )
    empty_interest = warm.has_interest
    assert empty_interest is False
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock_snapshot()))
    assert warm.latest_origin("BTCUSDT") is None
    assert decoder.calls == []
    warm.set_interest(warm_symbols=("BTCUSDT",), hot_symbols=(), at_mono_ns=MONO_NS)
    selected_interest = warm.has_interest
    assert selected_interest is True
    warm.set_interest(warm_symbols=(), hot_symbols=(), at_mono_ns=MONO_NS)
    retired_interest = warm.has_interest
    assert retired_interest is False
    assert warm.source_keys(CONNECTION, None) == set()


def test_offset_alarm_keeps_original_usable_clock_arithmetic_without_financial_admission() -> None:
    warm, _decoder, gaps, _clock = warm_case()
    alarmed = clock_snapshot(offset_ns=10_000_000_000)
    estimate = alarmed.project(host_utc_ns=UTC_NS, monotonic_ns=MONO_NS).estimate
    assert estimate.state is ClockOffsetState.NO_TRADE
    assert estimate.usable_for_signing is True
    origin = frame_origin(alarmed, changes={"E": EPOCH_MS + 10_000})
    warm.accept_raw("btcusdt@depth20@500ms", origin)
    sample = read_sample(warm, alarmed)
    assert sample is not None
    assert sample.as_of_utc_ns == UTC_NS + 10_000_000_000
    assert gaps == []


def test_a_new_malformed_frame_never_falls_back_to_the_older_healthy_sample() -> None:
    warm, decoder, gaps, clock = warm_case()
    warm.accept_raw("btcusdt@depth20@500ms", frame_origin(clock))
    assert read_sample(warm, clock) is not None
    bad = frame_origin(clock, delta_ns=2, changes={"b": [["broken", "1"]]})
    warm.accept_raw("btcusdt@depth20@500ms", bad)
    assert read_sample(warm, clock, delta_ns=2) is None
    assert warm.latest_origin("BTCUSDT") is bad
    assert len(decoder.calls) == 2
    assert gaps[-1].origin is bad
    assert gaps[-1].reason is NativeGapReason.DECODE_DROP


def test_removing_a_cached_hot_symbol_emits_demotion_then_releases_all_metadata() -> None:
    warm, _decoder, gaps, clock = warm_case()
    warm.set_interest(warm_symbols=(), hot_symbols=("BTCUSDT",), at_mono_ns=MONO_NS)
    warm.accept_raw("btcusdt@depth20@100ms", frame_origin(clock, speed=100))
    warm.set_interest(warm_symbols=(), hot_symbols=(), at_mono_ns=MONO_NS + 1)
    assert gaps[-1].reason is NativeGapReason.HOT_DEMOTED
    assert gaps[-1].origin is None
    assert warm.latest_origin("BTCUSDT") is None
    assert warm.source_keys(CONNECTION, None) == set()


@pytest.mark.parametrize("retirement", ["interest", "source"])
def test_notification_failure_cannot_leave_an_old_cache_point_healthy(retirement: str) -> None:
    def fail_notice(_gap: NativeGap) -> None:
        raise RuntimeError("unit gap notification failure")

    clock = clock_snapshot()
    warm = WarmBooks(
        catalog=BinanceStreamCatalog(),
        decoder=CountingDecoder(),
        max_age_ns=MAX_AGE_NS,
        on_gap=fail_notice,
    )
    warm.set_interest(warm_symbols=(), hot_symbols=("BTCUSDT", "ETHUSDT"), at_mono_ns=MONO_NS)
    warm.accept_raw("btcusdt@depth20@100ms", frame_origin(clock, speed=100))
    warm.accept_raw("ethusdt@depth20@100ms", frame_origin(clock, symbol="ETHUSDT", speed=100))
    if retirement == "interest":
        with pytest.raises(RuntimeError, match="unit gap notification failure"):
            warm.set_interest(warm_symbols=(), hot_symbols=(), at_mono_ns=MONO_NS + 1)
    else:
        with pytest.raises(RuntimeError, match="unit gap notification failure"):
            warm.lost(CONNECTION, 1, MONO_NS + 1)
    assert read_sample(warm, clock, delta_ns=1) is None
    assert read_sample(warm, clock, symbol="ETHUSDT", delta_ns=1) is None
    if retirement == "interest":
        assert warm.source_keys(CONNECTION, None) == set()
    else:
        assert warm.source_keys(CONNECTION, None) == {BTC_KEY, ETH_KEY}
