# OKX V5 public fixtures (LA-MV1)

LIVE captures for MV8 (OKX public read adapter), MV6 (WS book sync) and MV11 (FakeOKX, read side).
Taken on 2026-10-15 between 23:08:20 and 23:10:04 UTC (2026-10-16 02:08-02:10 local) from the user's Windows
PC, NOT from the router: the task forbade SSH.

How: keyless, unsigned public `GET`s with Python stdlib `urllib` to `https://openapi.okx.com` (one to the older
`https://www.okx.com`), 28 requests at least 1.1 s apart. Then two public WebSockets with `websockets` 17.2
(already in `.venv`), both on port 443, never 8443: `wss://ws.okx.com:443/ws/v5/public` for 58 s, and
`wss://ws.okx.com:443/ws/v5/business` for 58 s, starting 14 s later. Sends on each connection were at least
1.1 s apart. No account, no key, no signature, no login.

## Files

| file | bytes | trimmed | source | what it proves |
|---|---|---|---|---|
| `announcements_delistings.json` | 5757 | no | `openapi.okx.com/api/v5/support/announcements?annType=announcements-delistings` | GET support/announcements annType=announcements-delistings (MV13, Accept-Language en-US): data[0].details[] {annType, title, url, pTime, businessPTime} (first page: 20 items), totalPage '7'. Delisted SWAPs are only visible here (the instruments list drops them). |
| `books_btc_sz50.json` | 3810 | no | `openapi.okx.com/api/v5/market/books?instId=BTC-USDT-SWAP&sz=50` | GET market/books sz=50: asks/bids rows [price, size(contracts), '0' (deprecated liquidated-orders field), orderCount]; ts and seqId (REST carries seqId too). |
| `books_usdc_sz50.json` | 3585 | no | `openapi.okx.com/api/v5/market/books?instId=USDC-USDT-SWAP&sz=50` | GET market/books sz=50 for the thin swap USDC-USDT-SWAP. |
| `candles_btc_1m_l10.json` | 1995 | no | `openapi.okx.com/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=1m&limit=10` | GET market/candles bar=1m limit=10: rows [ts, o, h, l, c, vol(contracts), volCcy(coin), volCcyQuote, confirm], newest first; row 0 confirm '0' (forming). |
| `error_books_unknown_instid.json` | 954 | no | `openapi.okx.com/api/v5/market/books?instId=NOSUCHCOIN-USDT-SWAP` | Unknown instId on books: HTTP 200, code '51001' 'Instrument ID does not exist.' and NO data key at all. |
| `error_candles_bad_bar.json` | 956 | no | `openapi.okx.com/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=7m` | bar=7m: HTTP 200 (not 400) with code '51000' 'Parameter bar error', data []. |
| `error_instruments_bad_insttype.json` | 942 | no | `openapi.okx.com/api/v5/public/instruments?instType=BOGUS` | instType=BOGUS: HTTP 400 with code '51000' 'Parameter instType error' and data []. |
| `error_unknown_path_404.json` | 927 | no | `openapi.okx.com/api/v5/market/nosuchpath?instId=BTC-USDT-SWAP` | Unknown path: HTTP 404 with a JSON body {code:'404', data:[], msg:'Not Found'}. |
| `funding_rate_any_selected.json` | 5334 | yes | `openapi.okx.com/api/v5/public/funding-rate?instId=ANY` | funding interval = nextFundingTime - fundingTime varies per instrument (mutation M8-4); ANY includes FUTURES rows |
| `funding_rate_btc.json` | 1499 | no | `openapi.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP` | GET funding-rate instId=BTC-USDT-SWAP: one row of 17 keys (fundingTime, nextFundingTime, prevFundingTime, settFundingRate, min/maxFundingRate, impactValue...). |
| `funding_rate_history_btc_l10.json` | 2979 | no | `openapi.okx.com/api/v5/public/funding-rate-history?instId=BTC-USDT-SWAP&limit=10` | GET funding-rate-history limit=10: fundingRate, realizedRate, fundingTime, method, formulaType; newest first, 8 h apart. |
| `funding_rate_history_h100_l10.json` | 2911 | no | `openapi.okx.com/api/v5/public/funding-rate-history?instId=H100-USDT-SWAP&limit=10` | GET funding-rate-history limit=10 for H100-USDT-SWAP: rows 2 h apart (interval is per instrument). |
| `history_candles_btc_1h_l5.json` | 1459 | no | `openapi.okx.com/api/v5/market/history-candles?instId=BTC-USDT-SWAP&bar=1H&limit=5` | GET market/history-candles bar=1H limit=5: the same 9-column rows. |
| `instruments_swap_all_rules.json` | 56121 | yes | `openapi.okx.com/api/v5/public/instruments?instType=SWAP` | the MV8 admission count: 485 USDT+linear+live+normal rows of 505; instCategory 1/3/4, ctVal x ctMult, upcChg |
| `instruments_swap_all_selected.json` | 18765 | yes | `openapi.okx.com/api/v5/public/instruments?instType=SWAP` | full SWAP records for each edge: inverse, pre_market, preopen, stock/commodity categories, upcChg, ctVal extremes, openType |
| `instruments_swap_btc.json` | 2098 | no | `openapi.okx.com/api/v5/public/instruments?instType=SWAP&instId=BTC-USDT-SWAP` | GET instruments instType=SWAP instId=BTC-USDT-SWAP: one record; instIdCode is a JSON NUMBER, every other value a string (or list/bool). |
| `mark_price_btc.json` | 1048 | no | `openapi.okx.com/api/v5/public/mark-price?instType=SWAP&instId=BTC-USDT-SWAP` | GET mark-price instType=SWAP instId=BTC-USDT-SWAP: {instId, instType, markPx, ts}. |
| `mark_price_swap_all_selected.json` | 1534 | yes | `openapi.okx.com/api/v5/public/mark-price?instType=SWAP` | bulk mark-price shape for all swaps in one call |
| `open_interest_btc.json` | 1155 | no | `openapi.okx.com/api/v5/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP` | GET open-interest instType=SWAP instId=BTC-USDT-SWAP: oi (contracts), oiCcy (coin), oiUsd; long decimal strings. |
| `open_interest_swap_all_selected.json` | 1828 | yes | `openapi.okx.com/api/v5/public/open-interest?instType=SWAP` | bulk open-interest shape for all swaps in one call |
| `position_tiers_btc_isolated.json` | 21401 | no | `openapi.okx.com/api/v5/public/position-tiers?instType=SWAP&tdMode=isolated&instFamily=BTC-USDT` | GET position-tiers instType=SWAP tdMode=isolated instFamily=BTC-USDT: 99 tiers; minSz/maxSz in CONTRACTS (BracketTable QUANTITY), mmr, imr, maxLever; instId empty, uly and instFamily set. |
| `position_tiers_usdc_cross.json` | 3048 | yes | `openapi.okx.com/api/v5/public/position-tiers?instType=SWAP&tdMode=cross&instFamily=USDC-USDT` | cross-mode tier table of a thin swap; first and last tiers |
| `price_limit_btc.json` | 1047 | no | `openapi.okx.com/api/v5/public/price-limit?instId=BTC-USDT-SWAP` | GET price-limit instId=BTC-USDT-SWAP: buyLmt, sellLmt, enabled (a JSON boolean), ts. |
| `system_status.json` | 868 | no | `openapi.okx.com/api/v5/system/status` | GET /api/v5/system/status keyless: code '0', data EMPTY (no maintenance scheduled). |
| `ticker_btc.json` | 1247 | no | `openapi.okx.com/api/v5/market/ticker?instId=BTC-USDT-SWAP` | GET market/ticker instId=BTC-USDT-SWAP (singular endpoint): one row, same 16 keys as the bulk rows. |
| `tickers_swap_all_selected.json` | 3828 | yes | `openapi.okx.com/api/v5/market/tickers?instType=SWAP` | bulk tickers shape (504 rows; the preopen swap has no ticker) |
| `time.json` | 911 | no | `openapi.okx.com/api/v5/public/time` | GET /api/v5/public/time on openapi.okx.com: data[0].ts string ms. PC clock 1098 ms AHEAD of OKX |
| `time_www.json` | 925 | no | `www.okx.com/api/v5/public/time` | The same on the older origin www.okx.com: still answers (MV8 uses openapi.okx.com). PC clock 1114 ms AHEAD of OKX |
| `trades_btc_l20.json` | 3440 | no | `openapi.okx.com/api/v5/market/trades?instId=BTC-USDT-SWAP&limit=20` | GET market/trades limit=20: instId, side, sz, px, source, tradeId, ts (newest first). |
| `ws_bbo_tbt_btc.json` | 4317 | yes | `wss ws.okx.com:443/ws/v5/public` | bbo-tbt: first 15 frames; one level each side, seqId but NO prevSeqId and no action. Unsubscribed at +50 s. |
| `ws_books5_btc.json` | 4735 | yes | `wss ws.okx.com:443/ws/v5/public` | books5: first 8 frames; 5 levels each side, instId inside data, seqId, no action/prevSeqId. |
| `ws_books_btc.json` | 47655 | yes | `wss ws.okx.com:443/ws/v5/public` | MV6 OKX replay: snapshot + updates chained by prevSeqId == last seqId; checksum always 0 |
| `ws_candle1m_btc_business.json` | 2229 | yes | `wss ws.okx.com:443/ws/v5/business` | candles live on the business endpoint; confirm flips to '1' at minute close |
| `ws_control_business.json` | 1684 | no | `wss ws.okx.com:443/ws/v5/business` | business connection control; data can precede the subscribe ack |
| `ws_control_public.json` | 6290 | no | `wss ws.okx.com:443/ws/v5/public` | subscribe event {id, event, arg, connId}; error {event:'error', code:'60018', msg, connId, id}; text ping -> text pong |
| `ws_funding_rate_btc.json` | 2302 | no | `wss ws.okx.com:443/ws/v5/public` | funding-rate: all frames (2 in 58 s): the first right after subscribe, the second 3.5 s later with a new rate, none after; full 17-key rows like REST. |
| `ws_liquidation_orders_swap.json` | 2012 | no | `wss ws.okx.com:443/ws/v5/public` | liquidation-orders instType=SWAP: all frames (3 in 58 s, three different coins); details[] {bkLoss, bkPx, ccy, posSide, side, sz, ts}. |
| `ws_mark_price_btc.json` | 2111 | yes | `wss ws.okx.com:443/ws/v5/public` | mark-price: first 6 frames {instId, instType, markPx, ts}. |
| `ws_tickers_btc.json` | 5137 | yes | `wss ws.okx.com:443/ws/v5/public` | tickers: first 10 frames; full 16-field rows every push (no deltas, unlike Bybit). |
| `ws_trades_btc.json` | 4035 | yes | `wss ws.okx.com:443/ws/v5/public` | trades: first 12 frames {instId, tradeId, px, sz, side, ts, count, source, seqId}. |

