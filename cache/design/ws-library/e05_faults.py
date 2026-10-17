"""How a clean close, an abrupt reset, malformed frames, silence, refusals and slow handshakes surface in the client.

usage: e05_faults.py <proactor|selector> [case ...]
"""
import asyncio
import json
import os
import ssl
import sys
import time
from http import HTTPStatus

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

loopname = sys.argv[1]
only = sys.argv[2:]


def chain(e):
    out, seen = [], set()
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        item = {"type": f"{type(e).__module__}.{type(e).__name__}", "msg": str(e)[:110]}
        if isinstance(e, OSError):
            item["winerror"] = getattr(e, "winerror", None)
            item["errno"] = e.errno
        out.append(item)
        e = e.__cause__ or (e.__context__ if not e.__suppress_context__ else None)
    return out


async def observe(port, *, uri_path="/", decode=True, timeout=12.0, ctx=None, connector=connect, host="127.0.0.1", **ckw):
    t0 = time.monotonic()
    res = {}
    msgs = []
    kw = dict(compression=None, ping_interval=None, proxy=None, max_size=ckw.pop("max_size", 2**20))
    kw.update(ckw)
    scheme = "wss" if ctx is not None else "ws"
    if ctx is not None:
        kw["ssl"] = ctx
    try:
        async with asyncio.timeout(timeout):
            ws = await connector(f"{scheme}://{host}:{port}{uri_path}", **kw)
    except BaseException as e:  # noqa: BLE001
        res.update(phase="connect", dt=round(time.monotonic() - t0, 3), exc=chain(e))
        if isinstance(e, InvalidStatus):
            res["status"] = e.response.status_code
            res["headers"] = {k: v for k, v in e.response.headers.items() if k.lower() in ("retry-after", "location")}
        return res
    try:
        async with asyncio.timeout(timeout):
            while True:
                m = await ws.recv(decode=decode)
                msgs.append(m if isinstance(m, str) else bytes(m))
    except ConnectionClosed as e:
        res.update(phase="recv", dt=round(time.monotonic() - t0, 3), exc=chain(e), rcvd=str(e.rcvd), sent=str(e.sent),
                   rcvd_then_sent=e.rcvd_then_sent, ws_close_code=ws.close_code, ws_close_reason=ws.close_reason,
                   parser_exc=repr(ws.protocol.parser_exc), recv_exc=repr(ws.recv_exc))
    except BaseException as e:  # noqa: BLE001
        res.update(phase="recv-nonclosed", dt=round(time.monotonic() - t0, 3), exc=chain(e), ws_state=ws.state.name)
        ws.transport.abort()
    res["n_msgs"] = len(msgs)
    res["msgs_head"] = [m[:30] for m in msgs[:3]]
    return res


CASES = {}


def case(f):
    CASES[f.__name__] = f
    return f


async def run_server_case(action, *, observe_kw=None, **server_kw):
    async def h(ws):
        await action(ws)

    s, p = await ts.start(h, **server_kw)
    try:
        return await observe(p, **(observe_kw or {}))
    finally:
        s.close()


@case
async def close_1000():
    return await run_server_case(lambda ws: ws.close(1000, "bye"))


@case
async def close_1001_going_away():
    return await run_server_case(lambda ws: ws.close(1001, "going away"))


@case
async def close_1011():
    return await run_server_case(lambda ws: ws.close(1011, "server error"))


@case
async def close_1008_policy():
    return await run_server_case(lambda ws: ws.close(1008, "policy"))


@case
async def close_4000_app():
    return await run_server_case(lambda ws: ws.close(4000, "app"))


@case
async def tcp_fin_no_close_frame():
    async def a(ws):
        ts.fin_without_close_frame(ws)
        await asyncio.sleep(0.2)

    return await run_server_case(a)


@case
async def tcp_reset():
    async def a(ws):
        await ws.send("hello")
        await asyncio.sleep(0.1)
        ts.reset_connection(ws)
        await asyncio.sleep(0.2)

    return await run_server_case(a)


def raw_case(raw, *, decode=True, observe_kw=None, hold=1.0, close_after=None):
    async def a(ws):
        ts.send_raw(ws, raw)
        await asyncio.sleep(hold)
        if close_after:
            await ws.close()

    return run_server_case(a, observe_kw={"decode": decode, **(observe_kw or {})})


@case
async def malformed_reserved_bits():
    return await raw_case(ts.raw_frame(ts.OP_TEXT, b"x", rsv=4))


@case
async def malformed_unknown_opcode():
    return await raw_case(ts.raw_frame(0x3, b"x"))


@case
async def malformed_fragmented_ping():
    return await raw_case(ts.raw_frame(ts.OP_PING, b"x", fin=False))


@case
async def malformed_masked_server_frame():
    return await raw_case(ts.raw_frame(ts.OP_TEXT, b"x", mask=True))


@case
async def malformed_continuation_without_start():
    return await raw_case(ts.raw_frame(ts.OP_CONT, b"x"))


