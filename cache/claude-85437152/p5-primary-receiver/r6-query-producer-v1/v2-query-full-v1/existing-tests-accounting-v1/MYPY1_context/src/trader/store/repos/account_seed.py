"""MV21 / rule MV-0: the durable seed, each venue's last RECONCILED account across a restart.

Owner documents: .cache/mv-design/PLAN.md rule MV-0 (lines 351-355: a stale or UNKNOWN venue
"still counts its exposure in full, at the last reconciled quantities") and task MV21 (lines
1632-1657: mutation M21-3 "an UNKNOWN venue's exposure dropped"; "Venue I/O never blocks core's
loop"; "kill -9 at each state"); design note .cache/mv-impl/MV21/SEED-DESIGN.md.

The registry's ``RetainedAccountReader`` keeps each venue's newest reconciled ``AccountState`` per
book; this module keeps the newest COMMITTED one DURABLE, so a venue that is UNKNOWN at the next
start (kill -9 included) still counts its exposure in full at the quantities of its last
committed reconciled account. Residual window: an account handed to ``persist`` but not yet
committed when the process dies (pending, or its write in flight) is lost, and the restart serves
the previous committed one. If that lost account was the first FULL read to show a newly opened
or increased position, an UNKNOWN venue counts the older quantities after the restart until its
first FULL read: for that window it is the M21-3 outcome. The non-blocking hand-off the plan
requires ("Venue I/O never blocks core's loop") makes the window inherent; it lasts one writer
latency (one write in flight and one pending account per key), and an orderly stop closes it
(``close`` flushes). This store does not cover it (design note, section 5).

Home, without a migration: ONE ``exchange_cursor`` row per (book, venue) (0001_core.sql).
``cursor_id`` is ``RECONCILED_ACCOUNT:<book>:<venue>`` (the primary key, so the start reads each
seed by key whatever the history), ``kind`` names the FORMAT of ``cursor_value``
(``RECONCILED_ACCOUNT_V1``), ``symbol`` is NULL (an account is not per symbol), ``venue`` is the
venue's first listing segment (an account spans all of them; the column only satisfies the row's
segment check), ``cursor_value`` is the canonical JSON of the WHOLE account (pools, positions,
working entries, modes, settlement pool) and ``covered_until_ms`` the exchange moment it covers.
A newer account REPLACES the row (revision CAS), so the table keeps one row per key.
``exchange_cursor`` is a generic observation table with no dedicated writer
(``base.GENERIC_WRITE_TABLES``); every write checks that it still is. The ``account_snapshot`` and
``position`` tables cannot hold a seed: both are LIVE-only, and neither holds working entries,
account modes, the Kraken settlement pool or the reconciled flag (the design note, section 2).

Format: a V1 text loads only when it re-encodes to the same bytes under the current
``AccountState``, and the golden V1 texts (tests/unit/store/data/account_seed_v1.json) must keep
loading byte for byte. A change of how ``AccountState`` or its rows serialize therefore needs an
audited seed migration in the same change: a new ``kind`` and a decoder in ``_FORMATS`` for every
older kind still stored (the next ``persist`` replaces the row with the new kind). A stored seed of
a kind this source does not know is refused (``ACCOUNT_SEED_FORMAT_UNKNOWN``), as a damaged one is.

Every write is audit-before-effect in ONE FULL transaction (``insert_pending`` /
``replace_pending``); every read verifies the row against its audited effect hash
(``load_row``), so a damaged seed is refused, never served: the start fails closed (HALTED).
The operator recovery is the one the architecture names for any damaged Store row (AR-FM-07
"restore last verified backup", run while core is stopped, SW-5 ``ctl restore``; that tool is
not built yet), after which the venue's next FULL read writes a fresh seed. This module adds no
other way to discard a seed.

``AccountSeedStore`` is the service's port pair: ``load`` gives ``VenueSpec.seed`` at start and
``persist`` is ``VenueSpec.persist``. ``persist`` is called synchronously from the E13 projection
on core's loop; it only HANDS the account OFF: it never touches SQLite and never waits. One
drain task writes through ``WriterThread.run`` (the Store's ONE writer thread, where the FULL
commit happens) one key at a time; accounts that arrive meanwhile replace the pending one of
their key (coalescing), so only the newest account per (venue, book) is ever written. A failed
write is never taken for a success: the store latches FAILED, the account stays pending (not
durable), ``on_failure`` is told once, and ``flush`` / ``close`` raise ``AccountSeedError``
(fail closed: the service maps it to HALTED, as every Store refusal). ``persist`` never raises
for a reconciled ``AccountState`` on core's loop (a failed write latches instead); a wiring fault
raises ``ValueError`` into its caller (``persist``'s docstring).
"""

