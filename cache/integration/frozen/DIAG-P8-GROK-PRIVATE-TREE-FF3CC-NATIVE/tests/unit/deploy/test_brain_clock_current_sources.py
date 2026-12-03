"""Check the existing native clock fixture's current public source binding on Linux."""

# ruff: noqa: INP001 -- Existing deploy test directory is an implicit namespace.
from __future__ import annotations

import sys

import pytest
from tests.unit.deploy import test_brain_clock_daemon_relay as fixture


def test_clock_fixture_checks_current_supervisor_without_accepting_other_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    fixture._sources()
    monkeypatch.setattr(fixture, "_KERNEL_SHA", "0" * 64)
    with pytest.raises(AssertionError) as refused:
        fixture._sources()
    assert refused.value.args == ("FROZEN_KERNEL_CHANGED",)
