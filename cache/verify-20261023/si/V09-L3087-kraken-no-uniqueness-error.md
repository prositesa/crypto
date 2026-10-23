# V09: Kraken documents no stop uniqueness error (REPLACE_UNVERIFIED is an answer code)

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3087 (RS-KR)
- Unverified item: U8 / U-KR-30
- Access date: 2026-10-23

## Question
Does Kraken document a uniqueness error for a second stop order? (Line 3087 also names REPLACE_UNVERIFIED, which is the plan's own answer code, not a fact.)

## Answer
Confirmed: the Kraken Futures send-order sendStatus enum has no duplicate-stop or uniqueness status. Its reduce-only refusal is wouldNotReducePosition; it also has tooManyOrders and clientOrderIdAlreadyExist. Whether an overlapping reduce-only stop gets wouldNotReducePosition is not documented.

## Sources (official, accessed 2026-10-23)
- https://docs.kraken.com/api/docs/futures-api/trading/send-order : ""clientOrderIdAlreadyExist" ... "wouldNotReducePosition" ... "tooManyOrders""

## Verdict
VERIFIED

## What it changes in the plan
None. The cancel-first branch stays OFF for KRAKEN until KR24 D4 (U-KR-30); KR24 D4 should check whether an overlapping reduce-only stop is answered wouldNotReducePosition.
