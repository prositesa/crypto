# U-FV-34: What is the basis of the OKX isolated-margin liquidation fee, and where is the tier mmr?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2255 (U-FV-34)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What is the basis of the OKX isolated-margin liquidation fee, and where is the tier mmr?

## Answer

Liability plus interest: fee = (liability + interest) x (1 + maintenance margin ratio) x taker fee rate x mark price. The tier mmr is public: BTC-USDT isolated MARGIN tier 1 mmr 0.02, imr 0.1, max leverage 10 (LIVE).

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/help/vii-introduction-to-the-isolated-mode-of-single-multi-currency-portfolio-margin
  - Quote: "Liquidation fee = (liability + interest) * (1 + maintenance margin ratio) * taker fee rate * mark price"
  - Source date / kind: help center, updated 2026-09-30; accessed 2026-10-23
- URL: https://www.okx.com/api/v5/public/position-tiers?instType=MARGIN&tdMode=isolated&instId=BTC-USDT
  - Quote: ""tier":"1" ... "mmr":"0.02","imr":"0.1","maxLever":"10""
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

7.2: ML*_OKX can use the liability-based reading (lambda on liability + interest) instead of the larger reading; FV15 may read the tier keyless. The forced-liquidation FAQ (2026-10-05) also names a separate 'liquidation clearance fee' (= maintenance margin at trigger) for derivatives; keep FV15's oracle check against OKX's own ratio.
