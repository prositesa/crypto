# F15 Whether -5028 guarantees that no order was created

- Plan lines: `.cache/p5-design/PLAN.md:153` ("-5028 is INDETERMINATE for writes ... cannot prove that it means no order"), `:1996`, O9 `:684`, `:771`.
- Question: when a write returns -5028, is it certain that no order exists?
- Answer: not stated. The error lists (USD-M and COIN-M) give only the name ME_RECVWINDOW_REJECT and the one-line text below. General Info explains the gateway recvWindow rule (`timestamp < serverTime + 1000` and `serverTime - timestamp <= recvWindow`) but never says what a matching-engine ("ME") recvWindow rejection guarantees.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/error-code
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/error-code
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info
- Quoted line: "Timestamp for this request is outside of the ME recvWindow." (-5028 ME_RECVWINDOW_REJECT)
- Access date: 2026-10-23 (about 10:10 UTC)
- Evidence copies: `raw/llms-full-excerpts/usds-futures-error-code.txt`; `raw/legacy/um-error-code.txt`; `raw/llms-full-excerpts/usds-futures-general-info.txt`.
- Verdict: STILL UNVERIFIED
- Consequence for the plan: no change. A -5028 on a write stays INDETERMINATE with a clock resync (order UNKNOWN, symbol frozen, reservation kept, resolved by query).
