"""Short capture on the actual publication lock, with genuine committed units.

The observed context manager always delegates to the SAME existing threading.Lock.
Events control ordering, not production latency; all workers have bounded cleanup.
No fabricated private root, cash approval or source/ENTRY authority is introduced.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event, Lock, get_ident
from types import TracebackType
from typing import Any, Self

import pytest

from tests.unit.risk.test_memory_store import (
    _case,
    _clock_config,
    _close,
    _close_case,
    _repo,
    _snapshot,
    _unit,
)
from trader.risk import memory_store
from trader.risk.memory_store import (
    BookSnapshot,
    Committed,
    MemoryRiskRepository,
    PreparedDecision,
    Stale,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import RiskState

WAIT = 10


class ObservedPublication:
    """Observe acquire attempts; never simulate success or create another lock."""

    def __init__(self, actual: Lock, *, before_acquire: Event | None = None) -> None:
        self.actual = actual
        self.main = get_ident()
        self.attempted = Event()
        self.entered = Event()
        self.before_acquire = before_acquire

    def __enter__(self) -> Self:
        if get_ident() != self.main:
            self.attempted.set()
            if self.before_acquire is not None:
                assert self.before_acquire.wait(WAIT), "worker acquire gate was not released"
        self.actual.acquire()
        self.entered.set()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del exc_type, exc, traceback
        self.actual.release()

    def acquire(self, blocking: bool = True) -> bool:
        return self.actual.acquire(blocking)

    def release(self) -> None:
        self.actual.release()

    def locked(self) -> bool:
        return self.actual.locked()


def _operation(
    repo: MemoryRiskRepository, unit: PreparedDecision, operation: str
) -> Callable[[], object]:
    if operation == "read":
        return lambda: repo.read(unit.request.intent.book)
    if operation == "lookup":
        return lambda: repo.lookup(unit.request)
    if operation == "load_context":
        return lambda: repo.load_context(unit.records[-1].record_hash)
    assert operation == "commit"
    return lambda: repo.commit(unit)


def _committed() -> tuple[MemoryRiskRepository, PreparedDecision, Committed]:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert not result.duplicate
    assert result.receipt.cash is not None
    return repo, unit, result


@pytest.mark.parametrize("operation", ["read", "lookup", "load_context", "commit"])
def test_all_four_initial_observations_wait_on_same_real_publication_lock(
    operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, unit, committed = _committed()
    actual = repo._publication
    observed = ObservedPublication(actual)
    monkeypatch.setattr(repo, "_publication", observed)
    call = _operation(repo, unit, operation)
    actual.acquire()
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(call)
        try:
            assert observed.attempted.wait(WAIT), "initial observation did not acquire actual lock"
            assert observed.actual is actual
            assert actual.locked()
            assert not observed.entered.is_set()
            assert not future.done()
        finally:
            actual.release()
        result = future.result(timeout=WAIT)
    assert observed.entered.is_set()
    if operation == "read":
        assert isinstance(result, BookSnapshot)
        assert result.stamp == committed.receipt.after
    elif operation == "lookup":
        assert result == committed.receipt
    elif operation == "load_context":
        assert result is not None
        assert result == repo.load_context(unit.records[-1].record_hash)
    else:
        assert isinstance(result, Committed)
        assert result.duplicate
        assert result.receipt == committed.receipt


def test_capture_after_genuine_competing_publication_uses_that_actual_new_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    before = _snapshot(repo)
    actual = repo._publication
    gate = Event()
    observed = ObservedPublication(actual, before_acquire=gate)
    monkeypatch.setattr(repo, "_publication", observed)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(repo.read, case[0].book)
        try:
            assert observed.attempted.wait(WAIT)
            assert not observed.entered.is_set()
            # The reader has not acquired the REAL lock yet. The genuine main-thread
            # commit is allowed through the wrapper and publishes the normal whole unit.
            result = repo.commit(unit)
            assert isinstance(result, Committed)
        finally:
            gate.set()
        captured = future.result(timeout=WAIT)
    assert captured is not None
    assert captured.stamp == result.receipt.after
    assert captured.stamp.revision == before.stamp.revision + 1
    assert captured.ledger == result.receipt.ledger_after
    assert len(captured.cash_holds) == 1


def test_copy_finishing_after_later_commit_still_describes_its_captured_historical_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _case()
    repo = _repo(case)
    unit = _unit(repo, case)
    before = _snapshot(repo)
    actual = repo._publication
    main = get_ident()
    copying, release = Event(), Event()
    original = memory_store._state

    def state_copy(value: RiskState) -> RiskState:
        if get_ident() != main:
            assert actual.acquire(blocking=False), "state copy ran under the publication lock"
            actual.release()
            copying.set()
            assert release.wait(WAIT)
        return original(value)

    monkeypatch.setattr(memory_store, "_state", state_copy)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(repo.read, case[0].book)
        try:
            assert copying.wait(WAIT)
            committed = repo.commit(unit)
            assert isinstance(committed, Committed)
        finally:
            release.set()
        historical = future.result(timeout=WAIT)
    assert historical == before
    assert historical is not None
    assert historical.ledger.items == ()
    assert historical.cash_holds == ()
    assert _snapshot(repo).stamp == committed.receipt.after


@pytest.mark.parametrize(
    ("operation", "hook"),
    [
        ("read", "_state"),
        ("read", "_ledger"),
        ("read", "_cash_views"),
        ("lookup", "_receipt"),
        ("lookup", "_find"),
        ("load_context", "AnchoredDecision"),
        ("commit", "_prepare"),
    ],
)
def test_heavy_real_operations_run_after_capture_release_and_allow_nested_reads(
    operation: str, hook: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if operation == "commit":
        case = _case()
        repo = _repo(case)
        unit = _unit(repo, case)
    else:
        repo, unit, _ = _committed()
    actual = repo._publication
    owner: Any = MemoryRiskRepository if hook in {"_find", "_prepare"} else memory_store
    original = getattr(owner, hook)
    calls = 0
    nested = False

    def delegated(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls, nested
        calls += 1
        assert actual.acquire(blocking=False), f"{hook} ran under publication lock"
        actual.release()
        if not nested:
            nested = True
            try:
                # These are genuine public operations; the recursion guard protects only
                # the observational wrapper, never substitutes their actual implementation.
                assert repo.read(unit.request.intent.book) is not None
                repo.lookup(unit.request)
            finally:
                nested = False
        return original(*args, **kwargs)

    monkeypatch.setattr(
        owner, hook, staticmethod(delegated) if owner is MemoryRiskRepository else delegated
    )
    result = _operation(repo, unit, operation)()
    assert calls > 0
    assert result is not None
    if operation == "commit":
        assert isinstance(result, Committed)
        assert not result.duplicate


@pytest.mark.parametrize("race", ["distinct-entry", "same-entry", "cross-book-reduction"])
def test_actual_cas_after_unlocked_prepare_retains_stale_and_exact_duplicate_rules(
    race: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    if race == "cross-book-reduction":
        paper, other = _close_case(), _close_case(RiskBook.BACKTEST)
        repo = MemoryRiskRepository(
            states=(paper[3], other[3]),
            ledgers=(empty_ledger(paper[0].book), empty_ledger(other[0].book)),
            clock_config=_clock_config(),
        )
        first, competing = _close(repo, paper), _close(repo, other)
    else:
        case = _case()
        repo = _repo(case)
        first = _unit(repo, case)
        competing = first if race == "same-entry" else _unit(repo, _case(2))
    main = get_ident()
    ready, release = Event(), Event()
    actual = repo._publication
    original = MemoryRiskRepository._prepare

    def preparing(*args: Any, **kwargs: Any) -> Any:
        assert actual.acquire(blocking=False), "heavy prepare ran under capture lock"
        actual.release()
        result = original(*args, **kwargs)
        if get_ident() != main:
            ready.set()
            assert release.wait(WAIT)
        return result

    monkeypatch.setattr(MemoryRiskRepository, "_prepare", staticmethod(preparing))
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(repo.commit, first)
        try:
            assert ready.wait(WAIT)
            winner = repo.commit(competing)
            assert isinstance(winner, Committed)
            assert not winner.duplicate
            winner_root = repo._capture_root()
            winner_books = {book: repo.read(book) for book in winner_root.books}
        finally:
            release.set()
        result = future.result(timeout=WAIT)
    assert repo._capture_root() is winner_root
    assert {book: repo.read(book) for book in winner_root.books} == winner_books
    if race == "same-entry":
        assert isinstance(result, Committed)
        assert result.duplicate
        assert result.receipt == winner.receipt
    else:
        assert isinstance(result, Stale)
        assert repo.lookup(first.request) is None
        if race == "cross-book-reduction":
            assert result.current.revision == first.expected.revision
        else:
            assert result.current.revision == first.expected.revision + 1
    assert repo.lookup(competing.request) == winner.receipt
    assert repo.load_context(first.records[-1].record_hash) is None or race == "same-entry"


def test_captured_results_remain_detached_and_duplicate_never_prepares_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, unit, original = _committed()
    captured = _snapshot(repo)
    margin = captured.ledger.items[0].spec.original.margin
    captured.ledger.items[0].spec.original.__dict__["margin"] = Decimal(999)
    assert _snapshot(repo).ledger.items[0].spec.original.margin == margin

    def forbidden(*args: object, **kwargs: object) -> Any:
        del args, kwargs
        raise AssertionError("an exact duplicate must not prepare a new admission")

    monkeypatch.setattr(MemoryRiskRepository, "_prepare", staticmethod(forbidden))
    duplicate = repo.commit(unit)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == original.receipt


def test_minimal_genuine_reduction_needs_no_entry_lease_or_cash_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _close_case()
    repo = _repo(case)
    unit = _close(repo, case)

    def forbidden(*args: object, **kwargs: object) -> Any:
        del args, kwargs
        raise AssertionError("minimal safety path must not acquire an entry lease/cash context")

    monkeypatch.setattr(repo, "admission", forbidden)
    monkeypatch.setattr(memory_store, "opening_cash_requirement_from_context", forbidden)
    result = repo.commit(unit)
    assert isinstance(result, Committed)
    assert result.receipt.cash is None
    assert result.receipt.context is None
    assert result.receipt.ledger_after.items == ()
    assert not result.duplicate
