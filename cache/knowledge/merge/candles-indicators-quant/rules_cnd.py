"""Candlestick rules (Nison, with Bucek, Murphy/Morris, Weis and Bulkowski overlaps)."""
from common import (R, S, V, COST, COST_FULL, COST_NA, COST_FEATURE, COMP_STD, COMP_CANDLE, COMP_GATE, COMP_OVERLAY,
                    COMP_FEATURE, C_RAND, C_T162, RISK, RISK_FEATURE, RISK_EXIT)

SUB = "candlestick"
LEDGER = "L-CANDLE (BATCH-3's proposed T163; collides with BATCH-7's T163, renumber at integration)"
GUARD = ("Pattern bars are closed klines; reference scales (ATRr, BREF, VREF) use bars up to s-1 where s is the first "
         "pattern bar; context from bars before the pattern; HTF from its last closed bar; the pattern exists only at the "
         "close of its last bar t; confirmation bars are read only after they close.")
CND_COST = COST_FULL + (" Candle priors are lowest on 5m and 15m; the old BATCH-3 hurdle of about 15 bps per round trip is "
                        "superseded by CM-1 (about 35 bps on the median pair).")
EXIT_FIRST = " Bearish signals are tested first as exit overlays on a baseline long strategy, then as shorts only in MAJ_DN or at a MAJ_FLAT range high."

R("CIQ-CND-00", SUB, "Candle anatomy, size classes and pattern data hygiene",
  "Closed Binance futures klines (x = true, or REST bars whose closeTime has passed): O, H, L, C, V (base), Vq (quote), Vtb "
  "(taker-buy base); PRICE_FILTER tickSize.",
  "Price; ATR units; ratios of the median body.",
  "Per bar: R = H - L; B = |C - O|; U = H - max(O, C); D = min(O, C) - L; TOP = max(O, C); BOT = min(O, C); M = (O + C)/2; "
  "white if C > O, black if C < O; CLV = (C - L)/R. Reference scales from bars up to s-1: ATRr = Wilder ATR(14); BREF = median "
  "body of the 20 prior bars; VREF = median volume of the 20 prior bars (timeframes <= 1h: same hour-of-week median over the "
  "prior 8 weeks); RV = V/VREF. Size classes: DOJI if R > 0, B <= min(0.10 R, 0.25 BREF) and R >= 0.3 ATRr; SMALL if not DOJI "
  "and B <= 0.5 BREF; LONG if B >= 1.3 BREF and B >= 0.5 R; XLONG if B >= 2.0 BREF; NEARHI if H - C <= 0.15 R; NEARLO if "
  "C - L <= 0.15 R. Tolerances: EQ(x, y) if |x - y| <= max(2 ticks, 0.05 ATRr); eps_o = max(tick, 0.02 ATRr); buf = max(2 "
  "ticks, 0.2 ATRr). Shapes: UMBRELLA = D >= 2.0 B, U <= 0.10 R, D >= 0.55 R, R >= 0.75 ATRr, not DOJI; INV_UMBRELLA = U >= "
  "2.0 B, D <= 0.10 R, U >= 0.55 R, R >= 0.8 ATRr, not DOJI. Shaven-head / shaven-bottom flags replace the belt-hold rule. "
  "Detection is numeric only, never from chart images. Hygiene: a missing interval, an MI-Q05 gap, maintenance, a stitched "
  "roll or a delisting/relisting inside the pattern or its 20-bar reference window voids the pattern and puts the symbol in "
  "NO_TRADE for new entries until 50 clean bars exist (M§55). A zero-volume or zero-range bar voids every pattern and indicator "
  "window that touches it and blocks new entries on that symbol and timeframe until the window refills. Any literal window or "
  "|O_t - C_{t-1}| > 0.5 ATRr goes through the data check first (CIQ-CND-08).",
  GUARD,
  [S("NIS-C00", "primary"), S("NIS-S11", "merged", note="belt-hold reduced to the shaven-open flag"), S("M4-064"),
   S("W5-P04", "shared-reference", note="one bar-primitive implementation shared with VSA-P0"),
   S("VSA-P0", "shared-reference"), S("B4-R00", "merged", note="zero-trade bar marks the bar BAD"),
   S("W6-X04", "shared-reference")],
  "Feature (proposed MI-F15).",
  [V("TA-Lib-equivalent definitions", "reference definition set for every pattern", "NIS-C00"),
   V("hammer shadow ratio", "the only number Nison gives (2-3x the body)", "NIS-C00")],
  "ADOPT", "NIS-C00 ADOPT (strong). The zero-volume rule differed: BATCH-3's judge treated a zero-volume bar as a liquidity "
  "matter that voids only the patterns touching it, while B4-R00, VSA-P0 and W6-X04 make the bar BAD and the plan NO_TRADE. "
  "Resolved toward the stricter rule for new entries (it can only block). NIS-S11 (belt-hold) is KNOWLEDGE ONLY and lives here "
  "only as the shaven-open flag.", "strong", COMP_FEATURE, COST_FEATURE, RISK_FEATURE, "Phase 10 (proposed MI-F15); Phase 3 "
  "data quality (MI-Q02, MI-Q05).",
  ["UNRESOLVED (cross-family): a zero-range bar gives CLV = NULL in VSA-P0 but CLV = 0.5 in BATCH-7; candle rules treat it as "
   "void. One convention is needed from the volume-family owner.",
   "UNRESOLVED (cross-family): relative volume uses a 20-bar median here (NIS), a 30-bar mean with a 12-week hour-of-week "
   "factor in VSA-P0 / BATCH-6, and an 8-week hour-of-week median in B4-R03 / BATCH-7. Candle volume strata consume whichever "
   "the volume family freezes; until then VREF is a named variant."])

