# MV-07: Bybit order-book update id increments by 1; orderLinkId uniqueness scope

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :1110, :2055 (U-11)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **STILL UNVERIFIED**

## Question

Does Bybit's order-book update id u increase by exactly 1 between deltas, and over what scope must orderLinkId be unique?

## Answer

Neither is stated. The order-book page documents: a snapshot then deltas; a new snapshot resets the book; u=1 is a snapshot after a service restart; and for level 1 of linear/inverse the snapshot is pushed again after 3 s without change with the same u as the previous message. It does not say u increases by exactly 1 or how to detect a gap. orderLinkId: at most 36 characters, 'always unique', with no scope or time window stated.

## Sources (accessed 2026-10-23)

1. https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook
   > "Occasionally, you'll receive "u"=1, which is a snapshot data due to the restart of the service. So please overwrite your local orderbook"
   Same page: level-1 snapshots are re-pushed after 3 s with the same u; no statement that u increments by 1.
2. https://bybit-exchange.github.io/docs/v5/order/create-order
   > "Futures, Perps & Spot: orderLinkId rules: optional param always unique"
   No scope (account, symbol) or time window.

## What it changes in the plan

None. MV6 keeps 'any inconsistency resyncs' and the program's ids never repeat. Test note for MV6: a re-pushed level-1 snapshot carries the same u and must be handled as a snapshot (reset), not as a non-increasing delta.

## Still open / settled by

MV6 runtime behaviour (resync on any inconsistency); not settled by a document.
