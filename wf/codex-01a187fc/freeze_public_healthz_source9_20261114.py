from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-core-healthz'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = H / 'public-healthz-author-v1'
O = E / 'checkpoint-001-final-source9'
assert not O.exists()
sha = lambda b: hashlib.sha256(b).hexdigest()
def git(*args):
    return subprocess.run(['git', *args], cwd=W, check=True, capture_output=True).stdout.decode('utf-8').strip()
assert git('branch', '--show-current') == 'codex/p6-public-core-healthz'
assert git('rev-parse', 'HEAD') == '91a33ce57dbfcfa2b279e5d89b424a359f628b29'
proof_path = E / 'source8-preservation-v2-final/PROOF.json'
proof = json.loads(proof_path.read_text(encoding='utf-8'))
test_path = 'tests/unit/dash/test_http_healthz.py'
paths = [*proof['sources'], test_path]
raw = {p: (W / p).read_bytes() for p in paths}
static_path = E / 'static-final-source9-002/RESULT.json'
static = json.loads(static_path.read_text(encoding='utf-8'))
assert all(v['exit'] == 0 for v in static['checks'].values())
assert {p: sha(b) for p,b in raw.items()} == static['sources']
assert all(sha(raw[p]) == row['after_sha256'] for p,row in proof['sources'].items())
expected_staged = set(paths) - {'src/trader_dash/app.py','src/trader_dash/core.py',test_path}
expected_staged |= {'AGENTS.md', 'docs/HANDOFF.md'}
assert set(git('diff', '--cached', '--name-only').splitlines()) == expected_staged

