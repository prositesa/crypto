"""DIAG (temporary, to be reverted): bounded scalar timers of the runtime reopen."""

import sys
import threading
import time
import weakref

_ACC: dict[str, list[int]] = {}
_KEYS: dict[str, int] = {}
_MARKS = [0]
_LOCK = threading.Lock()
_WATCH = [0]


def now() -> int:
    return time.monotonic_ns()


def mark(name: str, extra: str = "") -> None:
    if _MARKS[0] >= 400:
        return
    _MARKS[0] += 1
    with _LOCK:
        rf = list(_ACC.get("replay_full", [0, 0, 0]))
        dr = list(_ACC.get("decode_root", [0, 0, 0]))
    sys.stderr.write(
        f"DIAGT {name} {time.monotonic_ns() // 1_000_000} th={threading.get_ident() % 10000}"
        f" rf={rf[0]}/{rf[1] // 1_000_000} dr={dr[0]}/{dr[1] // 1_000_000} {extra[:700]}\n"
    )


def acc(name: str, started: int) -> None:
    add(name, time.monotonic_ns() - started)


def add(name: str, elapsed: int) -> None:
    with _LOCK:
        row = _ACC.setdefault(name, [0, 0, 0])
        row[0] += 1
        row[1] += elapsed
        row[2] = max(row[2], elapsed)


class Lap:
    __slots__ = ("p", "t")

    def __init__(self, p: str) -> None:
        self.p = p
        self.t = time.monotonic_ns()

    def step(self, n: str) -> None:
        t = time.monotonic_ns()
        add(self.p + "." + n, t - self.t)
        self.t = t


def L(p: str) -> Lap:  # noqa: N802
    return Lap(p)


def key(name: str) -> None:
    _KEYS[name] = _KEYS.get(name, 0) + 1


def dump(tag: str) -> None:
    with _LOCK:
        items = sorted(_ACC.items())
    rows = [f"{k}={v[0]}/{v[1] // 1_000_000}/{v[2] // 1_000_000}" for k, v in items]
    line = ""
    part = 0
    for row in rows[:400]:
        if len(line) + len(row) > 1500:
            sys.stderr.write(f"DIAGA {tag}#{part} {time.monotonic_ns() // 1_000_000} {line}\n")
            part += 1
            line = ""
        line += row + " "
    sys.stderr.write(f"DIAGA {tag}#{part} {time.monotonic_ns() // 1_000_000} {line}\n")


def reset() -> None:
    with _LOCK:
        _ACC.clear()


def watch(tag: str, after_s: float) -> None:
    _WATCH[0] += 1
    generation = _WATCH[0]

    def run() -> None:
        time.sleep(after_s)
        if _WATCH[0] == generation:
            dump(tag)

    threading.Thread(target=run, name="diag-watch", daemon=True).start()


_TR: "weakref.WeakKeyDictionary[object, tuple[int, int, tuple[str, ...]]]" = weakref.WeakKeyDictionary()
_LOST: set[int] = set()
_CHAINS: dict[int, str] = {}
_TRSEQ = [0]


