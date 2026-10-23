# X-BY-USDCPERP: Do Bybit USDC perpetuals need the Options key group (OptionsTrade)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 408, 2198
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Do Bybit USDC perpetuals need the Options key group (OptionsTrade)?

## Answer

Yes: the Options group is the 'USDC Contract' permission and covers options and USDC perpetuals.

## Sources (official; quotes of at most 25 words)

- URL: https://bybit-exchange.github.io/docs/v5/user/apikey-info
  - Quote: "Permission of USDC Contract. It supports trade option and USDC perpetual."
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey
  - Quote: "Options: USDC Contract. ["OptionsTrade"]"
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

Rows 408 and 2198 lose their UNVERIFIED flag. Consequence to record: ticking OptionsTrade on the MAIN key for USDC perps also lets that key trade options on MAIN, so GUARD.SLOT_SCOPE must refuse category=option on MAIN (options only on SUB, C-FV3).
