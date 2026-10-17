"""Reproductions: run a snippet on the clean copy (work3) and again with one mutation applied."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(r"C:/Users/NSDAA/CRYPTO/.cache/review/A-mutation")
WORK = ROOT / "work3"
PY = r"C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"


def run_snippet(code: str) -> str:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{WORK / 'src'}{os.pathsep}{WORK}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(  # noqa: S603
        [PY, "-X", "utf8", "-c", textwrap.dedent(code)],
        cwd=WORK, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300, check=False,
    )
    return (proc.stdout + proc.stderr).strip()[-1500:]


def compare(name: str, file: str, old: str, new: str, code: str) -> None:
    path = WORK / file
    original = path.read_text(encoding="utf-8")
    assert original.count(old) == 1, (name, original.count(old))
    print(f"=== {name}")
    print("clean  :", run_snippet(code).replace("\n", "\n         "))
    path.write_text(original.replace(old, new, 1), encoding="utf-8", newline="")
    try:
        print("mutant :", run_snippet(code).replace("\n", "\n         "))
    finally:
        path.write_text(original, encoding="utf-8", newline="")


BOOK = """
from decimal import Decimal as D
from trader_domain.order_book import DepthSnapshot, LocalOrderBook
book = LocalOrderBook("BTCUSDT", 100, 1)
snap = DepthSnapshot(last_update_id=10, event_ms=1, tx_ms=1,
    bids=((D("99"), D("1")), (D("98"), D("1")), (D("97"), D("1"))),
    asks=((D("100"), D("1")), (D("101"), D("1")), (D("102"), D("1"))), requested_limit=1000)
print(book.load_snapshot(snap))
for n in (2, 3):
    v = book.view(n)
    print("view(%d): bids listed=%d complete_bid=%s bid_frontier=%s" % (n, len(v.bids), v.complete_bid, v.bid_frontier))
"""

CANDLE = """
from decimal import Decimal as D
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.market_models import KlineBar
bar = KlineBar(open_time_ms=0, close_time_ms=59999, open=D(1), high=D(1), low=D(1), close=D(1),
    volume=D(0), quote_volume=D(0), trades=0, taker_buy_volume=D(0), taker_buy_quote_volume=D(0))
c = Candle.from_bar(symbol="BTCUSDT", timeframe=Timeframe.M1, kind=CandleKind.TRADE,
    source=CandleSource.STREAM, bar=bar, closed=False)
print("from_bar(closed=False).closed =", c.closed)
"""

ALIGN = """
from decimal import Decimal as D
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
try:
    c = Candle(symbol="BTCUSDT", timeframe=Timeframe.H1, kind=CandleKind.TRADE, source=CandleSource.REST,
        open_time_ms=60_000, close_time_ms=60_000 + 3_600_000 - 1, open=D(1), high=D(1), low=D(1),
        close=D(1), volume=D(0), quote_volume=D(0), trades=0, taker_buy_volume=D(0),
        taker_buy_quote_volume=D(0), closed=True)
    print("accepted a 1h candle that opens at 00:01:00 UTC")
except ValueError as exc:
    print("refused:", exc)
"""

TWO_SIDED = """
from decimal import Decimal as D
from trader_domain.market_models import BookTop, DataSource
def top(bid, bq, ask, aq):
    return BookTop(symbol="BTCUSDT", bid=D(bid), bid_qty=D(bq), ask=D(ask), ask_qty=D(aq),
        update_id=1, event_ms=1, tx_ms=1, source=DataSource.STREAM)
print("zero bid price :", top("0", "1", "2", "1").is_two_sided)
print("zero ask price :", top("1", "1", "0", "1").is_two_sided)
print("zero bid qty   :", top("1", "0", "2", "1").is_two_sided)
print("zero ask qty   :", top("1", "1", "2", "0").is_two_sided)
"""

RETRY0 = """
from trader.adapters.base.transport.stream_policy import parse_retry_after
from trader_domain.stream_seam import StreamFault, StreamFaultPhase, StreamFaultClass, StreamFaultReason
seconds = parse_retry_after("0")
print("parse_retry_after('0') =", seconds)
try:
    StreamFault(StreamFaultPhase.HANDSHAKE, StreamFaultClass.REFUSED, StreamFaultReason.HTTP_STATUS, "x",
                http_status=429, retry_after_s=seconds)
    print("fault built")
except ValueError as exc:
    print("ValueError escapes the transport:", exc)
