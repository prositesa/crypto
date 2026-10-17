"""E1c: the proposed fix of the connect-cancel leak, applied by monkeypatch, then the same sweep."""

import asyncio
import sys

import e1_connect_race as e1
from common import drain_warnings, run
from trader.adapters.base.transport import ws_transport
from trader_domain.stream_seam import StreamClosedError


async def _open_tracked_fixed(self, target, deadlines, tls):  # type: ignore[no-untyped-def]
    task = asyncio.create_task(self._open(target, deadlines, tls))
    self._connects.add(task)
    self._opening += 1
    try:
        return await task
    except asyncio.CancelledError:
        # THE FIX: the handshake finished in the turn the caller was cancelled
        if task.done() and not task.cancelled() and task.exception() is None:
            task.result().transport.abort()
        current = asyncio.current_task()
        if self._is_closed() and current is not None and current.cancelling() == 0:
            raise StreamClosedError("the transport is closed") from None
        raise
    finally:
        self._opening -= 1
        self._connects.discard(task)


ws_transport.WebSocketStreamTransport._open_tracked = _open_tracked_fixed  # type: ignore[method-assign]


def main() -> int:
    selector = "--selector" in sys.argv
    leaks = []
    for turns in e1.TURNS:
        outcome, held, live, after, open_t = run(e1.sweep_case(turns, None), selector=selector)
        warn = drain_warnings()
        if outcome == "cancelled" and (held or after):
            leaks.append(turns)
        print(f"turns={turns:2d} outcome={outcome:9s} server_open_1s={held} after_aclose={after} client_open={open_t} warnings={warn[:2]}")
    print("FIXED copy leaked at turns:", leaks)
    return 0


if __name__ == "__main__":
    sys.exit(main())
