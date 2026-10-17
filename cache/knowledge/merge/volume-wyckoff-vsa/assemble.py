# Assemble volume-wyckoff-vsa.json and volume-wyckoff-vsa.md, with a coverage check against the card files.
import json, collections, sys
sys.path.insert(0, r'C:/Users/NSDAA/CRYPTO/.cache/knowledge/merge/volume-wyckoff-vsa')
from build_common import CARDS, COST_MODEL, COMPARATORS, FAMILY_LEDGER, KDIR
from rules_a import RULES_A
from rules_b import RULES_B
from rules_c import RULES_C
from rules_d import RULES_D
from rules_e import RULES_E, MOVED, CONFLICTS

OUT_JSON = f'{KDIR}/merge/volume-wyckoff-vsa.json'
OUT_MD = f'{KDIR}/merge/volume-wyckoff-vsa.md'

RULES = RULES_A + RULES_B + RULES_C + RULES_D + RULES_E
ORDER = ['canonical_id', 'name', 'family', 'subfamily', 'side', 'kind', 'definition', 'sources', 'variants',
         'ledger', 'verdict', 'verdict_reason', 'disagreements', 'evidence_quality', 'comparators', 'costs',
         'safety', 'lab_priority', 'brains']
RULES = [{k: r[k] for k in ORDER if k in r} for r in RULES]

# ---- checks
ids = [r['canonical_id'] for r in RULES]
assert len(ids) == len(set(ids)), 'duplicate canonical id'
VALID = {'ADOPT', 'ALREADY PLANNED', 'STRATEGY-LAB CANDIDATE', 'KNOWLEDGE ONLY', 'REJECT'}
for r in RULES:
    assert r['verdict'] in VALID, r['canonical_id']
    for k in ('definition', 'sources', 'ledger', 'verdict_reason', 'evidence_quality', 'comparators', 'costs'):
        assert k in r, (r['canonical_id'], k)

# family card scope: every card of batches 2, 5, 6, 7 plus the adjacent cards named below
ADJ = {'NIS-V01', 'NIS-V02', 'NIS-V03', 'NIS-V04', 'NIS-X02', 'NIS-S12', 'B4-R03', 'B4-R08', 'B4-R15', 'B4-R22',
       'B4-R26', 'B8-P03-83', 'B8-R05', 'B8-R54'}
scope = {cid for cid, (b, _) in CARDS.items() if b in (2, 5, 6, 7)} | ADJ

primary = collections.defaultdict(list)
mentioned = collections.defaultdict(list)
for r in RULES:
    for s in r['sources']:
        mentioned[s['id']].append(r['canonical_id'])
        if not s.get('cross_ref'):
            primary[s['id']].append(r['canonical_id'])
for m in MOVED:
    mentioned[m['id']].append('MOVED')
    if m['primary']:
        primary[m['id']].append('MOVED:' + m['to_family'])

missing = sorted(c for c in scope if c not in primary)
multi = {c: v for c, v in primary.items() if c in scope and len(v) > 1}
unknown_cards = sorted(c for c in mentioned if c not in CARDS)
print('scope cards:', len(scope), 'missing primary:', missing)
print('multiple primary homes:', multi)
print('non-card item ids used:', unknown_cards)
assert not missing, missing
assert not multi, multi

# ---- counts
vcount = collections.Counter(r['verdict'] for r in RULES)
by_batch = collections.Counter()
for c in scope:
    by_batch[CARDS[c][0]] += 1
moved_primary = [m for m in MOVED if m['primary']]
moved_by_family = collections.Counter(m['to_family'].split(' (')[0] for m in moved_primary)
unresolved = [c for c in CONFLICTS if c['status'].startswith('UNRESOLVED')]
resolved = [c for c in CONFLICTS if c['status'].startswith('RESOLVED')]
counts = {
    'canonical_rules': len(RULES),
    'canonical_rules_by_verdict': dict(vcount),
    'signal_and_method_rules_excluding_knowledge': len([r for r in RULES if r['subfamily'] != 'knowledge']),
    'family_cards_mapped': len(scope),
    'family_cards_by_batch': {f'batch_{b}': n for b, n in sorted(by_batch.items())},
    'non_card_items_cited': len(unknown_cards),
    'cards_homed_in_canonical_rules': len([c for c in scope if not primary[c][0].startswith('MOVED')]),
    'cards_moved_to_other_families': len([m for m in moved_primary if m['card']]),
    'uncarded_items_moved': len([m for m in moved_primary if not m['card']]),
    'moved_by_family': dict(moved_by_family),
    'partial_moves_(arm_only)': len(MOVED) - len(moved_primary),
    'conflicts_unresolved': len(unresolved),
    'conflicts_unresolved_needing_a_decision': len([c for c in unresolved if 'Lab decides' not in c['status']]),
    'conflicts_unresolved_left_to_the_lab': len([c for c in unresolved if 'Lab decides' in c['status']]),
    'conflicts_resolved_by_merge': len(resolved),
}

