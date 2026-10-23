"""Static tables of the P12-P6 ExperimentSpec drafts (data only; every line cites its source).

Sources (read 2026-10-23):
* .cache/knowledge/CANON.md and canon.json (the canon, 2026-10-15): rules, arms, comparators, costs,
  the "Strategy Lab testing order" and the conflicts E1-E15.
* .cache/p12-design/PLAN.md: 4.2 (lab_spec.py fields), 4.4 (FM2), 4.5 (validation), 6.0 (P6), BT1,
  BT8 (registration with a parse status), BT12, BT13 (promo.lab.* keys), BT16 item 8, AMENDMENT 1
  (live from the first day; KNOWLEDGE CANON; E8; cross-venue confirmation; capacity).
* .cache/p10-design/PLAN.md 6.6 (trigger vocabulary TV v1, grammar, implicit guards), OP12
  (RuleSpec, knowledge-card hypothesis rows, RULE_CATALOGUE v1), AMENDMENT 1 (E13) and AMENDMENT 2.
* .cache/kr-design/PLAN.md (BT-16 cross-venue confirmation over four venues; Kraken never alone).
* .cache/fv-design/PLAN.md 2.4 and 8.3 (futures-only default; product_scope) and readme-answers
  2026-10-23 (all four exchanges built, the bot trades futures only by default).

The parse mapping (NEEDS) is the P12-P6 engineer's reading of each canon definition against the
TV v1 design text. It is a DRAFT: the authoritative parse status is computed by the BT8/BT16 parser
against the merged plan_vocab (P10 OP6). ``src/trader_domain/plan_vocab.py`` exists uncommitted in
the worktree (OP6 lane E, 2026-10-23); ``check_drafts.py`` checks that its 34 kinds and codes, its
BarFrame set and its WINDOWS_S agree with the tables below while it imports.
"""

from typing import Final

DRAFTED: Final = "2026-10-23"
SCHEMA: Final = "p12.experiment_spec_draft/1"
TASK: Final = "P12-P6 (.cache/ROADMAP.md; .cache/p12-design/PLAN.md 6.0 P6)"

# --- TV v1: the 34 pinned kinds of P10 PLAN 6.6 ---------------------------------------------------

TV1_KINDS: Final[dict[str, str]] = {
    "P1": "PRICE_CROSS",
    "P2": "PRICE_LEVEL",
    "P3": "RETURN (window_s <= 14400)",
    "P4": "HOUR_TO_DATE",
    "P5": "RANGE_POSITION",
    "V1": "VOLUME_RATIO",
    "V2": "TAKER_IMBALANCE",
    "V3": "BOOK_IMBALANCE",
    "V4": "SPREAD",
    "V5": "DEPTH",
    "V6": "LIQ_FLOW",
    "V7": "OI_CHANGE",
    "D1": "FUNDING",
    "D2": "TIME_TO_FUNDING",
    "D3": "PREMIUM",
    "D4": "BASIS",
    "C1": "MINUTE_OF_HOUR",
    "C2": "HOUR_OF_DAY",
    "C3": "DAY_OF_WEEK",
    "C4": "TIME_TO_HOUR_CLOSE",
    "C5": "EVENT_WINDOW",
    "C6": "SESSION_STATE",
    "S1": "BTC_SHOCK",
    "S2": "BTC_CALM",
    "S3": "REGIME_IS",
    "S4": "TREND_STATE",
    "S5": "DONCHIAN_BREAK",
    "S6": "RANGE_STATE",
    "S7": "COMPRESSION",
    "S8": "VOL_REGIME",
    "S9": "CHANGE_ALARM",
    "S10": "BREADTH",
    "S11": "LIQ_CLUSTER_DIST",
    "S12": "SURGE_ALARM",
}

TV1_GRAMMAR: Final = (
    "P10 PLAN 6.6: one flat record {kind, symbol, source, tf, window_s, op, value, unit, ref}; "
    "tf in {1m, 5m, 15m, 1h, 4h, 1d}; window_s in {0, 1, 5, 10, 30, 60, 300, 900, 3600, 14400}; "
    "value a decimal string; ARM = ALL of <= 3, TRIGGER = ALL of <= 6 with <= 1 ANY group of <= 3, "
    "INVALIDATION = ANY of <= 4; NOT only on S1, S3, S9; every TRIGGER holds a DATA price "
    "predicate "
    "(P1, P3, P4 or S5) on STRICT data; max_entries = 1; the stop, <= 3 take-profits and the "
    "trailing "
    "spec are fixed at creation or resolved at fire by a code rule; horizon and invalidation "
    "locked "
    "at entry (tighten only); implicit guards G1-G10 added by the evaluator."
)

RULESPEC_EXITS: Final = (
    "STOP (exchange-side, fixed at creation; structural or ATR distance; never widened)",
    "TP (at most 3 take-profits, resolved at fire)",
    "TRAILING (spec fixed at creation)",
    "TIME_STOP (hard and soft)",
    "INVALIDATION (ANY of <= 4 TV v1 predicates; locked at entry, tighten only)",
)

PARSE_BASIS: Final = (
    "DRAFT parse against the TV v1 design text (P10 PLAN 6.6, 34 kinds) and the OP12 RuleSpec exit "
    "set. src/trader_domain/plan_vocab.py now exists uncommitted in the worktree (OP6 lane E, "
    "2026-10-23); this parse agrees with its KIND_RULES (the same 34 kinds and codes P1..S12), its "
    "BarFrame (1m..1d, no 1w) and its WINDOWS_S (max 14400 s), checked by check_drafts.py while "
    "the module imports. rule_specs.py (OP12) is not in the tree yet. Re-run the parse when "
    "plan_vocab is merged. SUPPORTED = every primitive the experiment needs maps to a TV v1 kind "
    "or a RuleSpec exit; REFUSED = at least one named gap; NOT_APPLICABLE = a harness test with "
    "no RuleSpec. New primitives enter only through a human-reviewed code release, never at run "
    "time and never by an AI (CANON E13; P10 AMENDMENT 1). Authoritative status: the BT8/BT16 "
    "parser."
)

# --- grammar gaps (closed vocabulary): token -> (what is missing, owner, named in E13) ------------

