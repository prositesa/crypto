# Part E: knowledge and rejected-claim entries, moved rules, conflict register.
from build_common import S, LEDGER, SAFETY, CARDS

RULES_E = []


def R(**kw):
    kw.setdefault('family', 'volume-wyckoff-vsa')
    kw.setdefault('safety', SAFETY)
    kw.setdefault('comparators', ['not applicable (knowledge entry)'])
    kw.setdefault('costs', {'standard': 'not applicable (knowledge)'})
    kw.setdefault('variants', [])
    kw.setdefault('disagreements', [])
    RULES_E.append(kw)


R(canonical_id='VWV-K01', name='Performance, accuracy, certainty and universality claims of the VSA and Wyckoff books: never cite',
  subfamily='knowledge', side='n/a', kind='rejected claims',
  definition={'content': 'Holy-grail and works-in-every-market claims; "no parameters, no optimisation"; "about 90% accurate"; hand-picked success stories with wrong numbers (JPM, Goldman, PALM, BP); vendor certainty ("certain top", guaranteed moves, 1% a day); "a century of use proves it"; "targets are met because algorithms use the same premises"; "structures stay valid, V-turns are not the norm"; unsupported general market claims; late-Friday reversals; every printed result in Weis as evidence of profit',
              'use': 'a "never cite" card for the brains and the plan validator; none of these may justify a trade, a size or a limit'},
  sources=[S('HS1-C01', 'Holy Grail and universality'), S('HS1-P16', 'no parameters is false'),
           S('H3-C01', '90% accurate and unsourced statistics'), S('HS1-C05', 'hand-picked success stories; numbers wrong'),
           S('W5P1-68', 'no result in Weis is evidence of profit'), S('W6A-070', 'Williams vendor certainty and performance claims'),
           S('W6A-046', 'unsupported general market claims'), S('W6P2-40', 'late-Friday reversals (primary home CIQ-CYC-02)', cross=True),
           S('WMD1-CLAIM-01', 'a century of use proves the method'), S('WMD1-PF-03', 'targets met because algorithms share premises (primary home swing-structure SS-16)', cross=True),
           S('B7P3-12', 'structures still valid; V-turns not the norm')],
  verdict='REJECT',
  verdict_reason='Every batch rejects these as evidence (BATCH-2 judge KO vs skeptic REJECT settled REJECT for the probability claims; BATCH-5 W5P1-68 REJECT; BATCH-7 skeptic REJECT kept).',
  evidence_quality={'grade': 'strong (that they are unsupported)', 'note': 'Checked against filings and arithmetic in BATCH-2 4.2 and BATCH-6 4.5.'},
  ledger=LEDGER('VWV-K01', [], 'knowledge; no trials'),
  lab_priority='none',
  brains='never-cite card')

R(canonical_id='VWV-K02', name='Evidence grade of the family: very low as trading evidence, fair to good as a specification',
  subfamily='knowledge', side='n/a', kind='evidence card',
  definition={'content': 'No statistics in any of the four books (Holmes, Williams, Weis, Villahermosa): no samples, hit rates, costs or OOS tests; about 1 out of 5 as trading evidence; illustrations carry one bar of look-ahead; vendor conflict of interest (TradeGuider); the book scales sit below the Binance cost floor; not every turn is signalled; a professional practitioner would not trade this way on a future; the case studies (including one BTCUSDT chart) are labelled after the fact',
              'use': 'background for the brains; the reason every rule here is a Lab hypothesis'},
  sources=[S('W6P2-00', 'Williams evidence audit'), S('B7P3-49', 'Villahermosa evidence grade'),
           S('B7P3-36', 'seven case studies are illustrations'), S('B7P3-40', 'the BTCUSDT case: single venue, labels from the outcome'),
           S('H3-C07', 'vendor conflict of interest (Holmes)'), S('W6A-073', 'TradeGuider labels and numbers: names only'),
           S('WMD1-META-01', 'source identity and translation errors'), S('W5P3-75', 'Weis wave sizes are below the Binance cost floor (primary home CIQ-VAL-06; also SS-01)', cross=True),
           S('W5P2-44', 'not every turn is signalled'), S('H3-R03', 'Friston would not trade this way on a future')],
  verdict='KNOWLEDGE ONLY',
  verdict_reason='All batches agree.',
  evidence_quality={'grade': 'strong', 'note': 'Direct audits by the batch writers.'},
  ledger=LEDGER('VWV-K02', [], 'knowledge; no trials'),
  lab_priority='none',
  brains='background card')

