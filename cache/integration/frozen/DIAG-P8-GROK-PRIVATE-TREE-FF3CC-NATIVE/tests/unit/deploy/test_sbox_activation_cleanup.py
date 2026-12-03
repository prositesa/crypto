"""Activation cleanup under an actual outer exception; owned pipe FDs are real."""

# ruff: noqa: INP001 -- Existing deployment test namespace.
import errno
import os
import socket
from types import SimpleNamespace
from typing import cast

import pytest
from deploy.router import safebox_web
from deploy.router import sbox_release as owner
from tests.unit.deploy.test_sbox_release import kernel


def leaves(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(child for part in error.exceptions for child in leaves(part))
    return (error,)


@pytest.mark.parametrize("fail_web", [False, True])
@pytest.mark.parametrize("chained_primary", [False, True])
def test_external_primary_keeps_each_actual_metadata_retirement_error(
    monkeypatch: pytest.MonkeyPatch, fail_web: bool, chained_primary: bool
) -> None:
    activation = owner.Activation(kernel(), None)
    read_fd, write_fd = os.pipe()
    descriptors = (read_fd, write_fd, os.dup(read_fd))
    activation.metadata = descriptors
    live = set(descriptors)
    primary = TypeError("original outer operation")
    original_cause = RuntimeError("original operation cause")
    faults = {descriptor: OSError(errno.EIO, "metadata close debt") for descriptor in descriptors}
    web_error = OSError("web retirement debt")
    original_close = os.close

    def close(descriptor: int) -> None:
        original_close(descriptor)
        live.discard(descriptor)
        if descriptor in faults:
            raise faults[descriptor]

    web_left, web_right = socket.socketpair()

    class ProbeCloseDebt:
        def close(self) -> None:
            web_right.close()
            raise web_error

    if fail_web:
        # Actual WebOwner cleanup; no child has been started in this unit DATA.
        activation.web = safebox_web.WebOwner(
            kernel(),
            1,
            SimpleNamespace(pid=None),
            web_left,
            cast("safebox_web._Probe", ProbeCloseDebt()),
        )
    monkeypatch.setattr(os, "close", close)
    try:
        with pytest.raises(TypeError, match="original outer operation") as caught:  # noqa: PT012 -- Exercise the actual active outer exception during finally.
            try:
                if chained_primary:
                    raise primary from original_cause
                raise primary
            finally:
                activation.close(1)
        assert caught.value is primary
        assert isinstance(caught.value.__cause__, BaseExceptionGroup)
        expected = (
            *((original_cause,) if chained_primary else ()),
            *((web_error,) if fail_web else ()),
            *faults.values(),
        )
        assert leaves(caught.value.__cause__) == expected
        assert live == set()
    finally:
        web_left.close()
        web_right.close()
        for descriptor in live:
            original_close(descriptor)