GAPS: Final[dict[str, tuple[str, str, bool]]] = {
    "CHANNEL_EXIT": (
        "exit on a close beyond the opposite N-bar channel (channel_exit)",
        "E13 list (CANON.md E13; P10 AMENDMENT 1)",
        True,
    ),
    "BREAK_STATE": (
        "close-confirmed BREAK_UP / BREAK_DOWN of a reference level with the SS-03 filter",
        "SS-03 (ADOPT); E13 list",
        True,
    ),
    "FAILED_BREAK": (
        "FAILED_BREAK: a close back through a broken level within N bars (state or exit)",
        "SS-03 (ADOPT); E13 list",
        True,
    ),
    "SWING_PIVOT": (
        "causal confirmed swing pivots (ATR zigzag, fractal, percent reversal) with confirm_time",
        "SS-01 (ADOPT, FEAT-SS detector library)",
        False,
    ),
    "PATTERN_EVENT": (
        (
            "chart-pattern detector events with frozen geometry (detector output contract, overlap "
            "resolver, line and curve fits)"
        ),
        "SS-04, SS-06 (ADOPT, FEAT-SS detector library)",
        False,
    ),
    "RANGE_BOX": (
        (
            "the frozen point-in-time range object (U, Lw, Hgt) as a trigger reference; S6 "
            "RANGE_STATE "
            "is a state, not the frozen bounds"
        ),
        "SS-22 (ADOPT)",
        False,
    ),
    "LEVEL_REGISTRY": (
        "point-in-time support and resistance levels and zones as trigger references",
        "SS-09 (Lab candidate itself) and the T083 level sources",
        False,
    ),
    "TRENDLINE": (
        "causal trend lines, channels and the channel position p from confirmed pivots",
        "SS-13, SS-14 (Lab candidates themselves)",
        False,
    ),
    "PNF_RENKO": (
        "point-and-figure or renko box, column and count state",
        "SS-19, SS-20",
        False,
    ),
    "N_BAR_RETURN": (
        "return over n closed bars or days; P3 RETURN allows window_s <= 14400 s only",
        "CIQ-IND-00 formula registry (ALREADY PLANNED)",
        False,
    ),
    "MOVING_AVERAGE": (
        "SMA and EMA values, slopes and crosses",
        "CIQ-IND-00 formula registry (ALREADY PLANNED)",
        False,
    ),
    "VOL_BANDS": (
        "Keltner, Bollinger and STARC bands and the Bollinger bandwidth",
        "CIQ-IND-00 formula registry (ALREADY PLANNED)",
        False,
    ),
    "OSCILLATOR": (
        "RSI, stochastic, CCI, ROC, MACD and PPO, Parabolic SAR, DMI",
        "CIQ-IND-00 with the CIQ-OSC-00 plan validator (ADOPT)",
        False,
    ),
    "ADX_ER": (
        "raw ADX, DMI and efficiency-ratio thresholds; S3 REGIME_IS gives regime labels only",
        "CIQ-REG-01 (ADOPT)",
        False,
    ),
    "CANDLE_PATTERN": (
        "candle anatomy, size and context classes and named candle-pattern predicates",
        "CIQ-CND-00, CIQ-CND-04 (ADOPT)",
        False,
    ),
    "BAR_PRIMITIVES": (
        "bar primitives: close location, spread ratio, volume class, LV2, bar direction, ranks",
        "VWV-P01 (ADOPT); E13 names close location, spread ratio, volume class and LV2",
        True,
    ),
    "BARS_SINCE": (
        "event recency and multi-bar windows (bars_since; confirmation within k bars; expiry)",
        "E13 list",
        True,
    ),
    "VSA_EVENT": (
        "named VSA and Wyckoff event predicates and background flags (vsa_event)",
        "E13 list; the VWV family rules",
        True,
    ),
    "SIG_BAR": ("significant bar (sig_bar)", "VWV-T01; E13 list", True),
    "ROM": ("reversal of movement (rom)", "VWV-T02; E13 list", True),
    "TEST_BAR": ("No Supply / test bar (test_bar)", "VWV-S03; E13 list", True),
    "WEIS_WAVE": (
        "Weis wave builder and wave effort (wave volume, length, duration, speed)",
        "VWV-P02 (ADOPT)",
        False,
    ),
    "WYCKOFF_STATE": (
        "VWV-Y01 Wyckoff phase-state predicates",
        "VWV-Y01; E13 list (VWV-Y01 state predicates)",
        True,
    ),
    "MULTI_STATE_PLAN": (
        "plans with more stages than ARM then TRIGGER (armed event, confirmation, then entry)",
        "E13 list (multi-state plans)",
        True,
    ),
    "TIMEFRAME_OUTSIDE_TV1": (
        "closed bars outside the TV v1 tf set (1w, 3d, 1M)",
        "P10 PLAN 6.6 (tf 1m..1d only)",
        False,
    ),
    "LONG_SHORT_RATIO": (
        "account and top-trader long/short ratios",
        "DRV-01, DRV-02 (our own recordings)",
        False,
    ),
    "ROLLING_PERCENTILE": (
        (
            "thresholds from causal rolling percentiles or ranks; TV v1 values are fixed decimal "
            "strings"
        ),
        "CIQ-IND-00 formula registry",
        False,
    ),
    "ADDS_TO_WINNERS": (
        (
            "more than one entry per plan (TV v1 max_entries = 1); adds only to winners within the "
            "original risk budget"
        ),
        "RX-04 (ALREADY PLANNED); P10 PLAN 6.6 max_entries",
        False,
    ),
    "RULE_SIZE_MODIFIER": (
        "a code-rule downward size factor; TV v1 size factors come only from the brains' arming",
        "P10 PLAN 6.6b; the M§72 D-08 slot",
        False,
    ),
    "CROSS_LINEAGE_VETO": (
        "a rule that blocks or tightens other lineages' plans; TV v1 has no lineage-defined guard",
        "P10 PLAN 6.6 implicit guards G1-G10",
        False,
    ),
    "CYCLE_ESTIMATOR": (
        "dominant-period estimator for indicator lengths",
        "CIQ-CYC-01",
        False,
    ),
    "REGIME_PARAM_SETS": (
        "regime-conditional parameter-set lookup",
        "CIQ-QNT-01 (canon: needs a regime-conditional parameter primitive)",
        False,
    ),
    "STATISTICAL_MODEL": (
        "a fitted classifier output used as a predicate",
        "VWV-Y03",
        False,
    ),
    "ROUND_NUMBER_GRID": (
        "round-number grid levels and the distance to them",
        "SS-10 (ALREADY PLANNED, MI-F16)",
        False,
    ),
    "VOLUME_PROFILE": (
        "volume-profile, VWAP and Market Profile levels",
        "SS-54 (ALREADY PLANNED, T083, MI-F02)",
        False,
    ),
    "FORMULA_UNVERIFIED": (
        "no verified formula exists, so nothing can be coded",
        "DRV-06 (BLOCKED)",
        False,
    ),
}

# --- per-rule parse mapping: id -> (TV v1 kinds used, core gaps, arm-only gaps, note) ------------
# core = what the primary or default arm needs; arm = what only some counted arms need.

Needs = tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], str]

PB: Final = ("SWING_PIVOT", "PATTERN_EVENT", "BREAK_STATE")  # the plain chart-pattern breakout
VSA: Final = ("VSA_EVENT", "BAR_PRIMITIVES")
CND: Final = ("CANDLE_PATTERN",)

