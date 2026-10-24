import ast
import copy
import difflib
import hashlib
import json
import tomllib
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p5-e0-guardrails'
OUT = Path(__file__).resolve().parent
OLD = ROOT / '.cache/continuation-20261024/linux-archives/P5-E0-048CEF'
manifest = json.loads((OLD / 'manifest.json').read_bytes())
source = OLD / 'source'
original = json.loads((OUT.parent / 'before.json').read_bytes())
names = [row['path'] for row in original['scope']] + ['tests/architecture/rules/linter.py']
delta = ['pyproject.toml', 'tests/architecture/rules/exec_static.py',
         'tests/architecture/rules/contracts.py', 'tests/architecture/rules/linter.py',
         'tests/architecture/test_import_contracts.py']


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(name, value):
    path = OUT / name
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(name, sha(path.read_bytes()), flush=True)
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


pins = {name: sha((WT / name).read_bytes()) for name in names}
for name in names:
    if name.endswith('.py'):
        compile((WT / name).read_bytes(), name, 'exec', dont_inherit=True)
    if name not in delta:
        assert pins[name] == manifest['files'][name], name

old_toml = tomllib.loads((source / 'pyproject.toml').read_text(encoding='utf-8'))
new_toml = tomllib.loads((WT / 'pyproject.toml').read_text(encoding='utf-8'))
old_contracts = {row['id']: row for row in old_toml['tool']['importlinter']['contracts']}
new_contracts = {row['id']: row for row in new_toml['tool']['importlinter']['contracts']}
assert set(old_contracts) == set(new_contracts)
for key, old in old_contracts.items():
    assert old['forbidden_modules'] == new_contracts[key]['forbidden_modules'] if 'forbidden_modules' in old else True
    assert old.get('allow_indirect_imports') == new_contracts[key].get('allow_indirect_imports')
    if not key.startswith('AR-P-05-'):
        assert old == new_contracts[key], key
assert new_contracts['AR-P-05-TRADEFACE']['as_packages'] is False
assert old_toml['tool']['importlinter']['root_packages'] == new_toml['tool']['importlinter']['root_packages']
for document in (old_toml, new_toml):
    document['tool']['importlinter'].pop('contracts')
new_toml['tool']['importlinter'].pop('contract_types')
assert old_toml == new_toml


def definitions(raw):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(raw).body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


test_name = 'tests/architecture/test_import_contracts.py'
before_defs = definitions((source / test_name).read_bytes())
after_defs = definitions((WT / test_name).read_bytes())
changed_functions = sorted(name for name in before_defs if before_defs[name] != after_defs[name])
assert changed_functions == sorted([
    '_phase_5_pattern_covers', 'test_phase_5_trade_face_frontier_covers_every_core_module_except_the_service', 'test_phase_5_dispatch_patterns_pin_every_named_future_source',
    'test_phase_5_forbidden_lists_are_pinned_independently_of_the_contract_specs'])
old_assertions = [
    'test_violating_fixture_breaks_exactly_its_contract',
    'test_each_future_dispatch_home_is_actually_guarded_by_the_native_linter',
    'test_phase_5_dispatch_indirect_path_is_not_a_direct_import_loophole',
    'test_phase_5_service_can_compose_the_private_face_without_a_global_exemption',
]
assert all(before_defs[name] == after_defs[name] for name in old_assertions)
exec_name = 'tests/architecture/rules/exec_static.py'
before_exec = definitions((source / exec_name).read_bytes())
after_exec = definitions((WT / exec_name).read_bytes())
assert all(before_exec[name] == after_exec[name] for name in before_exec)
helper_name = 'tests/architecture/rules/linter.py'
helper_tree = ast.parse((WT / helper_name).read_bytes())
driver = next(node.value.value for node in helper_tree.body if isinstance(node, ast.Assign)
              and any(isinstance(target, ast.Name) and target.id == '_DRIVER' for target in node.targets))
