"""Offline source/evidence binding only: never import project or run tests."""

import ast
import copy
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
BASE = ROOT / '.cache/continuation-20261024'
OUT = Path(__file__).resolve().parent
OLD_ARCHIVE = BASE / 'linux-archives/P4-R12-FINAL'
NEW_ARCHIVE = BASE / 'linux-archives/P4-REPAIR13-6D8'
A70_ARCHIVE = BASE / 'linux-archives/P4-INTEGRATED-A70'
OLD = OLD_ARCHIVE / 'source'
NEW = NEW_ARCHIVE / 'source'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def pin(path):
    return {'path': str(path), 'sha256': sha(path)}


def dump(name, value):
    path = OUT / name
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return pin(path)


def text(path):
    return path.read_text(encoding='utf-8-sig')


def normalized(node):
    return ast.dump(node, include_attributes=False)


PARSED = {}


def parsed(root, rel):
    key = str(root / rel)
    if key not in PARSED:
        source = text(root / rel)
        tree = ast.parse(source)
        definitions = {}

        def visit(body, prefix=''):
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = prefix + node.name
                    definitions[name] = node
                    visit(node.body, name + '.')

        visit(tree.body)
        PARSED[key] = source, tree, definitions
    return PARSED[key]


def scope_text(root, rel, scope):
    source, _, definitions = parsed(root, rel)
    if not scope:
        return source
    node = definitions.get(scope)
    if node is None:
        return None
    # Same full-line span used by the actual frozen mutation driver.
    return ''.join(source.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])


def definition_delta(rel):
    _, _, before = parsed(OLD, rel)
    _, _, after = parsed(NEW, rel)
    common = set(before) & set(after)
    return {
        'unchanged': sorted(n for n in common if normalized(before[n]) == normalized(after[n])),
        'changed': sorted(n for n in common if normalized(before[n]) != normalized(after[n])),
        'added': sorted(set(after) - set(before)),
        'removed': sorted(set(before) - set(after)),
    }


old_manifest = read(OLD_ARCHIVE / 'manifest.json')
new_manifest = read(NEW_ARCHIVE / 'manifest.json')
a70_manifest = read(A70_ARCHIVE / 'manifest.json')
old_files = old_manifest['files']
new_files = new_manifest['files']
changed = sorted(p for p in set(old_files) | set(new_files) if old_files.get(p) != new_files.get(p))
assert old_manifest['head'] == 'dddaf3b50576d68acd9c160b73c90c92e42835b2'
assert new_manifest['head'] == '6d8ed76a85e13ef929e2555a122c38b305b0094e'
assert len(changed) == 15 and len(old_files) == 1278 and len(new_files) == 1279
source_delta = []
for rel in changed:
    assert rel not in old_files or sha(OLD / rel) == old_files[rel]
    assert rel not in new_files or sha(NEW / rel) == new_files[rel]
    item = {'path': rel, 'before_sha256': old_files.get(rel), 'after_sha256': new_files.get(rel)}
    if rel.endswith('.py') and rel in old_files:
        item['definitions'] = definition_delta(rel)
    source_delta.append(item)
source_delta_pin = dump('source-delta.json', source_delta)

accepted_path = BASE / 'h4-execution/acceptance/first1005.json'
accepted = read(accepted_path)
accepted_rows = accepted['kill_table']
previous_rows = read(BASE / 'kr12-implementation/h4-impact-inventory/integrated-a70-rows.json')
kr12_path = BASE / 'h4-execution/packs/kr12-14-0691/catalogue.json'
kr12 = read(kr12_path)['mutations']
combined = {row['id']: row for row in previous_rows}
for row in kr12:
    assert row['id'] not in combined
    combined[row['id']] = {
        'id': row['id'], 'primary_nodes': row['primary_nodes'],
        'targets': [{'path': row['path'], 'application': row['application']}],
    }
assert len(combined) == 1005 == len(accepted_rows)
assert set(combined) == {row['id'] for row in accepted_rows}


