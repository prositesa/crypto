"""Validation, testing and quant-method rules (Chan, Ratia, Bucek and every batch's protocol)."""
from common import (R, S, V, COST, COST_FULL, COST_NA, COMP_STD, COMP_GATE, C_CASH, C_HOLD, C_RAND, C_T162,
                    C_TSMOM, C_PMA, RISK, RISK_FEATURE)

SUB = "validation-and-testing"

# Protocol references that have no card of their own
P_B1 = lambda role="merged": S("BATCH-1 §7.0", role, batch=1, pages="BATCH-1 §7.0 (protocol is ours)",
                               verdict="STRATEGY-LAB CANDIDATE (shared T162 rules)")
P_LP = lambda role="merged": S("LP (BATCH-2 §6.7)", role, batch=2, pages="BATCH-2 §6.7 (protocol is ours)",
                               verdict="ADOPT (protocol)")
P_W5 = lambda role="merged": S("LAB-W5 (BATCH-5 §6.0)", role, batch=5, pages="BATCH-5 §6.0 (protocol is ours)",
                               verdict="ADOPT (protocol)")
P_B6 = lambda role="merged": S("BATCH-6 §6.8 protocol", role, batch=6, pages="BATCH-6 §6.8 (protocol is ours)",
                               verdict="ADOPT (protocol additions)")
P_CM1 = lambda role="merged": S("CM-1 (BATCH-7 §6.8)", role, batch=7, pages="BATCH-7 §6.8 (cost model is ours)",
                                verdict="ADOPT (cost model)")
P_VP1 = lambda role="merged": S("VP-1 (BATCH-7 §6.9)", role, batch=7, pages="BATCH-7 §6.9 (protocol is ours)",
                                verdict="ADOPT (protocol)")

R("CIQ-VAL-01", SUB, "Point-in-time integrity: leakage, staleness and event-time tests",
  "Every feature, state, signal, stop and label f computed at decision bar t; closed klines only (kline flag x = true); "
  "pivot confirm_time; event records (event, candidate_bar, confirm_bar, values).",
  "Pass/fail flags counted in leakage_flags (STALE_SIGNAL, LEAK_FUTURE, LEAK_TRUNCATION).",
  "(1) Truncation invariance: at >= 1,000 random (symbol, t) points, f(data[:t]) must equal f evaluated on the full series. "
  "(2) Future perturbation: delete or perturb every bar after t; nothing stamped at or before t may change. "
  "(3) Staleness canary: change only the newest closed bar before t; every feature that lists that bar as an input must "
  "change at t, else STALE_SIGNAL. (4) Confirm-time shift: moving any pivot's confirm_time one bar earlier must change "
  "downstream results. (5) Event time: an event is visible only when confirm_bar <= t; names that depend on later price "
  "are written at the confirming bar and never back-filled. (6) Alignment: the decision row's feature as_of equals the "
  "close of the decision bar; the fill is at the next open plus latency; signal and price share one frame index, with no "
  "index-offset arithmetic. (7) NaN, None or inf inputs give UNKNOWN or NO_TRADE, never a comparison result. "
  "(8) Thresholds, quantiles, medians and percentile bands come only from trailing or training-fold windows; centred "
  "moving averages, two-sided filters and full-window FFTs are banned. (9) Higher-timeframe values come only from their "
  "last closed bar. (10) Signals and fills are plotted on price for sample windows before any number is trusted.",
  "This rule is the guard. LR 8.3 requires zero leakage flags before LAB_to_PAPER.",
  [S("ratia-07", "primary"), S("BUC-20"), S("MUR3-061"), S("MUR3-081"), S("NIS-C04"), S("W5P1-09"), S("B7P3-09"),
   S("VSA-M01", "shared-reference"), S("B4-R01", "shared-reference"), S("B8-R00"), P_VP1(), P_LP()],
  "Not a ledger: a CI gate in the Phase 12 backtester.",
  [V("STALE_SIGNAL canary", "change only the newest closed bar before t", "ratia-07"),
   V("future-perturbation canary", "perturb or delete bars after t", "NIS-C04 #11, B8-R00, LP #3"),
   V("truncation invariance", "1,000 random (symbol, t) points", "VP-1 #1"),
   V("confirm-time shift", "pivot confirm_time minus one bar must change results", "B4-R01"),
   V("event-time CI case", "events visible only at confirm_bar", "VSA-M01, W5P1-09, B7P3-09")],
  "ADOPT", "All batches agree. BATCH-1 adopted the staleness canary (ratia-07); later batches added truncation invariance "
  "(VP-1), future perturbation (NIS-C04, B8-R00), confirm-time shift (B4-R01) and event time (VSA-M01, B7P3-09). The four "
  "canaries catch different bugs (ratia-07 notes that perturbation canaries miss stale reads), so all four are kept.",
  "strong", ["Not applicable: a pass/fail gate."], COST_NA, RISK_FEATURE,
  "Phase 12 backtest CI (LR 6.4 no-look-ahead row); Phase 10 feature tests.")

