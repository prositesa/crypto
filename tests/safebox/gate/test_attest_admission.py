"""Two actual socket/SQLite owners; uid 1120 is explicitly synthetic fixture DATA.

Kernel identity, installed IMAGE and native acceptance remain separate evidence.
"""

from __future__ import annotations

import base64
import hashlib
import os
import socket
import sqlite3
import threading
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.safebox.gate.fakes import Events
from tests.safebox.gate.test_attest import Database, database, sample_frame, world
from tests.safebox.gate.wirepeer import Peer
from tests.safebox.vault.test_keys import FINGERPRINT
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox import wire
from trader_safebox.gate.attest import AttestStore, Receiver
from trader_safebox.gate.rootsock import serve_table
from trader_safebox.gate.server import Listener, ListenerRetirementError, ServerError
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.safebox.vault.test_writer_runtime import World
    from trader_safebox.gate.admission import AcceptedConnection

__all__ = ("database", "world")
_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@dataclass
class Pair:
    peer: Peer
    raw: socket.socket
    lease: AcceptedConnection
    thread: threading.Thread
    frame: bytes
    common: dict[str, object]

    def chunk(self) -> dict[str, object]:
        return {
            "op": "chunk",
            **self.common,
            "offset": 0,
            "data_b64": base64.b64encode(self.frame).decode("ascii"),
        }


@dataclass
class Fixture:
    listener: Listener
    store: AttestStore
    first: Pair
    second: Pair
    release: threading.Event
    first_inside_sql: threading.Event
    second_started_sql: threading.Event


def _pair(listener: Listener, label: str) -> Pair:
    client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    lease: AcceptedConnection | None = None
    try:
        client.settimeout(_WAIT)
        policy = listener._admission.policy.peers[1120]
        lease = listener._admission._reserve(server, policy, os.getpid())
        listener._spawn(lease)
        thread = listener._live[lease]
        peer = Peer(client)
        frame = wire.encode(sample_frame(call_id=label))
        common: dict[str, object] = {
            "call_id": label,
            "frame_bytes": len(frame),
            "frame_sha256": hashlib.sha256(frame).hexdigest(),
        }
        hello = peer.ask(
            "attest",
            {
                "op": "hello",
                "format": 1,
                "approval_sha256": FINGERPRINT,
                "transfer": "chunks-v1",
            },
        )
        assert hello is not None
        assert hello["type"] == "attest.hello"
        progress = peer.ask("attest", {"op": "begin", **common})
        assert progress is not None
        assert progress["type"] == "attest.progress"
        return Pair(peer, client, lease, thread, frame, common)
    except BaseException:
        client.close()
        if lease is None:
            server.close()
        else:
            lease.shutdown()
        raise


@contextmanager
def actual_pair(database: Database) -> Iterator[Fixture]:
    clock = SystemClock()
    store = AttestStore(database.path, clock=clock, approval=database.approval)
    listener: Listener | None = None
    pairs: list[Pair] = []
    release, inside, second_sql = threading.Event(), threading.Event(), threading.Event()
    try:
        receiver = Receiver(store)
        listener = Listener(
            "attest.sock",
            "\0attest-admission-component",
            handler=serve_table("attest.sock", receiver.handlers(), clock),
            events=Events(),
            clock=clock,
        )
        first = _pair(listener, "call-a")
        pairs.append(first)
        second = _pair(listener, "call-b")
        pairs.append(second)

        def trace(statement: str) -> None:
            if statement == "BEGIN IMMEDIATE" and threading.get_ident() == first.thread.ident:
                inside.set()
                release.wait(_WAIT)
            elif statement == "BEGIN IMMEDIATE" and threading.get_ident() == second.thread.ident:
                second_sql.set()

        store._db.set_trace_callback(trace)
        yield Fixture(listener, store, first, second, release, inside, second_sql)
    finally:
        release.set()
        for pair in pairs:
            with suppress(OSError):
                pair.raw.shutdown(socket.SHUT_RDWR)
            pair.raw.close()
        try:
            if listener is not None:
                listener.stop()
        finally:
            store.close()


class ObservedCondition(threading.Condition):
    """The actual Condition wait, with an event while its lock is still owned."""

    def __init__(self, worker: threading.Thread) -> None:
        super().__init__()
        self._worker = worker
        self.observed = threading.Event()

    def wait(self, timeout: float | None = None) -> bool:
        if threading.get_ident() == self._worker.ident:
            self.observed.set()
        return super().wait(timeout)


@contextmanager
def waiting_on_condition(thread: threading.Thread, store: AttestStore) -> Iterator[threading.Event]:
    """Install a test-owned real Condition before either request is in flight."""
    previous = store._condition
    observed = ObservedCondition(thread)
    with previous:
        assert not store._active
        assert not store._closing
        assert not store._closed
        store._condition = observed
    yield observed.observed


def request_chunk(pair: Pair, result: list[object]) -> threading.Thread:
    def request() -> None:
        try:
            result.append(pair.peer.ask("attest", pair.chunk()))
        except BaseException as error:  # noqa: BLE001 -- Return the real client failure to the owner.
            result.append(error)

    thread = threading.Thread(target=request, name="attest-test-client")
    thread.start()
    return thread


def finish(thread: threading.Thread) -> None:
    thread.join(_WAIT)
    assert not thread.is_alive()


def rows(database: Database) -> list[tuple[object, ...]]:
    db = sqlite3.connect(database.path)
    try:
        return db.execute(
            "SELECT call_id, frame, recv_ns FROM attest_v1 ORDER BY call_id"
        ).fetchall()
    finally:
        db.close()


