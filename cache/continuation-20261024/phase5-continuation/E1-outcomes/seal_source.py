"""Cache-only source/preservation receipt. Never imports project code or runs tests."""
import ast
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p5-e1-vocabulary'
HERE = ROOT / '.cache/continuation-20261024/phase5-continuation/E1-outcomes'
PATHS = [
    'src/trader_domain/outcomes.py',
    'src/trader_domain/risk_codes.py',
    'tests/unit/execution/test_write_outcome.py',
    'tests/unit/execution/test_oms_properties.py',
    'tests/unit/exchange_core/test_outcomes.py',
    'tests/unit/risk/test_reason_codes.py',
]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(node):
    return ast.dump(node, include_attributes=False)

def defs(tree):
    return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}

def assignments(tree):
    found = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            found[node.target.id] = node
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            found[node.targets[0].id] = node
    return found

def members(node):
    return [dump(item) for item in node.body if isinstance(item, ast.Assign)]

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8')

def enum_preserved(old, new):
    a, b = members(old), members(new)
    assert b[:len(a)] == a
    old_methods = defs(old)
    new_methods = defs(new)
    assert all(dump(node) == dump(new_methods[name]) for name, node in old_methods.items())
    return {'old_members': len(a), 'new_members': len(b), 'prefix_exact': True,
            'old_methods_exact': sorted(old_methods)}

def value_node(assign):
    return assign.value

before_pins = json.loads((HERE/'before/pins.json').read_text(encoding='utf-8'))['pins']
old, new, pins = {}, {}, {}
for name in PATHS:
    current = (WT/name).read_bytes()
    pins[name] = sha(current)
    new[name] = ast.parse(current.decode('utf-8'))
    target = HERE/'final/source'/name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        assert target.read_bytes() == current, 'frozen source already differs'
    else:
        target.write_bytes(current)
    if before_pins[name] is not None:
        original = (HERE/'before'/name).read_bytes()
        assert sha(original) == before_pins[name]
        old[name] = ast.parse(original.decode('utf-8'))

outcome = PATHS[0]
olddefs, newdefs = defs(old[outcome]), defs(new[outcome])
read_definitions = [name for name in olddefs if name != 'OutcomeClass']
assert all(dump(olddefs[name]) == dump(newdefs[name]) for name in read_definitions)
oldassign, newassign = assignments(old[outcome]), assignments(new[outcome])
assert all(dump(node) == dump(newassign[name]) for name, node in oldassign.items())
outcome_enum = enum_preserved(olddefs['OutcomeClass'], newdefs['OutcomeClass'])
assert outcome_enum['new_members'] == outcome_enum['old_members'] + 1
assert newdefs['OutcomeClass'].body[-1].value.value == 'NOT_SENT'

codes = PATHS[1]
od, nd = defs(old[codes]), defs(new[codes])
code_enums = {name: enum_preserved(od[name], nd[name]) for name in ('CodeDomain', 'RiskCode')}
assert code_enums['CodeDomain']['new_members'] == code_enums['CodeDomain']['old_members'] + 1
assert code_enums['RiskCode']['new_members'] == code_enums['RiskCode']['old_members'] + 24
assert all(dump(node) == dump(nd[name]) for name, node in od.items() if name not in code_enums)
oa, na = assignments(old[codes]), assignments(new[codes])
assert all(dump(node) == dump(na[name]) for name, node in oa.items() if name != '_MESSAGES')
om, nm = oa['_MESSAGES'].value.args[0], na['_MESSAGES'].value.args[0]
assert [dump(k) for k in nm.keys[:len(om.keys)]] == [dump(k) for k in om.keys]
assert [dump(v) for v in nm.values[:len(om.values)]] == [dump(v) for v in om.values]
assert len(nm.keys) == len(om.keys) + 24

read_test = PATHS[4]
ot, nt = defs(old[read_test]), defs(new[read_test])
catalogue = 'test_the_seven_classes_of_the_table_in_order'
expected = copy.deepcopy(ot[catalogue])
expected.body[0].test.comparators[0].elts.append(ast.Constant(value='NOT_SENT'))
assert dump(expected) == dump(nt[catalogue])
assert all(dump(node) == dump(nt[name]) for name, node in ot.items() if name != catalogue)
assert all(dump(node) == dump(assignments(new[read_test])[name])
           for name, node in assignments(old[read_test]).items())

reason_test = PATHS[5]
od, nd = defs(old[reason_test]), defs(new[reason_test])
allowed = {'_documented', 'test_kr1_codes_append_with_their_required_kinds_and_keep_older_meanings'}
assert all(dump(node) == dump(nd[name]) for name, node in od.items() if name not in allowed)
doc_expected = copy.deepcopy(od['_documented'])
doc_expected.body[0].value.elts.insert(4, ast.Starred(
    value=ast.Call(func=ast.Name(id='_row_codes', ctx=ast.Load()), args=[ast.Constant(value='EXCH')], keywords=[]),
    ctx=ast.Load()))