R("CIQ-CND-01", SUB, "Descriptive candle and bar flags (context only, never triggers)",
  "CIQ-CND-00 primitives and classes; EMA20; ATRr; RV.", "Flags and ratios.",
  "Published flags: WARN_UP/WARN_DN and TREND_NEUTRAL (a SMALL body after strong same-direction bars; three of the last five "
  "bars SMALL near the highs) [spinning top]; DOJI state with northern/southern side, near-doji acceptance under Nison's four "
  "tests and DOJI_RATE (doji ignored where common) [doji]; HIGH_WAVE, LONG_LEGGED_DOJI, RICKSHAW [high-wave]; body ratio "
  "B/BREF, body slope over 5 bars, SB_UP (bodies shrinking after a rise), GB_DN (black bodies growing in a fall), EXT_SCORE = "
  "(C - EMA20)/ATRr, RANGE_EXP = R/ATRr [body and extension]; UPR_k and shadow-cluster counts (tips within 0.25 ATRr), "
  "RISING_IN_AGONY, SUPPORT_FORMING [shadow clusters]; DECEL, FIRST_BLACK, FIRST_ST, FIRST_BREAK, EXTREME_EXT [exhaustion]; "
  "MOMENTUM_FADING (two or more long-then-small events in 10 bars) [failed follow-through]; INSIDE (range inside the prior "
  "range, kept apart from the body-based harami) [inside bar]; OUTSIDE_REVERSAL (new extreme and close beyond the prior close) "
  "and REVERSAL_SESSION (new move high and close below the prior close) [overlap flags so one event is not counted twice]; bar "
  "reversal detectors from Bulkowski's index (pivot-point, closing-price, open-close and hook reversals, Shark-32 = two "
  "consecutive inside bars, SPIKE = H_t >= max(H over t-5..t-1) + 1.5 ATR or the low mirror, WIDE_RANGE = R >= 2 ATR closing in "
  "the extreme 25% against the prior move). Blow-off and climax labels exist only in research data, after the event. A flag "
  "may tighten a stop only after an overlay test and may boost a pattern score only after measured lift.",
  GUARD,
  [S("NIS-S01", "primary"), S("NIS-S02", "primary"), S("NIS-S04", "primary"), S("NIS-S12", "primary"), S("NIS-F01"),
   S("NIS-F02"), S("NIS-D07"), S("NIS-D11"), S("NIS-D12"), S("B4-R15"), S("B8-R53"), S("W5-R13")],
  "Feature (proposed MI-F15).",
  [V("Hikkake", "inside bar plus false break, one counted variant in the FAILED_BREAKOUT family", "NIS-D07",
     "cross-family arm"),
   V("doji top-vs-bottom asymmetry", "counted stratum", "NIS-S02", "stratum"),
   V("high-wave entry block", "block new same-direction entries for a few bars", "NIS-S04", "off until tested")],
  "ADOPT", "Nison's flags are ADOPT; B4-R15 is ALREADY PLANNED (Nison/VSA module), B8-R53 and W5-R13 KNOWLEDGE ONLY. All "
  "agree the detectors are features, never entries; computing them is a measurement, so ADOPT. Thresholds are reconciled to "
  "the BATCH-3 definitions.", "weak",
  COMP_FEATURE + ["redundancy check against MI-F01 momentum, T074 entropy and bandwidth"], COST_FEATURE, RISK_FEATURE,
  "Phase 10 (proposed MI-F15).",
  ["Overlaps mom_exh, T074 and MI-F01; de-duplicate before showing to the brains."])

R("CIQ-CND-02", SUB, "Key reversal / outside reversal bar as one counted candle setting",
  "Two closed bars a = t-1, b = t; ATR; prior 10 highs or lows; trend state.", "Price; ATR.",
  "Bullish key reversal: L_b < L_a and C_b > H_a (Weis C4); stop below L_b - buf; entry at the next open per the candle action "
  "mapping (CIQ-CND-04). Bearish mirror. Murphy's 24/7 restatement: TOP_REV_t = H_t >= max(H over t-10..t-1) and C_t < C_{t-1} "
  "(replaces 'opens at a new high'); OUTSIDE_t = H_t > H_{t-1} and L_t < L_{t-1}; strong if R/ATR >= 1.5 and RV >= 2. Weekly "
  "and monthly versions on closed 1w/1M bars outrank daily ones. Default use is exit or context; the C4 entry is one setting.",
  GUARD,
  [S("W5-R13", "primary", note="only C4 is tested"), S("B4-R15"), S("NIS-D11"), S("B8-R53")], LEDGER,
  [V("C4 key reversal", "L_b < L_a and C_b > H_a", "W5-R13"),
   V("TOP_REV / OUTSIDE strong", "R/ATR >= 1.5 and RV >= 2", "B4-R15")],
  "STRATEGY-LAB CANDIDATE", "W5-R13 is KNOWLEDGE ONLY except its C4 case, which BATCH-5 sends to the candle ledger as one "
  "setting; B4-R15 ALREADY PLANNED as exit or context; B8-R53 KNOWLEDGE ONLY; NIS-D11 ADOPT as a flag. The only tradable part "
  "is the single C4 setting, so the canonical verdict is STRATEGY-LAB CANDIDATE for that setting and ADOPT for the flags "
  "(CIQ-CND-01).", "weak", COMP_CANDLE, CND_COST, RISK, "Phase 15 (candle ledger, low priority).",
  ["Marshall, Young & Rose 2006 found bar and candle signals of no value; UTC-offset test mandatory."])

R("CIQ-CND-03", SUB, "Close-push guard (night and morning attacks): detection only",
  "Recorded aggTrades (D19 extension); 1s sub-bars where the interval is served; bar boundaries (00:00 UTC, hourly, funding).",
  "Share of bar volume and price move in the final seconds.",
  "Flag CLOSE_PUSH when an abnormal share of a bar's volume and price move came in its final seconds, especially at 00:00 UTC, "
  "hourly and funding boundaries. A pattern whose defining close sits on a flagged bar needs one more confirming close. Report "
  "flag and false-positive rates before the guard changes any decision. The bot never places orders to move a close "
  "(REJECT-MANIPULATION).",
  "Uses trades inside the closed bar only.", [S("NIS-C09", "primary")], "Feature (proposed MI-F15).", [],
  "ADOPT", "Single source, ADOPT (detection only).", "weak", COMP_FEATURE, COST_FEATURE,
  "Detection only; it can only delay an entry.", "Phase 10 after the D19 aggTrade extension.",
  ["Thresholds untested; needs the D19 aggTrade recording."])

R("CIQ-CND-04", SUB, "Candle context gate and action mapping (with-trend opens, counter-trend reduce only)",
  "CTX, EXT, RANGE and MAJ labels (CIQ-REG-03 arms A1-A3); open positions; pending plans.", "Labels.",
  "CTX_DN(s): (C[s-1] - C[s-8])/ATRr <= -1.0 and C[s-1] < EMA20[s-1]; CTX_UP mirrors. EXT_UP(s): CTX_UP and at least one of "
  "RSI14 >= 70, (C[s-1] - EMA20)/ATRr >= 2, or the pattern high >= the 50-bar high (EXT_DN mirrors). RANGE(s): ER_20 < 0.30 "
  "and neither CTX; a reversal counts in a range only at an edge (pattern high within 0.25 ATRr of the 50-bar high for tops; "
  "mirror). MAJ from the higher timeframe (15m->4h, 1h->4h, 4h->1d, 1d->1w): MAJ_UP if C_htf > EMA50_htf and EMA50_htf rising "
  "over 3 HTF bars; MAJ_DN mirrors; else MAJ_FLAT. Action: a with-trend pattern may OPEN (bullish in MAJ_UP after CTX_DN; "
  "bearish in MAJ_DN after CTX_UP); in MAJ_FLAT a pattern may open only at a RANGE edge; a counter-trend pattern may only "
  "REDUCE, EXIT or TIGHTEN an opposite position and cancel same-side pending plans. A pattern failing its gate is discarded, "
  "never relabelled. 'Reversal' success is trend change against matched controls (TC_h lift), never a raw hit rate; rules that "
  "open positions also need the tradable label. Morris's precondition (C > SMA10 rising over 3 bars) is a counted context arm.",
  GUARD,
  [S("NIS-C01", "primary"), S("NIS-C02", "primary"), S("NIS-CAUT-01"), S("B4-R39", "merged", note="trend precondition")],
  LEDGER + " (context arms T1-T4 and the ungated arm are counted there)",
  [V("T1 primary", "8-bar ATR move plus EMA20 side", "NIS-C01"), V("T2", "two falling confirmed pivot highs and lows, k = 3",
   "NIS-C01"), V("T3", "EMA20 slope over 5 bars < 0", "NIS-C01"), V("T4 Caginalp-Laurent", "3-bar MA of closes falling "
   "over 6 bars, at most one violation", "NIS-C01"), V("Morris SMA10", "C > SMA10 and SMA10 rising 3 bars", "B4-R39"),
   V("ungated", "no context gate", "NIS-C04", "comparator arm")],
  "ADOPT", "BATCH-3 judge ADOPT vs skeptic ALREADY PLANNED for C01, settled ADOPT (anchoring at the bar before the pattern and "
  "the extension gate only remove signals). C02 and CAUT-01 ADOPT. No later batch disagrees.", "moderate",
  COMP_GATE + ["lift over matched controls (TC_h); 'trend change, sideways included' succeeds about half the time by chance"],
  COST_NA, "Counter-trend candle signals may only reduce, exit or tighten; never open against the HTF trend; never raise size.",
  "Phases 10/11 plan validator; Phases 12/15 labels.")

