# Shared helpers and constants for the volume-wyckoff-vsa merge (scratch; not product code).
import json

KDIR = r'C:/Users/NSDAA/CRYPTO/.cache/knowledge'

CARDS = {}
for _b in range(1, 9):
    with open(f'{KDIR}/cards-batch-{_b}.json', encoding='utf-8') as _f:
        for _c in json.load(_f):
            CARDS[_c['id']] = (_b, _c)

BATCH_DOC = {
    1: 'Ratia 2023 / Chan 2021 excerpt / Bucek 2022',
    2: 'Holmes 2011, Trading in the Shadow of the Smart Money (VSA)',
    3: 'Nison 2001, Japanese Candlestick Charting Techniques, 2nd ed.',
    4: 'Murphy 1999, Technical Analysis of the Financial Markets',
    5: 'Weis 2013, Trades About to Happen (Wyckoff, Weis waves)',
    6: 'Williams 2009, Master the Markets, 4th ed. (original VSA)',
    7: 'Villahermosa Chaves 2019, The Wyckoff Methodology in Depth',
    8: 'Bulkowski 2005, Encyclopedia of Chart Patterns, 2nd ed.',
}

VERDICT_ABBR = {'LAB': 'STRATEGY-LAB CANDIDATE', 'AP': 'ALREADY PLANNED', 'KO': 'KNOWLEDGE ONLY',
                'ADOPT': 'ADOPT', 'REJECT': 'REJECT'}


def S(cid, role, cross=False, batch=None, pages=None, verdict=None):
    """A source entry. Card ids take document, pages, verdict and evidence from the card file."""
    if cid in CARDS:
        b, c = CARDS[cid]
        d = {'id': cid, 'batch': b, 'document': c['source']['document'],
             'pages': c['source'].get('pages'), 'verdict_in_batch': c['verdict'],
             'evidence_in_batch': c['evidence_quality'], 'card': True, 'role': role}
    else:
        d = {'id': cid, 'batch': batch, 'document': BATCH_DOC.get(batch), 'pages': pages,
             'verdict_in_batch': VERDICT_ABBR.get(verdict, verdict), 'evidence_in_batch': None,
             'card': False, 'role': role}
    if cross:
        d['cross_ref'] = True
    return d


COST_MODEL = {
    'model': 'CM-1 (BATCH-7 section 6.8), adopted unchanged by BATCH-2 6.7, BATCH-6 6.8 and BATCH-5 LAB-W5 step 5',
    'round_trip_reference_bps': {
        'BTCUSDT': 'about 12 bps per taker round trip (2 x 0.05% fee + 2 x about 1 bp slippage)',
        'median_perpetual_at_10k_notional': 'about 35 bps per taker round trip (2 x 0.05% fee + 2 x about 12 bps book walk)'},
    'fees': 'taker fee from commissionRate on every taker fill (market, stop-entry, stop-loss); maker fee only on limit fills that trade through by at least 1 tick',
    'slippage': 'T012 book walk; without book history by bucket per side: BTC/ETH 1 bp, top-50 5 bps, median 12 bps, tail 30+ bps; size-aware or stress slippage x2 on climax, shake and significant bars, x10 in crash replays',
    'stops': 'filled at the worse of the stop price and the next bar open plus 2 x slippage (10 x in crash replays); stop assumed first inside a bar',
    'funding': 'side x notional x historical fundingRate at every funding timestamp held (COIN-M in coin); reported separately from price P&L',
    'latency': 'orders at bar close + 1 s; Lab stop-entries fill at the worse of trigger and next 1m open with 100-500 ms injected latency',
    'cost_floor': 'an entry rule x timeframe x tier cell is not run when its median round-trip cost exceeds 0.15 R (VSA-D01); Weis wave entries need a median stop of at least 8 x cost_rt x price (cost <= 0.125 R, W5-R08); 15m entries only on the top liquidity tier; 5m and below are execution timing only',
    'pass_condition': 'OOS 90% lower confidence bound of net expectancy > 0 R after fees, slippage and funding, with at least 200 OOS trades and 50 distinct event days per rule x tier x timeframe (else INSUFFICIENT_DATA, no loosening)',
}