def oracle_record(node):
    rel, *parts = node.split('::')
    scope = '.'.join(p.split('[', 1)[0] for p in parts)
    result = {'node': node, 'path': rel, 'scope': scope, 'whole_file_exact': old_files.get(rel) == new_files.get(rel)}
    if result['whole_file_exact']:
        result['function_AST_exact'] = True
    elif rel.endswith('.py') and rel in old_files and rel in new_files:
        _, _, before = parsed(OLD, rel)
        _, _, after = parsed(NEW, rel)
        result['function_found_before_after'] = scope in before and scope in after
        result['function_AST_exact'] = result['function_found_before_after'] and normalized(before[scope]) == normalized(after[scope])
    else:
        result['function_AST_exact'] = None
    return result


def target_record(target):
    rel = target['path']
    app = target.get('application', {})
    result = {'path': rel, 'application_kind': app.get('kind'), 'scope': app.get('scope'),
              'whole_file_exact': rel in old_files and rel in new_files and old_files[rel] == new_files[rel],
              'before_sha256': old_files.get(rel), 'after_sha256': new_files.get(rel)}
    if rel not in old_files and rel not in new_files:
        result['qualification'] = 'UNCHANGED_ABSENCE_OF_DECLARED_TRANSIENT_MUTANT_FILE'
        result['transient_target_absent_before_after'] = True
        return result
    if result['whole_file_exact']:
        result['qualification'] = 'UNCHANGED_TARGET_MODULE'
        return result
    if rel not in old_files or rel not in new_files:
        result['qualification'] = 'TRANSIENT_TARGET_AUTHORITY_PRESERVED_NO_DELTA_TO_DECLARED_FILE'
        return result
    before = scope_text(OLD, rel, app.get('scope'))
    after = scope_text(NEW, rel, app.get('scope'))
    old_anchor = app.get('old')
    if isinstance(old_anchor, str) and old_anchor:
        result['anchor_matches_before'] = before.count(old_anchor) if before is not None else None
        result['anchor_matches_after'] = after.count(old_anchor) if after is not None else None
        result['anchor_match_count_exact'] = result['anchor_matches_before'] == result['anchor_matches_after']
    if app.get('scope'):
        _, _, before_defs = parsed(OLD, rel)
        _, _, after_defs = parsed(NEW, rel)
        name = app['scope']
        result['scoped_AST_exact'] = name in before_defs and name in after_defs and normalized(before_defs[name]) == normalized(after_defs[name])
    elif old_anchor and before.count(old_anchor) == 1:
        anchor_line = before[:before.index(old_anchor)].count('\n') + 1
        _, _, defs = parsed(OLD, rel)
        owners = [(name, n) for name, n in defs.items() if n.lineno <= anchor_line <= n.end_lineno]
        if owners:
            name, n = min(owners, key=lambda item: item[1].end_lineno - item[1].lineno)
            _, _, after_defs = parsed(NEW, rel)
            result['resolved_anchor_owner'] = name
            result['resolved_owner_AST_exact'] = name in after_defs and normalized(n) == normalized(after_defs[name])
    if result.get('scoped_AST_exact') or result.get('resolved_owner_AST_exact'):
        result['qualification'] = 'UNCHANGED_ACTUAL_TARGET_AST_IN_CHANGED_MODULE'
    elif rel == 'src/trader/risk/settlement.py' and app.get('scope') == 'SettlementDriver._transitions':
        result['qualification'] = 'TWO_KR12_TARGETS_REQUIRE_EXACT_PRE_FLOW_CONSTRUCTION_EQUIVALENCE_BINDING'
    else:
        result['qualification'] = 'REVIEW_CHANGED_MODULE_ANCHOR_CONTEXT_EXPLICITLY'
    return result


