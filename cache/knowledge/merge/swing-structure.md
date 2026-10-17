# Swing-structure family: canonical rules (merge of batches 1-8)

Written 2026-10-15. Full definitions, arms, page citations, comparators and costs are in `swing-structure.json`.

- **Canonical rules:** 54 (ADOPT 9, ALREADY PLANNED 3, KNOWLEDGE ONLY 3, REJECT 2, STRATEGY-LAB CANDIDATE 37).
- **Source cards mapped:** 174 unique cards (by batch: B1 5, B2 3, B3 17, B4 41, B5 14, B6 6, B7 6, B8 82); 14 cards feed more than one rule.
- **Named arms:** 192, each a counted trial in its ledger.
- **Moved to other families:** 70 cards.
- **Conflicts:** 15 listed, 7 still open (C1, C2, C3, C4, C5, B1, C13).
- **Item rows cited** (no card of their own): 26. Cards also cited by another family's rule: 40.
- **Costs every strategy must clear:** about 12 bps round trip on BTC and about 35 bps on the median pair, plus funding signed by side.
- **Comparators for every pattern trade:** T162 Donchian (SS-17), TSMOM, a price/MA ratio rule and matched random entries, with identical stops, targets and time exits.

| Id | Rule | Verdict | Sources | Ledger / tier | Evidence |
|---|---|---|---|---|---|
| SS-01 | Causal swing-pivot engine (zigzag, fractal, percent-reversal, close-wave) | ADOPT | B4-R01, WYK-F01, W5-P01, B8-R01, B8-P03-74, W5P3-75 | TB8-a detector library (Phase 10 feature; merges B4-R01, WYK-F01, W5-P01, B8-R01) / Phase 10 primitive | strong |
| SS-02 | Swing-structure trend label and degree alignment | ADOPT | B4-R05, WYK-F01, W6-F04, MUR1-53 | TB8-a feature; any gate use in T016 / VSA-G01 ablations / Phase 10 feature; gate use Phase 15 | moderate |
| SS-03 | Close-confirmed breakout convention and break states (test, break, failed, premature, busted) | ADOPT | B4-R02, B8-R03, NIS-C05, NIS-X03, W5P1-14, W5P2-36, M2-55, B8P04-017, B8-P03-83, W7P2-05 | TB8-a primitive; the filter grid counts as trials in every consumer's ledger / Phase 10 trigger convention | strong |
| SS-04 | Structure-object discipline and detector output contract | ADOPT | W5P1-09, M4-064, M2-36, B8-R02, MUR3-048, M2-37, M2-38 | TB8-a (method, no trades) / Phase 10 and 12 tests | strong |
| SS-05 | Pattern context features (prior trend, size, volume shape, yearly position, NearOpp, Apex%, regime, structure context) | ADOPT | B8-R05, B8-R54, B8-R08, B8-P01-014, B8-P12-13, B8-P11-75, B8-P07-062 | TB8-a features; filter trials in T165 / Phase 10 context | moderate |
| SS-06 | Pattern overlap, conflict resolver and attribution order | ADOPT | B8-R57, NIS-T12 | TB8-a (plan validation) / Phase 9-10 plan validation | moderate |
| SS-07 | Structure-trade exit and risk template (structural stop, exit-only targets, feasibility gate, time exit) | ADOPT | B8-R06, NIS-M05, M2-75, B8P02-29, B8-P03-88, B8P10-62, B8P08-53, W6P2-48 | TB8-a template; exit arms counted in each consumer's ledger / Phase 4/5/11 and plan validation | moderate |
| SS-08 | Structure-family Lab harness addendum (RAW/VOL, day counts, Stage 1 replication, acceptance checklist, testing order) | ADOPT | B8-R00, B4-R00, B8-R56, B8-R55, B8-R04, B8-P12-15, B8-P01-007, B8P02-22, B8-P01-058, B8-LIT-01, B8-P12-01, M2-77, B8-P11-16 | applies to T162, T165 and every SS ledger / Phase 12/15 | strong |
| SS-09 | Point-in-time level registry (support/resistance memory) and convergence count | STRATEGY-LAB CANDIDATE | B4-R09, W5-R17, WYK-F07, NIS-C08, W6-F07, B8-R54, B8-P09-68 | T083/T029 level ledger (ALREADY PLANNED TRIAGE ids); MI-F16 feature / Phase 10 feature after the Phase 15 screen; Tier 3 | moderate |
| SS-10 | Round-number grid and distance-to-round-number feature | ALREADY PLANNED | B4-R10, NIS-X10, B8P08-32, W5P3-11, VSA-L02 | T031 (execution grid); MI-F16 feature; bounce test in the T083/T029 ledger / Phase 5 hygiene; Phase 10 feature | moderate |
| SS-11 | Trap flags: false breakout and stop run (detect and avoid only) | ALREADY PLANNED | B4-R08, NIS-X02, NIS-D08, M2-54 | T029 features (MI sweep_rev, failed_brk) and T031 policy / Phase 10 feature | moderate |
| SS-12 | Role-reversal retest and throwback re-entry (price-only) | STRATEGY-LAB CANDIDATE | B4-R09, B8-R08, NIS-X01, WYK-F07 | MI reclaim_rej setup ledger; pattern-specific retests in T165 / Tier B (B8-R08) / Tier 3 (B4-R09) | weak |
| SS-13 | Causal trend lines (construction, validity, bounce, break-exit, fan, acceleration) | STRATEGY-LAB CANDIDATE | B4-R11, NIS-X04, W5-R16, WYK-F07, B8-R54, W6A-045, W6-F06, M2-26 | T165 (= TB4-a) Tier 3 / Tier C screen; then an MI-F16 convergence family / Tier 3 | weak |
| SS-14 | Trend channels (parallel line, position zones, overbought line, shortfall, channel break) | STRATEGY-LAB CANDIDATE | B4-R12, W5-R16, WYK-F07, W6-F05, VSA-G03, W5P1-16, W5P1-20, W6A-041 | T165 (= TB4-a) Tier 3 screen; VSA entry-filter use in T164 (VSA) / Tier 3 | weak |
| SS-15 | Retracement-zone pullback (generic 1/3-2/3 zone; Fibonacci not special) | STRATEGY-LAB CANDIDATE | B4-R13, NIS-X05 | T165 (= TB4-a) Tier 3 / Tier 3 | weak |
| SS-16 | Geometric lore: Elliott counts, Fibonacci ratio and time targets, Gann, speed and fan lines, 45-degree lines | REJECT | B4-R40, B4P5-10, B4P5-16, B4-R14, M2-17, WMD1-PF-03, M2-27, M2-28, B4P5-17, M4-070 | none (M4-070 last in T165) / n/a | strong |
| SS-17 (dup.) | Donchian channel breakout (T162) - the plain breakout comparator | STRATEGY-LAB CANDIDATE | BUC-01, BUC-02, BUC-03, BUC-04, BUC-10, B4-R29, B4-R30, MUR3-066, MUR3-067, MUR3-068, MUR3-069, B4P5-30, B4P5-72 | T162 (proposed BATCH-1, Tier 1) / Tier 1, Phase 15 | weak |
| SS-18 (dup.) | Percent-reversal (Zweig/Davis) trend model | STRATEGY-LAB CANDIDATE | B4-R50, M6-83 | T162 / Tier 2 (Murphy order step 3) | weak |
| SS-19 | Point-and-figure signals with percentage boxes | STRATEGY-LAB CANDIDATE | B4-R38, M4-054 | T162 family / Tier 3 | weak |
| SS-20 | Point-and-figure and renko congestion-count targets | STRATEGY-LAB CANDIDATE | VSA-X03, WYK-X03, W5-R20, W5P3-57 | T165 target module, shared with the Wyckoff ledger (BATCH-7 T163) / lowest priority (Tier 3) | weak |
| SS-21 | Two-degree swing pullback entry | STRATEGY-LAB CANDIDATE | B4-R06 | entry overlay inside T162 and TB4-b (trend/momentum) / Tier 2 | weak |
| SS-22 | Point-in-time trading range / rectangle / box object | ADOPT | W5-P03, W5P1-07, W5P1-13 | TB8-a feature (range object shared with the Wyckoff family) / Phase 10 feature | moderate |
| SS-23 | Rectangle / box breakout with a height target | STRATEGY-LAB CANDIDATE | B4-R18, B8-R32, NIS-M01 | T162 (B4) and T165 (BATCH-3/8): trials counted in both until merged / Tier A | moderate |
| SS-24 | Range-edge fade (in-range scalp) | STRATEGY-LAB CANDIDATE | B4-R18, B8-R32 | T029 / T069 (mean-reversion) ledger / Tier A (B8) / Tier 3 | weak |
| SS-25 | Partial rise / partial decline (early direction hint inside broadening patterns and rectangles) | STRATEGY-LAB CANDIDATE | B8-R09 | T165 / Tier B | weak |
| SS-26 | Swing failure / 1-2-3 trend change (Dow failure swing) | STRATEGY-LAB CANDIDATE | B4-R07, B8-R54, MUR1-36 | T165 / Tier 2 (Murphy pattern step) | weak |
| SS-27 | Double tops and double bottoms (Adam/Eve variants) | STRATEGY-LAB CANDIDATE | B8-R21, B8-R22, B4-R07, NIS-T07, NIS-T08, B8P04-017 | T165 / Tier A | moderate |
| SS-28 | Triple tops and triple bottoms (three mountains / three rivers) | STRATEGY-LAB CANDIDATE | B8-R23, B8-R24, B4-R18, NIS-T07, NIS-T08 | T165 / Tier B | weak |
| SS-29 | Head and shoulders (top, bottom, complex, continuation) | STRATEGY-LAB CANDIDATE | B8-R25, B8-R26, B4-R17, NIS-T07, M2-50 | T165 / Tier A | moderate |
| SS-30 | Busted pattern: follow the opposite breakout | STRATEGY-LAB CANDIDATE | B8-R07, NIS-X03 | T165, pooled across patterns; failed_brk (T029) as comparator / Tier B | weak |
| SS-31 | Three falling peaks / three rising valleys | STRATEGY-LAB CANDIDATE | B8-R44, B8-R45 | T165 / Tier B | weak |
| SS-32 | Bump-and-run reversal (bottom and top, parallel sell lines) | STRATEGY-LAB CANDIDATE | B8-R16, B8-R17 | T165 / Tier B | weak |
| SS-33 | Cup with handle and inverted cup with handle | STRATEGY-LAB CANDIDATE | B8-R18, B8-R19 | T165 / Tier B (inverted: bear only) | weak |
| SS-34 | Rounding bottom (saucer) and rounding top | STRATEGY-LAB CANDIDATE | B8-R38, B8-R39, M2-57 | T165 / Tier B (bottom) / Tier C (top) | weak |
| SS-35 | Diamond bottoms and tops | STRATEGY-LAB CANDIDATE | B8-R20 | T165 / Tier B | weak |
| SS-36 | Inverted scallops (ascending-and-inverted, descending-and-inverted) | STRATEGY-LAB CANDIDATE | B8-R41, B8-R43 | T165 / Tier B (regime-restricted) | weak |
| SS-37 | Plain scallops (ascending, descending): context only | KNOWLEDGE ONLY | B8-R40, B8-R42 | TB8-a context / n/a | weak |
| SS-38 | Horn bottoms and tops (weekly): descriptive only | KNOWLEDGE ONLY | B8-R30 | TB8-a counts / n/a | weak |
| SS-39 | Pipe bottoms and tops (weekly twin spikes) | STRATEGY-LAB CANDIDATE | B8-R31 | T165 / Tier C | weak |
| SS-40 | Triangles (ascending, descending, symmetrical) | STRATEGY-LAB CANDIDATE | B4-R19, B8-R33, B8-R34, B8-R35, NIS-M04, B8-P09-76, W5P1-32, W5P1-36 | T165 / Tier A (ascending, descending) / Tier B (symmetrical) | moderate |
| SS-41 | Wedges (rising, falling) | STRATEGY-LAB CANDIDATE | B4-R19, B8-R36, B8-R37 | T165 / Tier B (falling) / Tier C (rising) | weak |
| SS-42 | Broadening top and bottom (megaphone) | STRATEGY-LAB CANDIDATE | B4-R19, B8-R10, B8-R11 | T165 / Tier C | weak |
| SS-43 | Right-angled broadening (ascending, descending) | STRATEGY-LAB CANDIDATE | B8-R12, B8-R13 | T165 / Tier C | weak |
| SS-44 | Broadening wedges (ascending, descending) | STRATEGY-LAB CANDIDATE | B8-R14, B8-R15 | T165 / Tier C (ascending) / Tier B (descending) | weak |
| SS-45 | Flags and pennants (incl. the impulse-flag arm) | STRATEGY-LAB CANDIDATE | B8-R27, B8-R28, B4-R20, NIS-M03, B8-R50, B8-P11-04 | T162 variant (B4) and T165 (BATCH-3/8): trials counted in both until merged / Tier A (flags) / Tier B (pennants, impulse flag) | moderate |
| SS-46 | High and tight flag (trap-prone) | STRATEGY-LAB CANDIDATE | B8-R29, B8P05-017 | T165 / Tier B; also a pump-trap flag | weak |
| SS-47 | Measured move (AB=CD), up and down, with the counter-trend block | STRATEGY-LAB CANDIDATE | B4-R21, NIS-M02, B8-R46, B8-R47, B8P06-47, B8P06-55, B8-P07-003 | T165 (target module first, then Tier B entries) / Tier B (B8) / Tier 3 (B4) / Tier C (NIS) | weak |
| SS-48 | Shock-bar breakout proxy (event-pattern stand-in) | STRATEGY-LAB CANDIDATE | B8-R49, B8-P11-64 | T165; risk window T008 (ALREADY PLANNED) / Tier C | weak |
| SS-49 | Dead-cat bounce: cooling-off filter, post-bounce short, bounce long | STRATEGY-LAB CANDIDATE | B8-R51 | T165; crash-bounce limits from T056/T079 / Tier B (filter) / Tier C (trades) | weak |
| SS-50 | Large one-day jump: profile replication and a day-2 take-profit exit | STRATEGY-LAB CANDIDATE | B8-R52 | T165 exit trial / Tier B | moderate |
| SS-51 (dup.) | Gaps and islands on 24/7 perpetuals | REJECT | B8-R48, B4-R16, B8P05-026/027/033/034/036, B8P06-28/35/37/43, B8-P07-103, B8-P12-30 | none (M55 data alarm) / n/a | strong |
| SS-52 (dup.) | Session pivot-point timing (Murphy intraday) | KNOWLEDGE ONLY | B4-R44 | none / n/a | weak |
| SS-53 | Breakout entry timing: next open, resting stop-entry, tranches | STRATEGY-LAB CANDIDATE | B4-R43, B8P04-086 | each consumer's ledger / Tier 3 | weak |
| SS-54 | Volume-profile, VWAP and Market Profile levels (T083 level sources) | ALREADY PLANNED | WYK-F08, B4-R49 | T083 (ALREADY PLANNED TRIAGE id); MI-F02 approximation from klines / Phase 10 feature; Phase 15 revisit test | weak |

