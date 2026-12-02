"""Actual SQLite/approval-vault controls; table leases below are SYNTHETIC roles.

_reserve deliberately bypasses kernel admission solely to exercise this handler
pair against the same AcceptedConnection contract as SI5. These tests do not
qualify root custody, actual uid1120, cross-container P0 or authority registration.
"""

from __future__ import annotations

import base64
import os
import socket
import sqlite3
import threading
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.vault.test_keys import FINGERPRINT, known
from tests.safebox.vault.test_writer_runtime import World, world
from tests.safebox.vault.writer_support import ManualClock
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import wire
from trader_safebox.approve.keys import ApprovalKeyProducer
from trader_safebox.attestd.protocol import MAX_CALL_BYTES
from trader_safebox.attestd.render import MAX_CHARTER_BYTES
from trader_safebox.gate import attest as owner
from trader_safebox.gate.admission import AcceptedConnection, Admission
from trader_safebox.vault.keys import KeyManager

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

__all__ = ("world",)


def sample_frame(*, call_id: str = "call-1", answer: str = '{"ok":true}') -> wire.AttestFrame:
    return wire.AttestFrame(
        provider_id="claude_cli",
        call_id=call_id,
        episode_id="episode-1",
        call_kind=wire.CallKind.FINAL,
        role="FINAL",
        model="model-1",
        cli_version="2.1.292",
        charter_core_sha256="a" * 64,
        system_sha256="b" * 64,
        prompt_sha256="c" * 64,
        answer_sha256=owner.digest(answer.encode("utf-8")),
        answer_bytes=answer,
        t_start_ns=9,
        t_end_ns=19,
    )


@dataclass
class Database:
    path: Path
    approval: ApprovalKeyProducer
    clock: ManualClock
    store: owner.AttestStore


@pytest.fixture
def database(world: World, monkeypatch: pytest.MonkeyPatch) -> Iterator[Database]:
    path = world.directory / "sbox.db"
    # A declared synthetic already-initialised DB. Production genesis/state
    # binding is SI5's startup responsibility, never created by AttestStore.
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE fixture_state (generation INTEGER)")
    connection.commit()
    connection.close()
    approval = ApprovalKeyProducer(known(world, monkeypatch))
    approval.create()
    clock = ManualClock(10_000)
    store = owner.AttestStore(path, clock=clock, approval=approval)
    try:
        yield Database(path, approval, clock, store)
    finally:
        store.close()


@contextmanager
def synthetic_lease() -> Iterator[AcceptedConnection]:
    admission = Admission("attest.sock", peer_auth="uid")
    left, right = socket.socketpair()
    policy = admission.policy.peers[1120]
    lease = admission._reserve(right, policy, 123)
    try:
        yield lease
    finally:
        lease.close()
        left.close()


def hello(receiver: owner.Receiver, lease: AcceptedConnection) -> Mapping[str, object]:
    return receiver.attest(
        lease,
        {
            "op": "hello",
            "format": 1,
            "approval_sha256": FINGERPRINT,
            "transfer": "chunks-v1",
        },
    )


def transfer(
    receiver: owner.Receiver, lease: AcceptedConnection, raw: bytes, *, call_id: str = "call-1"
) -> list[Mapping[str, object]]:
    common: dict[str, object] = {
        "call_id": call_id,
        "frame_bytes": len(raw),
        "frame_sha256": owner.digest(raw),
    }
    results = [receiver.attest(lease, {"op": "begin", **common})]
    if results[-1]["type"] in {"attest.ack", "attest.refused"}:
        return results
    for offset in range(0, len(raw), owner.CHUNK_BYTES):
        results.append(  # noqa: PERF401 - each sequential handler mutates this exact lease state
            receiver.attest(
                lease,
                {
                    "op": "chunk",
                    **common,
                    "offset": offset,
                    "data_b64": base64.b64encode(raw[offset : offset + owner.CHUNK_BYTES]).decode(
                        "ascii"
                    ),
                },
            )
        )
    return results


