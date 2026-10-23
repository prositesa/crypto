# U-FV-09: Which Bybit key group covers USDT options, spot margin, spread and strategy orders?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2198-2201, 2230 (U-FV-9)
- Verdict: NOT WEB-VERIFIABLE (needs the FV14 signed read; the 10005 answer names the group)
- Accessed: 2026-10-23

## Question

Which Bybit key group covers USDT options, spot margin, spread and strategy orders?

## Answer

The docs describe the Options group as 'USDC Contract' that 'supports trade option and USDC perpetual'; no group is named for spot margin, spread or strategy.

## Sources (official; quotes of at most 25 words)

- URL: https://bybit-exchange.github.io/docs/v5/user/apikey-info
  - Quote: "Permission of USDC Contract. It supports trade option and USDC perpetual."
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

None; the SUB key 'Options group only' is consistent with the docs; FV14 settles.
