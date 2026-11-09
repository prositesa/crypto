"""Only bytes/AST from frozen original source; no product or test import."""
import ast
import copy
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
BASE = '0d6b66a5c39aee231b3f3df851f42fee72a95a8c'
CHANGED = {
    'src/trader/store/connection.py': {'WriterConnection.__init__', 'WriterConnection.query', 'WriterConnection.execute', 'WriterConnection.executemany', 'WriterConnection.transaction'},
    'src/trader/store/writer_thread.py': {'WriterThread.__init__', 'WriterThread._open', 'WriterThread._work', 'WriterThread._observe_audit_prefix', 'WriterThread._observe_configuration'},
    'src/trader/store/audit_db.py': {'AuditLog.append_pending', 'AuditLog._verify_after'},
    'src/trader/store/runtime.py': set(),
    'src/trader/sys/service/operating_reader.py': {'NativeOperatingReader.__init__', 'NativeOperatingReader.operating'},
    'src/trader/sys/service/execution_bootstrap.py': {'ProductionExecutionBootstrap._restore_inputs'},
    'src/trader/sys/service/runtime_inputs.py': {'_check_native_operating_reader', '_native_operating_port', '_check_bound_operating_reader', 'RuntimeInputs.__init__'},
    'tests/unit/service/test_native_operating_composition.py': {'test_actual_bootstrap_composes_same_native_reader_and_observed_quality'},
}
NEW = ('tests/unit/store/test_native_store_health.py', 'tests/unit/service/test_native_store_operating.py')
def dump(node): return ast.dump(node, include_attributes=False)
def sha(data): return hashlib.sha256(data).hexdigest()
def git(*args): return subprocess.check_output(['git', *args], cwd=W)
def named(module):
    result = {}
    def collect(body, prefix=''):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                key = prefix + node.name
                result[key] = node
                collect(node.body, key + '.')
    collect(module.body)
    return result

archive = git('archive', '--format=tar', BASE)
with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
    old_bytes = {node.name: bundle.extractfile(node).read() for node in bundle.getmembers() if node.isfile()}
allowed = {*CHANGED, 'AGENTS.md', 'docs/HANDOFF.md', *NEW}
unchanged = []
for name, content in old_bytes.items():
    if name in allowed:
        continue
    assert (W / name).read_bytes() == content, name
    unchanged.append(name)
modules, parsed_old, parsed_new = {}, {}, {}
for name, permitted in CHANGED.items():
    original = ast.parse(old_bytes[name].decode('utf-8'))
    current = ast.parse((W / name).read_text(encoding='utf-8'))
    parsed_old[name], parsed_new[name] = original, current
    before, after = named(original), named(current)
    # A class body changes when a leased child changes; compare each original function directly.
    preserved, changed = [], []
    for key, node in before.items():
        if isinstance(node, ast.ClassDef):
            continue
        assert key in after, (name, key)
        if dump(node) != dump(after[key]):
            assert key in permitted, (name, key)
            changed.append(key)
        else:
            preserved.append(key)
    modules[name] = {'before_sha256': sha(old_bytes[name]), 'after_sha256': sha((W / name).read_bytes()), 'changed_original_functions': changed, 'all_other_original_function_AST_exact': preserved, 'new_named_nodes': sorted(after.keys() - before.keys())}

