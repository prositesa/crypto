"""P5 E17 ``ctl core``: requests per command, one confirmation, replies and exit codes."""

import asyncio
import io
from pathlib import Path

import pytest

from trader.admin.ctl import core
from trader_domain import admin_wire
from trader_domain.admin_wire import (
    AdminReply,
    AdminRequest,
    AdminVerb,
    DoneReply,
    ReadReply,
    RefusalCode,
    RefusedReply,
)
from trader_domain.health_wire import FRAME_HEADER_BYTES, frame_length

SOCKET = "/run/trader/core.sock"


class Recorder:
    def __init__(self, reply: AdminReply | None = None, error: Exception | None = None) -> None:
        self.sent: list[tuple[Path, AdminRequest]] = []
        self.reply = reply
        self.error = error

    async def __call__(self, path: Path, request: AdminRequest) -> AdminReply:
        self.sent.append((path, request))
        if self.error is not None:
            raise self.error
        if self.reply is not None:
            return self.reply
        return DoneReply(
            v=1,
            request_id=request.request_id,
            verb="done",
            of=AdminVerb(request.verb),
            audit_id=None,
            code=None,
        )


def run(words: list[str], send: Recorder) -> tuple[int, str]:
    out = io.StringIO()
    code = core.main(["--socket", SOCKET, *words], out=out, send=send, request_id="t1")
    return code, out.getvalue()


@pytest.mark.parametrize(
    ("words", "verb"),
    [
        (["status"], "live.status"),
        (["risk"], "risk.status"),
        (["orders", "--book", "LIVE"], "orders.list"),
        (["positions"], "account.snapshot"),
        (["recon", "--venue", "BYBIT"], "recon.report"),
        (["journal", "--limit", "5"], "journal.tail"),
        (["audit", "verify"], "audit.verify"),
        (["live", "stop"], "live.stop"),
        (["emergency", "stop", "--confirm"], "emergency.stop"),
        (["close-all", "--confirm"], "emergency.close_all"),
        (["cancel-entries", "--confirm"], "emergency.cancel_entries"),
    ],
)
def test_each_command_sends_its_one_verb(words: list[str], verb: str) -> None:
    send = Recorder()
    code, _ = run(words, send)
    assert code == core.EXIT_DONE
    ((path, request),) = send.sent
    assert path == Path(SOCKET)
    assert request.verb == verb
    assert request.request_id == "t1"


@pytest.mark.parametrize("words", [["emergency", "stop"], ["close-all"], ["cancel-entries"]])
def test_a_one_confirmation_command_sends_nothing_without_confirm(words: list[str]) -> None:
    send = Recorder()
    code, text = run(words, send)
    assert code == core.EXIT_USAGE
    assert "--confirm" in text
    assert send.sent == []


@pytest.mark.parametrize(
    "words",
    [
        ["go-live"],
        ["live", "go"],
        ["limits", "set"],
        ["resume"],
        ["orders"],
        ["orders", "--book", "LIVE", "--limit", "0"],
        ["recon", "--venue", "NOWHERE"],
    ],
)
def test_no_go_live_limits_or_resume_command_and_bad_arguments_are_usage(
    words: list[str],
) -> None:
    send = Recorder()
    code, _ = run(words, send)
    assert code == core.EXIT_USAGE
    assert send.sent == []


def test_a_relative_socket_is_usage() -> None:
    send = Recorder()
    code = core.main(["--socket", "core.sock", "status"], out=io.StringIO(), send=send)
    assert code == core.EXIT_USAGE
    assert send.sent == []


def test_rows_are_printed_and_refusals_map_to_exit_codes() -> None:
    rows = ReadReply(
        v=1,
        request_id="t1",
        verb="live.status",
        as_of_utc_ns=1,
        rows=((("live_authorized", False), ("lva_id", None), ("stage", "CONTROLLED")),),
    )
    code, text = run(["status"], Recorder(rows))
    assert (code, text) == (core.EXIT_DONE, "live_authorized=no lva_id=- stage=CONTROLLED\n")
    for refusal, expected in (
        (RefusalCode.PEER_REFUSED, core.EXIT_REFUSED),
        (RefusalCode.CONDITION_HOLDS, core.EXIT_REFUSED),
        (RefusalCode.EDIT_ON_SAFE_BOX_PAGE, core.EXIT_REFUSED),
        (RefusalCode.UNAVAILABLE, core.EXIT_UNAVAILABLE),
        (RefusalCode.AUDIT_FAILED, core.EXIT_UNAVAILABLE),
    ):
        reply = RefusedReply(v=1, request_id="t1", verb="refused", code=refusal)
        code, text = run(["live", "stop"], Recorder(reply))
        assert code == expected
        assert text.startswith(f"REFUSED {refusal.value}")


def test_an_unreachable_core_is_exit_4() -> None:
    code, text = run(["live", "stop"], Recorder(error=ConnectionRefusedError()))
    assert (code, text) == (core.EXIT_UNAVAILABLE, "core is not reachable\n")


def test_exchange_speaks_one_frame_each_way_on_a_unix_socket(tmp_path: Path) -> None:
    path = tmp_path / "core.sock"
    seen: list[AdminRequest] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        header = await reader.readexactly(FRAME_HEADER_BYTES)
        request = admin_wire.decode_request(header + await reader.readexactly(frame_length(header)))
        seen.append(request)
        writer.write(
            admin_wire.encode_reply(
                DoneReply(
                    v=1,
                    request_id=request.request_id,
                    verb="done",
                    of=AdminVerb(request.verb),
                    audit_id=None,
                    code=None,
                )
            )
        )
        await writer.drain()
        writer.close()

    async def case() -> AdminReply:
        server = await asyncio.start_unix_server(serve, path=str(path))
        async with server:
            request = admin_wire.LiveStopRequest(v=1, request_id="u1", verb="live.stop")
            return await core.exchange(path, request)

    reply = asyncio.run(case())
    assert isinstance(reply, DoneReply)
    assert reply.of is AdminVerb.LIVE_STOP
    assert [r.verb for r in seen] == ["live.stop"]
