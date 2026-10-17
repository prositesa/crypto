# Builds merge/swing-structure.json and merge/swing-structure.md from the eight knowledge batches.
# Scratch helper for the swing-structure consolidation. Reads nothing; all content is curated below.
import json, sys, os, collections

OUT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .cache/knowledge/merge

DOCS = {
    "BUC": "Bucek 2022 (Masaryk bachelor thesis), batch 1",
    "ratia": "Ratia 2023 (OAMK thesis), batch 1",
    "CHAN2E": "Chan 2021 excerpt, batch 1",
    "VSA": "Holmes 2011 (VSA), batch 2",
    "NIS": "Nison 2001, batch 3",
    "B4": "Murphy 1999, batch 4",
    "W5": "Weis 2013, batch 5",
    "W6": "Williams 2009, batch 6",
    "WYK": "Villahermosa 2019, batch 7",
    "B8": "Bulkowski 2005, batch 8",
}
BATCH_OF = {1: "BUC", 2: "VSA", 3: "NIS", 4: "B4", 5: "W5", 6: "W6", 7: "WYK", 8: "B8"}


def S(batch, cid, pages, verdict, ev, part=None, item=False, shared=None):
    d = {"batch": batch, "id": cid, "pages": pages, "batch_verdict": verdict, "evidence": ev}
    if part:
        d["part"] = part
    if item:
        d["item"] = True  # an item-table row (no card of its own)
    if shared:
        d["also_cited_by"] = shared  # another family's canonical rule cites the same card
    return d


def A(name, source, setting):
    return {"arm": name, "source": source, "setting": setting}


COSTS = {"round_trip_bps": {"BTCUSDT": 12, "median_perpetual_10k_notional": 35},
         "components": "taker fee on both legs from commissionRate + per-side slippage bucket (BTC/ETH 1 bp, top-50 5 bps, median 12 bps, tail 30+ bps; doubled on crash days, 10x on stops in crash replay) + funding at every funding timestamp held, signed by side"}

STD_PATTERN_COMP = [
    "(a) T162 Donchian breakout (SS-17) on the same symbols, timeframe and side with identical stop, target and time exit",
    "(b) time-series momentum (B4-R32 core: volatility-scaled sign, ensemble 14/28/56/112 daily bars; B8-R00 arm: sign of the 20- and 60-bar return)",
    "(c) price-to-moving-average ratio rule (Detzel et al. 2021)",
    "(d) matched random entries (side, frequency, holding time, stop distribution; 1,000 seeds)",
    "(e) cash, buy-and-hold and short-and-hold at matched volatility (reported; must beat a-d)",
]

rules = []


def R(**kw):
    kw.setdefault("family", "swing-structure")
    kw["arm_count"] = len(kw.get("arms", []))
    c = dict(COSTS)
    if "costs_note" in kw:
        c["rule_note"] = kw.pop("costs_note")
    kw["costs"] = c
    kw.setdefault("gate", "GATE_STD")
    kw.setdefault("risk_guard", "RISK_STD")
    rules.append(kw)


# ---------------------------------------------------------------- primitives and method
R(canonical_id="SS-01", name="Causal swing-pivot engine (zigzag, fractal, percent-reversal, close-wave)",
  subfamily="primitive", kind="feature",
  definition={
      "inputs": "closed klines H, L, C of the timeframe; Wilder ATR14 at the bar (ATR20 for Turtle N); tickSize; cost_rt; markPriceKlines for the wick check",
      "units": "prices in quote currency; k, z, p_min in ATR multiples; N and k in bars; p in percent",
      "rule": "Mode A ATR zigzag (default for swing, trend, line and level consumers): in an up leg track the running max H_j; the swing high is confirmed at the first later closed bar t with L_t <= H_j - k*ATR14_t (confirm_price BAR_EXTREME), then the leg turns down; lows mirror. k = 2.0 (search 1.0-3.5); degree ladder minor 1.5, intermediate 3, major 6 (search 1,1.5,2,3,4,6,9). Mode B fractal (default for Bulkowski pattern detectors): bar i is a pivot high if H_i > max(H[i-k..i-1]) and H_i >= max(H[i+1..i+k]), confirmed at the close of i+k; k = 3 on 1d (grid 2,3,5,8), k = 1 inside flags, pennants, horns and pipes. Mode C percent reversal: confirmed when the close comes back p% (or c*sigma) from the running extreme close. Mode W closes-only wave: reversal R_w = max(k_R*ATR_d, 3*tick, 2*C*cost_rt) frozen per wave (k_R 0.08, grid 0.03-0.25; coarse x2.5), with hl_ext keeping the wick extreme. Keep only alternating pivots; pattern pivots need prominence >= p_min*ATR (p_min 1; 0.5, 1, 1.5). Record per pivot: type, price, pivot_time, confirm_time, degree, ATR at confirmation, prominence (distance to the adjacent opposite pivot / ATR; prominent >= 2 ATR). Per confirmed swing: Len/ATR, Dur in bars, Spd = Len/Dur, projection, depth, and the WYK-F01 strength score in [-4,+4].",
      "event_time": "a pivot exists only from the close of its confirm bar; signals are stamped at confirmation, never at the pivot bar",
      "look_ahead_guard": "consumer at decision bar t uses a pivot only if confirm_time <= t (B8 arm: <= t-1 for lines and levels); a confirmed pivot is never revised; moving confirm_time one bar earlier must change downstream backtests; truncation invariance and a future-perturbation canary; golden replay of Weis pp.141-143; a data gap makes the state INVALID and every consumer NO_TRADE until two new swings confirm (M55); a wick-defined pivot must be confirmed by markPriceKlines (later the aggTrade tape) within a calibrated tolerance, else UNVERIFIED and NO_TRADE for patterns using it; k frozen per timeframe before any entry rule is fitted; PIVOT_FRAGILE when a result flips sign between modes",
  },
  sources=[S(4, "B4-R01", "pp.25, 29-31, 49-58, 65-67, 499", "ADOPT", "strong"),
           S(7, "WYK-F01", "pp.12-13, 17-18, 20-24", "ADOPT", "moderate", "zigzag, timestamps, swing measures, strength score"),
           S(5, "W5-P01", "pp.62, 127-145, 149, 155, 160-166, 171 (golden example pp.141-143)", "ADOPT", "strong", "closes-only wave builder (Mode W); its wave-volume fields are owned by volume-wyckoff-vsa", shared="volume-wyckoff-vsa (canonical wave-volume builder)"),
           S(8, "B8-R01", "p.989", "ADOPT", "moderate"),
           S(8, "B8-P03-74", "p.231", "ADOPT", "moderate", "wick-pivot second-source check"),
           S(5, "W5P3-75", "pp.136-197", "KNOWLEDGE ONLY", "strong", "book wave sizes (2-25 bps) are below the Binance cost floor", shared="CIQ-VAL-06")],
  arms=[A("ATR zigzag on bar extreme, k=2", "B4-R01/WYK-F01", "L_t <= H_j - 2*ATR14_t"),
        A("ATR zigzag on close, z=2", "B8-R01 method B", "C_t >= running low + z*ATR; z in {1.5,2,3}"),
        A("fractal k=3", "B8-R01 method A / B4-R01 mode B", "k in {2,3,5,8}; k=1 in small consolidations"),
        A("fractal p=3 minor, p=2 for significant bars", "WYK-F01", "minor pivots"),
        A("fractal k=5", "NIS-T07/T08", "three-mountain detectors"),
        A("percent reversal", "B4-R01 mode C / B4-R50", "p fixed or c*sigma"),
        A("closes-only wave with cost floor", "W5-P01", "R_w = max(k_R*ATR_d, 3 ticks, 2*cost_rt*C)"),
        A("degree ladder", "B4-R01", "minor 1.5, intermediate 3, major 6 ATR")],
  ledger="TB8-a detector library (Phase 10 feature; merges B4-R01, WYK-F01, W5-P01, B8-R01)",
  tier="Phase 10 primitive",
  verdict="ADOPT",
  verdict_reason="All four batches adopt it as a measurement with no trading authority; it cannot open a trade or raise size.",
  disagreement="Default method differs: ATR zigzag on the bar extreme (B4, WYK), fractal k=3 with a close-confirmed zigzag as robustness (B8), closes-only waves with a cost floor (W5). Resolved: the engine exposes every mode, each consumer pre-registers one, and results that flip sign across modes are flagged PIVOT_FRAGILE. Pivot use at confirm_time <= t (B4) versus <= t-1 (B8) resolved by making t-1 a stricter arm.",
  evidence_quality="strong", evidence_note="Strong as look-ahead discipline; no edge claim. Published kernel-extrema pattern studies use later prices and must not be copied.",
  comparators=["information tests only: reordered-swing null and stationary block-bootstrap null for the strength score (WYK-F01)"],
  costs_note="Not a trade. Any swing size used to place entries must keep the median stop at or above 8 x cost_rt (W5 R08 floor), about 1% on BTC and 2.8% on the median pair.")

R(canonical_id="SS-02", name="Swing-structure trend label and degree alignment",
  subfamily="primitive", kind="feature",
  definition={
      "inputs": "SS-01 confirmed swing highs and lows at minor, intermediate and major degree; ATR14; closed bar lows",
      "units": "tol in ATR; alignment in [-3,+3]",
      "rule": "From the last two confirmed swing highs H1, H2 and lows L1, L2 at degree d: UP if H2 > H1 + tol and L2 > L1 + tol; DOWN if H2 < H1 - tol and L2 < L1 - tol; RANGE if |H2-H1| <= tol and |L2-L1| <= tol; else MIXED; tol = 0.25 ATR (search 0-0.5). Alignment A = sum of state signs over the three degrees. Two-series confirmation arm: a change to UP counts only when BTC and ETH (or a coin and its basket) both BREAK_UP (SS-03) their last intermediate swing high within W = 5 daily bars (1-20). trend_alert = the first confirmed lower pivot high while the state is UP (mirror for DOWN); the bar-level support and weakness runs of W6-F11 are owned by volume-wyckoff-vsa and read this label. Every plan that references a trend names its degree and timeframe (for example intermediate degree on 4h with a 3-ATR zigzag); a plan without them is rejected.",
      "event_time": "state changes at the confirm bar of the pivot that changes it",
      "look_ahead_guard": "higher-timeframe states from the last closed higher bar only; pivots only from confirmation",
  },
  sources=[S(4, "B4-R05", "pp.25-29, 49-54", "ADOPT", "moderate"),
           S(7, "WYK-F01", "pp.12-13, 17-18, 20-24", "ADOPT", "moderate", "trend label UP/DOWN/SIDEWAYS"),
           S(6, "W6-F04", "pp.52-53, 75-77, 112, 114-115, 143, 149", "STRATEGY-LAB CANDIDATE", "weak", "Williams' swing trend definition only; move size and new-ground helpers go to the VSA family"),
           S(4, "MUR1-53", "p.54", "ADOPT", "strong", shared="CIQ-IND-01")],
  arms=[A("4-state with tol 0.25 ATR", "B4-R05", "UP/DOWN/RANGE/MIXED"),
        A("3-state", "WYK-F01", "UP/DOWN/SIDEWAYS"),
        A("Williams swing definition", "W6-F04", "last two confirmed pivot lows and highs both rising, tol 0"),
        A("Dow variant on closes", "B4-R05", "swing prices from closes"),
        A("two-series confirmation", "B4-R05", "BTC and ETH both break within W bars")],
  ledger="TB8-a feature; any gate use in T016 / VSA-G01 ablations",
  tier="Phase 10 feature; gate use Phase 15",
  verdict="ADOPT",
  verdict_reason="Adopted as a label and plan field only. Using it as a direction gate is STRATEGY-LAB: it must first beat the TSMOM sign (r_28d) and the SMA200 side out of sample.",
  disagreement="BATCH-2 G01 and BATCH-6 (judge correction 4) keep one EMA-based trend definition and treat the swing definition as a counted variant; BATCH-4 and BATCH-7 adopt the swing label. Proposed: publish it as a separate MI TfState field (structure_state), never a second trend_state; which definition gates trades is decided by ablation. Field naming is left to the integrator (see conflicts).",
  evidence_quality="moderate", evidence_note="Dow-theory support (Brown, Goetzmann and Kumar 1998) is old data without realistic costs; BTC and ETH co-move, so two-series confirmation adds little independent information.",
  comparators=["for gate use: volatility-scaled TSMOM sign(r_28d) and the SMA200 side"],
  costs_note="Label only; as a gate, judged by gated versus ungated net expectancy after the standard costs.")

R(canonical_id="SS-03", name="Close-confirmed breakout convention and break states (test, break, failed, premature, busted)",
  subfamily="breakout", kind="feature",
  definition={
      "inputs": "level value L_t (horizontal or line value at bar t); closed close C_t; ATR14_t; optional vr and taker_share (B4-R03, volume family)",
      "units": "p in percent of the level; k in ATR; m in bars",
      "rule": "BREAK_UP(L,t): C_t > L_t + f_t with f_t = max(p*L_t, k*ATR14_t); p = 1% short-term, 3% major (search 0, 0.5, 1, 2, 3%); k = 0.25 (search 0, 0.1, 0.25, 0.5, 1). BREAK_DOWN mirrors. A pierce that closes back on the original side is a TEST (level kept, test count +1), never a break. FAILED_BREAK: a close back through L by the same filter within m bars (m = 3, search 1-5): exit the breakout trade and flag the level for SS-11. Every candidate is logged; a later return inside labels it PREMATURE, a move below 5% RAW / 2 ATR VOL followed by a close beyond the opposite boundary labels it BUSTED (SS-30); nothing is deleted. Entry is the next open after the breaking close (stop-entry and tranche arms in SS-53). No plan may fire on a forming pattern: its trigger must reference a completion level. Weekly signals only on the closed Binance 1w kline; intrabar order only from 1m data, never inferred from bar high and low.",
      "event_time": "the breaking close; FAILED_BREAK at the re-entry close",
      "look_ahead_guard": "closed bars only; follow-through and acceptance labels exist only at the end of their windows; daily boundary robustness at 00:00 and 12:00 UTC, 4h offsets 0-3 h",
  },
  sources=[S(4, "B4-R02", "pp.30, 63-64, 70-72, 121-123", "ADOPT", "moderate"),
           S(8, "B8-R03", "pp.185, 712, 749, 985-990", "ADOPT", "strong"),
           S(3, "NIS-C05", "pp.9, 49, 52, 126, 136, 141, 200-202, 237-265", "ALREADY PLANNED", "moderate"),
           S(3, "NIS-X03", "pp.48-49, 54, 200-202, 248, 254-255", "ALREADY PLANNED", "weak", "breakout validity; the failed-pattern arm goes to SS-30"),
           S(5, "W5P1-14", "pp.11, 15-16, 35", "ALREADY PLANNED", "moderate"),
           S(5, "W5P2-36", "p.81", "KNOWLEDGE ONLY", "moderate", shared="volume-wyckoff-vsa"),
           S(4, "M2-55", "pp.122-124", "ADOPT", "moderate"),
           S(8, "B8P04-017", "pp.256, 263, 277, 280, 295", "ADOPT", "moderate"),
           S(8, "B8-P03-83", "pp.160, 208, 239-240, 358, 707, 903", "KNOWLEDGE ONLY", "moderate"),
           S(7, "W7P2-05", "pp.95-96, 104, 139-140", "ALREADY PLANNED", "moderate")],
  arms=[A("filter max(p%, k*ATR)", "B4-R02", "p 1%/3%, k 0.25; grid about 50 settings"),
        A("replication: strictly beyond, zero filter", "B8-R03", "first close strictly beyond the boundary"),
        A("0.1 ATRr filter", "NIS-M01/NIS-X04", "close beyond by 0.1 ATRr"),
        A("TIME (Murphy two-day rule)", "B4-R02", "two consecutive closes beyond"),
        A("FOLLOW-THROUGH", "W5-R16", "break bar range pct >= 0.7 with CLV in the break direction, next bar extends >= 0.25 ATR further"),
        A("ACCEPTANCE", "WYK-S10", "no close back within 5 bars and a run >= 1 ATR or 1/4 of range height"),
        A("volume gate (ablation only)", "B4-R03", "vr >= 1.5 and taker_share >= 0.55 on the break bar or within 2 bars"),
        A("low-volume downward-only size multiplier", "NIS-V04 (owned by volume-wyckoff-vsa)", "size reducer, measured before enabling")],
  ledger="TB8-a primitive; the filter grid counts as trials in every consumer's ledger",
  tier="Phase 10 trigger convention",
  verdict="ADOPT",
  verdict_reason="The close-based detector with failure on re-entry is already planned (MI-DET02, ALREADY PLANNED in batches 3 and 5; NIS-V04's volume ratio sits in brk_vol); the filter grammar, the FAILED_BREAK exit, PREMATURE/BUSTED labels and the full candidate log are new and only hold candidates back. Adding BREAK_UP/DOWN, FAILED_BREAK and channel_exit to the LR 6.1 grammar is a human-approved release.",
  disagreement="ALREADY PLANNED (NIS-C05, NIS-X03, W5P1-14) versus ADOPT (B4-R02, B8-R03): resolved as ADOPT for the additions. Filter sizes differ (0, 0.1 ATRr, 0.25 ATR, max(p%, k*ATR)): one shared grid, each a counted arm. Murphy makes the volume gate mandatory on upside breaks, inverse H&S and flags; Bulkowski found light breakout volume often did as well or better: the gate is an arm, never a default.",
  evidence_quality="strong", evidence_note="Strong as a convention. Breakout edges themselves did not survive data-snooping control and costs (Sullivan, Timmermann and White 1999; Bajgrowicz and Scaillet 2012) and showed no out-of-sample BTC predictability (Hudson and Urquhart 2021).",
  comparators=["report whipsaw rate against entry lag per filter setting; trading comparators belong to each consumer rule"],
  costs_note="Convention only; every consumer pays the standard costs. Our own unconfirmed breakout entries and stops at obvious edges are the liquidity others take (W7P2-05).")

R(canonical_id="SS-04", name="Structure-object discipline and detector output contract",
  subfamily="method", kind="method",
  definition={
      "inputs": "SS-01 pivots; closed klines",
      "units": "tolerances in ATR or percent; slopes in ATR per bar; widths in bars",
      "rule": "(1) Every range, line, level, channel and pattern is built only from data up to the decision bar, stored with anchors, valid_from bar and version (symbol, timeframe, parameters, pivot ids, established_at) and never redrawn; a redraw is a new object. (2) Detection runs on numeric OHLC with explicit tolerances, never on chart images; the brains receive detector outputs. (3) Every detector outputs type, degree, side, state (FORMING, COMPLETE, FAILED, STALE, BUSTED), pivots with confirm times, breakout level, invalidation level, expiry bar, minimum target (measure rule), maximum target (100% retracement of the prior trend), volume flags, context flags, CONV and status (UNVALIDATED, INSUFFICIENT_DATA, VALIDATED); separate parameters for tops and bottoms; a look-alike with no prior trend (net move into the first pivot >= 3 ATR, or the higher-degree state in that direction) is ignored. (4) Geometry: trendline = OLS on (bar index, pivot price), two pivots give the line through them; touch = pivot within 0.25 ATR of its line (0.1, 0.25, 0.5); horizontal if |slope|*W <= 0.2*Hgt (0.1-0.3); rising if slope >= +0.02 ATR/bar (0.01-0.05), falling if <= -0.02; equal prices |P1-P2|/P1 <= eq_tol (VOL arm max(eq_tol, 0.5*ATR/price)); parallel if |s_u - s_l| <= 0.15 ATR/bar or <= 25% of the pole slope; converging if the apex lies after the last pivot; white space: >= 4 alternating touches (wedges >= 5) and no touch gap > 0.4*W; prior trend_N = C[t0-5]/C[t0-5-N] - 1, UP if >= sig*sqrt(N), DOWN if <= -sig*sqrt(N), N = 20 short-term, 60 intermediate; trend start = walking back from t0 to the first close >= 20% (RAW or VOL) against the running extreme; TOLERANCE_FRAGILE if results move > 50% between neighbouring grid points. (5) Long-span lines, channels and targets (span > 50 bars or > 30% move) use log price by default; linear is a declared arm. (6) Every book contradiction becomes a named, pre-registered arm.",
      "event_time": "objects valid from their valid_from bar",
      "look_ahead_guard": "canary appends or perturbs future bars: no object, feature or stop stamped at or before t may change; centred or two-sided filters never feed features (MUR3-061)",
  },
  sources=[S(5, "W5P1-09", "pp.11-12, 18, 24, 117", "ADOPT", "strong"),
           S(4, "M4-064", "p.306", "ADOPT", "strong"),
           S(4, "M2-36", "pp.99-103", "ADOPT", "strong"),
           S(8, "B8-R02", "pp.715, 751, 765-769, 989, 991", "ADOPT", "moderate"),
           S(4, "MUR3-048", "pp.39-41, 193-194", "ADOPT", "strong")],
  arms=[A("log versus linear price", "MUR3-048", "both runs count as trials"),
        A("touch band", "B8-R02", "0.1 / 0.25 / 0.5 ATR"),
        A("residual fit", "B4-R19", "line residuals <= 0.3 ATR")],
  ledger="TB8-a (method, no trades)", tier="Phase 10 and 12 tests",
  verdict="ADOPT",
  verdict_reason="All sources adopt; these rules only hold candidates back.",
  disagreement=None,
  evidence_quality="strong", evidence_note="The hindsight drawing of lines and ranges in Weis, Williams and Murphy is the main reason point-in-time versions will look worse than the books.",
  comparators=["n/a (method)"], costs_note="n/a (method)")

