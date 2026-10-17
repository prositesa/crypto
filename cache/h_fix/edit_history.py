import pathlib


def sub(path: str, old: str, new: str, count: int = 1) -> None:
    p = pathlib.Path(path)
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == count, (path, old[:70], s.count(old))
    s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


H = "src/trader/marketdata/history.py"
sub(
    H,
    """BAN_DEFAULT_NS: Final = 120 * NS_PER_S
\"\"\"Engineering bound, no document id: reported after a 418 that names no wait.\"\"\"
""",
    """BAN_DEFAULT_NS: Final = 120 * NS_PER_S
\"\"\"Engineering bound, no document id: reported after a 418 that names no wait.\"\"\"

POOL_RELIEF_NS: Final = 1 * NS_PER_S
\"\"\"Engineering bound, no document id: how long a page waits before it asks the shared pool again
when the pool has no room for it beside the reserve of the hub's urgent reads.\"\"\"

type PoolRoom = Callable[[int], bool]
\"\"\"True when the shared weight pool has room for a request of this weight while keeping the reserve
of the hub's urgent reads free (hardening finding H6-F1).\"\"\"
""",
)
sub(
    H,
    """    ``acquire(weight)`` returns at once when the weight fits in the minute that ends now, and
    otherwise waits (through the ``Waiter``) until enough of the oldest charges have left the
    window. A request that is heavier than a whole minute is admitted alone, when nothing else is
    in the window. ``refund`` takes a charge back (a request the local budget refused was never
    sent). Not thread safe: one owner, the asyncio loop.
    \"\"\"

    def __init__(self, clock: Clock, waiter: Waiter, per_minute: int) -> None:
        \"\"\"Create a pacer that admits ``per_minute`` weight a minute.\"\"\"
        if type(per_minute) is not int or per_minute < 1:
            raise ValueError("per_minute must be an int of at least 1")
        self._clock = clock
        self._waiter = waiter
        self._limit = per_minute""",
    """    ``acquire(weight)`` returns at once when the weight fits in the minute that ends now, and
    otherwise waits (through the ``Waiter``) until enough of the oldest charges have left the
    window. A request that is heavier than a whole minute is admitted alone, when nothing else is
    in the window. ``refund`` takes a charge back (a request the local budget refused was never
    sent). Not thread safe: one owner, the asyncio loop.

    ``room`` (optional) asks the SHARED pool too: a request whose weight does not fit beside the
    reserve of the hub's urgent reads waits ``POOL_RELIEF_NS`` and asks again. Without it the pace
    alone admitted a whole minute at once, and with 25 watched symbols the book snapshots of a
    reconnect were the reads the pool refused (hardening finding H6-F1).
    \"\"\"

    def __init__(
        self, clock: Clock, waiter: Waiter, per_minute: int, room: PoolRoom | None = None
    ) -> None:
        \"\"\"Create a pacer that admits ``per_minute`` weight a minute (and asks ``room``).\"\"\"
        if type(per_minute) is not int or per_minute < 1:
            raise ValueError("per_minute must be an int of at least 1")
        self._clock = clock
        self._waiter = waiter
        self._room = room
        self._pool_waits = 0
        self._limit = per_minute""",
)
sub(
    H,
    """    @property
    def peak_per_minute(self) -> int:
        \"\"\"The most weight the window of one minute ever held.\"\"\"
        return self._peak
""",
    """    @property
    def peak_per_minute(self) -> int:
        \"\"\"The most weight the window of one minute ever held.\"\"\"
        return self._peak

    @property
    def pool_waits(self) -> int:
        \"\"\"How often a request waited because the shared pool had no room beside the reserve.\"\"\"
        return self._pool_waits
""",
)
sub(
    H,
    """        while True:
            now = self._clock.monotonic_ns()
            self._expire(now)
            if self._used == 0 or self._used + weight <= self._limit:
                self._sequence += 1""",
    """        while True:
            now = self._clock.monotonic_ns()
            self._expire(now)
            if self._used and self._used + weight > self._limit:
                await self._waiter.wait_until(self._charges[0][1] + WINDOW_NS)
                continue
            if self._room is not None and not self._room(weight):
                self._pool_waits += 1
                await self._waiter.wait_until(now + POOL_RELIEF_NS)
                continue
            if True:
                self._sequence += 1""",
)
sub(
    H,
    """                self._peak = max(self._peak, self._used)
                return self._sequence
            await self._waiter.wait_until(self._charges[0][1] + WINDOW_NS)
""",
    """                self._peak = max(self._peak, self._used)
                return self._sequence
""",
)
# bootstrap takes room
sub(
    H,
    """        waiter: Waiter,
        settings: HistorySettings,
    ) -> None:
        \"\"\"Create a bootstrap; nothing is read before ``run``.\"\"\"
        self._rest = rest
        self._store = store
        self._clock = clock
        self._waiter = waiter
        self._settings = settings
""",
    """        waiter: Waiter,
        settings: HistorySettings,
        room: PoolRoom | None = None,
    ) -> None:
        \"\"\"Create a bootstrap; nothing is read before ``run``.

        ``room`` keeps the reserve of the hub's urgent reads free in the shared pool (see
        ``WeightPacer``); the hub passes it, a command that runs no hub need not.
        \"\"\"
        self._rest = rest
        self._store = store
        self._clock = clock
        self._waiter = waiter
        self._settings = settings
        self._room = room
""",
)
sub(
    H,
    """        pacer = WeightPacer(self._clock, self._waiter, self._settings.weight_per_min)""",
    """        pacer = WeightPacer(
            self._clock, self._waiter, self._settings.weight_per_min, self._room
        )""",
)
K = "src/trader/marketdata/candle_keeper.py"
sub(
    K,
    """        exchange: ExchangeClock,
        settings: HistorySettings,
    ) -> None:
        \"\"\"Create a keeper over a store; nothing runs before ``run``.\"\"\"""",
    """        exchange: ExchangeClock,
        settings: HistorySettings,
        room: PoolRoom | None = None,
    ) -> None:
        \"\"\"Create a keeper over a store; nothing runs before ``run``.

        ``room`` is handed to the bootstrap: its pages keep the reserve of the hub's urgent reads
        free in the shared pool (hardening finding H6-F1).
        \"\"\"""",
)
sub(
    K,
    """        self._bootstrap = HistoryBootstrap(rest, store, clock, waiter, settings)""",
    """        self._bootstrap = HistoryBootstrap(rest, store, clock, waiter, settings, room)""",
)
print("ok")
