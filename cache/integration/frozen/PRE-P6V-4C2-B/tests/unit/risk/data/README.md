# Bybit and OKX instrument rows for the risk inputs (multi-venue plan, task MV1)

`venue_risk_rows_mv1.json` holds TRIMMED copies of the LA-MV1 captures of 2026-10-15 (keyless,
unsigned public `GET`s from the user's PC; the unedited answers are
`.cache/mv-design/fixtures/<source>`, which tests never read). Each row names its `source` file and
keeps only the fields the MV1 tests read, values unedited: Bybit
`GET /v5/market/instruments-info?category=linear` (BTCUSDT, from
`bybit/instruments_linear_all_selected.json`) and OKX `GET /api/v5/public/instruments?instType=SWAP`
(BTC-USDT-SWAP, from `okx/instruments_swap_btc.json`). `.cache/mv-impl/MV1/trim_fixtures.py` wrote
it.

`tests/unit/risk/input_support.py` maps them onto `InstrumentRiskSpec` the way the venue adapters
of tasks MV7 and MV8 will: Bybit `priceFilter.tickSize` is the tick, `lotSizeFilter.qtyStep`,
`minOrderQty` and `maxOrderQty` the LIMIT step and bounds, `maxMktOrderQty` the MARKET maximum and
`minNotionalValue` the minimum notional (quantity in the base coin); OKX `tickSz` is the tick,
`lotSz` the step, `minSz` the minimum, `maxLmtSz` and `maxMktSz` the LIMIT and MARKET maxima, and
`ctVal x ctMult` the contract value (quantity in contracts; no minimum notional, the venue's minimum
is `minSz` contracts). What they prove (tests/unit/risk/test_venue_inputs.py): the same symbol
`BTCUSDT` is two instruments on USD-M and on Bybit linear, and an OKX depth notional is price x
contracts x contract value.

# Captured klines for the risk statistics (Phase 4 plan, task R5)

`klines_1h.json.gz` and `klines_1d.json.gz` are CAPTURED public Binance Futures data, not
SYNTHETIC: TRIMMED copies of the unsigned public `GET /fapi/v1/klines` (and `GET /dapi/v1/klines`
for BTCUSD_PERP) answers with `limit=499` that the Phase 4 techniques investigator fetched on
2026-10-15 during the 05:00 UTC hour (the unedited answers are
`.cache/p4-design/techniques/raw/kl_<SYMBOL>_<interval>.json`, which tests never read). Each file is
one JSON object; `symbols.<SYMBOL>.rows` keeps every row as the exchange sent it, cut to
`[open_ms, open, high, low, close]` (prices as text), for BTCUSDT, ETHUSDT, SOLUSDT, AVAXUSDT,
XAUUSDT, TSLAUSDT and BTCUSD_PERP, with the `source` file named per symbol. The newest row of every
symbol is the bar that was FORMING when it was fetched (1h: 05:00; 1d: 2026-10-15), so the closed
series are 498 bars of 1h (2026-09-24 11:00 to 2026-10-15 04:00) and 498 bars of 1d (from
2025-06-04; XAUUSDT 308 from 2025-12-11, TSLAUSDT 260 from 2026-01-28). The gzip streams carry no
name and mtime 0 (`.cache/p4-impl/R5/build_fixtures.py` wrote them). `tests/unit/risk/stats_support.py`
turns the rows into `Candle` series judged at 2026-10-15 05:00:30 UTC.