## Open conflicts

- **C1 Ledger numbering** (UNRESOLVED): T163 is claimed twice (BATCH-3 candle family, BATCH-7 Wyckoff) and T164 twice (BATCH-2 VSA, BATCH-3 window-proxy zones). This family's chart-pattern ledger is BATCH-3's provisional T165 = BATCH-4 TB4-a = BATCH-8 TB8-b, plus the TB8-a detector-library placeholder. If BATCH-3's T163-T165 are renumbered, T165 moves with them. Only the integrator can assign numbers; TRIAGE.md was not edited.
- **C2 One ledger for consolidation breakouts** (UNRESOLVED): BATCH-4 puts the rectangle breakout (B4-R18), flags (B4-R20), P&F (B4-R38), Zweig (B4-R50), Keltner (B4-R30) and the R06 overlay in the T162 ledger; BATCH-3 and BATCH-8 put rectangles, flags and measured targets in T165 with a paired T162 test. Deflated Sharpe and PBO need one ledger per family. Interim rule here: count these trials in both ledgers (conservative) until the integrator merges or splits them.
- **C3 Entries before a completion level breaks** (UNRESOLVED): M2-55 (ADOPT: no plan may fire on a forming pattern; the trigger must reference the completion level), B8P04-017 (ADOPT: never enter a double before confirmation) and W7P2-05 (confirmation before breakout entries) conflict with B4-R43 tranche A (0.25 size inside the pattern on compression alone), B4-R17 V3 (0.33-size probe before the neckline break) and the early-entry arms of B8-R09, B8-R21, B8-R25 and B8-R39. Proposed: early arms with their own code-defined trigger (a tight-line break, a partial-decline turn) are allowed as pre-registered Lab arms (B8-R57 rule 4) and count as their own completion level; tranche A has no level trigger and should be dropped or kept as a counterfactual-only Lab measurement. Needs a decision before the plan validator is written.
- **C4 Which trend definition** (UNRESOLVED (naming)): BATCH-2 (VSA-G01) and BATCH-6 (judge correction 4, W6-F04) keep one EMA-based trend definition and treat the swing definition as a counted variant ('never a second trend_state'); BATCH-4 (B4-R05) and BATCH-7 (WYK-F01) adopt a swing-structure trend label. Proposed: publish the swing label as a separate MI TfState field (structure_state), never a second trend_state; which one gates trades is decided by the T016 / VSA-G01 ablations. The field name and owner need the integrator. Since then: candles-indicators-quant registered the trend state as CIQ-REG-03 (NIS-C01 primary, B4-R05 shared reference) while volume-wyckoff-vsa routes the canonical trend state to this family; the owner is still open.
- **C5 TSMOM comparator specification** (UNRESOLVED (owned elsewhere)): B8-R00 uses the sign of the 20- and 60-bar return, B4-R00 sign(r_28d), B4-R32 a volatility-scaled ensemble over 14/28/56/112 daily bars. Every SS strategy must beat 'the' TSMOM comparator, so it needs one primary spec. Proposed: B4-R32 core primary, the others counted arms; the trend-momentum consolidator owns the decision.
- **B1 Rules moved to the Wyckoff and VSA families** (BOUNDARY TO CHECK): Volume-conditioned breakout and retest entries (W5-R04, WYK-S10/S11/E04, W6-S19, VSA-L01) and spring/upthrust entries (W5-R01/R02, WYK-S08) were moved out on the assumption that the Wyckoff and VSA consolidators own them. If they do not, these rules are orphaned. Each must beat the price-only SS twins (SS-12, SS-17, SS-23). Checked against the volume-wyckoff-vsa scratch on disk: it cites W5-R04, WYK-S10, WYK-S11, WYK-E04, W6-S19, VSA-L01 and WYK-S01 as its sources, so these are not orphaned; its final file was not yet written when this was checked, and W5-R05, W5-R07, WYK-E06, WYK-X02, WYK-X04, VSA-Z01 and VSA-T01 did not yet appear in it. No risk-execution or open-interest consolidation was on disk, so the risk cards moved there (B4-R42, M6-74, B8P02-37, B8-P01-012/023, B8-P07-037, W5P2-106, W6-X01, W6-X02 and the ALREADY PLANNED Bulkowski psychology items) and B4-R25 depend on those consolidators running. B4-R43 was routed by candles-indicators-quant to risk-execution but is kept here (SS-53).
- **C13 Cross-family duplicates after the parallel consolidations** (UNRESOLVED): candles-indicators-quant also defines T162 (CIQ-TRD-01/02/03 = SS-17/SS-18 and the Keltner arm), session pivots (CIQ-IND-02 = SS-52), gaps (CIQ-CND-08 = SS-51, ADOPT for the registry versus REJECT here for the patterns, same substance), the directional trend state (CIQ-REG-03, overlapping SS-02) and the general validation protocol (CIQ-VAL-01..09, overlapping SS-08). volume-wyckoff-vsa keeps W5-P03 as its canonical range (= SS-22). Verdicts agree in every case except the gap label. The integrator must keep one id per signal and alias the other; this family's brief names Donchian comparators as its own, the candles brief names the Bucek quant methods as its own.

