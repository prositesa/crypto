"""R12's explicit offline entry guard changes previews only and preserves minimal reductions."""

import asyncio
from dataclasses import replace
from typing import Any

import pytest

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.fakes import StaticLeverage, venue_sources_of
from tests.unit.risk.test_collector import _collector, _repository
from tests.unit.risk.test_engine_app import Source
from tests.unit.risk.test_guard_selection import STEPS, _account
from tests.unit.risk.test_memory_store import _close_case
from trader.risk.engine import RiskEngine
from trader.risk.inputs import (
    OFFLINE_GUARD_NOTE,
    GuardSelection,
    GuardSources,
    offline_guard_selection,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venues import VenueId

APPROVED = {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}


def _selection(case: Any, *, age_ns: int = 0, book: RiskBook = RiskBook.PAPER) -> GuardSelection:
    policy = case[5]
    assert policy.ceiling is not None
    assert policy.guard_leverage is not None
    bound = policy.guard_leverage
    return offline_guard_selection(
        _account(book, as_of_ns=case[1].now_utc_ns - age_ns),
        ceilings=policy.ceiling,
        steps=STEPS,
        leverage=StaticLeverage({bound.key: bound}),
    )


def _assert_preview(answer: GateAnswer) -> None:
    assert answer.verdict.dry_run
    assert answer.verdict.reservation_id is None
    assert answer.approval is None
    assert answer.protection_approval is None


@pytest.mark.parametrize("age_ns", [0, 3_000_000_000])
def test_offline_preview_composes_its_guard_before_limits_without_effects(age_ns: int) -> None:
    case = entry_case()
    repository = _repository(case)
    collector = _collector(repository, case, guards=GuardSources())
    engine = RiskEngine(repository, collector)
    before = repository._capture_root()
    ordinary = asyncio.run(engine.dry_run(case[0]))
    assert ordinary.verdict.decision is VerdictDecision.REJECTED
    assert ordinary.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    selection = _selection(case, age_ns=age_ns)
    assert selection.note == OFFLINE_GUARD_NOTE
    answer = asyncio.run(engine.dry_run(case[0], offline_guard=selection))
    _assert_preview(answer)
    assert answer.verdict.decision in APPROVED, answer.verdict.reason_codes
    assert RiskCode.CALC_FAILURE not in answer.verdict.reason_codes
    assert repository._capture_root() is before
    assert engine.audit_failures == 0
    # A later normal call still reads the unavailable configured guard.
    again = asyncio.run(engine.dry_run(case[0]))
    assert again == ordinary


@pytest.mark.parametrize("age_ns", [3_000_000_001, -1])
def test_offline_preview_refuses_stale_or_future_guard_at_the_original_pin(age_ns: int) -> None:
    case = entry_case()
    repository = _repository(case)
    engine = RiskEngine(repository, _collector(repository, case))
    before = repository._capture_root()
    answer = asyncio.run(engine.dry_run(case[0], offline_guard=_selection(case, age_ns=age_ns)))
    _assert_preview(answer)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert repository._capture_root() is before


@pytest.mark.parametrize("problem", ["another-book", "missing-facts", "wrong-label", "object"])
def test_offline_preview_refuses_malformed_or_mismatched_entry_selection(problem: str) -> None:
    case = entry_case()
    selection: Any = _selection(case)
    if problem == "another-book":
        selection = _selection(case, book=RiskBook.SIMULATION)
    elif problem == "missing-facts":
        selection = replace(selection, guard=None, origin=None)
    elif problem == "wrong-label":
        selection = replace(selection, note="an ordinary virtual guard")
    else:
        selection = object()
    repository = _repository(case)
    before = repository._capture_root()
    answer = asyncio.run(
        RiskEngine(repository, _collector(repository, case, guards=GuardSources())).dry_run(
            case[0], offline_guard=selection
        )
    )
    _assert_preview(answer)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes
    assert repository._capture_root() is before


def test_a_live_entry_cannot_use_an_offline_selection() -> None:
    case = entry_case()
    selection = _selection(case)
    case = (
        case[0].model_copy(update={"book": RiskBook.LIVE}),
        case[1].model_copy(update={"book": RiskBook.LIVE}),
        case[2],
        case[3].model_copy(update={"book": RiskBook.LIVE}),
        case[4],
        case[5],
    )
    repository = _repository(case)
    before = repository._capture_root()
    answer = asyncio.run(
        RiskEngine(repository, _collector(repository, case, guards=GuardSources())).dry_run(
            case[0], offline_guard=selection
        )
    )
    _assert_preview(answer)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert repository._capture_root() is before


def test_a_declared_packet_provider_cannot_apply_an_offline_entry_override() -> None:
    case = entry_case()
    repository = _repository(case)
    answer = asyncio.run(
        RiskEngine(repository, Source(case)).dry_run(case[0], offline_guard=_selection(case))
    )
    _assert_preview(answer)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes


class _Poison:
    def __getattribute__(self, name: str) -> Any:
        raise AssertionError(f"a reduction inspected its entry-only offline guard: {name}")


def test_actual_minimal_reduction_never_reads_even_a_poison_offline_guard() -> None:
    case = _close_case(RiskBook.PAPER)
    repository = _repository(case)
    engine = RiskEngine(repository, _collector(repository, case, guards=GuardSources()))
    before = repository._capture_root()
    ordinary = asyncio.run(engine.dry_run(case[0]))
    answer = asyncio.run(engine.dry_run(case[0], offline_guard=_Poison()))  # type: ignore[arg-type]
    assert answer == ordinary
    _assert_preview(answer)
    assert answer.verdict.decision in APPROVED
    assert repository._capture_root() is before


@pytest.mark.parametrize("method", ["evaluate", "recheck", "feasibility"])
def test_offline_entry_override_is_not_an_argument_of_any_other_engine_operation(
    method: str,
) -> None:
    case = entry_case()
    repository = _repository(case)
    engine = RiskEngine(repository, _collector(repository, case))
    ordinary = asyncio.run(engine.dry_run(case[0]))
    before = repository._capture_root()
    arguments = (case[0], ordinary) if method == "recheck" else (case[0],)
    with pytest.raises(TypeError, match="offline_guard"):
        getattr(engine, method)(*arguments, offline_guard=_selection(case))
    assert repository._capture_root() is before


@pytest.mark.parametrize("failure", ["wrong-type", "exception", "clock-publication"])
def test_offline_leverage_failure_or_competing_publication_cannot_write_a_book(
    failure: str,
) -> None:
    case = entry_case()
    repository = _repository(case)
    selection = _selection(case)
    bound = case[5].guard_leverage
    assert bound is not None

    class Bound:
        def leverage_bound(self, _key: Any) -> Any:
            if failure == "wrong-type":
                return object()
            if failure == "exception":
                raise ValueError("malformed offline leverage")
            repository.clock_source().invalidate()
            return bound

    selection = replace(selection, leverage=Bound())
    before = repository.read(case[0].book)
    root = repository._capture_root()
    answer = asyncio.run(
        RiskEngine(repository, _collector(repository, case)).dry_run(
            case[0], offline_guard=selection
        )
    )
    _assert_preview(answer)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert repository.read(case[0].book) == before
    if failure != "clock-publication":
        assert repository._capture_root() is root
    else:
        assert repository._capture_root() is not root
        assert repository.clock_source().capture().snapshot.invalidated


def test_offline_selection_never_removes_an_unrelated_stale_intent_refusal() -> None:
    case = entry_case()
    intent = case[0].model_copy(
        update={"created_utc_ns": case[1].now_utc_ns - case[5].intent_ttl_ns - 1}
    )
    repository = _repository(case)
    before = repository._capture_root()
    answer = asyncio.run(
        RiskEngine(repository, _collector(repository, case)).dry_run(
            intent, offline_guard=_selection(case)
        )
    )
    _assert_preview(answer)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.STALE_INTENT in answer.verdict.reason_codes
    assert repository._capture_root() is before


def test_offline_guard_citing_another_ceiling_hash_is_refused_without_effects() -> None:
    case = entry_case()
    selection = _selection(case)
    assert selection.guard is not None
    object.__setattr__(selection.guard, "ceiling_set_sha256", "f" * 64)
    repository = _repository(case)
    before = repository._capture_root()
    answer = asyncio.run(
        RiskEngine(repository, _collector(repository, case)).dry_run(
            case[0], offline_guard=selection
        )
    )
    _assert_preview(answer)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in answer.verdict.reason_codes
    assert repository._capture_root() is before


def test_offline_selection_is_detached_before_the_first_awaited_market_read() -> None:
    case = entry_case()
    selection = _selection(case)
    assert selection.guard is not None
    assert selection.ceiling is not None
    assert selection.origin is not None
    repository = _repository(case)
    venue = venue_sources_of(case[1], VenueId.BINANCE, case[5].funding)
    before = repository._capture_root()
    ordinary = asyncio.run(
        RiskEngine(repository, _collector(repository, case)).dry_run(
            case[0], offline_guard=_selection(case)
        )
    )

    async def scenario() -> GateAnswer:
        arrived, release = asyncio.Event(), asyncio.Event()

        class PausedDepth:
            async def depth(self, key: Any) -> Any:
                arrived.set()
                await release.wait()
                return await venue.depth.depth(key)

        collector = _collector(
            repository, case, venues={VenueId.BINANCE: replace(venue, depth=PausedDepth())}
        )
        task = asyncio.create_task(
            RiskEngine(repository, collector).dry_run(case[0], offline_guard=selection)
        )
        await arrived.wait()
        # Mutation targets every caller-owned half after the collector's copy boundary.
        object.__setattr__(selection.guard, "halt", True)
        object.__setattr__(selection.ceiling, "sha256", "f" * 64)
        selection.origin.__dict__["virtual_account_hash"] = "e" * 64
        release.set()
        return await task

    answer = asyncio.run(scenario())
    _assert_preview(answer)
    assert ordinary.verdict.decision in APPROVED
    assert answer == ordinary
    assert repository._capture_root() is before