NEEDS: Final[dict[str, Needs]] = {
    # wave 1
    "SS-17": (
        ("S5",),
        ("CHANNEL_EXIT",),
        (
            "TIMEFRAME_OUTSIDE_TV1",
            "MOVING_AVERAGE",
            "VOL_BANDS",
            "BARS_SINCE",
            "ADDS_TO_WINNERS",
        ),
        "S5 DONCHIAN_BREAK carries the entry; the canon card BUC-01 already names channel_exit",
    ),
    "CIQ-MOM-01": (
        ("S3",),
        ("N_BAR_RETURN",),
        ("MOVING_AVERAGE", "OSCILLATOR", "ROLLING_PERCENTILE"),
        "r_n over 14-112 daily bars exceeds the P3 window (14400 s)",
    ),
    "CIQ-MOM-02": ((), ("MOVING_AVERAGE",), (), ""),
    "CIQ-MA-01": (
        ("S5",),
        ("MOVING_AVERAGE",),
        ("TIMEFRAME_OUTSIDE_TV1", "OSCILLATOR", "ADX_ER", "BARS_SINCE"),
        "",
    ),
    # wave 2
    "CIQ-REG-02": (
        ("S3", "S4"),
        ("ADX_ER",),
        ("OSCILLATOR",),
        "the consumers keep their own gaps; S3 semantics must equal the canon RANGE definition",
    ),
    "VWV-G01": (
        ("S4",),
        ("MOVING_AVERAGE", "TIMEFRAME_OUTSIDE_TV1", "VSA_EVENT", "MULTI_STATE_PLAN"),
        ("WYCKOFF_STATE", "SWING_PIVOT", "RULE_SIZE_MODIFIER"),
        "VSA MT default until the trend state is frozen (E4); the S4h stack reads 1w bars",
    ),
    # wave 3
    "SS-29": (
        ("V1",),
        (*PB, "FAILED_BREAK"),
        ("CANDLE_PATTERN", "ADDS_TO_WINNERS", "CROSS_LINEAGE_VETO"),
        "",
    ),
    "SS-27": (("V1",), PB, ("CANDLE_PATTERN", "LEVEL_REGISTRY"), ""),
    "SS-23": (("V1",), ("RANGE_BOX", "BREAK_STATE", "FAILED_BREAK"), (), ""),
    "SS-40": (("V1", "S3"), PB, ("BARS_SINCE", "TIMEFRAME_OUTSIDE_TV1"), ""),
    "SS-45": (("V1",), PB, ("BAR_PRIMITIVES",), "impulse-flag arm uses the SS-48 shock bar"),
    "VWV-Y01": (
        (),
        (
            "WYCKOFF_STATE",
            "SWING_PIVOT",
            "RANGE_BOX",
            "BAR_PRIMITIVES",
            "WEIS_WAVE",
            "VSA_EVENT",
            "SIG_BAR",
            "ROM",
        ),
        ("MULTI_STATE_PLAN",),
        "a context state machine; it never trades by itself",
    ),
    "VWV-T01": ((), ("SIG_BAR", "BAR_PRIMITIVES", "SWING_PIVOT"), (), "trigger primitive"),
    "VWV-T02": ((), ("ROM", "SIG_BAR", "WYCKOFF_STATE"), (), "trigger primitive"),
    "VWV-S01": (
        ("S4",),
        ("RANGE_BOX", *VSA, "BARS_SINCE", "WEIS_WAVE"),
        ("WYCKOFF_STATE", "TEST_BAR", "SWING_PIVOT"),
        "",
    ),
    "VWV-S02": (("S4",), ("RANGE_BOX", *VSA, "BARS_SINCE"), (), ""),
    "VWV-B01": (
        (),
        (
            "RANGE_BOX",
            "BREAK_STATE",
            "BAR_PRIMITIVES",
            "TEST_BAR",
            "MULTI_STATE_PLAN",
            "BARS_SINCE",
        ),
        ("WYCKOFF_STATE", "SIG_BAR", "SWING_PIVOT"),
        "",
    ),
    "VWV-V03": ((), ("WEIS_WAVE", "MULTI_STATE_PLAN", "BARS_SINCE"), (), ""),
    "VWV-V02": ((), ("WEIS_WAVE", "SWING_PIVOT"), ("BAR_PRIMITIVES", "VSA_EVENT"), ""),
    "VWV-V04": ((), ("WEIS_WAVE",), (), ""),
    "VWV-V05": (
        (),
        ("WEIS_WAVE", "BAR_PRIMITIVES", "MOVING_AVERAGE"),
        ("VSA_EVENT", "TRENDLINE"),
        "",
    ),
    "CIQ-CND-14": (("S4",), (*CND, "BARS_SINCE"), (), ""),
    "CIQ-CND-17": (("S4",), (*CND, "BARS_SINCE"), (), ""),
    "CIQ-CND-15": (("S4",), CND, ("BARS_SINCE",), ""),
    "CIQ-CND-13": (("S4",), (*CND, "BARS_SINCE"), ("LEVEL_REGISTRY",), ""),
    "CIQ-CND-12": (("S4",), (*CND, "BARS_SINCE"), ("OSCILLATOR", "LEVEL_REGISTRY"), ""),
    # wave 4
    "VWV-S03": (("S4",), ("TEST_BAR", *VSA, "BARS_SINCE"), ("TRENDLINE",), ""),
    "VWV-W02": (("S4",), (*VSA, "BARS_SINCE"), ("TRENDLINE", "RANGE_BOX"), ""),
    "VWV-W03": (("S4",), (*VSA, "SWING_PIVOT"), ("TRENDLINE",), ""),
    "VWV-W01": ((), VSA, ("RANGE_BOX", "WYCKOFF_STATE", "TRENDLINE"), ""),
    "VWV-M03": (
        ("S4",),
        ("VSA_EVENT", "BARS_SINCE", "MULTI_STATE_PLAN", "CROSS_LINEAGE_VETO"),
        (),
        "veto and invalidation layer of the VWV family",
    ),
    "SS-18": ((), ("SWING_PIVOT",), ("TIMEFRAME_OUTSIDE_TV1",), "SS-01 mode C percent reversal"),
    "SS-21": (("S4",), ("SWING_PIVOT", "BREAK_STATE"), (), ""),
    "SS-26": (
        (),
        ("SWING_PIVOT", "BREAK_STATE", "FAILED_BREAK"),
        ("LEVEL_REGISTRY", "TRENDLINE"),
        "",
    ),
    "CIQ-VOL-01": (("S3",), ("VOL_BANDS", "MOVING_AVERAGE"), ("CROSS_LINEAGE_VETO",), ""),
    "CIQ-VOL-02": (
        ("S7", "S4"),
        ("VOL_BANDS", "ROLLING_PERCENTILE", "BAR_PRIMITIVES"),
        (),
        "S7 COMPRESSION semantics are not the canon squeeze or NR definitions (unverified)",
    ),
    "SS-24": (
        ("S3",),
        ("RANGE_BOX", "ADX_ER", "CANDLE_PATTERN"),
        (),
        "same defaults as P10 lineage crp4_range_revert (= SL-C5); see related_lineage",
    ),
    "SS-53": (
        ("P1",),
        ("BREAK_STATE",),
        ("ADDS_TO_WINNERS", "ROLLING_PERCENTILE"),
        "tranche A (no level trigger) is a counterfactual log only (E3)",
    ),
    # wave 5
    "SS-25": ((), ("SWING_PIVOT", "PATTERN_EVENT"), ("BREAK_STATE",), ""),
    "SS-28": ((), PB, ("TRENDLINE", "CANDLE_PATTERN"), ""),
    "SS-30": ((), ("PATTERN_EVENT", "BREAK_STATE", "FAILED_BREAK", "BARS_SINCE"), CND, ""),
    "SS-31": ((), PB, ("TRENDLINE",), ""),
    "SS-32": ((), (*PB, "TRENDLINE"), (), ""),
    "SS-33": ((), PB, ("TRENDLINE",), ""),
    "SS-34": ((), (*PB, "TRENDLINE"), ("TIMEFRAME_OUTSIDE_TV1",), ""),
    "SS-35": ((), PB, (), ""),
    "SS-36": ((), PB, (), ""),
    "SS-41": ((), PB, ("FAILED_BREAK",), ""),
    "SS-44": ((), PB, (), ""),
    "SS-46": (
        (),
        (*PB, "N_BAR_RETURN", "ROLLING_PERCENTILE"),
        ("TRENDLINE",),
        "",
    ),
    "SS-47": ((), ("SWING_PIVOT", "PATTERN_EVENT"), CND, ""),
    "SS-49": (
        (),
        ("N_BAR_RETURN", "SWING_PIVOT", "TRENDLINE", "CROSS_LINEAGE_VETO"),
        (),
        "the drop is net of beta x the BTC move",
    ),
    "SS-50": ((), ("N_BAR_RETURN", "BARS_SINCE"), (), "an exit trial for existing longs"),
    "SS-12": (
        (),
        ("LEVEL_REGISTRY", "BREAK_STATE", "BARS_SINCE"),
        ("CANDLE_PATTERN", "ADDS_TO_WINNERS"),
        "",
    ),
    "VWV-W04": (
        (),
        (*VSA, "MULTI_STATE_PLAN", "BARS_SINCE"),
        ("CROSS_LINEAGE_VETO",),
        "arming signal",
    ),
    "VWV-C02": (
        ("V7",),
        (*VSA, "MULTI_STATE_PLAN"),
        ("N_BAR_RETURN", "ROLLING_PERCENTILE"),
        "arming signal",
    ),
    "VWV-W06": ((), (*VSA, "MULTI_STATE_PLAN", "BARS_SINCE"), ("TIMEFRAME_OUTSIDE_TV1",), ""),
    "VWV-C01": ((), (*VSA, "MULTI_STATE_PLAN"), (), "arming signal; event study first"),
    "VWV-S07": (
        (),
        (*VSA, "TEST_BAR", "MULTI_STATE_PLAN", "BARS_SINCE"),
        ("WYCKOFF_STATE", "SWING_PIVOT"),
        "",
    ),
    "VWV-S05": (("S4",), (*VSA, "MULTI_STATE_PLAN", "TEST_BAR"), ("TRENDLINE",), ""),
    "VWV-S06": (("S4",), VSA, ("TRENDLINE",), ""),
    "VWV-W05": (("S4",), VSA, ("TRENDLINE",), ""),
    "CIQ-CND-16": (("S4",), CND, ("BARS_SINCE",), ""),
    "CIQ-CND-18": (("S4",), CND, ("ROLLING_PERCENTILE",), ""),
    "CIQ-CND-19": ((), CND, (), "exit-only overlay on longs"),
    "CIQ-CND-20": (("S4",), (*CND, "BARS_SINCE"), (), ""),
    "CIQ-CND-21": (("S4",), CND, (), ""),
    "CIQ-CND-24": ((), (*CND, "OSCILLATOR"), ("ROLLING_PERCENTILE",), "exit overlay"),
    "CIQ-CND-02": (("S4",), CND, ("TIMEFRAME_OUTSIDE_TV1",), ""),
    # wave 6
    "SS-09": ((), ("LEVEL_REGISTRY", "SWING_PIVOT"), ("ROUND_NUMBER_GRID", "VOLUME_PROFILE"), ""),
    "SS-13": (("S4",), ("TRENDLINE", "SWING_PIVOT"), ("BREAK_STATE",), ""),
    "SS-14": ((), ("TRENDLINE", "SWING_PIVOT"), ("VSA_EVENT",), ""),
    "SS-15": (("S4",), ("SWING_PIVOT",), ("LEVEL_REGISTRY", "TRENDLINE", "MOVING_AVERAGE"), ""),
    "SS-19": ((), ("PNF_RENKO",), (), ""),
    "SS-39": (
        (),
        ("TIMEFRAME_OUTSIDE_TV1", "PATTERN_EVENT", "ROLLING_PERCENTILE"),
        (),
        "weekly bars",
    ),
    "SS-42": ((), PB, (), ""),
    "SS-43": ((), PB, (), ""),
    "SS-48": (
        ("S4",),
        ("BAR_PRIMITIVES", "BREAK_STATE", "BARS_SINCE"),
        ("ROLLING_PERCENTILE", "TRENDLINE", "SWING_PIVOT"),
        "",
    ),
    "VWV-L01": (
        (),
        ("LEVEL_REGISTRY", "SWING_PIVOT", "RANGE_BOX", "BAR_PRIMITIVES"),
        ("TRENDLINE",),
        "",
    ),
    "VWV-L02": (
        (),
        (*VSA, "LEVEL_REGISTRY", "MULTI_STATE_PLAN", "TRENDLINE", "RULE_SIZE_MODIFIER"),
        (),
        "NO_TRADE live until it passes",
    ),
    "VWV-Y02": ((), VSA, ("SWING_PIVOT",), "feature only, never a trigger"),
    "VWV-Y03": (
        (),
        ("WYCKOFF_STATE", "STATISTICAL_MODEL", "WEIS_WAVE", "SWING_PIVOT"),
        (),
        "filter only",
    ),
    "VWV-S04": (("S4",), VSA, (), ""),
    "VWV-V07": ((), ("BAR_PRIMITIVES", "SWING_PIVOT"), ("RANGE_BOX",), "feature and filter"),
    "VWV-G02": ((), (*VSA, "BARS_SINCE"), (), ""),
    "VWV-Y05": (
        (),
        ("WYCKOFF_STATE", "TEST_BAR", "SIG_BAR"),
        ("ADDS_TO_WINNERS", "MULTI_STATE_PLAN"),
        "",
    ),
    "VWV-Y04": ((), ("WYCKOFF_STATE", "SIG_BAR", "SWING_PIVOT"), ("MULTI_STATE_PLAN",), ""),
    "VWV-X01": ((), ("WYCKOFF_STATE", "SWING_PIVOT", "RANGE_BOX"), ("VSA_EVENT",), ""),
    "CIQ-OSC-01": (("S3",), ("OSCILLATOR", "ADX_ER"), ("MOVING_AVERAGE",), ""),
    "CIQ-OSC-02": (("S4",), ("OSCILLATOR",), (), ""),
    "CIQ-OSC-03": (
        (),
        ("OSCILLATOR", "SWING_PIVOT", "BARS_SINCE"),
        ("ROLLING_PERCENTILE",),
        "",
    ),
    "CIQ-OSC-04": ((), ("OSCILLATOR", "ROLLING_PERCENTILE", "MOVING_AVERAGE"), (), ""),
    "CIQ-EXIT-01": ((), ("OSCILLATOR",), ("SWING_PIVOT",), ""),
    "CIQ-CYC-01": ((), ("CYCLE_ESTIMATOR", "OSCILLATOR", "MOVING_AVERAGE"), (), ""),
    "CIQ-CND-22": (("S4",), (*CND, "BARS_SINCE"), (), ""),
    "CIQ-CND-23": (("S4",), (*CND, "MOVING_AVERAGE"), (), ""),
    "CIQ-CND-25": ((), (*CND, "LEVEL_REGISTRY"), (), "zone proxies, not literal windows"),
    "CIQ-CND-26": ((), (*CND, "OSCILLATOR"), (), ""),
    # wave 7
    "SS-20": ((), ("PNF_RENKO",), ("WYCKOFF_STATE",), "target module"),
    "VWV-G04": (
        ("S4",),
        ("VSA_EVENT", "TEST_BAR", "BAR_PRIMITIVES", "BARS_SINCE"),
        ("RULE_SIZE_MODIFIER",),
        "",
    ),
    "VWV-T03": (
        ("S4",),
        ("MULTI_STATE_PLAN", "VSA_EVENT", "TEST_BAR", "BARS_SINCE"),
        (),
        "canon: Wave D needs a state-machine grammar primitive",
    ),
    "VWV-T04": ((), ("RULE_SIZE_MODIFIER", "VSA_EVENT", "CROSS_LINEAGE_VETO"), (), ""),
    "VWV-Y06": ((), ("WYCKOFF_STATE", "ROM"), ("MULTI_STATE_PLAN", "VSA_EVENT"), "default OFF"),
    "VWV-Y07": ((), ("WYCKOFF_STATE", "PNF_RENKO"), (), "research; no trading rule"),
    "VWV-V01": ((), ("WEIS_WAVE", "SWING_PIVOT"), (), ""),
    "VWV-V06": ((), ("BAR_PRIMITIVES", "BARS_SINCE"), ("ADDS_TO_WINNERS",), ""),
    "CIQ-QNT-01": (("S3",), ("REGIME_PARAM_SETS",), (), ""),
    # wave 8
    "DRV-03": (
        ("D1", "V7", "D4", "S5"),
        ("ROLLING_PERCENTILE", "CROSS_LINEAGE_VETO"),
        ("LONG_SHORT_RATIO",),
        "arm A needs the long/short ratios; arm B uses OI, funding and basis",
    ),
    "DRV-04": (
        ("V7",),
        ("RANGE_BOX", "BREAK_STATE", "RULE_SIZE_MODIFIER", "ROLLING_PERCENTILE"),
        (),
        "",
    ),
    "DRV-05": (("D1", "V7"), ("LONG_SHORT_RATIO", "ROLLING_PERCENTILE", "SWING_PIVOT"), (), ""),
    # wave 9
    "DRV-06": ((), ("FORMULA_UNVERIFIED",), ("TIMEFRAME_OUTSIDE_TV1", "OSCILLATOR"), "BLOCKED"),
    # companions (ALREADY PLANNED rules with their own Lab rows)
    "VWV-E01": ((), ("BAR_PRIMITIVES", "WEIS_WAVE", "BARS_SINCE"), (), ""),
    "SS-10": ((), ("ROUND_NUMBER_GRID",), (), "never an entry signal; bounce test only"),
    "SS-11": (
        ("V1",),
        ("SWING_PIVOT", "LEVEL_REGISTRY", "BREAK_STATE", "FAILED_BREAK", "ROUND_NUMBER_GRID"),
        (),
        "detect and avoid; fade versus follow in T029",
    ),
    "SS-54": ((), ("VOLUME_PROFILE",), (), "levels revisit test"),
}

