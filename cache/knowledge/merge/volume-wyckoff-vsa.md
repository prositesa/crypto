# Volume, Wyckoff and VSA: one canonical rule per signal (merge of batches 1-8)

Written 2026-10-15. Full definitions, page citations, arms, comparators and costs are in `volume-wyckoff-vsa.json`. Ids are placeholders (VWV-..) until the integrator assigns TRIAGE numbers (conflict U1).

## Counts

- Canonical rules: **54** (ADOPT 7, STRATEGY-LAB CANDIDATE 41, ALREADY PLANNED 1, REJECT 2, KNOWLEDGE ONLY 3).
- Family cards mapped: **225** (batch_2 50, batch_3 6, batch_4 5, batch_5 48, batch_6 58, batch_7 55, batch_8 3); every one has exactly one primary home.
- Cards homed here: 167; cards moved to other families: 58 (plus 2 uncarded items and 2 arm-only moves).
- Conflicts: 18 unresolved (5 need a decision, 13 left to pre-registered Lab arms); 14 resolved by this merge.
- Costs every rule must clear: about 12 bps per round trip on BTC and about 35 bps on the median perpetual (CM-1), with OOS 90% lower bound of net expectancy > 0 R.
- Nothing here raises risk or touches a user-owned limit; no martingale or averaging down (M§26).

## Canonical rules

