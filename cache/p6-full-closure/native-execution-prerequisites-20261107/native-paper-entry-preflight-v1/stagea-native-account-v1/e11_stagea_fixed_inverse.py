from pathlib import Path
import ast
import copy
import hashlib
import io
import json
import subprocess
import tarfile

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-stagea-native-account'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/stagea-native-account-v1'
BASE = 'ab99e3aaefc4276356f097bfe58bb31dc239247c'
HEAD = 'cb858f7a91cfde263c14a4f244bd903b4c133a47'

def archive(ref):
    raw = subprocess.check_output(['git', 'archive', '--format=tar', ref], cwd=W)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        return {member.name: archive.extractfile(member).read() for member in archive if member.isfile()}

def normalized(node):
    return ast.dump(node, include_attributes=False)

def named(tree, name):
    found = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]

def remove_imports(tree, module, aliases):
    removed = []
    kept = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == module:
            removed.extend(alias.name for alias in node.names if alias.name in aliases)
            node.names = [alias for alias in node.names if alias.name not in aliases]
            if not node.names:
                continue
        kept.append(node)
    tree.body = kept
    assert sorted(removed) == sorted(aliases), (module, removed)

before, after = archive(BASE), archive(HEAD)
config = 'src/trader/risk/paper_config.py'
tree = ast.parse(after[config].decode('utf-8'))
original = ast.parse(before[config].decode('utf-8'))
remove_imports(tree, 'trader_domain.paper_financial', ['_NATIVE_PAPER_PROJECTION', '_NATIVE_PAPER_PROJECTION_DEFINITION'])
tree.body = [node for node in tree.body if not (
    isinstance(node, ast.FunctionDef) and node.name == '_make_native_paper_account_reader'
    or isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id in {'_NATIVE_PAPER_ACCOUNT_KEYS', '_NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION'} for target in node.targets)
)]
read = named(tree, 'read_account_keys')
old_read = named(original, 'read_account_keys')
assert isinstance(old_read.body[1], ast.ImportFrom)
read.body.insert(1, copy.deepcopy(old_read.body[1]))
calls = [node for node in ast.walk(read) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_NATIVE_PAPER_ACCOUNT_PROJECTION']
assert len(calls) == 1
calls[0].func.id = 'native_paper_projection'
assert normalized(tree) == normalized(original)

market = 'src/trader/admin/ctl/market_source.py'
tree = ast.parse(after[market].decode('utf-8'))
original = ast.parse(before[market].decode('utf-8'))
remove_imports(tree, 'trader.risk.paper_config', ['_NATIVE_PAPER_ACCOUNT_KEYS', '_NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION'])
current = named(tree, '_required_keys')
old = named(original, '_required_keys')
branch, old_branch = current.body[1], old.body[1]
assert isinstance(branch, ast.If) and isinstance(old_branch, ast.If)
assert isinstance(branch.body[2], ast.Assign) and isinstance(branch.body[2].targets[0], ast.Tuple)
assert isinstance(branch.body[3], ast.If)
assert '_NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION' in ast.unparse(branch.body[2])
del branch.body[2:4]
branch.body[2] = copy.deepcopy(old_branch.body[2])
assert normalized(tree) == normalized(original)

domain = 'src/trader_domain/paper_financial.py'
assert after[domain].startswith(before[domain])
delta = after[domain][len(before[domain]):].decode('utf-8')
added = ast.parse(delta)
assert len(added.body) == 2
assert [node.targets[0].id for node in added.body] == ['_NATIVE_PAPER_PROJECTION', '_NATIVE_PAPER_PROJECTION_DEFINITION']

test = 'tests/unit/service/test_native_stage_a_account.py'
old_t, new_t = ast.parse(before[test].decode('utf-8')), ast.parse(after[test].decode('utf-8'))
old_functions = [node for node in old_t.body if isinstance(node, ast.FunctionDef)]
assert len(old_functions) == 2
for node in old_functions:
    assert normalized(named(new_t, node.name)) == normalized(node)
new_tests = [node.name for node in new_t.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
assert len(new_tests) == 3
store = 'src/trader/store/repos/paper.py'
assert after[store] == before[store]
changed = {rel for rel in before if after.get(rel) != before[rel]}
assert changed == {config, market, domain, test, 'AGENTS.md', 'docs/HANDOFF.md'}, changed
assert set(after) == set(before)

out = {'grade': 'INDEPENDENT_FIXED_DELTA_SOURCE_INVERSE_ONLY', 'base': BASE, 'head': HEAD, 'configuration_module_whole_inverse': 'EXACT_after_only_declared_imports_and_new_factory_role_nodes_and_projection_reference', 'market_module_whole_inverse': 'EXACT_after_only_two_imports_and_finite_guard_and_original_reader_call_restore', 'Domain_old_bytes_literal_prefix': 'EXACT', 'Domain_EOF_only_two_original_exports': True, 'Store_whole_bytes': 'EXACT_ab99', 'old_two_test_function_AST': 'EXACT_ab99', 'other_original_files_byte_exact': len(before)-len(changed), 'only_changed': sorted(changed), 'source_sha256': {rel: hashlib.sha256(after[rel]).hexdigest() for rel in [config, market, domain, store, test]}, 'native': 'ALL3_UNRUN', 'no_product_or_test_imports': True}
p = Q / 'E11_FIXED_DELTA_INDEPENDENT_INVERSE.json'
p.write_text(json.dumps(out, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'other_original_files_byte_exact': out['other_original_files_byte_exact']}))