R(canonical_id='VWV-K03', name='Binance volume is not "professional" or "smart-money" activity, and a perpetual has no float',
  subfamily='knowledge', side='n/a', kind='rejected claim with an adopted lesson',
  definition={'content': '"80% (or 90%) of volume is professional" and "volume is professional activity and little else" are rejected: perp volume is one venue share including liquidations, market making, arbitrage and retail; a perpetual has no float, so accumulation and distribution as a transfer of holdings cannot be observed (use the delta-OI split, Tier 2)',
              'adopted_lesson': 'the labels and splits live in VWV-P04 (FORCED_UNKNOWN, delta-OI and liquidation share, TR/duration twin)'},
  sources=[S('HS1-C03', '80% of volume is professional: unsupported'),
           S('H3-P11', 'a perpetual has no float: the syndicate story does not transfer'),
           S('W6A-055', 'the adopted half (label and split) is in VWV-P04', cross=True)],
  verdict='REJECT',
  verdict_reason='The claim is rejected in BATCH-2, 6 and 7; the useful lesson is adopted separately (VWV-P04).',
  evidence_quality={'grade': 'moderate', 'note': 'Cong et al. 2023 (wash trading on unregulated venues); Makarov & Schoar 2020 (venue-specific flow); Binance share drift.'},
  ledger=LEDGER('VWV-K03', [], 'knowledge; no trials'),
  lab_priority='none',
  brains='never-cite card')

R(canonical_id='VWV-K04', name='Manipulation, composite-operator and trap narratives: detect, never imitate',
  subfamily='knowledge', side='n/a', kind='defensive knowledge',
  definition={'content': 'stop hunts, hidden orders, market-maker capping and composite-operator stories are used only to recognise traps (VWV-W01 BREAKOUT_TRAP, VWV-S02, VWV-G03); "markets are manipulated and never change" is rejected (it contradicts the regime-change design); the 1990s specialist mechanism is checked only through its taker-flow proxy',
              'rule': 'the bot never places orders meant to move price or trigger other traders stops (TRIAGE rule 1, T031)'},
  sources=[S('H3-P09', 'stop hunts and hidden orders: defensive lessons only'),
           S('W5P3-59', 'composite operator and stop-run stories: traps only'),
           S('WMD1-ACC-02', 'trap anatomy in accumulation and distribution'),
           S('W6A-029', 'market-maker narrative belongs to 1990s dealer markets'),
           S('HS1-C11', 'markets manipulated and never change: defensive use only')],
  verdict='KNOWLEDGE ONLY',
  verdict_reason='All batches agree; HS1-C11 is REJECT as a claim and kept here only for its defensive use.',
  evidence_quality={'grade': 'weak', 'note': 'Narratives; Osler 2003/2005 is the measurable part (stop clusters accelerate breaks).'},
  ledger=LEDGER('VWV-K04', [], 'knowledge; no trials'),
  lab_priority='none',
  brains='background card')

R(canonical_id='VWV-K05', name='Discretionary reading aids: two-bar grammar, reading examples, supply and demand as resting orders, discussion checklists',
  subfamily='knowledge', side='n/a', kind='background',
  definition={'content': 'the ten two-bar cases of Weis Fig 4.1 (not templates; only the key reversal C4 is tested, in the candle family); the seven things a Wyckoff reader watches; range edges and follow-through; three ways a range ends; reading examples (soybean oil 2002, the SLB apex); an apex shows balance, not direction; supply and demand as resting orders that need initiative to move price; herd panic and euphoria; rotation and slower tops; "markets fall faster than they rise" (measure per symbol, crypto volatility rises more after positive shocks, Baur & Dimpfl 2018); the plan template (context, structure, trading area) and the closing checklist as the order of the brains discussion, answered from features, never from chart images'},
  sources=[S('W5-R13', 'two-bar grammar (primary home CIQ-CND-02 in the candle family, which tests C4)', cross=True),
           S('W5P1-05', 'seven things a Wyckoff chart reader watches'), S('W5P1-07', 'trades cluster at range edges (primary home SS-22)', cross=True),
           S('W5P1-13', 'three ways a trading range ends (primary home SS-22)', cross=True), S('W5P1-25', 'eight clues of an ending uptrend (one example)'),
           S('W5P1-32', 'an apex shows balance, not direction (primary home SS-40)', cross=True), S('W5P1-36', 'the SLB apex long: one example (primary home SS-40)', cross=True),
           S('WMD1-SD-01', 'supply and demand as resting orders'), S('B7P3-10', 'plan template'),
           S('H2-P15', 'closing checklist as a discussion prompt'), S('W6A-060', 'herd panic and euphoria'),
           S('W6P2-34', 'rotation; tops form more slowly'), S('W6A-034', 'markets fall faster: measure, do not assume')],
  verdict='KNOWLEDGE ONLY',
  verdict_reason='All batches agree (BATCH-5 W5-R13 judge LAB vs skeptic KO settled KO; its C4 key reversal is tested in the candle family CIQ-CND-02).',
  evidence_quality={'grade': 'weak', 'note': 'Reading aids from hand-picked charts.'},
  ledger=LEDGER('VWV-K05', [], 'knowledge; no trials'),
  lab_priority='none',
  brains='background cards; the discussion order: background, trend and support, weakness above or strength below, location, trigger, stop, parent and related contracts')


# ---------------------------------------------------------------- moved to other families
def M(cid, to, home, reason, used_here='', primary=True, batch=None, pages=None, verdict=None):
    d = S(cid, 'moved', batch=batch, pages=pages, verdict=verdict)
    d.pop('role', None)
    d.update({'to_family': to, 'home': home, 'reason': reason, 'primary': primary})
    if used_here:
        d['used_here_by'] = used_here
    return d


from moved_conflicts import MOVED, CONFLICTS  # noqa: E402