JSON total: 234879 bytes in 40 files (budget about 300 KB per venue).

## Facts the files show (LIVE, this capture only)

1. `instruments instType=SWAP` has no pagination: one answer of about 543 KB with 505 rows. Admission
   (settleCcy USDT, ctType linear, state live, ruleType normal) gives 485: instCategory 1 x286, 3 (stocks) x190,
   4 (commodities) x9. The other rows are 4 `pre_market` (ANTHROPIC, MOONSHOT, OPENAI, OURA), 15 inverse
   coin-margined, and 1 `preopen` (DNA-USDT-SWAP: almost every field "", `instIdCode` null, listTime in the
   future).
2. No delisted state exists in the SWAP list: only live and preopen appear, and a delisted swap simply vanishes.
   Delistings are visible only through `support/announcements` (captured: page 1 of 7, 20 items).
3. `ctMult` is "1" everywhere ("" on the preopen row). `ctVal` runs from 0.0001 (YFI) to 10000000 (PEPE), so
   contract_value = ctVal x ctMult is needed. 13 rows carry a non-empty `upcChg` (pending tickSz or maxMktSz
   changes with effTime).
4. `funding-rate instId=ANY` returns 747 rows: 504 SWAP plus 243 FUTURES (`*-USD_UM_XPERP-*`). The SWAP
   intervals (nextFundingTime - fundingTime) are 8 h x290, 4 h x212 and 2 h x2 (H100-USDT-SWAP's history is 2 h
   apart). `nextFundingRate` is always "", method is always `current_period`, and formulaType is always `withRate`.
