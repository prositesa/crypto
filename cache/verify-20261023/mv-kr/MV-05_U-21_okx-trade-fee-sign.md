# MV-05: OKX trade-fee sign convention

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :435, :2065 (U-21)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED**

## Question

In GET /api/v5/account/trade-fee, is a fee rate a positive cost or a negative cost?

## Answer

Documented: maker and taker rates are positive for a rebate and negative for a commission (exception: delivery and exercise rates are positive commission rates). Fill and order fee fields use the same sign (negative = fee charged, positive = rebate). Also documented: the changelog of 2025-11-25 added feeGroup and marked maker, makerU, makerUSDC, taker, takerU and takerUSDC for deprecation; the current page labels makerU/takerU '(deprecated)'. The SWAP rate is read from feeGroup[].maker / feeGroup[].taker with groupId (instType and groupId together identify the fee group; the instruments endpoint maps an instrument to its groupId).

## Sources (accessed 2026-10-23)

1. https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-fee-rates (Remarks of 'Get fee rates')
   > "The fee rate like maker and taker: positive number, which means the rate of rebate; negative number, which means the rate of commission."
   makerU/takerU are labelled '(deprecated)' on the same page; feeGroup carries maker, taker and groupId.
2. https://www.okx.com/docs-v5/log_en/ (changelog entry dated 2025-11-25)
   > "Add new response parameter feeGroup. Fields that will be deprecated: maker, makerU, makerUSDC, taker, takerU, takerUSDC."

## What it changes in the plan

Line :435's sign question is settled: a negative rate is a cost of |rate|, a positive rate is a rebate (whether a rebate may lower C_v is the plan's choice; its other terms never count a credit). The OKX trade-fee read of the cost model (:435) should use feeGroup by groupId, not the deprecated makerU/takerU. The D6 first-fill comparison stays as a cross-check, not as the settler.

## Still open / settled by

Nothing for the sign; D6 remains a cross-check.