from __future__ import annotations

import asyncio
from functools import partial
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from trader.store.audit_db import AuditContext, now
from trader.store.audit_db import AuditLog as Audit
from trader.store.repos.base import (
    RepositoryConflictError,
    RepositoryError,
    effect_hash,
    generic_table,
    insert_pending,
    load_row,
    record_plain,
    replace_pending,
)
from trader.store.repos.models import ExchangeCursorRow
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json
from trader_domain.venues import SEGMENTS_OF, VenueId

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock

SEED_KEY: Final = "RECONCILED_ACCOUNT"
"""The namespace of the seed rows in ``exchange_cursor``: the prefix of every seed ``cursor_id``
and of every seed ``kind`` (a cursor reader of that table filters by ``kind``)."""
SEED_KIND: Final = "RECONCILED_ACCOUNT_V1"
"""The ``exchange_cursor.kind`` of a seed row this source writes: the format version of its
``cursor_value`` (module docstring, "Format")."""
SEED_COMPONENT: Final = "recon.account_seed"
"""The audit component of every seed write."""
INSERT_ACTION: Final = "ACCOUNT_SEED_INSERT"
REPLACE_ACTION: Final = "ACCOUNT_SEED_REPLACE"
DRAIN_TASK: Final = "mv21-account-seed-drain"
"""The name of the one task that hands pending seeds to the Store's writer."""

type SeedKey = tuple[VenueId, RiskBook]


class AccountSeedError(RuntimeError):
    """A seed was not made durable, or could not be read back: never reported as a success."""


# --- the row ------------------------------------------------------------------------------------


def seed_cursor_id(book: RiskBook, venue: VenueId) -> str:
    """The primary key of the (book, venue) seed row."""
    if type(book) is not RiskBook or type(venue) is not VenueId:
        raise RepositoryError("ACCOUNT_SEED_KEY_REFUSED")
    return f"{SEED_KEY}:{book.value}:{venue.value}"


def seed_account(text: str, venue: VenueId) -> AccountState:
    """The reconciled account of ``venue`` stored as the V1 ``text``; the text must be its
    canonical JSON exactly (one encoder: ``risk_records.canonical_json``)."""
    if type(text) is not str:
        raise RepositoryError("ACCOUNT_SEED_TEXT_REFUSED")
    try:
        account = AccountState.model_validate(loads_strict(text.encode("ascii")))
        canonical = canonical_json(account)
    except (UnicodeEncodeError, ValueError, TypeError) as error:
        raise RepositoryError("ACCOUNT_SEED_TEXT_REFUSED") from error
    if canonical != text or account.venue_id is not venue or not account.reconciled:
        raise RepositoryError("ACCOUNT_SEED_TEXT_REFUSED")
    return account


def seed_text(account: AccountState) -> str:
    """The canonical JSON of a reconciled account, checked to read back to the same bytes."""
    if type(account) is not AccountState or not account.reconciled:
        raise RepositoryError("ACCOUNT_SEED_ACCOUNT_REFUSED")
    try:
        text = canonical_json(account)
    except (ValueError, TypeError) as error:
        raise RepositoryError("ACCOUNT_SEED_ACCOUNT_REFUSED") from error
    seed_account(text, account.venue_id)
    return text


_FORMATS: Final[Mapping[str, Callable[[str, VenueId], AccountState]]] = MappingProxyType(
    {SEED_KIND: seed_account}
)
"""The decoder of every seed ``kind`` this source reads. A format change adds its kind here and
keeps a decoder for every older kind still stored (the audited seed migration)."""


