import pathlib

p = pathlib.Path("src/trader/marketdata/session.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert old in t, old[:90]
    t = t.replace(old, new, 1)


rep(
    "their comparison with REST). The connection supervisor (its own tasks) is stopped FIRST on the way out,\nthen the jobs",
    "their comparison with REST). The connection supervisor (its own tasks) is stopped FIRST on the way\nout, then the jobs",
)
rep(
    "when COIN-M symbols are served by it (``stream.coinm_host``). ``history`` (the ``intel.history.*``\n    keys)",
    "when COIN-M symbols are served by it (``stream.coinm_host``). ``history`` (the\n    ``intel.history.*`` keys)",
)
rep(
    """        if parts.candles is not None and config.history is not None:
            raise ValueError(
                "a candle source of the owner and the history settings exclude each other"
            )
        self._candles = parts.candles
""",
    """        self._candles = parts.candles
""",
)
rep(
    """        self._candle_store: CandleStore | None = None
        self._candle_keeper: CandleKeeper | None = None
        self._candle_links: _CandleLinks | None = None
        if config.history is not None:
            self._assemble_candles(parts, config.history)
""",
    """        self._candle_store, self._candle_keeper, self._candle_links = self._assemble_candles(
            parts, config.history
        )
""",
)
rep(
    """    def _assemble_candles(self, parts: HubParts, history: HistorySettings) -> None:
        \"\"\"Build the candle keeping (task T14): the store, its keeper and its view of the links.\"\"\"
        store = CandleStore(""",
    """    def _assemble_candles(
        self, parts: HubParts, history: HistorySettings | None
    ) -> tuple[CandleStore | None, CandleKeeper | None, _CandleLinks | None]:
        \"\"\"Build the candle keeping (task T14): the store, its keeper and its view of the links.

        Nothing is built without ``history`` (the hub keeps no candles).

        Raises:
            ValueError: the owner gave a candle source of its own as well.
        \"\"\"
        if history is None:
            return None, None, None
        if parts.candles is not None:
            raise ValueError("a candle source of the owner and the history settings exclude each other")
        store = CandleStore(""",
)
rep(
    """        self._candle_store = store
        self._candle_keeper = CandleKeeper(
            store, self._rest, parts.clock, parts.waiter, self._exchange_now, history
        )
        self._candle_links = _CandleLinks(store)
        self._link_listeners.add(self._candle_links)
        self._store.set_kline_handler(store.on_kline)
        self._candles = store
""",
    """        keeper = CandleKeeper(
            store, self._rest, parts.clock, parts.waiter, self._exchange_now, history
        )
        links = _CandleLinks(store)
        self._link_listeners.add(links)
        self._store.set_kline_handler(store.on_kline)
        self._candles = store
        return store, keeper, links
""",
)
p.write_text(t, encoding="utf-8", newline="\n")
print("patched")