def test_close_during_actual_sqlite_work_returns_debt_and_preserves_completed_record(  # noqa: PLR0915 -- Own both actual transaction and retirement threads.
    database: Database,
) -> None:
    entered, release, closed = threading.Event(), threading.Event(), threading.Event()
    sql_active = threading.Event()
    closed_during_sql: list[bool] = []
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    recorded: list[owner.StoredAttestation] = []
    failures: list[BaseException] = []
    closing: list[BaseException | None] = []
    raw = wire.encode(sample_frame())

    def observe_sql(statement: str) -> None:
        if statement == "BEGIN IMMEDIATE":
            sql_active.set()
            entered.set()
            try:
                release.wait(wait)
            finally:
                sql_active.clear()

    def record() -> None:
        try:
            recorded.append(database.store.record(raw, approval_sha256=FINGERPRINT))
        except BaseException as error:  # noqa: BLE001 -- Retain owned thread failures.
            failures.append(error)

    def close() -> None:
        try:
            database.store.close()
        except BaseException as error:  # noqa: BLE001 -- Observe visible retirement debt.
            closing.append(error)
        else:
            closing.append(None)
        finally:
            closed_during_sql.append(sql_active.is_set())
            closed.set()

    database.store._db.set_trace_callback(observe_sql)
    writer = threading.Thread(target=record)
    closer = threading.Thread(target=close)
    writer.start()
    closer_started = False
    try:
        assert entered.wait(wait)
        closer.start()
        closer_started = True
        returned_before_io = closed.wait(wait)
    finally:
        release.set()
        writer.join(wait)
        if closer_started:
            closer.join(wait)
    assert not writer.is_alive()
    assert not closer.is_alive()
    assert failures == []
    assert returned_before_io, "close waited behind SQLite work"
    assert closed_during_sql == [True], (
        "close waited behind an application lock spanning SQLite I/O"
    )
    assert len(closing) == 1
    assert isinstance(closing[0], owner.AttestError)
    assert closing[0].code == "STORE_FAILED"
    assert len(recorded) == 1
    assert recorded[0].frame == raw
    connection = sqlite3.connect(database.path)
    try:
        assert connection.execute("SELECT frame FROM attest_v1").fetchone() == (raw,)
    finally:
        connection.close()
    database.store.close()
    with pytest.raises(owner.AttestError, match="STORE_FAILED"):
        database.store.lookup("call-1")


@pytest.mark.parametrize("deny_commit", [False, True])
def test_completed_attestation_survives_deferred_close_failure(  # noqa: PLR0915 -- Own the actual database and concurrent close witness.
    database: Database, deny_commit: bool
) -> None:
    store = owner.AttestStore(database.path, clock=database.clock, approval=database.approval)
    actual = store._db
    primary_close = OSError("public sqlite retirement failure")
    entered, release = threading.Event(), threading.Event()
    recorded: list[owner.StoredAttestation] = []
    failures: list[BaseException] = []
    wait = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
    raw = wire.encode(sample_frame(call_id="deferred-close"))

    class CloseFailure:
        def __getattr__(self, name: str) -> object:
            return getattr(actual, name)

        def close(self) -> None:
            actual.close()
            raise primary_close

    def observe(statement: str) -> None:
        if statement == "BEGIN IMMEDIATE":
            entered.set()
            release.wait(wait)

    def write() -> None:
        try:
            recorded.append(store.record(raw, approval_sha256=FINGERPRINT))
        except BaseException as error:  # noqa: BLE001 -- Retain the owned worker's failure.
            failures.append(error)

    actual.set_trace_callback(observe)
    if deny_commit:

        def deny(
            action: int,
            first: str | None,
            _second: str | None,
            _db: str | None,
            _trigger: str | None,
        ) -> int:
            return (
                sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_TRANSACTION and first == "COMMIT"
                else sqlite3.SQLITE_OK
            )

        actual.set_authorizer(deny)
    # Actual SQLite with a measured post-close error.
    store._db = cast("sqlite3.Connection", CloseFailure())
    worker = threading.Thread(target=write)
    worker.start()
    try:
        assert entered.wait(wait)
        with pytest.raises(owner.AttestError, match="STORE_FAILED"):
            store.close()
        assert store.retirement_status() == {"state": "HELD", "reason": "RETIRING"}
    finally:
        release.set()
        worker.join(wait)
    assert not worker.is_alive()
    if deny_commit:
        assert recorded == []
        assert len(failures) == 1
        assert isinstance(failures[0], ExceptionGroup)
        primary, cleanup = failures[0].exceptions
        assert isinstance(primary, owner.AttestError)
        assert cleanup is primary_close
    else:
        assert failures == []
        assert len(recorded) == 1
        assert recorded[0].frame == raw
    assert store.retirement_status() == {"state": "HELD", "reason": "RETIREMENT_FAILED"}
    if deny_commit:
        with pytest.raises(ExceptionGroup) as error:
            store.close()
        assert error.value is failures[0]
    else:
        with pytest.raises(OSError, match="public sqlite retirement failure") as close_error:
            store.close()
        assert close_error.value is primary_close
    with closing(sqlite3.connect(database.path)) as connection:
        row = connection.execute(
            "SELECT frame FROM attest_v1 WHERE call_id = ?", ("deferred-close",)
        ).fetchone()
        if deny_commit:
            assert row is None
        else:
            assert row == (raw,)


