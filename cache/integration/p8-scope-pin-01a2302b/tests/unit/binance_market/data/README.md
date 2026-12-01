# Captured Binance Futures stream frames (Phase 3, task T7)

These files are CAPTURED public Binance Futures WebSocket frames, not SYNTHETIC. They were recorded
on Saturday 2026-10-10 between 08:03 and 08:17 UTC from the user's PC by the Phase 3 design
investigators (public streams on `fstream` and `dstream`, combined form `/public/stream` and
`/market/stream`; no key, nothing signed, only SUBSCRIBE, UNSUBSCRIBE and LIST_SUBSCRIPTIONS were
sent). The unedited captures live in the git-ignored scratch directory `.cache/design/` (plan
Appendix E); tests never read that path, only these trimmed copies. Every `text` is the wire text of
one frame, unedited (a kline frame keeps the space after the commas inside `k`; the Chinese symbols
are escaped in the JSON file and come back unchanged).

| file | content |
|---|---|
| `stream_frames.json` | `frames`: one object per sample frame: `id`, `family`, `source` (the capture file), `captured_utc`, `stream` (None for a control reply), `note`, `text` |
| `stream_runs.json` | `runs`: consecutive frames of one stream, in arrival order: `btcusdt_depth_chain` (20 diff depth events, `pu` equals the previous `u`), `coinm_depth_chain` (20 COIN-M events), `btcusdt_book_ticker_run` (50 frames), `all_book_ticker_window` (the first 150 rows of `!bookTicker`, USD-M and COIN-M rows and Chinese-named symbols) |
| `mark_arrays.json.gz` | gzip of a JSON object `frames`: the two `!markPrice@arr@1s` arrays of one second, once each: 745 rows (E 1791619780002) and 217 TradFi rows (E 1791619780639), 125,333 and 37,777 bytes of text (the length of the committed frames). Together they hold 962 rows: 924 listed USD-M symbols, 30 COIN-M symbols (`st` 2) and 8 ghost symbols. Compressed because the arrays are large |

Families in `stream_frames.json` (the `family` key): `usdm_perpetual` (BTCUSDT: book top, depth,
mark price, an open and a closed 1m bar), `tradfi` (XAUUSDT, NVDAUSDT, NAVERUSDT; the empty candle
has `f` -1, `L` -1, `n` 0), `quarterly` (BTCUSDT_261225; its mark price has `T` 0 and `r`
`0.00000000`), `coinm_dstream` (BTCUSD_PERP from `dstream`; quantities are integer contracts),
`coinm_fstream` (BTCUSD_PERP from `fstream`, the same shape), `all_book_tickers` (one USD-M and one
COIN-M row), `chinese` (five Chinese-named TRADING symbols exist; one partial-depth frame on a
stream name the catalog never builds), `trading_session` (the six market groups), `unread` (event
kinds Phase 3 does not read: `aggTrade`, `forceOrder`, `24hrTicker`, `24hrMiniTicker`,
`continuous_kline`, `IndexUpdate`, and two arrays of other kinds), `control` (replies, bare, never
wrapped: acknowledgement, `LIST_SUBSCRIPTIONS` that echoes invalid names, an empty list, error code
2 (empty `params`, the server then closed with 1008), error code 4 ("Too many subscriptions", 1050
streams, the connection was also closed), a string id that comes back as the string, a null id that comes back
as null (a SUBSCRIBE that carried `"id":null`), and the two replies to `GET_PROPERTY` that this program
never sends).

Total size about 200 KB. Trimming rules: first matching frame of each kind (see the `source` and
`captured_utc` keys), runs are the first complete window of the capture, nothing is edited.