impact = []
oracles = {}
for accepted_row in accepted_rows:
    row = combined[accepted_row['id']]
    primaries = accepted_row.get('primary_nodes', row.get('primary_nodes', []))
    for node in primaries:
        oracles.setdefault(node, oracle_record(node))
    impact.append({'id': row['id'], 'targets': [target_record(t) for t in row['targets']], 'primary_nodes': primaries})
impact_pin = dump('mutation-applicability.json', impact)
oracles_pin = dump('primary-oracle-applicability.json', list(oracles.values()))
targets = [t for row in impact for t in row['targets']]
changed_targets = [{'id': row['id'], **target} for row in impact for target in row['targets'] if not target['whole_file_exact'] and not target.get('transient_target_absent_before_after')]
changed_oracles = [r for r in oracles.values() if not r['whole_file_exact']]
assert all(t.get('anchor_match_count_exact', True) for t in changed_targets)
assert all(r.get('function_AST_exact') for r in changed_oracles)

# Prove the two changed-scope applications differ only by the already reviewed
# R8 move. No producer is executed and no counterfactual project file is written.
_, _, old_driver_defs = parsed(OLD, 'src/trader/risk/settlement.py')
_, _, new_driver_defs = parsed(NEW, 'src/trader/risk/settlement.py')
old_transition = old_driver_defs['SettlementDriver._transitions']
new_transition = new_driver_defs['SettlementDriver._transitions']
old_constructions = [n for n in ast.walk(old_transition) if isinstance(n, ast.Call)
                     and isinstance(n.func, ast.Attribute) and n.func.attr == 'model_validate'
                     and isinstance(n.func.value, ast.Name) and n.func.value.id == 'RiskState']
new_marks = [n for n in ast.walk(new_transition) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Name) and n.func.id == 'mark_pre_flow_equity']
assert len(old_constructions) == len(new_marks) == 1


class RestoreMovedConstruction(ast.NodeTransformer):
    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == 'mark_pre_flow_equity':
            return copy.deepcopy(old_constructions[0])
        return self.generic_visit(node)


transition_restored = RestoreMovedConstruction().visit(copy.deepcopy(new_transition))
assert normalized(transition_restored) == normalized(old_transition)
_, _, old_state_defs = parsed(OLD, 'src/trader_domain/risk_state.py')
_, _, new_state_defs = parsed(NEW, 'src/trader_domain/risk_state.py')
assert normalized(old_state_defs['_updated']) == normalized(new_state_defs['_updated'])
mark = new_state_defs['mark_pre_flow_equity']
expected_mark_return = ast.parse('return _updated(state, ledger=state.ledger.mark(equity, estimated=estimated))').body[0]
assert len(mark.body) == 2 and normalized(mark.body[1]) == normalized(expected_mark_return)
expected_mark_call = ast.parse('mark_pre_flow_equity(state, before, estimated=estimated)').body[0].value
assert normalized(new_marks[0]) == normalized(expected_mark_call)

_, _, old_replay_defs = parsed(OLD, 'src/trader_domain/risk_replay.py')
_, _, new_replay_defs = parsed(NEW, 'src/trader_domain/risk_replay.py')
old_v1 = old_replay_defs['DecisionContext']
new_v1 = copy.deepcopy(new_replay_defs['DecisionContext'])
capture = next(n for n in new_v1.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == 'capture')
expected_guard = ast.parse('if policy.settlement_limits is not None or policy.settlement_total_loss_fraction is not None:\n    raise ValueError("v1 cannot store configured settlement policy; use v2")').body[0]
assert normalized(capture.body[1]) == normalized(expected_guard)
del capture.body[1]
assert normalized(old_v1) == normalized(new_v1)
equivalence_pin = dump('exact-boundary-equivalence.json', {
    'R8': {'exactly_one_pre_flow_constructor_moved': True,
           'all_transition_AST_exact_after_reversing_only_that_call': True,
           'new_call': ast.unparse(new_marks[0]),
           'removed_call': ast.unparse(old_constructions[0]),
           'new_helper_return': ast.unparse(mark.body[1]),
           'old_updated_function_AST_exact': True,
           'old_updated_function': ast.unparse(old_state_defs['_updated']),
           'affected_accepted_mutation_ids': ['H4-KR12-K12-9', 'H4-KR12-K12-10']},
    'replay_V1': {'guard_at_capture_body_index': 1, 'guard': ast.unparse(expected_guard),
                  'entire_original_DecisionContext_class_AST_exact_after_removing_only_guard': True},
    'producer_or_test_execution': 0,
})


