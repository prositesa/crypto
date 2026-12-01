"""The B8 ScoreBook/WeightBook kernel on journals built by the real record constructors.

Every value is SYNTHETIC: cycles two hours apart from ``pack_builders.AS_OF_MS``, the default
two-symbol pack, forecast answers of the pack builders and direction labels of BTCUSDT. The
kernel tests run on any host; the two owner tests need the real Linux journal (``fcntl``) and
are skipped elsewhere. Each named control runs the kernel on a concrete journal and is shown RED
on one in-memory mutant of ``scores.py`` (lesson 81).
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import sys
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from functools import partial
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.brain.pack_builders import (
    ACCOUNT,
    AS_OF_MS,
    changed,
    evidence_pack,
    forecast_answer,
    text,
)
from trader.agent.brain import scores
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import EnsemblePolicy, PoolForecast, PoolSubject, Voter, pool
from trader_domain.brain_ids import (
    cycle_id_of,
    decision_id_of,
    episode_id_of,
    request_id_of,
)
from trader_domain.brain_outputs import AbstainReason, ForecastStatus, ForecastV1
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    CalibrationSnapshotRecord,
    CheckStatus,
    CycleStartedRecord,
    ForecastCall,
    JournalEntry,
    OutcomeLabelRecord,
    PoolRecord,
    PredictionRecord,
    ProviderStateRecord,
    ScoreRecord,
    WeightSnapshotRecord,
    read_entry,
)
from trader_domain.brain_scoring import probs_of_counts, probs_of_percents
from trader_domain.brain_targets import (
    BarrierLabel,
    BarrierOutcome,
    DirectionLabel,
    LabelStatus,
    VoidReason,
)
from trader_domain.brain_weights import MemberWeight, WeightPolicy, WeightSnapshot
from trader_domain.brain_wire import BrainCallResult, CallOutcome, CallPurpose, CallUsage
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from types import CodeType

    from trader_domain.brain_ensemble import PoolResult
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_records import JournalRecord

A: Final = ProviderId.CLAUDE_CLI
B: Final = ProviderId.CODEX_CLI
LOCAL: Final = ProviderId.OLLAMA
UP: Final = OutcomeClass.UP
DOWN: Final = OutcomeClass.DOWN
SYMBOL: Final = "BTCUSDT"
HOUR_S: Final = 3_600
FOUR_HOURS_S: Final = 14_400
CADENCE_MS: Final = 7_200_000
DAY_MS: Final = 86_400_000
REF_DELAY_MS: Final = 60_000
EMBARGO_MS: Final = 120_000
NS_PER_MS: Final = 1_000_000
NOW_NS: Final = (AS_OF_MS + 5 * 3_600_000) * NS_PER_MS
"""The envelope time of the produced records: 23:00 UTC of the day of the cycles."""
SOURCE_PATH: Final = Path(scores.__file__)
SOURCE: Final = SOURCE_PATH.read_text(encoding="utf-8")
POOL_PATH: Final = SOURCE_PATH.with_name("pool.py")
H1_POOL: Final = (Role.FORECASTER, 1, HOUR_S)
BOTH: Final = (HOUR_S, FOUR_HOURS_S)
WEIGHT_KINDS: Final = (WeightSnapshotRecord, CalibrationSnapshotRecord)


def boundary(index: int) -> int:
    return AS_OF_MS + index * CADENCE_MS


def ready_ms(index: int, horizon_s: int = HOUR_S) -> int:
    """When the label of cycle ``index`` is final: reference bar, horizon and embargo."""
    return boundary(index) + REF_DELAY_MS + horizon_s * 1_000 + EMBARGO_MS


@dataclass(frozen=True)
class Answer:
    """One brain's answer in a cycle and the label of its BTCUSDT row.

    ``h1`` None is the brain's own ABSTAIN; ``outcome`` None is a VOID label; ``late_ms`` moves
    the moment the label became final.
    """

    provider: ProviderId
    h1: tuple[int, int, int] | None = (40, 35, 25)
    outcome: OutcomeClass | None = UP
    model: str = "model-a"
    cli_version: str = "2.1.292"
    horizons: tuple[int, ...] = (HOUR_S,)
    late_ms: int = 0


def direction(index: int, answer: Answer, horizon_s: int) -> DirectionLabel:
    resolved = answer.outcome is not None
    ref = boundary(index) + REF_DELAY_MS
    return DirectionLabel(
        status=LabelStatus.RESOLVED if resolved else LabelStatus.VOID,
        void_reason=None if resolved else VoidReason.GAP,
        outcome=answer.outcome,
        log_return=Decimal("0.004987542") if resolved else None,
        p_ref=Decimal(67000) if resolved else None,
        p_end=Decimal(67335) if resolved else None,
        ref_open_ms=ref,
        end_ms=ref + horizon_s * 1_000,
        ready_ms=ready_ms(index, horizon_s) + answer.late_ms,
    )


def call_record(index: int, answer: Answer, pack: EvidencePack, raw: str) -> AiCallRecord:
    at = boundary(index) * NS_PER_MS
    request = request_id_of(cycle_id_of(boundary(index)), Role.FORECASTER, answer.provider, 0)
    result = BrainCallResult(
        request_id=request,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=answer.provider,
        account_id=ACCOUNT,
        model=answer.model,
        model_reported=None,
        cli_version=answer.cli_version,
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=at,
        received_utc_ns=at + 1,
        latency_ms=1,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=0,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )
    return AiCallRecord(
        at_utc_ns=at + 2,
        request_id=request,
        cycle_id=cycle_id_of(boundary(index)),
        episode_id=None,
        symbol=None,
        role=Role.FORECASTER,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="brain.forecast.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        prompt_sha256="a" * 64,
        deadline_utc_ns=at + 10,
        result=result,
        check=CheckStatus.PARSED,
        check_reason=None,
        check_message=None,
    )


def predictions(index: int, answer: Answer, pack: EvidencePack, raw: str) -> list[PredictionRecord]:
    call = ForecastCall(
        cycle_id_of(boundary(index)),
        request_id_of(cycle_id_of(boundary(index)), Role.FORECASTER, answer.provider, 0),
        answer.provider,
        ACCOUNT,
        answer.model,
        Role.FORECASTER,
        pack.pack_ref,
        boundary(index),
        boundary(index) + 4_000,
    )
    rows = [
        PredictionRecord.of_row(row, call, at_utc_ns=boundary(index) * NS_PER_MS + 3)
        for row in ForecastV1.model_validate_json(raw).forecasts
    ]
    if answer.h1 is not None:
        return rows
    return [
        PredictionRecord.model_validate_json(
            canonical_bytes(
                row.model_copy(
                    update={
                        "status": ForecastStatus.ABSTAIN,
                        "abstain_reason": AbstainReason.INSUFFICIENT_DATA,
                        "h1": None,
                        "h4": None,
                        "confidence_pct": None,
                        "regime_view": None,
                        "plan": None,
                    }
                ).body()
            )
        )
        for row in rows
    ]


def cycle_records(
    index: int, answers: Sequence[Answer]
) -> tuple[EvidencePack, list[JournalRecord]]:
    """The records of cycle ``index``: its start, each brain's call and rows, then the labels."""
    pack = evidence_pack(as_of_ms=boundary(index))
    at = boundary(index) * NS_PER_MS
    records: list[JournalRecord] = [
        CycleStartedRecord(
            at_utc_ns=at,
            cycle_id=cycle_id_of(boundary(index)),
            boundary_exch_ms=boundary(index),
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=pack.symbol_names(),
            providers=tuple(sorted((answer.provider for answer in answers), key=str)),
        )
    ]
    labels: list[JournalRecord] = []
    for answer in answers:
        answered = forecast_answer(pack)
        if answer.h1 is not None:
            up, flat, down = answer.h1
            triplet = {"up_pct": up, "flat_pct": flat, "down_pct": down}
            answered = changed(answered, "forecasts.0.h1", triplet)
            answered = changed(answered, "forecasts.0.h4", triplet)
        raw = text(answered)
        rows = predictions(index, answer, pack, raw)
        records += [call_record(index, answer, pack, raw), *rows]
        subject = next(row.prediction_id for row in rows if row.symbol == SYMBOL)
        labels += [
            OutcomeLabelRecord.of_direction(
                direction(index, answer, horizon_s),
                subject_id=subject,
                horizon_s=horizon_s,
                at_utc_ns=at + 4_000_000_000,
            )
            for horizon_s in answer.horizons
        ]
    return pack, records + labels


