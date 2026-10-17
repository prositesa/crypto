"""Indicators, moving averages, momentum, mean reversion, volatility and regime rules."""
from common import (R, S, V, COST, COST_FULL, COST_NA, COST_FEATURE, COMP_STD, COMP_GATE, COMP_OVERLAY, COMP_FEATURE,
                    C_CASH, C_HOLD, C_RAND, C_T162, C_TSMOM, C_PMA, RISK, RISK_FEATURE, RISK_EXIT)

R("CIQ-IND-00", "indicators", "Indicator formula registry and pinned constants",
  "Closed-bar O, H, L, C, V; n (lookback in bars of the stated timeframe).",
  "Price units for MA/ATR/bands; 0-100 for RSI and stochastics; unbounded for CCI, MACD and PPO (%).",
  "TR_t = max(H_t - L_t, |H_t - C_{t-1}|, |L_t - C_{t-1}|). Wilder ATR_n: ATR_t = ((n-1) ATR_{t-1} + TR_t)/n (n = 14 default; "
  "n = 20 is the Turtle N). EMA alpha = 2/(n+1), seeded with an SMA, warm-up >= 3n bars. RSI_WILDER (MI-F01 default): RMA "
  "alpha = 1/n of gains and losses, n = 14, warm-up 150 bars; down_avg = 0 gives 100; both averages 0 gives NO_TRADE; RSI_SMA "
  "(the book's simple averages) is a named variant. Stochastic: %K_raw = 100 (C - LL_14)/(HH_14 - LL_14), HH = LL gives "
  "NO_SIGNAL; fast D = SMA3(%K_raw); slow K = SMA3(%K_raw); slow D = SMA3(slow K). Williams %R is inverted fast %K and never "
  "counts as independent confirmation. CCI_20 = (TP - SMA20(TP))/(0.015 MD20), TP = (H + L + C)/3, unbounded. MACD = EMA12 "
  "- EMA26, SIG = EMA9(MACD), HIST = MACD - SIG (the book glossary's sign is reversed), warm-up >= 90 bars; PPO = 100 MACD/"
  "EMA26. Bollinger: SMA20 +/- 2 population sigma, BW = 4 sigma/SMA. ADX/DMI and the efficiency ratio: CIQ-REG-01. A key "
  "reversal in a downtrend requires the new low. Fibonacci ratio 0.382 = 1 - 0.618 (if ever used). Every constant and "
  "smoothing choice is pinned in the Fact method_id and versioned.",
  "Each value at t uses closed bars <= t; warm-up bars before the minimum count give NULL, never a partial value.",
  [S("BUC-19", "primary"), S("BUC-08"), S("M7-32"), S("B4-R28"), S("B4-R34"), S("B4-R36"), S("B4-R37")],
  "Not a ledger (MI-F01 method_id).",
  [V("RSI_SMA", "book's simple-average RSI", "B4-R34", "named variant"),
   V("ATR(20) as Turtle N", "Wilder smoothing 1/20", "BUC-08")],
  "ALREADY PLANNED", "BUC-08 and BUC-19 are ALREADY PLANNED (MI-F01, Fact.method_id); M7-32 (book errors) is ADOPT. "
  "Pinning is planned; the glossary corrections are adopted as part of it.", "strong", COMP_FEATURE, COST_FEATURE,
  RISK_FEATURE, "Phase 3/10 features (MI-F01).")

R("CIQ-IND-01", "indicators", "Multi-timeframe confirmation and naming the trend degree in every plan",
  "Signal on timeframe tf; higher-timeframe state from its last closed bar; plan record.",
  "Labels.",
  "A lower-timeframe signal may act only if the higher-timeframe state read from its LAST CLOSED bar agrees; a forming "
  "higher-timeframe bar is look-ahead. One event visible on two timeframes counts once. Every trend-referencing trigger names "
  "its degree and timeframe; a plan without them is rejected. MTF_CONFIRM is a reported stratum of every pattern rule.",
  "Higher-timeframe values only from completed bars.",
  [S("NIS-X11", "primary"), S("MUR1-53"), S("B4-R35", "merged", note="clause 5"), S("W5P1-26", "shared-reference")],
  "Not a ledger.", [],
  "ALREADY PLANNED", "NIS-X11 and W5P1-26 ALREADY PLANNED (MI 5.2 CONTEXT/SETUP/TRIGGER layers, alignment_score); MUR1-53 "
  "and B4-R35 clause 5 ADOPT as plan-protocol checks. Compatible; the planned layers carry it.", "weak",
  COMP_GATE, COST_NA, RISK_FEATURE, "Phases 9-11 plan validator; Phase 10 MI layers.")

R("CIQ-IND-02", "indicators", "Floor-pivot intraday timing (session pivot points)",
  "Prior session H, L, C.", "Price levels.",
  "Murphy's pivot-point timing needs a session close; on 24/7 crypto a UTC-day cut has no special meaning. Not tested; "
  "revisit only on TradFi perpetuals after about a year of their history.",
  "Not applicable.", [S("B4-R44", "primary")], "None.", [],
  "KNOWLEDGE ONLY", "Single source, KNOWLEDGE ONLY in BATCH-4.", "weak", ["Not applicable."], COST_NA, RISK_FEATURE,
  "Brain card only.")