R("CIQ-VAL-02", SUB, "Benchmarks and the comparator set every Lab rule must beat",
  "Candidate strategy returns in R, net of CM-1 costs; comparator returns on the same symbols, dates, timeframe, side, "
  "stop, target and time exits.",
  "OOS net expectancy lower bound in R; deflated-Sharpe-corrected comparison; baseline p-value.",
  "COMP-STD: (a) cash / NO_TRADE at 0R; (b) buy-and-hold and short-and-hold of the same perpetual at matched volatility "
  "with fees and funding; (c) matched random entries (side mix, frequency, time in market, holding time, stop/target "
  "geometry, symbol, hour-of-week, ATR decile; >= 1,000 seeds) plus a sanity check that each symbol's random baseline "
  "tracks its own price path; (d) T162 Donchian with identical stops and exits; (e) COMP-TSMOM; (f) COMP-PMA. Rule-specific "
  "twins: a price-only twin for any volume condition and a shuffled-volume placebo (one-day blocks within the symbol); the "
  "ungated arm for any gate; the no-overlay arm for any overlay; a random veto with the same block rate for any veto; the "
  "opposite trade on the same events (fade against follow); stage-1 matched controls and a label-permutation null for "
  "event studies; a known-null canary (random 'patterns' at the same frequency must show no edge); a causal EMA or Kalman "
  "baseline for adaptive filters; an SMA crossover with the same ATR stop (BATCH-1 §7.0). Pass: the OOS expectancy lower "
  "bound beats cash after costs AND the candidate beats (c)-(f) and its own twins after the deflated-Sharpe correction.",
  "Comparators are computed with exactly the candidate's causal inputs, fills and exits (CIQ-VAL-01, CIQ-VAL-06).",
  [S("ratia-08", "primary"), S("B8-R00"), S("B8-R56"), S("B4-R00"), S("NIS-C04"), P_B1(), P_LP(), P_VP1(), P_W5(),
   S("CHAN2E-01", "shared-reference", note="random skip filter is the comparator for the metalabeling role")],
  "Not a ledger: report rows and a gate condition in LR 6.2 / 8.3.",
  [V("COMP-TSMOM arm A", "vol-scaled sign(r_28d)", "B4-R00"),
   V("COMP-TSMOM arm B", "sign of 20- and 60-bar returns", "B8-R00"),
   V("COMP-PMA", "price-to-MA sign rule (Detzel et al. 2021)", "B8-R00 (c)"),
   V("SMA-crossover comparator", "same ATR stop and exits as the candidate", "BATCH-1 §7.0"),
   V("price-only twin, shuffled-volume placebo", "for every volume-conditioned rule", "LP (a), (f); VP-1 #5"),
   V("known-null canary", "random patterns at the same frequency", "NIS-C04 #1"),
   V("opposite trade on the same events", "fade against follow", "LAB-W5 #6, T029")],
  "ADOPT", "BATCH-1 judge ADOPT vs skeptic ALREADY PLANNED was settled as ADOPT (LR 6.2 lacked cash, hold, exposure "
  "matching and the sanity check). BATCH-4 and BATCH-8 then added the TSMOM and price/MA comparators. The two TSMOM "
  "comparator specs (B4-R00 sign(r_28d); B8-R00 20/60-bar) are both kept and a candidate must beat both, which is stricter.",
  "moderate", ["This rule defines the comparators."], COST, RISK_FEATURE,
  "Phases 12/15 Lab reports and the LAB_to_PAPER gate.",
  ["COMP-PMA has no frozen lookback in BATCH-8; freeze it before the first Stage 2 run (see CIQ-MOM-02)."])

