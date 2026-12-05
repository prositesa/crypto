"""Actual temporary market metadata lifetimes; no Root, financial or native-release grant."""

from __future__ import annotations

import os
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from types import CodeType
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store import DatabaseSettings, Store, SynchronousMode
from trader.store.connection import ReaderConnection, WriterConnection
from trader.store.errors import ReadOnlyViolationError, WriterLockHeldError
from trader.store.market_schema import MarketSchemaError, MarketSchemaOwner
from trader.store.migrate import (
    MigrationError,
    SchemaFact,
    SchemaKind,
    migrate,
    migration,
    observe_schema,
    schema_digest,
)
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from datetime import datetime
    from pathlib import Path
    from types import FrameType

    from trader_domain.clock import ManualClock

_CONTROL_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_unopened_and_closed_market_getter_never_creates_or_provisions_a_file(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert not market_settings.path.exists()
    try:
        assert owner.schema_fact() is None
        assert not market_settings.path.exists()
    finally:
        owner.close()
    assert owner.closed
    assert owner.schema_fact() is None
    assert not market_settings.path.exists()
    with pytest.raises(MarketSchemaError, match="UNAVAILABLE"):
        owner.open(wait_for_dead_holder=True)


def test_genuine_market_full_provision_reopens_normal_and_returns_fresh_readonly_schema(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    opened: list[tuple[SynchronousMode, int]] = []
    pragmas: list[object] = []
    original_profile = threading.getprofile()
    opening = vars(WriterConnection)["open"].__func__.__code__
    main_thread = threading.get_ident()

    def observe(frame: FrameType, event: str, argument: object) -> None:
        if (
            event == "return"
            and frame.f_code is opening
            and type(argument) is WriterConnection
            and argument.settings.path == market_settings.path
        ):
            opened.append((argument.settings.synchronous, threading.get_ident()))
            # Read both genuine handles on their owning thread, after original open returns.
            pragmas.append(argument.query("PRAGMA synchronous"))

    threading.setprofile(observe)
    try:
        with MarketSchemaOwner(
            market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        ) as owner:
            first = owner.open(wait_for_dead_holder=True)
            assert type(first) is SchemaFact
            assert first.database_name == "market.db"
            assert first.version == migration(SchemaKind.MARKET).version
            assert first.checksum == migration(SchemaKind.MARKET).checksum
            normal_store, normal_writer = owner._store, owner._writer
            clock.step_utc_ns(17)
            fresh = owner.schema_fact()
            assert fresh is not None
            assert fresh.observed_utc_ns == first.observed_utc_ns + 17
            assert fresh.schema_sha256 == first.schema_sha256
            assert owner.open(wait_for_dead_holder=True) == fresh
            assert owner._store is normal_store
            assert owner._writer is normal_writer
            with Store(clock) as reader_store:
                reader = reader_store.open_reader(market_settings)
                with reader.snapshot(lambda: None):
                    assert observe_schema(reader, clock) == fresh
                with pytest.raises(ReadOnlyViolationError):
                    reader.query("DELETE FROM schema_migrations")
    finally:
        threading.setprofile(original_profile)
    assert [mode for mode, _thread in opened] == [SynchronousMode.FULL, SynchronousMode.NORMAL]
    assert all(thread != main_thread for _mode, thread in opened)
    assert [(1,)] in pragmas
    assert [(2,)] in pragmas
    assert pragmas == [[(2,)], [(1,)]]
    assert owner.closed
    assert all(not thread.is_alive() for thread in owner._executor._threads)


@pytest.mark.parametrize("budget", [True, 0, -1, 500.0, "500", None])
def test_market_owner_refuses_non_native_or_non_positive_wait_before_any_store(
    market_settings: DatabaseSettings, clock: ManualClock, budget: object
) -> None:
    with pytest.raises(MarketSchemaError, match="WAIT_BUDGET"):
        MarketSchemaOwner(market_settings, clock, wait_timeout_ms=cast("int", budget))
    assert not market_settings.path.exists()


@pytest.mark.parametrize(
    ("basename", "mode"),
    [
        ("core.db", SynchronousMode.NORMAL),
        ("paper.db", SynchronousMode.NORMAL),
        ("other.db", SynchronousMode.NORMAL),
        ("market.db", SynchronousMode.FULL),
    ],
)
def test_market_owner_keeps_exact_native_normal_market_settings(
    data_dir: Path, clock: ManualClock, basename: str, mode: SynchronousMode
) -> None:
    settings = DatabaseSettings(path=data_dir / basename, synchronous=mode)
    with pytest.raises(MarketSchemaError, match="MARKET_NORMAL"):
        MarketSchemaOwner(settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert list(data_dir.iterdir()) == []


@pytest.mark.parametrize("wait", [False, None, 1, "true"])
def test_market_startup_requires_original_recovery_wait_then_genuine_restoration(
    market_settings: DatabaseSettings, clock: ManualClock, wait: object
) -> None:
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as owner:
        with pytest.raises(MarketSchemaError, match="RECOVERY_WAIT"):
            owner.open(wait_for_dead_holder=cast("bool", wait))
        assert owner.schema_fact() is None
        assert not market_settings.path.exists()
        assert owner.open(wait_for_dead_holder=True).database_name == "market.db"


def test_market_nonempty_unversioned_rows_survive_refused_startup_without_adoption(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    full = market_settings.model_copy(update={"synchronous": SynchronousMode.FULL})
    with Store(clock) as original:
        writer = original.open_writer(full)
        writer.execute("CREATE TABLE retained_fact(value TEXT) STRICT")
        writer.execute("INSERT INTO retained_fact(value) VALUES('retained')")
        before = schema_digest(writer)
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as owner:
        with pytest.raises(MigrationError, match="UNVERSIONED_NONEMPTY"):
            owner.open(wait_for_dead_holder=True)
        assert owner.schema_fact() is None
    with Store(clock) as original:
        writer = original.open_writer(full)
        assert writer.query("SELECT value FROM retained_fact") == [("retained",)]
        assert schema_digest(writer) == before
        assert writer.query("SELECT name FROM sqlite_schema WHERE name='schema_migrations'") == []


def test_market_normal_writer_cannot_run_durable_migration_before_explicit_full_startup(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    with Store(clock) as original:
        writer = original.open_writer(market_settings)
        with pytest.raises(MigrationError, match="FULL_WRITER"):
            migrate(writer, clock)
        assert writer.query("SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'") == []
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as owner:
        assert owner.open(wait_for_dead_holder=True).version == migration(SchemaKind.MARKET).version


def test_market_normal_lifetime_holds_original_single_writer_lock(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as owner:
        first = owner.open(wait_for_dead_holder=True)
        with Store(clock) as second, pytest.raises(WriterLockHeldError):
            second.open_writer(market_settings)
        assert owner.schema_fact() == first


@pytest.mark.parametrize(
    "damage", ["newer", "checksum", "empty-ledger", "extra-strict", "missing-trigger"]
)
def test_actual_native_market_history_and_registered_layout_refuse_tampering(
    market_settings: DatabaseSettings, clock: ManualClock, damage: str
) -> None:
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as healthy:
        assert healthy.open(wait_for_dead_holder=True).database_name == "market.db"
    full = market_settings.model_copy(update={"synchronous": SynchronousMode.FULL})
    with Store(clock) as original:
        writer = original.open_writer(full)
        writer.execute("DROP TRIGGER schema_migrations_no_update")
        if damage == "newer":
            writer.execute("UPDATE schema_migrations SET version=999")
        elif damage == "checksum":
            writer.execute("UPDATE schema_migrations SET checksum=?", ("0" * 64,))
        elif damage == "empty-ledger":
            writer.execute("DROP TRIGGER schema_migrations_no_delete")
            writer.execute("DELETE FROM schema_migrations")
        else:
            if damage == "extra-strict":
                writer.execute("CREATE TABLE foreign_metadata(value TEXT) STRICT")
            else:
                writer.execute("DROP TRIGGER schema_migrations_no_delete")
            writer.execute("UPDATE schema_migrations SET schema_sha256=?", (schema_digest(writer),))
            # The old E4 DATA fact alone does not qualify the actual market owner's known layout.
            assert observe_schema(writer, clock) is not None
        before = schema_digest(writer)
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as refused:
        with pytest.raises((MigrationError, MarketSchemaError)):
            refused.open(wait_for_dead_holder=True)
        assert refused.schema_fact() is None
    with Store(clock) as original:
        assert schema_digest(original.open_reader(market_settings)) == before


def test_market_alias_refusal_cannot_resurrect_a_cached_fact_after_path_restoration(
    market_settings: DatabaseSettings, clock: ManualClock, data_dir: Path
) -> None:
    alias = data_dir / "alias.db"
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as owner:
        first = owner.open(wait_for_dead_holder=True)
        os.link(market_settings.path, alias)
        try:
            with pytest.raises(MarketSchemaError, match="NATIVE_OWNER_CHANGED"):
                owner.schema_fact()
        finally:
            alias.unlink()
        assert owner.schema_fact() is None
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as restored:
        assert restored.open(wait_for_dead_holder=True).checksum == first.checksum


def test_market_close_keeps_real_unknown_cleanup_debt_and_never_retries_an_uncertain_owner(
    market_settings: DatabaseSettings, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner.open(wait_for_dead_holder=True)
    normal = owner._store
    assert normal is not None
    original_close = Store.close
    close_error = OSError("injected error after actual NORMAL Store close")
    attempts: list[Store] = []

    def close_then_fail(actual: Store) -> None:
        original_close(actual)
        if actual is normal:
            attempts.append(actual)
            raise close_error

    with monkeypatch.context() as patch:
        patch.setattr(Store, "close", close_then_fail)
        with pytest.raises(OSError, match="actual NORMAL Store close") as first:
            owner.close()
        with pytest.raises(OSError, match="actual NORMAL Store close") as second:
            owner.close()
    assert first.value is second.value is close_error
    assert attempts == [normal]
    assert not owner.closed
    assert owner.schema_fact() is None
    assert owner._cleanup_debt
    assert all(not thread.is_alive() for thread in owner._executor._threads)
    # A separate genuine owner reopens the file; the failed owner's debt stays retained.
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as restored:
        assert restored.open(wait_for_dead_holder=True).database_name == "market.db"
    assert not owner.closed


@contextmanager
def _blocked_original_reader(
    settings: DatabaseSettings, clock: ManualClock
) -> Iterator[tuple[MarketSchemaOwner, threading.Event, threading.Event, threading.Event]]:
    entered, release, enabled = threading.Event(), threading.Event(), threading.Event()
    original_profile = threading.getprofile()
    source = observe_schema.__code__

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        if event == "call" and frame.f_code is source and enabled.is_set():
            handle = frame.f_locals.get("handle")
            if type(handle) is ReaderConnection and handle.settings.path == settings.path:
                enabled.clear()
                entered.set()
                if not release.wait(_CONTROL_WAIT_S):
                    raise TimeoutError("fixture original-reader release unconfirmed")

    threading.setprofile(observe)
    try:
        with MarketSchemaOwner(
            settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        ) as owner:
            assert owner.open(wait_for_dead_holder=True).database_name == "market.db"
            try:
                yield owner, entered, release, enabled
            finally:
                enabled.clear()
                release.set()
    finally:
        threading.setprofile(original_profile)


@pytest.mark.parametrize("action", ["expire", "close"])
def test_original_market_reader_expiration_or_close_waits_owned_work_and_returns_no_late_fact(
    market_settings: DatabaseSettings, clock: ManualClock, action: str
) -> None:
    with _blocked_original_reader(market_settings, clock) as (owner, entered, release, enabled):
        enabled.set()
        with ThreadPoolExecutor(max_workers=2) as callers:
            reading = callers.submit(owner.schema_fact)
            try:
                assert entered.wait(_CONTROL_WAIT_S)
                if action == "expire":
                    clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
                    closing = None
                else:
                    closing = callers.submit(owner.close)
                    assert owner._cancelled.wait(_CONTROL_WAIT_S)
                    assert not closing.done()
                release.set()
                with pytest.raises(TimeoutError, match="MARKET_SCHEMA_JOB_EXPIRED"):
                    reading.result(timeout=_CONTROL_WAIT_S)
                if closing is not None:
                    closing.result(timeout=_CONTROL_WAIT_S)
                assert owner.schema_fact() is None
            finally:
                enabled.clear()
                release.set()
                owner.close()
    assert owner.closed
    assert all(not thread.is_alive() for thread in owner._executor._threads)
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as restored:
        assert restored.open(wait_for_dead_holder=True).database_name == "market.db"


@pytest.mark.parametrize("change", ["replace", "layout"])
def test_original_full_to_normal_gap_rechecks_actual_identity_and_schema_without_adoption(
    market_settings: DatabaseSettings,
    clock: ManualClock,
    data_dir: Path,
    change: str,
) -> None:
    with MarketSchemaOwner(
        market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as healthy:
        assert healthy.open(wait_for_dead_holder=True).database_name == "market.db"
    previous = threading.getprofile()
    close_source = Store.close.__code__
    owner_close_source = MarketSchemaOwner._close_store.__code__
    changed = threading.Event()
    preserved = data_dir / "preserved-market.db"
    original_bytes: list[bytes] = []
    full = market_settings.model_copy(update={"synchronous": SynchronousMode.FULL})
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        caller = frame.f_back
        if (
            event == "return"
            and frame.f_code is close_source
            and caller is not None
            and caller.f_code is owner_close_source
            and caller.f_locals.get("self") is owner
            and caller.f_locals.get("phase") == "FULL provisioning store"
            and frame.f_locals.get("first_error", True) is None
            and not changed.is_set()
        ):
            changed.set()
            # The original FULL Store has genuinely returned from close before this fixture gap.
            actual = frame.f_locals["self"]
            assert type(actual) is Store
            assert actual.closed
            original_bytes.append(market_settings.path.read_bytes())
            if change == "replace":
                market_settings.path.rename(preserved)
            with Store(clock) as replacement:
                writer = replacement.open_writer(full)
                if change == "replace":
                    migrate(writer, clock)
                else:
                    writer.execute("DROP TRIGGER schema_migrations_no_delete")

    threading.setprofile(observe)
    try:
        with owner:
            expected = (
                "REOPEN_IDENTITY_CHANGED" if change == "replace" else "METADATA_LAYOUT_REFUSED"
            )
            with pytest.raises(MarketSchemaError, match=expected):
                owner.open(wait_for_dead_holder=True)
            assert owner.schema_fact() is None
    finally:
        threading.setprofile(previous)
    assert changed.is_set()
    assert len(original_bytes) == 1
    assert owner.closed
    if change == "replace":
        assert preserved.read_bytes() == original_bytes[0]
        with Store(clock) as original:
            reader = original.open_reader(market_settings)
            assert observe_schema(reader, clock) is not None
    else:
        with Store(clock) as original:
            reader = original.open_reader(market_settings)
            assert reader.query("SELECT version FROM schema_migrations") == [(5,)]
            assert (
                reader.query(
                    "SELECT name FROM sqlite_schema WHERE name='schema_migrations_no_delete'"
                )
                == []
            )


def _delayed_original_callback_profiles(
    owner: MarketSchemaOwner,
) -> tuple[
    Callable[[FrameType, str, object], None],
    Callable[[FrameType, str, object], None],
    threading.Event,
    threading.Event,
    list[bool],
]:
    callback = next(
        item
        for item in MarketSchemaOwner._call.__code__.co_consts
        if isinstance(item, CodeType) and item.co_name == "finished"
    )
    work_source = MarketSchemaOwner._work.__code__
    reconcile = MarketSchemaOwner._reconcile_completed.__code__
    registration = Future.add_done_callback.__code__
    work_entered, registered = threading.Event(), threading.Event()
    entered, release = threading.Event(), threading.Event()
    observations: list[bool] = []

    def worker(frame: FrameType, event: str, _argument: object) -> None:
        if event != "call" or frame.f_locals.get("self") is not owner:
            return
        if frame.f_code is work_source and not work_entered.is_set():
            work_entered.set()
            if not registered.wait(_CONTROL_WAIT_S):
                raise TimeoutError("fixture original callback registration unconfirmed")
        if frame.f_code is callback and not entered.is_set():
            original_future = frame.f_locals["done"]
            observations.append(original_future.done())
            entered.set()
            if not release.wait(_CONTROL_WAIT_S):
                raise TimeoutError("fixture original callback release unconfirmed")

    def caller(frame: FrameType, event: str, _argument: object) -> None:
        if event != "return":
            return
        if frame.f_code is registration and frame.f_locals.get("self") is owner._active:
            registered.set()
        if frame.f_code is reconcile and frame.f_locals.get("self") is owner and entered.is_set():
            release.set()

    return worker, caller, entered, release, observations


def test_actual_completed_market_job_retires_admission_before_delayed_original_done_callback(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    original_thread_profile, original_profile = threading.getprofile(), sys.getprofile()
    owner = MarketSchemaOwner(market_settings, clock, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    worker, caller, entered, release, observations = _delayed_original_callback_profiles(owner)
    threading.setprofile(worker)
    sys.setprofile(caller)
    try:
        with owner:
            first = owner.open(wait_for_dead_holder=True)
            assert entered.wait(_CONTROL_WAIT_S)
            assert observations == [True]
            try:
                again = owner.open(wait_for_dead_holder=True)
            finally:
                release.set()
            assert again.database_name == first.database_name == "market.db"
            assert again.checksum == first.checksum
            assert owner.schema_fact() is not None
    finally:
        sys.setprofile(original_profile)
        release.set()
        threading.setprofile(original_thread_profile)
    assert owner.closed
    assert all(not thread.is_alive() for thread in owner._executor._threads)


class _FinalCallerClockFault:
    """Initial Clock DATA delegates real readings; only an original result arms its one fault."""

    def __init__(self, original: ManualClock) -> None:
        self.original = original
        self.owner: MarketSchemaOwner | None = None
        self.caller_id = threading.get_ident()
        self.enabled = self.armed = False
        self.error = OSError("one-shot final caller Clock observation failed")
        self.failures = self.retirements = 0
        self.completed: list[tuple[Future[SchemaFact], SchemaFact, threading.Event]] = []
        self.result_call: tuple[Future[SchemaFact], threading.Event] | None = None
        self.operations: list[str] = []
        self.store_closes: list[Store] = []

    def now_utc_ns(self) -> int:
        return self.original.now_utc_ns()

    def now_utc(self) -> datetime:
        return self.original.now_utc()

    def monotonic_ns(self) -> int:
        reading = self.original.monotonic_ns()
        if self.armed and threading.get_ident() == self.caller_id:
            self.armed = False
            self.failures += 1
            raise self.error
        return reading

    def caller(self, frame: FrameType, event: str, argument: object) -> None:
        caller = frame.f_back
        if (
            self.enabled
            and event in ("call", "return")
            and frame.f_code is Future.result.__code__
            and caller is not None
            and caller.f_code is MarketSchemaOwner._call.__code__
            and caller.f_locals.get("self") is self.owner
            and caller.f_locals.get("operation") == "observe"
        ):
            if event == "call":
                future, cancelled = frame.f_locals["self"], caller.f_locals["cancelled"]
                assert type(future) is Future
                assert future is caller.f_locals["future"]
                assert type(cancelled) is threading.Event
                assert self.result_call is None
                self.result_call = (future, cancelled)
                return
            # Future.result clears its own self in finally on Python 3.14.
            # Correlate the retained original entry with the genuine caller at return.
            assert self.result_call is not None
            future, cancelled = self.result_call
            self.result_call = None
            assert type(future) is Future
            assert future is caller.f_locals["future"]
            assert cancelled is caller.f_locals["cancelled"]
            assert future.done()
            assert not future.cancelled()
            assert future.exception() is None
            assert type(argument) is SchemaFact
            assert type(cancelled) is threading.Event
            self.completed.append((future, argument, cancelled))
            self.enabled, self.armed = False, True

    def worker(self, frame: FrameType, event: str, _argument: object) -> None:
        if event != "call":
            return
        if frame.f_locals.get("self") is self.owner:
            if frame.f_code is MarketSchemaOwner._work.__code__:
                self.operations.append(frame.f_locals["operation"])
            elif frame.f_code is MarketSchemaOwner._retire.__code__:
                self.retirements += 1
        if frame.f_code is Store.close.__code__:
            self.store_closes.append(frame.f_locals["self"])

    def assert_completed_result(self, before: SchemaFact) -> SchemaFact:
        assert self.failures == 1
        assert not self.armed
        assert not self.enabled
        assert self.result_call is None
        assert len(self.completed) == 1
        future, actual, cancelled = self.completed[0]
        assert type(future) is Future
        assert future.done()
        assert future.exception() is None
        assert actual.observed_utc_ns == before.observed_utc_ns + 17
        assert actual.checksum == before.checksum
        assert cancelled.is_set()
        return actual

    def assert_retired(self, normal: Store, writer: WriterConnection) -> None:
        assert self.owner is not None
        assert self.owner.closed
        assert normal.closed
        assert writer.closed
        assert self.retirements == 1
        assert sum(store is normal for store in self.store_closes) == 1
        assert all(store.closed for store in self.store_closes)
        assert not self.owner._cleanup_debt
        assert all(not thread.is_alive() for thread in self.owner._executor._threads)
        assert self.owner.schema_fact() is None


def test_actual_final_caller_clock_failure_poisons_completed_market_owner_without_resurrection(
    market_settings: DatabaseSettings, clock: ManualClock
) -> None:
    fault = _FinalCallerClockFault(clock)
    owner = MarketSchemaOwner(market_settings, fault, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    fault.owner = owner
    previous_worker, previous_caller = threading.getprofile(), sys.getprofile()
    threading.setprofile(fault.worker)
    sys.setprofile(fault.caller)
    try:
        with owner:
            first = owner.open(wait_for_dead_holder=True)
            before = owner.schema_fact()
            assert before is not None
            assert before.checksum == first.checksum
            normal, writer = owner._store, owner._writer
            assert normal is not None
            assert writer is not None
            clock.step_utc_ns(17)
            fault.enabled = True
            with pytest.raises(OSError, match="final caller Clock observation") as refused:
                owner.schema_fact()
            assert refused.value is fault.error
            actual = fault.assert_completed_result(before)
            assert owner._failed
            assert not normal.closed
            assert not writer.closed
            assert owner._store is normal
            assert owner._writer is writer
            # The same initial Clock is healthy again; the failed lifetime admits no new work.
            assert fault.monotonic_ns() == clock.monotonic_ns()
            assert fault.operations == ["open", "observe", "observe"]
            assert owner.schema_fact() is None
            with pytest.raises(MarketSchemaError, match="UNAVAILABLE"):
                owner.open(wait_for_dead_holder=True)
            assert fault.operations == ["open", "observe", "observe"]
            owner.close()
            owner.close()
    finally:
        sys.setprofile(previous_caller)
        threading.setprofile(previous_worker)
    fault.assert_retired(normal, writer)
    clock.step_utc_ns(19)
    with MarketSchemaOwner(
        market_settings, fault, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as fresh:
        restored = fresh.open(wait_for_dead_holder=True)
        assert restored.observed_utc_ns == actual.observed_utc_ns + 19
        assert restored.checksum == before.checksum
        assert fresh.schema_fact() is not None
    assert fresh.closed
    assert fault.failures == 1
    assert all(not thread.is_alive() for thread in fresh._executor._threads)


def test_market_schema_pins_its_subject_constants() -> None:
    assert SynchronousMode.FULL == "FULL"
    assert SynchronousMode.NORMAL == "NORMAL"
