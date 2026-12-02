# Existing deploy tests use namespace imports without a test package initializer.
# ruff: noqa: INP001
"""Private notice DATA negatives; genuine execve failure belongs to original S22.

These real Linux pipes/socketpairs check the strict post-READY marker boundary.
They do not claim that a CLI executed or a Root/native scenario passed.
"""

import os
import socket
from contextlib import ExitStack

import pytest
from deploy.router import brain_spawn_helper as helper
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

from trader_domain.clock import SystemClock


@pytest.mark.parametrize("notice", [b"RE", b"E", b"X", b"R?"])
def test_generic_or_preexec_notice_cannot_become_target_exec_failure(notice: bytes) -> None:
    with ExitStack() as owned:
        descriptors = list(os.pipe2(os.O_CLOEXEC))
        owned.callback(helper._close, descriptors)
        sender, receiver = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        owned.enter_context(sender)
        owned.enter_context(receiver)
        assert os.write(descriptors[1], notice) == len(notice)
        writer = descriptors.pop()
        os.close(writer)
        clock = SystemClock()
        child = helper._Child(
            os.getpid(),
            descriptors[0],
            (),
            clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
        )
        with pytest.raises(helper.HelperError) as caught:
            helper._ready(child, receiver, clock)
        assert not isinstance(caught.value, helper.SpawnFailedError)
        assert helper._refusal_code(caught.value, cleanup_failed=False) is helper.RefusalCode.FAILED