def test_actual_approval_public_fingerprint_matches_export_spki(database: Database) -> None:
    assert database.store.fingerprint() == FINGERPRINT
    assert owner.approval_fingerprint(database.approval) == FINGERPRINT
    # No create/sign operation is called to read metadata; only the real
    # isolated fixture vault's existing SI4 pair is borrowed and closed.
    assert owner.hash_text(FINGERPRINT) == FINGERPRINT


def test_missing_database_is_never_initialised(world: World) -> None:
    path = world.directory / "sbox.db"
    with pytest.raises(owner.AttestError, match="STORE_FAILED"):
        owner.AttestStore(path, clock=world.clock, approval=None)
    assert not path.exists()


@pytest.mark.parametrize("raw", [b"", b"not-a-database", b"SQLite format 3\x00broken"])
def test_empty_or_corrupt_existing_file_is_preserved_never_initialised(
    world: World, raw: bytes
) -> None:
    path = world.directory / "sbox.db"
    path.write_bytes(raw)
    with pytest.raises(owner.AttestError, match="STORE_FAILED"):
        owner.AttestStore(path, clock=world.clock, approval=None)
    assert path.read_bytes() == raw


@pytest.mark.parametrize("unsafe", ["symlink", "hardlink", "group-write"])
def test_unsafe_database_entry_is_refused(database: Database, unsafe: str) -> None:
    if unsafe == "symlink":
        original = database.path.with_name("retained.db")
        database.path.rename(original)
        database.path.symlink_to(original.name)
    elif unsafe == "hardlink":
        os.link(database.path, database.path.with_name("retained-link.db"))
    else:
        database.path.chmod(0o620)
    with pytest.raises(owner.AttestError, match="STORE_FAILED"):
        owner.AttestStore(database.path, clock=database.clock, approval=database.approval)


def test_missing_approval_pair_never_created(world: World) -> None:
    path = world.directory / "sbox.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE fixture_state (generation INTEGER)")
    connection.close()
    empty = ApprovalKeyProducer(KeyManager(world.vault, world.clock))
    held = owner.AttestStore(path, clock=world.clock, approval=empty)
    try:
        with pytest.raises(owner.AttestError, match="HELD_APPROVAL_KEY"):
            held.record(wire.encode(sample_frame()), approval_sha256=FINGERPRINT)
    finally:
        held.close()
    assert world.vault.names() == ()


