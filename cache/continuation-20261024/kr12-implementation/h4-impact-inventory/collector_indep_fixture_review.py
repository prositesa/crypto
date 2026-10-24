"""Seal bounded fixture-source applicability reasoning, not new native credit."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
H4 = CACHE / 'h4-execution'
HERE = Path(__file__).parent
FINAL = CACHE / 'linux-archives/P4-INTEGRATED-A70/source'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def definition(path, name):
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise KeyError((path, name))
def norm(node): return ast.dump(node, include_attributes=False)

groups = read(HERE / 'integrated-a70-changed-scope-fixture-groups.json')
relative = 'tests/unit/risk/test_collector.py'
selected = [g for g in groups.values() if g['path'] == relative]
names = sorted({g['function'] for g in selected})
assert len(names) == 17
function_proofs = []
for name in names:
    current = definition(FINAL / relative, name)
    historical = []
    for g in selected:
        if g['function'] != name: continue
        original = Path(g['original_source']) / relative
        assert norm(definition(original, name)) == norm(current)
        historical.append({'native_pack': g['native_pack'], 'file_sha256': sha(original),
                           'selectors': g['original_selectors'], 'payload_ids': g['affected_payload_ids']})
    function_proofs.append({'function': name, 'current_lines': [current.lineno, current.end_lineno],
        'function_AST_sha256': hashlib.sha256(norm(current).encode()).hexdigest(),
        'current_file_sha256': sha(FINAL / relative), 'historical': historical,
        'context': 'Current function body and original parameters/decorators read. Every collection in these17 derives Binance family/entry/held/reduction facts; guard canary rows are not account snapshots. Reduction rig has a forbidden Bybit port but only original Binance account is permitted to be read.'})

helpers = {
    relative: ['_collector', '_terms', '_referenced', '_held_case', '_reduction', '_reducing_collector', '_bybit_account', '_two_venues'],
    'tests/unit/risk/input_support.py': ['make_pool', 'make_account', 'make_inputs', 'make_position', 'make_reservation'],
    'tests/unit/risk/engine_support.py': ['entry_case', 'on_book'],
    'tests/unit/risk/family_support.py': ['family_spec', 'family_case'],
    'tests/unit/risk/test_memory_store.py': ['_close_case'],
}
original_roots = sorted({g['original_source'] for g in selected})
helper_proofs = []
for rel, fnames in helpers.items():
    for name in fnames:
        current = definition(FINAL / rel, name)
        original_pins = {}
        for root in original_roots:
            path = Path(root) / rel
            assert norm(definition(path, name)) == norm(current), (root, rel, name)
            original_pins[root] = sha(path)
        helper_proofs.append({'path': rel, 'function': name, 'lines': [current.lineno, current.end_lineno],
            'AST_sha256': hashlib.sha256(norm(current).encode()).hexdigest(), 'current_file_sha256': sha(FINAL / rel),
            'original_file_pins': original_pins})

indep_cat = read(H4 / 'bundles/INDEP02-NATIVE-MAPPING-V2/catalogue.json')['mutations'][0]
protected = indep_cat['protected_oracle_and_manifest_whole_file_sha256']
assert all(sha(FINAL / p) == h for p, h in protected.items())
old_indep = Path(read(H4 / 'bundles/INDEP02-NATIVE-MAPPING-V2/bundle.json')['source'])
indep_rel = 'tests/integration/risk/test_guard_independence.py'
indep_helpers = ['_bridge', '_mirror_owned_inputs', '_measured_depth', '_assert_raw_fixture', '_raw_output']
for name in indep_helpers:
    assert norm(definition(old_indep / indep_rel, name)) == norm(definition(FINAL / indep_rel, name))
old_evaluate = old_indep / 'src/trader_domain/risk_evaluate.py'
old_verify = old_indep / 'src/trader_domain/risk_verify.py'
assert norm(definition(old_evaluate, '_fences')) == norm(definition(FINAL / 'src/trader_domain/risk_evaluate.py', '_fences'))
assert norm(definition(old_verify, '_guard_trade')) == norm(definition(FINAL / 'src/trader_domain/risk_verify.py', '_guard_trade'))

mv0_source = Path(read(H4 / 'bundles/MV0-M08-FOUR-SPELLINGS-CEF/bundle.json')['source'])
mv0_scanner = 'tests/architecture/test_venue_static.py'
assert sha(mv0_source / mv0_scanner) == sha(FINAL / mv0_scanner)
rules_rel = 'tests/architecture/rules/sources.py'
assert sha(mv0_source / rules_rel) == sha(FINAL / rules_rel)

result = {
    'status': 'BOUNDED_CONDITIONAL_FIXTURE_APPLICABILITY_REVIEW_CLOSED_ROOT_REBIND_DECISION_PENDING',
    'integrated_source_head': 'a70bb5ec662869300df12c7ccb26ac5d44cfc024',
    'integrated_inventory_sha256': sha(HERE / 'integrated-a70-inventory.json'),
    'default_path_proof_sha256': sha(HERE / 'default-path-and-constants-proof.json'),
    'collector_primary_functions': function_proofs, 'direct_fixture_helper_pins': helper_proofs,
    'collector_concrete_input_and_delta_reasoning': [
      'entry_case -> make_inputs/make_account -> BINANCE with USD_M/USDT pool. family_spec(CRYPTO) and _held_case preserve BinanceUSD_M/USDT for XRP position, SOL entry and ETH reservation; _referenced changes only reference_equity.',
      'The17 actual primary functions were read, not inferred from absence of the wordKraken. Their explicit venue port overrides remainBINANCE; fee-model, method/clock, authorization and guard changes do not create AccountState rows on another venue.',
      '_reduction -> _close_case preserves Binance own position/working entry. _reducing_collector configures BINANCE ownaccount and BYBIT forbidden port. Original INV20 early reduction branch never reads that other account, any settlement port or entry dependencies.',
      'The collector file generally is NOT Binance-only: _bybit_account and _two_venues explicitly create realBybit accounts for other tests. These constructors use BYBIT_LINEAR/USDT, never KrakenUSD; they are recorded without pretending every collector test is covered by the17-function read.',
      '_collector/_terms do not pass a SettlementReader or settlement policy values. New constructor defaults areNone; source optional-protocol validation short-circuits. _read sees no actualKrUSD pool, so needs_fx=False and makes no new reader call; all original awaited instrument/global/consent/outcome reads retain their order.',
      '_inputs selects settlementNone and basisNone, then supplies only the same oldNone values plus new omittedNone history. OriginalRiskInputs already had settlement/basis; new field omission/class AST reductions preserve input bytes. NewPolicy settlement values areNone and conditional hash insert does not execute.',
      'Original malformed statistics/movedbook/future bound/guard-selection mutation failures retain their original awaited read/refusal/assertion route. This is a source conditional applicability proof anchored to existing native causes, not another execution.',
    ],
    'INDEP02_native_G6_source_applicability': {
      'id': indep_cat['id'], 'historical_peer_sha256': 'f10ae5b07ce8f7cd715e88f0507be09d115499230cf1e8b96f3f090fc731ebd4',
      'protected_oracle_and_manifest_pins_all_exact': protected,
      'two_mutated_producer_functions_AST_exact': ['_EntryCase._fences', '_Check._guard_trade'],
      'ordinary_fixture_helpers_AST_exact': indep_helpers,
      'actual_context': '_bridge constructs family_spec BTC CRYPTO_PERPETUAL -> BinanceUSD_M/USDT, then on_book LIVE. _measured_depth alters only markets, _mirror_owned_inputs changes only policyguard/ceiling and authorization hashes; neither adds accounts. GuardFacts may name every venue, which is not RiskInputs.accounts.',
      'inactive_KR12_paths': 'There is no Kraken account, no aggregate argument and no new settlement policy/component data. Producer/raw settlement gates return immediately; nativeUSD parity branches arefalse; the USDT path returns the original amount. Aggregate conversion is not invoked. Default input/policy byte proofs apply.',
      'historical_cause_retained': 'Same complete two-function HUMAN omission chooses15.000 instead of the .001 ceiling result and same unchanged FakeGuard/guardPASS assertion catches categorical G6. This does not relabel the old unrelated0 trial, create an additional kill, or claim execution onA70.',
    },
    'MV0_four_transient_source_faults_applicability': {
      'scanner_sha256': sha(FINAL / mv0_scanner), 'rule_sources_sha256': sha(FINAL / rules_rel),
      'exact_original_scanner_and_seed_helpers_unchanged': True,
      'reason': 'The four scratch-source payloads are deliberately absent from immutable manifests. The unchanged scanner enumerates src Pythonfiles and unions per-file violations. Each exact unlisted ContractVenue branch is still a violation in its own scratch file; adding legitimate unrelated source files cannot erase that finding. Current baseline health remains the authoritative final gate obligation.',
      'extra_credit': 0,
    },
    'limits': [
      'This seals the17 collector functions, direct helper domains, one INDEP02 complete fault and four transientMV0 faults only. Other source-overlap groups retain explicit inventory/peer review until consolidated byroot.',
      'No arbitrary native baseline RiskInputs were serialized by the old driver, so none are invented here. Actual historical native causes remain on their pinned original sources.',
      'A subsequent R12 clock-only source change outside13 needs final manifest rebinding; these financial domain13 source conditions do not authorize changes in financial expressions.',
    ],
    'execution': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'docker': 0, 'tracked_source_or_old_receipt_writes': 0},
}
out = HERE / 'collector-indep-mv0-fixture-review.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out), 'collector_functions': len(names), 'helper_functions': len(helper_proofs), 'protected_indep_paths': len(protected)}))
