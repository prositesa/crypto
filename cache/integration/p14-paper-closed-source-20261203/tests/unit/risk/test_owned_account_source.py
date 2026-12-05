"""Actual same-root flat genesis, historical reads and genuine reserve-only use.

The controlled config is not authentication. Real HTTP parsing/probe/CAS supplies
the clock; actual evaluate/verify/V2 supplies financial proposals. No source
collector, guard ownership, lifecycle, live or durable restoration is claimed.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from threading import Event, get_ident
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.ctl.virtual_account_support import SECOND, attach_market, config, pending_world
from tests.unit.risk.family_support import FamilyCase
from tests.unit.risk.test_memory_publication_capture import ObservedPublication
from tests.unit.risk.test_memory_store import (
    _case,
    _clock_config,
    _close,
    _close_case,
    _native_ledger,
    _snapshot,
    _unit,
)
from trader.risk import memory_store
from trader.risk import virtual_account as owned
from trader.risk.memory_store import Committed, InvalidCommit, MemoryRiskRepository
from trader.risk.virtual_account import (
    VirtualAccount,
    VirtualGenesisCommitted,
    VirtualGenesisConflict,
    VirtualGenesisStale,
    VirtualGenesisUnavailable,
)
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger, empty_ledger
from trader_domain.venues import VenueId
from trader_domain.virtual_account import VirtualAccountConfig, copy_virtual_genesis

if TYPE_CHECKING:
    from trader_domain.risk_state import RiskState

D = Decimal
WAIT = 10


def _bound_case(world: Any) -> FamilyCase:
    """Retain unchanged limits/stats/guard fixture and use BOTH actual scope slots."""
    case = _case()
    snapshot = world.repo.read(RiskBook.PAPER)
    assert snapshot is not None
    assert {state.scope for state in snapshot.states} == {
        RiskScope.aggregate(),
        RiskScope.of_venue(VenueId.BINANCE),
    }
    account = world.owner.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    state = next(row for row in snapshot.states if row.scope == case[3].scope)
    return (
        case[0],
        case[1].model_copy(update={"accounts": (account,)}),
        case[2],
        state,
        case[4],
        case[5],
    )


def test_pending_has_precreated_admission_but_no_fabricated_scopes_or_account() -> None:
    world = pending_world()
    before = world.repo._capture_root()
    admission = world.repo.admission(RiskBook.PAPER)
    snapshot = world.repo.read(RiskBook.PAPER)
    assert snapshot is not None
    assert snapshot.states == ()
    assert snapshot.ledger == empty_ledger(RiskBook.PAPER)
    assert snapshot.cash_holds == ()
    assert snapshot.stamp.revision == 0
    assert world.owner.capture() is None
    assert world.owner.account(RiskBook.PAPER, VenueId.BINANCE) is None
    assert world.repo.virtual_account(RiskBook.SIMULATION) is None
    assert world.repo.admission(RiskBook.PAPER) is admission
    assert world.repo._capture_root() is before
    assert world.clock.trace == []
    assert world.http.requests == []


@pytest.mark.parametrize(
    "attack", ["undeclared", "duplicate", "nonempty", "revision", "states", "missing-ledger"]
)
def test_pending_constructor_is_narrow_not_a_generic_empty_state_bypass(attack: str) -> None:
    declarations: tuple[VirtualAccountConfig, ...] = (config(),)
    ledgers: tuple[ReservationLedger, ...] = (empty_ledger(RiskBook.PAPER),)
    states: tuple[RiskState, ...] = ()
    if attack == "undeclared":
        declarations = ()
    elif attack == "duplicate":
        declarations *= 2
    elif attack == "nonempty":
        ledgers = (_native_ledger(),)
    elif attack == "revision":
        ledgers = (replace(ledgers[0], revision=1),)
    elif attack == "states":
        states = (_case()[3],)
    else:
        ledgers = ()
    with pytest.raises(InvalidCommit):
        MemoryRiskRepository(
            states=states,
            ledgers=ledgers,
            clock_config=_clock_config(),
            pending_virtual=declarations,
        )


def test_genuine_verified_entry_is_closed_while_pending_before_candidate_preparation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = pending_world()
    # _unit proves evaluate + independent verifier + V2 + public spec factory.
    unit = _unit(world.repo, _case())
    assert unit.answer.approval is not None
    root, projection = world.repo._capture_root(), world.projection()

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise AssertionError("pending ENTRY must close before preparing an atomic candidate")

    monkeypatch.setattr(MemoryRiskRepository, "_prepare", staticmethod(forbidden))
    with pytest.raises(VirtualGenesisUnavailable):
        world.repo.commit(unit)
    assert world.repo._capture_root() is root
    assert world.projection() == projection
    assert world.repo.lookup(unit.request) is None


def test_pending_minimal_reduction_commits_without_initializing_account_or_reading_clock() -> None:
    world = pending_world()
    world.clock.forbid = True
    result = world.repo.commit(_close(world.repo, _close_case()))
    assert isinstance(result, Committed)
    assert result.receipt.cash is None
    assert result.receipt.context is None
    assert world.owner.capture() is None
    assert _snapshot(world.repo).states == ()
    # A nonpristine audited pending book cannot later disguise itself as genesis.
    with pytest.raises(VirtualGenesisConflict):
        world.owner.initialize()


def test_real_clock_originals_define_t_and_both_scopes_in_one_atomic_root() -> None:
    world = pending_world(other_book=True)
    world.measure()
    before = world.repo._capture_root()
    original_other = world.repo.read(RiskBook.SIMULATION)
    admission = world.repo.admission(RiskBook.PAPER)
    world.clock.trace.clear()
    result = world.owner.initialize()
    assert isinstance(result, VirtualGenesisCommitted)
    assert not result.duplicate
    receipt, after = result.receipt, world.repo._capture_root()
    assert world.clock.trace == ["M", "U", "M"]
    index = receipt.clock_projection.selected_sample_index
    assert index is not None
    assert (
        receipt.genesis.as_of_utc_ns
        == receipt.clock_read.host_utc_ns + receipt.clock_snapshot.samples[index].offset_ns
    )
    assert receipt.clock_projection == receipt.clock_snapshot.project_bracket(
        host_utc_ns=receipt.clock_read.host_utc_ns,
        monotonic_before_ns=receipt.clock_read.monotonic_before_ns,
        monotonic_after_ns=receipt.clock_read.monotonic_after_ns,
    )
    assert receipt.before.revision == 0
    assert receipt.after.revision == 1
    assert after is not before
    assert after.clock is before.clock
    assert after.market is before.market
    assert after.head == before.head
    assert after.records is before.records
    assert after.receipts is before.receipts
    assert after.contexts is before.contexts
    assert after.books[RiskBook.PAPER].ledger is before.books[RiskBook.PAPER].ledger
    assert after.books[RiskBook.PAPER].cash_holds is before.books[RiskBook.PAPER].cash_holds
    assert _snapshot(world.repo).states == receipt.genesis.states
    assert world.repo.read(RiskBook.SIMULATION) == original_other
    assert world.repo.admission(RiskBook.PAPER) is admission
    assert len(world.http.requests) == 1


@pytest.mark.parametrize("failure", ["missing", "invalidated", "expired", "negative-corrected"])
def test_no_host_fallback_when_original_creation_observation_is_unavailable(failure: str) -> None:
    world = pending_world()
    if failure != "missing":
        world.measure()
    if failure == "invalidated":
        world.repo.clock_source().invalidate()
    elif failure == "expired":
        policy = world.repo.clock_source().capture().snapshot.policy
        world.clock.advance_ns((policy.max_sample_age_s + 1) * SECOND)
    elif failure == "negative-corrected":
        world.clock.step_utc_ns(-2 * world.clock.now_utc_ns())
    root, projection = world.repo._capture_root(), world.projection()
    with pytest.raises((VirtualGenesisUnavailable, ValueError)):
        world.owner.initialize()
    assert world.repo._capture_root() is root
    assert world.projection() == projection
    assert world.owner.capture() is None


@pytest.mark.parametrize("winner", ["clock", "market", "other-book", "same-genesis"])
def test_any_actual_intervening_root_wins_without_candidate_rebase(winner: str) -> None:
    world = pending_world(other_book=True)
    hub = attach_market(world) if winner == "market" else None
    world.measure()
    published: list[tuple[object, tuple[object, ...]]] = []

    def compete() -> None:
        if winner == "clock":
            world.repo.clock_source().invalidate()
        elif winner == "market":
            assert hub is not None
            hub._store.invalidate_all("actual native market winner during genesis")
        elif winner == "other-book":
            result = world.repo.commit(_close(world.repo, _close_case(RiskBook.SIMULATION)))
            assert isinstance(result, Committed)
            assert not result.duplicate
        else:
            genesis_result = world.owner.initialize()
            assert isinstance(genesis_result, VirtualGenesisCommitted)
            assert not genesis_result.duplicate
        published.append((world.repo._capture_root(), world.projection()))

    world.clock.callback = compete
    result = world.owner.initialize()
    assert isinstance(result, VirtualGenesisStale)
    assert world.repo._capture_root() is published[0][0]
    assert world.projection() == published[0][1]
    if winner == "same-genesis":
        world.clock.forbid = True
        duplicate = world.owner.initialize()
        assert isinstance(duplicate, VirtualGenesisCommitted)
        assert duplicate.duplicate
    else:
        assert world.owner.capture() is None


def test_initial_capture_waits_on_the_actual_publication_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = pending_world()
    actual = world.repo._publication
    observed = ObservedPublication(actual)
    monkeypatch.setattr(world.repo, "_publication", observed)
    actual.acquire()
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(world.owner.capture)
        try:
            assert observed.attempted.wait(WAIT)
            assert not future.done()
            assert not observed.entered.is_set()
        finally:
            actual.release()
        assert future.result(timeout=WAIT) is None


def test_real_copies_projection_and_reading_run_offlock_before_single_swap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = pending_world()
    world.measure()
    before = world.repo._capture_root()
    actual = world.repo._publication
    original = copy_virtual_genesis
    calls = 0

    def copy(value: Any) -> Any:
        nonlocal calls
        calls += 1
        assert actual.acquire(blocking=False), "heavy genesis graph copy ran under publication lock"
        actual.release()
        assert world.repo._capture_root() is before
        assert world.repo.read(RiskBook.PAPER) is not None
        return original(value)

    monkeypatch.setattr(owned, "copy_virtual_genesis", copy)

    def clock_read() -> None:
        assert actual.acquire(blocking=False), "native reading ran under publication lock"
        actual.release()

    world.clock.callback = clock_read
    result = world.owner.initialize()
    assert isinstance(result, VirtualGenesisCommitted)
    assert calls >= 2


def test_failed_return_copy_preserves_actual_reentrant_winner_not_precall_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = pending_world()
    world.measure()
    winner: list[object] = []

    def fail(_receipt: Any) -> Any:
        world.repo.clock_source().invalidate()
        winner.append(world.repo._capture_root())
        raise ValueError("controlled detached return allocation failure")

    monkeypatch.setattr(owned, "_copy_receipt", fail)
    with pytest.raises(ValueError, match="controlled detached"):
        world.owner.initialize()
    assert world.repo._capture_root() is winner[0]
    assert _snapshot(world.repo).states == ()


def test_historical_copies_can_finish_after_later_real_publication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = pending_world()
    original_receipt = world.initialize().receipt
    main = get_ident()
    copying, release = Event(), Event()
    original = copy_virtual_genesis

    def copy(value: Any) -> Any:
        if get_ident() != main:
            copying.set()
            assert release.wait(WAIT)
        return original(value)

    monkeypatch.setattr(owned, "copy_virtual_genesis", copy)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(world.owner.capture)
        try:
            assert copying.wait(WAIT)
            world.repo.clock_source().invalidate()
            winner = world.repo._capture_root()
        finally:
            release.set()
        historical = future.result(timeout=WAIT)
    assert historical == original_receipt
    assert historical is not original_receipt
    assert world.repo._capture_root() is winner


def test_duplicate_and_historical_reads_do_not_reseed_renew_or_collect_clock() -> None:
    world = pending_world()
    original = world.initialize().receipt
    root = world.repo._capture_root()
    world.clock.advance_ns(3 * 86_400 * SECOND)
    world.clock.forbid = True
    duplicate = world.owner.initialize()
    assert isinstance(duplicate, VirtualGenesisCommitted)
    assert duplicate.duplicate
    assert duplicate.receipt == original
    assert duplicate.receipt is not original
    assert world.owner.capture() == original
    assert world.owner.account(RiskBook.SIMULATION, VenueId.BINANCE) is None
    assert world.owner.account(RiskBook.PAPER, VenueId.OKX) is None
    world.clock.forbid = False
    # Follows D3 (R11-C3): the account read uses the owned clock; its only offset is stale.
    assert world.owner.account(RiskBook.PAPER, VenueId.BINANCE) is None
    assert world.repo._capture_root() is root


def test_caller_and_all_outward_original_graphs_are_detached() -> None:
    world = pending_world()
    # Caller mutation after construction is not a configuration update.
    object.__setattr__(world.config.origin, "version", True)
    first = world.initialize().receipt
    second = world.owner.capture()
    assert second is not None
    first.genesis.account.pools[0].__dict__["available_balance"] = D(1)
    first.genesis.states[0].ledger.__dict__["reference_capital"] = D(2)
    object.__setattr__(first.seed_origin, "version", True)
    object.__setattr__(first.clock_snapshot.samples[0], "offset_ns", 999)
    first.clock_snapshot.policy.__dict__["drift_bound_ppm"] = True
    object.__setattr__(first.genesis.paper_account.venues[0], "nav_units", D(3))
    assert world.owner.capture() == second
    assert second.genesis.account.pools[0].available_balance == 10_000
    assert second.seed_origin.version == 0


def test_genuine_genesis_without_configuration_refuses_executable_entry() -> None:
    """Genesis alone supplies no active fee owner; positive cash oracle moved to native wiring."""
    world = pending_world()
    receipt = world.initialize().receipt
    child = world.repo._capture_root().books[RiskBook.PAPER].virtual
    case = _bound_case(world)
    unit = _unit(world.repo, case)
    assert unit.answer.approval is not None
    assert world.repo.paper_configuration(RiskBook.PAPER) is None
    root, projection = world.repo._capture_root(), world.projection()
    with pytest.raises(InvalidCommit, match="actual configured fees"):
        world.repo.commit(unit)
    assert world.repo._capture_root() is root
    assert world.projection() == projection
    assert world.repo.lookup(unit.request) is None
    account = world.owner.account(RiskBook.PAPER, VenueId.BINANCE)
    assert account is not None
    assert account.pools[0].available_balance == 10_000
    assert world.owner.capture() == receipt
    assert receipt.genesis.paper_account.venues[0].pending_entries == ()
    assert world.repo._capture_root().books[RiskBook.PAPER].virtual is child
    world.clock.forbid = True
    duplicate = world.owner.initialize()
    assert isinstance(duplicate, VirtualGenesisCommitted)
    assert duplicate.duplicate
    assert duplicate.receipt == receipt
    assert _snapshot(world.repo).ledger == empty_ledger(RiskBook.PAPER)


def test_repository_reinitialization_refuses_before_any_copy_and_preserves_all_owners(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = pending_world(other_book=True)
    world.initialize()
    world.repo.clock_source().invalidate()
    root = world.repo._capture_root()
    publication, admissions = world.repo._publication, world.repo._admissions
    admission_rows = dict(admissions)
    clock_owner, market_owner = world.repo.clock_source(), world.repo.market_source()
    owners = world.repo._virtual_accounts
    clock_before = clock_owner.capture()
    financial = world.projection()
    config_arg = _clock_config()

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        raise AssertionError("reentry must refuse BEFORE configuration/owner callbacks")

    monkeypatch.setattr(memory_store, "_copy_clock_config", forbidden)
    world.clock.forbid = True
    with pytest.raises(InvalidCommit):
        MemoryRiskRepository.__init__(
            world.repo, states=(), ledgers=(), clock_config=config_arg, pending_virtual=()
        )
    assert world.repo._capture_root() is root
    assert world.repo._publication is publication
    assert world.repo._admissions is admissions
    assert all(world.repo.admission(book) is lock for book, lock in admission_rows.items())
    assert world.repo.clock_source() is clock_owner
    assert world.repo.market_source() is market_owner
    assert world.repo._virtual_accounts is owners
    assert world.repo.virtual_account(RiskBook.PAPER) is world.owner
    assert clock_owner.capture() == clock_before
    assert clock_before.snapshot.invalidated
    assert world.projection() == financial


def test_public_owner_constructor_cannot_replace_the_repository_fixed_owner() -> None:
    world = pending_world()
    root, owner = world.repo._capture_root(), world.owner
    with pytest.raises(TypeError):
        VirtualAccount(world.repo, RiskBook.PAPER)
    assert world.repo._capture_root() is root
    assert world.repo.virtual_account(RiskBook.PAPER) is owner
