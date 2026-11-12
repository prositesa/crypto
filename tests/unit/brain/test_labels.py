"""B8 outcome labels: the pure kernel on any host, the durable owner on Linux only.

Every value is SYNTHETIC (the builders of ``record_builders``, ``pack_builders`` and
``score_builders``). The kernel tests build real journal records and chain them in memory; the
owner tests use a real ``BrainJournal`` and need ``fcntl`` (unrun on a Windows host).

Each control below runs the kernel on a concrete input and has one NAMED MUTANT: the kernel's
source with one exact text replaced, compiled as a separate module. The control holds on the
real module and is RED on its mutant (``MUTANTS``).
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Final

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.discussion_builders import PACK, P, forecast_model
from tests.unit.brain.score_builders import candle
from trader.agent.brain import labels
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import cycle_id_of, label_id_of, request_id_of
from trader_domain.brain_outputs import AbstainReason, ForecastStatus
from trader_domain.brain_pack import OutcomeClass, PackSession
from trader_domain.brain_records import (
    GENESIS_HASH,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestFinish,
    CycleRequestState,
    CycleStartedRecord,
    CycleStartedRecordV2,
    JournalEntry,
    JournalRecord,
    LabelKind,
    OutcomeLabelRecord,
    PredictionRecord,
    RecordKind,
)
from trader_domain.brain_targets import (
    MINUTE_MS,
    DirectionTarget,
    LabelPolicy,
    LabelStatus,
    SessionSpan,
    VoidReason,
    direction_label,
)
from trader_domain.candles import Candle, Timeframe

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from trader.agent.brain.journal import BrainJournal
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.clock import ManualClock

HOUR_S: Final = 3_600
FOUR_HOURS_S: Final = 14_400
EMBARGO_MS: Final = 120_000
RECEIPT_LAG_MS: Final = 4_000
STAMP: Final = old.AT_NS + 1
THETA_1H: Final = Decimal("0.00172")
THETA_4H: Final = Decimal("0.00344")
LN_67168_67000: Final = Decimal("0.002504324")
"""ln(67168 / 67000), computed outside the module: above theta_1h, below theta_4h."""


# --- synthetic cycles -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Cycle:
    """One synthetic cycle at ``boundary`` over its own sealed pack."""

    boundary: int = packs.AS_OF_MS
    pack: EvidencePack = PACK

    @property
    def cycle_id(self) -> str:
        return cycle_id_of(self.boundary)

    @property
    def ref_open(self) -> int:
        """The answer arrives 4 s after the boundary: its reference bar is the next minute."""
        return self.boundary + MINUTE_MS

    def end(self, horizon_s: int) -> int:
        return self.ref_open + horizon_s * 1_000

    def ready(self, horizon_s: int) -> int:
        return self.end(horizon_s) + EMBARGO_MS

    def start(self, horizons: tuple[int, ...] = (HOUR_S, FOUR_HOURS_S)) -> CycleStartedRecordV2:
        return CycleStartedRecordV2(
            at_utc_ns=old.AT_NS,
            cycle_id=self.cycle_id,
            boundary_exch_ms=self.boundary,
            pack_sha256=self.pack.content_sha256(),
            pack_ref=self.pack.pack_ref,
            symbols=self.pack.symbol_names(),
            providers=(P.CLAUDE_CLI,),
            horizons_s=horizons,
            pool_min_ok=1,
        )

    def start_v1(self) -> CycleStartedRecord:
        return CycleStartedRecord(
            at_utc_ns=old.AT_NS,
            cycle_id=self.cycle_id,
            boundary_exch_ms=self.boundary,
            pack_sha256=self.pack.content_sha256(),
            pack_ref=self.pack.pack_ref,
            symbols=self.pack.symbol_names(),
            providers=(P.CLAUDE_CLI,),
        )

    def prediction(
        self, symbol: str = "BTCUSDT", *, lag_ms: int = RECEIPT_LAG_MS
    ) -> PredictionRecord:
        row = next(item for item in forecast_model().forecasts if item.symbol == symbol)
        call = old.forecast_call(
            cycle_id=self.cycle_id,
            request_id=request_id_of(self.cycle_id, Role.FORECASTER, P.CLAUDE_CLI, 0),
            pack_ref=self.pack.pack_ref,
            as_of_exch_ms=self.boundary,
            receipt_exch_ms=self.boundary + lag_ms,
        )
        return PredictionRecord.of_row(row, call, at_utc_ns=old.AT_NS)

    def finish(
        self, started_hash: str, ids: Sequence[str], *, complete: bool = True
    ) -> CycleFinishedRecord:
        request = CycleRequestFinish(
            provider_id=P.CLAUDE_CLI,
            request_id=request_id_of(self.cycle_id, Role.FORECASTER, P.CLAUDE_CLI, 0),
            attempt=0,
            state=CycleRequestState.RESULT_RECORDED,
            result_record_hash="f" * 64,
            reason_code=None,
        )
        return CycleFinishedRecord(
            at_utc_ns=old.AT_NS,
            cycle_id=self.cycle_id,
            started_record_hash=started_hash,
            pack_sha256=self.pack.content_sha256(),
            state=CycleFinishState.COMPLETE if complete else CycleFinishState.INCOMPLETE,
            requests=(request,) if complete else (),
            prediction_ids=tuple(sorted(ids)),
        )


FIRST: Final = Cycle()
BTC: Final = FIRST.prediction()
ETH: Final = FIRST.prediction("ETHUSDT")
READY_1H: Final = FIRST.ready(HOUR_S)
READY_4H: Final = FIRST.ready(FOUR_HOURS_S)


def abstaining(row: PredictionRecord) -> PredictionRecord:
    values = {name: getattr(row, name) for name in type(row).model_fields}
    values.update(
        status=ForecastStatus.ABSTAIN,
        abstain_reason=AbstainReason.CONFLICTING_SIGNALS,
        h1=None,
        h4=None,
        confidence_pct=None,
        regime_view=None,
        plan=None,
    )
    return PredictionRecord.model_validate(values, strict=True)


def sealed(
    records: Sequence[JournalRecord], prefix: tuple[JournalEntry, ...] = ()
) -> tuple[JournalEntry, ...]:
    """``prefix`` followed by ``records``, hash-linked like the journal links them."""
    entries = list(prefix)
    for record in records:
        tip = entries[-1].record_hash if entries else GENESIS_HASH
        entries.append(JournalEntry.seal(tip, record))
    return tuple(entries)


def closed(
    rows: Sequence[PredictionRecord] = (BTC,),
    *,
    cycle: Cycle = FIRST,
    listed: Sequence[str] | None = None,
    start: JournalRecord | None = None,
    started_hash: str | None = None,
    complete: bool = True,
    prefix: tuple[JournalEntry, ...] = (),
) -> tuple[JournalEntry, ...]:
    """START, the PREDICTION rows, then the FINISHED record that lists ``listed`` (default all)."""
    opened = sealed([start or cycle.start()], prefix)
    body = sealed(rows, opened)
    ids = [row.prediction_id for row in rows] if listed is None else listed
    finish = cycle.finish(started_hash or opened[-1].record_hash, ids, complete=complete)
    return sealed([finish], body)


def bars(
    symbol: str = "BTCUSDT",
    *,
    cycle: Cycle = FIRST,
    count: int = 240,
    first_open: str = "67000",
    level: str = "67168",
    drop: Sequence[int] = (),
) -> list[Candle]:
    """``count`` closed 1m bars from the reference bar: it opens at ``first_open``, all close at
    ``level``; the bars opening at a time in ``drop`` are missing."""
    series: list[Candle] = []
    close = Decimal(level)
    for index in range(count):
        open_ms = cycle.ref_open + index * MINUTE_MS
        if open_ms in drop:
            continue
        opened = Decimal(first_open) if index == 0 else close
        bar = candle(open_ms, (opened, max(opened, close), min(opened, close), close))
        series.append(replace(bar, symbol=symbol))
    return series


@dataclass
class Market:
    """A candle port over fixed series that records every call."""

    series: dict[str, list[Candle]] = field(default_factory=lambda: {"BTCUSDT": bars()})
    calls: list[tuple[str, int, int]] = field(default_factory=list)

    def __call__(self, symbol: str, start_ms: int, end_ms: int) -> list[Candle]:
        self.calls.append((symbol, start_ms, end_ms))
        return [bar for bar in self.series.get(symbol, []) if start_ms <= bar.open_time_ms < end_ms]


@dataclass
class Packs:
    """A pack loader over ``by_sha`` that records every digest asked for."""

    by_sha: dict[str, EvidencePack] = field(default_factory=lambda: {PACK.content_sha256(): PACK})
    asked: list[str] = field(default_factory=list)

    def __call__(self, pack_sha256: str) -> EvidencePack | None:
        self.asked.append(pack_sha256)
        return self.by_sha.get(pack_sha256)


def plan(  # noqa: PLR0913 - the kernel's own closed inputs.
    module: ModuleType,
    entries: tuple[JournalEntry, ...],
    *,
    now_ms: int,
    market: Callable[[str, int, int], Sequence[Candle]] | None = None,
    load: Callable[[str], EvidencePack | None] | None = None,
    at_utc_ns: int = STAMP,
    policy: LabelPolicy | None = None,
    sessions: Callable[[str, int, int], Sequence[SessionSpan]] | None = None,
) -> tuple[OutcomeLabelRecord, ...]:
    records: tuple[OutcomeLabelRecord, ...] = module.plan_labels(
        entries,
        load_pack=Packs() if load is None else load,
        candles=Market() if market is None else market,
        now_ms=now_ms,
        at_utc_ns=at_utc_ns,
        policy=LabelPolicy() if policy is None else policy,
        sessions=sessions,
    )
    return records


def seen(
    module: ModuleType, entries: tuple[JournalEntry, ...], **inputs: object
) -> tuple[str, ...]:
    """What the kernel gave: one ``subject:horizon:status`` per label, or the error it raised."""
    try:
        records = plan(module, entries, **inputs)  # type: ignore[arg-type]
    except Exception as error:  # noqa: BLE001 - a mutant may fail in any way; all of it is shown.
        return (f"{type(error).__name__}:{getattr(error, 'code', '')}",)
    return tuple(f"{row.subject_id}:{row.horizon_s}:{row.status.value}" for row in records)


def content(record: OutcomeLabelRecord) -> dict[str, object]:
    """The label without its envelope stamp."""
    return {name: value for name, value in record.body().items() if name != "at_utc_ns"}


def refusal(code: str) -> tuple[str, ...]:
    return (f"LabelRefusedError:{code}",)


BTC_1H: Final = f"{BTC.prediction_id}:{HOUR_S}:RESOLVED"
BTC_4H: Final = f"{BTC.prediction_id}:{FOUR_HOURS_S}:RESOLVED"


# --- the label itself -----------------------------------------------------------------------------


def test_a_listed_forecast_gets_its_final_one_hour_label_from_the_pack_theta() -> None:
    market = Market()
    (record,) = plan(labels, closed(), now_ms=READY_1H, market=market)
    assert record.kind is RecordKind.OUTCOME_LABEL
    assert record.at_utc_ns == STAMP
    assert record.label_id == label_id_of(BTC.prediction_id, HOUR_S, 1)
    assert (record.subject_id, record.horizon_s, record.target_version) == (
        BTC.prediction_id,
        HOUR_S,
        1,
    )
    assert (record.label_kind, record.status, record.void_reason) == (
        LabelKind.DIRECTION,
        LabelStatus.RESOLVED,
        None,
    )
    assert record.ready_ms == READY_1H
    assert record.barrier is None
    part = record.direction
    assert part is not None
    assert (part.ref_open_ms, part.end_ms) == (FIRST.ref_open, FIRST.end(HOUR_S))
    assert (part.p_ref, part.p_end) == (Decimal(67000), Decimal(67168))
    assert part.log_return == LN_67168_67000
    assert part.outcome is OutcomeClass.UP
    # The four-hour label is still PENDING: nothing is read for it.
    assert market.calls == [("BTCUSDT", FIRST.ref_open, READY_1H)]


def test_each_horizon_uses_its_own_frozen_theta() -> None:
    one, four = plan(labels, closed(), now_ms=READY_4H)
    assert (one.horizon_s, four.horizon_s) == (HOUR_S, FOUR_HOURS_S)
    assert one.direction is not None
    assert four.direction is not None
    assert one.direction.log_return == four.direction.log_return == LN_67168_67000
    assert THETA_1H < LN_67168_67000 < THETA_4H
    assert (one.direction.outcome, four.direction.outcome) == (OutcomeClass.UP, OutcomeClass.FLAT)


def test_the_record_is_the_domain_label_of_the_same_inputs() -> None:
    target = DirectionTarget(
        as_of_ms=BTC.as_of_exch_ms,
        receipt_ms=BTC.receipt_exch_ms,
        recorded_ms=BTC.receipt_exch_ms,
        horizon_s=HOUR_S,
        theta=THETA_1H,
    )
    expected = OutcomeLabelRecord.of_direction(
        direction_label(target, bars(), READY_1H),
        subject_id=BTC.prediction_id,
        horizon_s=HOUR_S,
        at_utc_ns=STAMP,
    )
    assert plan(labels, closed(), now_ms=READY_1H) == (expected,)


def test_an_abstain_row_is_labelled_like_a_forecast_row() -> None:
    row = abstaining(ETH)
    market = Market({"ETHUSDT": bars("ETHUSDT", first_open="2500", level="2490")})
    (record,) = plan(labels, closed([row]), now_ms=READY_1H, market=market)
    assert row.status is ForecastStatus.ABSTAIN
    assert record.subject_id == row.prediction_id
    assert record.direction is not None
    assert record.direction.outcome is OutcomeClass.DOWN


def test_labels_are_ordered_by_prediction_id_then_horizon() -> None:
    market = Market(
        {"BTCUSDT": bars(), "ETHUSDT": bars("ETHUSDT", first_open="2500", level="2500")}
    )
    for rows in ([BTC, ETH], [ETH, BTC]):
        records = plan(labels, closed(rows), now_ms=READY_4H, market=market)
        keys = [(record.subject_id, record.horizon_s) for record in records]
        assert len(keys) == 4
        assert keys == sorted(keys)
        assert {key[0] for key in keys} == {BTC.prediction_id, ETH.prediction_id}


def test_a_late_record_is_excluded_without_reading_a_candle() -> None:
    late = FIRST.prediction(lag_ms=361_000)
    market = Market()
    records = plan(labels, closed([late]), now_ms=FIRST.boundary + 361_000, market=market)
    assert [(row.horizon_s, row.status) for row in records] == [
        (HOUR_S, LabelStatus.EXCLUDED_LATE),
        (FOUR_HOURS_S, LabelStatus.EXCLUDED_LATE),
    ]
    assert all(row.direction is not None and row.direction.outcome is None for row in records)
    assert market.calls == []


def test_a_gap_inside_the_horizon_is_void() -> None:
    market = Market({"BTCUSDT": bars(drop=[FIRST.ref_open + 10 * MINUTE_MS])})
    (record,) = plan(labels, closed(), now_ms=READY_1H, market=market)
    assert (record.status, record.void_reason) == (LabelStatus.VOID, VoidReason.GAP)
    assert record.direction is not None
    assert record.direction.outcome is None


def test_a_closed_session_inside_the_horizon_is_void() -> None:
    asked: list[tuple[str, int, int]] = []

    def sessions(symbol: str, start_ms: int, end_ms: int) -> list[SessionSpan]:
        asked.append((symbol, start_ms, end_ms))
        return [SessionSpan(start_ms + MINUTE_MS, start_ms + 2 * MINUTE_MS, PackSession.NO_TRADING)]

    (record,) = plan(labels, closed(), now_ms=READY_1H, sessions=sessions)
    assert (record.status, record.void_reason) == (LabelStatus.VOID, VoidReason.SESSION_CLOSED)
    assert asked == [("BTCUSDT", FIRST.ref_open, FIRST.end(HOUR_S))]


def test_a_start_of_one_horizon_gives_one_label_per_prediction() -> None:
    entries = closed(start=FIRST.start((FOUR_HOURS_S,)))
    assert seen(labels, entries, now_ms=READY_4H) == (BTC_4H,)


def test_an_incomplete_cycle_still_has_its_recorded_predictions_labelled() -> None:
    assert seen(labels, closed(complete=False), now_ms=READY_1H) == (BTC_1H,)


def test_a_symbol_without_frozen_statistics_stays_unlabelled() -> None:
    pack = packs.evidence_pack(
        packs.symbol_facts(), packs.symbol_facts("ETHUSDT", "2500", with_stats=False)
    )
    cycle = Cycle(pack=pack)
    rows = [cycle.prediction(), cycle.prediction("ETHUSDT")]
    market = Market(
        {"BTCUSDT": bars(), "ETHUSDT": bars("ETHUSDT", first_open="2500", level="2500")}
    )
    got = seen(
        labels,
        closed(rows, cycle=cycle),
        now_ms=READY_1H,
        market=market,
        load=Packs({pack.content_sha256(): pack}),
    )
    assert got == (f"{rows[0].prediction_id}:{HOUR_S}:RESOLVED",)
    assert [call[0] for call in market.calls] == ["BTCUSDT"]


# --- which cycles are labelled --------------------------------------------------------------------


def test_an_open_cycle_is_not_labelled() -> None:
    entries = sealed([FIRST.start(), BTC])
    assert seen(labels, entries, now_ms=READY_4H) == ()


def test_a_cycle_started_twice_is_not_labelled() -> None:
    entries = closed(prefix=sealed([FIRST.start()]))
    assert seen(labels, entries, now_ms=READY_4H) == ()


def test_a_finish_that_names_another_start_is_not_labelled() -> None:
    assert seen(labels, closed(started_hash="e" * 64), now_ms=READY_4H) == ()


def test_a_listed_prediction_without_its_row_is_refused() -> None:
    entries = closed([BTC], listed=[BTC.prediction_id, ETH.prediction_id])
    assert seen(labels, entries, now_ms=READY_4H) == refusal("LABEL_PREDICTION_BINDING_REFUSED")


def test_a_prediction_of_another_as_of_is_refused() -> None:
    values = {name: getattr(BTC, name) for name in type(BTC).model_fields}
    values["as_of_exch_ms"] = BTC.as_of_exch_ms - 1
    moved = PredictionRecord.model_validate(values, strict=True)
    got = seen(labels, closed([moved]), now_ms=READY_4H)
    assert got == refusal("LABEL_PREDICTION_BINDING_REFUSED")


# --- refusals of the inputs -----------------------------------------------------------------------


def test_a_missing_pack_is_refused() -> None:
    got = seen(labels, closed(), now_ms=READY_1H, load=Packs({}))
    assert got == refusal("LABEL_ORIGINAL_PACK_UNAVAILABLE")


def test_one_missing_pack_refuses_the_whole_pass() -> None:
    second = Cycle(
        boundary=packs.AS_OF_MS + 900_000,
        pack=packs.evidence_pack(as_of_ms=packs.AS_OF_MS + 900_000),
    )
    entries = closed([second.prediction()], cycle=second, prefix=closed())
    both = Packs({PACK.content_sha256(): PACK, second.pack.content_sha256(): second.pack})
    market = Market({"BTCUSDT": bars(count=300)})
    assert len(plan(labels, entries, now_ms=second.ready(HOUR_S), market=market, load=both)) == 2
    # The first cycle alone would be labelled; with the second pack missing nothing is returned.
    got = seen(labels, entries, now_ms=second.ready(HOUR_S), market=market)
    assert got == refusal("LABEL_ORIGINAL_PACK_UNAVAILABLE")


@pytest.mark.parametrize(
    "series",
    [
        [replace(bar, symbol="ETHUSDT") for bar in bars()],
        [
            candle(
                FIRST.ref_open - FIRST.ref_open % 300_000,
                ("1", "1", "1", "1"),
                timeframe=Timeframe.M5,
            )
        ],
        list(reversed(bars())),
    ],
    ids=["another-symbol", "five-minute-bars", "descending"],
)
def test_candles_that_are_not_this_symbols_ascending_1m_bars_are_refused(
    series: list[Candle],
) -> None:
    def port(_symbol: str, _start_ms: int, _end_ms: int) -> list[Candle]:
        return series

    assert seen(labels, closed(), now_ms=READY_1H, market=port) == refusal("LABEL_CANDLES_REFUSED")


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"now_ms": -1}, "LABEL_CLOCK_REFUSED"),
        ({"now_ms": True}, "LABEL_CLOCK_REFUSED"),
        ({"now_ms": float(READY_1H)}, "LABEL_CLOCK_REFUSED"),
        ({"at_utc_ns": -1}, "LABEL_CLOCK_REFUSED"),
        ({"policy": object()}, "LABEL_INPUT_REFUSED"),
        ({"load": "not callable"}, "LABEL_INPUT_REFUSED"),
    ],
)
def test_inputs_that_are_not_native_are_refused(change: dict[str, object], code: str) -> None:
    inputs: dict[str, object] = {"now_ms": READY_1H}
    inputs.update(change)
    assert seen(labels, closed(), **inputs) == refusal(code)


def test_entries_that_are_not_a_tuple_of_journal_entries_are_refused() -> None:
    entries = closed()
    assert seen(labels, list(entries), now_ms=READY_1H) == refusal(  # type: ignore[arg-type]
        "LABEL_INPUT_REFUSED"
    )
    assert seen(labels, (*entries, BTC), now_ms=READY_1H) == refusal(  # type: ignore[arg-type]
        "LABEL_INPUT_REFUSED"
    )


# --- controls, each with its named mutant ---------------------------------------------------------


def pending_before_ready_reads_nothing(module: ModuleType) -> bool:
    """One millisecond before horizon + embargo: no label and no candle read."""
    market = Market()
    return seen(module, closed(), now_ms=READY_1H - 1, market=market) == () and market.calls == []


def pending_on_a_missing_last_bar_is_never_emitted(module: ModuleType) -> bool:
    """Ready by time, but the horizon's last bar has not arrived and no later bar exists."""
    market = Market({"BTCUSDT": bars(count=59)})
    return seen(module, closed(), now_ms=READY_1H, market=market) == ()


