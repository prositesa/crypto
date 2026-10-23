# MV-11: Bybit batch size for linear (20 or 10)

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :1525, :2062 (U-18); see also the H-FV5 amendment :2128-:2129
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **STILL UNVERIFIED**

## Question

How many orders may one Bybit batch request carry for category linear: 20 or 10?

## Answer

The official pages still conflict on 2026-10-23. The batch-place page says 20 for linear and inverse, 10 for spot and 5 for option. The rate-limit page, under 'When category = linear spot or inverse', says the batch APIs allow 1-10 orders per request. The changelog of 2026-08-25 only reduced option batches to 5. So the H-FV5 amendment's statement that U-18 is answered (20 linear) overlooks the rate-limit page.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/v5/order/batch-place
   > "A maximum of 5 orders (option), 20 orders (inverse), 20 orders (linear), 10 orders (spot) can be placed per request."
2. https://bybit-exchange.github.io/docs/v5/rate-limit (section 'Instructions for batch endpoints', 'When category = linear spot or inverse')
   > "The batch APIs allows 1-10 orders/request."
3. https://bybit-exchange.github.io/docs/changelog/v5 (entry dated 2026-08-25)
   > "category=option reduces the batch size to 5"
   No linear/spot batch change seen.

## What it changes in the plan

Behaviour unchanged: keep 'batch size 10' (:1525) and the SAFE BOX rule 'MV17 must not use batch endpoints' (:2092). Text correction: H-FV5 (:2128-:2129) 'U-18 answered (batch 20 linear, 10 spot, 5 option)' should read 'the batch page says 20 linear and the rate-limit page says 1-10; the conflict persists; no batch is used'.

## Still open / settled by

Nothing needed (no batch endpoint is used); the document conflict is recorded.