R("CIQ-VAL-03", SUB, "One trial ledger per family, pre-registration and multiple-testing control",
  "Every run: rule id, version, variant, timeframe, family, RAW/VOL threshold set, grid point, symbol tier.",
  "Trial counts; deflated Sharpe (DSR); PBO; SPA / reality-check p; Benjamini-Hochberg q.",
  "Each rule x variant x timeframe x family x RAW/VOL x grid point is one trial, registered before any result is viewed, "
  "in exactly one family ledger. Defaults run first (funnel and leakage report) before any grid; at most 6 searched "
  "parameters per rule stage; structural parameters (pivot k, zigzag size) frozen per timeframe before any entry rule is "
  "fitted. Authors' contradictions and differing settings become named, counted settings under one canonical rule; none is "
  "chosen by authority. Gate statistics over the whole ledger: DSR >= 0.95, PBO <= 0.20 from CPCV (6 groups, 2 test), "
  "Hansen SPA or White's reality check, Benjamini-Hochberg q = 0.1 on stage-1 p-values. Stage-2 budget about 20 trials per "
  "Tier A family. Every indicator constant is pinned and versioned in the Fact method_id. A flat parameter grid means no "
  "edge, not robustness. Combining indicators multiplies trials. Self-adjustment may tune only pre-registered parameters, "
  "only through the Lab and PAPER gates.",
  "Pre-registration timestamps precede the first result read; the ledger is append-only.",
  [S("ratia-17", "primary"), S("ratia-20"), S("BUC-19"),
   S("BUC-21", batch=1, pages="printed pp.14-15", verdict="ALREADY PLANNED", note="curve fitting; item without a card"),
   S("W6P2-53"), S("B8P02-22"), S("HS1-P16", "shared-reference"), S("NIS-C04"), S("B4-R00"), S("B8-R00"),
   P_VP1(), P_LP(), P_B6()],
  "Defines the ledgers: L-T162, L-TB4b (trend/momentum), L-T069 (oscillators), L-T110 (compression and bands), "
  "L-CANDLE (BATCH-3 'T163'), L-WINDOW (BATCH-3 'T164'), L-REGIME (T016 ablation), L-T046 (cycles).",
  [V("defaults-first", "funnel and leakage report before any grid", "VP-1 §6.10, B4 §6.11"),
   V("parameter cap", "<= 6 searched parameters per stage", "VP-1 §6.10, LP §6.8, B4 §6.11"),
   V("Stage-2 budget", "about 20 trials per Tier A family", "B8-R00")],
  "ADOPT", "The core (T113, LR 6.3) is ALREADY PLANNED in every batch (ratia-17, ratia-20, BUC-19, B4-R00). The additions "
  "adopted here (contradictions as counted settings W6P2-53, one ledger per family, the trial budget, frozen definitions "
  "B8P02-22) only make promotion harder, so the canonical verdict is ADOPT. HS1-P16 rejects the vendor claim that VSA "
  "needs no parameters and supports this rule.",
  "strong", ["Not applicable: a statistical control."], COST_NA, RISK_FEATURE,
  "Phases 12/15 (LR 6.3, T113).",
  ["Ledger numbering: BATCH-3's T163 (candles) collides with BATCH-7's T163 (Wyckoff) and BATCH-3's T164 (window zones) "
   "collides with BATCH-2/6's T164 (VSA). Placeholder names are used here until the integrator renumbers."])

R("CIQ-VAL-04", SUB, "Walk-forward splits, the shared holdout and regime coverage",
  "Binance futures history from 2019-09; per-fold training and test windows; CPCV groups.",
  "Months of train/test; fold sign; final-holdout result.",
  "Rolling walk-forward with 12 months train and 3 months test in 3-month steps on 4h and 1d (declared shorter windows: "
  "6m/1m on 1h, 2m/2w on 15m). Parameters, thresholds, medians and quantiles are fitted on training folds only. CPCV for PBO. "
  "One final holdout, shared by every family and untouched until the primary specs are frozen. Path-dependent rules use "
  "randomised start dates. Coverage of at least three regimes (crypto bull, bear and chop); a result from one regime stays "
  "REGIME_SPECIFIC. Testing on the full sample with no holdout, and adding costs at the end, is rejected.",
  "Training folds end before test folds start; purge and embargo overlapping labels.",
  [S("ratia-16", "primary"), S("M6-77"), S("BUC-36"), S("NIS-C04"), S("B4-R00"), S("B8-R56"), P_VP1(), P_LP(), P_W5()],
  "Not a ledger.",
  [V("NIS-C04 split", "18-month train / 6-month test; last 12 months untouched", "NIS-C04 #4", "superseded arm"),
   V("VP-1 split", "12m/3m; last 9-12 months held out", "VP-1 #3, LP #6, B4-R00"),
   V("LAB-W5 split", "12m/3m; fixed holdout 2025-10-01 to end of data", "LAB-W5 #3"),
   V("short-timeframe windows", "6m/1m on 1h; 2m/2w on 15m", "B4-R00")],
  "ALREADY PLANNED", "Walk-forward and holdout are T113 / M§34-35 in every batch. M6-77 (Schutzman's full-sample practice) "
  "is REJECT as a practice and confirms this rule. The batches differ only on window lengths and the holdout definition; "
  "12m/3m is used by batches 2, 4, 5, 6 and 7, so it is canonical; the holdout definition is an open conflict.",
  "strong", ["Not applicable."], COST_NA, RISK_FEATURE, "Phases 12/15.",
  ["UNRESOLVED: holdout definition differs (NIS-C04 last 12 months; VP-1 last 9-12 months; LAB-W5 fixed 2025-10-01 to end). "
   "Recommended: one fixed-date holdout from 2025-10-01 shared by all families, decided by the LR owner (GOVERN).",
   "UNRESOLVED: LAB-W5 runs the 2025-10-10 crash replay only at holdout time, while BATCH-1, VP-1 and B8-R00 list it as a "
   "development replay. If the shared holdout contains 2025-10-10, every family must defer that replay to holdout time."])