def a_v1_cycle_is_skipped(module: ModuleType) -> bool:
    return seen(module, closed(start=FIRST.start_v1()), now_ms=READY_4H) == ()


def an_unlisted_prediction_is_skipped(module: ModuleType) -> bool:
    market = Market(
        {"BTCUSDT": bars(), "ETHUSDT": bars("ETHUSDT", first_open="2500", level="2500")}
    )
    entries = closed([BTC, ETH], listed=[BTC.prediction_id])
    return seen(module, entries, now_ms=READY_1H, market=market) == (BTC_1H,)


def a_second_run_emits_nothing(module: ModuleType) -> bool:
    """The first run's label is journaled; the next pass adds nothing and loads no pack."""
    cycle = closed(start=FIRST.start((HOUR_S,)))
    first = plan(labels, cycle, now_ms=READY_1H)
    entries = sealed(first, cycle)
    loader, market = Packs(), Market()
    again = seen(module, entries, now_ms=READY_1H, market=market, load=loader)
    return len(first) == 1 and again == () and loader.asked == [] and market.calls == []


def _label_of_another_reference() -> OutcomeLabelRecord:
    """A final label under BTC's one-hour ``label_id`` whose reference bar is one minute later."""
    target = DirectionTarget(
        as_of_ms=BTC.as_of_exch_ms,
        receipt_ms=BTC.receipt_exch_ms + MINUTE_MS,
        recorded_ms=BTC.receipt_exch_ms,
        horizon_s=HOUR_S,
        theta=THETA_1H,
    )
    label = direction_label(target, bars(), READY_1H + MINUTE_MS)
    assert label.ref_open_ms == FIRST.ref_open + MINUTE_MS
    return OutcomeLabelRecord.of_direction(
        label, subject_id=BTC.prediction_id, horizon_s=HOUR_S, at_utc_ns=STAMP
    )


