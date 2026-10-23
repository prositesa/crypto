# F12 Whether two protective stops can coexist on one position (BX-PROBE-06)

- Plan lines: `.cache/p5-design/PLAN.md:717` ("If two stops cannot coexist (UNVERIFIED BX-PROBE-06)"), `:1993`, switch TWO_STOPS_COEXIST `:1260`, N5 `:799`.
- Question: can two algo stops (two `closePosition=true` stops, or a closePosition stop plus a reduce-only stop) rest on the same position at the same time, so that a stop can be replaced by place-new-then-cancel-old?
- Answer: not documented. The pages give only these limits:
  - a conditional (algo) order limit of 200 across all symbols (change log 2025-12-29, when `MAX_NUM_ALGO_ORDERS` was removed);
  - -4045 "Reach max stop order limit";
  - for plain reduce-only orders, -2022 ("the new reduce-only order conflicts with existing open orders") and -4118 (a reduce-only order that, with an open order on the same side, would open an opposite position).

  No page says whether a second closePosition or reduce-only algo stop on the same position is accepted.
- Relevant, not conclusive: the USD-M algo migration notes (change log 2025-11-06, effective 2025-12-09) say what changed for conditional orders when they moved to the Algo Service:
  - "No margin check before the conditional order gets triggered."
  - "GTE_GTC orders no longer depend on open orders of the opposite side, but rather on positions only."

  And the ALGO_UPDATE event documents trigger-time failures: status REJECTED ("denied by the matching engine, such as in scenarios of margin check failures") and a failure-reason field `rm` (example "Reduce Only reject").

  Together these suggest that the placement-time checks behind -2022 and -4118 (texts written for plain orders) may no longer run when an algo stop is PLACED. A conflict between two stops may then show only at TRIGGER time, as an ALGO_UPDATE with X=REJECTED or a reason in `rm`, not as a REST reject. The notes are USD-M; the COIN-M algo behaviour is itself unverified (F01, F03).
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/change-log (2025-12-29 and 2025-11-06 entries)
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/error-code (-4045, -2022, -4118)
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Algo-Order-Update (REJECTED, `rm`)
- Quoted lines:
  - "The condtional order limits is 200 across all symbols." (change log 2025-12-29; the typo is in the source)
  - "No margin check before the conditional order gets triggered." (change log 2025-11-06)
- Access date: 2026-10-23 (about 10:12 UTC; the 2025-11-06 entry re-read from the same copy at about 10:36 UTC)
- Evidence copies: `raw/coin-futures-change-log.md` (2025-11-06 at lines 875-907, the two notes at 902-904); `raw/legacy/um-error-code.txt`; `raw/llms-full-excerpts/usds-futures-error-code.txt`; `raw/legacy/um-event-algo-order-update.txt` (lines 22, 65).
- Verdict: STILL UNVERIFIED
- Consequence for the plan:
  - No change to the default. TWO_STOPS_COEXIST defaults to false: cancel, place, verify, with the gap bounded by `protect.replace.max_gap_ms`.
  - A -2022 or -4118 on a protective re-place is still treated as "cannot coexist" for that venue, but it must NOT be the only signal. Such a reject may arrive only at trigger time, through ALGO_UPDATE (X=REJECTED, or a reason in `rm`), after the old stop is gone. So a place-new-then-cancel-old replacement can never be proven safe by a clean placement alone; it stays behind the switch until BX-PROBE-06 is run.
  - The SIM must model both: the REST reject at placement, and the trigger-time ALGO_UPDATE reject of a stop that was accepted.
  - The 200 per-account limit is shared by every algo order on the account, including his own manual TP/SL; the RateGovernor or the protection planner should count it.
