"""Owned cancellation removes only its own wrapper; every real error is retained."""

import asyncio

import pytest

from trader.sys.service.brain import BrainService


@pytest.mark.parametrize("owned_cancel", [False, True])
@pytest.mark.parametrize("shape", ["owned", "other", "short", "reversed", "cancel_only"])
def test_market_retirement_preserves_unrelated_or_preexisting_error_groups(
    owned_cancel: bool, shape: str
) -> None:
    original = OSError("declared original market IO failure")
    secondary = OSError("declared secondary cleanup IO failure")
    original.__cause__ = secondary
    cancelled = asyncio.CancelledError()
    if shape == "owned":
        group = BaseExceptionGroup("CLEANUP_AND_CANCELLATION", [original, cancelled])
    elif shape == "other":
        group = BaseExceptionGroup("OTHER_FAILURE", [original, cancelled])
    elif shape == "short":
        group = BaseExceptionGroup("CLEANUP_AND_CANCELLATION", [original])
    elif shape == "reversed":
        group = BaseExceptionGroup("CLEANUP_AND_CANCELLATION", [cancelled, original])
    else:
        group = BaseExceptionGroup("CLEANUP_AND_CANCELLATION", [cancelled, cancelled])
    result = BrainService._retired_market_error(group, cancel_requested=owned_cancel)
    assert result is (original if owned_cancel and shape == "owned" else group)
    assert original.__cause__ is secondary


def test_owned_market_cancellation_keeps_nested_errors_and_their_identity() -> None:
    original = ExceptionGroup("declared cleanup failures", [OSError("one"), ValueError("two")])
    group = BaseExceptionGroup("CLEANUP_AND_CANCELLATION", [original, asyncio.CancelledError()])
    assert BrainService._retired_market_error(group, cancel_requested=True) is original
    assert BrainService._retired_market_error(original, cancel_requested=True) is original