R("CIQ-CND-05", SUB, "Candle signal timing, entry modes and stops",
  "Pattern completion bar t; defended extreme X_p; ATRr; buf; 1m sub-bars for intrabar order.", "Price; ATR.",
  "A pattern exists only at the close of its last bar t. Mode A (default): price-capped IOC at the open of t+1 (backtest: O[t+1] "
  "plus slippage and 100-500 ms latency). Mode B (retracement): limit at X_p + f_b (C_t - X_p), f_b = 0.5 (arms 0.25, 0.75), "
  "valid 3 bars, filled only when a later bar trades through by at least one tick, cancelled by the engine after 3 bars (GTX "
  "cannot be GTD); an unfilled signal is a counted missed trade with its mode-A counterfactual logged. Mode C (confirmation): "
  "wait for the rule's confirming close, then as mode A. Thesis invalidation: a close beyond X_p, exited at the next open. Hard "
  "exchange-side STOP_MARKET on MARK_PRICE at X_p - side x buf; never widened. Candle-derived levels change state only on closes "
  "(owned by the levels family), and the exchange hard stop takes priority over close-based invalidation.",
  GUARD,
  [S("NIS-C03", "primary")], LEDGER + " (modes B and C are counted arms)",
  [V("mode B", "f_b 0.25 / 0.5 / 0.75, 3 bars", "NIS-C03"), V("mode C", "confirming close", "NIS-C03")],
  "ALREADY PLANNED", "Single source, ALREADY PLANNED (LR 6.1/6.4, T012, T039, M§24, Phase 4 sizing). Modes B and C are new "
  "grammar primitives needing a human-approved release.", "strong", ["mode A vs mode B vs mode C on the same signals"],
  CND_COST, RISK, "LR 6.1 grammar release; Phase 12.",
  ["Mode-B limits fill most often when the pattern is failing; report fill rate and missed-move cost."])

R("CIQ-CND-06", SUB, "Candle entry vetoes and exit-only targets",
  "Entry price, stop, nearest opposing level (from the levels family), ATRr, recently broken levels.", "R multiples; ATR.",
  "Refuse an OPEN if reward to the nearest opposing level is below 1.5 x the stop distance; if the stop distance exceeds "
  "2 ATRr; if the entry lies within 0.5 ATRr of an opposing level; or if an unbroken opposite window/zone, or a level broken in "
  "the last 20 bars, lies within 1 ATRr in the trade direction. Vetoes never block exits. Log the veto rate and the "
  "counterfactual outcome of vetoed signals. Targets never come from a candle pattern: they come from the next opposing level "
  "or a measured move and are exit-only; a target never opens a counter-position; take-profit limits are placed in front of the "
  "level and fill only on trade-through. For pure pattern evaluation: fixed 1, 1.5, 2 and 3R targets plus a 10-bar time stop, "
  "and the Caginalp-Laurent exit arm (close one third at each of the opens after t+1, t+2, t+3).",
  GUARD,
  [S("NIS-C07", "primary"), S("NIS-M05", "primary"), S("B8-R06", "shared-reference", note="same idea for chart patterns: "
   "feasibility gate, skip a trade whose stop is too wide")], LEDGER + " (veto keys and scale-out levels are counted trials)",
  [V("rr_min", "1.5", "NIS-C07"), V("sd_max", "2 ATRr", "NIS-C07"), V("k_loc", "0.5 ATRr", "NIS-C07"),
   V("CL-exit arm", "one third at each of three opens", "NIS-C04, Lu, Chen & Hsu 2015"),
   V("vetoed-to-retest", "a vetoed signal converts into a mode-B retest plan", "NIS-C07", "separate counted arm")],
  "ADOPT", "NIS-C07 and NIS-M05 ADOPT; consistent with B8-R06 (ADOPT for chart patterns) and B4-R42's net R:R gate. The veto "
  "keys are Lab or Opportunity policy, not new user limits.", "moderate", COMP_GATE, COST_NA,
  "Vetoes and exit-only targets can only block or close; they never open, never set size, never become user limits.",
  "Phase 10 Opportunity vetoes; Phase 15 spec gate.",
  ["A dense level memory could veto almost everything: measure the veto rate first."])

R("CIQ-CND-07", SUB, "Candle-family test protocol additions",
  "Candle events at completion bars; matched controls; BTC and equal-weight universe returns.", "r_h in ATRr; lift; n_eff.",
  "On top of CIQ-VAL-01..08: (1) known-null canary first; measure the gap distribution (CIQ-CND-08) before any star or window "
  "test. (2) Timeframes 1h, 4h, 1d first, 15m after, 5m only for intraday checks; each family x timeframe is a separate "
  "hypothesis. (3) Stage 1 event study at each completion bar: r_h = side (C[t+h] - C[t])/ATRr for h in {1, 3, 5, 10, 20}, raw "
  "and as excess over BTC and over an equal-weight universe; labels TC_h and a triple barrier (+1 or +2 ATRr before the stop "
  "within 20 bars); baselines matched controls, random bars and a label-permutation null; lift with Wilson intervals by year, "
  "family and bull/bear regime. (4) Stage 2 strategy with all costs and vetoes: net expectancy in R with a stationary-block "
  "bootstrap 95% interval, PF, hit rate, MAE/MFE, holding time, trades per month, max drawdown, cost share and break-even cost. "
  "(5) n_eff >= 300 per family x timeframe (timestamp-clustered). (6) Reference arms: TA-Lib-equivalent definitions and the "
  "Caginalp-Laurent definitions. (7) Two-sided reporting. (8) Promotion also needs lift over matched controls, sign stability "
  "across bar anchors and a positive market-adjusted result; the rule is used only in the families where it passed; PAPER for "
  "at least 60 days or 100 signals with realised costs (subject to LR 8.3 / M§77).",
  GUARD, [S("NIS-C04", "primary")], LEDGER, [],
  "ADOPT", "Single source, ADOPT with the skeptic's additions (timestamp-clustered n_eff, market-adjusted returns, regime "
  "split, holding-rule arms, two-sided reporting, TA-Lib reference arm, break-even cost).", "strong",
  ["defines the candle comparators (see COMP_CANDLE)"], CND_COST, RISK_FEATURE, "Phases 12/15.")