# --- experiment role per rule (drives the hypothesis template) -----------------------------------

BASELINE = "BASELINE_COMPARATOR"
ENTRY = "ENTRY_RULE"
GATE = "GATE_OR_FILTER"
SIZE = "SIZE_MODIFIER_DOWNWARD"
EXIT = "EXIT_OR_TARGET"
STATE = "STATE_OR_FEATURE"
EXEC = "EXECUTION_MODULE"
RESEARCH = "RESEARCH_EVENT_STUDY"
OVERLAY = "OVERLAY_ON_A_PASSED_PARENT"
BLOCKED = "BLOCKED"

_NON_ENTRY_ROLES: Final[dict[str, str]] = {
    "SS-17": BASELINE,
    "CIQ-MOM-01": BASELINE,
    "CIQ-MOM-02": BASELINE,
    "CIQ-MA-01": BASELINE,
    "CIQ-REG-02": GATE,
    "VWV-G01": GATE,
    "VWV-Y01": STATE,
    "VWV-T01": STATE,
    "VWV-T02": STATE,
    "VWV-V02": EXIT,
    "VWV-V04": EXIT,
    "VWV-V05": EXIT,
    "VWV-M03": GATE,
    "SS-53": EXEC,
    "SS-50": EXIT,
    "CIQ-CND-19": EXIT,
    "CIQ-CND-24": EXIT,
    "SS-09": STATE,
    "SS-13": STATE,
    "SS-14": STATE,
    "VWV-Y02": STATE,
    "VWV-Y03": GATE,
    "VWV-V07": GATE,
    "VWV-G02": GATE,
    "VWV-X01": EXIT,
    "CIQ-EXIT-01": EXIT,
    "CIQ-CYC-01": STATE,
    "SS-20": EXIT,
    "VWV-G04": GATE,
    "VWV-T04": SIZE,
    "VWV-Y07": RESEARCH,
    "VWV-V01": STATE,
    "VWV-V06": OVERLAY,
    "CIQ-QNT-01": OVERLAY,
    "DRV-03": GATE,
    "DRV-04": SIZE,
    "DRV-06": BLOCKED,
    "VWV-E01": STATE,
    "SS-10": STATE,
    "SS-11": GATE,
    "SS-54": STATE,
}


