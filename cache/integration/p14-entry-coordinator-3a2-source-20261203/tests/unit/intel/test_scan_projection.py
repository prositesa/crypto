"""Original-event aggregation, causal warmup and explicit scan coverage."""

from dataclasses import replace
from decimal import Decimal
from typing import Final

import pytest

from trader.intel.scan_projection import ScanProjection
from trader.marketdata.state import Receipt
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ClockOffsetState,
    OffsetObservation,
    OffsetSample,
)
from trader_domain.market_models import KlineBar
from trader_domain.market_ports import KlineEvent
from trader_domain.scan_features import PushOutcome, ScanFeatureParams
from trader_domain.scan_vocab import FeatureState

T0: Final = 1_800_000_000_000
MINUTE: Final = 60_000
MONO: Final = 100 * NS_PER_S
MAX_AGE: Final = 1_000


def offset(*, offset_ns: int = 0, missing: bool = False) -> ClockOffsetSnapshot:
    """Detached measured samples on an explicit synthetic clock axis."""
    samples = (
        OffsetSample(
            offset_ns=offset_ns,
            rtt_ns=0,
            uncertainty_ns=NS_PER_MS,
            anchor_utc_ns=T0 * NS_PER_MS,
            anchor_mono_ns=MONO,
            server_time_ms=T0,
        ),
    )
    return ClockOffsetSnapshot(
        policy=ClockOffsetPolicy(), samples=() if missing else samples, invalidated=False
    )


def receipt(at_ms: int = T0) -> Receipt:
    return Receipt(mono_ns=MONO + (at_ms - T0) * NS_PER_MS, utc_ns=at_ms * NS_PER_MS)


def observation(at_ms: int = T0) -> OffsetObservation:
    received = receipt(at_ms)
    return offset().project(host_utc_ns=received.utc_ns, monotonic_ns=received.mono_ns)


def event(
    *,
    symbol: str = "ALTUSDT",
    at_ms: int = T0,
    open_ms: int = T0,
    quote: str = "60",
    closed: bool = False,
) -> KlineEvent:
    return KlineEvent(
        stream=f"{symbol.lower()}@kline_1m",
        symbol=symbol,
        interval="1m",
        bar=KlineBar(
            open_time_ms=open_ms,
            close_time_ms=open_ms + MINUTE - 1,
            open=Decimal(1),
            high=Decimal(1),
            low=Decimal(1),
            close=Decimal(1),
            volume=Decimal(60),
            quote_volume=Decimal(quote),
            trades=60,
            taker_buy_volume=Decimal(30),
            taker_buy_quote_volume=Decimal(30),
        ),
        closed=closed,
        event_ms=at_ms,
    )


def projection(*symbols: str) -> ScanProjection:
    return ScanProjection(
        symbols=frozenset(symbols),
        params=ScanFeatureParams(sigma_half_life_bars=3, sigma_min_bars=2),
        max_age_ms=MAX_AGE,
    )


def test_live_event_originals_and_unseen_universe_are_explicit() -> None:
    scan = projection("ALTUSDT", "BTCUSDT")
    original = event()
    received = receipt()
    clock = offset()
    assert scan.push(original, received, clock) is PushOutcome.ACCEPTED
    read = scan.read(observation(T0 + 500))
    assert read.snapshot is not None
    assert tuple(row.symbol for row in read.snapshot.rows) == ("ALTUSDT",)
    assert read.snapshot.rows[0].age_ms == 500
    assert read.coverage == {
        "ALTUSDT": FeatureState.INSUFFICIENT_DATA,
        "BTCUSDT": FeatureState.MISSING,
    }
    assert read.originals["ALTUSDT"].event is original
    assert read.originals["ALTUSDT"].receipt is received
    assert read.originals["ALTUSDT"].clock is clock
    assert read.originals["ALTUSDT"].received.host_utc_ns == received.utc_ns
    later = scan.read(observation(T0 + 2_000))
    assert later.coverage["ALTUSDT"] is FeatureState.STALE
    assert later.originals["ALTUSDT"] is read.originals["ALTUSDT"]
    assert read.snapshot.rows[0].age_ms == 500