# Existing original SQL/params/hash bytes are unchanged at the new owned connection seam.
audit_path = 'src/trader/store/audit_db.py'
connection_path = 'src/trader/store/connection.py'
old_audit = parsed_old[audit_path]
fields = next(ast.literal_eval(node.value) for node in old_audit.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == '_FIELDS')
expected_sql = 'INSERT INTO audit_log(' + fields + ') VALUES(' + ','.join('?' for _ in fields.split(',')) + ')'
append = named(parsed_new[connection_path])['WriterConnection._append_audit']
fixed = next(node for node in ast.walk(append) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_NATIVE_STORE_EXECUTE')
actual_sql = ast.literal_eval(fixed.args[1])
assert actual_sql == expected_sql, (actual_sql, expected_sql)
old_pending = named(old_audit)['AuditLog.append_pending']
new_pending = named(parsed_new[audit_path])['AuditLog.append_pending']
old_insert = next(node for node in ast.walk(old_pending) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'execute')
new_insert = next(node for node in ast.walk(new_pending) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_NATIVE_STORE_APPEND_AUDIT')
assert dump(old_insert.args[1]) == dump(new_insert.args[1])
inverse = copy.deepcopy(new_pending)
inverse.body = [node for node in inverse.body if not (isinstance(node, ast.If) and '_NATIVE_STORE_IO_CODES' in ast.unparse(node.test))]
for node in ast.walk(inverse):
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == '_NATIVE_STORE_APPEND_AUDIT':
        node.value = copy.deepcopy(old_insert)
assert dump(inverse) == dump(old_pending)

# The shared verifier preserves every original callback/query/row/hash/scan and
# anchor predicate, with only the restrictive original-error observation added.
old_verifier = named(old_audit)['AuditLog._verify_after']
verifier_inverse = copy.deepcopy(named(parsed_new[audit_path])['AuditLog._verify_after'])
verifier_inverse.body = [node for node in verifier_inverse.body if not (isinstance(node, ast.If) and '_NATIVE_STORE_IO_CODES' in ast.unparse(node.test))]
loop = next(node for node in verifier_inverse.body if isinstance(node, ast.While))
rows = next(node for node in loop.body if isinstance(node, ast.For))
assert isinstance(rows.body[0], ast.Try) and len(rows.body[0].body) == 1
rows.body[0] = rows.body[0].body[0]
anchor_check = rows.body[1]
assert isinstance(anchor_check, ast.If) and isinstance(anchor_check.body[0], ast.If)
anchor_check.body.pop(0)
assert dump(verifier_inverse) == dump(old_verifier)

# Exact existing bootstrap changes only one constructor keyword.
bootstrap = 'src/trader/sys/service/execution_bootstrap.py'
old_boot = named(parsed_old[bootstrap])['ProductionExecutionBootstrap._restore_inputs']
new_boot = copy.deepcopy(named(parsed_new[bootstrap])['ProductionExecutionBootstrap._restore_inputs'])
for node in ast.walk(new_boot):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'NativeOperatingReader':
        assert len(node.keywords) == 1 and node.keywords[0].arg == 'store'
        node.keywords = []
assert dump(new_boot) == dump(old_boot)

# Exact old test cofactor: only final post-clock observation and import, no earlier oracle loss.
old_test = named(parsed_old['tests/unit/service/test_native_operating_composition.py'])['test_actual_bootstrap_composes_same_native_reader_and_observed_quality']
new_test = copy.deepcopy(named(parsed_new['tests/unit/service/test_native_operating_composition.py'])['test_actual_bootstrap_composes_same_native_reader_and_observed_quality'])
old_asserts = [node for node in ast.walk(old_test) if isinstance(node, ast.Assert)]
new_asserts = [node for node in ast.walk(new_test) if isinstance(node, ast.Assert)]
assert len(old_asserts) == len(new_asserts)
delta = [index for index, (a, b) in enumerate(zip(old_asserts, new_asserts, strict=True)) if dump(a) != dump(b)]
assert delta == [len(old_asserts) - 1]
new_asserts[-1].test = copy.deepcopy(old_asserts[-1].test)
assert dump(new_test) == dump(old_test)

selectors = []
for name in NEW:
    for node in ast.parse((W / name).read_text(encoding='utf-8')).body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
            continue
        params = []
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                keys = ast.literal_eval(decorator.args[0])
                assert 'request' not in [part.strip() for part in keys.split(',')]
                params = ast.literal_eval(decorator.args[1])
        selectors.extend(f'{name}::{node.name}[{value}]' for value in params) if params else selectors.append(f'{name}::{node.name}')
old_selector = 'tests/unit/service/test_native_operating_composition.py::test_actual_bootstrap_composes_same_native_reader_and_observed_quality'
out = {
    'grade': 'SOURCE_STATIC_ONLY_ALL_NATIVE_UNRUN', 'base': BASE,
    'claim_head': '266983bd110386b63358346e037ff008e714c744',
    'worktree': str(W), 'branch': 'codex/p5-store-health',
    'lease_sha256': sha((Q / 'ROOT_STORE_HEALTH_SOURCE_LEASE.json').read_bytes()),
    'old_test_cofactor_sha256': sha((Q / 'ROOT_STORE_HEALTH_TEST_COFACTOR.json').read_bytes()),
    'plans': {name: sha((R / name).read_bytes()) for name in ('.cache/p5-design/PLAN.md', '.cache/brain-design/PLAN.md')},
    'modules': modules,
    'fixed_SQL_exact_original': True, 'fixed_SQL_sha256': sha(actual_sql.encode('utf-8')),
    'fixed_SQL_parameter_tuple_AST_and_entire_append_pending_inverse': 'EXACT',
    'shared_actual_verifier_original_callbacks_queries_checker_hash_scan_anchor_inverse': 'EXACT',
    'bootstrap_whole_node_inverse_except_ONE_actual_store_keyword': 'EXACT',
    'old_whole_test_inverse_except_ONE_final_postclock_assertion': 'EXACT',
    'other_original_files_byte_exact': len(unchanged),
    'other_original_src_byte_exact': sum(name.startswith('src/') for name in unchanged),
    'other_original_tests_byte_exact': sum(name.startswith('tests/') for name in unchanged),
    'new_tests': {name: sha((W / name).read_bytes()) for name in NEW},
    'new_native_cases': len(selectors), 'new_selectors': selectors, 'affected_old_selector': old_selector,
    'checks': {'ruff10': 'GREEN', 'format10': 'GREEN', 'mypy10': 'GREEN_ON_PREVIOUS_TINY_METADATA_VERSION_RECHECK_CURRENT_BEFORE_FREEZE', 'native': 'ALL_UNRUN', 'current_default_PG': 'NEXT'},
    'causal_S1': 'Existing event_cursor CHECK last_seq=-1, actual foreign-key-clean audit reference, unchanged schema_digest and original observe_schema/audit.verify accepted before close. No new table/schema or authorizer waiver. Native ORIGINAL Writer reopening acceptance still UNRUN; not called proven baseline until Root actual original run.',
    'genuine_owners': 'New Store tests use actual SystemClock/native Store/SQLite/Writer and functional30s. New Sys fixture uses actual original Core/DurableRiskPublication/Hub/owned Clock with ManualClock for binding only, no RESTORED/health/ENTRY DTO; actual long journal/SQL budgets. Actual original bootstrap consumer and Core/openedPaper join, legacy no-store remains None.',
    'physical_truth': 'Only actual original fixed INSERT+autocommit or successful original COMMIT sets audit success inline. Pending/rollback/model/constraint/abort/prefix are not success. Native original row Code-origin or direct anchor failure latches broken chain; caller abort of same exception remains original and not corruption. Corruption/chain latches cannot clear within lifetime; original close/reopen S1/verify/startup committed grade is clear.',
    'preparation_failures': ['Initial lint8: private defining refs/return count; fixed before native', 'Initial test lint16 and typing5: assertions/import/source/collector narrowings; fixed before native', 'Slotted NativeFinancialStore has no dict; source inspection corrected to exact native MemberDescriptorType owner/name before binding; real donated property getter0 cases authored', 'No public positive metadata setter; original fixed SQL outcome only', 'Normal sync46192 LOCK_HELD after precode invocation, no override/mirror-success claim', 'One apply_patch expected pre-format line mismatch stopped; completed intended narrow Writer witness patch after reread'],
    'limits': ['Current new native/source review/PG/affected checks not yet qualified', 'No in-process integrity recovery/probe loop', 'AI availability HO9-05 and malformed-response owner remain unknown', 'PAPER full default composition/approved ENTRY/final ACTIVE/full5/6/merge/deploy OPEN'],
}
path = Q / 'SOURCE_PROOF_E11.json'
path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
(Q / 'NEW_SELECTORS_E11.json').write_text(json.dumps(selectors + [old_selector], indent=2) + '\n', encoding='utf-8')
(Q / 'SOURCE_DELTA_E11.patch').write_bytes(git('diff', BASE, '--', *CHANGED))
print(json.dumps({'proof': str(path), 'sha256': sha(path.read_bytes()), 'new_native_cases': len(selectors), 'other_files_exact': len(unchanged), 'source_changed_functions': {name: item['changed_original_functions'] for name, item in modules.items()}}, indent=2))
