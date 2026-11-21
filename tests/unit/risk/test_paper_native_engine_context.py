"""Context routing evidence never grants a new native financial book owner."""

import asyncio
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import TypedDict

import pytest
from pydantic import TypeAdapter

from tests.unit.risk.engine_support import EngineCase, entry_case, on_book
from tests.unit.risk.test_engine_evaluate import RELEASE, _clock_config
from tests.unit.risk.test_stage_a import _bars
from trader.risk.durable_state import (
    FinancialBook,
    NativeFinancialState,
    decode_state,
    encode_root,
    restore_root,
)
from trader.risk.engine import PreviewPacket, RiskEngine, _View
from trader.risk.inputs import NativeStageA, NativeStageAUnavailable
from trader.risk.memory_store import AdmissionStamp, InvalidCommit, MemoryRiskRepository
from trader.risk.stage_a import DecisionBars
from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_evaluate import derive_inputs, evaluate
from trader_domain.risk_inputs import SeriesCompleteness
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import canonical_json
from trader_domain.risk_replay import DecisionContextV3, decode_decision_context
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import BarClock, CoinSeries, clusters
from trader_domain.risk_verify import verify_approval


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_context_decoder_does_not_extend_live_native_publication(book: RiskBook) -> None:
    """Coherent typed virtual books still fail each original LIVE owner boundary."""
    case = on_book(entry_case(), RiskBook.LIVE)
    state = RiskState.start(
        book=RiskBook.LIVE,
        scope=case[3].scope,
        equity=case[3].ledger.equity,
        durable=True,
        now_ns=case[1].now_utc_ns,
    )
    repository = MemoryRiskRepository(
        states=(state,), ledgers=(empty_ledger(RiskBook.LIVE),), clock_config=_clock_config()
    )
    initial = repository._root  # Inspect the actual configured owner root.
    live_bytes = encode_root(initial)
    assert decode_state(live_bytes).books[0].book is RiskBook.LIVE
    assert encode_root(restore_root(initial, live_bytes)) == live_bytes
    original_book = initial.books[RiskBook.LIVE]
    other_state = RiskState.start(
        book=book,
        scope=state.scope,
        equity=state.ledger.equity,
        durable=True,
        now_ns=case[1].now_utc_ns,
    )
    other_book = replace(original_book, states=(other_state,), ledger=empty_ledger(book))
    other_root = replace(initial, books=MappingProxyType({book: other_book}))
    with pytest.raises(InvalidCommit, match="publication is LIVE only"):
        encode_root(other_root)
    candidate = NativeFinancialState(
        1,
        initial.head,
        (FinancialBook(book, 0, (other_state,), empty_ledger(book), ()),),
        (),
        (),
        (),
    )
    encoded = canonical_bytes(loads_strict(TypeAdapter(NativeFinancialState).dump_json(candidate)))
    with pytest.raises(InvalidCommit, match="exactly its LIVE book"):
        decode_state(encoded)
    with pytest.raises(InvalidCommit, match="another native book owner"):
        restore_root(other_root, live_bytes)
    assert repository._root is initial  # Refusal cannot publish a replacement.
    assert encode_root(initial) == live_bytes


@pytest.fixture
def native_case(tmp_path: Path) -> EngineCase:
    """Read a committed native cut once; keep the calculation owner unpublished."""
    from tests.unit.paper import DEADLINE  # noqa: PLC0415 - Linux-only Store fixture
    from tests.unit.paper.test_financial_root import (  # noqa: PLC0415 - Linux-only Store fixture
        financial_rig,
    )
    from tests.unit.risk.test_paper_native_inputs import (  # noqa: PLC0415 - shared case at use
        paper_native_case,
    )
    from trader.risk.paper_financial import (  # noqa: PLC0415 - native reader at fixture use
        PaperNativeAccountReader,
    )

    async def capture() -> EngineCase:
        with financial_rig(tmp_path / "native-calculation") as current:
            await current.r.venue.balances(deadline_ns=DEADLINE)
            current.r.inputs.publish()
            await current.r.venue.refresh()
            source = PaperNativeAccountReader(current.account()).capture().source
            return paper_native_case(source)

    return asyncio.run(capture())


