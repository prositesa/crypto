"""Read-only static/raw audit; no project imports or property executions."""
import ast
import hashlib
import json
import re
from fractions import Fraction
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = ROOT / '.cache/continuation-20261024'
OUT = Path(__file__).resolve().parent
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
A70 = BASE / 'linux-archives/P4-INTEGRATED-A70'
R14 = BASE / 'linux-archives/R14-PROPERTY-DOMAINS'
FILES = ['tests/unit/risk/test_risk_math_properties.py',
         'tests/unit/risk/test_engine_limit_properties.py',
         'tests/unit/risk/test_engine_gate_properties.py']

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')

def defs(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}

def dump(node):
    return ast.dump(node, include_attributes=False)

grid = OUT / 'grid-repair'
application = json.loads((grid / 'application.json').read_text(encoding='utf-8'))
scope = {}
for p, row in application.items():
    before, after = (grid / 'before' / p).read_bytes(), (WT / p).read_bytes()
    assert hashlib.sha256(before).hexdigest() == row['before']
    assert hashlib.sha256(after).hexdigest() == row['after']
    normalized = after.decode('utf-8')
    for old, new in row['changes']:
        assert normalized.count(new) == 1
        normalized = normalized.replace(new, old, 1)
    assert normalized.encode('utf-8') == before
    oldtree, newtree = ast.parse(before), ast.parse(after)
    olddefs, newdefs = defs(oldtree), defs(newtree)
    assert olddefs.keys() == newdefs.keys()
    changed = [n for n in olddefs if dump(olddefs[n]) != dump(newdefs[n])]
    assert changed == [row['function']]
    oldasserts = [dump(n) for n in ast.walk(olddefs[row['function']]) if isinstance(n, ast.Assert)]
    newasserts = [dump(n) for n in ast.walk(newdefs[row['function']]) if isinstance(n, ast.Assert)]
    assert oldasserts == newasserts
    scope[p] = {'before': row['before'], 'after': row['after'], 'changed_function': changed[0],
                'assertions_exact': True, 'all_bytes_exact_after_reversing_four_declared_edits': True,
                'other_definitions_exact': len(olddefs) - 1}
for log, marker in [('ruff.log', 'All checks passed!'), ('format.log', '2 files already formatted'),
                    ('mypy.log', 'Success: no issues found in 2 source files')]:
    assert marker in (grid / log).read_text(encoding='utf-8')
write(grid / 'source-review.json', {'status': 'FROZEN_STATIC_PASS_NATIVE_PENDING', 'scope': scope,
    'only_test_generation_grid_changed': True, 'no_assertions_limits_profile_or_production_changes': True,
    'domains': {'activation': {'old': 4004, 'new': 40004, 'bounds': ['0.95', '1.05']},
                'basis_independence': {'old': 2001, 'new': 20001, 'bounds': ['0.9', '1.1']}},
    'same_examples': [['1.05', '0.9986'], ['0.95', '1.1']],
    'step': {'old': '0.0001', 'new': '0.00001'},
    'static_logs': {p: sha(grid / p) for p in ['ruff.log', 'format.log', 'mypy.log']}})
assert Fraction(9500, 10000) == Fraction(95000, 100000)
assert Fraction(10500, 10000) == Fraction(105000, 100000)
assert Fraction(9000, 10000) == Fraction(90000, 100000)
assert Fraction(11000, 10000) == Fraction(110000, 100000)

oldlog = A70 / 'P4-V-THOROUGH/run.log'
terminal = json.loads((A70 / 'P4-V-THOROUGH/result.json').read_text(encoding='utf-8'))
assert terminal['exit'] == 3 and terminal['source_unchanged'] is True
assert terminal['log_sha256'] == sha(oldlog)
text = oldlog.read_text(encoding='utf-8')
assert 'timed out and was killed' in text
assert 'Hypothesis Statistics' not in text and 'LINUX-GATE-RESULT' not in text
progress = [(i + 1, len(m.group(1))) for i, l in enumerate(text.splitlines())
            if (m := re.match(r'^(\.+)(?:Timeout|$)', l))]
