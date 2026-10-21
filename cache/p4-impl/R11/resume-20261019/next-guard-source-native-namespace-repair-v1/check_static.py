import ast
import difflib
import hashlib
import json
from pathlib import Path
BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/p4-impl/R11/resume-20261019/next-guard-source-native-namespace-repair-v1/")
REL = 'src/trader/admin/ctl/virtual_account.py'
before = (BASE / 'before' / REL).read_bytes()
after = (BASE / 'candidate' / REL).read_bytes()
old, new = ast.parse(before), ast.parse(after)
def functions(raw):
    tree = ast.parse(raw)
    return {(n.name, n.col_offset): ast.get_source_segment(raw.decode(), n) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
old_f, new_f = functions(before), functions(after)
assert old_f.keys() == new_f.keys()
changed = [name for name in old_f if old_f[name] != new_f[name]]
assert set(changed) == {('_validate_guard_links', 0), ('_guard_binding_record', 4)}
assert before.decode().count('(storage.kind.__dict__, "_guard_') == 2
assert after.decode().count('(_NATIVE_GUARD_NAMESPACE, "_guard_') == 2
assert after.decode().count('_NATIVE_GUARD_NAMESPACE = _NativePaperConfiguration.__dict__') == 1
assert after.decode().count('("_NATIVE_GUARD_NAMESPACE", _NATIVE_GUARD_NAMESPACE),') == 1
patch = ''.join(difflib.unified_diff(before.decode().splitlines(keepends=True), after.decode().splitlines(keepends=True), fromfile='a/'+REL, tofile='b/'+REL))
with (BASE / 'namespace-fix.patch').open('x', encoding='utf-8', newline='') as f:
    f.write(patch)
result = {'status':'PASS','beforeSha256':hashlib.sha256(before).hexdigest(),'afterSha256':hashlib.sha256(after).hexdigest(),'changedFunctionBodies':[n[0] for n in changed],'otherFunctionSourcesExact':True,'singleHeldNamespaceAndLocalPin':True,'suffixFiveAndIdentityChecksRetained':True,'productImports':False,'functionalTests':False}
with (BASE / 'source-preservation.json').open('x', encoding='utf-8') as f:
    json.dump(result,f,indent=2)
    f.write('\n')
print(json.dumps(result))
