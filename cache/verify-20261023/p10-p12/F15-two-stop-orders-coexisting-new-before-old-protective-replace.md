# F15 Two stop orders coexisting; new-before-old protective replacement (BX-PROBE-06)

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED |
| Plan line(s) | P10 PLAN:2049, 2426 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |
| Review | corrected 2026-10-23 (lane D review, finding LOW F15 quotation); original in pre-review/F15-two-stop-orders-coexisting-new-before-old-protective-replace.md |

## Question

Can a second protective stop be placed while the first is open, so that the replacement is new-before-old?

## Answer

Not stated by Binance. What the documents do say: since 2025-12-09 stops are algo orders; untriggered conditional orders cannot be modified, so every move is place-and-cancel; there is no margin check before a conditional order triggers; the per-symbol cap is the MAX_NUM_ALGO_ORDERS filter in exchangeInfo and the account cap is 200 conditional orders; a closePosition stop cannot carry quantity or reduceOnly. This favours coexistence of two quantity+reduceOnly stops but does not prove it.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/usds-margined-futures/common-definition
   - Quote (words: 23): "The MAX_NUM_ALGO_ORDERS filter defines the maximum number of all kinds of algo orders an account is allowed to have open on a symbol."
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/change-log
   - Quote (words: 8): "Modification of untriggered conditional orders is not supported."
   - Note: entry 2025-11-06
   - Quote (words: 9): "The condtional order limits is 200 across all symbols."
   - Note: entry 2025-12-29 (spelling as published); two separate entries, quoted separately
   - Accessed: 2026-10-23
3. https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
   - Quote (words: 12): "Cannot be used with quantity paremeter. Cannot be used with reduceOnly parameter."
   - Note: closePosition rules (spelling as published)
   - Accessed: 2026-10-23

## What it changes in the plan

None to the fallback. The P5 probe should test two quantity+reduceOnly STOP_MARKET algo orders on one position (not closePosition stops) and read the per-symbol MAX_NUM_ALGO_ORDERS limit from exchangeInfo.
