"""SurgeDetector and SurgeRecord (task OP7): the alarm edge, the record per move, the cost clause,
the record's lifecycle and its canonical record. FX-3 and FX-4 goldens: test_scanner_goldens.py."""

from dataclasses import replace
from decimal import Decimal
from typing import Final

import pytest

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exchange_models import PositionDirection
from trader_domain.scan_features import KlineFeatures
from trader_domain.scan_vocab import (
    FeatureState,
    MissReason,
    SurgeKind,
    SurgeOutcome,
    Tier,
    ValueLabel,
    surge_id_of,
)
from trader_domain.surge import (
    PATH_HORIZONS_S,
    SurgeContext,
    SurgeDetection,
    SurgeDetector,
    SurgeParams,
    SurgeRecord,
    as_skipped,
    as_traded,
    with_ack,
    with_detection,
    with_fill,
    with_first_hot_frame,
    with_path_mark,
    with_promotion,
    with_send,
)

T0: Final = 1_800_000_000_000
COST: Final = Decimal("0.001")


def feats(
    moment: int,
    *,
    z_60: float | None = 0.0,
    vr_60: float | None = 1.0,
    r_60s: float | None = 0.0,
    close: Decimal = Decimal("1.07"),
    symbol: str = "ALTUSDT",
) -> KlineFeatures:
    """Kline features with the three values the detector reads."""
    return KlineFeatures(
        symbol=symbol, as_of_ms=moment, bar_open_ms=moment - moment % 60_000, close=close,
        r_1s=0.0, r_5s=0.0, r_60s=r_60s, r_5m=0.0, r_15m=0.0, vr_5s=1.0, vr_60=vr_60, ti_60=0.0,
        sigma_1m=0.001, z_5s=0.0, z_60=z_60, state=FeatureState.OK,
    )  # fmt: skip


def ctx(moment: int, *, cost: Decimal = COST, tier: Tier = Tier.UNIVERSE) -> SurgeContext:
    """The detector context of one push (received and detected at E + 150 ms)."""
    return SurgeContext(
        tier=tier,
        round_trip_cost_fraction=cost,
        receipt_ms=moment + 150,
        offset_uncertainty_ms=20,
        detect_ms=moment + 151,
    )


# --- the alarm ----------------------------------------------------------------------------------


def test_the_alarm_is_edge_triggered_and_re_arms_when_false() -> None:
    detector = SurgeDetector()
    assert detector.observe(feats(T0, z_60=6.0, vr_60=5.0, r_60s=0.02), ctx(T0)).alarm is not None
    assert detector.active_alarm("ALTUSDT") is SurgeKind.PUMP
    assert (
        detector.observe(feats(T0 + 250, z_60=9.0, vr_60=8.0, r_60s=0.03), ctx(T0 + 250)).alarm
        is None
    )
    assert (
        detector.observe(feats(T0 + 500, z_60=9.0, vr_60=4.99, r_60s=0.03), ctx(T0 + 500)).alarm
        is None
    )
    assert detector.active_alarm("ALTUSDT") is None
    again = detector.observe(feats(T0 + 750, z_60=7.0, vr_60=5.5, r_60s=0.03), ctx(T0 + 750)).alarm
    assert again is not None
    assert again.event_ms == T0 + 750
    assert again.bar_close_ms == T0 + 59_999
    assert again.label is ValueLabel.SCAN_GRADE


def test_the_alarm_needs_both_thresholds_inclusive() -> None:
    detector = SurgeDetector()
    assert detector.observe(feats(T0, z_60=5.99, vr_60=50.0, r_60s=0.02), ctx(T0)).alarm is None
    assert (
        detector.observe(feats(T0 + 1, z_60=60.0, vr_60=4.99, r_60s=0.02), ctx(T0 + 1)).alarm
        is None
    )
    found = detector.observe(feats(T0 + 2, z_60=6.0, vr_60=5.0, r_60s=0.02), ctx(T0 + 2)).alarm
    assert found is not None
    assert (found.z_60, found.vr_60, found.r_60s) == (
        Decimal("6.000000000"), Decimal("5.000000000"), Decimal("0.020000000"),
    )  # fmt: skip
    near = SurgeDetector().observe(
        feats(T0, z_60=5.999999999999999, vr_60=50.0, r_60s=0.02), ctx(T0)
    )
    assert near.alarm is None  # compared on the double, never after rounding to 1E-9


def test_a_dump_alarms_with_its_direction_and_a_flip_alarms_again() -> None:
    detector = SurgeDetector()
    down = detector.observe(feats(T0, z_60=-7.0, vr_60=6.0, r_60s=-0.02), ctx(T0)).alarm
    assert down is not None
    assert down.kind is SurgeKind.DUMP
    up = detector.observe(feats(T0 + 1, z_60=7.0, vr_60=6.0, r_60s=0.02), ctx(T0 + 1)).alarm
    assert up is not None
    assert up.kind is SurgeKind.PUMP


