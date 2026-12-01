"""The internal clock shares the actual financial publication root and lock.

Manual coroutine stepping executes genuine async source awaits without creating
an event loop. These are component/CAS proofs, not runtime-writer closure,
source authentication, current ENTRY permission or durable restoration.
"""

import copy
from asyncio import CancelledError
from collections.abc import Callable, Coroutine, Generator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from fractions import Fraction
from threading import Event, Lock, get_ident
from typing import TYPE_CHECKING, Any, cast

import pytest

from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.test_memory_publication_capture import ObservedPublication
from tests.unit.risk.test_memory_store import _case, _close, _close_case, _unit
from trader.risk import clock_source as clock_values
from trader.risk import memory_store
from trader.risk.clock_source import (
    ClockInstallStale,
    ClockProbeInstalled,
    ClockSourceView,
    OwnedClockConfig,
)
from trader.risk.memory_store import Committed, InvalidCommit, MemoryRiskRepository, Stale
from trader_domain.clock import (
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    OffsetReason,
    OffsetSample,
    SampleRejectedError,
    TimeSourceError,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger, empty_ledger
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader_domain.risk_state import RiskState

UTC = 1_700_000_000_000_000_000
MONO = 1_000_000_000
MS = 1_000_000
SERVER = UTC // MS + 2
WAIT = 10
MARKER = object()


class ControlledClock:
    """Native readings advance only in the configured source, never implicitly."""

    def __init__(self) -> None:
        self.utc = UTC
        self.mono = MONO
        self.trace: list[tuple[str, int | None]] = []
        self.guard: Callable[[], None] | None = None
        self.forbid = False

    def _read(self, name: str, value: int) -> int:
        assert not self.forbid, "this operation must not read the configured clock"
        if self.guard is not None:
            self.guard()
        self.trace.append((name, value))
        return value

    def monotonic_ns(self) -> int:
        """Read the explicit monotonic scalar."""
        return self._read("M", self.mono)

    def now_utc_ns(self) -> int:
        """Read the explicit UTC scalar."""
        return self._read("U", self.utc)

    def now_utc(self) -> datetime:
        """The component must use native nanoseconds, not this convenience call."""
        raise AssertionError("unexpected datetime clock reading")


class Checkpoint:
    """One genuine await suspension, with no scheduler, sleep or sockets."""

    def __await__(self) -> Generator[object]:
        yield MARKER


class ControlledSource:
    """A fixed collaborator whose real async method plays explicit source facts."""

    def __init__(self, clock: ControlledClock) -> None:
        self.clock = clock
        self.calls = 0
        self.answer: object = SERVER
        self.rtt = 3
        self.wall = 3
        self.suspend = False
        self.error: BaseException | None = None
        self.guard: Callable[[], None] | None = None
        self.forbid = False

    async def server_time_ms(self) -> int:
        """Actually suspend if requested; capture this attempt's script once."""
        assert not self.forbid, "this operation must not call the configured source"
        answer, rtt, wall, error = self.answer, self.rtt, self.wall, self.error
        self.calls += 1
        self.clock.trace.append(("source", None))
        if self.guard is not None:
            self.guard()
        if self.suspend:
            await Checkpoint()
        if error is not None:
            raise error
        self.clock.utc += wall
        self.clock.mono += rtt
        return cast("int", answer)


def _config(
    clock: ControlledClock,
    source: ControlledSource,
    policy: ClockOffsetPolicy | None = None,
) -> OwnedClockConfig:
    return OwnedClockConfig(
        source=VenueId.BINANCE,
        policy=ClockOffsetPolicy() if policy is None else policy,
        clock=clock,
        time_source=source,
    )


def _empty(
    clock: ControlledClock,
    source: ControlledSource,
    policy: ClockOffsetPolicy | None = None,
) -> MemoryRiskRepository:
    return MemoryRiskRepository(states=(), ledgers=(), clock_config=_config(clock, source, policy))


def _financial(
    clock: ControlledClock, source: ControlledSource, *, two_books: bool = False
) -> tuple[MemoryRiskRepository, FamilyCase]:
    case = _case()
    states: tuple[RiskState, ...]
    ledgers: tuple[ReservationLedger, ...]
    if two_books:
        other = _close_case(RiskBook.BACKTEST)
        states = (case[3], other[3])
        ledgers = (empty_ledger(RiskBook.PAPER), empty_ledger(RiskBook.BACKTEST))
    else:
        states, ledgers = (case[3],), (empty_ledger(RiskBook.PAPER),)
    repo = MemoryRiskRepository(states=states, ledgers=ledgers, clock_config=_config(clock, source))
    return repo, case


def _finish[T](coroutine: Coroutine[Any, Any, T]) -> T:
    with pytest.raises(StopIteration) as completed:
        coroutine.send(None)
    return cast("T", completed.value.value)


def _install(repo: MemoryRiskRepository) -> ClockProbeInstalled:
    coroutine = repo.clock_source().probe_once()
    try:
        result = _finish(coroutine)
    finally:
        coroutine.close()
    assert isinstance(result, ClockProbeInstalled)
    return result


def _oracle(before: tuple[int, int], clock: ControlledClock, server: int) -> OffsetSample:
    """Independent integer equations, not the private estimator sample helper."""
    start_utc, start_mono = before
    rtt = clock.mono - start_mono
    midpoint = clock.utc - rtt // 2
    assert clock.utc - start_utc == rtt
    return OffsetSample(
        offset_ns=server * 1_000_000 + 500_000 - midpoint,
        rtt_ns=rtt,
        uncertainty_ns=-(-(rtt + 1_000_000) // 2),
        anchor_utc_ns=clock.utc,
        anchor_mono_ns=clock.mono,
        server_time_ms=server,
    )


def _projection(repo: MemoryRiskRepository) -> tuple[object, ...]:
    """Detached full financial observations, in addition to actual root identity."""
    root = repo._capture_root()
    return (
        {book: repo.read(book) for book in root.books},
        {key: repo.lookup(receipt.request) for key, receipt in root.receipts.items()},
        {key: repo.load_context(key) for key in root.contexts},
        tuple(root.records),
    )


def _off_lock(actual: Lock) -> None:
    assert actual.acquire(blocking=False), (
        "provider/model/copy operation ran under publication lock"
    )
    actual.release()


def _bomb(*args: object, **kwargs: object) -> Any:
    del args, kwargs
    raise AssertionError("unexpected new preparation, entry lease or provider dependency")


def test_required_config_constructs_empty_history_without_any_time_or_source_read() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    clock.forbid = source.forbid = True
    repo = _empty(clock, source)
    controller = repo.clock_source()
    assert controller is repo.clock_source()
    view = controller.capture()
    assert view.source is VenueId.BINANCE
    assert view.snapshot.samples == ()
    assert view.snapshot.invalidated is False
    assert clock.trace == []
    assert source.calls == 0
    assert repo.is_durable() is False
    assert repo.read(RiskBook.PAPER) is None
    assert repo._capture_root().records == ()
    with pytest.raises(InvalidCommit, match="not configured"):
        repo.admission(RiskBook.PAPER)
    with pytest.raises(TypeError):
        cast("Any", MemoryRiskRepository)(states=(), ledgers=())


@pytest.mark.parametrize("missing", ["source", "policy", "clock", "time_source"])
def test_each_config_collaborator_is_explicitly_required(missing: str) -> None:
    clock = ControlledClock()
    values: dict[str, object] = {
        "source": VenueId.BINANCE,
        "policy": ClockOffsetPolicy(),
        "clock": clock,
        "time_source": ControlledSource(clock),
    }
    values.pop(missing)
    with pytest.raises(TypeError):
        cast("Any", OwnedClockConfig)(**values)


@pytest.mark.parametrize(
    "forgery", ["missing-default", "paired-missing", "extra", "bool", "fraction", "float-int"]
)
@pytest.mark.parametrize("boundary", ["config", "repository", "inspection"])
def test_consumed_original_policy_cannot_be_repaired_or_coerced(
    forgery: str, boundary: str
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    policy = ClockOffsetPolicy()
    config = _config(clock, source, policy)
    repo = _empty(clock, source)
    view = repo.clock_source().capture()
    if boundary == "repository":
        actual = config.policy
    elif boundary == "inspection":
        actual = view.snapshot.policy
    else:
        actual = policy
    if forgery in {"missing-default", "paired-missing"}:
        actual.__dict__.pop("sample_count")
        if forgery == "paired-missing":
            actual.__pydantic_fields_set__.discard("sample_count")
    elif forgery == "extra":
        actual.__dict__["unknown_original"] = 1
    elif forgery == "bool":
        actual.__dict__["drift_bound_ppm"] = True
    elif forgery == "fraction":
        actual.__dict__["degraded_fraction"] = Fraction(7, 10)
    else:
        actual.__dict__["sample_count"] = 2.0

    def operation() -> object:
        if boundary == "config":
            return _config(clock, source, actual)
        if boundary == "repository":
            return MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
        return ClockSourceView(source=VenueId.BINANCE, snapshot=view.snapshot)

    with pytest.raises((ValueError, TypeError)):
        operation()
    assert source.calls == 0
    assert clock.trace == []


def test_stored_defaults_are_legitimate_and_config_rejects_wrong_original_source() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    policy = ClockOffsetPolicy()
    assert policy.model_fields_set != set(ClockOffsetPolicy.model_fields)
    repo = _empty(clock, source, policy)
    assert repo.clock_source().capture().snapshot.policy == policy
    config = _config(clock, source)
    object.__setattr__(config, "source", "BINANCE")
    with pytest.raises((ValueError, TypeError)):
        MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    with pytest.raises(TypeError):
        cast("Any", OwnedClockConfig)(
            source=VenueId.BINANCE,
            policy=policy,
            clock=clock,
            time_source=source,
            estimator=object(),
        )


@pytest.mark.parametrize("field", ["source", "policy", "clock", "time_source"])
def test_repository_revalidates_actual_config_slots_without_default_repair(field: str) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    config = _config(clock, source)
    object.__delattr__(config, field)
    with pytest.raises((ValueError, TypeError)):
        MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    assert clock.trace == []
    assert source.calls == 0


@pytest.mark.parametrize("field", ["clock", "time_source"])
def test_missing_composition_methods_are_refused_without_calling_a_provider(field: str) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    config = _config(clock, source)
    object.__setattr__(config, field, object())
    with pytest.raises((ValueError, TypeError)):
        MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    assert clock.trace == []
    assert source.calls == 0


@pytest.mark.parametrize("rtt", [0, 3, 4])
def test_actual_configured_probe_installs_independent_integer_sample_once(rtt: int) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    source.rtt = source.wall = rtt
    repo = _empty(clock, source)
    before = repo._capture_root()
    start = clock.utc, clock.mono
    result = _install(repo)
    expected = _oracle(start, clock, SERVER)
    assert result.sample == expected
    assert result.view == repo.clock_source().capture()
    assert result.view.snapshot.samples == (expected,)
    assert not result.view.snapshot.invalidated
    assert repo._capture_root() is not before
    assert source.calls == 1
    assert clock.trace == [
        ("M", MONO),
        ("U", UTC),
        ("source", None),
        ("U", UTC + rtt),
        ("M", MONO + rtt),
    ]
    with pytest.raises(TypeError):
        cast("Any", repo.clock_source().probe_once)(sample=result.sample)


def test_successive_actual_probes_keep_exact_configured_tail_and_clear_invalidation() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source, ClockOffsetPolicy(sample_count=2))
    repo.clock_source().invalidate()
    expected: list[OffsetSample] = []
    for i in range(4):
        source.answer = SERVER + i
        start = clock.utc, clock.mono
        result = _install(repo)
        expected.append(_oracle(start, clock, SERVER + i))
        assert result.sample == expected[-1]
        assert result.view.snapshot.samples == tuple(expected[-2:])
        assert result.view.snapshot.invalidated is False
    assert source.calls == 4


def test_capture_has_no_clock_read_and_estimate_projects_current_utc_plus_offset_off_lock() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    actual = repo._publication
    clock.guard = source.guard = lambda: _off_lock(actual)
    before = repo._capture_root()
    reads = len(clock.trace)
    view = repo.clock_source().capture()
    assert len(clock.trace) == reads
    assert source.calls == 1
    clock.utc += 17
    clock.mono += 17
    expected = view.snapshot.project(host_utc_ns=clock.utc, monotonic_ns=clock.mono).estimate
    result = repo.clock_source().estimate()
    assert result == expected
    assert clock.trace[reads:] == [("M", clock.mono), ("U", clock.utc)]
    assert result.offset_ns == SERVER * MS + 500_000 - (UTC + 3 - 3 // 2)
    assert repo._capture_root() is before


@pytest.mark.parametrize(
    "attack",
    [
        "caller-policy",
        "config-policy",
        "capture-policy",
        "capture-sample",
        "installed-sample",
        "installed-view-policy",
        "installed-view-sample",
        "invalidation-policy",
    ],
)
def test_caller_and_each_outward_graph_are_detached_from_private_clock(attack: str) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    policy = ClockOffsetPolicy(sample_count=2)
    config = _config(clock, source, policy)
    repo = MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    installed = _install(repo)
    captured = repo.clock_source().capture()
    if attack == "invalidation-policy":
        output = repo.clock_source().invalidate()
        first = output.snapshot.policy
    elif attack == "caller-policy":
        first = policy
    elif attack == "config-policy":
        first = config.policy
    elif attack == "capture-policy":
        first = captured.snapshot.policy
    elif attack == "installed-view-policy":
        first = installed.view.snapshot.policy
    else:
        first = None
    expected = repo.clock_source().capture()
    second = repo.clock_source().capture()
    if first is not None:
        first.__dict__["sample_count"] = 1
    else:
        samples = {
            "capture-sample": captured.snapshot.samples[0],
            "installed-sample": installed.sample,
            "installed-view-sample": installed.view.snapshot.samples[0],
        }
        object.__setattr__(samples[attack], "offset_ns", 999_999_999)
    assert repo.clock_source().capture() == expected == second
    if attack == "invalidation-policy":
        later = repo.clock_source().invalidate()
        assert later.snapshot.policy.sample_count == 2
        assert later.snapshot.invalidated


def test_two_repositories_with_same_collaborators_have_independent_owned_histories() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    config = _config(clock, source)
    first = MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    second = MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    assert first.clock_source() is not second.clock_source()
    _install(first)
    assert second.clock_source().capture().snapshot.samples == ()
    _install(second)
    held = second.clock_source().capture()
    assert len(held.snapshot.samples) == 1
    first.clock_source().invalidate()
    assert second.clock_source().capture() == held
    assert source.calls == 2


def test_actual_private_probers_are_new_and_never_the_owned_history(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    config = _config(clock, source)
    actual_constructor = vars(memory_store)["ClockOffsetEstimator"]
    assert actual_constructor is ClockOffsetEstimator
    constructed: list[Any] = []

    def constructing(*args: Any, **kwargs: Any) -> Any:
        prober = actual_constructor(*args, **kwargs)
        constructed.append(prober)
        return prober

    monkeypatch.setattr(memory_store, "ClockOffsetEstimator", constructing)
    first = MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    second = MemoryRiskRepository(states=(), ledgers=(), clock_config=config)
    assert len(constructed) == 2
    assert constructed[0] is not constructed[1]
    installed = _install(first)
    held = first.clock_source().capture()
    assert constructed[0].samples == constructed[1].samples == ()
    # These are the genuinely constructed probers, not unrelated estimator mocks.
    constructed[0].record(installed.sample)
    constructed[0].invalidate()
    constructed[0].policy.__dict__["sample_count"] = 1
    assert first.clock_source().capture() == held
    assert second.clock_source().capture().snapshot.samples == ()
    monkeypatch.setattr(memory_store, "ClockOffsetEstimator", _bomb)
    with pytest.raises(TypeError, match="one fixed clock controller"):
        memory_store.OwnedClockController(first, config)
    assert first.clock_source().capture() == held


@pytest.mark.parametrize("kind", ["installed-sample", "installed-view", "stale-sample"])
def test_public_inspection_results_revalidate_forged_original_nested_graphs(kind: str) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    installed = _install(repo)
    sample, view = installed.sample, installed.view
    if kind == "installed-view":
        view.snapshot.policy.__dict__.pop("sample_count")
    else:
        object.__setattr__(sample, "anchor_mono_ns", True)
    before = repo.clock_source().capture()

    def operation() -> ClockInstallStale | ClockProbeInstalled:
        if kind == "stale-sample":
            return ClockInstallStale(sample=sample)
        return ClockProbeInstalled(sample=sample, view=view)

    with pytest.raises((ValueError, TypeError)):
        operation()
    assert repo.clock_source().capture() == before


@pytest.mark.parametrize("operation", ["capture", "estimate"])
def test_reentrant_later_control_does_not_rewrite_captured_historical_observation(
    operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    controller = repo.clock_source()
    before = controller.capture()
    actual = repo._publication
    changed = False
    invalidation: ClockSourceView | None = None

    def control() -> None:
        nonlocal changed, invalidation
        _off_lock(actual)
        if not changed:
            changed = True
            invalidation = controller.invalidate()

    if operation == "capture":
        original = clock_values._copy_clock_policy

        def copying(value: ClockOffsetPolicy) -> ClockOffsetPolicy:
            control()
            return original(value)

        monkeypatch.setattr(clock_values, "_copy_clock_policy", copying)
        result = controller.capture()
        assert result == before
    else:
        expected = before.snapshot.project(host_utc_ns=clock.utc, monotonic_ns=clock.mono).estimate
        clock.guard = control
        result_estimate = controller.estimate()
        clock.guard = None
        assert result_estimate == expected
    assert changed
    assert invalidation is not None
    assert controller.capture() == invalidation
    assert invalidation.snapshot.invalidated
    assert invalidation.snapshot.samples == ()
    assert source.calls == 1


@pytest.mark.parametrize("race", ["entry", "other-book-close"])
def test_real_financial_publication_during_probe_makes_valid_sample_stale(race: str) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    source.suspend = True
    repo, case = _financial(clock, source, two_books=race == "other-book-close")
    unit = _unit(repo, case) if race == "entry" else _close(repo, _close_case(RiskBook.BACKTEST))
    before_clock = repo.clock_source().capture()
    start = clock.utc, clock.mono
    coroutine = repo.clock_source().probe_once()
    try:
        assert coroutine.send(None) is MARKER
        winner = repo.commit(unit)
        assert isinstance(winner, Committed)
        assert not winner.duplicate
        winner_root, financial = repo._capture_root(), _projection(repo)
        result = _finish(coroutine)
        assert isinstance(result, ClockInstallStale)
        assert result.sample == _oracle(start, clock, SERVER)
        assert repo._capture_root() is winner_root
        assert _projection(repo) == financial
        assert repo.clock_source().capture() == before_clock
        assert repo.lookup(unit.request) == winner.receipt
        assert source.calls == 1
    finally:
        coroutine.close()


@pytest.mark.parametrize("clock_change", ["probe", "invalidate"])
def test_actual_clock_publication_rejects_prepared_book_even_with_identical_stamp(
    clock_change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo, case = _financial(clock, source)
    unit = _unit(repo, case)
    ready, release = Event(), Event()
    main, actual = get_ident(), repo._publication
    original = MemoryRiskRepository._prepare

    def preparing(*args: Any, **kwargs: Any) -> Any:
        _off_lock(actual)
        prepared = original(*args, **kwargs)
        if get_ident() != main:
            ready.set()
            assert release.wait(WAIT)
        return prepared

    monkeypatch.setattr(MemoryRiskRepository, "_prepare", staticmethod(preparing))
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(repo.commit, unit)
        try:
            assert ready.wait(WAIT)
            if clock_change == "probe":
                _install(repo)
            else:
                repo.clock_source().invalidate()
            winner_root, financial = repo._capture_root(), _projection(repo)
            snapshot = repo.read(case[0].book)
            assert snapshot is not None
            assert snapshot.stamp == unit.expected
            winner_clock = repo.clock_source().capture()
        finally:
            release.set()
        result = future.result(timeout=WAIT)
    assert isinstance(result, Stale)
    assert result.current == unit.expected
    assert repo._capture_root() is winner_root
    assert _projection(repo) == financial
    assert repo.clock_source().capture() == winner_clock
    assert repo.lookup(unit.request) is None
    assert repo.load_context(unit.records[-1].record_hash) is None


def test_invalidation_during_real_await_cannot_be_cleared_by_old_candidate() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    _install(repo)
    source.suspend = True
    coroutine = repo.clock_source().probe_once()
    try:
        assert coroutine.send(None) is MARKER
        clock.forbid = source.forbid = True
        invalidated = repo.clock_source().invalidate()
        root = repo._capture_root()
        assert invalidated.snapshot.invalidated
        assert invalidated.snapshot.samples == ()
        clock.forbid = source.forbid = False
        result = _finish(coroutine)
        assert isinstance(result, ClockInstallStale)
        assert repo._capture_root() is root
        assert repo.clock_source().capture() == invalidated
        assert source.calls == 2
    finally:
        coroutine.close()


def test_invalidation_composes_latest_real_financial_root_instead_of_stale_dropping() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo, case = _financial(clock, source, two_books=True)
    _install(repo)
    unit = _unit(repo, case)
    gate = Event()
    observed = ObservedPublication(repo._publication, before_acquire=gate)
    repo._publication = cast("Any", observed)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(repo.clock_source().invalidate)
        try:
            assert observed.attempted.wait(WAIT)
            winner = repo.commit(unit)
            assert isinstance(winner, Committed)
            assert not winner.duplicate
            latest, financial = repo._capture_root(), _projection(repo)
        finally:
            gate.set()
        result = future.result(timeout=WAIT)
    root = repo._capture_root()
    assert root is not latest
    assert result.snapshot.invalidated
    assert result.snapshot.samples == ()
    assert repo.clock_source().capture() == result
    assert _projection(repo) == financial
    for field in ("head", "books", "receipts", "contexts", "records"):
        assert getattr(root, field) is getattr(latest, field)


def test_repeated_equal_invalidation_and_genuine_aba_do_not_revive_old_predecessor() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    controller = repo.clock_source()
    first = controller.invalidate()
    first_root = repo._capture_root()
    again = controller.invalidate()
    assert again == first
    assert repo._capture_root() is not first_root
    source.suspend = True
    coroutine = controller.probe_once()
    try:
        assert coroutine.send(None) is MARKER
        source.suspend = False
        _install(repo)  # A(empty invalidated) -> B(actual valid sample).
        last = controller.invalidate()  # B -> equal A, with a new real root.
        last_root = repo._capture_root()
        assert last == again
        result = _finish(coroutine)
        assert isinstance(result, ClockInstallStale)
        assert repo._capture_root() is last_root
        assert controller.capture() == last
    finally:
        coroutine.close()


def test_two_actual_concurrent_candidates_install_at_most_one_without_retry() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    source.suspend = True
    repo = _empty(clock, source)
    first = repo.clock_source().probe_once()
    second = repo.clock_source().probe_once()
    start = clock.utc, clock.mono
    try:
        assert first.send(None) is MARKER
        assert second.send(None) is MARKER
        installed = _finish(second)
        assert isinstance(installed, ClockProbeInstalled)
        assert installed.sample == _oracle(start, clock, SERVER)
        root = repo._capture_root()
        stale = _finish(first)
        assert isinstance(stale, ClockInstallStale)
        assert stale.sample == _oracle(start, clock, SERVER)
        assert repo._capture_root() is root
        assert repo.clock_source().capture() == installed.view
        assert source.calls == 2
    finally:
        first.close()
        second.close()


@pytest.mark.parametrize("mode", ["cancel", "source-error"])
@pytest.mark.parametrize("competing", ["none", "invalidate", "book"])
def test_original_await_failure_preserves_actual_latest_root_without_rollback(
    mode: str, competing: str
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    source.suspend = True
    repo, case = _financial(clock, source)
    unit = _unit(repo, case)
    coroutine = repo.clock_source().probe_once()
    error = (
        CancelledError("actual await cancelled") if mode == "cancel" else TimeSourceError("down")
    )
    try:
        assert coroutine.send(None) is MARKER
        if competing == "invalidate":
            repo.clock_source().invalidate()
        elif competing == "book":
            assert isinstance(repo.commit(unit), Committed)
        root, financial = repo._capture_root(), _projection(repo)
        view = repo.clock_source().capture()
        with pytest.raises(type(error)) as caught:
            coroutine.throw(error)
        assert caught.value is error
        assert repo._capture_root() is root
        assert _projection(repo) == financial
        assert repo.clock_source().capture() == view
        assert source.calls == 1
        assert clock.trace == [("M", MONO), ("U", UTC), ("source", None)]
    finally:
        coroutine.close()


@pytest.mark.parametrize(
    ("answer", "rtt", "wall", "reason"),
    [
        (True, 3, 3, OffsetReason.SERVER_TIME_INVALID),
        (0, 3, 3, OffsetReason.SERVER_TIME_INVALID),
        ("1700000000000", 3, 3, OffsetReason.SERVER_TIME_INVALID),
        (SERVER, -1, 0, OffsetReason.RTT_NEGATIVE),
        (SERVER, 2, 10_000 * MS, OffsetReason.CLOCK_STEPPED),
    ],
)
def test_actual_native_rejection_keeps_original_reason_and_installs_nothing(
    answer: object, rtt: int, wall: int, reason: OffsetReason
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    invalidated = repo.clock_source().invalidate()
    root = repo._capture_root()
    source.answer, source.rtt, source.wall = answer, rtt, wall
    coroutine = repo.clock_source().probe_once()
    try:
        with pytest.raises(SampleRejectedError) as caught:
            coroutine.send(None)
        assert caught.value.reason is reason
        assert repo._capture_root() is root
        assert repo.clock_source().capture() == invalidated
        assert source.calls == 1
    finally:
        coroutine.close()


def test_physical_source_error_identity_is_not_reclassified_as_stale() -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    source.error = TimeSourceError("original physical error", abort_round=True)
    repo = _empty(clock, source)
    root = repo._capture_root()
    coroutine = repo.clock_source().probe_once()
    try:
        with pytest.raises(TimeSourceError) as caught:
            coroutine.send(None)
        assert caught.value is source.error
        assert caught.value.abort_round
        assert repo._capture_root() is root
        assert clock.trace == [("M", MONO), ("U", UTC), ("source", None)]
    finally:
        coroutine.close()


@pytest.mark.parametrize("returned", ["installed", "stale"])
def test_both_public_results_are_prebuilt_off_lock_before_any_candidate_store(
    returned: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    root = repo._capture_root()
    actual = repo._publication
    error = RuntimeError("actual public result construction failed")
    original = ClockProbeInstalled if returned == "installed" else ClockInstallStale
    reached: list[object] = []

    def constructing(*args: Any, **kwargs: Any) -> Any:
        _off_lock(actual)
        value = original(*args, **kwargs)
        reached.append(value)
        assert repo._capture_root() is root, "candidate published before return construction"
        raise error

    name = "ClockProbeInstalled" if returned == "installed" else "ClockInstallStale"
    assert getattr(memory_store, name) is original
    monkeypatch.setattr(memory_store, name, constructing)
    coroutine = repo.clock_source().probe_once()
    try:
        with pytest.raises(RuntimeError) as caught:
            coroutine.send(None)
        assert caught.value is error
        assert len(reached) == 1
        assert repo._capture_root() is root
        assert repo.clock_source().capture().snapshot.samples == ()
        assert source.calls == 1
    finally:
        coroutine.close()


def test_genuine_reentrant_invalidation_survives_later_actual_copy_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    controller = repo.clock_source()
    actual = repo._publication
    original = clock_values._copy_clock_view
    error = RuntimeError("strict actual result-copy failure")
    latest: list[Any] = []

    def copying(value: ClockSourceView) -> ClockSourceView:
        _off_lock(actual)
        original(value)
        controller.invalidate()
        latest.append(repo._capture_root())
        raise error

    monkeypatch.setattr(clock_values, "_copy_clock_view", copying)
    coroutine = controller.probe_once()
    try:
        with pytest.raises(RuntimeError) as caught:
            coroutine.send(None)
        assert caught.value is error
        assert len(latest) == 1
        assert repo._capture_root() is latest[0]
        assert controller.capture().snapshot.invalidated
        assert controller.capture().snapshot.samples == ()
    finally:
        coroutine.close()


@pytest.mark.parametrize("failure", [False, True])
def test_invalidation_only_builds_one_latest_native_shell_and_allocation_failure_is_honest(
    *, failure: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo, case = _financial(clock, source)
    assert isinstance(repo.commit(_unit(repo, case)), Committed)
    latest, financial = repo._capture_root(), _projection(repo)
    actual = repo._publication
    native_root = memory_store._Root
    native_policy_copy = clock_values._copy_clock_policy
    error = MemoryError("bounded native shell allocation failed")
    shells: list[Any] = []
    policy_copies = 0

    def copy_policy(value: ClockOffsetPolicy) -> ClockOffsetPolicy:
        nonlocal policy_copies
        _off_lock(actual)
        policy_copies += 1
        return native_policy_copy(value)

    def shell(*args: Any, **kwargs: Any) -> Any:
        assert actual.locked(), "invalidation must use latest references inside same lock"
        assert len(args) == 7
        assert args[6] is latest.market
        assert not kwargs
        for index, field in enumerate(("head", "books", "receipts", "contexts", "records")):
            assert args[index] is getattr(latest, field)
        if failure:
            raise error
        value = native_root(*args, **kwargs)
        shells.append(value)
        return value

    monkeypatch.setattr(clock_values, "_copy_clock_policy", copy_policy)
    monkeypatch.setattr(memory_store, "_Root", shell)
    clock.forbid = source.forbid = True
    if failure:
        with pytest.raises(MemoryError) as caught:
            repo.clock_source().invalidate()
        assert caught.value is error
        assert repo._capture_root() is latest
        assert not shells
    else:
        view = repo.clock_source().invalidate()
        assert view.snapshot.invalidated
        assert view.snapshot.samples == ()
        assert len(shells) == 1
        assert repo._capture_root() is shells[0]
    assert policy_copies > 0
    assert _projection(repo) == financial
    assert source.calls == 0


def test_exact_committed_retry_and_genuine_close_do_not_consume_new_clock_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo, case = _financial(clock, source)
    unit = _unit(repo, case)
    original = repo.commit(unit)
    assert isinstance(original, Committed)
    repo.clock_source().invalidate()
    root = repo._capture_root()
    clock.forbid = source.forbid = True
    with monkeypatch.context() as patch:
        patch.setattr(MemoryRiskRepository, "_prepare", staticmethod(_bomb))
        duplicate = repo.commit(unit)
    assert isinstance(duplicate, Committed)
    assert duplicate.duplicate
    assert duplicate.receipt == original.receipt
    assert repo._capture_root() is root
    assert source.calls == 0

    close_clock = ControlledClock()
    close_source = ControlledSource(close_clock)
    close_source.suspend = True
    close_case = _close_case()
    closing = MemoryRiskRepository(
        states=(close_case[3],),
        ledgers=(empty_ledger(close_case[0].book),),
        clock_config=_config(close_clock, close_source),
    )
    close_unit = _close(closing, close_case)
    coroutine = closing.clock_source().probe_once()
    try:
        assert coroutine.send(None) is MARKER
        close_clock.forbid = close_source.forbid = True
        monkeypatch.setattr(closing, "admission", _bomb)
        monkeypatch.setattr(memory_store, "opening_cash_requirement_from_context", _bomb)
        result = closing.commit(close_unit)
        assert isinstance(result, Committed)
        assert not result.duplicate
        assert result.receipt.context is None
        assert result.receipt.cash is None
        assert closing.clock_source().capture().snapshot.samples == ()
        winner = closing._capture_root()
        close_clock.forbid = close_source.forbid = False
        assert isinstance(_finish(coroutine), ClockInstallStale)
        assert closing._capture_root() is winner
    finally:
        coroutine.close()


def test_owned_clock_publication_is_only_the_current_install_of_this_owners_controller() -> None:
    """Mutant: drop ``self._published = owned`` in probe_once; the probed clock then reads False."""
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo, case = _financial(clock, source)
    controller = repo.clock_source()
    require = memory_store._require_owned_clock_publication
    initial = repo._capture_root().clock
    assert require(controller, repo, initial) is True
    memory_store._require_owned_clock_controller(controller, repo)

    _install(repo)
    probed = repo._capture_root().clock
    assert probed is not initial
    assert require(controller, repo, probed) is True
    assert require(controller, repo, initial) is False

    # A financial commit carries the same clock publication forward.
    committed = repo.commit(_unit(repo, case))
    assert isinstance(committed, Committed)
    assert repo._capture_root().clock is probed
    assert require(controller, repo, probed) is True

    controller.invalidate()
    invalidated = repo._capture_root().clock
    assert invalidated is not probed
    assert invalidated.snapshot.invalidated
    assert require(controller, repo, invalidated) is True
    assert require(controller, repo, probed) is False

    # A stale probe (lost-update CAS) publishes nothing and keeps the current clock.
    source.suspend = True
    coroutine = controller.probe_once()
    try:
        assert coroutine.send(None) is MARKER
        controller.invalidate()
        current = repo._capture_root().clock
        assert isinstance(_finish(coroutine), ClockInstallStale)
    finally:
        coroutine.close()
    assert repo._capture_root().clock is current
    assert require(controller, repo, current) is True
    assert require(controller, repo, invalidated) is False


def test_owned_clock_publication_refuses_copies_foreign_owners_and_wrong_kinds() -> None:
    """Equal copies read False; a foreign owner or a wrong kind raises InvalidCommit."""
    clock = ControlledClock()
    source = ControlledSource(clock)
    repo = _empty(clock, source)
    controller = repo.clock_source()
    require = memory_store._require_owned_clock_publication
    _install(repo)
    current = repo._capture_root().clock
    assert require(controller, repo, current) is True

    assert replace(current) == current
    assert require(controller, repo, replace(current)) is False
    assert require(controller, repo, copy.copy(current)) is False

    other_clock = ControlledClock()
    other = _empty(other_clock, ControlledSource(other_clock))
    with pytest.raises(InvalidCommit, match="original controller owner required"):
        require(controller, other, current)
    with pytest.raises(InvalidCommit, match="original controller owner required"):
        memory_store._require_owned_clock_controller(controller, other)
    with pytest.raises(InvalidCommit, match="original controller owner required"):
        require(other.clock_source(), repo, current)
    with pytest.raises(InvalidCommit, match="exact original publication required"):
        require(controller, repo, ClockSourceView(current.source, current.snapshot))
    with pytest.raises(InvalidCommit, match="exact original publication required"):
        require(controller, repo, current.snapshot)

    class _Subclass(memory_store.OwnedClockController):
        pass

    subclassed = object.__new__(_Subclass)
    vars(subclassed).update(vars(controller))
    for wrong in (subclassed, object(), repo):
        with pytest.raises(InvalidCommit, match="exact original controller required"):
            require(wrong, repo, current)
        with pytest.raises(InvalidCommit, match="exact original controller required"):
            memory_store._require_owned_clock_controller(wrong, repo)
    assert require(controller, repo, current) is True
