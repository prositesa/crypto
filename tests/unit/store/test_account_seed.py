"""MV21 / MV-0: the durable seed of each venue's last RECONCILED account on the real Store.

Owner documents: .cache/mv-design/PLAN.md rule MV-0 (lines 351-355: a stale or UNKNOWN venue
"still counts its exposure in full, at the last reconciled quantities") and task MV21 (lines
1632-1657: "Venue I/O never blocks core's loop"); design note .cache/mv-impl/MV21/SEED-DESIGN.md.

Every test opens a real ``WriterThread`` on a fresh ``core.db`` (the E4 fixtures). Functional
waits on the writer use ``FUNCTIONAL_JOURNAL_WAIT_MS`` (tests/support/journal_wait.py); a test
whose SUBJECT is the bound (``flush``) keeps its own small bound with a deterministic hold of the
writer. The read paths are measured with the host clock (``SystemClock``) over a
production-sized history (``test_the_seed_read_path_at_production_size_with_a_real_clock``): the
seed load by key, and the cold book-wide audit scan of the ownership read that walks every seed's
audit row. The golden V1 texts (data/account_seed_v1.json) pin the stored format. The check
``check_persist_never_blocks_the_loop`` also runs against its mutant M21-BL
(tests/unit/sys/venues/test_mv21_mutations.py).
"""

import asyncio
import json
import tempfile
import threading
from collections.abc import Callable
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Final, Self, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_position,
    make_working_entry,
)
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 - pytest fixture registration
from tests.unit.store.support import STEP_1B_NS
from tests.unit.sys.venues.mv21_support import SPECS, VENUES, Ledger, account_of
from trader.store import WriterConnection, core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.repos import execution as execution_repository
from trader.store.repos.account_seed import (
    INSERT_ACTION,
    REPLACE_ACTION,
    SEED_KEY,
    SEED_KIND,
    AccountSeedError,
    AccountSeedStore,
    read_seed,
    seed_account,
    seed_cursor_id,
    seed_text,
    stage_seed,
    write_seed,
)
from trader.store.repos.base import (
    Repository,
    RepositoryConflictError,
    RepositoryError,
    effect_hash,
    insert_pending,
    load_row,
    record_plain,
)
from trader.store.repos.models import ExchangeCursorRow, PositionRow
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json
from trader_domain.venues import SEGMENTS_OF, VenueId

LIVE: Final = RiskBook.LIVE
PAPER: Final = RiskBook.PAPER
WAIT_S: Final = 30.0
"""The bound of a wait on a helper thread of these tests."""
HOLD_S: Final = 3.0
"""How long a held writer stays held at most (the hold releases itself)."""
PERSIST_BOUND_NS: Final = 250 * NS_PER_MS
"""``persist`` only schedules: far below the writer hold, whatever the host load."""
FLUSH_BOUND_MS: Final = 50
"""The small bound of the flush-bound test (its subject), with the writer held."""
REVISIONS: Final = 200
"""Seed revisions per (book, venue) in the production-size history."""
OTHER_CURSORS: Final = 3_000
"""Other exchange cursors in the production-size history (one audit row each)."""
READ_BOUND_NS: Final = NS_PER_S
"""Loading all sixteen seeds reads 32 rows by key: far below a second on any host."""
SCAN_BOUND_NS: Final = 10 * NS_PER_S
"""The cold ownership scan of the LIVE book over the production-size history (the whole audit
chain verified, then one payload parse per audit row of the book): linear, far below ten seconds
on any host; a scan that re-read the history per row would take minutes."""
BATCH: Final = 400
"""Rows staged per transaction while the production-size history is built."""
GOLDEN: Final = Path(__file__).resolve().parent / "data" / "account_seed_v1.json"
"""Seed texts written by format V1, frozen: they must keep loading byte for byte."""
SLOW_READ_S: Final = 0.05
"""Each read of the slow writer of the load-deadline test."""
LOAD_BOUND_MS: Final = 120
"""The load-deadline test's bound: above one slow read, below its four."""


