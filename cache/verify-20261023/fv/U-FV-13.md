# U-FV-13: Which Bybit margin modes allow spread orders?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 420, 2234 (U-FV-13)
- Verdict: CONTRADICTED
- Accessed: 2026-10-23

## Question

Which Bybit margin modes allow spread orders?

## Answer

Cross Margin and Portfolio Margin only; Isolated Margin is not supported. The plan puts EXCHANGE_SPREAD on MAIN, which the program sets to isolated (IM).

## Sources (official; quotes of at most 25 words)

- URL: https://www.bybit.com/en/help-center/article/FAQ-Spread-Trading
  - Quote: "Cross Margin and Portfolio Margin modes are available for Spread Trading. Isolated Margin mode is not supported at the moment."
  - Source date / kind: help center, last updated 2026-09-14; accessed 2026-10-23

## What it changes in the plan

Spreads cannot run on MAIN (IM). The SUB is cross but options-only (C-FV3).

## Correction (CONTRADICTED)

- Corrected fact: Bybit spread orders need an account in Cross or Portfolio margin; MAIN in isolated margin cannot place them.
- Task text that must change: 5.3 row 420 (slot MAIN -> none; status UNAVAILABLE_TO_ACCOUNT while MAIN is isolated), FV19 (the MAIN spread test becomes a refusal check), section 16 U-FV-13 (closed).