def test_two_simultaneous_leases_commit_and_ack_without_refusing_valid_work(
    database: Database,
) -> None:
    with actual_pair(database) as h:
        first_reply: list[object] = []
        second_reply: list[object] = []
        with waiting_on_condition(h.second.thread, h.store) as waiting:
            first = request_chunk(h.first, first_reply)
            assert h.first_inside_sql.wait(_WAIT)
            second = request_chunk(h.second, second_reply)
            try:
                assert waiting.wait(_WAIT)
                assert not h.second_started_sql.is_set()
            finally:
                h.release.set()
                finish(first)
                finish(second)
        assert len(first_reply) == len(second_reply) == 1
        first_ack, second_ack = first_reply[0], second_reply[0]
        assert isinstance(first_ack, dict)
        assert first_ack["type"] == "attest.ack"
        assert isinstance(second_ack, dict)
        assert second_ack["type"] == "attest.ack"
        stored = rows(database)
        assert [(row[0], row[1]) for row in stored] == [
            ("call-a", h.first.frame),
            ("call-b", h.second.frame),
        ]
        assert first_ack["recv_ns"] == stored[0][2]
        assert second_ack["recv_ns"] == stored[1][2]


def test_stop_wakes_waiting_lease_without_starting_second_sql(database: Database) -> None:
    with actual_pair(database) as h:
        first_reply: list[object] = []
        second_reply: list[object] = []
        stop_errors: list[BaseException] = []
        with waiting_on_condition(h.second.thread, h.store) as waiting:
            first = request_chunk(h.first, first_reply)
            assert h.first_inside_sql.wait(_WAIT)
            second = request_chunk(h.second, second_reply)
            assert waiting.wait(_WAIT)

            def stop() -> None:
                try:
                    h.listener.stop()
                except BaseException as error:  # noqa: BLE001 -- Preserve listener retirement debt for this witness.
                    stop_errors.append(error)

            stopper = threading.Thread(target=stop, name="attest-test-stop")
            stopper.start()
            try:
                finish(second)
                assert not h.second_started_sql.is_set()
                finish(h.second.thread)
                assert not h.release.is_set()
            finally:
                h.release.set()
                finish(first)
                finish(stopper)
        assert stop_errors == []
        stored = rows(database)
        assert [(row[0], row[1]) for row in stored] == [("call-a", h.first.frame)]
        assert len(first_reply) == 1  # A may see EOF: its FULL completed across shutdown.


def test_wait_uses_the_original_first_byte_deadline(database: Database) -> None:
    with actual_pair(database) as h:
        first_reply: list[object] = []
        second_reply: list[object] = []
        with waiting_on_condition(h.second.thread, h.store) as waiting:
            first = request_chunk(h.first, first_reply)
            assert h.first_inside_sql.wait(_WAIT)
            second = request_chunk(h.second, second_reply)
            try:
                assert waiting.wait(_WAIT)
                timing = h.second.lease._frame_timing()
                assert timing is not None
                clock, deadline_ns = timing
                assert isinstance(clock, SystemClock)
                assert type(deadline_ns) is int
                finish(second)
                assert clock.monotonic_ns() >= deadline_ns
                assert not h.second_started_sql.is_set()
            finally:
                h.release.set()
                finish(first)
                finish(second)
        assert len(second_reply) == 1
        second_result = second_reply[0]
        assert second_result is None or (
            isinstance(second_result, dict) and second_result.get("type") == "attest.refused"
        )
        assert [(row[0], row[1]) for row in rows(database)] == [("call-a", h.first.frame)]


def test_stop_refuses_live_worker_after_its_original_join_budget() -> None:
    clock = SystemClock()
    entered, release = threading.Event(), threading.Event()

    def handler(_lease: AcceptedConnection) -> None:
        entered.set()
        assert release.wait(_WAIT)

    listener = Listener(
        "attest.sock",
        "\0attest-retirement-component",
        handler=handler,
        events=Events(),
        clock=clock,
    )
    client, accepted = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    thread: threading.Thread | None = None
    try:
        policy = listener._admission.policy.peers[1120]
        lease = listener._admission._reserve(accepted, policy, os.getpid())
        listener._spawn(lease)
        thread = listener._live[lease]
        assert entered.wait(_WAIT)
        with pytest.raises(ListenerRetirementError) as caught:
            listener.stop()
        # The original leaf: the live worker outlived its join budget.
        assert [(type(leaf), str(leaf)) for leaf in caught.value.exceptions] == [
            (ServerError, "listener retirement unconfirmed")
        ]
        assert lease.stopped
        assert not lease.closed
        assert thread.is_alive()
        with listener._lock:
            assert listener._live.get(lease) is thread
    finally:
        release.set()
        if thread is not None:
            finish(thread)
        else:
            accepted.close()
        client.close()
        listener.stop()


def test_waiting_lease_rechecks_the_real_synthetic_approval_pair(
    database: Database, world: World
) -> None:
    with actual_pair(database) as h:
        first_reply: list[object] = []
        second_reply: list[object] = []
        with waiting_on_condition(h.second.thread, h.store) as waiting:
            first = request_chunk(h.first, first_reply)
            assert h.first_inside_sql.wait(_WAIT)
            second = request_chunk(h.second, second_reply)
            try:
                assert waiting.wait(_WAIT)
                # Same synthetic fixture operation as test_attest's key-loss control.
                assert world.vault.delete("key_approval_private") is True
            finally:
                h.release.set()
                finish(first)
                finish(second)
        assert len(first_reply) == len(second_reply) == 1
        first_ack, refused = first_reply[0], second_reply[0]
        assert isinstance(first_ack, dict)
        assert first_ack["type"] == "attest.ack"
        assert refused == {"type": "attest.refused", "format": 1, "code": "HELD_APPROVAL_KEY"}
        assert not h.second_started_sql.is_set()
        assert [(row[0], row[1]) for row in rows(database)] == [("call-a", h.first.frame)]