def test_event_age_is_not_renewed_by_a_late_receipt_or_read() -> None:
    scan = projection("ALTUSDT")
    received = receipt(T0 + 4_000)
    scan.push(event(), received, offset())
    read = scan.read(observation(T0 + 5_000))
    assert read.snapshot is not None
    assert read.snapshot.rows[0].age_ms == 5_000
    assert read.coverage["ALTUSDT"] is FeatureState.STALE
    assert read.originals["ALTUSDT"].receipt == received


def test_warmed_live_rows_count_until_the_exact_freshness_boundary() -> None:
    scan = projection("ALTUSDT")
    for index in range(60):
        bar_open = T0 - (60 - index) * MINUTE
        seed = event(open_ms=bar_open, at_ms=T0, closed=True)
        level = Decimal("1.0002") if index % 2 == 0 else Decimal("0.9998")
        seed = replace(seed, bar=replace(seed.bar, open=level, high=level, low=level, close=level))
        assert scan.seed(seed, receipt(), offset())
    for second in range(60):
        at_ms = T0 + second * 1_000
        assert scan.push(event(at_ms=at_ms), receipt(at_ms), offset()) is PushOutcome.ACCEPTED
    last_ms = T0 + 59_000
    at_boundary = scan.read(observation(last_ms + MAX_AGE))
    assert at_boundary.snapshot is not None
    assert at_boundary.coverage["ALTUSDT"] is FeatureState.OK
    assert at_boundary.snapshot.rows[0].fresh
    expired = scan.read(observation(last_ms + MAX_AGE + 1))
    assert expired.snapshot is not None
    assert expired.coverage["ALTUSDT"] is FeatureState.STALE
    assert not expired.snapshot.rows[0].fresh
    scan.invalidate(frozenset({"ALTUSDT"}))
    after_loss = scan.read(observation(last_ms + MAX_AGE + 1))
    assert after_loss.snapshot is not None
    assert after_loss.snapshot.rows == ()
    assert after_loss.coverage["ALTUSDT"] is FeatureState.MISSING


def test_future_event_uses_existing_zero_age_clamp() -> None:
    scan = projection("ALTUSDT")
    scan.push(event(at_ms=T0 + 1_000), receipt(), offset())
    read = scan.read(observation())
    assert read.snapshot is not None
    assert read.snapshot.rows[0].age_ms == 0


def test_unknown_read_clock_has_no_invented_snapshot() -> None:
    scan = projection("ALTUSDT", "BTCUSDT")
    scan.push(event(), receipt(), offset(missing=True))
    unknown = offset(missing=True).project(host_utc_ns=T0 * NS_PER_MS, monotonic_ns=MONO)
    read = scan.read(unknown)
    assert read.snapshot is None
    assert read.clock is unknown
    assert read.coverage["ALTUSDT"] is FeatureState.INSUFFICIENT_DATA
    assert read.coverage["BTCUSDT"] is FeatureState.MISSING
    assert read.originals["ALTUSDT"].received.selected_sample is None
    assert scan.read(observation()).snapshot is not None


def test_offset_alarm_alone_does_not_block_scan_reads() -> None:
    scan = projection("ALTUSDT")
    scan.push(event(), receipt(), offset())
    alarm = offset(offset_ns=10 * NS_PER_S).project(host_utc_ns=T0 * NS_PER_MS, monotonic_ns=MONO)
    assert alarm.estimate.state is ClockOffsetState.NO_TRADE
    assert alarm.estimate.usable_for_signing
    read = scan.read(alarm)
    assert read.snapshot is not None
    assert read.snapshot.as_of_ms == T0 + 10_000
    assert read.clock is alarm