R("CIQ-CND-08", SUB, "24/7 gap translation and the count-only registry of gap patterns",
  "Closed klines; |O_t - C_{t-1}|; L_t > H_{t-1} or H_t < L_{t-1}; aggTrades or REST for the data check; MI-Q02/MI-Q05 flags.",
  "Counts per family, timeframe and year; gap size in ATRr and ticks.",
  "A continuous Binance kline opens at the first trade after the previous close, so windows, star body gaps and 'opens beyond "
  "the prior high/low' almost never happen. Every literal gap is first classified by cause: a data fault (maintenance, outage, "
  "roll, stitched contract) means NO_TRADE and resync (M§55), never a signal. Count, never trade, the patterns that need a true "
  "gap (abandoned baby, island and long-island reversals, tasuki gaps, separating lines, counterattack lines, upside-gap two "
  "crows, side-by-side white lines, breakaway and island gap statistics, tri-star and the rest of NIS-NA01). Reopen a pattern "
  "only with >= 300 data-checked occurrences in one family x timeframe (B4-R16 asks for >= 30 real events before a Lab test; "
  "the stricter floor applies). Translated patterns (dark cloud, piercing, stars) are always reported as our hypotheses, never "
  "as Nison's patterns. Counts go to data-quality reports, not to the brains.",
  "Classification uses data available at the bar plus the delayed data check; a pattern never fires before its check passes.",
  [S("NIS-C06", "primary"), S("NIS-NA01", "primary"), S("B4-R16"), S("B8-R48"), S("NIS-T06", "merged", note="tri-star: count only")],
  "Registry (no ledger); patterns listed are not tradable.",
  [V("literal-window floor", ">= 300 data-checked windows per family x timeframe", "NIS-NA01, NIS-W01"),
   V("real-gap floor", ">= 30 real events before a Lab test", "B4-R16", "superseded by the stricter floor")],
  "ADOPT", "NIS-C06 ADOPT and NIS-NA01 ADOPT (registry; every listed pattern REJECT: judge REJECT vs skeptic ADOPT, both held); "
  "B4-R16 KNOWLEDGE ONLY; B8-R48 REJECT (gap statistics do not port); NIS-T06 KNOWLEDGE ONLY (tri-star single-source). "
  "Canonical: the registry and data check are ADOPT; every gap pattern stays REJECT as a trading rule.", "strong",
  COMP_FEATURE, COST_NA, "Count-only; gaps are data events (NO_TRADE), never signals.", "Phase 3/10 data quality; Phase 12 "
  "descriptive pre-step.",
  ["TradFi perpetuals with session breaks are the only place literal gaps may reach the floor (UNVERIFIED); INSUFFICIENT DATA "
   "until about 2 years of history exist."])

R("CIQ-CND-09", SUB, "Counterattack-line substitute (intrabar early-excursion version)",
  "1m sub-bars inside a bar.", "n/a", "The literal pattern needs an opening gap and cannot occur on continuous bars; the "
  "intrabar substitute is our own invention with a very low prior. Rejected; the literal form is counted under CIQ-CND-08; the "
  "early-excursion timing survives only as a strength feature for umbrella and star rules.",
  GUARD, [S("NIS-D09", "primary")], "None.", [], "REJECT",
  "BATCH-3 judge LAB (Tier 3) vs skeptic REJECT; settled REJECT (impossible literally; substitute is ours; Nison ranks the "
  "original weak).", "strong", ["Not applicable."], COST_NA, "Never traded.", "None.")

R("CIQ-CND-10", SUB, "Separating-lines substitute",
  "Two bars.", "n/a", "The literal pattern needs a gap open at the prior open and cannot occur on continuous bars; the "
  "substitute overlaps the bullish engulfing and Nison's own example failed at resistance. Rejected; the literal form is "
  "counted under CIQ-CND-08.", GUARD, [S("NIS-D10", "primary")], "None.", [], "REJECT",
  "Single source, REJECT.", "strong", ["Not applicable."], COST_NA, "Never traded.", "None.")

R("CIQ-CND-11", SUB, "Dumpling-top and frypan-bottom substitute",
  "Rounded consolidation plus a window.", "n/a", "The substitute is ours, subjective and duplicates the box breakout (owned by "
  "the chart-pattern family); the literal window form is counted under CIQ-CND-08. Rejected.", GUARD,
  [S("NIS-T10", "primary")], "None.", [], "REJECT", "BATCH-3 judge LAB (only as a filter on M01 after M01 passes) vs skeptic "
  "REJECT; settled REJECT.", "moderate", ["Not applicable."], COST_NA, "Never traded.", "None.")

R("CIQ-CND-12", SUB, "Umbrella line: hammer and hanging man (with the dragonfly arm)",
  "CIQ-CND-00 shapes; CTX_DN, EXT_UP, MAJ (CIQ-CND-04); RV; support zones with CONV (levels family); next 1-2 closes.",
  "Price; ATRr; R.",
  "HAMMER(t) = UMBRELLA(t) and CTX_DN(s = t); colour ignored (white is a stratum). Primary: no confirmation, mode A at the open "
  "of t+1; long only in MAJ_UP after a pullback or at a MAJ_FLAT range low; vetoes apply. Stop L_t - buf; invalidation close < "
  "L_t; expiry 5 bars. Window precedence: if bar t opened a falling window/zone, or an unbroken one lies within 1 ATRr above, "
  "require a close above its top first. HANGMAN(t) = UMBRELLA(t) and EXT_UP(t). Confirmed arm (primary): some j in 1..2 with "
  "C[t+j] < BOT_t and no earlier close > H_t, act at the next open; unconfirmed arm: act at the open of t+1; the 'lower open' "
  "branch is dropped. If an unbroken rising window/zone lies within 1.5 ATRr below, require a close under its bottom first. "
  "Short stop H_t + buf; invalidation close > H_t." + EXIT_FIRST,
  GUARD,
  [S("NIS-S07", "primary"), S("NIS-S08", "primary"), S("NIS-S06", "arm"), S("NIS-V02", "arm"),
   S("BUC-13", "rejected-arm"), S("BUC-14", "negative-prior"), S("NIS-LIT-03", "prior")], LEDGER,
  [V("hammer confirmation", "C[t+1] > C_t", "NIS-S07"),
   V("hammer mode B", "limit at L + 0.25 to 0.5 (BOT - L) for 3 bars", "NIS-S07"),
   V("V02 volume switch", "RV >= 2.0 -> mode A, else mode B; skip when (C - L)/ATRr > 2.5 and RV < 2", "NIS-V02"),
   V("shadow ratio", "1.5, 2, 3", "NIS-S07"),
   V("dragonfly doji", "DOJI, U <= 0.1R, D >= 0.67R, R >= 1.0 ATRr, only with L_t within 0.25 ATRr of a CONV >= 1 support zone",
     "NIS-S06"),
   V("hanging man unconfirmed", "TA-Lib form reported bearish by Moser & Brauneis 2026", "NIS-S08"),
   V("Morris oscillator filter", "bullish only if slow D14 < 20 (RSI < 30, CCI < -100 alternatives)", "B4-R39 via CIQ-CND-26"),
   V("TA-Lib CDLHAMMER / CDLHANGINGMAN", "reference", "NIS-C04", "reference arm"),
   V("Bucek 1:1 target", "hammer / shooting star with a 1:1 target, entry timing unspecified", "BUC-13", "rejected arm")],
  "STRATEGY-LAB CANDIDATE", "NIS-S07/S08/S06/V02 LAB (Tier A); BUC-13 REJECT applies to Bucek's 1:1-target specification, whose "
  "results (BUC-14, thousands of fee-free trades) behaved like coin flips and are the negative prior. Both hold; the hammer is "
  "low priority within Tier A. The hanging man has the one positive crypto lead (Moser & Brauneis 2026, abstract only, spot).",
  "weak (positive claims); moderate negative prior (BUC-14)", COMP_CANDLE, CND_COST,
  RISK + " Long shadows push stops past the 2 ATRr veto.", "Phase 15 Tier A (candle ledger).",
  ["Hanging-man events cluster in bull runs: market-adjusted returns and a regime split are mandatory."])