def _seed_row(
    book: RiskBook, account: AccountState, text: str, *, revision: int, ts_utc_ns: int
) -> ExchangeCursorRow:
    venue = account.venue_id
    return ExchangeCursorRow(
        cursor_id=seed_cursor_id(book, venue),
        book=book,
        venue_id=venue,
        venue=SEGMENTS_OF[venue][0],
        symbol=None,
        kind=SEED_KIND,
        cursor_value=text,
        covered_until_ms=account.as_of_utc_ns // NS_PER_MS,
        revision=revision,
        ts_utc_ns=ts_utc_ns,
    )


def _stored(row: ExchangeCursorRow, book: RiskBook, venue: VenueId) -> AccountState:
    """The account of a stored seed row, every column checked against its key and decoded by
    the decoder of its format (``kind``)."""
    if (
        not row.kind.startswith(SEED_KEY)
        or row.book is not book
        or row.venue_id is not venue
        or row.venue is not SEGMENTS_OF[venue][0]
        or row.symbol is not None
    ):
        raise RepositoryError("ACCOUNT_SEED_ROW_REFUSED")
    decode = _FORMATS.get(row.kind)
    if decode is None:
        raise RepositoryError("ACCOUNT_SEED_FORMAT_UNKNOWN")
    account = decode(row.cursor_value, venue)
    if row.covered_until_ms != account.as_of_utc_ns // NS_PER_MS:
        raise RepositoryError("ACCOUNT_SEED_ROW_REFUSED")
    return account


# --- the writer's and the reader's operations ---------------------------------------------------


def stage_seed(
    writer: WriterConnection, clock: Clock, book: RiskBook, account: AccountState
) -> bool:
    """Store ``account`` as the seed of (``book``, its venue) inside the CALLER's transaction.

    True when the row was inserted or replaced, False when the stored seed already holds these
    exact bytes. An account OLDER than the stored one is refused
    (``ACCOUNT_SEED_OLDER_THAN_STORED``): a seed never goes back in time."""
    if type(book) is not RiskBook:
        raise RepositoryError("ACCOUNT_SEED_KEY_REFUSED")
    text = seed_text(account)
    venue = account.venue_id
    key = (seed_cursor_id(book, venue),)
    context = AuditContext("SYSTEM", SEED_COMPONENT, book)
    prior = load_row(writer, ExchangeCursorRow, key, clock)
    if prior is None:
        row = _seed_row(book, account, text, revision=1, ts_utc_ns=now(clock))
        table, _primary, _append_only = generic_table(row)
        payload: dict[str, object] = {
            "table": table,
            "key": key,
            "after": record_plain(row),
            "effect_hash": effect_hash(row),
        }
        head = Audit(writer, clock).append_pending(INSERT_ACTION, payload, context)
        insert_pending(writer, row, head.sequence)
        return True
    stored = _stored(prior, book, venue)
    if prior.cursor_value == text:
        return False
    if stored.as_of_utc_ns > account.as_of_utc_ns:
        raise RepositoryConflictError("ACCOUNT_SEED_OLDER_THAN_STORED")
    row = _seed_row(book, account, text, revision=prior.revision + 1, ts_utc_ns=now(clock))
    generic_table(row)
    replace_pending(writer, row, prior, clock, context, REPLACE_ACTION)
    return True


def write_seed(
    writer: WriterConnection, clock: Clock, book: RiskBook, account: AccountState
) -> bool:
    """``stage_seed`` in its own FULL transaction (a failure rolls it back whole)."""
    with writer.transaction():
        return stage_seed(writer, clock, book, account)


def read_seed(
    handle: WriterConnection | ReaderConnection, clock: Clock, book: RiskBook, venue: VenueId
) -> AccountState | None:
    """The stored seed of (``book``, ``venue``), verified against its audited effect; None when
    none was ever stored."""
    row = load_row(handle, ExchangeCursorRow, (seed_cursor_id(book, venue),), clock)
    return None if row is None else _stored(row, book, venue)


# --- the service's ports ------------------------------------------------------------------------


def _bound_s(timeout_ms: int) -> float:
    if type(timeout_ms) is not int or timeout_ms <= 0:
        raise ValueError("native positive writer wait bound required")
    return timeout_ms / 1000