## Resolved disagreements

- **C6 Pivot engine default mode and confirmation price:** ATR zigzag on the bar extreme (B4-R01, WYK-F01) versus fractal k=3 with a close-confirmed zigzag (B8-R01) versus closes-only waves with a cost floor (W5-P01). Each consumer pre-registers its mode; PIVOT_FRAGILE flags sign flips; B8's t_conf <= t-1 is a stricter arm.
- **C7 Level memory exposure to the brains:** NIS-C08 publishes CONV/CS (ADOPT) while W5-R17, W6-F07 and WYK-F07 require a placebo test first. Compute and log in shadow; publish after the reaction-rate test.
- **C8 P&F count targets:** W5-R20 KNOWLEDGE ONLY versus VSA-X03 and WYK-X03 STRATEGY-LAB: LAB at lowest priority with W5's restriction (no RR, sizing, target or exit use before the study passes).
- **C9 Murphy direction rules, windows and volume gates versus Bulkowski counts:** Murphy: ascending triangles long only, descending short only, broadening top bearish, break in 0.67-0.75 of the apex distance, volume gates mandatory at inverse H&S and flags, double tops 1.5% and >= 20 daily bars. Bulkowski: about 30% of ascending triangles broke down, the descending triangle's best cell was the up breakout, broadening tops split 245/248, breakouts at 54-75% of the apex distance, light volume often as good, tolerances 0-6% and 10-120 bars. Bilateral, no-gate definitions are primary; Murphy's rules are counted arms.
- **C10 Gaps and islands:** B4-R16 KNOWLEDGE ONLY (promotion at >= 30 real events) versus B8-R48 REJECT: REJECT on perpetuals; the promotion path survives only for TradFi perpetuals (INSUFFICIENT DATA today).
- **C11 ALREADY PLANNED versus new for breakouts, retests and Donchian:** NIS-C05/NIS-X03/W5P1-14 (MI-DET02 exists) versus B4-R02/B8-R03 ADOPT; NIS-X01 (reclaim_rej exists) versus B4-R09/B8-R08 LAB; B4-R29 ALREADY PLANNED versus BUC-01/02 LAB. In each case the existing setup is the ledger home and the additions are adopted or counted Lab arms. The LR 6.1 grammar additions (BREAK_UP/DOWN, FAILED_BREAK, channel_exit) still need a human-approved release.
- **C12 Measured-move prior and role:** The book's half-leg hit rates are rejected as priors (outcome-selected); Murphy and Nison test the measured move as target placement, Bulkowski as an entry: staged, target test first.
- **C14 Rounding (saucer) bottom: Murphy REJECT versus Bulkowski LAB:** BATCH-4 item M2-57 rejects Murphy's saucer because it has 'no trigger or target' and history is short; BATCH-8 B8-R38 supplies both (close above the right lip; target RL + depth) with a curve fit on past bars only. The missing-trigger reason no longer applies; the short-history reason stays as the pooled-N and Tier B condition. Final STRATEGY-LAB CANDIDATE.