def a_different_label_under_the_same_id_is_refused(module: ModuleType) -> bool:
    entries = sealed([_label_of_another_reference()], closed())
    return seen(module, entries, now_ms=READY_1H) == refusal("LABEL_CONFLICT_REFUSED")


def two_different_journaled_labels_of_one_id_are_refused(module: ModuleType) -> bool:
    (first,) = plan(labels, closed(), now_ms=READY_1H)
    (other,) = plan(
        labels, closed(), now_ms=READY_1H, market=Market({"BTCUSDT": bars(level="66000")})
    )
    assert first.label_id == other.label_id
    assert content(first) != content(other)
    entries = sealed([first, other], closed())
    return seen(module, entries, now_ms=READY_1H) == refusal("LABEL_CONFLICT_REFUSED")


def a_host_clock_change_does_not_change_a_label(module: ModuleType) -> bool:
    """The same exchange time under a host clock before the label's ready time and a day after."""
    before = (READY_1H - MINUTE_MS) * 1_000_000
    after = (READY_1H + 86_400_000) * 1_000_000
    early = plan(module, closed(), now_ms=READY_1H, at_utc_ns=before)
    late = plan(module, closed(), now_ms=READY_1H, at_utc_ns=after)
    return (
        len(early) == 1
        and len(late) == 1
        and content(early[0]) == content(late[0])
        and (early[0].at_utc_ns, late[0].at_utc_ns) == (before, after)
    )


