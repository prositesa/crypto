"""Cards from batches 1, 3 and 4 (this family's source batches) that belong to another family."""
from common import CARDS

SWING = "swing-structure"
PATTERNS = "chart-patterns (or swing-structure if the integrator merges them)"
VOLUME = "volume-vsa-wyckoff"
OI = "open-interest-positioning-derivatives"
RISK = "risk-execution"
DATA = "data-quality-infra"
LEVELS = "levels-support-resistance (or swing-structure)"

_M = [
    # batch 1
    ("ratia-10", RISK, "Adding every bar with no stop: an M§26 negative test for the Risk Engine (RK-54/55)."),
    ("ratia-11", RISK, "ATR-scaled stops are an execution/stop rule (T006, LR 6.1 atr_stop)."),
    ("ratia-21", RISK, "Single-narrative token collapse is a cluster-cap and universe risk lesson."),
    ("ratia-23", DATA, "Streaming raw trade tapes on the router is an infrastructure rule (LR-19)."),
    ("BUC-07", RISK, "Sizing from drawdown in R belongs to Phase 4 sizing (T139, T081)."),
    ("BUC-09", RISK, "Size to the stop and the inverse-contract formula belong to Phase 4 sizing."),
    ("BUC-15", RISK, "Martingale zone recovery: an M§26 rejection and Phase 4 negative test."),
    ("BUC-16", RISK, "Martingale arithmetic: a Phase 4 negative test case."),
    ("BUC-17", RISK, "Constant-value DCA grid: averaging down, rejected under M§26."),
    ("BUC-18", RISK, "Worst-case inventory arithmetic is a risk lesson."),
    ("BUC-40", DATA, "Speed on 1-3 minute charts: infrastructure (TRIAGE speed section)."),
    # batch 3
    ("NIS-C05", LEVELS, "Close-based level states (test, break, failed break, valid break) are the levels engine (MI-DET02)."),
    ("NIS-C08", LEVELS, "Level memory, cluster strength and the convergence count are the level registry (proposed MI-F16, T059)."),
    ("NIS-D08", LEVELS, "Tweezers reduce to the T029 equal-high/low flag; used here only as a booster stratum."),
    ("NIS-T07", PATTERNS, "Three mountains / three Buddha / double top are H&S and double tops (T165 = TB4-a ledger)."),
    ("NIS-T08", PATTERNS, "Three rivers / inverted Buddha / double bottom (T165 ledger)."),
    ("NIS-X01", LEVELS, "Change of polarity (reclaim_rej; SUPPORT_RECLAIM / RESISTANCE_REJECTION)."),
    ("NIS-X02", LEVELS, "Springs, upthrusts and failed new extremes (T029, sweep_rev, failed_brk)."),
    ("NIS-X03", LEVELS, "Breakout validity and failed-pattern breakouts (MI-DET02, FAILED_BREAKOUT)."),
    ("NIS-X04", SWING, "Trend lines through shadow extremes (causal lines; the T165 / TB4-a line tests)."),
    ("NIS-X05", SWING, "Fibonacci retracements: one counted slot in the level-convergence ablation."),
    ("NIS-X10", LEVELS, "Round-number distance (T031, B4-R10 grid)."),
    ("NIS-V01", VOLUME, "Relative volume and candle volume profiles (MI-F02, T008 hour-of-week profile)."),
    ("NIS-V03", VOLUME, "High-volume doji or spinning top is effort versus result (T058)."),
    ("NIS-V04", VOLUME, "Volume on breakouts and windows (MI-DET02 volume ratio, brk_vol)."),
    ("NIS-M01", PATTERNS, "Box breakout with a measured target (T165; ledger shared with T162)."),
    ("NIS-M02", PATTERNS, "Swing target, next leg at least the first (T165)."),
    ("NIS-M03", PATTERNS, "Flags and pennants with Nison's conservative target (T165)."),
    ("NIS-M04", PATTERNS, "Ascending and descending triangles (T165)."),
    # batch 4
    ("B4-R01", SWING, "Causal swing-pivot engine (merges with WYK-F01, W5-P01, B8-R01)."),
    ("B4-R02", SWING, "Breakout-filter grammar BREAK_UP / BREAK_DOWN / FAILED_BREAK (same convention as B8-R03)."),
    ("B4-R03", VOLUME, "Relative volume, taker share, leg volume (T058/T068, WYK-F02/F03)."),
    ("B4-R04", OI, "Open-interest units, as-of joins and exclusions."),
    ("B4-R05", SWING, "Pivot-based trend state per degree; registered here as arm A4 of CIQ-REG-03."),
    ("B4-R06", SWING, "Two-degree pullback entry on confirmed swings (an entry overlay counted in L-T162)."),
    ("B4-R07", PATTERNS, "Dow failure swings and double tops/bottoms."),
    ("B4-R08", LEVELS, "False-breakout and stop-run flags (T029, T031)."),
    ("B4-R09", LEVELS, "Support/resistance registry and role-reversal retest (T083)."),
    ("B4-R10", LEVELS, "Round-number grid for stops and limits (T031)."),
    ("B4-R11", SWING, "Causal trendlines, bounce entry, break exit, fan."),
    ("B4-R12", SWING, "Trend channels: take-profit line, acceleration, shortfall."),
    ("B4-R13", SWING, "Retracement-zone pullback with confluence."),
    ("B4-R14", SWING, "Speed lines, Fibonacci fans and Gann angles (REJECT)."),
    ("B4-R17", PATTERNS, "Head and shoulders."),
    ("B4-R18", PATTERNS, "Rectangle, triple top/bottom; its range-fade branch counts in L-T069 and its breakout branch in L-T162."),
    ("B4-R19", PATTERNS, "Triangles, wedges, broadening top."),
    ("B4-R20", PATTERNS, "Flags and pennants (counted in L-T162 per BATCH-4)."),
    ("B4-R21", PATTERNS, "Measured move AB=CD."),
    ("B4-R22", VOLUME, "Volume confirmation, divergence and CVD (T058, T068)."),
    ("B4-R23", OI, "Price/open-interest quadrants (T068)."),
    ("B4-R24", OI, "Open-interest and basis crowding gate."),
    ("B4-R25", OI, "OI build-up grading of breakouts."),
    ("B4-R26", VOLUME, "Blowoff and selling-climax flag (T011, T056, T058)."),
    ("B4-R27", OI, "Positioning contrarian with an OI filter."),
    ("B4-R38", PATTERNS, "Point and figure engine (a T162-family variant per BATCH-4; must beat Donchian)."),
    ("B4-R40", SWING, "Elliott waves and Fibonacci ratio targets (REJECT as an input)."),
    ("B4-R42", RISK, "Money management mapped onto the Risk Engine."),
    ("B4-R43", RISK, "Breakout entry tranches (an execution study)."),
    ("B4-R47", OI, "Demand Index and Herrick Payoff Index (T068 family, blocked until verified formulas exist)."),
    ("B4-R49", LEVELS, "Market Profile features (T083)."),
    ("B4-R51", OI, "Liquidity gate, continuous series, roll masking and basis (data and derivatives)."),
    ("MUR1-07", RISK, "News is context, never a trigger (event windows, T008, T013)."),
    ("MUR1-08", RISK, "Under leverage you can be right on direction and still lose."),
    ("MUR1-36", SWING, "Dow theory 'caught 68% of moves' (REJECT as a prior)."),
    ("M2-17", SWING, "45-degree lines, the number three and internal trendlines (REJECT)."),
    ("M2-36", PATTERNS, "What every pattern detector must output."),
    ("M2-50", PATTERNS, "Head and shoulders is not 'the most reliable' pattern (REJECT)."),
    ("M2-55", PATTERNS, "No trigger on a 'potential' pattern."),
    ("M2-75", SWING, "A trendline break means exit, not reverse."),
    ("MUR3-036", OI, "'Side with the commercials' has no Binance equivalent (REJECT)."),
    ("MUR3-048", SWING, "Log price for long-span trendlines, channels and targets."),
    ("M4-054", PATTERNS, "Six point-and-figure chart wins are not evidence (REJECT)."),
    ("B4P5-16", SWING, "Elliott may never be the sole basis of a plan."),
    ("B4P5-53", RISK, "Murphy's money-management structure is right; his numbers are not."),
    ("B4P5-59", RISK, "Never add size after an equity dip (REJECT)."),
    ("M6-74", RISK, "No single-order stop-and-reverse (execution)."),
]

MOVED = []
for cid, fam, why in _M:
    b, c = CARDS[cid]
    MOVED.append({"id": cid, "batch": b, "pages": c["source"].get("pages", ""), "batch_verdict": c["verdict"],
                  "title": c["title"], "to_family": fam, "reason": why})