def role_of(rule_id: str) -> str:
    """The experiment role of a canonical rule (ENTRY_RULE unless listed above)."""
    return _NON_ENTRY_ROLES.get(rule_id, ENTRY)


HYPOTHESIS: Final[dict[str, tuple[str, str]]] = {
    BASELINE: (
        (
            "{name}, run exactly as specified on the point-in-time universe, has an out-of-sample "
            "net "
            "expectancy whose 90% lower confidence bound is above 0 R under STRESS costs. "
            "Whatever the "
            "verdict, its out-of-sample series is frozen as a comparator that every later "
            "candidate "
            "must beat with identical stops and exits."
        ),
        "Out-of-sample net expectancy <= 0 R after STRESS costs and funding (no edge after costs).",
    ),
    ENTRY: (
        (
            "Entries of {name} have an out-of-sample net expectancy whose 90% lower confidence "
            "bound "
            "is above 0 R under STRESS costs and funding, and the rule beats every listed "
            "comparator "
            "and twin after the deflated-Sharpe correction over its family ledger."
        ),
        "No such edge: net expectancy <= 0 R, or no better than the comparators and twins.",
    ),
    GATE: (
        (
            "Applying {name} to its consumer rules raises their out-of-sample net expectancy lower "
            "bound with no worse drawdown or CVaR than the ungated consumers, and the gate beats "
            "each of its canon comparators (comparators.rule). It never raises size or opens a "
            "trade."
        ),
        "The gated consumers are no better than the ungated ones or than the canon comparators.",
    ),
    SIZE: (
        (
            "The downward-only size factor of {name} lowers drawdown and CVaR of its consumers "
            "without lowering their out-of-sample lower bound, and beats each of its canon "
            "comparators (comparators.rule). The factor never exceeds 1.0."
        ),
        "The factor is no better than its canon comparators.",
    ),
    EXIT: (
        (
            "On the same fixed entry set, the exit or target of {name} improves the out-of-sample "
            "net expectancy lower bound (or drawdown at equal expectancy) against each of its "
            "canon comparators (comparators.rule) and the parent's own exit. It never widens a "
            "stop."
        ),
        "No improvement over its canon comparators and the parent's own exit.",
    ),
    STATE: (
        (
            "The point-in-time state or feature {name} carries information: out of sample its "
            "events show a lift over the base rate and over its canon comparators "
            "(comparators.rule), and consumers that use it beat their ungated twins. On its own it "
            "never opens a trade."
        ),
        "No lift over the base rate and its canon comparators; consumers do not beat their twins.",
    ),
    EXEC: (
        (
            "The entry-timing variants of {name} improve the fill-adjusted net expectancy of an "
            "already-validated breakout rule against each of its canon comparators "
            "(comparators.rule) with identical stops and exits."
        ),
        "No improvement over its canon comparators after STRESS fills.",
    ),
    RESEARCH: (
        (
            "The descriptive research hypothesis of {name} as written in its definition holds out "
            "of sample. It produces no trading rule by itself."
        ),
        "The research hypothesis does not hold out of sample.",
    ),
    OVERLAY: (
        (
            "Applied to an already-passed parent, {name} beats the unchanged parent on the "
            "out-of-sample lower bound with no worse drawdown or CVaR, and beats each of its canon "
            "comparators (comparators.rule)."
        ),
        "No improvement over the unchanged parent or its canon comparators.",
    ),
    BLOCKED: (
        "No hypothesis of {name} is testable until a verified reference formula exists.",
        "Not applicable while BLOCKED.",
    ),
}

