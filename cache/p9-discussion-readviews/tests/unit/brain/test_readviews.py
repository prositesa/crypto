"""The B8 read views on golden journals built by the real record constructors.

Every value is SYNTHETIC: the cycles, answers and labels of ``test_scores`` (three cycles two
hours apart, Claude with a model change in the third, Codex in all three), the SCORE,
WEIGHT_SNAPSHOT and CALIBRATION_SNAPSHOT records the real ``score_books`` kernel produces at two
exchange times, the sample CANDIDATE and DECISION of cycle 0 (``record_builders``) and two
provider-book transitions; the cycle-end journal adds a COMPLETE CYCLE_FINISHED of cycle 0 built
as the cycle engine journals it (its start's entry hash, each brain's recorded call, every
PREDICTION of the cycle) and a CYCLE_ABORTED of cycle 1. The gated journal is cycle 0 as the
engine closes it before a gate can run (a version 2 START, Claude's answers, Codex's call ending
ABSTAIN at the forecast deadline with no PREDICTION, the COMPLETE CYCLE_FINISHED) and then the
sample CANDIDATE. Each named control runs the view on a concrete journal and is shown RED on one
in-memory mutant of ``readviews.py`` (lesson 81); an identity mutant stays GREEN.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from functools import cache, partial
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.brain.pack_builders import ACCOUNT
from tests.unit.brain.record_builders import sample_records
from tests.unit.brain.test_scores import (
    NOW_NS,
    A,
    Answer,
    B,
    World,
    books,
    boundary,
    ready_ms,
    world,
)
from trader.agent.brain import readviews, scores
from trader.agent.brain.journal import BrainJournal
from trader_domain.brain_adminwire import READ_VERBS
from trader_domain.brain_ids import cycle_id_of, prediction_id_of
from trader_domain.brain_records import (
    AbortReason,
    AiCallRecord,
    CalibrationSnapshotRecord,
    CandidateRecord,
    CheckStatus,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestFinish,
    CycleRequestState,
    CycleSkippedRecord,
    CycleStartedRecord,
    CycleStartedRecordV2,
    DecisionRecord,
    PredictionRecord,
    ProviderBookState,
    ProviderStateRecord,
    RecordKind,
    ScoreRecord,
    WeightSnapshotRecord,
)
from trader_domain.brain_scoring import quantised
from trader_domain.brain_status import ProviderDisplay
from trader_domain.brain_wire import BrainCallResult, BrainReason, CallOutcome
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from trader_domain.brain_records import JournalEntry, JournalRecord

SOURCE_PATH: Final = Path(readviews.__file__)
SOURCE: Final = SOURCE_PATH.read_text(encoding="utf-8")
NS_PER_MS: Final = 1_000_000
LAST_SIGNED_MS: Final = 2**63 - 1
AS_OF_A: Final = ready_ms(1)
"""Cycles 0 and 1 are labelled; cycle 2 has not started."""
AS_OF_B: Final = ready_ms(2)
"""Every cycle is labelled."""
BETWEEN: Final = (AS_OF_A + AS_OF_B) // 2
CYCLES: Final = (
    (Answer(A), Answer(B, h1=(30, 30, 40))),
    (Answer(A), Answer(B, h1=(30, 30, 40))),
    (Answer(A, h1=(70, 20, 10), model="model-b"), Answer(B, h1=(30, 30, 40), outcome=None)),
)
FORECAST_DEADLINE_MS: Final = 600_000
"""The longest forecast deadline after a cycle's due time (``cycle.py`` ``_MAX_DEADLINE_S``)."""


def transition(
    previous: ProviderBookState | None, state: ProviderBookState, at_ms: int
) -> ProviderStateRecord:
    quota = state is ProviderBookState.QUOTA
    return ProviderStateRecord(
        at_utc_ns=at_ms * NS_PER_MS,
        provider_id=A,
        account_id=ACCOUNT,
        previous=previous,
        state=state,
        until_utc_ns=(at_ms + 3_600_000) * NS_PER_MS if quota else None,
        disabled_reason=None,
        cause=None,
        consecutive_faults=0,
    )


@dataclass(frozen=True)
class Golden:
    """The golden journal and the books the real kernel produced for it."""

    journal: World
    books_a: Any
    books_b: Any

    @property
    def entries(self) -> tuple[JournalEntry, ...]:
        return self.journal.entries


@cache
def golden() -> Golden:
    """Cycles, labels, then the books of AS_OF_A and of AS_OF_B, the cycle 0 candidate and
    decision, and two provider transitions (OK to QUOTA, then back to OK)."""
    base = world(*CYCLES)
    samples = sample_records()
    base = base.plus(samples[RecordKind.CANDIDATE], samples[RecordKind.DECISION])
    books_a = books(scores, base, AS_OF_A)
    after_a = base.plus(*books_a.pending)
    books_b = books(scores, after_a, AS_OF_B)
    full = after_a.plus(
        *books_b.pending,
        transition(ProviderBookState.OK, ProviderBookState.QUOTA, boundary(1)),
        transition(ProviderBookState.QUOTA, ProviderBookState.OK, boundary(2)),
    )
    return Golden(full, books_a, books_b)


def reordered(
    given: World, order: Callable[[Sequence[JournalRecord]], list[JournalRecord]]
) -> World:
    return World(tuple(order(given.records)), given.packs)


def refusal(module: ModuleType, run: Callable[[], object]) -> str:
    """The refusal code ``run`` raises (an AssertionError when it does not refuse)."""
    try:
        run()
    except module.ReadViewRefusedError as error:
        return str(error.code)
    raise AssertionError("the view did not refuse")


def book_snapshot(entries: Sequence[JournalEntry]) -> tuple[ProviderStateRecord, ...]:
    """What the provider book holds for ``entries`` (``ProviderBook.snapshot()``): the last row
    of each (provider, account), in the book's key order."""
    latest: dict[tuple[str, str], ProviderStateRecord] = {}
    for entry in entries:
        record = entry.record
        if isinstance(record, ProviderStateRecord):
            latest[(record.provider_id.value, record.account_id or "")] = record
    return tuple(latest[key] for key in sorted(latest))


def status_of(module: ModuleType, entries: Sequence[JournalEntry], *, as_of_ms: int) -> Any:
    """``module.status_view`` with the provider book's snapshot of ``entries``."""
    return module.status_view(entries, as_of_ms=as_of_ms, providers=book_snapshot(entries))


def hashes(rows: Sequence[Any]) -> set[str]:
    return {row.score_sha256 for row in rows}


def mutant(old: str, new: str) -> ModuleType:
    """``readviews.py`` with exactly one occurrence of ``old`` replaced, as an in-memory module."""
    assert SOURCE.count(old) == 1, old
    code = compile(SOURCE.replace(old, new), "readviews_mutant.py", "exec")
    name = "readviews_mutant"
    assert name not in sys.modules
    module = ModuleType(name)
    sys.modules[name] = module
    try:
        exec(code, module.__dict__)  # noqa: S102 - product source under test, in memory
    finally:
        del sys.modules[name]
    return module


