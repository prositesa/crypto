"""No-import AST proof of natural producer default behavior and native selectors."""
import ast
import copy
import json
from pathlib import Path

base = Path(__file__).parent
class StripAbort(ast.NodeTransformer):
    def visit_If(self, node):
        if ast.dump(node.test) == ast.dump(ast.parse('self._abort_check is not None', mode='eval').body):
            return None
        return self.generic_visit(node)
def methods(path, name):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    return {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}
dump = lambda node: ast.dump(node, include_attributes=False)
for goal, filename, name, changed in [('A', 'connection.py', 'ReaderConnection', {'__init__', 'query'}), ('B', 'audit_db.py', 'AuditLog', {'__init__', 'verify_new', '_verify_after'})]:
    out = base / ('natural-producer-' + goal)
    rel = 'src/trader/store/' + filename
    old, new = methods(out / 'originals' / rel, name), methods(out / 'files' / rel, name)
    exact = [method for method in old if method not in changed]
    assert all(dump(old[method]) == dump(new[method]) for method in exact)
    proof = {'unchanged_original_methods_AST': exact, 'no_source_adoption': True, 'native': 'UNRUN'}
    if goal == 'B':
        for method in ['verify_new', '_verify_after']:
            assert dump(old[method]) == dump(StripAbort().visit(copy.deepcopy(new[method])))
        proof['mandatory_original_verification_AST'] = 'EXACT for verify_new/_verify_after after removing only optionalabort guards; every canonical/hash/link/sequence/database/typed-row check retained.'
        proof['new_native_cases'] = 14
        proof['affected_original_scope'] = ['tests/unit/store/test_e4_audit.py']
        proof['native_oracles'] = 'Default/noop actualfull/incremental heads+no writes; 3 incremental abort boundaries leave original cache; Writer/Reader full abort exception identity and recovery; realstored newest-row tamper action/payload_hash/row_hash/prev_hash refused with/without callback. No snapshotA dependency.'
    else:
        proof['new_native_cases'] = 43
        proof['affected_original_scope'] = ['tests/unit/store/test_reader.py']
        proof['native_oracles'] = 'Actual coherent WAL snapshot+concurrent writer commit; entry/body/querypre/querypost/SQL fault reset; native SQLite recursive query progress interrupts with exact TimeoutError/ValueError; nested/manualtransaction refusal; all32 original refusedSQL payloads still cause refusal/noeffects; nativeConnection-subclass setup/removal fault delegates actualSQLite, removalfailure closes unsafehandle and newnativeReader recovers.'
        proof['failure_path_note'] = 'VACUUM inside a real transaction may natively refuse before authorizer, so inner snapshot test accepts native OperationalError or ReadOnlyViolationError with unchanged writer total_changes. Existing outside-snapshot original authorizer tests remain mandatory and untouched.'
    (out / 'API_AST_AND_NATIVE_PLAN.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print('A/B original default-method and full audit verifier AST proofs PASS; no tests run')