# Rule-specific hypotheses where the canon gives the rule its own test (they replace the role
# template): id -> (H1, H0, source). Every claim is in the cited canon text.
HYPOTHESIS_OVERRIDES: Final[dict[str, tuple[str, str, str]]] = {
    "SS-20": (
        (
            "Stage 1 (study first): the point-and-figure and renko congestion-count targets of "
            "{name} are reached more often out of sample than random placebo targets at the same "
            "distance distribution. Only after that study passes, as targets on the same entries, "
            "they beat the scaled range-height projection and fixed 2R and 3R exits. Until the "
            "study passes the counts never enter reward-to-risk checks, sizing, plan targets or "
            "exits (no COUNT_MET exit)."
        ),
        (
            "The count targets are no better than placebo targets at the same distances; the "
            "counts then stay out of every exit, target and size."
        ),
        (
            "canon SS-20 comparators and definition.rule ('Counts never enter reward-to-risk "
            "checks, sizing, plan targets or exits (no COUNT_MET exit) until the study passes')"
        ),
    ),
    "VWV-V06": (
        (
            "First the feature test: out of sample, forward returns after FT_NO (demand dominant) "
            "exceed those after FT_YES (a warning) in an up context (mirror for down contexts). "
            "Then, only after a base entry has passed, the optional add-on to winners of {name} "
            "beats the no-add parent without worse CVaR, under the BATCH-1 T162c constraints "
            "(whole position in profit, Risk Engine re-approval of the whole position, "
            "tighten-only stops, never on a losing position)."
        ),
        (
            "FT_YES and FT_NO forward returns do not differ out of sample; or the add-on does not "
            "beat the no-add parent without worse CVaR."
        ),
        (
            "canon VWV-V06 comparators ('FT_YES vs FT_NO forward returns first'; 'the add-on must "
            "beat the no-add parent without worse CVaR') and definition.follow_through and add_on"
        ),
    ),
    "CIQ-QNT-01": (
        (
            "Regime-selected parameter sets of {name} (at most 3, pre-registered from the passed "
            "parent's stable region; a fixed lookup from the stored RegimeState fitted on TRAIN "
            "only) give a higher out-of-sample expectancy lower bound and no worse drawdown or "
            "CVaR (LR-24 margin 0.10) than the parent's single best global parameter set on the "
            "same concatenated walk-forward OOS results net of costs; every menu x regime cell "
            "counts as a trial (DSR >= 0.95, PBO <= 0.20)."
        ),
        (
            "No higher expectancy lower bound than the parent's single best global set, or a worse "
            "drawdown or CVaR."
        ),
        "canon CIQ-QNT-01 definition.rule and comparators",
    ),
    "VWV-Y07": (
        (
            "Descriptive research: Spearman rho(effect, cause) > 0 out of sample for {name}, with "
            "a block-bootstrap CI and walk-forward sign stability, controlling for Hgt/ATR, the "
            "volatility regime and the BTC trend. It produces no trading rule by itself."
        ),
        "rho <= 0: cause-based target sizing is then REJECTED, as the canon says.",
        "canon VWV-Y07 definition.hypothesis and consequence; comparators",
    ),
}

# Phrases a role template must not assert unless the rule's canon text contains them (checked by
# check_drafts.py): phrase in the hypothesis -> pattern the canon rule text must match.
HYPOTHESIS_CLAIMS: Final[dict[str, str]] = {
    "LR-24": r"LR-24",
    "ATR trail": r"ATR[_ ]TRAIL|ATR trail",
    "random veto": r"(?i)random veto|RANDOM_VETO",
    "NEXT_OPEN": r"NEXT_OPEN|next-open",
    "placebo": r"(?i)placebo",
    "FT_YES": r"FT_YES",
    "Spearman": r"Spearman",
}

# --- wave 7 parents and other rule-specific preconditions -----------------------------------------

EXTRA_PRECONDITIONS: Final[dict[str, tuple[str, ...]]] = {
    "SS-17": (
        (
            "ARM-GATE: the T162c add-to-winners arm runs only after a T162 variant passes "
            "LAB_to_PAPER (CANON.md testing order, fourth note; RX-04)."
        ),
        (
            "GOLDEN: T162 is the first golden family of the Phase 12 acceptance (P12 BT13 "
            "hand-computed "
            "golden; BT16 item 1)."
        ),
    ),
    "SS-20": ("PARENT: a T165 chart-pattern rule has passed (it is their target module).",),
    "VWV-G04": ("PARENT: its VWV triggers (VWV-S03, S07, S01, B01) exist and have passed.",),
    "VWV-T03": ("PARENT: the template's steps (VWV-C01, C02, S03, W01, W02) have passed.",),
    "VWV-T04": (
        "PARENT: validated VWV signals exist and the consumers are validated non-VWV plans.",
    ),
    "VWV-Y06": ("PARENT: the VWV-Y01 engine and VWV-T02 RoM have passed their tests.",),
    "VWV-Y07": ("PARENT: the VWV-Y01 entries have run (canon: after the entries).",),
    "VWV-V01": ("PARENT: the feature test runs first (canon: secondary).",),
    "VWV-V06": ("PARENT: a base entry has passed; the add-on runs under the T162c constraints.",),
    "CIQ-QNT-01": ("PARENT: a parent strategy (first a T162 variant) has passed LAB_to_PAPER.",),
    "CIQ-CND-14": ("ORDER: bearish signals run first as exit overlays on a baseline long rule.",),
    "CIQ-CND-17": ("ORDER: bearish signals run first as exit overlays on a baseline long rule.",),
    "VWV-L02": ("LIVE: NO_TRADE live until it passes (grade G3 x0.25 in the Lab only).",),
}

