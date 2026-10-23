# X-OPT-SETTLEFEE: Option settlement/exercise fees on Binance, OKX and Kraken (plan: 'others UNVERIFIED, reserve 0.0003')?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 902-903
- Verdict: CONTRADICTED
- Accessed: 2026-10-23

## Question

Option settlement/exercise fees on Binance, OKX and Kraken (plan: 'others UNVERIFIED, reserve 0.0003')?

## Answer

Binance exercise 0.015 % (cap 10 % of option value) and OKX exercise min(0.02 %, taker rate, 7 % of settlement value; none for daily options) both fit inside 0.0003. Kraken charges its derivatives taker fee at settlement (0.05 % at Tier 1, capped at 12.5 %, basis unsettled), which is above 0.0003. Bybit LIVE deliveryFeeRate matches the plan (0.00015 BTC/ETH, 0.0002 SOL/XAUT).

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/help/trading-fee-rules-faq
  - Quote: "Exercise fee = Min(0.02% × Contract Multiplier × Contract size × Number of contracts,"
  - Source date / kind: help center, updated 2026-09-09; accessed 2026-10-23
- URL: https://www.binance.com/en/support/faq/binance-options-trading-fees-5326e5de61c34fed98abe28d2f175a23
  - Quote: "Exercise fee rate: 0.015%"
  - Source date / kind: support FAQ, updated 2026-03-06; accessed 2026-10-23
- URL: https://www.kraken.com/pro/options
  - Quote: "Taker fees apply at settlement and are capped at 12.5% of the option's mark price."
  - Source date / kind: official product page; accessed 2026-10-23
- URL: https://www.kraken.com/pro/options
  - Quote: "Taker fees are charged at settlement, not at trade entry."
  - Source date / kind: official product page, FAQ 'How are fees calculated?' (read by the review); accessed 2026-10-23
- URL: https://api.bybit.com/v5/market/instruments-info?category=option&baseCoin=BTC
  - Quote: "deliveryFeeRate "0.00015" (BTC, 764 rows); SOL and XAUT "0.0002""
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

The 0.0003 default under-reserves Kraken option settlement.

## Correction (CONTRADICTED)

- Corrected fact: Kraken options: the settlement fee is the derivatives taker rate (0.0005 at Tier 1) x notional, with no cap applied until U-FV-23a is settled; Binance 0.00015 and OKX 0.0002 are VERIFIED and below 0.0003.
- Task text that must change: 7.5(l) settle_fee_reserve text (903: 'others UNVERIFIED, reserve 0.0003' -> Binance 0.00015, OKX 0.0002 (none for daily), Kraken 0.0005 uncapped), FV10 kernel constants and FV16 (Kraken option fee model).

## Review note (2026-10-23)

- Verdict CONTRADICTED confirmed (Binance 0.015 %, OKX Min(0.02 %, ...) and none for daily options, Kraken taker at settlement on notional; Bybit LIVE deliveryFeeRate 0.00015 BTC/ETH and 0.0002 SOL/XAUT, all USDT-settled). No change.
- Note for FV16: Kraken charges its option taker fee at settlement and not at entry, so a per-leg fee_open for Kraken over-counts. That is conservative; it stays unless the owner wants it exact.
- Pre-review copy: pre-review/X-OPT-SETTLEFEE.md.
