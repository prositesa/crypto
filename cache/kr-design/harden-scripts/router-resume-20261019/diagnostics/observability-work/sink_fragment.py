class ObservedBinanceSink(Sink):
    """Count the fixed13semantic top inputs before the unchanged Sink offers them."""
    def __init__(self, files, observations: BinanceObservations, **kwargs) -> None:
        super().__init__(files, **kwargs)
        self.observations = observations

    def top(self, venue: str, symbol: str, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        try:
            if venue == "binance":
                self.observations.top(symbol)
        except Exception:
            self.observations.fault()
        super().top(venue, symbol, state, exchange_ts, rt_ns)