# ---------------------------------------------------------------- trend family
R("CIQ-TRD-01", "trend-breakout", "T162 Donchian / Turtle channel breakout",
  "Closed klines on tf (4h, 1d; 1h only as cost stress); H, L, C; Wilder ATR(20) = N.",
  "Price; stop distance in N (ATR) units; results in R.",
  "Upper_t = max(H over bars t-Ne..t-1), Lower_t = min(L over bars t-Ne..t-1) (bar t excluded). At the close of t: LONG if "
  "C_t > Upper_t; SHORT if C_t < Lower_t; nothing while a position is open on the symbol (one-way mode). Fill at the open "
  "of t+1 plus latency (arm: resting stop-entry at the channel level, filled at the worse of trigger and next price). "
  "Initial stop: exchange-side STOP_MARKET on MARK at fill - m N (long) or fill + m N (short), N fixed at entry, never "
  "widened or moved. Exit (channel_exit): LONG when a close falls below min(L over the prior Nx bars); SHORT when a close "
  "rises above max(H over the prior Nx bars); filled at the next open. No adds (adds only in CIQ-TRD-02), no re-entry filter.",
  "Channels use only bars before the signal bar; N uses closed bars <= t; weekly variants read only closed Binance 1w klines.",
  [S("BUC-01", "primary"), S("BUC-02", "primary"), S("BUC-03", "prior"), S("BUC-04", "prior"), S("B4-R29"),
   S("MUR3-066", batch=4, pages="pp.215-216, 219-220", verdict="ALREADY PLANNED", note="item, no card"),
   S("MUR3-067", batch=4, pages="p.217", verdict="ALREADY PLANNED", note="item, no card"),
   S("MUR3-069", batch=4, pages="pp.218-219", verdict="ALREADY PLANNED", note="item, no card"),
   S("B4P5-30", batch=4, pages="p.362", verdict="ALREADY PLANNED", note="item, no card; lunar rule part rejected"),
   S("BATCH-1 §7.0-7.2", batch=1, pages="BATCH-1 §7.0-7.2 (rules are ours)", verdict="STRATEGY-LAB CANDIDATE")],
  "L-T162 (shared with TRD-02, TRD-03, the Keltner arm of VOL-01, and cross-family arms counted there: rectangle breakout "
  "B4-R18, flags B4-R20, point and figure B4-R38, the B4-R06 pullback overlay).",
  [V("System 1 '20/10'", "Ne 20, Nx 10, m 2; grid Ne 15/20/25/30, Nx 7/10/15, m 1.5/2/2.5/3; 4h and 1d", "BUC-01"),
   V("System 2 '55/20'", "Ne 55, Nx 20, m 2; grid Ne 45/55/65, Nx 15/20/25, m 1.5-3 (the thesis's printed exit is an error)",
     "BUC-02"),
   V("Murphy 4-week CONTINUOUS", "N = 28 daily bars (search 14, 20, 28, 55); always in; a reversal is an exit then a separate "
     "entry", "B4-R29, MUR3-066"),
   V("Murphy NON-CONTINUOUS", "28-bar entry, opposite 7- or 14-bar exit, then flat", "MUR3-067"),
   V("weekly 4-week", "4 completed Binance weeks", "B4-R29"),
   V("Murphy channel stop", "initial 14-bar low - 0.25 ATR; after +3 ATR trail to the 7-bar low; never widen", "MUR3-069"),
   V("RANGE-regime lookback", "N = 56 when the regime is RANGE", "B4-R29"),
   V("lookback ensemble", "equal-weight ensemble over lookbacks preferred to one N (Zarattini et al. 2025)", "B4-R29"),
   V("day-count translation", "literal trading-day counts and x1.4 calendar bars, both pre-registered", "B4-R00"),
   V("1h cost-stress", "System 1 on 1h", "BUC-06", "stress arm")],
  "STRATEGY-LAB CANDIDATE", "BUC-01/02 are STRATEGY-LAB CANDIDATE (Tier 1, klines suffice); B4-R29 is ALREADY PLANNED "
  "because T162 now exists, so Murphy's settings join its ledger. Consistent. Priors BUC-03/04 (KNOWLEDGE ONLY): BTC gross R "
  "per trade 2.42 (1D), 0.51 (4H), 0.21 (1H), 35-45% winners, a few large winners; fee-free, in-sample, 4 BTC-tied pairs, one "
  "month gave about 64% of one result.", "weak",
  [C_CASH, C_HOLD, C_RAND, "SMA crossover with the same ATR stop and exits (BATCH-1 §7.0; CIQ-MA-01)", C_TSMOM],
  COST_FULL + " BTC cost estimate per trade about 0.02R (1D), 0.05R (4H), 0.11R (1H) before funding; longs pay funding most "
  "of the time, so long and short are reported apart.", RISK, "Phase 15 Tier 1 (T162); channel_exit grammar primitive.",
  ["LR 6.1 has range_break and atr_stop but no channel_exit; adding it is a human-approved release.",
   "Evidence: channel rules decayed after the early 1990s (Park & Irwin 2007); Zarattini et al. 2025 is spot-based and its "
   "funding treatment is UNVERIFIED."])

R("CIQ-TRD-02", "trend-breakout", "T162c: adding to winning trend positions only",
  "An open T162 (or other passed parent) position; N fixed at entry; Phase 4 approved trade risk.",
  "Units of a quarter of the approved size; distances in N.",
  "Tested only after a parent passes LAB_to_PAPER. Add one unit each time price moves +N/2 beyond the last fill in the trade's "
  "favour; at most 3 adds; only while the whole position shows unrealised profit. After each add move every unit's stop to "
  "newest fill - 2N (long) / + 2N (short) only if tighter; never widen. Before each add the Risk Engine re-approves the whole "
  "position (sum of quantity x distance to stop within max risk per trade, the cluster cap and every other cap); an add that "
  "does not fit is refused, never resized upward. Each add is no larger than the previous one.",
  "Adds trigger on closed-bar or trade prices after the previous fill; N is not recomputed.",
  [S("BUC-10", "primary"),
   S("B4P5-72", batch=4, pages="p.408", verdict="ALREADY PLANNED", note="item, no card: each add smaller, winners only")],
  "L-T162", [V("add step", "+N/2; max 3 adds", "BUC-10")],
  "STRATEGY-LAB CANDIDATE", "BUC-10 STRATEGY-LAB CANDIDATE (low priority, untested); B4P5-72 ALREADY PLANNED (Phase 4 "
  "re-approval, RK-55). Consistent. Other families' add-on rules (W5-R21, VSA-K01, W6-X05, WMD1-RISK-02) reference these "
  "constraints and stay in their own families.", "weak",
  ["the no-add parent on the OOS expectancy lower bound, drawdown and CVaR (LR-24 margin 0.10)"],
  COST, "Winners only (RK-55); total stop risk never exceeds the approved trade risk; tighten-only stops; no averaging "
  "down (M§26); user limits untouched.", "Phase 15, after a T162 variant passes.")

R("CIQ-TRD-03", "trend-breakout", "Zweig/Davis percent-reversal trend model",
  "Closed weekly (or daily) closes C.", "Percent reversal p, or c x sigma_week.",
  "State LC = HC = C at start, trend = 0. If trend = +1 and (HC - C)/HC >= p: SELL, trend = -1, LC = C. If trend = -1 and "
  "(C - LC)/LC >= p: BUY, trend = +1, HC = C. From trend 0 the first p move sets the state with no order. Every bar LC = "
  "min(LC, C), HC = max(HC, C). No pyramiding. Signals at the close fill at the next open (the original fills on the close).",
  "Uses closes up to t only.",
  [S("B4-R50", "primary"), S("M6-83", "negative-prior")], "L-T162",
  [V("original", "p = 4% weekly, always in", "B4-R50", "reference arm"),
   V("crypto weekly", "p in {8, 12, 16, 20}% or c x sigma_week", "B4-R50"),
   V("long/flat", "no shorts", "B4-R50"),
   V("daily universe", "daily variant across all perpetuals for enough trades", "B4-R50")],
  "STRATEGY-LAB CANDIDATE", "B4-R50 LAB; M6-83 REJECT applies only to the book's PF 2.79 claim (in-sample, gross, "
  "non-investable index), never used as a prior.", "weak", [C_T162, C_TSMOM, C_CASH, C_HOLD, C_RAND], COST_FULL, RISK,
  "Phase 15 Tier 2.")