# --- structured grids for wave 1 (values copied from the canon arm settings) ----------------------

STRUCTURED_GRIDS: Final[dict[str, dict[str, object]]] = {
    "SS-17": {
        "source": "canon.json SS-17 arms 'T162a Turtle System 1' and 'T162b Turtle System 2'",
        "quotes": [
            "grid N 15/20/25/30, X 7/10/15, m 1.5/2/2.5/3; 4h and 1d (1h cost stress)",
            (
                "N=55, X=20 (classic exit; the thesis's printed exit is an error), m=2; grid "
                "45/55/65, 15/20/25"
            ),
        ],
        "T162a": {
            "N_entry_bars": [15, 20, 25, 30],
            "X_exit_bars": [7, 10, 15],
            "m_stop_atr20": ["1.5", "2", "2.5", "3"],
            "default": {"N_entry_bars": 20, "X_exit_bars": 10, "m_stop_atr20": "2"},
            "timeframes": ["4h", "1d"],
            "stress_timeframe": "1h (cost-stress arm)",
            "grid_points_per_timeframe": 48,
        },
        "T162b": {
            "N_entry_bars": [45, 55, 65],
            "X_exit_bars": [15, 20, 25],
            "m_stop_atr20": ["2"],
            "default": {"N_entry_bars": 55, "X_exit_bars": 20, "m_stop_atr20": "2"},
            "grid_points_per_timeframe": 9,
        },
    },
    "CIQ-MOM-01": {
        "source": "canon.json CIQ-MOM-01 arms; CANON E5",
        "quotes": [
            "n in {14, 28, 56, 112}",
            "sign(r_28d)",
            "sign of 20- and 60-bar returns",
            "(4h: the same horizons in 4h bars)",
        ],
        "ensemble_lookbacks_daily_bars": [14, 28, 56, 112],
        "comparator_arms": ["sign(r_28d)", "equal-weight sign of the 20- and 60-bar return"],
        "note": "the 4h variant uses the same horizons in 4h bars",
    },
    "CIQ-MOM-02": {
        "source": "canon.json CIQ-MOM-02 arms; CANON E10",
        "quotes": [
            "n = 20 daily bars (Grobys et al. SMA20)",
            "n in {50, 100, 200}",
            "1d C > SMA200 (SMA280 as the 1.4x calendar translation)",
        ],
        "default_sma_daily_bars": 20,
        "lookback_arms_daily_bars": [50, 100, 200],
        "sma200_side_arm": "1d C > SMA200 (SMA280 as the 1.4x calendar translation)",
    },
    "CIQ-MA-01": {
        "source": "canon.json CIQ-MA-01 definition.rule (SINGLE arms, the DOUBLE separation "
        "threshold, TRIPLE 4/9/18) and arm '1d grid' (B4-R28)",
        "quotes": [
            "(5,20), (10,40), (10,50), (20,50), (50,200), translations (7,28), (14,56), (70,280)",
            "acting only when |MA_s - MA_l| > 0.1 ATR (search 0-0.5)",
            "arm: MA_n rising; neutral-band arm: no signal while C is between MA(H) and MA(L)",
            "TRIPLE 4/9/18",
        ],
        "daily_pairs": {
            "values": [
                [5, 20],
                [10, 40],
                [10, 50],
                [20, 50],
                [50, 200],
                [7, 28],
                [14, 56],
                [70, 280],
            ],
            "source": "arm '1d grid' (B4-R28)",
        },
        "double_cross_min_separation_atr": {
            "default": "0.1",
            "search_from": "0",
            "search_to": "0.5",
            "source": "definition.rule DOUBLE: a sign change of MA_s - MA_l acts only when "
            "|MA_s - MA_l| exceeds it",
        },
        "single_arms": {
            "values": [
                "MA_n rising",
                "neutral band: no signal while C is between MA(H) and MA(L)",
            ],
            "source": "definition.rule SINGLE (the neutral band is a SINGLE-rule arm with no "
            "numeric width)",
        },
        "triple": {"lengths": [4, 9, 18], "source": "definition.rule TRIPLE 4/9/18"},
    },
}

# --- shared blocks (cited; the human-owned keys are cited, never set) -----------------------------

HARNESS_FREEZE: Final = (
    "CIQ-VAL-01..09, SS-01, SS-03, SS-04, SS-08, SS-22, VWV-P01, VWV-P02, VWV-P04, VWV-M01, "
    "VWV-M02, CIQ-CND-00, CIQ-IND-00, CIQ-REG-01, CIQ-REG-03, DRV-01, DRV-07"
)

LAB_GATE_KEYS: Final[dict[str, str]] = {
    "promo.lab.min_trades": "200",
    "promo.lab.min_n_eff": "150",
    "promo.lab.min_days": "365",
    "promo.lab.min_regimes": "3",
    "promo.lab.min_symbols": "5",
    "promo.lab.min_symbols_small_family": "3",
    "promo.lab.oos_lcb_min_R": "0 (at 1x and 2x costs)",
    "promo.lab.wf_positive_fraction": "0.6",
    "promo.lab.wf_degradation": "0.5",
    "promo.lab.param_stability": "0.6",
    "promo.lab.dsr_family": "0.95",
    "promo.lab.dsr_global": "0.50",
    "promo.lab.pbo_max": "0.20 (never read alone; NO_EDGE if CASH is in-sample best in >= 50%)",
    "promo.lab.mc_dd_p95_max": "0.30, bound by the user's own drawdown limit (Q13)",
    "promo.lab.mc_p_mean_le0_max": "0.10",
    "promo.lab.baseline_p_max": "0.05 (matched random entries, 1,000 draws)",
    "promo.lab.concentration_symbol": "0.20",
    "promo.lab.concentration_day": "0.25",
    "promo.lab.concentration_regime": "0.60",
    "promo.lab.year_positive_fraction": "0.6",
    "promo.lab.gross_over_stress_cost_min": "1.5",
    "promo.lab.crash_days_hash": "frozen in BT13 before any candidate runs",
}

FM2_RULES: Final = (
    (
        "Every gate uses STRESS fills: 2x (half-spread + slippage + impact + latency drift), fees "
        "x1, "
        "funding x1, p99 latency, worse-of fills, maker fills by trade-through only, adverse "
        "funding "
        "within +/-15 s (P12 4.4; Q10)."
    ),
    (
        "COST_FRAGILE (BASE positive, STRESS LCB < 0) fails; so does a gross edge below 1.5x the "
        "STRESS round-trip cost."
    ),
    (
        "LATENCY_FRAGILE: net edge at 0.51 s below 50% of the edge at 0 s; LATENCY_SENSITIVE: "
        "expectancy drops > 50% with one extra bar of delay (needs T1 evidence). Every report "
        "carries "
        "the latency curve at {0, 0.005, 0.30, 0.51, 1, 5, 60} s."
    ),
    (
        "Never filled at the decision price; never on a bar with trades = 0, after the delist "
        "time or "
        "before onboardDate; a fill above 10% of that minute's quote volume is LOW_LIQUIDITY at "
        "STRESS."
    ),
    (
        "A liquidation loses the whole isolated margin and marks the run LIQUIDATION_PATH (fails "
        "every "
        "gate)."
    ),
)

