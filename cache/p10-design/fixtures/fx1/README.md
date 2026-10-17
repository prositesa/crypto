# FX-1: captured market frames and 1m windows (lane P0-5, scratch)

Label: **CAPTURED**. Nothing here is edited, shifted or synthesised.

Source: the sibling market-data feasibility capture of 2026-10-15, `.cache/p10-design/marketdata-feasibility/`,
taken from the user's PC on public Binance endpoints (no key, nothing signed, nothing sent but SUBSCRIBE):

- WebSocket: `cap/f_market.jsonl` (`wss://fstream.binance.com/market/stream`), `cap/f_public.jsonl`
  (`/public/stream`), `cap/d_market.jsonl` (`wss://dstream.binance.com/market/stream`); 18:53:01 to 18:54:30 UTC.
  One JSON line per frame: `rt` (local receive ms), `n` (bytes), `m` (wire text).
- REST: `rest/k1000/<SYMBOL>.json` (1000 one-minute klines per symbol, fetched 19:07-19:22 UTC),
  `rest/agg2/<SYMBOL>_<t0>.json` (aggTrades of pump minutes), `rest/fapi_exchangeInfo.json`, `rest/fapi_24hr.json`.

Plan reference: section 6.0 lane P0-5 ("a 20 s full-universe window, 40-symbol 10-15 min windows"), OP4 decoder
tests, OP5 cross-host dedupe, OP7 feature goldens, G-S01 (full-universe window).

## Files

| file | tier | content | gz bytes |
|---|---|---|---|
| `fx1_u20_f_market.jsonl.gz` | CORE | 20 s of fstream /market: `!markPrice@arr@1s` (40 arrays), `!ticker@arr` and `!miniTicker@arr` (20 each), `!forceOrder@arr` (6), btc/sol/doge `aggTrade`, `btcusdt@kline_1m` (29, one closes the 18:53 bar) | 984,642 |
| `fx1_u20_f_public.jsonl.gz` | CORE | 20 s of fstream /public: `!bookTicker` of the universe (2,271), btc/sol/doge `bookTicker`, btc/doge `depth20@100ms` | 258,635 |
| `fx1_u20_d_market.jsonl.gz` | CORE | dstream /market: every `!forceOrder@arr` frame of the window plus its first 2 s of `!bookTicker` and `!miniTicker@arr` | 25,477 |
| `fx1_k40.json.gz` | CORE | 40 symbols x two windows (W1 18:40-18:54 UTC, W2 16:45-16:59 UTC), 15 bars each plus 60 bars of look-back; the symbol's family fields from exchangeInfo | 227,184 |
| `fx1_u20_opt_f_public_diffdepth.jsonl.gz` | OPTIONAL | `btcusdt@depth@100ms` (the diff stream; Phase 3 already tests it) | 75,267 |
| `fx1_u20_opt_d_market_dup.jsonl.gz` | OPTIONAL | the other 18 s of dstream `!bookTicker` and `!miniTicker@arr` (identical rows to fstream) | 229,649 |
| `fx1_pump_agg.json.gz` | OPTIONAL | REST aggTrades of the three pump minutes inside W2 (NXPCUSDT 16:45 and 16:59, AGTUSDT 16:50; each cut at 4,000 trades) | 199,461 |
| `fx1_manifest.json` | | counts per stream, st counts, spans, sha256 of every file (compressed and uncompressed) | |

CORE total **1,495,938** bytes gz; OPTIONAL **504,377**. The plan budget is 3.5 MB gz for both phases (L11).

The window: receive time `rt` in [1792090427000, 1792090447000), 18:53:47.000 to 18:54:07.000 UTC, end exclusive.
It was chosen to hold the close of the 18:53 `btcusdt` bar (x true, E 18:54:00.124), six forceOrder frames, and
COIN-M rows in the arrays. The lines are the capture's own lines, so `rt` and the wire text are exact.

W1 contains the WebSocket capture (its 18:53 bar is in both sources). W2 contains the NXPCUSDT and AGTUSDT pump
minutes. Symbols: 18 fixed (BTCUSDT, ETHUSDT, the six pump symbols of the sibling capture, one of each other family or
quote: XAUUSDT, NVDAUSDT, SKHYNIXUSDT, ZHIPUUSDT, OPENAIUSDT, BTCUSDC, BTCUSD1, BTCUSDT_261225, BTCUSDT_270326,
BTCDOMUSDT) plus 22 by an even stride over the 24 h quote-volume ranking of the rest (no hand picking).

## Rebuild and check

    C:/Python314/python.exe -I build_fx1.py <.cache/p10-design/marketdata-feasibility> <this dir>
    C:/Python314/python.exe -I verify_fx1.py <this dir>

The build is byte-reproducible (gzip mtime 0; checked by a second build into scratch: all 7 sha256 equal).
`verify_fx1.py` (reads only this directory) passed all 7 checks:

1. COIN-M rows (st 2) present in `!ticker@arr` (30), `!miniTicker@arr` (30) and the mark arrays (600);
2. forceOrder `st` and `ps` are read from `o`, never the top level (6 rows);
3. exactly one closed btcusdt 1m kline (bar 1792090380000);
4. dstream forceOrder equals fstream forceOrder on (st, s, T), row for row;
5. the REST 1m row of BTCUSDT 18:53 equals the closed WebSocket kline field by field (o h l c v q n V Q);
6. 40 symbols x 75 contiguous rows per window; the largest-range bars in W2 are the pump minutes;
7. every file decompresses to its manifest sha256.

## Gaps, stated

- No COIN-M liquidation row: all 6 forceOrder rows in the window (and all 21 of the whole capture) are st 1. The OP4
  test "forceOrder st ... read from o" is covered; a COIN-M forceOrder golden is not.
- No COIN-M klines: `k1000` is USD-M only (fapi). COIN-M exists here only in the merged arrays.
- No Chinese-named symbol in `fx1_k40`: the sibling fetch failed on them (non-ASCII URL); they do appear in the arrays.
- The arrays dominate the size: the 40 mark arrays alone are 546 KB gz, because gzip's 32 KB window cannot see
  across 125 KB frames. A by-column store of the mark arrays (the Phase 3 `weekend.json.gz` precedent) measured
  163 KB gz for the same 20 s. It is not built: it gives up the wire text, which only the decoder goldens need.
