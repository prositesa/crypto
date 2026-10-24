"""Static scoped proof and native selector proposal; never imports project modules."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-phase4-integration')
OUT = Path(__file__).resolve().parent
BASE = json.loads((OUT / 'before-pins.json').read_text(encoding='utf-8'))
PINS = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in BASE}
assert PINS == json.loads((OUT / 'static-before.json').read_text(encoding='utf-8'))

def dump(node):
    return ast.dump(node, include_attributes=False)

def definitions(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}

def named_nodes(tree):
    result = definitions(tree)
    for n in tree.body:
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            result[n.target.id] = n
        elif isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            result[n.targets[0].id] = n
    return result

trees = {}
patch = []
for p, pin in BASE.items():
    before = (OUT / 'before' / p).read_bytes()
    after = (ROOT / p).read_bytes()
    assert hashlib.sha256(before).hexdigest() == pin
    trees[p] = (ast.parse(before), ast.parse(after))
    patch.extend(difflib.unified_diff(before.decode('utf-8').splitlines(True),
        after.decode('utf-8').splitlines(True), fromfile='before/' + p, tofile='after/' + p))

replay = 'src/trader_domain/risk_replay.py'
old, new = (named_nodes(t) for t in trees[replay])
testtree = trees['tests/unit/risk/test_r11_context_v2.py'][0]
constants = {n.target.id: ast.literal_eval(n.value) for n in testtree.body
             if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
             and n.target.id in ('_V1_NAMES', '_V1_AST')}
capture = next(n for n in new['DecisionContext'].body
               if isinstance(n, ast.FunctionDef) and n.name == 'capture')
guard = ast.parse('if policy.settlement_limits is not None or policy.settlement_total_loss_fraction is not None:\n'
                 '    raise ValueError("v1 cannot store configured settlement policy; use v2")').body[0]
assert ast.get_docstring(capture) is not None
assert dump(capture.body[1]) == dump(guard)
del capture.body[1]
v1 = {}
for name in constants['_V1_NAMES']:
    assert dump(new[name]) == dump(old[name]), name
    v1[name] = hashlib.sha256(ast.dump(new[name]).encode()).hexdigest()
original_digest = hashlib.sha256(json.dumps(v1, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
assert original_digest == constants['_V1_AST']
other_changed = [name for name in old if name in new and dump(old[name]) != dump(new[name])]
assert set(other_changed) == {'_PayloadV2', 'DecisionContextV2'}
oldmethods, newmethods = (definitions(n) for n in (old['DecisionContextV2'], new['DecisionContextV2']))
changed_methods = [name for name in oldmethods if dump(oldmethods[name]) != dump(newmethods[name])]
assert set(changed_methods) == {'capture', 'evaluation_policy'}

test_proof = {}
for p, (a, b) in trees.items():
    if p == replay:
        continue
    x, y = definitions(a), definitions(b)
    changed = [n for n in x if dump(x[n]) != dump(y[n])]
    added = [n for n in y if n not in x]
    test_proof[p] = {'original_definitions': len(x), 'changed': changed, 'added': added,
                     'unchanged_original_definitions': len(x) - len(changed)}
assert test_proof['tests/unit/risk/test_inputs.py']['changed'] == []
assert test_proof['tests/unit/risk/test_r10_replay_context.py']['changed'] == [
    'test_all_policy_and_quantized_derived_fields_survive_typed_reconstruction']
assert test_proof['tests/unit/risk/test_r11_context_v2.py']['changed'] == [
    'test_all_twenty_v1_definition_asts_remain_exactly_the_pre_v2_baseline']
assert test_proof['tests/unit/risk/test_risk_aggregate.py']['changed'] == ['_forbidden_imports']

selectors = []
def select(file, *names):
    selectors.extend('tests/unit/risk/' + file + '::' + name for name in names)

select('test_inputs.py', 'test_no_input_field_has_a_default_or_a_float',
       'test_the_input_fields_of_the_example_cover_every_field_of_the_inputs')
select('test_r10_replay_context.py',
       'test_all_policy_and_quantized_derived_fields_survive_typed_reconstruction',
       'test_deserialized_full_context_replays_identical_answer_and_complete_audit_record',
       'test_fresh_isolated_child_replays_only_stored_bytes_with_no_fixture_or_stage_a')
select('test_r11_context_v2.py',
       'test_all_twenty_v1_definition_asts_remain_exactly_the_pre_v2_baseline',
       'test_genuine_complete_answers_and_all_citations_replay_exactly',
       'test_zero_sequence_is_a_real_citation_and_no_verifier_stamp_is_added_to_dry_results',
       'test_publishing_bound_positive_still_requires_independent_verification',
       'test_wrong_external_context_or_release_is_refused_before_evaluation',
       'test_fresh_child_executes_stored_only_context_with_private_bytecode_and_code_proof')
select('test_paper_fee_model.py', 'test_v2_replays_complete_model_policy_and_binds_original_metadata')
select('test_risk_aggregate.py', 'test_the_import_scan_sees_every_spelling',
       'test_the_layer_never_sizes_on_the_aggregate_equity')
for p in ('tests/unit/risk/test_r11_context_v2.py', 'tests/unit/risk/test_risk_aggregate.py'):
    selectors.extend(p + '::' + n for n in test_proof[p]['added'] if n.startswith('test_'))

selection = {'status': 'PROPOSED_NOT_EXECUTED', 'selectors': selectors,
             'expected_native_cases': 53, 'source_pins': PINS,
             'why': 'four actual native gate failures, new KR12 replay/typed/binding/legacy controls, '
                    'and affected original default V1/V2/independent/fresh-child paths only'}
(OUT / 'native-selection.json').write_text(json.dumps(selection, indent=2, sort_keys=True) + '\n', encoding='utf-8')
(OUT / 'production-and-tests.patch').write_text(''.join(patch), encoding='utf-8')
logs = {p: (OUT / p).read_text(encoding='utf-8') for p in
        ('ruff-stable.log', 'format-stable.log', 'mypy-stable.log')}
assert 'All checks passed!' in logs['ruff-stable.log']
assert '5 files already formatted' in logs['format-stable.log']
assert 'Success: no issues found in 5 source files' in logs['mypy-stable.log']
proof = {'status': 'SOURCE_FROZEN_STATIC_PASS_NATIVE_PENDING', 'owned_paths': list(BASE),
         'before_pins': BASE, 'final_pins': PINS,
         'v1_exact_guard': {'position': 'DecisionContext.capture.body[1], immediately after docstring',
                            'ast': dump(guard), 'removed_for_comparison_only': True},
         'original_twenty_definition_digest': original_digest,
         'other_nineteen_v1_definitions_exact': True,
         'normalized_v1_class_exact_except_asserted_guard': True,
         'changed_v2_methods': changed_methods, 'test_scope': test_proof,
         'static': {p: hashlib.sha256((OUT / p).read_bytes()).hexdigest() for p in logs},
         'selection': 'native-selection.json', 'expected_native_cases': 53,
         'legacy_probe': 'legacy-preimage-probe.json',
         'legacy_probe_limit': 'one Windows developer capture from hash-pinned preimage; '
                               'literal byte/hash acceptance remains pending native testcase',
         'runtime': 'NO PYTEST OR NATIVE EXECUTION BY AUTHOR; root checkpoint/archive required',
         'financial_kernels_changed': False, 'old_1005_campaign_rerun_required': False,
         'no_git_docs_or_index_writes': True}
(OUT / 'source-review.json').write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
assert PINS == {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in BASE}
print(json.dumps({'status': proof['status'], 'pins': PINS,
                  'receipt_sha256': hashlib.sha256((OUT / 'source-review.json').read_bytes()).hexdigest(),
                  'selection_sha256': hashlib.sha256((OUT / 'native-selection.json').read_bytes()).hexdigest()}, indent=2))