"""

CHAIN = """
import ssl
from trader.adapters.base.transport.faults import classify_stream_open_error
reset = RuntimeError("opening failed"); reset.__cause__ = ConnectionResetError()
verify = RuntimeError("opening failed"); verify.__cause__ = ssl.SSLCertVerificationError(1, "bad cert")
print("wrapped reset  ->", classify_stream_open_error(reset)[:2])
print("wrapped x509   ->", classify_stream_open_error(verify)[:2])
"""

LEAK = """
import asyncio, gc
from tests.contract.stream.loopback_kit import loopback, run, SHORT_CLOSE_DEADLINES
from trader_domain.stream_seam import StreamRoute
async def scenario():
    async with loopback() as kit:
        for _ in range(15):
            session = await kit.connect(deadlines=SHORT_CLOSE_DEADLINES)
            await session.close()
        return len(kit.transport._sessions), kit.transport.live_session_count
print("sessions kept after 15 connect+close cycles, live count:", run(scenario()))
"""

if __name__ == "__main__":
    which = set(sys.argv[1:])
    cases = [
        ("O63 view of N levels from a side of N+1 claims the side is complete", "src/trader_domain/order_book.py",
         "if levels is not None and len(side.prices) > levels:", "if levels is not None and len(side.prices) > levels + 1:", BOOK),
        ("O42 view of N levels from a side of N levels is called cut off", "src/trader_domain/order_book.py",
         "if levels is not None and len(side.prices) > levels:", "if levels is not None and len(side.prices) >= levels:", BOOK),
        ("C49 from_bar forgets the forming flag", "src/trader_domain/candles.py",
         "            closed=closed,\n        )\n\n    def to_record", "            closed=True,\n        )\n\n    def to_record", CANDLE),
        ("C13 1h candle off the hour grid", "src/trader_domain/candles.py",
         "if self.open_time_ms % length != 0:", "if self.open_time_ms % 60_000 != 0:", ALIGN),
        ("M31 two-sided ignores the bid price", "src/trader_domain/market_models.py",
         "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0",
         "return self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0", TWO_SIDED),
        ("M33 two-sided ignores the bid quantity", "src/trader_domain/market_models.py",
         "return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0",
         "return self.bid > 0 and self.ask > 0 and self.ask_qty > 0", TWO_SIDED),
        ("Q35 Retry-After 0", "src/trader_domain/stream_seam.py",
         '_require_int(retry_after_s, "retry_after_s", 0)', '_require_int(retry_after_s, "retry_after_s", 1)', RETRY0),
        ("FA04 cause chain not walked", "src/trader/adapters/base/transport/faults.py",
         "    for item in exception_chain(exc):\n        for kind, fault_class, reason, text in _STREAM_OPEN_RULES:",
         "    for item in (exc,):\n        for kind, fault_class, reason, text in _STREAM_OPEN_RULES:", CHAIN),
        ("W48 sessions never forgotten", "src/trader/adapters/base/transport/ws_transport.py",
         "        return self._connection.protocol.state is not State.CLOSED", "        return True", LEAK),
    ]
    for case in cases:
        if which and case[0].split()[0] not in which:
            continue
        compare(*case)


LOOP_RETRY0 = """
import asyncio
from tests.contract.stream.loopback_kit import loopback, run
from tests.contract.stream.scripted_server import ScriptedWsServer, refusal
from trader_domain.stream_seam import StreamFault
async def scenario():
    async with loopback(ScriptedWsServer(script=refusal(429, Retry_After="0"))) as kit:
        try:
            await kit.connect()
        except StreamFault as fault:
            return "StreamFault http_status=%s retry_after_s=%s" % (fault.http_status, fault.retry_after_s)
        except Exception as exc:
            return "RAW %s escapes connect(): %s" % (type(exc).__name__, exc)
print(run(scenario()))
"""

SNAP5001 = """
from decimal import Decimal as D
from trader_domain.order_book import DepthSnapshot, MAX_LEVELS_PER_SIDE
bids = tuple((D(10000 - i), D(1)) for i in range(MAX_LEVELS_PER_SIDE + 1))
asks = ((D(20000), D(1)),)
try:
    DepthSnapshot(last_update_id=1, event_ms=1, tx_ms=1, bids=bids, asks=asks)
    print("accepted a snapshot side with %d levels" % len(bids))
except ValueError as exc:
    print("refused:", exc)
"""

if __name__ == "__main__" and ("EXTRA" in sys.argv[1:] or not sys.argv[1:]):
    compare("Q35b Retry-After 0 through the real transport", "src/trader_domain/stream_seam.py",
            '_require_int(retry_after_s, "retry_after_s", 0)', '_require_int(retry_after_s, "retry_after_s", 1)', LOOP_RETRY0)
    compare("O65 snapshot side above the level cap", "src/trader_domain/order_book.py",
            "if len(levels) > MAX_LEVELS_PER_SIDE:\n        return f\"{name} holds more than {MAX_LEVELS_PER_SIDE} levels\"\n    previous",
            "if False:\n        return f\"{name} holds more than {MAX_LEVELS_PER_SIDE} levels\"\n    previous", SNAP5001)
