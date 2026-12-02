"""Receiver FD retirement is distinct from Root's retained duplicate descriptors."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from tests.safebox.gate.wirepeer import lease_for
from tests.safebox.vault.writer_support import ManualClock
from trader_safebox.gate import rootsock
from trader_safebox.gate.conn import Request
from trader_safebox.gate.server import ServerError

if TYPE_CHECKING:
    from collections.abc import Mapping


@pytest.mark.parametrize("retirement_fails", [False, True])
def test_receiver_retirement_precedes_publication(
    monkeypatch: pytest.MonkeyPatch, retirement_fails: bool
) -> None:
    peer, lease = lease_for("root.sock", "root")
    pairs = [os.pipe() for _ in range(3)]
    received = tuple(pair[0] for pair in pairs)
    sent: list[Mapping[str, object]] = []
    completed: list[bool] = []

    def receive(*_args: object, **_kwargs: object) -> tuple[Request, tuple[int, ...]]:
        return Request("charter.confirm", {}), received

    def owner(*_args: object) -> Mapping[str, object]:
        if retirement_fails:
            os.close(received[0])
        return {"state": "READY"}

    def complete(answer: Mapping[str, object]) -> Mapping[str, object]:
        for descriptor in received:
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(descriptor)
        completed.append(True)
        return answer

    monkeypatch.setattr(rootsock, "read_import_request", receive)
    monkeypatch.setattr(rootsock, "send_answer", lambda _lease, _verb, answer: sent.append(answer))
    native: dict[str, rootsock.TableHandler] = {
        "release.health": lambda *_args: {},
        "approval.initialize": lambda *_args: {},
    }
    owners = {"release.export": owner, "charter.confirm": owner}
    handle = rootsock.serve_root_owned(
        {},
        ManualClock(7),
        native_handlers=native,
        descriptor_handlers=owners,
        charter_complete=complete,
    )
    try:
        if retirement_fails:
            with pytest.raises(ServerError, match="retirement failed"):
                handle(lease)
            assert completed == []
            assert sent == []
        else:
            handle(lease)
            assert completed == [True]
            assert sent == [{"state": "READY"}]
        for descriptor in received:
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(descriptor)
    finally:
        for _, descriptor in pairs:
            os.close(descriptor)
        lease.close()
        peer.close()
