"""DIAG (temporary, to be reverted): owner of an abandoned loopback client transport."""

import atexit
import contextvars
import sys
import time
import weakref

_LOG: list[str] = []
_PRINTED = [False]
_TR: "weakref.WeakKeyDictionary[object, int]" = weakref.WeakKeyDictionary()
_LOST: set[int] = set()
_CLOSECALL: dict[int, int] = {}
_CHAINS: dict[int, str] = {}
_OUT: dict[int, str] = {}
_TRSEQ = [0]
_CLSEQ = [0]
_CLIENT: contextvars.ContextVar[int] = contextvars.ContextVar("diag_client", default=0)
_CLBORN: dict[int, str] = {}
_CLCLOSED: dict[int, int] = {}
_SEQ_CLIENT: dict[int, int] = {}


def _ms() -> int:
    return time.monotonic_ns() // 1_000_000


def mark(name: str) -> None:
    if len(_LOG) < 300:
        _LOG.append(f"DIAGT {name} {_ms()}")


def _flush() -> None:
    if not _PRINTED[0]:
        _PRINTED[0] = True
        for row in _LOG[:300]:
            sys.stderr.write(row[:3000] + "\n")


atexit.register(_flush)


def _coro_chain(coro: object, limit: int) -> list[str]:
    out: list[str] = []
    while coro is not None and len(out) < limit:
        code = getattr(coro, "cr_code", None) or getattr(coro, "gi_code", None) or getattr(coro, "ag_code", None)
        frame = getattr(coro, "cr_frame", None) or getattr(coro, "gi_frame", None) or getattr(coro, "ag_frame", None)
        if code is None:
            break
        out.append(f"{code.co_filename.rsplit('/', 1)[-1]}:{frame.f_lineno if frame else 0}:{code.co_qualname}")
        coro = getattr(coro, "cr_await", None) or getattr(coro, "gi_yieldfrom", None) or getattr(coro, "ag_await", None)
    return out


def chain() -> str:
    import asyncio  # noqa: PLC0415

    try:
        task = asyncio.current_task()
    except RuntimeError:
        return "no-loop"
    if task is None:
        return "-"
    return task.get_name()[:80] + " " + " > ".join(_coro_chain(task.get_coro(), 60)[-30:])


def parents() -> str:
    import asyncio  # noqa: PLC0415

    rows = []
    try:
        tasks = asyncio.all_tasks()
    except RuntimeError:
        return "no-loop"
    for task in tasks:
        out = _coro_chain(task.get_coro(), 80)
        if any("connect_tcp" in row for row in out) and "try_connect" not in task.get_name():
            rows.append(task.get_name()[:80] + ": " + " > ".join(out)[:2600])
    return " ## ".join(rows)