def test_unknown_features_change_nothing() -> None:
    detector = SurgeDetector()
    detector.observe(feats(T0, z_60=7.0, vr_60=6.0, r_60s=0.02), ctx(T0))
    blind = detector.observe(feats(T0 + 1, z_60=None, vr_60=None, r_60s=None), ctx(T0 + 1))
    assert (blind.alarm, blind.record) == (None, None)
    assert detector.active_alarm("ALTUSDT") is SurgeKind.PUMP
    assert (
        detector.observe(feats(T0 + 2, z_60=7.0, vr_60=6.0, r_60s=0.02), ctx(T0 + 2)).alarm is None
    )


# --- the record ---------------------------------------------------------------------------------


def test_one_record_per_move_until_a_quiet_minute() -> None:
    """OP14 O-1 at the source: a move lasts while qualifying pushes come less than 60 s apart."""
    detector = SurgeDetector()
    first = detector.observe(feats(T0, z_60=6.0, vr_60=1.0, r_60s=0.004), ctx(T0)).record
    assert first is not None
    assert first.surge_id == surge_id_of("ALTUSDT", SurgeKind.PUMP, T0)
    assert (
        detector.observe(feats(T0 + 59_999, z_60=6.0, r_60s=0.01), ctx(T0 + 59_999)).record is None
    )
    assert (
        detector.observe(feats(T0 + 119_998, z_60=6.0, r_60s=0.01), ctx(T0 + 119_998)).record
        is None
    )
    later = detector.observe(feats(T0 + 179_998, z_60=6.0, r_60s=0.01), ctx(T0 + 179_998)).record
    assert later is not None
    assert later.first_event_ms == T0 + 179_998


def test_a_direction_flip_opens_a_new_record_at_once() -> None:
    detector = SurgeDetector()
    assert detector.observe(feats(T0, z_60=8.0, r_60s=0.02), ctx(T0)).record is not None
    flip = detector.observe(feats(T0 + 500, z_60=-8.0, r_60s=-0.02), ctx(T0 + 500)).record
    assert flip is not None
    assert flip.kind is SurgeKind.DUMP


def test_a_move_below_four_times_the_cost_is_not_recorded() -> None:
    """The record needs |z_60| >= 6 AND |r_60s| >= 4 x C_rt (the catch-rate denominator)."""
    detector = SurgeDetector()
    assert detector.observe(feats(T0, z_60=50.0, r_60s=0.0039), ctx(T0)).record is None
    assert detector.observe(feats(T0 + 1, z_60=5.99, r_60s=0.05), ctx(T0 + 1)).record is None
    assert detector.observe(feats(T0 + 2, z_60=6.0, r_60s=0.004), ctx(T0 + 2)).record is not None
    cheap = SurgeDetector()
    assert cheap.observe(feats(T0, z_60=50.0, r_60s=0.0039), ctx(T0, cost=Decimal(0))).record


def test_a_record_holds_the_detection_facts_on_any_tier() -> None:
    detector = SurgeDetector()
    record = detector.observe(
        feats(T0 + 250, z_60=7.123456789123, vr_60=None, r_60s=0.0123, close=Decimal("1.0701")),
        ctx(T0 + 250, tier=Tier.HOT),
    ).record
    assert record is not None
    assert (record.tier, record.first_event_ms, record.bar_close_ms) == (
        Tier.HOT,
        T0 + 250,
        T0 + 59_999,
    )
    assert (record.receipt_ms, record.offset_uncertainty_ms) == (T0 + 400, 20)
    assert record.event_price == Decimal("1.0701")
    # VR_60 is unknown, so the alarm cannot be judged: the move is recorded, not yet detected
    assert (record.detect_ms, record.detect_price) == (None, None)
    assert record.z_60 == Decimal("7.123456789")
    assert record.vr_60 is None
    assert record.outcome is SurgeOutcome.OPEN