passed_dots = sum(n for _, n in progress)
assert passed_dots == 59

inventory = []
properties = []
for p in FILES:
    tree = ast.parse((A70 / 'source' / p).read_bytes())
    bindings = next((n.value for n in tree.body if isinstance(n, ast.AnnAssign)
                     and isinstance(n.target, ast.Name) and n.target.id == '_P9_BINDING'), None)
    for n in tree.body:
        if not isinstance(n, ast.FunctionDef) or not n.name.startswith('test_'):
            continue
        given = any(isinstance(d, ast.Call) and isinstance(d.func, ast.Name)
                    and d.func.id == 'given' for d in n.decorator_list)
        node = p + '::' + n.name
        ids = [None]
        for d in n.decorator_list:
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'parametrize':
                rows = d.args[1]
                if isinstance(rows, ast.List):
                    ids = [ast.literal_eval(next(k.value for k in row.keywords if k.arg == 'id'))
                           for row in rows.elts]
                else:
                    assert n.name == 'test_p9_each_fence_term_binds_an_approval_at_its_edge'
                    assert isinstance(bindings, ast.Dict)
                    ids = [ast.literal_eval(k) for k in bindings.keys]
        for ident in ids:
            inventory.append({'node': node + ('' if ident is None else '[' + ident + ']'),
                              'hypothesis': given, 'source_order_position': len(inventory) + 1})
        if given:
            properties.append(node)
assert len(properties) == 40 and len(inventory) == 68
assert sum(r['hypothesis'] for r in inventory[:passed_dots]) == 31
assert inventory[passed_dots]['node'].endswith('test_mvp4_an_unknown_venue_only_shrinks_an_approval')
for row in inventory:
    row['old_raw_status'] = ('PASS_PROGRESS_ONLY_NOT_NUMERIC_STATISTICS'
        if row['source_order_position'] <= passed_dots else
        'IN_PROGRESS_AT_KILL' if row['source_order_position'] == passed_dots + 1 else 'NOT_STARTED')
write(OUT / 'original-node-inventory.json', inventory)

r14result = R14 / 'thorough3-result.json'
reused = json.loads(r14result.read_text(encoding='utf-8'))
r14log = R14 / 'thorough3.log'
assert reused['exit'] == 0 and reused['source_unchanged'] is True
assert reused['raw_sha256'] == sha(r14log)
reuse_proof = {}
for node in reused['nodes']:
    p, name = node.split('::')
    originals = defs(ast.parse((R14 / 'source' / p).read_bytes()))
    old = defs(ast.parse((A70 / 'source' / p).read_bytes()))
    current = defs(ast.parse((WT / p).read_bytes()))
    assert dump(originals[name]) == dump(old[name]) == dump(current[name])
    assert reused['statistics'][node]['counts'] == [[10000, 0, 0]]
    assert reused['statistics'][node]['max_examples_stop'] is True
    # Include every local helper/constant referenced transitively by the selected property.
    def named(tree):
        found = defs(tree)
        for item in tree.body:
            if isinstance(item, ast.Assign) and isinstance(item.targets[0], ast.Name):
                found[item.targets[0].id] = item
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                found[item.target.id] = item
        return found
    named_old = named(ast.parse((R14 / 'source' / p).read_bytes()))
    named_a70 = named(ast.parse((A70 / 'source' / p).read_bytes()))
    named_current = named(ast.parse((WT / p).read_bytes()))
    pending, closure = [name], set()
    while pending:
        current_name = pending.pop()
        if current_name in closure:
            continue
        closure.add(current_name)
        current_node = named_old[current_name]
        assert dump(current_node) == dump(named_a70[current_name]) == dump(named_current[current_name])
        pending.extend(n.id for n in ast.walk(current_node)
                       if isinstance(n, ast.Name) and n.id in named_old and n.id not in closure)
    reuse_proof[node] = {'function_ast_sha256': hashlib.sha256(dump(current[name]).encode()).hexdigest(),
                        'function_ast_exact_R14_A70_current': True, 'actual': [10000, 0, 0],
                        'all_referenced_local_helper_constant_asts_exact': sorted(closure)}