def red(check: Callable[[ModuleType], None], module: ModuleType) -> bool:
    """True when ``check`` fails on ``module``."""
    try:
        check(module)
    except Exception:  # noqa: BLE001 - any failure of the control is RED
        return True
    return False


# --- the controls: each holds on readviews.py and is RED on its mutant ---------------------------


def check_a_score_after_as_of_is_not_shown(module: ModuleType) -> None:
    given = golden()
    early = module.scoreboard_view(given.entries, as_of_ms=AS_OF_A - 1)
    assert early.cells == ()
    assert early.weights == ()
    between = module.scoreboard_view(given.entries, as_of_ms=BETWEEN)
    assert hashes(between.cells) == {row.score_sha256 for row in given.books_a.scores}


def check_the_latest_score_of_a_cell_is_shown(module: ModuleType) -> None:
    given = golden()
    view = module.scoreboard_view(given.entries, as_of_ms=AS_OF_B)
    assert hashes(view.cells) == {row.score_sha256 for row in given.books_b.scores}
    assert {row.score.as_of_ms for row in view.cells} == {AS_OF_B}
    assert {row.snapshot_sha256 for row in view.weights} == {
        row.snapshot_sha256 for row in given.books_b.weights
    }


def check_two_scores_of_one_cell_and_as_of_are_refused(module: ModuleType) -> None:
    given = golden()
    record = given.books_b.scores[0]
    other = record.score.model_copy(update={"n_late": record.score.n_late + 1})
    forged = ScoreRecord(at_utc_ns=NOW_NS, score=other, score_sha256=other.sha256())
    entries = given.journal.plus(forged).entries
    run = lambda: module.scoreboard_view(entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(module, run) == "READ_SCORE_AMBIGUOUS"


def by_kind_last(records: Sequence[JournalRecord]) -> list[JournalRecord]:
    """The records reversed: the books first, then the newest cycle's records."""
    return list(reversed(records))


def check_the_log_is_ordered_by_content(module: ModuleType) -> None:
    given = golden()
    forward = module.log_view(given.entries, as_of_ms=AS_OF_B)
    backward = module.log_view(reordered(given.journal, by_kind_last).entries, as_of_ms=AS_OF_B)
    assert forward == backward
    keys = [(row.cycle_ms, row.kind) for row in forward.rows]
    rank = {RecordKind.PREDICTION: 0, RecordKind.CANDIDATE: 1, RecordKind.DECISION: 2}
    assert keys == sorted(keys, key=lambda key: (key[0], rank[key[1]]))
    assert [row.kind for row in forward.rows[:2]] == [RecordKind.PREDICTION] * 2


def assert_inputs_shown_first(module: ModuleType, given: World, as_of_ms: int) -> None:
    """No row of the log is visible before the answer it stands on: every row is a PREDICTION
    shown from its receipt; a CANDIDATE and a DECISION never (neither record holds the exchange
    time it was made at), and the status count is the count of the visible log rows."""
    view = module.log_view(given.entries, as_of_ms=as_of_ms)
    for row in view.rows:
        assert type(row.record) is PredictionRecord, as_of_ms
        assert row.kind is RecordKind.PREDICTION, as_of_ms
        assert row.record.receipt_exch_ms <= as_of_ms
    status = status_of(module, given.entries, as_of_ms=as_of_ms)
    assert status.predictions == len(view.rows) == view.visible
    assert not hasattr(status, "candidates")


def cycle_zero_received(given: World) -> int:
    """The largest receipt of the cycle 0 answers on the sample candidate's symbol."""
    candidate = next(row for row in given.records if type(row) is CandidateRecord)
    return max(
        row.receipt_exch_ms
        for row in given.records
        if type(row) is PredictionRecord
        and (row.cycle_id, row.symbol) == (candidate.cycle_id, candidate.symbol)
    )


def check_nothing_derived_is_visible_before_its_inputs(module: ModuleType) -> None:
    given = golden().journal
    received = cycle_zero_received(given)
    assert received > boundary(0)
    for as_of in (boundary(0), received - 1):
        assert module.log_view(given.entries, as_of_ms=as_of).rows == ()
    assert any(type(row) is CandidateRecord for row in given.records)
    assert any(type(row) is DecisionRecord for row in given.records)
    view = module.log_view(given.entries, as_of_ms=received)
    assert [row.kind for row in view.rows] == [RecordKind.PREDICTION] * 4
    for as_of in (boundary(0), received - 1, received, AS_OF_A, AS_OF_B, LAST_SIGNED_MS):
        assert_inputs_shown_first(module, given, as_of)


def late_answer(given: World, delay_ms: int) -> PredictionRecord:
    """A further cycle 0 answer on the candidate's symbol, received ``delay_ms`` after the rest."""
    received = cycle_zero_received(given)
    candidate = next(row for row in given.records if type(row) is CandidateRecord)
    first = next(
        row
        for row in given.records
        if type(row) is PredictionRecord
        and (row.cycle_id, row.symbol) == (candidate.cycle_id, candidate.symbol)
    )
    model = "model-late"
    return PredictionRecord.model_validate(
        {
            **first.model_dump(mode="python"),
            "model_id": model,
            "prediction_id": prediction_id_of(
                first.cycle_id, first.symbol, first.provider, model, first.role
            ),
            "receipt_exch_ms": received + delay_ms,
        }
    )


def check_the_last_answer_bounds_what_is_derived(module: ModuleType) -> None:
    """A late answer of cycle 0 is shown from its own receipt, and the abort of cycle 0 (no
    exchange time of its own) counts only once that last answer of the cycle is in."""
    base = golden().journal
    received = cycle_zero_received(base)
    aborted = sample_records()[RecordKind.CYCLE_ABORTED]
    given = base.plus(late_answer(base, 1_000), aborted)
    entries = given.entries

    def seen(as_of: int) -> tuple[int, int]:
        rows = module.log_view(entries, as_of_ms=as_of).rows
        return (len(rows), status_of(module, entries, as_of_ms=as_of).cycles_aborted)

    times = (received, received + 999, received + 1_000)
    assert [seen(at) for at in times] == [(4, 0), (4, 0), (5, 1)]
    for as_of in times:
        assert_inputs_shown_first(module, given, as_of)


def check_a_derived_record_without_answers_is_hidden(module: ModuleType) -> None:
    given = golden().journal.without(PredictionRecord)
    assert module.log_view(given.entries, as_of_ms=AS_OF_B).rows == ()
    assert status_of(module, given.entries, as_of_ms=AS_OF_B).predictions == 0


def skip(index: int, symbol: str | None, reasons: tuple[str, ...]) -> CycleSkippedRecord:
    return CycleSkippedRecord(
        at_utc_ns=boundary(index) * NS_PER_MS,
        cycle_id=cycle_id_of(boundary(index)),
        boundary_exch_ms=boundary(index),
        symbol=symbol,
        reason_codes=reasons,
    )


STALE: Final = ("NTC.STALE_MARKET_DATA",)


def skipping() -> World:
    """Cycle 1 skips XAUUSDT (twice, an exact repeat) and BTCUSDT; cycle 3 is skipped whole
    (twice, an exact repeat) and never starts."""
    return golden().journal.plus(
        skip(1, "XAUUSDT", STALE),
        skip(1, "BTCUSDT", STALE),
        skip(1, "XAUUSDT", STALE),
        skip(3, None, STALE),
        skip(3, None, STALE),
    )


def check_skips_count_distinct_cycles_and_symbols(module: ModuleType) -> None:
    given = skipping()
    late = status_of(module, given.entries, as_of_ms=boundary(3))
    assert (late.cycles_started, late.cycles_skipped, late.symbols_skipped) == (3, 1, 2)
    before = status_of(module, given.entries, as_of_ms=boundary(3) - 1)
    assert (before.cycles_skipped, before.symbols_skipped) == (0, 2)
    first = status_of(module, given.entries, as_of_ms=boundary(1) - 1)
    assert (first.cycles_skipped, first.symbols_skipped) == (0, 0)


def check_two_skips_of_one_key_are_refused(module: ModuleType) -> None:
    other = skip(1, "XAUUSDT", (*STALE, "PROV.DISABLED"))
    entries = skipping().plus(other).entries
    run = lambda: status_of(module, entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(module, run) == "READ_SKIP_AMBIGUOUS"


def check_an_end_without_its_cycle_is_refused(module: ModuleType) -> None:
    entries = World((sample_records()[RecordKind.CYCLE_ABORTED],), {}).entries
    run = lambda: status_of(module, entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(module, run) == "READ_CYCLE_END_UNKNOWN"


def cycle_received(given: World, index: int) -> int:
    """The largest receipt of every answer of cycle ``index`` (all symbols)."""
    cycle = cycle_id_of(boundary(index))
    return max(
        row.receipt_exch_ms
        for row in given.records
        if isinstance(row, PredictionRecord) and row.cycle_id == cycle
    )


def finished(given: World, index: int, *, extra: tuple[str, ...] = ()) -> CycleFinishedRecord:
    """The COMPLETE finish of cycle ``index`` as the cycle engine journals it (``cycle.py``): its
    start's entry hash, each brain's recorded call (a call that ended ABSTAIN with its reason, as
    the original context's ``Abstain`` gives it), every PREDICTION of the cycle and ``extra``,
    written after the last answer and the last call."""
    cycle = cycle_id_of(boundary(index))
    start_hash, pack_sha = "", ""
    written = (cycle_received(given, index) + 1) * NS_PER_MS
    requests: list[CycleRequestFinish] = []
    for entry in given.entries:
        record = entry.record
        if (
            isinstance(record, (CycleStartedRecord, CycleStartedRecordV2))
            and record.cycle_id == cycle
        ):
            start_hash, pack_sha = entry.record_hash, record.pack_sha256
        elif isinstance(record, AiCallRecord) and record.cycle_id == cycle:
            reason = record.result.reason
            requests.append(
                CycleRequestFinish(
                    provider_id=record.result.provider_id,
                    request_id=record.request_id,
                    attempt=record.attempt,
                    state=CycleRequestState.RESULT_RECORDED,
                    result_record_hash=entry.record_hash,
                    reason_code=None if reason is None else reason.value,
                )
            )
            written = max(written, record.at_utc_ns + 1)
    named = {
        row.prediction_id
        for row in given.records
        if isinstance(row, PredictionRecord) and row.cycle_id == cycle
    }
    return CycleFinishedRecord(
        at_utc_ns=written,
        cycle_id=cycle,
        started_record_hash=start_hash,
        pack_sha256=pack_sha,
        state=CycleFinishState.COMPLETE,
        requests=tuple(sorted(requests, key=lambda row: row.request_id)),
        prediction_ids=tuple(sorted({*named, *extra})),
    )


@cache
def ending() -> World:
    """Cycle 0 finishes after its answers, cycle 1 is aborted (CRASH) after its answers, cycle 2
    stays open."""
    base = golden().journal
    aborted = CycleAbortedRecord(
        at_utc_ns=(cycle_received(base, 1) + 1) * NS_PER_MS,
        cycle_id=cycle_id_of(boundary(1)),
        reason=AbortReason.CRASH,
    )
    return base.plus(finished(base, 0), aborted)


def moments(given: World) -> list[int]:
    """Every boundary and receipt of ``given`` and the ms before it, and the ends of time."""
    times = {0, AS_OF_A, AS_OF_B, LAST_SIGNED_MS}
    for row in given.records:
        if isinstance(row, (CycleStartedRecord, CycleStartedRecordV2, CycleSkippedRecord)):
            times.add(row.boundary_exch_ms)
        elif isinstance(row, PredictionRecord):
            times.add(row.receipt_exch_ms)
    return sorted({at - step for at in times for step in (0, 1) if at - step >= 0})


def check_cycle_ends_never_outnumber_started_cycles(module: ModuleType) -> None:
    """At every as_of of the fixture journals with cycle ends (the golden one with the sample
    abort of cycle 0 twice, the skipping one, the ending one, the gated one) no cycle ends before
    it started."""
    aborted = sample_records()[RecordKind.CYCLE_ABORTED]
    for given in (golden().journal.plus(aborted, aborted), skipping(), ending(), gated()):
        entries = given.entries
        for as_of in moments(given):
            status = status_of(module, entries, as_of_ms=as_of)
            ended = status.cycles_finished + status.cycles_aborted
            assert ended <= status.cycles_started, as_of


def check_a_cycle_end_counts_once_its_answers_are_in(module: ModuleType) -> None:
    given = ending()
    entries = given.entries

    def ends(as_of: int) -> tuple[int, int, int]:
        status = status_of(module, entries, as_of_ms=as_of)
        return (status.cycles_started, status.cycles_finished, status.cycles_aborted)

    zero, one = cycle_received(given, 0), cycle_received(given, 1)
    assert boundary(0) < zero < boundary(1) < one < boundary(2)
    assert [ends(at) for at in (boundary(0), zero - 1, zero)] == [(1, 0, 0), (1, 0, 0), (1, 1, 0)]
    assert [ends(at) for at in (boundary(1), one - 1, one)] == [(2, 1, 0), (2, 1, 0), (2, 1, 1)]
    assert ends(LAST_SIGNED_MS) == (3, 1, 1)


def check_a_finish_naming_an_unknown_answer_is_refused(module: ModuleType) -> None:
    base = golden().journal
    named = base.plus(finished(base, 0)).entries
    assert status_of(module, named, as_of_ms=AS_OF_B).cycles_finished == 1
    zero = cycle_id_of(boundary(0))
    foreign = next(
        row.prediction_id
        for row in base.records
        if isinstance(row, PredictionRecord) and row.cycle_id == zero
    )
    of_another_cycle = base.plus(finished(base, 1, extra=(foreign,))).entries
    absent = base.without(PredictionRecord).plus(finished(base, 0)).entries
    for entries in (of_another_cycle, absent):
        run = lambda entries=entries: status_of(module, entries, as_of_ms=AS_OF_B)  # noqa: E731
        assert refusal(module, run) == "READ_PREDICTION_UNKNOWN"


def again(record: JournalRecord, delay_ns: int) -> JournalRecord:
    """``record`` written again ``delay_ns`` later in host time: the same content."""
    return record.model_copy(update={"at_utc_ns": record.at_utc_ns + delay_ns})


def check_a_repeat_written_later_is_the_same_record(module: ModuleType) -> None:
    """A PREDICTION, a CANDIDATE and a CYCLE_SKIPPED written again later (host time) are the same
    records, whether the repeat is after or before the original in the journal, and the log shows
    the earliest written copy."""
    given = skipping()
    kinds = (PredictionRecord, CandidateRecord, CycleSkippedRecord)
    originals = [next(row for row in given.records if type(row) is kind) for kind in kinds]
    repeats = [again(row, 1_000) for row in originals]
    after, before = given.plus(*repeats), given.plus(*repeats, front=True)
    for as_of in (boundary(1), AS_OF_B, LAST_SIGNED_MS):
        log = module.log_view(given.entries, as_of_ms=as_of)
        status = status_of(module, given.entries, as_of_ms=as_of)
        assert log.rows
        assert status.symbols_skipped == 2
        for repeated in (after, before):
            assert module.log_view(repeated.entries, as_of_ms=as_of) == log
            assert status_of(module, repeated.entries, as_of_ms=as_of) == status


@cache
def gated() -> World:
    """Cycle 0 as the engine closes it, then the gate's verdict: a version 2 START, Claude's call
    and answers (received 4 s after the boundary), Codex's call ending ABSTAIN (PROV.TIMEOUT) at
    the forecast deadline with no PREDICTION, the COMPLETE CYCLE_FINISHED written after it (the
    pool's closed cycle, ``pool._cycle``), then the sample CANDIDATE on a symbol Claude answered."""
    base = world((Answer(A), Answer(B)))
    start = next(row for row in base.records if isinstance(row, CycleStartedRecord))
    policy = CycleStartedRecordV2.model_validate(
        {**start.model_dump(mode="python"), "v": 2, "horizons_s": (3_600,), "pool_min_ok": 1}
    )
    call = next(
        row for row in base.records if isinstance(row, AiCallRecord) and row.result.provider_id is B
    )
    late_ns = (boundary(0) + FORECAST_DEADLINE_MS) * NS_PER_MS
    timed_out = BrainCallResult.model_validate(
        {
            **call.result.model_dump(mode="python"),
            "outcome": CallOutcome.ABSTAIN,
            "reason": BrainReason.TIMEOUT,
            "output_json": None,
            "output_sha256": None,
            "received_utc_ns": late_ns,
            "latency_ms": FORECAST_DEADLINE_MS,
            "exit_code": None,
            "usage": call.result.usage,
        }
    )
    failed = AiCallRecord.model_validate(
        {
            **call.model_dump(mode="python"),
            "at_utc_ns": late_ns + 1,
            "deadline_utc_ns": late_ns,
            "result": timed_out,
            "check": CheckStatus.NOT_CHECKED,
        }
    )
    answered = [
        row
        for row in base.records
        if (isinstance(row, AiCallRecord) and row.result.provider_id is A)
        or (isinstance(row, PredictionRecord) and row.provider is A)
    ]
    closed = World((policy, *answered, failed), base.packs)
    finish = finished(closed, 0)
    candidate = sample_records()[RecordKind.CANDIDATE]
    return closed.plus(finish, again(candidate, finish.at_utc_ns + 1 - candidate.at_utc_ns))


def check_a_gate_verdict_is_never_shown_by_as_of(module: ModuleType) -> None:
    """On the gated journal Claude answered 4 s after the boundary and the cycle closed only after
    Codex's call ended at the forecast deadline. The CANDIDATE is the gate's verdict at the gate's
    own exchange time, which no record holds: no as_of shows it, neither at Claude's receipt
    (minutes before its pool could exist) nor after the cycle closed. Claude's answers are shown
    from their receipt."""
    given = gated()
    entries = given.entries
    received = cycle_received(given, 0)
    deadline = boundary(0) + FORECAST_DEADLINE_MS
    assert boundary(0) < received < deadline
    assert [type(row) for row in given.records[-2:]] == [CycleFinishedRecord, CandidateRecord]
    answers = sum(1 for row in given.records if type(row) is PredictionRecord)
    assert answers > 0
    for as_of in (*moments(given), deadline, deadline + 1):
        assert_inputs_shown_first(module, given, as_of)
    assert module.log_view(entries, as_of_ms=received).visible == answers
    assert status_of(module, entries, as_of_ms=deadline).cycles_finished == 1


def check_two_starts_of_one_cycle_are_refused(module: ModuleType) -> None:
    """A CYCLE_STARTED written again later is the same start; another start of the same cycle (a
    different brain list, or a version 2 policy) refuses every view that joins cycles."""
    base = golden().journal
    start = next(row for row in base.records if isinstance(row, CycleStartedRecord))
    rewritten = base.plus(again(start, 1_000)).entries
    for view in (partial(status_of, module), module.log_view):
        assert view(rewritten, as_of_ms=AS_OF_B) == view(base.entries, as_of_ms=AS_OF_B)
    fields = start.model_dump(mode="python")
    fewer = CycleStartedRecord.model_validate({**fields, "providers": (A,)})
    policy = CycleStartedRecordV2.model_validate(
        {**fields, "v": 2, "horizons_s": (3_600,), "pool_min_ok": 1}
    )
    for other in (fewer, policy):
        entries = base.plus(other).entries
        for view in (partial(status_of, module), module.log_view):
            run = lambda view=view, entries=entries: view(entries, as_of_ms=AS_OF_B)  # noqa: E731
            assert refusal(module, run) == "READ_CYCLE_AMBIGUOUS"


def check_an_aggregate_weights_each_cell_by_its_scored_rows(module: ModuleType) -> None:
    view = module.scoreboard_view(golden().entries, as_of_ms=AS_OF_B)
    cells = [
        row.score for row in view.cells if row.cell.provider is A and row.cell.horizon_s == 3_600
    ]
    assert sorted(cell.n_forecast for cell in cells) == [1, 2]
    assert len({cell.mean_brier for cell in cells}) == 2
    scored = [cell.n_forecast + cell.n_abstain for cell in cells]
    expected = quantised(
        sum((cell.mean_brier * n for cell, n in zip(cells, scored, strict=True)), Decimal(0))
        / sum(scored)
    )
    (aggregate,) = [row for row in view.aggregates if row.provider is A and row.horizon_s == 3_600]
    assert aggregate.cells == 2
    assert aggregate.n_forecast == 3
    assert aggregate.mean_brier == expected
    assert aggregate.hit_rate == quantised(Decimal(sum(cell.hits for cell in cells)) / 3)


def check_the_book_row_is_the_tile(module: ModuleType) -> None:
    view = status_of(module, golden().entries, as_of_ms=AS_OF_B)
    (tile,) = view.providers
    assert (tile.provider_id, tile.account_id) == (A, ACCOUNT)
    assert tile.state is ProviderBookState.OK
    assert tile.display is ProviderDisplay.CONNECTED


def check_a_record_without_its_cycle_is_refused(module: ModuleType) -> None:
    entries = golden().journal.without(CycleStartedRecord).entries
    run = lambda: module.log_view(entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(module, run) == "READ_CYCLE_UNKNOWN"


def check_the_latest_calibration_is_shown(module: ModuleType) -> None:
    given = golden()
    early = module.calibration_view(given.entries, as_of_ms=AS_OF_A - 1)
    assert (early.snapshot, early.snapshot_sha256) == (None, None)
    between = module.calibration_view(given.entries, as_of_ms=BETWEEN)
    assert between.snapshot_sha256 == given.books_a.calibration.snapshot_sha256
    late = module.calibration_view(given.entries, as_of_ms=AS_OF_B)
    assert late.snapshot_sha256 == given.books_b.calibration.snapshot_sha256
    assert late.snapshot == given.books_b.calibration.snapshot


VISIBLE_CALL: Final = "if not visible:"
"""The log's current visibility guard; the mutants below widen only legacy derived records."""


def receipt_bound(kind: str, symbol: str) -> str:
    """A mutant of ``VISIBLE_CALL``: ``kind`` records are shown once their cycle boundary and the
    last receipt of the PREDICTIONs of their (cycle, ``record.<symbol>``) are at or before as_of,
    and hidden without such a PREDICTION. This is the bound the r2 source gave a DECISION and the
    r4a source gave a CANDIDATE."""
    inputs = (
        "[row.receipt_exch_ms for row in journal.logs.values() if type(row) is PredictionRecord"
        f" and (row.cycle_id, row.symbol) == (record.cycle_id, record.{symbol})]"
    )
    return (
        f"if not (visible or (type(record) is {kind}"
        f" and bool({inputs}) and max([cycle_ms, *{inputs}]) <= as_of_ms)):"
    )


CONTROLS: Final[tuple[tuple[str, Callable[[ModuleType], None], str, str], ...]] = (
    (
        "score_after_as_of_hidden",
        check_a_score_after_as_of_is_not_shown,
        "latest = journal.scores.latest(as_of_ms)",
        "latest = journal.scores.latest(MAX_INT64)",
    ),
    (
        "latest_score_shown",
        check_the_latest_score_of_a_cell_is_shown,
        "at = history[position - 1]",
        "at = history[0]",
    ),
    (
        "conflicting_scores_refused",
        check_two_scores_of_one_cell_and_as_of_are_refused,
        "seen.setdefault(identity, digest) != digest",
        "False",
    ),
    (
        "log_content_order",
        check_the_log_is_ordered_by_content,
        "return sorted(rows.values(), key=_log_key)",
        "return list(rows.values())",
    ),
    (
        "prediction_from_receipt",
        check_nothing_derived_is_visible_before_its_inputs,
        "and record.receipt_exch_ms <= as_of_ms",
        "and record.as_of_exch_ms <= as_of_ms",
    ),
    (
        "derived_not_at_cycle_boundary",
        check_nothing_derived_is_visible_before_its_inputs,
        VISIBLE_CALL,
        (
            "if not (visible or (type(record) in (CandidateRecord, DecisionRecord)"
            " and cycle_ms <= as_of_ms)):"
        ),
    ),
    (
        "decision_hidden_without_exchange_time",
        check_nothing_derived_is_visible_before_its_inputs,
        VISIBLE_CALL,
        receipt_bound("DecisionRecord", "outcome.symbol"),
    ),
    (
        "candidate_hidden_without_gate_time",
        check_a_gate_verdict_is_never_shown_by_as_of,
        VISIBLE_CALL,
        receipt_bound("CandidateRecord", "symbol"),
    ),
    (
        "derived_after_last_answer",
        check_the_last_answer_bounds_what_is_derived,
        "cycle_answered[cycle_id] = max(cycle_answered.get(cycle_id, received), received)",
        "cycle_answered.setdefault(cycle_id, received)",
    ),
    (
        "derived_without_answers_hidden",
        check_a_derived_record_without_answers_is_hidden,
        "return isinstance(record, PredictionRecord) and",
        "return not isinstance(record, PredictionRecord) or",
    ),
    (
        "whole_cycle_skips_only",
        check_skips_count_distinct_cycles_and_symbols,
        "cycles_skipped=sum(1 for _, symbol in skips if symbol is None)",
        "cycles_skipped=len(skips)",
    ),
    (
        "skips_without_repeats",
        check_skips_count_distinct_cycles_and_symbols,
        "self.skips[key] = row",
        "self.skips[(str(len(self.skips)), row.symbol)] = row",
    ),
    (
        "conflicting_skips_refused",
        check_two_skips_of_one_key_are_refused,
        "seen.setdefault(key, digest) != digest",
        "False",
    ),
    (
        "cycle_end_join",
        check_an_end_without_its_cycle_is_refused,
        'raise ReadViewRefusedError("READ_CYCLE_END_UNKNOWN")',
        "continue",
    ),
    (
        "cycle_end_by_as_of",
        check_cycle_ends_never_outnumber_started_cycles,
        (
            "if visible is not None and"
            " max(_end_inputs_ms(row, journal, cycle_ms), visible) <= as_of_ms:"
        ),
        (
            "if visible is not None and"
            " max(_end_inputs_ms(row, journal, cycle_ms), visible) <= MAX_INT64:"
        ),
    ),
    (
        "finish_after_its_answers",
        check_a_cycle_end_counts_once_its_answers_are_in,
        "inputs.append(named[1])",
        "inputs.append(cycle_ms)",
    ),
    (
        "abort_after_the_cycle_answers",
        check_a_cycle_end_counts_once_its_answers_are_in,
        "return max(cycle_ms, journal.cycle_answered.get(row.cycle_id, cycle_ms))",
        "return cycle_ms",
    ),
    (
        "finish_answers_join",
        check_a_finish_naming_an_unknown_answer_is_refused,
        'raise ReadViewRefusedError("READ_PREDICTION_UNKNOWN")',
        "continue",
    ),
    (
        "log_repeat_by_content",
        check_a_repeat_written_later_is_the_same_record,
        "content = _content_sha256(record)",
        "content = canonical_sha256(record.body())",
    ),
    (
        "skip_repeat_by_content",
        check_a_repeat_written_later_is_the_same_record,
        "digest = _content_sha256(row)",
        "digest = canonical_sha256(row.body())",
    ),
    (
        "repeat_shows_earliest_write",
        check_a_repeat_written_later_is_the_same_record,
        "if shown is None or record.at_utc_ns < shown.at_utc_ns:",
        "if True:",
    ),
    (
        "conflicting_starts_refused",
        check_two_starts_of_one_cycle_are_refused,
        "started.setdefault(row.cycle_id, content) != content",
        "False",
    ),
    (
        "start_repeat_by_content",
        check_two_starts_of_one_cycle_are_refused,
        "content = _content_sha256(row)\n        started = self.started",
        "content = canonical_sha256(row.body())\n        started = self.started",
    ),
    (
        "aggregate_weighted",
        check_an_aggregate_weights_each_cell_by_its_scored_rows,
        "weight += scored",
        "weight += 1",
    ),
    (
        "book_row_tile",
        check_the_book_row_is_the_tile,
        "            state=record.state,\n",
        "            state=record.previous or record.state,\n",
    ),
    (
        "cycle_join",
        check_a_record_without_its_cycle_is_refused,
        'raise ReadViewRefusedError("READ_CYCLE_UNKNOWN")',
        "continue",
    ),
    (
        "latest_calibration",
        check_the_latest_calibration_is_shown,
        "((), row.snapshot.as_of_ms, row.snapshot_sha256, row.snapshot)",
        "((), 0, row.snapshot_sha256, row.snapshot)",
    ),
)


@pytest.mark.parametrize(
    ("check", "old", "new"),
    [control[1:] for control in CONTROLS],
    ids=[control[0] for control in CONTROLS],
)
def test_a_control_holds_and_its_mutant_turns_it_red(
    check: Callable[[ModuleType], None], old: str, new: str
) -> None:
    check(readviews)
    assert red(check, mutant(old, new))


def test_the_unchanged_source_as_a_mutant_module_stays_green() -> None:
    """The in-memory module is a faithful copy: an identity mutant passes every control."""
    same = mutant("MAX_LOG_ROWS: Final = 4_096", "MAX_LOG_ROWS: Final = 4_096")
    for control in CONTROLS:
        assert not red(control[1], same), control[0]


# --- the golden views ----------------------------------------------------------------------------


def test_the_views_are_the_admin_read_verbs() -> None:
    assert set(readviews.VIEW_VERBS) <= set(READ_VERBS)
    assert len(set(readviews.VIEW_VERBS)) == 5


def test_the_status_counts_on_the_golden_journal() -> None:
    entries = golden().entries
    view = status_of(readviews, entries, as_of_ms=AS_OF_B)
    assert (view.cycles_started, view.cycles_skipped, view.cycles_aborted) == (3, 0, 0)
    assert (view.symbols_skipped, view.cycles_finished) == (0, 0)
    assert view.latest_cycle_ms == boundary(2)
    predictions = sum(1 for e in entries if type(e.record) is PredictionRecord)
    assert view.predictions == predictions
    assert sum(1 for e in entries if type(e.record) is CandidateRecord) == 1
    assert sum(1 for e in entries if type(e.record) is DecisionRecord) == 1
    assert not hasattr(view, "candidates")
    assert not hasattr(view, "decisions")
    assert (view.score_as_of_ms, view.weights_as_of_ms, view.calibration_as_of_ms) == (
        AS_OF_B,
        AS_OF_B,
        AS_OF_B,
    )
    early = status_of(readviews, entries, as_of_ms=AS_OF_A)
    assert (early.cycles_started, early.latest_cycle_ms) == (2, boundary(1))
    assert (early.score_as_of_ms, early.calibration_as_of_ms) == (AS_OF_A, AS_OF_A)


def test_a_symbol_skip_is_not_a_skipped_cycle_and_an_abort_counts_after_its_answers() -> None:
    """A per-symbol skip inside a started cycle counts as a skipped symbol at its boundary; an
    abort carries no exchange time and counts once its cycle's answers are in (module docstring).
    The bound itself is the control ``cycle_end_by_as_of`` and ``abort_after_the_cycle_answers``."""
    aborted = sample_records()[RecordKind.CYCLE_ABORTED]
    given = golden().journal.plus(skip(1, "XAUUSDT", STALE), aborted, aborted)
    received = cycle_received(given, 0)
    late = status_of(readviews, given.entries, as_of_ms=AS_OF_B)
    assert (late.cycles_skipped, late.symbols_skipped, late.cycles_aborted) == (0, 1, 1)
    before = status_of(readviews, given.entries, as_of_ms=boundary(0) - 1)
    assert (before.cycles_started, before.cycles_aborted) == (0, 0)
    first = status_of(readviews, given.entries, as_of_ms=boundary(0))
    assert (first.cycles_started, first.symbols_skipped, first.cycles_aborted) == (1, 0, 0)
    waiting = status_of(readviews, given.entries, as_of_ms=received - 1)
    assert (waiting.cycles_started, waiting.cycles_aborted) == (1, 0)
    answered = status_of(readviews, given.entries, as_of_ms=received)
    assert (answered.cycles_started, answered.cycles_aborted) == (1, 1)


def test_the_log_rows_are_the_structured_records() -> None:
    entries = golden().entries
    view = readviews.log_view(entries, as_of_ms=AS_OF_B)
    expected = {
        canonical_sha256(e.record.body()) for e in entries if type(e.record) is PredictionRecord
    }
    assert {row.record_sha256 for row in view.rows} == expected
    assert view.visible == len(expected)
    assert {row.kind for row in view.rows} == {RecordKind.PREDICTION}
    for row in view.rows:
        assert row.record_sha256 == canonical_sha256(row.record.body())
        assert row.kind is row.record.kind
        assert row.cycle_ms in {boundary(index) for index in range(len(CYCLES))}


def test_the_log_limit_keeps_the_newest_rows() -> None:
    entries = golden().entries
    full = readviews.log_view(entries, as_of_ms=AS_OF_B)
    short = readviews.log_view(entries, as_of_ms=AS_OF_B, limit=3)
    assert short.rows == full.rows[-3:]
    assert short.visible == full.visible


def test_an_exact_repeat_is_one_record() -> None:
    given = golden()
    repeated = given.journal.plus(given.books_b.scores[0], sample_records()[RecordKind.DECISION])
    assert readviews.scoreboard_view(repeated.entries, as_of_ms=AS_OF_B) == (
        readviews.scoreboard_view(given.entries, as_of_ms=AS_OF_B)
    )
    assert readviews.log_view(repeated.entries, as_of_ms=AS_OF_B) == readviews.log_view(
        given.entries, as_of_ms=AS_OF_B
    )


def test_two_snapshots_of_one_pool_or_day_are_refused() -> None:
    given = golden()
    weights = given.books_b.weights[0].snapshot
    other = weights.model_copy(update={"w_clim": weights.w_clim + Decimal("0.01")})
    forged = WeightSnapshotRecord(at_utc_ns=NOW_NS, snapshot=other, snapshot_sha256=other.sha256())
    entries = given.journal.plus(forged).entries
    run = lambda: readviews.scoreboard_view(entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(readviews, run) == "READ_WEIGHTS_AMBIGUOUS"
    maps = given.books_b.calibration.snapshot
    shorter = maps.model_copy(update={"cells": maps.cells[1:]})
    forged_maps = CalibrationSnapshotRecord(
        at_utc_ns=NOW_NS, snapshot=shorter, snapshot_sha256=shorter.sha256()
    )
    maps_entries = given.journal.plus(forged_maps).entries
    read_maps = lambda: readviews.calibration_view(maps_entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(readviews, read_maps) == "READ_CALIBRATION_AMBIGUOUS"


def test_two_predictions_of_one_id_are_refused() -> None:
    given = golden()
    original = next(row for row in given.journal.records if type(row) is PredictionRecord)
    assert original.confidence_pct is not None
    other = original.model_copy(update={"confidence_pct": (original.confidence_pct + 1) % 101})
    entries = given.journal.plus(other).entries
    run = lambda: readviews.log_view(entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(readviews, run) == "READ_LOG_AMBIGUOUS"


@pytest.mark.parametrize("value", [-1, 2**63, True, "1", 1.0, None])
def test_an_as_of_out_of_range_is_refused(value: Any) -> None:
    entries = golden().entries
    views: tuple[Callable[..., object], ...] = (
        partial(readviews.status_view, providers=()),
        readviews.scoreboard_view,
        readviews.calibration_view,
        readviews.log_view,
    )
    for view in views:
        run = lambda view=view: view(entries, as_of_ms=value)  # noqa: E731
        assert refusal(readviews, run) == "READ_AS_OF_REQUIRED"


@pytest.mark.parametrize("limit", [0, 4_097, True, "5"])
def test_a_log_limit_out_of_range_is_refused(limit: Any) -> None:
    run = lambda: readviews.log_view(golden().entries, as_of_ms=AS_OF_B, limit=limit)  # noqa: E731
    assert refusal(readviews, run) == "READ_LIMIT_REFUSED"


def test_entries_or_provider_rows_that_are_not_native_are_refused() -> None:
    entries = golden().entries
    records = [entry.record for entry in entries]
    run = lambda: readviews.status_view(records, as_of_ms=AS_OF_B, providers=())  # type: ignore[arg-type]  # noqa: E731
    assert refusal(readviews, run) == "READ_ENTRIES_REQUIRED"
    run = lambda: readviews.status_view(iter(entries), as_of_ms=AS_OF_B, providers=())  # type: ignore[arg-type]  # noqa: E731
    assert refusal(readviews, run) == "READ_ENTRIES_REQUIRED"
    rows: tuple[Any, ...] = (iter(book_snapshot(entries)), [entries[0]], "rows")
    for given in rows:
        read = partial(readviews.status_view, entries, as_of_ms=AS_OF_B, providers=given)
        assert refusal(readviews, read) == "READ_PROVIDERS_REQUIRED"


def test_an_empty_journal_gives_empty_views() -> None:
    assert readviews.scoreboard_view((), as_of_ms=AS_OF_B) == readviews.ScoreboardView(
        as_of_ms=AS_OF_B, cells=(), aggregates=(), weights=()
    )
    assert readviews.log_view((), as_of_ms=AS_OF_B).rows == ()
    status = readviews.status_view((), as_of_ms=AS_OF_B, providers=())
    assert status.providers == ()
    assert (status.latest_cycle_ms, status.score_as_of_ms) == (None, None)


def test_an_aborted_cycle_record_is_the_sample_of_cycle_zero() -> None:
    """The golden journal's cycle 0 is the cycle of the record builders' samples."""
    aborted = sample_records()[RecordKind.CYCLE_ABORTED]
    assert isinstance(aborted, CycleAbortedRecord)
    assert aborted.cycle_id == cycle_id_of(boundary(0))


def assert_projection_matches(
    projection: readviews.BrainReadProjection, entries: Sequence[JournalEntry], as_of_ms: int
) -> None:
    """A retained owner and a fresh restoration expose the same existing view contracts."""
    assert projection.scoreboard_view(as_of_ms=as_of_ms) == readviews.scoreboard_view(
        entries, as_of_ms=as_of_ms
    )
    assert projection.calibration_view(as_of_ms=as_of_ms) == readviews.calibration_view(
        entries, as_of_ms=as_of_ms
    )
    assert projection.log_view(as_of_ms=as_of_ms, limit=3) == readviews.log_view(
        entries, as_of_ms=as_of_ms, limit=3
    )
    assert projection.status_view(as_of_ms=as_of_ms, providers=book_snapshot(entries)) == status_of(
        readviews, entries, as_of_ms=as_of_ms
    )


@pytest.mark.parametrize("build", [skipping, ending, gated])
@pytest.mark.parametrize("reverse", [False, True])
def test_projection_folds_chunked_tails_and_preserves_historical_reads(
    build: Callable[[], World], *, reverse: bool
) -> None:
    given = build()
    if reverse:
        given = reordered(given, by_kind_last)
    entries = given.entries
    projection = readviews.BrainReadProjection()
    for entry in entries:
        projection.extend((entry,))
    assert projection.entry_count == len(entries)
    for at in (LAST_SIGNED_MS, AS_OF_A, 0, AS_OF_B):
        assert_projection_matches(projection, entries, at)


def test_projection_queries_do_not_fold_or_hash_the_restored_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given = ending()
    entries = given.entries
    folded: list[JournalRecord] = []
    hashed: list[JournalRecord] = []
    body_hashes: list[Any] = []
    original_fold = readviews._Journal.fold
    original_hash = readviews._content_sha256
    original_body_hash = canonical_sha256

    def fold(owner: Any, entry: JournalEntry, position: int) -> None:
        folded.append(entry.record)
        original_fold(owner, entry, position)

    def digest(record: JournalRecord) -> str:
        hashed.append(record)
        return original_hash(record)

    def body_digest(value: Any) -> str:
        body_hashes.append(value)
        return original_body_hash(value)

    monkeypatch.setattr(readviews._Journal, "fold", fold)
    monkeypatch.setattr(readviews, "_content_sha256", digest)
    monkeypatch.setattr(readviews, "canonical_sha256", body_digest)
    cut = len(entries) // 2
    projection = readviews.BrainReadProjection(entries[:cut])
    projection.extend(entries[cut:])
    assert len(folded) == len(entries)
    work = (len(folded), len(hashed), len(body_hashes))
    for at in (AS_OF_B, AS_OF_A, LAST_SIGNED_MS, AS_OF_A):
        projection.scoreboard_view(as_of_ms=at)
        projection.calibration_view(as_of_ms=at)
        projection.log_view(as_of_ms=at)
        projection.status_view(as_of_ms=at, providers=book_snapshot(entries))
    assert (len(folded), len(hashed), len(body_hashes)) == work
    extra = given.plus(skip(3, None, STALE)).entries[-1:]
    projection.extend(extra)
    assert len(folded) == len(entries) + len(extra)
    assert len(hashed) == work[1] + len(extra)
    assert (
        projection.status_view(
            as_of_ms=boundary(3), providers=book_snapshot(entries)
        ).cycles_skipped
        == 1
    )


def test_projection_backdated_snapshots_fill_earlier_reads_without_replacing_later_ones() -> None:
    given = golden()
    entries = given.entries
    older = tuple(entry for entry in entries if entry.record in given.books_a.pending)
    newer = tuple(entry for entry in entries if entry not in older)
    assert older
    projection = readviews.BrainReadProjection(newer)
    before = projection.scoreboard_view(as_of_ms=AS_OF_A)
    assert before.cells == ()
    assert before.weights == ()
    assert projection.calibration_view(as_of_ms=AS_OF_A).snapshot is None
    later = projection.scoreboard_view(as_of_ms=AS_OF_B)
    projection.extend(older)
    assert_projection_matches(projection, entries, AS_OF_A)
    assert_projection_matches(projection, entries, AS_OF_B)
    assert projection.scoreboard_view(as_of_ms=AS_OF_B) == later
    assert before.cells == ()


def test_projection_an_earlier_written_repeat_replaces_only_the_log_copy() -> None:
    given = golden().journal
    original = next(row for row in given.records if isinstance(row, PredictionRecord))
    later = again(original, 1_000)
    records = tuple(later if row == original else row for row in given.records)
    base = World(records, given.packs)
    projection = readviews.BrainReadProjection(base.entries)
    before = projection.log_view(as_of_ms=AS_OF_B)
    full = base.plus(original)
    projection.extend(full.entries[len(base.entries) :])
    assert_projection_matches(projection, full.entries, AS_OF_B)
    before_row = next(row for row in before.rows if row.record == later)
    after_row = next(
        row for row in projection.log_view(as_of_ms=AS_OF_B).rows if row.record == original
    )
    assert before_row.record.at_utc_ns > after_row.record.at_utc_ns
    assert before_row.record_sha256 != after_row.record_sha256
    assert before.visible == projection.log_view(as_of_ms=AS_OF_B).visible


def test_projection_validates_a_whole_tail_before_advancing_any_fact() -> None:
    given = golden().journal
    entries = given.entries
    cut = len(entries) // 2
    projection = readviews.BrainReadProjection(entries[:cut])
    read_before = projection.scoreboard_view(as_of_ms=AS_OF_B)
    malformed: Any = [entries[cut], object()]
    with pytest.raises(readviews.ReadViewRefusedError) as caught:
        projection.extend(malformed)
    assert caught.value.code == "READ_ENTRIES_REQUIRED"
    assert projection.entry_count == cut
    assert projection.scoreboard_view(as_of_ms=AS_OF_B) == read_before
    projection.extend(entries[cut:])
    assert_projection_matches(projection, entries, AS_OF_B)


def test_projection_ambiguity_is_visible_before_its_time_and_survives_later_tails() -> None:
    given = golden()
    original = given.books_b.scores[0]
    different = original.score.model_copy(update={"n_late": original.score.n_late + 1})
    conflict = ScoreRecord(at_utc_ns=NOW_NS, score=different, score_sha256=different.sha256())
    entries = given.entries
    projection = readviews.BrainReadProjection(entries)
    conflicted = given.journal.plus(conflict)
    projection.extend(conflicted.entries[len(entries) :])
    projection.extend(conflicted.plus(skip(3, None, STALE)).entries[len(conflicted.entries) :])
    for at in (0, AS_OF_B):
        for run in (
            partial(projection.scoreboard_view, as_of_ms=at),
            partial(projection.status_view, as_of_ms=at, providers=()),
        ):
            assert refusal(readviews, run) == "READ_SCORE_AMBIGUOUS"
        assert projection.log_view(as_of_ms=at) == readviews.log_view(entries, as_of_ms=at)
        assert projection.calibration_view(as_of_ms=at) == readviews.calibration_view(
            entries, as_of_ms=at
        )


def test_projection_waiting_cycle_and_prediction_joins_resolve_from_the_tail() -> None:
    given = ending()
    entries = given.entries
    ends = tuple(
        entry
        for entry in entries
        if isinstance(entry.record, (CycleFinishedRecord, CycleAbortedRecord))
    )
    rest = tuple(entry for entry in entries if entry not in ends)
    projection = readviews.BrainReadProjection(ends)
    read = partial(projection.status_view, as_of_ms=AS_OF_B, providers=())
    assert refusal(readviews, read) == "READ_CYCLE_END_UNKNOWN"
    predictions = tuple(entry for entry in rest if isinstance(entry.record, PredictionRecord))
    projection.extend(tuple(entry for entry in rest if entry not in predictions))
    assert refusal(readviews, read) == "READ_PREDICTION_UNKNOWN"
    projection.extend(predictions)
    assert_projection_matches(projection, entries, AS_OF_B)


def test_projection_uses_each_current_provider_snapshot_without_owning_transitions() -> None:
    entries = golden().entries
    projection = readviews.BrainReadProjection(entries)
    shown = projection.status_view(as_of_ms=0, providers=book_snapshot(entries))
    assert shown.providers
    absent = projection.status_view(as_of_ms=0, providers=())
    assert absent.providers == ()
    assert shown.predictions == absent.predictions
    assert projection.status_view(as_of_ms=0, providers=book_snapshot(entries)) == shown


def test_projection_restores_real_journal_and_extends_after_the_owner_restarts(
    tmp_path: Path,
) -> None:
    """Actual fsynced entries feed the same projection before and after journal restoration."""
    clock = ManualClock(NOW_NS)
    given = golden().journal

    def state_digest(entries: tuple[JournalEntry, ...]) -> str:
        return canonical_sha256([entry.record_hash for entry in entries])

    cut = len(given.records) // 2
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as owner:
        for record in given.records[:cut]:
            owner.append(record)
        prefix = owner.replay()
        projection = readviews.BrainReadProjection(prefix)
        early = projection.scoreboard_view(as_of_ms=AS_OF_A)
    with BrainJournal.open(tmp_path, clock, state_digest=state_digest) as restored:
        assert restored.replay() == prefix
        for record in given.records[cut:]:
            restored.append(record)
        entries = restored.replay()
        projection.extend(entries[len(prefix) :])
        from_recovery = readviews.BrainReadProjection(entries)
        for at in (AS_OF_A, AS_OF_B):
            assert_projection_matches(projection, entries, at)
            assert_projection_matches(from_recovery, entries, at)
        retained = projection.scoreboard_view(as_of_ms=AS_OF_B)
        assert early == readviews.scoreboard_view(prefix, as_of_ms=AS_OF_A)
    assert projection.entry_count == len(entries)
    assert projection.scoreboard_view(as_of_ms=AS_OF_B) == retained