def track() -> None:
    import asyncio.selector_events as se  # noqa: PLC0415
    import traceback  # noqa: PLC0415

    cls = se._SelectorSocketTransport
    if getattr(cls, "_diag_tracked", False):
        return
    orig = cls.__init__

    def init(self, *a, **k):  # type: ignore[no-untyped-def]
        orig(self, *a, **k)
        try:
            frames = tuple(
                f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno}:{f.name}"
                for f in traceback.extract_stack(limit=60)[:-1]
                if any(m in f.filename for m in ("/trader", "/tests/", "websockets", "httpcore", "httpx"))
            )[-6:] + (chain(),)
            _TRSEQ[0] += 1
            seq = _TRSEQ[0]
            _TR[self] = (seq, time.monotonic_ns() // 1_000_000, frames)
            try:
                local = self.get_extra_info("sockname")
                remote = self.get_extra_info("peername")
                ports = f"l={local[1] if isinstance(local, tuple) else None} r={remote[1] if isinstance(remote, tuple) else None}"
            except Exception:  # noqa: BLE001
                ports = "l=? r=?"
            _CHAINS[seq] = ports + " " + " < ".join(reversed(frames))[:1300]
            if "connect_tcp" in frames[-1]:
                _CHAINS[seq] += " || PARENTS " + parents()[:2400]
            _CHAINS[seq] = f"born={time.monotonic_ns() // 1_000_000} " + _CHAINS[seq]
            self._diag_seq = seq
            weakref.finalize(self, _gone, seq)
        except Exception:  # noqa: BLE001
            pass

    lost_orig = se._SelectorTransport._call_connection_lost

    def lost(self, exc):  # type: ignore[no-untyped-def]
        seq = getattr(self, "_diag_seq", None)
        if seq is not None:
            _LOST.add(seq)
        return lost_orig(self, exc)

    cls.__init__ = init
    se._SelectorTransport._call_connection_lost = lost
    cls._diag_tracked = True


def _gone(seq: int) -> None:
    if seq not in _LOST:
        sys.stderr.write(f"DIAGL abandoned-open seq={seq} {_CHAINS.get(seq, '?')}\n")


def census(tag: str) -> None:
    rows = sorted(_TR.items(), key=lambda kv: kv[1][0])
    sys.stderr.write(f"DIAGC {tag} n={len(rows)} {time.monotonic_ns() // 1_000_000}\n")
    for t, (seq, born, frames) in rows[:40]:
        try:
            sock = t.get_extra_info("socket")
            fd = sock.fileno() if sock is not None else -1
            local = t.get_extra_info("sockname")
            remote = t.get_extra_info("peername")
            closing = t.is_closing()
        except Exception as exc:  # noqa: BLE001
            fd, local, remote, closing = -2, None, None, type(exc).__name__
        lp = local[1] if isinstance(local, tuple) else None
        rp = remote[1] if isinstance(remote, tuple) else None
        sys.stderr.write(
            f"DIAGC {tag} seq={seq} born={born} fd={fd} closing={closing} l={lp} r={rp} "
            + " < ".join(reversed(frames))[:1400]
            + "\n"
        )


_PROF_STACK = threading.local()


def profile(codes: dict[str, object]) -> None:
    """Inclusive wall per fixed code object (PY_START..PY_RETURN/UNWIND), per thread."""
    mon = sys.monitoring
    tool = next(i for i in range(6) if mon.get_tool(i) is None)
    mon.use_tool_id(tool, "diag-profile")
    names = {id(c): n for n, c in codes.items()}

    def started(code, _o):  # type: ignore[no-untyped-def]
        n = names.get(id(code))
        if n is None:
            return
        st = getattr(_PROF_STACK, "s", None)
        if st is None:
            st = _PROF_STACK.s = []
        st.append((n, time.monotonic_ns()))

    def ended(code, _o, _v):  # type: ignore[no-untyped-def]
        n = names.get(id(code))
        if n is None:
            return
        st = getattr(_PROF_STACK, "s", None)
        if not st:
            return
        for i in range(len(st) - 1, -1, -1):
            if st[i][0] == n:
                _n, t = st.pop(i)
                add("P." + n, time.monotonic_ns() - t)
                return

    mon.register_callback(tool, mon.events.PY_START, started)
    mon.register_callback(tool, mon.events.PY_RETURN, ended)
    mon.register_callback(tool, mon.events.PY_UNWIND, ended)
    mon.set_events(tool, mon.events.PY_UNWIND)
    for c in codes.values():
        mon.set_local_events(tool, c, mon.events.PY_START | mon.events.PY_RETURN)


def chain() -> str:
    import asyncio  # noqa: PLC0415

    try:
        task = asyncio.current_task()
    except RuntimeError:
        return "no-loop"
    out = []
    coro = task.get_coro() if task is not None else None
    while coro is not None and len(out) < 40:
        code = getattr(coro, "cr_code", None) or getattr(coro, "gi_code", None) or getattr(coro, "ag_code", None)
        frame = getattr(coro, "cr_frame", None) or getattr(coro, "gi_frame", None) or getattr(coro, "ag_frame", None)
        if code is None:
            break
        out.append(f"{code.co_filename.rsplit('/', 1)[-1]}:{frame.f_lineno if frame else 0}:{code.co_qualname}")
        coro = getattr(coro, "cr_await", None) or getattr(coro, "gi_yieldfrom", None) or getattr(coro, "ag_await", None)
    return (task.get_name() if task else "-") + " " + " > ".join(out[-14:])


def parents() -> str:
    import asyncio  # noqa: PLC0415

    rows = []
    try:
        tasks = asyncio.all_tasks()
    except RuntimeError:
        return "no-loop"
    for task in tasks:
        out = []
        coro = task.get_coro()
        while coro is not None and len(out) < 60:
            code = getattr(coro, "cr_code", None) or getattr(coro, "gi_code", None) or getattr(coro, "ag_code", None)
            frame = getattr(coro, "cr_frame", None) or getattr(coro, "gi_frame", None) or getattr(coro, "ag_frame", None)
            if code is None:
                break
            out.append(f"{code.co_filename.rsplit('/', 1)[-1]}:{frame.f_lineno if frame else 0}:{code.co_qualname}")
            coro = getattr(coro, "cr_await", None) or getattr(coro, "gi_yieldfrom", None) or getattr(coro, "ag_await", None)
        if any("connect_tcp" in row for row in out) and "try_connect" not in task.get_name():
            rows.append(task.get_name() + ": " + " > ".join(out)[:1400])
    return " ## ".join(rows)
