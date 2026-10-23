# MV-06: Which Bybit permission group a unified account needs for linear trading

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :965, :2047 (U-3); see also the H-FV5 amendment :2128
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED**

## Question

Does a Bybit unified-account key need ContractTrade {Order, Position} or Derivatives {DerivativesTrade} to trade USDT linear perpetuals?

## Answer

ContractTrade with Order and Position is the documented, requestable contract permission. The Derivatives request parameter was deprecated on 2023-09-18 (Create Sub UID API Key, Modify Master API Key, Modify Sub API Key) because the system identifies it automatically; GET /v5/user/query-api still returns Derivatives ['DerivativesTrade'], described as 'Permission of Unified account'. Minor doc inconsistency: the Modify Master API Key page still lists a Derivatives request field.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/changelog/v5 (entry dated 2023-09-18)
   > "Request parameter Derivatives has been deprecated due to auto identification by system"
   Listed for Create Sub UID API Key, Modify Master API Key and Modify Sub API Key.
2. https://bybit-exchange.github.io/docs/v5/user/apikey-info
   > "Permission of contract trade Order, Position"
   Response field permissions.ContractTrade; Derivatives is returned as DerivativesTrade.
3. https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey (response parameters)
   > "Permission of Unified account"
   Description of the Derivatives response field.

## What it changes in the plan

judge_bybit (:965): the alternative 'or Derivatives contains DerivativesTrade' is replaced by: ContractTrade must contain {Order, Position} (REQUIRED); Derivatives in the read-back is set by Bybit and is neither required nor a FAIL. The A2 read stays the live confirmation.

## Still open / settled by

A2 read of his real key (confirmation only).