assert dump(doc_expected) == dump(nd['_documented'])
kr1 = 'test_kr1_codes_append_with_their_required_kinds_and_keep_older_meanings'
old_kr1, new_kr1 = od[kr1], nd[kr1]
assert dump(old_kr1.body[0].test.comparators[0]) == dump(new_kr1.body[2].test.comparators[0])
old_loop = next(node for node in old_kr1.body if isinstance(node, ast.For))
new_loop = next(node for node in new_kr1.body if isinstance(node, ast.For))
assert [dump(node) for node in old_loop.body] == [dump(node) for node in new_loop.body]
assert [dump(node) for node in old_kr1.body[-2:]] == [dump(node) for node in new_kr1.body[-2:]]
oa, na = assignments(old[reason_test]), assignments(new[reason_test])
assert all(dump(node) == dump(na[name]) for name, node in oa.items() if name not in {'PINNED', 'CODE_RE'})
op, np = oa['PINNED'].value, na['PINNED'].value
assert [dump(node) for node in np.elts[:len(op.elts)]] == [dump(node) for node in op.elts]
assert len(np.elts) == len(op.elts) + 24
assert na['CODE_RE'].value.args[0].value == oa['CODE_RE'].value.args[0].value.replace('SYS)', 'SYS|EXCH)')

selectors = [
    'tests/unit/execution/test_write_outcome.py',
    'tests/unit/execution/test_oms_properties.py',
    'tests/unit/risk/test_reason_codes.py',
    'tests/unit/exchange_core/test_outcomes.py::test_the_seven_classes_of_the_table_in_order',
    'tests/unit/exchange_core/test_outcomes.py::test_only_accepted_carries_trustworthy_data',
    'tests/unit/exchange_core/test_outcomes.py::test_when_a_read_may_be_repeated',
    'tests/unit/exchange_core/test_outcomes.py::test_clock_resync_is_required_only_for_a_timestamp_refusal',
]
selection = {
    'status': 'PROPOSED_AFTER_ROOT_CHECKPOINT_NO_NATIVE_EXECUTED',
    'selectors': selectors, 'hypothesis_profile': 'thorough',
    'pytest_additional_args': ['--hypothesis-show-statistics'],
    'new_properties': [
        'tests/unit/execution/test_oms_properties.py::test_op4_raw_classifier_is_total_and_success_requires_clean_http_200',
        'tests/unit/execution/test_oms_properties.py::test_op4_native_sent_body_never_turns_parse_uncertainty_into_success',
    ],
    'required_generated_passing_per_property': 10000,
    'record_actual': ['passing', 'failing', 'invalid', 'stop_reason', 'outcome_events', 'source_pin_invariance'],
    'domain': 'unbounded integers plus large Unicode strings and valid/malformed tuples, no assume/filter or local settings',
    'no_default_property_replay': True,
    'old_ids94': 'retained; not selected',
    'no_old40_property_or_full_read_cohort_replay': True,
}
write_json(HERE/'final/native-selection.json', selection)
receipt = {
    'status': 'SOURCE_FROZEN_STATIC_ONLY_NATIVE_PENDING_ROOT_CHECKPOINT',
    'worktree': str(WT), 'claim': '80fc5f149c4f70e44b3cfed9ddd6b9bc96a1786b; sync95700 EXIT0',
    'paths': pins, 'preimages': before_pins,
    'preservation': {
        'all_old_read_definitions_ast_exact': read_definitions,
        'all_old_read_tables_ast_exact': sorted(oldassign),
        'outcome_enum': outcome_enum, 'code_enums': code_enums,
        'old_message_values_and_order_exact': len(om.keys),
        'old_read_test_defs_exact_except_single_catalogue_literal_append': len(ot)-1,
        'old_read_test_data_assignments_exact': True,
        'old_reason_test_defs_exact_except_documented_EXCH_and_KR1_anchor': len(od)-len(allowed),
        'KR1_original_five_literals_loop_kind_assertions_and_last_two_assertions_exact': True,
        'KR1_tail_replaced_with_anchored_five_slice_only': True,
        'PINNED_old_prefix_exact_new24': True,
    },
    'write_contract': {
        'record': 'ClassifiedWriteOutcome(ClassifiedOutcome)',
        'old_base_fields_unchanged': True,
        'new_fields_all_keyword_only_defaults': ['segment','reason_code','needs_clock_resync','guard_code','refusal_kind','retry_after_ms','not_ready'],
        'raw_integer_field': 'exchange_code', 'fixed_reason_field': 'reason_code',
        'no_read_classifier_reuse': True, 'no_automatic_retry_authority': True,
        'typed_gate_provenance': True,
        'segment_corrections': ['DAPI-4188 timestamp unknown+resync','DAPI-4087/4088 invalid pair/time','DAPI-4089/4090 permission','no FAPI-only broadcast'],
        'HTTP200_negative_REJECTED_unverified': 'INDETERMINATE; no no-fill/adoption inference',
        'relay_path': 'reserved catalogue wording only; no runtime availability claim',
    },
    'native_plan': {'path': str(HERE/'final/native-selection.json'), 'sha256': sha((HERE/'final/native-selection.json').read_bytes())},
    'native_tests_executed': 0,
    'not_full_E1_acceptance': ['E0 integration/gate','models/ports separately owned','cross-book property and remaining E1 duties','actual native/thorough results pending'],
    'root_glossary': {'path': str(WT/'docs/GLOSSARY.md'), 'sha256': sha((WT/'docs/GLOSSARY.md').read_bytes())},
}
write_json(HERE/'final/source-ready.json', receipt)
print(json.dumps({'receipt': str(HERE/'final/source-ready.json'),
                  'sha256': sha((HERE/'final/source-ready.json').read_bytes()),
                  'pins': pins, 'native_selectors': len(selectors)}, indent=2))
