import ast
import hashlib
import json
import subprocess
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-private-vault-migration-source'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
frontier_path = q / 'ORDERING_HARDENING_IMPORT_FRONTIER_E11.json'
frontier = json.loads(frontier_path.read_text(encoding='utf-8'))
assert len(frontier['closure_sha256']) == 736
assert len(frontier['changed_closure']) == 2
before = frontier['before']
test_path = 'tests/hardening/h3/test_write_paths.py'
tree = ast.parse((w / test_path).read_text(encoding='utf-8'))
named_sets = {}
for node in tree.body:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in {'FACTORY_NAMES', 'TRANSPORT_NAMES'}:
        assert isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == 'frozenset'
        named_sets[node.target.id] = sorted(ast.literal_eval(node.value.args[0]))
assert set(named_sets) == {'FACTORY_NAMES', 'TRANSPORT_NAMES'}


def footprint(data: bytes, names: list[str]) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(data.decode('utf-8'))):
        if isinstance(node, ast.Name) and node.id in names:
            found.append(ast.dump(node, include_attributes=False))
        elif isinstance(node, ast.Attribute) and node.attr in names:
            found.append(ast.dump(node, include_attributes=False))
        elif isinstance(node, ast.ImportFrom) and any(alias.name in names for alias in node.names):
            found.append(ast.dump(node, include_attributes=False))
        elif isinstance(node, ast.Import) and any(alias.name.rsplit('.', 1)[-1] in names for alias in node.names):
            found.append(ast.dump(node, include_attributes=False))
    return sorted(found)


comparisons = {}
for path in frontier['changed_closure']:
    old = subprocess.check_output(['git', '-C', str(w), 'show', f'{before}:{path}'])
    current = (w / path).read_bytes()
    comparisons[path] = {}
    for label, names in named_sets.items():
        a, b = footprint(old, names), footprint(current, names)
        assert a == b == []
        comparisons[path][label] = {'before': a, 'after': b, 'equal': True}
catalogue_files = sorted((w / 'tests/hardening/h5/rows').glob('*.json'))
catalogue = {}
for path in catalogue_files:
    data = path.read_bytes()
    text = data.decode('utf-8')
    assert not any(name in text for name in ('brain_admin', 'brain_account_operation', 'revoke_account_controls'))
    old = subprocess.check_output(['git', '-C', str(w), 'show', f'{before}:{path.relative_to(w).as_posix()}'])
    assert old == data
    json.loads(text)
    catalogue[path.relative_to(w).as_posix()] = hashlib.sha256(data).hexdigest()
result = {
    'status': 'H1_H5_INPUT_CALLEE_QUALIFIED_NO_SPECIFIC_ADDITIONAL_REPLAY_FOR_ONLY_TWO_NODE_DELTA',
    'source': 'c7dcde111b50107ad165f474618c384b33471b14',
    'before': before,
    'frontier': {'path': str(frontier_path), 'sha256': hashlib.sha256(frontier_path.read_bytes()).hexdigest(), 'roots': 51, 'closure_modules': 736, 'unchanged_modules': 734, 'only_changed': list(frontier['changed_closure'])},
    'per_family': {
        'H1': 'Actual transitive frontier is test_instances -> emergency_entry -> app -> brain. emergency_entry app.JsonLog import is inside TYPE_CHECKING (51-53); real instance/emergency tests invoke WriterInstanceLock/run_emergency_mode, not BrainAdmin._action/prepare. H1 mutant helpers compile actual passed function source; actual target imports/arguments/fixtures are unchanged; no changed-module target.',
        'H2': 'Same TYPE_CHECKING-only emergency_entry.JsonLog frontier for test_emergency_store/test_mutations. Real runtime functions use EmergencyModePorts, original Writer/core/recon/emergency/paper fixtures; none constructs or calls the changed physical-account producer. All reached inputs except the unused two bodies byte-exact.',
        'H3': 'Actual service_app import used for JsonLog by emergency/canary cases. test_every_admin_verb_on_the_composed_admin_api_leaves_no_byte constructs original AdminApi/AdminPorts over taa.Ports (613-640), a separate closed trading-admin API, never BrainAdmin or AccountOperationOwner. Global source AST factory/transport scans DO read changed files; exact named-reference and call footprints are unchanged/empty for both original sets, with all other source bytes unchanged. No privilege/import/callsite broadened.',
        'H4': 'Conservative whole-module import closure from every H4 root reaches neither changed module. Its actual dynamic mutation compilers target original recon/protection/venue objects and unchanged source. No changed original H4 fixture/grant/schema/config input or mutation row.',
        'H5': 'Conservative reachability is patient_kills -> test_engine -> test_app -> brain imports. Actual patient_kills invokes only two original test_engine cases through engine_rig, which constructs ExecutionStoreRuntime/IntentIntake/trade face/ExecEngine; no Brain/admin/account operation construction. test_app settings_at only writes bootstrap/path DATA and invokes registered loader. All 8 catalogue JSON files byte-exact with no changed module/target/kill reference; actual child import/plugin mutation compilers cannot select these two modules from unchanged fixed rows.',
    },
    'H3_actual_named_sets': named_sets,
    'H3_whole_source_footprint_qualification': comparisons,
    'H5_original_catalogue_sha256': catalogue,
    'grants_schema_fixture_inputs': 'Sourceproofcc452 independently pins unchanged actual Runtime/Journal/AccountBook/contexts/Domainwire-records/brain_specs/scope_brain and original admin/physical fixtures. WHOLE2product inverse proves no new import, argument, class, module-level effect or API, only original synchronous revoke call moved after INTENT within preexisting try; WHOLEall old STATUS test AST inverse exact.',
    'native': 'This packet is source/input qualification, not H1-H5 native PASS or acceptance. Actual changed/affected22funcs expand40PASS in ROOT142-ORDERING-c7dc, original first pending-status and two new controls included. No 1325 replay was dispatched from the whole-branch pregate note.',
    'remaining': 'Current full188 all-owner scope, required authoritative integration/full/native ARM gates and final phase merge/release remain OPEN. Reuse existing valid evidence only for its qualified exact source/component; no cross-branch SYSTEM1332 upgrade.',
}
out = q / 'ORDERING_H1_H5_INPUT_CALLEE_DISPOSITION_E11.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(str(out))
print(hashlib.sha256(out.read_bytes()).hexdigest())
