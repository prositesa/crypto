# P5-P1: re-read of the official Binance pages for the UNVERIFIED facts of the Phase 5 plan

- Task: P5-P1 (`C:/Users/NSDAA/CRYPTO/.cache/ROADMAP.md`). Plan: `C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md` (2285 lines, read 2026-10-23). The scope is every row the plan marks UNVERIFIED, plus every row of its section 17 ("UNVERIFIED FACTS CARRIED TO THE GO LIVE PACKAGE").
- Access date: 2026-10-23, about 10:00-10:20 UTC. No login. No order, no signed request, no account action.
- Sources: official pages only.
  - developers.binance.com: the current docs (`/en/docs/products/...` pages, the `/en/docs/catalog/...` API reference and the official full-text export `/en/docs/llms-full.txt`) and the legacy docs (`/legacy-docs/...`, still published and kept current: they carry the 2026-07 `modifyId` and the CM-migration texts).
  - www.binance.com support FAQ, blog and academy pages.
- Verdicts:
  - VERIFIED: an official page states the answer, and it agrees with the plan's assumption.
  - CONTRADICTED: an official page states something different from what the plan assumes.
  - STILL UNVERIFIED: no official page states it.

  The plan files themselves are not edited; this folder only records evidence.
- LOCATION (read this first): this folder is
  `C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/p5-design-work/verify/`
  (with `raw/`), inside the git-ignored `.cache` of a LINKED worktree. It is NOT at the path the plan
  names (`PLAN.md:1974`, `.cache/p5-design/verify/` in the canonical checkout), and `sync` resolves a
  linked worktree to the canonical checkout's cache, so this folder is not mirrored to `sync-state`.
  It is lost when the worktree is retired unless the lead copies the whole folder (with `raw/`) to
  `C:/Users/NSDAA/CRYPTO/.cache/p5-design/verify/` and runs `sync`, or records this location in
  `docs/HANDOFF.md` and PLAN section 16. That copy is outside this task's files and is left to the lead.

## Facts and verdicts

