# MV-01: Bybit ISOLATED_MARGIN equity threshold (1000 USDC)

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :86 (K10), :2048 (U-4)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action); review correction 2026-10-23
- Verdict: **STILL UNVERIFIED (no current official page states or rules out an equity threshold for Isolated; A4 settles it)**; sub-note: K10's own observation (the 1000 USDC text appears only in the API response example) is VERIFIED

## Question

Does Bybit require account equity of at least 1000 USDC to switch a unified account to ISOLATED_MARGIN (and is the threshold really about portfolio margin)?

## Answer

No current official page states an equity threshold for Isolated Margin, and none rules one out, so the threshold itself stays unverified. K10's observation is confirmed: on the set-margin-mode API page the 1000 USDC text appears only as the reasonMsg of the response example (reasonCode 3400000); the description says only that regular (cross) margin is the default. The Help Center switching criteria (last updated 2026-08-04) for Isolated Margin are: no options orders or positions, no spot margin orders, sufficient assets, no borrowings, spot margin disabled, and a mark price not worse than the post-switch liquidation price. The Portfolio Margin criteria on the same page are an initial margin rate of at most 100 % and no hedge-mode orders or positions, also without an equity amount. Older Bybit material did tie 1,000 USDC to Portfolio Margin: a Bybit Learn guide (page metadata dateModified 2023-02-27, written for the pre-UTA USDC Derivatives Account) lists a minimum net equity of 1,000 USDC as the first Portfolio Margin condition. No current official page confirms it.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/v5/account/set-margin-mode
   > "Equity needs to be equal to or greater than 1000 USDC"
   Appears only in the Response Example (reasons[].reasonMsg, reasonCode 3400000).
2. https://www.bybit.com/en/help-center/article/Differences-Between-the-Margin-Modes-Under-the-Unified-Trading-Account (page: last updated 2026-08-04)
   > "Switch from Cross/Portfolio Margin to Isolated Margin: No Options orders or positions. No Spot Margin Trading Orders. Sufficient assets to cover increased margin."
   Further criteria on the page: no borrowings, spot margin disabled, mark price not worse than the liquidation price after the switch. No equity amount anywhere.
3. https://www.bybit.com/en/learn/bybit-uta/how-does-portfolio-margin-benefit-a-trader (page metadata dateModified 2023-02-27)
   > "Maintain a minimum net equity of 1,000 USDC"
   First of three Portfolio Margin conditions; the other two concern the USDC Derivatives Account (pre-UTA). Historical, not current policy.

## What it changes in the plan

No behaviour change. The A4 activation write stays the live confirmation and BLOCKED_MODE stays the failure path (Q7, never cross). The documented isolated-switch preconditions (no options, no spot-margin orders, no borrowings, spot margin disabled, sufficient assets) are the documented reasons the A4 write can fail; MV22's Arabic fix steps can name them. U-4 stays open as written at :2048. K10's remark 'most likely about portfolio margin': older Bybit material tied 1,000 USDC to Portfolio Margin; not confirmed on a current official page.

## Still open / settled by

The live answer of the activation write (A4) for his account.

## Review correction 2026-10-23

The pre-review version (pre-review/MV-01_U-4_bybit-isolated-equity-threshold.md) labelled this fact VERIFIED although its own evidence showed that no official page states the threshold, and it called K10's portfolio-margin remark unsupported. The review (review-findings.json, group mv-kr, medium) was re-checked on the three pages above on 2026-10-23: REAL. Verdict changed to STILL UNVERIFIED with K10's observation VERIFIED as a sub-note; the portfolio-margin remark was corrected. Behaviour is unchanged (A4 and BLOCKED_MODE).
