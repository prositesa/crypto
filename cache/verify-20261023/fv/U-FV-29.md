# U-FV-29: Does any venue publish a public option-history archive?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1081-1082, 1142-1143, 2250 (U-FV-29)
- Verdict: CONTRADICTED
- Accessed: 2026-10-23

## Question

Does any venue publish a public option-history archive?

## Answer

Yes. OKX GET /api/v5/public/market-data-history accepts instType OPTION (trades, 1-minute candles, order books); LIVE it returns daily files such as BTC-USD-optionchain-trades-2026-10-18.zip and monthly files back to at least 2024-10. Binance data.binance.vision has option EOHSummary (ends 2023-10-23 for BTCUSDT) and BVOLIndex (to 2026-10-22). Bybit public.bybit.com has no option folder; none found for Kraken.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/docs-v5/en/
  - Quote: "instType String Yes Instrument type SPOT FUTURES SWAP OPTION"
  - Source date / kind: API docs, Get historical market data; accessed 2026-10-23
- URL: https://www.okx.com/api/v5/public/market-data-history?module=1&instType=OPTION&instFamilyList=BTC-USD&dateAggrType=daily
  - Quote: "BTC-USD-optionchain-trades-2026-10-18.zip"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://data.binance.vision/?prefix=data/option/daily/
  - Quote: "data/option/daily/BVOLIndex/ ... data/option/daily/EOHSummary/"
  - Source date / kind: LIVE listing 2026-10-23 of Binance's public data site data.binance.vision (machine-read through its S3 listing host s3-ap-northeast-1.amazonaws.com, bucket name data.binance.vision); EOHSummary/BTCUSDT 2023-05-18 to 2023-10-23, BVOLIndex/BTCBVOLUSDT to 2026-10-22; accessed 2026-10-23

## What it changes in the plan

'No public option history archive' is wrong for OKX (trades, candles, books) and partly for Binance (2023 summaries, BVOL index).

## Correction (CONTRADICTED)

- Corrected fact: OKX publishes option trade, candle and order-book history (backfill in progress); Binance has hourly option summaries only up to 2023-10-23 and a BVOL index; Bybit and Kraken: none found.
- Task text that must change: 7.10/8.2 options-history text (1081-1082 and 1142-1143): add the OKX archive (and Binance EOHSummary 2023) as a backfill source for OKX option lineages; FV26 survey scope; RC-FV1 still records IV and greeks, which no archive provides.

## Review correction (2026-10-23)

- The Binance citation now names data.binance.vision instead of the raw bucket host (same bucket). Verdict (CONTRADICTED) and plan change unchanged.
- Pre-review copy: pre-review/U-FV-29.md.