| ID | Fact | Verdict | Plan line(s) it settles | File |
|---|---|---|---|---|
| F01 | COIN-M algoOrder parameters | STILL UNVERIFIED | PLAN.md:624, :1997, C-11 :159-164, :1058 | F01-coinm-algo-order-parameters.md |
| F02 | Effective date of -4120 for stop types on /dapi/v1/order | STILL UNVERIFIED (no date; endpoint pages already read "in force after CM migration") | :1997, :1246, :712, H-FV6 :2284-2285 (fv U-BN-10) | F02-coinm-4120-effective-date.md |
| F03 | Where COIN-M algo updates arrive (ALGO_UPDATE on dstream) | STILL UNVERIFIED | :164, :1997, :1355 | F03-coinm-algo-update-delivery.md |
| F04 | A single-algo GET (and algo history) on COIN-M | STILL UNVERIFIED (none documented) | :164, :1997, :1058 | F04-coinm-single-algo-get.md |
| F05a | "settlement_autoclose-" prefix on fapi | VERIFIED | :790, :1998, :887 | F05a-settlement-prefix-fapi.md |
| F05b | Settlement prefix on dapi | CONTRADICTED on the COIN-M product page ("delivery_autoclose-"); the Portfolio-Margin Futures Order update page (fs=CM) uses "settlement_autoclose-": two official pages disagree | :790, :786, :887, :1254, :1998 | F05b-settlement-prefix-dapi.md |
| F06 | Whether quarterly delivery cancels open orders | STILL UNVERIFIED (cancellation undocumented; the last-10-minutes rule has two conflicting texts: FAQ "Reduce Only is enabled", 2020 blog "no orders will be accepted") | :887, :1998, :1260, :1937 (fv U-BN-11) | F06-delivery-cancels-open-orders.md |
| F07 | countdownCancelAll algo scope (and COIN-M availability) | STILL UNVERIFIED | :1941 (U9), :1994 (BX-CXL-06), :1466, :1474 | F07-countdowncancelall-algo-scope.md |
| F08 | Error code when the TradFi-Perps agreement is unsigned | STILL UNVERIFIED | :1956, :2001 | F08-tradfi-agreement-error-code.md |
| F09 | One listenKey per account or per key | STILL UNVERIFIED for the per-key question (documented: POST returns the ACCOUNT's active key, as C-14 already assumes; not documented: whether a second API key gets the same key) | :2002, :843, :1354-1356, :177-180 | F09-listenkey-per-account-or-key.md |
| F10 | closePosition parameter rule (BX-ALG-06) | STILL UNVERIFIED (contradiction persists; two fapi/dapi parameter pages say omit quantity and reduceOnly; the newest dated text, 2026-08-25, agrees but is papi-only, indirect evidence) | :223, :1992, :1260, :1058 | F10-closeposition-parameter-rule.md |
| F11 | Whether openOrders includes algo orders | STILL UNVERIFIED | :1993, :1260, :857 | F11-openorders-includes-algo.md |
| F12 | Whether two stops can coexist (BX-PROBE-06) | STILL UNVERIFIED (USD-M algo migration notes: no margin check before trigger; conflicts may show only at trigger time via ALGO_UPDATE) | :717, :1993, :1260, :799 | F12-two-stops-coexist.md |
| F13 | allOpenOrders algo scope (BX-CXL-02) | STILL UNVERIFIED | :230, :628, :935 | F13-allopenorders-algo-scope.md |
| F14 | REST query lag bound after an accept (RC-A12) | STILL UNVERIFIED (lag documented, no bound) | :1995, :692, :1259 | F14-rest-query-lag-bound.md |
| F15 | Whether -5028 guarantees no order | STILL UNVERIFIED | :153, :1996, :684, :771 | F15-5028-guarantees-no-order.md |
| F16 | Algo-trigger child clientOrderId form | STILL UNVERIFIED | :1999, :1260 | F16-algo-trigger-child-client-id.md |
| F17 | Reduce-only acceptance during TradFi NO_TRADING | VERIFIED (perpetuals trade 24/7; no close-only rule documented) | :2001, :888 | F17-tradfi-reduce-only-during-no-trading.md |
| F18 | Whether STP acts on a triggered algo order | VERIFIED (by documentation, not probed) | :220, :2003, :1324 | F18-stp-on-triggered-algo-order.md |
| F19 | Partial-MARKET final status | STILL UNVERIFIED (strong hint: EXPIRED, er=9) | :2004, :1260, :682 | F19-partial-market-final-status.md |
| F20a | Stream commission n per fill or cumulative, fapi | STILL UNVERIFIED | :2004, :1260, :882 | F20a-stream-commission-n-fapi.md |
| F20b | Stream commission n per fill or cumulative, dapi | VERIFIED (per trade) | :2004, :1260, :882 | F20b-stream-commission-n-dapi.md |
| F21 | One key covers COIN-M with the same Futures permission | STILL UNVERIFIED | :2006 | F21-one-key-covers-coinm.md |
| F22 | forceOrders, allOrders and userTrades return UM and CM data: semantics | STILL UNVERIFIED (statement verified, selection rule not) | :831 | F22-um-cm-history-semantics.md |
| F23 | Whether algo orders count for -4047 (marginType) | STILL UNVERIFIED | :1463 | F23-4047-counts-algo-orders.md |

Totals: 25 facts. VERIFIED 4 (F05a, F17, F18, F20b). CONTRADICTED 1 (F05b, on the COIN-M product page; a Portfolio-Margin page disagrees). STILL UNVERIFIED 20.

## What this changes for the P5 owner (recommendations; the plan is not edited here)

1. F05b (CONTRADICTED on the COIN-M product page; the PM Futures Order update page, fs=CM, says `settlement_autoclose-`; owner E1 and E3, and P5-P2 wire_facts):
   - On DAPI, `c` starting with `delivery_autoclose-` or `settlement_autoclose-` is exchange settlement (DELIVERY_SETTLEMENT), never FOREIGN.
   - Recognise both `settlement_autoclose-` and `delivery_autoclose-` on both venues.
   - Keep the status-plus-flat fallback.
   - The FakeBinance row at `:1254` needs BOTH spellings on EACH venue (four rows), so that a DAPI `settlement_autoclose-` order and a FAPI `delivery_autoclose-` order are tested too.
2. F05a: the wording at `:790` "DOC only on a legacy Portfolio-Margin page" is outdated for fapi: the prefix is on the USD-M Order Update example and the USD-M STP FAQ.
3. F22: de-duplicate UM/CM history rows by the row's own contract family (derived from the symbol) plus symbol and id, not by the host queried, so that a COIN-M trade read through both fapi and dapi is not counted twice.
4. F18: STP on algo orders is documented. The algo default is NONE (New Order: EXPIRE_MAKER), and STP is void under FOK and GTX. So always send `selfTradePreventionMode` on algo orders (C-21 already does), and keep protective algo orders GTC.
5. F19: set the PARTIAL_MARKET_FINAL_STATUS default to EXPIRED with `er=9`.
6. F20a and F20b: set the N_COMMISSION_SEMANTICS default to PER_FILL. It is documented on DAPI; on FAPI it is consistent with the same field.
7. F09 (STILL UNVERIFIED for the per-key question): the docs say POST returns the ACCOUNT's active listenKey; they never mention API keys, so whether a second key on the same account gets the same listenKey stays in the GO LIVE package (closure: a signed READ with two keys, POST and PUT only, never DELETE). Design for the worse case meanwhile: another client of the same account (his app or another key) may receive our key, and its DELETE would close our stream. Add a FakeBinance switch (proposed LISTENKEY_SHARED_ACROSS_KEYS, default true, both cases tested). The existing rules already cover the rest: never DELETE; on -1125 or listenKeyExpired, POST, reconnect and run a FULL resync.
8. F16: link a triggered stop to its engine order by `ai` / `actualOrderId` (orderId), never by the engine order's clientOrderId. An engine order whose orderId equals a known `actualOrderId` is OWN.
9. F12: treat -2022 or -4118 on a protective re-place as "cannot coexist" for that venue, but not as the only signal: the USD-M algo migration notes (change log 2025-11-06) say there is no margin check before a conditional order triggers, and GTE_GTC depends on positions only, so a conflict may appear only at trigger time as an ALGO_UPDATE REJECTED or `rm` reason. Keep TWO_STOPS_COEXIST=false until BX-PROBE-06; the SIM models both the placement reject and the trigger-time reject. The 200-algo-order limit is per account (shared with his manual TP/SL).
10. F21: the doc says the Futures API is unusable if the key predates the futures account or portfolio margin is enabled. The key preflight should treat PM enabled as a blocker.
11. F06: an EXPIRED with `er=7` (symbol delisted) is exchange-caused, not an engine fault. The last 10 minutes before delivery: the FAQ (updated 2026-01-02) allows closes ("Reduce Only is enabled"), but an official blog (2020-06-12, still published) says no orders are accepted at all. So any close-before-delivery (U8, Phase 11) must FINISH before T-10 min, retries included; a close not done by then is left to cash settlement and recorded, never retried into the window.
12. F10: the "omit quantity and reduceOnly" default rests on two fapi/dapi parameter pages (USD-M New Algo Order, COIN-M New Order). The 2026-08-25 change-log entry is a Portfolio-Margin change to `POST /papi/v1/um/algo/order`, so it is papi-only, indirect evidence, not a third fapi page. The C-22 order is unaffected.

## New since the plan (found while reading; not UNVERIFIED rows)

- 2026-10-16 (change log 2026-10-15): `GET /fapi/v1/income` and `GET /dapi/v1/income` no longer support `page`; use `startTime` and `endTime`. VenueReads.income_window and every income pagination must use time windows only.
- 2026-10-20: `GET /{f,d}api/v1/income/asyn` is limited to 100 requests a month, shared between the web download page and the API and between USD-M and COIN-M.
- 2026-10-23: `callbackRate` maximum for USD-M algo TRAILING_STOP_MARKET is now 20 (was 10). The COIN-M New Order page still says max 10, and Place Multiple Orders says max 4. Trailing-stop limits are per venue.
- The User Data Streams pages (USD-M and COIN-M) now state a message ordering guarantee: on one connection, messages of the same event type are strictly ordered by `T` and `E`. Ordering across types is by `E`. This matches BX-STR-04 "ordered within a type only".
- Futures TradFi Perps Contract (`POST /fapi/v1/stock/contract`) has request weight 50 (legacy page). It is never sent; the number matters only for the refusal list.

## UNVERIFIED rows of the plan that are not Binance documentation facts (not in this task's scope)

- Router facts (U13): the container round trip and clock offset, NVMe flush honesty and ext4 barriers, the RTC across a power cut, and the time to RUNNING (`:106`, `:1843`, `:2005`). These are settled by the user-run router measurements.
- Whether two `linux_gate` runs can coexist (`:405`, `:1971`). Internal tooling.
- Real-kill test cost on Linux (`:1833`). Measured in E19.
- Whether httpx2 or httpcore2 retry a POST on a stale connection (`:2000`). MEASURED in E7.

## Evidence copies (all under `raw/`)

- `raw/cm-um-integration-notice.md`: https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice (fetched as `.md`).
- `raw/coin-futures-change-log.md`: https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/change-log (the shared derivatives change log, newest entry 2026-10-23).
- `raw/coin-futures-user-data-streams.md`: https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/user-data-streams
- `raw/usds-futures-user-data-streams.md`: https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams
- `raw/llms-full-excerpts/*.txt`: line ranges of https://developers.binance.com/en/docs/llms-full.txt. The full 8.3 MB file (sha256 `060303ca19f25df43346c5b4e6e8bb5c47aa90cab2e7eadd020cfaa7904f92fc`) was downloaded, cut to the sections used and then deleted. Each excerpt names its line range in its first line.
- `raw/legacy/*.txt`: the text of the legacy pages, each starting with its `SOURCE:` URL (downloaded with curl and stripped to the article text). Added in the review round: `raw/legacy/pm-event-futures-order-update.txt` (Portfolio Margin "Event: Futures Order update", HTTP 200, 47137 bytes, 10:35 UTC), the page that documents `settlement_autoclose-` with `fs`=UM or CM.
- Read with WebFetch only, with no raw copy, because www.binance.com answers direct downloads with a bot challenge (HTTP 202, empty body), and the catalog pages are client-rendered:
  - the Delivery and Settlement FAQ;
  - the "What Can You Expect on Futures Expiration Day?" blog post;
  - "About Quarterly Futures Contract";
  - the Binance Academy stock-perpetual guide;
  - the COIN-M system upgrade announcement;
  - the wallet API-key-permission catalog page;
  - the USD-M and COIN-M catalog trade pages.

  Each quote from these pages was re-requested word for word.

## Limits of this reading

- Documentation only, as the task requires: none of the STILL UNVERIFIED rows can be closed by reading. Their closure path in the plan is unchanged: SIM switches, the GO LIVE package (AR-DEMO-02) and signed READs once the container key exists.
- Each quoted line in the fact files is at most 25 words (the task's limit); all but one are 15 words or fewer.

## Review round (2026-10-23, about 10:35-10:40 UTC)

Six reviewer findings, each checked against the official pages before changing anything:

- F05b: confirmed. The PM Futures Order update page (`fs` 'CM' for COIN-M) documents `settlement_autoclose-`; the COIN-M Event: Order Update page, re-fetched, still says `delivery_autoclose-`. Verdict reworded; FakeBinance now needs both spellings on each venue.
- F09: confirmed. No page mentions API keys; the open item is per key. VERIFIED changed to STILL UNVERIFIED; the item stays in the GO LIVE package.
- F10: confirmed. The 2026-08-25 entry sits under "Portfolio Margin" and names `POST /papi/v1/um/algo/order`. Now labelled papi-only, indirect; two fapi/dapi pages counted, not three. Verdict unchanged.
- F12: confirmed. Change log 2025-11-06 (raw copy lines 902-904) and the ALGO_UPDATE REJECTED / `rm` fields added; recommendation qualified. Verdict unchanged.
- F06: confirmed. The blog page (2020-06-12) says no orders are accepted in the last 10 minutes; the FAQ (updated 2026-01-02), re-read, says closes are allowed. Conflict and the T-10 min consequence added. Verdict unchanged.
- INDEX location: confirmed (`C:/Users/NSDAA/CRYPTO/.cache/p5-design/verify` does not exist). The copy to the canonical checkout is outside this task's files; the LOCATION note at the top records the actual path and the copy the lead must make.

Totals changed from VERIFIED 5 / CONTRADICTED 1 / STILL UNVERIFIED 19 to VERIFIED 4 / CONTRADICTED 1 / STILL UNVERIFIED 20.

## Independent second reading (Kimi Code, 2026-10-23 ~23:40 local)

Kimi Code unknowingly re-read the 7 P1-listed facts (the canonical folder did not exist when Kimi
checked at ~16:40; this set landed at 17:44). Duplicates removed; the kept deltas are in
`KIMI-RECHECK-2026-10-23.md`: no verdict above is contradicted; F02 gains dated official anchors
(UM effective 2025-12-09; CM via the CM-UM integration effective 2026-06-30); F07 gains the
official separate algo cancel-all endpoint `DELETE /fapi/v1/algoOpenOrders`; F03/F04/F08 gain UM
citations; F05a/F05b/F06/F09: his reading was deeper or equal.
