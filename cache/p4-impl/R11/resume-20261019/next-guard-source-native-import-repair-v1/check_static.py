import ast
import difflib
import hashlib
import json
from pathlib import Path
BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p4-impl/R11/resume-20261019/next-guard-source-native-import-repair-v1/")
REL = 'src/trader/admin/ctl/virtual_account.py'
before = (BASE / 'before' / REL).read_bytes()
after = (BASE / 'candidate' / REL).read_bytes()
old, new = ast.parse(before), ast.parse(after)
def names_table(tree):
    return next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_GUARD_METHOD_NAMES' for t in n.targets))
def origin_row(tree):
    return next(r for r in names_table(tree).elts if isinstance(r, ast.Tuple) and isinstance(r.elts[0], ast.Attribute) and r.elts[0].attr == 'GuardOrigin')
row_old, row_new = origin_row(old), origin_row(new)
assert row_old.elts[1].elts[0].value == '__init__'
assert all(n.value != '__init__' for n in row_new.elts[1].elts)
row_old.elts[1].elts.pop(0)
assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
def definitions(raw):
    tree = ast.parse(raw)
    return [(type(n).__name__, n.name, ast.get_source_segment(raw.decode(), n)) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
assert definitions(before) == definitions(after)
patch = ''.join(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile='a/' + REL, tofile='b/' + REL))
with (BASE / 'native-import-fix.patch').open('x', encoding='utf-8', newline='') as f:
    f.write(patch)
result = {'status': 'PASS', 'beforeSha256': hashlib.sha256(before).hexdigest(), 'afterSha256': hashlib.sha256(after).hexdigest(), 'onlyOneOwnInitRowMemberRemoved': True, 'allOldFunctionAndClassSourceExact': True, 'wholeAstEqualAfterAuthorizedOneMemberRemoval': True, 'productImports': False, 'functionalTests': False}
with (BASE / 'ast-preservation.json').open('x', encoding='utf-8') as f:
    json.dump(result, f, indent=2)
    f.write('\n')
print(json.dumps(result))
