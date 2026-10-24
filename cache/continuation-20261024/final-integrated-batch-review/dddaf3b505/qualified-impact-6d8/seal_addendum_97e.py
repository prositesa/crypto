"""Bounded offline addendum; does not replay the1005-row inventory or tests."""

import ast
import copy
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[4]
BASE = ROOT / '.cache/continuation-20261024'
BEFORE = BASE / 'linux-archives/P4-REPAIR13-6D8'
AFTER = BASE / 'linux-archives/P4-CLOSE-97E'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path)}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def defs(root, rel):
    tree = ast.parse((root / 'source' / rel).read_text(encoding='utf-8-sig'))
    result = {}

    def walk(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                result[name] = node
                walk(node.body, name + '.')

    walk(tree.body)
    return result


def norm(node):
    return ast.dump(node, include_attributes=False)


before = read(BEFORE / 'manifest.json')
after = read(AFTER / 'manifest.json')
assert after['head'] == '97e636807182ccfc19058232b848c98509e4faf6'
assert before['head'] == '6d8ed76a85e13ef929e2555a122c38b305b0094e'
assert len(before['files']) == len(after['files']) == 1279
changed = sorted(p for p in set(before['files']) | set(after['files']) if before['files'].get(p) != after['files'].get(p))
test_paths = [p for p in changed if p.startswith('tests/')]
assert len(changed) == 6 and len(test_paths) == 4
source_paths = [p for p in before['files'] if p.startswith('src/')]
assert len(source_paths) == 330
assert all(before['files'][p] == after['files'][p] for p in source_paths)
assert not [p for p in after['files'] if p.startswith('src/') and p not in before['files']]
for rel in test_paths:
    assert sha(BEFORE / 'source' / rel) == before['files'][rel]
    assert sha(AFTER / 'source' / rel) == after['files'][rel]

support = 'tests/unit/ctl/risk_support.py'
old_support = defs(BEFORE, support)
new_support = defs(AFTER, support)
support_callable_names = [n for n, node in old_support.items() if not isinstance(node, ast.ClassDef)]
assert all(norm(old_support[n]) == norm(new_support[n]) for n in support_callable_names)
assert set(new_support) - set(old_support) == {'ScenarioRiskWiring.catalog_contract'}

command = 'tests/unit/ctl/test_risk_command.py'
old_commands = defs(BEFORE, command)
new_commands = defs(AFTER, command)
changed_command_names = [n for n in old_commands if norm(old_commands[n]) != norm(new_commands[n])]
assert changed_command_names == ['test_r12_catalog_read_recovery_requires_a_fresh_native_publication']
assert set(new_commands) - set(old_commands) == {
    'test_r12_full_command_missing_or_conflicted_listing_remains_refused',
    'test_r12_catalog_read_recovery_requires_a_fresh_native_publication.check_contract',
}
positive = 'test_r12_check_computes_a_preview_on_one_native_public_graph'
assert norm(old_commands[positive]) == norm(new_commands[positive])

grid_specs = [
    ('tests/unit/risk/test_engine_gate_properties.py',
     'test_kr12_usdt_only_collateral_keeps_other_venue_entry_independent_of_basis',
     {90000: 9000, 110000: 11000, 95000: 9500}, [9000, 11000], [90000, 110000], 1),
    ('tests/unit/risk/test_risk_math_properties.py',
     'test_kr12_activation_keeps_the_independent_reference_and_trip_nav_laws',
     {95000: 9500, 105000: 10500, 99860: 9986}, [9500, 10500], [95000, 105000], 4),
]
grid_proofs = []
for rel, name, replacements, old_bounds, new_bounds, multiplier in grid_specs:
    old_defs = defs(BEFORE, rel)
    new_defs = defs(AFTER, rel)
    assert set(old_defs) == set(new_defs)
    assert [n for n in old_defs if norm(old_defs[n]) != norm(new_defs[n])] == [name]

    class RestoreGrid(ast.NodeTransformer):
        def visit_Constant(self, node):
            if isinstance(node.value, int) and not isinstance(node.value, bool):
                if node.value in replacements:
                    return ast.copy_location(ast.Constant(replacements[node.value]), node)
                # Only the unary-minus scaleb(-5) literal is changed in the body.
                if node.value == 5:
                    return ast.copy_location(ast.Constant(4), node)
            return node

    restored = RestoreGrid().visit(copy.deepcopy(new_defs[name]))
    assert norm(restored) == norm(old_defs[name])
    assert old_bounds[0] * 10 == new_bounds[0] and old_bounds[1] * 10 == new_bounds[1]
    grid_proofs.append({
        'path': rel, 'function': name, 'all_other_definitions_AST_exact': True,
        'entire_target_AST_exact_after_reversing_only_documented_integer_grid_and_scale': True,
        'old_tick_bounds': old_bounds, 'new_tick_bounds': new_bounds,
        'old_price_quantum': '1e-4', 'new_price_quantum': '1e-5',
        'physical_price_bounds_and_explicit_examples_exact': True,
        'old_grid_is_subset_of_new_grid': True,
        'old_finite_domain_size': (old_bounds[1] - old_bounds[0] + 1) * multiplier,
        'new_finite_domain_size': (new_bounds[1] - new_bounds[0] + 1) * multiplier,
        'money_assertions_and_original_fixture_calls_exact': True,
        'actual_final_10000_statistics_required_not_inferred_from_domain': True,
    })

# This is only the bounded four-file subset of the already frozen oracle index.
# Production target inventory is not recomputed: all330 production modules match.
prior_oracles = read(OUT / 'primary-oracle-applicability.json')
subset = [row for row in prior_oracles if row['path'] in test_paths]
for row in subset:
    old_defs = defs(BEFORE, row['path'])
    new_defs = defs(AFTER, row['path'])
    assert norm(old_defs[row['scope']]) == norm(new_defs[row['scope']])

run = AFTER / 'P4-CATALOG-CONTRACT7'
wrapper = read(run / 'result.json')
log = (run / 'run.log').read_text(encoding='utf-8-sig')
records = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in log.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
assert len(records) == 1
assert wrapper['head'] == after['head'] and wrapper['exit'] == 0 and wrapper['source_unchanged'] is True
assert records[0]['steps']['pytest-B']['report']['outcomes'] == {'passed': 7}
assert sha(run / 'run.log') == wrapper['log_sha256']

result = {
    'status': 'BOUNDED_6D8_TO_97E_ADDENDUM_SOURCE_AND_NATIVE7_QUALIFIED_FINAL_PHASE_OPEN',
    'before': {'head': before['head'], 'manifest': pin(BEFORE / 'manifest.json')},
    'after': {'head': after['head'], 'manifest': pin(AFTER / 'manifest.json'), 'files': 1279},
    'parent_qualified_impact': pin(OUT / 'qualified-impact.json'),
    'root_checkpoint': pin(BASE / 'gate-closure-A70/final-evidence-fixes-checkpoint.json'),
    'exact_delta': [{'path': p, 'before_sha256': before['files'][p], 'after_sha256': after['files'][p]} for p in changed],
    'production': {'all330_src_files_byte_exact_6d8': True, 'new_or_removed_src_paths': 0,
                   'prior1005_target_inventory_replayed': False,
                   'prior1031_dispositions_and_source-bound_target_qualifications_preserved': True},
    'catalog_contract': {
        'support_all_original_callable_ASTs_exact': len(support_callable_names),
        'only_added_support_method': 'ScenarioRiskWiring.catalog_contract',
        'native_preparation': 'Real build_virtual_account_runtime, normal clock/service/repository, native market source/hub binding and two ordinary USD-M/COIN-M fetch_listing calls before the separate helper retry window.',
        'no_donated_financial_judgment': 'No risk listing/spec/clock sample/verdict is fabricated by the added method. Native _bootstrap_risk_listings and actual concurrent refresh publications remain the judge; no readiness jobs are started inside the helper-contract test.',
        'witness_split': 'Three original conflict/missing shapes now directly assert exact native listing publication/no-publication,2/3/1 reads, actual root-conflict refreshes and no ledger/record writes. Two full-command adverse controls preserve EXIT_CHECK_FAILED and INSTRUMENT_UNMAPPED plus no reservation/ledger/record. The two original PAPER/SIM native full-command previews are AST exact.',
        'precise_limit': 'The recovered one-conflict helper case proves listing publication, not a new full-command APPROVED result for that conflict shape. Existing actual full-command positive previews remain separate and unchanged. Product deadline/default/wiring bytes are unchanged.',
        'teardown': 'Added catalog_contract always awaits native hub.stop; resources context closes real fixture HTTP and fake stream transport; tests assert both closed.',
        'native7': {'result': pin(run / 'result.json'), 'log': pin(run / 'run.log'),
                    'exit': 0, 'passed': 7, 'pytest_reported_seconds': 27.02,
                    'source_unchanged': True, 'full_native_result': records[0]},
    },
    'property_density_only': grid_proofs,
    'old_H4_primary_oracle_subset': {'previous_index': pin(OUT / 'primary-oracle-applicability.json'),
        'only_four_changed_test_files_inspected': True, 'selected_primary_selectors_in_these_files': len(subset),
        'all_selected_primary_functions_AST_exact': True,
        'actually_changed_property_functions_are_not_old1005_primary_selectors': True},
    'inherited_runtime_bounds': {
        'ARM1102': 'Still historical A70 ARM evidence;97E is not a new ARM run. Production exact6d8 and bounded prior delta qualifications remain; two new generator grids need actual final property statistics.',
        'public_CHECK56': 'Still actual DDD CLI1 REJECTED/weight56. All production transport/budget/wiring bytes match6d8/DDD where previously qualified; no new network run or below40 claim.',
        'whole_gate_resource_concern': pin(OUT / 'whole-gate-resource-concern.json'),
        'no_OOM_or_memory_fix_claim': True,
    },
    'open': ['Required final coherent-source authoritative gate pair and actual final10k property statistics.',
             'OldDDD -9/no report near4GiB remains observed, with no causal source or kernel OOM proof.',
             'Final report and one integrated batch formal closure; old RED/INFRA outcomes stay preserved.'],
    'new_mutant_executions': 0, 'new_mutation_credit': 0, 'old1005_replay': 0,
    'project_imports': 0, 'tests_executed_by_this_review': 0, 'source_writes': 0,
    'Git_or_Docker_actions': 0, 'H4_full_gate_acceptance': False, 'phase4_acceptance': False,
}
path = OUT / 'addendum-97e.json'
path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'receipt': pin(path), 'production_files_exact': len(source_paths),
                  'old_primary_subset_AST_exact': len(subset), 'native7': 7, 'grid_proofs': grid_proofs}, indent=2))
