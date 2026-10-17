# Moved rules and the conflict register for the volume-wyckoff-vsa merge (scratch).
from build_common import S

SS = 'swing-structure'
CIQ = 'candles-indicators-quant'


def M(cid, to, home, reason, used_here='', primary=True, batch=None, pages=None, verdict=None, agreed=''):
    d = S(cid, 'moved', batch=batch, pages=pages, verdict=verdict)
    d.pop('role', None)
    d.update({'to_family': to, 'home': home, 'reason': reason, 'primary': primary})
    if used_here:
        d['used_here_by'] = used_here
    if agreed:
        d['other_family_record'] = agreed
    return d


MOVED = [
    # ---- risk-execution (no consolidation on disk yet)
    M('VSA-K01', 'risk-execution', 'T023, M§24, M§26, WYK-G04 rr_min [1.0-3.0], T162c', 'stops, size from the stop, net R:R floor, bounded partials and adds are generic risk machinery; the book 2.5% is never a default', 'each VWV rule keeps its own stop anchor (last point of supply/demand, behind the structure)'),
    M('W6-X01', 'risk-execution', 'VSA-K01, T031', 'stop under the last reaction low; the round-number nudge must clear the measured stop cluster just beyond the round number (Osler 2003), or not be applied', 'VWV stop anchors', agreed='swing-structure also routes it to risk-execution'),
    M('W6-X02', 'risk-execution', 'VSA-M01 entry part, LP labels', 'entries at pre-set levels, no chasing, time stops and exits', 'VWV-M01 (no-chase check) and VWV-X01 (time-stop arms)', agreed='swing-structure also routes it to risk-execution'),
    M('W6-X05', 'risk-execution', 'T162c, M§26, RK-54/55', 'adds only as plan steps to winners after the parent passes; scale-outs; never average down'),
    M('WYK-X01', 'risk-execution', 'M§24, T031, T006', 'stop where the scenario fails; exchange-side STOP_MARKET sent on fill; tighten-only', 'stop tables of VWV-S01, S07, B01, Y04, Y05'),
    M('WYK-G04', 'risk-execution', 'Phase 4 sizing, RK-L01 (user-owned), net R:R floor', 'size = risk budget / stop distance under the user limits; the book 1% can only lower risk'),
    M('H2-K01', 'risk-execution', 'Phase 4', 'the book 2.5% and 3% are not our numbers'),
    M('W5P2-106', 'risk-execution', 'WYK-X01', 'stops go behind the structure that invalidates the setup', agreed='swing-structure also routes it to risk-execution'),
    M('W5P3-12', 'risk-execution', 'tighten-only policy', 'when in doubt tighten the stop rather than exit on noise'),
    # ---- events and data
    M('VSA-N01', 'events-data (T008 owner)', 'T008 m_event, PLAN R5, M§74', 'news is never a trigger; stand aside around FOMC (CPI/payrolls after Q14); seasonal spikes are normalised by VWV-P01, not climaxes', 'event-window tags on VWV-C01/C02/W04/S05 for the climax-on-news study'),
    M('W6-X03', 'events-data (T008 owner)', 'T008 m_event', 'trap-risk context (funding windows, weekends, burst into new highs); reduce-only'),
    # ---- cross-asset
    M('VSA-X02', 'cross-asset', 'T007, T032 (CIQ-REG-05 cites it as a shared reference)', 'relative strength against BTC and the cause filter (counted variant)', 'VWV-G04 item L11'),
    M('W6-F12', 'cross-asset', 'T007, T032 (CIQ-REG-05 shared reference)', 'strength against the parent (BTC); down-swing resistance DR as a counted variant; SURVIVORSHIP_RISK'),
    M('W5-R18', 'cross-asset', 'T007 veto, T032', 'leader wave context: run VWV-V02 on BTC, ETH and a leader index as a downward-only veto after a random-veto test', 'VWV-V02 on leaders'),
    # ---- order flow and derivatives
    M('VSA-X04', 'orderflow-derivatives', 'T017, T020, B4-R24', 'crowding proxy from funding and long/short ratios (Tier 2 recorded data)'),
    M('W6-F09', 'orderflow-derivatives', 'T011, T068, D19', 'per-bar delta-OI, liquidation notional, taker share and related-contract checks (Tier 2)', 'VWV-P04 labels FORCED_UNKNOWN and the delta-OI split'),
    M('W5-R19', 'orderflow-derivatives', 'T068, MI-F08', 'net taker flow per wave; redundancy check against T058/T036/T068 first', 'wave aggregation from VWV-P02'),
    M('WMD1-SD-02', 'orderflow-derivatives', 'T011, T068', 'initiative and forced flow: taker-buy volume and liquidation prints', 'VWV-P04 labels'),
    # ---- swing-structure (consolidation on disk; ids from swing-structure.json)
    M('W5-P03', SS, 'SS-22 point-in-time range / rectangle / box object', 'one range implementation under one owner; swing-structure uses the same frozen W5-P03 defaults', 'VWV-S01 SPR_RANGE, VWV-S02, VWV-W01 P_RANGE, VWV-B01, VWV-E01 location, VWV-L01 (all with the W5-P03 defaults frozen)', agreed='SS-22 primary'),
    M('W5P1-07', SS, 'SS-22', 'trades cluster at range edges; a breach is judged by follow-through', agreed='SS-22 source'),
    M('W5P1-13', SS, 'SS-22', 'three ways a trading range ends', agreed='SS-22 source'),
    M('VSA-X03', SS, 'SS-20 P&F and renko congestion-count targets', 'one P&F count study; swing-structure resolved it the same way (LAB, lowest priority, no use before measured; its conflict C8)', 'VWV-B01 and VWV-Y05 target arms', agreed='SS-20 primary'),
    M('WYK-X03', SS, 'SS-20', 'Wyckoff pre-registered count variant (box 1%, reversal 3, multiplier 3; count from the LPS)', 'VWV-Y07 uses N_col as a cause metric', agreed='SS-20 primary'),
    M('W5-R20', SS, 'SS-20', 'Weis P&F and renko counts with the no-use-before-measured restriction', agreed='SS-20 primary'),
    M('WMD1-PF-02', SS, 'SS-20', 'count endpoints; the AAPL example was drawn after both targets were passed', batch=7, pages='p.57-59', verdict='LAB'),
    M('W6A-033', SS, 'SS-20', 'Williams mentions a base count but gives no method', batch=6, pages='pp.27, 74', verdict='KO'),
    M('WYK-F01', SS, 'SS-01 causal swing-pivot engine', 'ATR zigzag swing segmentation with confirmation timestamps', 'strength score and SOT in VWV-V01; the zigzag as the VWV-P02 segmentation variant', agreed='SS-01 and SS-02 sources'),
    M('W6-F04', f'{SS} (SS-02) or {CIQ} (CIQ-REG-03): trend-state owner still open', 'one shared trend state', 'the trend definition decides which trades happen; one shared definition', 'measurement helpers (BigAdvUp/Dn, FNG 100) in VWV-P01; robustness arm in VWV-G01', agreed='SS-02 part (Williams swing trend definition)'),
    M('B8-P03-83', SS, 'SS-03 close-confirmed breakout convention', 'heavy breakout volume is not a universal confirmation (breakout policy knowledge)', 'VWV-B01 LOWVOL_BREAK pair', agreed='SS-03 source'),
    M('W5P2-36', SS, 'SS-03', 'lack of follow-through is the common core of springs, upthrusts and SOT', 'VWV-S01, W01, V01', agreed='SS-03 source'),
    M('W5P1-14', SS, 'SS-03', 'never trade a bare line or level break; require follow-through', agreed='SS-03 source'),
    M('W7P2-05', SS, 'SS-03 (risk-execution T031 for own-order hygiene)', 'our own breakout entries and obvious stops are the liquidity others take', agreed='SS-03 source'),
    M('W5P1-09', SS, 'SS-04 structure-object discipline (also merged in CIQ-VAL-01)', 'point-in-time, versioned structure objects', 'VWV-M01 event records', agreed='SS-04 source; CIQ-VAL-01 merged'),
    M('W6P2-48', SS, 'SS-07 structure-trade exit template', 'brains state triggers and invalidations; targets are soft fields', 'VWV-X01 plan rule', agreed='SS-07 part'),
    M('WMD1-PF-03', SS, 'SS-16 geometric lore (REJECT)', 'targets are met because algorithms share premises: rejected', 'VWV-K01 never-cite list', agreed='SS-16 source'),
    M('W5P1-32', SS, 'SS-40 triangles (apex)', 'an apex shows balance, not direction', agreed='SS-40 part'),
    M('W5P1-36', SS, 'SS-40 triangles (apex)', 'the SLB apex long: one chart', agreed='SS-40 part'),
    M('WYK-F08', f'{SS} (levels)', 'SS-54 / T083', 'volume profile and VWAP levels', 'VWV-B01 confluence arm', agreed='SS-54 source'),
    M('W5-R17', f'{SS} (levels)', 'SS-09 level registry (T083/T029)', 'axis, crisscross, ice-line and vertical-zone level types', 'VWV-S01/W01 location features', agreed='SS-09 source'),
    M('W6-F07', f'{SS} (levels)', 'SS-09 (old ranges, zone strength)', 'high-volume zones, old ranges, volume-at-price', 'the forward-safe DEMAND/SUPPLY zone tag is defined in VWV-S07', agreed='SS-09 part'),
    M('W5P3-11', f'{SS} (levels)', 'SS-10 round-number grid', 'orders cluster at the prior close, round numbers and session extremes', agreed='SS-10 source'),
    M('VSA-L02', f'{SS} (levels)', 'SS-10', 'the round-number part only (Dayton anchoring)', 'trigger numbers and the counter-trend gate stay in VWV-L02', primary=False, agreed='SS-10 part; SS also moved the rest to this family'),
    M('B4-R08', f'{SS} (traps)', 'SS-11 trap flags (T029, T031)', 'false-breakout and stop-run flags used to avoid traps', 'the Murphy bull-trap arm of VWV-W01; failed-break input to VWV-S02', agreed='SS-11 source'),
    M('NIS-X02', f'{SS} (traps)', 'SS-11', 'the T029 sweep_rev / failed_brk flag half only', 'its entries and volume arm stay in VWV-S01 and VWV-W01', primary=False, agreed='SS-11 part'),
    M('VSA-G03', f'{SS} (lines and channels)', 'SS-14 channels (Tier 3 placebo screen)', 'Wyckoff trend channel, quadrants and zones; the VSA anchored channel is an arm there', 'VWV-G04 L6/L7, VWV-W01 P_CHANNEL and VWV-L01 line arms, only after the screen passes', agreed='SS-14 part'),
    M('W6-F05', f'{SS} (lines and channels)', 'SS-14', 'Williams traditional channel from confirmed pivots', agreed='SS-14 source'),
    M('W5-R16', f'{SS} (lines and channels)', 'SS-13 and SS-14', 'point-in-time lines and channels, OB_CHANNEL, SHELL_DIVER', agreed='SS-13/SS-14 parts'),
    M('WYK-F07', f'{SS} (lines and channels)', 'SS-09, SS-12, SS-13, SS-14', 'lines, channels, wedges and polarity levels', agreed='SS parts'),
    M('W6-F06', f'{SS} (lines and channels)', 'SS-13 (parked)', 'trend clusters: one test only after channels beat their placebo', agreed='SS-13 part'),
    M('W6A-045', f'{SS} (lines and channels)', 'SS-13', 'the author admits trend lines have no research behind them', agreed='SS-13 source'),
    M('B8-R05', f'{SS} (chart patterns)', 'SS-05 (CIQ-REG-03 shared reference)', 'pattern context features (yearly position, size, regime)', 'its volume trend slope and U/dome shape are listed in VWV-P01 other_features', agreed='SS-05 source'),
    M('B8-R54', f'{SS} (structure context)', 'SS-05, SS-09, SS-13, SS-26', 'extended lines, shortening series, accelerating trendlines, 1-2-3 change', 'shortening series cross-referenced by VWV-V01', agreed='SS parts'),
    # ---- candles-indicators-quant (consolidation on disk; ids from candles-indicators-quant.json)
    M('W5-R13', CIQ, 'CIQ-CND-02 (primary) and CIQ-CND-01', 'two-bar grammar; C4 key reversal tested as a candle setting', 'the rest of the reading is background in VWV-K05', agreed='CIQ-CND-02 primary'),
    M('W5-R14', CIQ, 'CIQ-VOL-02 (T110 / compress_exp ledger)', 'narrow-range compression (NR4, NR7, inside bars) settings; the apex sub-rule is KNOWLEDGE ONLY', agreed='CIQ-VOL-02 primary; swing-structure also routes it to candles'),
    M('NIS-V02', CIQ, 'CIQ-CND-12 (hammer arm)', 'entry choice for a high-volume hammer', agreed='CIQ-CND-12 arm'),
    M('NIS-S12', CIQ, 'CIQ-CND-01', 'body, close location, extension; climax labels only after the event, for research', 'VWV-C01/C02 decision-time rule', agreed='CIQ-CND-01 primary'),
    M('B4-R15', CIQ, 'CIQ-CND-01 and CIQ-CND-02', 'reversal, outside and climax bars restated for 24/7; exit or context only', 'TOP_REV arm of VWV-W05', agreed='CIQ merged; swing-structure also routes it to candles'),
    M('B7P3-09', CIQ, 'CIQ-VAL-01 leakage rules', 'Wyckoff labels are retroactive: trade only on candidates', 'implemented by VWV-Y01 and VWV-M01', agreed='CIQ-VAL-01 merged'),
    M('W5P1-69', CIQ, 'CIQ-VAL-07', 'session-market bar rules re-expressed for 24/7 perps; bar-boundary robustness row', 'VWV-M02', agreed='CIQ-VAL-07 merged'),
    M('W6P2-53', CIQ, 'CIQ-VAL-03', 'book contradictions become named, counted variants', 'every VWV ledger', agreed='CIQ-VAL-03 merged'),
    M('W6P2-40', CIQ, 'CIQ-CYC-02 (calendar lore)', 'late-Friday reversals: rejected', 'VWV-K01 never-cite list', agreed='CIQ-CYC-02 merged'),
    M('W5P3-75', CIQ, 'CIQ-VAL-06 (cost validation; also SS-01)', 'the book wave sizes (2-25 bps) are below the Binance cost floor', 'VWV-P02 cost floor and VWV-V03 8 x cost rule', agreed='CIQ-VAL-06 merged and SS-01 part (three-way citation)'),
]


