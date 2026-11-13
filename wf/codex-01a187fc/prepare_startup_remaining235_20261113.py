"""Receipt-qualified subtraction on current frozen AST; no product/test imports or runs."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-remaining235-v1'
P = B / 'root-native-subject-qualification-v1/pregate'
H = '0c6aee68b3ae222a573e6b6302e2ed13b30fc5a7'
T = '9d88d7daadb893a1ccd3a1802bb85b035813318a'
CORE = 'tests/unit/service/test_brain_current_status.py'
SB = 'tests/safebox/attestd/test_current_status_native_execution.py'
MF = 'src/trader_safebox/data/MANIFEST.toml'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env)
assert not E.exists()
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W, env=env).strip()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, env=env).decode().strip() == '2cd9951f0d73e0a179d890411a6eb8da1b42d5da'
pgraw = (P / 'RESULT.json').read_bytes()
assert sha(pgraw) == '6a0ea59b0a6301907e3838ae3983880713388ecb9e43470f3e4dadb6e3f51dc5'
pg = json.loads(pgraw)
assert pg['head'] == H and pg['tree'] == T and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert len(pg['actual_affected_paths']) == 54
afraw = (P / 'AFTER.json').read_bytes()
assert sha(afraw) == pg['after_sha256']
after = json.loads(afraw)
assert after['git_metadata_count'] == after['physical_included_count'] == 2513 and 'deploy/router/bootstrap.toml' not in after['files']
subjectpath = B / 'root-native-subject-qualification-v1/PREFLIGHT.json'
assert sha(subjectpath.read_bytes()) == 'bc1e9d86121755b5e8b5b010e076102b9b527e739af365ccbc45f04295a32887'
pins = json.loads(subjectpath.read_bytes())['source_pins']
assert len(pins) == 33 and all(after['files'][name]['sha256'] == value == sha((W / name).read_bytes()) for name, value in pins.items())
F = Path(pg['worktree'])
helper = R / '_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py'
helperraw = helper.read_bytes()
assert sha(helperraw) == '1051081e6ff89eee04b395658c15af4deb437bb03d35b81ac450a9bbfc5a335f'
definitions = [node for node in ast.parse(helperraw.decode('utf-8')).body if isinstance(node, ast.FunctionDef) and node.name in {'literal_names', 'census'}]
assert len(definitions) == 2
namespace = {'ast': ast, 'sha': sha}
exec(compile(ast.Module(body=definitions, type_ignores=[]), '<same-pinned-pure-AST-census>', 'exec'), namespace)
files = [CORE, 'tests/unit/brain/test_current_status_control_worker.py',
         'tests/safebox/attestd/test_current_status_context.py', SB,
         'tests/unit/deploy/test_brain_current_status_root.py']
rows = []
for name in files:
    raw = (F / name).read_bytes()
    assert sha(raw) == pins[name]
    rows.extend(namespace['census'](name, raw))
assert len(rows) == 76 and sum(row['literal_cases'] for row in rows) == 250
by_selector = {row['selector']: row for row in rows}
receipts = {}
input_deltas = {}
allowed_changes = {CORE, SB, MF, 'AGENTS.md', 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md', 'docs/spec/readme-answers.md'}
def receipt(key, folder, expected, outcomes):
    root = B / folder
    raw = (root / 'ROOT_ACTUAL_RESULT.json').read_bytes()
    assert sha(raw) == expected, key
    actual = json.loads(raw)
    assert actual['outcomes'] == outcomes and actual['skips'] == {} and actual['deselected'] == 0
    assert actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and actual['included_RAW_and_all_metadata_before_after_exact']
    assert actual['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    before_raw = (root / 'BEFORE.json').read_bytes()
    assert sha(before_raw) == actual['actual_artifacts']['ROOT_BEFORE.json']['sha256']
    before = json.loads(before_raw)
    assert set(before['files']) == set(after['files'])
    changed = sorted(name for name in after['files'] if before['files'][name]['sha256'] != after['files'][name]['sha256'])
    assert set(changed) <= allowed_changes, (key, changed)
    start = json.loads((root / 'START.json').read_bytes())
    assert start['head'] == actual['head']
    selectors = start['command'][start['command'].index('--') + 1:]
    receipts[key] = {'head': actual['head'], 'result_sha256': expected, 'outcomes': outcomes,
                     'selectors': selectors, 'failure_ids': [row['id'] for row in actual['failures']],
                     'actual_receipt_sha256': actual['actual_artifacts']['receipt.json']['sha256']}
    input_deltas[key] = changed
    return actual, selectors
healthy, healthy_selectors = receipt('healthy_original', 'root-pin-repair-healthy6-orchestration-v1/healthy6/DIAG-P6-STARTUP-HEALTHY6-PIN-A',
    'a7acbc838fdcd9beba09287a146c116231c6122679ed7284cdeaf0acaa9a86f9', {'failed': 1, 'passed': 5})
constructor, constructor_selectors = receipt('constructor_fixed', 'root-fixture1-failed1-orchestration-v1/DIAG-P6-STARTUP-FIXTURE-FAILED1-A',
    '9f736d364a771450232aecc1ee30724d49ec7c09d3e5c9b390f8479737650cf6', {'passed': 1})
core_old, core_selectors = receipt('core4_baseline', 'root-core4-functions6-v1/DIAG-P6-STARTUP-CORE4-FUNCTIONS6-A',
    '9e25ada969409d3dc10189fac97caaae4a9757f7d64206d2fc9638ca53fb2954', {'failed': 4, 'passed': 2})
core_fixed, core_fixed_selectors = receipt('core4_fixed', 'root-failed4-preparation-v1/DIAG-P6-STARTUP-FAILED4-REPAIRED-A',
    '98fd10a068c95a5a811e12c964682f394000973352abc5feebd26f03985b2329', {'passed': 4})
pregrant, pregrant_selectors = receipt('pregrant', 'root-safebox-fixture1-qualification-v1/newpipe1/DIAG-P6-STARTUP-NEWPIPE1-A',
    '6a1fb06d1fe36b7c5b589f471ca42e74dca0c4660374237e08c5a950caf573bc', {'passed': 1})
subject, subject_selectors = receipt('subject', 'root-native-subject-qualification-v1/DIAG-P6-STARTUP-NATIVE-SUBJECT2-A',
    '922802c0aa74b24173f64b2d10d2a6bc426bc55bd885da0a5461210cba4c8835', {'passed': 2})
assert constructor_selectors == [healthy['failures'][0]['id']]
assert set(core_fixed_selectors) == {row['id'] for row in core_old['failures']}
assert len(healthy_selectors) == 5 and sum(by_selector[name]['literal_cases'] for name in healthy_selectors) == 6
assert len(core_selectors) == 4 and sum(by_selector[name]['literal_cases'] for name in core_selectors) == 6
owner_selector = CORE + '::test_changed_actual_owner_refuses_before_substituted_operation_then_restores_healthy'
owner_cases = ['runtime_method', 'producer_method', 'owner_pointer']
assert owner_selector in core_selectors
baseline_pass_ids = [owner_selector + '[' + value + ']' for value in owner_cases if owner_selector + '[' + value + ']' not in receipts['core4_baseline']['failure_ids']]
assert baseline_pass_ids == [owner_selector + '[runtime_method]', owner_selector + '[owner_pointer]']
def functions(raw):
    return {node.name: node for node in ast.parse(raw.decode('utf-8')).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
current_core = functions((F / CORE).read_bytes())
old_core_raw = git('show', core_old['head'] + ':' + CORE)
assert sha(old_core_raw) == '9afe2d9a2d9ba37ec95f2573a72f45b0299504ac0cc12a850c969d21726b01fb'
old_core = functions(old_core_raw)
class Specialize(ast.NodeTransformer):
    def __init__(self, values):
        self.values = values
    def visit_If(self, node):
        test = node.test
        known = None
        if isinstance(test, ast.Name) and test.id in self.values:
            known = bool(self.values[test.id])
        elif isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id in self.values and len(test.ops) == len(test.comparators) == 1 and isinstance(test.ops[0], ast.Eq) and isinstance(test.comparators[0], ast.Constant):
            known = self.values[test.left.id] == test.comparators[0].value
        if known is not None:
            result = []
            for child in node.body if known else node.orelse:
                visited = self.visit(child)
                result.extend(visited if isinstance(visited, list) else [visited])
            return result
        return self.generic_visit(node)
owner_name = owner_selector.split('::')[-1]
owner_bridges = {}
for target in ['runtime_method', 'owner_pointer']:
    old_node = Specialize({'target': target}).visit(deepcopy(old_core[owner_name]))
    new_node = Specialize({'target': target}).visit(deepcopy(current_core[owner_name]))
    assert ast.dump(old_node) == ast.dump(new_node)
    owner_bridges[target] = sha(ast.dump(new_node).encode('utf-8'))
class InlineEnable(ast.NodeTransformer):
    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == '_enable_startup_provider':
            expected = ast.parse('_enable_startup_provider(admin, runtime, files, activated=activated)').body[0]
            assert ast.dump(node) == ast.dump(expected)
            return deepcopy(current_core['_enable_startup_provider'].body)
        return self.generic_visit(node)
old_setup = Specialize({'activated': True}).visit(deepcopy(old_core['startup_data']))
new_setup = Specialize({'activated': True}).visit(InlineEnable().visit(deepcopy(current_core['startup_data'])))
assert ast.dump(old_setup) == ast.dump(new_setup)
def local_closure(raw, name):
    defs = functions(raw)
    pending, found = [name], {}
    while pending:
        current = pending.pop()
        if current in found:
            continue
        node = defs[current]
        found[current] = ast.dump(node)
        pending.extend(item.id for item in ast.walk(node) if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load) and item.id in defs and item.id not in found)
    return found
bridges = {}
for key, actual, selected_name in [
    ('safebox_healthy_slot', healthy, healthy_selectors[2].split('::')[-1]),
    ('pregrant_fixture', pregrant, pregrant_selectors[0].split('::')[-1]),
]:
    old_raw = git('show', actual['head'] + ':' + SB)
    old_closure = local_closure(old_raw, selected_name)
    new_closure = local_closure((F / SB).read_bytes(), selected_name)
    assert old_closure == new_closure, (key, sorted(set(old_closure) | set(new_closure)))
    bridges[key] = {'definitions': sorted(old_closure), 'AST_sha256': sha(json.dumps(new_closure, sort_keys=True).encode('utf-8'))}
constructor_name = constructor_selectors[0].split('::')[-1]
assert ast.dump(old_core[constructor_name]) == ast.dump(current_core[constructor_name])
excluded = [*healthy_selectors, *core_selectors, *pregrant_selectors, *subject_selectors]
assert len(excluded) == len(set(excluded)) == 11
assert sum(by_selector[name]['literal_cases'] for name in excluded) == 15
remaining = [row for row in rows if row['selector'] not in excluded]
assert len(remaining) == 65 and sum(row['literal_cases'] for row in remaining) == 235
assert sha(helper.read_bytes()) == sha(helperraw)
assert all(sha((W / name).read_bytes()) == value for name, value in pins.items())
E.mkdir()
for filename, value in {'SELECTORS.json': [row['selector'] for row in remaining], 'ALL_NEW250_AST.json': rows,
                        'EXCLUDED15_AST.json': [by_selector[name] for name in excluded]}.items():
    (E / filename).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
(E / 'formal54').mkdir()
(E / 'formal54/SELECTORS.json').write_text(json.dumps(pg['actual_affected_paths'], indent=2) + '\n', encoding='utf-8')
preflight = {'head': H, 'tree': T, 'git_metadata_count': 2513, 'new5_functions': len(rows),
             'new5_literal_cases': sum(row['literal_cases'] for row in rows), 'excluded_functions': len(excluded),
             'excluded_literal_cases': sum(by_selector[name]['literal_cases'] for name in excluded),
             'remaining_functions': len(remaining), 'remaining_literal_cases': sum(row['literal_cases'] for row in remaining),
             'source33_pins': pins, 'pregate_sha256': sha(pgraw), 'selectors_sha256': sha((E / 'SELECTORS.json').read_bytes()),
             'receipt_qualification': receipts, 'qualified_current_input_delta_paths': input_deltas,
             'baseline_pass_case_ids': baseline_pass_ids, 'unchanged_specialized_owner_case_AST': owner_bridges,
             'activated_true_setup_bridge_AST': sha(ast.dump(new_setup).encode('utf-8')), 'local_fixture_closure_bridges': bridges,
             'all_other_tracked_package_config_import_source_inputs_exact': True,
             'MF_and_answers': 'MF changes only existing native-test FILE digest/PIN/INVARIANT/order/7locks held47b2; answers2b73 exact EOF appendix qualifiedd4cce, real accounts BLOCKED P7/P8.',
             'no_reserved_literal_request': True, 'pure_AST_helper_sha256': sha(helperraw),
             'required_formal_scope_from_actual_pregate': pg['actual_affected_paths'],
             'formal_condition': 'Only actual235 PASS/CLEAN and same source33/reviews/policy/grants plus current default affected scope exact54; original845 normal, no overrides.',
             'scope': 'FROZEN_AST_RECEIPT_SUBTRACTION_AND_INPUT_QUALIFICATION_ONLY_NO_RUNTIME_RESULT'}
(E / 'PREFLIGHT.json').write_text(json.dumps(preflight, indent=2) + '\n', encoding='utf-8')
state = (f"Root RELEASES remaining235 diagnostic only on same H{H}/T{T}/2513/PG6a0ea59 GREEN54; latest2cd docs-only, no redundant PG. "
         'Actual frozen new5 census76functions250cases minus exact11 covered functions15cases =65functions235cases; receipt case-ID qualification and input bridges hold, no old1/4/6 replay. '
         'Covered healthy5fn6cases across original5PASS1FAIL plus repaired1PASS; Core4fn6cases actual repaired4PASS98fd plus baseline2PASS9e25 with specialized runtime_method/owner_pointer and activatedTrue helper inputs AST exact; pregrant1PASS6a1fb and nativeSubject2PASS922802. '
         'Source33 currentCore3a11/Native77c1/MF872f/policycd702 held; original7fd4/pin71fa/Core2cbc/SBoxb5bca source-only reviews reused. '
         'PREFLIGHT' + sha((E / 'PREFLIGHT.json').read_bytes()) + '/selectors' + preflight['selectors_sha256'] + '. '
         'NEXT original4ce1/845 DIAGNOSTIC remaining235+actual archive+terminalHF. ONLY actual235GREEN/CLEAN and same source/input identity plus original current-default exact54 permits original845 NORMAL complete actual54 affected legA; no handpicked subset/base/delta/scope override. Each terminal is recorded/pushed before next stage, any RED stops+ownerreport, no formal fallthrough. '
         'All original RED4F2P/cdfed/88fca and interrupted243 INFRA3/137/strictsummaryABSENT/receipt2a4a retained; focused results never complete original243 or fullPhase6. '
         'CurrentW delegated p6_gate_orchestrator exclusive Git/index/HF; Root zeroCurrentW, Portal separate Parent Root. No source edits, mainmerge, native/default/release/real-account actions. '
         'Effective samepath answers2b73 qualifiedd4cce: realaccount signin/captures/canaries/L0L1probes BLOCKED until P7/P8 acceptance. PR193 OPEN/DRAFT/noautoMerge; sync99892LOCK_HELD/cache mirror UNCONFIRMED/no break.')
prefix = '- نجحت حالتا التنظيف المحددتان بعد تصحيح التجهيز'
assert sum(line.startswith(prefix) for line in (W / 'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines()) == 1
event = {'expected_head': '2cd9951f0d73e0a179d890411a6eb8da1b42d5da', 'evidence_leaf': 'remaining235-claim-commit-v1', 'stage_files': [], 'source_pins': pins,
         'now': 'ANSWER ' + datetime.now(timezone.utc).isoformat() + ' TO ROOT / STARTUP AUTHORS: CURRENTSTARTUP ' + state,
         'row': '| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator WGit/HF / win-naji; codex/p6-current-status-startup | ' + state + ' [Draft PR193](https://github.com/prositesa/crypto/pull/193). |',
         'summary_prefix': prefix, 'summary': '- حُجز تشغيل٢٣٥ حالة متبقية بعد مطابقة الإيصالات وشجرة المصدر واستبعاد الحالات المغطاة بدقة. نجاحها وحده يسمح بالنطاق المتأثر الكامل بعد إعادة مطابقة مدخلاته؛ أي فشل يُحفظ ويوقف الانتقال. المرحلة٦ ما زالت مفتوحة والتسجيل الحقيقي مؤجل إلى قبول٧و٨.',
         'commit_message': 'docs: qualify remaining235 exclusions and conditional actual54 execution',
         'scope': 'CLAIM_ONLY_REMAINING235_AND_CONDITIONAL_ORIGINAL_COMPLETE54_NO_RUNTIME_RESULT'}
eventpath = R / '_wf/codex-01a187fc/startup_remaining235_claim_event_20261113.json'
assert not eventpath.exists()
eventpath.write_text(json.dumps(event, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'preflight_sha256': sha((E / 'PREFLIGHT.json').read_bytes()), 'selectors_sha256': preflight['selectors_sha256'], 'functions': len(remaining), 'cases': sum(row['literal_cases'] for row in remaining), 'event_sha256': sha(eventpath.read_bytes())}))