def a_wrong_pack_is_refused(module: ModuleType) -> bool:
    """A sealed pack of the same symbols and time, but not the START's content."""
    other = packs.evidence_pack(
        packs.symbol_facts("BTCUSDT", "68000"), packs.symbol_facts("ETHUSDT", "2500")
    )
    assert other.as_of_exch_ms == PACK.as_of_exch_ms
    assert other.content_sha256() != PACK.content_sha256()
    loader = Packs({PACK.content_sha256(): other})
    return seen(module, closed(), now_ms=READY_1H, load=loader) == refusal(
        "LABEL_PACK_BINDING_REFUSED"
    )


@dataclass(frozen=True)
class Mutant:
    """One exact source replacement and the control it must turn RED."""

    name: str
    control: Callable[[ModuleType], bool]
    old: str
    new: str


MUTANTS: Final = (
    Mutant(
        "a label is read before horizon + embargo",
        pending_before_ready_reads_nothing,
        "    if timing.status is LabelStatus.PENDING and now_ms < timing.ready_ms:\n"
        "        return None\n",
        "",
    ),
    Mutant(
        "PENDING counts as a final status",
        pending_on_a_missing_last_bar_is_never_emitted,
        "LabelStatus.EXCLUDED_LATE})",
        "LabelStatus.EXCLUDED_LATE, LabelStatus.PENDING})",
    ),
    Mutant(
        "a START/v1 cycle is labelled",
        a_v1_cycle_is_skipped,
        "if type(start) is not CycleStartedRecordV2 or type(finish)",
        "if type(finish)",
    ),
    Mutant(
        "every PREDICTION of the cycle is labelled, listed or not",
        an_unlisted_prediction_is_skipped,
        "rows = [row for row in recorded if row.prediction_id in finish.prediction_ids]",
        "rows = list(recorded)",
    ),
    Mutant(
        "a journaled label is planned again",
        a_second_run_emits_nothing,
        "if existing is None:",
        "if existing is None or existing is not None:",
    ),
    Mutant(
        "a different label under the same id is accepted",
        a_different_label_under_the_same_id_is_refused,
        "elif not _is_this_label(existing, row, horizon_s):",
        "elif not _is_this_label(existing, row, horizon_s) and existing is None:",
    ),
    Mutant(
        "two different journaled labels of one id are accepted",
        two_different_journaled_labels_of_one_id_are_refused,
        'if first.model_copy(update={"at_utc_ns": record.at_utc_ns}) != record:',
        "if first is None:",
    ),
    Mutant(
        "the host clock is the label's time",
        a_host_clock_change_does_not_change_a_label,
        "record = _label(row, target, candles, sessions, now, policy, stamp)",
        "record = _label(row, target, candles, sessions, stamp // 1_000_000, policy, stamp)",
    ),
    Mutant(
        "a pack that is not the START's is accepted",
        a_wrong_pack_is_refused,
        '        raise LabelRefusedError("LABEL_PACK_BINDING_REFUSED")\n    return pack',
        "        pass\n    return pack",
    ),
)
SOURCE: Final = Path(labels.__file__).read_text(encoding="utf-8")


