# U-FV-16: Does OKX margin auto-borrow in Futures mode need the Loan permission?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 790, 2237 (U-FV-16)
- Verdict: NOT WEB-VERIFIABLE (needs the D-MRG order on OKX)
- Accessed: 2026-10-23

## Question

Does OKX margin auto-borrow in Futures mode need the Loan permission?

## Answer

Not documented. Docs: isolated MARGIN auto transfers 'automatically borrow and return coins'; FAQ: Loan 'allows the key to borrow, repay, and manage loans'.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/docs-v5/en/
  - Quote: "Automatically borrow and return coins when opening and closing positions."
  - Source date / kind: API docs, isolated margin trading settings; accessed 2026-10-23
- URL: https://www.okx.com/help/api-faq
  - Quote: "Allows the key to borrow, repay, and manage loans."
  - Source date / kind: help center, updated 2026-09-28; accessed 2026-10-23

## What it changes in the plan

None; D-MRG settles (Loan stays OFF; if refused, OKX margin stays NOT_READY).
