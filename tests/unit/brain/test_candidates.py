"""The B4/B9 candidate gate owner on journals built by the real record constructors.

Every value is SYNTHETIC: cycles of the default two-symbol pack (``pack_builders``: BTCUSDT and
ETHUSDT) a quarter of an hour apart, one brain (Claude, weight 1, identity calibration) whose 1h
and 4h triplets are set per cycle and symbol, and ``pool.py``'s own kernel for the POOL records.
The kernel controls run on in-memory sealed journals; the owner controls and the consumer proof
run on the real Linux journal. Each named control runs its subject on a concrete journal and is
shown RED on one in-memory mutant of ``candidates.py`` (lesson 81). The pin of the closed
``SkipReason`` domain runs on ``SkipReason`` itself and is shown RED on one in-memory mutant of
its definition in ``brain_ensemble.py``.

With the pack's climatology and the weight snapshot's ``w_clim`` 0.25 the edges are: UP (60, 20,
20) +0.32 at 1h and +0.30 at 4h, DOWN (20, 20, 60) -0.28 and -0.30, FLAT (34, 33, 33) +0.03 and
+0.01; the default ``min_edge`` is 0.15.
"""

from __future__ import annotations

import ast
import hashlib
import sys
from dataclasses import dataclass, field, replace
from decimal import Decimal
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.unit.brain.discussion_builders import CLIM, PACK_REF
from tests.unit.brain.pack_builders import (
    ACCOUNT,
    AS_OF_MS,
    CYCLE,
    changed,
    evidence_pack,
    forecast_answer,
    symbol_facts,
    text,
)
from trader.agent.brain import candidates
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pool import ForecastPool, PoolRefusedError, _cycle, _results
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer, RuntimeRefusedError
from trader_domain import brain_ensemble
from trader_domain.brain_calibration import (
    CalibrationSource,
    CellCalibration,
    calibration_snapshot,
)
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ensemble import (
    Candidate,
    DebateCounters,
    EnsemblePolicy,
    PoolForecast,
    PoolSubject,
    Skip,
    SkipReason,
    Voter,
    candidate_gate,
    pool,
)
from trader_domain.brain_ids import cycle_id_of, episode_id_of, request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_outputs import ForecastStatus, ForecastV1, PlanSide
from trader_domain.brain_pack import PackSession, QualitySection
from trader_domain.brain_records import (
    GENESIS_HASH,
    AiCallRecord,
    AiDispatchRecord,
    CalibrationSnapshotRecord,
    CandidateRecord,
    CheckStatus,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestFinish,
    CycleRequestState,
    CycleStartedRecordV2,
    ForecastCall,
    GateVerdict,
    JournalEntry,
    PoolRecord,
    PredictionRecord,
    WeightSnapshotRecord,
)
from trader_domain.brain_scoring import ScoreCell, probs_of_percents
from trader_domain.brain_weights import MemberWeight, WeightSnapshot
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    CallOutcome,
    CallPurpose,
    CallUsage,
)
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.market_quality import VerdictStatus

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from types import CodeType

    from trader_domain.brain_ensemble import PoolResult
    from trader_domain.brain_pack import EvidencePack, SymbolFacts
    from trader_domain.brain_records import JournalRecord

type Triple = tuple[int, int, int]
type Row = tuple[str, int, str]

A: Final = ProviderId.CLAUDE_CLI
MODEL: Final = "model-a"
BTC: Final = "BTCUSDT"
ETH: Final = "ETHUSDT"
HOUR_S: Final = 3_600
FOUR_HOURS_S: Final = 14_400
MINUTE_MS: Final = 60_000
DAY_MS: Final = 86_400_000
NS_PER_MS: Final = 1_000_000
MIDNIGHT_MS: Final = AS_OF_MS - AS_OF_MS % DAY_MS + DAY_MS
"""The first UTC midnight after ``AS_OF_MS`` (18:00 UTC): 6 hours later."""
OWNER_NOW_NS: Final = (AS_OF_MS + 10 * MINUTE_MS) * NS_PER_MS
"""The owners' clock: 10 minutes after the boundary, the same UTC day."""
UP: Final = (60, 20, 20)
DOWN: Final = (20, 20, 60)
FLAT: Final = (34, 33, 33)
LONG: Final = "LONG"
SHORT: Final = "SHORT"
POLICY: Final = EnsemblePolicy()
SOURCE_PATH: Final = Path(candidates.__file__)
SOURCE: Final = SOURCE_PATH.read_text(encoding="utf-8")


# --- the journal under construction --------------------------------------------------------------


@dataclass(frozen=True)
class Spec:
    """One cycle: its boundary and each symbol's (1h, 4h) triplets. In the pack, ``closed``
    symbols have the session NO_TRADING and ``warned`` ones the data-quality verdict WARN."""

    boundary_ms: int
    btc: tuple[Triple, Triple] = (FLAT, FLAT)
    eth: tuple[Triple, Triple] = (FLAT, FLAT)
    min_ok: int = 1
    closed: tuple[str, ...] = ()
    warned: tuple[str, ...] = ()


@dataclass
class Chain:
    """A journal under construction: sealed in memory, or the real one when ``journal`` is set."""

    journal: BrainJournal | None = None
    lines: list[JournalEntry] = field(default_factory=list)
    packs: dict[str, EvidencePack] = field(default_factory=dict)

    def add(self, record: JournalRecord) -> JournalEntry:
        if self.journal is not None:
            return self.journal.append(record)
        previous = self.lines[-1].record_hash if self.lines else GENESIS_HASH
        entry = JournalEntry.seal(previous, record)
        self.lines.append(entry)
        return entry

    @property
    def entries(self) -> tuple[JournalEntry, ...]:
        return self.journal.replay() if self.journal is not None else tuple(self.lines)


def open_chain(as_of_ms: int, journal: BrainJournal | None = None) -> Chain:
    """A journal holding the brain's weight (1h, 4h) and calibration snapshots of ``as_of_ms``."""
    chain = Chain(journal)
    at = as_of_ms * NS_PER_MS
    cells: list[CellCalibration] = []
    for horizon in (HOUR_S, FOUR_HOURS_S):
        weight = WeightSnapshot(
            role=Role.FORECASTER,
            target_version=1,
            horizon_s=horizon,
            as_of_ms=as_of_ms,
            min_n_eff=150,
            shrink_n0=300,
            step_cap=Decimal("0.1"),
            local_weight_cap=Decimal("0.15"),
            parent=Decimal(0),
            w_clim=Decimal("0.25"),
            members=(
                MemberWeight(
                    provider=A,
                    model_id=MODEL,
                    cli_major=2,
                    n_eff=Decimal(0),
                    skill=Decimal(0),
                    lcb90=Decimal(0),
                    ucb90=Decimal(0),
                    trust=Decimal(0),
                    target=Decimal(1),
                    weight=Decimal(1),
                    excluded=False,
                    local_capped=False,
                ),
            ),
        )
        chain.add(
            WeightSnapshotRecord(at_utc_ns=at, snapshot=weight, snapshot_sha256=weight.sha256())
        )
        cells.append(
            CellCalibration(
                cell=ScoreCell(
                    provider=A,
                    model_id=MODEL,
                    cli_major=2,
                    role=Role.FORECASTER,
                    target_version=1,
                    horizon_s=horizon,
                ),
                as_of_ms=as_of_ms,
                a=Decimal(1),
                source=CalibrationSource.IDENTITY,
                n_eff=Decimal(0),
                rows=0,
                eval_rows=0,
                gain_nats=None,
            )
        )
    calibration = calibration_snapshot(cells, as_of_ms)
    chain.add(
        CalibrationSnapshotRecord(
            at_utc_ns=at, snapshot=calibration, snapshot_sha256=calibration.sha256()
        )
    )
    return chain


def facts_of(symbol: str, mark: str, spec: Spec) -> SymbolFacts:
    facts = symbol_facts(symbol, mark)
    if symbol in spec.closed:
        facts = facts.model_copy(update={"session": PackSession.NO_TRADING})
    if symbol in spec.warned:
        warn = QualitySection(verdict=VerdictStatus.WARN, reasons=())
        facts = facts.model_copy(update={"quality": warn})
    return facts


def pack_of(spec: Spec) -> EvidencePack:
    return evidence_pack(
        facts_of(BTC, "67000", spec), facts_of(ETH, "2500", spec), as_of_ms=spec.boundary_ms
    )


def percents(values: Triple) -> dict[str, int]:
    up, flat, down = values
    return {"up_pct": up, "flat_pct": flat, "down_pct": down}


