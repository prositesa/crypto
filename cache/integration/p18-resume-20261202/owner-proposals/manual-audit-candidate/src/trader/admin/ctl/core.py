"""``ctl core ...``: the minimal core.sock client of P5 E17.

Owner document: .cache/p5-design/PLAN.md task E17 ("src/trader/admin/ctl new group ``core``")
and section 4.3 with AMENDMENT 5. It runs through the root wrapper, so core sees uid 0; core's
AdminApi applies the 4.3 peer matrix. This route imports no Vault, store, signer or adapter: it
speaks admin_wire over one Unix connection and prints the reply.

Commands: ``status`` (live.status), ``risk`` (risk.status), ``orders`` (orders.list),
``positions`` (account.snapshot), ``recon`` (recon.report), ``journal`` (journal.tail),
``audit verify`` (fresh full chain), ``live stop`` (one click), and ``emergency stop``,
``close-all`` and ``cancel-entries``, which
need ``--confirm`` (the one confirmation of 4.3; without it nothing is sent). No command
exists for GO LIVE, limits or resume: those are his acts on the safe-box page or the portal.

Exit codes (trader.admin.ctl.exit_codes): 0 answered or done; 1 refused by core; 2 usage or a
missing ``--confirm``; 4 core could not be reached or answered UNAVAILABLE or AUDIT_FAILED.
"""

import argparse
import asyncio
import os
import sys
from collections.abc import Callable, Coroutine, Sequence
from pathlib import Path
from typing import Final, TextIO

from trader_domain import admin_wire
from trader_domain.admin_wire import (
    AccountSnapshotRequest,
    AccountUpdate,
    AdminReply,
    AdminRequest,
    AuditVerifyRequest,
    DoneReply,
    EmergencyCancelEntriesRequest,
    EmergencyCloseOutRequest,
    EmergencyStopRequest,
    JournalTailRequest,
    LiveStatusRequest,
    LiveStopRequest,
    OrdersListRequest,
    ReadReply,
    ReconReportRequest,
    RefusalCode,
    RiskStatusRequest,
)
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError, frame_length
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

EXIT_DONE: Final = 0
EXIT_REFUSED: Final = 1
EXIT_USAGE: Final = 2
EXIT_UNAVAILABLE: Final = 4
TIMEOUT_S: Final = 15.0
_NOT_RUN: Final = frozenset({RefusalCode.UNAVAILABLE, RefusalCode.AUDIT_FAILED})
_HINT: Final = {
    RefusalCode.EDIT_ON_SAFE_BOX_PAGE: "this change is made on the safe-box page",
    RefusalCode.PEER_REFUSED: "this account may not use that verb",
    RefusalCode.CONDITION_HOLDS: "the condition still holds",
}

Exchange = Callable[[Path, AdminRequest], Coroutine[object, object, AdminReply]]


