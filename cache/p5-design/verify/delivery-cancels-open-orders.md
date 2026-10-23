# P5-P1 verify: whether delivery cancels open orders

- Fact: whether delivery (quarterly contract settlement) cancels open orders on the delivered symbol
  (P5 plan lines 887, 1978, 1998; D15).
- Verdict: STILL UNVERIFIED on official documentation.
- Checked: 2026-10-23 by Kimi Code (P5-P1)

## Sources (all fetched/searched 2026-10-23)

- Official changelog https://developers.binance.com/docs/derivatives/change-log (full text searched for
  delivery/DELIVERING behaviour): delivery/delist notices exist (contract status transitions), but NO
  statement about the fate of open orders on a delivered symbol.
- Official USDⓈ-M "New Order" / error pages and COIN-M trade pages: no statement.
- Web search (official FAQ/announcements): only unrelated delisting notices ("open spot orders will be
  cancelled" for SPOT delistings — different product, not futures delivery).

## Wording

none found on official pages.

## Notes for the P5 plan

- The plan's D15 design already does the right thing under uncertainty: on a delivered symbol, open
  orders are "read and adopted or found absent" — i.e. it discovers the truth by querying instead of
  assuming either behaviour. Keep it.
- Do not add an assumption either way; if a quarterly delivery is ever observed on the watched symbols,
  record what happened to open orders as LIVE evidence here.