R("CIQ-CND-13", SUB, "Inverted umbrella: shooting star and inverted hammer (with the gravestone arm)",
  "CIQ-CND-00 shapes; CTX_UP / CTX_DN; MAJ; resistance zones; next 1-2 closes.", "Price; ATRr; R.",
  "SSTAR(t) = INV_UMBRELLA(t) and CTX_UP; no body-gap clause. Primary use: exit overlay that tightens a long's stop to L_t - buf "
  "or reduces it by 50% at the next open. Short arm: C[t+1] < BOT_t within 1-2 bars, in MAJ_DN or at a range high; stop H_t + "
  "buf; invalidation close > H_t (for repeated stars, above their highest high). INVHAM(t) = INV_UMBRELLA(t) and CTX_DN; "
  "confirmation C[t+1] > TOP_t required (arms: within 2 bars; weaker C[t+1] > C_t); the 'higher open' branch is dropped; entry "
  "mode A at the open after the confirming bar per the action mapping; X_p = min(L_t, L of the confirming bar); stop X_p - buf.",
  GUARD,
  [S("NIS-S09", "primary"), S("NIS-S10", "primary"), S("NIS-S05", "arm"), S("BUC-13", "rejected-arm")], LEDGER,
  [V("gravestone doji", "DOJI, D <= 0.1R, U >= 0.67R, R >= 1.0 ATRr, CTX_UP; trigger C[t+1] < C_t and, if H_t poked through a "
     "known resistance zone, a close back below it", "NIS-S05"),
   V("shadow ratio", "1.5, 2, 3", "NIS-S09"),
   V("cluster stratum", "single star vs CS >= 3 rejections within 0.25 ATRr", "NIS-S09", "stratum"),
   V("inverted hammer at support", "CONV >= 1 vs away", "NIS-S10", "stratum"),
   V("TA-Lib CDLSHOOTINGSTAR / CDLINVERTEDHAMMER", "reference", "NIS-C04", "reference arm"),
   V("Bucek shooting star 1:1", "1:1 target", "BUC-13", "rejected arm")],
  "STRATEGY-LAB CANDIDATE", "NIS-S09/S10/S05 LAB (Tier A); BUC-13 REJECT (1:1 specification) holds as before.", "weak",
  COMP_CANDLE + COMP_OVERLAY[:2], CND_COST, RISK, "Phase 15 Tier A.")

R("CIQ-CND-14", SUB, "Engulfing pattern (bullish and bearish, with three-outside arms)",
  "Bars t-1, t; CIQ-CND-00 classes; CTX; MAJ; RV.", "Price; ATRr; R.",
  "Bullish: bar t-1 black (or DOJI), bar t white; O_t <= C[t-1] + eps_o and C_t >= O[t-1], at least one strict; B_t >= 1.3 BREF; "
  "CTX_DN(s = t-1); if bar t-1 is a DOJI, bar t must be XLONG and the context EXT_DN. Sp = min(L[t-1], L_t); entry mode A; long "
  "only per the action mapping; stop Sp - buf; invalidation close < Sp; expiry 5 bars. Bearish mirrors (O_t >= C[t-1] - eps_o, "
  "C_t <= O[t-1], CTX_UP; a black bar wrapping a white one after a decline does not qualify); Rs = max(H[t-1], H_t) judged on "
  "closes; stop Rs + buf." + EXIT_FIRST + " On 24/7 bars the operative condition reduces to 'a white bar closing above the prior "
  "black bar's open', which is common: selectivity comes from context.",
  GUARD, [S("NIS-D01", "primary"), S("NIS-D02", "primary"), S("NIS-D11", "shared-reference", note="overlap flag")], LEDGER,
  [V("three outside up/down", "bar t+1 closes beyond C_t; enter next open", "NIS-D01, NIS-D02"),
   V("mode B toward Sp", "retracement entry", "NIS-D01"), V("CL exit vs fixed horizon", "holding-rule arms", "NIS-C04"),
   V("strata", "B_t/B[t-1], number of bodies engulfed, V_t/V[t-1] > 1, outside-reversal flag, CONV", "NIS-D01", "stratum"),
   V("TA-Lib CDLENGULFING / CDL3OUTSIDE", "reference", "NIS-C04", "reference arm"),
   V("Cohen 2021 strength threshold", "0.9% in-sample threshold", "NIS-D01", "not adopted")],
  "STRATEGY-LAB CANDIDATE", "Both LAB (Tier A); no batch disagrees. Bulkowski: bearish engulfing reverses often but ranks 91st "
  "of 103 on follow-through (prior only).", "weak", COMP_CANDLE, CND_COST, RISK, "Phase 15 Tier A.",
  ["Report the failed-pattern rate (a close above Rs within 20 bars) for the bearish side."])

R("CIQ-CND-15", SUB, "Harami and harami cross (with three-inside arms)",
  "Bars t-1 (mother), t; CTX; MAJ; open positions.", "Price; ATRr.",
  "Mother LONG with B[t-1] >= 1.5 BREF; body inside body: TOP_t <= TOP[t-1] and BOT_t >= BOT[t-1]; B_t <= 0.5 B[t-1]; "
  "HARAMI_CROSS when bar t is a DOJI. Bearish: white mother in CTX_UP(s = t-1); bullish: black mother in CTX_DN. Primary label: "
  "TC_5 lift over matched controls. Overlay arm: against an open position, reduce 50% and tighten its stop just beyond the "
  "pair's extreme. Directional arm: three inside up = bullish harami plus bar t+1 white closing above O[t-1] (down mirrors); "
  "enter mode A at the next open per the action mapping; X_p = the three bars' extreme. Report harami and cross, tops and "
  "bottoms apart, two-sided. On 24/7 bars a contained body is almost always opposite-coloured or a doji: record the colour.",
  GUARD, [S("NIS-D06", "primary"), S("NIS-D07", "arm", note="range-based inside bar")], LEDGER,
  [V("three inside up/down", "confirmation bar", "NIS-D06"), V("inside bar (range-based)", "D07 flag as an arm", "NIS-D07"),
   V("TA-Lib CDLHARAMI / CDLHARAMICROSS / CDL3INSIDE", "reference", "NIS-C04", "reference arm")],
  "STRATEGY-LAB CANDIDATE", "LAB (Tier A); the crypto lead (Moser & Brauneis 2026: bullish harami and Hikkake followed by gains, "
  "bearish harami by declines; abstract only, spot, 36 venues) is a prior to test, not to import.", "weak", COMP_CANDLE,
  CND_COST, RISK, "Phase 15 Tier A.")