def test_stale_and_rewound_pushes_keep_the_accepted_original() -> None:
    scan = projection("ALTUSDT")
    scan.push(event(at_ms=T0 + 1_000), receipt(T0 + 1_000), offset())
    original = scan.read(observation(T0 + 1_000)).originals["ALTUSDT"]
    assert scan.push(event(at_ms=T0 + 500), receipt(T0 + 2_000), offset()) is PushOutcome.STALE
    assert (
        scan.push(event(at_ms=T0 + 2_000, quote="59"), receipt(T0 + 2_000), offset())
        is PushOutcome.REWOUND
    )
    assert scan.read(observation(T0 + 2_000)).originals["ALTUSDT"] is original


def test_actual_loss_discards_only_affected_pairs_and_requires_new_warmup() -> None:
    scan = projection("ALTUSDT", "BTCUSDT")
    scan.push(event(), receipt(), offset())
    scan.push(event(symbol="BTCUSDT"), receipt(), offset())
    before = scan.read(observation())
    scan.invalidate(frozenset({"ALTUSDT"}))
    read = scan.read(observation())
    assert read.snapshot is not None
    assert tuple(row.symbol for row in read.snapshot.rows) == ("BTCUSDT",)
    assert read.coverage["ALTUSDT"] is FeatureState.MISSING
    assert read.originals["BTCUSDT"] is before.originals["BTCUSDT"]
    assert scan.push(event(), receipt(), offset()) is PushOutcome.ACCEPTED
    assert scan.read(observation()).coverage["ALTUSDT"] is FeatureState.INSUFFICIENT_DATA


def test_universe_changes_remove_state_and_unrelated_events_allocate_nothing() -> None:
    scan = projection("ALTUSDT", "BTCUSDT")
    scan.push(event(), receipt(), offset())
    scan.push(event(symbol="BTCUSDT"), receipt(), offset())
    scan.replace_universe(frozenset({"BTCUSDT", "NEWUSDT"}))
    assert scan.push(event(), receipt(), offset()) is None
    assert scan.push(replace(event(symbol="NEWUSDT"), interval="5m"), receipt(), offset()) is None
    read = scan.read(observation())
    assert set(read.originals) == {"BTCUSDT"}
    assert read.coverage == {
        "BTCUSDT": FeatureState.INSUFFICIENT_DATA,
        "NEWUSDT": FeatureState.MISSING,
    }
    scan.replace_universe(frozenset())
    empty = scan.read(observation())
    assert empty.snapshot is not None
    assert empty.snapshot.rows == ()
    assert not empty.originals
    assert not empty.warmup_originals
    assert not empty.coverage


def test_closed_warmup_does_not_publish_a_live_event_or_fake_price() -> None:
    scan = projection("ALTUSDT")
    seed = event(open_ms=T0 - MINUTE, at_ms=T0, closed=True)
    assert scan.seed(seed, receipt(), offset())
    assert not scan.seed(seed, receipt(), offset())
    read = scan.read(observation())
    assert read.snapshot is not None
    assert read.snapshot.rows == ()
    assert read.coverage["ALTUSDT"] is FeatureState.MISSING
    assert read.warmup_originals["ALTUSDT"].event is seed
    assert scan.push(event(at_ms=T0 + 1), receipt(T0 + 1), offset()) is PushOutcome.ACCEPTED
    with pytest.raises(ValueError, match="precede"):
        scan.seed(seed, receipt(), offset())


@pytest.mark.parametrize("closed", [False, True])
def test_warmup_refuses_forming_or_not_yet_closed_events(*, closed: bool) -> None:
    scan = projection("ALTUSDT")
    with pytest.raises(ValueError, match="already closed"):
        scan.seed(event(closed=closed), receipt(), offset())
    read = scan.read(observation())
    assert not read.warmup_originals
    assert not read.originals


@pytest.mark.parametrize("max_age_ms", [-1, True])
def test_freshness_bound_is_explicit_and_validated(max_age_ms: int) -> None:
    with pytest.raises(ValueError, match="max_age_ms"):
        ScanProjection(
            symbols=frozenset({"ALTUSDT"}),
            params=ScanFeatureParams(sigma_half_life_bars=3, sigma_min_bars=2),
            max_age_ms=max_age_ms,
        )