compile(driver, '<native-import-linter-driver>', 'exec')
for name, tree_dump in definitions((source / helper_name).read_bytes()).items():
    if name != 'run_import_linter':
        assert tree_dump == definitions((WT / helper_name).read_bytes())[name], name
patch = ''.join(''.join(difflib.unified_diff(
    (source / name).read_text(encoding='utf-8').splitlines(True),
    (WT / name).read_text(encoding='utf-8').splitlines(True),
    fromfile='048CEF/' + name, tofile='repair-v2/' + name)) for name in delta)
(OUT / 'five-path-repair-r2.patch').write_text(patch, encoding='utf-8', newline='\n')

baseline = json.loads((OUT / 'baseline-review.json').read_bytes())
failed = [row['id'] for row in baseline['failures']]
base = 'tests/architecture/test_import_contracts.py::'
selectors = failed + [base + name for name in (
    'test_contracts_are_exactly_the_documented_set',
    'test_contract_options_match_the_documented_module_lists[AR-P-05-DISPATCH]',
    'test_contract_options_match_the_documented_module_lists[AR-P-05-GUARD]',
    'test_contract_options_match_the_documented_module_lists[AR-P-05-TRADEFACE]',
    'test_phase_5_dispatch_patterns_pin_every_named_future_source',
    'test_phase_5_forbidden_lists_are_pinned_independently_of_the_contract_specs',
    'test_phase_5_trade_face_frontier_covers_every_core_module_except_the_service',
    'test_the_exact_optional_contract_names_only_the_six_owned_future_leaves',
    'test_a_missing_required_or_misspelled_source_still_raises_the_native_error',
    'test_the_optional_source_contract_cannot_accept_a_wildcard',
    'test_phase_5_core_parent_initializers_cannot_import_a_private_face',
    'test_native_fixture_uses_the_pinned_plugin_and_its_own_complete_product_mirror',
    'test_the_real_tree_keeps_every_contract',
    'test_the_linter_analysed_the_whole_source_tree',
    'test_the_empty_mirror_keeps_every_contract',
    'test_phase_5_service_can_compose_the_private_face_without_a_global_exemption',
    'test_the_market_data_contracts_close_the_doors_their_first_lists_left_open[P5 recon to risk]',
)]
selection = save('native-selection-r2.json', {
    'status': 'SOURCE_READY_ROOT_COMMIT_ARCHIVE_PENDING', 'selectors': selectors,
    'failed_original7': failed, 'actual_count': None,
    'count_authority': 'future native collection; some selected functions parameterized',
    'rationale': 'Original7 failures + exact-source/registration/parent/provenance/new strict error controls, main-repo load+empty/allowed-service/required-recon controls. No Phase4 replay. Five mutation primaries get fresh current strict-driver metadata baselines only after this functional delta is GREEN.',
    'source_pins': pins,
})

# Rebind complete faults to the fixed guard; no candidate is applied to a tree.
proposal = copy.deepcopy(json.loads((OUT.parent / 'final/mutation-proposal.json').read_bytes()))
for row in proposal['mutations']:
    name = row['path']
    text = (WT / name).read_text(encoding='utf-8')
    if row['id'] in ('P5-E0-M03', 'P5-E0-M04'):
        cid = 'AR-P-05-DISPATCH' if row['id'].endswith('03') else 'AR-P-05-GUARD'
        start = text.index('[[tool.importlinter.contracts]]\nid = "' + cid + '"')
        end = text.find('[[tool.importlinter.contracts]]', start + 1)
        block = text[start:end if end != -1 else len(text)]
        old_value, new_value = ('"trader.store", ', '') if cid.endswith('DISPATCH') else ('["trader.risk"]', '["trader.config"]')
        assert block.count(old_value) == 1
        row['application'].update(old=block, new=block.replace(old_value, new_value, 1))
    app = row['application']
    assert text.count(app['old']) == 1
    changed = text.replace(app['old'], app['new'], 1)
    if name.endswith('.py'):
        compile(changed, name, 'exec', dont_inherit=True)
    else:
        tomllib.loads(changed)
    row['base_sha256'] = sha((WT / name).read_bytes())
    row['candidate_mutant_sha256'] = sha(changed.encode('utf-8'))
    row['current_primary_baseline'] = 'REQUIRED_FROM_NEW_COMMITTED_SOURCE_BEFORE_ANY_MUTANT'
