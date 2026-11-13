"""New Portal74 from exact frozen AST/baselines; evidence only, no source/Git/HF edits."""
from pathlib import Path
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
Q = B / 'portal-runtime-next-v1'
E = Q / 'remaining74-v1'
P = Q / 'pregate-v1'
H = '45c3b662e4a51bcb9f3d79473f03eef01546c124'
T = 'c8f9526d05a6b4526722b7cc410c15c07a9ba094'
ADMIN = 'tests/unit/brain/test_adminwire.py'
CORE = 'tests/unit/dash/test_core.py'
ARCH = 'tests/architecture/test_tripwires.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert not E.exists()
pgraw = (P / 'RESULT.json').read_bytes()
assert sha(pgraw) == '6378636440d0c57f699c84695031c5e412fdbe2549f0e9163c95818e2ac01a38'
pg = json.loads(pgraw)
assert pg['head'] == H and pg['tree'] == T and pg['git_metadata_count'] == pg['physical_included_count'] == 2539
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact'] and len(pg['actual_affected_paths']) == 64
afterraw = (P / 'AFTER.json').read_bytes()
assert sha(afterraw) == pg['after_sha256']
after = json.loads(afterraw)
assert 'deploy/router/bootstrap.toml' not in after['files'] and after['protected_physical'] is None
F = Path(pg['worktree'])
assert F.is_relative_to(R / '.claude/worktrees')
reviewpath = Q / 'integrated-review-v1/FINAL_SOURCE_REVIEW.json'
assert sha(reviewpath.read_bytes()) == '634590cd8ee821ccdeef0a650200624d1f8ffc925ae0c98e063ee70b8b8e62e6'
review = json.loads(reviewpath.read_bytes())
assert review['status'] == 'SOURCE_ONLY_C0' and review['open_source_findings'] == 0
assert review['subject']['head'] == H and review['subject']['tree'] == T and review['subject']['tracked_count'] == 2539
pins = review['source9_before']
assert pins == review['source9_after'] and len(pins) == 9
assert all(sha((F / name).read_bytes()) == value == after['files'][name]['sha256'] for name, value in pins.items())
effective = review['effective6_before_after_held']
assert len(effective) == 6
def effective_pins():
    return {name: sha(((R if name.startswith('.cache/') else F) / name).read_bytes()) for name in effective}
assert effective_pins() == effective
healthy_folder = Q / 'healthy-first-v1/DIAG-P6-PORTAL-CORE-HEALTHY1-A'
healthyraw = (healthy_folder / 'ROOT_ACTUAL_RESULT.json').read_bytes()
assert sha(healthyraw) == 'd38c88349e6bcdf7a06e9e2c50cb4b345df5296f593ded002b3bbaef50e2b725'
healthy = json.loads(healthyraw)
assert healthy['head'] == H and healthy['tree'] == T and healthy['exit'] == 0 and healthy['outcomes'] == {'passed': 1}
assert healthy['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and healthy['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert healthy['skips'] == {} and healthy['failures'] == [] and healthy['deselected'] == 0
healthybefore = (healthy_folder / 'BEFORE.json').read_bytes()
assert sha(healthybefore) == healthy['actual_artifacts']['ROOT_BEFORE.json']['sha256']
assert json.loads(healthybefore) == after
healthystart = json.loads((healthy_folder / 'START.json').read_bytes())
healthy_selector = CORE + '::test_original_core_projection_read_reaches_native_portal_client_without_mutation'
assert healthystart['command'][healthystart['command'].index('--') + 1:] == [healthy_selector]
helper = R / '_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py'
helperraw = helper.read_bytes()
assert sha(helperraw) == '1051081e6ff89eee04b395658c15af4deb437bb03d35b81ac450a9bbfc5a335f'
defs = [node for node in ast.parse(helperraw.decode('utf-8')).body if isinstance(node, ast.FunctionDef) and node.name in {'literal_names', 'census'}]
assert len(defs) == 2
namespace = {'ast': ast, 'sha': sha}
exec(compile(ast.Module(body=defs, type_ignores=[]), '<same-pinned-pure-AST-census>', 'exec'), namespace)
raws = {name: (F / name).read_bytes() for name in [ADMIN, CORE, ARCH]}
trees = {name: ast.parse(raw.decode('utf-8')) for name, raw in raws.items()}
def topdefs(tree):
    return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
current = {name: topdefs(tree) for name, tree in trees.items()}
admin_before_path = Q / 'source-release-v1/BEFORE' / ADMIN
admin_before = admin_before_path.read_bytes()
old_admin = topdefs(ast.parse(admin_before.decode('utf-8')))
assert all(ast.dump(node) == ast.dump(current[ADMIN][name]) for name, node in old_admin.items())
old_admin_rows = namespace['census'](ADMIN, admin_before)
assert sum(row['literal_cases'] for row in old_admin_rows) == 37
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
arch_before = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'show', 'f96e308b05e76add9c780e095b51210973bc1327:' + ARCH], cwd=R, env=env)
old_arch = topdefs(ast.parse(arch_before.decode('utf-8')))
assert len(old_arch) == 129
assert all(ast.dump(node) == ast.dump(current[ARCH][name]) for name, node in old_arch.items())
selected = {
    ADMIN: [node for name, node in current[ADMIN].items() if name.startswith('test_') and name not in old_admin],
    CORE: [node for name, node in current[CORE].items() if name.startswith('test_')],
    ARCH: [node for name, node in current[ARCH].items() if name.startswith('test_') and name not in old_arch],
}
rows = {}
for name, nodes in selected.items():
    assert all(isinstance(node, ast.FunctionDef) for node in nodes)
    projected = ast.unparse(ast.Module(body=nodes, type_ignores=[])).encode('utf-8')
    projected_rows = namespace['census'](name, projected)
    for row in projected_rows:
        original = current[name][row['selector'].split('::')[-1]]
        assert row['function_AST_sha256'] == sha(ast.dump(original).encode('utf-8'))
        row['source_sha256'] = sha(raws[name])
        row['function_line'] = original.lineno
    rows[name] = projected_rows