5. Types: `instIdCode` is a JSON number, price-limit `enabled` is a JSON boolean, and REST books carry `seqId`.
   Everything else is a string.
6. Errors: a bad instType gives HTTP 400, code "51000". A bad bar gives HTTP 200 (not 400), code "51000". An
   unknown instId gives HTTP 200, code "51001" with NO `data` key. An unknown path gives HTTP 404 with JSON
   `{"code":"404","data":[],"msg":"Not Found"}`.
7. WS `books`: a 400 x 400 snapshot with `prevSeqId` -1, then 521 updates, each with `prevSeqId` equal to the
   previous `seqId`. `seqId` steps by more than 1, `checksum` was 0 on every frame (deprecated), and there was no
   empty heartbeat update in 58 s.
8. `bbo-tbt`, `books5` and `trades` carry `seqId` but no `prevSeqId`. The `tickers` WS pushes full 16-field rows
   (no deltas, unlike Bybit). `funding-rate` pushed right after subscribe, again 3.5 s later with a new rate, then
   nothing for the remaining 45 s.
9. WS errors: an unknown channel, and `candle1m` on `/public`, both give `{"event":"error","code":"60018"}`.
   `candle1m` works on `/business`, where the first candle DATA frame arrived BEFORE the subscribe event.
10. The text `ping` is answered with the text `pong`. The handshake carries `Ok-Push-Connection-Id` on
    `/business` only.
