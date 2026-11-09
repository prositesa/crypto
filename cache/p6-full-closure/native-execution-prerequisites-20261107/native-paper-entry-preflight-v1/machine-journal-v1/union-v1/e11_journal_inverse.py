from pathlib import Path
import ast
import hashlib
import io
import json
import subprocess
import tarfile

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-primary-journal'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/union-v1'
BASE = '419a7396a30ed6ad2540e0ad1bef44ea995e05c4'
HEAD = 'dbe46842bc0cdd140511a66fdea396d096869570'

def archive(ref):
    raw = subprocess.check_output(['git', 'archive', '--format=tar', ref], cwd=W)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        return {member.name: archive.extractfile(member).read() for member in archive if member.isfile()}

def normalized(node):
    return ast.dump(node, include_attributes=False)

def nodes(tree, prefix=''):
    out = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            out[name] = node
            out.update(nodes(node, name+'.'))
    return out

before, after = archive(BASE), archive(HEAD)
product = ['src/trader/risk/native_paper.py', 'src/trader/sys/service/paper_runtime.py', 'src/trader/store/repos/paper.py', 'src/trader/store/repos/paper_risk.py', 'src/trader/sys/service/paper_order_records.py']
exact = [rel for rel in product if before[rel] == after[rel]]
assert len(exact) == 4
native = product[0]
old_tree, new_tree = ast.parse(before[native].decode('utf-8')), ast.parse(after[native].decode('utf-8'))
old_nodes, new_nodes = nodes(old_tree), nodes(new_tree)
changed = [name for name, old in old_nodes.items() if normalized(old) != normalized(new_nodes[name])]
assert changed == ['NativePaperWork', 'NativePaperWork.check'], changed
inverse = ast.parse(after[native].decode('utf-8'))
inverse_nodes = nodes(inverse)
owner = inverse_nodes['NativePaperWork']
index = next(index for index, node in enumerate(owner.body) if isinstance(node, ast.FunctionDef) and node.name == 'check')
owner.body[index] = old_nodes['NativePaperWork.check']
assert normalized(inverse) == normalized(old_tree)
model_names = ['PaperRiskGraph.check_journal_step', '_paper_terminal_event', 'prepare_native_paper_journal']
assert all(normalized(old_nodes[name]) == normalized(new_nodes[name]) for name in model_names)

service_test = 'tests/unit/service/test_native_paper_order_records.py'
assert before[service_test] == after[service_test]
kernel = 'tests/unit/risk/test_native_paper_journal_kernel.py'
old_model = ast.parse(before[kernel].decode('utf-8'))
new_model = ast.parse(after[kernel].decode('utf-8'))
old_funcs, new_funcs = nodes(old_model), nodes(new_model)
tests = [name for name in old_funcs if name.startswith('test_')]
assert len(tests) == 5
assert all(normalized(old_funcs[name]) == normalized(new_funcs[name]) for name in tests)
old_model.body = [node for node in old_model.body if not isinstance(node, (ast.Import, ast.ImportFrom)) and not (isinstance(node, ast.FunctionDef) and node.name == '_journal_data')]
new_model.body = [node for node in new_model.body if not isinstance(node, (ast.Import, ast.ImportFrom)) and not (isinstance(node, ast.FunctionDef) and node.name == '_journal_data')]
assert normalized(old_model) == normalized(new_model)
source_input = json.loads((Q/'SOURCE_INPUT_PROOF.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256(after[rel]).hexdigest() == expected for rel, expected in source_input['source_shas'].items())
ancestors = [BASE, '1b4c8513af2957236f4b11b1d31113ac2a0a6881', '0d6b66a5c39aee231b3f3df851f42fee72a95a8c']
for ancestor in ancestors:
    subprocess.run(['git', 'merge-base', '--is-ancestor', ancestor, HEAD], cwd=W, check=True)
out = {'grade':'INDEPENDENT_SOURCE_INPUT_EQUIVALENCE_ONLY', 'head':HEAD, 'prior_MODEL_review_base':BASE, 'full_product_modules_byte_exact_419':exact, 'native_module_whole_inverse':'EXACT419_when_ONLY_incoming_READ_guard_check_is_restored', 'all_other_native_named_nodes_AST_exact':len(old_nodes)-len(changed), 'original_reviewed_model_nodes_AST_exact':model_names, 'service_whole_test_byte_exact':service_test, 'MODEL_all5_test_bodies_AST_exact':tests, 'MODEL_whole_inverse':'EXACT419_except_only_imports_and_replaced_journal_data_helper', 'qualified_current_source_inputs':len(source_input['source_shas']), 'source_input_proof_recorded_head':source_input['head'], 'ordinary_dependency_ancestors':ancestors, 'no_product_or_test_imports':True, 'native':'ALL14_UNRUN', 'limits':'Source equivalence does not qualify current physical actor operation, copied/stale installed machine inventory or missing genuine approved ENTRY/TX2/O2/cancel/reopen controls.'}
p = Q/'E11_INDEPENDENT_JOURNAL_INPUT_INVERSE.json'
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))