def sealed(records: Sequence[JournalRecord]) -> tuple[JournalEntry, ...]:
    entries: list[JournalEntry] = []
    previous = GENESIS_HASH
    for record in records:
        entries.append(JournalEntry.seal(previous, record))
        previous = entries[-1].record_hash
    return tuple(entries)


@dataclass(frozen=True)
class World:
    records: tuple[JournalRecord, ...]
    packs: dict[str, EvidencePack]

    @property
    def entries(self) -> tuple[JournalEntry, ...]:
        return sealed(self.records)

    def plus(self, *records: JournalRecord, front: bool = False) -> World:
        merged = (*records, *self.records) if front else (*self.records, *records)
        return World(merged, self.packs)

    def without(self, kind: type[JournalRecord]) -> World:
        return World(tuple(row for row in self.records if type(row) is not kind), self.packs)


def world(*cycles: Sequence[Answer]) -> World:
    records: list[JournalRecord] = []
    packs: dict[str, EvidencePack] = {}
    for index, answers in enumerate(cycles):
        pack, rows = cycle_records(index, answers)
        packs[pack.content_sha256()] = pack
        records += rows
    return World(tuple(records), packs)


def policy(module: ModuleType = scores, **weights: Any) -> Any:
    return module.ScorePolicy(cadence_s=CADENCE_MS // 1_000, weights=WeightPolicy(**weights))


def books(
    module: ModuleType,
    given: World,
    as_of_ms: int,
    *,
    entries: Sequence[JournalEntry] | None = None,
    **extra: Any,
) -> Any:
    return module.score_books(
        given.entries if entries is None else entries,
        load_pack=given.packs.get,
        as_of_ms=as_of_ms,
        at_utc_ns=NOW_NS,
        policy=policy(module),
        **extra,
    )


def dump(result: Any) -> tuple[bytes, ...]:
    """The canonical bytes of every record of the books, in their order."""
    calibration = () if result.calibration is None else (result.calibration,)
    return tuple(
        canonical_bytes(record.body()) for record in (*result.scores, *result.weights, *calibration)
    )


def refusal(module: ModuleType, run: Callable[[], object]) -> str:
    """The refusal code ``run`` raises (an AssertionError when it does not refuse)."""
    try:
        run()
    except module.ScoreRefusedError as error:
        return str(error.code)
    raise AssertionError("the kernel did not refuse")


def journaled_weights(
    as_of_ms: int, shares: dict[ProviderId, str], *, at_utc_ns: int, w_clim: str = "0.25"
) -> WeightSnapshotRecord:
    """A journaled 1h weight snapshot whose members hold ``shares``."""
    snapshot = WeightSnapshot(
        role=Role.FORECASTER,
        target_version=1,
        horizon_s=HOUR_S,
        as_of_ms=as_of_ms,
        min_n_eff=150,
        shrink_n0=300,
        step_cap=Decimal("0.10"),
        local_weight_cap=Decimal("0.15"),
        parent=Decimal(0),
        w_clim=Decimal(w_clim),
        members=tuple(
            MemberWeight(
                provider=provider,
                model_id="model-a",
                cli_major=2,
                n_eff=Decimal(0),
                skill=Decimal(0),
                lcb90=Decimal(0),
                ucb90=Decimal(0),
                trust=Decimal(0),
                target=Decimal(share),
                weight=Decimal(share),
                excluded=False,
                local_capped=False,
            )
            for provider, share in sorted(shares.items(), key=lambda item: item[0].value)
        ),
    )
    return WeightSnapshotRecord(
        at_utc_ns=at_utc_ns, snapshot=snapshot, snapshot_sha256=snapshot.sha256()
    )


def rows_of(result: Any) -> dict[tuple[ProviderId, str, int], int]:
    """The FORECAST rows each calibration map of the books stands on, by cell."""
    return {
        (row.cell.provider, row.cell.model_id, row.cell.horizon_s): row.rows
        for row in result.calibration.snapshot.cells
    }


def shares_of(result: Any) -> dict[ProviderId, Decimal]:
    return {member.provider: member.weight for member in result.weights[0].snapshot.members}


def mutant(old: str, new: str) -> ModuleType:
    """``scores.py`` with exactly one occurrence of ``old`` replaced, as an in-memory module."""
    assert SOURCE.count(old) == 1, old
    return loaded("scores_mutant", compile(SOURCE.replace(old, new), "scores_mutant.py", "exec"))


def loaded(name: str, code: CodeType) -> ModuleType:
    """``code`` run as module ``name``; the name is registered only while its classes are
    built (``dataclasses`` reads the defining module of string annotations)."""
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


def pool_reader() -> dict[str, Any]:
    """The consumer ``pool.py`` executed from its source without its Linux journal import."""
    tree = ast.parse(POOL_PATH.read_text(encoding="utf-8"))
    kept = [
        node
        for node in tree.body
        if not (isinstance(node, ast.ImportFrom) and node.module == "trader.agent.brain.journal")
    ]
    assert len(kept) == len(tree.body) - 1
    return vars(loaded("pool_reader", compile(ast.Module(kept, []), str(POOL_PATH), "exec")))


# --- the controls: each holds on scores.py and is RED on its mutant ------------------------------


def check_late_resolved_row_is_excluded(module: ModuleType) -> None:
    """M54: a label final after ``as_of_ms`` gives no row: no score, and a member and a map
    that stand on nothing. A brain that forecasts only after ``as_of_ms`` is no member."""
    given = world([Answer(A)], [Answer(A), Answer(B)])
    result = books(module, given, ready_ms(0))
    assert [row.score.cell.provider for row in result.scores] == [A]
    assert (result.scores[0].score.n_forecast, result.scores[0].score.skill_all.n) == (1, 1)
    assert [weights.snapshot.horizon_s for weights in result.weights] == list(BOTH)
    for weights in result.weights:
        assert [member.provider for member in weights.snapshot.members] == [A]
    assert rows_of(result) == {(A, "model-a", HOUR_S): 1, (A, "model-a", FOUR_HOURS_S): 0}
    earlier = books(module, given, ready_ms(0) - 1)
    assert earlier.scores == ()
    assert [
        (member.provider, member.n_eff)
        for weights in earlier.weights
        for member in weights.snapshot.members
    ] == [(A, 0), (A, 0)]
    assert set(rows_of(earlier).values()) == {0}
    assert [type(row).__name__ for row in earlier.pending] == [
        "WeightSnapshotRecord",
        "WeightSnapshotRecord",
        "CalibrationSnapshotRecord",
    ]
    before_any = books(module, given, boundary(0) - 1)
    assert (before_any.scores, before_any.weights, before_any.calibration, before_any.pending) == (
        (),
        (),
        None,
        (),
    )
    later = books(module, given, ready_ms(1))
    assert [row.score.n_forecast for row in later.scores] == [2, 1]


def order_world() -> World:
    old = journaled_weights(
        AS_OF_MS - 2 * DAY_MS, {A: "0.9", B: "0.1"}, at_utc_ns=(AS_OF_MS - DAY_MS) * NS_PER_MS
    )
    new = journaled_weights(
        AS_OF_MS - DAY_MS, {A: "0.7", B: "0.3"}, at_utc_ns=(AS_OF_MS - DAY_MS) * NS_PER_MS + 1
    )
    answers = [Answer(A), Answer(B, h1=(25, 35, 40), outcome=UP, cli_version="1.4.0")]
    return world(answers, answers, answers).plus(old, new, front=True)


def check_any_input_order_gives_the_same_bytes(module: ModuleType) -> None:
    given = order_world()
    entries = given.entries
    result = books(module, given, ready_ms(2))
    assert shares_of(result) == {A: Decimal("0.6"), B: Decimal("0.4")}
    expected = dump(result)
    for other in (
        entries[::-1],
        entries[5:] + entries[:5],
        tuple(sorted(entries, key=lambda entry: entry.record_hash)),
    ):
        assert dump(books(module, given, ready_ms(2), entries=other)) == expected


def check_hashes_bind_and_a_journaled_book_is_not_offered_again(module: ModuleType) -> None:
    given = world([Answer(A), Answer(B, cli_version="1.4.0")])
    result = books(module, given, ready_ms(0))
    assert [type(row).__name__ for row in result.pending] == [
        "ScoreRecord",
        "ScoreRecord",
        "WeightSnapshotRecord",
        "WeightSnapshotRecord",
        "CalibrationSnapshotRecord",
    ]
    for record in result.scores:
        assert record.score_sha256 == record.score.sha256()
    for record in (*result.weights, result.calibration):
        assert record.snapshot_sha256 == record.snapshot.sha256()
    for entry in sealed(result.pending):
        assert read_entry(entry.line()).record == entry.record
    again = books(module, given.plus(*result.pending), ready_ms(0))
    assert again.pending == ()
    assert dump(again) == dump(result)
    partly = books(module, given.plus(*result.pending[:2]), ready_ms(0))
    assert partly.pending == result.pending[2:]
    other = journaled_weights(ready_ms(0), {A: "0.5", B: "0.5"}, at_utc_ns=NOW_NS, w_clim="0.2")
    assert other.snapshot_sha256 != result.weights[0].snapshot_sha256
    code = refusal(module, lambda: books(module, given.plus(other), ready_ms(0)))
    assert code == "SCORE_REPLAY_BINDING_REFUSED"


def check_the_previous_snapshot_limits_the_step(module: ModuleType) -> None:
    """M56 through the book: yesterday's journaled weights bound today's move to 0.10."""
    before = journaled_weights(
        AS_OF_MS - DAY_MS, {A: "0.9", B: "0.1"}, at_utc_ns=(AS_OF_MS - DAY_MS) * NS_PER_MS
    )
    given = world([Answer(A), Answer(B, cli_version="1.4.0")]).plus(before, front=True)
    result = books(module, given, ready_ms(0))
    snapshot = result.weights[0].snapshot
    assert {member.provider: member.target for member in snapshot.members} == {
        A: Decimal("0.5"),
        B: Decimal("0.5"),
    }
    assert shares_of(result) == {A: Decimal("0.8"), B: Decimal("0.2")}
    for member in snapshot.members:
        assert abs(member.weight - before.snapshot.weight_of(member.provider)) <= snapshot.step_cap


def barrier_label(subject: str) -> OutcomeLabelRecord:
    """A trade result in R of the same prediction (never an input of the books)."""
    return OutcomeLabelRecord.of_barrier(
        BarrierLabel(
            status=LabelStatus.RESOLVED,
            void_reason=None,
            outcome=BarrierOutcome.TP_FIRST,
            scored_as=BarrierOutcome.TP_FIRST,
            ambiguous=False,
            fill_open_ms=boundary(0) + REF_DELAY_MS,
            fill_price=Decimal(66900),
            exit_open_ms=boundary(0) + 2 * REF_DELAY_MS,
            r_multiple=Decimal("1.777777778"),
            mfe_r=Decimal("1.777777778"),
            mae_r=Decimal("-0.1"),
            ready_ms=boundary(0) + 3 * REF_DELAY_MS,
        ),
        subject_id=subject,
        horizon_s=FOUR_HOURS_S,
        at_utc_ns=boundary(0) * NS_PER_MS + 5_000_000_000,
    )


def check_trade_results_are_never_an_input(module: ModuleType) -> None:
    """M57: a barrier label (R multiple) of the same prediction changes no byte."""
    given = world([Answer(A)])
    subject = next(
        row.prediction_id
        for row in given.records
        if isinstance(row, PredictionRecord) and row.symbol == SYMBOL
    )
    expected = dump(books(module, given, ready_ms(0)))
    assert len(expected) == 4
    assert dump(books(module, given.plus(barrier_label(subject)), ready_ms(0))) == expected


def check_a_decision_label_is_never_scored(module: ModuleType) -> None:
    given = world([Answer(A)])
    decision = decision_id_of(episode_id_of(cycle_id_of(boundary(0)), SYMBOL))
    label = OutcomeLabelRecord.of_direction(
        direction(0, Answer(A, outcome=DOWN), HOUR_S),
        subject_id=decision,
        horizon_s=HOUR_S,
        at_utc_ns=boundary(0) * NS_PER_MS + 5_000_000_000,
    )
    expected = dump(books(module, given, ready_ms(0)))
    assert dump(books(module, given.plus(label), ready_ms(0))) == expected


def check_the_pool_reader_takes_the_produced_snapshots(module: ModuleType) -> None:
    """The produced records are what ``pool.py`` ``_snapshots`` and ``_forecasts`` look up."""
    reader = pool_reader()
    assert reader["_VERSION"].pattern == module._VERSION.pattern
    given = world([Answer(A, horizons=(HOUR_S, FOUR_HOURS_S))])
    as_of = ready_ms(0, FOUR_HOURS_S)
    result = books(module, given, as_of)
    assert len(result.weights) == 2
    cycle = SimpleNamespace(
        prefix=sealed(result.pending),
        start=SimpleNamespace(at_utc_ns=NOW_NS),
        pack=SimpleNamespace(as_of_exch_ms=as_of),
    )
    prediction = next(
        row for row in given.records if isinstance(row, PredictionRecord) and row.symbol == SYMBOL
    )
    call = next(row for row in given.records if isinstance(row, AiCallRecord))
    major = reader["_major"](call.result.cli_version)
    for horizon_s, produced in zip((HOUR_S, FOUR_HOURS_S), result.weights, strict=True):
        weight, calibration = reader["_snapshots"](cycle, horizon_s)
        assert weight == produced.snapshot
        assert calibration == result.calibration.snapshot
        (forecast,) = reader["_forecasts"](
            ((prediction, major),), SYMBOL, horizon_s, weight, calibration
        )
        assert forecast.voter.calibration_a == Decimal(1)
        assert forecast.probs == probs_of_percents(40, 35, 25)
    stale = SimpleNamespace(
        prefix=cycle.prefix, start=cycle.start, pack=SimpleNamespace(as_of_exch_ms=as_of - 1)
    )
    with pytest.raises(reader["PoolRefusedError"], match="POOL_SNAPSHOT_CUT_REFUSED"):
        reader["_snapshots"](stale, HOUR_S)


def reader_takes(reader: dict[str, Any], given: World, result: Any, as_of: int, model: str) -> None:
    """``pool.py`` pools the newest FORECAST of ``model`` with the produced books, both horizons."""
    cycle = SimpleNamespace(
        prefix=sealed(result.pending),
        start=SimpleNamespace(at_utc_ns=NOW_NS),
        pack=SimpleNamespace(as_of_exch_ms=as_of),
    )
    prediction = [
        row
        for row in given.records
        if isinstance(row, PredictionRecord) and row.symbol == SYMBOL and row.model_id == model
    ][-1]
    call = next(
        row
        for row in given.records
        if isinstance(row, AiCallRecord) and row.request_id == prediction.request_id
    )
    major = reader["_major"](call.result.cli_version)
    for horizon_s in BOTH:
        weight, calibration = reader["_snapshots"](cycle, horizon_s)
        (forecast,) = reader["_forecasts"](
            ((prediction, major),), SYMBOL, horizon_s, weight, calibration
        )
        assert (forecast.voter.model_id, forecast.voter.calibration_a) == (model, Decimal(1))


def check_the_member_is_the_brain_that_forecasts_now(module: ModuleType) -> None:
    """A model change inside the last horizon, and a first day without any label: the produced
    books name the forecasting cell in both pools, and ``pool.py`` pools it."""
    reader = pool_reader()
    changing = world(
        [Answer(A, horizons=BOTH)],
        [Answer(A, model="model-b", horizons=BOTH)],
        [Answer(A, model="model-b", horizons=BOTH)],
    )
    as_of = ready_ms(0, FOUR_HOURS_S)
    assert ready_ms(1) <= as_of < ready_ms(1, FOUR_HOURS_S)
    result = books(module, changing, as_of)
    assert [
        (weights.snapshot.horizon_s, member.model_id, member.n_eff)
        for weights in result.weights
        for member in weights.snapshot.members
    ] == [(HOUR_S, "model-b", Decimal("1.3")), (FOUR_HOURS_S, "model-b", Decimal("0.3"))]
    assert [(row.score.cell.model_id, row.score.cell.horizon_s) for row in result.scores] == [
        ("model-a", HOUR_S),
        ("model-a", FOUR_HOURS_S),
        ("model-b", HOUR_S),
    ]
    assert rows_of(result) == {
        (A, "model-a", HOUR_S): 1,
        (A, "model-a", FOUR_HOURS_S): 1,
        (A, "model-b", HOUR_S): 1,
        (A, "model-b", FOUR_HOURS_S): 0,
    }
    reader_takes(reader, changing, result, as_of, "model-b")
    first_day = world([Answer(A, horizons=BOTH)])
    received = min(
        row.receipt_exch_ms for row in first_day.records if isinstance(row, PredictionRecord)
    )
    assert books(module, first_day, received - 1).weights == ()
    result = books(module, first_day, received)
    assert result.scores == ()
    assert [
        (weights.snapshot.horizon_s, member.model_id, member.n_eff)
        for weights in result.weights
        for member in weights.snapshot.members
    ] == [(HOUR_S, "model-a", 0), (FOUR_HOURS_S, "model-a", 0)]
    reader_takes(reader, first_day, result, received, "model-a")


def served_pool(
    index: int,
    pack: EvidencePack,
    voters: dict[ProviderId, tuple[tuple[int, int, int], str, str]],
) -> tuple[PoolRecord, PoolResult]:
    """The 1h BTCUSDT pool of cycle ``index`` by ``brain_ensemble.pool`` and its journal record;
    ``voters`` gives each brain's percents, calibration ``a`` and weight of the day."""
    stats = pack.facts_of(SYMBOL).stats  # type: ignore[union-attr]
    assert stats is not None
    result = pool(
        [
            PoolForecast(
                Voter(provider, ACCOUNT, "model-a", Decimal(a)),
                SYMBOL,
                HOUR_S,
                pack.pack_ref,
                ForecastStatus.FORECAST,
                probs_of_percents(*percents),
            )
            for provider, (percents, a, _) in voters.items()
        ],
        {provider: Decimal(weight) for provider, (_, _, weight) in voters.items()},
        probs_of_counts(stats.clim_1h),
        Decimal("0.25"),
        subject=PoolSubject(pack.pack_ref, SYMBOL, HOUR_S),
        policy=EnsemblePolicy(local_weight_cap=Decimal("0.15")),
    )
    record = PoolRecord.of(
        result, cycle_id=cycle_id_of(boundary(index)), at_utc_ns=boundary(index) * NS_PER_MS + 9
    )
    return record, result


def brains_part(result: PoolResult) -> tuple[Fraction, ...]:
    """The exact brains' part of a pool: ``probs`` with the ``w_clim`` share taken out."""
    share = Fraction(result.w_clim)
    return tuple(
        (value - share * clim) / (1 - share)
        for value, clim in zip(result.probs, result.clim, strict=True)
    )


def pool_rows_of(module: ModuleType, given: World, as_of_ms: int) -> list[Any]:
    journal = module._journal(given.entries)
    by_cell = module._rows(journal, module._Packs(given.packs.get), as_of_ms)
    scored = [item for rows in by_cell.values() for item in rows]
    return list(module._pool_rows(journal, H1_POOL, scored))


GRID: Final = Fraction(1, 10**8)
"""The journaled pool is on the 1E-9 grid: its brains' part is the exact one within 1E-8."""


def check_a_pool_row_is_the_pool_the_cycle_served(module: ModuleType) -> None:
    """The row's brains are the journaled ``PoolRecord``'s: calibrated (a = 0.5), the local
    model capped, the unweighted remainder as climatology. A cycle without a pool has no row."""
    answers = [
        Answer(A, h1=(60, 20, 20)),
        Answer(LOCAL, h1=(20, 20, 60), cli_version="0.9.1"),
    ]
    alone = [Answer(LOCAL, h1=(20, 20, 60), cli_version="0.9.1")]
    given = world(answers, alone, answers)
    packs = list(given.packs.values())
    mixed, mixed_result = served_pool(
        0, packs[0], {A: ((60, 20, 20), "0.50", "0.2"), LOCAL: ((20, 20, 60), "1.00", "0.8")}
    )
    capped, capped_result = served_pool(1, packs[1], {LOCAL: ((20, 20, 60), "1.00", "1")})
    assert [member.weight for member in mixed.pool.members] == [Decimal("0.85"), Decimal("0.15")]
    assert (capped.pool.members[0].weight, capped.pool.unweighted) == (
        Decimal("0.15"),
        Decimal("0.85"),
    )
    rows = pool_rows_of(module, given.plus(mixed, capped), ready_ms(2))
    assert [(row.cycle_ms, row.symbol, row.outcome) for row in rows] == [
        (boundary(0), SYMBOL, UP),
        (boundary(1), SYMBOL, UP),
    ]
    assert rows[0].resolved_ms == ready_ms(0)
    for row, result in zip(rows, (mixed_result, capped_result), strict=True):
        assert sum(row.brains) == 1
        exact = brains_part(result)
        assert all(abs(got - want) <= GRID for got, want in zip(row.brains, exact, strict=True))
        assert all(abs(got - want) <= GRID for got, want in zip(row.clim, result.clim, strict=True))
    raw_mix = Fraction(1, 5) * Fraction(3, 5) + Fraction(4, 5) * Fraction(1, 5)
    assert abs(rows[0].brains[0] - raw_mix) > Fraction(1, 100)
    assert abs(rows[1].brains[0] - Fraction(1, 5)) > Fraction(1, 100)
    assert books(module, given.plus(mixed, capped), ready_ms(2)).weights[0].snapshot.w_clim == (
        Decimal("0.25")
    )
    disagreeing = world([Answer(A), Answer(LOCAL, outcome=DOWN, cli_version="0.9.1")])
    assert pool_rows_of(module, disagreeing.plus(mixed), ready_ms(0)) == []
    assert pool_rows_of(module, given, ready_ms(2)) == []
    foreign, _ = served_pool(0, packs[2], {A: ((60, 20, 20), "1.00", "1")})
    code = refusal(module, lambda: pool_rows_of(module, given.plus(foreign), ready_ms(2)))
    assert code == "SCORE_POOL_BINDING_REFUSED"
    other, _ = served_pool(0, packs[0], {A: ((60, 20, 20), "1.00", "1")})
    code = refusal(module, lambda: books(module, given.plus(mixed, other), ready_ms(2)))
    assert code == "SCORE_POOL_AMBIGUOUS"


def check_a_late_label_does_not_block_the_weights(module: ModuleType) -> None:
    """Scores journaled, then a label that was final by ``as_of_ms`` arrives: the weight owner
    is still offered the day's weights and calibration; only the score owner sees its own
    journaled bytes contradicted."""
    full = world([Answer(A)], [Answer(A)])
    as_of = ready_ms(1)
    late = [row for row in full.records if isinstance(row, OutcomeLabelRecord)][-1]
    assert late.ready_ms == as_of
    before = World(tuple(row for row in full.records if row is not late), full.packs)
    scored = books(module, before, as_of, kinds=(ScoreRecord,))
    assert [type(row).__name__ for row in scored.pending] == ["ScoreRecord"]
    assert scored.pending[0].score.n_forecast == 1
    after = before.plus(*scored.pending, late)
    offered = books(module, after, as_of, kinds=WEIGHT_KINDS)
    assert [type(row).__name__ for row in offered.pending] == [
        "WeightSnapshotRecord",
        "WeightSnapshotRecord",
        "CalibrationSnapshotRecord",
    ]
    whole = books(module, full, as_of)
    assert offered.pending == (*whole.weights, whole.calibration)
    assert rows_of(offered)[(A, "model-a", HOUR_S)] == 2
    assert books(module, after.plus(*offered.pending), as_of, kinds=WEIGHT_KINDS).pending == ()
    code = refusal(module, lambda: books(module, after, as_of, kinds=(ScoreRecord,)))
    assert code == "SCORE_REPLAY_BINDING_REFUSED"
    assert refusal(module, lambda: books(module, after, as_of)) == "SCORE_REPLAY_BINDING_REFUSED"


CONTROLS: Final[tuple[tuple[str, Callable[[ModuleType], None], str, str], ...]] = (
    (
        "late-resolved-row-excluded",
        check_late_resolved_row_is_excluded,
        "            or label.ready_ms > as_of_ms\n",
        "",
    ),
    (
        "order-invariance",
        check_any_input_order_gives_the_same_bytes,
        "latest = max(known, key=lambda row: row.snapshot.as_of_ms)",
        "latest = known[-1]",
    ),
    (
        "hash-binding",
        check_hashes_bind_and_a_journaled_book_is_not_offered_again,
        "elif journaled != digest:",
        "elif journaled is None:",
    ),
    (
        "previous-snapshot-step-limit",
        check_the_previous_snapshot_limits_the_step,
        "                previous=previous,\n",
        "                previous=None,\n",
    ),
    (
        "no-pnl-input",
        check_trade_results_are_never_an_input,
        "            label.label_kind is not LabelKind.DIRECTION\n            or not",
        "            not",
    ),
    (
        "no-decision-label",
        check_a_decision_label_is_never_scored,
        "            or not label.subject_id.startswith(_PREDICTION_PREFIX)\n",
        "",
    ),
    (
        "pool-reader-lookup",
        check_the_pool_reader_takes_the_produced_snapshots,
        "return int(match[1])",
        "return int(match[1]) + 1",
    ),
    (
        "member-is-the-forecasting-brain",
        check_the_member_is_the_brain_that_forecasts_now,
        "            or prediction.status is not ForecastStatus.FORECAST\n",
        "            or prediction.status is ForecastStatus.FORECAST\n",
    ),
    (
        "pool-row-is-the-served-pool",
        check_a_pool_row_is_the_pool_the_cycle_served,
        "Fraction(member.weight) * Fraction(member.probs[index])",
        "Fraction(member.weight) * Fraction(view.clim[index])",
    ),
    (
        "pool-row-keeps-the-unweighted-remainder",
        check_a_pool_row_is_the_pool_the_cycle_served,
        "leftover = Fraction(view.unweighted)",
        "leftover = Fraction(0)",
    ),
    (
        "late-label-does-not-block-weights",
        check_a_late_label_does_not_block_the_weights,
        "mine = isinstance(record, kinds)",
        "mine = True",
    ),
)
"""The control's name, its check, and the text of scores.py its mutant replaces."""


@pytest.mark.parametrize(
    ("check", "old", "new"),
    [control[1:] for control in CONTROLS],
    ids=[control[0] for control in CONTROLS],
)
def test_a_control_holds_and_its_mutant_turns_it_red(
    check: Callable[[ModuleType], None], old: str, new: str
) -> None:
    check(scores)
    assert red(check, mutant(old, new))


def test_the_unchanged_source_as_a_mutant_module_stays_green() -> None:
    """The in-memory module is a faithful copy: an identity mutant passes every control."""
    same = mutant('_PREDICTION_PREFIX: Final = "prd_"', '_PREDICTION_PREFIX: Final = "prd_"')
    for control in CONTROLS:
        assert not red(control[1], same)


# --- the rows -----------------------------------------------------------------------------------


def test_an_abstain_scores_as_climatology_and_a_void_label_is_counted_not_scored() -> None:
    given = world([Answer(A), Answer(B, h1=None, cli_version="1.4.0")], [Answer(A, outcome=None)])
    result = books(scores, given, ready_ms(1))
    claude, codex = (row.score for row in result.scores)
    assert (claude.n_forecast, claude.n_void, claude.n_abstain, claude.n_failed) == (1, 1, 0, 0)
    assert (codex.n_forecast, codex.n_abstain, codex.cell.cli_major) == (0, 1, 1)
    assert codex.skill_all.mean == 0
    assert codex.mean_brier == codex.mean_brier_clim
    assert codex.hit_rate is None
    assert rows_of(result) == {
        (A, "model-a", HOUR_S): 1,
        (A, "model-a", FOUR_HOURS_S): 0,
        (B, "model-a", HOUR_S): 0,
    }


def test_a_row_carries_the_packs_climatology_the_cycle_time_and_the_stated_confidence() -> None:
    given = world([Answer(A, h1=(60, 20, 20))])
    journal = scores._journal(given.entries)
    by_cell = scores._rows(journal, scores._Packs(given.packs.get), ready_ms(0))
    ((item,),) = by_cell.values()
    pack = next(iter(given.packs.values()))
    stats = pack.facts_of(SYMBOL).stats  # type: ignore[union-attr]
    assert stats is not None
    assert item.row.clim == probs_of_counts(stats.clim_1h)
    assert item.row.probs == (Fraction(3, 5), Fraction(1, 5), Fraction(1, 5))
    assert (item.row.cycle_ms, item.row.resolved_ms) == (boundary(0), ready_ms(0))
    assert (item.row.confidence_pct, item.row.outcome) == (60, UP)
    assert (item.cell.model_id, item.cell.cli_major, item.cell.horizon_s) == ("model-a", 2, HOUR_S)


def test_a_new_model_is_one_voter_with_its_predecessors_prior() -> None:
    given = world([Answer(A)], [Answer(A, model="model-b")])
    result = books(scores, given, ready_ms(1))
    assert [row.score.cell.model_id for row in result.scores] == ["model-a", "model-b"]
    (member,) = result.weights[0].snapshot.members
    assert (member.model_id, member.n_eff) == ("model-b", Decimal("1.3"))
    assert [
        row.cell.model_id
        for row in result.calibration.snapshot.cells
        if row.cell.horizon_s == HOUR_S
    ] == ["model-a", "model-b"]
    (unlabelled,) = result.weights[1].snapshot.members
    assert (unlabelled.model_id, unlabelled.n_eff) == ("model-b", 0)


def test_a_successor_waits_for_its_original_exchange_receipt() -> None:
    given = world([Answer(A)], [Answer(A, model="model-b")])
    received = {
        row.receipt_exch_ms
        for row in given.records
        if isinstance(row, PredictionRecord) and row.model_id == "model-b"
    }
    (receipt_ms,) = received
    for as_of, expected in ((receipt_ms - 1, "model-a"), (receipt_ms, "model-b")):
        result = books(scores, given, as_of)
        assert {
            member.model_id for weight in result.weights for member in weight.snapshot.members
        } == {expected}
        assert result.calibration is not None
        models = {row.cell.model_id for row in result.calibration.snapshot.cells}
        assert ("model-b" in models) is (as_of == receipt_ms)


def test_the_policy_is_injected_and_the_share_stays_initial_below_the_floor() -> None:
    given = world([Answer(A)])
    result = scores.score_books(
        given.entries,
        load_pack=given.packs.get,
        as_of_ms=ready_ms(0),
        at_utc_ns=NOW_NS,
        policy=scores.ScorePolicy(
            cadence_s=900,
            weights=WeightPolicy(half_life_days=45, w_clim_initial=Decimal("0.3"), min_n_eff=60),
            parent=Decimal("0.01"),
        ),
    )
    score = result.scores[0].score
    assert (score.cadence_s, score.half_life_days, score.as_of_ms) == (900, 45, ready_ms(0))
    snapshot = result.weights[0].snapshot
    assert (snapshot.w_clim, snapshot.min_n_eff, snapshot.parent) == (
        Decimal("0.3"),
        60,
        Decimal("0.01"),
    )
    assert {record.at_utc_ns for record in result.pending} == {NOW_NS}


# --- refusals -----------------------------------------------------------------------------------


def test_missing_or_foreign_inputs_are_refused_by_name() -> None:
    given = world([Answer(A)])
    as_of = ready_ms(0)
    cases: dict[str, Callable[[], object]] = {
        "SCORE_CALL_UNAVAILABLE": lambda: books(scores, given.without(AiCallRecord), as_of),
        "SCORE_PREDICTION_UNAVAILABLE": lambda: books(
            scores, given.without(PredictionRecord), as_of
        ),
        "SCORE_ORIGINAL_PACK_UNAVAILABLE": lambda: books(scores, World(given.records, {}), as_of),
        "SCORE_CLI_MAJOR_UNAVAILABLE": lambda: books(
            scores, world([Answer(A, cli_version="v2")]), as_of
        ),
        "SCORE_AS_OF_REGRESSION_REFUSED": lambda: books(
            scores,
            given.plus(journaled_weights(as_of + 1, {A: "1"}, at_utc_ns=NOW_NS)),
            as_of,
        ),
        "SCORE_ENTRIES_REQUIRED": lambda: books(scores, given, as_of, entries=given.records),  # type: ignore[arg-type]
        "SCORE_AS_OF_REQUIRED": lambda: books(scores, given, True),  # noqa: FBT003
        "SCORE_POLICY_REQUIRED": lambda: scores.score_books(
            given.entries,
            load_pack=given.packs.get,
            as_of_ms=as_of,
            at_utc_ns=NOW_NS,
            policy=WeightPolicy(),  # type: ignore[arg-type]
        ),
        "SCORE_CLOCK_REFUSED": lambda: scores.score_books(
            given.entries,
            load_pack=given.packs.get,
            as_of_ms=as_of,
            at_utc_ns=-1,
            policy=policy(),
        ),
    }
    for code, run in cases.items():
        assert refusal(scores, run) == code
    bad_kinds: tuple[object, ...] = ((), (ScoreRecord, ScoreRecord), (PoolRecord,), [ScoreRecord])
    for kinds in bad_kinds:
        code = refusal(scores, partial(books, scores, given, as_of, kinds=kinds))
        assert code == "SCORE_KINDS_REQUIRED"
    assert books(scores, given, as_of, kinds=(ScoreRecord,)).pending


def test_a_call_of_another_account_or_an_unparsed_call_is_refused() -> None:
    given = world([Answer(A)])
    call = next(row for row in given.records if isinstance(row, AiCallRecord))
    other = call.result.model_copy(update={"account_id": "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"})
    foreign = AiCallRecord.model_validate_json(
        canonical_bytes(call.model_copy(update={"result": other}).body())
    )
    swapped = World(tuple(foreign if row is call else row for row in given.records), given.packs)
    assert refusal(scores, lambda: books(scores, swapped, ready_ms(0))) == (
        "SCORE_CALL_BINDING_REFUSED"
    )
    twice = given.plus(foreign)
    assert refusal(scores, lambda: books(scores, twice, ready_ms(0))) == "SCORE_CALL_AMBIGUOUS"
    wrong_pack = World(
        given.records, {next(iter(given.packs)): evidence_pack(as_of_ms=boundary(3))}
    )
    assert refusal(scores, lambda: books(scores, wrong_pack, ready_ms(0))) == (
        "SCORE_ORIGINAL_PACK_UNAVAILABLE"
    )


def test_the_policy_refuses_values_out_of_range() -> None:
    for cadence in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="cadence_s"):
            scores.ScorePolicy(cadence_s=cadence, weights=WeightPolicy())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="WeightPolicy"):
        scores.ScorePolicy(cadence_s=900, weights=None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="parent"):
        scores.ScorePolicy(cadence_s=900, weights=WeightPolicy(), parent=Decimal("NaN"))


