# KR-03: Can two reduce-only stps coexist on one Kraken position?

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/kr-design/PLAN.md` lines :514 and :2544 (REPLACE_UNVERIFIED in RS-KR), :2941 (U-KR-30)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **NOT WEB-VERIFIABLE (needs the KR24 D4 drill)**

## Question

Does Kraken accept a second reduce-only stp on a position that already has one, and which status does it return if not? (REPLACE_UNVERIFIED on these lines is a status name, not an unverified fact.)

## Answer

The docs do not say. The send-order sendStatus.status enum (33 values on 2026-10-23) has no stop-uniqueness status. The documented reduce-only refusal is wouldNotReducePosition; tooManyOrders and maxPositionViolation also exist; editAlreadyHeld is already in the enum (cf. H-FV3). So 'Kraken documents no uniqueness error' is confirmed, and coexistence can only be learnt from the drill.

## Sources (accessed 2026-10-23)

1. https://docs.kraken.com/api-reference/order-management/send-order (sendStatus.status enum)
   > "wouldNotReducePosition - the reduce only order would not reduce position."
   No status about a second stop on the same position.

## What it changes in the plan

None to the rule (the cancel-first branch stays OFF until D4). Suggestion: FakeKraken TWO_STOPS_REFUSED answers with the documented reduce-only refusal wouldNotReducePosition rather than an invented status.

## Still open / settled by

KR24 D4.