## Moved to other families

| Card | Batch | To family | Link to this family |
|---|---|---|---|
| CHAN2E-15 | 1 | candles-indicators-quant | conditional arm of SS-17 |
| ratia-06 | 1 | candles-indicators-quant | comparator for SS-17 |
| VSA-G01 | 2 | volume-wyckoff-vsa | SS-02 swing label is its robustness variant |
| VSA-L01 | 2 | volume-wyckoff-vsa | uses SS-09/SS-13 levels; must beat SS-12 price-only twin |
| VSA-L02 (split) | 2 | volume-wyckoff-vsa | round-number part merged into SS-10; trigger numbers are an SS-09 source type |
| VSA-M01 | 2 | volume-wyckoff-vsa | consistent with SS-03 event time and SS-53 stop-entry arm |
| VSA-S06 | 2 | volume-wyckoff-vsa | must beat SS-27 price-only double bottom |
| VSA-S10 | 2 | volume-wyckoff-vsa | related to SS-26 1-2-3 |
| VSA-T01 | 2 | volume-wyckoff-vsa | none |
| VSA-W02 | 2 | volume-wyckoff-vsa | related to SS-26 |
| VSA-W08 | 2 | volume-wyckoff-vsa | must beat SS-17 T162 breakdowns with identical stops |
| VSA-Z01 | 2 | volume-wyckoff-vsa | saucer/mushroom shapes relate to SS-34 |
| NIS-C01 | 3 | candles-indicators-quant | same principle as SS-04 prior-trend precondition and SS-05 |
| NIS-C07 | 3 | candles-indicators-quant | reused as an arm of SS-07 |
| NIS-F01 | 3 | candles-indicators-quant | tips deposited into SS-09 as a level source |
| NIS-F02 | 3 | candles-indicators-quant | related to SS-02 trend_alert |
| NIS-NA01 | 3 | candles-indicators-quant | SS-51 |
| NIS-T09 | 3 | candles-indicators-quant | none |
| NIS-T10 | 3 | candles-indicators-quant | gapless rounding forms are SS-34 |
| NIS-T11 | 3 | candles-indicators-quant | candle analogue of SS-45 flags |
| NIS-T12 (split) | 3 | candles-indicators-quant | attribution order kept in SS-06 |
| NIS-V04 | 3 | volume-wyckoff-vsa | kept as a downward-only size arm of SS-03 |
| NIS-W01 | 3 | candles-indicators-quant | SS-51 gaps |
| NIS-W02 | 3 | candles-indicators-quant | SS-51 points displacement-bar ideas there |
| NIS-X06 | 3 | candles-indicators-quant | none |
| NIS-X11 | 3 | candles-indicators-quant | SS-05 higher-timeframe flag |
| B4-R03 | 4 | volume-wyckoff-vsa | breakout volume gate is an SS-03 arm |
| B4-R15 | 4 | candles-indicators-quant | none |
| B4-R25 | 4 | open-interest-positioning-derivatives | consumes SS-23/SS-40/SS-45 patterns; downward-only size use |
| B4-R28 | 4 | candles-indicators-quant | comparator in SS-17, SS-26, SS-27, SS-29 |
| B4-R30 (split) | 4 | candles-indicators-quant | Keltner breakout arm kept in SS-17 |
| B4-R32 | 4 | candles-indicators-quant | comparator (b) for every SS strategy |
| B4-R42 | 4 | risk-execution | SS-07 structural stops and adds-to-winners limits |
| B4P5-48 | 4 | candles-indicators-quant | uses SS-02 or the EMA trend state |
| M6-74 | 4 | risk-execution | applied in SS-07, SS-17, SS-18, SS-19 |
| M7-32 | 4 | candles-indicators-quant | Fibonacci ratio corrections relevant to SS-15/SS-16 |
| MUR1-20 | 4 | candles-indicators-quant | none |
| W5-R01 | 5 | volume-wyckoff-vsa | uses SS-22 range; SS-11 trap flags; the follow twin is W5-R12 |
| W5-R02 | 5 | volume-wyckoff-vsa | uses SS-22; extra baseline = buy the close above Rz (SS-23 logic) |
| W5-R03 | 5 | volume-wyckoff-vsa | none |
| W5-R04 | 5 | volume-wyckoff-vsa | must beat SS-12 price-only retest and SS-17 T162 |
| W5-R05 | 5 | volume-wyckoff-vsa | computed on SS-01 swings; WYK-F01's SOT flag uses the same pushes |
| W5-R07 | 5 | volume-wyckoff-vsa | SS-01 anchors |
| W5-R12 | 5 | volume-wyckoff-vsa | the plain variant is a range breakdown like SS-23 |
| W5-R14 | 5 | candles-indicators-quant | none |
| W5P2-106 | 5 | risk-execution | SS-07 |
| W6-F11 | 6 | volume-wyckoff-vsa | reads the SS-02 label; trend_alert stays in SS-02 |
| W6-S19 | 6 | volume-wyckoff-vsa | runs only after SS-14 channels pass their placebo; must beat SS-12 |
| W6-X01 | 6 | risk-execution | SS-10 grid offset |
| W6-X02 | 6 | risk-execution | SS-53 |
| WYK-E04 | 7 | volume-wyckoff-vsa | mandatory baseline 'Donchian breakout then first pullback' (SS-17/SS-12) |
| WYK-E06 | 7 | volume-wyckoff-vsa | SS-24 range-edge fade |
| WYK-F05 | 7 | volume-wyckoff-vsa | must beat SS-01 zigzag confirmation lead |
| WYK-S01 | 7 | volume-wyckoff-vsa | its Donchian fallback box is an SS-22 arm |
| WYK-S08 | 7 | volume-wyckoff-vsa | SS-11, SS-22 |
| WYK-S10 | 7 | volume-wyckoff-vsa | acceptance window is an SS-03 arm; baseline = T162 with the identical acceptance rule |
| WYK-S11 | 7 | volume-wyckoff-vsa | must beat SS-12 |
| WYK-X02 | 7 | volume-wyckoff-vsa | SS-07 template |
| WYK-X04 | 7 | volume-wyckoff-vsa | SS-20 count target |
| B8-P01-008 | 8 | risk-execution | none |
| B8-P01-012 | 8 | risk-execution | SS-07 forbidden list |
| B8-P01-023 | 8 | risk-execution | SS-07 forbidden list |
| B8-P07-037 | 8 | risk-execution | SS-07 forbidden list |
| B8-P07-107 | 8 | risk-execution | SS-03 FAILED_BREAK exit |
| B8-P07-108 | 8 | risk-execution | SS-07 trailing |
| B8-P11-41 | 8 | risk-execution | SS-07 |
| B8-P11-59 | 8 | risk-execution | none |
| B8-R53 | 8 | candles-indicators-quant | none |
| B8P02-37 | 8 | risk-execution | SS-07 time exits only tighten |
| B8P10-64 | 8 | risk-execution | SS-48 risk window |
