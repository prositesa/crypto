"""Cache-only public Trade adapter against the held current P5 server source."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess


CANON = Path("C:/Users/NSDAA/CRYPTO")
BASE = "6b09955d0baa8c5b7ca8f21f6a10afcd3f44bc5b"
ROOT = CANON / ".cache/integration/p6-core-trade-adapter-01a20b61/r1"
TARGET = ROOT / "src/trader/sys/service/server.py"
if TARGET.exists():
    raise RuntimeError("Preserve previous preparation")
original = subprocess.run(
    ["git", "-C", str(CANON), "show", f"{BASE}:src/trader/sys/service/server.py"],
    check=True, capture_output=True,
).stdout
source = original.decode("utf-8")


def replace(old: str, new: str) -> None:
    global source
    if source.count(old) != 1:
        raise RuntimeError(f"Expected one exact source anchor: {old[:90]}")
    source = source.replace(old, new, 1)


replace("from trader_domain import brain_wire as bw\n", "from trader_domain import brain_wire as bw\nfrom trader_domain import trade_display as td\n")
replace("    CoreHealth,\n", "    CoreHealth,\n    CoreRequest,\n")
replace("    SubscribeRequest,\n", "    SubscribeRequest,\n    TradeDetailReply,\n    TradeDetailRequest,\n    TradeUniverseReply,\n    TradeUniverseRequest,\n")
replace("class PublicMarketHub(Protocol):\n", '''class PublicTradeBorrow(Protocol):
    """The actual Hub interest held by one native public stream."""

    def close(self) -> None: ...


class PublicMarketHub(Protocol):
''')
replace("    def health(self) -> HubHealth: ...\n", '''    def health(self) -> HubHealth: ...
    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> td.TradeUniversePage: ...
    def trade_detail(self, symbol: str) -> td.TradeSymbolDetail | None: ...
    def borrow_trade_detail(self, symbol: str) -> PublicTradeBorrow: ...
''')
replace("        request: HealthRequest | SnapshotRequest | SubscribeRequest,\n", "        request: CoreRequest,\n")
replace('''        else:
            await self._stream(reader, writer, request)

    def _health_reply''', '''        elif isinstance(request, TradeUniverseRequest):
            page = self._hub.trade_universe(
                after=request.after, revision=request.revision, limit=request.limit
            )
            await self._send(
                writer,
                TradeUniverseReply(
                    v=1, request_id=request_id, verb="trade.universe", page=page
                ),
            )
        elif isinstance(request, TradeDetailRequest):
            await self._send(
                writer,
                TradeDetailReply(
                    v=1, request_id=request_id, verb="trade.detail", symbol=request.symbol,
                    detail=self._hub.trade_detail(request.symbol),
                ),
            )
        else:
            await self._stream(reader, writer, request)

    def _health_reply''')
replace('''    ) -> None:
        subscription = self._hub.subscribe_events(
            _SUBSCRIBED_KINDS, request.symbols, EVENT_QUEUE_LENGTH, FeedPolicy.DROP_OLDEST_COUNTED
        )
''', '''    ) -> None:
        if request.details:
            await self._trade_stream(reader, writer, request)
            return
        subscription = self._hub.subscribe_events(
            _SUBSCRIBED_KINDS, request.symbols, EVENT_QUEUE_LENGTH, FeedPolicy.DROP_OLDEST_COUNTED
        )
''')
methods = '''
    @staticmethod
    async def _retire_trade_stream(
        subscriptions: tuple[EventSubscription, ...],
        borrows: tuple[PublicTradeBorrow, ...],
        disconnect: asyncio.Task[bytes] | None,
        pending: tuple[asyncio.Task[MarketEvent], ...],
    ) -> None:
        errors: list[BaseException] = []
        for subscription in subscriptions:
            try:
                subscription.close()
            except BaseException as error:  # noqa: BLE001 -- Join every actual owned resource before reraising the first error.
                errors.append(error)
        owned = (*pending, *((disconnect,) if disconnect is not None else ()))
        for task in owned:
            task.cancel()
        if owned:
            results = await asyncio.gather(*owned, return_exceptions=True)
            for task, result in zip(owned, results, strict=True):
                if isinstance(result, BaseException) and not isinstance(
                    result, asyncio.CancelledError | FeedClosedError
                ):
                    if task is not disconnect or not isinstance(result, OSError):
                        errors.append(result)
        for borrow in reversed(borrows):
            try:
                borrow.close()
            except BaseException as error:  # noqa: BLE001 -- A real close fault cannot strand the other actual borrower handles.
                errors.append(error)
        if errors:
            primary = errors[0]
            if len(errors) > 1:
                primary.__cause__ = BaseExceptionGroup("Other Trade stream retirement errors", errors[1:])
            raise primary

    async def _trade_stream(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, request: SubscribeRequest
    ) -> None:
        borrows: list[PublicTradeBorrow] = []
        subscriptions: list[EventSubscription] = []
        pending: dict[asyncio.Task[MarketEvent], EventSubscription] = {}
        disconnect: asyncio.Task[bytes] | None = None
        primary: BaseException | None = None
        selected = frozenset(request.symbols)
        try:
            for symbol in request.symbols:
                borrows.append(self._hub.borrow_trade_detail(symbol))
            subscriptions.append(self._hub.subscribe_events(
                _SUBSCRIBED_KINDS, request.symbols, EVENT_QUEUE_LENGTH,
                FeedPolicy.DROP_OLDEST_COUNTED,
            ))
            subscriptions.append(self._hub.subscribe_events(
                (MarketEventKind.DISPLAY,), None, EVENT_QUEUE_LENGTH,
                FeedPolicy.DROP_OLDEST_COUNTED,
            ))
            await self._send(
                writer, Subscribed(v=1, request_id=request.request_id, verb="market.subscribe")
            )
            disconnect = asyncio.create_task(reader.read(1))
            for subscription in subscriptions:
                pending[asyncio.create_task(subscription.get())] = subscription
            sequence = 0
            while True:
                done, _ = await asyncio.wait(
                    (disconnect, *pending), return_when=asyncio.FIRST_COMPLETED
                )
                if disconnect in done:
                    return
                for task in tuple(pending):
                    if task not in done:
                        continue
                    subscription = pending.pop(task)
                    event = task.result()
                    change = event.display
                    row = None
                    if event.kind is MarketEventKind.DISPLAY:
                        if change is None or event.symbol != change.symbol:
                            raise ValueError("missing actual public display observation")
                        if change.kind is not td.TradeDisplayKind.TICKER24H:
                            if change.symbol not in selected:
                                pending[asyncio.create_task(subscription.get())] = subscription
                                continue
                            detail = self._hub.trade_detail(change.symbol)
                            if detail is None and change.kind is not td.TradeDisplayKind.UNAVAILABLE:
                                pending[asyncio.create_task(subscription.get())] = subscription
                                continue
                            if detail is not None:
                                row = MarketRow(
                                    symbol=detail.record.symbol, snapshot=detail.snapshot,
                                    verdict=detail.verdict,
                                )
                    else:
                        row = None if event.symbol is None else self._row(event.symbol)
                    global_verdict = self._hub.view.global_verdict()
                    as_of = self._hub.health().as_of_mono_ns
                    counts = tuple(item.counters for item in subscriptions)
                    sequence += 1
                    if change is not None:
                        update = MarketUpdate(
                            v=1, request_id=request.request_id, verb="market.update",
                            sequence=sequence, kind="DISPLAY", as_of_mono_ns=as_of,
                            row=row, global_verdict=global_verdict,
                            dropped=sum(item.dropped for item in counts),
                            conflated=sum(item.conflated for item in counts),
                            rejected=sum(item.rejected for item in counts), display=change,
                        )
                    else:
                        kind = event.kind.value
                        if kind not in {"TOP", "MARK", "VERDICT", "GLOBAL", "UNIVERSE", "INVALIDATED"}:
                            raise ValueError("unsupported public event")
                        update = MarketUpdate(
                            v=1, request_id=request.request_id, verb="market.update",
                            sequence=sequence, kind=cast("EventKind", kind), as_of_mono_ns=as_of,
                            row=row, global_verdict=global_verdict,
                            dropped=sum(item.dropped for item in counts),
                            conflated=sum(item.conflated for item in counts),
                            rejected=sum(item.rejected for item in counts),
                        )
                    await self._send(writer, update)
                    pending[asyncio.create_task(subscription.get())] = subscription
        except BaseException as error:
            primary = error
            raise
        finally:
            cleanup = asyncio.create_task(self._retire_trade_stream(
                tuple(subscriptions), tuple(borrows), disconnect, tuple(pending)
            ))
            cancelled = False
            try:
                while not cleanup.done():
                    try:
                        await asyncio.shield(cleanup)
                    except asyncio.CancelledError:
                        cancelled = True
                cleanup.result()
            except BaseException as error:
                if primary is None:
                    raise
                previous = primary.__cause__
                primary.__cause__ = error if previous is None else BaseExceptionGroup(
                    "Trade stream and retirement causes", [previous, error]
                )
            if cancelled and primary is None:
                raise asyncio.CancelledError

'''
replace("\n\nBRAIN_PARENT_MODE: Final", "\n" + methods + "\nBRAIN_PARENT_MODE: Final")
ast.parse(source)
if source.split("BRAIN_PARENT_MODE: Final", 1)[1] != original.decode("utf-8").split("BRAIN_PARENT_MODE: Final", 1)[1]:
    raise RuntimeError("Brain/private source outside the bounded public adapter changed")
TARGET.parent.mkdir(parents=True, exist_ok=True)
TARGET.write_text(source, encoding="utf-8", newline="\n")
(ROOT / "inputs.json").write_text(json.dumps({
    "status": "CACHE_ONLY_RUNTIME_UNRUN_PENDING_P5_SOURCE_LEASE",
    "base": BASE,
    "server_before_sha256": hashlib.sha256(original).hexdigest(),
    "server_after_sha256": hashlib.sha256(source.encode()).hexdigest(),
    "wire_head": "c46a6450e619cc48512f174d34df0f4f75681e34",
    "wire_sha256": "13ef7909c2095079e23d6456641b7558fc79e86e119ecfe61cb9030f5bca1ffd",
    "dto_sha256": "0e7f7d056e0959d9f0e7c9ca38a58e29c72520fa00ddbbb18321e8112e2654f5",
    "brain_private_suffix_byte_held": True,
    "page_byte_budget": "UNCERTAIN_PENDING_LINUX_64_HEALTHY_ROW_MEASUREMENT",
}, indent=2) + "\n", encoding="utf-8")
print(str(TARGET))
