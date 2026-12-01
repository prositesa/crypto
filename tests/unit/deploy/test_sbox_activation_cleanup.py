"""Activation cleanup under an actual outer exception; owned pipe FDs are real."""

# ruff: noqa: INP001 -- Existing deployment test namespace.
import errno
import os
from types import SimpleNamespace

import pytest
from tests.unit.deploy.test_sbox_release import kernel, owner


def leaves(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(child for part in error.exceptions for child in leaves(part))
    return (error,)


@pytest.mark.parametrize("fail_web", [False, True])
def test_external_primary_keeps_each_actual_metadata_retirement_error(
    monkeypatch: pytest.MonkeyPatch, fail_web: bool
) -> None:
    activation = owner.Activation(kernel(), None)
    descriptors = os.pipe()
    activation.metadata = descriptors
    live = set(descriptors)
    primary = TypeError("original outer operation")
    faults = {descriptor: OSError(errno.EIO, "metadata close debt") for descriptor in descriptors}
    web_error = OSError("web retirement debt")
    original_close = os.close

    def close(descriptor: int) -> None:
        original_close(descriptor)
        live.discard(descriptor)
        if descriptor in faults:
            raise faults[descriptor]

    def close_web(_deadline: int) -> None:
        raise web_error

    if fail_web:
        activation.web = SimpleNamespace(close=close_web)
    monkeypatch.setattr(owner.os, "close", close)
    try:
        with pytest.raises(TypeError, match="original outer operation") as caught:  # noqa: PT012 -- Exercise the actual active outer exception during finally.
            try:
                raise primary
            finally:
                activation.close(1)
        assert caught.value is primary
        assert isinstance(caught.value.__cause__, BaseExceptionGroup)
        expected = (*((web_error,) if fail_web else ()), *faults.values())
        assert leaves(caught.value.__cause__) == expected
        assert live == set()
    finally:
        for descriptor in live:
            original_close(descriptor)