CRASH_SUITE: Final = (
    "mandatory: 2020-03-12/13, 2021-05-19, 2025-10-10/11 (P12 4.5)",
    "added (Q17): 2021-12-04, 2022-05-09..12, 2022-06-13, 2022-11-08..10, 2024-08-05",
    (
        "plus the top 10 days by |BTC 1d return| and by the cross-sectional median alt return, "
        "chosen "
        "and hashed in BT13 before any candidate runs"
    ),
    (
        "2025-10-10/11 lies inside the final holdout, so it is replayed only at holdout time "
        "(CANON "
        "E8)"
    ),
    "pass: no LIQUIDATION_PATH, loss within the daily latch and the drawdown trip, trips acting",
)

CROSS_VENUE: Final[dict[str, object]] = {
    "source": "P12 AMENDMENT 1 (2026-10-16 cross-venue confirmation); P10 AMENDMENT 2; KR plan "
    "BT-16 amendment (four venues; Kraken never confirms alone); readme rows :154 and :174",
    "venues": [
        {"venue": "BYBIT", "segment": "BYBIT_LINEAR", "history": "/data/archive/bybit (router)"},
        {"venue": "OKX", "segment": "OKX_SWAP", "history": "/data/archive/okx (router)"},
        {
            "venue": "KRAKEN",
            "segment": "KRAKEN_PF",
            "history": "Kraken archive (KR plan)",
            "rule": "a follower venue: never confirms alone",
        },
    ],
    "method": "re-run with the same rules and each venue's own costs on the same coins",
    "verdicts": {
        "CONFIRMED": "passes on Binance and on at least one other venue (Kraken not alone): live "
        "probation at half size",
        "BINANCE_ONLY": "twice the minimum trade count, a deflated-Sharpe threshold one step "
        "higher and a quarter size at probation, unless a documented Binance-specific mechanism "
        "explains it",
        "OTHER_VENUE_CANDIDATE": "fails on Binance but passes elsewhere: kept; promotable with "
        "venue_scope = the venues where it passed",
    },
    "never": "the other venues' history never feeds a trade decision directly",
}

ROUTE_AFTER_GATES: Final = (
    "P12 AMENDMENT 1 (the user, 2026-10-15): a candidate that passes the Phase 12 backtest gates "
    "may trade LIVE from the first day at PROBATION size (m_state 0.5); one that fails stays in "
    "shadow; shadow and paper run in parallel as comparison data, never as a gate in front of GO "
    "LIVE. It still trades only while armed by the brains (P4 AMENDMENT 3, "
    "RISK.NO_BRAIN_AUTHORITY), "
    "only on products the user has switched ON (futures by default, FV-L1), only for the products "
    "it was tested on (FV 8.3 product_scope), and never with more capital than its CAPACITY."
)

SUPERSEDED_GATE_TEXT: Final = (
    "The canon shared gate ends with 'then PAPER as a Challenger; no live trade before M77'. P12 "
    "AMENDMENT 1 (live from the first day at probation) supersedes the paper step as a gate; the "
    "M§77 GO LIVE confirmation itself is unchanged."
)

CAPACITY: Final = (
    "Report-only: net edge re-run at increasing position sizes with the depth- and volume-based "
    "slippage model; the capital at which the edge falls below costs is stored with the promotion "
    "record; no strategy is ever given more (P12 AMENDMENT 1, 2026-10-16)."
)

LABELS_ALWAYS: Final = (
    "HYPOTHETICAL",
    "ASSUMES_ARMING (LAB_ASSUMED_ARMED in BACKTEST and SIMULATION only; H-5, Q7)",
    "LIQUIDITY_PROXY (no book history before 2023; stressed 2x; Q6)",
    "FILTERS_CURRENT (before our own daily exchangeInfo snapshots)",
    "VIRTUAL_WALLET (COIN-M in BACKTEST; Q16)",
    "APPROX (T0 trailing stops, mark-open funding, delivery settlement)",
    "UNCALIBRATED (cost and latency models until calibrated; gates use STRESS)",
    "SURVIVORSHIP_RISK when the monthly coverage gap exceeds 2% (BT6)",
)

RISK_ALWAYS: Final = (
    (
        "Sizing only through the Phase 4 chain: Mode R at lab.ref_risk_fraction 0.005 per symbol "
        "book, Mode B under the user's limit set from paper.starting_equity_usd 10000 (P12 BT12)."
    ),
    (
        "Exchange-side STOP_MARKET on MARK on every trade, never widened (M§24); INV_NO_MARTINGALE "
        "refuses averaging down (M§26; RX-03); a reversal is flatten then a new plan (RX-07)."
    ),
    (
        "No rule creates, changes or loosens a user-owned limit; promo.* and risk.limits.* are "
        "class H "
        "and human-owned (P12 S7)."
    ),
)

PRODUCT_EXCLUSIONS: Final = (
    {
        "products": "QUARTERLY_DELIVERY, COIN_M_DELIVERY (dated futures)",
        "reason": "DRAFT DEFAULT: the same underlyings as the perpetuals (no independent "
        "evidence); expiry and basis convergence change the cost model; a dated-futures scope "
        "needs its own registration (FV 8.3 product_scope).",
    },
    {
        "products": "TRADIFI_PERPETUAL (Binance) and every TradFi or pre-market perpetual",
        "reason": "DRAFT DEFAULT: the canon rules are specified for 24/7 crypto perpetuals; "
        "session breaks change the gap and candle conventions (CIQ-CND-08, VWV-T01 gaps); a "
        "TradFi arm needs its own registration. Binance TradFi stays ON for trading as decided; "
        "Bybit/OKX/Kraken TradFi stay OFF (Q-FV-3).",
    },
    {
        "products": "spot, margin, options, events, exchange spreads, convert (all venues)",
        "reason": "built but OFF by default (readme 2026-10-23; FV-L1); a lineage passes only for "
        "the products it was tested on (FV 8.3), so a non-futures scope needs its own registration "
        "after he switches that product ON.",
    },
)

FAMILY_COMPARATOR_KEY: Final[dict[str, str]] = {
    "swing-structure": "pattern comparators (SS)",
    "volume-wyckoff-vsa": "volume twins and placebos (VWV)",
}

RELATED_LINEAGES: Final[dict[str, str]] = {
    "SS-17": "P10 OP12 RULE_CATALOGUE v1 lineage buc01_turtle20 (card BUC-01, SIMULATION): the "
    "same rule; count its trials once in T162",
    "SS-24": "P10 OP12 lineage crp4_range_revert (= SL-C5, P12 BT16 item 6) has the same entry "
    "zone, stop, target and regime defaults (e 0.15 of the width, stop 0.5 ATR beyond the edge, "
    "target mid, ADX < 20, ER <= 0.15): count the shared trials once (lead to decide the ledger)",
    "DRV-03": "P10 OP12 lineage b4r24_crowding (card B4-R24, DATA flag): the same rule",
}
