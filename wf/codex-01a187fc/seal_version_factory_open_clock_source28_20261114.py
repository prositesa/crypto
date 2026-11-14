"""Seal the confirmed manual Clock finding now; do not upgrade the refused census proof."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
V = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1'
C = V / 'author-v1/checkpoint-004-source28-frozen'
OUT = V / 'integrated-review-v1/FACTORY_NATIVE_SOURCE28_REVIEW.json'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
H = '72f4985dd6407086e76069b5bfa096630cccd2ba'
T = '75b1d4a85dd8ec15c05d8a49c91eb0d279887e9c'
assert not OUT.exists()
cp_raw = (C / 'CHECKPOINT.json').read_bytes()
assert SHA(cp_raw) == '16e4fbbcd20f63c532821d1a03cd06eb5cecdcfe82bb1b996f3653a9195613a1'
cp = json.loads(cp_raw)
commit_raw = (C / 'SOURCE_COMMIT.json').read_bytes()
assert SHA(commit_raw) == '18d12f47454979437899919853e5d9f92b6a8fa8816f098f68ba409aace76c01'
commit = json.loads(commit_raw)
assert (commit['head'], commit['tree'], commit['tracked_count']) == (H, T, 2546)
pins_before = {name: SHA((C / 'SOURCE' / name).read_bytes()) for name in cp['sources29']}
assert pins_before == cp['sources29'] == commit['source29']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
reads = []
for name, pin in pins_before.items():
    assert name != 'deploy/router/bootstrap.toml'
    command = ['git', '-c', 'core.fsmonitor=false', 'show', H + ':' + name]
    proc = subprocess.Popen(command, cwd=R, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw, error = proc.communicate()
    reads.append({'command': command, 'pid': proc.pid, 'exit': proc.returncode, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA(error)})
    assert proc.returncode == 0 and SHA(raw) == pin
brain_name = 'src/trader/sys/service/brain.py'
runtime_name = 'src/trader/agent/brain/runtime.py'
history_name = 'src/trader/sys/service/brain_installation_history.py'
brain = ast.parse((C / 'SOURCE' / brain_name).read_text(encoding='utf-8'))
runtime = ast.parse((C / 'SOURCE' / runtime_name).read_text(encoding='utf-8'))
owner = next(n for n in brain.body if isinstance(n, ast.ClassDef) and n.name == '_InstallationOwner')
clock = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == 'clock')
sample = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == '_sample')
binder = next(n for n in brain.body if isinstance(n, ast.FunctionDef) and n.name == '_bind_installation_owner')
runtime_class = next(n for n in runtime.body if isinstance(n, ast.ClassDef) and n.name == 'BrainRuntime')
native_bind = next(n for n in runtime_class.body if isinstance(n, ast.FunctionDef) and n.name == '_bind_installation')
assert [ast.unparse(d) for d in clock.decorator_list] == ['property']
declaration = next(n for n in brain.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_INSTALLATION_DEFINITIONS' for t in n.targets))
groups = {ast.unparse(p.elts[0]): ast.literal_eval(p.elts[1]) for p in declaration.value.args[0].generators[0].iter.elts}
assert 'clock' not in groups['_InstallationOwner']
first = next(n for n in ast.walk(native_bind) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'owner' and n.attr == 'clock')
later = next(n for n in ast.walk(sample) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'self' and n.attr == 'clock')
refusal_path = OUT.with_name('FACTORY_NATIVE_SOURCE28_REVIEW_PREPARATION_REFUSAL.json')
assert refusal_path.exists()
finding = {'id': 'VERSION_FACTORY_01_CLOCK_DECLARING_ORIGIN', 'severity': 'HIGH', 'status': 'OPEN_SOURCE_ONLY',
    'path': brain_name, 'line': clock.lineno,
    'cause': 'The actual _InstallationOwner.clock property descriptor/fget/code is not retained or checked before its getter executes. Same owner-class identity and returning the original runtime.clock do not authenticate that getter.',
    'source_pins': {name: pins_before[name] for name in [brain_name, runtime_name, history_name]},
    'last_origin_guards': {'path': brain_name, 'binder_line': binder.lineno,
        'last_tuple_guard_end': max(n.end_lineno for n in binder.body if isinstance(n, ast.For)),
        'guard_inventory': ['_INSTALLATION_DEFINITIONS: retained owner/native method function and code identities', '_INSTALLATION_FUNCTIONS: globals/class identity and callable code'],
        'actual_retained_owner_names': list(groups['_InstallationOwner']), 'clock_descriptor_fget_code_absent': True},
    'caller_order': [
        f'{brain_name}:{binder.lineno} _bind_installation_owner checks those two declaring tuples, constructs original owner, then invokes runtime._bind_installation(owner).',
        f'{runtime_name}:{first.lineno} evaluates owner.clock before installing the owner and before NativeHistory construction/check_binding; this is the first unguarded getter consumption.',
        'NativeHistory.check_binding later merges _DEFINITIONS with the same _INSTALLATION_DEFINITIONS and checks original runtime.clock identity, but contains no clock property descriptor/fget/code entry.',
        f'{brain_name}:{later.lineno} _sample validates History first and then evaluates self.clock for installed_snapshot; the same omitted property can run here after binding.'],
    'causal_source_counterexample': 'On the same retained _InstallationOwner class replace the property descriptor, or keep descriptor/fget identity and replace fget.__code__. A getter can record a foreign call and return the exact original self.runtime.clock; all currently listed declaring identities and Clock equality remain true while that foreign getter runs.',
    'required_causal_controls': ['Genuine original factory/native snapshot/history and original Clock succeed with ordinary cleanup.',
        'Pre-bind descriptor donor returning the same original Clock must be refused with zero foreign getter calls before bind/probe/snapshot.',
        'Pre-bind same-fget code donor returning the original Clock must be refused with zero foreign getter calls, followed by exact restoration/genuine success.',
        'After original binding, descriptor and same-fget-code donors must be refused before the foreign getter/native snapshot while original debt/accounting remain held.',
        'Preserve the existing equal-but-distinct runtime Clock control, all old payloads/assertions and source limits; no late result-identity substitute or all-heap claim.'],
    'runtime_or_mutant_execution': 'NONE; confirmed by direct source/caller-order/complete declaring guard inspection only.',
    'next': 'Root records a before-edit finite repair claim inside existing29 (expected brain/history/service-history-controls), then author preserves descriptor/fget/code origins and adds genuine causal controls. No source edits by reviewer.'}
result = {'utc': datetime.now(timezone.utc).isoformat(), 'reviewer': '/root/p6_gate_orchestrator independent nonauthor',
    'status': 'OPEN1_SOURCE_ONLY_FACTORY_NATIVE_SUBSET', 'head': H, 'tree': T, 'tracked_count': 2546,
    'checkpoint_sha256': SHA(cp_raw), 'source_commit_sha256': SHA(commit_raw), 'all_source29_before': pins_before,
    'findings': [finding], 'open_source_findings': 1,
    'bounded_manual_lifecycle_review': {
        'factory_order': 'recover_logins then recover_statuses; same runtime/context/invocation owners retained; installation/history binds before CurrentStatusOwner; original account-operation recovery/binding precedes initialize; all before tasks/HELLO.',
        'accepted_order': 'Runtime commit holds admission; native-history acceptance follows the same candidate/current specs and original idle/server-retired checks, original Journal append/fsync/checks; actual active acceptance precedes final original sample/resume.',
        'retirement_unknown_close': 'Retirement depends on actual original operation/runtime debt, channel/task/writer/peer/session registries and owned cleanup. Refresh errors hold; replay is not adopted as active; retained close tasks join and unknown/busy retirement supplies no fabricated RETIRED. No additional lifecycle finding from the inspected flow.',
        'HELLO_VERSION': 'Original real listener peer/frame/HELLO attach+echo+current-status notification connects to the new VERSION path. Service tests contain genuine original factory/history and actual Unix dispatch/consumption-before-send controls, all runtime UNRUN.',
        'limit': 'Manual source review of the delegated lifecycle edges, not an arithmetic proof or runtime acceptance. Parent owns semantic parser/three-ref and consumer/publisher/producer/native6 review.'},
    'additional_census_proof': {'status': 'UNQUALIFIED_PREPARATION_REFUSED_NOT_A_PRODUCT_FINDING',
        'refusal_path': str(refusal_path), 'refusal_sha256': SHA(refusal_path.read_bytes()),
        'actual_workflow_cause': 'Reviewer enumerator omitted server definitions nested under ordinary control-flow blocks; no all-old function equality claim is made from that failed enumerator.',
        'initial_protocol_stub_explanation': 'RETRACTED: unmeasured initial explanation, not the cause.',
        'correction_preparation': 'An ignored corrected enumerator preparation file was written but not executed; Root directed immediate OPEN1 seal instead of delaying confirmed repair.'},
    'author_evidence_reused_without_independent_upgrade': {'source_proof': cp['source_proof_sha256'], 'source_proof_role': 'AUTHOR evidence only',
        'static28': cp['static']['sha256'], 'declared44functions150cases': 'ALL_UNRUN',
        'old_hooks_functions_import_cycle_MF322_full_inverse_all322physical_pins': 'Author proof c161 retained; reviewer manual inspection/snapshot pin checks do not relabel the interrupted cold proof as independent complete equality.'},
    'MF322_and_pin_subset': {'observed_source_manifest_sha256': pins_before['src/trader_safebox/data/MANIFEST.toml'],
        'manual_scope': 'Manifest322 carries existing accounts/status_protocol FILE digests plus one new test FILE; frozen scope explicitly retains PIN/INVARIANT/lock/Root ABI restrictions. Full independent cold inverse was not completed by the refused helper and is not claimed here.'},
    'runtime_tests_native_product_imports_gates_W_Git_HF_source_mutation': 'NONE',
    'protected_access': 'Protected bootstrap was never stat/read/hashed; only permitted frozen source paths were read.',
    'phase_native_cohort_reader8_release_deploy_acceptance': 'OPEN/UNQUALIFIED, no runtime credit; realaccounts BLOCKED P7P8',
    'git_read_process_results': reads}
result['all_source29_after'] = {name: SHA((C / 'SOURCE' / name).read_bytes()) for name in pins_before}
assert result['all_source29_after'] == pins_before
OUT.write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + '\n').encode())
print(json.dumps({'review_sha256': SHA(OUT.read_bytes()), 'status': result['status'], 'head': H, 'finding': finding['id'],
                  'clock_property_line': clock.lineno, 'first_consumption_line': first.lineno, 'sample_consumption_line': later.lineno,
                  'source29_before_after_exact': True}))
