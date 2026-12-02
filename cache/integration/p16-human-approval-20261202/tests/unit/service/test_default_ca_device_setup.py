"""Ordinary Linux durable setup sequence; no native UID or TLS acceptance."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from trader_dash.devices import CustodyHeldError, DeviceCustody
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path


def test_fresh_default_then_restart_and_graph_open_same_durable_custody(tmp_path: Path) -> None:
    root = tmp_path / "ordinary-device-custody"
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    clock = SystemClock()
    # Previous stage ordering tried existing-state open before any initializer.
    with pytest.raises(CustodyHeldError):
        DeviceCustody.open_owned(root, clock)
    assert list(root.iterdir()) == []
    # The once-only original constructor persists real state and retires its FDs.
    with DeviceCustody.create_owned(root, clock) as initialized:
        issued = initialized.issue_pairing()
        credentials = initialized.pair(issued.code)
        expected = initialized.records()
        revision = initialized.revision()
    state = root / "devices.json"
    before = state.read_bytes()
    identity = state.stat().st_dev, state.stat().st_ino
    # Both later consumers open the retained state; neither reinitializes it.
    for _stage in ("default-restart", "graph"):
        with DeviceCustody.open_owned(root, clock) as restored:
            assert restored.records() == expected
            assert restored.revision() == revision
            assert restored.lookup(credentials.token) == expected[0]
            assert restored.check_csrf(credentials.token, credentials.csrf)
        assert state.read_bytes() == before
        assert (state.stat().st_dev, state.stat().st_ino) == identity
    with pytest.raises(CustodyHeldError):
        DeviceCustody.create_owned(root, clock)
    assert state.read_bytes() == before
    assert (state.stat().st_dev, state.stat().st_ino) == identity