CONFLICTS = [
    # ---- need a decision
    {'id': 'U1', 'status': 'UNRESOLVED - needs the integrator', 'topic': 'TRIAGE id collision',
     'detail': 'T163 is claimed by BATCH-7 (Wyckoff structure family) and BATCH-3 (candlestick family); T164 by BATCH-2/BATCH-6 (VSA bar family) and BATCH-3 (window-proxy impulse zones); BATCH-5 used placeholders TW5-a..e and BATCH-4/8 placeholders TB4/TB8. The swing-structure (C1) and candles-indicators-quant consolidations report the same collision and use placeholders.',
     'proposal': 'give the merged volume-wyckoff-vsa family ONE new number (placeholder VWV here) with sub-ledgers per canonical rule; keep effort versus result as the existing T058; candles-indicators-quant also calls this family "volume-vsa-wyckoff", the same family.'},
    {'id': 'U2', 'status': 'UNRESOLVED - needs an owner', 'topic': 'one canonical trend state',
     'detail': 'VSA MT/ST (EMA 20/50, 8/21), BATCH-7 TrendUp/Down (swings plus EMA50 slope plus range), Weis CTX (MI TfState, EMA50/200 proxy), Williams swing rule and Murphy B4-R05 all define the trend input to the gates here; swing-structure (SS-02, its conflict C4) and candles-indicators-quant (CIQ-REG-03) both register a trend/regime state.',
     'proposal': 'one owner publishes the trend state (and, per SS C4, a separate structure_state field); VWV-G01 uses it and runs the author definitions as robustness arms; until then the VSA MT default is frozen for the VWV ledger.'},
    {'id': 'U3', 'status': 'UNRESOLVED - pending MARKET_INTELLIGENCE.md owner (product docs are read-only here)', 'topic': 'MI detector changes proposed by the batches',
     'detail': 'BATCH-5: (a) sweep_rev requires a volume spike but low-volume springs are valid, so penetration volume should be a classifier; (b) springs and upthrusts are wick events: penetration on highs/lows, confirmation on closes. BATCH-6: a BREAKOUT_TRAP shadow label beside failed_brk and a forward-safe DEMAND/SUPPLY zone tag in MI-F02.',
     'proposal': 'used as Lab-side definitions now (VWV-S01 volume classes, VWV-W01 trap form, VWV-S07 zone tag); the MI owner decides on the product detectors.'},
    {'id': 'U4', 'status': 'UNRESOLVED - verification gap', 'topic': 'BATCH-7 request to BATCH-8 not answered',
     'detail': 'BATCH-7 asked batch 8 to check the practitioner rectangle figures (volume trends down in at least 71% of rectangles, rising volume does better, the full-height target works poorly). BATCH-8 adopted volume-trend features (B8-R05) and the target-feasibility gate (B8-R06, measure rules rarely reach 80%) but reports no rectangle volume statistic.',
     'proposal': 'leave the sign of VWV-Y03 f1 to the data; keep scaled TP_proj arms; the owner of the pattern family (SS-22/rectangles) should read the statistic from the book chapter (pp.563-594).'},
    {'id': 'U5', 'status': 'UNRESOLVED - cross-family alias', 'topic': 'three-way and split citations after the parallel merges',
     'detail': 'W5P3-75 is cited by CIQ-VAL-06 (merged), SS-01 (part) and here; W5P1-09 by SS-04 and CIQ-VAL-01; NIS-X02 is split between SS-11 (T029 flag half) and VWV-S01/W01 (entries); W5-P01 is split between SS-01 (segmentation Mode W) and VWV-P02 (wave volume). This file defers the first two to the other families and records the splits.',
     'proposal': 'the integrator keeps one primary id per card and aliases the others.'},
    # ---- left to the Lab (pre-registered arms)
    {'id': 'D1', 'status': 'UNRESOLVED - the Lab decides (pre-registered arms)', 'topic': 'stopping-volume context sign (VWV-S04)',
     'detail': 'Holmes: bullish only in an uptrend, no long in a downtrend; Williams: strength in any down-move.', 'proposal': 'default no long in SV_DOWN until the context-sign test passes; SV_UP, SV_DOWN, SV_RANGE compared.'},
    {'id': 'D2', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'low-volume breakout (VWV-B01)',
     'detail': 'Villahermosa accepts it; Holmes and Williams call low-volume rallies false; Murphy makes volume essential on upside breaks; Bulkowski counts show light breakout volume often doing as well or better.', 'proposal': 'volume condition on by default, LOWVOL_BREAK as the pre-registered pair; a low-volume flag may only reduce size.'},
    {'id': 'D3', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'climax without volume (VWV-C01/C02 form x)',
     'detail': 'Villahermosa allows an exhaustion climax without volume; Holmes and Williams require very high volume.', 'proposal': 'separate arm tested against a price-only twin with a stronger automatic-rally requirement.'},
    {'id': 'D4', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'secondary-test undercut (VWV-S07)',
     'detail': 'Classic: the ST holds above the climax low; Villahermosa and Holmes (AAPL p.108) allow a slight undercut; Williams silent.', 'proposal': 'u_st 0 vs 0.5 pair.'},
    {'id': 'D5', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'test close and test volume (VWV-S03)',
     'detail': 'Holmes allows a close on the low; Williams requires a close on or near the high; Williams also allows high-volume tests in futures (p.158) against his own low-volume rule.', 'proposal': 'test_close arms and the futures high-volume arm.'},
    {'id': 'D6', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'spring / shake-out volume and context (VWV-S01)',
     'detail': 'Williams: high volume only, and contradicts himself on context (p.95 vs pp.96, 167); Holmes: any volume; Weis and Villahermosa: low-volume springs valid and often strong; Nison: light break, heavy reclaim.', 'proposal': 'volume classes pooled in the primary test, each class a counted arm; context follows Williams pp.96/167 and the bear-move reading is VWV-C01.'},
    {'id': 'D7', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'up-thrust close and context (VWV-W01)',
     'detail': 'Holmes requires an up or level close, Williams Chart 33 closes down; Williams shorts after a substantial rise while Weis allows shorts only in DOWN/FLAT context (6 of 8 S&P uptrend upthrusts paid little) and Holmes only in a downtrend on 3 timeframes.', 'proposal': 'close-up condition on/off pair; Weis/Holmes context default, Williams context arm.'},
    {'id': 'D8', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'close-location contradictions (VWV-W02, W04, S05)',
     'detail': 'No Demand: any close (Holmes) vs mid/low (Williams p.153); End of a Rising Market: middle close (Holmes) vs close on the high (Williams); bag holding: middle/high (Holmes) vs on the lows (Williams checklist) vs any (Williams glossary).', 'proposal': 'each kept as named, counted arms; never resolved by fitting.'},
    {'id': 'D9', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'falling range volume as accumulation (VWV-Y03)',
     'detail': 'Villahermosa p.76 reads falling volume as accumulation; practitioner rectangle data say falling volume is common and rising volume does better.', 'proposal': 'sign of f1 set by the data (see U4).'},
    {'id': 'D10', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'range-projection target size (VWV-B01, X01)',
     'detail': 'Villahermosa 1:1 full height vs Bulkowski scaled measure rules.', 'proposal': 'pre-registered 1.0 with scaled arms 0.5/0.65/0.8 and the B8-R06 feasibility gate (SS-07).'},
    {'id': 'D11', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'sign of effort versus result (VWV-E01, T058)',
     'detail': 'The books assume harmony continues and divergence reverses; the literature says the sign depends on market, horizon and short-sale regime.', 'proposal': 'every flag x location x trend x tier cell has a pre-registered sign hypothesis and an estimated sign.'},
    {'id': 'D12', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'Villahermosa internal contradictions (VWV-Y01, Y06, T02)',
     'detail': 'Creek at p.38 vs p.187; Phase B trading described (p.122) but primary positions only in C-E (p.198); reversal of movement text vs bullets (p.210-212).', 'proposal': 'creek_mode arms, E06 OFF by default, RoM_L/RoM_S arms.'},
    {'id': 'D13', 'status': 'UNRESOLVED - the Lab decides', 'topic': 'background window (VWV-G02)',
     'detail': 'Holmes 50+ bars vs Williams near background of 10 bars.', 'proposal': 'N_bg in {10, 30, 50, 100}.'},
    # ---- resolved by this merge
    {'id': 'R1', 'status': 'RESOLVED by this merge - needs sign-off', 'topic': 'bar normalisers',
     'detail': 'Relative volume and spread defined three ways (VSA 30-bar mean with a 12-week hour-of-week factor; BATCH-7/BATCH-4 8-week same-slot median and 50-bar median; BATCH-5 4-week 1m baseline and 20-bar percentiles); N_v 30, 50 or 20.',
     'proposal': 'VSA-P0 is canonical (VWV-P01); the others are robustness variants; a rule whose OOS sign flips across them is rejected.'},
    {'id': 'R2', 'status': 'RESOLVED by this merge', 'topic': 'ZERO_RANGE bars', 'detail': 'NULL (BATCH-2) vs CLV = 0.5 (BATCH-5/7).', 'proposal': 'NULL for detectors; 0.5 only for displayed features, labelled IMPUTED.'},
    {'id': 'R3', 'status': 'RESOLVED by this merge - needs sign-off', 'topic': 'wave segmentation', 'detail': 'W5-P01 close zigzag with cost floor vs WYK-F01 ATR zigzag on highs/lows.', 'proposal': 'W5-P01 canonical for wave volume (segmentation shared with SS-01 Mode W); ATR zigzag a counted variant.'},
    {'id': 'R4', 'status': 'RESOLVED by this merge - needs sign-off', 'topic': 'volume outlier gate', 'detail': 'VSA-D01 and WYK-G03 block extreme-volume narrow bars; W5-R22 warns this censors effort-without-result bars.', 'proposal': 'ANOMALY blocks live trading until the REST re-fetch / aggTrade sum confirms the print, then the bar is kept; research reports with and without (M§55 intact).'},
    {'id': 'R5', 'status': 'RESOLVED by this merge', 'topic': '2025-10-10 crash replay', 'detail': 'Development replay (BATCH-2/6/7) vs untouched final holdout (BATCH-5).', 'proposal': 'stricter rule for the whole family: final holdout only.'},
    {'id': 'R6', 'status': 'RESOLVED by this merge', 'topic': 'climax-direction veto active vs shadow-first', 'detail': 'B4-R26 (ALREADY PLANNED) stops new entries at once; BATCH-6/7 keep vetoes shadow-first.', 'proposal': 'the planned T011 cascade block stays active; the VSA/Murphy climax veto is shadow-first until it beats a random veto (VWV-G03).'},
    {'id': 'R7', 'status': 'RESOLVED (with swing-structure)', 'topic': 'P&F count verdict and owner', 'detail': 'LAB (BATCH-2, BATCH-7) vs KNOWLEDGE ONLY (BATCH-5).', 'proposal': 'moved to SS-20, which resolved it the same way (LAB, lowest priority, W5 restriction kept; SS conflict C8).'},
    {'id': 'R8', 'status': 'RESOLVED by this merge', 'topic': 'springs and upthrusts ALREADY PLANNED (NIS-X02) vs LAB', 'detail': 'BATCH-3 calls them planned via T029 sweep features.', 'proposal': 'the sweep flags are planned (SS-11); the volume-conditioned trades are LAB (T029 is itself a Phase 15 candidate).'},
    {'id': 'R9', 'status': 'RESOLVED by this merge', 'topic': 'home of VSA-S09 absorption', 'detail': 'T058 experiment (BATCH-2) vs breakout-test ledger with W5-R04/T162 (BATCH-6).', 'proposal': 'one push event; bull branch in VWV-B01, bear branch in VWV-E01 rule B.'},
    {'id': 'R10', 'status': 'RESOLVED by this merge', 'topic': 'W6-S15 "no earlier twin"', 'detail': 'It is the DIVERGENCE-EASE / EVR_EASE class of BATCH-7/5.', 'proposal': 'merged into VWV-E01 (T058) with its management arm.'},
    {'id': 'R11', 'status': 'RESOLVED by this merge', 'topic': 'three phase/state definitions', 'detail': 'VSA-Z01 labels, W6-K04 campaign states, WYK-S12 A-E.', 'proposal': 'WYK-S12 is the engine (VWV-Y01); the others are derived views.'},
    {'id': 'R12', 'status': 'RESOLVED (with swing-structure)', 'topic': 'range object owner and verdict', 'detail': 'W5-P03 ADOPT (BATCH-5) vs WYK-S01 LAB (BATCH-7); both this family and swing-structure first claimed W5-P03.', 'proposal': 'the frozen range is SS-22 (ADOPT, W5-P03 defaults frozen, one implementation); the event-anchored Wyckoff bounds and the fallback box stay in VWV-Y01 (LAB / context).'},
    {'id': 'R13', 'status': 'RESOLVED by this merge', 'topic': 'shared risk constants', 'detail': 'Stop buffer 0.1 ATR (VSA) vs 0.2 ATR + max(tick, spread) (BATCH-7) vs max(0.1 ATR, 2 ticks, spread) (BATCH-5); rr_min 1.5 (Weis, WYK-G04) vs 2.0 (WYK-E01); cost floor 0.15 R (VSA-D01) vs 0.125 R (W5-R08).', 'proposal': 'buffer max(0.1 ATR, 2 ticks, spread) with a 0.2 ATR arm; rr_min 1.5 [1.0-3.0] with 2.0 an arm; 0.15 R generic floor and 0.125 R for wave entries.'},
    {'id': 'R14', 'status': 'RESOLVED (with the other families)', 'topic': 'cards claimed by two families', 'detail': 'swing-structure and candles-indicators-quant also cited W5P1-07, W5P1-13, W5P1-32, W5P1-36, W5P2-36, B8-P03-83, W5P1-09, W6P2-48, WMD1-PF-03, W5-R13, B7P3-09, W5P1-69, W6P2-53, W6P2-40, W5P3-75.', 'proposal': 'this file defers each to the family that cites it as primary and keeps a cross-reference (see moved_to_other_families); every card moved to this family by them is present here.'},
]
