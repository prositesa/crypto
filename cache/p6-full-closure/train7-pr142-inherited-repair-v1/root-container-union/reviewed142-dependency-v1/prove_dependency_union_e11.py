from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-image-input-identity'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union/reviewed142-dependency-v1'
sq = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
base = 'a2a542c5199de14817a23c66b44c251c95f80b7f'
supplier = '597c6f19d3315420134a96bffdcdb6caf6ebeeb4'


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', '-C', str(w), *args])


def tree(commit: str) -> dict[str, str]:
    result = {}
    for line in git('ls-tree', '-r', '-z', commit).split(b'\0'):
        if line:
            fields, path = line.split(b'\t', 1)
            result[path.decode('utf-8')] = fields.split()[2].decode('ascii')
    return result


original, delivered = tree(base), tree(supplier)
index = {}
for line in git('ls-files', '--stage', '-z').split(b'\0'):
    if line:
        fields, path = line.split(b'\t', 1)
        mode, blob, stage = fields.split()
        assert stage == b'0'
        index[path.decode('utf-8')] = blob.decode('ascii')
assert set(original) == set(index)
assert set(index) - set(delivered) == {'deploy/router/bootstrap.example.toml'}
assert set(delivered) - set(index) == {'deploy/router/bootstrap.toml'}
assert original['deploy/router/bootstrap.example.toml'] == delivered['deploy/router/bootstrap.toml']
assert len(index) == 2468
supplier_paths = {
    'src/trader/sys/service/brain_account_operation.py',
    'src/trader/sys/service/brain_admin.py',
    'tests/integration/brain/test_core_runner_loopback.py',
    'tests/unit/brain/test_admin.py',
    'tests/unit/brain/test_invocation_runtime.py',
    'tests/unit/service/test_brain_account_status.py',
}
metadata = {'AGENTS.md', 'docs/HANDOFF.md'}
changed = {path for path in index if index[path] != original[path]}
assert changed == supplier_paths | metadata, changed
assert all(index[path] == delivered[path] for path in supplier_paths)
assert all(index[path] == original[path] for path in index if path not in changed)

modules = {}
packages = set()
for path in index:
    if not path.endswith('.py'):
        continue
    parts = Path(path).with_suffix('').parts
    if parts[0] == 'src':
        parts = parts[1:]
    if parts[-1] == '__init__':
        parts = parts[:-1]
        packages.add('.'.join(parts))
    modules['.'.join(parts)] = path
edges = {name: set() for name in modules}
for name, path in modules.items():
    root = ast.parse((w / path).read_text(encoding='utf-8'))
    package = name if name in packages else name.rpartition('.')[0]
    for node in ast.walk(root):
        candidates = []
        if isinstance(node, ast.Import):
            candidates = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            prefix = '.'.join(package.split('.')[: len(package.split('.')) - node.level + 1]) if node.level else ''
            base_module = '.'.join(filter(None, (prefix, node.module))) if node.level else node.module or ''
            candidates = [base_module, *(base_module + '.' + a.name for a in node.names)]
        elif isinstance(node, ast.Call) and (isinstance(node.func, ast.Name) and node.func.id == '__import__' or isinstance(node.func, ast.Attribute) and node.func.attr == 'import_module'):
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                candidates = [node.args[0].value]
        for candidate in candidates:
            if candidate in modules:
                edges[name].add(candidate)
            for i in range(1, len(candidate.split('.'))):
                parent = '.'.join(candidate.split('.')[:i])
                if parent in packages and parent != name:
                    edges[name].add(parent)
scope = json.loads((sq / 'ORDERING_REMEDY_NATIVE_SCOPE_PROPOSAL_E11.json').read_text(encoding='utf-8'))
roots = {path[:-3].replace('/', '.') for path in scope['selector_manifest']}
pending = list(roots)
seen = set()
while pending:
    name = pending.pop()
    if name in seen:
        continue
    seen.add(name)
    pending.extend(edges[name] - seen)
