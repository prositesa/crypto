"""Cache-only source/oracle eligibility audit; no project execution."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
H4 = CACHE / 'h4-execution'
HERE = Path(__file__).parent
CAT = HERE / 'catalogue.json'
PARENT = CACHE / 'kr12-implementation/mutations-v3/catalogue.json'
BUNDLE = H4 / 'bundles/KR12-14-0691'
ARCHIVE = CACHE / 'linux-archives/KR12-FOCUSED-0691ca070'
SOURCE = ARCHIVE / 'source'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def ah(node): return hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()
def nodes(text):
    found = {}
    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                found[name] = node
                walk(node.body, name + '.')
    walk(ast.parse(text).body)
    return found

catalogue, parent, bundle = read(CAT), read(PARENT), read(BUNDLE / 'bundle.json')
ledger_path = H4 / 'acceptance/first991.json'
ledger = read(ledger_path)
assert sha(CAT) == '377683c15b006de2d47cf250881028c12be3cd2fc2634e707fbf3c6898fbebd3'
assert sha(PARENT) == '943eff0c9bfde8965cc38a62fefb4e9202e46df643ed26c36c9561c97d1a13dc'
assert sha(ledger_path) == catalogue['accepted_inventory']['sha256']
assert len(ledger['kill_table']) == 991
assert len(catalogue['mutations']) == 14
assert sha(ARCHIVE / 'manifest.json') == catalogue['source_manifest_sha256'] == sha(BUNDLE / 'source-manifest.json')
assert sha(ARCHIVE / 'source.zip') == catalogue['source_archive_sha256']
assert bundle['source_head'] == catalogue['source_head'] == '0691ca07073a2114187176a2ccfba76153e4f2e1'
assert sha(BUNDLE / 'catalogue.json') == sha(CAT)
for name, expected in bundle['harness_sha256'].items():
    assert sha(BUNDLE / name) == expected

def signature(row):
    targets = row.get('targets') or [row]
    return tuple(sorted((t['path'], t.get('candidate_mutant_sha256', t.get('mutant_sha256'))) for t in targets))
accepted = {}
for row in ledger['kill_table']:
    accepted.setdefault(signature(row), []).append(row['id'])

semantics = {
  1: 'The signed USD residual is incorrectly marked USDT, so adverse FX conversion disappears. The independent Fraction bound covers both residual signs and prices .95/1.05 under an adverse ambient context; a wrong numeric value reaches its assertion.',
  2: 'Activation reference is replaced by native USD capital198.72936 while aggregate equity/units remain799. The literal native golden requires aggregate reference799 rather than798.72936.',
  3: 'The entry-only EXTREME test is broadened from candidate Kraken to any Kraken presence. Four originally valid Binance USDT entries at extreme prices must still approve with the unchanged venue quantity; the direct approval assertion detects the false block.',
  4: 'Only the UNKNOWN basis entry code is discarded. The named direct evaluate_gates test isolates settlement codes and expects FX_UNKNOWN for valid original UNKNOWN facts, even when unrelated ordinary gates also reject.',
  5: 'The native risk-reduction branch is made to reject EXTREME. The valid REDUCE fixture requires no entry dependencies and asserts APPROVED/RISK_REDUCING. UNKNOWN parameter remains unchanged; at least EXTREME is causally affected.',
  6: 'Replacing rank(level)>=rank(previous) byTrue drops the actual below-held hysteresis and immediately clears a retained block. The literal retained-history table includes half boundaries,3599/3600 and one-level EXTREME clearing. This is not accepted K1-4 entering-level mutation.',
  7: 'Fresh USD flow is wrongly divided by raw p. The local Context(prec400) has no Inexact trap, so100/.95 becomes a finite wrong Decimal, not a precision exception. The Fraction oracle requires100 at.95 and downward converted delta at1.05; native venue collateral delta remains separately100.',
  8: 'Native venue flow is changed from haircut collateral USD delta198.72936 to deposited face quantity200. The actual flow_amounts result is asserted before native driver composition, and the subsequent real ledgers have separate reference/NAV assertions.',
  9: 'Previously booked aggregate R alone is revalued by current p on each observation, while E/units/NAV stay unchanged. The native no-flow quote-move test requires exact R10200 and empty flow IDs. Finite repeating R remains a valid ledger/record value; this is not a forged approval or precondition import fault.',
  10: 'The actual trip observation incorrectly uses stale adverse approval equity instead of p_last trip equity. Native repository CAS/collector/driver test requires actual aggregate equity292+usd, no total-loss trip and the fixed notice only after commit.',
  11: 'The half-basis clear condition is inverted. The mirrored literal retained-history table distinguishes near/at/outside half and3599/3600; this is a real clear-condition fault, distinct from removed hysteresis and retained timer.',
  12: 'The clear timer is retained when distance returns to half. Native history reset is directly asserted None; restarting and waiting3599seconds must still leave TWO_LEG_BLOCKED.',
  13: 'Whole nativeUSD equity replaces USDT component quantity*live haircut plus converted residual. The literal190.244USDT and independent T1.844 assertions cover fresh/stale and both sides of basis, so conversion of the collateral component cannot borrow p.',
  14: 'Stale p incorrectly marks a fresh-account valuation estimated. The signed negative-account test has actual p_last equity599 below R1000 total threshold, and requires native TOTAL_LOSS/FLATTEN; stale quote alone must not suppress this real trip.',
}
records = []
for index, row in enumerate(catalogue['mutations'], start=1):
    assert row['id'] == f'H4-KR12-K12-{index}'
    previous = parent['mutations'][index - 1]
    for key in ('id', 'path', 'application', 'base_sha256', 'candidate_mutant_sha256', 'primary_nodes', 'primary_causal_review'):
        assert row[key] == previous[key], (row['id'], key)
    source_path = SOURCE / row['path']
    assert sha(source_path) == row['base_sha256']
    text = source_path.read_text(encoding='utf-8')
    scope = nodes(text)[row['application']['scope']]
    lines = text.splitlines(keepends=True)
    start, end = scope.lineno - 1, scope.end_lineno
    span = ''.join(lines[start:end])
    app = row['application']
    assert span.count(app['old']) == app['expected_matches'] == 1
    mutant = ''.join(lines[:start]) + span.replace(app['old'], app['new'], 1) + ''.join(lines[end:])
    ast.parse(mutant)  # syntax only; never compile, import, write, or execute the mutant
    assert hashlib.sha256(mutant.encode()).hexdigest() == row['candidate_mutant_sha256']
    assert ah(scope) == row['current_scope_ast_sha256']
    assert not accepted.get(signature(row))
    primaries = []
    for selector in row['primary_nodes']:
        path, qualified = selector.split('::', 1)
        qualified = qualified.split('[', 1)[0].replace('::', '.')
        oracle_path = SOURCE / path
        oracle = nodes(oracle_path.read_text(encoding='utf-8'))[qualified]
        declared = row['primary_causal_review']
        assert sha(oracle_path) == declared['file_sha256']
        assert ah(oracle) == declared['definition_ast_sha256']
        primaries.append({'selector': selector, 'path': path, 'file_sha256': sha(oracle_path),
                          'qualified_name': qualified, 'AST_sha256': ah(oracle),
                          'source_lines': [oracle.lineno, oracle.end_lineno],
                          'assertion_sources': [ast.unparse(n.test) for n in ast.walk(oracle) if isinstance(n, ast.Assert)]})
    records.append({'id': row['id'], 'status': 'SOURCE_ORACLE_ELIGIBLE_NATIVE_CAUSE_REQUIRED',
                    'path': row['path'], 'source_sha256': sha(source_path),
                    'scope': app['scope'], 'scope_AST_sha256': ah(scope),
                    'candidate_mutant_sha256': row['candidate_mutant_sha256'],
                    'anchor_count': 1, 'hypothetical_text_AST_parses': True,
                    'first991_complete_target_duplicates': [],
                    'source_and_oracle_semantics': semantics[index], 'primary_oracles': primaries,
                    'restored_recheck_required': row.get('recheck_restored') is True,
                    'exception_import_setup_collection_credit': 0})
    assert row.get('recheck_restored') is True

result = {
    'status': 'INDEPENDENT_SOURCE_ORACLE_REVIEW_CLOSED_14_ELIGIBLE_NO_NATIVE_CREDIT',
    'catalogue_sha256': sha(CAT), 'parent_v3_sha256': sha(PARENT), 'sealed_bundle_sha256': sha(BUNDLE / 'bundle.json'),
    'source_head': catalogue['source_head'], 'archive_sha256': catalogue['source_archive_sha256'],
    'manifest_sha256': catalogue['source_manifest_sha256'], 'source_file_count_declared': 1260,
    'first991_sha256': sha(ledger_path), 'first991_count': 991,
    'full_complete_target_payload_duplicates_first991': 0,
    'all14_unique_scoped_anchors_current_files_and_oracle_AST_hashes_verified': True,
    'all14_recheck_restored': True,
    'unchanged_bundle_harness_pins_verified': bundle['harness_sha256'],
    'K12_9_validity_trace': {
      'current_fault_scope': 'SettlementDriver._transitions changes only aggregate reference_capital on quote observation; native E/units/NAV/HWMs/flow IDs remain original.',
      'ledger_validation': 'NavLedger.reference_capital is risk_records.ExactDecimal: finite Decimal/text only; no40-digit input-ABI limit here. _consistent checks E/units/NAV/HWM, never equality between R and E. Current finite positive wrongR passes those predicates.',
      'subsequent_native_path': '_observe calls NavLedger.mark -> model_validate full fields with same finite-only R. to_record uses plain_object and contract_family.decimal_text, which formats finite Decimals with f and strips trailingzeros without ambient rounding or a digit bound. Restoring the native record uses the same exact_decimal validator.',
      'proof_pins': {p: sha(SOURCE / p) for p in ('src/trader_domain/risk_state.py', 'src/trader_domain/risk_records.py', 'src/trader_domain/contract_family.py')},
      'remaining_runtime_requirement': 'Actual named assertion must still be observed, with native module origins, GREEN baseline/restored run and exact source restore. Source eligibility is not a claimed kill.',
    },
    'old_v1_v2': 'Preserved unexecuted bad K12-6 alias proposals,0credit. Current v3 maps the actual hysteresis fault; no stale kill is donated.',
    'rows': records,
    'execution': {'project_imports': 0, 'tests': 0, 'native_mutants': 0, 'docker': 0, 'source_writes': 0},
    'limits': 'Review covers source/oracle eligibility and sealed assembly only. Root owns release and actual baseline/causal/final-restore acceptance. Existing84 native functional cases were not rerun and are not mutation credit.',
}
out = HERE / 'mv14-source-review.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'path': str(out), 'sha256': sha(out), 'rows': len(records), 'bundle': result['sealed_bundle_sha256']}))
