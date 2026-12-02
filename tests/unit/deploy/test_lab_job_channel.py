# Existing deploy tests use namespace imports without an initializer.
# ruff: noqa: INP001
"""Actual job descriptor/lifetime controls, separate from IMAGE/worker admission.

The original fixture adapts only the privileged command/root boundary. Core and
Lab births, PIDfds, Unix rights, pipes and reap are real. A deliberately invalid
worker invocation exercises startup diagnostics; it never claims a verified job.
"""

from __future__ import annotations

import errno
import json
import os
import select
import socket
import struct
import sys
from contextlib import ExitStack
from typing import TYPE_CHECKING

import pytest
from deploy.router import supervisor as sup
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.deploy.test_lab_job_fds import restrict_job
from tests.unit.deploy.test_model_worker_supervisor import _start, model_owner

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["model_owner"]
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


class _StartupFailure:
    """Only the launch supplier is isolated; all process/FD ownership is native."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def prepare(
        self,
        worker_request_json: bytes,
        input_fds: tuple[int, int],
        output_fds: tuple[int, int],
        *,
        cleanup_deadline_ns: int,
        clock: sup.Clock,
    ) -> sup.LabJobLaunch:
        assert worker_request_json == b"{}"
        assert len({*input_fds, *output_fds}) == len(input_fds) + len(output_fds)
        assert clock.mono_ns() < cleanup_deadline_ns
        # Omitting required worker flags yields a genuine import/argument error,
        # including on the carrier where that worker has not been installed.
        return sup.LabJobLaunch(
            (sys.executable, "-I", "-m", "trader_lab"),
            self.directory,
            sup.LabLimits(1 << 30, 1, 64, 1 << 20, 1),
            b'{"input_verification":"WORKER_PENDING","workload":"BACKTEST_JOB"}',
            cleanup_deadline_ns,
            cleanup_deadline_ns,
            cleanup_deadline_ns,
            lab_sandbox=restrict_job,
        )


def _channel(
    owner: sup.Supervisor, connection: socket.socket, directory: Path
) -> tuple[sup._ModelChannel, sup._ModelSession]:
    core = _start(owner, "core")
    channel = sup._ModelChannel.__new__(sup._ModelChannel)
    channel.owner = owner
    channel.policy = sup.ModelPolicy(
        None, 4096, FUNCTIONAL_JOURNAL_WAIT_MS, _StartupFailure(directory)
    )
    session = sup._ModelSession(channel, connection, core, 1, owner.clock.mono_ns() + _WAIT_NS)
    channel.session = session
    return channel, session


def _rights(ancillary: list[tuple[int, int, bytes]]) -> list[int]:
    result: list[int] = []
    for level, kind, payload in ancillary:
        assert (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
        result.extend(struct.unpack(f"{len(payload) // struct.calcsize('i')}i", payload))
    return result


def test_original_channel_owns_received_rights_and_closes_partial_request(
    model_owner: sup.Supervisor, tmp_path: Path
) -> None:
    with ExitStack() as stack:
        receiver, sender = socket.socketpair()
        stack.enter_context(receiver)
        stack.enter_context(sender)
        channel, session = _channel(model_owner, receiver, tmp_path)
        files = []
        for name in ("job", "recipe"):
            path = tmp_path / name
            path.write_bytes(b"public-input")
            files.append(stack.enter_context(path.open("rb")))
        sender.sendmsg(
            [b'{"op":'],
            [
                (
                    socket.SOL_SOCKET,
                    socket.SCM_RIGHTS,
                    struct.pack("2i", *(f.fileno() for f in files)),
                )
            ],
        )
        assert channel._receive(session) == b'{"op":'
        received = list(session.incoming_fds)
        assert len(received) == len(files)
        for fd, original in zip(received, files, strict=True):
            assert not os.get_inheritable(fd)
            assert os.fstat(fd).st_ino == os.fstat(original.fileno()).st_ino
        channel._finish(session)
        assert session.incoming_fds == []
        for fd in received:
            with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
                os.fstat(fd)
        assert all(not original.closed for original in files)


def test_fast_startup_failure_delivers_actual_stderr_without_claiming_observed_uid(
    model_owner: sup.Supervisor, tmp_path: Path
) -> None:
    with ExitStack() as stack:
        connection, peer = socket.socketpair()
        stack.enter_context(connection)
        stack.enter_context(peer)
        peer.settimeout(_WAIT_S)
        channel, session = _channel(model_owner, connection, tmp_path)
        model_owner._model_channel = channel
        for name in ("startup-job", "startup-recipe"):
            path = tmp_path / name
            path.write_bytes(b"public-input")
            original = stack.enter_context(path.open("rb"))
            session.incoming_fds.append(os.dup(original.fileno()))
        channel._open_job(
            session,
            {
                "op": "open_job",
                "workload": "BACKTEST_JOB",
                "worker_request_json": "{}",
                "cleanup_deadline_ns": model_owner.clock.mono_ns() + _WAIT_NS,
            },
            model_owner.clock.mono_ns(),
        )
        data, ancillary, flags, _ = peer.recvmsg(
            4096, socket.CMSG_SPACE(struct.calcsize("2i")), socket.MSG_CMSG_CLOEXEC
        )
        assert not flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC)
        header = json.loads(data)
        assert header["op"] == "job_started"
        assert header["worker_uid"] is None
        assert header["requested_uid"] == sup.LAB_UID
        assert header["input_verification"] == "WORKER_PENDING"
        descriptors = _rights(ancillary)
        assert len(descriptors) == sup.MODEL_IO_COUNT
        try:
            child = session.child
            assert child is not None
            assert child.pid_fd is not None
            assert header["worker_pid"] == child.pid
            assert session.incoming_fds == []
            assert session.descriptors == []
            assert select.select([child.pid_fd], [], [], _WAIT_S)[0] == [child.pid_fd]
            assert select.select([descriptors[1]], [], [], _WAIT_S)[0] == [descriptors[1]]
            assert os.read(descriptors[1], 4096)
            model_owner._reap(model_owner.clock.mono_ns())
            channel.tick(model_owner.clock.mono_ns())
        finally:
            for descriptor in descriptors:
                os.close(descriptor)
