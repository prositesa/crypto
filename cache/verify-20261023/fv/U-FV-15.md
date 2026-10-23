# U-FV-15: Does OKX account/config 'perm' report the new Transfer/Loan/Earn permissions?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2236 (U-FV-15)
- Verdict: NOT WEB-VERIFIABLE (needs the account/config read of a key created with known ticks)
- Accessed: 2026-10-23

## Question

Does OKX account/config 'perm' report the new Transfer/Loan/Earn permissions?

## Answer

The API docs still list only read_only, trade, withdraw. The API FAQ says Transfer, Loan and Earn exist and were switched ON automatically for every key that already had Trade.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/docs-v5/en/
  - Quote: "The permission of the current requesting API key or Access token ... read_only ... trade ... withdraw"
  - Source date / kind: API docs, Get account configuration; accessed 2026-10-23
- URL: https://www.okx.com/help/api-faq
  - Quote: "all three permissions will be automatically activated upon this update"
  - Source date / kind: help center, updated 2026-09-28; accessed 2026-10-23

## What it changes in the plan

Confirms H-FV4 (a NEW Read+Trade key with Transfer, Loan, Earn unticked): an old Trade key carries all three. Since perm may not show them, sbox cannot prove them OFF from perm alone; his confirmation plus the new-key rule stay.
