from pathlib import Path
import ast,copy,hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/wf_9d669769-6a3-9';out=root/'.cache/p6-worker-parent-death-oracle-repair1/cleanup-candidate';name='tests/unit/deploy/test_brain_worker_parent_death.py'
raw=(out/'original'/name).read_bytes();current=(out/'candidate'/name).read_bytes();before=ast.parse(raw.decode('utf-8'));after=ast.parse(current.decode('utf-8'))
get=lambda syntax,fn:next(n for n in syntax.body if isinstance(n,ast.FunctionDef) and n.name==fn)
unchanged=['_read','_pidfds','_subreaper','_worker','test_native_worker_parent_death_guard_in_isolated_coordinator']
for fn in unchanged:assert ast.dump(get(before,fn))==ast.dump(get(after,fn)),fn
oldbody=next(n for n in get(before,'_scenario').body if isinstance(n,ast.Try)).body
newbody=copy.deepcopy(next(n for n in get(after,'_scenario').body if isinstance(n,ast.Try)).body)
newbody=[n for n in newbody if not(isinstance(n,ast.If) and isinstance(n.test,ast.Compare) and ast.unparse(n.test)=='case == _FAULT_CASE')]
for node in newbody:
 for call in ast.walk(node):
  if isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='_parent':call.keywords=[kw for kw in call.keywords if kw.arg!='unreported']
assert [ast.dump(n) for n in oldbody]==[ast.dump(n) for n in newbody]
before_asserts=[ast.dump(n.test) for n in ast.walk(get(before,'_scenario')) if isinstance(n,ast.Assert)]
after_asserts=[ast.dump(n.test) for n in ast.walk(get(after,'_scenario')) if isinstance(n,ast.Assert)]
changed_case=ast.dump(ast.parse('assert case in _CASES').body[0].test)
assert all(value==changed_case or value in after_asserts for value in before_asserts)
for node in ast.walk(after):
 if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
  value=ast.literal_eval(node.args[0]);assert 'request' not in (value.split(',') if isinstance(value,str) else value)
