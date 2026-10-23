# MV-08: OKX closeFraction=1 rules (and attachAlgoOrds after a partial IOC fill)

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :1472 (switch CLOSEFRACTION_RULE), :1556, :2052 (U-8)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED (closeFraction rules); the attachAlgoOrds partial-fill part is NOT WEB-VERIFIABLE (needs DR-9-V D1-D3)**

## Question

What are OKX's rules for closeFraction on algo orders, and are attached TP/SL created after a partial IOC fill?

## Answer

closeFraction (Place algo order) is documented: the only accepted value is 1 (full close); for the same position only ONE fully-closing TPSL pending order is supported; FUTURES/SWAP only; in net mode reduceOnly must be true; only for ordType conditional or oco; only when the TP/SL executes as market; not supported in Portfolio Margin mode; either sz or closeFraction is required. Attached TP/SL: created only when the parent order is filled and discarded if the parent is cancelled before any fill; the docs do not say what happens after a PARTIAL IOC fill.

## Sources (accessed 2026-10-23)

1. https://www.okx.com/docs-v5/en/#order-book-trading-algo-trading-post-place-algo-order (request parameter closeFraction)
   > "For the same position, only one TPSL pending order for fully closing the position is supported."
   Same cell: only accepted value is 1; FUTURES/SWAP; net needs reduceOnly; conditional/oco; market execution; not in Portfolio Margin.
2. https://www.okx.com/docs-v5/en/#order-book-trading-trade-post-place-order (remarks 'For placing order with TP/SL')
   > "TP/SL algo order will be generated only when this order is filled"
   Partial-fill behaviour of an IOC parent is not described.

## What it changes in the plan

CLOSEFRACTION_RULE can be set from the doc. But the rule limits a position to ONE fully-closing TPSL order, so a stop moved by gate.replace_stop (place new, verify, cancel old; MV29 D4 'with and without TWO_STOPS_COEXIST') cannot use closeFraction=1 for both stops: line :1556 should keep sz (QUANTITY cover) for every OKX stop that can be replaced, or a closeFraction stop must be replaced cancel-first. attached_stop stays UNPROVEN until the drill.

## Still open / settled by

DR-9-V D1-D3 for attachAlgoOrds after a partial IOC fill.