11. Both `openapi.okx.com` and `www.okx.com` answered via Cloudflare POP JED. `x-routed-to` was TKY on every
    market and public answer, but HK on `system/status` and `support/announcements`. No rate-limit headers came
    back.

## File format

Every file is one JSON object. `header` holds `source_url`, `params`, `captured_utc`, `http_status`,
`response_headers_subset`, `trimmed` and `note`, plus `local_send_ms`, `local_recv_ms`, `rtt_ms`,
`original_body_bytes` and, for an untrimmed body, `body_vs_wire` (checked: `byte-identical`, or
`identical except insignificant JSON whitespace on the wire`). REST files then hold `body`: the parsed answer as
compact JSON, key order kept, no value edited. WebSocket files hold `frames`, one per line, as
`{"t": local ms, "msg": frame}` (`"dir": "out"` marks a frame we sent). `params` of a WS file is the subscribe
message we sent. Cookies are never kept.

A trimmed list keeps the real envelope and a SUBSET of the rows (rows unedited). `selection_reasons` says why each
row was kept, and `summary` holds counts over ALL rows taken before the trim. The `*_rules.json` files are
PROJECTIONS: every row, but only the listed `columns`. A trimmed WS file keeps a contiguous PREFIX of the frames;
`stats` in its header is computed over every frame of the window.

All times named `t`, `local_*` and `captured_utc` are the PC clock, which ran about 1.1 s AHEAD of the venue
(see `time.json`, `server_minus_local_mid_ms`).

## Gaps and what failed

- Nothing failed: all 28 REST requests answered (the four error captures were deliberate), and both WS stayed up
  for their whole windows.
- Not from the router (no SSH allowed).
- No 50011 (rate), 50102 (timestamp), 50101/50105/50110/50111/50113/50119 or 60xxx login answers: they need a
  key or abuse. The FakeOKX rows for them must cite the docs.
- Delisted SWAP instruments cannot be read from the public instruments endpoint at all, only from announcements.
- No `books` reset (seqId < prevSeqId) and no empty 60 s heartbeat were seen; `liquidation-orders` gave only 3
  frames (STRK, PEPE, AAVE) and `funding-rate` 2.
- The 30 s idle cut, the limit of 480 subscribes an hour and the limit of 3 connects a second were not exercised.
- The `/business` connect came about 0.5 s after an app-level `ping` on the `/public` connection. These were two
  WS frames within 1 s at OKX; the REST pacing was unaffected.
- The thinnest crypto USDT swap by 24 h USD volume was USDC-USDT-SWAP, a stablecoin pair. Its cross tiers are
  trimmed to the first 8 and the last 2 of 93.
- The untrimmed raw captures (about 3.3 MB with every WS frame) stayed in the session scratch directory outside
  the repo.