class UsageError(ValueError):
    """The arguments do not make a request; nothing was sent."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ctl core", exit_on_error=False)
    parser.add_argument("--socket", required=True, type=Path, help="core.sock (run_dir)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("risk")
    orders = commands.add_parser("orders")
    orders.add_argument("--book", required=True, choices=[b.value for b in RiskBook])
    orders.add_argument("--limit", type=int, default=50)
    commands.add_parser("positions")
    recon = commands.add_parser("recon")
    recon.add_argument("--venue", required=True, choices=[v.value for v in VenueId])
    journal = commands.add_parser("journal")
    journal.add_argument("--limit", type=int, default=50)
    audit = commands.add_parser("audit")
    audit.add_argument("action", choices=["verify"])
    live = commands.add_parser("live")
    live.add_argument("action", choices=["stop"])
    emergency = commands.add_parser("emergency")
    emergency.add_argument("action", choices=["stop"])
    emergency.add_argument("--confirm", action="store_true")
    for name in ("close-all", "cancel-entries"):
        commands.add_parser(name).add_argument("--confirm", action="store_true")
    return parser


def build_request(arguments: argparse.Namespace, request_id: str) -> AdminRequest:
    """One admin request from parsed arguments; UsageError when a confirmation is missing."""
    command = arguments.command
    base: dict[str, object] = {"v": 1, "request_id": request_id}
    try:
        return _request(command, arguments, base)
    except (ValueError, TypeError) as error:
        if isinstance(error, UsageError):
            raise
        raise UsageError("the arguments do not fit the command") from None


def _request(  # noqa: PLR0911 - one return per command
    command: str, arguments: argparse.Namespace, base: dict[str, object]
) -> AdminRequest:
    if command == "status":
        return LiveStatusRequest.model_validate({**base, "verb": "live.status"})
    if command == "risk":
        return RiskStatusRequest.model_validate({**base, "verb": "risk.status"})
    if command == "orders":
        return OrdersListRequest.model_validate(
            {
                **base,
                "verb": "orders.list",
                "book": RiskBook(arguments.book),
                "limit": arguments.limit,
            }
        )
    if command == "positions":
        return AccountSnapshotRequest.model_validate({**base, "verb": "account.snapshot"})
    if command == "recon":
        return ReconReportRequest.model_validate(
            {**base, "verb": "recon.report", "venue": VenueId(arguments.venue)}
        )
    if command == "journal":
        return JournalTailRequest.model_validate(
            {**base, "verb": "journal.tail", "limit": arguments.limit}
        )
    if command == "audit":
        return AuditVerifyRequest.model_validate({**base, "verb": "audit.verify"})
    if command == "live":
        return LiveStopRequest.model_validate({**base, "verb": "live.stop"})
    if not arguments.confirm:
        raise UsageError(f"{command} needs --confirm (one confirmation)")
    confirmed = {**base, "confirmed": True}
    if command == "emergency":
        return EmergencyStopRequest.model_validate({**confirmed, "verb": "emergency.stop"})
    if command == "close-all":
        return EmergencyCloseOutRequest.model_validate({**confirmed, "verb": "emergency.close_all"})
    return EmergencyCancelEntriesRequest.model_validate(
        {**confirmed, "verb": "emergency.cancel_entries"}
    )


async def exchange(path: Path, request: AdminRequest) -> AdminReply:
    """Send one request on one Unix connection and read its one reply."""
    async with asyncio.timeout(TIMEOUT_S):
        reader, writer = await asyncio.open_unix_connection(path)
        try:
            writer.write(admin_wire.encode_request(request))
            await writer.drain()
            header = await reader.readexactly(FRAME_HEADER_BYTES)
            body = await reader.readexactly(frame_length(header))
            return admin_wire.decode_reply(header + body)
        finally:
            writer.close()


def _value(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def render(reply: AdminReply) -> tuple[list[str], int]:
    """The printed lines and the exit code of one reply."""
    if isinstance(reply, ReadReply | AccountUpdate):
        lines = [" ".join(f"{name}={_value(value)}" for name, value in row) for row in reply.rows]
        return (lines or ["(nothing)"]), EXIT_DONE
    if isinstance(reply, DoneReply):
        tail = "" if reply.audit_id is None else f" audit={reply.audit_id}"
        code = "" if reply.code is None else f" code={reply.code.value}"
        return [f"DONE {reply.of.value}{tail}{code}"], EXIT_DONE
    hint = _HINT.get(reply.code)
    line = f"REFUSED {reply.code.value}" + ("" if hint is None else f": {hint}")
    return [line], EXIT_UNAVAILABLE if reply.code in _NOT_RUN else EXIT_REFUSED


def main(
    argv: Sequence[str] | None = None,
    *,
    out: TextIO | None = None,
    send: Exchange = exchange,
    request_id: str | None = None,
) -> int:
    stream = sys.stdout if out is None else out
    words = list(sys.argv[2:] if argv is None else argv)
    try:
        arguments = _parser().parse_args(words)
        request = build_request(arguments, request_id or f"ctl-{os.getpid()}")
    except (argparse.ArgumentError, UsageError) as error:
        print(f"usage: {error}", file=stream)
        return EXIT_USAGE
    except SystemExit:
        return EXIT_USAGE
    path = arguments.socket
    if not path.is_absolute():
        print("usage: --socket is an absolute path", file=stream)
        return EXIT_USAGE
    try:
        reply = asyncio.run(send(path, request))
    except (OSError, TimeoutError, WireError, asyncio.IncompleteReadError):
        print("core is not reachable", file=stream)
        return EXIT_UNAVAILABLE
    lines, code = render(reply)
    for line in lines:
        print(line, file=stream)
    return code
