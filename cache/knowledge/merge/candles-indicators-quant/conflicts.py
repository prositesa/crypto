"""Cross-batch conflicts found while consolidating this family."""

RESOLVED = [
    {"topic": "Hammer / shooting-star verdict", "where": "CIQ-CND-12, CIQ-CND-13",
     "positions": "BUC-13 REJECT (1:1 target) vs NIS-S07/S09 STRATEGY-LAB CANDIDATE",
     "resolution": "Both hold at specification level: Bucek's 1:1-target spec is a rejected arm and BUC-14 is the negative "
                   "prior; Nison's definitions stay low-priority Lab candidates."},
    {"topic": "RSI", "where": "CIQ-OSC-01, CIQ-OSC-00",
     "positions": "ratia-05 REJECT, BUC-11 REJECT, NIS-X07 ALREADY PLANNED (context), B4-R34 STRATEGY-LAB CANDIDATE",
     "resolution": "RSI is a planned context feature; the RANGE-only re-cross rule is a Lab arm in T069; Ratia's coded "
                   "averaging-down form is a rejected arm."},
    {"topic": "MACD", "where": "CIQ-OSC-04",
     "positions": "ratia-04 REJECT, NIS-X08 KNOWLEDGE ONLY, B4-R37 STRATEGY-LAB CANDIDATE (ablation)",
     "resolution": "No standalone MACD trigger; MACD enters only if its ablation beats the MI-F01 EMA stack (BATCH-1 §6)."},
    {"topic": "Bollinger", "where": "CIQ-VOL-01, CIQ-VOL-02",
     "positions": "ratia-02 REJECT vs B4-R30 / T110 STRATEGY-LAB CANDIDATE",
     "resolution": "Ratia's every-bar fade is a rejected arm; the fade runs only in RANGE with one entry and a stop; the "
                   "squeeze is a compression arm."},
    {"topic": "Moving-average crossovers", "where": "CIQ-MA-01, CIQ-MOM-02",
     "positions": "ratia-06 KNOWLEDGE ONLY (stale-signal bug), ratia-03 REJECT, BUC-11 REJECT vs B4-R28 STRATEGY-LAB CANDIDATE",
     "resolution": "The rejected and invalid items are broken specifications, not evidence about the family; MAs are tested "
                   "only as the Tier 1 trend baseline and comparator."},
    {"topic": "Compression family verdict", "where": "CIQ-VOL-02",
     "positions": "NIS-T12 ALREADY PLANNED vs W5-R14 and B4-R30 STRATEGY-LAB CANDIDATE",
     "resolution": "The home (compress_exp / T110 / M§33) is planned; every new arm is a counted Lab trial."},
    {"topic": "Bar-reversal detectors", "where": "CIQ-CND-01, CIQ-CND-02",
     "positions": "NIS-D11 ADOPT, B4-R15 ALREADY PLANNED, B8-R53 KNOWLEDGE ONLY, W5-R13 KNOWLEDGE ONLY (C4 to the candle ledger)",
     "resolution": "Flags ADOPT as features; only Weis's C4 key reversal is a tradable Lab setting."},
    {"topic": "Gaps and gap patterns", "where": "CIQ-CND-08",
     "positions": "NIS-NA01 ADOPT (registry) / patterns REJECT, B4-R16 KNOWLEDGE ONLY (>= 30 events to reopen), B8-R48 REJECT",
     "resolution": "Count-only registry and data check ADOPT; every gap pattern REJECT as a trading rule; reopen floor is the "
                   "stricter >= 300 data-checked events."},
    {"topic": "Oscillator context verdict", "where": "CIQ-OSC-00",
     "positions": "NIS-X07 ALREADY PLANNED vs B4-R35 / B4P5-48 ADOPT",
     "resolution": "Compatible: the validator only blocks, so ADOPT; clause 2 (EARLY_TREND) stays a Lab ablation."},
    {"topic": "Cost hurdle", "where": "CIQ-VAL-06 and every trading rule",
     "positions": "BATCH-3: about 15 bps per round trip on the median perpetual (5 bps fee + 2.4 bps half-spread per side) vs "
                  "CM-1 / LAB-W5: about 12 bps BTC and 35 bps median pair at 10k notional",
     "resolution": "CM-1 governs (used by batches 2, 4, 5, 6, 7, 8 and the TRIAGE probes); BATCH-3's figure omits book-walk "
                   "impact and is superseded."},
    {"topic": "Stop-fill slippage multiplier", "where": "CIQ-VAL-06",
     "positions": "NIS-C03 3x normal vs CM-1 / B4-R00 2x (10x crash replay in all)",
     "resolution": "2x is the shared default so comparators stay comparable; 3x runs as a stress arm for every family."},
    {"topic": "Fill latency", "where": "CIQ-VAL-06",
     "positions": "BATCH-1 §7.0 sampled 100-500 ms vs CM-1 bar close + 1 s",
     "resolution": "CM-1 default (the later fill); 100-500 ms as a sensitivity arm."},
    {"topic": "Zero-volume bar", "where": "CIQ-CND-00",
     "positions": "NIS-C00: voids only the patterns that touch it (a liquidity matter) vs B4-R00, VSA-P0, W6-X04: bar BAD, NO_TRADE",
     "resolution": "Stricter rule for new entries: the bar voids every window that touches it and blocks new entries on that "
                   "symbol and timeframe until the window refills; thin symbols stay an MI-F14 admission matter."},
    {"topic": "Crash-replay dates", "where": "CIQ-VAL-08",
     "positions": "BATCH-1, VP-1, B8-R00: 2020-03-12, 2021-05-19, 2025-10-10; NIS-C04, B4-R00 add 2022-06 and 2022-11",
     "resolution": "Union of all five (stricter)."},
    {"topic": "TSMOM comparator specification", "where": "CIQ-MOM-01, CIQ-VAL-02",
     "positions": "B4-R00 vol-scaled sign(r_28d) vs B8-R00 sign of the 20- and 60-bar returns",
     "resolution": "Both are frozen comparator arms and a candidate must beat both."},
    {"topic": "Sample-size floors", "where": "CIQ-VAL-05",
     "positions": "NIS-C04 n_eff >= 300; VP-1 / LP >= 200 OOS trades; LAB-W5 >= 50 event days; B8 >= 30 per cell",
     "resolution": "Compatible floors; each applies where it fits and the gate uses the most conservative effective N."},
    {"topic": "Day-count translation", "where": "CIQ-TRD-01, CIQ-VAL-03",
     "positions": "B4-R00 trading days x1.4 as calendar bars vs B8-R00 1 calendar day = 1 daily bar plus a 5/7 variant",
     "resolution": "Consistent (different source units); both translations are pre-registered and counted."},
    {"topic": "Candle test order", "where": "CIQ-CND-16, CIQ-CND-25",
     "positions": "BATCH-3 judge Tier 1 for dark cloud/piercing, three methods and window proxies vs skeptic literature order",
     "resolution": "Settled in BATCH-3: Tier B for D03/D04 and T11, Tier C for W02."},
]

