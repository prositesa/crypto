from pathlib import Path


def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding="utf-8")
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:70])
        s = s.replace(old, new, 1)
    p.write_text(s, encoding="utf-8", newline="\n")


patch("src/trader_domain/market_models.py", [(
    """    zero volume and zero trades (LIVE: the exchange sends one for every minute).
    \"\"\"

    open_time_ms: int
    close_time_ms: int
    open: Decimal""",
    """    zero volume and zero trades (LIVE: the exchange sends one for every minute).

    The prices are never negative here. The premium index klines of the exchange DO carry negative
    prices (21 of 7,676 captured rows, wire finding W4 of the chunk A review), so a REST row of a
    premium index cannot become a ``KlineBar``: Phase 3 reads no premium index klines, and the
    signed ``CandleKind.PREMIUM`` of ``candles.py`` is built by hand until a later phase gives this
    record a signed form together with the endpoint that reads them.
    \"\"\"

    open_time_ms: int
    close_time_ms: int
    open: Decimal""")])
patch("src/trader_domain/candles.py", [(
    """* Premium index klines carry NEGATIVE prices (usdm-rest 23_premKl_xau_1h_l101); trade, mark and
  index klines never do. UNVERIFIED: Phase 3 reads no premium index klines.""",
    """* Premium index klines carry NEGATIVE prices (usdm-rest 23_premKl_xau_1h_l101); trade, mark and
  index klines never do. UNVERIFIED: Phase 3 reads no premium index klines. ``Candle`` allows the
  signed prices of ``CandleKind.PREMIUM`` for the day a phase reads them, but the REST path of
  Phase 3 (``KlineBar``, which refuses a negative price) cannot produce one: tests build a premium
  ``Candle`` directly (wire finding W4).""")])
patch("src/trader_domain/stream_seam.py" if False else "src/trader/adapters/binance/stream_names.py", [(
    """        ``!markPrice@arr`` (at ``mark_speed_s``) on MARKET. The dstream connections use a reference
        COIN-M perpetual: its diff depth (at ``depth_speed_ms``) on PUBLIC and its mark price (at
        ``mark_speed_s``) on MARKET. A missing reference symbol is a ValueError.
        \"\"\"""",
    """        ``!markPrice@arr`` (at ``mark_speed_s``) on MARKET. The dstream connections use a reference
        COIN-M perpetual: its diff depth (at ``depth_speed_ms``) on PUBLIC and its mark price (at
        ``mark_speed_s``) on MARKET. A missing reference symbol is a ValueError.

        At ``mark_speed_s`` 3 the dstream MARKET canary flows only every 3 s (median gap 2.999 s,
        maximum 3.29 s, LIVE 2026-10-10), not "at least once a second". What keeps that link from
        reading as dead is the configuration rule of ``trader.config.consistency``:
        ``data.conn_silence_ms`` must then be at least 3500 (wire finding W1 of the chunk A
        review; a test pins the captured gaps against the limits).
        \"\"\"""")])
