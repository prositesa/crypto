"""The B8 read views on golden journals built by the real record constructors.

Every value is SYNTHETIC: the cycles, answers and labels of ``test_scores`` (three cycles two
hours apart, Claude with a model change in the third, Codex in all three), the SCORE,
WEIGHT_SNAPSHOT and CALIBRATION_SNAPSHOT records the real ``score_books`` kernel produces at two
exchange times, the sample CANDIDATE and DECISION of cycle 0 (``record_builders``) and two
provider-book transitions. Each named control runs the view on a concrete journal and is shown
RED on one in-memory mutant of ``readviews.py`` (lesson 81); an identity mutant stays GREEN.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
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
from trader_domain.brain_adminwire import READ_VERBS
from trader_domain.brain_ids import cycle_id_of, prediction_id_of
from trader_domain.brain_records import (
    CalibrationSnapshotRecord,
    CandidateRecord,
    CycleAbortedRecord,
    CycleSkippedRecord,
    CycleStartedRecord,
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
from trader_domain.canonical_json import canonical_sha256

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from trader_domain.brain_records import JournalEntry, JournalRecord

SOURCE_PATH: Final = Path(readviews.__file__)
SOURCE: Final = SOURCE_PATH.read_text(encoding="utf-8")
NS_PER_MS: Final = 1_000_000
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


def symbol_of(record: Any) -> str:
    return str(record.outcome.symbol if type(record) is DecisionRecord else record.symbol)


def assert_inputs_shown_first(module: ModuleType, given: World, as_of_ms: int) -> None:
    """No row of the log is visible before the answers it stands on: a PREDICTION from its
    receipt, a CANDIDATE or DECISION from the receipt of every PREDICTION of its (cycle, symbol)
    in the whole journal, and a status count is the count of the visible log rows."""
    view = module.log_view(given.entries, as_of_ms=as_of_ms)
    answers = [row for row in given.records if type(row) is PredictionRecord]
    for row in view.rows:
        record = row.record
        if type(record) is PredictionRecord:
            assert record.receipt_exch_ms <= as_of_ms
            continue
        inputs = [
            answer.receipt_exch_ms
            for answer in answers
            if (answer.cycle_id, answer.symbol) == (record.cycle_id, symbol_of(record))
        ]
        assert inputs
        assert max(inputs) <= as_of_ms
    status = module.status_view(given.entries, as_of_ms=as_of_ms)
    kinds = [row.kind for row in view.rows]
    assert (status.predictions, status.candidates, status.decisions) == (
        kinds.count(RecordKind.PREDICTION),
        kinds.count(RecordKind.CANDIDATE),
        kinds.count(RecordKind.DECISION),
    )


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
    view = module.log_view(given.entries, as_of_ms=received)
    assert [row.kind for row in view.rows] == [RecordKind.PREDICTION] * 4 + [
        RecordKind.CANDIDATE,
        RecordKind.DECISION,
    ]
    for as_of in (boundary(0), received - 1, received, AS_OF_A, AS_OF_B):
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
    base = golden().journal
    received = cycle_zero_received(base)
    given = base.plus(late_answer(base, 1_000))
    kinds = [row.kind for row in module.log_view(given.entries, as_of_ms=received).rows]
    assert kinds == [RecordKind.PREDICTION] * 4
    later = [row.kind for row in module.log_view(given.entries, as_of_ms=received + 1_000).rows]
    assert later == [RecordKind.PREDICTION] * 5 + [RecordKind.CANDIDATE, RecordKind.DECISION]
    for as_of in (received, received + 999, received + 1_000):
        assert_inputs_shown_first(module, given, as_of)


def check_a_derived_record_without_answers_is_hidden(module: ModuleType) -> None:
    given = golden().journal.without(PredictionRecord)
    assert module.log_view(given.entries, as_of_ms=AS_OF_B).rows == ()
    status = module.status_view(given.entries, as_of_ms=AS_OF_B)
    assert (status.candidates, status.decisions) == (0, 0)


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
    late = module.status_view(given.entries, as_of_ms=boundary(3))
    assert (late.cycles_started, late.cycles_skipped, late.symbols_skipped) == (3, 1, 2)
    before = module.status_view(given.entries, as_of_ms=boundary(3) - 1)
    assert (before.cycles_skipped, before.symbols_skipped) == (0, 2)
    first = module.status_view(given.entries, as_of_ms=boundary(1) - 1)
    assert (first.cycles_skipped, first.symbols_skipped) == (0, 0)


def check_two_skips_of_one_key_are_refused(module: ModuleType) -> None:
    other = skip(1, "XAUUSDT", (*STALE, "PROV.DISABLED"))
    entries = skipping().plus(other).entries
    run = lambda: module.status_view(entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(module, run) == "READ_SKIP_AMBIGUOUS"


def check_an_end_without_its_cycle_is_refused(module: ModuleType) -> None:
    entries = World((sample_records()[RecordKind.CYCLE_ABORTED],), {}).entries
    run = lambda: module.status_view(entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(module, run) == "READ_CYCLE_END_UNKNOWN"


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


def check_the_latest_provider_transition_is_the_tile(module: ModuleType) -> None:
    view = module.status_view(golden().entries, as_of_ms=AS_OF_B)
    (tile,) = view.providers
    assert (tile.provider_id, tile.account_id) == (A, ACCOUNT)
    assert tile.state is ProviderBookState.OK
    assert tile.display is ProviderDisplay.CONNECTED


def check_entries_that_do_not_link_are_refused(module: ModuleType) -> None:
    entries = list(golden().entries)
    entries[1], entries[2] = entries[2], entries[1]
    run = lambda: module.status_view(entries, as_of_ms=AS_OF_B)  # noqa: E731
    assert refusal(module, run) == "READ_CHAIN_BROKEN"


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


CONTROLS: Final[tuple[tuple[str, Callable[[ModuleType], None], str, str], ...]] = (
    (
        "score_after_as_of_hidden",
        check_a_score_after_as_of_is_not_shown,
        "if at > as_of_ms:",
        "if at > MAX_INT64:",
    ),
    (
        "latest_score_shown",
        check_the_latest_score_of_a_cell_is_shown,
        "if current is None or at > current[0]:",
        "if current is None:",
    ),
    (
        "conflicting_scores_refused",
        check_two_scores_of_one_cell_and_as_of_are_refused,
        "seen.setdefault((key, at), digest) != digest",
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
        "return record.receipt_exch_ms <= as_of_ms",
        "return record.as_of_exch_ms <= as_of_ms",
    ),
    (
        "derived_not_at_cycle_boundary",
        check_nothing_derived_is_visible_before_its_inputs,
        "inputs = journal.answered.get((record.cycle_id, symbol))",
        "inputs = journal.cycles.get(record.cycle_id)",
    ),
    (
        "derived_after_last_answer",
        check_the_last_answer_bounds_what_is_derived,
        "answered[key] = max(answered.get(key, row.receipt_exch_ms), row.receipt_exch_ms)",
        "answered.setdefault(key, row.receipt_exch_ms)",
    ),
    (
        "derived_without_answers_hidden",
        check_a_derived_record_without_answers_is_hidden,
        "return inputs is not None and max(inputs, cycle_ms) <= as_of_ms",
        "return inputs is None or max(inputs, cycle_ms) <= as_of_ms",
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
        "return set(found)",
        "return found",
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
        "aggregate_weighted",
        check_an_aggregate_weights_each_cell_by_its_scored_rows,
        "weight += scored",
        "weight += 1",
    ),
    (
        "latest_provider_tile",
        check_the_latest_provider_transition_is_the_tile,
        'latest[(record.provider_id.value, record.account_id or "")] = record',
        'latest.setdefault((record.provider_id.value, record.account_id or ""), record)',
    ),
    (
        "chain_link",
        check_entries_that_do_not_link_are_refused,
        "native.prev_hash != previous",
        "False",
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
    assert len(set(readviews.VIEW_VERBS)) == 4


def test_the_status_counts_on_the_golden_journal() -> None:
    entries = golden().entries
    view = readviews.status_view(entries, as_of_ms=AS_OF_B)
    assert (view.cycles_started, view.cycles_skipped, view.cycles_aborted) == (3, 0, 0)
    assert (view.symbols_skipped, view.cycles_finished) == (0, 0)
    assert view.latest_cycle_ms == boundary(2)
    predictions = sum(1 for e in entries if type(e.record) is PredictionRecord)
    assert view.predictions == predictions
    assert (view.candidates, view.decisions) == (1, 1)
    assert (view.score_as_of_ms, view.weights_as_of_ms, view.calibration_as_of_ms) == (
        AS_OF_B,
        AS_OF_B,
        AS_OF_B,
    )
    early = readviews.status_view(entries, as_of_ms=AS_OF_A)
    assert (early.cycles_started, early.latest_cycle_ms) == (2, boundary(1))
    assert (early.score_as_of_ms, early.calibration_as_of_ms) == (AS_OF_A, AS_OF_A)


def test_a_symbol_skip_is_not_a_skipped_cycle_and_an_abort_is_not_by_as_of() -> None:
    """A per-symbol skip inside a started cycle counts as a skipped symbol at its boundary; an
    abort carries no exchange time and counts from the whole journal (module docstring)."""
    aborted = sample_records()[RecordKind.CYCLE_ABORTED]
    given = golden().journal.plus(skip(1, "XAUUSDT", STALE), aborted, aborted)
    late = readviews.status_view(given.entries, as_of_ms=AS_OF_B)
    assert (late.cycles_skipped, late.symbols_skipped, late.cycles_aborted) == (0, 1, 1)
    first = readviews.status_view(given.entries, as_of_ms=boundary(0))
    assert (first.cycles_started, first.symbols_skipped, first.cycles_aborted) == (1, 0, 1)
    before = readviews.status_view(given.entries, as_of_ms=boundary(0) - 1)
    assert (before.cycles_started, before.cycles_aborted) == (0, 1)


def test_the_log_rows_are_the_structured_records() -> None:
    entries = golden().entries
    view = readviews.log_view(entries, as_of_ms=AS_OF_B)
    expected = {
        canonical_sha256(e.record.body())
        for e in entries
        if type(e.record) in {PredictionRecord, CandidateRecord, DecisionRecord}
    }
    assert {row.record_sha256 for row in view.rows} == expected
    assert view.visible == len(expected)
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
        readviews.status_view,
        readviews.scoreboard_view,
        readviews.calibration_view,
        readviews.log_view,
    )
    for view in views:
        run = lambda view=view: view(entries, as_of_ms=value)  # noqa: E731
        assert refusal(readviews, run) == "READ_AS_OF_REQUIRED"


@pytest.mark.parametrize("limit", [0, readviews.MAX_LOG_ROWS + 1, True, "5"])
def test_a_log_limit_out_of_range_is_refused(limit: Any) -> None:
    run = lambda: readviews.log_view(golden().entries, as_of_ms=AS_OF_B, limit=limit)  # noqa: E731
    assert refusal(readviews, run) == "READ_LIMIT_REFUSED"


def test_entries_that_are_not_native_are_refused() -> None:
    entries = golden().entries
    records = [entry.record for entry in entries]
    run = lambda: readviews.status_view(records, as_of_ms=AS_OF_B)  # type: ignore[arg-type]  # noqa: E731
    assert refusal(readviews, run) == "READ_ENTRIES_REQUIRED"
    run = lambda: readviews.status_view(iter(entries), as_of_ms=AS_OF_B)  # type: ignore[arg-type]  # noqa: E731
    assert refusal(readviews, run) == "READ_ENTRIES_REQUIRED"


def test_an_empty_journal_gives_empty_views() -> None:
    assert readviews.scoreboard_view((), as_of_ms=AS_OF_B) == readviews.ScoreboardView(
        as_of_ms=AS_OF_B, cells=(), aggregates=(), weights=()
    )
    assert readviews.log_view((), as_of_ms=AS_OF_B).rows == ()
    status = readviews.status_view((), as_of_ms=AS_OF_B)
    assert status.providers == ()
    assert (status.latest_cycle_ms, status.score_as_of_ms) == (None, None)


def test_an_aborted_cycle_record_is_the_sample_of_cycle_zero() -> None:
    """The golden journal's cycle 0 is the cycle of the record builders' samples."""
    aborted = sample_records()[RecordKind.CYCLE_ABORTED]
    assert isinstance(aborted, CycleAbortedRecord)
    assert aborted.cycle_id == cycle_id_of(boundary(0))