def test_detection_is_the_first_alarming_push_of_the_move() -> None:
    """Review round 2: a move recorded on its first qualifying push (no volume yet) is detected at
    the push where its alarm holds; the two slippages then differ (they were always equal)."""
    detector = SurgeDetector()
    opened = detector.observe(
        feats(T0, z_60=7.0, vr_60=2.0, r_60s=0.02, close=Decimal("1.07")), ctx(T0)
    )
    record = opened.record
    assert record is not None
    assert (record.detect_ms, opened.detection, opened.alarm) == (None, None, None)
    later = detector.observe(
        feats(T0 + 2_000, z_60=9.0, vr_60=6.0, r_60s=0.03, close=Decimal("1.08")), ctx(T0 + 2_000)
    )
    assert later.record is None
    assert later.alarm is not None
    assert later.detection == SurgeDetection(
        surge_id=record.surge_id, detect_ms=T0 + 2_151, detect_price=Decimal("1.08")
    )
    again = detector.observe(
        feats(T0 + 3_000, z_60=9.5, vr_60=7.0, r_60s=0.03, close=Decimal("1.09")), ctx(T0 + 3_000)
    )
    assert again.detection is None
    detected = with_detection(record, later.detection)
    sent = with_send(detected, T0 + 2_200)
    filled = with_fill(
        sent, first_fill_ms=T0 + 2_300, vwap=Decimal("1.0812"), side=PositionDirection.LONG
    )
    assert filled.slippage_vs_detect_bps == Decimal("11.1111")
    assert filled.slippage_vs_event_bps == Decimal("104.6729")
    with pytest.raises(ValueError, match="already set"):
        with_detection(detected, later.detection)
    with pytest.raises(ValueError, match="another record"):
        with_detection(
            record, SurgeDetection(surge_id="x", detect_ms=T0 + 2_151, detect_price=Decimal(1))
        )
    with pytest.raises(ValueError, match="precedes"):
        with_detection(with_promotion(record, T0 + 500), later.detection)
    undetected = with_fill(
        with_send(record, T0 + 600), first_fill_ms=T0 + 700, vwap=Decimal("1.08"),
        side=PositionDirection.LONG,
    )  # fmt: skip
    assert undetected.slippage_vs_detect_bps is None
    assert undetected.slippage_vs_event_bps is not None


def test_a_record_opened_on_an_alarming_push_is_detected_at_once() -> None:
    record = (
        SurgeDetector()
        .observe(feats(T0, z_60=8.0, vr_60=6.0, r_60s=0.02, close=Decimal("1.07")), ctx(T0))
        .record
    )
    assert record is not None
    assert (record.detect_ms, record.detect_price) == (T0 + 151, Decimal("1.07"))


def test_the_parameters_and_the_context_are_checked() -> None:
    assert SurgeParams() == SurgeParams(
        k_alarm=Decimal(6), m_alarm=Decimal(5), pump_sigma=Decimal(6), cost_multiple=Decimal(4)
    )
    with pytest.raises(ValueError, match="k_alarm"):
        SurgeParams(k_alarm=Decimal(0))
    with pytest.raises(ValueError, match="k_alarm"):
        SurgeParams(k_alarm=6.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="quiet_ms"):
        SurgeParams(quiet_ms=0)
    with pytest.raises(ValueError, match="detect_ms"):
        replace(ctx(T0), detect_ms=T0)
    with pytest.raises(ValueError, match="round_trip_cost_fraction"):
        replace(ctx(T0), round_trip_cost_fraction=Decimal("-0.1"))
    with pytest.raises(ValueError, match="round_trip_cost_fraction"):
        replace(ctx(T0), round_trip_cost_fraction=0.001)  # type: ignore[arg-type]
    detector = SurgeDetector()
    detector.observe(feats(T0, z_60=8.0, r_60s=0.02), ctx(T0))
    with pytest.raises(ValueError, match="older"):
        detector.observe(feats(T0 - 1, z_60=8.0, r_60s=0.02), ctx(T0 - 1))


# --- the lifecycle ------------------------------------------------------------------------------


def opened() -> SurgeRecord:
    """A record of a PUMP detected at T0 + 401 at 1.0701."""
    record = (
        SurgeDetector()
        .observe(
            feats(T0 + 250, z_60=8.0, vr_60=6.0, r_60s=0.02, close=Decimal("1.0701")), ctx(T0 + 250)
        )
        .record
    )
    assert record is not None
    return record


def test_the_lifecycle_in_time_order_with_the_slippages() -> None:
    record = with_promotion(opened(), T0 + 410)
    record = with_first_hot_frame(record, T0 + 600)
    record = with_send(record, T0 + 620)
    record = with_ack(record, T0 + 640)
    record = with_fill(
        record, first_fill_ms=T0 + 650, vwap=Decimal("1.0712"), side=PositionDirection.LONG
    )
    assert record.slippage_vs_detect_bps == Decimal("10.2794")
    assert record.slippage_vs_event_bps == Decimal("10.2794")
    record = as_traded(record)
    assert record.outcome is SurgeOutcome.TRADED
    for horizon in PATH_HORIZONS_S:
        record = with_path_mark(record, horizon, Decimal("1.08"))
    assert [h for h, _ in record.path_marks] == [60, 300, 900, 3600, 86_400]
    short = with_fill(
        with_send(opened(), T0 + 500),
        first_fill_ms=T0 + 501,
        vwap=Decimal("1.0690"),
        side=PositionDirection.SHORT,
    )
    assert short.slippage_vs_detect_bps == Decimal("10.2794")