assert len(rows[ADMIN]) == 5 and sum(row['literal_cases'] for row in rows[ADMIN]) == 21
assert len(rows[CORE]) == 13 and sum(row['literal_cases'] for row in rows[CORE]) == 34
assert len(rows[ARCH]) == 2 and sum(row['literal_cases'] for row in rows[ARCH]) == 20
excluded = [row for row in rows[CORE] if row['selector'] == healthy_selector]
assert len(excluded) == 1 and excluded[0]['literal_cases'] == 1
remaining = [row for file_rows in rows.values() for row in file_rows if row['selector'] != healthy_selector]
assert len(remaining) == 19 and sum(row['literal_cases'] for row in remaining) == 74
assert len({row['selector'] for row in remaining}) == 19
assert all('[' not in row['selector'] for row in remaining)
toolpins = {
    '_wf/claude-85437152/pregate.py': '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7',
    '_wf/claude-85437152/run_with_receipt.py': '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db',
    '_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py': '4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2',
    '_wf/codex-01a187fc/archive_current_bounded_x86.py': 'da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c',
}
assert all(sha((R / name).read_bytes()) == value for name, value in toolpins.items())
assert all(sha((F / name).read_bytes()) == value for name, value in pins.items()) and effective_pins() == effective
assert sha(helper.read_bytes()) == sha(helperraw)
E.mkdir()
(E / 'SELECTORS.json').write_text(json.dumps([row['selector'] for row in remaining], indent=2) + '\n', encoding='utf-8')
(E / 'SELECTED_NEW74_AST.json').write_text(json.dumps(remaining, indent=2) + '\n', encoding='utf-8')
(E / 'EXCLUDED_HEALTHY1_AST.json').write_text(json.dumps(excluded, indent=2) + '\n', encoding='utf-8')
proof = {'head': H, 'tree': T, 'git_metadata_count': 2539, 'pregate_sha256': sha(pgraw),
         'independent_source9_review_sha256': sha(reviewpath.read_bytes()), 'source9_pins': pins, 'effective6_pins': effective,
         'healthy1_result_sha256': sha(healthyraw), 'healthy1_receipt_sha256': healthy['actual_artifacts']['receipt.json']['sha256'],
         'all_tracked_inputs_match_healthy_before_and_pregate_after': json.loads(healthybefore) == after,
         'adminwire_before_sha256': sha(admin_before), 'adminwire_old37_functions_AST_exact': len(old_admin_rows),
         'adminwire_new_functions': len(rows[ADMIN]), 'adminwire_new_cases': sum(row['literal_cases'] for row in rows[ADMIN]),
         'core_all_new_functions': len(rows[CORE]), 'core_all_new_cases': sum(row['literal_cases'] for row in rows[CORE]),
         'architecture_before_commit': 'f96e308b05e76add9c780e095b51210973bc1327', 'architecture_before_sha256': sha(arch_before),
         'architecture_old129_definitions_AST_exact': len(old_arch), 'architecture_new_functions': len(rows[ARCH]),
         'architecture_new_cases': sum(row['literal_cases'] for row in rows[ARCH]),
         'excluded_healthy_functions': len(excluded), 'excluded_healthy_cases': 1,
         'remaining_functions': len(remaining), 'remaining_literal_cases': sum(row['literal_cases'] for row in remaining),
         'plain_selectors_only': True, 'reserved_literal_request_absent': True, 'literal_parameter_rows_only': True,
         'tool_pins': toolpins, 'pure_AST_helper_sha256': sha(helperraw),
         'selectors_sha256': sha((E / 'SELECTORS.json').read_bytes()),
         'scope': 'PREPARATION_ONLY_NEW74_DIAGNOSTIC_NO_SOURCE_GIT_HF_PRODUCT_IMPORTS_OR_RUNTIME_RESULT',
         'not_selected': ['Legacy37 codec cases', 'Exact healthy1 already PASS', 'Known CurrentSTATUS3 RED functions', 'Normal64/fullphase/native/real-account work'],
         'normal64': 'BLOCKED by known upstream3 until fixed/joined/qualified; no conditional normal64 release in this task.'}
(E / 'PREFLIGHT.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'preflight_sha256': sha((E / 'PREFLIGHT.json').read_bytes()), 'selectors_sha256': proof['selectors_sha256'],
                  'functions': len(remaining), 'cases': sum(row['literal_cases'] for row in remaining), 'excluded_legacy_cases': 37, 'excluded_healthy_cases': 1}))
