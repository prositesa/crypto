# U-FV-22a: Do Kraken options trade on an order book or by RFQ only?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2243 (U-FV-22)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Do Kraken options trade on an order book or by RFQ only?

## Answer

RFQ only (phase 1); a central limit order book is on the build list. The launch blog (2026-07-16) also says spot, futures and options sit in one unified wallet.

## Sources (official; quotes of at most 25 words)

- URL: https://www.kraken.com/pro/options
  - Quote: "Phase 1 of Kraken Options is RFQ-only; a central limit order book is on the build list."
  - Source date / kind: official product page; accessed 2026-10-23
- URL: https://blog.kraken.com/product/options/new-contracts-btc-eth
  - Quote: "Spot, futures and options sit in a single unified wallet"
  - Source date / kind: official blog, 2026-07-16; accessed 2026-10-23

## What it changes in the plan

RFQ-only stands. The unified-wallet sentence is evidence for FV-KR-U2: options probably need the Unified Wallet, so the safe-box text should allow it on the SUB only (still never on MAIN, H-FV9).