@case
async def malformed_oversize_ping_payload():
    return await raw_case(ts.raw_frame(ts.OP_PING, b"x" * 200))


@case
async def invalid_utf8_text_decode_true():
    return await raw_case(ts.raw_frame(ts.OP_TEXT, b"\xff\xfe\xfa"), decode=True)


@case
async def invalid_utf8_text_decode_false():
    return await raw_case(ts.raw_frame(ts.OP_TEXT, b"\xff\xfe\xfa"), decode=False, hold=0.3, close_after=True)


@case
async def oversize_message_over_max_size():
    async def a(ws):
        await ws.send("a" * 5000)
        await asyncio.sleep(1)

    return await run_server_case(a, max_size=None, observe_kw={"max_size": 1000})


@case
async def frame_announces_huge_length():
    return await raw_case(ts.raw_frame(ts.OP_TEXT, b"", length_override=2**40), observe_kw={"max_size": 1000})


@case
async def fragmented_message_with_ping_between():
    async def a(ws):
        ts.send_raw(ws, ts.raw_frame(ts.OP_TEXT, b"hel", fin=False))
        await asyncio.sleep(0.05)
        ts.send_raw(ws, ts.raw_frame(ts.OP_PING, b"p"))
        await asyncio.sleep(0.05)
        ts.send_raw(ws, ts.raw_frame(ts.OP_CONT, b"lo", fin=True))
        await asyncio.sleep(0.05)
        await ws.close()

    return await run_server_case(a)


@case
async def server_stops_answering_pings_but_streams_data_keepalive_on():
    async def a(ws):
        ts.stop_answering_pings(ws)
        for i in range(60):
            await ws.send(f"data {i}")
            await asyncio.sleep(0.1)

    return await run_server_case(a, observe_kw={"ping_interval": 0.5, "ping_timeout": 0.5})


@case
async def silent_server_keepalive_off_recv_hangs():
    async def a(ws):
        await asyncio.sleep(30)

    return await run_server_case(a, observe_kw={"timeout": 4.0})


@case
async def silent_server_keepalive_on():
    async def a(ws):
        ts.stop_answering_pings(ws)
        await asyncio.sleep(30)

    return await run_server_case(a, observe_kw={"ping_interval": 1.0, "ping_timeout": 1.0, "timeout": 8.0})


async def refused(status, **headers):
    async def a(ws):
        pass

    return await run_server_case(a, process_request=ts.refuse_with(status, **headers))


@case
async def handshake_403():
    return await refused(403)


@case
async def handshake_429_retry_after():
    return await refused(429, Retry_After="7")


@case
async def handshake_418():
    return await refused(418)


def redirecting(connector):
    async def a(ws):
        await ws.send("arrived")
        await ws.close()

    def pr(connection, request):
        if request.path == "/old":
            resp = connection.respond(HTTPStatus.MOVED_PERMANENTLY, "moved\n")
            resp.headers["Location"] = "/new"
            return resp
        return None

    return run_server_case(a, process_request=pr, observe_kw={"uri_path": "/old", "connector": connector})


@case
async def handshake_redirect_followed_by_default():
    return await redirecting(connect)


@case
async def handshake_redirect_refused_by_subclass():
    class NoRedirect(connect):
        def process_redirect(self, exc):
            return exc  # returning the same exception means: do not follow, re-raise

    return await redirecting(NoRedirect)


@case
async def handshake_slower_than_open_timeout():
    async def a(ws):
        pass

    return await run_server_case(a, process_request=ts.delay_handshake(3.0), observe_kw={"open_timeout": 1.0})


@case
async def connection_refused_closed_port():
    return await observe(1, timeout=5.0)


# --- TLS ---------------------------------------------------------------------------------
async def tls_case(client_ctx, *, host="localhost", server_hostname=None):
    async def a(ws):
        await ws.send("secure hello")
        await ws.close()

    s, p = await ts.start(a, ssl=common.server_ctx())
    try:
        extra = {}
        if server_hostname:
            extra["server_hostname"] = server_hostname
        return await observe(p, ctx=client_ctx, host=host, **extra)
    finally:
        s.close()


@case
async def tls_untrusted_self_signed_default_context():
    return await tls_case(ssl.create_default_context())


@case
async def tls_trusted_by_pinned_anchor():
    return await tls_case(common.client_ctx())


@case
async def tls_hostname_mismatch():
    # certificate has SAN localhost + 127.0.0.1; ask for a different name over the same socket
    return await tls_case(common.client_ctx(), host="127.0.0.1", server_hostname="not-the-host.example")


async def main():
    names = only or list(CASES)
    out = {"loop": type(asyncio.get_running_loop()).__name__}
    for n in names:
        try:
            out[n] = await CASES[n]()
        except BaseException as e:  # noqa: BLE001
            out[n] = {"harness_exc": repr(e)}
    print(json.dumps(out, indent=1, default=str))


common.run(main, loopname)