R("CIQ-VAL-05", SUB, "Sample-size floors, dependence and effective N",
  "Trade or event list with timestamps across symbols; per-trade R.",
  "Counts: raw trades, pooled OOS trades, distinct event days, n_eff; R mean and standard deviation.",
  "Gate floors (all that apply): at least 200 pooled OOS trades, 365 days and 3 regimes (LR 8.3); at least 50 distinct event "
  "days for event rules; n_eff >= 300 per family x timeframe for candle-pattern families, measured with a timestamp-clustered "
  "bootstrap; at least 30 per reported cell. Below a floor the result is INSUFFICIENT DATA (M§41) with no further tuning or "
  "loosening. Inference uses a date- or week-block bootstrap because perpetuals co-move with BTC (TRIAGE T093 measured an "
  "effective N of 1.18 for four crypto longs); report raw count beside effective N. Report the trades needed to prove an edge, "
  "n = (1.645 x sd_R / mean_R)^2 (mean 0.1R with sd 1.5R needs about 610 trades). Slow strategies pool across symbols.",
  "Clusters are formed from timestamps only, never from outcomes.",
  [S("CHAN2E-07", "primary"), S("BUC-26"), S("NIS-C04"), S("B8-R00"), S("B8-R56"), P_VP1(), P_W5(), P_B6()],
  "Not a ledger.",
  [V("timestamp-clustered n_eff >= 300", "candle families", "NIS-C04 #7"),
   V(">= 200 OOS trades per rule-tier-timeframe", "VSA/Wyckoff/pattern families", "VP-1 #4, LP #6"),
   V(">= 50 distinct event days", "event rules", "LAB-W5 #9"),
   V("date-clustered (one market day = one observation)", "pattern families", "B8-R00"),
   V("calendar-week block bootstrap", "trade-level P&L", "VP-1 #4")],
  "ALREADY PLANNED", "LR 8.3 and M§41 already set floors (CHAN2E-07, BUC-26 ALREADY PLANNED). The batch additions are "
  "compatible floors, not contradictions; the canonical rule applies every floor that fits the rule and gates on the most "
  "conservative effective N.", "strong", ["Not applicable."], COST_NA, RISK_FEATURE, "Phases 12/15 (LR 8.3, M§41).")

R("CIQ-VAL-06", SUB, "Cost, fill and funding model for every backtest",
  "commissionRate per symbol; slippage bucket or T012 book walk; fundingRate history; markPrice; 1m klines for intrabar order.",
  "bps per side; R per trade; funding cash flows in quote currency.",
  "Decision at the close of t; fill at the open of t+1 plus latency (CM-1: bar close + 1 s; BATCH-1 sensitivity arm "
  "100-500 ms). Taker fee from commissionRate on every taker fill (default 5 bps per side); maker fee only when price trades "
  "through the limit by at least one tick. Slippage: T012 book walk, else BTC/ETH 1 bp, top-50 5 bps, median perpetual "
  "12 bps, tail 30+ bps, doubled on crash days and stressed on climax or shock bars. Round trip about 12 bps on BTC and "
  "about 35 bps on the median pair at 10k notional. Protective stops: reduce-only STOP_MARKET triggered on MARK fills as a "
  "market order on LAST at the worse of trigger and next trade, plus 2x slippage (10x in crash replay); a 3x stress arm "
  "is run for every family. A stop and a target in the same bar: the stop counts first. Funding at every timestamp held, at "
  "the symbol's actual interval and rate, signed by side, reported apart from price P&L. Quarterlies exit 48 h before "
  "delivery (D-05); no pattern spans a roll. Reports: gross beside net, cost per trade in R by timeframe and liquidity tier, "
  "cost share of gross profit, long and short apart, break-even cost per trade, average trade > 2x round-trip cost as a "
  "report row. A timeframe whose median cost exceeds 0.15R for a tier is dropped for that tier.",
  "Fills use only prices after the decision timestamp; intrabar order comes from 1m data, never inferred from H and L.",
  [P_CM1("primary"), P_B1(), S("ratia-12"), S("BUC-06"), S("B4-R00"), S("NIS-C03"), S("W5P3-75"),
   S("VSA-D01", "shared-reference"), P_W5(), P_LP(), S("B8-R00"), S("B4-R52")],
  "Not a ledger.",
  [V("NIS-C03 cost estimate", "5 bps taker + 2.4 bps half-spread per side, about 15 bps round trip on the median perpetual",
     "NIS-C03 §7.0C", "superseded arm"),
   V("stop slippage 3x", "NIS-C03 stop fill stress", "NIS-C03", "stress arm for all families"),
   V("latency 100-500 ms", "sampled latency", "BATCH-1 §7.0", "sensitivity arm")],
  "ALREADY PLANNED", "Every batch treats the cost model as planned (LR 6.4, T051, T039). BATCH-3's 15 bps median-pair hurdle "
  "omits the book-walk impact at notional and is superseded by CM-1's 35 bps, which matches the TRIAGE probes and is used by "
  "batches 2, 4, 5, 6, 7 and 8. NIS-C03's 3x stop slippage becomes a stress arm for all families rather than a family default, "
  "so comparators stay comparable.", "strong", ["Not applicable."], COST, RISK_FEATURE, "Phases 5/12 (LR 6.4).")