def native_log(path):
    content = text(path)
    records = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in content.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(records) == 1
    return {'log': pin(path), 'native_result': records[0]}


focused = []
for label, expected in [('P4-REPLAY13-NATIVE', 53), ('P4-R8-REPAIR13', 18), ('P4-PACKAGE13-NATIVE-R2', 4), ('P4-CATALOG-OBS13', 1)]:
    result_path = NEW_ARCHIVE / label / 'result.json'
    wrapper = read(result_path)
    evidence = native_log(NEW_ARCHIVE / label / 'run.log')
    assert wrapper['head'] == new_manifest['head'] and wrapper['exit'] == 0 and wrapper['source_unchanged'] is True
    native_steps = evidence['native_result']['steps']
    pytest = [v for k, v in native_steps.items() if k.startswith('pytest')]
    assert len(pytest) == 1
    report = pytest[0]['report']
    assert report['outcomes'] == {'passed': expected}
    focused.append({'label': label, 'wrapper': pin(result_path), 'source_unchanged': True,
                    'cases': expected, 'pytest_seconds': pytest[0]['seconds'], **evidence})
focused_pin = dump('focused-native-bindings.json', focused)

memory = []
for label, leg in [('P4-V1-FINAL', 'B'), ('P4-V2-FINAL', 'A')]:
    evidence = native_log(OLD / '.cache/linux-gate' / label / 'run-0001' / f'pytest-{leg}.log')
    content = text(OLD / '.cache/linux-gate' / label / 'run-0001' / f'pytest-{leg}.log')
    before_record = content.split('LINUX-GATE-RESULT ', 1)[0]
    memory.append({'label': label, 'leg': leg, 'last_progress_percent': re.findall(r'\[\s*(\d+)%\]', before_record)[-1],
                   'last_named_test_or_stack': None, 'reason_last_named_test_unknown': 'Quiet dot progress only; no native pytest report or traceback was written.', **evidence})
a70_baseline = native_log(A70_ARCHIVE / 'source/.cache/linux-gate/P4-H4-V1/run-0001/pytest-B.log')
a70_to_ddd = sorted(p for p in set(a70_manifest['files']) | set(old_files) if a70_manifest['files'].get(p) != old_files.get(p))
memory_pin = dump('whole-gate-resource-concern.json', {
    'status': 'OPEN_MEASURED_TERMINATION_CONCERN_NO_CAUSAL_OOM_VERDICT',
    'failed_legs': memory,
    'prior_A70_completed_leg': a70_baseline,
    'A70_to_DDD_exact_changed_paths': a70_to_ddd,
    'unchanged_gate_memory_limit': '4g',
    'unchanged_gate_timeout_seconds': 7200,
    'bounds': [
        'Exit -9 and RSS close to 4GiB are observations, not kernel/container OOM evidence.',
        'Retained quiet logs cannot identify the last executing node or exact full collection order without inventing a report.',
        'A70-to-DDD adds no changes to the three risk property source files, gate script, lock files, financial kernels or settlement code.',
        'WeightBudget lifetime counter is scalar and its old quota queue expires; new ticket once-refund metadata is per ticket, not a new append-only meter history.',
        'No retained traceback/profiler/allocation evidence binds the resource jump to any DDD source delta.',
        'This audit starts no tests, collection, process queries, Docker operations or reruns.'
    ],
})