def test_commit_reopen_idempotency_own_recv_clock(database: Database) -> None:
    raw = wire.encode(sample_frame())
    committed = database.store.record(raw, approval_sha256=FINGERPRINT)
    assert committed.recv_ns == 10_000
    assert committed.recv_ns != sample_frame().t_end_ns
    assert database.store._db.execute("PRAGMA journal_mode").fetchone() == ("wal",)
    assert database.store._db.execute("PRAGMA synchronous").fetchone() == (2,)
    database.clock.advance_ns(100_000)
    assert database.store.record(raw, approval_sha256=FINGERPRINT) == committed
    database.store.close()
    reopened = owner.AttestStore(database.path, clock=database.clock, approval=database.approval)
    try:
        assert reopened.lookup("call-1") == committed
        assert reopened.record(raw, approval_sha256=FINGERPRINT).ack() == committed.ack()
        assert reopened._db.execute("SELECT count(*) FROM attest_v1").fetchone() == (1,)
    finally:
        reopened.close()


def test_conflicting_call_id_cannot_change_first_bytes_or_timestamp(database: Database) -> None:
    first = database.store.record(wire.encode(sample_frame()), approval_sha256=FINGERPRINT)
    database.clock.advance_ns(50)
    with pytest.raises(owner.AttestError, match="CALL_CONFLICT"):
        database.store.record(wire.encode(sample_frame(answer="{}")), approval_sha256=FINGERPRINT)
    assert database.store.lookup("call-1") == first


def test_failed_commit_rolls_back_and_emits_no_stored_evidence(database: Database) -> None:
    def deny_commit(
        action: int, first: str | None, _second: str | None, _db: str | None, _trigger: str | None
    ) -> int:
        return (
            sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_TRANSACTION and first == "COMMIT"
            else sqlite3.SQLITE_OK
        )

    database.store._db.set_authorizer(deny_commit)
    with pytest.raises(owner.AttestError, match="STORE_FAILED"):
        database.store.record(wire.encode(sample_frame()), approval_sha256=FINGERPRINT)
    database.store._db.set_authorizer(None)
    assert database.store.lookup("call-1") is None
    assert not database.store._db.in_transaction


def test_approval_mismatch_precedes_any_row(database: Database) -> None:
    with pytest.raises(owner.AttestError, match="APPROVAL_MISMATCH"):
        database.store.record(wire.encode(sample_frame()), approval_sha256="0" * 64)
    assert database.store.lookup("call-1") is None


@pytest.mark.parametrize("changed", ["answer_sha256", "charter_core_sha256", "t_end_ns"])
def test_invalid_full_frame_is_not_stored(database: Database, changed: str) -> None:
    frame = sample_frame()
    if changed == "t_end_ns":
        invalid = replace(frame, t_end_ns=1)
    elif changed == "answer_sha256":
        invalid = replace(frame, answer_sha256="not-a-digest")
    else:
        invalid = replace(frame, charter_core_sha256="not-a-digest")
    with pytest.raises(owner.AttestError):
        database.store.record(wire.encode(invalid), approval_sha256=FINGERPRINT)
    assert database.store.lookup("call-1") is None


def test_large_escaped_answer_chunks_and_only_final_commit_ack(database: Database) -> None:
    receiver = owner.Receiver(database.store)
    # 64KiB actual UTF-8 answer: JSON escaping makes the raw frame > 65536.
    frame = sample_frame(answer="\x01" * wire.MAX_ANSWER_BYTES)
    raw = wire.encode(frame)
    assert owner.FRAME_CAP < len(raw) <= MAX_CALL_BYTES
    with synthetic_lease() as lease:
        assert hello(receiver, lease)["type"] == "attest.hello"
        results = transfer(receiver, lease, raw)
        assert all(answer["type"] == "attest.progress" for answer in results[:-1])
        assert results[-1]["type"] == "attest.ack"
        assert results[-1]["frame_sha256"] == owner.digest(raw)
        assert results[-1]["recv_ns"] == 10_000
        assert database.store.lookup("call-1").frame == raw  # type: ignore[union-attr]
        for answer in results:
            assert (
                len(owner.canonical({"payload": dict(answer), "v": 1, "verb": "attest"}))
                <= owner.FRAME_CAP
            )