fixture_pins = {}
for name in ['engine_support.py', 'family_support.py', 'input_support.py', 'gate_support.py']:
    p = 'tests/unit/risk/' + name
    assert sha(R14 / 'source' / p) == sha(A70 / 'source' / p) == sha(WT / p)
    fixture_pins[p] = sha(WT / p)
remaining = [n for n in properties if n not in reuse_proof]
assert len(remaining) == 37
plugin = ROOT / '.venv/Lib/site-packages/_hypothesis_pytestplugin.py'
statmodule = ROOT / '.venv/Lib/site-packages/hypothesis/statistics.py'
write(OUT / 'diagnosis.json', {'status': 'INFRA_TIMEOUT_NO_ASSERTION_FAILURE_OR_NUMERIC_STATS',
    'original_exit': 3, 'source_unchanged': True, 'timeout_seconds': 7200,
    'faulthandler_seconds': 120, 'faulthandler_is_diagnostic_only': True,
    'raw_log_sha256': sha(oldlog), 'progress_pass_nodes': 59,
    'completed_property_functions_by_source_order': 31,
    'completed_fixed_regressions_by_source_order': 28,
    'mapping_limit': 'source-order inference with unchanged marker-only collection hook; not named native reports',
    'numeric_10000_verified_from_old_interrupted_run': [],
    'total_property_functions': 40, 'total_pytest_nodecases': 68,
    'original_report_missing_reason': 'official pytest_sessionfinish hook and terminal summary never completed',
    'terminal_R14_reuse': {'result': str(r14result), 'result_sha256': sha(r14result),
                          'raw': str(r14log), 'raw_sha256': sha(r14log), 'nodes': reuse_proof,
                          'shared_fixture_files_exact': fixture_pins,
                          'scope': 'same original Binance USD-M/USDT fixture domain, no Kraken USD pool; '
                              'KR12 settlement branches remain inactive; new replay and dual-purpose '
                              'flow changes are not called by these three direct evaluator properties'},
    'local_plugin_observation_research': {'plugin': str(plugin), 'sha256': sha(plugin),
        'statistics_module_sha256': sha(statmodule),
        'seam': 'teardown report._hypothesis_stats / item.hypothesis_statistics, lines313-318/339-366',
        'not_needed': 'one unchanged official terminal process per property already persists rawstatistics'},
    'minimal_next_step': '37 individually terminal thorough jobs, retain actual R14 three; no dots-as-counts',
    'no_runs_imports_git_or_additional_tracked_edits': True})
plan = {'schema': 'phase4-thorough-shards-v1', 'status': 'FROZEN_SOURCE_PLAN_NATIVE_PENDING',
    'profile': 'thorough', 'expected_passing_examples': 10000, 'workers_default': 1, 'workers_maximum': 2,
    'timeout_policy': 'unchanged official PYTEST_TIMEOUT_S=7200 per job; no automatic retry',
    'property_count': 37, 'excluded_terminal_R14_three': reuse_proof,
    'excluded_R14_source_scope_limit': 'exact property ASTs and existing source-domain applicability; not a fresh current-source run',
    'nodes': remaining,
    'source_pins': {p: sha(WT / p) for p in [*FILES, 'scripts/linux_gate.py', 'tests/conftest.py', 'pyproject.toml']},
    'old_whole_run_preserved': str(A70 / 'P4-V-THOROUGH'),
    'acceptance': 'each actual native1PASS, generate10000/0failing, max_examples stop, no skip/error, source unchanged'}
write(OUT / 'shard-plan.json', plan)
print(json.dumps({'grid_review_sha256': sha(grid / 'source-review.json'),
                  'diagnosis_sha256': sha(OUT / 'diagnosis.json'),
                  'plan_sha256': sha(OUT / 'shard-plan.json'), 'properties_to_execute': 37}, indent=2))