class AccountSeedStore:
    """``load`` (the seeds at start) and ``persist`` (every newer reconciled account) of the
    venues' ``RetainedAccountReader`` over the Store's single writer (module docstring).

    ``books`` are the books whose accounts outlive the process (the start's durable books); an
    account of another book is not kept. ``on_failure`` is REQUIRED: it is told, once, that a
    seed could not be made durable (the service halts, as for every Store refusal); it must not
    raise (a raise is noted on the failure and ignored). It may run synchronously inside
    ``persist``, so inside Recon's projection: it must only latch or schedule the halt, never
    call back into Recon or VenueStart."""

    def __init__(
        self,
        owner: WriterThread,
        *,
        books: frozenset[RiskBook],
        on_failure: Callable[[AccountSeedError], None],
    ) -> None:
        if (
            type(books) is not frozenset
            or not books
            or any(type(book) is not RiskBook for book in books)
        ):
            raise ValueError("ACCOUNT_SEED_BOOKS_REFUSED")
        if not callable(on_failure):
            raise TypeError("ACCOUNT_SEED_FAILURE_PORT_REQUIRED")
        self._owner = owner
        self._books = books
        self._on_failure = on_failure
        self._pending: dict[SeedKey, AccountState] = {}
        self._writing: tuple[SeedKey, AccountState] | None = None
        self._committed: dict[SeedKey, AccountState] = {}
        self._task: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._failure: AccountSeedError | None = None
        self._closed = False

    @property
    def books(self) -> frozenset[RiskBook]:
        return self._books

    @property
    def failure(self) -> AccountSeedError | None:
        """The latched failure; None while every handed-off seed was written or is pending."""
        return self._failure

    @property
    def pending(self) -> Mapping[SeedKey, AccountState]:
        """The accounts handed off and not (yet) durable, newest per key."""
        return MappingProxyType(dict(self._pending))

    def durable(self, venue: VenueId, book: RiskBook) -> AccountState | None:
        """The newest account of (venue, book) known committed (loaded or written)."""
        return self._committed.get((venue, book))

    async def load(
        self, venues: Iterable[VenueId], *, timeout_ms: int
    ) -> dict[VenueId, dict[RiskBook, AccountState]]:
        """The stored seed of every (venue, book of ``books``), read by key on the writer thread
        before the registry is built: ``{venue: {book: account}}`` for ``VenueSpec.seed``. ONE
        deadline, ``timeout_ms``, bounds the whole load (every read of it), not each read. A
        missing row is no seed; a row that cannot be read, decoded or verified, or a load past
        its deadline, fails the start closed (``AccountSeedError``), never "no seed", and then
        no seed is recorded committed."""
        bound_s = _bound_s(timeout_ms)
        keys: list[SeedKey] = []
        for venue in venues:
            if type(venue) is not VenueId:
                raise ValueError("ACCOUNT_SEED_VENUE_REFUSED")
            keys += [(venue, book) for book in sorted(self._books)]
        found: dict[VenueId, dict[RiskBook, AccountState]] = {}
        where = "NONE"
        try:
            async with asyncio.timeout(bound_s):
                for venue, book in keys:
                    where = f"{venue.value}:{book.value}"
                    account = await self._read(venue, book)
                    if account is None:
                        continue
                    found.setdefault(venue, {})[book] = account
        except TimeoutError:
            raise AccountSeedError(f"ACCOUNT_SEED_READ_TIMEOUT:{where}") from None
        for venue, accounts in found.items():
            for book, account in accounts.items():
                self._committed[(venue, book)] = account
        return found

    async def _read(self, venue: VenueId, book: RiskBook) -> AccountState | None:
        operation = partial(read_seed, clock=self._owner.clock, book=book, venue=venue)
        try:
            return await self._owner.run(operation)
        except Exception as error:
            raise AccountSeedError(
                f"ACCOUNT_SEED_READ_FAILED:{venue.value}:{book.value}"
            ) from error

    def persist(self, book: RiskBook, account: AccountState) -> None:
        """The ``VenueSpec.persist`` port, on core's loop: hand the account off, never write or
        wait here. An account older than the newest one held for its key is dropped (the reader
        never sends one); a newer one replaces the pending one (coalescing).

        It never raises for a reconciled ``AccountState`` on core's loop: a failed write latches
        the store FAILED, and a persist after ``close`` is a failure (``on_failure``), never a
        raise. A WIRING fault raises ``ValueError`` into its caller (Recon's projection, after the
        reader retained the account): an argument that is not a ``RiskBook`` / ``AccountState``
        or an unreconciled account (``ACCOUNT_SEED_REFUSED``), no running loop
        (``ACCOUNT_SEED_LOOP_REQUIRED``), or a loop other than the first persist's
        (``ACCOUNT_SEED_LOOP_REFUSED``). A correctly wired ``RetainedAccountReader`` sends none
        of these."""
        if (
            type(book) is not RiskBook
            or type(account) is not AccountState
            or not account.reconciled
        ):
            raise ValueError("ACCOUNT_SEED_REFUSED")
        if book not in self._books:
            return
        loop = self._running_loop()
        key = (account.venue_id, book)
        if self._closed:
            self._fail(AccountSeedError(f"ACCOUNT_SEED_CLOSED:{key[0].value}:{book.value}"))
            return
        newest = self._newest(key)
        if newest is not None and newest.as_of_utc_ns > account.as_of_utc_ns:
            return
        self._pending[key] = account
        if self._task is None and self._failure is None:
            self._task = loop.create_task(self._drain(), name=DRAIN_TASK)

    async def flush(self, *, timeout_ms: int) -> None:
        """Wait (bounded) until every handed-off seed is durable; raise ``AccountSeedError`` when
        one is not (a failure, or the bound ran out: a late commit is not reported)."""
        bound_s = _bound_s(timeout_ms)
        try:
            async with asyncio.timeout(bound_s):
                while (task := self._task) is not None:
                    await asyncio.wait({task})
        except TimeoutError:
            raise AccountSeedError("ACCOUNT_SEED_FLUSH_TIMEOUT") from None
        if self._failure is not None:
            raise AccountSeedError(str(self._failure)) from self._failure
        if self._pending:
            raise AccountSeedError("ACCOUNT_SEED_NOT_WRITTEN")

    async def close(self, *, timeout_ms: int) -> None:
        """``flush``, then refuse every later ``persist`` (a late one is a failure, never
        dropped silently)."""
        try:
            await self.flush(timeout_ms=timeout_ms)
        finally:
            self._closed = True

    def _running_loop(self) -> asyncio.AbstractEventLoop:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            raise ValueError("ACCOUNT_SEED_LOOP_REQUIRED") from None
        if self._loop is None:
            self._loop = loop
        elif loop is not self._loop:
            raise ValueError("ACCOUNT_SEED_LOOP_REFUSED")
        return loop

    def _newest(self, key: SeedKey) -> AccountState | None:
        if key in self._pending:
            return self._pending[key]
        if self._writing is not None and self._writing[0] == key:
            return self._writing[1]
        return self._committed.get(key)

    async def _drain(self) -> None:
        """The one hand-off task: write the pending seeds, one key at a time, on the Store's
        writer thread, until none is pending or a write failed."""
        try:
            while self._pending and self._failure is None:
                key = next(iter(self._pending))
                account = self._pending.pop(key)
                self._writing = (key, account)
                operation = partial(
                    write_seed, clock=self._owner.clock, book=key[1], account=account
                )
                try:
                    await self._owner.run(operation)
                except asyncio.CancelledError as error:
                    self._lost(key, account, error)
                    raise
                except Exception as error:  # noqa: BLE001 - every failed write latches FAILED
                    self._lost(key, account, error)
                    return
                finally:
                    self._writing = None
                self._committed[key] = account
        finally:
            self._task = None

    def _lost(self, key: SeedKey, account: AccountState, error: BaseException) -> None:
        """A write that did not commit: the account stays pending (unless a newer one is) and the
        store latches FAILED."""
        self._pending.setdefault(key, account)
        venue, book = key
        failure = AccountSeedError(f"ACCOUNT_SEED_WRITE_FAILED:{venue.value}:{book.value}")
        failure.__cause__ = error
        self._fail(failure)

    def _fail(self, failure: AccountSeedError) -> None:
        if self._failure is not None:
            return
        self._failure = failure
        try:
            self._on_failure(failure)
        except Exception as error:  # noqa: BLE001 - the failure stays latched whatever the port does
            failure.add_note(f"on_failure raised {type(error).__name__}")
