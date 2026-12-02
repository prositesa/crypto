"""Closed filesystem fixture: native peer identity remains a kernel fact."""

from __future__ import annotations

import os
import socket
import struct
import sys
from typing import TYPE_CHECKING
from uuid import uuid4

import pytest

# Literal paths below are closed-protocol negative DATA, not temporary file creation.
from scripts import linux_uid_peer_fixture as fixture

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="native Linux UID broker required")


@pytest.fixture
def target() -> Iterator[Path]:
    parent = fixture.FILESYSTEM_ROOT / ("si5-peer-fs-" + uuid4().hex)
    parent.mkdir(mode=0o700)
    endpoint = parent / "root.sock"
    try:
        yield endpoint
    finally:
        if endpoint.exists() or endpoint.is_symlink():
            endpoint.unlink()
        parent.rmdir()


def plan(address: object, uid: object = 0) -> dict[str, object]:
    return {
        "uid": uid,
        "address": address,
        "data": "",
        "later": [],
        "before_ms": 0,
        "finish_write": False,
    }


@pytest.mark.parametrize("uid", [0, 1000])
def test_closed_filesystem_plan_accepts_only_two_declared_uids(uid: int) -> None:
    value = fixture.validate_plan(plan("/tmp/si5-peer-fs-" + "a" * 32 + "/root.sock", uid))  # noqa: S108 - closed protocol DATA
    assert value.uid == uid
    assert value.data == b""


@pytest.mark.parametrize("uid", [True, -1, 1001, 1120, "0"])
def test_filesystem_plan_refuses_other_uid_data(uid: object) -> None:
    with pytest.raises(fixture.FixtureError):
        fixture.validate_plan(plan("/tmp/si5-peer-fs-" + "a" * 32 + "/root.sock", uid))  # noqa: S108 - closed protocol DATA


@pytest.mark.parametrize(
    "address",
    [
        None,
        "/tmp/root.sock",  # noqa: S108 - closed protocol DATA
        "/scratch/si5-peer-fs-" + "a" * 32 + "/root.sock",
        "/tmp/si5-peer-fs-" + "a" * 31 + "/root.sock",  # noqa: S108 - closed protocol DATA
        "/tmp/si5-peer-fs-" + "a" * 32 + "/../root.sock",  # noqa: S108 - closed protocol DATA
    ],
)
def test_filesystem_plan_refuses_other_paths(address: object) -> None:
    with pytest.raises(fixture.FixtureError):
        fixture.validate_plan(plan(address))


def test_closed_protocol_does_not_accept_caller_descriptor() -> None:
    value = plan("/tmp/si5-peer-fs-" + "a" * 32 + "/root.sock")  # noqa: S108 - closed protocol DATA
    value["fd"] = 3
    with pytest.raises(fixture.FixtureError):
        fixture.validate_plan(value)


def test_native_root_parent_metadata_is_not_an_owned_test_parent() -> None:
    fd = os.open("/tmp", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)  # noqa: S108 - closed protocol DATA
    try:
        assert fixture._filesystem_root(fd)
        with pytest.raises(fixture.FixtureError):
            fixture._filesystem_parent(fd)
    finally:
        os.close(fd)


@pytest.mark.parametrize("uid", [0, 1000])
def test_real_filesystem_broker_preserves_native_peer_uid(target: Path, uid: int) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(target))
        target.chmod(0o700)
        listener.listen(1)
        listener.settimeout(5)
        sender = fixture.start_sender(uid, str(target), b"public-data", (), 0, finish_write=True)
        try:
            pid = sender.ready()
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(5)
                assert struct.unpack(
                    "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                ) == (pid, uid, uid)
                assert peer.recv(64) == b"public-data"
                assert peer.recv(1) == b""
        finally:
            sender.close()


@pytest.mark.parametrize("damage", ["parent-mode", "socket-mode", "regular", "symlink", "hardlink"])
def test_native_broker_refuses_unsafe_endpoint_before_connect(target: Path, damage: str) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(target))
        target.chmod(0o700)
        listener.listen(1)
        alternate = target.parent / "other"
        if damage == "parent-mode":
            target.parent.chmod(0o750)
        elif damage == "socket-mode":
            target.chmod(0o600)
        elif damage == "regular":
            target.unlink()
            target.write_bytes(b"")
        elif damage == "symlink":
            target.rename(alternate)
            target.symlink_to(alternate)
        else:
            os.link(target, alternate)
        try:
            sender = fixture.start_sender(0, str(target), b"public-data", (), 0, finish_write=False)
            try:
                with pytest.raises(fixture.FixtureError):
                    sender.ready()
            finally:
                sender.close()
            listener.settimeout(0)
            with pytest.raises(BlockingIOError):
                listener.accept()
        finally:
            target.parent.chmod(0o700)
            if alternate.exists():
                alternate.unlink()


def test_native_endpoint_replacement_after_ready_prevents_payload(target: Path) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(target))
        target.chmod(0o700)
        listener.listen(1)
        listener.settimeout(5)
        sender = fixture.start_sender(
            0, str(target), b"must-not-arrive", (), 0.5, finish_write=False
        )
        try:
            pid = sender.ready()
            peer, _ = listener.accept()
            with peer:
                assert struct.unpack(
                    "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                ) == (pid, 0, 0)
                target.unlink()
                target.write_bytes(b"replacement")
                peer.settimeout(5)
                assert peer.recv(64) == b""
            assert target.read_bytes() == b"replacement"
        finally:
            with pytest.raises(fixture.FixtureError):
                sender.close()


def test_unprivileged_caller_cannot_construct_broker_fd_lease(target: Path) -> None:
    assert os.getresuid() == (1000, 1000, 1000)
    with pytest.raises(fixture.FixtureError):
        fixture._open_filesystem_target(str(target), os.getpid())