R("CIQ-CND-16", SUB, "Penetration two-bar patterns: dark-cloud cover and piercing (24/7 translations)",
  "Bars 1, 2; CTX; MAJ; RV; 1m sub-bars for first-quarter volume.", "Penetration p (fraction of bar-1 body); price; ATRr.",
  "Dark cloud: bar 1 white LONG; bar 2 black; NEWHI: H2 > H1 + tick (replaces Nison's open above the prior high); p = (C1 - C2)/"
  "(C1 - O1) > 0.5 and C2 > O1 (else it is a bearish engulfing); CTX_UP or a range high; Rs = max(H1, H2); invalidation close > "
  "Rs; action per the mapping; mode A or a counted mode-B sell limit at C2 + 0.5 (Rs - C2) for 3 bars. Piercing mirrors: bar 1 "
  "black LONG; bar 2 white; NEWLO: L2 < L1 - tick; p = (C2 - C1)/(O1 - C1) > 0.5 strictly and C2 < O1; CTX_DN; Sp = min(L1, L2). "
  "Run only after the CIQ-CND-08 count of how often H2 > H1 occurs. Report by penetration tercile, which absorbs Nison's "
  "on-neck, in-neck and thrusting lines. Always reported as our translation, never as Nison's pattern.",
  GUARD, [S("NIS-D03", "primary"), S("NIS-D04", "primary"), S("NIS-D05", "stratum")], LEDGER,
  [V("DC0 / PP0", "no new-high (new-low) requirement; Nison's 'open above the prior close' allowance", "NIS-D03, NIS-D04"),
   V("shallow arm", "0.3 < p <= 0.5 with confirmation C3 beyond C2 within 2 bars", "NIS-D03, NIS-D04"),
   V("PV arm", "0.3 < p <= 0.5 accepted only if bar 2 is the first white bar of the prior 8 or L2 is on a CONV >= 1 zone",
     "NIS-D04"),
   V("p grid", "0.3-0.7", "NIS-D03"),
   V("neck classes", "on-neck, in-neck, thrusting as penetration strata", "NIS-D05", "stratum (KNOWLEDGE ONLY as a rule)")],
  "STRATEGY-LAB CANDIDATE", "D03/D04 LAB (moved from the judge's Tier 1 to Tier B by the skeptic's literature order); D05 is "
  "KNOWLEDGE ONLY because the book contradicts itself (judge LAB vs skeptic KO, settled KO) and survives only as a stratum.",
  "weak", COMP_CANDLE, CND_COST, RISK, "Phase 15 Tier B.")

R("CIQ-CND-17", SUB, "Morning and evening stars (24/7 translations, doji-star classes)",
  "Bars t-2, t-1, t; CTX; MAJ; RV.", "Price; ATRr.",
  "Morning star: bar t-2 black LONG; bar t-1 SMALL or DOJI (B <= 0.5 BREF or <= 0.3 B[t-2]) with TOP[t-1] <= C[t-2] + eps_o "
  "(touching allowed); bar t white with C_t >= M[t-2]; CTX_DN(s = t-2). MORNING DOJI STAR (bar t-1 a DOJI) is a separate class. "
  "Sp = min(L of the three bars); invalidation close < Sp; long only per the action mapping; vetoes apply (late completion). "
  "Evening star mirrors (bar t-1 BOT >= C[t-2] - eps_o; bar t black with C_t <= M[t-2]; CTX_UP); Rs = max(H of the three bars) "
  "judged on closes; stop Rs + buf." + EXIT_FIRST + " On 24/7 bars the middle candle must be black or near-doji; the ideal "
  "'no bodies touching' form cannot occur. Reported as our translation, not Nison's pattern.",
  GUARD, [S("NIS-T01", "primary"), S("NIS-T02", "primary")], LEDGER,
  [V("strict star", "TOP[t-1] < C[t-2] - tick", "NIS-T01"), V("penetration", "0.3 / 0.7", "NIS-T01"),
   V("mode B toward Sp", "retracement", "NIS-T01"), V("CL exit vs fixed horizon", "holding rule", "NIS-C04"),
   V("strata", "RV_t/RV[t-2] > 1; close back above a support broken in the last 10 bars; middle bar also a hammer / hanging man / "
     "shooting star / high-wave; within 0.25 ATRr of a round number; at a measured target; CONV", "NIS-T01, NIS-T02", "stratum"),
   V("TA-Lib CDLMORNINGSTAR / CDLEVENINGSTAR and doji forms; Caginalp-Laurent definitions", "reference", "NIS-C04",
     "reference arm")],
  "STRATEGY-LAB CANDIDATE", "Both LAB (Tier A); confirmed three-bar patterns with short holds are where the positive "
  "literature clusters (Caginalp & Laurent 1998; Lu, Chen & Hsu 2015), on stocks with real gaps.", "weak", COMP_CANDLE,
  CND_COST, RISK, "Phase 15 Tier A.",
  ["Also report how often later rallies stall within 0.25 ATRr of Rs against matched levels."])

R("CIQ-CND-18", SUB, "Three-bar runs: three black crows and three white soldiers",
  "Bars t-2..t; CTX/EXT; 20-bar range/ATRr percentile; confirmed bullish reversal bars.", "Price; ATRr.",
  "Crows: bars t-2..t black with strictly falling closes, each NEARLO and B >= 0.8 BREF, each O_j <= O[j-1] and O_j >= C[j-1] - "
  "eps_o (automatic on 24/7 bars), EXT_UP(s = t-2); short on 4h and 1d only, exit overlay below; stop above O[t-2] + buf; "
  "invalidation close > O[t-2]; log the share of the prior swing already spent. Soldiers: bars t-2..t white with strictly rising "
  "closes, each NEARHI, B >= 0.8 BREF, O_j >= BOT[j-1] - eps_o; context CTX_DN(s = t-2) or the 20-bar range/ATRr in the bottom "
  "30% of its own history. Primary soldier plan: buy zone [O[t-2], C[t-1]] valid 20 bars, triggered by a confirmed bullish "
  "reversal bar (hammer, bullish engulfing, piercing or morning star) whose low lies in the zone; stop L[t-2] - buf; "
  "invalidation close < O[t-2].",
  GUARD, [S("NIS-T03", "primary"), S("NIS-T04", "primary")], LEDGER,
  [V("Caginalp-Laurent definitions", "each open inside the prior day's range, no length rule", "NIS-T03, NIS-T04",
     "reference arm"),
   V("soldiers at completion", "entry at completion, refused if (C_t - O[t-2])/ATRr > 3", "NIS-T04")],
  "STRATEGY-LAB CANDIDATE", "Both LAB (Tier B). Very late signals; the soldiers' support comes from a bull-market sample with "
  "survivorship.", "weak", COMP_CANDLE, CND_COST, RISK, "Phase 15 Tier B.")

R("CIQ-CND-19", SUB, "Advance block and stalled pattern: exit-only overlay on longs",
  "Three white bars with rising closes in CTX_UP; an open long.", "Price; body ratios.",
  "ADVANCE_BLOCK: B3 < B2 < B1, or U/R >= 0.3 on bars 2 and 3. STALLED: bars 1-2 white LONG with C2 > C1; bar 3 white with "
  "B3 <= 0.4 B2 and O3 >= C2 - 0.25 B2. Action on an open long: tighten the stop to min(L[t-1], L_t) - buf and/or reduce by "
  "25-50%. Never a short.",
  GUARD, [S("NIS-T05", "primary")], LEDGER, [V("reduce size", "25% or 50%", "NIS-T05")],
  "STRATEGY-LAB CANDIDATE", "Single source, LAB (Tier B overlay).", "weak", COMP_OVERLAY, CND_COST + " Tightening adds "
  "turnover and whipsaw cost.", RISK_EXIT, "Phase 15 Tier B overlay.")

