"""Seal cache-only FakeGuard implementation and exact future native fault; no imports/tests."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
IMPL = OUT / 'implementation'
ROOT = OUT.parents[3]
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
RELS = ('tests/invariants/fakes/__init__.py', 'tests/invariants/fakes/fake_guard.py',
        'tests/integration/risk/test_guard_independence.py')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': digest(path.read_bytes())}


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii')


def save(name, value):
    target = IMPL / name
    with target.open('xb') as stream:
        stream.write(encoded(value))
    return pin(target)


def scopes(node, prefix=''):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + child.name
            yield name, child
            yield from scopes(child, name + '.')
        else:
            yield from scopes(child, prefix)


implementation = {}
for rel in RELS:
    path = IMPL / rel
    raw = path.read_bytes()
    compile(raw, rel, 'exec', dont_inherit=True)
    assert not (WT / rel).exists(), 'Root actual file appeared; stop for ownership review'
    implementation[rel] = {'cache_file': pin(path), 'syntax_only': True, 'actual_root_file_absent_at_freeze': True}
helper = (IMPL / RELS[1]).read_text()
assert helper.startswith('# FROZEN: invariant\n')
helper_tree = ast.parse(helper)
helper_imports = []
for node in ast.walk(helper_tree):
    if isinstance(node, ast.ImportFrom):
        helper_imports.append(node.module)
    elif isinstance(node, ast.Import):
        helper_imports.extend(item.name for item in node.names)
assert all(name and (name.startswith('trader_safebox') or name in {'collections.abc', 'dataclasses', 'hashlib', 'types'}) for name in helper_imports)
assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == '__setattr__' for node in ast.walk(helper_tree))
test_text = (IMPL / RELS[2]).read_text()
test_tree = ast.parse(test_text)
tests = [node for node in test_tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
assert len(tests) == 3 and test_text.count('@pytest.fixture') == 0
assert all(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_bridge' for node in ast.walk(test)) for test in tests)
assert 'guard code={decision.code} kind={decision.kind}' in test_text
assert 'f"INDEP-02 native quantity=' in test_text

source_names = [
    'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_verify.py',
    'src/trader_domain/risk_ceilings.py', 'src/trader_domain/guard_wire.py',
    'src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_verdict.py',
    'src/trader_safebox/wire.py', 'src/trader_safebox/codes.py',
    *['src/trader_safebox/guard/' + name + '.py' for name in ('rules', 'money', 'accounting', 'cover', 'steps', 'nav', 'staleness', 'latches')],
    'src/trader_safebox/data/ceilings.default.json', 'src/trader_safebox/data/ladders.json',
    'tests/safebox/guard_support.py', 'tests/safebox/samples.py',
    'tests/unit/risk/engine_support.py', 'tests/unit/risk/family_support.py',
    'tests/unit/risk/input_support.py', 'tests/safebox/frozen/test_guard_properties.py',
    'tests/invariants/pytest.ini', 'src/trader_safebox/data/MANIFEST.toml',
]
source_pins = {rel: digest((WT / rel).read_bytes()) for rel in source_names}
assert source_pins['tests/safebox/frozen/test_guard_properties.py'] == '75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
patch = ''
targets = []
target_edits = [
    ('src/trader_domain/risk_evaluate.py', '_EntryCase._fences',
     '        value = self.ceiling.values[CeilingKey.RISK_PER_TRADE]\n',
     '        value = self.facts.steps.risk_per_trade\n'),
    ('src/trader_domain/risk_verify.py', '_Check._guard_trade',
     '        r_value = ceiling.values[CeilingKey.RISK_PER_TRADE]\n',
     '        r_value = facts.steps.risk_per_trade\n'),
]
for rel, scope, old, new in target_edits:
    text = (WT / rel).read_text()
    found = [node for name, node in scopes(ast.parse(text)) if name == scope]
    assert len(found) == 1
    node = found[0]
    lines = text.splitlines(keepends=True)
    first = min([node.lineno, *[d.lineno for d in node.decorator_list]])
    start, end = sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno]))
    piece = text[start:end]
    assert piece.count(old) == 1
    changed = text[:start] + piece.replace(old, new, 1) + text[end:]
    compile(changed, rel, 'exec', dont_inherit=True)
    targets.append({'path': rel, 'base_sha256': source_pins[rel], 'candidate_mutant_sha256': digest(changed.encode()),
                    'target_kind': 'python_module', 'application': {'kind': 'scoped_replace', 'scope': scope, 'old': old, 'new': new, 'expected_matches': 1}})
    patch += ''.join(difflib.unified_diff(text.splitlines(True), changed.splitlines(True), fromfile='a/' + rel, tofile='b/' + rel))
targets.sort(key=lambda target: target['path'])
descriptors = [{'path': target['path'], 'base_sha256': target['base_sha256'], 'mutant_sha256': target['candidate_mutant_sha256']} for target in targets]
primary = RELS[2] + '::test_native_approved_entry_passes_frozen_fake_guard[human001-large]'
row = {
    'id': 'H4-INDEP02-NATIVE-ENTRY-HUMAN-OMISSION-EV', 'status': 'BLOCKED',
    'origin': {'task': 'P4 AMENDMENT8 INDEP-02 new native entry-core counterfactual', 'id': 'INDEP02-ENTRY-HUMAN-OMISSION-EV',
               'catalogue': str(Path(__file__)), 'sha256': digest(Path(__file__).read_bytes()), 'row_index': 0},
    'description': 'Complete native entry-core conceptual fault: both independent evaluator and verifier replace the HUMAN risk operand by the still-enforced guard ladder step. Two real source files; no fake return/monkeypatch/new test assertion/approval reseal.',
    'requirement': '.cache/p4-design/PLAN.md1749 INDEP-02: a decide() omitting a ceiling is caught by the frozen FakeGuard.',
    'disposition': 'Exact current producer anchors and syntax validated only. Root must apply/review three new files, pass the actual baseline, bind a new complete source manifest/archive, review both-target proof and release. No native or kill credit yet.',
    'targets': targets, 'complete_payload_sha256': digest(encoded(descriptors)),
    'tests': [primary], 'primary_nodes': [primary], 'recheck_restored': True,
    'expected_assertion': {'any_message_contains': ['guard code=GUARD.RISK_PER_TRADE kind=CATEGORICAL']},
    'forecast': {'phase': 'call', 'required_baseline': 'Actual native APPROVED_CLIPPED then independent guardPASS, with unchanged original hard limits and .001 HUMAN world mirrored BEFORE evaluate.',
                 'native_fault_expected': 'Existing _EntryCase._fences participates in both sizing bisection and final evaluator checks; modified _Check._guard_trade removes the independent verifier entry ceiling too. Other native limits can then choose size up to about10, exceeding owned .001 G6 boundary7.590, so FakeGuard rejects categorically.',
                 'not_a_single_function_fault': True, 'actual_result': None,
                 'reject_as_kill': ['setup/collection/import error', 'core rejection or native verifier CALC_FAILURE before an approval', 'wrong snapshot/authority/mark/ceiling refusal', 'only one target applied', 'unrelated primary assertion or fixed expected-size assertion']},
    'unchanged_controls': 'Owned SI1 kernel/world/publication and the .001 ceiling mirrors/consent remain unchanged throughout the actual trial. The distinct .005 small-world boundary37.953/37.954 remains an ordinary raw simulation.',
}
proposal_pin = save('native-core-omission-proposal.json', {
    'schema': 'h4-composite-pack-v1', 'pack_id': 'INDEP02-NATIVE-ENTRY-OMISSION-PROPOSAL',
    'source_head': None, 'source_manifest_sha256': None, 'source_archive_sha256': None,
    'root_reported_current_checkpoint': 'f6a2364f', 'final_archive_binding_pending': True,
    'mutations': [row], 'native_runs': 0, 'acceptance_credit': 0,
})
with (IMPL / 'native-core-omission.patch').open('xb') as stream:
    stream.write(patch.encode())
manifest_append = ''.join('[[file]]\npath = ' + json.dumps(rel) + '\nkind = ' + json.dumps(kind) + '\nsha256 = ' + json.dumps(implementation[rel]['cache_file']['sha256']) + '\n\n'
                          for rel, kind in ((RELS[0], 'FILE'), (RELS[1], 'INVARIANT')))
with (IMPL / 'MANIFEST-append-proposed.toml').open('xb') as stream:
    stream.write(manifest_append.encode('ascii'))
plan = ROOT / '.cache/p4-design/PLAN.md'
plan_lines = plan.read_text().splitlines()
assert 'INDEP-02' in plan_lines[1748]
receipt = {
    'status': 'CACHE_ONLY_EXACT3_FAKEGUARD_IMPLEMENTATION_FROZEN_SYNTAX_ONLY_NATIVE_AND_INDEP02_PROOF_OPEN',
    'implementation': implementation, 'source_checkpoint_reported_by_root': 'f6a2364f', 'source_pins': source_pins,
    'helper_imports': helper_imports, 'helper_has_no_core_or_test_import_or_arithmetic_callback': True,
    'publication_contract': 'SI1 canonical facts enroll only owned (sha256(raw),facts_seq) before evaluate; core output never donates a registry key. The fixture mirrors exactly those owned bytes into core input and checks equality before evaluation.',
    'ordinary_adapter': 'Explicit USD_M/BASE/BTC/BUY/LIMIT/ISOLATED1/MANUAL typed mapping; published mark event NOW, raw bracket table hash computed before approval. Fresh independent manual session and cited manual snapshot; no brain authority invention.',
    'worlds': [{'id': 'human005-small', 'human_risk': '.005', 'documented_guard_step': '.10', 'requested_quantity': '1', 'equity_usd': '10000', 'G6_last': '37.953', 'G6_next': '37.954'},
               {'id': 'human001-large', 'human_risk': '.001', 'documented_guard_step': '.10', 'requested_quantity': '100', 'equity_usd': '10000', 'G6_last': '7.590', 'G6_next': '7.591', 'native_inner_budget': '9.8', 'native_quantity_forecast_only': '7.438'}],
    'input_legitimacy': 'Both worlds fix the HUMAN mirror before native evaluate with a distinct fixture-owned ceiling identity and matching native consent hashes; all original exposure/stress/Kelly/cash/other limits unchanged. Explicit two-level synthetic measured book around100, volume9e9 and cash10000 are stated inputs, not invented native verdicts.',
    'tests': {'functions': [test.name for test in tests], 'source_parametrized_cases': 10, 'native_collected_cases': None,
              'actual_guard_catch_is_call_phase_not_fixture_setup': True, 'Ruff_mypy_or_native_execution': 0,
              'sequence': 'Actual approval+owned guardPASS before each control; raw counterfactual lastPASS/nextcategoricalG6; three unknown-citation identities rejected as ENVELOPE_MISMATCH, not counted as financial catches.'},
    'INDEP02_literal': {'authority': {**pin(plan), 'line': 1749, 'text': plan_lines[1748]},
                       'current_completion': False, 'raw_output_simulation_is_insufficient_alone': True,
                       'exact_two_real_entry_producer_targets_proposed': proposal_pin,
                       'management_only_verifier_ceiling_untouched': '_ProtectionCheck._guard_trade is outside this entry fault; the complete native entry evaluator and its entry verifier are both targeted.',
                       'needs': 'Root-run actual native baseline, both real target mutations at pinned imports, actual emitted approval, named call AssertionError identifying categorical G6 from unchanged FakeGuard, then complete restorationGREEN. No monkeypatch/fakeapproval/donated gate result.'},
    'new_manifest_rows_root_only': pin(IMPL / 'MANIFEST-append-proposed.toml'),
    'original_frozen_property_sha256_preserved': source_pins['tests/safebox/frozen/test_guard_properties.py'],
    'syntax_in_memory_only': {'implementation_files': 3, 'future_mutant_files': 2, 'no_import_or_execution': True},
    'tracked_writes_tests_native_mutants_Docker_Git_manifest_or_frozen_existing_edits': 0,
    'acceptance_credit': 0, 'generator': pin(Path(__file__)),
    'root_next': 'Independent source review, root applies exact3 paths and appends only two new MANIFEST rows. First run two actual native baseline nodes/scopedtools; report genuine RED instead of relaxing any gate. Then bind/review/release exact two-target native entry omission once baseline and source archives are final.',
}
for rel, expected in source_pins.items():
    assert digest((WT / rel).read_bytes()) == expected
receipt_pin = save('receipt.json', receipt)
print(json.dumps({'status': receipt['status'], 'receipt': receipt_pin, 'implementation': implementation, 'mutation_proposal': proposal_pin}))
