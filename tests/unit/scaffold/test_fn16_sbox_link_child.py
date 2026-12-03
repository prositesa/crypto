"""Closed FN16 child DATA protocol, without peer/authority or runtime acceptance claims."""

from __future__ import annotations

import socket
import threading
from typing import TYPE_CHECKING

import pytest
from scripts import linux_uid_peer_fixture as fixture

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

if TYPE_CHECKING:
    from collections.abc import Mapping

ADDRESS = "\0si5-peer-0123456789abcdef0123456789abcdef"


def test_exact_closed_fn16_plan_keeps_original_sender_plan_usable() -> None:
    assert fixture.validate_fn16_plan({"case": fixture.FN16_CASE, "address": ADDRESS}) == ADDRESS
    original = fixture.validate_plan(
        {
            "uid": 1012,
            "address": ADDRESS,
            "data": "",
            "later": [],
            "before_ms": 0,
            "finish_write": False,
        }
    )
    assert original.uid == 1012
    assert original.address == ADDRESS


@pytest.mark.parametrize("extra", ["uid", "program", "module", "path", "cookie", "env", "key"])
def test_fn16_plan_refuses_any_extra_caller_field(extra: str) -> None:
    with pytest.raises(fixture.FixtureError, match="native UID fixture refused"):
        fixture.validate_fn16_plan(
            {"case": fixture.FN16_CASE, "address": ADDRESS, extra: "declared"}
        )


@pytest.mark.parametrize(
    "address",
    [
        "/run/sbox-local/web.sock",
        "/tmp/si5-peer-fs-0123456789abcdef0123456789abcdef/root.sock",  # noqa: S108 -- Rejected DATA only; never opened.
        "\0another-peer-0123456789abcdef0123456789abcdef",
        ADDRESS + "x",
        "",
        1012,
    ],
)
def test_fn16_plan_cannot_choose_a_filesystem_endpoint_or_different_namespace(
    address: object,
) -> None:
    with pytest.raises(fixture.FixtureError, match="native UID fixture refused"):
        fixture.validate_fn16_plan({"case": fixture.FN16_CASE, "address": address})


def test_control_uses_closed_actions_and_reaps_original_broker_result() -> None:
    """Only the control channel is modeled here; no socket is admitted as a peer."""
    parent, child = socket.socketpair()
    parent.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    child.settimeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    errors: list[BaseException] = []
    observed: list[Mapping[str, object]] = []

    def broker() -> None:
        try:
            fixture._send(child, {"case": fixture.FN16_CASE, "pid": 12345, "ready": True})
            observed.append(fixture._receive(child))
            fixture._send(child, {"action": "view", "answer": {"declared": True}})
            observed.append(fixture._receive(child))
            fixture._send(child, {"pid": 12345, "exit": 0})
        except BaseException as error:  # noqa: BLE001 -- Retain actual thread failures.
            errors.append(error)
        finally:
            child.close()

    worker = threading.Thread(target=broker)
    client = fixture.Fn16SboxLink(parent)
    worker.start()
    try:
        assert client.ready() == 12345
        with pytest.raises(fixture.FixtureError, match="native UID fixture refused"):
            client.action("arbitrary-program")
        assert client.action("view") == {"declared": True}
        client.close()
    finally:
        parent.close()
        worker.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not worker.is_alive()
    assert not errors
    assert observed == [{"action": "view"}, {"action": "stop"}]
