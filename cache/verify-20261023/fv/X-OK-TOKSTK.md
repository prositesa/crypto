# X-OK-TOKSTK: How many OKX SPOT pairs are tokenized stocks, and does the delta-hedge list cover them?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 440
- Verdict: CONTRADICTED
- Accessed: 2026-10-23

## Question

How many OKX SPOT pairs are tokenized stocks, and does the delta-hedge list cover them?

## Answer

LIVE 2026-10-23 (reproduced by the review): 1210 SPOT rows; instCategory 1 = 1013, 3 = 176 (149 bases; 149 USDT and 27 USDC quotes; all live), 4 = 4 (the PAXG and XAUT pairs), blank = 17. The 17 blank-category pairs are X-prefixed stock tokens (for example XWMT-USDT, XPYPL-USDT, XMRNA-USDT), all in state "preopen" with listTime 2026-10-26 or 2026-10-27 (UTC): not yet live, and the category may be filled at listing. The delta-hedge list (95 rows, 124 SPOT pairs) is neither complete nor pure: 92 of its 95 tokens are instCategory-3 bases, 57 instCategory-3 bases are missing from it, and 3 tokens are not stocks (ETH->BETH and SOL->OKSOL are instCategory 1 crypto; XAU->XAUT is instCategory 4 gold). None of the 17 blank-category tokens is on it.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/api/v5/public/instruments?instType=SPOT
  - Quote: "1210 SPOT rows: instCategory 1 = 1013, 3 = 176, 4 = 4, empty = 17 (counted); the 17 empty rows: state "preopen""
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://www.okx.com/api/v5/public/delta-hedge-currencies
  - Quote: "{"ccy":"AAPL","hedgeCcy":["XAAPL"]} ... {"ccy":"ETH","hedgeCcy":["BETH"]} ... {"ccy":"XAU","hedgeCcy":["XAUT"]} ... 95 rows (counted)"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://www.okx.com/docs-v5/en/
  - Quote: "1 : Crypto 3 : Stocks 4 : Commodities 5 : Forex 6 : Bonds "" : Not available"
  - Source date / kind: API docs, instruments response field instCategory; accessed 2026-10-23

## What it changes in the plan

Classifying OKX tokenized stocks by the delta-hedge list misses 57 stock bases and wrongly marks BETH and OKSOL (crypto) and XAUT (gold) as stocks; a blank-category token must not fall into crypto SPOT (the same class of error as F3, Bybit XAUT).

## Correction (CONTRADICTED)

- Corrected fact: OKX SPOT tokenized stocks = instCategory 3 (176 pairs, 149 bases today); commodity tokens (PAXG, XAUT) = instCategory 4; the 17 blank-category X* stock tokens are preopen listings (listTime 2026-10-26/27). The delta-hedge list (95 tokens) is neither complete (57 stock bases missing) nor pure (it includes BETH, OKSOL and XAUT).
- Task text that must change: 5.4 row 440 (SPOT_TOKENIZED = instCategory 3, and 4 for commodity tokens; a blank instCategory, like any value other than 1, 3 or 4 (5 Forex, 6 Bonds: none in SPOT today), fails closed to UNKNOWN, never crypto SPOT), the OKX SPOT parser in FV6/FV7 (mutations like M6-8: a blank-category X* token must classify UNKNOWN; a delta-hedge crypto token such as BETH must stay crypto SPOT).

## Review correction (2026-10-23)

- Was: "The delta-hedge list is a subset" and "misses 54+ stock tokens"; the preopen state of the 17 blank-category tokens was missed.
- Now: the list is neither complete nor pure (57 stock bases missing; BETH, OKSOL, XAUT are not stocks); the 17 are preopen. Verdict and plan change unchanged; the BETH mutation is added.
- Pre-review copy: pre-review/X-OK-TOKSTK.md.
