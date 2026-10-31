"""The ceiling guard (GR-1) as pure, Decimal-exact functions.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1, the authoritative text: Data, Clock,
    Notation, Effect, L_g, the snapshot rule, the checks G1 to G18, Permission states, GV-0, the
    backstops and the fail-closed table), section 6.D (the Kraken rows), SI AMENDMENT FV
    2026-10-23 (the per-product Effect seam) and task SI1 ("Guard kernel, pure").
Filled in: task SI1 of the SAFE BOX plan (the pure kernel); SI5 calls it at the gate; task SI6
adds the runtime around it (the guard's own view, permissions, backstops and canary).

Modules:
* ``money``: exact rationals, one directed rounding (losses up, equity and headroom down) at
  Decimal precision 34; conv for USD pools.
* ``accounting``: W, F_next, A_v (the closed form), K_p, E_v (KRAKEN min(collateralValue,
  marginEquity)), D_v, H_v, T, F_used, the G9g gap terms, the G7 leverage bound and the B3 trim.
* ``cover``: VALID_STOP, COVER, S*_pos and X_pos; G14 (5)'s unprotected position.
* ``nav``: the guard's own E_v-basis NAV ledger (HWM_g, U_g).
* ``steps``: the G17 ladders with the pace and the RESET FLOOR; data/ladders.json.
* ``latches``: the G11 latches (fire on fresh, non-estimated terms; clear on the corrected clock).
* ``staleness``: the corrected clock (PLAT-20), G3's freshness and the GV-0 terms.
* ``rules``: classify_effect, check (with the snapshot rule) and G18's lanes;
  data/ceilings.default.json.

SI6 (time is an input; the I/O shell sends the reads they say are due and hands back bodies):
* ``market``: the guard's own public frames (marks, funding, book, 24 h volume), field maps as
  data, decoded in their own thread; the 10 s mark ring.
* ``funding``: phi_s and F_next from the guard's own funding view; when B3 judges.
* ``leverage``: L_g with FOREIGN detection (QR-09).
* ``backstops``: B1-B4, the per-position protection lock, the s_star table (sbox.db, the one
  I/O here) and the attribution rule.
* ``canary``: the canary state, the drill slot, PASS evidence and release_suspect.
* ``view``: the read field maps and parsers, the cadence and G18's GUARD lane, flows, the venue
  state (UNRESTORED, GV-0), the request map and GuardRuntime (the gate's Guard, OrderView and
  MoveGuard).
* ``facts``: GuardFacts every 1 s with facts_seq, the 120 s snapshot store and the 24 h hashes.

Must NOT (the SI1 kernel modules): import anything outside the standard library (and this
package); read a clock; do I/O. No SI6 module reads core.db or any core number.
"""