def mutated(mutant: Mutant) -> ModuleType:
    """The kernel's source with the mutant's one replacement, as a module of its own."""
    assert SOURCE.count(mutant.old) == 1, mutant.name
    module = ModuleType("labels_mutant")
    code = compile(SOURCE.replace(mutant.old, mutant.new), "labels_mutant.py", "exec")
    sys.modules[module.__name__] = module  # dataclasses resolve annotations through it
    try:
        exec(code, module.__dict__)  # noqa: S102 - the project's own source with one line changed.
    finally:
        del sys.modules[module.__name__]
    return module


@pytest.mark.parametrize("mutant", MUTANTS, ids=[mutant.name for mutant in MUTANTS])
def test_each_control_holds_and_its_named_mutant_turns_it_red(mutant: Mutant) -> None:
    assert mutant.control(labels) is True
    assert mutant.control(mutated(mutant)) is False


def test_every_control_has_a_mutant() -> None:
    controls = {
        pending_before_ready_reads_nothing,
        pending_on_a_missing_last_bar_is_never_emitted,
        a_v1_cycle_is_skipped,
        an_unlisted_prediction_is_skipped,
        a_second_run_emits_nothing,
        a_different_label_under_the_same_id_is_refused,
        two_different_journaled_labels_of_one_id_are_refused,
        a_host_clock_change_does_not_change_a_label,
        a_wrong_pack_is_refused,
    }
    assert {mutant.control for mutant in MUTANTS} == controls
    assert len({mutant.name for mutant in MUTANTS}) == len(MUTANTS)


