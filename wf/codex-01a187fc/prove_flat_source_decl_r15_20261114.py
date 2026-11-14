"""Pure AST/byte projection and the unchanged, narrowly selected HYG rule."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import collections
import dataclasses
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
lease = json.loads((R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_R15_FLAT_SOURCE_DECLARATION_LEASE.json').read_bytes())
E = Path(lease['cache_output'])
sha = lambda b: hashlib.sha256(b).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)

class RegistryName(ast.NodeTransformer):
    def visit_Name(self, node):
        if node.id == '_NATIVE_FLAT_PORTS_ISSUED':
            return ast.copy_location(ast.Name(id='issued', ctx=node.ctx), node)
        return node

old_raw = {name: (E/'before'/name).read_bytes() for name in lease['files_before']}
new_raw = {name: (E/'candidate'/name).read_bytes() for name in lease['files_before']}
assert all(sha(raw) == lease['files_before'][name] for name, raw in old_raw.items())
assert all((W/name).read_bytes() == raw for name, raw in old_raw.items())
store_name = 'src/trader/store/repos/paper.py'
old_store, new_store = (raw.decode('utf-8') for raw in (old_raw[store_name], new_raw[store_name]))
old_tree, new_tree = ast.parse(old_store), ast.parse(new_store)
old_factory = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == '_make_native_flat_declaration_factory')
new_factory = next(n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == '_make_native_flat_declaration_factory')
for name in ('_native_flat_ports_canonical', 'declare'):
    old_scope = old_tree.body if name == '_native_flat_ports_canonical' else old_factory.body
    new_scope = ast.walk(new_tree) if name == '_native_flat_ports_canonical' else new_factory.body
    originals = [n for n in old_scope if isinstance(n, ast.FunctionDef) and n.name == name]
    candidates = [n for n in new_scope if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(originals) == len(candidates) == 1
    assert dump(RegistryName().visit(originals[0])) == dump(candidates[0]), name
assert len(new_factory.args.args) == 1 and new_factory.args.args[0].arg == 'issued'
new_factory.args.args.clear()
assert dump(RegistryName().visit(old_factory)) == dump(new_factory)
old_block = (E/'ORIGINAL_DECLARATION_BLOCK.txt').read_text(encoding='utf-8')
start = old_store.index(old_block)
prefix, suffix = old_store[:start], old_store[start+len(old_block):]
assert new_store.startswith(prefix) and new_store.endswith(suffix)
assert prefix + old_block + suffix == old_store
# Only the claimed declaration-family block changed; all other Store bytes remain exact.
native_name = 'src/trader/risk/native_paper.py'
native = new_raw[native_name].decode('utf-8')
for _, added in json.loads((E/'NATIVE_LITERAL_ADDITIONS.json').read_bytes()):
    assert added in native
    native = native.replace(added, '', 1)
assert native.encode('utf-8') == old_raw[native_name]
test_name = 'tests/unit/service/test_native_paper_query_lifecycle.py'
assert new_raw[test_name].startswith(old_raw[test_name])
old_test, new_test = (ast.parse(raw.decode('utf-8')) for raw in (old_raw[test_name], new_raw[test_name]))
assert all(dump(a) == dump(b) for a, b in zip(old_test.body, new_test.body[:len(old_test.body)], strict=True))
test_functions = {n.name: n for n in new_test.body if isinstance(n, ast.FunctionDef)}
new_name = 'test_flat_source_declaration_private_cells_reject_donation_before_original_use'
old_name = 'test_query_cold_import_preserves_original_runtime_metadata_and_rejects_boot_role_donation'
assert new_name in test_functions and old_name in test_functions
for call in ast.walk(new_test):
    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize' and call.args:
        value = ast.literal_eval(call.args[0])
        names = value.split(',') if isinstance(value, str) else value
        assert 'request' not in [name.strip() for name in names]
new_test_fn = test_functions[new_name]
decorator = new_test_fn.decorator_list[0]
assert isinstance(decorator, ast.Call) and ast.literal_eval(decorator.args[0]) == 'mutation'
assert ast.literal_eval(decorator.args[1]) == ['canonical_cell', 'declare_cell', 'canonical_code', 'declare_code']
code_assignment = next(n for n in new_test_fn.body if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == 'code' for t in n.targets))
embedded = code_assignment.value.func.value.value
for mode in ast.literal_eval(decorator.args[1]):
    compile(embedded.replace('__SUBJECT__', repr(mode)), '<cold-original-declaration>', 'exec')
projection = {
    'at': datetime.now(timezone.utc).isoformat(), 'status': 'EXACT_SCOPED_SOURCE_AND_ORIGINAL_BODY_INVERSES',
    'files': {name: {'before': sha(old_raw[name]), 'candidate': sha(new_raw[name])} for name in old_raw},
    'Store_outside_claimed_block_RAW_exact': True,
    'complete_original_canonical_and_declare_AST_except_registry_Name_exact': True,
    'original_private_factory_AST_except_new_private_parameter_and_registry_Name_exact': True,
    'whole_Native_RAW_inverse_only_two_closed5_sets_and_existing_declaration_metadata_row': True,
    'original_entire_test_RAW_prefix_and_AST_exact': True,
    'new_embedded_program4_compile_and_literal_selectors_reserved_names_preflight': True,
    'sourceports_FIVE_and_journal_FOUR_ABI': 'Original definitions and all old construction fields unchanged; Native economic FIVE-field row ABI unchanged',
    'authority': 'No new Source class, financial/readiness role, raw registry export or physical debt/weakGC change',
    'runtime_typing': 'UNRUN', 'phase5': 'OPEN',
}
(E/'SOURCE_PROJECTION.json').write_text(json.dumps(projection, indent=2)+'\n', encoding='utf-8')

# Reuse the exact existing pure AST definitions, without importing a product/test module.
sources_path = W/'tests/architecture/rules/sources.py'
hyg_path = W/'tests/architecture/rules/hygiene.py'
sb, hb = sources_path.read_bytes(), hyg_path.read_bytes()
st, ht = ast.parse(sb.decode('utf-8')), ast.parse(hb.decode('utf-8'))
structs = [n for n in st.body if isinstance(n, ast.ClassDef) and n.name in {'Violation', 'Resolver'}]
constants = {'MUTABLE_CONSTRUCTORS', 'MUTABLE_DISPLAYS', 'EXEMPT_MODULE_NAMES', 'MUTATING_METHODS', '_WORK_STATEMENTS'}
functions = {'_is_main_guard', '_is_container_display', '_is_empty_or_constructed', '_bound_names', '_module_containers', '_locally_bound', '_mutated_names', '_mutated_name', '_statement_findings', 'scan_import_time_state'}
selected = [n for n in ht.body if (isinstance(n, ast.FunctionDef) and n.name in functions)
            or (isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id in constants)]
assert len(structs) == 2 and len(selected) == len(constants)+len(functions)
assert not any(isinstance(n, (ast.Import, ast.ImportFrom)) for top in structs+selected for n in ast.walk(top))
namespace = {'__name__': '__main__', 'ast': ast, 'dataclass': dataclasses.dataclass}
exec(compile(ast.Module(body=structs+selected, type_ignores=[]), '<unchanged-pure-AST-HYG-rule>', 'exec'), namespace)
rows = {}
for label, raw_files in (('before', old_raw), ('candidate', new_raw)):
    rows[label] = [dataclasses.asdict(v) for name in (store_name, native_name)
                   for v in namespace['scan_import_time_state'](ast.parse(raw_files[name].decode('utf-8')), name)]
keys = lambda values: collections.Counter((v['path'], v['rule'], v['detail']) for v in values)
removed, added = keys(rows['before'])-keys(rows['candidate']), keys(rows['candidate'])-keys(rows['before'])
assert not added
assert sum(removed.values()) == 1 and '_NATIVE_FLAT_PORTS_ISSUED' in next(iter(removed))[2]
assert next(iter(removed))[1] == 'HYG-2'
assert sources_path.read_bytes() == sb and hyg_path.read_bytes() == hb
rule_result = {'status': 'ONE_CLAIMED_HYG2_TARGET_REMOVED_BY_UNCHANGED_PURE_AST_RULE',
               'rules': {'sources.py': sha(sb), 'hygiene.py': sha(hb)},
               'removed': [{'path': k[0], 'rule': k[1], 'detail': k[2], 'count': count} for k, count in removed.items()],
               'added': [], 'before': rows['before'], 'candidate': rows['candidate'],
               'all_other_findings_in_two_files_exact': True, 'whole_HYG': 'OPEN_NO_FULL_RESCAN_OR_ACCEPTANCE',
               'runtime': 'UNRUN'}
(E/'TARGET_HYG_AST_PROOF.json').write_text(json.dumps(rule_result, indent=2)+'\n', encoding='utf-8')
selectors = [f'{test_name}::{new_name}', f'{test_name}::{old_name}']
(E/'SELECTORS.json').write_text(json.dumps(selectors, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'projection_sha256': sha((E/'SOURCE_PROJECTION.json').read_bytes()),
                  'target_sha256': sha((E/'TARGET_HYG_AST_PROOF.json').read_bytes()),
                  'selectors_sha256': sha((E/'SELECTORS.json').read_bytes()),
                  'removed': rule_result['removed'], 'cases': 'NEW4+CHANGED_DEPENDENCY_OLD1',
                  'runtime': 'UNRUN'}))