R("CIQ-VAL-07", SUB, "Robustness checks and mandatory report rows",
  "Per-trade records (entry, exit, side, R, MAE, MFE, holding time, costs, funding); monthly R; regime and tier labels.",
  "R per month; shares; signs per sub-period, symbol and anchor.",
  "Every Stage-2 report shows: (1) profit concentration: R per calendar month, best month's share and best 5 trades' share; "
  "OOS expectancy lower bound recomputed without the best month and without the top 1, 3 and 5 trades; CONCENTRATED flag "
  "when a removal takes the bound to <= 0 or one month exceeds a policy share (0.4 proposed); the flag can block but never "
  "cause a promotion. (2) Plateau: every +/-20% neighbour keeps the sign and >= 50% of the chosen expectancy; a one-step "
  "neighbourhood keeps the sign. (3) Sub-periods: positive in >= 3 of 4 equal disjoint sub-periods; pre-2021 and post-2021 "
  "apart. (4) Cross-symbol: positive in >= 60% of eligible symbols with effective N; with and without the single top outlier "
  "symbol; medians across symbols; liquidity terciles of 30-day median quote volume. (5) Bar-boundary anchors: 1d bars cut "
  "at 00:00/04:00/08:00/12:00/16:00/20:00 UTC and 4h bars at +1/+2/+3 h; the sign must hold at every anchor. (6) Regime "
  "split by causal BTC regime; BTC-beta-adjusted and equal-weight-universe excess returns. (7) Long and short apart; fit long "
  "and short parameters separately. (8) Full denominator: every raw signal, filtered, cancelled, expired or never-triggered "
  "candidate with its counterfactual outcome; state funnels. (9) Capture ratio against any published perfect-trade number. "
  "(10) Objectivity: two independent implementations give identical signals; signals plotted on price. (11) R accounting "
  "with the sign flipped for shorts; drawdown depth and time under water; profit factor as a report row only (never "
  "replacing DSR or PBO). Turning any row into a promotion gate is a GOVERN change (LR 9).",
  "Every split label (regime, tier, anchor) is computed causally.",
  [S("BUC-05", "primary"), S("B4-R52"), S("BUC-22"), S("ratia-14"), S("ratia-15"), S("ratia-18"), S("NIS-C04"),
   S("W5P1-69"), S("B8-R03", "shared-reference"), S("B8-R04", "shared-reference"), S("B8-P12-15"), S("B8-P12-13"),
   S("W6A-034", "shared-reference"), S("B8P08-53", "shared-reference"), S("B4-R00"), P_VP1(), P_LP(), P_W5(),
   S("CHAN2E-11", "merged")],
  "Not a ledger.",
  [V("CONCENTRATED share", "0.4 of total R from one month (proposed policy key)", "BUC-05"),
   V("profit factor report threshold", "1.5 proposed (Murphy cites 2.0)", "B4-R52", "report row only"),
   V("daily-boundary shift", "UTC 00:00 vs 12:00", "B8-R03"),
   V("volume-basis rerun", "quote volume, base volume, trade count; reject on OOS sign flip", "LP #9")],
  "ADOPT", "BUC-05 and B4-R52 are ADOPT as report rows in their batches; the others are ALREADY PLANNED rows (ratia-14, -15, "
  "-18, BUC-22) or ADOPT measurements (W5P1-69, B8-P12-15). No batch disagrees; all rows can only hold a candidate back.",
  "strong", ["Not applicable: report rows."], COST_NA, RISK_FEATURE, "Phases 12/15/17 reports.",
  ["The CONCENTRATED share (0.4) and profit-factor threshold are proposals; making them gates needs GOVERN (LR 9)."])