def test_the_unchanged_source_compiles_to_an_equal_kernel() -> None:
    same = Mutant(
        "none", a_second_run_emits_nothing, "if existing is None:", "if existing is None:"
    )
    module = mutated(same)
    assert all(mutant.control(module) is True for mutant in MUTANTS)


# --- the module's edges ---------------------------------------------------------------------------


def test_the_kernel_module_loads_no_journal_owner_and_no_config() -> None:
    tree = ast.parse(SOURCE)
    loaded: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            loaded.add(node.module)
        elif isinstance(node, ast.Import):
            loaded.update(alias.name for alias in node.names)
    assert "trader.agent.brain.journal" not in loaded
    assert not any(name.startswith(("trader.config", "trader.sys", "fcntl")) for name in loaded)
    assert not any(name in {"time", "datetime", "asyncio", "threading"} for name in loaded)


# --- the durable owner (Linux: a real BrainJournal) -----------------------------------------------


@dataclass
class Owned:
    journal: BrainJournal
    clock: ManualClock
    directory: Path
    loader: Packs
    market: Market
    now_ms: list[int]

    def labeller(self, journal: BrainJournal | None = None) -> labels.OutcomeLabeller:
        return labels.OutcomeLabeller(
            self.journal if journal is None else journal,
            self.clock,
            load_pack=self.loader,
            candles=self.market,
            exchange_ms=lambda: self.now_ms[0],
            policy=LabelPolicy,
        )

    def close_cycle(self) -> None:
        opened = self.journal.append(FIRST.start())
        self.journal.append(BTC)
        self.journal.append(FIRST.finish(opened.record_hash, [BTC.prediction_id]))


