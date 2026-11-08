import ast
import hashlib
import json
import pathlib
import subprocess
from datetime import datetime, timezone

root = pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q = pathlib.Path(__file__).parent
base = 'a8293f4cc'
files = [
    'src/trader/store/repos/system_orders.py',
    'src/trader/store/journal_db.py',
    'src/trader/sys/service/oms_runtime.py',
    'tests/unit/service/test_native_system_query.py',
    'tests/unit/service/test_system_startup_recovery.py',
]
allowed = {
 files[0]: {'SystemOrderSnapshots.__init__', 'SystemOrderSnapshots.recovery_reads', 'SystemOrderSnapshots.reap_origins'},
 files[1]: {'DbJournal.never_sent', 'DbJournal.dispatch_state', 'DbJournal.load_keys'},
 files[2]: {'AsyncOmsRuntime._run_system_call', 'AsyncOmsRuntime._system_primitive'},
 files[3]: set(),
 files[4]: {'_real_clock_risk'},
}

def nodes(tree, prefix=''):
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            name = prefix + node.name
            if isinstance(node, ast.ClassDef):
                result.update(nodes(node, name + '.'))
            else:
                result[name] = ast.dump(node, include_attributes=False)
    return result

proof = {}
for relative in files:
    before = subprocess.check_output(['git', 'show', f'{base}:{relative}'], cwd=root).decode('utf-8')
    raw = (root / relative).read_bytes()
    after = raw.decode('utf-8')
    old, new = nodes(ast.parse(before)), nodes(ast.parse(after))
    changes = sorted(name for name in old if old[name] != new.get(name))
    assert set(changes) <= allowed[relative], (relative, changes)
    assert set(old) <= set(new), relative
    proof[relative] = {'sha256': hashlib.sha256(raw).hexdigest(), 'changed_original_nodes': changes,
                       'all_other_original_nodes_exact': True, 'original_node_count': len(old),
                       'added_nodes': sorted(set(new) - set(old))}
    (q / ('COMPLETE_BEFORE_' + relative.replace('/', '__'))).write_text(before, encoding='utf-8')

helper = files[4]
before = subprocess.check_output(['git', 'show', f'{base}:{helper}'], cwd=root).decode('utf-8')
after = (root / helper).read_text(encoding='utf-8')
after = after.replace('def _real_clock_risk(\n    directory: Path, *, journal_timeout_ms: int = FUNCTIONAL_JOURNAL_WAIT_MS\n)', 'def _real_clock_risk(directory: Path)')
after = after.replace('ExecutionStoreRuntime(clock, journal_timeout_ms=journal_timeout_ms)',
                      'ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)')
assert ast.dump(ast.parse(before), include_attributes=False) == ast.dump(ast.parse(after), include_attributes=False)

class JournalDefaultInverse(ast.NodeTransformer):
    def visit_If(self, node):
        if any(isinstance(v, ast.Name) and v.id == '_observation' for v in ast.walk(node.test)):
            return None
        return self.generic_visit(node)

    def visit_FunctionDef(self, node):
        kept = [(arg, value) for arg, value in zip(node.args.kwonlyargs, node.args.kw_defaults)
                if arg.arg != '_observation']
        node.args.kwonlyargs = [arg for arg, _value in kept]
        node.args.kw_defaults = [value for _arg, value in kept]
        return self.generic_visit(node)

journal_path = files[1]
old_journal = ast.parse(subprocess.check_output(['git', 'show', f'{base}:{journal_path}'], cwd=root).decode('utf-8'))
new_journal = JournalDefaultInverse().visit(ast.parse((root / journal_path).read_text(encoding='utf-8')))
old_nodes, new_nodes = nodes(old_journal), nodes(new_journal)
for name in allowed[journal_path]:
    assert old_nodes[name] == new_nodes[name], name

tree = ast.parse((root / files[3]).read_text(encoding='utf-8'))
name = 'test_actual_metadata_observation_timeout_retains_same_writer_debt'
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
parameters = next(d for d in node.decorator_list if isinstance(d, ast.Call))
assert ast.literal_eval(parameters.args[0]) == 'operation'
values = ast.literal_eval(parameters.args[1])
assert values == ['KEYS', 'STATE', 'NEVER_SENT']
for item in ast.walk(tree):
    if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute) and item.func.attr == 'parametrize':
        names = ast.literal_eval(item.args[0])
        names = names.split(',') if isinstance(names, str) else names
        assert 'request' not in [v.strip() for v in names]
selectors = [f'{files[3]}::{name}[{value}]' for value in values]
(q / 'COMPLETE_OBSERVATION_SELECTORS.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
patch = subprocess.check_output(['git', 'diff', base, '--', *files], cwd=root)
(q / 'COMPLETE_OBSERVATION_SOURCE.patch').write_bytes(patch)
result = {'utc': datetime.now(timezone.utc).isoformat(), 'base': base,
          'grade': 'SOURCE_STATIC_ONLY_NATIVE_UNRUN', 'files': proof,
          'helper_whole_module_inverse': True,
          'journal_three_original_bodies_exact_after_only_declared_optional_loan_inverse': True,
          'AsyncOmsRuntime._reap': 'original whole AST exact',
          'legacy_test_nodes': 'all original named bodies exact',
          'new_literal_native_cases': selectors, 'native_count': 3,
          'static': 'Ruff/format/strict mypy5 PASS; current pregate pending',
          'old_source_finding': '2b8 OPEN1 retained pending integrated review/current native',
          'native_hold': 'Claude resources; no native launched',
          'diff_sha256': hashlib.sha256(patch).hexdigest()}
(q / 'COMPLETE_OBSERVATION_SOURCE_PROOF.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
