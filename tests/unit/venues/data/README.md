# Instrument and ticker captures for the coin map (multi-venue plan, task MV2)

TRIMMED copies of LIVE keyless public captures of 2026-10-15 (no key, no signature, no account;
the unedited answers stay in the main tree's git-ignored `.cache`, which tests never read).
`.cache/mv-impl/MV2/trim_fixtures.py` wrote all four files: it keeps only the columns below and
every row, values unedited, each file under 100 KB.

| file | source | what it holds |
|---|---|---|
| `binance_instruments_mv2.json` | Binance `GET /fapi/v1/exchangeInfo` and `GET /dapi/v1/exchangeInfo` of the Phase 4 risk research (`.cache/p4-design/binance-risk-mechanics/fapi_exchangeInfo.json`, `dapi_exchangeInfo.json`) | every USD-M (927) and COIN-M (30) symbol row: `symbol`, `contractType`, `status` (a COIN-M row's `contractStatus`), `baseAsset`, `quoteAsset`, `underlyingType` |
| `bybit_instruments_mv2.json` | Bybit `GET /v5/market/instruments-info?category=linear&limit=1000` (LA-MV1 projection `.cache/mv-design/fixtures/bybit/instruments_linear_all_rules.json`) | all 906 rows: `symbol`, `contractType`, `status`, `baseCoin`, `quoteCoin`, `symbolType`, `tags` |
| `okx_instruments_mv2.json` | OKX `GET /api/v5/public/instruments?instType=SWAP` (LA-MV1 projection `.cache/mv-design/fixtures/okx/instruments_swap_all_rules.json`) | all 505 rows: `instId`, `settleCcy`, `ctType`, `state`, `ruleType`, `instCategory`, `ctValCcy`, `ctVal`, `ctMult` |
| `tickers_mv2.json` | the full Bybit `GET /v5/market/tickers?category=linear` (`.cache/mv-design/bybit-v5/tickers_linear.json`) and OKX `GET /api/v5/market/tickers?instType=SWAP` (`.cache/mv-design/okx-v5/live/tickers_swap.json`), 204 s apart | Bybit `markPrice` of 12 symbols and OKX `last` of 9 (the OKX tickers carry no mark) |

`tests/unit/venues/coin_support.py` maps the rows onto `CoinListing` the way the venue adapters of
tasks MV7 and MV8 will: Bybit admits `LinearPerpetual` + `USDT` + `Trading` and takes its
underlying from `symbolType` (`bybit_underlying`), its ST tag from `tags`; OKX admits `settleCcy`
USDT + `ctType` linear + `state` live + `ruleType` normal and takes its underlying from
`instCategory` (`okx_underlying`); both classifiers also read the coin field against the pinned
gold RWA row (`GOLD_RWA_COINS`, FV hand-off H-FV8); the coin field is Binance `baseAsset`, Bybit
`baseCoin` and OKX `ctValCcy`. No Binance mark of the same moment was captured: the tests that need
one use a synthetic Binance mark and say so.

What they prove (tests/unit/venues/test_coin_map.py): the multiplier grammar on every real row
(Binance `1000SHIB`, Bybit `SHIB1000`, `1000000MOG`, `10000SATS`; `1INCH`, `API3` and `HK1810`
untouched); without price reads no cross-venue entry is MATCHED; the plan's K8 cases (SHIB on three
venues, MNT and OKB listed off Binance) and the [A] conflicts (OKX `QNT` 37.12 against Bybit
206.62, OKX `BB` 8.675 against Bybit 0.008624); Bybit `XAUTUSDT` and `PAXGUSDT` (an EMPTY
`symbolType`) never land in CRYPTO_PERPETUAL (H-FV8).