def answer_of(pack: EvidencePack, spec: Spec) -> str:
    """The brain's forecast answer: the builders' one with the triplets of ``spec``."""
    answer = forecast_answer(pack)
    for index, (h1, h4) in enumerate((spec.btc, spec.eth)):
        answer = changed(answer, f"forecasts.{index}.h1", percents(h1))
        answer = changed(answer, f"forecasts.{index}.h4", percents(h4))
    return text(answer)


def dispatch(
    cycle_id: str, request: str, pack: EvidencePack, at: int, deadline: int
) -> AiDispatchRecord:
    return AiDispatchRecord(
        at_utc_ns=at,
        request_id=request,
        cycle_id=cycle_id,
        episode_id=None,
        symbol=None,
        provider_id=A,
        account_id=ACCOUNT,
        model_id=MODEL,
        role=Role.FORECASTER,
        purpose=CallPurpose.DECISION,
        round_no=0,
        attempt=0,
        output_schema_id="brain.forecast.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        prompt_sha256="a" * 64,
        charter_sha256="c" * 64,
        context_ref="core:fixture",
        context_generation=1,
        context_sha256="d" * 64,
        deadline_utc_ns=deadline,
    )


def call_record(
    cycle_id: str, request: str, pack: EvidencePack, raw: str, at: int, deadline: int
) -> AiCallRecord:
    result = call_result(request, raw, at)
    return AiCallRecord(
        at_utc_ns=at,
        request_id=request,
        cycle_id=cycle_id,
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
        deadline_utc_ns=deadline,
        result=result,
        check=CheckStatus.PARSED,
        check_reason=None,
        check_message=None,
    )


