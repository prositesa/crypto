# KR-02: Kraken: a documented read that names the account platform; the trading/instruments schema

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` lines :582 (4.7 A4), :1387, :2918 (U-KR-7), :3063 (KR2-EF-03)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED (no documented read names the account platform; the trading/instruments schema is now published); his platform and margin schedule stay NOT WEB-VERIFIABLE (RC-KR1 change 8, KR24 D2)**

## Question

Does any documented Kraken Futures read (in particular GET /derivatives/api/v3/trading/instruments) name the account's platform?

## Answer

No. The get-trading-instruments page now publishes its schema ('all currently accessible markets and indices'): per instrument symbol, pair, base, quote, type, tickSize, minimumTradeSize, maxPositionSize, postOnly, suspended, restricted, mtf, tradfi, isExpired, feeScheduleUid, rebateLevels, marginLevels[], makerProtectionMillis, funding bounds and option fields. It has no account-platform field and no platformsPermitted; platformsPermitted ('Platforms permitted to trade on this market.') exists only on the public GET instruments. GET accounts (get-wallets) gives the flex type as always multiCollateralMarginAccount, again without a platform. So 'the get-trading-instruments schema is unverified' is out of date, and the absence of a platform field is now documented.

## Sources (accessed 2026-10-23)

1. https://docs.kraken.com/api-reference/instrument-details/get-trading-instruments (GET https://futures.kraken.com/derivatives/api/v3/trading/instruments)
   > "Returns specifications for all currently accessible markets and indices."
   Schema fields listed in the answer; no platform field.
2. https://docs.kraken.com/api-reference/instrument-details/get-instruments (public instruments schema)
   > "Platforms permitted to trade on this market."
   Description of platformsPermitted (public endpoint only).
3. https://docs.kraken.com/api-reference/account-information/get-wallets (accounts.flex.type)
   > "The type of the account (always multiCollateralMarginAccount)"

## What it changes in the plan

Text: 'the get-trading-instruments schema is unverified' (:582, :2918) becomes 'the published trading/instruments schema has no platform field'. RC-KR1 change 8 becomes a check that the live key names match the published schema (a key outside it is recorded). Optional diagnostic: compare marginLevels of his trading/instruments rows with the public rows. The licence rule is unchanged: U-KR-7 is VERIFIED only by KR24 D2.

## Still open / settled by

RC-KR1 change 8 (live key names) and KR24 D2 (maxLeverage 11 probe) for his platform and schedule.