@pytest.fixture
def owned(request: pytest.FixtureRequest) -> Iterator[Owned]:
    pytest.importorskip("fcntl")
    tmp_path: Path = request.getfixturevalue("tmp_path")
    from trader.agent.brain.journal import BrainJournal  # noqa: PLC0415 - Linux only.
    from trader.agent.brain.providers_state import provider_state_digest  # noqa: PLC0415
    from trader_domain.clock import ManualClock  # noqa: PLC0415

    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        yield Owned(journal, clock, directory, Packs(), Market(), [READY_1H])


def test_the_owner_appends_each_final_label_once(owned: Owned) -> None:
    owned.close_cycle()
    labeller = owned.labeller()
    before = len(owned.journal.replay())
    run = labeller.run()
    entries = owned.journal.replay()
    assert run.reason is None
    assert labeller.last_refusal is None
    assert run.label_ids == (label_id_of(BTC.prediction_id, HOUR_S, 1),)
    assert len(entries) == before + 1
    record = entries[-1].record
    assert type(record) is OutcomeLabelRecord
    assert run.record_hashes == (entries[-1].record_hash,)
    assert record.at_utc_ns == owned.clock.now_utc_ns()
    assert (record.subject_id, record.horizon_s, record.status) == (
        BTC.prediction_id,
        HOUR_S,
        LabelStatus.RESOLVED,
    )
    assert labeller.run() == labels.LabelRun((), (), None)
    assert len(owned.journal.replay()) == before + 1
    # The four-hour label follows when the exchange time reaches it, and only it.
    owned.now_ms[0] = READY_4H
    later = labeller.run()
    assert later.label_ids == (label_id_of(BTC.prediction_id, FOUR_HOURS_S, 1),)
    assert len(owned.journal.replay()) == before + 2