R("CIQ-CND-20", SUB, "Doji after a tall white candle or at a new high close",
  "DOJI(t) in CTX_UP; bar t-1; last 3 bars; 20-bar highest close.", "Price; ATRr.",
  "DOJI(t) in CTX_UP, and bar t-1 LONG white with NEARHI, or at least 2 of the last 3 bars LONG white. Rz = max(H[t-1], H_t) "
  "judged on closes. If C_t is the highest close of the prior 20 bars, require C[t+j] < C_t for some j in 1..2, else the setup "
  "expires. In MAJ_UP reduce or exit longs; in MAJ_DN, or MAJ_FLAT at a range high, short in mode A with stop Rz + buf; "
  "invalidation close > Rz.",
  GUARD, [S("NIS-S03", "primary")], LEDGER,
  [V("new-high-close confirmation", "with and without", "NIS-S03"), V("action", "REDUCE vs OPEN_SHORT", "NIS-S03")],
  "STRATEGY-LAB CANDIDATE", "Single source, LAB (Tier B); three charts; general doji results are negative.", "weak",
  COMP_CANDLE + COMP_OVERLAY[:2], CND_COST, RISK, "Phase 15 Tier B.")

R("CIQ-CND-21", SUB, "Rising and falling three methods",
  "Bar 1, 2-5 middle bars, final bar; CTX_UP or RANGE; volumes.", "Price; body ratios.",
  "Rising: bar 1 white with B1 >= 1.5 BREF in CTX_UP or RANGE; 2-5 middle bars with B <= 0.5 B1 and bodies inside [L1, H1]; final "
  "bar white with C > C1 and C > the highest high of the middle bars. Entry mode A; stop L1 - buf; invalidation close < L1; vetoes "
  "apply. Falling mirrors with stop H1 + buf.",
  GUARD, [S("NIS-T11", "primary"), S("B3P2-43", "merged", note="the count of three is a parameter")], LEDGER,
  [V("strict containment", "whole middle ranges inside [L1, H1]", "NIS-T11"),
   V("minimum final condition", "C > C1 only", "NIS-T11"), V("exactly 3 middle bars", "count arm", "NIS-T11, B3P2-43"),
   V("volume stratum", "V1 and V_final above every middle-bar volume", "NIS-T11", "stratum")],
  "STRATEGY-LAB CANDIDATE", "LAB (Tier B); the book is inconsistent on containment (p.142 vs Exh. 7.24), so both forms are "
  "arms. B3P2-43 (KNOWLEDGE ONLY): pattern counts like three may be cultural.", "weak", COMP_CANDLE, CND_COST, RISK,
  "Phase 15 Tier B.")

R("CIQ-CND-22", SUB, "Tower top and tower bottom",
  "A tall white bar, a lull of small bodies, a tall black bar.", "Price; body ratios; lull length M.",
  "A white bar with B >= 1.5 BREF in CTX_UP; then 1 to M bars with B <= 0.5 BREF and closes within [the white bar's midpoint, "
  "its high + 0.5 ATRr]; then a black bar with B >= 1.5 BREF closing below the cluster's lowest low. Stop above max(cluster high, "
  "black-bar high) + buf; vetoes apply. Bottom mirrors.",
  GUARD, [S("NIS-T09", "primary")], LEDGER, [V("lull length", "M in {3, 8, 15}", "NIS-T09")],
  "STRATEGY-LAB CANDIDATE", "Single source, LAB (Tier C); many free parameters; completes late.", "weak", COMP_CANDLE,
  CND_COST, RISK, "Phase 15 Tier C.")

R("CIQ-CND-23", SUB, "Candles at moving averages",
  "EMA20 and SMA50 (fixed); confirmed bullish candles (hammer, dragonfly, bullish engulfing, piercing, morning star).",
  "Price; ATRr.",
  "RESPECTED_MA: at least 2 touches in 100 bars where L came within 0.2 ATRr of a rising MA and the close stayed above it. Long "
  "trigger: a confirmed bullish candle with its low within 0.25 ATRr of a rising respected MA. Against a falling MA that rejected "
  "price at least twice, require a close above the MA first. Stop below min(pattern low, MA - 0.25 ATRr) - buf. Intraday pokes "
  "through the MA do not count. MA lengths fixed in advance, never optimised per symbol; neighbouring lengths only as robustness.",
  GUARD, [S("NIS-X06", "primary")], LEDGER,
  [V("comparison arms", "candle-at-MA vs MA-touch only vs candle only", "NIS-X06")],
  "STRATEGY-LAB CANDIDATE", "Single source, LAB (Tier C). Crypto MA evidence is about trend following, not bounces, and is mixed.",
  "weak", COMP_CANDLE + ["MA-touch only", "candle only"], CND_COST, RISK, "Phase 15 Tier C.")

R("CIQ-CND-24", SUB, "Long exit on overbought plus a confirmed bearish candle",
  "An open long from a baseline strategy; RSI14, slow %K, MA oscillator; confirmed bearish candles; rising windows/zones.",
  "Oscillator units; ATRr.",
  "Exit or reduce 50-100% at the next open when all hold: (a) RSI14 >= 70, slow %K >= 80 or the MA oscillator in its top "
  "decile over 200 bars; (b) a bearish candle confirmed on a closed bar (completed bearish engulfing; hanging man with a close "
  "under its body; the doji-top confirmation; dark cloud with p > 0.5); (c) no unbroken rising window/zone within 1.5 ATRr "
  "below, unless price has closed under it. Overbought alone only tightens a trail. Shorts mirror.",
  GUARD, [S("NIS-X09", "primary")], LEDGER,
  [V("reduce fraction", "50% or 100%", "NIS-X09"), V("overbought-only tighten", "trail only", "NIS-X09")],
  "STRATEGY-LAB CANDIDATE", "Single source, LAB (Tier B overlay); one annotated chart.", "weak",
  COMP_OVERLAY + ["overbought-only overlay", "candle-only overlay"], CND_COST, RISK_EXIT, "Phase 15 Tier B overlay.")