def track() -> None:
    import asyncio.selector_events as se  # noqa: PLC0415

    import anyio  # noqa: PLC0415
    import httpx2  # noqa: PLC0415

    cls = se._SelectorSocketTransport
    if getattr(cls, "_diag_tracked", False):
        return
    orig = cls.__init__

    def init(self, *a, **k):  # type: ignore[no-untyped-def]
        orig(self, *a, **k)
        try:
            _TRSEQ[0] += 1
            seq = _TRSEQ[0]
            _TR[self] = seq
            self._diag_seq = seq
            own = chain()
            if "connect_tcp" in own:
                local = self.get_extra_info("sockname")
                remote = self.get_extra_info("peername")
                lp = local[1] if isinstance(local, tuple) else None
                rp = remote[1] if isinstance(remote, tuple) else None
                _CHAINS[seq] = f"born={_ms()} l={lp} r={rp} OWN {own[:600]} || PARENTS {parents()[:5200]}"
            weakref.finalize(self, _gone, seq)
        except Exception:  # noqa: BLE001
            pass

    lost_orig = se._SelectorTransport._call_connection_lost

    def lost(self, exc):  # type: ignore[no-untyped-def]
        seq = getattr(self, "_diag_seq", None)
        if seq is not None:
            _LOST.add(seq)
        return lost_orig(self, exc)

    close_orig = se._SelectorTransport.close

    def close(self):  # type: ignore[no-untyped-def]
        seq = getattr(self, "_diag_seq", None)
        if seq is not None and seq not in _CLOSECALL:
            _CLOSECALL[seq] = _ms()
        return close_orig(self)

    abort_orig = se._SelectorTransport.abort

    def abort(self):  # type: ignore[no-untyped-def]
        seq = getattr(self, "_diag_seq", None)
        if seq is not None and seq not in _CLOSECALL:
            _CLOSECALL[seq] = -_ms()
        return abort_orig(self)

    ct_orig = anyio.connect_tcp

    async def ct(*a, **k):  # type: ignore[no-untyped-def]
        start = _TRSEQ[0]
        client = _CLIENT.get()
        try:
            stream = await ct_orig(*a, **k)
        except BaseException as exc:
            for seq in range(start + 1, _TRSEQ[0] + 1):
                if seq in _CHAINS:
                    _OUT.setdefault(seq, f"connect_tcp-raised:{type(exc).__name__}@{_ms()}")
                    _SEQ_CLIENT.setdefault(seq, client)
            raise
        seq = getattr(getattr(stream, "_transport", None), "_diag_seq", None)
        if seq is not None:
            _OUT[seq] = f"returned@{_ms()}"
            _SEQ_CLIENT[seq] = client
        return stream

    send_orig = httpx2.AsyncClient.send

    async def send(self, *a, **k):  # type: ignore[no-untyped-def]
        cid = getattr(self, "_diag_cid", 0)
        if cid == 0:
            _CLSEQ[0] += 1
            cid = _CLSEQ[0]
            self._diag_cid = cid
            if len(_CLBORN) < 5000:
                _CLBORN[cid] = f"first_send={_ms()} {chain()[:2600]}"
        token = _CLIENT.set(cid)
        try:
            return await send_orig(self, *a, **k)
        finally:
            _CLIENT.reset(token)

    aclose_orig = httpx2.AsyncClient.aclose

    async def aclose(self):  # type: ignore[no-untyped-def]
        cid = getattr(self, "_diag_cid", 0)
        if cid:
            _CLCLOSED.setdefault(cid, _ms())
        return await aclose_orig(self)

    cls.__init__ = init
    se._SelectorTransport._call_connection_lost = lost
    se._SelectorTransport.close = close
    se._SelectorTransport.abort = abort
    anyio.connect_tcp = ct
    httpx2.AsyncClient.send = send
    httpx2.AsyncClient.aclose = aclose
    cls._diag_tracked = True


def census(tag: str) -> None:
    rows = sorted(_TR.items(), key=lambda kv: kv[1])
    open_rows = [(t, s) for t, s in rows if s not in _LOST]
    _LOG.append(f"DIAGC {tag} {_ms()} tracked={len(rows)} not_lost={len(open_rows)} born_total={_TRSEQ[0]}")
    for t, seq in open_rows[:30]:
        try:
            closing = t.is_closing()
            sock = t.get_extra_info("socket")
            fd = sock.fileno() if sock is not None else -1
        except Exception as exc:  # noqa: BLE001
            closing, fd = type(exc).__name__, -2
        _LOG.append(
            f"DIAGC {tag} seq={seq} fd={fd} closing={closing} close_call={_CLOSECALL.get(seq)}"
            f" out={_OUT.get(seq)} client={_SEQ_CLIENT.get(seq)} {(_CHAINS.get(seq) or 'non-connect')[:400]}"
        )


def _gone(seq: int) -> None:
    if seq in _LOST:
        return
    _flush()
    cid = _SEQ_CLIENT.get(seq, 0)
    sys.stderr.write(
        f"DIAGL abandoned-open seq={seq} gc={_ms()} close_call={_CLOSECALL.get(seq)} out={_OUT.get(seq)}"
        f" client={cid} client_closed={_CLCLOSED.get(cid)} {(_CHAINS.get(seq) or 'non-connect')[:6000]}\n"
        f"DIAGL client={cid} {(_CLBORN.get(cid) or '?')[:2800]}\n"
    )
