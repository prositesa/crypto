"""Independent bounded normalization of actual defaults and fixture migrations."""
from pathlib import Path
from collections import Counter
import ast
import copy
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)


def definition(tree, name, owner=None):
    body = tree.body if owner is None else next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == owner).body
    return next(n for n in body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == name)


def assignment(node, name):
    return isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)


class PrepareNormalizer(ast.NodeTransformer):
    def visit_Assign(self, node):
        if assignment(node, 'commit_cutset') or assignment(node, 'commit_cell'):
            return None
        if any(isinstance(t, ast.Tuple) and [getattr(e, 'id', None) for e in t.elts] == ['capture_commit', 'read_commit_cell'] for t in node.targets):
            return None
        return self.generic_visit(node)

    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Subscript) and isinstance(node.value.func.value, ast.Name) and node.value.func.value.id == 'commit_cell':
            return None
        return self.generic_visit(node)

    def visit_Call(self, node):
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == '_PreparedAssociation':
            assert isinstance(node.args[-1], ast.Name) and node.args[-1].id == 'commit_cutset'
            node.args.pop()
        return node


class FixtureNormalizer(ast.NodeTransformer):
    def visit_Assign(self, node):
        if any(assignment(node, n) for n in ('guard_owner', 'guard_activation', 'guard_payload')):
            return None
        return self.generic_visit(node)

    def visit_Assert(self, node):
        names = {n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)}
        if names & {'guard_owner', 'guard_activation'}:
            return None
        return node

    def visit_Call(self, node):
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == 'max':
            node.args = [n for n in node.args if 'guard_payload' not in {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}]
        if isinstance(node.func, ast.Name) and node.func.id == 'replace':
            node.keywords = [n for n in node.keywords if n.arg not in ('ceiling', 'guard', 'guard_origin') or 'guard_payload' not in {x.id for x in ast.walk(n.value) if isinstance(x, ast.Name)}]
        return node


def main():
    output = HERE / 'candidate-v14-source-fixture-AST-proof-v1.json'
    assert not output.exists()
    bundle_path = HERE / 'candidate-bundle-v14-pinned.json'
    assert sha(bundle_path) == 'ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
    bundle = json.loads(bundle_path.read_text())
    freeze = json.loads((HERE / 'prototype-before-d992815e-v1.json').read_text())
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    proposed = json.loads((HERE / 'guard-association-exact-links-api-delta-01a16039-v2.json').read_text())
    actual = {p: ast.parse((ROOT / p).read_text(encoding='utf-8')) for p in bundle['paths'] if p in freeze['pins']}
    candidate = {p: ast.parse(Path(row['candidate']).read_text(encoding='utf-8')) for p, row in bundle['paths'].items()}
    assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in bundle['paths'].values())
    guard_path = 'src/trader/risk/paper_guard.py'
    originals_exact = []
    for label, expected_hash in proposed['preserve_complete_existing_function_AST_sha256'].items():
        prefix, name = label.split('.', 1)
        if prefix == 'paper_guard':
            tree, owner = candidate[guard_path], None
        elif prefix == 'PaperGuardOwner':
            tree, owner = candidate[guard_path], 'PaperGuardOwner'
        else:
            tree = candidate['src/trader/admin/ctl/virtual_account.py']
            owner = '_NativePaperConfiguration' if prefix == '_NativePaperConfiguration' else None
        node = copy.deepcopy(definition(tree, name, owner))
        if label == 'PaperGuardOwner.__init__':
            removed = [n for n in node.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Attribute) and t.attr == '_commit_source' for t in n.targets)]
            assert len(removed) == 1
            node.body = [n for n in node.body if n not in removed]
        assert hashlib.sha256(dump(node).encode()).hexdigest() == expected_hash, label
        originals_exact.append(label)
    old_prepare = definition(actual[guard_path], '_prepare', 'PaperGuardOwner')
    new_prepare = PrepareNormalizer().visit(copy.deepcopy(definition(candidate[guard_path], '_prepare', 'PaperGuardOwner')))
    assert dump(old_prepare) == dump(new_prepare)
    assert dump(definition(actual[guard_path], '_Prepared')) == dump(definition(candidate[guard_path], '_Prepared'))
    old_assoc = definition(actual[guard_path], '_PreparedAssociation')
    new_assoc = copy.deepcopy(definition(candidate[guard_path], '_PreparedAssociation'))
    added = [n for n in new_assoc.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'commit_cutset']
    assert len(added) == 1
    new_assoc.body = [n for n in new_assoc.body if n not in added]
    assert dump(old_assoc) == dump(new_assoc)
    old_memory = actual['src/trader/risk/memory_store.py']
    new_memory = candidate['src/trader/risk/memory_store.py']
    assert dump(definition(old_memory, '_prepare', 'MemoryRiskRepository')) == dump(definition(new_memory, '_prepare', 'MemoryRiskRepository'))
    assert dump(definition(old_memory, '__init__', 'MemoryRiskRepository')) == dump(definition(new_memory, '__init__', 'MemoryRiskRepository'))
    fixtures = {}
    for p in bundle['existing_fixture_scope']:
        old_tree, new_tree = actual[p], copy.deepcopy(candidate[p])
        before = Counter(dump(n) for n in ast.walk(old_tree) if isinstance(n, ast.Assert))
        after = Counter(dump(n) for n in ast.walk(new_tree) if isinstance(n, ast.Assert))
        assert not (before - after), p
        if p.endswith('test_native_risk_policy_binding.py'):
            old_helper = definition(old_tree, '_bound_case')
            new_helper = definition(new_tree, '_bound_case')
            start = next(i for i, n in enumerate(new_helper.body) if assignment(n, 'guard_owner'))
            original_block = next(i for i, n in enumerate(old_helper.body) if assignment(n, 'guard_activation'))
            new_helper.body[start:start + 5] = copy.deepcopy(old_helper.body[original_block:original_block + 2])
            guard_index = next(i for i, n in enumerate(new_helper.body) if assignment(n, 'guard_t'))
            new_helper.body[guard_index] = copy.deepcopy(next(n for n in old_helper.body if assignment(n, 'guard_t')))
        else:
            target = '_configured_case' if p.endswith('test_paper_fee_wiring.py') else 'test_native_stage_a_collects_candidate_and_genuine_retained_reservation_keys'
            helper = definition(new_tree, target)
            index = new_tree.body.index(helper)
            new_tree.body[index] = FixtureNormalizer().visit(helper)
        assert dump(old_tree) == dump(new_tree), p
        fixtures[p] = {'all_original_assertions': sum(before.values()), 'candidate_assertions': sum(after.values()), 'all_original_assertions_retained': True, 'whole_module_AST_exact_after_declared_fixture_normalization': True}
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    result = {'schema': 'cache-guard-v14-bounded-original-source-fixture-AST-proof-v1', 'bundle_sha256': sha(bundle_path), 'existing_function29_exact_after_only_declared_owner_init_insertion': originals_exact, 'prepare_capture_cell_bind_only_normalization_rest_AST_exact': True, 'private_Prepared_unchanged': True, 'private_PreparedAssociation_one_cutset_field_only': True, 'memory_prepare_and_init_AST_exact': True, 'fixture_proofs': fixtures, 'actual968_same_memory2_exact': True, 'runtime_or_adoption_claim': False, 'helper_sha256': sha(Path(__file__))}
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(output), 'sha256': sha(output), 'preserved_functions': len(originals_exact), 'fixture_proofs': fixtures, 'runtime': False}))


if __name__ == '__main__':
    main()

