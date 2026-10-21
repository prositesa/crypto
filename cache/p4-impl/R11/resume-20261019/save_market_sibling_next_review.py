import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/p4-impl/R11/resume-20261019'
paths = ['src/trader/risk/stage_a.py', 'src/trader/risk/market_source.py', 'src/trader/admin/ctl/market_source.py', 'src/trader/admin/ctl/virtual_account.py', 'src/trader/admin/ctl/market_real_wiring.py', 'src/trader/risk/paper_config.py', 'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_stats.py', 'src/trader_domain/risk_inputs.py', 'src/trader_domain/clock_plan.py', '.cache/reconciliation/pending/lane-newfiles.patch']
receipt = {
    'schema': 'same-r11-next-native-stage-a-source-review-v1',
    'status': 'READ_ONLY_REVIEW_NOT_ADOPTED_OR_IMPLEMENTED; future exact source claim required',
    'reviewer': 'stage_a_review, root independently retained source pins',
    'completedPrerequisite': 'Genuine MarketHub sibling prepublication/currentness controls now38LinuxPASS; market-sibling-root-result-v1.json',
    'originalRecommendation': 'next-guard-following-r11-slice-v1.json sha2564a71b30e5d2b951610cf5f5f1685a57b0ac2876cf4de9e6bbb33fb72cecdbcc5',
    'smallestSuggestedScope': {
        'new': 'src/trader/risk/inputs.py private owned acquisition and retained originals',
        'bridge': 'Narrow BinanceMarketSource operation/factory in src/trader/admin/ctl/market_source.py using its retained _bundle/_controller/_hub and repository.market_source()._owner; preserve actual native links and operations',
        'configuration': 'Existing original active PaperConfigurationOwner method; no second full config DTO or replay of the ended loader',
        'time': 'Original SystemClock read bracket and existing compiled clock arithmetic from actual same-bundle offset; BarClock floor corrected UTC/ceil uncertainty from start; check chronology and source identity after all copies/reads',
        'reuse': 'Call unchanged derive_inputs only with genuinely acquired required originals; capture_stage_a_from_context only after real context exists',
        'lifecycle': 'Existing HubParts permits same runtime.clock_bundle without changing VirtualAccountRuntime or _Root schema. Do not silently start a hub/task/network lifecycle',
    },
    'mapping': {
        'currentMain': 'No coin_map.py or native CoinMappingFacts producer; MarketHub six reference roles are monitoring roles, not authenticated CoinKey map',
        'preservedOriginal': '.cache/reconciliation/pending/lane-newfiles.patch: coin_map newfile diff421, reference_of1142, build_coin_map1507, tests2731',
        'partialReusePossible': 'Pure coin_map kernel depends only on existing contract_family/exchange_models/risk_intent.ReferenceSymbol/venues; independent review of kernel+tests/support/fixtures can precede other18-path integration. Production still needs four original map.* class-C values, real same-owner listings/marks/M1 and original-source times',
        'limits': 'A collector can honestly return unavailable on missing owned mapping, but this is not a completed positive Stage A path. Do not implement an always-unavailable placeholder as completed integration',
        'hazards': ['CoinMap and CoinMappingFacts are values, not ownership proofs', 'Rebuilding old listing data with build_coin_map(as_of_ms=now) fabricates recency', 'reference_symbol may be a synthetic authority name for OKX; source bars require reference_of(...).key', 'MV2 crypto and TradFi namespaces must not collapse same text e.g. CAT'],
    },
    'unresolvedIntegration': [
        'OwnedSeries.original_observed_mono_ns=None cannot be retagged as fresh completeness observation',
        'Nonflat actual owned positions/orders and candidate+every-book symbol coverage remain unproved',
        'derive_inputs at400-434 emits instrument rows keyed by CoinSeries.reference; evaluator requests derived.instrument(spec.key) at1492/1509. An extra decision_bars entry alone does not produce a nonreference instrument row. Repeating CoinSeries per instrument conflicts with one-series-per-coin scenarios. Resolve semantics explicitly without silently altering unchanged risk arithmetic',
        'FeeSource observed time/age, full effective18P, atomic evaluated admission, durable orders/protection, Linux vault and configured e-mail delivery remain later work',
    ],
    'sourcePins': {name: {'bytes': (root/name).stat().st_size, 'sha256': hashlib.sha256((root/name).read_bytes()).hexdigest()} for name in paths},
    'execution': {'trackedWrites': False, 'productImports': False, 'tests': False, 'mappingIntegration': False},
}
target = cache/'market-sibling-stage-a-next-source-review-v1.json'
target.write_text(json.dumps(receipt, indent=2)+'\n')
handoff = root/'docs/HANDOFF.md'
raw = handoff.read_bytes()
text = raw.decode('utf-8')
old = 'NEXT production scope is still UNCLAIMED: review/adopt native Stage A source design after genuine dependencies.'
new = 'NEXT production scope is still UNCLAIMED: read market-sibling-stage-a-next-source-review-v1.json (pinned read-only StageA review, not implementation), then review/adopt native source design. Its key unresolved nonreference-instrument ambiguity: derive_inputs emits reference-keyed rows but sizing requests each actual instrument key; extra decision_bars alone is insufficient and duplicate CoinSeries violates coin uniqueness. Preserve this debt instead of changing arithmetic silently.'
assert text.count(old) == 1
text = text.replace(old, new, 1)
proof_note = 'Final selected publication v1 independently verified12/12 current main/cache/SAME-memory bytes at main8b815ba2/sync-state93cadd16; that is the earlier documentation epoch, not a whole-cache claim. This late next-review note and pinned review are a subsequent documentation epoch; final v2 proof follows sync without further tracked edits. '
anchor = 'Selected old publication receipts primary53+auxiliary44 allExact'
assert text.count(anchor) == 1
text = text.replace(anchor, proof_note + anchor, 1)
handoff.write_bytes(text.encode('utf-8'))
print(json.dumps({'nextReview': str(target), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'handoffLateNote': True}))
