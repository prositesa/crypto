"""Independent bounded Clock-origin delta only; no product import or runtime execution."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
V = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1'
OLD = V / 'author-v1/checkpoint-004-source28-frozen'
C = V / 'author-v1/clock-origin-repair-v1/checkpoint-002-final'
OUT = V / 'integrated-review-v1/CLOCK_ORIGIN_DELTA_REVIEW.json'
H = '3d0c2fac8a08bac672aa61fac272b682c0cc98ac'
T = 'a31efabcfef25aa4d1dee13fd8d528a3b6ce0c7d'
SHA = lambda b: hashlib.sha256(b).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
READS = []
assert not OUT.exists()


def load(path, pin=None):
    raw = path.read_bytes()
    assert pin is None or SHA(raw) == pin, path
    return json.loads(raw)


def git(*args):
    command = ['git', '-c', 'core.fsmonitor=false', *args]
    proc = subprocess.Popen(command, cwd=R, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw, err = proc.communicate()
    READS.append({'command': command, 'pid': proc.pid, 'exit': proc.returncode, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA(err)})
    assert proc.returncode == 0, args
    return raw


def function(module, name, owner=None):
    body = module.body if owner is None else next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == owner).body
    rows = [n for n in body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == name]
    assert len(rows) == 1, (owner, name)
    return rows[0]


try:
    cp = load(C / 'CHECKPOINT.json', '513ad8daa82a3764d3a2e9026877366f2d83266e12213ca32e427ddc2b11d34e')
    oldcp = load(OLD / 'CHECKPOINT.json', '16e4fbbcd20f63c532821d1a03cd06eb5cecdcfe82bb1b996f3653a9195613a1')
    original_review = V / 'integrated-review-v1/FACTORY_NATIVE_SOURCE28_REVIEW.json'
    assert SHA(original_review.read_bytes()) == '98d947e08f7b50f11ae222dd48779d0350b246a8a954fc4fdef97632679f1208'
    commit = load(C / 'SOURCE_COMMIT.json', '103c15a901f13e3cf2d9bc4af92996b83a4fe3388666432d6ba1304ed9f6dce9')
    assert (commit['head'], commit['tree'], commit['tracked_count']) == (H, T, 2546)
    assert commit['sources3'] == cp['sources3'] and commit['source29_Git_and_RAW_matches_frozen']
    assert git('rev-parse', H + '^{tree}').decode().strip() == T
    metadata = git('ls-tree', '-r', '-z', H)
    tracked = [r.split(b'\t', 1)[1].decode() for r in metadata.split(b'\0') if r]
    assert len(tracked) == 2546 and 'deploy/router/bootstrap.toml' not in tracked
    composed = {name: (C / 'SOURCE' / name).read_bytes() if name in cp['sources3'] else (OLD / 'SOURCE' / name).read_bytes() for name in cp['sources29']}
    before = {name: SHA(raw) for name, raw in composed.items()}
    assert before == cp['sources29']
    other = {name: pin for name, pin in before.items() if name not in cp['sources3']}
    assert len(other) == 26 and other == {name: pin for name, pin in oldcp['sources29'].items() if name not in cp['sources3']}
    for name, pin in before.items():
        assert name != 'deploy/router/bootstrap.toml'
        assert SHA(git('show', H + ':' + name)) == pin
    proof = load(C / 'SOURCE_PROOF.json', '0e07a44d93cc591d131903e98c941d2c5b7cab122ee019cc65b32674cb2ddb43')
    inverse_proofs = {}
    parsed = {}
    for row in proof['exact3']:
        name = row['path']
        raw = composed[name]
        assert SHA(raw) == row['after'] == cp['sources3'][name]
        previous = (OLD / 'SOURCE' / name).read_bytes()
        assert SHA(previous) == row['before']
        inverse_path = C / 'INVERSE' / (name + '.json')
        inv = load(inverse_path, row['inverse_sha256'])
        lines = raw.decode('utf-8').splitlines(keepends=True)
        for hunk in reversed(inv['hunks']):
            start, stop = hunk['new_lines']
            assert ''.join(lines[start:stop]) == hunk['new_utf8']
            lines[start:stop] = hunk['old_utf8'].splitlines(keepends=True)
        assert ''.join(lines).encode('utf-8') == previous
        inverse_proofs[name] = {'before': SHA(previous), 'after': SHA(raw), 'inverse_file_sha256': SHA(inverse_path.read_bytes()), 'whole_byte_inverse_exact': True, 'hunks': inv['hunks']}
        parsed[name] = ast.parse(raw.decode('utf-8'), filename=name)
    bn, hn, tn = 'src/trader/sys/service/brain.py', 'src/trader/sys/service/brain_installation_history.py', 'tests/unit/service/test_brain_installation_history.py'
    brain, history, tests = parsed[bn], parsed[hn], parsed[tn]
    old_brain = ast.parse((OLD / 'SOURCE' / bn).read_text(encoding='utf-8'))
    assert ast.dump(function(brain, 'clock', '_InstallationOwner')) == ast.dump(function(old_brain, 'clock', '_InstallationOwner'))
    assignments = {n.targets[0].id: n for n in brain.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)}
    assert ast.unparse(assignments['_INSTALLATION_CLOCK_DESCRIPTOR'].value) == "vars(_InstallationOwner)['clock']"
    assert ast.unparse(assignments['_INSTALLATION_CLOCK_GETTER'].value) == '_INSTALLATION_CLOCK_DESCRIPTOR.fget'
    assert ast.unparse(assignments['_INSTALLATION_CLOCK_ORIGIN'].value) == '(_InstallationOwner, _INSTALLATION_CLOCK_DESCRIPTOR, _INSTALLATION_CLOCK_GETTER, _INSTALLATION_CLOCK_GETTER.__code__)'
    global_capsule = assignments['_INSTALLATION_FUNCTIONS']
    assert any(isinstance(n, ast.Constant) and n.value == '_INSTALLATION_CLOCK_ORIGIN' for n in ast.walk(global_capsule))
    bind = function(brain, '_bind_installation_owner')
    check = function(history, 'check_binding', 'NativeHistory')
    guards = {}
    for key, node, error in [('bind', bind, 'InstallationHeldError'), ('History', check, 'InstallationHistoryError')]:
        guard = [n for n in node.body if isinstance(n, ast.If) and 'getter_code' in ast.unparse(n.test)]
        assert len(guard) == 1
        guard = guard[0]
        expected = ast.parse('getattr_static(declaring, "clock", None) is not descriptor or descriptor.fget is not getter or getter.__code__ is not getter_code', mode='eval').body
        assert ast.dump(guard.test) == ast.dump(expected)
        assert len(guard.body) == 1 and isinstance(guard.body[0], ast.Raise) and isinstance(guard.body[0].exc, ast.Name) and guard.body[0].exc.id == error
        guards[key] = {'line': guard.lineno, 'end_line': guard.end_lineno, 'AST_sha256': SHA(ast.dump(guard).encode())}
    ctor = [n for n in bind.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == '_InstallationOwner']
    assert len(ctor) == 1 and guards['bind']['end_line'] < ctor[0].lineno
    check_sources = [n for n in check.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == '_check_global_sources']
    assert len(check_sources) == 1 and check_sources[0].lineno < guards['History']['line']
    # Preserve all original44 outer test bodies/parameters representing150 cases, not a broad function census.
    old_selectors = load(OLD / 'SELECTORS.json', oldcp['selectors_sha256'])
    preservation = {}
    old_function_total = old_cases_total = 0
    for name, rows in old_selectors['new_files'].items():
        old_module = ast.parse((OLD / 'SOURCE' / name).read_text(encoding='utf-8'))
        new_module = tests if name == tn else ast.parse(composed[name].decode('utf-8'))
        for row in rows:
            fname = row['selector'].split('::')[1]
            old_node, new_node = function(old_module, fname), function(new_module, fname)
            assert ast.dump(old_node) == ast.dump(new_node)
            preservation[row['selector']] = {'cases': row['cases'], 'body_parameters_oracles_AST_exact': True, 'AST_sha256': SHA(ast.dump(old_node).encode())}
            old_function_total += 1
            old_cases_total += row['cases']
    assert (old_function_total, old_cases_total) == (44, 150)
    new_selectors = load(C / 'SELECTORS.json', cp['selectors_sha256'])
    assert len(new_selectors['new_clock_only']) == 2 and sum(r['cases'] for r in new_selectors['new_clock_only']) == 4
    controls = {}
    for row in new_selectors['new_clock_only']:
        name = row['selector'].split('::')[1]
        node = function(tests, name)
        decorators = [d for d in node.decorator_list if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'parametrize']
        assert len(decorators) == 1 and ast.literal_eval(decorators[0].args[0]) == 'replacement'
        assert ast.literal_eval(decorators[0].args[1]) == ['descriptor', 'same_fget_code'] and row['cases'] == 2
        controls[row['selector']] = {'cases': 2, 'literal_values': ['descriptor', 'same_fget_code'], 'AST_sha256': SHA(ast.dump(node).encode()), 'runtime': 'UNRUN'}
    effective_before = {name: SHA((R / name).read_bytes()) for name in proof['effective_plan']}
    assert effective_before == proof['effective_plan']
    after = {name: SHA((C / 'SOURCE' / name).read_bytes()) if name in cp['sources3'] else SHA((OLD / 'SOURCE' / name).read_bytes()) for name in before}
    assert after == before and git('ls-tree', '-r', '-z', H) == metadata
    effective_after = {name: SHA((R / name).read_bytes()) for name in proof['effective_plan']}
    assert effective_after == effective_before
    result = {'utc': datetime.now(timezone.utc).isoformat(), 'reviewer': '/root/p6_gate_orchestrator independent finding author, non-source-author',
        'status': 'CLOSED1_OPEN0_CLOCK_ORIGIN_DELTA_SOURCE_ONLY', 'head': H, 'tree': T, 'tracked_count': 2546,
        'checkpoint_sha256': SHA((C / 'CHECKPOINT.json').read_bytes()), 'source_commit_sha256': SHA((C / 'SOURCE_COMMIT.json').read_bytes()),
        'closes_finding': {'id': 'VERSION_FACTORY_01_CLOCK_DECLARING_ORIGIN', 'original_review_sha256': SHA(original_review.read_bytes()),
            'disposition': 'CLOSED_SOURCE_ONLY', 'reason': 'Original declaring EOF retains exact descriptor/fget/native code object, origin tuple is pinned by original namespace; binder and History static guards compare those originals before any targeted getter evaluation. No late recapture or returned-Clock-only proof.'},
        'source3_before': {name: oldcp['sources29'][name] for name in cp['sources3']}, 'source3_after': cp['sources3'],
        'all_source29_before_after_exact': after, 'other26_bytefixed': other, 'Runtime_py_MF322_Root_Homes_ABI_unchanged': True,
        'bounded_source_inverse_proofs': inverse_proofs, 'guard_order': guards,
        'old44functions150cases_body_parameters_oracles_AST_exact': preservation,
        'new_causal_controls': controls,
        'manual_control_assessment': 'Original binder-entry profile applies each donor after genuine factory prerequisites, before first native bind/getter. It observes actual foreign-code/native-bind/native-snapshot/Journal-append calls, requires zero effects plus no owner/session/pending/outbox and closed journal, then genuine restored factory. Post-bind donors use actual owner.check, preserve original journal/active acceptance before restoration, require zero calls/effects and actual restored healthy owner. Donor returns the same original Clock. No parser/owner/Clock substitution or test-literal passed flags.',
        'declaring_capture_and_no_value_recapture': 'vars(original class) at declaring EOF retains property without getter execution; History imports the same origin tuple after checking its original namespace binding. First bind rejects before owner construction/Runtime bind; later _sample validates History before installed_snapshot(self.clock).',
        'reused_static3_sha256': cp['static3']['sha256'], 'static_checks_rerun_by_reviewer': False,
        'all_new_case_census': {'functions': 46, 'cases': 154, 'old150': 'UNRUN', 'new4': 'UNRUN'},
        'old_PG68_and_all28_static': 'Retained old72f evidence only, not current3d0/runtime acceptance. Parent must qualify current source before actual runs.',
        'old_cold_census_refusal': 'Retained historical UNQUALIFIED; this bounded exact3 inverse and44 original test-body comparison do not relabel the refused all-function census.',
        'old_parent_semantic_record_review': 'Reusable only on unchanged portions; this receipt concerns exact Clock delta, not independent re-review of all lifecycle/parser/record semantics.',
        'runtime_tests_codeimports_native_router_gates_source_Git_HF_edits': 'NONE', 'new_source_findings': [],
        'effective_plan_before': effective_before, 'effective_plan_after': effective_after, 'native_reader8_cohort_fullphase_release_deploy': 'OPEN/UNQUALIFIED; realaccounts BLOCKED P7P8',
        'protected_bootstrap': 'Git metadata only, protected name absent; no stat/read/hash', 'git_read_process_results': READS}
    OUT.write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + '\n').encode())
    print(json.dumps({'review_sha256': SHA(OUT.read_bytes()), 'status': result['status'], 'head': H, 'tree': T, 'count': 2546,
                      'old_functions_cases_held': [44, 150], 'new_clock_cases': 4, 'other_paths_fixed': 26, 'runtime': 'UNRUN'}))
except BaseException as exc:
    failure = OUT.with_name('CLOCK_ORIGIN_DELTA_REVIEW_PREPARATION_REFUSAL.json')
    assert not failure.exists()
    failure.write_bytes((json.dumps({'type': type(exc).__name__, 'message': str(exc), 'status': 'STOP_READ_ONLY_NO_SOURCE_OR_RUNTIME_ACTION', 'git_read_process_results': READS}, indent=2) + '\n').encode())
    raise