def test_each_step_is_recorded_once_and_never_before_the_step_it_follows() -> None:
    record = opened()
    with pytest.raises(ValueError, match="before"):
        with_promotion(record, T0 + 400)
    with pytest.raises(ValueError, match="follows a promotion"):
        with_first_hot_frame(record, T0 + 500)
    with pytest.raises(ValueError, match="follows a send"):
        with_ack(record, T0 + 500)
    with pytest.raises(ValueError, match="follows a send"):
        with_fill(record, first_fill_ms=T0 + 500, vwap=Decimal(1), side=PositionDirection.LONG)
    sent = with_send(record, T0 + 500)
    with pytest.raises(ValueError, match="already set"):
        with_send(sent, T0 + 600)
    with pytest.raises(ValueError, match="before"):
        with_fill(sent, first_fill_ms=T0 + 499, vwap=Decimal(1), side=PositionDirection.LONG)
    with pytest.raises(ValueError, match="LONG or SHORT"):
        with_fill(sent, first_fill_ms=T0 + 501, vwap=Decimal(1), side=PositionDirection.FLAT)
    with pytest.raises(ValueError, match="vwap"):
        with_fill(sent, first_fill_ms=T0 + 501, vwap=Decimal(0), side=PositionDirection.LONG)


def test_outcomes_are_final_and_consistent() -> None:
    record = opened()
    with pytest.raises(ValueError, match="needs a fill"):
        as_traded(record)
    skipped = as_skipped(record, MissReason.NOT_ARMED)
    assert (skipped.outcome, skipped.miss_reason) == (SurgeOutcome.SKIPPED, MissReason.NOT_ARMED)
    with pytest.raises(ValueError, match="final"):
        as_skipped(skipped, MissReason.LATE)
    with pytest.raises(ValueError, match="final"):
        with_send(skipped, T0 + 900)
    filled = with_fill(
        with_send(record, T0 + 500),
        first_fill_ms=T0 + 501,
        vwap=Decimal(1),
        side=PositionDirection.LONG,
    )
    with pytest.raises(ValueError, match="never SKIPPED"):
        as_skipped(filled, MissReason.LATE)
    with pytest.raises(TypeError):
        as_skipped(record, "LATE")  # type: ignore[arg-type]
    # review round 2: a SKIPPED record never gets an acknowledgement or a fill
    sent_then_skipped = as_skipped(with_send(record, T0 + 500), MissReason.IOC_NOT_FILLED)
    with pytest.raises(ValueError, match="final"):
        with_ack(sent_then_skipped, T0 + 510)
    with pytest.raises(ValueError, match="final"):
        with_fill(
            sent_then_skipped, first_fill_ms=T0 + 520, vwap=Decimal(1),
            side=PositionDirection.LONG,
        )  # fmt: skip


def test_path_marks_are_the_op14_horizons_once_and_in_order() -> None:
    record = with_path_mark(opened(), 300, Decimal("1.1"))
    with pytest.raises(ValueError, match="order"):
        with_path_mark(record, 60, Decimal("1.1"))
    with pytest.raises(ValueError, match="order"):
        with_path_mark(record, 300, Decimal("1.1"))
    with pytest.raises(ValueError, match="horizon"):
        with_path_mark(record, 120, Decimal("1.1"))
    with pytest.raises(ValueError, match="mark"):
        with_path_mark(record, 900, Decimal(-1))


def test_the_record_is_canonical_json() -> None:
    record = as_skipped(with_promotion(opened(), T0 + 420), MissReason.NOT_ARMED)
    flat = record.to_record()
    assert loads_strict(canonical_bytes(flat)) == flat
    assert flat["record_kind"] == "surge"
    assert flat["miss_reason"] == "NOT_ARMED"
    assert flat["event_price"] == "1.0701"
    assert flat["label"] == "SCAN_GRADE"


def test_source_price_beyond_double_precision_reaches_the_record_unchanged() -> None:
    price = Decimal("12345678901234567.123456789")
    found = SurgeDetector().observe(
        feats(T0, z_60=8.0, vr_60=6.0, r_60s=0.02, close=price), ctx(T0)
    )
    assert found.record is not None
    assert found.record.event_price == price
    assert found.record.detect_price == price
    assert found.record.to_record()["event_price"] == "12345678901234567.123456789"