@pytest.mark.parametrize("bad_offset", [True, -1, 1, 32768])
def test_partial_wrong_order_chunk_never_acks(database: Database, bad_offset: int) -> None:
    receiver = owner.Receiver(database.store)
    raw = wire.encode(sample_frame())
    common = {"call_id": "call-1", "frame_bytes": len(raw), "frame_sha256": owner.digest(raw)}
    with synthetic_lease() as lease:
        hello(receiver, lease)
        receiver.attest(lease, {"op": "begin", **common})
        response = receiver.attest(
            lease,
            {
                "op": "chunk",
                **common,
                "offset": bad_offset,
                "data_b64": base64.b64encode(raw).decode("ascii"),
            },
        )
        assert response["type"] == "attest.refused"
        assert database.store.lookup("call-1") is None


def test_complete_chunk_bad_whole_hash_never_commits(database: Database) -> None:
    receiver = owner.Receiver(database.store)
    raw = wire.encode(sample_frame())
    common = {"call_id": "call-1", "frame_bytes": len(raw), "frame_sha256": "0" * 64}
    with synthetic_lease() as lease:
        hello(receiver, lease)
        receiver.attest(lease, {"op": "begin", **common})
        response = receiver.attest(
            lease,
            {
                "op": "chunk",
                **common,
                "offset": 0,
                "data_b64": base64.b64encode(raw).decode("ascii"),
            },
        )
        assert response["type"] == "attest.refused"
    assert database.store.lookup("call-1") is None


def test_recv_clock_is_sampled_only_after_complete_transfer(database: Database) -> None:
    receiver = owner.Receiver(database.store)
    raw = wire.encode(sample_frame(answer="x" * wire.MAX_ANSWER_BYTES))
    common = {"call_id": "call-1", "frame_bytes": len(raw), "frame_sha256": owner.digest(raw)}
    with synthetic_lease() as lease:
        hello(receiver, lease)
        receiver.attest(lease, {"op": "begin", **common})
        last: Mapping[str, object] | None = None
        for offset in range(0, len(raw), owner.CHUNK_BYTES):
            database.clock.advance_ns(100)
            last = receiver.attest(
                lease,
                {
                    "op": "chunk",
                    **common,
                    "offset": offset,
                    "data_b64": base64.b64encode(raw[offset : offset + owner.CHUNK_BYTES]).decode(
                        "ascii"
                    ),
                },
            )
            if offset + owner.CHUNK_BYTES < len(raw):
                assert last["type"] == "attest.progress"
                assert database.store.lookup("call-1") is None
        assert last is not None
        assert last["type"] == "attest.ack"
        assert last["recv_ns"] == database.clock.now_utc_ns() > 10_000


def test_dropped_ack_begin_retry_returns_original_committed_identity(database: Database) -> None:
    receiver = owner.Receiver(database.store)
    raw = wire.encode(sample_frame())
    with synthetic_lease() as first:
        hello(receiver, first)
        dropped = transfer(receiver, first, raw)[-1]
        assert dropped["type"] == "attest.ack"
    database.clock.advance_ns(100)
    with synthetic_lease() as second:
        hello(receiver, second)
        retry = transfer(receiver, second, raw)
        assert retry == [dropped]
        conflict = transfer(receiver, second, wire.encode(sample_frame(answer="{}")))
        assert conflict[0]["code"] == "CALL_CONFLICT"


def test_disconnected_partial_transfers_do_not_exhaust_two_lease_state(database: Database) -> None:
    receiver = owner.Receiver(database.store)
    for _ in range(8):
        with synthetic_lease() as lease:
            assert hello(receiver, lease)["type"] == "attest.hello"
            response = receiver.attest(
                lease,
                {
                    "op": "begin",
                    "call_id": "call-1",
                    "frame_bytes": 123,
                    "frame_sha256": "0" * 64,
                },
            )
            assert response["type"] == "attest.progress"
    assert database.store.lookup("call-1") is None
    assert len(receiver._sessions) <= owner.MAX_CONNECTIONS


