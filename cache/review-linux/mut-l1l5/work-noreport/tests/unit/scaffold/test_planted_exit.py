"""Planted by the review (copy only)."""

import os

import pytest


def test_a_real_failure() -> None:
    assert 1 + 1 == 3


def test_a_fail_fast_exit(capfd: pytest.CaptureFixture[str]) -> None:
    # The progress line of -q ends here (as it does after every 80 characters of a long run),
    # then the process ends without pytest's session hooks.
    with capfd.disabled():
        print(flush=True)
    os._exit(1)
