# Captured exchangeInfo rows for the risk engine (Phase 4, task R3)

These files are CAPTURED public Binance Futures data, not SYNTHETIC: the bodies of the public,
unsigned `GET /fapi/v1/exchangeInfo` and `GET /dapi/v1/exchangeInfo` that the Phase 4 design
investigators fetched on Thursday 2026-10-15 at 05:03:18 and 05:03:20 UTC (no key, nothing signed).
The unedited bodies live in the git-ignored scratch directory
`.cache/p4-design/binance-risk-mechanics/` (`fapi_exchangeInfo.json`, 927 symbols;
`dapi_exchangeInfo.json`, 30 symbols); tests never read that path, only these trimmed copies. A
trimmed body keeps every top-level key as it was and a subset of the `symbols` rows in their
original order; no value is edited (`.cache/p4-impl/R3/trim_fixtures.py` made them).

| file | source (under `.cache/p4-design/binance-risk-mechanics/`) | rows kept |
|---|---|---|
| `exchange_info_risk_fapi.json` | `fapi_exchangeInfo.json` | BTCUSDT, ETHUSDT, BTCUSDC, XAUUSDT, TSLAUSDT, BTCUSDT_261225, USDBRLUSDT and BTCUSDT_270326 (a NEXT_QUARTER row that sends no `POSITION_RISK_CONTROL` filter, like 21 other TRADING rows of that day) |
| `exchange_info_risk_dapi.json` | `dapi_exchangeInfo.json` | BTCUSD_PERP, ETHUSD_PERP and BTCUSD_261225 |

Total size about 15 KB.

Facts the tests rest on (LIVE 2026-10-15): every USD-M row has `PRICE_FILTER`, `LOT_SIZE`,
`MARKET_LOT_SIZE`, `MAX_NUM_ORDERS`, `MIN_NOTIONAL` and `PERCENT_PRICE`, and 905 of 927 also
`POSITION_RISK_CONTROL` with `positionControlSide` NONE; every COIN-M row has no `MIN_NOTIONAL`
and no `POSITION_RISK_CONTROL`, states its status in `contractStatus` and its contract size in
`contractSize` (a JSON integer: 100 for BTC, 10 for the others); `maintMarginPercent` is 2.5000 and
`requiredMarginPercent` 5.0000 on every row of both hosts (the documentation says to ignore them).