closure = {modules[name]: index[modules[name]] for name in sorted(seen)}
different = {path: blob for path, blob in closure.items() if delivered[path] != blob}
assert different == {}, different

checks_tree = ast.parse((w / 'scripts/container_checks.py').read_text(encoding='utf-8'))
source_files = next(ast.literal_eval(n.value) for n in checks_tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'SOURCE_FILES')
assert len(source_files) == 21
assert all(index[path] == original[path] for path in source_files)
for path in ('scripts/container_checks.py', 'scripts/deploy/build_image_context.py', 'scripts/deploy/build_sbox_bootstrap.py'):
    assert index[path] == original[path]

receipt_dir = r / '.cache/integration/receipts'
receipts = {}
for label in ('ROOT136-TEMPLATE-0520', 'ROOT136-ORACLES-a2a5', 'ROOT136-INHERITED78-a2a5', 'ROOT142-FIXTURE5-3b4b', 'ROOT142-ORDERING-c7dc'):
    path = receipt_dir / (label + '.json')
    value = json.loads(path.read_text(encoding='utf-8'))
    assert value['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    receipts[label] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'exit': value['exit'], 'source': value['before']['head'], 'identity': value['identity']}
result = {
    'status': 'STAGED_ORDINARY_UNION_EXACT_SOURCE_ONLY_CURRENT_PREP_OPEN',
    'base': base,
    'supplier': supplier,
    'file_count': len(index),
    'known136_path_delta_vs_supplier': 'Only bootstrap.toml -> bootstrap.example.toml, byte/blob exact; currenta2 pathset retained exactly, no file omitted or added.',
    'changed_from_a2': sorted(changed),
    'supplier6_paths_exact': {path: index[path] for path in sorted(supplier_paths)},
    'all_other_nonmetadata_paths_exact_a2': True,
    '40_case_import_fixture_closure': {'root_test_modules': len(roots), 'closure_modules': len(closure), 'ALL_blob_exact_executed_supplier': True, 'differences': different, 'blob_sha1': closure},
    '136_original_inputs': {'21_closed_SOURCE_FILES_exact_a2': list(source_files), 'actual_manifest_context_builder_and_safebox_builder_exact_a2': True, 'test_deploy_modules_and_all_other_source_scripts_deploy_exact_a2': True},
    'reuse_disposition': {
        '385': 'Root-qualified composition only: original0520 382PASS/3FAIL plus exacta2 failed3PASS; no invented single385PASS run. All original21closedsourcepins/builders/fixtures unchanged; manifest source hashing naturally changes only whole-source DATA identifiers for reviewed runtimebytes, no schema/COPY/authority change.',
        '73': 'Originala2 clean73PASS/5FAIL retained, no upgrade of originalRED. Physical controls genuinely affected by exact2node change are rerun in actual40; other sourceguards/records/deploy/no-effect paths retain originalinputs. Wholecurrentunion not claimed73PASS independently.',
        '4': 'Actual3b4b fourPASS preserved, currentunion sixsupplierfiles exact same path with later reviewed2node physical-only ordering change; no blanket4 replay. Originalnonphysical fixture/callers/globals unchanged; actualaffected physical controls in40.',
        '40': 'Actualc7dc 40PASS retained: all conservative import/package initializer/current test fixture closure blobs identical supplier; plans/grant/schema and originalretained physicalinputs unchanged. Metadata differences do not change these product/test inputs.',
        'H1_H5': 'Reviewed8f8bc source/input/callee qualification retained for only2node delta; no separate H1-H5 native pass/full188 waiver.',
    },
    'receipt_identities': receipts,
    'remaining': ['commit/freeze ordinarymerge exacthead', 'currentdefaultpregate and printedall-owner scope', 'relevantarchitecture actualcheck under Rootslotcoordination', 'Rootcandidatehead review beforeClaude currenttrain rebuild', 'currentfull/ARM/default500STOP/deploy/wholephase acceptance'],
}
out = q / 'STAGED_SOURCE_INPUT_UNION_PROOF_E11.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'files': len(index), 'closure40': len(closure), 'delta_paths': sorted(changed)}, indent=2))
