"""H3 audit scratch: shared helpers (paths point at the review copy, never at the tree)."""

import asyncio
import gc
import pathlib
import sys
import time
import warnings

WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(WORK / "src"), str(WORK)]

from tests.contract.stream.loopback_kit import LOOPBACK_DEADLINES, loopback, settings_for  # noqa: E402
from tests.contract.stream.scripted_server import (  # noqa: E402
    OP_CLOSE,
    OP_CONT,
    OP_PING,
    OP_TEXT,
    ScriptedWsServer,
    raw_frame,
)
from trader.adapters.base.transport.ws_transport import (  # noqa: E402
    WebSocketStreamSession,
    WebSocketStreamTransport,
)
from trader_domain.clock import ManualClock, NS_PER_MS  # noqa: E402
from trader_domain.stream_seam import (  # noqa: E402
    StreamClosedError,
    StreamDeadlines,
    StreamFault,
    StreamRefusedError,
    StreamRoute,
    StreamTarget,
)

__all__ = [
    "LOOPBACK_DEADLINES",
    "OP_CLOSE",
    "OP_CONT",
    "OP_PING",
    "OP_TEXT",
    "ManualClock",
    "NS_PER_MS",
    "ScriptedWsServer",
    "StreamClosedError",
    "StreamDeadlines",
    "StreamFault",
    "StreamRefusedError",
    "StreamRoute",
    "StreamTarget",
    "WebSocketStreamSession",
    "WebSocketStreamTransport",
    "loopback",
    "raw_frame",
    "settings_for",
    "run",
    "now",
]

UNRAISABLE: list[str] = []


def _hook(unraisable: "sys.UnraisableHookArgs") -> None:
    UNRAISABLE.append(f"{type(unraisable.exc_value).__name__}: {unraisable.exc_value}"[:200])


sys.unraisablehook = _hook
warnings.simplefilter("always", ResourceWarning)
_shown: list[str] = []


def _showwarning(message, category, filename, lineno, file=None, line=None):  # type: ignore[no-untyped-def]
    _shown.append(f"{category.__name__}: {str(message)[:160]}")


warnings.showwarning = _showwarning  # type: ignore[assignment]


def run(coro, *, selector: bool = False):  # type: ignore[no-untyped-def]
    """Run on a fresh loop (Proactor by default), collect garbage, report warnings."""
    factory = asyncio.SelectorEventLoop if selector else None
    result = asyncio.run(coro, loop_factory=factory)
    gc.collect()
    return result


def drain_warnings() -> list[str]:
    out = list(_shown) + [f"unraisable {u}" for u in UNRAISABLE]
    _shown.clear()
    UNRAISABLE.clear()
    return out


def now() -> float:
    return time.perf_counter()
