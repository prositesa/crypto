"""Real root-broker sender: a refused native peer may close before its first byte.

The readiness message proves connection/PID only; no product admission is forged.
"""

from __future__ import annotations

import socket
import struct
import sys
from threading import Event
from uuid import uuid4

import pytest
from scripts.linux_uid_peer_fixture import start_sender

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="native Linux UID broker required")


@pytest.mark.parametrize("finish_write", [False, True])
def test_native_refused_peer_before_first_send_keeps_control_ready_and_clean_exit(
    finish_write: bool,
) -> None:
    target = "\0si5-peer-" + uuid4().hex
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(target)
        listener.listen(1)
        listener.settimeout(5)
        sender = start_sender(1001, target, b"\x00", (), 2, finish_write=finish_write)
        try:
            pid = sender.ready()  # Actual broker's child has already connected; first send delayed.
            peer, _ = listener.accept()
            with peer:
                credentials = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                assert struct.unpack("3i", credentials) == (pid, 1001, 1001)
                peer.settimeout(0)
                with pytest.raises(BlockingIOError):
                    peer.recv(1, socket.MSG_PEEK)  # Establish close occurs BEFORE any payload.
                peer.shutdown(socket.SHUT_RDWR)
            # Expire the original bounded first-send delay before control EOF.
            Event().wait(2.1)
        finally:
            sender.close()  # Strict original PID/exit=0 receipt and broker reap, never swallowed.
