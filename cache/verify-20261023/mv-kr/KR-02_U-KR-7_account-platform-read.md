# KR-02: Kraken: a documented read that names the account platform; the trading/instruments schema

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` lines :582 (4.7 A4), :1387, :2918 (U-KR-7), :3063 (KR2-EF-03)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED (no documented read names the account platform; the trading/instruments schema is now published); his platform and margin schedule stay NOT WEB-VERIFIABLE (RC-KR1 change 8, KR24 D2)**

## Question

Does any documented Kraken Futures read (in particular GET /derivatives/api/v3/trading/instruments) name the account's platform?

## Answer

No. The get-trading-instruments page now publishes its schema ('all currently accessible markets and indices'): per instrument symbol, pair, base, quote, type, tickSize, minimumTradeSize, maxPositionSize, postOnly, suspended, restricted, mtf, tradfi, isExpired, feeScheduleUid, rebateLevels, marginLevels[], makerProtectionMillis, funding bounds and option fields. It has no account-platform field and no platformsPermitted; platformsPermitted ('Platforms permitted to trade on this market.') exists only on the public GET instruments. GET accounts (get-wallets) gives the flex type as always multiCollateralMarginAccount, again without a platform. So 'the get-trading-instruments schema is unverified' is out of date, and the absence of a platform field is now documented. Two fields of the authenticated schema bear on the licence without naming the platform: mtf ('provided under the MTF license') and restricted (the account is limited to position-reducing orders on that market). mtf also exists on the public instruments ('currently has MTF status'), so it is mainly a market property; only an authenticated mtf value that differs from the public one, or a restricted value, is account-specific. Neither settles U-KR-7.

## Sources (accessed 2026-10-23)

1. https://docs.kraken.com/api-reference/instrument-details/get-trading-instruments (GET https://futures.kraken.com/derivatives/api/v3/trading/instruments)
   > "Returns specifications for all currently accessible markets and indices."
   Schema fields listed in the answer; no platform field.
2. https://docs.kraken.com/api-reference/instrument-details/get-instruments (public instruments schema)
   > "Platforms permitted to trade on this market."
   Description of platformsPermitted (public endpoint only).
3. https://docs.kraken.com/api-reference/account-information/get-wallets (accounts.flex.type)
   > "The type of the account (always multiCollateralMarginAccount)"
4. https://docs.kraken.com/api-reference/instrument-details/get-trading-instruments (fields mtf and restricted; re-checked 2026-10-23)
   > "True if this market is provided under the MTF license."
   > "True if the account is restricted (to position-reducing orders) on this market."
5. https://docs.kraken.com/api-reference/instrument-details/get-instruments (public field mtf; re-checked 2026-10-23)
   > "True if currently has MTF status."

## What it changes in the plan

Text: 'the get-trading-instruments schema is unverified' (:582, :2918) becomes 'the published trading/instruments schema has no platform field'. RC-KR1 change 8 becomes a check that the live key names match the published schema (a key outside it is recorded). Optional diagnostic: compare marginLevels of his trading/instruments rows with the public rows. RC-KR1 change 8 also records the mtf and restricted values of his authenticated trading/instruments rows (and any mtf value that differs from the public row) as a supporting, non-settling indicator. The licence rule is unchanged: U-KR-7 is VERIFIED only by KR24 D2.

## Still open / settled by

RC-KR1 change 8 (live key names) and KR24 D2 (maxLeverage 11 probe) for his platform and schedule.

## Review correction 2026-10-23

The pre-review version (pre-review/KR-02_U-KR-7_account-platform-read.md) listed mtf among the schema fields but did not assess it. The review (low) asked for it; re-checked on both instruments pages on 2026-10-23: REAL. Added the mtf/restricted assessment and the RC-KR1 change 8 recording rule. The verdict is unchanged: U-KR-7 stays VERIFIED only by KR24 D2.