R("CIQ-VAL-08", SUB, "Crash replay and the promotion path",
  "Historical crash windows; markPriceKlines; liquidation prices under isolated margin; user limits.",
  "Pass/fail: LIQUIDATION_PATH, loss within user limits.",
  "Crash replays with 10x stop slippage and outage gaps on 2020-03-12, 2021-05-19, 2022-06-13, 2022-11-08/09 and "
  "2025-10-10 (union of all batches). Pass: no LIQUIDATION_PATH and losses within the user's limits. Promotion: the LR 8.3 "
  "LAB_to_PAPER keys (>= 200 pooled trades, 365 days, 3 regimes; OOS expectancy lower bound >= 0 under stressed costs; "
  "DSR >= 0.95; PBO <= 0.20; baseline p <= 0.05; Monte Carlo drawdown percentile <= 0.30; zero leakage flags), the "
  "comparators of CIQ-VAL-02, no CONCENTRATED flag, the family's own floors (CIQ-VAL-05), then PAPER as a Challenger "
  "(M§37), then M§77 before any live trade. A rule is used only in the families and timeframes where it passed.",
  "Replays use only data the strategy could see at each bar; outage gaps are injected, not removed.",
  [P_B1("primary"), S("NIS-C04"), S("B4-R00"), P_VP1(), P_W5(), P_LP(), S("B8-R00")],
  "Not a ledger.",
  [V("three-date replay", "2020-03-12, 2021-05-19, 2025-10-10", "BATCH-1 §7.0, VP-1 #11, B8-R00", "subset"),
   V("five-date replay", "adds 2022-06-13 and 2022-11-08/09", "NIS-C04 #13, B4-R00"),
   V("NIS PAPER minimum", "at least 60 days or 100 signals with realised costs", "NIS-C04 #14", "proposal"),
   V("B4 PAPER minimum", "formaliser's 8 weeks or 30 paper trades as a floor inside PAPER", "B4-R00", "proposal")],
  "ALREADY PLANNED", "T079, LR 8.3 and M§77 exist; batches differ only in the crash-date list, resolved as the union "
  "(stricter), and in proposed PAPER minimums, which belong to the LR / M§77 owner.",
  "strong", ["Not applicable."], COST, RISK_FEATURE, "Phases 12/13/16 (T079, LR 8.3, M§77).",
  ["UNRESOLVED: PAPER minimum length differs (NIS-C04 '60 days or 100 signals'; B4-R00 '8 weeks or 30 trades' as a floor). "
   "The LR 8.3 / M§77 value governs; neither batch value may shorten it."])

R("CIQ-VAL-09", SUB, "Golden tests, objectivity and fully encodable rules",
  "Hand-computed fixtures (for example about 200 bars with known trades); synthetic OHLCV with labelled positives and negatives; "
  "the run manifest.",
  "Pass/fail.",
  "(1) Golden backtests: hand-computed expected trades for small fixtures (for example a Donchian spec on about 200 bars) in "
  "the Phase 12 acceptance tests. (2) Detector golden tests on hand-labelled synthetic OHLCV, positive and negative cases. "
  "(3) Patterns and indicators are detected from numeric OHLC only, never from chart images. (4) Strategy descriptions are "
  "generated from the spec actually run (run manifest), never written by hand. (5) Only fully encodable rules may become "
  "triggers: every plan names its trigger, exit, invalidation and sizing input and is versioned; a plan that names an "
  "undefined pattern gets no trigger and becomes NO_TRADE. (6) Book formulas are re-derived, not copied (see CIQ-IND-00).",
  "Fixtures are frozen before the code under test is written.",
  [S("CHAN2E-08", "primary"), S("ratia-19"), S("CHAN2E-09"), S("BUC-30"), S("M4-064"), S("B4-R52"), S("B8-R00")],
  "Not a ledger.", [],
  "ADOPT", "CHAN2E-08, ratia-19, CHAN2E-09 and BUC-30 are ALREADY PLANNED (LR 6.1/6.4, M§36); M4-064 and the B4-R52 "
  "objectivity row are ADOPT. The adopted parts are tests that can only block, so the canonical verdict is ADOPT.",
  "strong", ["Not applicable."], COST_NA, RISK_FEATURE, "Phase 12 acceptance tests; Phases 9-11 plan schema.")

R("CIQ-VAL-10", SUB, "The brains' role: metalabeling validated setups, never direction calls",
  "A named, Lab-validated Strategy Spec or MI setup id and its next base signal; brain decision (take, skip, shrink) and "
  "stated confidence; realised or counterfactual R.",
  "Precision, recall, expectancy gain in R; reliability per bucket.",
  "For each base signal of a validated setup the brains may only take, skip or shrink it by a downward-only factor. Record "
  "every base signal, decision and confidence; label with real R if taken or HYPOTHETICAL counterfactual R if skipped "
  "(LR-13). Report gain over the spec-only book and over a random skip filter with the same skip rate, with purged and "
  "embargoed labels; this stays a diagnostic, never gate evidence. Until >= 50 closed outcomes per bucket and a passing "
  "reliability check (T009, M§72), the brains may only skip or shrink. Analysis follows a fixed checklist template where every "
  "item maps to a feature and unvalidated items are context only. Impressive output is not competence.",
  "Counterfactual labels use only post-decision prices and are never fed back as features at decision time.",
  [S("CHAN2E-01", "primary"), S("CHAN2E-02"), S("NIS-BRAIN-01", "shared-reference"), S("M6-38"), S("B4P5-39")],
  "Not a ledger (Phase 14 diagnostic).",
  [V("random skip filter", "same skip rate", "CHAN2E-01")],
  "ADOPT", "BATCH-1 judge ADOPT vs skeptic ALREADY PLANNED was settled as ADOPT (framing only: T009 covers the downward "
  "factor; the take/skip role and its measurement are new). Batches 2-8 repeat the role. CHAN2E-02 (direct AI direction calls "
  "have low signal) is KNOWLEDGE ONLY support; B4P5-39 KNOWLEDGE ONLY.", "weak",
  ["spec-only book (no brain overlay)", "random skip filter with the same skip rate"], COST_NA,
  "The brains can only skip or shrink; they never raise size, widen stops or open positions on their own direction calls.",
  "Phases 9-10 prompts; Phase 14 learning engine.",
  ["The vendor of metalabeling (Chan's PredictNow.ai) is the source of the framing; it is not evidence of edge."])