def account(
    venue: VenueId, *, as_of: int = NOW_UTC_NS, quantity: str | None = None
) -> AccountState:
    """``venue``'s reconciled account (mv21_support), its one position of ``quantity``."""
    ledger = Ledger.fresh(venue)
    if quantity is not None:
        ledger.positions = {SPECS[venue].symbol: quantity}
    return account_of(venue, ledger, as_of)


BINANCE_WITH_ENTRY: Final = make_account(
    durable=True,
    positions=(make_position(),),
    working_entries=(make_working_entry(),),
)
"""A Binance account with a position, a resting entry and its modes (every row kind)."""


def _write(owner: WriterThread, book: RiskBook, held: AccountState) -> bool:
    return owner.call(partial(write_seed, clock=owner.clock, book=book, account=held))


def _read(owner: WriterThread, book: RiskBook, venue: VenueId) -> AccountState | None:
    return owner.call(partial(read_seed, clock=owner.clock, book=book, venue=venue))


def _row(owner: WriterThread, book: RiskBook, venue: VenueId) -> ExchangeCursorRow | None:
    key = (seed_cursor_id(book, venue),)
    return owner.call(lambda writer: load_row(writer, ExchangeCursorRow, key, owner.clock))


def _seed_actions(owner: WriterThread) -> list[str]:
    rows = owner.call(
        lambda writer: writer.query(
            "SELECT action FROM audit_log WHERE action IN (?,?) ORDER BY seq",
            (INSERT_ACTION, REPLACE_ACTION),
        )
    )
    return [str(row[0]) for row in rows]


def _store(
    owner: WriterThread, failures: list[AccountSeedError], *books: RiskBook
) -> AccountSeedStore:
    return AccountSeedStore(owner, books=frozenset(books or (LIVE,)), on_failure=failures.append)


class WriterHold:
    """Hold the Store's one writer thread busy until released (at most ``HOLD_S``)."""

    def __init__(self, owner: WriterThread) -> None:
        self._owner = owner
        self._holding = threading.Event()
        self._release = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _hold(self, _writer: WriterConnection) -> None:
        self._holding.set()
        self._release.wait(HOLD_S)

    def _run(self) -> None:
        self._owner.call(self._hold)

    def __enter__(self) -> Self:
        self._thread.start()
        assert self._holding.wait(WAIT_S), "the writer was never held"
        return self

    def release(self) -> None:
        self._release.set()
        self._thread.join(WAIT_S)

    def __exit__(self, *_exc: object) -> None:
        self.release()


async def _until(condition: Callable[[], bool]) -> None:
    """Yield to the loop until ``condition`` holds (bounded: a few hundred loop turns)."""
    for _ in range(1_000):
        if condition():
            return
        await asyncio.sleep(0)
    raise AssertionError("the condition never held")


# --- the row --------------------------------------------------------------------------------


def test_every_venues_account_round_trips_through_its_one_row(owner: WriterThread) -> None:
    for venue in VENUES:
        held = account(venue)
        assert _write(owner, LIVE, held) is True
        assert _read(owner, LIVE, venue) == held
        row = _row(owner, LIVE, venue)
        assert row is not None
        assert row.cursor_id == f"{SEED_KEY}:LIVE:{venue.value}"
        assert row.kind == SEED_KIND
        assert row.venue is SEGMENTS_OF[venue][0]
        assert row.symbol is None
        assert row.revision == 1
        assert row.covered_until_ms == held.as_of_utc_ns // NS_PER_MS
        assert row.cursor_value == canonical_json(held)
    # Every row kind of an account (position, working entry, modes) and a PAPER book.
    assert _write(owner, PAPER, BINANCE_WITH_ENTRY) is True
    assert _read(owner, PAPER, VenueId.BINANCE) == BINANCE_WITH_ENTRY
    assert _read(owner, LIVE, VenueId.BINANCE) == account(VenueId.BINANCE)
    assert _read(owner, RiskBook.SIMULATION, VenueId.BINANCE) is None