def test_a_restarted_owner_adds_no_duplicate(owned: Owned) -> None:
    from trader.agent.brain.journal import BrainJournal  # noqa: PLC0415 - Linux only.
    from trader.agent.brain.providers_state import provider_state_digest  # noqa: PLC0415

    owned.close_cycle()
    assert len(owned.labeller().run().label_ids) == 1
    count = len(owned.journal.replay())
    owned.journal.close()
    with BrainJournal.open(
        owned.directory, owned.clock, state_digest=provider_state_digest
    ) as journal:
        assert owned.labeller(journal).run() == labels.LabelRun((), (), None)
        assert len(journal.replay()) == count


def test_an_owner_refusal_appends_nothing(owned: Owned) -> None:
    owned.close_cycle()
    owned.loader.by_sha.clear()
    labeller = owned.labeller()
    tip = owned.journal.tip
    run = labeller.run()
    assert run == labels.LabelRun((), (), "LABEL_ORIGINAL_PACK_UNAVAILABLE")
    assert labeller.last_refusal == "LABEL_ORIGINAL_PACK_UNAVAILABLE"
    assert owned.journal.tip == tip


def test_the_owner_needs_the_real_journal(owned: Owned) -> None:
    from trader.agent.brain.journal import BrainJournal  # noqa: PLC0415 - Linux only.

    class Borrowed(BrainJournal):
        pass

    for journal in (object(), Borrowed.__new__(Borrowed)):
        with pytest.raises(labels.LabelRefusedError, match=r"^LABEL_OWNER_REQUIRED$"):
            owned.labeller(journal)  # type: ignore[arg-type]
    with pytest.raises(labels.LabelRefusedError, match=r"^LABEL_OWNER_REQUIRED$"):
        labels.OutcomeLabeller(
            owned.journal,
            owned.clock,
            load_pack=owned.loader,
            candles=owned.market,
            exchange_ms=lambda: READY_1H,
            policy="not callable",  # type: ignore[arg-type]
        )