doc = {
    'family': 'volume-wyckoff-vsa',
    'written': '2026-10-15',
    'scope': 'Volume spread analysis (Holmes BATCH-2, Williams BATCH-6), Wyckoff (Weis BATCH-5, Villahermosa BATCH-7), plus the volume, spring/upthrust and climax material of BATCH-3 (Nison), BATCH-4 (Murphy) and BATCH-8 (Bulkowski). BATCH-1 has no family card; its T162 Donchian rule and benchmarks are used as comparators.',
    'inputs_read': ['BATCH-1.md .. BATCH-8.md (family sections and every cross-reference)', 'cards-batch-1.json .. cards-batch-8.json', '.cache/techniques/TRIAGE.md (T007, T008, T011, T012, T017, T020, T023, T029, T031, T032, T036, T056, T058, T068, T069, T083, T110, T141; T162 from BATCH-1)'],
    'id_scheme': 'VWV-P primitives, M methods, G gates, E effort/result, W weakness (short), C climaxes, S strength (long), B breakout test, L levels, V Weis waves, Y Wyckoff structure, T triggers/templates/modifiers, X exits, K knowledge. Placeholder ids, to be numbered by the integrator (conflict U1). VWV-P03 (frozen range) and VWV-Y08 (P&F counts) were retired after the parallel merges: they are swing-structure SS-22 and SS-20.',
    'family_ledger': FAMILY_LEDGER,
    'cost_model': COST_MODEL,
    'comparator_definitions': COMPARATORS,
    'shared_conventions': {
        'bars': 'closed klines only (x = true); t = the last closed bar; every event stored as (event, signal_bar, confirm_bar, values) and visible only when confirm_bar <= t (VWV-M01)',
        'units': 'prices in quote currency; volume in quote notional (COIN-M contracts x face value); distances in ATR = Wilder ATR(14) of the setup timeframe through t-1 unless stated; rV, rS, CL dimensionless (VWV-P01)',
        'timeframes': '1h and 4h first, 1d next, 15m only on the top liquidity tier, 5m execution timing only; entries on 15m/1h/4h, climax and fresh-ground detection on 4h/1d/1w',
        'stop_buffer': 'max(0.1 ATR, 2 ticks, current spread), arm 0.2 ATR + max(1 tick, spread) (conflict R13)',
        'stop_entry_delta': 'max(1 tick, 0.05 x ATR_t)',
        'rr_min': 'net reward-to-risk floor 1.5 [1.0-3.0] after CM-1 costs and expected funding (WYK-G04, owned by risk-execution)',
        'trend_state': 'from the swing-structure family when frozen; VSA MT default until then (VWV-G01)',
        'grammar': 'new primitives proposed by the batches (vsa_event, close location, spread ratio, volume class, LV2, bars_since, sig_bar, rom, test_bar, multi-state plans, VWV-Y01 state predicates) need a human-approved release; a plan may name a VWV rule as a trigger only after it passes LAB_to_PAPER (brain AMENDMENT 2)',
        'brains_role': 'metalabeling (BATCH-1 CHAN2E-01): the brains take, skip or shrink the next trade of a named, validated VWV setup; they never read VSA or Wyckoff from charts; nothing here may raise size',
    },
    'lab_order': [
        'Freeze VWV-P01, P02, P04, the SS-22 range defaults (W5-P03) and the VWV-G01 inputs; run their checks with defaults only; VWV-M01 CI case; VWV-Y01 engine leakage and funnel with defaults',
        'Primary pre-registered (frozen specs): VWV-S01 (SPR_RANGE, E2, 1h/4h, pooled classes), VWV-S02 plain twin, VWV-B01 (Weis R04 arm; Villahermosa E04 arm on the engine), VWV-V03 (A+B at the coarse scale); exits VWV-V02 (STRONG CoB), VWV-V04, VWV-V05 on fixed entry sets',
        'Wave A (largest samples): VWV-S03 (NS_Holmes first, then the test arms), VWV-W02, VWV-W03, VWV-W01 (CC pair), VWV-E01 inside T058',
        'Wave B (climax family): VWV-W04, C02, W06, C01, S07, S05, S01 (Holmes/Williams arms), S06, W05; Wyckoff E02 (S07 arm) and E01 (S01 type-3 arm)',
        'Wave C (levels, zones, context): VWV-B01 absorption arm with E01 rule B, VWV-L01, L02, Y02, Y03, S04 context-sign test, V07, G02, M03; Wyckoff E05 (Y05) and E03 (Y04); the VWV-X01 exit comparison',
        'Wave D: VWV-G04 leave-one-out, VWV-T03, VWV-T04, G01 grade',
        'Tier 3 and research: VWV-Y07, the SS-20 count study, nesting, V06 add-on, Y06 (off by default), line-dependent arms after the swing-structure placebo screen',
        'From Phase 10, shadow only: VWV-G03 flags with the would-have-blocked log, BREAKOUT_TRAP, short-veto candidates',
        'Tier 2 after our own forceOrder, aggTrade and OI recordings (D19): FORCED_CLIMAX and delta-OI splits',
    ],
    'counts': counts,
    'canonical_rules': RULES,
    'moved_to_other_families': MOVED,
    'conflicts': CONFLICTS,
    'files': {'written': [OUT_JSON, OUT_MD], 'scratch': f'{KDIR}/merge/volume-wyckoff-vsa/ (generator scripts)',
              'not_touched': 'no product file (src, tests, config, docs, scripts, deploy, pyproject), no git command that changes anything, no download'},
}