# --- the source ---------------------------------------------------------------------------------

TRADE_RESULT_NAMES: Final = ("pnl", "r_multiple", "mfe_r", "mae_r", "barrier", "fill", "streak")


def trade_result_names(source: str) -> set[str]:
    """The attribute and variable names of ``source`` that name a trade result (M57)."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        name = (
            node.attr
            if isinstance(node, ast.Attribute)
            else node.id
            if isinstance(node, ast.Name)
            else node.arg
            if isinstance(node, (ast.arg, ast.keyword))
            else None
        )
        if name is not None and any(word in name.lower() for word in TRADE_RESULT_NAMES):
            names.add(name)
    return names


def test_the_kernel_reads_no_trade_result_field() -> None:
    assert trade_result_names(SOURCE) == set()
    reading = SOURCE.replace("outcome=label.direction.outcome", "outcome=label.barrier.r_multiple")
    assert reading != SOURCE
    assert trade_result_names(reading) == {"barrier", "r_multiple"}


def runtime_imports(source: str) -> set[str]:
    """The modules ``source`` imports when it is loaded (TYPE_CHECKING blocks excluded)."""
    modules: set[str] = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.Import):
            modules |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
    return modules


def test_the_kernel_loads_without_the_journal_a_configuration_or_a_clock() -> None:
    """AR-B-10 and the host import: only the standard library and the pure domain at load."""
    modules = runtime_imports(SOURCE)
    assert {name for name in modules if not name.startswith("trader_domain.")} == {
        "__future__",
        "re",
        "dataclasses",
        "decimal",
        "fractions",
        "typing",
    }
    assert "trader_domain.clock" not in modules
    with_journal = SOURCE.replace(
        "from trader_domain.brain_wire import", "from trader.agent.brain.journal import"
    )
    assert "trader.agent.brain.journal" in runtime_imports(with_journal)


# --- the owners (the real Linux journal) --------------------------------------------------------


linux_journal: Final = pytest.mark.skipif(
    importlib.util.find_spec("fcntl") is None, reason="the real journal needs fcntl (Linux)"
)
"""Decided before any fixture: the same condition as ``pytest.importorskip("fcntl")``."""


def state_digest(entries: tuple[JournalEntry, ...]) -> str:
    states = {
        entry.record.provider_id.value: entry.record.state.value
        for entry in entries
        if isinstance(entry.record, ProviderStateRecord)
    }
    return canonical_sha256(states)


@linux_journal
def test_the_owners_append_their_own_kinds_once(tmp_path: Path) -> None:
    from trader.agent.brain.journal import BrainJournal  # noqa: PLC0415 - Linux only

    given = world([Answer(A), Answer(B, cli_version="1.4.0")])
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    clock = ManualClock(NOW_NS)
    with BrainJournal.open(directory, clock, state_digest=state_digest) as journal:
        for record in given.records:
            journal.append(record)
        score_book = scores.ScoreBook(journal, clock, load_pack=given.packs.get, policy=policy)
        weight_book = scores.WeightBook(journal, clock, load_pack=given.packs.get, policy=policy)
        expected = books(scores, given, ready_ms(0))
        weights = weight_book.publish(ready_ms(0))
        assert (weights.reason, len(weights.record_hashes)) == (None, 3)
        scored = score_book.publish(ready_ms(0))
        assert (scored.reason, len(scored.record_hashes)) == (None, 2)
        kinds = (ScoreRecord, WeightSnapshotRecord, CalibrationSnapshotRecord)
        appended = [entry.record for entry in journal.replay() if isinstance(entry.record, kinds)]
        assert [canonical_bytes(record.body()) for record in appended] == [
            canonical_bytes(record.body())
            for record in (*expected.weights, expected.calibration, *expected.scores)
        ]
        size = len(journal.replay())
        for book in (score_book, weight_book):
            again = book.publish(ready_ms(0))
            assert (again.reason, again.record_hashes, book.last_refusal) == (None, (), None)
        assert len(journal.replay()) == size
        earlier = weight_book.publish(ready_ms(0) - 1)
        assert earlier.reason == "SCORE_AS_OF_REGRESSION_REFUSED"
        assert weight_book.last_refusal == "SCORE_AS_OF_REGRESSION_REFUSED"
        assert len(journal.replay()) == size


@linux_journal
def test_an_owner_needs_callable_ports_and_refuses_without_a_line(tmp_path: Path) -> None:
    from trader.agent.brain.journal import BrainJournal  # noqa: PLC0415 - Linux only

    given = world([Answer(A)])
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    clock = ManualClock(NOW_NS)
    with BrainJournal.open(directory, clock, state_digest=state_digest) as journal:
        for record in given.records:
            journal.append(record)
        size = len(journal.replay())
        with pytest.raises(scores.ScoreRefusedError, match="SCORE_OWNER_REQUIRED"):
            scores.WeightBook(journal, clock, load_pack=given.packs.get, policy=None)  # type: ignore[arg-type]
        with pytest.raises(scores.ScoreRefusedError, match="SCORE_OWNER_REQUIRED"):
            scores.ScoreBook(journal, clock, load_pack=None, policy=policy)  # type: ignore[arg-type]
        missing = scores.WeightBook(journal, clock, load_pack=lambda _sha: None, policy=policy)
        run = missing.publish(ready_ms(0))
        assert (run.reason, run.record_hashes) == ("SCORE_ORIGINAL_PACK_UNAVAILABLE", ())
        unsound = scores.ScoreBook(
            journal,
            clock,
            load_pack=given.packs.get,
            policy=lambda: None,  # type: ignore[arg-type, return-value]
        )
        assert unsound.publish(ready_ms(0)).reason == "SCORE_POLICY_REQUIRED"
        assert len(journal.replay()) == size