R("CIQ-MOM-01", "momentum", "Time-series momentum (TSMOM) and the COMP-TSMOM comparator",
  "Closed-bar closes; r_n,t = ln(C_t / C_{t-n}); trailing realised volatility for the Phase 4 vol multiplier.",
  "Log return; signal in {-1, 0, +1}; results in R.",
  "Core: signal_t = equal-weight ensemble of sign(r_n,t) over n in {14, 28, 56, 112} daily bars (4h: the same horizons in "
  "4h bars), rebalanced at the bar close, filled at the next open. Volatility scaling is applied through the Phase 4 "
  "vol_multiplier (T053), never as a rule-set size. Identity: C_t - C_{t-n} > 0 exactly when SMA_n is rising. Extremes, if "
  "used, from causal rolling percentiles (q05/q95 over 250 bars) or z = r_n / sigma, never limits drawn by eye. COMP-TSMOM "
  "(the comparator for every other family) is frozen as two arms, sign(r_28d) and the equal-weight sign of the 20- and "
  "60-bar return; a candidate must beat both.",
  "r_n and sigma use closed bars <= t.",
  [S("B4-R32", "primary"), S("B4-R00", "merged", note="comparator sign(r_28d)"),
   S("B8-R00", "merged", note="comparator sign of 20- and 60-bar return")],
  "L-TB4b (trend/momentum; TB4-b placeholder)",
  [V("ensemble", "n in {14, 28, 56, 112}", "B4-R32"),
   V("single 28d", "sign(r_28d)", "B4-R00", "comparator arm"),
   V("20/60 bar", "sign of 20- and 60-bar returns", "B8-R00", "comparator arm"),
   V("Murphy ROC/SMA", "long when ROC_40 crosses above 0 while C > SMA80 and SMA80 rising; short mirrors", "B4-R32"),
   V("MA-difference pullback", "D = (MA10 - MA50)/MA50; in UP, D falls to |D| <= 0.1 sigma_D without crossing 0, then D_t > "
     "D_{t-1}: long next open, stop MA50 - 0.5 ATR; a sign change of D exits", "B4-R32"),
   V("regime-gated", "flat when CIQ-REG-02 says RANGE (ablation)", "B4-R32"),
   V("long/flat", "no shorts", "B4-R32")],
  "STRATEGY-LAB CANDIDATE", "B4-R32 LAB Tier 1, the best-supported idea in Murphy; B4-R00 and B8-R00 use it as a comparator "
  "with different horizons, resolved by keeping both comparator arms (stricter).", "moderate",
  [C_CASH, C_HOLD, C_RAND, C_T162, C_PMA, "SMA crossover baseline (CIQ-MA-01)"],
  COST_FULL + " Longs pay funding most of the time: report long and short apart and the cost share of gross profit.",
  RISK + " Momentum crashes at sharp reversals: crash replays mandatory.", "Phase 15 Tier 1.",
  ["Check the exact horizon in Liu & Tsyvinski 2021 before quoting it. In crypto, short-term reversal lives in illiquid "
   "coins and momentum in the largest (Zaremba et al. 2021, cited in BATCH-5): report by liquidity tier."])

R("CIQ-MOM-02", "momentum", "Price relative to its moving average (PMA) and the COMP-PMA comparator",
  "Closed-bar closes; SMA_n over closes t-n+1..t.", "Ratio PMA_n,t = C_t / SMA_n,t - 1 (dimensionless).",
  "Signal = sign(PMA_n,t): long when > 0, short when < 0 (long/flat arm), evaluated at the close, filled at the next open, "
  "exit on the opposite sign or the stop. Uses: (a) COMP-PMA, the comparator for every pattern rule (after Detzel et al. 2021, "
  "price-to-MA ratios predicted daily BTC returns out of sample); (b) the side-of-SMA200 filter used as a gate comparator and "
  "regime proxy; (c) a feature.",
  "SMA uses closes <= t only; 1d values from the last closed daily bar.",
  [S("B8-R00", "primary", note="comparator (c)"), S("B8-R56"), S("B4-R05", "shared-reference", note="SMA200-side gate comparator"),
   S("ratia-03", "rejected-arm")],
  "L-TB4b",
  [V("default lookback", "n = 20 daily bars (Grobys et al. SMA20)", "this merge (OPEN)"),
   V("lookback arms", "n in {50, 100, 200}", "B8-R00, B4-R05"),
   V("SMA200 side", "1d C > SMA200 (SMA280 as the 1.4x calendar translation)", "B4-R05, B4-R34, B8-R05"),
   V("ratia contrarian accumulation", "buy every bar while price is below EMA_n (periods 5-200), no stop",
     "ratia-03", "rejected arm (averaging down, M§26)")],
  "STRATEGY-LAB CANDIDATE", "As a comparator it is adopted through CIQ-VAL-02; as a rule it is untested here. ratia-03 "
  "REJECT applies only to the contrarian accumulating arm.", "moderate",
  [C_CASH, C_HOLD, C_RAND, C_T162, C_TSMOM], COST_FULL, RISK, "Phase 15 Tier 1 (comparator from day one).",
  ["UNRESOLVED: BATCH-8 names the price/MA comparator but fixes neither the lookback n nor the scaling. Freeze n before the "
   "first Stage-2 pattern run; the default n = 20 here is this merge's proposal."])

R("CIQ-MA-01", "moving-averages", "Moving-average crossover family (single, double, triple)",
  "Closed-bar closes; EMA or SMA of lengths s < l; ATR(14).", "Price; neutral band in ATR.",
  "EMA alpha = 2/(n+1), SMA seed, warm-up >= 3n. SINGLE: long when C_t > MA_n and C_{t-1} <= MA_n,t-1 (arm: MA_n rising; "
  "neutral-band arm: no signal while C is between MA(H) and MA(L)). DOUBLE: sign change of MA_s - MA_l, acting only when "
  "|MA_s - MA_l| > 0.1 ATR (search 0-0.5). TRIPLE 4/9/18: UP_ALIGNED (4 > 9 > 18), DOWN_ALIGNED, MIXED; the 4 crossing both "
  "others may only cut opposite exposure; entry when the 9 crosses the 18. Exits: the opposite cross or a 2 ATR structure "
  "stop. Never reverse in one order: flatten first. One shared parameter set across symbols.",
  "Crosses are read at bar close; MAs use closes <= t; weekly filter from closed weekly bars.",
  [S("B4-R28", "primary"), S("ratia-06", "negative-prior"), S("BUC-11", "rejected-arm"), S("BUC-12", "negative-prior"),
   S("MUR3-068", batch=4, pages="p.217", verdict="STRATEGY-LAB CANDIDATE", note="item, no card"),
   S("B4-R37", "merged", note="MACD zero-line = EMA12/26 cross")],
  "L-TB4b (the MUR3-068 breakout-filter arm counts in L-T162)",
  [V("1d grid", "(5,20), (10,40), (10,50), (20,50), (50,200), translations (7,28), (14,56), (70,280)", "B4-R28"),
   V("weekly filter", "long only while the weekly close > SMA40w (280 daily bars)", "B4-R28"),
   V("breakout filter", "take a cross only if price clears the prior 14-bar high within 5 bars", "MUR3-068"),
   V("EMA12/26 cross", "MACD zero-line cross", "B4-R37 (b)"),
   V("regime-gated", "with and without the ADX/ER gate (CIQ-REG-02)", "B4-R28"),
   V("SMA crossover comparator", "same ATR stop and exits as T162", "BATCH-1 §7.0", "comparator arm"),
   V("MA(12/50) + RSI(40)", "Bucek's crossover with RSI filter; short rule copies the long and misplaces the stop", "BUC-11",
     "rejected arm"),
   V("Ratia SMA crossover as coded", "crossover state read about 200 days stale", "ratia-06", "invalid test, not evidence")],
  "STRATEGY-LAB CANDIDATE", "B4-R28 LAB (Tier 1 baseline). BUC-11 REJECT and ratia-06 KNOWLEDGE ONLY concern specific "
  "broken specifications (a misplaced short stop; a stale-signal bug), not the crossover family; BUC-12 (KNOWLEDGE ONLY) shows "
  "no edge even before costs for MA+RSI on 1h. BATCH-1 and BATCH-3 keep MAs as context features; this rule tests them only as "
  "the trend baseline.", "moderate", [C_CASH, C_HOLD, C_RAND, C_T162, C_TSMOM, C_PMA],
  COST_FULL + " Short lengths on intraday bars are cost-dominated.", RISK, "Phase 15 Tier 1 baseline.",
  ["Post-1986 decay (Sullivan, Timmermann & White 1999; Bajgrowicz & Scaillet 2012); crypto support is concentrated in early "
   "and bubble-period data: report pre/post-2021 apart."])