R("CIQ-VAL-11", SUB, "Alpha decay and pre-committed retirement",
  "Closed-trade R per strategy version; CUSUM or Kelly-LCB decay statistics; Binance structure-change events.",
  "R; CUSUM statistic; event log.",
  "Retirement and demotion are pre-committed rules (LR 8.5 demotion; T034 decay: the lower of last-100 and all-trades LCB; "
  "T115 CUSUM on R; T139), never a judgement during a drawdown. The brains may write a note but can only lower risk. Binance "
  "structure changes (RPI orders, funding-interval changes, listings) are logged as regime-shift events.",
  "Decay statistics use only closed trades up to t.",
  [S("CHAN2E-03", "primary"), S("CHAN2E-04")], "Not a ledger.", [],
  "ALREADY PLANNED", "Both cards are ALREADY PLANNED (T034, T016, M§37, LR 8.5); no disagreement.", "weak",
  ["Not applicable."], COST_NA, "Can only throttle or retire; never raises risk.", "Phases 4/14 (T034, T115, LR 8.5).")

R("CIQ-VAL-12", SUB, "Plausibility checklist, simplicity first and crypto data pitfalls",
  "Candidate spec and its first backtest report.",
  "Checklist pass/fail.",
  "Before a candidate spends trials: start with the simplest version; run Chan's plausibility checklist (Chapter 2 headings) "
  "with the BATCH-1 benchmarks and drawdown length; check the crypto versions of classic data pitfalls (survivorship and "
  "delisted symbols, listing periods, redenomination, symbol identity against exchangeInfo, stitched contracts, maintenance "
  "gaps). The book's strategy families already have homes (T069 mean reversion, T084 pairs, T050 PCA, T008 events); no new "
  "candidate is opened from headings alone. Claims that 'the strategies still work' are never cited.",
  "Universe and data checks are point in time.",
  [S("CHAN2E-06", "primary"), S("CHAN2E-11"), S("CHAN2E-12"), S("CHAN2E-16"),
   S("CHAN2E-05", batch=1, pages="PDF pp.13-14, 16", verdict="REJECT", note="rejected claim, no card")],
  "Not a ledger.", [],
  "ALREADY PLANNED", "CHAN2E-06, -11, -12 and -16 are ALREADY PLANNED (M§35, LR 6.2/6.4, T069/T084/T050/T008); CHAN2E-05 is a "
  "REJECTED claim (anecdotal, survivor-biased) kept here only as 'never cite'. The Chan file is front matter only, so none of "
  "this is new method; the user was asked for Chapters 2, 3, 5, 6 and 7.", "weak", ["Not applicable."], COST_NA, RISK_FEATURE,
  "Phase 15 intake review.",
  ["Chan Chapters 2, 3, 5, 6 and 7 (mean reversion, momentum, Kelly, Example 7.1) were never supplied; the 'Chan quant "
   "methods' in this family rest on front matter and headings only."])

R("CIQ-QNT-01", "quant-methods", "Conditional Parameter Optimization: regime-selected parameter sets",
  "A Lab-passed parent strategy and its stable parameter region; stored MI RegimeState at decision time (trend axis x "
  "volatility axis, past data only, never relabelled).",
  "Parameter-set index; R.",
  "Only after a parent (first a T162 variant) passes LAB_to_PAPER: pre-register at most 3 parameter sets from the parent's "
  "stable region; a fixed lookup from the stored RegimeState to one set, fitted on TRAIN only; a switch applies only to new "
  "entries, open positions keep their parameters. Compare with the single best global set on concatenated walk-forward OOS "
  "results net of costs; every menu x regime cell counts as a trial (DSR >= 0.95, PBO <= 0.20). Pass: higher expectancy lower "
  "bound and no worse drawdown or CVaR (LR-24 margin 0.10), then PAPER as a Challenger.",
  "RegimeState is read as stored at decision time; no re-labelling with later data.",
  [S("CHAN2E-15", "primary")], "L-REGIME (counted with the parent's ledger)",
  [V("menu size", "<= 3 parameter sets", "BATCH-1 §7.4")],
  "STRATEGY-LAB CANDIDATE", "Single source; Tier 3 and only after a T162 variant passes. The vendor (PredictNow.ai) sells it.",
  "weak", ["the parent strategy's single best global parameter set on the same walk-forward OOS"] + COMP_STD[:3],
  COST, RISK + " Parameter switches never apply to open positions.", "Phase 15 Tier 3; extends T016.",
  ["Needs a regime-conditional parameter primitive in the LR 6.1 grammar (human-approved release) and Chan Chapter 7 "
   "(pp.137-147) before design."])