def _actual_stage(case: EngineCase) -> tuple[EngineCase, NativeStageA]:
    """Use actual unchanged statistics with closed fixture bars at the cut time."""
    assert len(case[1].instruments) == 1
    spec = case[1].instruments[0]
    market = case[1].market(spec.key)
    assert market is not None
    assert market.last_price is not None
    assert spec.underlying_type is not None
    clock = BarClock(exchange_now_ms=case[1].now_utc_ns // 1_000_000, uncertainty_ms=0)
    hourly = _bars(spec.symbol, Timeframe.H1, 2160, market.last_price, clock.exchange_now_ms)
    daily = _bars(spec.symbol, Timeframe.D1, 400, market.last_price, clock.exchange_now_ms)
    completeness = SeriesCompleteness(
        symbol=spec.symbol,
        timeframe=Timeframe.H1,
        bar_count=len(hourly),
        first_open_ms=hourly[0].open_time_ms,
        last_open_ms=hourly[-1].open_time_ms,
        gap_count=0,
        incomplete=False,
        as_of_utc_ns=case[1].now_utc_ns,
    )
    series = (
        CoinSeries(
            coin=spec.base_asset,
            key=spec.key,
            family=spec.family,
            underlying=spec.underlying_type,
            bars_1h=hourly,
            bars_1d=daily,
            completeness_1h=completeness,
        ),
    )
    bars = {spec.key: hourly[-40:]}
    references = {spec.key: spec.key}
    actual = derive_inputs(
        series,
        decision_bars=bars,
        timeframe=Timeframe.H1,
        clock=clock,
        method=case[5].method,
        instrument_references=references,
    )
    terms = replace(
        case[5].book_terms,
        stress_moves=actual.stress_moves,
        clusters=clusters(actual.cvar_model.matrix, threshold=case[5].method.cluster_rho),
    )
    updated: EngineCase = (*case[:4], actual, replace(case[5], book_terms=terms))
    stage = NativeStageA(
        series=series,
        decision_bars=(DecisionBars(key=spec.key, bars=bars[spec.key]),),
        instrument_references=tuple(references.items()),
        mappings=case[1].coin_mappings,
        bar_clock=clock,
        timeframe=Timeframe.H1,
        method=case[5].method,
        derived=actual,
        now_utc_ns=case[1].now_utc_ns,
    )
    return updated, stage


class _Anchors(TypedDict):
    expected_context_hash: str
    expected_release_sha256: str
    expected_record_bytes: bytes


class _NoRecapture:
    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        del intent, expected
        raise AssertionError("context capture must retain its original same-cut inputs")


def test_native_engine_record_and_stage_a_bind_same_cut_without_publication(
    native_case: EngineCase,
) -> None:
    case, stage = _actual_stage(native_case)
    intent, inputs, limits, state, derived, policy = case
    repository = MemoryRiskRepository(
        states=(state,), ledgers=(empty_ledger(RiskBook.PAPER),), clock_config=_clock_config()
    )
    before = repository._root
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    view = _View(snapshot, inputs, limits, state, policy, snapshot.ledger)
    engine = RiskEngine(repository, _NoRecapture(), release_sha256=RELEASE)
    answer = evaluate(*case)
    assert answer.approval is not None
    assert verify_approval(*case, answer)
    record, binding, _context = engine._record_of(
        intent, view, derived, policy, answer, snapshot.stamp
    )
    assert binding is not None
    context = decode_decision_context(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    assert type(context) is DecisionContextV3
    assert context.payload.decision.inputs.native_paper == inputs.native_paper
    assert context.payload.decision.inputs.accounts == inputs.accounts
    assert binding.record_hash == record.record_hash
    assert record.decision_context_sha256 == binding.context_hash
    assert binding.release_sha256 == RELEASE
    anchors: _Anchors = {
        "expected_context_hash": binding.context_hash,
        "expected_release_sha256": RELEASE,
        "expected_record_bytes": record.to_json().encode("ascii"),
    }
    replayed = context.replay(**anchors)
    assert canonical_json(replayed.answer) == canonical_json(answer)
    capture = stage.capture_context(binding.context_bytes, **anchors)
    assert capture.context_bytes == binding.context_bytes
    assert capture.record_bytes == anchors["expected_record_bytes"]
    with pytest.raises(NativeStageAUnavailable, match="native mapping/time"):
        replace(stage, now_utc_ns=inputs.now_utc_ns + 1).capture_context(
            binding.context_bytes, **anchors
        )
    assert repository._root is before
    assert repository.load_context(record.record_hash) is None
