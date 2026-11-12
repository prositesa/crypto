"""Prepare read-only evidence and unexecuted caller proposal from exact held inputs."""
from pathlib import Path
import ast
import difflib
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
N = Path(__file__).parent
E = N.parent
ACTUAL = E / 'PRE-SI9-TRANSPORT67-87F-A'
HEAD = '87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9'
sha = lambda raw: hashlib.sha256(raw).hexdigest()

def save(name, value):
    raw = value.encode('utf-8') if isinstance(value, str) else (json.dumps(value, indent=2)+'\n').encode('utf-8')
    p = N / name
    assert not p.exists()
    p.write_bytes(raw)
    assert p.read_bytes() == raw
    return {'sha256': sha(raw), 'bytes': len(raw)}

def source(path):
    return subprocess.run(['git','show',HEAD+':'+path], cwd=R, capture_output=True, check=True).stdout

def defs(raw):
    return {n.name:n for n in ast.parse(raw.decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}

def asserts(node):
    return [ast.dump(x,include_attributes=False) for x in ast.walk(node) if isinstance(x,ast.Assert)]

source_inputs = {}
for path in ['deploy/router/supervisor.py','scripts/linux_gate.py','tests/unit/deploy/test_brain_helper_barrier.py','tests/unit/deploy/test_brain_image.py','tests/unit/deploy/test_brain_version_cold_start.py','tests/unit/deploy/test_supervisor.py','src/trader_safebox/gate/decoder.py','tests/safebox/gate/test_web_pins_leaf.py','tests/hardening/h5/test_mutation_round.py','tests/hardening/h5/runner.py','tests/hardening/h5/rows/gate.json']:
    raw = source(path)
    source_inputs[path] = {'sha256':sha(raw),'bytes':len(raw)}

assertions = []
for path,name in [('tests/unit/deploy/test_brain_image.py','test_attestd_start_preserves_root_listener_and_never_takes_vault_pipe'),('tests/safebox/gate/test_web_pins_leaf.py','test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load')]:
    old = defs(source(path))[name]
    new = defs((N/(path.replace('/','__')+'.txt')).read_bytes())[name]
    assert asserts(old) == asserts(new)
    assertions.append({'path':path,'function':name,'all_original_assertions_exact_AST':True,'count':len(asserts(old))})
helper = defs((N/'tests__unit__deploy__test_brain_helper_barrier.py.txt').read_bytes())['_acknowledge']
selects = [x for x in ast.walk(helper) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and isinstance(x.func.value,ast.Name) and x.func.value.id=='select' and x.func.attr=='select']
assert len(selects)==1 and ast.literal_eval(selects[0].args[3])==5
loops = [x for x in ast.walk(helper) if isinstance(x,ast.For)]
assert len(loops)==1 and ast.literal_eval(loops[0].iter.args[0])==3
assertions.append({'path':'tests/unit/deploy/test_brain_helper_barrier.py','function':'_acknowledge','select_call_count_per_iteration':1,'original_select_seconds':5,'original_iteration_bound':3,'only_original_owner_consumes_readiness_or_child_wait':True})
assertion_proof = save('ASSERTION_CUSTODY.json', {'status':'STATIC_ONLY','rows':assertions,'product_source_inputs':source_inputs})

caller_path = R/'_wf/codex-01a187fc/run_current_bounded_diagnostic.py'
caller = caller_path.read_text(encoding='utf-8')
original_caller = caller
old = r'''        parameter = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\[(schedule)\]', parts[-1])
        assert parameter is not None and len(parts) == 2
        assert name == 'tests/unit/risk/test_market_source_quality_copy.py'
        assert parameter.group(1) == 'test_actual_owned_fresh_annotations_match_full_hints_and_avoid_repeated_resolution'
        parts[-1], selected_parameter = parameter.group(1), parameter.group(2)
'''
new = '''        assert selector == 'tests/hardening/h5/test_mutation_round.py::test_run_row_is_killed_in_the_call_phase[GATE-SI5-21]'
        assert len(parts) == 2
        parts[-1], selected_parameter = 'test_run_row_is_killed_in_the_call_phase', 'GATE-SI5-21'
'''
assert caller.count(old)==1
caller = caller.replace(old,new)
old2 = '''        assert len(decorators) == 1 and not decorators[0].keywords
        args = decorators[0].args
        assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
        assert ast.literal_eval(args[1]) == ['instrument', 'schedule']
        literal_parameter_inputs[selector] = {'parameter': 'row', 'literal_values': ['instrument', 'schedule'], 'selected_id': selected_parameter}
'''
new2 = '''        assert len(decorators) == 1
        args = decorators[0].args
        assert len(args) == 2 and isinstance(args[0], ast.Constant) and args[0].value == 'row'
        assert ast.unparse(args[1]) == 'CATALOGUE.of_kind(Kind.RUN)'
        assert len(decorators[0].keywords) == 1 and decorators[0].keywords[0].arg == 'ids'
        assert ast.unparse(decorators[0].keywords[0].value) == '_row_id'
        row_id = [item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == '_row_id']
        assert len(row_id) == 1 and len(row_id[0].body) == 1 and isinstance(row_id[0].body[0], ast.Return)
        assert ast.unparse(row_id[0].body[0].value) == 'row.row_id'
        catalogue_path = 'tests/hardening/h5/rows/gate.json'
        catalogue_raw = (F / catalogue_path).read_bytes()
        assert sha(catalogue_raw) == '725cad6e16d2579a5d4933319078b85b9985b31e2b83cdb8be3d7eb030443740'
        catalogue = json.loads(catalogue_raw)
        rows = [row for row in catalogue if row.get('id') == selected_parameter]
        assert len(rows) == 1 and rows[0]['kind'] == 'RUN'
        assert rows[0]['killing'] == ['tests/safebox/gate/test_web_pins_leaf.py::test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load']
        literal_parameter_inputs[selector] = {'parameter': 'row', 'selected_id': selected_parameter, 'catalogue_sha256': sha(catalogue_raw), 'row': rows[0]}
'''
assert caller.count(old2)==1
caller = caller.replace(old2,new2)
ast.parse(caller)
inverse = caller.replace(new2,old2).replace(new,old)
assert inverse == original_caller
caller_artifact = save('FAILED2_CALLER_CANDIDATE.py.txt',caller)
caller_patch = save('FAILED2_CALLER_CANDIDATE.patch',''.join(difflib.unified_diff(original_caller.splitlines(True),caller.splitlines(True),fromfile='a/_wf/codex-01a187fc/run_current_bounded_diagnostic.py',tofile='b/<isolated-failed2-caller>')))
caller_proof = save('CALLER_CUSTODY.json',{'status':'UNAPPLIED_UNRUN_PRIVATE_CALLER_PROPOSAL','original_path':str(caller_path),'original_sha256':sha(caller_path.read_bytes()),'candidate':caller_artifact,'patch':caller_patch,'whole_inverse_exact':True,'changes':'Only explicit H5 catalogue-backed parameter preflight replaces the existing schedule-specific parameter case; all receipt/source/runner/cleanup dispatch remains byte-identical. This is a dedicated failed2 caller, not an extension to shared orchestration.','original_845_sha256':'845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'})

pg = E/'current-pregate-87f/RESULT.json'
pg_doc = json.loads(pg.read_bytes())
assert pg_doc['exit']==0 and pg_doc['head']==HEAD and pg_doc['included_RAW_and_all_metadata_before_after_exact']
base_rel = N.relative_to(R).as_posix()
template = {
    'status':'NOT_RELEASED_NOT_EXECUTED',
    'original_failed_assertion_control':{
        'source':HEAD,'pregate':str(pg.relative_to(R)),'pregate_sha256':sha(pg.read_bytes()),
        'caller':'Root must materialize and verify FAILED2_CALLER_CANDIDATE.py.txt in the existing workflow directory after review; no source or flag override.',
        'arguments':[str(pg.parent.relative_to(R)).replace('\\','/'),'run-si9-failed2-87f-a','DIAG-SI9-FAILED2-87F-A','pytest','A',base_rel+'/ORIGINAL_FAILED_SELECTORS.json'],
        'purpose':'Original two failed selectors only. A pass is focused evidence and does not turn the retained full67 RED green.'},
    'instrumented_observation':{
        'source':'UNFROZEN_PROPOSAL_REQUIRES_OWNED_SOURCE_COMMIT_AND_CURRENT_PREGATE',
        'caller':'Unchanged original run_current_bounded_diagnostic.py; both direct selectors contain no parameter IDs.',
        'arguments':['<current-pregate-for-proposed-source>','run-si9-failed2-observe-a','DIAG-SI9-FAILED2-OBSERVE-A','pytest','A',base_rel+'/OBSERVATION_SELECTORS.json'],
        'purpose':'One actual decode leaf plus original listener scenario with fixed observer overlay; no H5 mutation credit. Output is measured diagnostic DATA, even if both assertions pass.'},
    'original_receipt_invocation':['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),'<frozen worktree>','<label>','--diagnostic','pytest','--leg','A','--label','<label>','--','<the exact selected nodes>'],
    'archive_command':['C:/Python314/python.exe','-I','_wf/codex-01a187fc/archive_current_focused_x86.py','<relative actual run evidence directory>'],
    'native_route':'No native release or route selected. If Root chooses ARM instead, use original router-pytest and native archiver with current source and exclusive-route release, not a Windows product run.',
    'no_replay':'Do not repeat the passed 7785 cases or full67.'}
template_artifact = save('INVOCATION_TEMPLATE.json',template)

actual = json.loads((ACTUAL/'ROOT_ACTUAL_RESULT.json').read_bytes())
prior = E/'si5-21-diagnosis-v1'
receipt = json.loads((ACTUAL/'actual-results/receipt.json').read_bytes())
assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and actual['outcomes']=={'failed':2,'passed':7785,'skipped':1}
artifacts = {}
for p in [ACTUAL/'ROOT_ACTUAL_RESULT.json',ACTUAL/'actual-results/receipt.json',ACTUAL/'actual-results/summary.json',ACTUAL/'actual-results/pytest-A.log',ACTUAL/'BEFORE.json',ACTUAL/'AFTER.json',prior/'DOCKER_STATE_BEFORE.txt',prior/'LIVE_FAILURE_CAPTURE.json',prior/'SOURCE_DIAGNOSIS.json']:
    raw=p.read_bytes(); artifacts[str(p.relative_to(E))]={'sha256':sha(raw),'bytes':len(raw)}
report = {
 'status':'TERMINAL_RED_ARCHIVED_CAUSE_NOT_ISOLATED_CACHE_CANDIDATES_ONLY',
 'source':HEAD,'tree':actual['tree'],'archive':artifacts,'outcomes':actual['outcomes'],'deselected':actual['deselected'],'seconds':actual['seconds'],
 'source_identity':actual['identity'],'all_public_RAW_and_metadata_before_after_exact':True,
 'observed_failures':[
   {'id':actual['failures'][0]['id'],'fingerprint':actual['failures'][0]['fingerprint'],'measurement':'First original H5 baseline RED: held5421772ns, queued0, limit5000000ns. Mutant not executed. Prior source comparison/diagnosis reused without repeating runtime.','unknown':'No worst interval cursor/raw span, thread CPU or schedstat availability in original log. No CPU/load/GC attribution established.'},
   {'id':actual['failures'][1]['id'],'fingerprint':actual['failures'][1]['fingerprint'],'measurement':'_accept_listener_installation_data -> _ready -> _acknowledge failed select([readyfd],[],[],5) before attestd/listener/vault scenario. Original helper marker writer and EOF are consumed by separate owner polls.','unknown':'Original log has no attempt index, pre-cleanup readyFD/pipe content count, pending marker prefix, child WNOWAIT, signal state or scheduling samples. Child repr may reflect teardown mutation; not a failure-time snapshot. No known product/security cause.'}],
 'cleanup':{
   'original_live_child_container_id':'36c64039b912eda186c6a5ec15e8e5d18c79e4b4b57c5ef4aeb06cef17042e9d',
   'live_observation_sha256':sha((prior/'DOCKER_STATE_BEFORE.txt').read_bytes()),
   'original_fixture_contract':'test_brain_helper_barrier.py285-319: signal exact owned birth pidfd, original sole waiter reaps; <=5s cleanup failure raises. No teardown error reported.',
   'original_container_contract':'linux_gate.py639 creates --rm; run_container1664-1670 drains attached Docker CLI and waits terminal exit. Source contract is not an independently observed post-run absence.',
   'actual_terminal_observation':'Pytest completed and original receipt/source AFTER completed. No separate current87f CID-absence receipt or helper PID/FD post-cleanup snapshot in archived artifacts.',
   'not_adopted':'utf8-reuse-v1/ROOT_TERMINAL_RETIREMENT.json belongs to historical ea422, not this87f run.',
   'no_cleanup_actions_by_agent':True},
 'candidate':{'source_proof_sha256':sha((N/'SOURCE_CANDIDATE_PROOF.json').read_bytes()),'assertion_custody':assertion_proof,'caller_custody':caller_proof,'invocation_template':template_artifact,'status':'UNAPPLIED_UNRUN_AST_ONLY; formal Ruff/Mypy/source review/current pre-gate not run on proposals'},
 'observer_limits':[
   'No read/drain of ready/log pipe; FIONREAD and original consumed marker prefix only. No arbitrary payload bytes, env, keys, network, unrelated processes.',
   'Read only the actual child proc status/schedstat and FD4 after original pidfd/parent/starttime match; recheck the same birth after the sample. No adopting a PID by age/name.',
   'Original original five-second waits, three iterations, marker/EOF requirement, owner tick, consumer/vault assertions, decoder max bounds, first-interval exclusion and5ms assertion retained.',
   'Observer costs perturb scheduling and timing. Report measured append cost without subtracting it or treating it as total overhead. Observation output is emitted with pytest capture temporarily disabled only for public DATA.',
   'Original control and instrumented diagnosis are separate sources/scopes. An observed pass does not repair either original failure or qualify full67.'
 ],
 'next':'Root review the cache-only proposals, choose/release the bounded failed-only control or instrumented observation. Integrate/freeze any source overlay with current PG before actual Linux execution. Keep full67 RED until source-coherent acceptance; no broader replay.',
 'preparation_only_failures':[{'kind':'Windows rg glob syntax refused','effect':'No source or runtime effect; corrected using -g filters.'},{'kind':'PowerShell quoting produced Python -c SyntaxError in read-only source display','effect':'No statement executed; corrected quoting, original output retained in tool history.'}],
 'operations':'One original archive helper; public Git source reads and cache-only standard-library AST/hash/source generation. No product imports/tests, Docker/SSH/native/build/RouterOS, source/index/docs edits, sync or protected bootstrap access.'}
result = save('DIAGNOSIS.json',report)
print(json.dumps({'diagnosis':result,'assertion_custody':assertion_proof,'caller_custody':caller_proof,'invocation_template':template_artifact},indent=2))