R("CIQ-QNT-02", "quant-methods", "Kelly sizing input: fractional Kelly on the lower confidence bound only",
  "Closed-trade R per strategy version (at least 50 trades); expectancy LCB; user-owned kelly_fraction and max risk per trade.",
  "Fraction of equity at risk per trade.",
  "Kelly is a cap computed on the 90% LCB of expectancy, scaled by the user-owned kelly_fraction (proposed 0.25, at most 0.5), "
  "under max_risk_per_trade_fraction (T081, PLAN KL-01..07). Gaussian Kelly understates crypto tail risk, so CVaR, crash "
  "constants and the drawdown brake (T139, T149, T079) bound it. Step-ups at most 25% per 7 days and only at a new equity high.",
  "Uses only closed trades up to t.",
  [S("CHAN2E-14", "primary")], "Not a ledger (Phase 4).", [],
  "ALREADY PLANNED", "CHAN2E-14 is ALREADY PLANNED (T081, T149, CVaR, T079); no disagreement.", "moderate",
  ["Not applicable."], COST_NA, "A cap that can only lower size; kelly_fraction and max risk stay user-owned.",
  "Phase 4 Risk Engine (T081).")

R("CIQ-KNW-01", "knowledge", "What the batch-1 theses' indicator tests do and do not show",
  "Ratia 2023 and Bucek 2022 result tables.", "Thesis P&L and R figures (in-sample, spot or fee-free).",
  "Single-indicator long-only rules on 22 small-cap spot coins in 2022-23 lost money in median (about -61.8%), mostly from "
  "the coins' own fall; coin categories made no usable difference; spot trade-print results do not transfer to perpetuals; MA+RSI "
  "earned about -0.04 to +0.09R per trade before costs; candle rules with a 1:1 payoff behaved like coin flips. These are weak "
  "negative priors: tag every number (spot, long-only, no stops, small caps, in-sample, fee-free, BTC-tied pairs), never use one "
  "as a default parameter, and never use the absolute-profit columns. The Chan file is US equity statistical-arbitrage "
  "experience: re-estimate everything on Binance futures.",
  "Not applicable.",
  [S("ratia-01", "primary"), S("ratia-09"), S("ratia-13"), S("ratia-24"), S("BUC-12"), S("BUC-24"), S("BUC-25"),
   S("CHAN2E-17")], "Not a ledger.", [],
  "KNOWLEDGE ONLY", "All KNOWLEDGE ONLY except ratia-13 (ALREADY PLANNED as a data-transfer lesson, LR 6.4); no conflict.",
  "weak", ["Not applicable."], COST_NA, RISK_FEATURE, "Brain background cards.")

R("CIQ-KNW-02", "knowledge", "Evidence on classical indicators and chart reading from systematic tests",
  "Skeptics' literature searches in BATCH-3, BATCH-4 and BATCH-8.", "Published results (abstracts or summaries).",
  "Murphy's book has no statistics. Charts that show trends do not prove trends are predictable. Moving-average and "
  "range-breakout rules worked on the DJIA before costs, then failed out of sample after data-snooping correction (Brock, "
  "Lakonishok & LeBaron 1992; Sullivan, Timmermann & White 1999; Bajgrowicz & Scaillet 2012; Park & Irwin 2007). Trend "
  "following and time-series momentum have the best long-sample support (Moskowitz, Ooi & Pedersen 2012; Hurst, Ooi & "
  "Pedersen 2017; Liu & Tsyvinski 2021 for crypto). Crypto: Hudson & Urquhart 2021 found no out-of-sample BTC predictability "
  "across about 15,000 rules; Detzel et al. 2021 found price-to-MA ratios predictive for BTC out of sample; Grobys et al. 2020 "
  "found SMA20 profits in a bubble-heavy sample. The Federal Reserve FX research Murphy cites is narrow and decayed. The source "
  "PDF's introduction page xxvii was altered by the distributor (untrusted links).",
  "Not applicable.",
  [S("M2-77", "primary"), S("MUR1-20"), S("M6-43"), S("MUR1-00"), S("B8-LIT-01", "shared-reference")],
  "Not a ledger.", [],
  "KNOWLEDGE ONLY", "All KNOWLEDGE ONLY; no conflict. Several citations are marked UNVERIFIED in BATCH-4 §10.", "moderate",
  ["Not applicable."], COST_NA, RISK_FEATURE, "Brain background cards.",
  ["UNVERIFIED before quoting: Chong & Ng 2008; Liu, Tsyvinski & Wu 2022; the exact horizon in Liu & Tsyvinski 2021; "
   "Zarattini et al. 2025's funding treatment."])
