# KR-05: Kraken: an API read that shows whether MAIN is unified or portfolio-margined

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` lines :3171 (H-FV9)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **STILL UNVERIFIED**

## Question

Which documented Kraken API read shows that the MAIN account is in the Unified Wallet or portfolio-margined?

## Answer

No documented field states it directly. Documented candidates: (a) GET /derivatives/api/v3/accounts, flex wallet, an object portfolioMarginBreakdown (totalMarketRisk, totalPremium, totalAbsoluteOptionPositionDeltaNotional, netPortfolioDelta, isBuyOnly, futuresMaintenanceMargin, ...), which is not in the flex required list and whose presence condition is not documented; (b) GET portfolio-margining/parameters and POST portfolio-margining/simulate, documented as available only in Kraken pre-prod/demo, not production; (c) the WS balances flag unified_balances for the Unified Wallet (already U-KR-27). Kraken's own product page says portfolio margin is on by default for every options user, with no opt-in.

## Sources (accessed 2026-10-23)

1. https://docs.kraken.com/api-reference/account-information/get-wallets (accounts.flex.portfolioMarginBreakdown)
   > "Breakdown of portfolio margin components."
   Optional (not in flex's required list).
2. https://docs.kraken.com/api-reference/account-information/get-portfolio-margin-parameters
   > "Note: This is currently available exclusively in the Kraken pre-prod environments."
   Elsewhere on the page: 'Kraken Futures DEMO environment'.
3. https://www.kraken.com/pro/options (Kraken Pro options product page)
   > "On Kraken Pro, portfolio margin is on by default for every Options user, with no opt-in required."

## What it changes in the plan

H-FV9 stays as written (ask him, alarm on fields outside the isolated model). Suggestion: the connect read records in the A7 shape fingerprint whether flex.portfolioMarginBreakdown is present and whether its option components are non-zero; a non-zero option component counts as the 'positive read' that stops Kraken entries; absence or zeros keep the ask-him path. The default-on PM for options users supports the warning 'never enable options on this (MAIN) account'.

## Still open / settled by

His account read at connect (KR19, A5/A7).
