# F38 SL-C4 official announcement source with timestamps

| Field | Value |
|---|---|
| Verdict | VERIFIED (exists; keyed, forward-only, no history): SL-C4 stays FORWARD_ONLY |
| Plan line(s) | P10 PLAN:376, 1712; P12 PLAN:1511, 1197, 1478 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |
| Review | corrected 2026-10-23 (lane D review, finding LOW label); original in pre-review/F38-sl-c4-official-announcement-source-with-timestamps.md |

## Question

Is there an official Binance announcement source with publication timestamps, keyless and with history?

## Answer

An official source exists: the Binance CMS WebSocket (wss://api.binance.com/sapi/wss, topic com_announcement_en) pushes each new English announcement with catalogName (for example 'Delisting') and publishDate in ms. It requires an API key and a signature and documents no history endpoint. So no official keyless history with publication times was found. The VERIFIED label means only that the source exists; it does not meet P12 PLAN:1197's exit condition for back-testing (no history, key required, K32), so SL-C4 stays FORWARD_ONLY.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/cms/general-info
   - Quote (words: 7): "The API requires a user's API Key"
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/cms/announcement
   - Quote (words: 15): "When Binance publishes announcements in English (language code: en), subscribed users will receive push notifications."
   - Accessed: 2026-10-23

## What it changes in the plan

SL-C4 stays FORWARD_ONLY (P12 PLAN:1197). The CMS feed conflicts with K32 'official keyless sources' (P10 PLAN:2461), so P10's keyless exchangeInfo-diff route (PLAN:1712) stays; using CMS would need a user decision on a read-only key. Wording note: P10 PLAN:377 'The Binance announcement web API is not an official API' holds for the website's JSON, but an official keyed announcement API (CMS WebSocket) does exist; the K32 decision itself is unchanged.