# ---------------------------------------------------------------- volatility
R("CIQ-VOL-01", "volatility", "Volatility bands: Keltner follow, Bollinger fade in ranges, STARC no-chase",
  "Closed-bar closes, highs, lows; EMA20; ATR10, ATR15; SMA20 and population sigma_20; regime label (CIQ-REG-01).",
  "Price; band width in ATR or sigma.",
  "KELTNER (Raschke): mid = EMA20, bands = mid +/- 2 ATR10. LONG state from a close above the upper band until a close below "
  "the lower band (short mirrors). Pullback entry in the long state: L_t <= EMA20 and C_t > EMA20, enter next open, stop "
  "EMA20 - 1 ATR. BOLLINGER: SMA20 +/- 2 population sigma. FADE arm only in RANGE: after a close below the lower band, a close "
  "back inside enters long at the next open, stop at the excursion low - 0.25 ATR, target the mid band; single entry, no adds "
  "(short mirrors). TARGET reading: after a lower-band touch, a close above the mid band targets the moving upper band; in UP "
  "a close below the mid band is a warning. STARC: SMA6 +/- 2 ATR15, an ablation on every breakout rule: no new long when "
  "C >= STARC+, no new short when C <= STARC-. Fixed-percent envelopes are rejected. Fade and follow readings run on the same "
  "data.",
  "All bands from closed bars <= t; the regime label from bars <= t.",
  [S("B4-R30", "primary"), S("ratia-02", "rejected-arm"),
   S("M6-53", batch=4, pages="pp.470-471", verdict="STRATEGY-LAB CANDIDATE", note="item, no card: Keltner (Raschke)")],
  "Keltner in L-T162; Bollinger in L-T110; STARC as an ablation in each breakout consumer's ledger.",
  [V("Keltner breakout state", "close beyond EMA20 +/- 2 ATR10", "B4-R30, M6-53"),
   V("Keltner pullback", "L <= EMA20 and C > EMA20 in the long state", "B4-R30"),
   V("Bollinger fade (RANGE only)", "close back inside after a close outside", "B4-R30 (fade rule is ours)"),
   V("STARC no-chase veto", "SMA6 +/- 2 ATR15", "B4-R30"),
   V("Ratia Bollinger fade as coded", "buy on every bar near the lower band, 27 settings, bands about 200 days stale",
     "ratia-02", "rejected arm (averaging down, invalid)")],
  "STRATEGY-LAB CANDIDATE", "B4-R30 LAB; ratia-02 REJECT applies to its coded form (averaging down on every bar, stale bands; "
  "the worst result was identical across all settings). Following the breakout did better than fading it in Lento et al. 2007.",
  "weak", [C_T162, C_TSMOM, C_CASH, C_HOLD, C_RAND, "ungated arm (fade without the RANGE gate)"], COST_FULL, RISK,
  "Phase 15 (T110 for Bollinger; T162 for Keltner).",
  ["Sigma bands assume thin tails; crypto returns have fat ones."])

R("CIQ-VOL-02", "volatility", "Volatility compression then expansion breakout",
  "Closed-bar H, L, C; TR; ATR(14) (A); Bollinger BW; higher-timeframe trend sign (CIQ-REG-03); CLV.",
  "Ranges in price and ATR; BW percentile.",
  "Compression state at bar t (one per arm): SQUEEZE = BW <= q10 of the trailing 180 bars; NR4 = TR_t < TR of each of the "
  "previous 3 bars; NR7 = against the previous 6; ID = inside bar (H_t <= H_{t-1} and L_t >= L_{t-1}); ID_NR4 = both; "
  "NR2B / NR3B = the 2- or 3-bar range is the smallest of the last 20 such windows. Trigger, squeeze arm: the first close "
  "outside a Bollinger band after a squeeze, direction from the break, entry next open. Trigger, NR arms: stop orders at "
  "H_t + 0.1 A (long) and L_t - 0.1 A (short), valid 1 bar (search 1-3); with a higher-timeframe BIAS only that side, "
  "otherwise one-cancels-other. Stop: the opposite end of the pattern. Exit: the expansion bar's close (trend-day arm) or "
  "after 2-5 bars (swing arm). NR_NEW_HIGH (a new 20-bar high on a bar with rng_pct <= 0.3 and CLV <= 0.6 right after a wide "
  "up bar) is a feature only. The 24/7 version of Nison's high- and low-price gapping plays is a consolidation breakout "
  "parameterisation inside this family (attribution T12 > M03 > M01).",
  "Percentiles and windows from bars <= t; stop orders placed after the compression bar closes.",
  [S("W5-R14", "primary"), S("B4-R30", "merged", note="squeeze"), S("NIS-T12"), S("NIS-X12", "stratum"),
   S("NIS-D07", "shared-reference", note="inside-bar flag")],
  "L-T110 / compress_exp (M§33 VOL_COMPRESSION_EXPANSION family)",
  [V("SQUEEZE", "BW <= q10 of 180 bars", "B4-R30"), V("NR4 / NR7 / ID / ID_NR4", "Crabel narrow ranges", "W5-R14"),
   V("NR2B / NR3B", "two- and three-bar narrow ranges", "W5-R14"),
   V("gapping-play consolidation", "24/7 translation of high/low-price gapping plays", "NIS-T12"),
   V("oscillator reset stratum", "oscillator resets through time during the consolidation", "NIS-X12", "stratum")],
  "STRATEGY-LAB CANDIDATE", "NIS-T12 is ALREADY PLANNED (the compress_exp / trend_cont setups exist) while W5-R14 and B4-R30 "
  "are LAB. Both hold: the family is planned, and each new arm is a counted Lab trial inside it, so the canonical verdict for "
  "the new arms is STRATEGY-LAB CANDIDATE. The SLB apex entry (W5-R14) stays KNOWLEDGE ONLY.", "weak",
  ["MI compress_exp baseline", "random stop-entries at the same distance and holding time", C_T162, C_TSMOM, C_RAND],
  COST_FULL, RISK, "Phase 15 (T110, M§33).",
  ["Squeeze-type rules were unprofitable after costs (Lento et al. 2007); the narrow-range evidence is practitioner work "
   "(Crabel 1990). UTC-offset robustness is mandatory."])