def COST(note=''):
    d = {'standard': 'CM-1 (top-level cost_model)', 'BTC_round_trip_bps': 12,
         'median_pair_round_trip_bps': 35,
         'must_clear': 'net expectancy > 0 R at the OOS 90% lower bound after CM-1 costs and funding; cell skipped if median cost > 0.15 R'}
    if note:
        d['rule_specific'] = note
    return d


COMPARATORS = {
    'PRICE_ONLY_TWIN': 'the same rule with every volume condition removed (BATCH-2 LP baseline a; BATCH-7 VP-1 5); the volume condition is kept only if it beats this twin OOS',
    'TR_DURATION_TWIN': 'volume replaced by Weis true range, wave duration and pace (W5-R22), and separately by trade count (LP baseline b)',
    'SHUFFLED_VOLUME_PLACEBO': 'volume permuted in one-day blocks within the symbol (LP baseline f)',
    'MATCHED_RANDOM': 'random entries matched on symbol, timeframe, side, trend state, hour-of-week, ATR decile and holding time, with identical stops and exits (LP baseline c; LAB-W5 6a)',
    'T162_DONCHIAN': 'BATCH-1 T162 Donchian breakout or breakdown with identical stops and exits (LP baseline e; mandatory for every breakout, breakdown and continuation rule)',
    'TREND_FOLLOWING': 'plain trend following with identical stops (LP baseline d); an edge seen only in aligned trends may be trend following',
    'BENCHMARKS': 'BATCH-1 cash, buy-and-hold and short-and-hold at matched volatility (LP baseline g)',
    'FADE_VS_FOLLOW': 'the opposite trade on the same range-edge events (T029 fade against follow)',
    'RANDOM_VETO': 'a random veto that blocks the same share of trades (TRIAGE T007 pattern)',
    'ATR_TRAIL': 'an unchanged ATR trailing exit on the same fixed entry set (for exit rules)',
    'PLAIN_TREND_FILTER': 'a plain trend-state filter with the same flip rate (for state machines and phase labels)',
    'BASE_RATE': 'the unconditional firing rate per hour-of-week slot and its lift over random bars in the same location and state (LV2 holds on about 1 bar in 3 by chance)',
    'SYNTHETIC_NULL': 'the same detector on GARCH and stationary block-bootstrapped price-and-volume series',
}

STD_LAB_COMPARATORS = ['PRICE_ONLY_TWIN', 'SHUFFLED_VOLUME_PLACEBO', 'MATCHED_RANDOM', 'T162_DONCHIAN',
                       'TR_DURATION_TWIN', 'BENCHMARKS']

FAMILY_LEDGER = ('VWV (placeholder): one family ledger that merges BATCH-7 proposed T163 (Wyckoff), '
                 'BATCH-2/BATCH-6 proposed T164 (VSA) and BATCH-5 placeholders TW5-a..e; effort versus result stays TRIAGE T058. '
                 'Final TRIAGE numbers are left to the integrator because T163 and T164 are also claimed by BATCH-3.')


def LEDGER(sub, links=(), note=''):
    d = {'family_ledger': 'VWV', 'sub_ledger': sub, 'triage_links': list(links),
         'trial_rule': 'every named arm, timeframe, tier and parameter grid point is one counted trial in this sub-ledger; deflated Sharpe, PBO and Benjamini-Hochberg run over the whole VWV ledger; at most about 10 pre-registered arms per signal, the rest exploratory and needing a fresh holdout if they win'}
    if note:
        d['note'] = note
    return d


SAFETY = ('Cannot raise risk, size or leverage and touches no user-owned limit (Risk Engine, RK-L01 and the user hard limits decide size); '
          'no martingale, no averaging down and no adding to a loser (M§26, RK-54/55); NO_TRADE on bad data (M§55); '
          'detects other traders\' traps only, the bot never pushes price or triggers stops (TRIAGE rule 1, T031); '
          'nothing trades before backtest, OOS, crash replay, final holdout and PAPER (LAB_to_PAPER).')