R(canonical_id="SS-05", name="Pattern context features (prior trend, size, volume shape, yearly position, NearOpp, Apex%, regime, structure context)",
  subfamily="method", kind="feature",
  definition={
      "inputs": "pattern record from SS-04; closed klines; taker-buy volume; T016 RegimeState; BTCUSDT 1d; underlyingSubType baskets",
      "units": "thirds; ATR multiples; percent; bars",
      "rule": "At the breakout bar, from data up to it: YearPos = (C_bo - min L[t-365..t-1]) / (max H[t-365..t-1] - min L[t-365..t-1]) in thirds, SHORT_HISTORY below 365 daily bars (never imputed), always with a 20/60-bar momentum control; Height_ATR = Hgt/ATR (primary) and Height%; TALL above the training-fold median; NARROW if W <= the training median; VolTrend = sign of the OLS slope of V on bar index from pattern start to end; VolShape from thirds m1, m2, m3: U if m1 and m3 >= 1.1*m2, DOME if m2 >= 1.1*max(m1,m3), else NEITHER; BO_Vol HEAVY if V_bo > mean(V[t-30..t-1]); ExtremeVol = mean V over the pivot bar +-2 (usable once +2 has closed); taker-buy share; regime = T016 state at the breakout (replication proxy BULL if BTCUSDT 1d close[t-1] > SMA200[t-1]); WITH-TREND flag; BTC return over the hold logged and BTC-beta-adjusted returns reported; NearOpp = distance from bo to the nearest confirmed opposing pivot within 365 bars (NEAR if < 5% or < 2 ATR); Apex% = (t_bo - t_start)/(t_apex - t_start); peer breakout rate in the same basket over 20 bars net of BTC; higher-timeframe confirmation flag; structure context: scallop series narrowing (W_n <= 0.7 x median earlier width and height <= 0.8 x), shortening consolidations (latest <= 0.5 x median of earlier ones), month-one window (bars 28-49 after a breakout), all labelled ESTIMATE.",
      "event_time": "the breakout bar",
      "look_ahead_guard": "medians from training folds only; a feature becomes a filter only out of sample, after a multiple-testing correction, and only if its sign is the same in both regimes and every walk-forward fold",
  },
  sources=[S(8, "B8-R05", "pp.983-984, 986, 988, 991-992", "ADOPT", "moderate"),
           S(8, "B8-R54", "pp.32-33, 490-494, 508-509, 625-627, 844-846, 910-913", "ADOPT", "weak", "items (1), (2), (6); (3) in SS-13, (4) in SS-26, (5) in SS-09"),
           S(8, "B8-R08", "pp.20-21, 344, 356, 383, 413, 576, 740, 776, 991", "STRATEGY-LAB CANDIDATE", "weak", "part (a): NearOpp as a throwback predictor"),
           S(8, "B8-P01-014", "pp.5, 226, 241, 255", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-P12-13", "pp.968, 973-976", "ALREADY PLANNED", "moderate"),
           S(8, "B8-P11-75", "pp.879-964, 965-981", "KNOWLEDGE ONLY", "weak"),
           S(8, "B8-P07-062", "pp.574-575, 590-591", "REJECT", "moderate", "pre-formation rise and drop splits are not filters")],
  arms=[A("higher-timeframe pattern confirmation filter", "B8-P01-014", "same type confirmed on the next higher timeframe"),
        A("peer breakout-rate filter", "B8-P01-014", "basket rate over 20 bars net of BTC"),
        A("prior-trend-position filter", "B8-R25 (Chong and Poon 2017)", "pattern position in the trend")],
  ledger="TB8-a features; filter trials in T165", tier="Phase 10 context",
  verdict="ADOPT",
  verdict_reason="Computing and logging context cannot raise risk; any use as a filter or exit input is a counted Lab trial.",
  disagreement="B8-R54: judge ADOPT, skeptic Lab; final ADOPT as logged context only (BATCH-8).",
  evidence_quality="moderate", evidence_note="TALL largely measures volatility; YearPos overlaps 52-week-high momentum (George and Hwang 2004); regime splits include market drift.",
  comparators=["momentum control (20/60-bar return) when testing YearPos", "same-sign check across regimes and folds"],
  costs_note="n/a (features)")

R(canonical_id="SS-06", name="Pattern overlap, conflict resolver and attribution order",
  subfamily="method", kind="method",
  definition={
      "inputs": "all live SS pattern records on a symbol",
      "units": "n/a",
      "rule": "(1) A more specific named reversal wins over a generic shape (an H&S, double or triple top inside a bump-and-run bump; a symmetrical triangle with a matching left peak, a mirror widening phase or a flat side is relabelled). (2) Same direction: take the smaller target and the wider structural stop, so a smaller size at fixed risk. (3) Opposite directions on one timeframe, or a daily signal against a confirmed weekly pattern: NO_TRADE. (4) Nested early entries (inner H&S, inner cup, flat shelf) only as pre-registered trials. (5) The confluence count is logged, never a size multiplier. (6) A confirmed opposite pattern during a trade tightens the stop or exits. Consolidation breakouts are attributed once, in the order gapping play (compress_exp) > flag/pennant > box. Overlapping candidates of one type: keep the one with the most touches, then the smallest mean touch residual. One position per symbol. Losing labels stay in the log.",
      "event_time": "at each pattern completion", "look_ahead_guard": "uses only completed records",
  },
  sources=[S(8, "B8-R57", "pp.136, 199, 272, 401, 750-755", "ADOPT", "moderate"),
           S(3, "NIS-T12", "pp.136-139, 153", "ALREADY PLANNED", "moderate", "attribution order only; the setup itself lives in compress_exp")],
  arms=[], ledger="TB8-a (plan validation)", tier="Phase 9-10 plan validation",
  verdict="ADOPT", verdict_reason="Only removes or shrinks trades.", disagreement=None,
  evidence_quality="moderate", evidence_note="Label precedence is a convention, not evidence.",
  comparators=["n/a (method)"], costs_note="n/a")

R(canonical_id="SS-07", name="Structure-trade exit and risk template (structural stop, exit-only targets, feasibility gate, time exit)",
  subfamily="method", kind="exit-module",
  definition={
      "inputs": "pattern record (structural level, measure rule, Hgt), ATR14, round-number grid (SS-10), training-fold outcome paths",
      "units": "b in ATR; targets in price; P_hit probability; time exits in bars",
      "rule": "Initial stop beyond the structural level each rule names plus b = b_k*ATR (b_k in {0.25, 0.5, 1.0}, default 0.5; Murphy rules default 0.25), exchange-side STOP_MARKET on MARK, never widened; if the stop needs more than the user's max risk per trade the trade is SKIPPED, never resized up. Targets: T_full = measure rule, T_half = half height, T_mfe = q-quantile of training-fold MFE (q 0.4, 0.5, 0.6); targets are exit-only zones: they never act as support or resistance and never open a counter-position; take-profits rest just in front of grid levels and fill in backtests only on trade-through. Feasibility gate: P_hit = training-fold probability, for the same pattern, direction and regime, that the target is touched before the stop and before the time exit, net of fees, stressed slippage and expected funding; reject if P_hit < 0.5 or E[R] <= 0; cells with N < 30 use the pooled estimate or refuse. Time exit T_time = 35 bars after the breakout (14, 21, 35, 49, 70); 14 for flags, pennants and event proxies; shorter grids for bear-regime shorts. Trailing: after each new extreme tighten to just beyond the latest confirmed opposite pivot +- b (tighten-only, T006). Invalidation exit: a close back beyond the opposite boundary or the named head/handle low. A trendline or level break against the position means EXIT and block same-direction entries, never a reverse entry; a reversal needs a completed reversal pattern.",
      "event_time": "evaluated at each closed bar", "look_ahead_guard": "P_hit from training-fold target-before-stop paths only, never the book's failure ladder (which measures to a hindsight peak)",
  },
  sources=[S(8, "B8-R06", "pp.20, 24, 112, 222, 268, 305, 448, 917", "ADOPT", "moderate"),
           S(3, "NIS-M05", "pp.201, 203-204, 250, 252, 256-259", "ADOPT", "moderate"),
           S(4, "M2-75", "pp.102, 106", "ADOPT", "moderate"),
           S(8, "B8P02-29", "pp.112-113, 305-306", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-P03-88", "pp.21, 173, 269, 430, 788", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8P10-62", "pp.844-846", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8P08-53", "pp.615, 661, 675, 690", "KNOWLEDGE ONLY", "moderate")],
  arms=[A("volatility stop floor", "B8P02-29", "stop distance >= 1.5 x mean(H-L) of the prior 30 bars, trailed below each new confirmed pivot low"),
        A("month-one time exit", "B8-P03-88", "time exits {14,21,35,49,70} and tightening at bars 28-49"),
        A("relative-strength invalidation", "B8P10-62", "exit a long whose return versus BTC over N {5,10,20} bars falls below a threshold while BTC rises"),
        A("nearby-opposing-level veto", "NIS-C07 (candle family)", "veto entries with reward to the nearest opposing level < 1.5 x stop, stop > 2 ATR, or entry within 0.5 ATR of an opposing or freshly broken level"),
        A("stop buffer", "B8-R06 / B4", "b_k 0.25, 0.5, 1.0")],
  ledger="TB8-a template; exit arms counted in each consumer's ledger", tier="Phase 4/5/11 and plan validation",
  verdict="ADOPT",
  verdict_reason="The template only removes, shrinks or exits trades. Its exit arms (stop floor, month-one time exit, relative-strength invalidation) stay STRATEGY-LAB inside each parent rule.",
  disagreement="B8-R06: the skeptic's correction is adopted (P_hit from target-before-stop paths, not the book's failure ladder). Default stop buffer 0.25 ATR (Murphy) versus 0.5 ATR (Bulkowski) versus max(0.1A, 2 ticks) (Weis): each rule keeps its author's default as pre-registered, others are arms.",
  evidence_quality="moderate", evidence_note="Bear-market declines reached their extremes faster than bull rises (B8P08-53), supporting shorter time exits for shorts.",
  comparators=["for exit arms: the parent rule's base exits on identical entries; ATR trail"],
  costs_note="The feasibility gate nets fees, stressed slippage and expected funding before accepting a plan.")

R(canonical_id="SS-08", name="Structure-family Lab harness addendum (RAW/VOL, day counts, Stage 1 replication, acceptance checklist, testing order)",
  subfamily="method", kind="method",
  definition={
      "inputs": "point-in-time Binance universe, closed klines from 1m, continuousKlines, markPriceKlines, fundingRate",
      "units": "R; bps; bars",
      "rule": "Timeframes: 1d primary, 4h secondary, 1h cost-stress only, 1w only for weekly patterns. Every printed percentage runs twice: RAW and VOL (book number x sig/ref_sig; sig = stdev of daily log returns over 60 bars; ref_sig = 0.02, our assumption). Dollar offsets become ATR or tick buffers. Day counts: 1 calendar day = 1 daily bar (primary), a 5/7 bar-count arm (Bulkowski) and Murphy's trading days x1.4 with the literal count as an arm. Universe, fills, costs, sizing and gate as BATCH-1 section 7.0 plus CM-1, with the new rows: MARK-triggered stops fill on LAST with 2x slippage (10x in crash replay), crash days 2022-06 and 2022-11, cost share of gross profit, long and short apart, pre- and post-2021 apart. Inference: date-clustered bootstrap (one market day is one observation), BTC-beta-adjusted returns. Ledger: each pattern x direction x timeframe x RAW/VOL x grid point is one trial; DSR and PBO over the whole ledger. Stage 1: descriptive replication against the book cells with N, the under-30 flag and a capture ratio (outcome labels offline only, never features). Stage 2: tradable backtests, at most about 20 trials per pooled Tier A family. Acceptance checklist: leakage test; confirmed pivots with lag reported; closed-bar breakouts and next-open fills; executable exits; costs incl. funding; causal regime; training-fold medians; every candidate logged; outcome-defined parts removed; height in ATR; target-before-stop probabilities; comparators beaten; date-clustered inference; one ledger; >= 30 per cell and 200 per gate; walk-forward across crypto bull, bear and chop; crash replays; delisted symbols or SURVIVORSHIP_RISK; RAW and VOL; daily-boundary robustness; Binance-only volume acknowledged; liquidation buffer beyond the structural stop. Testing order: Tier A H&S bottom and top, double bottoms and tops, rectangles, ascending and descending triangles, flags; then Tier B; then Tier C; Murphy order: T162 with TSMOM and MA baselines first, then the regime-gate ablation, then pattern detectors, then Tier 3 lines, levels and targets.",
      "event_time": "n/a", "look_ahead_guard": "pre-registration of every variant before any result is viewed; golden tests on synthetic OHLCV; future-perturbation test",
  },
  sources=[S(8, "B8-R00", "pp.3-8, 982-992", "ADOPT", "moderate"),
           S(4, "B4-R00", "pp.6-7, 30, 44, 71-72, 159, 498", "ALREADY PLANNED", "strong"),
           S(8, "B8-R56", "pp.3-5, 8, 99, 150, 165, 341, 355, 537, 774, 982-992", "ADOPT", "strong"),
           S(8, "B8-R55", "pp.965-981, 990", "ADOPT", "moderate"),
           S(8, "B8-R04", "pp.982-992, 965-981", "ADOPT", "strong"),
           S(8, "B8-P12-15", "pp.8, 982", "ADOPT", "strong"),
           S(8, "B8-P01-007", "p.8", "KNOWLEDGE ONLY", "strong"),
           S(8, "B8P02-22", "pp.99, 150, 447", "KNOWLEDGE ONLY", "strong"),
           S(8, "B8-P01-058", "pp.18, 36, 54, 982", "REJECT", "strong"),
           S(8, "B8-LIT-01", "skeptic search (BATCH-8 section 4.4)", "KNOWLEDGE ONLY", "moderate"),
           S(8, "B8-P12-01", "iii-iv, xv-xvii, 993-1012", "KNOWLEDGE ONLY", "strong"),
           S(4, "M2-77", "pp.xxiii-xxxi, 58-148, 459-460, 523-526", "KNOWLEDGE ONLY", "moderate")],
  arms=[A("RAW versus VOL thresholds", "B8-R00", "every printed percentage twice"),
        A("day-count translation", "B8-R00 / B4-R00", "calendar days, 5/7 bar count, trading days x1.4")],
  ledger="applies to T162, T165 and every SS ledger", tier="Phase 12/15",
  verdict="ADOPT",
  verdict_reason="BATCH-4 calls the shared protocol ALREADY PLANNED (BATCH-1 section 7.0, CM-1, VP-1, LR 8.3); BATCH-8 adopts the pattern-specific additions. Both stand: the protocol exists, the additions are adopted rows.",
  disagreement="B8-R55: book ranks (judge) versus evidence-weighted order (skeptic): evidence-weighted. TSMOM comparator spec differs between B8-R00 (sign of 20/60-bar return), B4-R00 (sign r_28d) and B4-R32 (ensemble): unresolved, owned by the trend-momentum family (see conflicts).",
  evidence_quality="strong", evidence_note="Every Bulkowski average is a perfect trade with zero chance of being matched (B8-P12-15); book statistics change with definitions and editions (B8P02-22); 'change after trend ends' is hindsight (B8-P01-058).",
  comparators=STD_PATTERN_COMP,
  costs_note="ref_sig = 0.02 is our assumption and must be checked; the trial count can make the DSR bar unreachable, so a Stage 2 budget is fixed.")

# ---------------------------------------------------------------- levels
R(canonical_id="SS-09", name="Point-in-time level registry (support/resistance memory) and convergence count",
  subfamily="level", kind="feature",
  definition={
      "inputs": "SS-01 confirmed pivots of intermediate degree or higher; SS-22 frozen range bounds; broken lines from SS-13/SS-14 with break time; pattern apexes and bowl lows; round numbers (SS-10); level sources owned elsewhere: candle shadow-tip clusters (NIS-F01), trigger numbers (VSA-L02), volume-at-price and VWAP (T083, WYK-F08), high-volume bar zones (W6-F07)",
      "units": "distances and bands in ATR; strength unitless; half-life in days",
      "rule": "Level = cluster of confirmed pivots within 0.5 ATR (support or resistance needs >= 2 confirmed swing lows or highs within 0.5 ATR). Types: AXIS (touched once from above as support and once from below as resistance, pivot within 0.2 ATR), CRISSCROSS (>= 3 alternating closes across it within 50 bars), ICE (range support after a close below it), VERTICAL zone ([min L, max H] of trend bars or a wave with speed_pct >= 0.8 and vol_pct >= 0.8), POLARITY (role flips after SS-03 BREAK; broken trendlines flip too and stay with their break time), RANGE_BOUND, BROKEN_LINE, APEX, BOWL_LOW. Per-level state: TEST count, BREAK, FAILED_BREAK, VALID_BREAK. Strength = w1*log(bars within +-0.5 ATR) + w2*volume traded there (aggTrade profile, or klines as an approximation) + w3*touches + w4*(max excursion away/ATR) - decay (90-day half-life); weights fitted on training data, counted. Retirement: after a close beyond by >= 1 ATR with follow-through and no retest within 100 bars the level leaves the active set (kept in the store). Features: distance in ATR to the nearest level of each type; CONV = number of independent families within 0.25 ATR (candle cluster, swing level, trend line, moving average, window zone, measured target, round number), correlated tools counted once; cluster strength CS; AXIS_RETEST_FAIL (after a close below an axis, a retest from below closing with CLV < 0.5 at or under it). Zone tags defined by later moves are stamped at first passage, never at the bar. Use: location context, exit-only targets and stop anchors (our stops beyond levels plus a buffer); weights zero until calibrated (M72); never a trigger.",
      "event_time": "a level exists from the confirm bar of its last defining pivot",
      "look_ahead_guard": "pivots and ranges only from confirmation; truncation invariance; published to the brains only after the reaction-rate test passes",
  },
  sources=[S(4, "B4-R09", "pp.55-64, 72-73, 151, 401", "STRATEGY-LAB CANDIDATE", "weak", "registry and strength; the retest entry is SS-12"),
           S(5, "W5-R17", "pp.4, 13-14, 23, 27-39, 58-59, 88, 120, 122, 147-148, 157, 159, 170", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(7, "WYK-F07", "pp.24-32", "STRATEGY-LAB CANDIDATE", "weak", "polarity levels"),
           S(3, "NIS-C08", "pp.75-77, 93, 113-114, 182-191, 263-267", "ADOPT", "weak"),
           S(6, "W6-F07", "pp.23, 29, 36-37, 58, 70, 72, 107, 164", "STRATEGY-LAB CANDIDATE", "weak", "old ranges and zone strength; volume-at-price parts shared with the volume family (T083)"),
           S(8, "B8-R54", "pp.32-33, 490-494, 508-509, 625-627, 844-846, 910-913", "ADOPT", "weak", "item (5): broken pattern lines, apexes, bowl lows"),
           S(8, "B8-P09-68", "pp.714, 769, 782", "KNOWLEDGE ONLY", "moderate")],
  arms=[A("pivot cluster band", "B4-R09 / W5-R17", "0.5 ATR / 0.2 ATR"),
        A("confluence band", "NIS-C08 / W5-R17", "0.25 ATR / 0.3 ATR"),
        A("strength weights", "B4-R09 / W6-F07", "Murphy four factors / duration x touches x volume share"),
        A("level types", "W5-R17", "AXIS, CRISSCROSS, ICE, VERTICAL, each a counted trial")],
  ledger="T083/T029 level ledger (ALREADY PLANNED TRIAGE ids); MI-F16 feature", tier="Phase 10 feature after the Phase 15 screen; Tier 3",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="The registry code is built and logged as a measurement (NIS-C08 ADOPT, B8-R54 ADOPT), but publication to the brains and any use as context, target source or filter waits for the reaction-rate test against matched random levels (W5-R17, W6-F07, WYK-F07, B4-R09).",
  disagreement="NIS-C08 publishes CONV and CS to MI-F16 as adopted features; W5-R17, W6-F07 and WYK-F07 allow no brain exposure before a placebo test. Resolved: compute and log in shadow; publish only after the test.",
  evidence_quality="moderate", evidence_note="Bounces at detected levels beat chance in research (Osler 2000; Chung and Bellotti 2021), and levels coincide with book depth (Kavajecz and Odders-White 2004), but effects are small, decay, and costs were not tested; price often accelerates through stop clusters (Osler 2003).",
  comparators=["matched random levels at the same distance and volatility", "placebo levels with the same distance distribution", "base rate of CONV >= 2"],
  costs_note="Features only; any consumer pays the standard costs.")

R(canonical_id="SS-10", name="Round-number grid and distance-to-round-number feature",
  subfamily="level", kind="feature",
  definition={
      "inputs": "price P; ATR14; tickSize",
      "units": "price; ATR",
      "rule": "Grid = multiples of 10^floor(log10 P) x {1, 0.5, 0.25} (plus 0.1 for majors). RN_dist = |P - nearest grid level| / ATR. Execution (T031): no resting stop within eps = max(2 ticks, 0.1 ATR) beyond a grid level; move it further by eps + 0.25 ATR and shrink size so risk is unchanged; buy limits just above a level, sell limits just below; take-profits just in front; the offset must clear the measured stop cluster or not be used. Grid levels feed the SS-11 STOP_RUN flag. Never an entry signal.",
      "event_time": "each bar", "look_ahead_guard": "none needed (price only)",
  },
  sources=[S(4, "B4-R10", "pp.64-65", "ALREADY PLANNED", "moderate"),
           S(3, "NIS-X10", "pp.71-72", "ADOPT", "moderate"),
           S(8, "B8P08-32", "pp.667, 319, 547", "ALREADY PLANNED", "moderate"),
           S(5, "W5P3-11", "pp.147-148", "ALREADY PLANNED", "moderate"),
           S(2, "VSA-L02", "pp.49, 60-65, 128-129, 159, 171", "STRATEGY-LAB CANDIDATE", "weak", "round-number part only; trigger numbers and the counter-trend gate stay in the VSA family")],
  arms=[A("bounce reading", "NIS-X10 / VSA-L02", "reversal >= 1 ATR within 10 bars at grid levels"),
        A("acceleration reading", "NIS-X10 (Osler 2003)", "continuation through the level"),
        A("price class split", "NIS-X10", "high- versus low-priced coins")],
  ledger="T031 (execution grid); MI-F16 feature; bounce test in the T083/T029 ledger", tier="Phase 5 hygiene; Phase 10 feature",
  verdict="ALREADY PLANNED",
  verdict_reason="T031 already plans 'no stops at obvious levels'; B4-R10 is its concrete grid. The distance feature (NIS-X10) is adopted as a measurement. Never an entry signal.",
  disagreement="B8P08-32: judge KNOWLEDGE ONLY, skeptic Lab (execution trial); final ALREADY PLANNED. NIS-X10 ADOPT versus B4-R10 ALREADY PLANNED: different parts (feature versus grid), both stand.",
  evidence_quality="moderate", evidence_note="Orders cluster at round numbers in FX (Osler 2003); Bitcoin prices cluster there with no return pattern after (Urquhart 2017).",
  comparators=["matched non-round levels at the same distance", "matched random levels"],
  costs_note="A stop moved beyond a cluster never widens risk: size shrinks to keep risk unchanged.")

R(canonical_id="SS-11", name="Trap flags: false breakout and stop run (detect and avoid only)",
  subfamily="breakout", kind="feature",
  definition={
      "inputs": "SS-09 levels, SS-10 grid, SS-01 confirmed highs and lows, vr (volume family), closed bars",
      "units": "ATR; bars; vr ratio",
      "rule": "FALSE_BREAK_UP = a close above a confirmed peak or registry level with vr < 1 or failing the SS-03 filter, then within 3 bars (search 1-6) a close back below with vr > 1; mirror for down. STOP_RUN = an intrabar pierce of an equal-high cluster (>= 2 confirmed highs within 0.25 ATR, equality tick-aware within max(2 ticks, 0.05 ATR)) or of a grid level by >= 0.2 ATR that closes back inside within 1-3 bars with vr >= 1.5. Action: the FAILED_BREAK exit applies at once to open breakout trades; a 10-bar block on new breakout entries at that level applies only after it beats a random veto with the same block rate. The bot reacts only after other traders' sweeps and never pushes price; any fade is T029's own test (fade versus follow on the same events).",
      "event_time": "at the closing bar that completes the flag", "look_ahead_guard": "closed bars only",
  },
  sources=[S(4, "B4-R08", "pp.15-18, 64-65, 121-123", "ALREADY PLANNED", "moderate"),
           S(3, "NIS-X02", "pp.55-57, 65, 72, 98, 144, 199-205", "ALREADY PLANNED", "weak", "springs and upthrusts as sweep_rev / failed_brk (T029); the Wyckoff entries are in that family")],
  arms=[A("Nison volume filter", "NIS-X02", "light-volume break, heavy-volume reclaim"),
        A("fade versus follow", "NIS-X02 / T029", "same events, both directions")],
  ledger="T029 features (MI sweep_rev, failed_brk) and T031 policy", tier="Phase 10 feature",
  verdict="ALREADY PLANNED",
  verdict_reason="Equal-high/low and sweep flags are T029 Phase 10 features and the FAILED_BREAK exit is part of SS-03; the entry block must still beat a random veto.",
  disagreement="B4-R08: judge ADOPT, skeptic ALREADY PLANNED; final ALREADY PLANNED.",
  evidence_quality="moderate", evidence_note="Osler 2003/2005: stops cluster beyond levels and price often accelerates through them, which argues against an automatic fade.",
  comparators=["random veto with the same block rate", "fade versus follow on the same events"],
  costs_note="Avoidance flag; the T029 fade, if tested, pays the standard costs.")

R(canonical_id="SS-12", name="Role-reversal retest and throwback re-entry (price-only)",
  subfamily="level", kind="strategy",
  definition={
      "inputs": "level R (SS-09 registry level, a pattern boundary or a broken line) and its SS-03 BREAK at t_b; closed bars; ATR14",
      "units": "ATR; percent of price; bars",
      "rule": "Primary (Murphy): RETEST LONG if, within 20 bars of the flip, low_t <= R + 0.25 ATR and close_t > R (vr_t < 1 as a stratum): buy at the next open; stop R - max(0.5 ATR, 1% of R); target the next stronger level or the pattern's measure rule; invalidate on a close back through R by the SS-03 filter. Arm B (Bulkowski throwback-resumption): price first moves >= 0.5 ATR away from bo, then returns within 0.1 ATR of bo within 30 bars; enter only when price resumes (a close above the high of the bar that made the retest low), never during the retrace; stop beyond the retest extreme + 0.5 ATR; target the original measure rule; cancel on a close back inside the pattern (then SS-30). Arm C (Nison): a confirmed candle reversal inside the flipped zone is the trigger. Arm D (Murphy tranche C, SS-53): a limit at L + 0.1 ATR on a retest within 10 bars. SHORT mirrors. The denominator includes breakouts that never came back (runaways), with the missed-move cost reported.",
      "event_time": "the trigger close", "look_ahead_guard": "level and flip known before the retest; 'had a throwback' is never a feature at entry",
  },
  sources=[S(4, "B4-R09", "pp.55-64, 72-73, 151, 401", "STRATEGY-LAB CANDIDATE", "weak", "role-reversal retest entry"),
           S(8, "B8-R08", "pp.20-21, 344, 356, 383, 413, 576, 740, 776, 991", "STRATEGY-LAB CANDIDATE", "weak", "part (b): resumption re-entry"),
           S(3, "NIS-X01", "pp.107, 109, 150, 185, 205-211, 252-262", "ALREADY PLANNED", "weak"),
           S(7, "WYK-F07", "pp.24-32", "STRATEGY-LAB CANDIDATE", "weak", "retest hold rate of broken polarity levels (screen)")],
  arms=[A("Murphy retest", "B4-R09", "touch within 0.25 ATR, close back above, within 20 bars"),
        A("throwback-resumption", "B8-R08", "0.5 ATR away, back within 0.1 ATR, resume"),
        A("candle-confirmed retest", "NIS-X01", "confirmed candle reversal in the flipped zone"),
        A("retest limit tranche", "B4-R43", "limit at L + 0.1 ATR within 10 bars"),
        A("depth levels as the level source", "B8-R08 (T005, T066)", "order-book depth instead of chart levels")],
  ledger="MI reclaim_rej setup ledger; pattern-specific retests in T165", tier="Tier B (B8-R08) / Tier 3 (B4-R09)",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="The reclaim-and-reject setup already exists in the plan (NIS-X01 ALREADY PLANNED), so this is not a new family: every arm is a counted trial in its ledger, and none has evidence. The price-only rule is also the twin that the volume-conditioned retests (W5-R04, WYK-E04/S11, W6-S19, VSA-L01) must beat.",
  disagreement="NIS-X01 ALREADY PLANNED versus B4-R09, B8-R08, WYK-F07 STRATEGY-LAB: resolved as above.",
  evidence_quality="weak", evidence_note="Published FX levels interrupted trends more than chance (Osler 2000) but price often accelerates through stop clusters (Osler 2003); about a third of breakouts never pull back (practitioner figure, WYK-S11).",
  comparators=["immediate breakout entry with the same stop", "T162 'Donchian breakout then first pullback' with identical stops and targets", "placebo levels with the same distance distribution", "matched random entries"],
  costs_note="Waiting for a retest can raise the hit rate while lowering total R; report net R including missed runaways.")

# ---------------------------------------------------------------- lines and channels
R(canonical_id="SS-13", name="Causal trend lines (construction, validity, bounce, break-exit, fan, acceleration)",
  subfamily="line", kind="feature",
  definition={
      "inputs": "SS-01 confirmed swing lows (bar lows) and highs; closed bars; ATR14; SS-02 state",
      "units": "price (log for long spans); slope in ATR per bar; ATR bands; bars",
      "rule": "UP LINE through the two most recent confirmed rising swing lows P1 < P2, valid only if no close falls below the segment between the anchors (arm: no bar low); line(t) = linear extrapolation in bar index, log price if the span exceeds 50 bars or 30% (linear arm). TENTATIVE at two points; VALID after a third touch (a later confirmed low within 0.25 ATR, then a close back above) (arm: valid from the first close above the highest high between the anchors). Features: touch count, span in bars, slope_norm = rise per bar / ATR (replaces '45 degrees'), signed distance in ATR. BOUNCE LONG (higher-degree SS-02 UP): low_t <= line_t + 0.25 ATR and close_t > line_t; stop on BREAK_DOWN(line) or line - 1 ATR. BREAK (SS-03 filter): exit longs and block new longs; never a short trigger on its own. FAN: after each valid break re-anchor from the trend origin through the next confirmed reaction pivot; the third line's break is the exit/reversal signal; the re-anchoring rule is fixed in advance. ACCELERATING LINES: >= 3 lines through successive pivot-low pairs, each slope >= 1.5x the previous; a close below the latest is a TREND_CHANGE flag. SHELL_DIVER: after a demand-line break the next confirmed up-wave fails below both the prior high and the supply parallel (bearish) or makes a new high (resumes). Expiry: a close beyond with follow-through, or 3 x span bars without a touch; never redrawn. Break objective (context only): D = max(high - line) over the segment, objective = line at the break - D. Down lines mirror; rising resistance at all-time highs is an arm.",
      "event_time": "line valid from its validity bar; break at the breaking close",
      "look_ahead_guard": "anchors only confirmed pivots; never re-picked with later data; no other rule depends on lines until the Stage 1 screen passes",
  },
  sources=[S(4, "B4-R11", "pp.39-40, 65-80, 102, 106, 193-194, 401-402", "STRATEGY-LAB CANDIDATE", "weak"),
           S(3, "NIS-X04", "pp.179, 193-199, 265", "STRATEGY-LAB CANDIDATE", "weak"),
           S(5, "W5-R16", "pp.11-25, 29-31, 35-36, 69", "STRATEGY-LAB CANDIDATE", "weak", "demand/supply lines, LINE_BREAK, SHELL_DIVER"),
           S(7, "WYK-F07", "pp.24-32", "STRATEGY-LAB CANDIDATE", "weak", "demand and supply lines; break as alert"),
           S(8, "B8-R54", "pp.32-33, 490-494, 508-509, 625-627, 844-846, 910-913", "ADOPT", "weak", "item (3): accelerating trendlines"),
           S(6, "W6A-045", "pp.50-51, 53, 55, 58", "KNOWLEDGE ONLY", "strong"),
           S(6, "W6-F06", "pp.51, 53, 59-62, 130, 177", "KNOWLEDGE ONLY", "weak", "trend clusters parked until simple lines and channels pass")],
  arms=[A("validity: third touch", "B4-R11", "later confirmed low within 0.25 ATR then close back above"),
        A("validity: close above intervening high", "W5-R16", "first close above the highest high between anchors"),
        A("touch band 0.2 ATRr", "NIS-X04", "bar extreme within 0.2 ATRr"),
        A("break: follow-through", "W5-R16", "LINE_BREAK with next-bar extension"),
        A("break: alert only", "WYK-F07", "C_t < line - 0.25 ATR"),
        A("exit: third fan line", "B4-R11", "fan principle"),
        A("exit: speedline (one variant only)", "B4-R14", "the single surviving speedline-break exit"),
        A("rising resistance at all-time highs", "NIS-X04", "line through rising highs"),
        A("log versus linear", "MUR3-048", "both counted")],
  ledger="T165 (= TB4-a) Tier 3 / Tier C screen; then an MI-F16 convergence family", tier="Tier 3",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="Every source treats lines as hypotheses behind a leakage and placebo test; Williams admits no research exists; the break rule (exit, never reverse) is adopted separately in SS-07 (M2-75).",
  disagreement="NIS-X04: judge ADOPT (feature), skeptic LAB; final LAB Tier C. Validity and break definitions differ across Murphy, Weis, Villahermosa and Nison: counted arms.",
  evidence_quality="weak", evidence_note="No rigorous published test of trendline rules was found; re-anchoring after the fact is the main overfitting risk.",
  comparators=["random lines of equal slope and age (placebo)", "ATR trail on identical entries for the exit study", "RSI(14) > 70 at equal event counts for overbought-type features"],
  costs_note="Bounce entries pay the standard costs; the exit study compares net R against an ATR trail.")

R(canonical_id="SS-14", name="Trend channels (parallel line, position zones, overbought line, shortfall, channel break)",
  subfamily="line", kind="feature",
  definition={
      "inputs": "a valid SS-13 base line; confirmed pivots between its anchors; closed bars; ATR14; (volume-anchored arm: UHV bar volume from the VSA family)",
      "units": "channel position p (unitless); ATR; bars",
      "rule": "CHANNEL LINE = parallel to the base line through the highest high between its anchors; confirmed once a later confirmed peak within 0.25 ATR of it turns down and price returns to the base line (arm: valid from the second pivot's confirmation, rebuilt only on a new confirmed pivot). Construction arms: traditional two-low channel (default); volume-anchored channel (anchor = a pivot low with ultra-high volume after two rising lows, second anchor = the highest-volume pullback, parallel through the high between them; rebuild after a close below the lower line by more than 1/4 of the width); causal OLS of log price over 100 bars +- 2 sigma (fallback, flagged); reverse up-line (through two rising swing highs with a parallel through the lowest low between them); inverted lines (expected pullback zone). Features: p = (C - base(t)) / (chan(t) - base(t)); zones p < 0, 0-0.25, 0.25-0.75, 0.75-1, > 1; OB_CHANNEL = C > chan + 0.1 ATR; REV_OVERSHOOT = H above the reverse channel's upper line; WEDGE flag (line through the last two highs slopes less than the base line and the last high is below the channel line); shortfall s = (chan_t - peak)/width at each confirmed peak; rebuild rate. Uses (all Lab): partial take-profit of trading units at chan - 0.1 ATR; BREAK_UP(chan) = acceleration, which may only permit adds to winning positions inside the Risk Engine caps and triggers a re-anchor; s >= 0.25 tightens the stop to the last minor low and halves the trading units; a channel breakout targets one width. No counter-trend shorts at the channel line. BREADTH (share of the universe with REV_OVERSHOOT) is regime context only.",
      "event_time": "channel valid from its confirmation bar", "look_ahead_guard": "anchors only from confirmed pivots (k = 3 confirmation in the VSA arm); NULL until both anchors exist",
  },
  sources=[S(4, "B4-R12", "pp.80-85, 332-334", "STRATEGY-LAB CANDIDATE", "weak"),
           S(5, "W5-R16", "pp.11-25, 29-31, 35-36, 69", "STRATEGY-LAB CANDIDATE", "weak", "normal and reverse channels, OB_CHANNEL, REV_OVERSHOOT, BREADTH, WEDGE_ACTIVE"),
           S(7, "WYK-F07", "pp.24-32", "STRATEGY-LAB CANDIDATE", "weak", "overbought/oversold line, inverted lines, wedge flag"),
           S(6, "W6-F05", "pp.50-57, 87, 113-114, 129, 172-173, 176", "STRATEGY-LAB CANDIDATE", "weak"),
           S(2, "VSA-G03", "pp.58-63, 91, 113-114, 156, 179", "STRATEGY-LAB CANDIDATE", "weak", "anchored channel and quadrants; its use as a VSA entry filter stays in the VSA family")],
  arms=[A("traditional channel", "W6-F05 / B4-R12 / W5-R16 / WYK-F07", "two rising lows + parallel through the intervening high"),
        A("volume-anchored channel", "VSA-G03", "UHV anchor + highest-volume pullback"),
        A("regression channel (fallback)", "VSA-G03", "causal OLS of log price, 100 bars, +-2 sigma"),
        A("reverse up-channel", "W5-R16", "two rising highs + parallel through the lowest low"),
        A("partial take-profit at the channel", "B4-R12", "versus fixed 2R versus trailing"),
        A("shortfall warning", "B4-R12", "s >= 0.25")],
  ledger="T165 (= TB4-a) Tier 3 screen; VSA entry-filter use in T164 (VSA)", tier="Tier 3",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="All five sources keep channels as a Tier 3 screen that must beat a placebo before the brains see it; the superiority claims ('beats mathematical overbought tools', 'far more reliable') are never cited.",
  disagreement="W6-F05: judge ADOPT, skeptic LAB; final LAB. VSA-G03, W6-F05 and WYK-F07 each name a different construction; BATCH-6 and the VSA-G03 card ask for this merge: each construction is a counted arm.",
  evidence_quality="weak", evidence_note="Williams admits trend lines have no research behind them (W6A-045); pivots exist only k bars later, the largest leakage risk.",
  comparators=["placebo channels from random pivot pairs of equal spacing", "matched random bars for the overbought test", "RSI(14) > 70 at equal counts"],
  costs_note="Adds on acceleration go only to winning positions, inside the approved per-trade risk, re-approved by the Risk Engine; nothing raises a user limit.")

R(canonical_id="SS-15", name="Retracement-zone pullback (generic 1/3-2/3 zone; Fibonacci not special)",
  subfamily="line", kind="strategy",
  definition={
      "inputs": "intermediate swing L -> H from SS-01; SS-02 higher-degree state; SS-09 levels; SS-13 lines; EMA20; closed bars",
      "units": "retracement fraction r; ATR",
      "rule": "Leg from a confirmed intermediate low L to H (H confirmed once the pullback exceeds k*ATR). r_t = (H - C_t)/(H - L). LONG in higher-degree UP when r enters [0.33, 0.667] (tactical sub-zone [0.40, 0.60] arm). Confluence C = count of {registry level, up trendline, real unfilled gap edge, EMA20} within 0.5 ATR. Trigger: a close above a tight down-line through the pullback's confirmed minor highs, or a close above the previous bar's high. Stop = min(0.667 level, confluence level) - 0.25 ATR; target H (H + 0.618(H - L) is context only). Invalidation: a close with r > 0.687. SHORT mirrors. The 38.2/50/61.8% levels are one zone, never separate signals; Fibonacci is tested only as exact level versus +-5% neighbours and holds at most one counted slot in the CONV ablation; it is never cited as support.",
      "event_time": "the trigger close", "look_ahead_guard": "H known only after its confirmation",
  },
  sources=[S(4, "B4-R13", "pp.26, 85-87, 336-338, 402", "STRATEGY-LAB CANDIDATE", "weak"),
           S(3, "NIS-X05", "pp.213-216, 257", "KNOWLEDGE ONLY", "weak", "Fibonacci part")],
  arms=[A("tactical sub-zone", "B4-R13", "[0.40, 0.60]"),
        A("exact Fibonacci versus +-5% neighbours", "B4-R13 / NIS-X05", "null comparison only"),
        A("confluence C >= 1 versus C = 0", "B4-R13", "ablation")],
  ledger="T165 (= TB4-a) Tier 3", tier="Tier 3",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="A generic pullback-depth rule with a random-depth null; Fibonacci itself stays KNOWLEDGE ONLY (NIS-X05) and consistent with that, only as a null arm.",
  disagreement="NIS-X05: judge LAB, skeptic KNOWLEDGE ONLY; final KNOWLEDGE ONLY, compatible with B4-R13's treatment.",
  evidence_quality="weak", evidence_note="A 2022 equity study found Fibonacci and non-Fibonacci zones behave alike; Gurrib, Nourani and Bhaskaran (2022) found weak results on crypto; the zone covers most pullbacks by construction.",
  comparators=["the same trigger at random depths in [0.2, 0.8]", "matched random entries", "T162 and TSMOM direction with identical exits"],
  costs_note="Standard costs; report the pullback-depth distribution per timeframe.")

R(canonical_id="SS-16", name="Geometric lore: Elliott counts, Fibonacci ratio and time targets, Gann, speed and fan lines, 45-degree lines",
  subfamily="line", kind="rejected-claim",
  definition={
      "inputs": "n/a", "units": "n/a",
      "rule": "No input to triggers, stops, sizes, targets or plan justification. When the wave labeller finds no valid count or several, ELLIOTT = NONE; no plan may cite a wave count as its only reason; at most, a clear count agreeing with independent tools may justify tightening a stop. The brains may not cite Gann angles, speed or fan lines, Fibonacci time windows, 45-degree slopes, harmonic or Fibonacci ratio targets. Surviving tests: M4-070 (with a fixed zigzag k = 3 ATR frozen per fold, does a 5-swing counter-trend leg continue more often than a 3-swing leg?) at the bottom of the queue; one speedline-break exit arm inside SS-13. Any time-based feature needs fixed anchors and a random-anchor null.",
      "event_time": "n/a", "look_ahead_guard": "n/a",
  },
  sources=[S(4, "B4-R40", "pp.319-342", "REJECT", "weak"),
           S(4, "B4P5-10", "pp.338-340", "REJECT", "strong"),
           S(4, "B4P5-16", "pp.340-342", "ADOPT", "moderate", "plan-validator rule: never the sole basis"),
           S(4, "B4-R14", "pp.87-90", "REJECT", "weak"),
           S(4, "M2-17", "pp.76-77, 90-91", "REJECT", "strong"),
           S(7, "WMD1-PF-03", "p.59", "REJECT", "weak")],
  arms=[], ledger="none (M4-070 last in T165)", tier="n/a",
  verdict="REJECT",
  verdict_reason="Subjective, revisable after misses, scale-dependent, and with many lines or ratios some always fit afterwards; no peer-reviewed out-of-sample support.",
  disagreement="B4-R40: judge KNOWLEDGE ONLY, skeptic REJECT; final REJECT. B4-R14: judge LAB, skeptic REJECT; final REJECT with one speedline exit arm kept in SS-13. B4P5-16 is an ADOPT plan-validator guard inside this REJECT.",
  evidence_quality="strong", evidence_note="Strong evidence that the claims are not usable: with eight anchor pairs a random turn falls in some Fibonacci time window about 77% of the time (B4P5-10).",
  comparators=["n/a"], costs_note="n/a")

# ---------------------------------------------------------------- trend comparators
R(canonical_id="SS-17", name="Donchian channel breakout (T162) - the plain breakout comparator",
  subfamily="trend-comparator", kind="strategy",
  definition={
      "inputs": "closed klines H, L, C of the test timeframe (aggregated from 1m); Wilder ATR(20) = N; MARK price for stops",
      "units": "N, X in bars; stop multiple m in N (ATR20)",
      "rule": "upper_t = max(H[t-N..t-1]), lower_t = min(L[t-N..t-1]): prior completed bars only, bar t excluded. At the close of t: LONG if C_t > upper_t; SHORT if C_t < lower_t; nothing if a position is open on the symbol (one-way mode). Fill at the open of t+1 plus 100-500 ms latency plus stressed slippage (arm: resting stop-entry at the channel level, filled at the worse of trigger and next price). Initial stop: exchange-side STOP_MARKET on MARK at fill - m*N (long) / + m*N (short), N_t = (19*N_{t-1} + TR_t)/20 with TR_t = max(H-L, |H-C_{t-1}|, |L-C_{t-1}|); never widened or moved. Exit (channel_exit): LONG when C < min(L of the prior X bars), SHORT when C > max(H of the prior X bars), filled at the next open; the stop counts first if both fall in one bar. A reversal is an exit followed by a separate entry, never one order.",
      "event_time": "the close of the breaking bar", "look_ahead_guard": "channel excludes bar t; STALE_SIGNAL leakage flag must be zero (BATCH-1 ratia-07)",
  },
  sources=[S(1, "BUC-01", "printed pp.25-27, 32-34", "STRATEGY-LAB CANDIDATE", "weak", "T162a"),
           S(1, "BUC-02", "printed pp.26-27, 34-36", "STRATEGY-LAB CANDIDATE", "weak", "T162b"),
           S(1, "BUC-03", "printed pp.32-34, Tables 5.9-5.12", "KNOWLEDGE ONLY", "weak", "results prior"),
           S(1, "BUC-04", "printed pp.34-36, Tables 5.13-5.16", "KNOWLEDGE ONLY", "weak", "results prior"),
           S(1, "BUC-10", "printed p.27", "STRATEGY-LAB CANDIDATE", "weak", "T162c pyramiding arm"),
           S(4, "B4-R29", "pp.215-220, 362", "ALREADY PLANNED", "moderate", "4-week rule variants for the T162 ledger"),
           S(4, "B4-R30", "pp.207-211, 469-472, 512-513", "STRATEGY-LAB CANDIDATE", "weak", "Keltner breakout arm only; Bollinger and STARC go to the indicator family")],
  arms=[A("T162a Turtle System 1", "BUC-01", "N=20, X=10, m=2; grid N 15/20/25/30, X 7/10/15, m 1.5/2/2.5/3; 4h and 1d (1h cost stress)"),
        A("T162b Turtle System 2", "BUC-02", "N=55, X=20 (classic exit; the thesis's printed exit is an error), m=2; grid 45/55/65, 15/20/25"),
        A("4-week rule, continuous", "B4-R29", "N = 28 daily bars (search 14, 20, 28, 55); reversal = exit then separate entry"),
        A("4-week rule, non-continuous", "B4-R29", "exit on the opposite 7- or 14-bar break, then flat"),
        A("Murphy structure stop", "B4-R29", "initial 14-bar low - 0.25 ATR, trail to the 7-bar low after +3 ATR"),
        A("weekly", "B4-R29", "4 completed Binance weeks"),
        A("RANGE-regime length", "B4-R29", "N = 56 in RANGE"),
        A("lookback ensemble", "B4-R29 (Zarattini et al. 2025)", "ensemble preferred to one N"),
        A("MA-cross filter use", "B4-R29", "take a B4-R28 cross only if price clears the prior 14-bar high within 5 bars"),
        A("Keltner breakout", "B4-R30", "long state from C > EMA20 + 2*ATR10 until C < EMA20 - 2*ATR10; pullback entry low <= EMA20 and C > EMA20, stop EMA20 - 1 ATR"),
        A("resting stop-entry", "BUC-01", "stop-entry at the channel"),
        A("T162c adds to winners (low priority)", "BUC-10", "only after T162a/b pass; units 1/4 of the Phase 4 size, <= 4 units; add each +N/2 beyond the last fill with N fixed at entry, <= 3 adds, only while the whole position is in profit; every stop moved to newest fill - 2N only if tighter; Risk Engine re-approves the whole position (sum qty x stop distance <= user max risk per trade, cluster cap R7); an add that does not fit is refused, never resized")],
  ledger="T162 (proposed BATCH-1, Tier 1)", tier="Tier 1, Phase 15",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="T162 is a proposed Tier 1 Lab family and the mandatory plain-breakout comparator for every SS pattern and for the VSA and Wyckoff breakouts. B4-R29's ALREADY PLANNED means 'already in the T162 ledger', not tested.",
  disagreement="B4-R29 ALREADY PLANNED versus BUC-01/02 STRATEGY-LAB CANDIDATE: label difference only; final STRATEGY-LAB CANDIDATE. Needs the channel_exit grammar primitive (human-approved release).",
  evidence_quality="weak", evidence_note="Bucek: zero fees, in-sample, four BTC-tied pairs 2017-2021; BTC gross 2.42R (1D), 0.51R (4H), 0.21R (1H) per trade with profit concentrated in one month. Literature: old futures studies positive, later decay (Park and Irwin 2007); no out-of-sample BTC predictability across about 15,000 rules (Hudson and Urquhart 2021).",
  comparators=["cash", "buy-and-hold and short-and-hold at matched volatility", "exposure-matched random entries (side mix, frequency, holding time)", "SMA crossover with the same ATR stop and exits (B4-R28 / ratia-06)", "volatility-scaled TSMOM (B4-R32)", "for T162c: the no-add parent on the OOS expectancy lower bound, drawdown and CVaR (LR-24 margin 0.10)"],
  costs_note="Rough cost per trade before funding: 0.11R (1h), 0.05R (4h), 0.02R (1d), from 12 bps (BTC) to 35 bps (median) round trip; longs pay funding most of the time, so long and short are reported apart; 1h only as a cost-stress variant.")

R(canonical_id="SS-18", name="Percent-reversal (Zweig/Davis) trend model",
  subfamily="trend-comparator", kind="strategy",
  definition={
      "inputs": "closed weekly or daily closes",
      "units": "p in percent (or c x sigma)",
      "rule": "State LC, HC, trend; start LC = HC = C, trend = 0, and the first p move sets the state with no order. If trend = +1 and (HC - C)/HC >= p: SELL, trend = -1, LC = C. If trend = -1 and (C - LC)/LC >= p: BUY, trend = +1, HC = C. Every bar LC = min(LC, C), HC = max(HC, C). No pyramiding. Signals at the close fill at the next open. Always-in reversals are executed as flatten, then a new plan.",
      "event_time": "the signal close", "look_ahead_guard": "running extremes from closed bars only",
  },
  sources=[S(4, "B4-R50", "pp.499-503", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("weekly p", "B4-R50", "p in {8, 12, 16, 20}% or c x sigma_week"),
        A("daily across the universe", "B4-R50", "for enough trades"),
        A("long/flat", "B4-R50", "no shorts"),
        A("original 4% weekly", "B4-R50", "replication only")],
  ledger="T162", tier="Tier 2 (Murphy order step 3)",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="A filter rule with exact printed code; belongs in the T162 trend ledger.",
  disagreement=None,
  evidence_quality="weak", evidence_note="The book's PF 2.79 is in-sample, without costs, on a non-investable geometric index; filter-rule profits decayed in other markets.",
  comparators=["T162 Donchian", "TSMOM under B4-R00"],
  costs_note="Weekly bars on BTC and ETH alone give too few trades for the gate.")

R(canonical_id="SS-19", name="Point-and-figure signals with percentage boxes",
  subfamily="trend-comparator", kind="strategy",
  definition={
      "inputs": "1m klines; trailing 365-day daily sigma",
      "units": "box b in log price; reversal r in boxes",
      "rule": "Box b = ln(1 + p), p = c x trailing 365-day daily sigma, frozen per walk-forward fold (search p 1-4% on majors); reversal r = 3 (arms 1, 2); per bar, extension is checked before reversal and at most one of the two happens. Signals: B-1 (an X column >= prior X top + 1 box), S-1 mirror; B-2/S-2 add a rising bottom or declining top; complex B-3..B-8 are separate rare hypotheses. 45-degree filter in box units: longs only above SL(j) = bottom(lowest O) - b + (j - j0)*b; shorts mirror. Stop below the last O column - 1 box, trailing. POLE: after >= 10 boxes with no reversal, stop at the 3-box reversal point and re-enter on the next 3-box reversal in the trend direction. Flatten before any reversal. The trigger price is known in advance (a clean resting stop-entry).",
      "event_time": "the bar on which the column completes the signal", "look_ahead_guard": "box size from training-window volatility only",
  },
  sources=[S(4, "B4-R38", "pp.265-296", "STRATEGY-LAB CANDIDATE", "weak"),
           S(4, "M4-054", "pp.288-291", "REJECT", "weak", "six chart wins are not evidence")],
  arms=[A("box size", "B4-R38", "p in {1, 2, 3, 4}%"), A("reversal", "B4-R38", "1, 2, 3 boxes"), A("complex signals", "B4-R38", "B-3..B-8, separate")],
  ledger="T162 family", tier="Tier 3",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="With log boxes it is a percent-reversal breakout; it must beat Donchian with the same risk.",
  disagreement="M4-054: judge KNOWLEDGE ONLY, skeptic REJECT; final REJECT as evidence only (the method itself stays LAB).",
  evidence_quality="weak", evidence_note="Results are sensitive to box and reversal size (Anderson and Faff 2008, UNVERIFIED); every pair is a trial.",
  comparators=["T162 Donchian with the same risk", "matched random entries"],
  costs_note="Standard costs; trailing stops on 1m-built columns need 1m path order.")

R(canonical_id="SS-20", name="Point-and-figure and renko congestion-count targets",
  subfamily="measured-move", kind="target-module",
  definition={
      "inputs": "P&F built from closes (high/low arm) or renko bricks; congestion columns; daily ATR14",
      "units": "boxes, columns, price",
      "rule": "Box = 0.5 x daily ATR(14) frozen at the congestion start [0.25-1.0] or 0.5% [0.25-1%]; Wyckoff pre-registered variant: high-low P&F, box 1% of price at the range start, 3-box reversal, multiplier 3; reversal 3 boxes [2-5]. Congestion: >= 5 columns [4-12] within a 6-box band. Horizontal count target = congestion line +- columns x box x reversal; Wyckoff endpoints classic (added to the LPS), moderate (range low), conservative (per phase), counting from the LPS back to the first sign of demand; distribution counts are subtracted. Renko count = waves x brick + line. A close back inside the congestion drops the target. Counts never enter reward-to-risk checks, sizing, plan targets or exits (no COUNT_MET exit) until the study passes; usable only after the count's endpoint exists.",
      "event_time": "count fixed at the breakout from the congestion", "look_ahead_guard": "endpoints from confirmed events only; box frozen at the congestion start",
  },
  sources=[S(2, "VSA-X03", "pp.157, 160-161", "STRATEGY-LAB CANDIDATE", "weak"),
           S(7, "WYK-X03", "pp.56-59, 221", "STRATEGY-LAB CANDIDATE", "weak"),
           S(5, "W5-R20", "pp.68, 128-133, 179-198", "KNOWLEDGE ONLY", "weak")],
  arms=[A("ATR box", "VSA-X03 / W5-R20", "0.5 x ATR"), A("percent box", "VSA-X03 / WYK-X03", "0.5% or 1%"),
        A("multiplier x3 versus x1", "WYK-X03", "chart versus text"), A("endpoints", "WYK-X03", "classic, moderate, conservative"),
        A("renko count", "W5-R20", "waves x brick + line")],
  ledger="T165 target module, shared with the Wyckoff ledger (BATCH-7 T163)", tier="lowest priority (Tier 3)",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="Lowest-priority, target-only study against random targets; until it passes, counts may not touch any plan field. This is exactly BATCH-5's restriction, so the KO/LAB difference is a label difference.",
  disagreement="W5-R20 KNOWLEDGE ONLY (judge LAB, skeptic KO) versus VSA-X03 and WYK-X03 STRATEGY-LAB CANDIDATE: resolved as LAB, lowest priority, with W5's restriction.",
  evidence_quality="weak", evidence_note="BATCH-7 found the only worked example drawn after both targets were met; on Weis's S&P chart nearly all counts were unfulfilled when written; the printed '17 columns' must be 27 (p.181).",
  comparators=["random placebo targets at the same distance distribution", "the scaled range-height projection", "fixed 2R and 3R exits on the same entries"],
  costs_note="Target module; consumers pay the standard costs.")

R(canonical_id="SS-21", name="Two-degree swing pullback entry",
  subfamily="trend-comparator", kind="strategy",
  definition={
      "inputs": "SS-01 pivots at minor (k 1.5) and intermediate (k 3) degree; SS-02 state from closed higher bars; ATR14",
      "units": "ATR; bars",
      "rule": "4h and 1d. LONG at the close of t when (1) the intermediate-degree state is UP; (2) a confirmed minor swing low Lm lies above the last intermediate swing low Li; (3) C_t breaks the last minor swing high by the SS-03 filter. Fill next open. Stop Lm - 0.25 ATR on MARK. Target 1 = last intermediate high, then trail under each new confirmed minor low. Exit on a close below Li or an intermediate state change. SHORT mirrors.",
      "event_time": "the breaking close", "look_ahead_guard": "pivots only from confirmation; higher-degree state from closed bars",
  },
  sources=[S(4, "B4-R06", "pp.32, 54, 361, 408-409", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("k_minor", "B4-R06", "{1, 1.5, 2}"), A("k_int", "B4-R06", "{3, 4, 6}")],
  ledger="entry overlay inside T162 and TB4-b (trend/momentum)", tier="Tier 2",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="An entry-timing overlay, not a new family; untested.",
  disagreement=None, evidence_quality="weak", evidence_note="Belongs to the best-supported family (trend following) but the timing layer is untested; misses one-way crypto trends that never pull back.",
  comparators=["entering at the TSMOM/Donchian signal with identical exits", "report the cost of missed trends"],
  costs_note="15m is cost-dominated; longs pay funding most of the time.")

# ---------------------------------------------------------------- ranges
R(canonical_id="SS-22", name="Point-in-time trading range / rectangle / box object",
  subfamily="range", kind="feature",
  definition={
      "inputs": "coarse waves or a zigzag of setup-timeframe closes with R_set = 1.5 x ATR14 (SS-01); closed bars; Kaufman efficiency ratio",
      "units": "ATR; bars; ER unitless",
      "rule": "At each pivot confirmation t take the last K = 5 confirmed pivots (pivot price = min low / max high over the bars to confirmation): S = lowest pivot low, Rz = highest pivot high, H = Rz - S. Established when 1.5A <= H <= 6A, span >= 20 bars, >= 2 pivot lows within 0.25H above S and >= 2 pivot highs within 0.25H below Rz, and ER of closes over the span <= 0.35. Then S and Rz are frozen. The range lasts while closes stay within [S - 0.25A, Rz + 0.25A]; it ends on acceptance outside (3 consecutive closes beyond a bound by > 0.25A) or after 300 bars with no pivot inside; new inside pivots extend it in time only; a deeper excursion is first evaluated as a spring or upthrust (Wyckoff family); any redraw is a new versioned object (symbol, timeframe, R_id, pivot ids, established_at) with its parent range from the next higher timeframe.",
      "event_time": "established_at", "look_ahead_guard": "frozen bounds; truncation invariance",
  },
  sources=[S(5, "W5-P03", "pp.7-9, 11-15, 27-28, 35, 88-89", "ADOPT", "moderate"),
           S(5, "W5P1-07", "p.7", "KNOWLEDGE ONLY", "weak"),
           S(5, "W5P1-13", "pp.14-15", "KNOWLEDGE ONLY", "weak")],
  arms=[A("Murphy range", "B4-R18", ">= 2 confirmed highs and >= 2 lows each within 0.5 ATR, alternating, width >= 2 ATR, 20-65 daily bars"),
        A("Bulkowski rectangle", "B8-R32", "horizontal top through >= 2 distinct PH separated by a PL, bottom through >= 2 distinct PL, white space, width 14-200 bars, Hgt >= 2 ATR, labelled bottom/top by the intermediate trend in"),
        A("Nison box", "NIS-M01", ">= 15 bars within W <= 4 ATRr, >= 2 touches of each edge within 0.2 ATRr, ER < 0.3"),
        A("Donchian fallback box (context only)", "WYK-S01", "N_box 48 [24-150], width <= 8 ATR, ER <= 0.30, >= 2 swing highs within 0.5 ATR of the top and 2 lows of the bottom"),
        A("S as median of touching lows", "W5-P03", "counted"),
        A("MI RANGE regime band", "W5-P03", "comparison")],
  ledger="TB8-a feature (range object shared with the Wyckoff family)", tier="Phase 10 feature",
  verdict="ADOPT",
  verdict_reason="A frozen, versioned measurement with no trading authority; seven parameters make it the largest specification-search risk, so the primary defaults are frozen (K 5, h_max 6, L_min 20, tol 0.25, er_max 0.35, m_acc 3).",
  disagreement="Range definitions differ (Weis, Murphy, Bulkowski, Nison, Villahermosa fallback): counted arms; the event-anchored Wyckoff range (WYK-S01 primary) stays in the Wyckoff family.",
  evidence_quality="moderate", evidence_note="Ranges also appear in random series: compare detection frequency with GARCH and block-bootstrap synthetic data (WYK-S01 test).",
  comparators=["frequency in GARCH and stationary block-bootstrap synthetic series"], costs_note="n/a (feature)")

R(canonical_id="SS-23", name="Rectangle / box breakout with a height target",
  subfamily="range", kind="strategy",
  definition={
      "inputs": "an established SS-22 range (U, Lw, Hgt); SS-03 break; ATR14",
      "units": "price; ATR; bars",
      "rule": "OCO: BREAK_UP(U) or BREAK_DOWN(Lw) by SS-03; the breakout sets the side, the prior trend sets only the prior probability. Entry at the next open. Stop: back inside by the filter, or mid-range (Murphy), or beyond the nearest opposite pivot inside the rectangle or the midline (Bulkowski; skip if too wide). Target U + (U - Lw) (mirror down); the length projection is rejected. A close back inside cancels the target and exits; a reversal closing beyond the opposite line exits. Return-move entries go to SS-12, partials to SS-25. Gapping plays and flags are attributed first (SS-06). Feature: leg-volume ratio LV(up legs)/LV(down legs) >= 1.2 favours an upside break.",
      "event_time": "the breaking close", "look_ahead_guard": "frozen range; every candidate logged",
  },
  sources=[S(4, "B4-R18", "pp.31, 115-117, 147-151", "STRATEGY-LAB CANDIDATE", "moderate", "breakout branch"),
           S(8, "B8-R32", "pp.563-594", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(3, "NIS-M01", "pp.250-255", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("half-height target", "NIS-M01", "top + 0.5W"), A("upside volume gate", "B4-R18 / B4-R03", "vr gate on the upside branch"),
        A("stop at mid-range", "B4-R18", "versus back-inside-by-filter"), A("rectangle top versus bottom label", "B8-R32", "by intermediate trend in")],
  ledger="T162 (B4) and T165 (BATCH-3/8): trials counted in both until merged", tier="Tier A",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="The best-tested idea in the classical family, but its edge faded; it must show that the flat range adds anything over plain Donchian in a paired test.",
  disagreement="Ledger placement T162 versus T165 (see conflicts).",
  evidence_quality="moderate", evidence_note="Brock et al. 1992 positive before costs; not significant after 1986 (Sullivan et al. 1999); no BTC out-of-sample predictability (Hudson and Urquhart 2021); crypto evidence concentrated early, so pre- and post-2021 are reported apart.",
  comparators=STD_PATTERN_COMP + ["Stage 1: target reach before invalidation versus a volatility-matched random walk (NIS-M01)"],
  costs_note="Standard costs; the paired T162 test uses identical stops, targets and time exits.")

R(canonical_id="SS-24", name="Range-edge fade (in-range scalp)",
  subfamily="range", kind="strategy",
  definition={
      "inputs": "an established SS-22 range; ADX(14) and ER(10) regime inputs (indicator family); candle reversal detectors; ATR14",
      "units": "fraction of width; ATR",
      "rule": "Only in a confirmed RANGE regime (ADX < 20 and falling, ER <= 0.15): buy within 0.15 x width of Lw on a bottom-reversal bar; stop Lw - 0.5 ATR; target mid-range or U - 0.1 x width; mirror at U. Bulkowski arm: only if Hgt >= 4 x cost_rt + 2 ATR; after a line touch, enter on a close >= 0.25 Hgt away from it; stop on a close beyond that line + b; exit at the opposite line. A breakout exits the fade at its stop; any reversal is a new trade; never averaging down.",
      "event_time": "the trigger close", "look_ahead_guard": "regime from closed bars",
  },
  sources=[S(4, "B4-R18", "pp.31, 115-117, 147-151", "STRATEGY-LAB CANDIDATE", "moderate", "fade branch"),
           S(8, "B8-R32", "pp.563-594", "STRATEGY-LAB CANDIDATE", "moderate", "in-range scalp")],
  arms=[A("Murphy fade", "B4-R18", "0.15 x width entry zone, reversal bar"), A("Bulkowski scalp", "B8-R32", "0.25 Hgt away from the touched line")],
  ledger="T029 / T069 (mean-reversion) ledger", tier="Tier A (B8) / Tier 3",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Untested; fails in trends, so it is gated by a confirmed range regime and exits at its stop on any breakout.",
  disagreement=None, evidence_quality="weak", evidence_note="Bollinger-type fades lost after costs (Lento et al. 2007); the scalp fails in trends.",
  comparators=["the breakout branch (SS-23) on the same ranges (fade versus follow)", "T069 z-score fade", "matched random entries"],
  costs_note="Explicit cost floor: Hgt >= 4 x cost_rt + 2 ATR (about 0.5% + 2 ATR on BTC, 1.4% + 2 ATR on the median pair).")

R(canonical_id="SS-25", name="Partial rise / partial decline (early direction hint inside broadening patterns and rectangles)",
  subfamily="range", kind="strategy",
  definition={
      "inputs": "a valid broadening pattern (SS-42/43/44) or rectangle (SS-23) with >= 2 touches per line; SS-01 pivots; ATR14",
      "units": "fraction of Hgt; ATR",
      "rule": "Partial decline: after an upper-line touch, price declines and forms a confirmed PL at least phi x Hgt above the lower line at that bar (phi 0.25; 0.15, 0.25, 0.35), then turns up; trigger (long) = close > midpoint of that PL and the upper-line value (alternative: the normal breakout close); stop PL - 0.5 ATR; exit if price touches the far line and reverses. Partial rise mirrors for shorts. Tested only for pairs with book accuracy >= 74%: ascending-broadening-wedge partial rise, descending-broadening-wedge partial decline, broadening top, right-angled ascending broadening, rectangle-top partial decline, rectangle-bottom partials. Precision over every armed shape, including those later relabelled 'internal partials'.",
      "event_time": "the trigger close", "look_ahead_guard": "the PL only from confirmation; outcome-defined relabelling never removes cases",
  },
  sources=[S(8, "B8-R09", "pp.20-21, 37-38, 41, 55-56, 87, 90, 101-102, 574, 590, 988-990", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("phi", "B8-R09", "{0.15, 0.25, 0.35}"), A("trigger", "B8-R09", "midpoint close versus normal breakout close")],
  ledger="T165", tier="Tier B",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="An early entry with its own code-defined trigger, allowed only as a pre-registered arm (SS-06 rule 4).",
  disagreement="Enters before the pattern's breakout: see the anticipation conflict with M2-55.",
  evidence_quality="weak", evidence_note="Book accuracy is outcome-defined.",
  comparators=STD_PATTERN_COMP + ["the normal breakout entry on the same patterns"], costs_note="Standard costs.")

# ---------------------------------------------------------------- reversal patterns
R(canonical_id="SS-26", name="Swing failure / 1-2-3 trend change (Dow failure swing)",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 confirmed pivots A (high), B (low), C (high); SS-03 break; SS-09 registry; ATR14",
      "units": "ATR; price",
      "rule": "Top: failure swing if C < A - tol (tol 0.25 ATR): SELL on BREAK_DOWN(B). Nonfailure (C >= A): S1 = BREAK_DOWN(B); S2 = wait for a lower swing high E < C and a swing low D, then BREAK_DOWN(D). Stop C + 0.25 ATR. Target B - (max(A, C) - B), trimmed to the nearest registry level and capped at a 100% retracement; FAILED_BREAK within 3 bars exits. 1-2-3 form (logged context): a close above a down trendline through >= 2 pivot highs, a higher confirmed pivot low, then a close above the prior pivot high (mirror for tops). Bottoms mirror, with the volume gate as an arm. Prior-trend gate from SS-04.",
      "event_time": "the breaking close", "look_ahead_guard": "pivots from confirmation only",
  },
  sources=[S(4, "B4-R07", "pp.29-31, 57-58, 117-125", "STRATEGY-LAB CANDIDATE", "weak", "failure-swing part"),
           S(8, "B8-R54", "pp.32-33, 490-494, 508-509, 625-627, 844-846, 910-913", "ADOPT", "weak", "item (4): 1-2-3 trend change, logged"),
           S(4, "MUR1-36", "pp.31-32", "REJECT", "weak", "'68% of moves' is not a prior")],
  arms=[A("failure versus nonfailure S1/S2", "B4-R07", "as defined"), A("1-2-3 context flag", "B8-R54", "logged only"), A("bottom volume gate", "B4-R07", "vr >= 1.5")],
  ledger="T165", tier="Tier 2 (Murphy pattern step)",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Traded only on completion; must beat the momentum and MA baselines on the same dates.",
  disagreement=None, evidence_quality="weak", evidence_note="Dow-theory retests (Brown, Goetzmann and Kumar 1998) used 1902-1929 data without realistic costs; trend signals come late.",
  comparators=STD_PATTERN_COMP + ["B4-R32 and B4-R28 on the same dates"], costs_note="Standard costs.")

R(canonical_id="SS-27", name="Double tops and double bottoms (Adam/Eve variants)",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 confirmed pivots; SS-03 break; ATR14; sig (SS-08)",
      "units": "percent (RAW/VOL); ATR; bars",
      "rule": "Bottom: B1, B2 confirmed PL; C = max H between them. B1 is the lowest low of the prior 60 bars and the trend into B1 is DOWN (or a measured-move correction). Rise (C - min B)/min B >= 10% (RAW/VOL). |B1 - B2|/B1 <= eq_tol (default 4%; grid 2, 4, 6%). Separation 10-120 bars (cap grid 60, 90, 120). No close below min B x (1 - eq_tol) before the breakout. Confirmation = close > C before any close < B2; expiry E = 90 bars. Adam/Eve: n_i = bars within +-10 of the pivot with L <= L_i + 0.2(C - L_i), single lowest bar removed; ADAM if n_i <= 3, EVE if >= 5, else AMBIGUOUS (pooled only). Target C + (C - min B) (or MFE). Stop min B - b. Top mirrors: T1, T2 confirmed PH, V = min L between; T1 the highest high of the prior 60 bars with an uptrend into it; valley depth >= 10% (5, 10%); |T1 - T2|/T1 <= 3%; short on a close < V before any close > max T x (1 + eq_tol); E = 90; target V - 0.5(max T - V) (full height as an arm); stop max T + b. Never enter before confirmation. Bear-regime shorts first.",
      "event_time": "the confirming close", "look_ahead_guard": "pivots from confirmation; every look-alike candidate logged so the confirmation rate is measured on our own detector",
  },
  sources=[S(8, "B8-R21", "pp.213-274", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(8, "B8-R22", "pp.275-334", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(4, "B4-R07", "pp.29-31, 57-58, 117-125", "STRATEGY-LAB CANDIDATE", "weak", "double top/bottom part"),
           S(3, "NIS-T07", "pp.103-108", "STRATEGY-LAB CANDIDATE", "weak", "double-top variant"),
           S(3, "NIS-T08", "pp.104, 107-109", "STRATEGY-LAB CANDIDATE", "weak", "double-bottom variant"),
           S(8, "B8P04-017", "pp.256, 263, 277, 280, 295", "ADOPT", "moderate")],
  arms=[A("Murphy tolerance", "B4-R07", "|A - C| <= max(1.5% of mean, 1 ATR), separation >= 20 daily bars (search 10-60), height A - B >= 2 ATR, prior rise >= 3 ATR, target trimmed to registry and capped at 100% retracement"),
        A("Nison tolerance", "NIS-T07/T08", "peaks within 1.0 ATRr, >= 5 bars apart, bearish candle at the last peak (Western-only arm)"),
        A("eq_tol grid", "B8-R21/R22", "2, 4, 6% (bottoms), 3% and Murphy 1.5% (tops)"),
        A("Adam/Eve classes", "B8-R21/R22", "AA, AE, EA, EE"),
        A("bottom volume gate", "B4-R07", "vr >= 1.5 mandatory in Murphy variant A"),
        A("flat-shelf early entry", "B8-R21", "separate trial"),
        A("holder exits before confirmation", "B8-R22", "exit-policy trials")],
  ledger="T165", tier="Tier A",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="Tier A by outside evidence (information, no proven net profit); never entered before confirmation (B8P04-017 ADOPT).",
  disagreement="Tolerances (1.5%/1 ATR versus 3-4% versus 1 ATRr) and separation (>= 20 daily bars versus 10-120): counted arms in one ledger; Bulkowski statistics are replication targets, never priors.",
  evidence_quality="moderate", evidence_note="Lo, Mamaysky and Wang 2000: double tops change the conditional return distribution, no net profit shown; in Bulkowski's study only 525 of 980 double-bottom look-alikes confirmed and 65% of twin peaks kept rising.",
  comparators=STD_PATTERN_COMP + ["B4-R32 and B4-R28 on the same dates"],
  costs_note="Funding and squeezes on shorts: long and short reported apart.")

R(canonical_id="SS-28", name="Triple tops and triple bottoms (three mountains / three rivers)",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 confirmed pivots; SS-03 break; ATR14",
      "units": "percent; ATR; bars",
      "rule": "Bottom: three confirmed PL separated by >= 10 bars within a band of eq_tol (default 3%; 2, 3, 5%), the middle not clearly lower (else SS-29 H&S bottom). K = max H from P1 to P3. Confirmation: close > K (early arm: close above a falling line through the two intervening PH). Invalid if a close < min P x (1 - eq_tol) comes first. E = 120. Target K + (K - min P). Stop min P - b. Pooled with double bottoms. Top mirrors: short on a close < the lowest low (early arm: close below a rising line through the two valleys); invalid if a close > max P x (1 + eq_tol) first; E = 90; target lowest low - Hgt, gated by SS-07; also an exit signal for longs.",
      "event_time": "the confirming close", "look_ahead_guard": "pivots from confirmation",
  },
  sources=[S(8, "B8-R23", "pp.765-778", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-R24", "pp.779-794", "STRATEGY-LAB CANDIDATE", "weak"),
           S(4, "B4-R18", "pp.31, 115-117, 147-151", "STRATEGY-LAB CANDIDATE", "moderate", "triple-top part"),
           S(3, "NIS-T07", "pp.103-108", "STRATEGY-LAB CANDIDATE", "weak", "three mountain top"),
           S(3, "NIS-T08", "pp.104, 107-109", "STRATEGY-LAB CANDIDATE", "weak", "three river bottom")],
  arms=[A("Murphy completion", "B4-R18", "BREAK_DOWN of the lowest intervening trough (conservative) or the nearest (aggressive)"),
        A("Nison three mountain", "NIS-T07", "three pivot highs (k = 5) within 1.0 ATRr or each rising < 1 ATRr, >= 5 bars apart; bearish candle with its high within 0.5 ATRr of the last peak, then within 20 bars a close below the lowest trough"),
        A("Nison three river", "NIS-T08", "confirmation = close above the highest high between the troughs within 20 bars; bullish candle at the third trough as a stratum"),
        A("eq_tol grid", "B8-R23/R24", "2, 3, 5%"), A("early trendline entry", "B8-R23/R24", "separate trial")],
  ledger="T165", tier="Tier B",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Few events per symbol; pooled with doubles; Murphy, Nison and Bulkowski definitions are arms.",
  disagreement=None, evidence_quality="weak", evidence_note="The author deleted wide patterns; the top's measure rule hit only 40-51%.",
  comparators=STD_PATTERN_COMP, costs_note="Standard costs; clustered effective sample size.")

R(canonical_id="SS-29", name="Head and shoulders (top, bottom, complex, continuation)",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 confirmed pivots; neckline; SS-03 break; ATR14; vr (volume arm)",
      "units": "ATR; fraction of D; bars",
      "rule": "Bottom: confirmed PL LS, HD, RS and PH N1, N2; neckline NL through N1 and N2; D = NL(t_HD) - L_HD; shoulder depths in [0.3D, 0.9D]; |L_LS - L_RS| <= 0.35D; time symmetry in [0.4, 2.5]; width 20-150 bars; prior trend (N = 60) DOWN. Breakout: falling or flat NL -> close > NL(t); rising NL -> close > H(N2) (glossary) [arm: the highest high]; E = 60 after RS; void on a close < L_HD first. Target bo + D. Stop below the lower shoulder - b. Exit on a close below the head. Top mirrors with prior trend UP: rising or flat NL -> close < NL(t); falling NL -> close < L(N2) [arm: right-shoulder low]; target bo - D [alternative: H_HD - L(higher trough) projected from that trough's low, arm from its high; flat-base fall-back = the base]; stop RS high + b [arm: tight stop above max(lower trough, neckline)]. Complex: >= 2 shoulders per side or two heads within 30 bars and eq_tol; inner-H&S early entry as a trial. A decisive close back through the neckline after the break is a failure: exit at once (trading it the other way is SS-30). Second use (top): a downward-only flag blocking new longs on the symbol for N bars after a confirmed top, judged on fewer trades with equal or better expectancy.",
      "event_time": "the breaking close", "look_ahead_guard": "one-sided detection on confirmed pivots; kernel extrema leak the future",
  },
  sources=[S(8, "B8-R25", "pp.374-404", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(8, "B8-R26", "pp.405-437", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(4, "B4-R17", "pp.103-115, 153-155, 514-515", "STRATEGY-LAB CANDIDATE", "weak"),
           S(3, "NIS-T07", "pp.103-108", "STRATEGY-LAB CANDIDATE", "weak", "three-Buddha variant"),
           S(4, "M2-50", "pp.103, 115", "REJECT", "moderate", "'most reliable' claim rejected")],
  arms=[A("Murphy geometry", "B4-R17", "prior rise >= 3 ATR; C > max(A, E) + 0.5 ATR; |A - E| <= max(1.5% of mean, 1 ATR); D < A; E retraces 0.33-1.0 of C - D; symmetry [0.5, 2]"),
        A("Murphy V1", "B4-R17", "SHORT on BREAK_DOWN(N(t)) within 1.5(tE - tA) bars else STALE; stop E + 0.25 ATR"),
        A("Murphy V2 return move", "B4-R17", "rally into N +- 0.25 ATR or to D with vr < 1, then a bearish close; stop N + 1 ATR"),
        A("Murphy V3 bottom anticipation probe", "B4-R17", "0.33-size probe on the break of a tight line over the D-E leg; add on the neckline break only while the probe is in profit; never add to a losing probe"),
        A("Murphy target", "B4-R17", "nearer of N(t_break) - (C - N(tC)) and C - 2(C - D); maximum = origin of the prior trend"),
        A("inverse volume gate", "B4-R17", "vr >= 1.5 on the break (Murphy mandatory; arm here)"),
        A("continuation H&S", "B4-R17", "inverted against the prior trend; enter on the neckline break in the trend direction"),
        A("Nison three Buddha", "NIS-T07", "middle peak > others + 0.5 ATRr; bearish candle at the last peak"),
        A("prior-trend-position filter", "B8-R25 (Chong and Poon 2017)", "variant"),
        A("glossary versus chapter breakout for sloped necklines", "B8-R25/R26", "counted")],
  ledger="T165", tier="Tier A",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="Tier A by outside evidence; information but little stand-alone profit; must beat the momentum and MA baselines because part of the effect is momentum.",
  disagreement="Murphy makes vr >= 1.5 mandatory at inverse patterns; Bulkowski found light volume as good: arm, not mandatory. Target and stop formulas differ: arms. The V3 probe enters before the neckline break: see the anticipation conflict.",
  evidence_quality="moderate", evidence_note="Osler 1998 and Bender, Osler and Simon 2013: H&S trading unprofitable, mainly a volume event; Savin, Weller and Zvingelis 2007: tops predicted risk-adjusted underperformance but a stand-alone short did not pay and part was momentum; Chang and Osler 1999: FX profits dominated by simpler rules.",
  comparators=STD_PATTERN_COMP + ["B4-R32 and B4-R28 on the same symbols and dates", "control for prior momentum"],
  costs_note="Standard costs; shorts pay squeezes and funding asymmetrically.")

R(canonical_id="SS-30", name="Busted pattern: follow the opposite breakout",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "any completed SS pattern with breakout direction d at t_bo; SS-03; ATR14",
      "units": "percent RAW / ATR VOL; bars",
      "rule": "Within 30 bars of t_bo the MFE in d stays below 5% RAW or 2 ATR VOL; then a bar closes beyond the opposite boundary: enter -d at the next open. Stop beyond the failed move's extreme + 0.5 ATR. Target = the pattern's measure rule from the opposite boundary. Time exit 35 bars. Cancel if the opposite close comes more than 30 bars after t_bo; exit on a close back inside the pattern. No long bust during a dead-cat cooling-off period (SS-49).",
      "event_time": "the opposite close", "look_ahead_guard": "MFE measured only up to the decision bar",
  },
  sources=[S(8, "B8-R07", "pp.18, 89, 753, 761-762, 786, 914, 940, 982", "STRATEGY-LAB CANDIDATE", "weak"),
           S(3, "NIS-X03", "pp.48-49, 54, 200-202, 248, 254-255", "ALREADY PLANNED", "weak", "failed-pattern breakout arm (MI failed_brk)")],
  arms=[A("Nison failed-bearish-pattern breakout", "NIS-X03", "a close above the resistance of a completed bearish pattern, no MFE condition"),
        A("MFE threshold", "B8-R07", "5% RAW versus 2 ATR VOL")],
  ledger="T165, pooled across patterns; failed_brk (T029) as comparator", tier="Tier B",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Pooled across patterns; busted cells are tiny and hindsight-measured in the book.",
  disagreement="NIS-X03 ALREADY PLANNED (the failed-breakout family exists) versus B8-R07 LAB: the existing failed_brk setup is the comparator, the bust rule a counted arm.",
  evidence_quality="weak", evidence_note="No outside test.",
  comparators=STD_PATTERN_COMP + ["a plain reversal at the opposite boundary without the MFE condition", "T029 failed_brk / sweep_rev"],
  costs_note="Standard costs.")

R(canonical_id="SS-31", name="Three falling peaks / three rising valleys",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; ATR14", "units": "price; bars",
      "rule": "Falling peaks: PH P1 > P2 > P3 strictly; P1 the highest high of the prior 60 bars; prominences and widths within a ratio of [0.5, 2]; separation >= 2k bars; valleys V1, V2. Short on a close < min(V1, V2) [arms: close < V2 if V2 > V1; close below a rising V1-V2 line]. Invalid on a close > P1 first; E = 60. Target lowest low - (P1 - lowest low). Stop P3 + b. Rising valleys mirror: PL V1 < V2 < V3 strictly, similar size; long on a close > the highest high [arms: the peak between V2 and V3 when the highest high lies between V1 and V2; a close above a falling peak line]; invalid on a close < V3 first; E = 60; target HH + Hgt; stop V3 - b; skip when a congestion block sits just above; bull regime.",
      "event_time": "the trigger close", "look_ahead_guard": "pivots from confirmation",
  },
  sources=[S(8, "B8-R44", "pp.684-697", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8-R45", "pp.698-710", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("trigger variants", "B8-R44/R45", "as listed")],
  ledger="T165", tier="Tier B", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="A late trend-following shape; must beat a T162 short and TSMOM.",
  disagreement=None, evidence_quality="weak", evidence_note="Small 1999-2003 sample for rising valleys.",
  comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-32", name="Bump-and-run reversal (bottom and top, parallel sell lines)",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; OLS lead-in line; ATR14", "units": "ATR per bar; ATR; bars",
      "rule": "Bottom: lead-in line = OLS through >= 2 confirmed PH with slope <= -0.03 ATR/bar over >= 30 bars (horizontal lead-ins rejected); LH = max over the first quarter of (line(t) - L[t]); bump depth BD = max(line(t) - L[t]) afterwards, BD >= 2 LH (1.5, 2, 2.5); bump slope <= 2 x lead-in slope; a confirmed PL at the bump low, then >= 3 bars of rising lows. Breakout: close > line(t); E = 60 after the bump low; dual bump: wait; several valid lead-in lines: require the close above the highest. Target max H in the pattern (half off there). Stop below the latest PL, trailed. Top: lead-in through >= 2 PL, slope >= +0.03 ATR/bar and <= 0.5 x bump slope, >= 30 bars; LH >= 1 ATR; BH >= 2 LH; short on a close < line(t); E = 40; target bo - LH; stop above the latest PH. Sell lines for longs: line_k(t) = line(t) + k x LH; K = highest line closed above; exit the bar after a close below line_{K-1} (pointed bumps: below line_K). An H&S, double or triple top inside the bump takes precedence (SS-06).",
      "event_time": "the breaking close", "look_ahead_guard": "lines from confirmed pivots only",
  },
  sources=[S(8, "B8-R16", "pp.115-131", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8-R17", "pp.132-148", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("BD/LH ratio", "B8-R16", "{1.5, 2, 2.5}"), A("sell-line exit versus trailing", "B8-R17", "exit-policy trial")],
  ledger="T165", tier="Tier B", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Author's own pattern, no outside test; slope ratios replace degrees.",
  disagreement=None, evidence_quality="weak", evidence_note="Small targets inflate the hit rate.", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-33", name="Cup with handle and inverted cup with handle",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; trend start (SS-04); ATR14", "units": "percent RAW/VOL; bars",
      "rule": "Cup: prior rise to the left lip >= 30% from the backward trend start (RAW/VOL); left lip = PH; right lip RL = next PH within lip_tol (5%; 3, 5, 8%); cup 49-455 bars; cup low CL; U-shape: share of cup bars with L <= CL + 0.25(min lips - CL) >= 0.15 (0.10, 0.15, 0.25; arm: quadratic R^2 >= 0.6); handle >= 5 bars with HL >= CL + 0.5(RL - CL) and handle high <= RL; E = 90. Breakout: close > RL (arm: close above a falling handle trendline). Targets T_half = RL + 0.5(RL - CL) (default) and T_full. Stop HL - b, trailed. Log every exit direction. Inverted (bear regime only): rims LR and RR (confirmed PL) within rim_tol (5%; 3, 5, 6%); cup top CT = max H between; handle high HH with RR < HH < CT; E = 120 after RR; short on a close < RR, never inside the handle; targets RR - (HH - RR), half cup, MFE; stop HH + b; check weekly support near RR first.",
      "event_time": "the breaking close", "look_ahead_guard": "curve fits use only bars up to t",
  },
  sources=[S(8, "B8-R18", "pp.149-163", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8-R19", "pp.164-178", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("inner cup and O'Neil variants", "B8-R18", "12-33% depth, 10-15% handle, breakout volume >= 1.5 x average; separate trials"), A("handle trendline trigger", "B8-R18", "counted"), A("inverted-cup targets", "B8-R19", "handle rule, half cup, MFE (the rule was chosen after results)")],
  ledger="T165", tier="Tier B (inverted: bear only)", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Down exits were removed from the book's sample; the inverted cup's measure rule was data-snooped.",
  disagreement=None, evidence_quality="weak", evidence_note="Selection on outcome (p.157).", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-34", name="Rounding bottom (saucer) and rounding top",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "closed bars over 60-250 daily bars (20-130 weeks); SS-01 pivots", "units": "R^2; bars",
      "rule": "Bottom: quadratic fit on bar lows with curvature > 0, R^2 >= rsq (0.6; 0.5, 0.6, 0.75), vertex in the middle 25-75%; left lip = max H in the first 15%; right lip RL = a PH in the last 15%. Breakout: close > RL [arms: close above the lower lip; with a handle, close above RL or a falling handle line]; E = 90. Target RL + (RL - min L). Stop below the handle low (or the latest PL) - b. Exit on a close below the up-trendline from the saucer low. Top: quadratic on highs with curvature < 0, R^2 >= 0.6, vertex in the middle; start low A and right-rim low B (both PL) within 5%; a single bump; up = close > max H, down = close < B; E = 150; early long arm close >= B + 0.3 Hgt; bear pre-breakout short trial (bear regime, prior downtrend, no PL support within 2 Hgt below; after the bounce off B forms a PH and price closes below the prior bar's low, short with a progressive stop).",
      "event_time": "the breaking close", "look_ahead_guard": "fit only bars up to t",
  },
  sources=[S(8, "B8-R38", "pp.595-607", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8-R39", "pp.608-623", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("rsq grid", "B8-R38", "{0.5, 0.6, 0.75}"), A("trigger variants", "B8-R38/R39", "lower lip, handle line, early long, bear pre-breakout short")],
  ledger="T165", tier="Tier B (bottom) / Tier C (top)", verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="An outside test favoured plain resistance levels over rule-identified saucers, so it must beat a plain resistance break; Nison's window-confirmed frypan/dumpling substitute was rejected (NIS-T10) because it needs a gap, not because rounding forms are untestable.",
  disagreement="NIS-T10 REJECT (window-based substitute, candle family) versus B8-R38/R39 LAB (gapless curve fits): different definitions; no conflict.",
  evidence_quality="weak", evidence_note="Zapranis and Tsinaslanidis 2012: plain resistance levels beat saucers on seven US tech stocks; down targets of rounding tops hit 15-24%.",
  comparators=STD_PATTERN_COMP + ["a plain resistance-break rule on the same bars"], costs_note="Standard costs.")

R(canonical_id="SS-35", name="Diamond bottoms and tops",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots within a 15-90 bar window; ATR14", "units": "bars; price",
      "rule": "Widening half: PHs rise to PHmax and PLs fall to PLmin, with at least one earlier PH below PHmax and one earlier PL above PLmin. Narrowing half: at least one lower PH after PHmax and one higher PL after PLmin. PHmax and PLmin in the middle 20-80% of the window. Right-side lines: upper through PHmax and a later PH, lower through PLmin and a later PL. Prior trend (N = 20) DOWN = bottom, UP = top. Breakout: close beyond a right-side line(t); E = 15. Targets bo +- (PHmax - PLmin) or the start of the run into the diamond. Stop beyond the last right-side opposite pivot. Reward/risk >= 2. Overlap with an H&S: the smaller target (SS-06). Cells with N >= 30 only.",
      "event_time": "the breaking close", "look_ahead_guard": "pivots from confirmation",
  },
  sources=[S(8, "B8-R20", "pp.179-212", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("target choice", "B8-R20", "height versus run start")],
  ledger="T165", tier="Tier B", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Text contradictions and tiny bear cells (n = 20).",
  disagreement=None, evidence_quality="weak", evidence_note="Diamond-top target hit 'just over half' (p.197) versus 59-79% (snapshot).", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-36", name="Inverted scallops (ascending-and-inverted, descending-and-inverted)",
  subfamily="reversal-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; quadratic fits; ATR14", "units": "R^2; ratios; bars",
      "rule": "Ascending-and-inverted (bull): start A (PL); a straight rise to B (R^2 of closes >= 0.7; 0.6, 0.7, 0.8); a smooth top (quadratic on highs, curvature < 0, R^2 >= 0.6); end C (PL) with (B - C)/(B - A) in [0.2, 0.8] and C > A; established uptrend. Entry: close > B before any low < A; E = 60. Target B + (B - A). Stop C - b; exit on a close < C; report BTC-beta-adjusted returns. Descending-and-inverted (bear): in a downtrend, start A (PL), smooth top B, sharp fall to end C (PL) with C < A; (B - A) in [0.35, 0.8] x (B - C); bowl width <= 2 x the bars of the fall B -> C. Short on a close < C without first trading above B; E = 60. Target bo - Hgt (gated). Stop B + b; consider covering at A; exit at once on a rise to B.",
      "event_time": "the trigger close", "look_ahead_guard": "fits only on bars up to t; end points not chosen with hindsight",
  },
  sources=[S(8, "B8-R41", "pp.639-653", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8-R43", "pp.670-683", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("straightness R^2", "B8-R41", "{0.6, 0.7, 0.8}")],
  ledger="T165", tier="Tier B (regime-restricted)", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Author's own patterns; hindsight end points in the book.",
  disagreement=None, evidence_quality="weak", evidence_note="No outside test.", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-37", name="Plain scallops (ascending, descending): context only",
  subfamily="reversal-pattern", kind="feature",
  definition={"inputs": "SS-01 pivots", "units": "ratios",
              "rule": "Detectors kept only for the SS-05 series-narrowing feature (ascending: P2 >= 1.05 P1, rounded bowl with quadratic R^2 >= 0.5, width 14-120) and to register the descending bowl low as a later resistance level in SS-09. No trades.",
              "event_time": "confirm of the end pivot", "look_ahead_guard": "as SS-04"},
  sources=[S(8, "B8-R40", "pp.624-638", "KNOWLEDGE ONLY", "weak"), S(8, "B8-R42", "pp.654-669", "KNOWLEDGE ONLY", "weak")],
  arms=[], ledger="TB8-a context", tier="n/a",
  verdict="KNOWLEDGE ONLY", verdict_reason="Poor ranks, author-invented, no outside test: not worth trial budget.",
  disagreement="Judge Lab Tier C, skeptic KNOWLEDGE ONLY; final KNOWLEDGE ONLY (BATCH-8).",
  evidence_quality="weak", evidence_note="Bull-market down breakouts of ascending scallops failed 27%.", comparators=["n/a"], costs_note="n/a")

R(canonical_id="SS-38", name="Horn bottoms and tops (weekly): descriptive only",
  subfamily="reversal-pattern", kind="feature",
  definition={"inputs": "closed weekly bars", "units": "percentiles; percent",
              "rule": "Detector kept for counts: weekly bars w1-w3; both outer spikes at least the 80th percentile of 52-week spike lengths; lows within 1.5%; clear left side; week 4 rises; confirmation = a weekly close beyond the three-week range within 8 weeks. Reopen only if pooled, date-clustered N >= 200.",
              "event_time": "the confirming weekly close", "look_ahead_guard": "closed 1w klines only; wick pivots verified (SS-01)"},
  sources=[S(8, "B8-R30", "pp.438-463", "KNOWLEDGE ONLY", "weak")],
  arms=[], ledger="TB8-a counts", tier="n/a",
  verdict="KNOWLEDGE ONLY", verdict_reason="Its key finding flipped between editions and Binance weekly history (from 2019) cannot reach the gate.",
  disagreement="Judge Lab Tier C, skeptic KNOWLEDGE ONLY; final KNOWLEDGE ONLY.",
  evidence_quality="weak", evidence_note="Author-invented; edition-dependent.", comparators=["n/a"], costs_note="n/a")

R(canonical_id="SS-39", name="Pipe bottoms and tops (weekly twin spikes)",
  subfamily="reversal-pattern", kind="strategy",
  definition={"inputs": "closed weekly bars; weekly ATR", "units": "percentiles; percent",
              "rule": "Weekly bars t, t+1. Bottom: spike depth SD = min(L_{t-1}, L_{t+2}) - max(L_t, L_{t+1}) > 0 and >= the 80th percentile of 52 weeks; overlap >= 0.6; lows within 1.3%; spike-length ratio in [0.5, 2]; C_{t+2} > C_{t+1}; confirmation = weekly close > max(H_t, H_{t+1}) within 6 weeks; invalid on a weekly close < min L x 0.995 first. Target max H + Hgt; stop min L - max(0.5%, 0.5 ATR_w). Top mirrors; avoid when the downtrend is older than about 12 months. Pooled; Stage 2 only if pooled N >= 200.",
              "event_time": "the confirming weekly close", "look_ahead_guard": "wick pivots verified against mark price (SS-01)"},
  sources=[S(8, "B8-R31", "pp.536-562", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("1d and 3d bars", "B8-R31", "counted trials (the book dropped daily pipes after results)")],
  ledger="T165", tier="Tier C", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Few independent weekly samples; Stage 2 needs pooled N >= 200.",
  disagreement=None, evidence_quality="weak", evidence_note="Daily pipes were dropped after results (p.537).", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

# ---------------------------------------------------------------- continuation / bilateral patterns
R(canonical_id="SS-40", name="Triangles (ascending, descending, symmetrical)",
  subfamily="continuation-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 confirmed pivots; SS-04 geometry; SS-03 break; ATR14; regime (SS-05)",
      "units": "slope in ATR per bar; bars; fraction of apex distance",
      "rule": "Upper line through >= 2 distinct confirmed PH, lower line through >= 2 distinct PL; >= 4 alternating touches; white-space test; detection at the confirm time of the 4th pivot. Slopes per bar over ATR, flat if |s| <= 0.02. ASCENDING: flat top, rising lows not from one congestion, width 21-180 bars; exclude one-central-peak shapes (an H&S with a flat neckline) and rounding bottoms with a tangent. DESCENDING mirrors. SYMMETRICAL: s_u < -0.02 and s_l > 0.02, >= 4 reversals, width > 21. Breakout: SS-03 close beyond either line before the apex, both directions logged (the breakout sets the side). Target: start height added to the line (up) or subtracted from bo (down). Stop beyond the last opposite pivot (or back inside by the filter). Priority cells: descending bull-regime up breakout (target pierce + Hgt, stop below the last PL); bear-regime descending short only after a pullback to the base and a renewed close lower, never chasing a breakdown; down breakouts while BTC trends up only with the regime filter. Symmetrical: a weekly-chart conflict = NO_TRADE; Stage 2 only bear-up and busts. The broken line and the apex join SS-09 as levels.",
      "event_time": "the breaking close", "look_ahead_guard": "lines from confirmed pivots only; the time-window arm uses the apex known at detection",
  },
  sources=[S(4, "B4-R19", "pp.130-141, 146-148, 329-331, 512-520", "STRATEGY-LAB CANDIDATE", "weak", "triangle part"),
           S(8, "B8-R33", "pp.711-729", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(8, "B8-R34", "pp.730-747", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(8, "B8-R35", "pp.748-764", "STRATEGY-LAB CANDIDATE", "weak"),
           S(3, "NIS-M04", "pp.260-262", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-P09-76", "pp.69, 711-747, 768, 781", "KNOWLEDGE ONLY", "moderate")],
  arms=[A("Murphy one-sided direction", "B4-R19", "ascending long only, descending short only, symmetrical with the prior trend"),
        A("Murphy break window", "B4-R19", "valid in [base + 0.67W, base + 0.75W] (variant [0.5W, 0.75W]); STALE after 0.75W"),
        A("no window, expire at the apex", "B8-R33 / B8-P09-76", "Bulkowski timing 54-75% of the apex distance"),
        A("Murphy upside volume gate", "B4-R19", "vr >= 1.5"),
        A("Murphy duration", "B4-R19", "20-65 daily bars (shorter goes to flags)"),
        A("Nison descending/ascending", "NIS-M04", "flat edge with >= 3 touches within 0.2 ATRr, >= 2 sloping pivots (k = 3) with regression t-stat < -2; target = widest height"),
        A("half-staff target (symmetrical)", "B8-R35", "variant")],
  ledger="T165", tier="Tier A (ascending, descending) / Tier B (symmetrical)",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="Tier A for ascending and descending by outside evidence; the shape alone does not set the direction, the breakout does.",
  disagreement="Murphy's one-sided direction rules and 0.67-0.75 apex window versus Bulkowski's counts (about 30% of ascending triangles broke down; the best descending cell was the up breakout; breakouts at about 62% and 73% of the apex distance). Resolved: bilateral breakout is primary (BATCH-8 R03), Murphy's rules are counted arms.",
  evidence_quality="moderate", evidence_note="Lo, Mamaysky and Wang 2000: triangles carried some information, no net profit shown.",
  comparators=STD_PATTERN_COMP, costs_note="Standard costs; six types x slopes x windows is a large trial count: pooled first.")

R(canonical_id="SS-41", name="Wedges (rising, falling)",
  subfamily="continuation-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; SS-04 geometry; ATR14", "units": "slope in ATR per bar; bars",
      "rule": "Falling wedge: slope_u < slope_l <= -s_min; >= 5 alternating touches (3 + 2); width 15-120; breakout before the apex; up target = max H in the wedge, down target bo - Hgt; dip arm: a short opened on a close below the lower line exits if price closes back inside within 5 bars. Rising wedge: slope_l > slope_u >= +s_min; >= 5 touches; width 15-90; down target = min L in the wedge, up target bo + Hgt; Stage 2 only bear-down and busts. Wedge flags from SS-14 are logged context.",
      "event_time": "the breaking close", "look_ahead_guard": "lines from confirmed pivots",
  },
  sources=[S(4, "B4-R19", "pp.130-141, 146-148, 329-331, 512-520", "STRATEGY-LAB CANDIDATE", "weak", "wedge part"),
           S(8, "B8-R36", "pp.795-810", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-R37", "pp.811-826", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("Murphy one-sided", "B4-R19", "rising wedge short only, falling wedge long only"), A("dip variant", "B8-R36", "exit if back inside within 5 bars")],
  ledger="T165", tier="Tier B (falling) / Tier C (rising)", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Rare with five touches; worst ranks for rising wedges.",
  disagreement="Murphy one-sided versus Bulkowski bilateral: bilateral primary, Murphy arm (as SS-40).",
  evidence_quality="weak", evidence_note="27% of falling-wedge dips loop back up.", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-42", name="Broadening top and bottom (megaphone)",
  subfamily="continuation-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; SS-04 geometry; ATR14", "units": "bars; price",
      "rule": "At least 2 confirmed PH on a rising line and at least 2 PL on a falling line (need not alternate), every used pivot within the touch band; PH_last > PH_first, PL_last < PL_first; width 15-120 bars. Bottom: short-term trend (N = 20) DOWN at t0. Top: intermediate trend (N = 60) UP at t0, time exit mandatory. Breakout: close > max H (up) or close < min L (down); E = 60. Target max H + Hgt or min L - Hgt (arm: from the most recent PH/PL). Stop below the last PL (long) or above the last PH (short). Five-point reversal (3 PH + 2 PL alternating) is a sub-label; narrowing swings before the breakout relabel it as a possible diamond.",
      "event_time": "the breaking close", "look_ahead_guard": "pivots from confirmation",
  },
  sources=[S(4, "B4-R19", "pp.130-141, 146-148, 329-331, 512-520", "STRATEGY-LAB CANDIDATE", "weak", "broadening-top part"),
           S(8, "B8-R10", "pp.11-27", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-R11", "pp.63-80", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("Murphy bearish broadening top", "B4-R19", "s_u > 0, s_l < 0 with rising vr; short on BREAK_DOWN of the second trough"),
        A("intraformation trade", "B8-R10", "after a line touch enter on a close >= 0.25 Hgt away; exit at the opposite line (lowest priority)"),
        A("target anchor", "B8-R10", "extremes versus most recent minor pivot (book text versus table)"),
        A("width", "B8-R10", "wide versus narrow (text versus Table 1.6)")],
  ledger="T165", tier="Tier C", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="No bearish bias in the data (245 up, 248 down breakouts of broadening tops).",
  disagreement="Murphy reads the broadening top as bearish; Bulkowski's counts show no bias: bilateral primary, Murphy arm.",
  evidence_quality="weak", evidence_note="Lo et al. 2000 tested broadening patterns: some information, no net profit.", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-43", name="Right-angled broadening (ascending, descending)",
  subfamily="continuation-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; ATR14", "units": "bars; price",
      "rule": "Ascending: horizontal base through >= 2 distinct PL (or lows within max(0.5 ATR, 1%)); upper line through >= 2 PH with slope >= +s_min; width 30-180. Down: close < base; up: close > max H; E = 60. Never pre-short the base. Targets T_full (base - Hgt / max H + Hgt) and T_half. Short stop above the nearest PH inside the pattern; long stop below the base. A pullback to the base is a second short only via SS-12. Void if a PL forms below the base before the breakout. Descending: flat top through >= 2 distinct PH; falling lower line through >= 2 PL; width 30-180; up: close > top line; down: close < lower line(t) (arm: < min L); a one-bar push above the top that closes back inside is not a breakout; target +- (top - min L); reward/risk to target >= 2.",
      "event_time": "the breaking close", "look_ahead_guard": "pivots from confirmation",
  },
  sources=[S(8, "B8-R12", "pp.28-44", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8-R13", "pp.45-62", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("down trigger for descending", "B8-R13", "lower line(t) versus min L"), A("regime cells", "B8-R12/R13", "bear-down and bull-up only (ascending); bear cells only (descending)")],
  ledger="T165", tier="Tier C", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Weak ranks; regime-restricted cells.",
  disagreement=None, evidence_quality="weak", evidence_note="Bull-down ascending fails 20%; bull-up descending ranks last.", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-44", name="Broadening wedges (ascending, descending)",
  subfamily="continuation-pattern", kind="strategy",
  definition={
      "inputs": "SS-01 pivots; ATR14", "units": "slope in ATR per bar; bars",
      "rule": "Ascending: both lines rise and widen (slope_u > slope_l >= +s_min); >= 3 touches per line; width 30-150. Down: close < lower line(t); up: close > upper line(t); E = 30; no redrawing after a false break. Down target = min L in the pattern; up target bo + Hgt. Partial-rise short via SS-25. Descending: both lines fall and widen (slope_l < slope_u <= -s_min); >= 2 touches per line; width 25-120; E = 30; up target = max H; down target = nearest confirmed PL support (the measure rule hits only 32-36%); partial-decline long via SS-25; reported DEFINITION_FRAGILE unless stable across the tolerance grid.",
      "event_time": "the breaking close", "look_ahead_guard": "no redraw after a false break",
  },
  sources=[S(8, "B8-R14", "pp.81-97", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8-R15", "pp.98-114", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("partials", "B8-R14/R15", "via SS-25")],
  ledger="T165", tier="Tier C (ascending) / Tier B (descending)", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Definition-fragile across editions; small bear cells.",
  disagreement=None, evidence_quality="weak", evidence_note="Descending broadening wedge statistics reversed between editions (B8P02-22).", comparators=STD_PATTERN_COMP, costs_note="Standard costs.")

R(canonical_id="SS-45", name="Flags and pennants (incl. the impulse-flag arm)",
  subfamily="continuation-pattern", kind="strategy",
  definition={
      "inputs": "pole A -> B from closes; SS-01 pivots with k = 1 inside the flag; SS-03 break; ATR14; vr (volume arm)",
      "units": "ATR; bars; fraction of pole",
      "rule": "Pole: |C_B - C_A| >= m x ATR within <= 10 bars (m 3; 2, 3, 4, 5), mean slope >= 0.4 ATR/bar. Flag: 3-21 bars after B, two parallel lines with >= 2 touches each, sloping against the pole or flat (with-pole arm), retracement <= 50% of the pole (38, 50, 62%), flag height <= 0.5 x pole, flag length <= 3 x pole length. Pennant: 2-21 bars of converging lines (k = 1 pivots or envelope lines), >= 2 touches each. Breakout: SS-03 close beyond the flag line in the pole direction (continuations only; against-pole breaks logged). Target (book): up = flag-end low + (B - A), down = flag-end high - (A - B); pennant = low(C) + (high(B) - low(A)). Stop beyond the flag's far extreme. Time exit 14 bars (7, 14, 21); pennant extra exit: the first bar with a lower close and a lower high while in profit. Gapping plays are attributed first (SS-06).",
      "event_time": "the breaking close", "look_ahead_guard": "flag lines from confirmed k = 1 pivots",
  },
  sources=[S(8, "B8-R27", "pp.335-349", "STRATEGY-LAB CANDIDATE", "moderate"),
           S(8, "B8-R28", "pp.522-535", "STRATEGY-LAB CANDIDATE", "weak"),
           S(4, "B4-R20", "pp.141-145, 514, 517", "STRATEGY-LAB CANDIDATE", "weak"),
           S(3, "NIS-M03", "pp.255-260", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-R50", "pp.893-907", "STRATEGY-LAB CANDIDATE", "weak", "impulse-flag arm"),
           S(8, "B8-P11-04", "pp.878-879, 901", "KNOWLEDGE ONLY", "moderate")],
  arms=[A("Murphy pole and pause", "B4-R20", "net move >= 4 ATR (3-6) in <= 10 bars (5-15), efficiency >= 0.6, mean vr >= 1.5; pause 5-15 bars (5-10 after a down pole), mean vr <= 0.7 x pole, retracement <= 0.5; void after 15 bars without a break"),
        A("Murphy half-mast target", "B4-R20", "breakout + (flag start - original breakout)"),
        A("Murphy mandatory upward volume", "B4-R20", "vr >= 1.3 on the break (arm, not default)"),
        A("Nison pole and congestion", "NIS-M03", "pole >= 3 ATRr in <= 8 bars; congestion 3-15 bars with range <= 0.5 pole"),
        A("Nison conservative target", "NIS-M03", "pole added to the far, less favourable band edge"),
        A("classic target", "NIS-M03", "pole from the breakout edge"),
        A("half-pole and MFE targets", "B8-R27", "variants"),
        A("impulse flag", "B8-R50", "day 0 = an up shock bar (SS-48, m >= 2) or a 1-3 bar move >= 3 ATR; pole starts no later than day +2; pole top H = max H within 10 bars; flag 3-21 bars after H, any shape, flag low Lf > L0; entry close > H (arm: falling flag trendline); target Lf + (H - L0); stop Lf - b trailed; exit if price curls over within 5-7 bars; vetoes: 60-bar DOWN trend into day 0, a confirmed PH within 5% above H, a small range closing back within 2 bars; both yearly-position conditions tested")],
  ledger="T162 variant (B4) and T165 (BATCH-3/8): trials counted in both until merged", tier="Tier A (flags) / Tier B (pennants, impulse flag)",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="Tier A by outside evidence, but mechanically it is momentum plus volatility compression, which Donchian already captures: it must beat T162 with a 20-bar channel and the same stops.",
  disagreement="Murphy's mandatory volume gate becomes an arm (BATCH-8 section 4.7). Pole, pause and target definitions differ across Murphy, Nison and Bulkowski: counted arms. Ledger placement T162 versus T165 (see conflicts).",
  evidence_quality="moderate", evidence_note="Bull-flag templates on the NYSE Composite (Leigh, Paz and Purvis 2002) and flag rules on DJIA intraday data (Cervello-Royo et al. 2015; Arevalo et al. 2017, positive after costs) were positive, each on one index with many configurations; the post-flag leg is usually shorter than the pole.",
  comparators=STD_PATTERN_COMP + ["T162 with a 20-bar channel and identical stops", "for the impulse flag: plain flags without the shock"],
  costs_note="Short holds (14-bar time exit) make costs a larger share of R: report cost share and use the 1h variant only as cost stress.")

R(canonical_id="SS-46", name="High and tight flag (trap-prone)",
  subfamily="continuation-pattern", kind="strategy",
  definition={
      "inputs": "60-bar low L60; consolidation pivots; listing age; 30-day quote volume", "units": "percent RAW/VOL; bars",
      "rule": "(P - L60)/L60 >= 90% RAW within <= 60 bars (90, 100% RAW/VOL); consolidation 3-40 bars with highs <= P and drawdown <= 25% (15, 25, 35%). Breakout: close above the consolidation's upper trendline (if >= 2 PH fit) or above its highest high, whichever is lower (separate trials); entry arm: resting stop. Exit at once on a close below the consolidation low. Target consolidation low + 0.5(P - L60). Trail below each new PL. Filters: no trades in the first 60 days after listing; median 30-day quote volume above the universe's 20th percentile; funding and OI growth logged. 2x slippage stress; crash replay mandatory.",
      "event_time": "the breaking close", "look_ahead_guard": "pole measured from bars before the consolidation",
  },
  sources=[S(8, "B8-R29", "pp.350-361", "STRATEGY-LAB CANDIDATE", "weak"), S(8, "B8P05-017", "pp.350-356", "REJECT", "strong", "statistics rejected as a prior")],
  arms=[A("rise threshold", "B8-R29", "90 versus 100%, RAW/VOL"), A("trigger", "B8-R29", "trendline versus highest high")],
  ledger="T165", tier="Tier B; also a pump-trap flag", verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="A fresh hypothesis only; the book's rank-1 statistics come from a bubble-era, eye-picked sample with a breakout redefinition.",
  disagreement="B8P05-017: judge KNOWLEDGE ONLY, skeptic REJECT (as a prior); final REJECT as a prior, pattern kept in R29.",
  evidence_quality="weak", evidence_note="The pattern almost vanished in the 2000-02 bear market; heavy decay expected on Binance.",
  comparators=STD_PATTERN_COMP + ["liquidity and listing filters on and off"],
  costs_note="2x slippage stress; thin new listings are excluded because their cost is far above 35 bps.")

# ---------------------------------------------------------------- measured moves
R(canonical_id="SS-47", name="Measured move (AB=CD), up and down, with the counter-trend block",
  subfamily="measured-move", kind="strategy",
  definition={
      "inputs": "SS-01 confirmed pivots A, B, C; ATR14; closes for leg straightness",
      "units": "retracement fraction; ATR; R^2 or efficiency",
      "rule": "Up: A (confirmed PL), leg 1 to B (PH), correction to C (PL); the setup exists only from confirm_time(C); retrace r = (B - C)/(B - A). Target D = C + (B - A) (all three books); T_half = C + 0.5(B - A); log arm D = C x (B/A); take profit at D - 0.1 ATR. Stop C - 0.25 ATR (Murphy) / C - b (Bulkowski); cancel on a close below C. Exit on a confirmed double top (SS-27). Stage 1 (all arms): rate at which D is hit before the stop against random targets with the same distance distribution; Stage 2 (entry arms) only if Stage 1 passes. The denominator includes every leg-1-plus-correction setup, whether or not a second leg came. Down mirrors: A = a PH at a 60-bar high with an uptrend into it, not from a flat base; a straight leg down to B; a corrective rally to C < A; skip the third and later legs of a cascade; short on a close below a rising trendline through >= 2 rally PL; stop C + b (b >= 0.5 ATR); a target <= 0 is refused. Counter-trend block: while a leg-1-plus-retrace structure is live, new longs on the symbol are blocked until a close > A, judged as a downward-only filter on other long rules.",
      "event_time": "confirm_time(C) for the setup; the trigger close for entries", "look_ahead_guard": "no completed measured moves in samples; setups counted before the second leg exists",
  },
  sources=[S(4, "B4-R21", "pp.151-153", "STRATEGY-LAB CANDIDATE", "weak"),
           S(3, "NIS-M02", "pp.255-258", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-R46", "pp.510-521", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8-R47", "pp.496-509", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8P06-47", "pp.497, 503-506, 510-517", "REJECT", "strong", "measured-move statistics rejected as priors")],
  arms=[A("Murphy retrace band", "B4-R21", "r in [0.33, 0.50] (search [0.25, 0.62]); entry next open or BREAK_UP of the first minor high after C"),
        A("Bulkowski retrace band", "B8-R46/R47", "r in [0.3, 0.7], reject > 0.8 (down: >= 0.85), r <= 0.15 = false start; correction duration <= 1.5 x leg 1; entry on a close above a falling trendline through >= 2 correction PH, or a close > B after a choppy correction"),
        A("Bulkowski leg straightness", "B8-R46", "R^2 of closes >= 0.7 or efficiency >= 0.4"),
        A("Nison leg and trigger", "NIS-M02", "leg A -> B >= 4 ATRr within <= 15 bars with ER >= 0.6; retrace 30-70% to a confirmed pivot C (k = 3); armed by a confirmed bullish reversal at C or a close above B"),
        A("target full / half / log / MFE", "all", "counted"),
        A("counter-trend block", "B8-R47", "downward-only filter on other long rules")],
  ledger="T165 (target module first, then Tier B entries)", tier="Tier B (B8) / Tier 3 (B4) / Tier C (NIS)",
  verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="Tested with no prior: the book identified measured moves after both legs existed, so its 83-99.6% half-leg hit rates are near true by definition.",
  disagreement="B8-R46/R47: judge took the book's half-leg target as a prior, skeptic none; final none. Murphy and Nison test it only as target placement, Bulkowski as an entry: staged (Stage 1 target test, then Stage 2 entries).",
  evidence_quality="weak", evidence_note="No systematic support; one chart each in Murphy and Nison.",
  comparators=["random targets with the same distance distribution (Stage 1)"] + STD_PATTERN_COMP,
  costs_note="Point and log targets are two trials; take-profit in front of grid levels (SS-10).")

# ---------------------------------------------------------------- event proxies
R(canonical_id="SS-48", name="Shock-bar breakout proxy (event-pattern stand-in)",
  subfamily="event-proxy", kind="strategy",
  definition={
      "inputs": "bar ranges; 365-bar absolute returns; 60-bar trend", "units": "multiples of mean range; percentile; bars",
      "rule": "Shock bar S at t: range_t >= m x mean(range[t-30..t-1]) (m 2; 1, 1.5, 2, 3); optional |C_t/C_{t-1} - 1| >= the 95th percentile of the symbol's 365-bar absolute returns. Breakout: the first close > H_S or < L_S within 21 bars, else expire. Target H_S + (H_S - L_S) or the mirror; stop the opposite side of S + b; time exit 14. Veto longs in a 60-bar DOWN trend and shorts in an UP trend. Fade arms (separate trials): inverted-J (after an up-shock breakout, a peak 21-48 bars later, then a close below the rising trendline through post-breakout PL: short); upgrade-style fade (after an up-shock breakout, short on the first close below the prior bar's low after a confirmed PH within 21 bars; mirror for down shocks). The downward-only risk window after shock bars is T008.",
      "event_time": "the breaking close", "look_ahead_guard": "percentiles from past windows only",
  },
  sources=[S(8, "B8-R49", "pp.855-964, 969", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("m", "B8-R49", "{1, 1.5, 2, 3}"), A("inverted-J fade", "B8-R49", "book n = 20"), A("upgrade-style fade", "B8-R49", "separate trial")],
  ledger="T165; risk window T008 (ALREADY PLANNED)", tier="Tier C", verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="No crypto event analogue; the risk-window part is already planned (T008, T053, T007) and not counted as a rule.",
  disagreement="Judge put the shock flag into the T008 study; skeptic split the risk window off as ALREADY PLANNED; final: trades LAB, risk window ALREADY PLANNED.",
  evidence_quality="weak", evidence_note="Event days in the book fail far more than good chart patterns (B8-P11-75).",
  comparators=["random shock bars", "matched random entries", "T162"], costs_note="Shock bars carry wide spreads: stressed slippage.")

R(canonical_id="SS-49", name="Dead-cat bounce: cooling-off filter, post-bounce short, bounce long",
  subfamily="event-proxy", kind="strategy",
  definition={
      "inputs": "symbol and BTC returns over <= 8 bars; beta; confirmed pivots", "units": "percent RAW / sigma VOL; bars",
      "rule": "Idiosyncratic crash: the symbol's drop from C_{t0-1} to the lowest low within <= 8 bars, net of beta x BTC's move, >= 15% RAW or >= 4 x sig x sqrt(n) VOL, at least half on day t0. Event low EL; bounce high BH = a confirmed PH 5-25 bars later. (a) Cooling-off: no bullish SS entry on that symbol for D bars (30, 90, 180), judged as a downward-only filter that must not lower the filtered rules' expectancy. (b) Holder exit: first close below a rising line through the bounce PL. (c) Post-bounce short: after BH is confirmed, short on the first close below the bounce trendline; target EL; stop BH + b; skip if (entry - EL) < 2 x round-trip cost + 1 ATR; exit on a close above the pre-event close. (d) Bounce long: limit buy at L_{t0}; stop fill - 1 ATR (mandatory); exit per (b) or at 21 bars; single entry, no adds (T056 limits). Crash days are clustered by date (2021-05-19, 2025-10-10). Market-wide cascades are excluded from (a).",
      "event_time": "BH confirmation / trigger close", "look_ahead_guard": "beta from past windows",
  },
  sources=[S(8, "B8-R51", "pp.827-843", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("cooling-off length", "B8-R51", "{30, 90, 180}"), A("post-bounce short", "B8-R51", "trades"), A("bounce long", "B8-R51", "trades, T056 limits")],
  ledger="T165; crash-bounce limits from T056/T079", tier="Tier B (filter) / Tier C (trades)", verdict="STRATEGY-LAB CANDIDATE",
  verdict_reason="The book's crashes were company-specific; many crypto crashes are market-wide cascades that recovered (2020-03-12), so a blanket ban would block those recoveries.",
  disagreement="Skeptic's restriction (idiosyncratic shocks only) adopted.",
  evidence_quality="weak", evidence_note="US single-stock events; no crypto test.", comparators=["matched random entries", "unfiltered parent rules (for the filter)"],
  costs_note="Explicit floor: skip the short if entry - EL < 2 x cost_rt + 1 ATR.")

R(canonical_id="SS-50", name="Large one-day jump: profile replication and a day-2 take-profit exit",
  subfamily="event-proxy", kind="exit-module",
  definition={
      "inputs": "UTC daily (and 4h) closes", "units": "percent RAW/VOL",
      "rule": "Event: a day-1 close-to-close jump J >= J_min, J_min in {5, 10, 15, 20}%, RAW and VOL. Stage 1: mean and median H, L, C profiles relative to day 0 for days 1-20 with dispersion; the share making a higher high on days 2, 3 and 20. Exit trial for existing longs (all SS and T162 longs): a limit at H_1 on day 2; if day 2 makes a lower high and closes below C_1, sell at that close; compared with the existing trailing exit. Buy-back variants are low priority. No fade short.",
      "event_time": "day-2 close", "look_ahead_guard": "profiles are descriptive; the exit uses only day-2 data at its close",
  },
  sources=[S(8, "B8-R52", "pp.844-854", "STRATEGY-LAB CANDIDATE", "moderate")],
  arms=[A("J_min", "B8-R52", "{5, 10, 15, 20}% RAW and VOL")],
  ledger="T165 exit trial", tier="Tier B", verdict="STRATEGY-LAB CANDIDATE", verdict_reason="Replicate the profiles first; 5% jumps are routine in crypto.",
  disagreement=None, evidence_quality="moderate", evidence_note="Real counts in the book, but US stocks and perfect-trade measurement.",
  comparators=["the existing trailing exit on identical entries"], costs_note="Exit trial; the limit fills only on trade-through.")

# ---------------------------------------------------------------- others
R(canonical_id="SS-51", name="Gaps and islands on 24/7 perpetuals",
  subfamily="event-proxy", kind="rejected-claim",
  definition={"inputs": "consecutive closed klines", "units": "price",
              "rule": "gap_up_t = L_t > H_{t-1}; gap_down_t = H_t < L_{t-1}. On 24/7 perpetual klines O_t is about C_{t-1}, so a true gap needs an outage, maintenance, a roll or a zero-trade bar: it is a DATA EVENT (NO_TRADE and resync, M55) that invalidates every pattern window containing it. Gaps are counted in data-quality reports only. Island, long-island and breakout-gap statistics are not ported; every 'with or without breakout gap' split is dropped. A displacement-bar analogue (range >= 2 ATR, body >= 0.7 range) belongs to the BATCH-3 window-proxy ledger (proposed T164) with no prior. TradFi perpetuals with session breaks: INSUFFICIENT DATA; breakaway or island rules could be promoted there only with >= 30 real events per timeframe.",
              "event_time": "n/a", "look_ahead_guard": "the island 'breakout price' in the book uses next-day prices"},
  sources=[S(8, "B8-R48", "pp.362-373, 464-495, 983, 987", "REJECT", "strong"), S(4, "B4-R16", "pp.94-97, 402, 512, 515, 519", "KNOWLEDGE ONLY", "moderate")],
  arms=[], ledger="none (M55 data alarm)", tier="n/a",
  verdict="REJECT",
  verdict_reason="Not portable to continuous perpetual klines; a kline gap is a data fault.",
  disagreement="B4-R16 KNOWLEDGE ONLY (with a promotion path at >= 30 real events) versus B8-R48 REJECT: resolved as REJECT on USD-M and COIN-M perpetuals; the promotion path survives only for TradFi perpetuals, which are INSUFFICIENT DATA today.",
  evidence_quality="strong", evidence_note="Structural: 24/7 trading leaves no session gaps.", comparators=["n/a"], costs_note="n/a")

R(canonical_id="SS-52", name="Session pivot-point timing (Murphy intraday)",
  subfamily="primitive", kind="rejected-claim",
  definition={"inputs": "previous session H, L, C and today's open", "units": "price",
              "rule": "Not built. Murphy times entries inside a trading day with the previous day's high, low and close and today's open, adding stop orders at fixed checkpoints and requiring the close above both the prior close and the open. It presumes a session with a real close. Revisit only after a year of TradFi-perpetual history.",
              "event_time": "n/a", "look_ahead_guard": "n/a"},
  sources=[S(4, "B4-R44", "pp.407-408", "KNOWLEDGE ONLY", "weak")],
  arms=[], ledger="none", tier="n/a",
  verdict="KNOWLEDGE ONLY", verdict_reason="No meaning on 24/7 crypto; untested even in its original market.",
  disagreement=None, evidence_quality="weak", evidence_note="No test.", comparators=["n/a"], costs_note="n/a")

R(canonical_id="SS-53", name="Breakout entry timing: next open, resting stop-entry, tranches",
  subfamily="breakout", kind="execution-module",
  definition={
      "inputs": "a validated breakout rule at level L; SS-03 filters; 1m path data; depth for slippage", "units": "fractions of size; ATR; bars",
      "rule": "(i) NEXT_OPEN after the breaking close (primary). (ii) ENTRY_STOP: a resting stop-entry at the boundary once the pattern is valid (re-placed each bar for sloped lines), filled at the worse of trigger and next price with depth slippage (T018), path order from 1m data, cancelled on invalidation; live path = the Phase 10-11 level-cross trigger with a price-capped IOC (T012) or algoOrder. (iii) TRANCHES: A = 0.25 of size inside the pattern near the breakout side once compression shows (falling volume slope, BW <= q20), invalid at the far side; B = 0.5 on BREAK_UP(L) with the SS-03 filters; C = 0.25 as a limit at L + 0.1 ATR on a retest within 10 bars, then cancelled. Total risk of filled tranches stays within the per-trade cap. Report fill rate, expectancy and missed-move cost per tranche against all-in at B.",
      "event_time": "per mode", "look_ahead_guard": "a resting fill is never kept or discarded using a later close; intrabar order only from 1m data",
  },
  sources=[S(4, "B4-R43", "pp.17, 113-114, 400-401", "STRATEGY-LAB CANDIDATE", "weak"),
           S(8, "B8P04-086", "pp.253, 269, 300, 329", "STRATEGY-LAB CANDIDATE", "weak")],
  arms=[A("next open", "B8-R03", "primary"), A("resting stop-entry", "B8-R03 / B8P04-086 / B4-R02 INTRABAR / BUC-01", "worse-of fill"),
        A("tranche A anticipation", "B4-R43", "0.25 inside the pattern on compression"), A("tranche B break", "B4-R43", "0.5 on the break"), A("tranche C retest", "B4-R43", "0.25 limit on retest")],
  ledger="each consumer's ledger", tier="Tier 3",
  verdict="STRATEGY-LAB CANDIDATE", verdict_reason="No evidence; by Murphy's own reasoning the anticipation tranche has the worst odds.",
  disagreement="Tranche A enters before any completion level breaks, which M2-55 (no trigger on a potential pattern), B8P04-017 and W7P2-05 forbid for plans: unresolved (see conflicts).",
  evidence_quality="weak", evidence_note="Untested.", comparators=["all-in at the breakout (tranche B alone)", "next-open entry"],
  costs_note="Stop-entries pay taker fees plus depth slippage; limits fill only when price trades through by one tick.")

R(canonical_id="SS-54", name="Volume-profile, VWAP and Market Profile levels (T083 level sources)",
  subfamily="level", kind="feature",
  definition={
      "inputs": "closed 1m klines (exact profiles later from aggTrade, D19 extension); ATR(14) of the trading timeframe; 30m bars for Market Profile rows; taker-buy volume; tradingSchedule for TradFi perpetuals",
      "units": "price bins of 0.05 ATR (search 0.02-0.2, tickSize floor); ATR distances; percent of volume",
      "rule": "Profile: each closed 1m bar's volume is spread evenly over [L, H] into bins of 0.05 ATR; VPOC = the busiest bin; value area = the smallest contiguous set of bins holding 70% of volume (a convention). Types: session (UTC day for crypto perpetuals, the underlying session for TradFi perpetuals; Murphy's 13:30 UTC anchor as a declared variant), range (from a structure's anchor bar to t) and composite (N sessions); a naked VPOC is a prior session's VPOC that no later bar's [L, H] has touched. VWAP = sum(typical price x V)/sum(V), reset at the session start, Monday 00:00 UTC and the 1st of the month 00:00 UTC. Market Profile (Murphy): rows at max(tick, 0.1 ATR of 30m bars); POC; value area grown outward by the larger adjacent row pair to 70%; initial balance = first two 30m periods; day types labelled only after the session (NORMAL <= 1.15 IB; NORMAL VARIATION <= 2 IB one-sided; TREND > 2 IB one-sided with the close in the outer 10%; NEUTRAL both sides); single prints (>= 2 rows); value-area migration; initiating versus responsive taker volume; the TPO-imbalance rule is excluded. Features: signed distance from the close to each level in ATR; touched-and-rejected flag (the bar's extreme within 0.1 ATR of a level and a close back on the near side). Every level enters SS-09 as a typed source; past traded volume is not current resting liquidity; levels are never assumed to attract price.",
      "event_time": "a session profile exists from the session close; range and composite profiles from bars up to t", "look_ahead_guard": "built from bars up to t only; day types labelled after the session ends",
  },
  sources=[S(7, "WYK-F08", "pp.171-173, 225-226, 232-238", "ALREADY PLANNED", "weak"),
           S(4, "B4-R49", "pp.411, 475-491", "ALREADY PLANNED", "weak")],
  arms=[A("bin size", "WYK-F08", "0.02-0.2 ATR"), A("session anchor", "B4-R49", "UTC day versus 13:30 UTC"),
        A("composite balance then POC retest and VA break", "B4-R49", "a Lab idea"), A("VPOC/VWAP confluence filter", "WYK-F08", "separate trial inside the Wyckoff break-test entry")],
  ledger="T083 (ALREADY PLANNED TRIAGE id); MI-F02 approximation from klines", tier="Phase 10 feature; Phase 15 revisit test",
  verdict="ALREADY PLANNED",
  verdict_reason="TRIAGE T083 already makes volume-profile memory a Phase 10 feature and a Phase 15 rule; both batches keep that, with the 'magnet' claims distrusted.",
  disagreement="WYK-F08: judge ALREADY PLANNED, skeptic STRATEGY-LAB; final ALREADY PLANNED (changing it would break TRIAGE consistency); the confluence filter stays a separate trial.",
  evidence_quality="weak", evidence_note="Practitioner Market Profile; academic support UNVERIFIED; the UTC-day session is arbitrary on a 24/7 market.",
  comparators=["revisit rates of naked VPOCs and VWAPs against random levels at the same distance and volatility"],
  costs_note="Features only.")

# ---------------------------------------------------------------- moved to other families
moved = [
    # batch 1
    {"id": "ratia-06", "batch": 1, "to_family": "candles-indicators-quant", "reason": "SMA crossover (invalid stale test); MA family", "link": "comparator for SS-17"},
    {"id": "CHAN2E-15", "batch": 1, "to_family": "validation-method", "reason": "regime-conditional parameter selection; Tier 3 only after a T162 variant passes", "link": "conditional arm of SS-17"},
    # batch 2
    {"id": "VSA-G01", "batch": 2, "to_family": "vsa-volume", "reason": "EMA trend grade for VSA trades", "link": "SS-02 swing label is its robustness variant"},
    {"id": "VSA-L01", "batch": 2, "to_family": "vsa-volume", "reason": "volume classes (break/hold/absorb) at levels and trend lines", "link": "uses SS-09/SS-13 levels; must beat SS-12 price-only twin"},
    {"id": "VSA-L02", "batch": 2, "to_family": "vsa-volume", "reason": "trigger numbers (UHV bar levels) and the counter-trend gate", "link": "round-number part merged into SS-10; trigger numbers are an SS-09 source type"},
    {"id": "VSA-Z01", "batch": 2, "to_family": "vsa-volume", "reason": "accumulation/distribution zones and phase label", "link": "saucer/mushroom shapes relate to SS-34"},
    {"id": "VSA-S06", "batch": 2, "to_family": "vsa-volume", "reason": "high-volume test and W bottom", "link": "must beat SS-27 price-only double bottom"},
    {"id": "VSA-S10", "batch": 2, "to_family": "vsa-volume", "reason": "Manby higher low after a shakeout", "link": "related to SS-26 1-2-3"},
    {"id": "VSA-W02", "batch": 2, "to_family": "vsa-volume", "reason": "hidden up-thrust and second lower high", "link": "related to SS-26"},
    {"id": "VSA-W08", "batch": 2, "to_family": "vsa-volume", "reason": "Gotcha breakdown bar", "link": "must beat SS-17 T162 breakdowns with identical stops"},
    {"id": "VSA-T01", "batch": 2, "to_family": "vsa-volume", "reason": "multi-step VSA templates", "link": "none"},
    {"id": "VSA-M01", "batch": 2, "to_family": "vsa-volume", "reason": "event-time and arm-then-enter rule for VSA events", "link": "consistent with SS-03 event time and SS-53 stop-entry arm"},
    # batch 3
    {"id": "NIS-C01", "batch": 3, "to_family": "candles-indicators-quant", "reason": "trend/extension/range context gate for candle patterns", "link": "same principle as SS-04 prior-trend precondition and SS-05"},
    {"id": "NIS-C07", "batch": 3, "to_family": "candles-indicators-quant", "reason": "entry veto for candle plans", "link": "reused as an arm of SS-07"},
    {"id": "NIS-F01", "batch": 3, "to_family": "candles-indicators-quant", "reason": "shadow clusters (candle feature)", "link": "tips deposited into SS-09 as a level source"},
    {"id": "NIS-F02", "batch": 3, "to_family": "candles-indicators-quant", "reason": "rally-exhaustion and first-break flags", "link": "related to SS-02 trend_alert"},
    {"id": "NIS-D08", "batch": 3, "to_family": "candles-indicators-quant", "reason": "tweezers (equal highs/lows booster)", "link": "equal-high clusters feed SS-11"},
    {"id": "NIS-T09", "batch": 3, "to_family": "candles-indicators-quant", "reason": "tower top/bottom (candle shape)", "link": "none"},
    {"id": "NIS-T10", "batch": 3, "to_family": "candles-indicators-quant", "reason": "dumpling/frypan window substitute (REJECT)", "link": "gapless rounding forms are SS-34"},
    {"id": "NIS-T11", "batch": 3, "to_family": "candles-indicators-quant", "reason": "rising/falling three methods", "link": "candle analogue of SS-45 flags"},
    {"id": "NIS-T12", "batch": 3, "to_family": "candles-indicators-quant", "reason": "gapping plays = compress_exp / trend_cont parameterisation (ALREADY PLANNED)", "link": "attribution order kept in SS-06"},
    {"id": "NIS-W01", "batch": 3, "to_family": "candles-indicators-quant", "reason": "literal windows", "link": "SS-51 gaps"},
    {"id": "NIS-W02", "batch": 3, "to_family": "candles-indicators-quant", "reason": "impulse-zone window proxies (proposed T164 ledger)", "link": "SS-51 points displacement-bar ideas there"},
    {"id": "NIS-NA01", "batch": 3, "to_family": "candles-indicators-quant", "reason": "count-only registry of gap patterns", "link": "SS-51"},
    {"id": "NIS-X06", "batch": 3, "to_family": "candles-indicators-quant", "reason": "candles at moving averages", "link": "none"},
    {"id": "NIS-X11", "batch": 3, "to_family": "candles-indicators-quant", "reason": "lower-timeframe confirmation", "link": "SS-05 higher-timeframe flag"},
    # batch 4
    {"id": "B4-R03", "batch": 4, "to_family": "vsa-volume", "reason": "relative volume, taker share, leg volume (T058/T068)", "link": "breakout volume gate is an SS-03 arm"},
    {"id": "B4-R15", "batch": 4, "to_family": "candles-indicators-quant", "reason": "reversal, outside and climax bars (Nison/VSA module)", "link": "none"},
    {"id": "B4-R25", "batch": 4, "to_family": "derivatives-oi", "reason": "OI built up during a consolidation grades the breakout", "link": "consumes SS-23/SS-40/SS-45 patterns; downward-only size use"},
    {"id": "B4-R28", "batch": 4, "to_family": "candles-indicators-quant", "reason": "moving-average crossover baseline family", "link": "comparator in SS-17, SS-26, SS-27, SS-29"},
    {"id": "B4-R30", "batch": 4, "to_family": "candles-indicators-quant", "reason": "Bollinger squeeze and STARC parts (T110)", "link": "Keltner breakout arm kept in SS-17"},
    {"id": "B4-R32", "batch": 4, "to_family": "candles-indicators-quant", "reason": "time-series momentum (TB4-b)", "link": "comparator (b) for every SS strategy"},
    {"id": "B4-R42", "batch": 4, "to_family": "risk-execution", "reason": "money management in the Risk Engine", "link": "SS-07 structural stops and adds-to-winners limits"},
    {"id": "B4P5-48", "batch": 4, "to_family": "candles-indicators-quant", "reason": "deterministic trend state vetoes counter-trend plans", "link": "uses SS-02 or the EMA trend state"},
    {"id": "M6-74", "batch": 4, "to_family": "risk-execution", "reason": "no single-order stop-and-reverse", "link": "applied in SS-07, SS-17, SS-18, SS-19"},
    {"id": "MUR1-20", "batch": 4, "to_family": "candles-indicators-quant", "reason": "trend evidence should cite TSMOM literature, not charts", "link": "none"},
    {"id": "M7-32", "batch": 4, "to_family": "validation-method", "reason": "book formula corrections", "link": "Fibonacci ratio corrections relevant to SS-15/SS-16"},
    # batch 5
    {"id": "W5-R01", "batch": 5, "to_family": "wyckoff-structure", "reason": "spring entry (TW5-a)", "link": "uses SS-22 range; SS-11 trap flags; the follow twin is W5-R12"},
    {"id": "W5-R02", "batch": 5, "to_family": "wyckoff-structure", "reason": "upthrust entry", "link": "uses SS-22; extra baseline = buy the close above Rz (SS-23 logic)"},
    {"id": "W5-R03", "batch": 5, "to_family": "wyckoff-structure", "reason": "secondary test entry", "link": "none"},
    {"id": "W5-R04", "batch": 5, "to_family": "wyckoff-structure", "reason": "breakout test with low-volume narrowing pullback (TW5-c)", "link": "must beat SS-12 price-only retest and SS-17 T162"},
    {"id": "W5-R05", "batch": 5, "to_family": "wyckoff-structure", "reason": "shortening of the thrust (wave comparison)", "link": "computed on SS-01 swings; WYK-F01's SOT flag uses the same pushes"},
    {"id": "W5-R07", "batch": 5, "to_family": "wyckoff-structure", "reason": "change of behaviour (wave volume record)", "link": "SS-01 anchors"},
    {"id": "W5-R12", "batch": 5, "to_family": "wyckoff-structure", "reason": "failed springs / hugging the low / plain breakdown follow-twin", "link": "the plain variant is a range breakdown like SS-23"},
    {"id": "W5-R14", "batch": 5, "to_family": "candles-indicators-quant", "reason": "NR4/NR7/inside-bar compression (compress_exp / T110 ledger)", "link": "none"},
    {"id": "W5P1-32", "batch": 5, "to_family": "candles-indicators-quant", "reason": "apex shows balance, not direction (compression)", "link": "SS-40 apex as a level"},
    {"id": "W5P1-36", "batch": 5, "to_family": "candles-indicators-quant", "reason": "SLB apex long anecdote (compression)", "link": "none"},
    {"id": "W5P2-106", "batch": 5, "to_family": "risk-execution", "reason": "stops behind the invalidating structure (ALREADY PLANNED)", "link": "SS-07"},
    # batch 6
    {"id": "W6-S19", "batch": 6, "to_family": "vsa-volume", "reason": "volume at a trend line: punch-through, approach-and-fail, role reversal", "link": "runs only after SS-14 channels pass their placebo; must beat SS-12"},
    {"id": "W6-X01", "batch": 6, "to_family": "risk-execution", "reason": "stops under the last reaction low, clear of round-number clusters", "link": "SS-10 grid offset"},
    {"id": "W6-X02", "batch": 6, "to_family": "risk-execution", "reason": "entries at pre-set levels, no chasing, time stops", "link": "SS-53"},
    # batch 7
    {"id": "WYK-F05", "batch": 7, "to_family": "wyckoff-structure", "reason": "reversal of movement (significant-bar anchor)", "link": "must beat SS-01 zigzag confirmation lead"},
    {"id": "WYK-F08", "batch": 7, "to_family": "vsa-volume", "reason": "volume profile and VWAP levels (T083, ALREADY PLANNED)", "link": "SS-09 level source"},
    {"id": "WYK-S01", "batch": 7, "to_family": "wyckoff-structure", "reason": "event-anchored Wyckoff range, Creek and ICE", "link": "its Donchian fallback box is an SS-22 arm"},
    {"id": "WYK-S10", "batch": 7, "to_family": "wyckoff-structure", "reason": "SOS/JAC breakout acceptance", "link": "acceptance window is an SS-03 arm; baseline = T162 with the identical acceptance rule"},
    {"id": "WYK-S11", "batch": 7, "to_family": "wyckoff-structure", "reason": "BUEC/LPS confirmation event", "link": "must beat SS-12"},
    {"id": "WYK-E04", "batch": 7, "to_family": "wyckoff-structure", "reason": "Entry 4, the break test", "link": "mandatory baseline 'Donchian breakout then first pullback' (SS-17/SS-12)"},
    {"id": "WYK-E06", "batch": 7, "to_family": "wyckoff-structure", "reason": "Phase B edge fade (off by default)", "link": "SS-24 range-edge fade"},
    {"id": "WYK-X02", "batch": 7, "to_family": "wyckoff-structure", "reason": "Wyckoff exit set", "link": "SS-07 template"},
    {"id": "WYK-X04", "batch": 7, "to_family": "wyckoff-structure", "reason": "cause and effect study", "link": "SS-20 count target"},
    {"id": "WYK-S08", "batch": 7, "to_family": "wyckoff-structure", "reason": "spring/UTAD candidate", "link": "SS-11, SS-22"},
    # batch 8
    {"id": "B8-R53", "batch": 8, "to_family": "candles-indicators-quant", "reason": "bar reversals from the pattern index (MI-F15)", "link": "none"},
    {"id": "B8P02-37", "batch": 8, "to_family": "risk-execution", "reason": "lock the holding horizon at entry (ADOPT)", "link": "SS-07 time exits only tighten"},
    {"id": "B8-P01-012", "batch": 8, "to_family": "risk-execution", "reason": "adding to a falling position (REJECT, M26 negative test)", "link": "SS-07 forbidden list"},
    {"id": "B8-P01-023", "batch": 8, "to_family": "risk-execution", "reason": "doubling before confirmation (REJECT)", "link": "SS-07 forbidden list"},
    {"id": "B8-P07-037", "batch": 8, "to_family": "risk-execution", "reason": "doubling at a retest of the low (REJECT)", "link": "SS-07 forbidden list"},
    {"id": "B8-P07-108", "batch": 8, "to_family": "risk-execution", "reason": "large give-backs after a move (ALREADY PLANNED)", "link": "SS-07 trailing"},
    {"id": "B8-P07-107", "batch": 8, "to_family": "risk-execution", "reason": "do not hope after a failed breakout (ALREADY PLANNED)", "link": "SS-03 FAILED_BREAK exit"},
    {"id": "B8-P11-41", "batch": 8, "to_family": "risk-execution", "reason": "pre-committed target orders (ALREADY PLANNED)", "link": "SS-07"},
    {"id": "B8-P11-59", "batch": 8, "to_family": "risk-execution", "reason": "boredom and counter-trend shorts (ALREADY PLANNED)", "link": "none"},
    {"id": "B8-P01-008", "batch": 8, "to_family": "risk-execution", "reason": "paper first, stops always (ALREADY PLANNED)", "link": "none"},
    {"id": "B8P10-64", "batch": 8, "to_family": "risk-execution", "reason": "no hold across a scheduled event (T008, ALREADY PLANNED)", "link": "SS-48 risk window"},
    {"id": "B8-P11-64", "batch": 8, "to_family": "events-regime", "reason": "analyst rating changes arrive late (no crypto analogue)", "link": "none"},
]

conflicts = [
    {"id": "C1", "status": "UNRESOLVED", "topic": "Ledger numbering",
     "detail": "T163 is claimed twice (BATCH-3 candle family, BATCH-7 Wyckoff) and T164 twice (BATCH-2 VSA, BATCH-3 window-proxy zones). This family's chart-pattern ledger is BATCH-3's provisional T165 = BATCH-4 TB4-a = BATCH-8 TB8-b, plus the TB8-a detector-library placeholder. If BATCH-3's T163-T165 are renumbered, T165 moves with them. Only the integrator can assign numbers; TRIAGE.md was not edited.",
     "affects": ["SS-09..SS-53 ledger names"]},
    {"id": "C2", "status": "UNRESOLVED", "topic": "One ledger for consolidation breakouts",
     "detail": "BATCH-4 puts the rectangle breakout (B4-R18), flags (B4-R20), P&F (B4-R38), Zweig (B4-R50), Keltner (B4-R30) and the R06 overlay in the T162 ledger; BATCH-3 and BATCH-8 put rectangles, flags and measured targets in T165 with a paired T162 test. Deflated Sharpe and PBO need one ledger per family. Interim rule here: count these trials in both ledgers (conservative) until the integrator merges or splits them.",
     "affects": ["SS-17", "SS-18", "SS-19", "SS-21", "SS-23", "SS-45"]},
    {"id": "C3", "status": "UNRESOLVED", "topic": "Entries before a completion level breaks",
     "detail": "M2-55 (ADOPT: no plan may fire on a forming pattern; the trigger must reference the completion level), B8P04-017 (ADOPT: never enter a double before confirmation) and W7P2-05 (confirmation before breakout entries) conflict with B4-R43 tranche A (0.25 size inside the pattern on compression alone), B4-R17 V3 (0.33-size probe before the neckline break) and the early-entry arms of B8-R09, B8-R21, B8-R25 and B8-R39. Proposed: early arms with their own code-defined trigger (a tight-line break, a partial-decline turn) are allowed as pre-registered Lab arms (B8-R57 rule 4) and count as their own completion level; tranche A has no level trigger and should be dropped or kept as a counterfactual-only Lab measurement. Needs a decision before the plan validator is written.",
     "affects": ["SS-53", "SS-29", "SS-25", "SS-27", "SS-34", "SS-03"]},
    {"id": "C4", "status": "UNRESOLVED (naming)", "topic": "Which trend definition",
     "detail": "BATCH-2 (VSA-G01) and BATCH-6 (judge correction 4, W6-F04) keep one EMA-based trend definition and treat the swing definition as a counted variant ('never a second trend_state'); BATCH-4 (B4-R05) and BATCH-7 (WYK-F01) adopt a swing-structure trend label. Proposed: publish the swing label as a separate MI TfState field (structure_state), never a second trend_state; which one gates trades is decided by the T016 / VSA-G01 ablations. The field name and owner need the integrator.",
     "affects": ["SS-02", "SS-21"]},
    {"id": "C5", "status": "UNRESOLVED (owned elsewhere)", "topic": "TSMOM comparator specification",
     "detail": "B8-R00 uses the sign of the 20- and 60-bar return, B4-R00 sign(r_28d), B4-R32 a volatility-scaled ensemble over 14/28/56/112 daily bars. Every SS strategy must beat 'the' TSMOM comparator, so it needs one primary spec. Proposed: B4-R32 core primary, the others counted arms; the trend-momentum consolidator owns the decision.",
     "affects": ["all SS strategies"]},
    {"id": "C6", "status": "RESOLVED", "topic": "Pivot engine default mode and confirmation price",
     "detail": "ATR zigzag on the bar extreme (B4-R01, WYK-F01) versus fractal k=3 with a close-confirmed zigzag (B8-R01) versus closes-only waves with a cost floor (W5-P01). Each consumer pre-registers its mode; PIVOT_FRAGILE flags sign flips; B8's t_conf <= t-1 is a stricter arm.", "affects": ["SS-01"]},
    {"id": "C7", "status": "RESOLVED", "topic": "Level memory exposure to the brains",
     "detail": "NIS-C08 publishes CONV/CS (ADOPT) while W5-R17, W6-F07 and WYK-F07 require a placebo test first. Compute and log in shadow; publish after the reaction-rate test.", "affects": ["SS-09"]},
    {"id": "C8", "status": "RESOLVED", "topic": "P&F count targets",
     "detail": "W5-R20 KNOWLEDGE ONLY versus VSA-X03 and WYK-X03 STRATEGY-LAB: LAB at lowest priority with W5's restriction (no RR, sizing, target or exit use before the study passes).", "affects": ["SS-20"]},
    {"id": "C9", "status": "RESOLVED", "topic": "Murphy direction rules, windows and volume gates versus Bulkowski counts",
     "detail": "Murphy: ascending triangles long only, descending short only, broadening top bearish, break in 0.67-0.75 of the apex distance, volume gates mandatory at inverse H&S and flags, double tops 1.5% and >= 20 daily bars. Bulkowski: about 30% of ascending triangles broke down, the descending triangle's best cell was the up breakout, broadening tops split 245/248, breakouts at 54-75% of the apex distance, light volume often as good, tolerances 0-6% and 10-120 bars. Bilateral, no-gate definitions are primary; Murphy's rules are counted arms.", "affects": ["SS-27", "SS-29", "SS-40", "SS-41", "SS-42", "SS-45"]},
    {"id": "C10", "status": "RESOLVED", "topic": "Gaps and islands",
     "detail": "B4-R16 KNOWLEDGE ONLY (promotion at >= 30 real events) versus B8-R48 REJECT: REJECT on perpetuals; the promotion path survives only for TradFi perpetuals (INSUFFICIENT DATA today).", "affects": ["SS-51"]},
    {"id": "C11", "status": "RESOLVED", "topic": "ALREADY PLANNED versus new for breakouts, retests and Donchian",
     "detail": "NIS-C05/NIS-X03/W5P1-14 (MI-DET02 exists) versus B4-R02/B8-R03 ADOPT; NIS-X01 (reclaim_rej exists) versus B4-R09/B8-R08 LAB; B4-R29 ALREADY PLANNED versus BUC-01/02 LAB. In each case the existing setup is the ledger home and the additions are adopted or counted Lab arms. The LR 6.1 grammar additions (BREAK_UP/DOWN, FAILED_BREAK, channel_exit) still need a human-approved release.", "affects": ["SS-03", "SS-12", "SS-17"]},
    {"id": "C12", "status": "RESOLVED", "topic": "Measured-move prior and role",
     "detail": "The book's half-leg hit rates are rejected as priors (outcome-selected); Murphy and Nison test the measured move as target placement, Bulkowski as an entry: staged, target test first.", "affects": ["SS-47"]},
    {"id": "B1", "status": "BOUNDARY TO CHECK", "topic": "Rules moved to the Wyckoff and VSA families",
     "detail": "Volume-conditioned breakout and retest entries (W5-R04, WYK-S10/S11/E04, W6-S19, VSA-L01) and spring/upthrust entries (W5-R01/R02, WYK-S08) were moved out on the assumption that the Wyckoff and VSA consolidators own them. If they do not, these rules are orphaned. Each must beat the price-only SS twins (SS-12, SS-17, SS-23).", "affects": ["SS-11", "SS-12", "SS-17", "SS-23"]},
]

# ---------------------------------------------------------------- reconciliation with the other consolidators on disk
LABELS = {"vsa-volume": "volume-wyckoff-vsa", "wyckoff-structure": "volume-wyckoff-vsa",
          "validation-method": "candles-indicators-quant", "derivatives-oi": "open-interest-positioning-derivatives"}
DROP_FROM_MOVED = {"WYK-F08", "NIS-D08", "W5P1-32", "W5P1-36", "B8-P11-64"}
moved = [m for m in moved if m["id"] not in DROP_FROM_MOVED]
for m in moved:
    m["to_family"] = LABELS.get(m["to_family"], m["to_family"])
    if m["id"] in ("VSA-L02", "NIS-T12", "B4-R30"):
        m["split"] = True  # one part stays in a swing-structure rule, the rest moves
moved += [
    {"id": "W6-F11", "batch": 6, "to_family": "volume-wyckoff-vsa", "reason": "support and weakness runs; volume-wyckoff-vsa holds the canonical definition", "link": "reads the SS-02 label; trend_alert stays in SS-02"},
    {"id": "NIS-V04", "batch": 3, "to_family": "volume-wyckoff-vsa", "reason": "volume on breakouts (brk_vol volume ratio); claimed there", "link": "kept as a downward-only size arm of SS-03"},
]

EXTRA = {
    "SS-04": [S(4, "M2-37", "pp.101-103", "ADOPT", "strong", "six preliminaries of reversal patterns (detector contract)", item=True),
              S(4, "M2-38", "pp.102-103", "KNOWLEDGE ONLY", "weak", "separate top and bottom parameters", item=True)],
    "SS-07": [S(6, "W6P2-48", "pp.106, 108, 119", "ADOPT", "moderate", "brains write triggers and invalidations; targets are soft, code-computed exit fields that a confirmed contrary signal can override", shared="volume-wyckoff-vsa")],
    "SS-08": [S(8, "B8-P11-16", "see BATCH-8 section 3.2", "REJECT", "strong", "same as B8-P01-058", item=True)],
    "SS-11": [S(3, "NIS-D08", "pp.87-93; glossary p.277", "ALREADY PLANNED", "weak", "tweezers = equal-high/low flag (T029), booster stratum only; weekly standalone only if pooled n_eff >= 300"),
              S(4, "M2-54", "pp.121-123", "ALREADY PLANNED", "moderate", "second peak slightly higher, the bull trap", item=True)],
    "SS-13": [S(4, "M2-26", "pp.87-89", "STRATEGY-LAB CANDIDATE", "weak", "one speedline-break exit variant only", item=True)],
    "SS-14": [S(5, "W5P1-16", "pp.17-18, 29", "STRATEGY-LAB CANDIDATE", "weak", "OB_CHANNEL; superiority claim never cited", item=True),
              S(5, "W5P1-20", "pp.21-24, 35-36", "STRATEGY-LAB CANDIDATE", "weak", "REV_OVERSHOOT; never cited as the best break", item=True),
              S(6, "W6A-041", "pp.56-57, 66, 80", "STRATEGY-LAB CANDIDATE", "weak", "channel zones; 'far more reliable' never cited", item=True)],
    "SS-16": [S(4, "M2-27", "p.90", "REJECT", "weak", "Gann angles and Fibonacci fans", item=True),
              S(4, "M2-28", "pp.90-91", "REJECT", "weak", "internal trendlines", item=True),
              S(4, "B4P5-17", "pp.343-344", "REJECT", "weak", "time windows (T046)", item=True),
              S(4, "M4-070", "p.323", "STRATEGY-LAB CANDIDATE", "weak", "the single surviving 5-versus-3 swing test, lowest priority", item=True)],
    "SS-17": [S(4, "MUR3-066", "pp.215-216, 219-220", "ALREADY PLANNED", "moderate", "28-bar continuous mode", item=True),
              S(4, "MUR3-067", "p.217", "ALREADY PLANNED", "moderate", "non-continuous 4-week rule", item=True),
              S(4, "MUR3-068", "p.217", "STRATEGY-LAB CANDIDATE", "weak", "weekly breakouts as MA-cross filter", item=True),
              S(4, "MUR3-069", "pp.218-219", "ALREADY PLANNED", "moderate", "channel-based initial and trailing stops", item=True),
              S(4, "B4P5-30", "p.362", "ALREADY PLANNED", "moderate", "4-week rule; lunar rule rejected", item=True),
              S(4, "B4P5-72", "p.408", "ALREADY PLANNED", "moderate", "pyramiding: winners only, each add smaller (T162c, RK-55)", item=True)],
    "SS-18": [S(4, "M6-83", "pp.502-503", "REJECT", "weak", "the 4% model's PF 2.79 record is not a prior")],
    "SS-20": [S(5, "W5P3-57", "pp.180-181, 183", "REJECT", "weak", "'uncanny accuracy' claim never cited", item=True)],
    "SS-34": [S(4, "M2-57", "pp.125-126", "REJECT", "weak", "Murphy's saucer: no trigger or target, history too short", item=True)],
    "SS-40": [S(5, "W5P1-32", "pp.39, 43-44", "KNOWLEDGE ONLY", "weak", "an apex shows balance, not direction"),
              S(5, "W5P1-36", "pp.43-44", "KNOWLEDGE ONLY", "weak", "the SLB apex long: one chart")],
    "SS-47": [S(8, "B8P06-55", "pp.503-506", "REJECT", "strong", "measured-move statistics as priors", item=True),
              S(8, "B8-P07-003", "pp.510-517", "STRATEGY-LAB CANDIDATE", "weak", "measure rule kept as one target variant; hit rates rejected", item=True)],
    "SS-48": [S(8, "B8-P11-64", "pp.935, 950-956", "KNOWLEDGE ONLY", "weak", "analyst rating changes arrive late; no crypto analogue")],
    "SS-51": [S(8, "B8P05-026/027/033/034/036", "Part 05 (pp.362-373)", "REJECT", "strong", "gap types, islands, breakout-gap splits", item=True),
              S(8, "B8P06-28/35/37/43", "Part 06 (pp.464-495)", "REJECT", "strong", "gap types, islands, breakout-gap splits", item=True),
              S(8, "B8-P07-103", "Part 07", "REJECT", "strong", "gap statistics", item=True),
              S(8, "B8-P12-30", "pp.983, 987", "REJECT", "strong", "gap statistics", item=True)],
}
for r in rules:
    r["sources"].extend(EXTRA.get(r["canonical_id"], []))

# shared citations seen in candles-indicators-quant.json and the volume-wyckoff-vsa scratch
SHARED = {"B4-R00": "CIQ-VAL-02..08", "B8-R00": "CIQ-VAL-01..09, CIQ-MOM-02", "B8-R56": "CIQ-VAL-02/04/05",
          "B8-R04": "CIQ-VAL-07", "B8-P12-15": "CIQ-VAL-07", "B8P02-22": "CIQ-VAL-03", "B8-LIT-01": "CIQ-KNW-02",
          "M2-77": "CIQ-KNW-02 (primary)", "M4-064": "CIQ-VAL-09", "W5P1-09": "CIQ-VAL-01; volume-wyckoff-vsa",
          "B4-R01": "CIQ-VAL-01", "B4-R05": "CIQ-REG-03, CIQ-MOM-02", "B8-R02": "CIQ-REG-03", "B8-R05": "CIQ-REG-03",
          "B8-R03": "CIQ-VAL-07", "B8-R06": "CIQ-CND-06", "NIS-M05": "CIQ-CND-06 (primary)", "B8P08-53": "CIQ-VAL-07",
          "B8P10-62": "CIQ-REG-05 (arm)", "B8-P01-014": "CIQ-REG-05 (arm)", "B8-P12-13": "CIQ-VAL-07",
          "B4P5-10": "CIQ-CYC-02", "NIS-T12": "CIQ-VOL-02", "W5-P03": "volume-wyckoff-vsa (canonical frozen range)",
          "BUC-01": "CIQ-TRD-01 (primary)", "BUC-02": "CIQ-TRD-01 (primary)", "BUC-03": "CIQ-TRD-01 (prior)",
          "BUC-04": "CIQ-TRD-01 (prior)", "BUC-10": "CIQ-TRD-02 (primary)", "B4-R29": "CIQ-TRD-01",
          "B4-R30": "CIQ-VOL-01 (primary)", "B4-R50": "CIQ-TRD-03 (primary)", "B4-R44": "CIQ-IND-02 (primary)",
          "B4-R16": "CIQ-CND-08", "B8-R48": "CIQ-CND-08, CIQ-CND-25"}
for r in rules:
    for s in r["sources"]:
        if s["id"] in SHARED and "also_cited_by" not in s:
            s["also_cited_by"] = SHARED[s["id"]]

CROSS = {
    "SS-01": "Shared primitive: volume-wyckoff-vsa keeps W5-P01 as its canonical wave-volume builder and states that the swing-pivot engine is owned here.",
    "SS-02": "Overlaps candles-indicators-quant CIQ-REG-03 (directional trend state, B4-R05 as a shared reference), while volume-wyckoff-vsa routes the canonical trend state to this family: see conflict C4/C13.",
    "SS-04": "CIQ-VAL-01 and CIQ-VAL-09 cite the same leakage and numeric-detection lessons; this rule keeps only the structure-object specifics.",
    "SS-07": "NIS-M05 is primary in CIQ-CND-06 (candle exits); the template here applies it to every structure trade.",
    "SS-08": "The general validation protocol is owned by candles-indicators-quant (CIQ-VAL-01..09). This rule should be read as the pattern-family addendum only: RAW/VOL thresholds, day-count translation, Stage 1 replication against book cells, the B8 acceptance checklist items specific to patterns, and the evidence-weighted testing order.",
    "SS-16": "B4P5-10 is also merged into CIQ-CYC-02 (cycles).",
    "SS-17": "DUPLICATE: candles-indicators-quant defines the same family as CIQ-TRD-01 (T162 Donchian/Turtle), CIQ-TRD-02 (T162c) and the Keltner arm of CIQ-VOL-01, with the same verdict and ledger (L-T162). One id must be kept and the other aliased: see conflict C13.",
    "SS-18": "DUPLICATE of CIQ-TRD-03 (same verdict and ledger).",
    "SS-22": "volume-wyckoff-vsa keeps W5-P03 as its canonical frozen range and asks for one implementation; this object uses the same frozen defaults, so the two must be one implementation under one owner.",
    "SS-51": "DUPLICATE of CIQ-CND-08 in substance: CIQ labels the registry and data check ADOPT with every gap pattern REJECT; this rule labels the trading patterns REJECT with gaps counted in data-quality reports.",
    "SS-52": "DUPLICATE of CIQ-IND-02 (same verdict).",
    "SS-53": "candles-indicators-quant routed B4-R43 to risk-execution; kept here because it only times breakout entries, but whichever family owns it inherits conflict C3.",
    "SS-54": "volume-wyckoff-vsa consumes VPOC/VWAP levels 'from the swing-structure family (T083)'; candles-indicators-quant routed B4-R49 here.",
}
for r in rules:
    if r["canonical_id"] in CROSS:
        r["cross_family"] = CROSS[r["canonical_id"]]

conflicts.append({"id": "C13", "status": "UNRESOLVED", "topic": "Cross-family duplicates after the parallel consolidations",
    "detail": "candles-indicators-quant also defines T162 (CIQ-TRD-01/02/03 = SS-17/SS-18 and the Keltner arm), session pivots (CIQ-IND-02 = SS-52), gaps (CIQ-CND-08 = SS-51, ADOPT for the registry versus REJECT here for the patterns, same substance), the directional trend state (CIQ-REG-03, overlapping SS-02) and the general validation protocol (CIQ-VAL-01..09, overlapping SS-08). volume-wyckoff-vsa keeps W5-P03 as its canonical range (= SS-22). Verdicts agree in every case except the gap label. The integrator must keep one id per signal and alias the other; this family's brief names Donchian comparators as its own, the candles brief names the Bucek quant methods as its own.",
    "affects": ["SS-02", "SS-08", "SS-17", "SS-18", "SS-22", "SS-51", "SS-52"]})
conflicts.append({"id": "C14", "status": "RESOLVED", "topic": "Rounding (saucer) bottom: Murphy REJECT versus Bulkowski LAB",
    "detail": "BATCH-4 item M2-57 rejects Murphy's saucer because it has 'no trigger or target' and history is short; BATCH-8 B8-R38 supplies both (close above the right lip; target RL + depth) with a curve fit on past bars only. The missing-trigger reason no longer applies; the short-history reason stays as the pooled-N and Tier B condition. Final STRATEGY-LAB CANDIDATE.",
    "affects": ["SS-34"]})
for cf in conflicts:
    if cf["id"] == "C4":
        cf["detail"] += " Since then: candles-indicators-quant registered the trend state as CIQ-REG-03 (NIS-C01 primary, B4-R05 shared reference) while volume-wyckoff-vsa routes the canonical trend state to this family; the owner is still open."
    if cf["id"] == "B1":
        cf["detail"] += " Checked against the volume-wyckoff-vsa scratch on disk: it cites W5-R04, WYK-S10, WYK-S11, WYK-E04, W6-S19, VSA-L01 and WYK-S01 as its sources, so these are not orphaned; its final file was not yet written when this was checked, and W5-R05, W5-R07, WYK-E06, WYK-X02, WYK-X04, VSA-Z01 and VSA-T01 did not yet appear in it. No risk-execution or open-interest consolidation was on disk, so the risk cards moved there (B4-R42, M6-74, B8P02-37, B8-P01-012/023, B8-P07-037, W5P2-106, W6-X01, W6-X02 and the ALREADY PLANNED Bulkowski psychology items) and B4-R25 depend on those consolidators running. B4-R43 was routed by candles-indicators-quant to risk-execution but is kept here (SS-53)."

# ---------------------------------------------------------------- counts and output
verdicts = collections.Counter(r["verdict"] for r in rules)
src_ids = [s["id"] for r in rules for s in r["sources"] if not s.get("item")]
item_ids = sorted(set(s["id"] for r in rules for s in r["sources"] if s.get("item")))
unique_src = sorted(set(src_ids))
multi = sorted(i for i, n in collections.Counter(src_ids).items() if n > 1)
seen = {s["id"]: s["batch"] for r in rules for s in r["sources"] if not s.get("item")}
per_batch = collections.Counter(seen.values())
shared_cards = sorted(set(s["id"] for r in rules for s in r["sources"] if s.get("also_cited_by") and not s.get("item")))
moved_per_batch = collections.Counter(m["batch"] for m in moved)
unresolved = [c for c in conflicts if c["status"].startswith("UNRESOLVED") or c["status"].startswith("BOUNDARY")]

doc = {
    "family": "swing-structure",
    "written": "2026-10-15",
    "scope": "pivots and swing detection, support and resistance, trend lines and channels, breakouts and their confirmation, measured moves, chart patterns (Bulkowski, Murphy, Nison's Western rules), Donchian and plain breakout comparators",
    "inputs_read": ["BATCH-1.md .. BATCH-8.md (family sections)", "cards-batch-1.json .. cards-batch-8.json (family cards)", ".cache/techniques/TRIAGE.md (T005, T006, T007, T008, T012, T016, T029, T031, T056, T058, T068, T069, T083, T110, T141)"],
    "shared_frame": {
        "GATE_STD": "LR 8.3 LAB_to_PAPER keys (>= 200 pooled trades, >= 365 days, >= 3 regimes, OOS expectancy lower bound >= 0 under stressed costs, DSR >= 0.95, PBO <= 0.20, baseline p <= 0.05, MC drawdown percentile <= 0.30, zero leakage flags incl. STALE_SIGNAL); date-clustered inference with >= 50 distinct event days and >= 30 per reported cell; beat every listed comparator out of sample; no CONCENTRATED flag; no LIQUIDATION_PATH in the crash replays 2020-03-12, 2021-05-19, 2025-10-10, 2022-06 and 2022-11; positive on the final holdout; then PAPER as a Challenger; no live trade before M77.",
        "RISK_STD": "Size only through the Phase 4 chain (lab.ref_risk_fraction in the Lab), results in R; exchange-side STOP_MARKET on MARK, never widened (M24; T006 tighten-only); skip, never resize up, when the stop needs more than the user's max risk per trade; no adding to losers, no martingale, no averaging down (M26); adds to winners only where a rule says so, within the approved per-trade risk and re-approved by the Risk Engine; no single-order stop-and-reverse (M6-74); NO_TRADE on data gaps (M55); no user-owned limit is created, changed or loosened by any rule here.",
        "FILLS": "decision at the close of t; fill at the open of t+1 plus 100-500 ms latency plus stressed slippage; stops fill at the worse of trigger and the next last-price trade; a stop beats a target inside the same bar; take-profit limits fill only on trade-through",
        "COSTS": COSTS,
        "STD_PATTERN_COMPARATORS": STD_PATTERN_COMP,
    },
    "counts": {
        "canonical_rules": len(rules),
        "by_verdict": dict(verdicts),
        "source_cards_mapped_unique": len(unique_src),
        "source_cards_by_batch": {str(k): per_batch[k] for k in sorted(per_batch)},
        "item_rows_cited": len(item_ids),
        "cards_mapped_to_more_than_one_canonical_rule": multi,
        "cards_also_cited_by_another_family": len(shared_cards),
        "moved_to_other_families": len(moved),
        "moved_by_batch": {str(k): moved_per_batch[k] for k in sorted(moved_per_batch)},
        "named_arms_total": sum(r["arm_count"] for r in rules),
        "conflicts_total": len(conflicts),
        "conflicts_unresolved": len(unresolved),
    },
    "canonical_rules": rules,
    "moved_to_other_families": moved,
    "conflicts": conflicts,
    "notes": [
        "Family labels for moved rules (candles-indicators-quant, vsa-volume, wyckoff-structure, risk-execution, validation-method, derivatives-oi, events-regime) are this consolidator's best guess at the other consolidators' names; only candles-indicators-quant was seen on disk.",
        "Page citations are the book's printed pages as given in the batch cards and reports; Bucek pages are printed pages (PDF = printed + 7).",
        "No product file, TRIAGE.md or batch file was edited; only scratch files and the two merge outputs were written.",
    ],
}

with open(os.path.join(OUT_DIR, "swing-structure.json"), "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=1)

# ---------------------------------------------------------------- markdown table
def short_sources(r):
    return ", ".join(s["id"] for s in r["sources"])

lines = []
lines.append("# Swing-structure family: canonical rules (merge of batches 1-8)")
lines.append("")
lines.append("Written 2026-10-15. Full definitions, arms, page citations, comparators and costs are in `swing-structure.json`.")
lines.append("")
c = doc["counts"]
lines.append(f"- **Canonical rules:** {c['canonical_rules']} ({', '.join(f'{k} {v}' for k, v in sorted(c['by_verdict'].items()))}).")
lines.append(f"- **Source cards mapped:** {c['source_cards_mapped_unique']} unique cards (by batch: {', '.join(f'B{k} {v}' for k, v in c['source_cards_by_batch'].items())}); {len(c['cards_mapped_to_more_than_one_canonical_rule'])} cards feed more than one rule.")
lines.append(f"- **Named arms:** {c['named_arms_total']}, each a counted trial in its ledger.")
lines.append(f"- **Moved to other families:** {c['moved_to_other_families']} cards.")
open_ids = ", ".join(cf["id"] for cf in conflicts if not cf["status"] == "RESOLVED")
lines.append(f"- **Conflicts:** {c['conflicts_total']} listed, {c['conflicts_unresolved']} still open ({open_ids}).")
lines.append(f"- **Item rows cited** (no card of their own): {c['item_rows_cited']}. Cards also cited by another family's rule: {c['cards_also_cited_by_another_family']}.")
lines.append("- **Costs every strategy must clear:** about 12 bps round trip on BTC and about 35 bps on the median pair, plus funding signed by side.")
lines.append("- **Comparators for every pattern trade:** T162 Donchian (SS-17), TSMOM, a price/MA ratio rule and matched random entries, with identical stops, targets and time exits.")
lines.append("")
lines.append("| Id | Rule | Verdict | Sources | Ledger / tier | Evidence |")
lines.append("|---|---|---|---|---|---|")
for r in rules:
    dup = " (dup.)" if "DUPLICATE" in r.get("cross_family", "") else ""
    lines.append(f"| {r['canonical_id']}{dup} | {r['name']} | {r['verdict']} | {short_sources(r)} | {r['ledger']} / {r['tier']} | {r['evidence_quality']} |")
lines.append("")
lines.append("## Open conflicts")
lines.append("")
for cf in conflicts:
    if cf["status"].startswith("UNRESOLVED") or cf["status"].startswith("BOUNDARY"):
        lines.append(f"- **{cf['id']} {cf['topic']}** ({cf['status']}): {cf['detail']}")
lines.append("")
lines.append("## Resolved disagreements")
lines.append("")
for cf in conflicts:
    if cf["status"] == "RESOLVED":
        lines.append(f"- **{cf['id']} {cf['topic']}:** {cf['detail']}")
lines.append("")
lines.append("## Moved to other families")
lines.append("")
lines.append("| Card | Batch | To family | Link to this family |")
lines.append("|---|---|---|---|")
for m in sorted(moved, key=lambda m: (m["batch"], m["id"])):
    split = " (split)" if m.get("split") else ""
    lines.append(f"| {m['id']}{split} | {m['batch']} | {m['to_family']} | {m['link']} |")
lines.append("")
with open(os.path.join(OUT_DIR, "swing-structure.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(json.dumps(doc["counts"], indent=1))