R("CIQ-CND-25", SUB, "Window and impulse-zone proxies (literal windows conditional)",
  "Bars t-2..t; BREF; ATRr; tick; closes after the zone forms.", "Zone price bounds; ATRr.",
  "Proxy A (three-bar imbalance): L_t > H[t-2] with bar t-1 white and B >= 1.5 BREF; zone [H[t-2], L_t], minimum width max(2 ticks, "
  "0.1 ATRr). Proxy B (displacement bar): bar t white, B >= 2.0 BREF, NEARHI; zone [O_t, M_t]. Bearish mirrors. Bulkowski's "
  "displacement-bar analogue (R >= 2 ATR and B >= 0.7 R) is one more proxy arm with no prior. Rules carried from Nison's windows: "
  "continuation bias; the zone is support on the first retest; a break counts only on a close below the zone bottom; single-candle "
  "reversals against an unbroken zone within 1.5 ATRr need a close beyond it first; keep a stack of unfilled zones; trailing exit "
  "on a close below the newest zone. Literal windows (L_t > H[t-1] + tick, arm + 0.05 ATRr) only after the data check and only "
  "where a family x timeframe has >= 300 data-checked windows; otherwise INSUFFICIENT DATA. Stage 1: holding rate on the first "
  "retest against matched random zones of equal width and distance; Stage 2: zone-entry plan and zone-trailing exit against an "
  "ATR trail.",
  GUARD + " A zone becomes usable only after its last bar closes.",
  [S("NIS-W02", "primary"), S("NIS-W01", "primary"), S("B8-R48", "arm", note="displacement-bar proxy belongs here")],
  "L-WINDOW (BATCH-3's proposed T164; collides with BATCH-2/6's T164 for VSA, renumber at integration)",
  [V("proxy A", "three-bar imbalance", "NIS-W02"), V("proxy B", "displacement bar", "NIS-W02"),
   V("Bulkowski displacement", "R >= 2 ATR, B >= 0.7 R", "B8-R48"), V("literal window", ">= 300 checked per family x TF",
   "NIS-W01", "conditional")],
  "STRATEGY-LAB CANDIDATE", "W01 (conditional) and W02 LAB (Tier C; the judge's Tier 1 was lowered by the skeptic's order); "
  "B8-R48 REJECTS gap statistics but sends its displacement-bar proxy to this ledger. Our hypothesis, close to the practitioner "
  "'fair value gap'; no academic test found.", "weak",
  ["matched random zones of equal width and distance", "ATR trail", C_T162, C_RAND], CND_COST, RISK, "Phase 15 Tier C.",
  ["UNRESOLVED: ledger id T164 is claimed by both BATCH-3 (window zones) and BATCH-2/BATCH-6 (VSA)."])

R("CIQ-CND-26", SUB, "Oscillator-filtered candle patterns (Morris)",
  "Candle reversal events from CIQ-CND-12..18; slow D14, RSI, CCI.", "Oscillator units.",
  "A bullish reversal pattern counts only if slow D14 < 20 on its last bar (alternatives RSI < 30, CCI < -100); a bearish one "
  "only if D > 80; continuation patterns unfiltered; relaxed gapless versions carry separate ids; numeric OHLC detection only. "
  "Test filtered versus unfiltered patterns on forward returns and as triggers with identical exits; measure lead time against an "
  "MA-cross baseline. The claim that filtered candles almost always signal first is rejected.",
  GUARD, [S("B4-R39", "primary"), S("M4-066", "negative-prior")], LEDGER + " (one filter arm per base pattern)",
  [V("slow D14 filter", "< 20 / > 80", "B4-R39"), V("RSI / CCI alternatives", "RSI < 30; CCI < -100", "B4-R39")],
  "STRATEGY-LAB CANDIDATE", "BATCH-4 judge LAB vs skeptic ALREADY PLANNED, settled LAB (the oscillator filter is new and needs "
  "its own test inside the candle module). M4-066 REJECT applies only to the 'signal first' claim. Tharavanij et al. 2017 found "
  "indicator filters did not improve candle patterns.", "weak",
  ["the same patterns unfiltered", "MA-cross baseline for lead time"] + COMP_STD[:3], CND_COST, RISK, "Phase 15 Tier 3.")

R("CIQ-CND-27", SUB, "Evidence on candlestick patterns",
  "Nison's book; the skeptic's literature search; Bulkowski's practitioner statistics.", "n/a",
  "Nison's book is a good dictionary and no evidence of profit: hand-picked charts of about 1990-2000, no counts, base rates, "
  "costs or out-of-sample tests; he admits subjectivity (p.58) and relabels non-ideal patterns. Large tests with cost and "
  "data-snooping controls mostly find no tradable edge (DJIA, Japanese stocks, intraday DAX/Bund futures, 5-minute Dow stocks, "
  "Thai stocks, 23 coins daily). Positives cluster in confirmed three-bar patterns with 1-3 bar holds (Caginalp & Laurent 1998; "
  "Lu, Chen & Hsu 2015). One large crypto study (Moser & Brauneis 2026; hourly spot; abstract only) reports the harami and the "
  "hanging man as informative. Nothing has been tested on Binance perpetuals. Pattern counts like three may be cultural.",
  "Not applicable.",
  [S("NIS-EVID-01", "primary"), S("NIS-LIT-01"), S("NIS-LIT-02"), S("NIS-LIT-03"), S("B3P2-43")], "None.", [],
  "KNOWLEDGE ONLY", "All KNOWLEDGE ONLY; no conflict.", "moderate", ["Not applicable."], COST_NA, RISK_FEATURE,
  "Brain background cards.",
  ["Literature details come from abstracts and summaries except Caginalp & Laurent (read in full); Horton 2009 findings "
   "UNVERIFIED; Cohen 2021 in-sample with no costs."])

R("CIQ-CND-28", SUB, "Rejected candle claims",
  "Claims in Nison and Murphy/Morris.", "n/a",
  "Never cited as support: 'candles signal turns earlier than Western tools' (the false-alarm rate is unknown and MACD lags by "
  "construction); Homma's 100 consecutive winning trades; 'ageless, for all markets and time frames'; Nison's ranking of pattern "
  "strength (p.81, no counts; Bulkowski ranks patterns differently); 'filtered candles almost always signal first' (Morris, p.308).",
  "Not applicable.",
  [S("NIS1-002", "primary"), S("NIS1-021"), S("NIS1-057"), S("B3P2-14"), S("M4-066")], "None.", [],
  "REJECT", "NIS1-002, NIS1-057 and B3P2-14 were KNOWLEDGE ONLY for the judge and REJECT for the skeptic; settled REJECT because "
  "their only use would be as evidence and they have none (precedent CHAN2E-05).", "weak", ["Not applicable."], COST_NA,
  "Never an input.", "Brain card (never cite).")

R("CIQ-CND-29", SUB, "Named candle patterns are hypotheses until the Lab validates them",
  "Candle detector records {rule_id, version, side, t_complete, X_p, invalidation, expiry, strength features, context flags, "
  "CONV, CS, status}.", "Status labels.",
  "Every candle flag reaches the brains as a feature carrying its measured lift, or marked UNVALIDATED or INSUFFICIENT_DATA. An "
  "unvalidated pattern may be cited as context but never stated as the reason for an entry, never raises score or size, and a "
  "candle signal alone never opens a position against the higher-timeframe trend. The brains may ask the fast layer to tighten "
  "or reduce on a counter-trend candle signal inside Risk Engine limits, and may write conditional plans whose trigger is a "
  "code-evaluable confirmation close, zone retest or close beyond a level with a mandatory invalidation price. They may not set "
  "a target or size from a pattern, open a counter-position at a target, describe a translated pattern as Nison's, widen a stop "
  "or add to a loser. Nison's own cautions are encoded in CIQ-CND-04..06 and the umbrella/inverted-umbrella confirmation arms.",
  "Status is set only by completed Lab runs.",
  [S("NIS-BRAIN-01", "primary"), S("NIS-CAUT-01")], "None.", [],
  "ADOPT", "Both ADOPT; consistent with CIQ-VAL-10 (metalabeling role) and LR-15 (only validated patterns are building blocks).",
  "strong", ["Not applicable."], COST_NA, "Can only lower risk; LLM over-weighting of named patterns is the bias it counters.",
  "Phases 9-10 prompts.")
