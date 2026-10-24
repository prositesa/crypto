"""Bind one genuine native INDEP-02 two-target omission; static preparation only."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import tomllib

ROOT = Path('C:/Users/NSDAA/CRYPTO')
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
OUT = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-MAPPING-V2'
SOURCE = ARCHIVE / 'source'
PROPOSAL = ROOT / '.cache/continuation-20261024/phase4-guard-dependency/fake-guard-proposal/implementation/native-core-omission-proposal.json'
DRIVER = H4 / 'harness-composite-proposal'
PRIOR_BUNDLE = H4 / 'bundles/R11-COMPOSITE-8-CEF/bundle.json'
PRIMARY = 'tests/integration/risk/test_guard_independence.py::test_native_approved_entry_passes_frozen_fake_guard[human001-large]'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


def read(path):
    return json.loads(path.read_bytes())


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii')


def save(name, value):
    target = OUT / name
    with target.open('xb') as stream:
        stream.write(encoded(value))
    return pin(target)


def scopes(node, prefix=''):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + child.name
            yield name, child
            yield from scopes(child, name + '.')
        else:
            yield from scopes(child, prefix)


manifest_pin = pin(ARCHIVE / 'manifest.json')
assert manifest_pin['sha256'] == '0c5a2f3cad909fab0260ec178d5705a7cd64af3f16b764cc1b45d0d379ee8ff4'
manifest = read(ARCHIVE / 'manifest.json')
assert manifest['head'] == '350995e3060415e017a86645f4e0f2365b8ff7e2' and len(manifest['files']) == 1275
assert sha(PROPOSAL.read_bytes()) == 'cf26cfcd8699b201f0dc4bea97195963ab929ccc48fd41dce51133c60ae96452'
row = copy.deepcopy(read(PROPOSAL)['mutations'][0])
assert row['tests'] == row['primary_nodes'] == [PRIMARY] and len(row['targets']) == 2
assert row['recheck_restored'] is True
assert row['expected_assertion'] == {'any_message_contains': ['guard code=GUARD.RISK_PER_TRADE kind=CATEGORICAL']}
protected = {}


def source_bytes(rel):
    raw = (SOURCE / rel).read_bytes()
    assert sha(raw) == manifest['files'][rel]
    return raw


patch, applied = '', []
management_unchanged = False
for target in row['targets']:
    rel, application = target['path'], target['application']
    before = source_bytes(rel)
    assert sha(before) == target['base_sha256']
    text = before.decode()
    definitions = dict(scopes(ast.parse(text)))
    scope = application['scope']
    node = definitions[scope]
    first = min([node.lineno, *[d.lineno for d in node.decorator_list]])
    lines = text.splitlines(keepends=True)
    start, end = sum(map(len, lines[:first - 1])), sum(map(len, lines[:node.end_lineno]))
    piece = text[start:end]
    assert piece.count(application['old']) == application['expected_matches'] == 1
    after_text = text[:start] + piece.replace(application['old'], application['new'], 1) + text[end:]
    after = after_text.encode()
    assert sha(after) == target['candidate_mutant_sha256']
    compile(after, rel, 'exec', dont_inherit=True)
    changed_definitions = dict(scopes(ast.parse(after_text)))
    for name, original in definitions.items():
        if name in {scope, scope.split('.')[0]}:
            continue
        assert ast.dump(original, include_attributes=False) == ast.dump(changed_definitions[name], include_attributes=False), name
    if rel.endswith('risk_verify.py'):
        assert '_ProtectionCheck._guard_trade' in definitions
        management_unchanged = True
    patch += ''.join(difflib.unified_diff(text.splitlines(True), after_text.splitlines(True), fromfile='a/' + rel, tofile='b/' + rel))
    applied.append({'path': rel, 'scope': scope, 'first_line': first, 'end_line': node.end_lineno,
                    'base_sha256': sha(before), 'candidate_mutant_sha256': sha(after), 'exact_matches': 1})
descriptors = [{'path': target['path'], 'base_sha256': target['base_sha256'], 'mutant_sha256': target['candidate_mutant_sha256']} for target in row['targets']]
assert [target['path'] for target in row['targets']] == sorted(target['path'] for target in row['targets'])
assert row['complete_payload_sha256'] == sha(encoded(descriptors))
assert management_unchanged

oracle_modules = {
    'tests.integration.risk.test_guard_independence': 'tests/integration/risk/test_guard_independence.py',
    'tests.invariants.fakes.fake_guard': 'tests/invariants/fakes/fake_guard.py',
    'tests.invariants.fakes': 'tests/invariants/fakes/__init__.py',
    'tests.safebox.guard_support': 'tests/safebox/guard_support.py',
    'tests.safebox.samples': 'tests/safebox/samples.py',
    'trader_safebox.wire': 'src/trader_safebox/wire.py',
    'trader_safebox.codes': 'src/trader_safebox/codes.py',
    **{'trader_safebox.guard.' + name: 'src/trader_safebox/guard/' + name + '.py'
       for name in ('rules', 'money', 'accounting', 'cover', 'steps', 'staleness', 'latches', 'nav')},
}
for module, rel in oracle_modules.items():
    protected[rel] = sha(source_bytes(rel))
protected['src/trader_safebox/data/MANIFEST.toml'] = sha(source_bytes('src/trader_safebox/data/MANIFEST.toml'))
protected['tests/safebox/frozen/test_guard_properties.py'] = sha(source_bytes('tests/safebox/frozen/test_guard_properties.py'))
protected['tests/invariants/pytest.ini'] = sha(source_bytes('tests/invariants/pytest.ini'))
assert protected['tests/safebox/frozen/test_guard_properties.py'] == '75f67054557647ea64bc02f8f0538d6db7838066b0072f8fdb958bf74ba50dd9'
manifest_rows = {item['path']: item for item in tomllib.loads(source_bytes('src/trader_safebox/data/MANIFEST.toml').decode())['file']}
for rel, kind in (('tests/invariants/fakes/__init__.py', 'FILE'), ('tests/invariants/fakes/fake_guard.py', 'INVARIANT')):
    assert manifest_rows[rel]['sha256'] == protected[rel] and manifest_rows[rel]['kind'] == kind
ordinary_text = source_bytes('tests/integration/risk/test_guard_independence.py').decode()
ordinary_tree = ast.parse(ordinary_text)
assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'fixture' for node in ast.walk(ordinary_tree))
test = next(node for node in ordinary_tree.body if isinstance(node, ast.FunctionDef) and node.name == PRIMARY.split('::')[1].split('[')[0])
assert 'human001-large' in ordinary_text and 'guard code={decision.code} kind={decision.kind}' in ordinary_text
assert any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_bridge' for node in ast.walk(test))
prior = read(PRIOR_BUNDLE)
driver_pins = {}
for name in ('common.py', 'host.py', 'inner.py', 'fresh_pytest.py'):
    driver_pins[name] = sha((DRIVER / name).read_bytes())
    assert driver_pins[name] == prior['harness_sha256'][name]
native_log = ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/P4-INDEP-NATIVE/run.log'
assert sha(native_log.read_bytes()) == 'dc28dd3a5668edf20777727765e5412e51e2075b785b5d9c5d2c27dfa604a5a5'
row.update(status='READY', disposition='Exact reviewed two-real-target INDEP-02 conceptual entry-core omission on350995e3 after exact baseline assertion move only. Fresh single-node H4 metadata baseline and actual trial require root review/release. Native general ten-caseGREEN is functional evidence only; no special import-proof baseline reuse.',
           original_obligation='P4 AMENDMENT8 INDEP-02', own20_credit=0, extra_own_mutation_credit=0,
           root_native_release_pending=True, independent_oracle_required_origins={module: {'path': rel, 'sha256': protected[rel]} for module, rel in oracle_modules.items()},
           protected_oracle_and_manifest_whole_file_sha256=protected)
pack = {'schema': 'h4-composite-pack-v1', 'pack_id': 'INDEP02-NATIVE-MAPPING-V2',
        'source_head': manifest['head'], 'source_manifest_sha256': manifest_pin['sha256'], 'source_archive_sha256': manifest['archive_sha256'],
        'mutations': [row], 'native_runs': 0, 'H4_credit': 0, 'own20_credit': 0, 'original_INDEP02_obligation_only': True}
catalogue_pin = save('catalogue.json', pack)
with (OUT / 'two-target.patch').open('xb') as stream:
    stream.write(patch.encode())
runtime_pin = save('runtime-review-requirements.json', {
    'native_scope': 'One fresh metadata baseline of the exact original primary, one complete two-target trial, one fresh restoredGREEN of the same single node. Never run the alreadyGREEN ten-case cohort again.',
    'expected_primary_node': PRIMARY, 'expected_original_collected_nodes': [PRIMARY],
    'source_files': 1275, 'expected_source_head': manifest['head'],
    'both_real_target_module_proof_before_and_after_required': applied,
    'required_final_project_module_origins': {module: {'path': '/work/' + rel, 'sha256': protected[rel]} for module, rel in oracle_modules.items()},
    'phase_timing_honesty': 'The unmodified validated harness records module_origins_before at configure (before ordinary test collection) and module_origins at sessionfinish. Some oracle/test modules can honestly be absent before collection. Require their actual final imported /work module/hash plus unchanged full private/source inventories, and the call-phase native _bridge -> FakeGuard.check -> actual SI1 result assertion. Do not fabricate per-call oracle origin snapshots.',
    'protected_files': protected,
    'expected_failure': {'nodeid': PRIMARY, 'phase': 'call', 'type': 'AssertionError', 'marker': 'guard code=GUARD.RISK_PER_TRADE kind=CATEGORICAL',
                         'required_cause': 'Native evaluate with both real omission modules emits actual approval quantity outside .001 HUMAN bound, and unchanged FakeGuard kernel returns categoricalG6. Native approval must exist; no fabricated approval/monkeypatch/source test edits.'},
    'reject': ['only one fault half applied', 'collection/setup/import errors', 'core native refusal/no approval', 'financial rejection masked by authority/citation/age refusal', 'ordinary test or SI1/helper/MANIFEST hash drift', 'wrong source/profile/runtime/origin', 'missing complete private/source/backup/restoredGREEN proof'],
    'fresh_baseline_required_despite_existing_functional10GREEN': pin(native_log),
    'existing_strict_classifier_driver_resources_unchanged': True,
    'extra_own20_credit': 0, 'acceptance_credit': 0,
})
receipt_pin = save('source-review.json', {
    'status': 'INDEP02_EXACT_TWO_TARGET_SINGLE_PRIMARY_NATIVEPACK_SOURCE_READY_PREPARE_ONLY',
    'catalogue': catalogue_pin, 'source_manifest': manifest_pin, 'source_archive_sha256': manifest['archive_sha256'],
    'original_proposal': pin(PROPOSAL), 'original_complete_payload_sha256_preserved': row['complete_payload_sha256'],
    'source_head': manifest['head'], 'source_files': 1275, 'targets': applied,
    'all_other_source_methods_AST_exact_including_management_verifier': True,
    'core_sizing_and_final_fence_share_targeted_method': '_EntryCase._fences is used in the native sizing bisection and final entry checks; _Check._guard_trade is the independent native entry verifier human operand. Guard step/canary/fence margin/other limits remain.',
    'protected_oracles': protected, 'runtime_review_requirements': runtime_pin,
    'driver_byte_exact_to_already_native_validated_composite8_bundle': {'prior_bundle': pin(PRIOR_BUNDLE), 'files': driver_pins},
    'functional10GREEN_prior_evidence_not_repeated': {'log': pin(native_log), 'result': pin(ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE/P4-INDEP-NATIVE/result.json')},
    'minimum_new_native_work_required': {'fresh_metadata_baseline_nodes': 1, 'conceptual_entry_core_mutants': 1, 'fresh_restored_recheck_nodes': 1},
    'extra_own20_credit': 0, 'native_executions_by_preparer': 0, 'tracked_changes': 0,
    'next': 'Validated unchanged composite host.prepare only; root reviews bundle and separately releases actual native single-node work. Independent terminal raw audit is still required.',
    'generator': pin(Path(__file__)),
})
print(json.dumps({'status': 'SINGLE_NODE_CATALOGUE_READY_NOT_EXECUTED', 'catalogue': catalogue_pin, 'review': receipt_pin, 'complete_payload_sha256': row['complete_payload_sha256']}))
