# F16 Reduce-only acceptance during TradFi NO_TRADING

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED |
| Plan line(s) | P10 PLAN:1958, 2427 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Are reduce-only orders accepted on a TradFi perpetual while its trading schedule shows NO_TRADING?

## Answer

Not stated in any official source found. Binance Academy (updated 2026-04-23) says TradFi Perps trade 24/7, so for equity perps NO_TRADING is the underlying's session, not a contract halt. Secondary press (PANews, 2026-09-15; no official Binance announcement located) reports that commodity TradFi perps moved to 24/5 from 2026-09-15 21:00 UTC, i.e. a real weekend closure in which order handling is undocumented. The change log (2026-09-21) lists REGULAR and NO_TRADING sessions.

## Sources (official only, unless labelled)

1. https://www.binance.com/en/academy/articles/how-to-trade-stock-perpetual-contracts-on-binance
   - Quote (words: 12): "TradFi Perps trade continuously, 24 hours a day, seven days a week."
   - Note: Binance Academy, updated 2026-04-23
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/change-log
   - Quote (words: 6): "with session types "REGULAR" and "NO_TRADING"."
   - Note: entry 2026-09-21 (FX market)
   - Accessed: 2026-10-23
3. https://panews.io/articles/01a0a2e6-1a56-7280-86a9-da626aacdb0d (SECONDARY PRESS, NOT AN OFFICIAL SOURCE; context only)
   - Note: NOT OFFICIAL, context only: commodity TradFi perps to 24/5 from 2026-09-16 05:00 UTC+8
   - Accessed: 2026-10-23

## What it changes in the plan

No change to PM-4 (no exit plan depends on it). The P5 probe must cover a commodity weekend closure, and OP15's pre-close rule should take closure times from the Trading Schedule for commodity and equity perps alike.
