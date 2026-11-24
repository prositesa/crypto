# Scanner fixtures and expected decisions (Phase 10, task OP7, L0 part; plan laws L10 and L11)

Tests never read `.cache`; these are trimmed copies, built byte-reproducibly (gzip mtime 0, no file
name in the header, sorted compact JSON) by the scratch tool
`.cache/claude-85437152/ope7/build_scanner_data.py` from the lane P0-5 fixtures of
`.cache/p10-design/fixtures/` (their READMEs are the source notes).

| file | label | content | source | bytes |
|---|---|---|---|---|
| `fx1_scan.json.gz` | CAPTURED | FX-1: 40 symbols x two windows of 75 REST 1m rows `[open_ms, c, q, n, Q]` and their exchangeInfo family fields; the 29 `btcusdt@kline_1m` pushes; the `!ticker@arr` rows of BTCUSDT, ETHUSDT and BTCUSD_PERP; the `!markPrice@arr@1s` rows of BTCUSDT, ETHUSDT, BTCUSD_PERP and XAUUSDT; the 6 `!forceOrder@arr` prints; the 112 `btcusdt@aggTrade` frames; the first 1200 `btcusdt@bookTicker` frames; the first 2 `btcusdt@depth20@100ms` frames | `fixtures/fx1/fx1_k40.json.gz` (REST, fetched 2026-10-15 19:07-19:22 UTC) and `fx1_u20_f_market.jsonl.gz`, `fx1_u20_f_public.jsonl.gz` (WebSocket, receive time 2026-10-15 18:53:47-18:54:07 UTC); public endpoints, no key | 135,976 |
| `fx4_crash.json.gz` | CAPTURED | FX-4: the trade 1m klines `[open_ms, c, q]` of the crash windows of 2020-03-12, 2021-05-19 and 2025-10-10 (8 USD-M symbols; BTCUSDT with the 1440 bars before each window) | `fixtures/fx4/fx4_<day>.lean.json.gz` (public `GET /fapi/v1/klines`, sent 2026-10-15 20:33-20:37 UTC, no key) | 354,335 |

FX-6 (CAPTURED, the P4 raw 1h klines) is read where it already lives, `tests/unit/risk/data/klines_1h.json.gz`.
FX-3 (SYNTHETIC) is the segment table of `fixtures/fx3/pump_shapes.py`, copied into `../support.py`.

## Expected decisions (L10: written by the references in `../oracles/`, never by product code)

`oracles/goldens.py` (`write_expected`) wrote these from `oracles/scan_reference.py` (float),
`oracles/btc_reference.py` (float), `oracles/regime_reference.py` (Decimal) on the feeds described
in its docstring; `test_scanner_goldens.py` compares the product with them and them with the
references again. Each file carries its `decision_hash` (law L7).

| file | decisions | decision hash |
|---|---|---|
| `surge_fx3_expected.json` | FX-3: alarms and records per shape | `1e38afb7...` |
| `surge_fx4_expected.json` | FX-4: alarms and records per day and symbol | `e0fa8364...` |
| `btc_fx4_expected.json` | FX-4: BtcState changes per day | `91685000...` |
| `btc_fx3_expected.json` | FX-3 BTC_SHOCK: BtcState changes | `ddb6aae8...` |
| `regime_fx6_expected.json` | FX-6: regime v1 transitions of 5 symbols | `805051c4...` |
| `regime_fx4_expected.json` | FX-4: BTCUSDT STRESS transitions from 15m closes | `a39cee92...` |

Budget (L11, 3.5 MB gz for Phases 10-11): the two gz files are 490,311 bytes; the JSON files 41 KB.