UNRESOLVED = [
    {"topic": "Ledger id collisions T163 and T164",
     "positions": "BATCH-3 proposes T163 (candles) and T164 (window zones); BATCH-7 proposes T163 (Wyckoff); BATCH-2 and BATCH-6 "
                  "use T164 (VSA); BATCH-8 still calls the window ledger 'T164'.",
     "needs": "The TRIAGE integrator assigns numbers. This file uses placeholders L-CANDLE and L-WINDOW.",
     "affects": ["CIQ-CND-*", "CIQ-CND-25", "CIQ-VAL-03"]},
    {"topic": "One canonical trend/regime state",
     "positions": "At least twelve definitions: NIS-C01 CTX/MAJ/RANGE (ER20 < 0.30), B4-R05 pivots, B4-R41/R31 ADX and ER10, "
                  "B4-R35 RANGE (ADX < 20 falling, ER <= 0.15), B4-R34 SMA200, B4-R39 SMA10, VSA-G01 EMA20/50 and EMA8/21, "
                  "LAB-W5 EMA50 > EMA200, BATCH-7 pivots + EMA50 slope + 8 ATR range, B8-R02 trend_N vs sig sqrt(N), B8-R05 BTC "
                  "SMA200, B4-R28 SMA40w.",
     "needs": "The T016 / CIQ-REG-02 ablation must pick the production state; until then 'with-trend' splits are not "
              "comparable across families.",
     "affects": ["CIQ-REG-03", "CIQ-REG-02", "CIQ-CND-04", "CIQ-OSC-00"]},
    {"topic": "Walk-forward windows and the shared final holdout",
     "positions": "NIS-C04 18m/6m with the last 12 months held out; VP-1 / LP / B4-R00 12m/3m with the last 9-12 months; "
                  "LAB-W5 12m/3m with a fixed holdout from 2025-10-01.",
     "needs": "One shared fixed-date holdout decided by the LR owner (GOVERN); recommended 2025-10-01 to end of data.",
     "affects": ["CIQ-VAL-04"]},
    {"topic": "Timing of the 2025-10-10 crash replay",
     "positions": "LAB-W5 runs it only at holdout time; BATCH-1, VP-1 and B8-R00 list it among development replays.",
     "needs": "If the shared holdout contains 2025-10-10, every family defers that replay to holdout time.",
     "affects": ["CIQ-VAL-04", "CIQ-VAL-08"]},
    {"topic": "PAPER minimum length",
     "positions": "NIS-C04: at least 60 days or 100 signals; B4-R00: the formaliser's 8 weeks or 30 trades as a floor inside PAPER.",
     "needs": "The LR 8.3 / M§77 owner's value governs; neither batch value may shorten it.",
     "affects": ["CIQ-VAL-08", "CIQ-CND-07"]},
    {"topic": "Price-to-MA comparator lookback",
     "positions": "B8-R00 names the comparator (Detzel et al. 2021) but fixes neither n nor scaling.",
     "needs": "Freeze n before the first Stage-2 pattern run; this merge proposes n = 20 daily bars with arms 50/100/200.",
     "affects": ["CIQ-MOM-02", "CIQ-VAL-02"]},
    {"topic": "Zero-range bar close location (cross-family)",
     "positions": "VSA-P0: CLV = NULL and the window returns NULL; BATCH-7: CLV = 0.5; NIS-C00 requires R > 0 for a doji.",
     "needs": "One convention from the volume-family owner; candle rules treat the bar as void meanwhile.",
     "affects": ["CIQ-CND-00"]},
    {"topic": "Relative-volume baseline (cross-family)",
     "positions": "NIS-C00 20-bar median (8-week hour-of-week below 1h); VSA-P0 / BATCH-6 30-bar mean with a 12-week "
                  "hour-of-week factor; B4-R03 / BATCH-7 8-week hour-of-week median, 50-bar median above 1h.",
     "needs": "The volume family freezes one baseline; candle volume strata and the hammer V02 switch consume it.",
     "affects": ["CIQ-CND-00", "CIQ-CND-12"]},
]