def topdefs(data):
    return {n.name:n for n in ast.parse(data.decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
original_test = (H / 'healthz-newtest-author-v1/FROZEN_test_http_healthz.py').read_bytes()
assert sha(original_test) == '3f5510c6348e822c31cd7a414f202cc4540621bc849f0e639092ba60487a95eb'
old, current = topdefs(original_test), topdefs(raw[test_path])
assert all(ast.dump(n) == ast.dump(current[name]) for name,n in old.items())
new_names = set(current)-set(old)
assert new_names == {'test_foreign_market_family_is_refused_before_unowned_union_validator_dispatch'}
newfn = current[next(iter(new_names))]
rows = raw[test_path].splitlines(keepends=True)
recovered = b''.join(rows[:newfn.lineno-1]).rstrip(b'\r\n') + b'\n'
recovered = recovered.replace(b'from trader_domain.market_quality import aggregate_global, excluded_verdict\n',b'')
assert recovered == original_test
agents_before = (E / 'before/AGENTS.md').read_bytes()
agents = (W / 'AGENTS.md').read_bytes()
assert agents.startswith(agents_before)
assert agents[len(agents_before):].decode('utf-8').count('Retaining an adapter object') == 1

def census(data, path):
    result = []
    for name,node in topdefs(data).items():
        if not name.startswith('test_'): continue
        count = 1
        parameters = []
        for deco in node.decorator_list:
            if not (isinstance(deco,ast.Call) and isinstance(deco.func,ast.Attribute) and deco.func.attr=='parametrize'): continue
            names = ast.literal_eval(deco.args[0])
            if isinstance(names,str): names = [s.strip() for s in names.split(',')]
            assert isinstance(names,(list,tuple)) and names
            assert all(type(n) is str and n != 'request' for n in names)
            values = deco.args[1]
            assert isinstance(values,(ast.List,ast.Tuple)), (name,ast.dump(values))
            assert values.elts
            count *= len(values.elts)
            parameters.append({'names':list(names),'literal_rows':len(values.elts),'values_ast_sha256':sha(ast.dump(values).encode('utf-8'))})
        result.append({'selector':path+'::'+name,'function':name,'literal_cases':count,'parameters':parameters})
    return result
trip_path = 'tests/architecture/test_tripwires.py'
arch = census(raw[trip_path],trip_path)
health = census(raw[test_path],test_path)
new_arch_names = {'test_portal_health_transport_and_public_watchdog_context_are_closed','test_portal_health_third_owned_channel_refuses_same_raw_mutants'}
arch_new = [r for r in arch if r['function'] in new_arch_names]
assert len(health) == 19 and sum(r['literal_cases'] for r in health) == 47
assert len(arch_new) == 2 and sum(r['literal_cases'] for r in arch_new) == 13
first = [r for r in health if r['function']=='test_unpaired_watchdog_health_reaches_real_current_core_without_effects']
assert len(first) == 1 and first[0]['literal_cases'] == 2
affected_names = {'test_portal_core_network_grants_are_exact_live_and_context_bounded','test_portal_core_import_grant_cannot_admit_a_changed_native_context','test_portal_disable_method_rows_and_all_original_raw_findings_are_closed','test_portal_disable_same_raw_method_rows_refuse_changed_consumption','test_portal_disable_source_fences_keep_owned_roles_with_same_raw_findings'}
affected_arch = [r for r in arch if r['function'] in affected_names]
assert len(affected_arch) == 5 and sum(r['literal_cases'] for r in affected_arch) == 35
affected_business = []
for p in ('tests/unit/dash/test_http_reads.py','tests/unit/dash/test_http_disable.py'):
    affected_business += census(raw[p],p)
new_rows = health + arch_new
assert len(new_rows) == 21 and sum(r['literal_cases'] for r in new_rows) == 60
assert len({r['selector'] for r in new_rows}) == len(new_rows)
trees = {p:ast.parse(b.decode('utf-8')) for p,b in raw.items()}
for p,tree in trees.items(): compile(tree,'<AST_ONLY_'+p+'>','exec')
fresh = next(n for n in trees[test_path].body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FRESH_CONSUMER' for t in n.targets))
compile(ast.parse(ast.literal_eval(fresh.value)), '<AST_ONLY_EMBEDDED_LINUX_PROGRAM>', 'exec')

preflight = json.loads((H/'early-health-next-preflight-v1/QUALIFICATION.json').read_text(encoding='utf-8'))
fixed = {}
for p,expected in preflight['source_pins_before'].items():
    if p in paths: continue
    actual = sha((W/p).read_bytes())
    assert actual == expected,p
    fixed[p] = actual
assert len(fixed) == 10
scanner_path = H / 'healthz-original-scope-scan-v1/RESULT.json'
assert sha(scanner_path.read_bytes()) == '705255ce4c0dad9e1c086ae75a859689e1732eeb98108190caa762f47824086d'
assert raw == {p:(W/p).read_bytes() for p in paths}
O.mkdir()
for p,b in raw.items():
    dest = O / p
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(b)
arrays = {'NEW60_SELECTORS.json':new_rows,'FIRST_HEALTHY2_SELECTORS.json':first,'NEW_HTTP47_SELECTORS.json':health,'NEW_ARCH13_SELECTORS.json':arch_new,'AFFECTED_ARCH35_SELECTORS.json':affected_arch,'AFFECTED_OLD_HTTP_SELECTORS.json':affected_business}
array_records = {}
for name,items in arrays.items():
    (O/name).write_text(json.dumps([r['selector'] for r in items],indent=2)+'\n',encoding='utf-8')
    array_records[name] = {'sha256':sha((O/name).read_bytes()),'function_selectors':len(items),'literal_cases':sum(r['literal_cases'] for r in items),'status':'AST_PREPARED_NOT_EXECUTED_NOT_PASS_IDS'}
(O/'SELECTOR_CENSUS.json').write_text(json.dumps({'new':new_rows,'affected_arch':affected_arch,'affected_old_business':affected_business,'reserved_request_absent':True},indent=2)+'\n',encoding='utf-8')
refusals = {'workflow_only_no_product_runtime':[
    {'kind':'WIP8_PUBLISH_STAGED_PATH_SET_REFUSAL','script':'healthz_publish_source8_wip2_20261114.py','effect':'HF/index owned changes retained, before any commit/push; app/core already committedc45f so actual6 changed paths differed from all8 scope; no reset/unstage/sourceguard relaxation; final exact staged-set qualification uses actual base diff'},
    {'kind':'APPLY_PATCH_EXPECTED_LINES_REFUSAL','effect':'two stale formatting/end anchors refused atomically before source writes; read actual anchors and reapplied narrow changes; no runtime'}],
    'initial_static_history':'static-* attempts preserved; no failed result relabeled', 'newtest_static_history':str(H/'healthz-newtest-author-v1/STATIC_HISTORY.json')}
(O/'PRESERVED_REFUSALS.json').write_text(json.dumps(refusals,indent=2)+'\n',encoding='utf-8')
cp = {'status':'FROZEN_SOURCE9_STATIC_PASS_RUNTIME_UNRUN_ROOT_FINAL_REVIEW_PENDING', 'utc':datetime.datetime.now(datetime.UTC).isoformat(),
      'worktree':str(W),'branch':git('branch','--show-current'),'head_at_freeze_before_source_commit':git('rev-parse','HEAD'),
      'base':'03f7e539c7ea5eeb6714d3ed790bf7017d6cfc08','source9':{p:sha(b) for p,b in raw.items()},
      'source8_preservation_proof':str(proof_path),'source8_proof_sha256':sha(proof_path.read_bytes()),
      'newtest_original_author_checkpoint':str(H/'healthz-newtest-author-v1/CHECKPOINT.json'),'old46_all_bodies_payloads_ast_exact':True,
      'newtest_original_prefix_inverse_except_one_import_and_appended_one_control':True,
      'newtest47':'18fn46 sibling controls unchanged +one new valid-correlated-market-family donor0/refusal/restoration control; allUNRUN',
      'producer_union_delta':'original frame cap/length +loads_strict nativeverb health|error precheck BEFORE original shared union decoder; originalschema/codecs/prefix unchanged; no new protocol',
      'static_path':str(static_path),'static_sha256':sha(static_path.read_bytes()),'static_exact9_all_zero':True,
      'original_scanner':{'path':str(scanner_path),'sha256':sha(scanner_path.read_bytes()),'scope':'actual13 on immutable38fa; later app/core exact +wire/security finite SOURCE_ONLY reuse qualifier proof494d; not a new runtime/gate'},
      'fixed_original_dependencies10':fixed,'effective_plan6_pins':proof['all6_effective_plan_pins'],
      'AGENTS_companion':{'before':sha(agents_before),'after':sha(agents),'whole_old_prefix_exact':True,'lesson':'finite mutable adapter storage/original resumed method before dispatch; no gatecredit'},
      'selectors':array_records,'selector_census_sha256':sha((O/'SELECTOR_CENSUS.json').read_bytes()),'all_selectors_runtime':'UNRUN_NOT_PASS_IDS',
      'parent_next':'Root integrated final review including all tests, current authoritative pregate and first actual health; gate release separately; source/GitHF custody returned after published identity companion',
      'limits':'GET/HEAD healthz only; no Ready/nativeUID/TLS/default/provision/cohort/pairedhealthRootfacts/phase6 acceptance. Realaccounts blockedP7P8. No imports/pytest/Docker/native/router/main/sharedmemory by author.',
      'Git_identity':'post-source-commit GIT_IDENTITY.json will bind exact final9 raw and HEAD/tree/count; current freeze does not mislabel precommit HEAD as containing uncommitted bytes'}
(O/'CHECKPOINT.json').write_text(json.dumps(cp,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(O),'checkpoint_sha256':sha((O/'CHECKPOINT.json').read_bytes()),'selectors':array_records,'source9':cp['source9']},indent=2))
