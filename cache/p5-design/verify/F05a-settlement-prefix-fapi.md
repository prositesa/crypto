# F05a The "settlement_autoclose-" client order id on USD-M (fapi)

- Plan lines: `.cache/p5-design/PLAN.md:790` ("DOC only on a legacy Portfolio-Margin page, so UNVERIFIED for fapi/dapi"), `:1998`, D15 `:887`.
- Question: is the `settlement_autoclose-` prefix for exchange-generated settlement orders (delivery or delisting) documented for USD-M?
- Answer: yes, on two official USD-M pages. It is not only on a legacy Portfolio-Margin page.
  - The USD-M Event: Order Update page (legacy docs) has it in the payload comments of `c`, next to `autoclose-` (liquidation) and `adl_autoclose` (ADL).
  - The current USD-M STP FAQ has the same comment in its ORDER_TRADE_UPDATE example.
  - The current USD-M User Data Streams page (prose only; its payload is a schema embed that does not render) names only `autoclose-` and `adl_autoclose`.
  - The documentation is a comment inside an example payload, not a field definition.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Order-Update
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/faq/stp-faq
- Quoted line: `"settlement_autoclose-": settlement order for delisting or delivery` (USD-M Event: Order Update, comment on `c`)
- Access date: 2026-10-23 (about 10:10 UTC)
- Evidence copies: `raw/legacy/um-event-order-update.txt`; `raw/legacy/um-stp-faq.txt`; `raw/llms-full-excerpts/usds-futures-stp-faq.txt`.
- Verdict: VERIFIED (for fapi)
- Consequence for the plan: on FAPI, `settlement_autoclose-` is documented as DELIVERY_SETTLEMENT (delivery or delist). Correct the wording at `:790` to "DOC (USD-M Order Update example and STP FAQ)". Keep the fallback (contract status DELIVERING/DELIVERED plus flat), because the doc is only an example comment. The prefix is different on DAPI: see F05b.