| Id | Rule | Verdict | Primary sources | Must beat |
|---|---|---|---|---|
| VWV-P01 | Bar primitives: relative volume, relative spread, close location, direction, LV2, taker share and helpers | ADOPT | VSA-P0 (B2), W6-F01 (B6), W6-F02 (B6), W6-F03 (B6), W5-P04 (B5), B4-R03 (B4), NIS-V01 (B3), H2-P04 (B2), W6P2-41 (B6), W5P1-60 (B5), W5P2-84 (B5) | checks_before_use (leakage, base rates, seasonal flattening, quote/... |
| VWV-P02 | Weis wave builder and wave effort (wave volume, absorption flag, dominance flip) | ADOPT | W5-P01 (B5), W5-P02 (B5), WYK-F03 (B7) | flags reach the brains only after an ablation against price-only wa... |
| VWV-P04 | Volume-data validity gate and volume labels | ADOPT | VSA-D01 (B2), WYK-G03 (B7), W5-R22 (B5), W6-X04 (B6), W6A-055 (B6), HS1-R06 (B2), H3-P13 (B2) | replay of known bad-data incidents; false-positive rate on clean da... |
| VWV-P05 | Support runs and reaction-low structure | ADOPT | W6-F11 (B6) | plain momentum confirmer with the same firing rate inside VWV-S03 a... |
| VWV-M01 | Event-time stamping, arming and fill against confirmation | ADOPT | VSA-M01 (B2), W5P2-107 (B5), H3-P12 (B2) | fill rate and counterfactual outcome of unfilled signals; market-on... |
| VWV-M02 | Family test protocol: twins, placebo, base rates, holdout and one ledger | ADOPT | BATCH-2 6.7 LP (B2), BATCH-7 6.9 VP-1 (B7), BATCH-5 6.0 LAB-W5 (B5), BATCH-6 6.8 (B6) | defines the comparator set used by every rule |
| VWV-M03 | Countermand, expiry, negative action and tested weakness | STRATEGY-LAB CANDIDATE | VSA-M02 (B2), W6-S04 (B6), HS1-C12 (B2) | counterfactual net R of cancelled vs kept plans (keep only if cance...; share of armed strength plans that end as negative action (if most ...; RANDOM_VETO |
| VWV-G01 | Higher-timeframe context gate, bias latch and timeframe alignment grade | STRATEGY-LAB CANDIDATE | VSA-G01 (B2), WYK-G01 (B7), W6-K05 (B6), W5P1-26 (B5) | TREND_FOLLOWING; T162_DONCHIAN; opportunity cost of removed trades |
| VWV-G02 | Background ledger, bar-direction constraint and right place / wrong place | STRATEGY-LAB CANDIDATE | VSA-G02 (B2), W6-F08 (B6), W6P2-50 (B6) | gated vs ungated for every rule with the counterfactual P&L of each...; RANDOM_VETO |
| VWV-G03 | Supply-present and demand-present flags: opposite-side veto, shadow-first | ADOPT | W6-K03 (B6), WYK-G02 (B7), B4-R26 (B4), W6P2-43 (B6) | RANDOM_VETO; counterfactual net R of blocked plans; opportunity cost in strong trends |
| VWV-G04 | VSA-family entry checklists (long and short) | STRATEGY-LAB CANDIDATE | W6-K01 (B6), W6-K02 (B6) | no gate vs full gate vs leave-one-out under M02; trades removed per item |
| VWV-E01 | Effort versus result, per bar and per wave (TRIAGE T058) | ALREADY PLANNED | VSA-W09 (B2), W6-S14 (B6), W5-R06 (B5), WYK-F02 (B7), W6-S15 (B6), NIS-V03 (B3), WMD1-ER-02 (B7), W5P1-50 (B5), HS1-W07 (B2), H2-W12 (B2) | MATCHED_RANDOM bars in the same location and state; SHUFFLED_VOLUME_PLACEBO within hour-of-week; TR_DURATION_TWIN |
| VWV-W01 | Upthrust: a failed push above highs or resistance that closes low (short) | STRATEGY-LAB CANDIDATE | VSA-W01 (B2), VSA-W02 (B2), W6-S05 (B6), W5-R02 (B5), W5P2-62 (B5), W5P2-61 (B5) | PRICE_ONLY_TWIN (wide new-high bars closing in the bottom third, no...; FADE_VS_FOLLOW (buy a close above Rz with stop below Rz); T162_DONCHIAN breakdown with identical stops |
| VWV-W02 | No Demand (short) | STRATEGY-LAB CANDIDATE | VSA-W05 (B2), W6-S01 (B6) | PRICE_ONLY_TWIN (narrow up bars without LV2); BASE_RATE per hour-of-week slot with and without the seasonal factor; MATCHED_RANDOM shorts |
| VWV-W03 | Supply Coming In: a wide high-volume up bar met by supply (short) | STRATEGY-LAB CANDIDATE | VSA-W06 (B2) | PRICE_ONLY_TWIN; gated vs ungated; label both branches (SOW and GENUINE_BREAKOUT) with forward returns |
| VWV-W04 | End of a Rising Market: an ultra-high-volume narrow up bar in fresh high ground (arms a short, long veto) | STRATEGY-LAB CANDIDATE | VSA-W04 (B2), W6-S06 (B6) | PRICE_ONLY_TWIN; MATCHED_RANDOM; T162_DONCHIAN breakdown |
| VWV-W05 | Top two-bar reversal and Top Reversal (short) | STRATEGY-LAB CANDIDATE | VSA-W07 (B2), W6-S10 (B6) | PRICE_ONLY_TWIN (bearish engulfing below the prior low; candle fami...; MATCHED_RANDOM; T162_DONCHIAN breakdown |
| VWV-W06 | Gotcha bar: the breakdown that activates a climax short | STRATEGY-LAB CANDIDATE | VSA-W08 (B2) | T162_DONCHIAN breakdowns with identical stops (the Gotcha must add ...; PRICE_ONLY_TWIN; MATCHED_RANDOM |
| VWV-C01 | Selling climax (arms a long; demand present) | STRATEGY-LAB CANDIDATE | VSA-S05 (B2), W6-S08 (B6), WYK-S03 (B7), W5-R15 (B5), W6A-019 (B6), W7P2-04 (B7) | P(new low within 20 bars) vs matched UltraHigh down bars outside a ...; P(automatic rally within T_ar) per form vs PRICE_ONLY_TWIN (a new e...; MATCHED_RANDOM |
| VWV-C02 | Buying climax (arms a short; supply present) | STRATEGY-LAB CANDIDATE | VSA-W03 (B2), W6-S07 (B6) | P(close below L_t within 25 bars) vs matched wide up bars without t...; share never confirmed; excursion above H_t (sets the stop distance) |
| VWV-S01 | Spring / shake-out: a failed washout of support that closes back above it (long) | STRATEGY-LAB CANDIDATE | W5-R01 (B5), VSA-S01 (B2), W6-S09 (B6), WYK-S08 (B7), WYK-E01 (B7), NIS-X02 (B3), W7P2-40 (B7), W5P2-40 (B5), W5P1-02 (B5), N3-38 (B3) | MATCHED_RANDOM entries at range-low touches; MI sweep_rev (volume-spike version); FADE_VS_FOLLOW: VWV-S02 plain breakdown on the same events |
| VWV-S02 | Failed springs, hugging the low and plain breakdown: follow the break (short) | STRATEGY-LAB CANDIDATE | W5-R12 (B5) | FADE_VS_FOLLOW (VWV-S01 on the same events); T162_DONCHIAN breakdown; MATCHED_RANDOM shorts |
| VWV-S03 | No Supply / test bar: a low-volume narrow down bar in a context of strength (long) | STRATEGY-LAB CANDIDATE | VSA-S02 (B2), VSA-S03 (B2), W6-S02 (B6), W6-S03 (B6), WYK-F06 (B7) | PRICE_ONLY_TWIN (same shape without LV2/rV); BASE_RATE per hour-of-week slot, with and without the seasonal factor; MATCHED_RANDOM |
| VWV-S04 | Stopping volume and preliminary-stop candidates (long in context; demand present) | STRATEGY-LAB CANDIDATE | VSA-S04 (B2), W6-S12 (B6), WYK-S02 (B7) | PRICE_ONLY_TWIN (down bars of the same rV closing in the bottom third); context split SV_UP vs SV_DOWN vs SV_RANGE; MATCHED_RANDOM |
| VWV-S05 | Bag holding: a narrow ultra-high-volume down bar after a big fall (long, low priority) | STRATEGY-LAB CANDIDATE | VSA-S07 (B2), W6-S13 (B6) | PRICE_ONLY_TWIN (narrow-spread ablation); MATCHED_RANDOM; SHUFFLED_VOLUME_PLACEBO |
| VWV-S06 | Bottom reversal and two-bar professional-support forms (long) | STRATEGY-LAB CANDIDATE | VSA-S08 (B2), W6-S11 (B6) | PRICE_ONLY_TWIN (bullish engulfing / key reversal from the candle f...; MATCHED_RANDOM; T162_DONCHIAN |
| VWV-S07 | Secondary test and low-volume retest of a climax, spring or high-volume zone (long; includes the higher-low arm) | STRATEGY-LAB CANDIDATE | W5-R03 (B5), WYK-S05 (B7), WYK-S09 (B7), WYK-E02 (B7), VSA-S06 (B2), W6-S16 (B6), VSA-S10 (B2) | candidate without a confirmed test and with a poor test; PRICE_ONLY_TWIN of the volume condition; MATCHED_RANDOM |
| VWV-B01 | Push through resistance on effort, then a low-volume back-up test (BUEC / LPS, absorption, breakout test; short mirror LPSY) | STRATEGY-LAB CANDIDATE | W5-R04 (B5), WYK-S10 (B7), WYK-S11 (B7), WYK-E04 (B7), VSA-S09 (B2), W6-S17 (B6), NIS-V04 (B3), W7P2-35 (B7) | T162_DONCHIAN breakout with identical stops, and the "Donchian brea...; entry at the breakout close with the same stop; PRICE_ONLY_TWIN (same breakout without volume) |
| VWV-L01 | Level approach and absorption state: break, hold or absorb | STRATEGY-LAB CANDIDATE | VSA-L01 (B2), W5-R11 (B5), W6-S19 (B6) | P(break within 10 bars | class) vs the unconditional rate at the sa...; state study: boxes resolving up, down or timing out vs matched boxe...; trigger (i) must beat VWV-B01 (Weis R04) and T162_DONCHIAN |
| VWV-L02 | Trigger numbers (high-volume reversal levels) and the counter-trend short gate | STRATEGY-LAB CANDIDATE | VSA-L02 (B2) | reaction (>= 1 ATR reversal within 10 bars) at stored levels vs ran...; gate expectancy; reported jointly with T083 |
| VWV-V01 | Shortening of the thrust (SOT) and swing strength score | STRATEGY-LAB CANDIDATE | W5-R05 (B5) | forward returns over the next 1, 3 and 10 fine waves and 4 h / 24 h...; SYNTHETIC_NULL zig-zags on block-bootstrapped returns of matched vo...; ATR_TRAIL for the tighten rule |
| VWV-V02 | Change of behaviour (CoB): the first counter-wave larger than any since the leg began | STRATEGY-LAB CANDIDATE | W5-R07 (B5) | P(leg ended: no new high above H_top within 20 fine waves) after CO...; ATR_TRAIL on the same entries (primary exit spec); TR_DURATION_TWIN (DUR and LEN modes) |
| VWV-V03 | Post-CoB entries: low-volume retest or direct break, at a cost-cleared wave scale | STRATEGY-LAB CANDIDATE | W5-R08 (B5) | trigger B must beat a plain breakdown entry (VWV-S02 plain / T162_D...; TR_DURATION_TWIN; MATCHED_RANDOM |
| VWV-V04 | Trend-wave shrinkage exit (Wyckoff wave rule) | STRATEGY-LAB CANDIDATE | W5-R09 (B5) | ATR_TRAIL and a time exit on fixed entry sets (VWV-S01, VWV-B01, VW...; SHRINK_ALL base rate under shuffled wave sizes; share of R from the top 5 trades |
| VWV-V05 | Climax and exhaustion exits (reduce exposure only) | STRATEGY-LAB CANDIDATE | W5-R10 (B5) | each add-on vs the base exit on the same entry sets (expectancy, CV...; crash replays mandatory |
| VWV-V06 | Trend health from failed threats; optional add-on to winners only | STRATEGY-LAB CANDIDATE | W5-R21 (B5) | FT_YES vs FT_NO forward returns first; the add-on must beat the no-add parent without worse CVaR |
| VWV-V07 | With-trend volume participation, confirmation and divergence | STRATEGY-LAB CANDIDATE | W6-F10 (B6), B4-R22 (B4), W6A-012 (B6) | continuation entries with and without the band; PLR vs the sign of the next K-bar return vs a matched control; MATCHED_RANDOM |
| VWV-Y01 | Wyckoff phase state machine A to E (point-in-time), with event-anchored range, AR, Phase B and nesting | STRATEGY-LAB CANDIDATE | WYK-S12 (B7), WYK-S01 (B7), WYK-S04 (B7), WYK-S06 (B7), WYK-S13 (B7), W6-K04 (B6), W5P1-04 (B5), W7P2-73 (B7), WMD1-PRIN-02 (B7), W6A-032 (B6), WMD1-PHASES (B7) | 1,000-point truncation invariance; funnel report per transition and symbol-year; SYNTHETIC_NULL (how often full structures and springs appear by cha... |
| VWV-Y02 | Accumulation and distribution volume clusters and the mushroom roll-over | STRATEGY-LAB CANDIDATE | VSA-Z01 (B2), W6-S18 (B6) | roll-over vs a lower-high-only rule; signal expectancy inside vs outside the preferred phases; PLAIN_TREND_FILTER |
| VWV-Y03 | Range character score: accumulation, distribution or undetermined (filter only) | STRATEGY-LAB CANDIDATE | WYK-S07 (B7) | walk-forward Brier score, AUC and calibration vs a prior-trend-only...; improvement in VWV-S01/S07/B01/Y04/Y05 net R as a filter |
| VWV-Y04 | Phase D entries inside the range (minor spring, significant bar, child structure) | STRATEGY-LAB CANDIDATE | WYK-E03 (B7), B7P3-17 (B7) | MATCHED_RANDOM; PRICE_ONLY_TWIN; T162_DONCHIAN |
| VWV-Y05 | Phase E trend continuation (pullback with No Supply then a significant bar; child re-accumulation) | STRATEGY-LAB CANDIDATE | WYK-E05 (B7) | T162_DONCHIAN and TREND_FOLLOWING with identical stops; MATCHED_RANDOM; PRICE_ONLY_TWIN |
| VWV-Y06 | Off-by-default range trades: Phase B edge fade, climax-to-AR scalp, AR-to-ST counter trade | STRATEGY-LAB CANDIDATE | WYK-E06 (B7), WYK-E07 (B7) | E06 must beat the same fade on fallback Donchian boxes (SS-22, W5-P...; E07 with T056 under CM-1 with x2 slippage (x10 in crash replays) an... |
| VWV-Y07 | Cause and effect: does a bigger cause give a bigger move? (research) | STRATEGY-LAB CANDIDATE | WYK-X04 (B7) | block-bootstrap CI and walk-forward sign stability, controlling for... |
| VWV-T01 | Significant bar (SOS bar / SOW bar) | STRATEGY-LAB CANDIDATE | WYK-F04 (B7) | event study inside vs outside the operative zones; a generic momentum bar (range >= k ATR, close in the top third, no ... |
| VWV-T02 | Reversal of movement (RoM): a close beyond the last significant bar | STRATEGY-LAB CANDIDATE | WYK-F05 (B7) | P(the next zigzag swing confirms in the reversal direction within N...; lead over zigzag confirmation and false-signal rate |
| VWV-T03 | Multi-step VSA templates (three-part long, climax-up-thrust-No Demand top, Dayton topping process) | STRATEGY-LAB CANDIDATE | VSA-T01 (B2) | each template vs its single-step components; MATCHED_RANDOM |
| VWV-T04 | VSA disagreement as a downward-only size modifier for other strategies | STRATEGY-LAB CANDIDATE | VSA-X01 (B2) | on other candidates trades: accept only if the disagree subset is w...; RANDOM_VETO of the same size-down rate |
| VWV-X01 | Structural exit hierarchy for VWV plans (targets, time stops, structure failure) | STRATEGY-LAB CANDIDATE | WYK-X02 (B7) | entries held fixed; OOS with funding; net R, MFE capture and holdin...; ATR_TRAIL |
| VWV-K01 | Performance, accuracy, certainty and universality claims of the VSA and Wyckoff books: never cite | REJECT | HS1-C01 (B2), HS1-P16 (B2), H3-C01 (B2), HS1-C05 (B2), W5P1-68 (B5), W6A-070 (B6), W6A-046 (B6), WMD1-CLAIM-01 (B7), B7P3-12 (B7) | not applicable (knowledge entry) |
| VWV-K02 | Evidence grade of the family: very low as trading evidence, fair to good as a specification | KNOWLEDGE ONLY | W6P2-00 (B6), B7P3-49 (B7), B7P3-36 (B7), B7P3-40 (B7), H3-C07 (B2), W6A-073 (B6), WMD1-META-01 (B7), W5P2-44 (B5), H3-R03 (B2) | not applicable (knowledge entry) |
| VWV-K03 | Binance volume is not "professional" or "smart-money" activity, and a perpetual has no float | REJECT | HS1-C03 (B2), H3-P11 (B2) | not applicable (knowledge entry) |
| VWV-K04 | Manipulation, composite-operator and trap narratives: detect, never imitate | KNOWLEDGE ONLY | H3-P09 (B2), W5P3-59 (B5), WMD1-ACC-02 (B7), W6A-029 (B6), HS1-C11 (B2) | not applicable (knowledge entry) |
| VWV-K05 | Discretionary reading aids: two-bar grammar, reading examples, supply and demand as resting orders, discussion checklists | KNOWLEDGE ONLY | W5P1-05 (B5), W5P1-25 (B5), WMD1-SD-01 (B7), B7P3-10 (B7), H2-P15 (B2), W6A-060 (B6), W6P2-34 (B6), W6A-034 (B6) | not applicable (knowledge entry) |

## Moved to other families

| Card | To | Home there |
|---|---|---|
| VSA-K01 | risk-execution | T023, M§24, M§26, WYK-G04 rr_min [1.0-3.0], T162c |
| W6-X01 | risk-execution | VSA-K01, T031 |
| W6-X02 | risk-execution | VSA-M01 entry part, LP labels |
| W6-X05 | risk-execution | T162c, M§26, RK-54/55 |
| WYK-X01 | risk-execution | M§24, T031, T006 |
| WYK-G04 | risk-execution | Phase 4 sizing, RK-L01 (user-owned), net R:R floor |
| H2-K01 | risk-execution | Phase 4 |
| W5P2-106 | risk-execution | WYK-X01 |
| W5P3-12 | risk-execution | tighten-only policy |
| VSA-N01 | events-data (T008 owner) | T008 m_event, PLAN R5, M§74 |
| W6-X03 | events-data (T008 owner) | T008 m_event |
| VSA-X02 | cross-asset | T007, T032 (CIQ-REG-05 cites it as a shared reference) |
| W6-F12 | cross-asset | T007, T032 (CIQ-REG-05 shared reference) |
| W5-R18 | cross-asset | T007 veto, T032 |
| VSA-X04 | orderflow-derivatives | T017, T020, B4-R24 |
| W6-F09 | orderflow-derivatives | T011, T068, D19 |
| W5-R19 | orderflow-derivatives | T068, MI-F08 |
| WMD1-SD-02 | orderflow-derivatives | T011, T068 |
| W5-P03 | swing-structure | SS-22 point-in-time range / rectangle / box object |
| W5P1-07 | swing-structure | SS-22 |
| W5P1-13 | swing-structure | SS-22 |
| VSA-X03 | swing-structure | SS-20 P&F and renko congestion-count targets |
| WYK-X03 | swing-structure | SS-20 |
| W5-R20 | swing-structure | SS-20 |
| WMD1-PF-02 | swing-structure | SS-20 |
| W6A-033 | swing-structure | SS-20 |
| WYK-F01 | swing-structure | SS-01 causal swing-pivot engine |
| W6-F04 | swing-structure (SS-02) or candles-indicators-quant (CIQ-REG-03): trend-state owner still open | one shared trend state |
| B8-P03-83 | swing-structure | SS-03 close-confirmed breakout convention |
| W5P2-36 | swing-structure | SS-03 |
| W5P1-14 | swing-structure | SS-03 |
| W7P2-05 | swing-structure | SS-03 (risk-execution T031 for own-order hygiene) |
| W5P1-09 | swing-structure | SS-04 structure-object discipline (also merged in CIQ-VAL-01) |
| W6P2-48 | swing-structure | SS-07 structure-trade exit template |
| WMD1-PF-03 | swing-structure | SS-16 geometric lore (REJECT) |
| W5P1-32 | swing-structure | SS-40 triangles (apex) |
| W5P1-36 | swing-structure | SS-40 triangles (apex) |
| WYK-F08 | swing-structure (levels) | SS-54 / T083 |
| W5-R17 | swing-structure (levels) | SS-09 level registry (T083/T029) |
| W6-F07 | swing-structure (levels) | SS-09 (old ranges, zone strength) |
| W5P3-11 | swing-structure (levels) | SS-10 round-number grid |
| VSA-L02 (arm only) | swing-structure (levels) | SS-10 |
| B4-R08 | swing-structure (traps) | SS-11 trap flags (T029, T031) |
| NIS-X02 (arm only) | swing-structure (traps) | SS-11 |
| VSA-G03 | swing-structure (lines and channels) | SS-14 channels (Tier 3 placebo screen) |
| W6-F05 | swing-structure (lines and channels) | SS-14 |
| W5-R16 | swing-structure (lines and channels) | SS-13 and SS-14 |
| WYK-F07 | swing-structure (lines and channels) | SS-09, SS-12, SS-13, SS-14 |
| W6-F06 | swing-structure (lines and channels) | SS-13 (parked) |
| W6A-045 | swing-structure (lines and channels) | SS-13 |
| B8-R05 | swing-structure (chart patterns) | SS-05 (CIQ-REG-03 shared reference) |
| B8-R54 | swing-structure (structure context) | SS-05, SS-09, SS-13, SS-26 |
| W5-R13 | candles-indicators-quant | CIQ-CND-02 (primary) and CIQ-CND-01 |
| W5-R14 | candles-indicators-quant | CIQ-VOL-02 (T110 / compress_exp ledger) |
| NIS-V02 | candles-indicators-quant | CIQ-CND-12 (hammer arm) |
| NIS-S12 | candles-indicators-quant | CIQ-CND-01 |
| B4-R15 | candles-indicators-quant | CIQ-CND-01 and CIQ-CND-02 |
| B7P3-09 | candles-indicators-quant | CIQ-VAL-01 leakage rules |
| W5P1-69 | candles-indicators-quant | CIQ-VAL-07 |
| W6P2-53 | candles-indicators-quant | CIQ-VAL-03 |
| W6P2-40 | candles-indicators-quant | CIQ-CYC-02 (calendar lore) |
| W5P3-75 | candles-indicators-quant | CIQ-VAL-06 (cost validation; also SS-01) |

## Unresolved conflicts

- **U1 TRIAGE id collision** (UNRESOLVED - needs the integrator). T163 is claimed by BATCH-7 (Wyckoff structure family) and BATCH-3 (candlestick family); T164 by BATCH-2/BATCH-6 (VSA bar family) and BATCH-3 (window-proxy impulse zones); BATCH-5 used placeholders TW5-a..e and BATCH-4/8 placeholders TB4/TB8. The swing-structure (C1) and candles-indicators-quant consolidations report the same collision and use placeholders. Proposal: give the merged volume-wyckoff-vsa family ONE new number (placeholder VWV here) with sub-ledgers per canonical rule; keep effort versus result as the existing T058; candles-indicators-quant also calls this family "volume-vsa-wyckoff", the same family.
- **U2 one canonical trend state** (UNRESOLVED - needs an owner). VSA MT/ST (EMA 20/50, 8/21), BATCH-7 TrendUp/Down (swings plus EMA50 slope plus range), Weis CTX (MI TfState, EMA50/200 proxy), Williams swing rule and Murphy B4-R05 all define the trend input to the gates here; swing-structure (SS-02, its conflict C4) and candles-indicators-quant (CIQ-REG-03) both register a trend/regime state. Proposal: one owner publishes the trend state (and, per SS C4, a separate structure_state field); VWV-G01 uses it and runs the author definitions as robustness arms; until then the VSA MT default is frozen for the VWV ledger.
- **U3 MI detector changes proposed by the batches** (UNRESOLVED - pending MARKET_INTELLIGENCE.md owner (product docs are read-only here)). BATCH-5: (a) sweep_rev requires a volume spike but low-volume springs are valid, so penetration volume should be a classifier; (b) springs and upthrusts are wick events: penetration on highs/lows, confirmation on closes. BATCH-6: a BREAKOUT_TRAP shadow label beside failed_brk and a forward-safe DEMAND/SUPPLY zone tag in MI-F02. Proposal: used as Lab-side definitions now (VWV-S01 volume classes, VWV-W01 trap form, VWV-S07 zone tag); the MI owner decides on the product detectors.
- **U4 BATCH-7 request to BATCH-8 not answered** (UNRESOLVED - verification gap). BATCH-7 asked batch 8 to check the practitioner rectangle figures (volume trends down in at least 71% of rectangles, rising volume does better, the full-height target works poorly). BATCH-8 adopted volume-trend features (B8-R05) and the target-feasibility gate (B8-R06, measure rules rarely reach 80%) but reports no rectangle volume statistic. Proposal: leave the sign of VWV-Y03 f1 to the data; keep scaled TP_proj arms; the owner of the pattern family (SS-22/rectangles) should read the statistic from the book chapter (pp.563-594).
- **U5 three-way and split citations after the parallel merges** (UNRESOLVED - cross-family alias). W5P3-75 is cited by CIQ-VAL-06 (merged), SS-01 (part) and here; W5P1-09 by SS-04 and CIQ-VAL-01; NIS-X02 is split between SS-11 (T029 flag half) and VWV-S01/W01 (entries); W5-P01 is split between SS-01 (segmentation Mode W) and VWV-P02 (wave volume). This file defers the first two to the other families and records the splits. Proposal: the integrator keeps one primary id per card and aliases the others.
- **D1 stopping-volume context sign (VWV-S04)** (UNRESOLVED - the Lab decides (pre-registered arms)). Holmes: bullish only in an uptrend, no long in a downtrend; Williams: strength in any down-move. Proposal: default no long in SV_DOWN until the context-sign test passes; SV_UP, SV_DOWN, SV_RANGE compared.
- **D2 low-volume breakout (VWV-B01)** (UNRESOLVED - the Lab decides). Villahermosa accepts it; Holmes and Williams call low-volume rallies false; Murphy makes volume essential on upside breaks; Bulkowski counts show light breakout volume often doing as well or better. Proposal: volume condition on by default, LOWVOL_BREAK as the pre-registered pair; a low-volume flag may only reduce size.
- **D3 climax without volume (VWV-C01/C02 form x)** (UNRESOLVED - the Lab decides). Villahermosa allows an exhaustion climax without volume; Holmes and Williams require very high volume. Proposal: separate arm tested against a price-only twin with a stronger automatic-rally requirement.
- **D4 secondary-test undercut (VWV-S07)** (UNRESOLVED - the Lab decides). Classic: the ST holds above the climax low; Villahermosa and Holmes (AAPL p.108) allow a slight undercut; Williams silent. Proposal: u_st 0 vs 0.5 pair.
- **D5 test close and test volume (VWV-S03)** (UNRESOLVED - the Lab decides). Holmes allows a close on the low; Williams requires a close on or near the high; Williams also allows high-volume tests in futures (p.158) against his own low-volume rule. Proposal: test_close arms and the futures high-volume arm.
- **D6 spring / shake-out volume and context (VWV-S01)** (UNRESOLVED - the Lab decides). Williams: high volume only, and contradicts himself on context (p.95 vs pp.96, 167); Holmes: any volume; Weis and Villahermosa: low-volume springs valid and often strong; Nison: light break, heavy reclaim. Proposal: volume classes pooled in the primary test, each class a counted arm; context follows Williams pp.96/167 and the bear-move reading is VWV-C01.
- **D7 up-thrust close and context (VWV-W01)** (UNRESOLVED - the Lab decides). Holmes requires an up or level close, Williams Chart 33 closes down; Williams shorts after a substantial rise while Weis allows shorts only in DOWN/FLAT context (6 of 8 S&P uptrend upthrusts paid little) and Holmes only in a downtrend on 3 timeframes. Proposal: close-up condition on/off pair; Weis/Holmes context default, Williams context arm.
- **D8 close-location contradictions (VWV-W02, W04, S05)** (UNRESOLVED - the Lab decides). No Demand: any close (Holmes) vs mid/low (Williams p.153); End of a Rising Market: middle close (Holmes) vs close on the high (Williams); bag holding: middle/high (Holmes) vs on the lows (Williams checklist) vs any (Williams glossary). Proposal: each kept as named, counted arms; never resolved by fitting.
- **D9 falling range volume as accumulation (VWV-Y03)** (UNRESOLVED - the Lab decides). Villahermosa p.76 reads falling volume as accumulation; practitioner rectangle data say falling volume is common and rising volume does better. Proposal: sign of f1 set by the data (see U4).
- **D10 range-projection target size (VWV-B01, X01)** (UNRESOLVED - the Lab decides). Villahermosa 1:1 full height vs Bulkowski scaled measure rules. Proposal: pre-registered 1.0 with scaled arms 0.5/0.65/0.8 and the B8-R06 feasibility gate (SS-07).
- **D11 sign of effort versus result (VWV-E01, T058)** (UNRESOLVED - the Lab decides). The books assume harmony continues and divergence reverses; the literature says the sign depends on market, horizon and short-sale regime. Proposal: every flag x location x trend x tier cell has a pre-registered sign hypothesis and an estimated sign.
- **D12 Villahermosa internal contradictions (VWV-Y01, Y06, T02)** (UNRESOLVED - the Lab decides). Creek at p.38 vs p.187; Phase B trading described (p.122) but primary positions only in C-E (p.198); reversal of movement text vs bullets (p.210-212). Proposal: creek_mode arms, E06 OFF by default, RoM_L/RoM_S arms.
- **D13 background window (VWV-G02)** (UNRESOLVED - the Lab decides). Holmes 50+ bars vs Williams near background of 10 bars. Proposal: N_bg in {10, 30, 50, 100}.

## Resolved by this merge

- **R1 bar normalisers** (RESOLVED by this merge - needs sign-off). VSA-P0 is canonical (VWV-P01); the others are robustness variants; a rule whose OOS sign flips across them is rejected.
- **R2 ZERO_RANGE bars** (RESOLVED by this merge). NULL for detectors; 0.5 only for displayed features, labelled IMPUTED.
- **R3 wave segmentation** (RESOLVED by this merge - needs sign-off). W5-P01 canonical for wave volume (segmentation shared with SS-01 Mode W); ATR zigzag a counted variant.
- **R4 volume outlier gate** (RESOLVED by this merge - needs sign-off). ANOMALY blocks live trading until the REST re-fetch / aggTrade sum confirms the print, then the bar is kept; research reports with and without (M§55 intact).
- **R5 2025-10-10 crash replay** (RESOLVED by this merge). stricter rule for the whole family: final holdout only.
- **R6 climax-direction veto active vs shadow-first** (RESOLVED by this merge). the planned T011 cascade block stays active; the VSA/Murphy climax veto is shadow-first until it beats a random veto (VWV-G03).
- **R7 P&F count verdict and owner** (RESOLVED (with swing-structure)). moved to SS-20, which resolved it the same way (LAB, lowest priority, W5 restriction kept; SS conflict C8).
- **R8 springs and upthrusts ALREADY PLANNED (NIS-X02) vs LAB** (RESOLVED by this merge). the sweep flags are planned (SS-11); the volume-conditioned trades are LAB (T029 is itself a Phase 15 candidate).
- **R9 home of VSA-S09 absorption** (RESOLVED by this merge). one push event; bull branch in VWV-B01, bear branch in VWV-E01 rule B.
- **R10 W6-S15 "no earlier twin"** (RESOLVED by this merge). merged into VWV-E01 (T058) with its management arm.
- **R11 three phase/state definitions** (RESOLVED by this merge). WYK-S12 is the engine (VWV-Y01); the others are derived views.
- **R12 range object owner and verdict** (RESOLVED (with swing-structure)). the frozen range is SS-22 (ADOPT, W5-P03 defaults frozen, one implementation); the event-anchored Wyckoff bounds and the fallback box stay in VWV-Y01 (LAB / context).
- **R13 shared risk constants** (RESOLVED by this merge). buffer max(0.1 ATR, 2 ticks, spread) with a 0.2 ATR arm; rr_min 1.5 [1.0-3.0] with 2.0 an arm; 0.15 R generic floor and 0.125 R for wave entries.
- **R14 cards claimed by two families** (RESOLVED (with the other families)). this file defers each to the family that cites it as primary and keeps a cross-reference (see moved_to_other_families); every card moved to this family by them is present here.