# ---------------------------------------------------------------- regime
R("CIQ-REG-01", "regime", "Trend/range regime inputs: ADX/DMI and the efficiency ratio",
  "Closed-bar H, L, C.", "ADX and DI in 0-100; ER in 0-1.",
  "Wilder (RMA alpha = 1/14): +DM, -DM, TR; +DI, -DI; DX = 100 |+DI - -DI| / (+DI + -DI); ADX = RMA14(DX). Labels: TREND if "
  "ADX >= 20 and ADX_t > ADX_{t-3}; RANGE if ADX < 20 and falling; WEAKENING after a confirmed ADX peak above 40. "
  "ER_n = |C_t - C_{t-n}| / sum |C_i - C_{i-1}| over n bars (n = 10; ER_20 arm); TREND if ER >= 0.3, RANGE if ER <= 0.15 "
  "(thresholds fitted on training data per timeframe). KAMA: SC = (ER (2/3 - 2/31) + 2/31)^2, KAMA_t = KAMA_{t-1} + SC "
  "(C_t - KAMA_{t-1}) as a T114 feature. Also published: share of time in TREND per symbol and timeframe (replacing Wilder's "
  "30% and Murphy's one-third guesses).",
  "All values from closed bars <= t; thresholds from training folds.",
  [S("B4-R41", "primary"), S("B4-R31", "primary")], "Feature (L-REGIME ablation uses it).",
  [V("ER_20 < 0.30 range test", "NIS candle RANGE context", "NIS-C01"),
   V("KAMA", "Kaufman adaptive MA; must beat a causal EMA (T114)", "B4-R31")],
  "ADOPT", "Judge ADOPT vs skeptic ALREADY PLANNED in BATCH-4 for both; settled as ADOPT because neither ADX nor ER is yet "
  "named among T016's inputs and both can only gate. No other batch disagrees.", "moderate", COMP_FEATURE, COST_FEATURE,
  "Inputs only; never loosen any limit; shown to the brains immediately as DATA.", "Phase 10 (T016 inputs).")

R("CIQ-REG-02", "regime", "Regime gate for trend and mean-reversion rules, and strategy switching",
  "Regime label from CIQ-REG-01 / CIQ-REG-03 at decision time; the consumer rule's signals.",
  "Gate state; R.",
  "Trend-family plans (TRD, MOM, MA, Keltner) are NO_TRADE in RANGE and mean-reversion arms (OSC-01, Bollinger fade) act only "
  "in RANGE, but only after the gate passes its ablation: each consumer runs with and without the gate on identical data, and "
  "the gate is kept only if it raises the OOS expectancy lower bound with no worse drawdown or CVaR and beats a random veto with "
  "the same block rate. Arms: DMI cross (long when +DI crosses above -DI at the close, paired with the ADX regime); fast trigger "
  "plus gate (Parabolic flips taken only when the DI order agrees and ADX rises). Strategy switching selects only among "
  "Lab-validated strategies (T016). Fear & Greed is forward-only context (MI-F13), never a trigger and never backtest evidence.",
  "Regime labels as stored at decision time; no re-labelling.",
  [S("B4-R41", "primary", note="gate and DMI cross"), S("B4-R35", "merged", note="RANGE definition for oscillators"),
   S("BUC-37")], "L-REGIME (T016 ablation)",
  [V("DMI cross", "+DI over -DI at the close with the ADX regime", "B4-R41"),
   V("Parabolic flip plus gate", "flip only when DI order agrees and ADX rises", "B4-R41"),
   V("RANGE for oscillators", "ADX < 20 and falling and ER <= 0.15", "B4-R35")],
  "STRATEGY-LAB CANDIDATE", "B4-R41 adopts the inputs and makes NO_TRADE-in-RANGE conditional on its ablation; BUC-37 is "
  "ALREADY PLANNED (T016; Fear & Greed never a trigger). The gate itself is a Lab ablation.", "moderate",
  COMP_GATE + ["T016's own competing classifiers (Hurst T096, entropy T074, change-point T112)"], COST_NA,
  RISK_FEATURE, "Phase 10 (T016) and Phase 15 ablation.")

R("CIQ-REG-03", "regime", "Directional trend state and the major-trend label (one state, many registered arms)",
  "Closed bars on the signal and higher timeframes; EMAs and SMAs; confirmed pivots (from the swing-structure engine).",
  "Labels UP / DOWN / RANGE (or FLAT / MIXED).",
  "Production: one frozen TrendState per (symbol, timeframe) from the MI TfState trend_state (T016), computed from closed bars; "
  "the higher-timeframe state comes from its last closed bar. Until MI ships, and for replication, the arms below are computed "
  "and stored. A gate that only removes trades may use the arm its batch registered in the Lab, but every promotion is re-run "
  "with the single state chosen by the CIQ-REG-02 / T016 ablation.",
  "Every arm uses bars before the pattern or decision bar; pivots only after confirmation; HTF only from completed bars.",
  [S("NIS-C01", "primary"), S("B4-R05", "shared-reference", note="pivot-based state, owned by swing-structure"),
   S("B4-R34", "merged", note="SMA200 bull regime"), S("B4-R39", "merged", note="SMA10 trend precondition"),
   S("VSA-G01", "shared-reference", note="EMA trend states; the VSA grading gate stays in the VSA family"),
   S("B8-R05", "shared-reference"), S("B8-R02", "shared-reference"), S("B4-R28", "merged", note="weekly SMA40w filter"),
   S("LAB-W5 CTX (BATCH-5 §6.0)", batch=5, pages="BATCH-5 §6.0; book pp.73-74, 86-87, 96, 105, 174",
     verdict="ADOPT (protocol)"),
   S("BATCH-7 §6.3 trend", batch=7, pages="BATCH-7 §6.3 (definition is ours)", verdict="ADOPT (feature)")],
  "L-REGIME", [
   V("A1 NIS CTX", "(C[s-1] - C[s-8])/ATR14 <= -1.0 and C[s-1] < EMA20[s-1] (DN; UP mirrors); arms T2 two falling pivot "
     "highs and lows (k = 3), T3 EMA20 slope over 5 bars < 0, T4 Caginalp-Laurent 3-bar MA falling over 6 bars", "NIS-C01"),
   V("A2 NIS MAJ", "HTF C > EMA50 and EMA50 rising over 3 HTF bars (15m->4h, 1h->4h, 4h->1d, 1d->1w)", "NIS-C01"),
   V("A3 NIS RANGE", "ER_20 < 0.30 and neither CTX", "NIS-C01"),
   V("A4 pivot state", "last two confirmed swing highs and lows per degree, tol 0.25 ATR; UP/DOWN/RANGE/MIXED", "B4-R05"),
   V("A5 gate comparators", "TSMOM sign(r_28d); side of the 1d SMA200", "B4-R05"),
   V("A6 bull regime", "1d C > SMA200 (SMA280 translated)", "B4-R34"),
   V("A7 Morris", "C > SMA10 and SMA10 rising over 3 bars", "B4-R39"),
   V("A8 VSA MT/ST", "MT: EMA20 > EMA50, EMA50 slope over 10 bars > 0, C > EMA50; ST: EMA8 > EMA21 and C > EMA21", "VSA-G01"),
   V("A9 LAB-W5 proxy", "HTF C > EMA50 > EMA200 UP; C < EMA50 < EMA200 DOWN; else FLAT", "LAB-W5 §6.0"),
   V("A10 Wyckoff trend", ">= 2 descending confirmed swing highs and lows in 100 bars, C < EMA50 with EMA50 falling over 10 "
     "bars, and range >= 8 ATR (DOWN; UP mirrors)", "BATCH-7 §6.3"),
   V("A11 Bulkowski prior trend", "trend_N = C[t0-5]/C[t0-5-N] - 1 vs +/- sig sqrt(N), N = 20/60; replication regime BTC 1d "
     "C > SMA200", "B8-R02, B8-R05"),
   V("A12 weekly filter", "weekly close > SMA40w", "B4-R28")],
  "ADOPT", "As a label and context it is ADOPT in BATCH-3 (NIS-C01) and BATCH-4 (B4-R05 label); as a direction gate it is "
  "LAB (B4-R05, VSA-G01). The canonical verdict covers the label; gate use goes through CIQ-REG-02.", "moderate",
  COMP_GATE + ["each arm against the others in the T016 ablation"], COST_FEATURE, RISK_FEATURE,
  "Phase 10 (T016, MI TfState).",
  ["UNRESOLVED: at least twelve trend or regime definitions are registered across batches 2, 3, 4, 5, 7 and 8. The canonical "
   "production state must be chosen by the T016 / CIQ-REG-02 ablation, not by authority; until then cross-family results are "
   "not comparable on 'with-trend' splits."])