with open(OUT_JSON, 'w', encoding='utf-8') as f:
    json.dump(doc, f, ensure_ascii=False, indent=1)

# ---- markdown table
def short_sources(r):
    out = []
    for s in r['sources']:
        if s.get('cross_ref'):
            continue
        out.append(f"{s['id']} (B{s['batch']})")
    return ', '.join(out)

def first_comp(r):
    c = r['comparators']
    if not c:
        return '-'
    out = []
    for x in c[:3]:
        out.append(x if len(x) <= 70 else x[:67] + '...')
    return '; '.join(out)

lines = []
lines.append('# Volume, Wyckoff and VSA: one canonical rule per signal (merge of batches 1-8)')
lines.append('')
lines.append('Written 2026-10-15. Full definitions, page citations, arms, comparators and costs are in `volume-wyckoff-vsa.json`. Ids are placeholders (VWV-..) until the integrator assigns TRIAGE numbers (conflict U1).')
lines.append('')
lines.append('## Counts')
lines.append('')
lines.append(f"- Canonical rules: **{counts['canonical_rules']}** ({', '.join(f'{k} {v}' for k, v in counts['canonical_rules_by_verdict'].items())}).")
lines.append(f"- Family cards mapped: **{counts['family_cards_mapped']}** ({', '.join(f'{k} {v}' for k, v in counts['family_cards_by_batch'].items())}); every one has exactly one primary home.")
lines.append(f"- Cards homed here: {counts['cards_homed_in_canonical_rules']}; cards moved to other families: {counts['cards_moved_to_other_families']} (plus {counts['uncarded_items_moved']} uncarded items and {counts['partial_moves_(arm_only)']} arm-only moves).")
lines.append(f"- Conflicts: {counts['conflicts_unresolved']} unresolved ({counts['conflicts_unresolved_needing_a_decision']} need a decision, {counts['conflicts_unresolved_left_to_the_lab']} left to pre-registered Lab arms); {counts['conflicts_resolved_by_merge']} resolved by this merge.")
lines.append('- Costs every rule must clear: about 12 bps per round trip on BTC and about 35 bps on the median perpetual (CM-1), with OOS 90% lower bound of net expectancy > 0 R.')
lines.append('- Nothing here raises risk or touches a user-owned limit; no martingale or averaging down (M§26).')
lines.append('')
lines.append('## Canonical rules')
lines.append('')
lines.append('| Id | Rule | Verdict | Primary sources | Must beat |')
lines.append('|---|---|---|---|---|')
for r in RULES:
    lines.append(f"| {r['canonical_id']} | {r['name']} | {r['verdict']} | {short_sources(r)} | {first_comp(r)} |")
lines.append('')
lines.append('## Moved to other families')
lines.append('')
lines.append('| Card | To | Home there |')
lines.append('|---|---|---|')
for m in MOVED:
    tag = '' if m['primary'] else ' (arm only)'
    lines.append(f"| {m['id']}{tag} | {m['to_family']} | {m['home']} |")
lines.append('')
lines.append('## Unresolved conflicts')
lines.append('')
for c in unresolved:
    lines.append(f"- **{c['id']} {c['topic']}** ({c['status']}). {c['detail']} Proposal: {c['proposal']}")
lines.append('')
lines.append('## Resolved by this merge')
lines.append('')
for c in resolved:
    lines.append(f"- **{c['id']} {c['topic']}** ({c['status']}). {c['proposal']}")
lines.append('')
with open(OUT_MD, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))

print(json.dumps(counts, indent=1))