def call_result(request: str, raw: str, at: int) -> BrainCallResult:
    """A's answered result of ``request``: ``raw`` received at ``at``. It names no scope, so a
    discussion fixture binds it to its own debit (``call_record`` is a FORECASTER call)."""
    return BrainCallResult(
        request_id=request,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=A,
        account_id=ACCOUNT,
        model=MODEL,
        model_reported=None,
        cli_version="2.1.292",
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=at - 1,
        received_utc_ns=at,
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


def add_cycle(chain: Chain, spec: Spec) -> str:
    """The records of one finished v2 cycle: START, debit, call, predictions and FINISH."""
    pack = pack_of(spec)
    chain.packs[pack.content_sha256()] = pack
    cycle_id = cycle_id_of(spec.boundary_ms)
    request = request_id_of(cycle_id, Role.FORECASTER, A, 0)
    raw = answer_of(pack, spec)
    at = spec.boundary_ms * NS_PER_MS
    deadline = at + 10
    start = chain.add(
        CycleStartedRecordV2(
            at_utc_ns=at,
            cycle_id=cycle_id,
            boundary_exch_ms=spec.boundary_ms,
            pack_sha256=pack.content_sha256(),
            pack_ref=pack.pack_ref,
            symbols=pack.symbol_names(),
            providers=(A,),
            horizons_s=(HOUR_S, FOUR_HOURS_S),
            pool_min_ok=spec.min_ok,
        )
    )
    chain.add(dispatch(cycle_id, request, pack, at + 1, deadline))
    call = chain.add(call_record(cycle_id, request, pack, raw, at + 2, deadline))
    forecast = ForecastCall(
        cycle_id,
        request,
        A,
        ACCOUNT,
        MODEL,
        Role.FORECASTER,
        pack.pack_ref,
        pack.as_of_exch_ms,
        pack.as_of_exch_ms + 4_000,
    )
    rows = [
        PredictionRecord.of_row(row, forecast, at_utc_ns=at + 3)
        for row in ForecastV1.model_validate_json(raw).forecasts
    ]
    for row in rows:
        chain.add(row)
    chain.add(
        CycleFinishedRecord(
            at_utc_ns=at + 4,
            cycle_id=cycle_id,
            started_record_hash=start.record_hash,
            pack_sha256=pack.content_sha256(),
            state=CycleFinishState.COMPLETE,
            requests=(
                CycleRequestFinish(
                    provider_id=A,
                    request_id=request,
                    attempt=0,
                    state=CycleRequestState.RESULT_RECORDED,
                    result_record_hash=call.record_hash,
                    reason_code=None,
                ),
            ),
            prediction_ids=tuple(sorted(row.prediction_id for row in rows)),
        )
    )
    return cycle_id


def pool_results(chain: Chain, cycle_id: str) -> tuple[PoolResult, ...]:
    """The cycle's pools by ``pool.py``'s own kernel (what ``ForecastPool`` journals)."""
    return _results(_cycle(chain.entries, cycle_id, chain.packs.get))


def add_pools(chain: Chain, cycle_id: str) -> None:
    at = pool_at(cycle_id, chain)
    for result in pool_results(chain, cycle_id):
        chain.add(PoolRecord.of(result, cycle_id=cycle_id, at_utc_ns=at))


def pool_at(cycle_id: str, chain: Chain) -> int:
    """One nanosecond after the cycle's FINISH."""
    finish = next(
        entry.record
        for entry in chain.entries
        if isinstance(entry.record, CycleFinishedRecord) and entry.record.cycle_id == cycle_id
    )
    return finish.at_utc_ns + 1


def plan_of(
    chain: Chain, cycle_id: str, module: ModuleType, policy: EnsemblePolicy = POLICY
) -> Any:
    return module.candidate_plan(chain.entries, cycle_id, load_pack=chain.packs.get, policy=policy)


def gate(chain: Chain, cycle_id: str, module: ModuleType, policy: EnsemblePolicy = POLICY) -> Any:
    """The kernel's plan of the cycle, its pending records appended (the owner's work)."""
    plan = plan_of(chain, cycle_id, module, policy)
    for record in plan.pending(at_utc_ns=plan.finish_utc_ns + 2):
        chain.add(record)
    return plan


def based(spec: Spec) -> tuple[Chain, str]:
    """A journal with the cycle of ``spec`` and its pools, not gated yet."""
    chain = open_chain(spec.boundary_ms)
    cycle_id = add_cycle(chain, spec)
    add_pools(chain, cycle_id)
    return chain, cycle_id


def run(
    *specs: Spec, module: ModuleType = candidates, policy: EnsemblePolicy = POLICY
) -> tuple[Chain, list[Any]]:
    """Each cycle in turn: its records, its pools, then its gate."""
    chain = open_chain(min(spec.boundary_ms for spec in specs))
    plans: list[Any] = []
    for spec in specs:
        cycle_id = add_cycle(chain, spec)
        add_pools(chain, cycle_id)
        plans.append(gate(chain, cycle_id, module, policy))
    return chain, plans


def label_of(verdict: Candidate | Skip) -> str:
    return verdict.side.value if isinstance(verdict, Candidate) else verdict.reason.value


def labels(plan: Any) -> list[Row]:
    """(symbol, horizon, the CANDIDATE's side or the SKIP's reason) of each pool, in order."""
    return [
        (item.result.subject.symbol, item.result.subject.horizon_s, label_of(item.verdict))
        for item in plan.gated
    ]


def rows(btc_h1: str, btc_h4: str, eth_h1: str, eth_h4: str) -> list[Row]:
    return [
        (BTC, HOUR_S, btc_h1),
        (BTC, FOUR_HOURS_S, btc_h4),
        (ETH, HOUR_S, eth_h1),
        (ETH, FOUR_HOURS_S, eth_h4),
    ]


def refusal(module: ModuleType, attempt: Callable[[], object]) -> str:
    """The refusal code ``attempt`` raises (an AssertionError when it does not refuse)."""
    try:
        attempt()
    except (module.CandidateRefusedError, PoolRefusedError) as error:
        return str(error.code)
    raise AssertionError("the kernel did not refuse")


# --- the gate over values ------------------------------------------------------------------------


def pooled(symbol: str, horizon: int, triple: Triple, *, min_ok: int = 1) -> PoolResult:
    """The pool of the one brain's forecast on the default pack (climatology 0.3/0.4/0.3)."""
    forecast = PoolForecast(
        Voter(A, ACCOUNT, MODEL),
        symbol,
        horizon,
        PACK_REF,
        ForecastStatus.FORECAST,
        probs_of_percents(*triple),
    )
    return pool(
        [forecast],
        {A: Decimal(1)},
        CLIM,
        Decimal("0.25"),
        subject=PoolSubject(PACK_REF, symbol, horizon),
        policy=EnsemblePolicy(min_ok=min_ok),
    )


def market(
    module: ModuleType,
    dq: VerdictStatus = VerdictStatus.PASS,
    session: PackSession = PackSession.CONTINUOUS,
) -> Any:
    return module.GateFacts(dq, session)


def judged(
    module: ModuleType,
    results: Sequence[PoolResult],
    *,
    facts: dict[str, Any] | None = None,
    history: Sequence[Any] = (),
    policy: EnsemblePolicy = POLICY,
) -> list[Row]:
    markets = facts if facts is not None else {BTC: market(module), ETH: market(module)}
    gated = module.gate_pools(
        results, markets, history, cycle_id=CYCLE, boundary_exch_ms=AS_OF_MS, policy=policy
    )
    return [
        (item.result.subject.symbol, item.result.subject.horizon_s, label_of(item.verdict))
        for item in gated
    ]


# --- the controls: each holds on candidates.py and is RED on its mutant ---------------------------


def check_every_skip_reason_has_its_path(module: ModuleType) -> None:
    """Every SkipReason, each from its own cause; the positive control is admitted LONG."""
    up = pooled(BTC, HOUR_S, UP)
    recent = (module.DebateStart(BTC, PlanSide.LONG, AS_OF_MS - 10 * MINUTE_MS),)
    other = (module.DebateStart(ETH, PlanSide.SHORT, AS_OF_MS - 10 * MINUTE_MS),)
    cases: list[tuple[list[Row], list[Row]]] = [
        (judged(module, [up]), [(BTC, HOUR_S, LONG)]),
        (
            judged(module, [up], facts={BTC: market(module, dq=VerdictStatus.FAIL)}),
            [(BTC, HOUR_S, "DATA_QUALITY")],
        ),
        (
            judged(module, [up], facts={BTC: market(module, session=PackSession.NO_TRADING)}),
            [(BTC, HOUR_S, "SESSION_CLOSED")],
        ),
        (judged(module, [pooled(BTC, HOUR_S, UP, min_ok=2)]), [(BTC, HOUR_S, "NO_QUORUM")]),
        (judged(module, [pooled(BTC, HOUR_S, FLAT)]), [(BTC, HOUR_S, "NO_EDGE")]),
        (judged(module, [up], history=recent), [(BTC, HOUR_S, "DEDUPED")]),
        (
            judged(module, [up], history=other, policy=EnsemblePolicy(debate_max_per_day=1)),
            [(BTC, HOUR_S, "DEBATE_CAP")],
        ),
        (
            judged(module, [up, pooled(BTC, FOUR_HOURS_S, DOWN)]),
            [(BTC, HOUR_S, LONG), (BTC, FOUR_HOURS_S, "EPISODE_TAKEN")],
        ),
    ]
    seen: set[str] = set()
    for got, expected in cases:
        assert got == expected
        seen.update(row[2] for row in got)
    assert {reason.value for reason in SkipReason} <= seen


def check_any_input_order_gives_the_same_verdicts(module: ModuleType) -> None:
    """Pools, history and market facts in any order give the same verdicts in content order."""
    results = [pooled(s, h, UP) for s in (BTC, ETH) for h in (HOUR_S, FOUR_HOURS_S)]
    history = [
        module.DebateStart(BTC, PlanSide.SHORT, AS_OF_MS - 50 * MINUTE_MS),
        module.DebateStart(BTC, PlanSide.LONG, AS_OF_MS - 20 * MINUTE_MS),
    ]
    facts = {BTC: market(module), ETH: market(module)}
    policy = EnsemblePolicy(debate_max_per_day=3)
    expected = module.gate_pools(
        results, facts, history, cycle_id=CYCLE, boundary_exch_ms=AS_OF_MS, policy=policy
    )
    assert judged(module, results, history=history, policy=policy) == rows(
        "DEDUPED", "DEDUPED", LONG, "DEDUPED"
    )
    for given, past, markets in (
        (results[::-1], history[::-1], dict(reversed(facts.items()))),
        (results[2:] + results[:2], history, facts),
        (results, history[::-1], facts),
    ):
        assert (
            module.gate_pools(
                given, markets, past, cycle_id=CYCLE, boundary_exch_ms=AS_OF_MS, policy=policy
            )
            == expected
        )


def check_the_cap_counts_the_earlier_cycles_of_the_day(module: ModuleType) -> None:
    """Two discussions started at 18:00 fill a cap of 2: a flipped BTCUSDT at 18:15 is capped."""
    _, plans = run(
        Spec(AS_OF_MS, btc=(UP, UP), eth=(UP, UP)),
        Spec(AS_OF_MS + 15 * MINUTE_MS, btc=(DOWN, DOWN)),
        module=module,
        policy=EnsemblePolicy(debate_max_per_day=2),
    )
    assert [labels(plan) for plan in plans] == [
        rows(LONG, "DEDUPED", LONG, "DEDUPED"),
        rows("DEBATE_CAP", "DEBATE_CAP", "NO_EDGE", "NO_EDGE"),
    ]


def check_a_new_utc_day_restarts_the_cap_but_not_the_dedupe(module: ModuleType) -> None:
    """At 00:00 UTC the cap of 2 filled at 23:30 is free again, while the 23:30 LONG of ETHUSDT
    still dedupes a LONG half an hour later."""
    _, plans = run(
        Spec(MIDNIGHT_MS - 30 * MINUTE_MS, btc=(UP, UP), eth=(UP, UP)),
        Spec(MIDNIGHT_MS, btc=(DOWN, DOWN), eth=(UP, UP)),
        module=module,
        policy=EnsemblePolicy(debate_max_per_day=2),
    )
    assert [labels(plan) for plan in plans] == [
        rows(LONG, "DEDUPED", LONG, "DEDUPED"),
        rows(SHORT, "DEDUPED", "DEDUPED", "DEDUPED"),
    ]


def check_the_dedupe_spans_cycles_and_a_flip_is_admitted(module: ModuleType) -> None:
    """LONG at 0; the same side at 15 min is DEDUPED; the flip at 30 is admitted; the same side
    at 75 is DEDUPED; at 90, exactly ``debate.dedupe_s`` after the flip, it is admitted."""
    _, plans = run(
        Spec(AS_OF_MS, btc=(UP, UP)),
        Spec(AS_OF_MS + 15 * MINUTE_MS, btc=(UP, UP)),
        Spec(AS_OF_MS + 30 * MINUTE_MS, btc=(DOWN, DOWN)),
        Spec(AS_OF_MS + 75 * MINUTE_MS, btc=(DOWN, DOWN)),
        Spec(AS_OF_MS + 90 * MINUTE_MS, btc=(DOWN, DOWN)),
        module=module,
    )
    assert [labels(plan) for plan in plans] == [
        rows(LONG, "DEDUPED", "NO_EDGE", "NO_EDGE"),
        rows("DEDUPED", "DEDUPED", "NO_EDGE", "NO_EDGE"),
        rows(SHORT, "DEDUPED", "NO_EDGE", "NO_EDGE"),
        rows("DEDUPED", "DEDUPED", "NO_EDGE", "NO_EDGE"),
        rows(SHORT, "DEDUPED", "NO_EDGE", "NO_EDGE"),
    ]


def check_the_latest_discussion_is_by_exchange_time(module: ModuleType) -> None:
    """The 18:00 cycle publishes its two BTCUSDT SKIPs (a partial publish cut off by a crash),
    the 18:15 cycle is gated (an ETHUSDT SHORT), then the 18:00 replay journals its ETHUSDT LONG
    after that SHORT. At 18:30 the latest ETHUSDT discussion by exchange time (never by journal
    position) is still the 18:15 SHORT, so a SHORT is DEDUPED. Over the whole journal the
    history at the 18:15 boundary is the 18:00 LONG alone: the 18:15 SHORT is left out."""
    chain = open_chain(AS_OF_MS)
    first = add_cycle(chain, Spec(AS_OF_MS, eth=(UP, UP)))
    add_pools(chain, first)
    second_ms = AS_OF_MS + 15 * MINUTE_MS
    second = add_cycle(chain, Spec(second_ms, eth=(DOWN, DOWN)))
    add_pools(chain, second)
    early = plan_of(chain, first, module)
    for record in early.pending(at_utc_ns=early.finish_utc_ns + 2)[:2]:
        chain.add(record)
    assert labels(gate(chain, second, module)) == rows("NO_EDGE", "NO_EDGE", SHORT, "DEDUPED")
    assert labels(gate(chain, first, module)) == rows("NO_EDGE", "NO_EDGE", LONG, "DEDUPED")
    third = add_cycle(chain, Spec(AS_OF_MS + 30 * MINUTE_MS, eth=(DOWN, DOWN)))
    add_pools(chain, third)
    assert labels(gate(chain, third, module)) == rows("NO_EDGE", "NO_EDGE", "DEDUPED", "DEDUPED")
    history = module.debate_history(chain.entries, before_ms=second_ms)
    assert history == (module.DebateStart(ETH, PlanSide.LONG, AS_OF_MS),)


def check_a_late_earlier_cycle_never_moves_a_replay(module: ModuleType) -> None:
    """The 18:00 cycle publishes its two BTCUSDT records (a partial publish cut off by a crash),
    then the 18:15 cycle publishes two of its four. The 18:00 replay still binds under the LATE
    GATING guard (it has records of its own) and journals its ETHUSDT LONG after them; the 18:15
    replay reads the journal only up to its own first record, so that LONG does not turn its
    ETHUSDT LONG into DEDUPED, and only its two missing records are offered."""
    chain = open_chain(AS_OF_MS)
    first = add_cycle(chain, Spec(AS_OF_MS, btc=(UP, UP), eth=(UP, UP)))
    add_pools(chain, first)
    second = add_cycle(chain, Spec(AS_OF_MS + 15 * MINUTE_MS, btc=(DOWN, DOWN), eth=(UP, UP)))
    add_pools(chain, second)
    early = plan_of(chain, first, module)
    assert labels(early) == rows(LONG, "DEDUPED", LONG, "DEDUPED")
    early_at = early.finish_utc_ns + 2
    head = early.pending(at_utc_ns=early_at)
    for record in head[:2]:
        chain.add(record)
    plan = plan_of(chain, second, module)
    assert labels(plan) == rows(SHORT, "DEDUPED", LONG, "DEDUPED")
    at = plan.finish_utc_ns + 2
    records = plan.pending(at_utc_ns=at)
    for record in records[:2]:
        chain.add(record)
    late = plan_of(chain, first, module)
    assert late.gated == early.gated
    assert [entry is not None for entry in late.journaled] == [True, True, False, False]
    assert late.pending(at_utc_ns=early_at) == head[2:]
    for record in head[2:]:
        chain.add(record)
    replay = plan_of(chain, second, module)
    assert replay.gated == plan.gated
    assert replay.pending(at_utc_ns=at) == records[2:]


def check_one_episode_per_cycle_and_symbol(module: ModuleType) -> None:
    """A second horizon the gate would admit (the flipped side, or the same side with no
    dedupe) is SKIP EPISODE_TAKEN: one CANDIDATE per (cycle, symbol)."""
    chain, plans = run(Spec(AS_OF_MS, btc=(UP, DOWN), eth=(UP, UP)), module=module)
    assert labels(plans[0]) == rows(LONG, "EPISODE_TAKEN", LONG, "DEDUPED")
    chosen = [
        entry.record.episode_id
        for entry in chain.entries
        if isinstance(entry.record, CandidateRecord)
        and entry.record.verdict is GateVerdict.CANDIDATE
    ]
    cycle_id = cycle_id_of(AS_OF_MS)
    assert chosen == [episode_id_of(cycle_id, BTC), episode_id_of(cycle_id, ETH)]
    _, same = run(
        Spec(AS_OF_MS, btc=(UP, UP)), module=module, policy=EnsemblePolicy(debate_dedupe_s=0)
    )
    assert labels(same[0]) == rows(LONG, "EPISODE_TAKEN", "NO_EDGE", "NO_EDGE")


def check_the_counters_move_inside_the_cycle(module: ModuleType) -> None:
    """With a cap of 1 the first admitted CANDIDATE fills it and the next horizon of the same
    side is DEDUPED (``counters_after``)."""
    _, plans = run(
        Spec(AS_OF_MS, btc=(UP, UP), eth=(UP, UP)),
        module=module,
        policy=EnsemblePolicy(debate_max_per_day=1),
    )
    assert labels(plans[0]) == rows(LONG, "DEDUPED", "DEBATE_CAP", "DEBATE_CAP")


def check_the_pack_gives_the_quality_and_the_session(module: ModuleType) -> None:
    """BTCUSDT WARN is open; ETHUSDT NO_TRADING is SESSION_CLOSED (the original pack's facts)."""
    _, plans = run(
        Spec(AS_OF_MS, btc=(UP, UP), eth=(UP, UP), closed=(ETH,), warned=(BTC,)), module=module
    )
    assert labels(plans[0]) == rows(LONG, "DEDUPED", "SESSION_CLOSED", "SESSION_CLOSED")


REPLAY_SPEC: Final = Spec(AS_OF_MS, btc=(UP, DOWN), eth=(UP, UP))


def check_a_replay_offers_only_the_missing_records(module: ModuleType) -> None:
    """Journaled records are kept and only the missing ones are offered; a journaled record
    that is not the recomputation, a second one or one before its pool is refused."""
    chain, cycle_id = based(REPLAY_SPEC)
    first = plan_of(chain, cycle_id, module)
    at = first.finish_utc_ns + 2
    records = first.pending(at_utc_ns=at)
    assert len(records) == 4
    assert first.journaled == (None, None, None, None)
    for record in records[:2]:
        chain.add(record)
    partly = plan_of(chain, cycle_id, module)
    assert not partly.complete
    assert partly.pending(at_utc_ns=at) == records[2:]
    for record in records[2:]:
        chain.add(record)
    done = plan_of(chain, cycle_id, module)
    assert done.complete
    assert done.pending(at_utc_ns=at) == ()
    assert tuple(entry.record for entry in done.journaled) == records
    assert done.gated == first.gated
    altered, _ = based(REPLAY_SPEC)
    altered.add(
        CandidateRecord.of(
            first.gated[0].result, Skip(SkipReason.NO_EDGE), cycle_id=cycle_id, at_utc_ns=at
        )
    )
    twice, _ = based(REPLAY_SPEC)
    twice.add(records[0])
    twice.add(records[0])
    early = open_chain(AS_OF_MS)
    add_cycle(early, REPLAY_SPEC)
    early.add(records[0])
    add_pools(early, cycle_id)
    for given in (altered, twice, early):
        code = refusal(module, partial(plan_of, given, cycle_id, module))
        assert code == "CANDIDATE_REPLAY_BINDING_REFUSED"


def check_a_missing_pool_is_refused(module: ModuleType) -> None:
    """No pool, pools of another cycle, or three pools of four: CANDIDATE_POOL_REQUIRED."""
    chain = open_chain(AS_OF_MS)
    cycle_id = add_cycle(chain, Spec(AS_OF_MS, btc=(UP, UP)))
    attempt = partial(plan_of, chain, cycle_id, module)
    assert refusal(module, attempt) == "CANDIDATE_POOL_REQUIRED"
    results = pool_results(chain, cycle_id)
    at = pool_at(cycle_id, chain)
    other = cycle_id_of(AS_OF_MS + 15 * MINUTE_MS)
    for result in results:
        chain.add(PoolRecord.of(result, cycle_id=other, at_utc_ns=at))
    assert refusal(module, attempt) == "CANDIDATE_POOL_REQUIRED"
    for result in results[:-1]:
        chain.add(PoolRecord.of(result, cycle_id=cycle_id, at_utc_ns=at))
    assert refusal(module, attempt) == "CANDIDATE_POOL_REQUIRED"


def check_a_foreign_pool_is_refused(module: ModuleType) -> None:
    """A journaled POOL of the subject that is not the recomputed pool (another ``w_clim``)."""
    chain = open_chain(AS_OF_MS)
    cycle_id = add_cycle(chain, Spec(AS_OF_MS, btc=(UP, UP)))
    results = pool_results(chain, cycle_id)
    foreign = replace(results[0], w_clim=Decimal("0.3"))
    assert foreign.subject == results[0].subject
    assert foreign.sha256() != results[0].sha256()
    at = pool_at(cycle_id, chain)
    for result in (foreign, *results[1:]):
        chain.add(PoolRecord.of(result, cycle_id=cycle_id, at_utc_ns=at))
    code = refusal(module, partial(plan_of, chain, cycle_id, module))
    assert code == "CANDIDATE_POOL_BINDING_REFUSED"


def check_the_history_and_the_cycle_must_bind(module: ModuleType) -> None:
    """A CANDIDATE of an earlier cycle naming another pack (the default pack, not its own),
    a discussion not before the cycle, a repeated one, or a cycle id that is not the
    boundary's: each is refused by name."""
    earlier = AS_OF_MS + 15 * MINUTE_MS
    chain = open_chain(earlier)
    old = add_cycle(chain, Spec(earlier, btc=(UP, UP)))
    result = pooled(BTC, HOUR_S, UP)
    assert result.subject.pack_ref != pack_of(Spec(earlier)).pack_ref
    verdict = candidate_gate(
        result,
        VerdictStatus.PASS,
        PackSession.CONTINUOUS,
        DebateCounters(now_ms=earlier, started_today=0),
    )
    assert isinstance(verdict, Candidate)
    chain.add(CandidateRecord.of(result, verdict, cycle_id=old, at_utc_ns=pool_at(old, chain)))
    cycle_id = add_cycle(chain, Spec(earlier + 15 * MINUTE_MS, btc=(UP, UP)))
    add_pools(chain, cycle_id)
    code = refusal(module, partial(plan_of, chain, cycle_id, module))
    assert code == "CANDIDATE_HISTORY_REFUSED"
    up = [pooled(BTC, HOUR_S, UP)]
    now = (module.DebateStart(BTC, PlanSide.LONG, AS_OF_MS),)
    again = (module.DebateStart(BTC, PlanSide.LONG, AS_OF_MS - 10 * MINUTE_MS),) * 2
    for history in (now, again):
        code = refusal(module, partial(judged, module, up, history=history))
        assert code == "CANDIDATE_HISTORY_REFUSED"
    wrong = partial(
        module.gate_pools,
        up,
        {BTC: market(module)},
        (),
        cycle_id=cycle_id_of(AS_OF_MS - 15 * MINUTE_MS),
        boundary_exch_ms=AS_OF_MS,
        policy=POLICY,
    )
    assert refusal(module, wrong) == "CANDIDATE_CYCLE_REFUSED"


EPISODE_GUARD: Final = (
    "        if isinstance(verdict, Candidate) and symbol in taken:\n"
    "            verdict = Skip(SkipReason.EPISODE_TAKEN)\n"
    "        elif isinstance(verdict, Candidate):\n"
)
"""The EPISODE_TAKEN guard of ``gate_pools``: its mutant admits a second horizon."""
POOL_BINDING: Final = (
    "    try:\n"
    "        matches = _matches(entries, cycle, results)\n"
    "    except PoolRefusedError:\n"
    '        raise CandidateRefusedError("CANDIDATE_POOL_BINDING_REFUSED") from None\n'
)
"""The POOL binding of ``_bound_pools``: its mutant binds nothing."""
CYCLE_GUARD: Final = (
    "    if cycle_id != cycle_id_of(boundary_exch_ms):\n"
    '        raise CandidateRefusedError("CANDIDATE_CYCLE_REFUSED")\n'
)
"""The cycle guard of ``gate_pools``: its mutant accepts any cycle id."""
LATER_CYCLE_FILTER: Final = (
    "        if boundary < before_ms:\n"
    "            found.append(DebateStart(record.symbol, side, boundary))\n"
)
"""The boundary filter of ``debate_history``: its mutant keeps a later cycle's CANDIDATE."""
LATE_GUARD: Final = (
    "    if _late_gating(journal, cycle):\n"
    '        raise CandidateRefusedError("CANDIDATE_LATE_GATING_REFUSED")\n'
)
"""The LATE GATING guard of ``candidate_plan``: its mutant gates a late earlier cycle."""
REPLAY_EXEMPTION: Final = "    if cycle.start.cycle_id in gated:\n        return False\n"
"""The replay exemption of ``_late_gating``: its mutant applies the guard to replays too."""
RECOVER_REFUSAL: Final = "        self.last_refusal = refused[-1] if refused else None\n"
"""The walk's refusal kept by ``recover``: its mutant leaves the last cycle's outcome."""
LATE_GATING: Final = "CANDIDATE_LATE_GATING_REFUSED"

KERNEL_CONTROLS: Final[tuple[tuple[str, Callable[[ModuleType], None], str, str], ...]] = (
    (
        "skip-paths-read-the-quality",
        check_every_skip_reason_has_its_path,
        "candidate_gate(result, market.dq, market.session, counters, policy=policy)",
        "candidate_gate(result, VerdictStatus.PASS, market.session, counters, policy=policy)",
    ),
    (
        "skip-paths-read-the-session",
        check_every_skip_reason_has_its_path,
        "candidate_gate(result, market.dq, market.session, counters, policy=policy)",
        "candidate_gate(result, market.dq, PackSession.CONTINUOUS, counters, policy=policy)",
    ),
    (
        "order-invariance-of-the-pools",
        check_any_input_order_gives_the_same_verdicts,
        "    ordered = sorted(results, key=_subject)\n",
        "    ordered = list(results)\n",
    ),
    (
        "order-invariance-of-the-history",
        check_any_input_order_gives_the_same_verdicts,
        "    for start in sorted(history, key=_started_at):\n",
        "    for start in history:\n",
    ),
    (
        "cap-counts-earlier-cycles",
        check_the_cap_counts_the_earlier_cycles_of_the_day,
        "    started = sum(1 for start in history if start.start_ms // DAY_MS == today)\n",
        "    started = 0\n",
    ),
    (
        "cap-restarts-each-utc-day",
        check_a_new_utc_day_restarts_the_cap_but_not_the_dedupe,
        "    started = sum(1 for start in history if start.start_ms // DAY_MS == today)\n",
        "    started = sum(1 for start in history)\n",
    ),
    (
        "dedupe-spans-cycles",
        check_the_dedupe_spans_cycles_and_a_flip_is_admitted,
        "        last[start.symbol] = (start.side, start.start_ms)\n",
        "        last.pop(start.symbol, None)\n",
    ),
    (
        "latest-by-exchange-time",
        check_the_latest_discussion_is_by_exchange_time,
        "    for start in sorted(history, key=_started_at):\n",
        "    for start in history:\n",
    ),
    (
        "history-leaves-out-later-cycles",
        check_the_latest_discussion_is_by_exchange_time,
        LATER_CYCLE_FILTER,
        "        found.append(DebateStart(record.symbol, side, boundary))\n",
    ),
    (
        "history-cut-at-the-first-own-record",
        check_a_late_earlier_cycle_never_moves_a_replay,
        "            return entries[:index]\n",
        "            return entries\n",
    ),
    (
        "late-gating-spares-a-replay",
        check_a_late_earlier_cycle_never_moves_a_replay,
        REPLAY_EXEMPTION,
        "",
    ),
    (
        "one-episode-per-cycle-and-symbol",
        check_one_episode_per_cycle_and_symbol,
        EPISODE_GUARD,
        "        if isinstance(verdict, Candidate):\n",
    ),
    (
        "in-cycle-cap",
        check_the_counters_move_inside_the_cycle,
        "            started = after.started_today\n",
        "            started = counters.started_today\n",
    ),
    (
        "in-cycle-dedupe",
        check_the_counters_move_inside_the_cycle,
        "            last[symbol] = (after.last_side, after.last_start_ms)\n",
        "",
    ),
    (
        "pack-session",
        check_the_pack_gives_the_quality_and_the_session,
        "GateFacts(row.quality.verdict, row.session)",
        "GateFacts(row.quality.verdict, PackSession.CONTINUOUS)",
    ),
    (
        "pack-quality",
        check_the_pack_gives_the_quality_and_the_session,
        "GateFacts(row.quality.verdict, row.session)",
        "GateFacts(VerdictStatus.FAIL, row.session)",
    ),
    (
        "replay-binding",
        check_a_replay_offers_only_the_missing_records,
        "            or canonical_bytes(record.body()) != canonical_bytes(expected.body())\n",
        "",
    ),
    (
        "pool-required",
        check_a_missing_pool_is_refused,
        '        raise CandidateRefusedError("CANDIDATE_POOL_REQUIRED")\n',
        "        pass\n",
    ),
    (
        "pool-binding",
        check_a_foreign_pool_is_refused,
        POOL_BINDING,
        "    matches: tuple[JournalEntry | None, ...] = ()\n",
    ),
    (
        "history-pack-binding",
        check_the_history_and_the_cycle_must_bind,
        "            or cycle[0][1].pack_ref != record.pack_ref\n",
        "",
    ),
    (
        "cycle-is-the-boundarys",
        check_the_history_and_the_cycle_must_bind,
        CYCLE_GUARD,
        "",
    ),
)
"""The control's name, its check, and the text of candidates.py its mutant replaces."""


# --- the owner and the consumer (the real Linux journal) -----------------------------------------


def pooled_journal(journal: BrainJournal, clock: ManualClock, spec: Spec) -> tuple[Chain, str]:
    """The cycle of ``spec`` on the real journal, its pools written by ``ForecastPool``."""
    chain = open_chain(spec.boundary_ms, journal)
    cycle_id = add_cycle(chain, spec)
    pools = ForecastPool(journal, clock, load_pack=chain.packs.get, minimum_ok=lambda: 1)
    written = pools.persist(cycle_id)
    assert (written.reason, len(written.record_hashes)) == (None, 4)
    return chain, cycle_id


def advisor_job(cycle_id: str, symbol: str, pack: EvidencePack, clock: ManualClock) -> BrainJob:
    """A round-1 BULL call of the episode of ``symbol`` (what the discussion would send)."""
    episode = episode_id_of(cycle_id, symbol)
    request = BrainCallRequest(
        request_id=request_id_of(episode, Role.BULL, A, 0, round_no=1),
        cycle_id=cycle_id,
        role=Role.BULL,
        purpose=CallPurpose.DECISION,
        output_schema_id="brain.advisor.v1",
        pack_sha256=pack.content_sha256(),
        pack_ref=pack.pack_ref,
        system_text="charter",
        user_text="pack",
        model_id=MODEL,
        account_id=ACCOUNT,
        deadline_utc_ns=clock.now_utc_ns() + 150 * NS_PER_S,
    )
    intent = InvocationIntent(InvocationKind.BULL, probe_only=False)
    return BrainJob(A, request, episode, symbol, 1, 0, None, None, intent)


def check_the_runtime_finds_one_candidate_per_admitted_episode(
    module: ModuleType, directory: Path
) -> None:
    """The consumer proof: the runtime's candidate selection (``CoreInvocationProducer``)
    finds exactly the one CANDIDATE of the admitted episode and refuses the skipped symbol."""
    clock = ManualClock(OWNER_NOW_NS)
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        spec = Spec(AS_OF_MS, btc=(UP, DOWN), eth=(FLAT, FLAT))
        chain, cycle_id = pooled_journal(journal, clock, spec)
        book = module.CandidateBook(journal, clock, load_pack=chain.packs.get, policy=POLICY)
        written = book.persist(cycle_id)
        assert (written.reason, len(written.record_hashes)) == (None, 4)
        entries = journal.replay()
        recorded = [
            (row.symbol, row.horizon_s, row.verdict, row.side, row.skip_reason)
            for row in (entry.record for entry in entries)
            if isinstance(row, CandidateRecord)
        ]
        assert recorded == [
            (BTC, HOUR_S, GateVerdict.CANDIDATE, PlanSide.LONG, None),
            (BTC, FOUR_HOURS_S, GateVerdict.SKIP, None, SkipReason.EPISODE_TAKEN),
            (ETH, HOUR_S, GateVerdict.SKIP, None, SkipReason.NO_EDGE),
            (ETH, FOUR_HOURS_S, GateVerdict.SKIP, None, SkipReason.NO_EDGE),
        ]
        chosen = [
            entry.record_hash
            for entry in entries
            if isinstance(entry.record, CandidateRecord)
            and entry.record.verdict is GateVerdict.CANDIDATE
        ]
        assert chosen == [written.record_hashes[0]]
        pack = chain.packs[spec_sha(chain)]
        producer = CoreInvocationProducer(journal, clock)
        btc = advisor_job(cycle_id, BTC, pack, clock)
        assert producer._scope(btc, producer._entries()) == chosen[0]
        producer.check(btc)
        with pytest.raises(RuntimeRefusedError, match="DURABLE_CANDIDATE_REQUIRED"):
            producer.check(advisor_job(cycle_id, ETH, pack, clock))


def spec_sha(chain: Chain) -> str:
    """The digest of the one pack of ``chain``."""
    (digest,) = chain.packs
    return digest


def check_the_owner_replays_without_a_second_line(module: ModuleType, directory: Path) -> None:
    """A second persist and a recovery append nothing and give the same hashes; a replay under
    another policy that changes a verdict is refused, never rewritten."""
    clock = ManualClock(OWNER_NOW_NS)
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        chain, cycle_id = pooled_journal(journal, clock, Spec(AS_OF_MS, btc=(UP, UP), eth=(UP, UP)))
        book = module.CandidateBook(journal, clock, load_pack=chain.packs.get, policy=POLICY)
        first = book.persist(cycle_id)
        assert (first.reason, len(first.record_hashes), book.last_refusal) == (None, 4, None)
        lines = tuple(entry.line() for entry in journal.replay())
        assert book.persist(cycle_id) == first
        restored = module.CandidateBook(journal, clock, load_pack=chain.packs.get, policy=POLICY)
        assert restored.recover() == (first,)
        assert tuple(entry.line() for entry in journal.replay()) == lines
        stricter = module.CandidateBook(
            journal,
            clock,
            load_pack=chain.packs.get,
            policy=EnsemblePolicy(min_edge=Decimal("0.35")),
        )
        refused = stricter.persist(cycle_id)
        assert (refused.reason, refused.record_hashes, stricter.last_refusal) == (
            "CANDIDATE_REPLAY_BINDING_REFUSED",
            (),
            "CANDIDATE_REPLAY_BINDING_REFUSED",
        )
        assert tuple(entry.line() for entry in journal.replay()) == lines


RECOVERY_NOW_NS: Final = (AS_OF_MS + 25 * MINUTE_MS) * NS_PER_MS
"""The recovery control's clock: after both of its cycles (18:00 and 18:15), the same UTC day."""


def recorded_row(record: CandidateRecord) -> Row:
    """(symbol, horizon, the CANDIDATE's side or the SKIP's reason) of a journaled verdict."""
    label = record.side if record.side is not None else record.skip_reason
    assert label is not None
    return record.symbol, record.horizon_s, label.value


def recovered(
    module: ModuleType, directory: Path, later: Spec, policy: EnsemblePolicy
) -> tuple[list[Row], list[Row]]:
    """The journaled verdicts of two finished cycles after one ``recover()``.

    The real journal holds the START, FINISH and POOLs (``ForecastPool``) of a BTCUSDT UP cycle
    at 18:00, then those of ``later``, and no CANDIDATE/SKIP record yet (both gatings refused, or
    cut off by a crash). A second recovery appends nothing and gives the same hashes.
    """
    clock = ManualClock(RECOVERY_NOW_NS)
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        chain = open_chain(AS_OF_MS, journal)
        pools = ForecastPool(journal, clock, load_pack=chain.packs.get, minimum_ok=lambda: 1)
        ids: list[str] = []
        for spec in (Spec(AS_OF_MS, btc=(UP, UP)), later):
            cycle_id = add_cycle(chain, spec)
            written = pools.persist(cycle_id)
            assert (written.reason, len(written.record_hashes)) == (None, 4)
            ids.append(cycle_id)
        assert not any(isinstance(entry.record, CandidateRecord) for entry in journal.replay())
        book = module.CandidateBook(journal, clock, load_pack=chain.packs.get, policy=policy)
        runs = book.recover()
        assert [(run.cycle_id, run.reason, len(run.record_hashes)) for run in runs] == [
            (cycle_id, None, 4) for cycle_id in ids
        ]
        lines = tuple(entry.line() for entry in journal.replay())
        assert book.recover() == runs
        assert tuple(entry.line() for entry in journal.replay()) == lines
        verdicts = [
            entry.record for entry in journal.replay() if isinstance(entry.record, CandidateRecord)
        ]
    first, second = ids
    return (
        [recorded_row(record) for record in verdicts if record.cycle_id == first],
        [recorded_row(record) for record in verdicts if record.cycle_id == second],
    )


def check_a_recovery_counts_the_earlier_cycle_it_gates_first(
    module: ModuleType, directory: Path
) -> None:
    """START, FINISH and POOLs of 18:00, then of 18:15, neither gated: ``recover()`` gates 18:00
    first, and its BTCUSDT LONG, journaled after the 18:15 START, DEDUPES the 18:15 LONG and
    fills a cap of 1 against the 18:15 flip (DEBATE_CAP): the counters are not cut at the
    START."""
    directory.mkdir(mode=0o700)
    later = AS_OF_MS + 15 * MINUTE_MS
    deduped = recovered(module, directory / "dedupe", Spec(later, btc=(UP, UP)), POLICY)
    assert deduped == (
        rows(LONG, "DEDUPED", "NO_EDGE", "NO_EDGE"),
        rows("DEDUPED", "DEDUPED", "NO_EDGE", "NO_EDGE"),
    )
    capped = recovered(
        module,
        directory / "cap",
        Spec(later, btc=(DOWN, DOWN)),
        EnsemblePolicy(debate_max_per_day=1),
    )
    assert capped == (
        rows(LONG, "DEDUPED", "NO_EDGE", "NO_EDGE"),
        rows("DEBATE_CAP", "DEBATE_CAP", "NO_EDGE", "NO_EDGE"),
    )


LATE_NOW_NS: Final = (AS_OF_MS + 40 * MINUTE_MS) * NS_PER_MS
"""The late-gating control's clock: after its three cycles (18:00, 18:15 and 18:30), the same UTC
day."""
LATE_POLICY: Final = EnsemblePolicy(debate_max_per_day=1)
"""A cap of one discussion a day: two CANDIDATE verdicts of the day pass it."""


@dataclass(frozen=True)
class LateWalk:
    """What the late-gating walk measured on the real journal (``late_walk``)."""

    ids: tuple[str, ...]
    gated: tuple[str, ...]
    late: Any
    kept: bool
    day_after_late: int
    refusal_after_late: str | None
    runs: tuple[Any, ...]
    refusal_after_recover: str | None
    later: list[Row]
    day_after_recover: int


def day_candidates(journal: BrainJournal) -> int:
    """The CANDIDATE verdicts in ``journal``: every cycle of the walk is on one UTC day, so this
    is the day's count ``debate.max_per_day`` bounds."""
    return sum(
        1
        for entry in journal.replay()
        if isinstance(entry.record, CandidateRecord)
        and entry.record.verdict is GateVerdict.CANDIDATE
    )


def late_walk(module: ModuleType, directory: Path) -> LateWalk:
    """On the real journal, under a cap of one: the POOLs (``ForecastPool``) of an 18:00
    BTCUSDT UP cycle and an 18:15 ETHUSDT UP cycle; the 18:15 cycle is gated first (its ETHUSDT
    LONG fills the cap), then the 18:00 one is persisted late; then an 18:30 BTCUSDT UP cycle is
    pooled and one ``recover()`` walks all three."""
    clock = ManualClock(LATE_NOW_NS)
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        chain = open_chain(AS_OF_MS, journal)
        pools = ForecastPool(journal, clock, load_pack=chain.packs.get, minimum_ok=lambda: 1)

        def finished(spec: Spec) -> str:
            cycle_id = add_cycle(chain, spec)
            written = pools.persist(cycle_id)
            assert (written.reason, len(written.record_hashes)) == (None, 4)
            return cycle_id

        first = finished(Spec(AS_OF_MS, btc=(UP, UP)))
        second = finished(Spec(AS_OF_MS + 15 * MINUTE_MS, eth=(UP, UP)))
        book = module.CandidateBook(journal, clock, load_pack=chain.packs.get, policy=LATE_POLICY)
        gated = book.persist(second)
        assert (gated.reason, len(gated.record_hashes)) == (None, 4)
        before = tuple(entry.line() for entry in journal.replay())
        late = book.persist(first)
        kept = tuple(entry.line() for entry in journal.replay()) == before
        day_after_late, refusal_after_late = day_candidates(journal), book.last_refusal
        third = finished(Spec(AS_OF_MS + 30 * MINUTE_MS, btc=(UP, UP)))
        runs = book.recover()
        later = [
            recorded_row(entry.record)
            for entry in journal.replay()
            if isinstance(entry.record, CandidateRecord) and entry.record.cycle_id == third
        ]
        return LateWalk(
            ids=(first, second, third),
            gated=gated.record_hashes,
            late=late,
            kept=kept,
            day_after_late=day_after_late,
            refusal_after_late=refusal_after_late,
            runs=runs,
            refusal_after_recover=book.last_refusal,
            later=later,
            day_after_recover=day_candidates(journal),
        )


def check_a_late_earlier_cycle_is_refused_and_the_cap_holds(
    module: ModuleType, directory: Path
) -> None:
    """The 18:00 cycle persisted after the 18:15 one would be counted by neither: it is refused
    (CANDIDATE_LATE_GATING_REFUSED), appends nothing, and the day keeps its one CANDIDATE. The
    ``recover()`` that follows records the same refusal and goes on: the 18:15 replay gives the
    same hashes and the 18:30 BTCUSDT UP cycle is DEBATE_CAP."""
    walk = late_walk(module, directory)
    cap = LATE_POLICY.debate_max_per_day
    assert walk.day_after_late <= cap
    assert (walk.late.reason, walk.late.record_hashes, walk.kept) == (LATE_GATING, (), True)
    assert walk.refusal_after_late == LATE_GATING
    first, second, third = walk.ids
    assert [(run.cycle_id, run.reason, len(run.record_hashes)) for run in walk.runs] == [
        (first, LATE_GATING, 0),
        (second, None, 4),
        (third, None, 4),
    ]
    assert walk.runs[1].record_hashes == walk.gated
    assert walk.refusal_after_recover == LATE_GATING
    assert walk.later == rows("DEBATE_CAP", "DEBATE_CAP", "NO_EDGE", "NO_EDGE")
    assert walk.day_after_recover <= cap


def check_a_record_is_never_dated_before_the_finish(module: ModuleType, directory: Path) -> None:
    """A clock before the cycle's FINISH appends nothing (CANDIDATE_CLOCK_REFUSED)."""
    clock = ManualClock(OWNER_NOW_NS)
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        chain, cycle_id = pooled_journal(journal, clock, Spec(AS_OF_MS, btc=(UP, UP)))
        early = ManualClock(AS_OF_MS * NS_PER_MS + 3)
        book = module.CandidateBook(journal, early, load_pack=chain.packs.get, policy=POLICY)
        before = journal.replay()
        written = book.persist(cycle_id)
        assert (written.reason, written.record_hashes) == ("CANDIDATE_CLOCK_REFUSED", ())
        assert journal.replay() == before
        on_time = module.CandidateBook(journal, clock, load_pack=chain.packs.get, policy=POLICY)
        assert on_time.persist(cycle_id).reason is None


def check_pool_refusals_pass_through_by_name(module: ModuleType, directory: Path) -> None:
    """``pool.py``'s typed codes reach ``last_refusal`` unchanged; nothing is appended."""
    clock = ManualClock(OWNER_NOW_NS)
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        chain = open_chain(AS_OF_MS, journal)
        cycle_id = add_cycle(chain, Spec(AS_OF_MS, btc=(UP, UP)))
        before = journal.replay()
        lost = module.CandidateBook(journal, clock, load_pack=lambda _sha: None, policy=POLICY)
        written = lost.persist(cycle_id)
        assert (written.reason, written.record_hashes) == ("POOL_ORIGINAL_PACK_UNAVAILABLE", ())
        assert lost.last_refusal == "POOL_ORIGINAL_PACK_UNAVAILABLE"
        book = module.CandidateBook(journal, clock, load_pack=chain.packs.get, policy=POLICY)
        assert book.persist(cycle_id_of(AS_OF_MS + MINUTE_MS)).reason == (
            "POOL_CLOSED_CYCLE_REQUIRED"
        )
        assert [run.reason for run in book.recover()] == ["CANDIDATE_POOL_REQUIRED"]
        assert journal.replay() == before


def check_the_owner_needs_a_loader_and_a_policy(module: ModuleType, directory: Path) -> None:
    """A missing loader or a policy that is not an EnsemblePolicy."""
    clock = ManualClock(OWNER_NOW_NS)
    packs: dict[str, EvidencePack] = {}
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        ports: tuple[tuple[object, object], ...] = (
            (packs.get, None),
            (None, POLICY),
            (packs.get, POLICY.min_edge),
        )
        for load, policy in ports:
            with pytest.raises(module.CandidateRefusedError, match="CANDIDATE_OWNER_REQUIRED"):
                module.CandidateBook(journal, clock, load_pack=load, policy=policy)
        book = module.CandidateBook(journal, clock, load_pack=packs.get, policy=POLICY)
        assert book.last_refusal is None
        assert book.recover() == ()


PREFIX_ONLY_HISTORY: Final = "cycle.prefix"
"""The old prefix-only history (round-3 review): the counters cut at the cycle's START, so an
earlier cycle gated by ``recover()`` after that START never counts."""

OWNER_CONTROLS: Final[tuple[tuple[str, Callable[[ModuleType, Path], None], str, str], ...]] = (
    (
        "runtime-one-candidate-per-episode",
        check_the_runtime_finds_one_candidate_per_admitted_episode,
        EPISODE_GUARD,
        "        if isinstance(verdict, Candidate):\n",
    ),
    (
        "owner-replay-binding",
        check_the_owner_replays_without_a_second_line,
        "            or canonical_bytes(record.body()) != canonical_bytes(expected.body())\n",
        "",
    ),
    (
        "recovery-counts-the-earlier-cycle",
        check_a_recovery_counts_the_earlier_cycle_it_gates_first,
        "_history_cut(journal, cycle.start.cycle_id)",
        PREFIX_ONLY_HISTORY,
    ),
    (
        "late-gating-refused",
        check_a_late_earlier_cycle_is_refused_and_the_cap_holds,
        LATE_GUARD,
        "",
    ),
    (
        "recover-keeps-the-refusal",
        check_a_late_earlier_cycle_is_refused_and_the_cap_holds,
        RECOVER_REFUSAL,
        "",
    ),
    (
        "owner-clock-after-the-finish",
        check_a_record_is_never_dated_before_the_finish,
        "not plan.finish_utc_ns <= now <= MAX_INT64",
        "not 0 <= now <= MAX_INT64",
    ),
    (
        "pool-refusals-pass-through",
        check_pool_refusals_pass_through_by_name,
        "        except (PoolRefusedError, CandidateRefusedError) as error:\n",
        "        except CandidateRefusedError as error:\n",
    ),
    (
        "owner-ports",
        check_the_owner_needs_a_loader_and_a_policy,
        "type(ports[1]) is not EnsemblePolicy",
        "ports[1] is None",
    ),
)
"""The owner controls: each runs on its own fresh journal directory."""


# --- the mutants ----------------------------------------------------------------------------------


def mutant(old: str, new: str) -> ModuleType:
    """``candidates.py`` with exactly one occurrence of ``old`` replaced, as a module."""
    assert SOURCE.count(old) == 1, old
    return loaded(
        "candidates_mutant", compile(SOURCE.replace(old, new), "candidates_mutant.py", "exec")
    )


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
    except (Exception, pytest.fail.Exception):  # noqa: BLE001 - assertion failures kill mutants
        return True
    return False


def in_directory(
    check: Callable[[ModuleType, Path], None], directory: Path
) -> Callable[[ModuleType], None]:
    """The owner control ``check`` on its own fresh journal ``directory``."""

    def bound(module: ModuleType) -> None:
        check(module, directory)

    return bound


@pytest.mark.parametrize(
    ("check", "old", "new"),
    [control[1:] for control in KERNEL_CONTROLS],
    ids=[control[0] for control in KERNEL_CONTROLS],
)
def test_a_kernel_control_holds_and_its_mutant_turns_it_red(
    check: Callable[[ModuleType], None], old: str, new: str
) -> None:
    check(candidates)
    assert red(check, mutant(old, new))


@pytest.mark.parametrize(
    ("check", "old", "new"),
    [control[1:] for control in OWNER_CONTROLS],
    ids=[control[0] for control in OWNER_CONTROLS],
)
def test_an_owner_control_holds_and_its_mutant_turns_it_red(
    check: Callable[[ModuleType, Path], None], old: str, new: str, tmp_path: Path
) -> None:
    check(candidates, tmp_path / "original")
    assert red(in_directory(check, tmp_path / "mutant"), mutant(old, new))


def test_the_unchanged_source_as_a_mutant_module_stays_green(tmp_path: Path) -> None:
    """The in-memory module is a faithful copy: an identity mutant passes every control."""
    line = "_DIRECTIONAL: Final = frozenset({PlanSide.LONG, PlanSide.SHORT})"
    same = mutant(line, line)
    for _, check, _, _ in KERNEL_CONTROLS:
        assert not red(check, same)
    for index, (_, owner_check, _, _) in enumerate(OWNER_CONTROLS):
        assert not red(in_directory(owner_check, tmp_path / f"same-{index}"), same)


def test_without_the_late_gating_guard_the_day_passes_its_cap(tmp_path: Path) -> None:
    """The named mutant ``late-gating-refused`` measured: the late 18:00 persist appends its four
    records, and the day then holds two CANDIDATE verdicts under a cap of one."""
    walk = late_walk(mutant(LATE_GUARD, ""), tmp_path / "mutant")
    assert (walk.late.reason, len(walk.late.record_hashes), walk.kept) == (None, 4, False)
    assert walk.day_after_late == 2
    assert walk.day_after_late > LATE_POLICY.debate_max_per_day


# --- the closed SkipReason domain ----------------------------------------------------------------

ENSEMBLE_SOURCE: Final = Path(brain_ensemble.__file__).read_text(encoding="utf-8")
SKIP_REASONS: Final = (
    "DATA_QUALITY",
    "SESSION_CLOSED",
    "NO_QUORUM",
    "NO_EDGE",
    "DEDUPED",
    "DEBATE_CAP",
    "EPISODE_TAKEN",
)
"""The closed value domain of the durable CANDIDATE/version1 ``skip_reason``, in order, each
member named as its value. A reader from before EPISODE_TAKEN refuses its line (BAD_RECORD):
a change here needs a reader-revision bump first (the BLOCKING hunk in
docs/evidence/phase-9/candidate-skip-reason-reader-hunk.md)."""
APPENDED_REASON: Final = (
    '    EPISODE_TAKEN = "EPISODE_TAKEN"\n',
    '    EPISODE_TAKEN = "EPISODE_TAKEN"\n    STALE_POOL = "STALE_POOL"\n',
)
"""The pin's named mutant ``skip-reason-appended``: one member appended to ``SkipReason``."""


def skip_reasons_of(source: str) -> ModuleType:
    """``SkipReason`` compiled from its own class definition in ``source`` (the text of
    ``brain_ensemble.py``), as a module."""
    tree = ast.parse(source)
    (node,) = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SkipReason"]
    segment = ast.get_source_segment(source, node)
    assert segment is not None
    text = f"from enum import StrEnum\n\n\n{segment}\n"
    return loaded("skip_reason_mutant", compile(text, "skip_reason_mutant.py", "exec"))


def check_the_skip_reasons_are_pinned(module: ModuleType) -> None:
    """``module.SkipReason`` holds exactly SKIP_REASONS, in order, each named as its value."""
    members = [(member.name, member.value) for member in module.SkipReason]
    assert members == [(value, value) for value in SKIP_REASONS]


def test_the_skip_reason_domain_is_pinned_and_an_appended_member_turns_it_red() -> None:
    """The real enumeration and its compiled definition hold the pin; the named mutant
    ``skip-reason-appended`` (one more member) turns it RED."""
    check_the_skip_reasons_are_pinned(brain_ensemble)
    check_the_skip_reasons_are_pinned(skip_reasons_of(ENSEMBLE_SOURCE))
    old, new = APPENDED_REASON
    assert ENSEMBLE_SOURCE.count(old) == 1
    assert red(
        check_the_skip_reasons_are_pinned, skip_reasons_of(ENSEMBLE_SOURCE.replace(old, new))
    )


# --- the source -----------------------------------------------------------------------------------

POOL_KERNEL: Final = frozenset({"_cycle", "_results", "_matches"})
POOL_PRIVATE: Final = frozenset(
    {"_cycle", "_results", "_matches", "_predictions", "_snapshots", "_forecasts", "_parsed"}
)


def reuses_the_pool(source: str) -> bool:
    """True when ``source`` imports pool.py's own kernel, defines none of pool.py's private
    functions and imports no configuration."""
    tree = ast.parse(source)
    imported: set[str] = set()
    modules: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            modules.add(node.module)
            if node.module == "trader.agent.brain.pool":
                imported |= {alias.name for alias in node.names}
    defined = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    configured = any(
        name.startswith(("trader.config", "trader.agent.brain.settings")) for name in modules
    )
    return imported >= POOL_KERNEL and not defined & POOL_PRIVATE and not configured


def test_the_kernel_reuses_pool_py_and_copies_none_of_it() -> None:
    assert reuses_the_pool(SOURCE)
    copied = SOURCE + "\n\ndef _results(cycle: object) -> tuple[()]:\n    return ()\n"
    assert not reuses_the_pool(copied)
    configured = SOURCE.replace(
        "from trader_domain.brain_targets import DAY_MS",
        "from trader_domain.brain_targets import DAY_MS\nfrom trader.config import keys",
    )
    assert not reuses_the_pool(configured)
