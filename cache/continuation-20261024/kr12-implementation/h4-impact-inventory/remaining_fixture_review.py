"""Seal read-only applicability of the remaining 21 historical primary fixtures."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).parent
FINAL = ROOT / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70/source'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def definition(path, name):
    found = [node for node in ast.walk(ast.parse(path.read_text(encoding='utf-8')))
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name]
    assert len(found) == 1, (path, name, len(found))
    return found[0]

def normalized(node):
    return ast.dump(node, include_attributes=False)

groups = load(HERE / 'integrated-a70-changed-scope-fixture-groups.json')
skip = {'tests/unit/risk/test_collector.py', 'tests/unit/risk/test_engine_aggregate.py',
        'tests/unit/risk/test_engine_limit_properties.py'}
selected = {key: g for key, g in groups.items() if g['path'] not in skip}
pairs = sorted({(g['path'], g['function']) for g in selected.values()})
assert len(pairs) == 21

contexts = {
 'tests/unit/ctl/test_risk_engine_wiring.py': 'Original runtime/_args uses native BinanceClockBundle and no custom venue rows. _rig derives entry_case, retimes only owned clock/book, constructs venue_sources_of(inputs,BINANCE,...), and supplies only Binance entry ports. The native runtime owns its Binance genesis account. No settlement reader is supplied. _collect retains no actual KrakenUSD pool, removes optional FX terms and supplies old None settlement/basis plus absent None history. The two tests preserve actual native SIMULATION dry_run/collected settings behavior.',
 'tests/unit/risk/test_book.py': 'btc_inputs uses explicit make_account (default BINANCE), ordinary USDT pool and coin_pool(COIN_M,BTC,.05); coin_short uses the BTCUSD_PERP instrument, BTC isolated margin and SHORT50. Other BTC_SPECS are Binance USD_M/COIN_M, not a Kraken account. Coin index and exact inverse delta remain the old path; required converter owner context is COIN_M, so the new KrakenUSD parity clause is false.',
 'tests/unit/risk/test_engine_family_gates.py': 'The selected Saturday witness calls family_case(family_spec(XAU,TRADIFI_PERPETUAL)). That factory uses BinanceUSD_M/USDT; only the original real captured trading schedule changes. No aggregate override or Kraken component exists, so new settlement gates return before changing the original SESSION_CLOSED refusal.',
 'tests/unit/risk/test_engine_gate_properties.py': 'The selected @given uses flawed_entries: only action/side/book/authority kind/authority flaw vary. SPEC is family_spec(BTC,CRYPTO_PERPETUAL). ai_entry constructs family_case(SPEC) with optional same-symbol Binance held or working entry; flawed changes only intent/registry/guard timing/margin. No account venue or margin asset is generated. All books/actions keep the original BinanceUSD_M/USDT inputs, absent settlement metadata and default policy flags.',
 'tests/unit/risk/test_families.py': 'The inverse grid witness decorators are COIN_M_PERPETUAL/COIN_M_DELIVERY x BTC/ETH x LONG/SHORT; family_case creates Binance stable USDT and own BTC/ETH collateral pools. The zero collateral delta witness explicitly uses ETH linear + BTC inverse and _collateral_wallets(USD_M/USDT,COIN_M/BTC). Held inverse rows carry BTC margin, no KrakenUSD component or aggregate argument.',
 'tests/unit/risk/test_hardening_arithmetic.py': '_third_coin_case is Binance COIN_M BTC face100 price3 with USD_M/USDT9700 plus COIN_M/BTC100. The two original whole-margin/fee Fraction oracles vary only the exact fee/candidate arithmetic; _third_coin_pool_cap uses that spec and original venue equity10000. No USD margin asset or Kraken account can activate the new parity branch.',
 'tests/unit/risk/test_kill_switch.py': 'The selected stale-mark witness constructs RiskObservation and NavLedger directly, without RiskInputs, accounts or FX policy. reference_flow is omitted/None. The separately sealed default-path AST reduction proves old _observe/NavLedger behavior for that exact omitted optional value; stale/reconciled/floor/HWM assertions remain unchanged.',
 'tests/unit/risk/test_portfolio.py': 'The first three selected portfolio witnesses use the already sealed original _held_case/_collector/_terms graph: BinanceUSD_M/USDT SOL entry, XRP position and ETH reservation. The static-book witness builds pending_world from a native BinanceClockBundle; _usd_row is BTCUSDT/USDT and _coin_row is BinanceCOIN_M BTCUSD_PERP/BTC. Its explicit venues map has only BINANCE:owner; no Kraken account/settlement port is read. Source file also contains unrelated realBybit tests: no whole-file Binance-only claim is made.',
 'tests/unit/risk/test_r10_gate_contracts.py': '_approved_case explicitly builds BTC/ETH/XRP CRYPTO_PERPETUAL (BinanceUSD_M), USDT9000 plus USDC1000 pools, original held positions and ETH/XRP reservations. The four selected tests change only duplicate downward factors, explicit old gate fields, guard-origin and virtual-identity metadata. No settlement policy keyword/component is supplied. Conditional old policy_hash reduction applies; added optional fields are excluded when None.',
 'tests/unit/risk/test_r10_mutation_controls.py': '_flat_case is family_case(family_spec(BTC,CRYPTO_PERPETUAL),100), hence BinanceUSD_M/USDT. The selected original schema-extra control adds only benchmark/goal/objective aliases to model documents; the new typed fields do not admit any alias or weaken extra=forbid. Old class-body default reduction and original forbidden fields remain exact.',
 'tests/unit/risk/test_state.py': 'The selected withdrawal property uses NavLedger.start(200).mark(300).flow(withdrawal) with the old one-argument API, no reference_delta argument. Existing flow defaults reference_delta to the original delta, preserving R/E/unit/NAV arithmetic and exact old serialization for omitted optional fields. No settlement valuation is invoked.',
 'tests/unit/risk/test_verify_independence.py': '_case uses make_inputs(default BinanceUSD_M/USDT), VenueActivationFacts(BINANCE), manually built old EvaluationPolicy with no settlement values. The selected coin-wallet witness adds a BinanceCOIN_M BTC pool and BTC reservation, and publishes only VenueId.BINANCE in PaperAccount. It varies account headroom and exact BTC index conversion, not USD parity. Required converter owner kwargs follow original pool/reservation/spec COIN_M; new KrakenUSD predicate is false.',
}
assert {p for p, _ in pairs} == set(contexts)

function_proofs = []
for rel, name in pairs:
    current = definition(FINAL / rel, name)
    historical = []
    for key, g in selected.items():
        if (g['path'], g['function']) != (rel, name):
            continue
        old = Path(g['original_source']) / rel
        assert normalized(definition(old, name)) == normalized(current), (old, name)
        historical.append({'group': key, 'native_pack': g['native_pack'],
                           'original_file_sha256': sha(old), 'selectors': g['original_selectors'],
                           'payload_ids': g['affected_payload_ids']})
    function_proofs.append({'path': rel, 'function': name,
        'current_file_sha256': sha(FINAL / rel), 'lines': [current.lineno, current.end_lineno],
        'AST_sha256': hashlib.sha256(normalized(current).encode()).hexdigest(),
        'historical': historical, 'concrete_fixture_and_branch_reasoning': contexts[rel]})

helpers = {
 'tests/unit/ctl/test_risk_engine_wiring.py': ['runtime', 'defaults', '_runtime', '_settings', '_rig', '_engine'],
 'tests/unit/ctl/test_paper_config_wiring.py': ['_args'],
 'tests/unit/ctl/virtual_account_support.py': ['config', 'pending_world'],
 'tests/unit/risk/test_virtual_account.py': ['_usd_row', '_coin_row'],
 'tests/unit/risk/test_book.py': ['coin_pool', 'coin_short', 'btc_inputs'],
 'tests/unit/risk/book_support.py': ['held', 'book_inputs'],
 'tests/unit/risk/test_engine_gate_properties.py': ['FlawedEntry', 'flawed_entries', 'ai_entry', 'flawed'],
 'tests/unit/risk/test_families.py': ['_collateral_wallets'],
 'tests/unit/risk/test_hardening_arithmetic.py': ['_third_coin_case', '_third_coin_pool_cap'],
 'tests/unit/risk/test_r10_gate_contracts.py': ['_approved_case'],
 'tests/unit/risk/test_r10_mutation_controls.py': ['_flat_case'],
 'tests/unit/risk/test_verify_independence.py': ['_case'],
 'tests/unit/risk/input_support.py': ['make_pool', 'make_account', 'make_inputs', 'make_position', 'make_reservation'],
 'tests/unit/risk/family_support.py': ['family_spec', 'family_case'],
}
roots = sorted({g['original_source'] for g in selected.values()})
helper_proofs = []
for rel, names in helpers.items():
    for name in names:
        current = definition(FINAL / rel, name)
        old_pins = {}
        for root in roots:
            old = Path(root) / rel
            assert normalized(definition(old, name)) == normalized(current), (old, name)
            old_pins[root] = sha(old)
        helper_proofs.append({'path': rel, 'name': name,
            'current_file_sha256': sha(FINAL / rel), 'lines': [current.lineno, current.end_lineno],
            'AST_sha256': hashlib.sha256(normalized(current).encode()).hexdigest(),
            'historical_file_pins': old_pins})

constant_names = {
 'tests/unit/risk/test_engine_gate_properties.py': {'SPEC'},
 'tests/unit/risk/test_book.py': {'BTC_SPECS', 'BTC_PERP_COIN'},
 'tests/unit/risk/test_families.py': {'INVERSE_FAMILIES'},
 'tests/unit/ctl/test_risk_engine_wiring.py': {'BOOKS'},
}
constant_proofs = []
for rel, names in constant_names.items():
    def find(path, name):
        nodes = [n for n in ast.parse(path.read_text(encoding='utf-8')).body
                 if isinstance(n, (ast.Assign, ast.AnnAssign)) and any(
                     isinstance(x, ast.Name) and x.id == name
                     for target in (n.targets if isinstance(n, ast.Assign) else [n.target])
                     for x in ast.walk(target))]
        assert len(nodes) == 1, (path, name)
        return nodes[0]
    for name in sorted(names):
        current = find(FINAL / rel, name)
        for root in roots:
            assert normalized(find(Path(root) / rel, name)) == normalized(current)
        constant_proofs.append({'path': rel, 'name': name,
            'AST_sha256': hashlib.sha256(normalized(current).encode()).hexdigest(),
            'current_file_sha256': sha(FINAL / rel)})

result = {
 'status': 'REMAINING21_CONDITIONAL_FIXTURE_SOURCE_REVIEW_CLOSED_ROOT_REBIND_PENDING',
 'integrated_head': 'a70bb5ec662869300df12c7ccb26ac5d44cfc024',
 'integrated_inventory_sha256': sha(HERE / 'integrated-a70-inventory.json'),
 'group_inventory_sha256': sha(HERE / 'integrated-a70-changed-scope-fixture-groups.json'),
 'default_path_proof_sha256': sha(HERE / 'default-path-and-constants-proof.json'),
 'selected_group_keys': sorted(selected), 'primary_function_count': len(function_proofs),
 'function_proofs': function_proofs, 'direct_helper_proofs': helper_proofs,
 'finite_fixture_constants': constant_proofs,
 'manual_scope': 'Only the21 remaining distinct actual original primary functions, their named constructors and finite domains. Source and decorated function ASTs compared against each historical native group. No whole-file domain inference and no new test strength/kill claim.',
 'limitations': [
   'Old native drivers did not record arbitrary fixture object values or per-branch coverage; this is explicit source conditional reasoning, not invented runtime telemetry.',
   'Unchanged helper/primary source and inactive KrakenUSD predicates justify applicability only under the original selected fixture domains. Original acceptance sources/statuses remain untouched.',
   'Final later R12 clock-only delta and authoritative whole-source gate remain root obligations; this receipt does not accept a new phase or replace a current mutation trial.',
 ],
 'execution': {'project_imports': 0, 'tests': 0, 'mutants': 0, 'docker': 0, 'tracked_writes': 0},
}
out = HERE / 'remaining21-fixture-review.json'
out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out), 'functions': len(function_proofs),
                  'groups': len(selected), 'helpers': len(helper_proofs), 'constants': len(constant_proofs)}))
