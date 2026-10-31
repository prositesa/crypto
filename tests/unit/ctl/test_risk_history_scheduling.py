"""DATA history wire equivalence and actual asyncio timer-order/cancellation controls."""

import asyncio
from decimal import Decimal

import pytest

from tests.unit.binance_read.scripted import query_of, response
from tests.unit.ctl.risk_support import PublicScenarioHttp
from trader.adapters.base.transport import Deadlines, HttpRequest
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, ManualClock

DEADLINES = Deadlines(connect_ms=1000, write_ms=1000, read_ms=1000, total_ms=1000)


def _http() -> PublicScenarioHttp:
    # Fixed UTC affects synthetic wire rows only; scheduling uses the actual running loop.
    return PublicScenarioHttp(ManualClock(1_800_000_000_000_000_000))


def _message(frame: Timeframe = Timeframe.H1, limit: int = 499, older: bool = False) -> HttpRequest:
    end = 1_800_000_000_000 - (3000 * frame.milliseconds if older else 1)
    return HttpRequest(
        origin="https://risk-offline.example.invalid",
        path="/fapi/v1/klines",
        query=(
            ("symbol", "BTCUSDT"),
            ("interval", frame.value),
            ("limit", str(limit)),
            ("endTime", str(end)),
        ),
    )


def _original_rows(value: HttpRequest, now_ms: int) -> list[list[int | str]]:
    """Exact pre-repair price/row/bounds formula; no alternate market observation."""
    query = query_of(value)
    frame = Timeframe(query["interval"])
    step = frame.milliseconds
    end = int(query.get("endTime", str(now_ms)))
    last = min((end + 1) // step * step - step, now_ms // step * step - step)
    count = 400 if frame is Timeframe.D1 else 2160 if frame is Timeframe.H1 else 2
    oldest = now_ms // step * step - count * step
    first = max(oldest, last - (int(query["limit"]) - 1) * step)
    rows: list[list[int | str]] = []
    for opened in range(first, last + step, step):
        sequence = opened // step
        price = Decimal(1000)
        close = price + Decimal((0, 1, -1, 2)[sequence % 4]) / 10
        opening = price + Decimal((0, 1, -1, 2)[(sequence - 1) % 4]) / 10
        rows.append(
            [
                opened,
                str(opening),
                str(max(opening, close) + Decimal(".1")),
                str(min(opening, close) - Decimal(".1")),
                str(close),
                "10000",
                opened + step - 1,
                "10000000",
                100,
                "5000",
                "5000000",
                "0",
            ]
        )
    return rows


def test_history_response_yields_to_already_due_timer_consumer() -> None:
    async def scenario() -> None:
        http = _http()
        order: list[str] = []
        entered, due = asyncio.Event(), asyncio.Event()

        async def reader() -> None:
            entered.set()
            await due.wait()
            order.append("timer-reader")

        task = asyncio.create_task(reader())
        await entered.wait()
        loop = asyncio.get_running_loop()
        # An already-overdue timer; no sleep, clock adjustment, or elapsed-time assertion.
        handle = loop.call_later(-1, due.set)
        try:
            value = _message()
            reply = await http.send(value, DEADLINES)
            order.append("history-response")
            await task
            assert order == ["timer-reader", "history-response"]
            assert http.requests == [value]
            assert (
                reply.body
                == response(_original_rows(value, http.clock.now_utc_ns() // NS_PER_MS)).body
            )
        finally:
            handle.cancel()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await http.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("older", [False, True])
@pytest.mark.parametrize("limit", [2, 499])
@pytest.mark.parametrize(
    "frame",
    [
        Timeframe.M1,
        Timeframe.M3,
        Timeframe.M5,
        Timeframe.M15,
        Timeframe.M30,
        Timeframe.H1,
        Timeframe.H4,
        Timeframe.D1,
    ],
)
def test_history_checkpoint_preserves_exact_original_wire(
    frame: Timeframe,
    limit: int,
    older: bool,
) -> None:
    async def scenario() -> None:
        http = _http()
        value = _message(frame, limit, older)
        try:
            expected = response(_original_rows(value, http.clock.now_utc_ns() // NS_PER_MS))
            actual = await http.send(value, DEADLINES)
            assert actual == expected
            assert http.requests == [value]
        finally:
            await http.aclose()

    asyncio.run(scenario())


def test_cancelled_history_checkpoint_keeps_request_and_next_timer_usable() -> None:
    async def scenario() -> None:
        http = _http()
        value = _message()
        task = asyncio.create_task(http.send(value, DEADLINES))
        handle = asyncio.get_running_loop().call_soon(task.cancel)
        try:
            outcome = (await asyncio.gather(task, return_exceptions=True))[0]
            assert task.cancelled()
            assert isinstance(outcome, asyncio.CancelledError)
            assert http.requests == [value]
            reply = await http.send(value, DEADLINES)
            assert http.requests == [value, value]
            assert (
                reply.body
                == response(_original_rows(value, http.clock.now_utc_ns() // NS_PER_MS)).body
            )
        finally:
            handle.cancel()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await http.aclose()

    asyncio.run(scenario())