R("CIQ-REG-04", "regime", "Universe breadth across the crypto perpetuals",
  "Point-in-time TRADING USD-M crypto perpetuals with full lookback (TradFi perpetuals excluded); closes; quote volumes.",
  "NA in -1000..1000; percentages; ratios.",
  "Advance = close > previous close. NA = 1000 (A - D)/(A + D); AD = cumulative NA. McClellan MO = EMA(alpha 0.10) - "
  "EMA(alpha 0.05) of NA; SI = cumulative MO; warm-up >= 3/alpha bars; NYSE thresholds refitted as percentiles. NH/NL over 90 "
  "days (record the young-listing bias). B_k = % of symbols with close > SMA_k, k = 70 and 210 days. TRIN = (A/D)/(AV/DV) on "
  "quote volume; Open Arms10 = (SMA10 A / SMA10 D)/(SMA10 AV / SMA10 DV); any zero component gives NO_SIGNAL. Narrow-rally "
  "flag: BTC up while the equal-weight basket and most alts are down. Lab signals only: SMA10(NL) crossing above SMA10(NH); "
  "B_k rising back above 30 or falling back below 70.",
  "Point-in-time universe including later-delisted symbols; all values from closed bars.",
  [S("B4-R46", "primary")], "Feature (TB4-e placeholder); its Lab signals go to L-REGIME.",
  [V("NH/NL cross", "SMA10(NL) above SMA10(NH)", "B4-R46", "Lab signal"),
   V("percent above MA", "B_70, B_210 recrossing 30/70", "B4-R46", "Lab signal")],
  "ADOPT", "Judge ADOPT vs skeptic LAB; settled as ADOPT for the features, shown to the brains only after an information test "
  "against the BTC trend state; any signal from it is LAB.", "weak",
  COMP_FEATURE + ["BTC trend state alone (crypto breadth is close to one factor)"], COST_FEATURE, RISK_FEATURE,
  "Phase 10 context.")

R("CIQ-REG-05", "regime", "Relative strength against BTC and sector baskets",
  "Closes of symbol A and benchmark B (BTC, ETH or an underlyingSubType basket) at the same timestamp.",
  "RS = ln(C_A / C_B).",
  "TURN = RS crosses its SMA20 on 1d (search 10-50) or breaks a trendline through confirmed RS pivots; RS BREAKOUT = RS above "
  "its last confirmed RS swing high; weekly sector ranking against BTC (sectors from underlyingSubType); FDR control on "
  "lead-lag tests. Lab arms: exit a long that fails to join a strong market (RS falling while BTC rises strongly, then a break "
  "of a small consolidation); confirm a signal with the same pattern on other timeframes and in sector peers, net of BTC beta. "
  "Ratio trades need Phase 5 two-leg execution and pay funding on both legs.",
  "Same-timestamp closes; pivots only after confirmation.",
  [S("B4-R45", "primary"), S("VSA-X02", "shared-reference"), S("W6-F12", "shared-reference"), S("B8P10-62", "arm"),
   S("B8-P01-014", "arm")], "T032 ledger",
  [V("RS turn / RS breakout", "declared variants", "B4-R45"),
   V("fail-to-join exit", "RS-based invalidation", "B8P10-62"),
   V("peer confirmation", "other timeframes and sector peers, net of BTC beta", "B8-P01-014")],
  "ALREADY PLANNED", "B4-R45, VSA-X02 and W6-F12 are ALREADY PLANNED (T032); B8P10-62 and B8-P01-014 are Lab arms inside "
  "it. Consistent.", "moderate", COMP_FEATURE + [C_RAND], COST + " Two-leg trades pay funding on both legs.", RISK,
  "Phase 10 features (T032); Phase 15 arms.")

R("CIQ-REG-06", "regime", "Intermarket context from TradFi perpetuals and rates",
  "Daily closes of BTC and XAUUSDT, oil, SPYUSDT, QQQUSDT, IWMUSDT, TBTUSDT; daily FRED rates.", "Rolling correlation rho.",
  "Rolling 60-day correlation of BTC with each series from past data only; weight a relation only when |rho| >= 0.3 holds over "
  "the last 3 windows; switch it off when the sign flips. Never counted as a hedge (Q10).",
  "Past windows only; FRED values as of their publication time.", [S("B4-R53", "primary")], "T040 feature",
  [], "ALREADY PLANNED", "Single source, ALREADY PLANNED (T040).", "weak", COMP_FEATURE, COST_FEATURE, RISK_FEATURE,
  "Phase 10 context (T040).", ["TradFi perpetual history is short."])

# ---------------------------------------------------------------- cycles
R("CIQ-CYC-01", "cycles", "Cycle-tuned indicator lengths and crest translation (causal only)",
  "Closed-bar closes; trailing window of 3 x the maximum period.", "Dominant period P_dom in bars; translation ratio r.",
  "P_dom from an autocorrelation periodogram on a trailing window, re-estimated every bar (Hilbert/MESA as a variant). "
  "Oscillator length = round(P_dom/2); MA pair (P_dom, P_dom/2). Translation for a completed cycle between confirmed troughs: "
  "r = (t_crest - t_trough1)/(t_trough2 - t_trough1); r > 0.5 is right-translated (bullish); live form: new cycle highs after "
  "0.5 x the expected period. Must beat fixed defaults (RSI14, 20/40 MAs) out of sample with identical exits; translation "
  "scored by AUC as a trend-health feature.",
  "Trailing windows only, under the T046/T064 leakage gate; a full-window FFT is banned.",
  [S("B4-R48", "primary")], "L-T046",
  [V("estimator", "autocorrelation periodogram; Hilbert/MESA variant", "B4-R48")],
  "STRATEGY-LAB CANDIDATE", "Judge LAB vs skeptic ALREADY PLANNED (T046) in BATCH-4; settled as LAB because tuning lengths is "
  "a separate test under T046's gate.", "weak", ["the same indicators at fixed default lengths", C_RAND], COST_FULL, RISK,
  "Phase 15 Tier 3.", ["Price spectra show no stable dominant cycle (Granger 1966); smoothing creates pseudo-cycles (Slutsky 1937)."])

