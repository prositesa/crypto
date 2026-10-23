# MV-01: Bybit ISOLATED_MARGIN equity threshold (1000 USDC)

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :86 (K10), :2048 (U-4)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED**

## Question

Does Bybit require account equity of at least 1000 USDC to switch a unified account to ISOLATED_MARGIN (and is the threshold really about portfolio margin)?

## Answer

No official page states an equity threshold for Isolated Margin. On the set-margin-mode API page the 1000 USDC text appears only as the reasonMsg of the response example (reasonCode 3400000); the description says only that regular (cross) margin is the default. The Help Center switching criteria (last updated 2026-08-04) for Isolated Margin are: no options orders or positions, no spot margin orders, sufficient assets, no borrowings, spot margin disabled, and a mark price not worse than the post-switch liquidation price. The Portfolio Margin criteria on the same page are an initial margin rate of at most 100 % and no hedge-mode orders or positions, also without an equity threshold, so K10's guess that the threshold is about portfolio margin is not supported by an official page either.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/v5/account/set-margin-mode
   > "Equity needs to be equal to or greater than 1000 USDC"
   Appears only in the Response Example (reasons[].reasonMsg, reasonCode 3400000).
2. https://www.bybit.com/en/help-center/article/Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account (page: last updated 2026-08-04)
   > "Switch from Cross/Portfolio Margin to Isolated Margin: No Options orders or positions. No Spot Margin Trading Orders. Sufficient assets to cover increased margin."
   Further criteria on the page: no borrowings, spot margin disabled, mark price not worse than the liquidation price after the switch. No equity amount anywhere.

## What it changes in the plan

No behaviour change. The A4 activation write stays the live confirmation and BLOCKED_MODE stays the failure path (Q7, never cross). The documented isolated-switch preconditions (no options, no spot-margin orders, no borrowings, spot margin disabled, sufficient assets) are the documented reasons the A4 write can fail; MV22's Arabic fix steps can name them. K10's sentence 'most likely about portfolio margin' should be read as unsupported.

## Still open / settled by

The live answer of the activation write (A4) for his account.
