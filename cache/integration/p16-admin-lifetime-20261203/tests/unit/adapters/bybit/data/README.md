# Captured Bybit V5 public answers and frames (multi-venue task MV7)

These files are CAPTURED public Bybit data, not SYNTHETIC: the LA-MV1 captures of the multi-venue
plan (`.cache/mv-design/fixtures/bybit`, git-ignored), copied here BYTE FOR BYTE under the same
names (the only file left out is `announcements_delistings_l5.json`, which belongs to task MV13).
They were recorded on 2026-10-15 between 23:06:49 and 23:12:21 UTC from the user's PC (not from the
router) with keyless, unsigned public `GET`s to the REST origins (29 requests at least 1.1 s apart,
one of them to the alternative origin) and one public WebSocket to the linear stream for 58 s. No
key, no account, no signature, no private route. Tests never read the `.cache` path, only these
copies; `test_settings_and_table.py` pins that every JSON file here is named below and that the set
stays within the budget.

Each file is one JSON object. `header` holds `source_url`, `params`, `captured_utc`, `http_status`,
`response_headers_subset`, `trimmed` and `note` (and the timing fields of the capture). A REST file
holds `body`, the answer as compact JSON with its key order kept and no value edited: written back as
compact JSON it is the wire body (`body_vs_wire` says `byte-identical`, or `identical except
insignificant JSON whitespace`); the 404 file stores its EMPTY body as the empty string. A WebSocket
file holds `frames`, one per line, as `{"t": local ms, "msg": frame}`, where `"dir": "out"` marks a
frame that was sent. A trimmed list keeps the real envelope and a SUBSET of the rows (rows unedited)
with `selection_reasons`; `instruments_linear_all_rules.json` is a PROJECTION of the full one-page
answer (every one of the 906 rows, only the `columns` the admission and family rules read) with a
`summary` over all rows. A trimmed WebSocket file keeps a contiguous PREFIX of its topic's frames.
The PC clock ran about 1.1 s ahead of the venue (`time.json`).

| file | what the tests take from it |
|---|---|
| `time.json`, `time_bytick.json` | `/v5/market/time` on both REST origins: `timeSecond`, `timeNano`, the envelope `time` |
| `system_status.json` | `/v5/system/status` keyless: an EMPTY `list`, `retMsg` "" |
| `instruments_linear_all_rules.json` | the admission count on the full answer: 798 of 906 rows (68 USDC perpetuals and 40 LinearFutures excluded), 519 crypto and 279 not (the coin map's words, gold RWA included) |
| `instruments_linear_all_selected.json` | full records of every edge: USDC perpetual, dated future, prefix and suffix multipliers, each `symbolType`, the `ST` tag, 60-minute funding, Chinese display names |
| `instruments_linear_page1_limit3.json`, `instruments_linear_page2_cursor.json` | a cursor walk at `limit=3`: the cursor of page 1 sent as returned |
| `instruments_linear_closed_page1_selected.json`, `instruments_linear_closed_page2_cursor.json` | a whole two-page walk of the Closed list, ending at an EMPTY cursor; Closed and PendingOpen rows |
| `instruments_linear_prelaunch.json` | the six pre-market contracts: `status` PreLaunch and `isPreListing` true (mutation M7-1) |
| `instruments_linear_delivering.json` | an EMPTY answer whose `result.category` is the empty string |
| `tickers_linear_all_selected.json`, `tickers_linear_btcusdt.json` | the 32 keys of a ticker row, the empty-string conventions, `fundingIntervalHour` 8, 4, 1 and "" |
| `orderbook_btcusdt_l50.json`, `orderbook_rlusdusdt_l50.json` | `{s, b, a, ts, u, seq, cts}`, 50 levels a side, and a thin book |
| `kline_btcusdt_1m_l10.json`, `kline_btcusdt_d_l3.json`, `kline_btcusdt_interval7_empty.json` | seven-slot rows NEWEST FIRST with the forming bar first; daily bars; an unknown interval answered with retCode 0 and an EMPTY list |
| `mark_price_kline_btcusdt_1m_l5.json`, `index_price_kline_btcusdt_1m_l5.json` | five-slot rows |
| `funding_history_btcusdt_l10.json`, `funding_history_pufferusdt_l10.json` | settlements eight hours and one hour apart (mutation M7-2) |
| `open_interest_btcusdt_5min_l5.json` | rows five minutes apart and a `nextPageCursor` |
| `risk_limit_btcusdt.json`, `risk_limit_rlusdusdt.json` | 35 and 30 tiers; `mmDeduction` "" on tier 1; `maxLeverage` 150.00 and 1.43 |
| `recent_trade_btcusdt_l20.json` | trades newest first, booleans as JSON booleans, `seq` as text |
| `error_tickers_unknown_symbol.json`, `error_instruments_bad_category.json` | retCode 10001 on HTTP 200 |
| `error_unknown_path_404.json` | HTTP 404 with an EMPTY body |
| `ws_control.json` | subscribe acknowledgements, a refused topic, two pongs, an unsubscribe acknowledgement |
| `ws_orderbook50_btcusdt.json`, `ws_orderbook1_btcusdt.json` | a book snapshot and 40 deltas (`u` +1 each), level-1 snapshots |
| `ws_tickers_btcusdt.json` | a ticker snapshot and 30 deltas naming only the changed fields (mutation M7-3) |
| `ws_public_trade_btcusdt.json`, `ws_all_liquidation.json`, `ws_kline_1_btcusdt.json` | trade batches, liquidations, kline frames (the closing frame holds two bars) |

Total size 271,766 bytes in 36 JSON files (the plan's fixture budget is about 300 KB a venue).

Not captured (the tests build these from the documents and say so): a rate-limit answer (retCode
10006 or HTTP 429), the HTTP 403 IP ban, a region refusal (10009, 10024), a server error (10016), a
book restart (`u` = 1), a maintenance entry of the system status, and any `X-Bapi-Limit*` header
(LIVE: none of the public answers carried one).
