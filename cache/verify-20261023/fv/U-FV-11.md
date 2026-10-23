# U-FV-11: Does Bybit charge a settlement fee on USDT expiry (dated) futures: 0.05 % or none?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 814, 2232 (U-FV-11)
- Verdict: STILL UNVERIFIED (review correction 2026-10-23; was VERIFIED)
- Accessed: 2026-10-23

## Question

Does Bybit charge a settlement fee on USDT expiry (dated) futures: 0.05 % or none?

## Answer

Official sources conflict. LIVE deliveryFeeRate is "0" on all 40 USDT LinearFutures ("0.0005" on the 4 InverseFutures), and the fee page (updated 2026-08-05) says USDT Expiry Contracts pay no settlement fee. The newer FAQ for USDT Perpetual and Expiry Contracts (updated 2026-09-10) says Expiry Contracts pay a 0.05 % settlement fee at automatic settlement. Only the fee actually charged in the D-FUT delivery record settles it.

## Sources (official; quotes of at most 25 words)

- URL: https://api.bybit.com/v5/market/instruments-info?category=linear&limit=1000
  - Quote: "BTCUSDT-25DEC26 LinearFutures deliveryFeeRate "0" (all 40 USDT LinearFutures: "0")"
  - Source date / kind: LIVE keyless read 2026-10-23 (re-read by the review: same counts); accessed 2026-10-23
- URL: https://api.bybit.com/v5/market/instruments-info?category=inverse&limit=1000
  - Quote: "BTCUSDZ26 InverseFutures deliveryFeeRate "0.0005" (all 4 InverseFutures: "0.0005")"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://www.bybit.com/en/help-center/article/FAQ-USDT-Perpetual-and-Expiry-Contracts
  - Quote: "Expiry Contracts are subject to a 0.05% settlement fee when positions are automatically settled by the system on the settlement date."
  - Source date / kind: help center FAQ of the USDT product, last updated 2026-09-10; accessed 2026-10-23
- URL: https://www.bybit.com/en/help-center/article/Futures-Contracts-Fees-Explained
  - Quote: "For USDT Expiry Contracts, no settlement fee will be charged."
  - Source date / kind: help center, last updated 2026-08-05 (older than the FAQ); accessed 2026-10-23

## What it changes in the plan

814: the conservative branch stays: reserve max(deliveryFeeRate, 0.0005) for Bybit dated futures (a LIVE "0" on USDT dated futures is not trusted while the newer FAQ says 0.05 %), until the D-FUT delivery record shows the fee actually charged. 2232 (U-FV-11) stays open.

## Review correction (2026-10-23)

- Was: VERIFIED, "None ... The help FAQ's 0.05 % matches the inverse product." Wrong: that FAQ is the USDT product's FAQ, and it is newer than the fee page.
- Removed plan impact: "the 0.0005 fallback applies only when the field is absent" (it would reserve 0 for USDT dated futures and under-reserve if the FAQ is right).
- Pre-review copy: pre-review/U-FV-11.md.