assert (tree/name).read_bytes()==raw
helper='deploy/router/brain_spawn_helper.py';supervisor='deploy/router/supervisor.py'
build=json.loads((out/'build-proof.json').read_text(encoding='utf-8'))
assert hashlib.sha256((tree/helper).read_bytes()).hexdigest()==build['production_helper_unchanged']
assert hashlib.sha256((tree/supervisor).read_bytes()).hexdigest()==build['reused_supervisor_sha256']
checks=json.loads((out/'static-final.json').read_text(encoding='utf-8'));assert len(checks)==3 and all(c['exit']==0 for c in checks)
nums=subprocess.check_output(['git','diff','--numstat',build['base'],'HEAD'],cwd=tree,text=True)
coord=sum(int(n) for row in nums.splitlines() if row.endswith('docs/HANDOFF.md') for n in row.split('\t')[:2])
packet={
 'status':'CACHE_SOURCE_PROPOSAL_STATIC_GREEN_NATIVE_UNRUN_SIZE_HELD',
 'lease':build['lease'],'source_head':build['source_head'],'path':name,
 'original_sha256':hashlib.sha256(raw).hexdigest(),'candidate_sha256':hashlib.sha256(current).hexdigest(),
 'production_helper_sha256':build['production_helper_unchanged'],'reused_supervisor_sha256':build['reused_supervisor_sha256'],
 'effective_plans':build['plans'],
 'effective_scope':'Existing P6 B10 IMAGE/Brain AMENDMENT6/Linux3991/SIfef0 lifecycle test-only prerequisite, latest QSI3A3/Linux-only/p0 precedence unchanged. No production/helper/SafeBox manifest/Root authority changes.',
 'ownership_reuse':{'callsite':'_helper(census=True)._native_children()', 'implementation':'deploy/router/supervisor.py:_ProcCensus.children/_native_children/_proc_not_owned', 'proofs':'Held complete native proc view; actual PPid; stable stat identity+starttime/group/session; waitid(P_PID,WEXITED|WNOHANG|WNOWAIT) confirms own unreaped child, no numeric group or PID guesses; later original pidfd signal+positive waitpid.', 'admission':'Actual full census must be empty BEFORE pipes/fork; unsupported full proc refuses before children exist.'},
 'body_preservation':{'original_CASES_exact':True,'unchanged_functions_AST':unchanged,'original_scenario_try_body_exact_after_removing_newfault_branch_and_parent_false_keyword':True,'ALL_original_scenario_assertions_present_except_case_membership_expanded_only_for_newfault':True,'original_wait_3_alarm_8_outer_15_preserved':True,'no_GUARD_or_getppid_or_UID_or_PDEATHSIG_mock':True,'actual_tree_source_untouched':True},
 'new_fault_case':'Parent forks an actual live native UID1000 worker and checks native waitid(None), then reports one B marker WITHOUT PID. Coordinator raises real RuntimeError before PID registration; keeps existing gate open for this fault only until cleanup, making the unarmed worker actually wait. Original parent is pidfd-killed/reaped, complete native census discovers adopted worker, original pidfd SIGKILL+waitpid consumes it. After exact ECHILD and FD census, receipt requires unknown SIGKILL/2 reaps/UID1000, then original RuntimeError propagates/nonzero. New test requires both failure and strict successful cleanup receipt, never failure-as-success.',
 'limits':['Only fixes missing optional task/<tid>/children when complete native /proc remains available. No guarantee when all proc metadata disappears after fork; that remains HELD/cleanup debt.', 'No installed Root/UIDdrop/parentbirth/P0/provider/PTY/factory/release/whole6 acceptance. New failure case is unreported pre-guard worker cleanup only.', 'Kernel/scheduler failure can still defeat existing per-child3s/outer15s deadlines; no timeout increase or success inference.', 'Do NOT run unsafe old fault case on router without a separately qualified outer cleanup owner; old cleanup may fail before reaping unknown. Initial causal comparison may use genuinely isolated throwaway x86 Docker PID namespace with automatic whole-container cleanup; never emulated ARM. Baseline new fault case has NOT been executed.'],
 'whole_goal_size':{'base':build['base'],'new_test_file_all_additions':len(current.decode('utf-8').splitlines()),'current_HANDOFF_additions_plus_deletions':coord,'actual_prospective_total_before_any_new_coordination':len(current.decode('utf-8').splitlines())+coord,'CORE400':'SIZE_HELD:409>400, not ready for adoption/merge as currently based; do not minify/drop assertions. Genuine PR48 producer/9b703 fixture integration and coordination convergence must be performed and remeasured before claiming fit.'},
 'checks':{'Ruff':'PASS intended-path stdin, unchanged production inputs','format':'PASS','mypy':'strict1PASS','initial_composite_assertion_static_failure':'PRESERVED static-first.json; fixed only splitting the new composite assertion into two stronger native checks','native':'NOT_RUN'},
 'native_plan':['After legitimate source/helper dependency integration and exact whole-goal size disposition, freeze committed source; preflight literal old4 plus new1 selectors/reserved names and all source pins.', 'Run actual native x86 new1+changed original4 because cleanup/admission changed; then official trader-test router-pytest only after Root releases slot. No old4 automatic transfer, no emulation/product-container tests.', 'Require original four case payload/launch markers/raw wait statuses/callerpidfd0/delayed childpidfd+allFD/ECHILD assertions; new1 must remain NONZERO original RuntimeError with unknown SIGKILL+2 actual waits/UID1000/FD census receipt.', 'Preserve actual failed/setup/cleanup receipts and source/ZIP before+after, official run removal. Full proc unavailable must fail beforefork; no fabricated PID/UID/wait/proc positives.']}
(out/'packet.json').write_bytes(json.dumps(packet,indent=2).encode('utf-8'))
(out/'AST-proof.json').write_bytes(json.dumps(packet['body_preservation'],indent=2).encode('utf-8'))
print(json.dumps({'packet':str(out/'packet.json'),'candidate_sha256':packet['candidate_sha256'],'whole_goal':packet['whole_goal_size'],'production_unchanged':True,'native':'NOT_RUN'}))
