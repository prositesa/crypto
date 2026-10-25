"""Read saved E0 mutation evidence and source-qualify it; never import/run project code."""
import ast
import copy
import hashlib
import json
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(r'C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
OUT = CACHE / 'phase5-continuation/E0/closure-obligations-audit'
OLD_ARCHIVE = CACHE / 'linux-archives/P5-E0-EXACTPAIR'
CURRENT_ARCHIVE = CACHE / 'linux-archives/P5-E0-A3-FINAL-SOURCE'
OLD = OLD_ARCHIVE / 'source'
CURRENT = CURRENT_ARCHIVE / 'source'
PACK = CACHE / 'phase5-continuation/E0/repair-v2/exactpair-mutations'
INPUTS = {}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    data = path.read_bytes()
    INPUTS[str(path)] = sha(data)
    return data

def js(path):
    return json.loads(read(path))

def dump(node):
    return ast.dump(node, include_attributes=False)

def tree(base, rel):
    return ast.parse(read(base / rel), filename=rel)

def definitions(value):
    return {n.name: n for n in value.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

def value(value_tree, name):
    for node in value_tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            return node.value
    raise AssertionError(name)

def equal_def(rel, name):
    a, b = definitions(tree(OLD, rel))[name], definitions(tree(CURRENT, rel))[name]
    assert dump(a) == dump(b), (rel, name)
    return {'path': rel, 'definition': name, 'ast_sha256': sha(dump(a).encode()), 'exact': True}

def equal_value(rel, name):
    a, b = value(tree(OLD, rel), name), value(tree(CURRENT, rel), name)
    assert dump(a) == dump(b), (rel, name)
    return {'path': rel, 'assignment': name, 'ast_sha256': sha(dump(a).encode()), 'exact': True}

def spec(value_tree, identity):
    return next(n for n in ast.walk(value_tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'ContractSpec' and any(k.arg == 'contract_id' and isinstance(k.value, ast.Constant) and k.value.value == identity for k in n.keywords))

def xml_cases(path):
    root = ET.fromstring(read(path))
    cases = list(root.iter('testcase'))
    return {'cases': len(cases), 'failures': sum(c.find('failure') is not None for c in cases), 'errors': sum(c.find('error') is not None for c in cases), 'skipped': sum(c.find('skipped') is not None for c in cases)}

def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')

OUT.mkdir(parents=True, exist_ok=True)
claim_path = CACHE / 'e0-formal-five-obligations-audit-claim/claim.json'
claim = js(claim_path)
assert sha(claim_path.read_bytes()) == '104ec58456a80f6a0decf3795dc1b9179aaea1e5ac1c0fefa2b537b635986f4e'
plan_path = ROOT / '.cache/p5-design/PLAN.md'
plan_lines = read(plan_path).decode('utf-8').splitlines()
old_manifest = js(OLD_ARCHIVE / 'manifest.json')
current_manifest = js(CURRENT_ARCHIVE / 'manifest.json')
assert old_manifest['head'] == 'e1b4e89e7473f73a7b13d713ff74c683528c0412'
assert current_manifest['head'] == 'f1cc6e6f79963991aa279737434a4f81d2a0a076'
assert len(old_manifest['files']) == 1261 and len(current_manifest['files']) == 1312
catalogue = js(PACK / 'catalogue.json')
author = js(PACK / 'author-runtime-review.json')
peer_path = PACK / 'handoff-independent-review/review.json'
peer = js(peer_path)
assert peer['status'] == 'CLOSED' and peer['issues'] == []
assert sha(peer_path.read_bytes()) == 'ee1ec82335d3223481d091d3b232f371485bc5c16809e43a60c68561f3ff4cde'
final = js(PACK / 'final-verification.json')
bundle = js(PACK / 'bundle/bundle.json')
assert catalogue['source_head'] == old_manifest['head'] == author['source_head'] == peer['source_head']
assert catalogue['source_archive_sha256'] == old_manifest['archive_sha256']
assert bundle['image_id'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'

# Current producer/oracle dependency qualifications, with no calls to project rules.
qual = {}
qual['M01'] = [equal_def('tests/architecture/test_tripwires.py', 'test_phase_5_opens_exactly_its_named_homes_without_a_grant'), equal_def('tests/architecture/rules/scope.py', 'Grant'), equal_value('tests/architecture/rules/scope.py', 'PHASE_5_GRANTS'), equal_value('tests/architecture/rules/scope.py', 'PHASE_5_PACKAGES')]
qual['M02'] = []
for rel in ['src/trader/adapters/sim/__init__.py', 'tests/security/test_write_path_confinement.py', 'tests/architecture/rules/sources.py', 'tests/conftest.py', 'requirements.lock', 'requirements-dev.lock', 'scripts/linux_gate/Dockerfile']:
    if rel == 'scripts/linux_gate/Dockerfile' and not (OLD / rel).is_file():
        continue
    a, b = read(OLD / rel), read(CURRENT / rel)
    assert a == b, rel
    qual['M02'].append({'path': rel, 'byte_sha256': sha(a), 'exact': True})
qual['M05'] = [equal_def('tests/architecture/test_exec_static.py', 'test_a_crash_cannot_be_swallowed'), equal_value('tests/architecture/rules/exec_static.py', '_BROAD_EXCEPTIONS')]
for name in ['_exception_findings', '_qualified', '_aliases', '_terminal', 'is_execution_source', 'scan_exec_controls', '_import_findings', '_reference_findings']:
    qual['M05'].append(equal_def('tests/architecture/rules/exec_static.py', name))
for name in ['EXECUTION_ROOTS', 'EXECUTION_L0']:
    qual['M05'].append(equal_value('tests/architecture/rules/exec_static.py', name))
for rel in ['tests/architecture/rules/clock.py', 'tests/architecture/rules/sources.py']:
    assert read(OLD / rel) == read(CURRENT / rel), rel
    qual['M05'].append({'path': rel, 'byte_sha256': sha((CURRENT / rel).read_bytes()), 'exact': True})

old_config = tomllib.loads(read(OLD / 'pyproject.toml').decode('utf-8'))
new_config = tomllib.loads(read(CURRENT / 'pyproject.toml').decode('utf-8'))
oimp, nimp = old_config['tool']['importlinter'], new_config['tool']['importlinter']
assert oimp['root_packages'] == nimp['root_packages']
contract_rows = {}
for identity in ['AR-P-05-DISPATCH', 'AR-P-05-GUARD']:
    a = next(c for c in oimp['contracts'] if c['id'] == identity)
    b = next(c for c in nimp['contracts'] if c['id'] == identity)
    assert a == b
    a_spec, b_spec = spec(tree(OLD, 'tests/architecture/rules/contracts.py'), identity), spec(tree(CURRENT, 'tests/architecture/rules/contracts.py'), identity)
    assert dump(a_spec) == dump(b_spec)
    contract_rows[identity] = {'exact_toml_row': b, 'exact_ContractSpec_ast': ast.unparse(b_spec), 'fixture': ast.literal_eval(next(k.value for k in b_spec.keywords if k.arg == 'fixture'))}
shared = [equal_def('tests/architecture/test_import_contracts.py', 'test_violating_fixture_breaks_exactly_its_contract'), equal_def('tests/architecture/rules/exec_static.py', 'ExactOptionalSourcesForbiddenContract'), equal_def('tests/architecture/rules/contracts.py', 'ContractSpec'), equal_def('tests/architecture/rules/linter.py', 'LinterRun'), equal_def('tests/architecture/rules/linter.py', 'parse_output')]
for name in ['P5_DISPATCH_SOURCES', 'P5_DISPATCH_FORBIDDEN']:
    shared.append(equal_value('tests/architecture/rules/contracts.py', name))
lo, ln = tree(OLD, 'tests/architecture/rules/linter.py'), tree(CURRENT, 'tests/architecture/rules/linter.py')
driver_old = ast.parse(ast.literal_eval(value(lo, '_DRIVER')))
driver_new = ast.parse(ast.literal_eval(value(ln, '_DRIVER')))
def tail(body):
    i = next(i for i,n in enumerate(body) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'status' for t in n.targets))
    return [dump(n) for n in body[i:]]
assert tail(driver_old.body) == tail(driver_new.body)
# Only the new native-origin preflight arguments distinguish the runner function.
old_runner = definitions(lo)['run_import_linter']
new_runner = copy.deepcopy(definitions(ln)['run_import_linter'])
call = next(n for n in ast.walk(new_runner) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == 'subprocess' and n.func.attr == 'run')
assert isinstance(call.args[0], ast.List) and len(call.args[0].elts) == 5
call.args[0].elts = call.args[0].elts[:3]
assert dump(old_runner) == dump(new_runner)
old_builder = definitions(lo)['build_fixture_project']
new_builder = copy.deepcopy(definitions(ln)['build_fixture_project'])
new_builder.body = [n for n in new_builder.body if not isinstance(n, ast.With) and not (isinstance(n, ast.For) and isinstance(n.target, ast.Name) and n.target.id == 'name')]
assert dump(old_builder) == dump(new_builder)
primitive = next(c for c in nimp['contracts'] if c['id'] == 'AR-B-01-VAULT-PRIMITIVES')
assert primitive['forbidden_modules'] == ['cryptography.hazmat.primitives.ciphers', 'cryptography.hazmat.primitives.kdf']
fixtures = [text for c in contract_rows.values() for text in c['fixture'].values()]
assert fixtures == ['import trader.store\n', 'import trader.risk\n']
assert all(not any(isinstance(n,(ast.Import,ast.ImportFrom)) and ('cryptography' in ast.unparse(n)) for n in ast.walk(ast.parse(text))) for text in fixtures)
runner_qual = {'exact_native_lint_invocation_parse_report_suffix_ast': True, 'run_import_linter_ast_exact_after_removing_two_preflight_only_arguments': True, 'fixture_builder_original_body_ast_exact_after_removing_regular_root_validation': True, 'new_guard_effect': 'Requires each configured regular root and fixture-producer origin to be the actual synthetic fixture path, plus actual repository primitive-plugin origin. Existing builder writes every current regular root and the exact named fixture files; no changed edge or assertion.', 'added_primitive_contract': primitive, 'two_fixture_import_payloads': fixtures, 'primitive_imports_absent_in_exact_empty_mirror_and_two_payloads': True, 'other_changes': 'Accepted Linux credential contract changes do not add a store/risk prohibition that could mask these primary assertions. No crypto imports exist in either synthetic fault graph; new primitive contract remains irrelevant to the two edges.', 'native_policy_weakening_disclosed': 'M03 removes only store from the DISPATCH policy; M04 replaces the risk ban with a valid config-only list. Original unchanged tests already inject the exact two planned forbidden imports; native output becomes KEPT and the required BROKEN assertion fails. No new fault/fixture/test mutation is claimed.'}
qual['M03'] = shared
qual['M04'] = shared
save('current-source-qualification.json', {'current_head': current_manifest['head'], 'old_head': old_manifest['head'], 'row_checks': qual, 'exact_contracts': contract_rows, 'linter_delta_qualification': runner_qual, 'profile_file_byte_exact': True, 'requirements_locks_byte_exact': True, 'note': 'Source qualification of actual historical proofs, never a claim of fresh f1cc mutant execution.'})

rows = []
raw_count = 0
runtime_profiles = []
for catalogue_row, author_row, peer_row in zip(catalogue['mutations'], author['rows'], peer['rows'], strict=True):
    identity = catalogue_row['id']
    assert identity == author_row['id'] == peer_row['id']
    assert peer_row['status'] == 'CAUSAL_NAMED_ASSERTION_KILL_REVIEWED'
    # Rehash only this exact trial's saved files, not unrelated historical campaigns.
    for entry in author_row['raw_files'].values():
        assert sha(read(Path(entry['path']))) == entry['sha256'], entry['path']
        raw_count += 1
    target = catalogue_row['path']
    old_target = read(OLD / target)
    current_target = read(CURRENT / target)
    assert sha(old_target) == catalogue_row['base_sha256']
    assert old_target.count(catalogue_row['application']['old'].encode()) == 1
    assert current_target.count(catalogue_row['application']['old'].encode()) == 1
    assert sha(old_target.replace(catalogue_row['application']['old'].encode(), catalogue_row['application']['new'].encode(), 1)) == catalogue_row['candidate_mutant_sha256']
    results = js(PACK / 'runs' / identity / 'results.json')
    assert results['source_unchanged'] is True and results['private_fully_restored'] is True
    assert results['snapshot'] == {'directories':132, 'files':1261, 'skipped':0}
    assert results['private_postinstall_inventory'] == old_manifest['files']
    result_row = results['results'][0]
    assert result_row['id'] == identity and result_row['status'] == 'KILLED_CANDIDATE'
    assert result_row['byte_exact_restored'] and result_row['whole_private_inventory_restored']
    assert sha(read(Path(author_row['backup']['path']))) == catalogue_row['base_sha256']
    stages = []
    proof_rows = {}
    collected = None
    for stage_name in ['baseline','mutant','restored']:
        stage = author_row['stages'][stage_name]
        proof = js(Path(stage['proof']['path']))
        gate = js(Path(stage['gate']['path']))
        count = xml_cases(Path(stage['xml']['path']))
        assert count == {k:stage['cases'][k] for k in ['cases','failures','errors','skipped']}
        assert count['errors'] == count['skipped'] == 0
        assert gate['outcomes'].get('error',0) == gate['outcomes'].get('skipped',0) == 0
        assert gate['skips'] == {} and gate['deselected'] == 0
        expected_hash = catalogue_row['candidate_mutant_sha256'] if stage_name == 'mutant' else catalogue_row['base_sha256']
        assert proof['source_target']['path'] == target and proof['source_target']['sha256'] == expected_hash
        assert proof['target_before']['sha256'] == proof['target_after']['sha256'] == expected_hash
        assert proof['finished'] and proof['configured'] and proof['integrity_errors'] == []
        assert proof['bytecode_before_imports'] == proof['bytecode_after_tests'] == []
        assert proof['platform'] == 'linux' and proof['machine'] == 'x86_64' and proof['version'] == '3.14.8' and proof['utf8_mode'] == 1
        assert proof['profile'] == {'database_is_none':True,'deadline_is_none':True,'derandomize':True,'max_examples':500,'name':'gate'}
        runtime_profiles.append(proof['profile'])
        assert proof['cwd'] == '/work' and proof['executable'] == '/opt/venv/bin/python'
        assert proof['pytest_exit'] == gate['exit_status'] == (1 if stage_name=='mutant' else 0)
        if collected is None:collected = proof['collected_nodeids']
        assert proof['collected_nodeids'] == collected
        for module, origin in proof['module_origins'].items():
            assert origin['path'].startswith('/work/'), (identity,stage_name,module)
            rel = origin['path'][len('/work/'):]
            expected = expected_hash if rel == target and catalogue_row['target_kind']=='python_module' else old_manifest['files'][rel]
            assert origin['sha256'] == expected, (identity,stage_name,module)
        if stage_name != 'mutant': assert proof['failures'] == [] and count['failures'] == 0
        else:
            assert len(proof['failures']) == count['failures']
            assert all(f['actual_assertion'] is True and f['exception_type']=='AssertionError' and f['when']=='call' and any(f['nodeid']==p or f['nodeid'].startswith(p+'[') for p in catalogue_row['primary_nodes']) for f in proof['failures'])
        stages.append({'stage':stage_name,'pid':proof['pid'],'cases':count,'proof':stage['proof'],'xml':stage['xml'],'gate':stage['gate'],'target_before_after_sha256':expected_hash,'runtime':{'platform':proof['platform'],'machine':proof['machine'],'python':proof['version'],'profile':proof['profile'],'uid_from_pinned_image':'1000:1000','origins':len(proof['module_origins'])}})
        proof_rows[stage_name] = proof
    assert len({s['pid'] for s in stages}) == 3
    launch = js(PACK / 'runs' / identity / 'launch-spec.json')
    assert launch['actual_image']['Id'] == bundle['image_id'] and launch['actual_image']['Config']['User'] == '1000:1000'
    failures = proof_rows['mutant']['failures']
    causal = [{'nodeid': f['nodeid'],'when':f['when'],'exception_type':f['exception_type'],'actual_assertion':f['actual_assertion'],'last_trace_line':f['longrepr'].strip().splitlines()[-1]} for f in failures]
    if identity.endswith('M01'): assert 'assert PHASE_5_GRANTS == ()' in failures[0]['longrepr']
    if identity.endswith('M02'): assert 'batchOrders' in failures[0]['longrepr']
    if identity.endswith('M03') or identity.endswith('M04'): assert 'assert set() ==' in failures[0]['longrepr'] and 'KEPT' in failures[0]['longrepr']
    if identity.endswith('M05'): assert len(failures)==3 and count['cases']==4
    rows.append({'id':identity,'plan_line':1029+int(identity[-2:]),'plan_obligation':plan_lines[1028+int(identity[-2:])],'historical_status':'ACTUAL_CAUSAL_KILL_INDEPENDENT_REVIEW_CLOSED','current_status':'REUSE_SOURCE_QUALIFIED_NO_NEW_TRIAL_NEEDED','source_head_observed':old_manifest['head'],'current_qualified_head':current_manifest['head'],'target':target,'target_kind':catalogue_row['target_kind'],'historical_base_sha256':catalogue_row['base_sha256'],'historical_mutant_sha256':catalogue_row['candidate_mutant_sha256'],'current_target_sha256':sha(current_target),'current_anchor_matches':1,'primary_nodes':catalogue_row['primary_nodes'],'stages':stages,'actual_causal_call_failures':causal,'peer_manual_cause':peer_row['manual_cause'],'policy_vs_payload_mapping':catalogue_row['original_plan_payload_mapping'],'full_private_restore_files':1261,'full_private_restore':True,'source_qualification_key':identity[-3:],'new_executions':0,'new_kill_credit':0})

union = final['restored_primary_union']
assert union['passed']==8 and union['failed']==union['errors']==union['skips']==0 and union['source_unchanged'] is True
save('five-obligation-matrix.json', {'rows':rows,'actual_historical_totals':{'faults':5,'baseline_case_executions':8,'mutant_case_executions':8,'mutant_call_assertion_failures':7,'restored_case_executions':8,'final_official_restored_union_passes':8},'new_executions':0,'unproved_original_obligations':[],'historical_bare_except_precision':'M05 leaves the bare-except case passing and kills only the three intended BaseException spellings.','restored_union':union})
source_paths = sorted({r['target'] for r in rows} | {'tests/architecture/test_tripwires.py','tests/security/test_write_path_confinement.py','tests/architecture/test_import_contracts.py','tests/architecture/test_exec_static.py','tests/architecture/rules/contracts.py','tests/architecture/rules/linter.py','tests/architecture/rules/sources.py','tests/conftest.py','requirements.lock','requirements-dev.lock'})
source_pins = {}
for rel in source_paths:
    data=read(CURRENT/rel)
    assert sha(data)==current_manifest['files'][rel],rel
    source_pins[rel]={'path':str(CURRENT/rel),'sha256':sha(data),'old_sha256':sha(read(OLD/rel))}
# Rebind the current worktree read-only, ignoring only later documentation HEAD movement.
wt=ROOT/'.claude/worktrees/codex-p5-e0-guardrails'
assert all(sha(read(wt/rel))==entry['sha256'] for rel,entry in source_pins.items())
source_review = {'current_archive':str(CURRENT_ARCHIVE),'head':current_manifest['head'],'manifest_sha256':sha((CURRENT_ARCHIVE/'manifest.json').read_bytes()),'archive_sha256':current_manifest['archive_sha256'],'files':1312,'relevant_current_files_verified':source_pins,'worktree_relevant_bytes_match':True,'full_archive_rehash_not_repeated':'ROOT pinned archive is reused; this bounded audit rehashes the exact producer/oracle dependencies only.'}
save('current-source-binding.json',source_review)
summary = {'status':'FIVE_FORMAL_E0_MUTATION_OBLIGATIONS_ALL_ACCOUNTED_BY_SOURCE_QUALIFIED_REUSE','primary_authority':{'path':str(plan_path),'sha256':sha(plan_path.read_bytes()),'lines1006_1044':plan_lines[1005:1044]},'claim':{'path':str(claim_path),'sha256':sha(claim_path.read_bytes()),'sync_state_prefix':'ac2a4d30','main_release_prefix':'64b'},'current_source':source_review,'historical_source':{'head':old_manifest['head'],'files':1261,'manifest_sha256':sha((OLD_ARCHIVE/'manifest.json').read_bytes()),'archive_sha256':old_manifest['archive_sha256'],'image':bundle['image_id'],'profile':'gate max_examples500/derandomize/deadlineNone/databaseNone; tests deterministic and unsettings-decorated','native':'Linux x86_64 Python3.14.8 UID1000:1000'},'reused_independent_raw_review':{'path':str(peer_path),'sha256':sha(peer_path.read_bytes()),'status':'CLOSED','issues':[]},'stale_historical_metadata':'Author/final-verification independent_review_pending fields predate the later immutable CLOSED peer; the peer resolves only that review state. No original receipt was rewritten.','matrix':str(OUT/'five-obligation-matrix.json'),'source_qualification':str(OUT/'current-source-qualification.json'),'raw_files_rehashed':raw_count,'historical_five_accepted_for_reuse':5,'unproved_original_obligations':0,'missing_native_trials':[],'new_native_test_mutant_or_gate_executions':0,'new_kill_credit':0,'no_replay_recommendation':'Do not repeat any of the five native trials. All actual baseline/mutant/designated call assertion/restore proofs are present and causally independent-reviewed; source-impact qualification preserves their scope on f1cc.','remaining_for_formal_E0':'The single corrected authoritative gate53776/currentf1cc and ROOT final bounded review/acceptance are separate requirements. This mutation audit does not mark formal E0/E1/P5 or whole runtime complete.','constraints':'No source/Git/docs/memory edits, project imports, tests, linter calls, native/mutant/gate operations, credentials or account actions.','issues':[],'input_pins':INPUTS}
save('receipt.json',summary)
print(json.dumps({'status':summary['status'],'receipt_sha256':sha((OUT/'receipt.json').read_bytes()),'matrix_sha256':sha((OUT/'five-obligation-matrix.json').read_bytes()),'qualification_sha256':sha((OUT/'current-source-qualification.json').read_bytes()),'rows':5,'unproved':0,'new_executions':0,'raw_files_rehashed':raw_count,'current_head':current_manifest['head']}))