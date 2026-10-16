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