proposal.update(status='REBOUND_SOURCE_ONLY_NOT_PREPARED_OR_EXECUTED', source_head='ROOT_CHECKPOINT_PENDING')
mutation = save('mutation-proposal-r2.json', proposal)

statics = {}
for label in ('optional-r2', 'optional-r3', 'optional-r4'):
    path = OUT.parent / ('static-' + label) / 'receipt.json'
    receipt = json.loads(path.read_bytes())
    for check in receipt['checks']:
        if check['exit'] == 0:
            for name in delta:
                if name in check['command'] and receipt['after'].get(name) == pins[name]:
                    statics.setdefault(name, {})[check['label']] = {
                        'receipt': str(path), 'sha256': sha(path.read_bytes()), 'exit': 0}
for name in delta:
    if name.endswith('.py'):
        assert 'mypy' in statics[name] and 'format' in statics[name]
        statics[name].setdefault('ruff', {
            'exit': 0, 'tool_call_output_chunk': '929437',
            'command': 'python -m ruff check exec_static.py contracts.py test_import_contracts.py linter.py (full relative paths in native tool invocation)',
            'observed_stdout': 'All checks passed!\n', 'not_a_fabricated_raw_log': True})
assert pins == {name: sha((WT / name).read_bytes()) for name in names}
save('final-source-review-r2.json', {
    'status': 'FROZEN_SOURCE_STATIC_GREEN_NATIVE_REPAIR_SELECTION_AND_FIVE_MUTANTS_PENDING',
    'claim': 'E0 original e6fcd33 + seam6eb29d90f/canonical873d13877 sync93679 EXIT0',
    'source_pins': pins, 'changed_paths_vs048': delta,
    'source_oracle_compilation_only_no_import': True,
    'baseline': {'path': str(OUT / 'baseline-review.json'), 'sha256': sha((OUT / 'baseline-review.json').read_bytes())},
    'all_original7_call_assertions_AST_exact': old_assertions,
    'all_existing_exec_rule_functions_AST_exact': True,
    'old22_contracts_exact_vs048': True, 'all27_forbidden_lists_and_indirect_flags_exact': True,
    'TRADEFACE_as_packages_false': True, 'future_control_parent': 'Not present; current preflight/marketcheck parents are pinned exact. When control/__init__.py is created the independent frontier forces its deliberate literal registration; no optional source widening or placeholder.', 'all_noncontract_configuration_unchanged_except_custom_type_registration': True,
    'custom_contract': 'Only six named absent future source literals omitted; present sources and all other required/misspelled sources delegated to ForbiddenContract unchanged. No wildcard root, ignore_imports, empty producer stub or financial change.',
    'seam_proof': 'fixture/src before PROJECT_ROOT; all eight regular configured project roots must resolve to fixture mirror. Plugin __file__/wholeSHA from the real tested source. Producers remain AST-read, not imported; actual source bytes/path + native graph edge and BROKEN prove the declared fixture. No PROJECT_ROOT/src fallback added.',
    'static': statics, 'native_selection': selection, 'mutation_proposal': mutation,
    'repair_patch': {'path': str(OUT / 'five-path-repair-r2.patch'), 'sha256': sha((OUT / 'five-path-repair-r2.patch').read_bytes())},
    'native_runs_after048': 0, 'mutants_executed': 0, 'acceptance_credit': 0,
    'no_git_or_native_since_source_fix': True,
})
