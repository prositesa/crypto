"""Retire only canceled private graph-fence subjects; preserve retained guard tests."""
import ast
from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
path = root / 'tests/unit/risk/test_paper_guard_source.py'
area = root / '.cache/p5-closure-20261123/legacy-guard-collection-20261124'
area.mkdir(parents=True, exist_ok=True)
original = path.read_bytes()
(area / 'test_paper_guard_source.before.py').write_bytes(original)
text = original.decode('utf-8')
tree = ast.parse(text)
retired = 'test_direct_guard_registration_rejects_fake_bound_graph_before_any_callback'
node, = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == retired]
lines = text.splitlines(keepends=True)
del lines[node.lineno - 1:node.end_lineno]
updated = ''.join(lines)
old = '''    [
        config_custody._NativeIdentityLink,
        config_custody._NativeStorage,
        guard._NativeBinding,
        guard._PreparedAssociation,
    ],
    ids=("identity-link", "native-storage", "guard-binding", "guard-association"),'''
new = '''    [guard._PreparedAssociation],
    ids=("guard-association",),'''
assert updated.count(old) == 1
updated = updated.replace(old, new, 1)
updated = updated.replace('from tests.unit.risk.test_paper_config_source import _risk_selection, _selection',
                          'from tests.unit.risk.test_paper_config_source import _risk_selection')
updated = updated.replace('from trader.risk import paper_config as config_custody\r\n', '')
updated = updated.replace('from trader.risk import paper_config as config_custody\n', '')
updated = updated.replace('\n\n\n\n\ndef test_public_view_copy', '\n\n\ndef test_public_view_copy')
candidate = ast.parse(updated)
before_defs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
after_defs = {n.name: n for n in candidate.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
assert set(before_defs) - set(after_defs) == {retired}
assert not set(after_defs) - set(before_defs)
for name, after in after_defs.items():
    before = before_defs[name]
    if name == 'test_private_diagnostic_metadata_repr_never_traverses_opaque_payload':
        assert ast.dump(ast.Module(body=before.body, type_ignores=[])) == ast.dump(ast.Module(body=after.body, type_ignores=[]))
        assert ast.dump(before.args) == ast.dump(after.args)
    else:
        assert ast.dump(before) == ast.dump(after), name
assert '_NativeIdentityLink' not in updated and '_NativeStorage' not in updated
assert '_NativeGuardCompositionSeal' not in updated and 'config_custody' not in updated
assert '_copy_guard_view' in updated and 'guard._PreparedAssociation' in updated
path.write_text(updated, encoding='utf-8', newline='\n')
proof = dict(status='EXACT_RETIRED_SUBJECT_ONLY_ALL_RETAINED_BODIES_IDENTICAL',
    before_sha256=hashlib.sha256(original).hexdigest(),
    after_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    retired_test=retired, retained_definitions=len(after_defs),
    retained_repr_body_identical=True, product_modified=False,
    runtime='UNRUN', real_math_money_freshness_copy_lifecycle_assertions_held=True)
(area / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
