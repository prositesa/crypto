# KR-01: Kraken triggers in /openorders and /api/history/v3/triggers

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` lines :494 (conditional_store), :2920 (U-KR-9)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED (document level); 'a reduce-only stp rests while flat' is NOT WEB-VERIFIABLE (needs DR-9-V D1/D3)**

## Question

Do Kraken Futures stop and take-profit triggers appear in GET /derivatives/api/v3/openorders and in GET /api/history/v3/triggers?

## Answer

Yes in the official schemas. GET /derivatives/api/v3/openorders: orderType enum ['lmt', 'stop', 'take_profit'] (its description lists 'stp - stop order'); each item carries stopPrice, triggerSignal, reduceOnly and cliOrdId; status untouched or partiallyFilled. GET https://futures.kraken.com/api/history/v3/triggers lists trigger events for the authenticated account, with filters for placed and for closed/cancelled/rejected triggers. Note the wording mismatch in the schema: the enum value is 'stop' while the description says 'stp'. cancelallorders: 'if no arguments are specified all open orders will be cancelled' (never wired, so irrelevant).

## Sources (accessed 2026-10-23)

1. https://docs.kraken.com/api-reference/order-management/get-open-orders (response schema openOrders[].orderType)
   > "The order type: lmt - limit order, stp - stop order, take_profit - take profit order"
   enum values: lmt, stop, take_profit.
2. https://docs.kraken.com/api-reference/account-history/get-trigger-events (GET https://futures.kraken.com/api/history/v3/triggers)
   > "Lists trigger events for authenticated account."
3. https://docs.kraken.com/api-reference/order-management/cancel-all-orders
   > "If no arguments are specified all open orders will be cancelled."

## What it changes in the plan

The listing part of U-KR-9 is settled by the docs. KR parsers and FakeKraken should accept the REST orderType value 'stop' (enum) for an stp order, and keep the doc's 'stp' spelling as an accepted alias until D1 records the live value. The rests-while-flat part stays with D1/D3.

## Still open / settled by

DR-9-V D1 and D3 (a reduce-only stp resting while flat; live orderType spelling).