def test_a_newer_account_replaces_the_row_and_an_older_one_is_refused(
    owner: WriterThread,
) -> None:
    first = account(VenueId.BYBIT)
    newer = account(VenueId.BYBIT, as_of=NOW_UTC_NS + NS_PER_S, quantity="0.02")
    assert _write(owner, LIVE, first) is True
    assert _write(owner, LIVE, first) is False  # the same bytes: nothing written
    assert _write(owner, LIVE, newer) is True
    row = _row(owner, LIVE, VenueId.BYBIT)
    assert row is not None
    assert row.revision == 2
    assert _read(owner, LIVE, VenueId.BYBIT) == newer
    with pytest.raises(RepositoryConflictError, match="ACCOUNT_SEED_OLDER_THAN_STORED"):
        _write(owner, LIVE, first)
    assert _read(owner, LIVE, VenueId.BYBIT) == newer
    assert _seed_actions(owner) == [INSERT_ACTION, REPLACE_ACTION]


def test_a_tampered_seed_is_refused_never_served(owner: WriterThread) -> None:
    _write(owner, LIVE, account(VenueId.OKX))
    larger = canonical_json(account(VenueId.OKX, quantity="5"))
    owner.call(
        lambda writer: writer.execute(
            "UPDATE exchange_cursor SET cursor_value=? WHERE cursor_id=?",
            (larger, seed_cursor_id(LIVE, VenueId.OKX)),
        )
    )
    with pytest.raises(AuditIntegrityError, match="MATERIALIZED_EFFECT_CHANGED"):
        _read(owner, LIVE, VenueId.OKX)
    store = _store(owner, [])
    with pytest.raises(AccountSeedError, match="ACCOUNT_SEED_READ_FAILED:OKX:LIVE") as caught:
        asyncio.run(store.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
    assert type(caught.value.__cause__) is AuditIntegrityError


def test_another_row_under_the_seed_key_is_refused(owner: WriterThread) -> None:
    foreign = ExchangeCursorRow(
        cursor_id=seed_cursor_id(LIVE, VenueId.KRAKEN),
        book=LIVE,
        venue_id=VenueId.KRAKEN,
        venue=SEGMENTS_OF[VenueId.KRAKEN][0],
        symbol="PF_XBTUSD",
        kind="TRADES",
        cursor_value="17",
        revision=1,
        ts_utc_ns=STEP_1B_NS,
    )
    Repository(owner, AuditContext("SYSTEM", "test.seed", LIVE)).insert(foreign, event_kind=None)
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_ROW_REFUSED"):
        _read(owner, LIVE, VenueId.KRAKEN)
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_ROW_REFUSED"):
        _write(owner, LIVE, account(VenueId.KRAKEN))


def test_a_seed_of_a_format_this_source_does_not_know_is_refused(owner: WriterThread) -> None:
    """A seed row of another format (``kind``) under the seed key fails the start closed with its
    own reason, and no write goes over it: the format change ships its decoder (the audited seed
    migration), and a row nothing can decode is the Store's restore case."""
    later = ExchangeCursorRow(
        cursor_id=seed_cursor_id(LIVE, VenueId.OKX),
        book=LIVE,
        venue_id=VenueId.OKX,
        venue=SEGMENTS_OF[VenueId.OKX][0],
        symbol=None,
        kind=f"{SEED_KEY}_V2",
        cursor_value=canonical_json(account(VenueId.OKX)),
        covered_until_ms=NOW_UTC_NS // NS_PER_MS,
        revision=1,
        ts_utc_ns=STEP_1B_NS,
    )
    Repository(owner, AuditContext("SYSTEM", "test.seed", LIVE)).insert(later, event_kind=None)
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_FORMAT_UNKNOWN"):
        _read(owner, LIVE, VenueId.OKX)
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_FORMAT_UNKNOWN"):
        _write(owner, LIVE, account(VenueId.OKX, as_of=NOW_UTC_NS + NS_PER_S))
    assert _write(owner, LIVE, account(VenueId.BINANCE)) is True
    store = _store(owner, [])
    with pytest.raises(AccountSeedError, match="ACCOUNT_SEED_READ_FAILED:OKX:LIVE") as caught:
        asyncio.run(store.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
    assert str(caught.value.__cause__) == "ACCOUNT_SEED_FORMAT_UNKNOWN"
    assert store.durable(VenueId.BINANCE, LIVE) is None  # a failed load records nothing


def test_the_golden_v1_seeds_still_load_byte_for_byte(owner: WriterThread) -> None:
    """Seed texts written by format V1 (one account per venue: a position each, a Binance working
    entry, Kraken's settlement pool) must load, re-encode to the same bytes and store as V1. A
    failure here means ``AccountState``'s serialization changed: that change needs an audited seed
    migration (account_seed.py, "Format"), never an edit of the fixture."""
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["kind"] == SEED_KIND == "RECONCILED_ACCOUNT_V1"
    texts = cast("dict[str, str]", golden["accounts"])
    assert sorted(texts) == sorted(venue.value for venue in VENUES)
    loaded: dict[VenueId, AccountState] = {}
    for name, text in texts.items():
        venue = VenueId(name)
        held = seed_account(text, venue)
        assert seed_text(held) == text  # this source still writes the V1 bytes
        assert _write(owner, LIVE, held) is True
        row = _row(owner, LIVE, venue)
        assert row is not None
        assert (row.kind, row.cursor_value) == (SEED_KIND, text)
        assert _read(owner, LIVE, venue) == held
        loaded[venue] = held
    assert {venue: [row.quantity for row in held.positions] for venue, held in loaded.items()} == {
        VenueId.BINANCE: [Decimal("0.03")],
        VenueId.BYBIT: [Decimal("0.01")],
        VenueId.OKX: [Decimal(1)],
        VenueId.KRAKEN: [Decimal("0.004")],
    }
    assert [entry.quantity for entry in loaded[VenueId.BINANCE].working_entries] == [Decimal("0.1")]
    pool = loaded[VenueId.KRAKEN].settlement_pool
    assert pool is not None
    assert (pool.collateral_value, pool.margin_equity) == (Decimal("1497.5"), Decimal("1472.5"))


def test_only_a_reconciled_account_in_its_canonical_bytes_is_a_seed() -> None:
    held = account(VenueId.BINANCE)
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_ACCOUNT_REFUSED"):
        seed_text(held.model_copy(update={"reconciled": False}))
    text = seed_text(held)
    assert seed_account(text, VenueId.BINANCE) == held
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_TEXT_REFUSED"):
        seed_account(text, VenueId.BYBIT)  # another venue's key
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_TEXT_REFUSED"):
        seed_account(text.replace(",", ", ", 1), VenueId.BINANCE)  # not canonical
    with pytest.raises(RepositoryError, match="ACCOUNT_SEED_KEY_REFUSED"):
        seed_cursor_id("LIVE", VenueId.BINANCE)  # type: ignore[arg-type]


# --- the hand-off ---------------------------------------------------------------------------


def test_persist_only_hands_off_and_flush_makes_the_seed_durable(owner: WriterThread) -> None:
    failures: list[AccountSeedError] = []
    store = _store(owner, failures)
    held = account(VenueId.BYBIT)

    async def scenario() -> None:
        store.persist(LIVE, held)
        # Nothing has run on the writer yet: persist only scheduled the drain task.
        assert _read(owner, LIVE, VenueId.BYBIT) is None
        assert dict(store.pending) == {(VenueId.BYBIT, LIVE): held}
        assert store.durable(VenueId.BYBIT, LIVE) is None
        await store.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert store.durable(VenueId.BYBIT, LIVE) == held
        assert dict(store.pending) == {}
        await store.close(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    asyncio.run(scenario())
    assert _read(owner, LIVE, VenueId.BYBIT) == held
    assert failures == []


def test_only_the_newest_account_per_key_is_written(owner: WriterThread) -> None:
    failures: list[AccountSeedError] = []
    store = _store(owner, failures)
    accounts = [
        account(VenueId.OKX, as_of=NOW_UTC_NS + step * NS_PER_S, quantity=str(step + 1))
        for step in range(10)
    ]

    async def scenario() -> None:
        with WriterHold(owner) as hold:
            store.persist(LIVE, accounts[0])
            await _until(lambda: store._writing is not None)  # handed to the held writer
            for later in accounts[1:]:
                store.persist(LIVE, later)
            assert dict(store.pending) == {(VenueId.OKX, LIVE): accounts[-1]}
            store.persist(LIVE, accounts[3])  # older than the pending one: dropped
            assert dict(store.pending) == {(VenueId.OKX, LIVE): accounts[-1]}
            hold.release()
            await store.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    asyncio.run(scenario())
    assert _seed_actions(owner) == [INSERT_ACTION, REPLACE_ACTION]  # the first and the newest
    assert _read(owner, LIVE, VenueId.OKX) == accounts[-1]
    assert failures == []


def check_persist_never_blocks_the_loop(base: Path) -> None:
    """M21-BL: with the Store's writer held busy, ``persist`` returns at once and core's loop
    keeps running while the seed waits for the writer; the seed is durable once the writer is
    free. A persist that writes in place waits for the writer, and so does the loop. Each call
    opens a fresh core.db under ``base`` (a test's tmp_path: the Store refuses a database off a
    local disk, such as a container's overlay /tmp)."""
    with tempfile.TemporaryDirectory(dir=base) as name:
        owner = WriterThread(
            core_database_settings(Path(name), busy_timeout_ms=500), ManualClock(STEP_1B_NS)
        )
        try:
            asyncio.run(_persist_while_the_writer_is_held(owner))
        finally:
            owner.close()


async def _persist_while_the_writer_is_held(owner: WriterThread) -> None:
    failures: list[AccountSeedError] = []
    store = _store(owner, failures)
    held = account(VenueId.KRAKEN)
    clock = SystemClock()
    ticks = [0]

    async def heartbeat() -> None:
        while True:
            ticks[0] += 1
            await asyncio.sleep(0.005)

    beat = asyncio.create_task(heartbeat())
    try:
        with WriterHold(owner) as hold:
            started = clock.monotonic_ns()
            store.persist(LIVE, held)
            took = clock.monotonic_ns() - started
            assert took < PERSIST_BOUND_NS, f"persist waited {took} ns for the Store's writer"
            before = ticks[0]
            await asyncio.sleep(0.1)
            assert ticks[0] > before, "core's loop stood still while the seed waited"
            assert store.durable(VenueId.KRAKEN, LIVE) is None  # not committed while held
            hold.release()
        await store.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        beat.cancel()
    assert store.durable(VenueId.KRAKEN, LIVE) == held
    assert failures == []


def test_persist_never_blocks_the_loop(tmp_path: Path) -> None:
    check_persist_never_blocks_the_loop(tmp_path)


def test_flush_is_bounded_and_a_late_write_is_not_reported(owner: WriterThread) -> None:
    store = _store(owner, [])
    held = account(VenueId.BINANCE)

    async def scenario() -> None:
        with WriterHold(owner) as hold:
            store.persist(LIVE, held)
            with pytest.raises(AccountSeedError, match="ACCOUNT_SEED_FLUSH_TIMEOUT"):
                await store.flush(timeout_ms=FLUSH_BOUND_MS)
            assert store.durable(VenueId.BINANCE, LIVE) is None
            hold.release()
        await store.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    asyncio.run(scenario())
    assert store.durable(VenueId.BINANCE, LIVE) == held
    with pytest.raises(ValueError, match="native positive writer wait bound required"):
        asyncio.run(store.flush(timeout_ms=0))


@pytest.mark.parametrize("fault", ["writer_closed", "stored_row_damaged"])
def test_a_failed_write_is_latched_and_never_reported_durable(
    owner: WriterThread, fault: str
) -> None:
    """A write that did not commit (the writer gone; the stored seed changed behind its audited
    effect) latches the store FAILED: told once, never durable, never retried, never raised
    into the caller of persist."""
    failures: list[AccountSeedError] = []
    if fault == "writer_closed":
        owner.close()
        cause: type[BaseException] = WriterClosedError
    else:
        _write(owner, LIVE, account(VenueId.BYBIT))
        owner.call(
            lambda writer: writer.execute(
                "UPDATE exchange_cursor SET covered_until_ms=covered_until_ms+1 WHERE cursor_id=?",
                (seed_cursor_id(LIVE, VenueId.BYBIT),),
            )
        )
        cause = AuditIntegrityError
    store = _store(owner, failures)
    newer = account(VenueId.BYBIT, as_of=NOW_UTC_NS + NS_PER_S, quantity="0.5")
    newest = account(VenueId.BYBIT, as_of=NOW_UTC_NS + 2 * NS_PER_S, quantity="0.7")

    async def scenario() -> None:
        store.persist(LIVE, newer)
        with pytest.raises(AccountSeedError, match="ACCOUNT_SEED_WRITE_FAILED:BYBIT:LIVE"):
            await store.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        store.persist(LIVE, newest)  # still coalesced, never written, never raised into Recon
        await asyncio.sleep(0)
        with pytest.raises(AccountSeedError, match="ACCOUNT_SEED_WRITE_FAILED"):
            await store.close(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    asyncio.run(scenario())
    assert len(failures) == 1  # told once
    assert type(failures[0].__cause__) is cause
    assert store.failure is failures[0]
    assert dict(store.pending) == {(VenueId.BYBIT, LIVE): newest}  # not durable
    assert store.durable(VenueId.BYBIT, LIVE) is None


def test_a_persist_after_close_is_a_failure_never_dropped(owner: WriterThread) -> None:
    failures: list[AccountSeedError] = []
    store = _store(owner, failures)

    async def scenario() -> None:
        await store.close(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        store.persist(LIVE, account(VenueId.OKX))

    asyncio.run(scenario())
    assert [str(failure) for failure in failures] == ["ACCOUNT_SEED_CLOSED:OKX:LIVE"]
    assert _read(owner, LIVE, VenueId.OKX) is None


def test_a_book_outside_the_kept_books_is_not_kept_and_wiring_errors_are_refused(
    owner: WriterThread,
) -> None:
    store = _store(owner, [])
    held = account(VenueId.BINANCE)

    async def scenario() -> None:
        store.persist(RiskBook.SIMULATION, held)  # an account that does not outlive the process
        assert dict(store.pending) == {}
        with pytest.raises(ValueError, match="ACCOUNT_SEED_REFUSED"):
            store.persist(LIVE, held.model_copy(update={"reconciled": False}))
        store.persist(LIVE, held)
        await store.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    asyncio.run(scenario())
    assert _read(owner, RiskBook.SIMULATION, VenueId.BINANCE) is None
    with pytest.raises(ValueError, match="ACCOUNT_SEED_LOOP_REQUIRED"):
        store.persist(LIVE, held)  # outside core's loop
    with pytest.raises(ValueError, match="ACCOUNT_SEED_LOOP_REFUSED"):
        asyncio.run(_persist(store, held))  # another loop than the first persist's
    with pytest.raises(ValueError, match="ACCOUNT_SEED_BOOKS_REFUSED"):
        AccountSeedStore(owner, books=frozenset(), on_failure=_ignore)
    with pytest.raises(TypeError, match="ACCOUNT_SEED_FAILURE_PORT_REQUIRED"):
        AccountSeedStore(owner, books=frozenset({LIVE}), on_failure=None)  # type: ignore[arg-type]


def _ignore(_failure: AccountSeedError) -> None:
    return None


async def _persist(store: AccountSeedStore, held: AccountState) -> None:
    store.persist(LIVE, held)


def test_load_returns_every_stored_seed_and_an_older_account_never_overwrites_it(
    owner: WriterThread,
) -> None:
    for venue in VENUES:
        _write(owner, LIVE, account(venue, as_of=NOW_UTC_NS + NS_PER_S))
    _write(owner, PAPER, BINANCE_WITH_ENTRY)
    store = _store(owner, [], LIVE, PAPER)

    async def scenario() -> dict[VenueId, dict[RiskBook, AccountState]]:
        seeded = await store.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        store.persist(LIVE, account(VenueId.OKX))  # older than the loaded seed: dropped
        assert dict(store.pending) == {}
        await store.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        return seeded

    seeded = asyncio.run(scenario())
    expected: dict[VenueId, dict[RiskBook, AccountState]] = {
        venue: {LIVE: account(venue, as_of=NOW_UTC_NS + NS_PER_S)} for venue in VENUES
    }
    expected[VenueId.BINANCE][PAPER] = BINANCE_WITH_ENTRY
    assert seeded == expected
    for venue in VENUES:
        assert store.durable(venue, LIVE) == seeded[venue][LIVE]
    assert _seed_actions(owner) == [INSERT_ACTION] * 5


class SlowWriter:
    """A stand-in for the Store's writer whose every read takes ``SLOW_READ_S`` and finds the
    venue's account (the subject is the load's deadline, not the Store)."""

    def __init__(self) -> None:
        self.clock = ManualClock(STEP_1B_NS)
        self.reads = 0

    async def run(self, operation: partial[AccountState | None]) -> AccountState | None:
        self.reads += 1
        await asyncio.sleep(SLOW_READ_S)
        return account(operation.keywords["venue"])


def test_one_deadline_bounds_the_whole_load() -> None:
    """``timeout_ms`` bounds the whole load, not each read: four reads of ``SLOW_READ_S`` each
    pass ``LOAD_BOUND_MS`` one by one, never together. A load past its deadline fails closed
    before its last read and records no seed committed."""
    slow = SlowWriter()
    store = AccountSeedStore(
        cast("WriterThread", slow), books=frozenset({LIVE}), on_failure=_ignore
    )
    with pytest.raises(AccountSeedError, match="ACCOUNT_SEED_READ_TIMEOUT:"):
        asyncio.run(store.load(VENUES, timeout_ms=LOAD_BOUND_MS))
    assert slow.reads < len(VENUES)
    assert all(store.durable(venue, LIVE) is None for venue in VENUES)


# --- the read paths at production size -------------------------------------------------------


def _history(writer: WriterConnection, clock: SystemClock, start: int, stop: int) -> None:
    """Revisions ``start`` to ``stop`` of every (book, venue) seed and as many other cursors,
    staged in ONE transaction."""
    context = AuditContext("SYSTEM", "test.seed.history", LIVE)
    with writer.transaction():
        for revision in range(start, stop):
            for book in RiskBook:
                for venue in VENUES:
                    held = account(
                        venue, as_of=NOW_UTC_NS + revision * NS_PER_S, quantity=str(revision + 1)
                    )
                    stage_seed(writer, clock, book, held)
        for index in range(start * OTHER_CURSORS // REVISIONS, stop * OTHER_CURSORS // REVISIONS):
            row = ExchangeCursorRow(
                cursor_id=f"TRADES:{index}",
                book=LIVE,
                venue_id=VenueId.BINANCE,
                venue=SEGMENTS_OF[VenueId.BINANCE][0],
                symbol=f"SYM{index}USDT",
                kind="TRADES",
                cursor_value=str(index),
                revision=1,
                ts_utc_ns=now(clock),
            )
            payload = {
                "table": "exchange_cursor",
                "key": [row.cursor_id],
                "after": record_plain(row),
                "effect_hash": effect_hash(row),
            }
            head = Audit(writer, clock).append_pending("ROW_INSERT", payload, context)
            insert_pending(writer, row, head.sequence)


def _count(writer: WriterConnection, sql: str, values: tuple[str, ...] = ()) -> int:
    count = writer.query(sql, values)[0][0]
    assert type(count) is int
    return count


def _cold_ownership_scan(
    writer: WriterConnection, clock: SystemClock
) -> tuple[tuple[object, ...], tuple[tuple[str, int], ...]]:
    """The book-wide audit scan of the ownership read (``execution._ownership_history``) on a
    writer that has not scanned yet, as the first ownership read after a start: every audit row
    of the LIVE book, the seeds' included, is read and its payload parsed."""
    with writer.transaction():
        positions = execution_repository._ownership_rows(
            writer,
            PositionRow,
            "SELECT book,venue_id,venue,symbol FROM position WHERE book=? "
            "ORDER BY venue_id,venue,symbol",
            LIVE,
            clock,
        )
        return execution_repository._ownership_history(writer, LIVE, clock, (), (), positions)


def test_the_seed_read_path_at_production_size_with_a_real_clock(data_dir: Path) -> None:
    """Sixteen seeds (every book of every venue) after ``REVISIONS`` revisions each, beside
    ``OTHER_CURSORS`` other cursors: the start reads each seed by key and verifies it against its
    audit row, so loading all sixteen stays far below a second on the host clock. Every seed
    write also leaves one audit row of its book, which the ownership read's book-wide scan walks:
    after a restart that scan, cold, over this history stays linear (``SCAN_BOUND_NS``)."""
    clock = SystemClock()
    owner = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        step = BATCH // (len(RiskBook) * len(VENUES))
        for start in range(0, REVISIONS, step):
            owner.call(
                partial(_history, clock=clock, start=start, stop=min(start + step, REVISIONS))
            )
        count = owner.call(partial(_count, sql="SELECT COUNT(*) FROM audit_log"))
        assert count >= REVISIONS * len(RiskBook) * len(VENUES) + OTHER_CURSORS
        store = AccountSeedStore(owner, books=frozenset(RiskBook), on_failure=_ignore)
        began = clock.monotonic_ns()
        seeded = asyncio.run(store.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS))
        took = clock.monotonic_ns() - began
    finally:
        owner.close()
    assert took < READ_BOUND_NS, f"loading the seeds took {took} ns"
    last = REVISIONS - 1
    for venue in VENUES:
        expected = account(venue, as_of=NOW_UTC_NS + last * NS_PER_S, quantity=str(last + 1))
        assert seeded[venue] == dict.fromkeys(RiskBook, expected)
        assert seeded[venue][LIVE].positions[0].quantity == Decimal(last + 1)
    restarted = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        seeds = restarted.call(
            partial(
                _count,
                sql="SELECT COUNT(*) FROM audit_log WHERE book=? AND action IN (?,?)",
                values=(LIVE.value, INSERT_ACTION, REPLACE_ACTION),
            )
        )
        began = clock.monotonic_ns()
        scanned = restarted.call(partial(_cold_ownership_scan, clock=clock))
        scan_took = clock.monotonic_ns() - began
    finally:
        restarted.close()
    assert seeds == REVISIONS * len(VENUES)
    assert scanned == ((), ())  # no order or position history: every seed row parsed, skipped
    assert scan_took < SCAN_BOUND_NS, f"the cold ownership scan took {scan_took} ns"