preserved = [p for p in old_files if p.startswith('tests/safebox/frozen/') or p in [
    'tests/unit/risk/test_engine_gate_properties.py', 'tests/unit/risk/test_engine_limit_properties.py',
    'tests/unit/risk/test_risk_math_properties.py', 'src/trader/adapters/binance/budget.py',
    'src/trader/admin/ctl/risk_wiring.py', 'scripts/linux_gate.py',
]]
assert all(old_files[p] == new_files[p] for p in preserved)

summary = {
    'status': 'QUALIFIED_DDD_TO_6D8_SOURCE_APPLICABILITY_REVIEW_NOT_PHASE_OR_WHOLE_GATE_ACCEPTANCE',
    'scope': 'Only the coherent DDD-to-6d8 delta13 plus two documentation paths; old reviews and native causes are preserved, never relabeled as fresh executions.',
    'old_source': {'head': old_manifest['head'], 'files': len(old_files), 'manifest': pin(OLD_ARCHIVE / 'manifest.json')},
    'new_source': {'head': new_manifest['head'], 'files': len(new_files), 'manifest': pin(NEW_ARCHIVE / 'manifest.json')},
    'inputs': {'accepted_first1005': pin(accepted_path), 'prior991_metadata': pin(BASE / 'kr12-implementation/h4-impact-inventory/integrated-a70-rows.json'),
               'KR12_14_catalogue': pin(kr12_path)},
    'accounting_preserved': {'original_obligations': 1031, 'causally_covered_original_obligations': 1015,
        'documented_equivalences_zero_credit': 14, 'approved_supersessions_zero_credit': 2,
        'unique_accepted_payloads': 1005, 'original_task_payloads': 984, 'own20': 20, 'literal_INDEP02': 1,
        'new_mutant_executions': 0, 'new_mutation_credit': 0, 'aliases_extra_credit': 0},
    'computed': {'changed_paths': len(changed), 'substantive_paths': len([p for p in changed if not p.startswith('docs/')]),
        'added_paths': sorted(set(new_files) - set(old_files)), 'removed_paths': sorted(set(old_files) - set(new_files)),
        'payload_rows': len(impact), 'target_edits': len(targets), 'changed_module_target_edits': len(changed_targets),
        'target_qualifications': dict(Counter(t['qualification'] for t in targets if 'qualification' in t)),
        'all_changed_module_anchor_counts_exact': True,
        'unique_primary_selectors': len(oracles), 'changed_module_primary_selectors': len(changed_oracles),
        'changed_actual_primary_function_ASTs': [r for r in changed_oracles if not r.get('function_AST_exact')],
        'changed_module_target_rows': changed_targets,
        'changed_module_primary_rows': changed_oracles},
    'artifacts': {'source_delta': source_delta_pin, 'mutation_applicability': impact_pin,
        'primary_oracles': oracles_pin, 'focused_native': focused_pin, 'resource_concern': memory_pin,
        'exact_boundary_equivalence': equivalence_pin},
    'reused_review_authorities': [pin(BASE / p) for p in [
        'gate-closure-A70/kr12/repair/source-review.json',
        'gate-closure-A70/r8/static-receipt.json',
        'final-integrated-batch-review/dddaf3b505/a70-triage2/native-four-verification.json',
        'kr12-implementation/h4-impact-inventory/historical-scope-consolidation.json',
        'final-integrated-batch-review/dddaf3b505/h4-obligation-closure-proposed.json',
        'final-integrated-batch-review/dddaf3b505/runtime-evidence-review.json',
    ]],
    'qualified_changes': [
        {'area': 'R8 native pre-flow mark', 'conclusion': 'State construction moves to R8, not a changed financial operation. mark_pre_flow_equity(state,before,estimated) delegates the unchanged _updated(state,ledger=state.ledger.mark(before,estimated)); _updated is exactly the removed RiskState.model_validate construction. All61 old state definitions remain AST exact. K12-9/10 fault anchors remain outside the moved expression; no fault bypass is introduced. Existing native causal proofs are rebound by this expression equality, with18 current-source functional/writer controls, not donated as new mutant kills.'},
        {'area': 'Replay V1/V2', 'conclusion': 'Eight accepted replay target methods remain AST exact. V1 capture adds only the explicit configured-settlement refusal; native literal legacy bytes/hash and all19 other V1 definitions remain exact. V2 restores both independent optional metadata fields before native evaluation and independent verification.53 current-source controls cover genuine mixed USD aggregate, omission/change/reseal tampering, external anchors and independent optional values. Old default-policy mutant fixture domains remain guarded-off; no old accepted fault target is the new V2 metadata branch.'},
        {'area': 'Input/import oracles', 'conclusion': 'Two exact LEGACY-BYTES None-field exceptions and narrow typed/pure import grants repair stale schema/import assumptions. No floats, arbitrary defaults, whole-module calculation imports, aliases, wildcard or masked bad imports are granted. Existing financial primary assertions remain; new negative controls and native53+4 prove the narrowed guards.'},
        {'area': 'Safe-box package', 'conclusion': 'One docstring-only package marker and one append-only manifest FILE row. Existing37 rows/four lock pins and frozen guard75f67054 are exact. Native4 validates original source-package and protected manifest oracles.'},
        {'area': 'R12 catalog observation', 'conclusion': 'Only delegating test observers and richer assertion diagnostics; native bootstrap inputs/deadline, source publication and production wiring are unchanged. The originally failing parameter has current native1PASS. This does not establish the cause of its earlier full-suite scheduling failure, or prove future whole-suite timing stability.'},
    ],
    'preserved_file_pins': {p: new_files[p] for p in preserved},
    'prior_runtime_qualification': {
        'ARM1102': 'Retained actual A70 arm64 1102PASS is historical source evidence, not a new6d8 ARM run. DDD-to-6d8 leaves math kernels, three property files, frozen guard and old61 state definitions exact; newly touched boundaries have current native53+18+4. Rebind only within these explicit delta and fixture-domain limits; final batch remains open.',
        'public_CHECK56': 'Retained actual DDD public CLI1 REJECTED,147.2s,ASCII,measured cumulative weight56 remains truthful. budget and production risk_wiring bytes are exact on6d8; test-only catalog observers are absent from the actual public factory. The moved settlement mark is irrelevant to its Binance/no-Kraken-USD domain; V1/V2 replay is not its dry-run path. No fresh public run or below40 claim is made.',
        'thorough': 'All three40-property source files are exact DDD-to-6d8. Retained actual per-property statistics remain tied to their original source; this receipt makes no pending campaign terminal and creates no10k evidence.',
        'full_gates': 'A70 whole gates remain RED. OldDDD pair resource termination is OPEN and cannot be accepted. Focused passes do not substitute for required final same-coherent-source authoritative gate pair.'
    },
    'open_concerns': [
        'OldDDD legs -9/no report at41% with maxRSS4204948/4204900KiB under unchanged4g; causal source/OOM diagnosis is not established.',
        'R12 catalog targeted PASS is bounded evidence; original full-suite10s scheduling cause remains unproven. No deadline/product limit was changed.',
        'Final coherent-source required gate pair, actual complete thorough statistics, final report and one integrated batch remain formal closure prerequisites.'
    ],
    'H4_full_gate_acceptance': False,
    'phase4_acceptance': False,
    'actions_this_review': {'project_imports': 0, 'tests': 0, 'test_collection': 0, 'mutants': 0, 'Docker': 0,
                            'Git': 0, 'source_writes': 0, 'raw_evidence_overwrites': 0},
}
result_pin = dump('qualified-impact.json', summary)
print(json.dumps({'receipt': result_pin, 'computed': {k: v for k, v in summary['computed'].items() if k not in ['changed_module_target_rows', 'changed_module_primary_rows']},
                  'changed_primary_ASTs': summary['computed']['changed_actual_primary_function_ASTs']}, indent=2))