R("CIQ-CYC-02", "cycles", "Cycles, seasonals, Fibonacci time counts, lunar and calendar lore",
  "Calendar dates; Fibonacci day counts; lunar phases; halving and presidential cycles; weekday effects.", "n/a",
  "Rejected as triggers, filters, sizing inputs or plan justifications: Fibonacci time counts (with five counts and +/-1 bar, "
  "15 of the first 89 bars fall in a window; with 8 anchors a random turn lands in one with probability 0.77), fixed cycles "
  "and Kondratieff, lunar rules, almanac and presidential seasonals, halving-cycle narratives, fitted cycle arcs, FFT cycle "
  "timing, and 'late-Friday moves reverse on Monday'. At most an optional event study into the weekly CME close, which never "
  "becomes a rule without a full Lab pass.",
  "Not applicable.",
  [S("B4P5-33", "primary"), S("B4P5-10"), S("W6P2-40")], "None.", [],
  "REJECT", "All three cards REJECT; B4-R48 also lists these as its rejected parts; TRIAGE T046 rejects FFT cycle timing.",
  "strong", ["Not applicable."], COST_NA, "Never an input to trading or sizing.", "Brain card (never cite as support).")

# ---------------------------------------------------------------- oscillators
R("CIQ-OSC-00", "oscillators", "Oscillators come second to the trend: the plan validator",
  "Plan record (entry type, side); major-degree trend state (CIQ-REG-03) or the 1d SMA200 side; regime label; oscillator states.",
  "Pass/reject.",
  "(1) Reject any plan whose entry is an overbought/oversold reading, a divergence or a histogram turn AGAINST the "
  "higher-timeframe trend, unless that exact counter-trend rule has passed the Lab on its own. (3) MATURE_TREND (>= 60 bars "
  "since the breakout, or price >= 3 ATR from SMA50): a divergence may tighten stops or exit. (4) RANGE (ADX < 20 and falling, "
  "ER <= 0.15): overbought/oversold re-cross signals are allowed both ways. (5) Act on a lower-timeframe oscillator signal only "
  "if the higher-timeframe state from its last closed bar agrees. Oscillators arm a setup and never trigger it alone; price "
  "structure overrides them. RSI and moving averages stay context features unless a rule passes. Protective exits are never "
  "blocked. Clause (2) EARLY_TREND (an overbought reading must not block an early-trend breakout) loosens rather than tightens "
  "and runs only as a Lab ablation.",
  "Trend state from bars before the decision bar; HTF from its last closed bar.",
  [S("B4-R35", "primary"), S("B4P5-48"), S("NIS-X07"), S("BUC-11", "merged", note="RSI and MAs stay context")],
  "Not a ledger (validator); clause (2) counted in L-T069.",
  [V("clause (2) EARLY_TREND", "within 20 bars of a breakout with ADX rising from below 20", "B4-R35", "Lab ablation")],
  "ADOPT", "B4-R35 ADOPT (without clause 2) and B4P5-48 ADOPT; NIS-X07 ALREADY PLANNED (RSI already a pinned context feature; "
  "stochastics and the MA oscillator one family with it). Compatible: the validator only blocks.", "moderate", COMP_GATE,
  COST_NA, RISK_FEATURE, "Phases 9-11 plan validator.")

R("CIQ-OSC-01", "mean-reversion", "Oscillator extremes: re-cross mean reversion in ranges (T069)",
  "RSI (CIQ-IND-00), slow stochastic 14/3/3, CCI20, z-score of close; regime label; ATR(14).",
  "Oscillator units; z in standard deviations; stop in ATR.",
  "Only in RANGE (CIQ-REG-01) and only through CIQ-OSC-00. RSI re-cross: buy when RSI_{t-1} < OS and RSI_t >= OS; sell when "
  "RSI falls back below OB; OS/OB = 30/70, in a bull regime (1d C > SMA200) OB = 80, in a bear regime OS = 20. Stochastic: "
  "buy when slow K crosses above slow D with both below 20; sell with both above 80. CCI OB/OS: short on the first close back "
  "below +100 (mirror). Z-score: z = (C - SMA_n)/sigma_n, entry when |z| returns inside k after exceeding it (k chosen out of "
  "sample, +/-3 default). One entry, stop at structure + 0.25 ATR, exchange-side; no adds.",
  "Oscillators and thresholds from bars <= t; percentile thresholds from trailing windows (MUR3-081).",
  [S("B4-R34", "primary"), S("B4-R36", "primary"), S("ratia-05", "rejected-arm"), S("NIS-X07", "shared-reference")],
  "L-T069 (also counts the B4-R18 range-fade branch, owned by chart patterns)",
  [V("RSI_WILDER 14", "default", "B4-R34"), V("RSI lengths", "9, 5, 7, 21, 28 declared; P_dom/2 via CIQ-CYC-01", "B4-R34"),
   V("RSI_SMA", "book's averaging", "B4-R34"),
   V("slow stochastic 14/3/3", "K/D cross below 20 / above 80", "B4-R36"),
   V("CCI OB/OS", "first close back below +100 (RANGE only)", "B4-R36"),
   V("z-score", "|z| threshold chosen OOS", "TRIAGE T069"),
   V("Ratia RSI 30/70 as coded", "long-only, buys every hour the condition holds, no stop", "ratia-05",
     "rejected arm (averaging down, M§26)")],
  "STRATEGY-LAB CANDIDATE", "B4-R34 and B4-R36 LAB in T069; ratia-05 REJECT applies to its coded form (its 'best' result is "
  "an exposure effect in a falling market); NIS-X07 ALREADY PLANNED as context. Both hold.", "weak",
  [C_CASH, C_HOLD, C_RAND, "the same rule without the RANGE gate", "opposite trade on the same events (follow vs fade)"],
  COST_FULL, RISK + " Mean reversion fails in trends and cascades: crash replay mandatory.", "Phase 15 Tier 3 (T069).",
  ["RSI and stochastics are highly correlated; agreement is weak extra evidence. Short-term reversal in crypto is concentrated "
   "in illiquid coins: report by liquidity tier."])

