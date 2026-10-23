# X-OK-TOKSTK: How many OKX SPOT pairs are tokenized stocks, and does the delta-hedge list cover them?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 440
- Verdict: CONTRADICTED
- Accessed: 2026-10-23

## Question

How many OKX SPOT pairs are tokenized stocks, and does the delta-hedge list cover them?

## Answer

LIVE 2026-10-23: the delta-hedge list has 95 tokens (124 SPOT pairs), but SPOT has 176 pairs with instCategory 3 (stocks; 149 bases; 149 USDT and 27 USDC quotes) plus 17 X-prefixed stock tokens with an EMPTY instCategory (for example XWMT-USDT, XPYPL-USDT, XMRNA-USDT); instCategory 4 has the 4 PAXG/XAUT pairs. The delta-hedge list is a subset.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/api/v5/public/instruments?instType=SPOT
  - Quote: "1210 SPOT rows: instCategory 1 = 1013, 3 = 176, 4 = 4, empty = 17 (counted)"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://www.okx.com/api/v5/public/delta-hedge-currencies
  - Quote: "{"ccy":"AAPL","hedgeCcy":["XAAPL"]} ... 95 rows (counted)"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

Classifying OKX tokenized stocks by the delta-hedge list misses 54+ stock tokens, and the 17 blank-category ones would fall into crypto SPOT (the same class of error as F3, Bybit XAUT).

## Correction (CONTRADICTED)

- Corrected fact: OKX SPOT tokenized stocks = instCategory 3 (176 pairs today) plus X* stock tokens whose instCategory is empty; gold tokens are instCategory 4. The delta-hedge list (95) is only a subset.
- Task text that must change: 5.4 row 440 (SPOT_TOKENIZED = instCategory 3, and 4 for commodity tokens; an empty instCategory fails closed to UNKNOWN, never crypto SPOT), the OKX SPOT parser in FV6/FV7 (add a mutation like M6-8 for a blank-category X* token).