def test_hello_fingerprint_mismatch_refuses_before_begin(database: Database) -> None:
    receiver = owner.Receiver(database.store)
    with synthetic_lease() as lease:
        response = receiver.attest(
            lease,
            {
                "op": "hello",
                "format": 1,
                "approval_sha256": "0" * 64,
                "transfer": "chunks-v1",
            },
        )
        assert response == {"type": "attest.refused", "format": 1, "code": "APPROVAL_MISMATCH"}
        assert transfer(receiver, lease, wire.encode(sample_frame()))[0]["type"] == "attest.refused"
    assert database.store.lookup("call-1") is None


def test_actual_approval_owner_loss_on_live_lease_refuses_before_begin(
    world: World, database: Database
) -> None:
    receiver = owner.Receiver(database.store)
    with synthetic_lease() as lease:
        assert hello(receiver, lease)["type"] == "attest.hello"
        assert world.vault.delete("key_approval_private") is True
        result = transfer(receiver, lease, wire.encode(sample_frame()))
        assert result[0] == {"type": "attest.refused", "format": 1, "code": "HELD_APPROVAL_KEY"}
    assert database.store.lookup("call-1") is None


class StoredFixtureCharter:
    """Declared synthetic stored fixture, never a claim of SI7 human approval."""

    def __init__(self, raw: bytes) -> None:
        self.raw = raw

    def read_core(self) -> bytes:
        return self.raw


def test_charter_missing_owner_is_held_and_exact_stored_bytes_fit_frame(database: Database) -> None:
    with synthetic_lease() as lease:
        receiver = owner.Receiver(database.store)
        hello(receiver, lease)
        query = {"op": "get", "format": 1, "approval_sha256": FINGERPRINT}
        assert receiver.charter_get(lease, query)["code"] == "CHARTER_UNAVAILABLE"
    word = "ميثاق".encode()
    raw = word * (MAX_CHARTER_BYTES // len(word))
    receiver = owner.Receiver(database.store, charter=StoredFixtureCharter(raw))
    with synthetic_lease() as lease:
        hello(receiver, lease)
        answer = receiver.charter_get(lease, query)
        assert answer["type"] == "charter.core"
        assert owner.unbase64(answer["core_b64"], MAX_CHARTER_BYTES) == raw
        assert answer["core_sha256"] == owner.digest(raw)
        assert (
            len(owner.canonical({"payload": dict(answer), "v": 1, "verb": "charter.get"}))
            <= owner.FRAME_CAP
        )


@pytest.mark.parametrize("extra", [{"verified": True}, {"uid": 1120}, {"recv_ns": 9}])
def test_closed_hello_rejects_caller_trust_fields(
    database: Database, extra: dict[str, object]
) -> None:
    receiver = owner.Receiver(database.store)
    with synthetic_lease() as lease:
        response = receiver.attest(
            lease,
            {
                "op": "hello",
                "format": 1,
                "approval_sha256": FINGERPRINT,
                "transfer": "chunks-v1",
                **extra,
            },
        )
        assert response["type"] == "attest.refused"
    assert database.store.lookup("call-1") is None


def test_charter_held_and_key_io_do_not_hold_session_lock(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    class UnavailableCharter:
        def read_core(self) -> bytes:
            assert receiver._lock.acquire(blocking=False)
            receiver._lock.release()
            raise ValueError("held")

    receiver = owner.Receiver(database.store, charter=UnavailableCharter())
    fingerprint = database.store.fingerprint

    def checked_fingerprint() -> str:
        assert receiver._lock.acquire(blocking=False)
        receiver._lock.release()
        return fingerprint()

    monkeypatch.setattr(database.store, "fingerprint", checked_fingerprint)
    with synthetic_lease() as lease:
        assert hello(receiver, lease)["type"] == "attest.hello"
        reply = receiver.charter_get(
            lease, {"op": "get", "format": 1, "approval_sha256": FINGERPRINT}
        )
        assert reply == {"type": "attest.refused", "format": 1, "code": "CHARTER_UNAVAILABLE"}