R("CIQ-OSC-02", "oscillators", "With-trend oscillator signals: RSI midline and CCI breakout",
  "RSI, CCI20 (CIQ-IND-00); trend state.", "Oscillator units.",
  "RSI midline: a cross of 50 in the trend direction; pullback lows holding >= 50 are a trend-health feature. CCI breakout "
  "(Lambert): long on a cross above +100, exit on a cross below 0 (our exit choice); short mirrors. The two CCI readings (OB/OS "
  "in CIQ-OSC-01 and breakout here) are mutually exclusive, pre-declared variants: never switch after seeing results.",
  "Values from bars <= t.", [S("B4-R34", "primary", note="midline (c)"), S("B4-R36", "primary", note="Lambert breakout")],
  "L-T069", [V("RSI midline", "cross of 50 with the trend", "B4-R34 (c)"),
             V("CCI Lambert", "cross above +100; exit below 0", "B4-R36")],
  "STRATEGY-LAB CANDIDATE", "Both LAB in BATCH-4 (Tier 3). Chong & Ng 2008 (RSI-50 on FT30) is UNVERIFIED.", "weak",
  [C_TSMOM, C_PMA, C_T162, C_RAND], COST_FULL, RISK, "Phase 15 Tier 3.")

R("CIQ-OSC-03", "oscillators", "Divergences and failure swings, built causally",
  "Confirmed price pivots P1, P2 (swing-structure engine, k = 1.5 or fractal N = 3); oscillator X in {RSI14, slow D14, PPO, "
  "CCI20, CVD}; extreme zones.", "Oscillator units; bars.",
  "BEARISH: confirmed price highs P1 < P2 with X(P2) < X(P1) - delta, X read at the pivot bar or its extreme within +/-2 bars, "
  "5 <= t_P2 - t_P1 <= 60 bars, X(P1) in its extreme zone (RSI >= 70, D >= 80, PPO >= q90, CCI >= 100). SIGNAL TIME = "
  "confirm_time(P2). Setup only; trigger within 10 bars when X breaks its middle trough or a with-direction cross occurs "
  "(K < D, MACD < signal). RSI failure swing: RSI swing high H1 > 70 (5-point RSI zigzag), swing low L1, a lower next peak, "
  "then SELL when RSI < L1 (bottom mirrors below 30). Two-step: stage 1 (lower second RSI peak while price makes a higher high) "
  "allows defensive action on existing positions only; stage 2 is the failure-swing trigger. Tested first as an exit or stop "
  "tightener on existing trend trades; entries only if the exit use shows value and only through CIQ-OSC-00.",
  "Signals stamped at the confirmation of P2, never at the pivot bar.",
  [S("B4-R33", "primary"), S("B4-R34", "merged", note="failure swing (b), two-step (d)"),
   S("B4-R36", "merged", note="stochastic divergence (b)")],
  "L-T069 (every oscillator x lookback x pivot mode is a logged trial)",
  [V("oscillator choice", "RSI14, slow D14, PPO, CCI20, CVD", "B4-R33"),
   V("RSI failure swing", "5-point RSI zigzag", "B4-R34 (b)"),
   V("stochastic divergence", "on slow D with a K/D trigger, expires after 10 bars", "B4-R36 (b)"),
   V("W5 OB_CHANNEL comparison", "RSI(14) > 70 at equal event counts as the comparator for the Weis channel feature",
     "BATCH-5 §6.20", "reference arm")],
  "STRATEGY-LAB CANDIDATE", "LAB in BATCH-4; no systematic test of divergence was found.", "weak",
  COMP_OVERLAY + [C_T162], COST_FULL, RISK_EXIT + " Counter-trend entries only through CIQ-OSC-00.",
  "Phase 11 exit study first; Phase 15 Tier 3.")

R("CIQ-OSC-04", "oscillators", "MACD and PPO only as an ablation against the EMA stack",
  "MACD, SIG, HIST, PPO (CIQ-IND-00); MI-F01 EMA stack.", "Price units; PPO in %.",
  "Entry arm: HIST sign change, with a buy cross at PPO <= q10 (rolling 365 days) rated best quality, tested against the "
  "MI-F01 EMA-stack baseline with identical exits. The zero-line cross is the EMA12/26 crossover arm of CIQ-MA-01. The "
  "histogram turn exit is an arm of CIQ-EXIT-01. Weekly MACD state may act only as a filter through CIQ-OSC-00 clause 5. MACD "
  "is added as a feature only if the ablation shows value beyond the EMA stack. MACD as a lagging confirmation of candles is "
  "not used.",
  "Warm-up >= 90 bars; quantiles from trailing windows.",
  [S("B4-R37", "primary"), S("ratia-04", "rejected-arm"), S("NIS-X08", "negative-prior")], "L-TB4b",
  [V("HIST sign change", "entry arm vs EMA stack", "B4-R37 (a)"),
   V("Ratia MACD-above-signal state rule", "long while MACD > signal, 10 settings", "ratia-04",
     "rejected arm (worst method in the study)")],
  "STRATEGY-LAB CANDIDATE", "ratia-04 REJECT (standalone state rule) and NIS-X08 KNOWLEDGE ONLY ('candles lead MACD' is true "
  "by construction) vs B4-R37 LAB (ablation and exit variant). Both hold: no standalone MACD trigger; MACD enters only if the "
  "ablation beats the EMA stack, as BATCH-1 §6 already required.", "weak",
  ["MI-F01 EMA-stack baseline with identical exits", "EMA12/26 crossover (CIQ-MA-01)", C_RAND], COST_FULL, RISK,
  "Phase 15 ablation (Tier 3).")

R("CIQ-EXIT-01", "exits", "Indicator-based exit overlays: Parabolic trail, histogram turn, mature-trend divergence",
  "An open position from a passed base strategy; Parabolic SAR; MACD HIST; divergence states; RSI two-step stage 1.",
  "Price; ATR.",
  "Parabolic SAR (Wilder 1978: AF 0.02, step 0.02, max 0.20; SAR may not pass the prior two lows or highs; on closes or mark "
  "price) as a trailing exit added to the fixed stop. HISTOGRAM TURN: HIST > 0 and falling for two bars after a confirmed HIST "
  "peak = WEAKENING: tighten or take partial profit on longs (mirror). MATURE_TREND divergence (CIQ-OSC-00 clause 3): tighten "
  "or exit. RSI two-step stage 1: defensive action on existing positions only. An always-in-the-market SAR is rejected.",
  "Overlay states from closed bars; never re-evaluated with later data.",
  [S("B4-R41", "primary", note="Parabolic as a trailing exit"), S("B4-R37", "merged", note="histogram turn (c)"),
   S("B4-R35", "merged", note="clause 3"), S("B4-R34", "merged", note="two-step stage 1")],
  "T006 exit-variant ledger (Phase 11 exit study)",
  [V("Parabolic trail", "AF 0.02/0.02/0.20", "B4-R41"), V("histogram turn", "two falling HIST bars after a peak", "B4-R37 (c)"),
   V("always-in SAR", "stop-and-reverse system", "B4-R41", "rejected arm")],
  "STRATEGY-LAB CANDIDATE", "B4-R41 adopts the inputs and treats the Parabolic as a Lab exit variant under T006; B4-R37's "
  "histogram turn is an exit variant. Consistent.", "weak",
  COMP_OVERLAY + ["plain opposite-crossover exit"], COST_FULL + " Tightening adds turnover and whipsaw cost.", RISK_EXIT,
  "Phase 11 exit study; Phase 15.")
