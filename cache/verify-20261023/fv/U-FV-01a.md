# U-FV-01a: How does Binance compute the European options settlement price (averaging window)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2222 (U-FV-1), 814
- Verdict: STILL UNVERIFIED
- Accessed: 2026-10-23

## Question

How does Binance compute the European options settlement price (averaging window)?

## Answer

Not readable on an official page today. The contract-spec page renders client-side and returned no body to a fetch or to curl; the support 'Contract Specifications' FAQ (updated 2026-01-02) only links to it. A search-index snippet of the spec mentions a 0.5-hour mean of the spot price index before the 08:00 UTC expiry, but it was not read on the page itself, so it is not counted. LIVE exerciseHistory shows one settlement value per expiry (see U-FV-28a).

## Sources (official; quotes of at most 25 words)

- URL: https://www.binance.com/en/support/faq/binance-options-contract-specifications-cdee5d43b70d4d2386980d41786a8533
  - Quote: "Click here for the Binance Options Contract Specifications."
  - Source date / kind: support FAQ, updated 2026-01-02 05:00; accessed 2026-10-23
- URL: https://www.binance.com/en/about-legal/contractspecs-options
  - Quote: "(page body not rendered for a fetch: only navigation and ADGM regulatory text)"
  - Source date / kind: official spec page; accessed 2026-10-23

## What it changes in the plan

None. The browser read before FV18 stays the settling step; the plan's 'Binance delivery price' wording (814) stays.
