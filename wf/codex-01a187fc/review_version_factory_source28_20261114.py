"""Independent read-only factory/native-lifecycle VERSION review on exact frozen source."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess
import tomllib

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
V = B / 'version-runtime-next-v1'
C = V / 'author-v1/checkpoint-004-source28-frozen'
OUT = V / 'integrated-review-v1/FACTORY_NATIVE_SOURCE28_REVIEW.json'
H = '72f4985dd6407086e76069b5bfa096630cccd2ba'
T = '75b1d4a85dd8ec15c05d8a49c91eb0d279887e9c'
BASE = '0ab339ba4d9a53ee76cf169a3335ffa4a4b1c120'
PROTECTED = 'deploy/router/bootstrap.toml'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
READS = []
assert not OUT.exists()


def git(*args):
    command = ['git', '-c', 'core.fsmonitor=false', *args]
    proc = subprocess.Popen(command, cwd=R, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw, err = proc.communicate()
    READS.append({'command': command, 'pid': proc.pid, 'exit': proc.returncode, 'stdout_sha256': SHA(raw), 'stderr_sha256': SHA(err)})
    assert proc.returncode == 0, args
    return raw


def blob(name, head=H):
    assert name != PROTECTED and not name.startswith('/') and '..' not in name.split('/')
    return git('show', head + ':' + name)


def load(path, expected=None):
    raw = path.read_bytes()
    assert expected is None or SHA(raw) == expected, path
    return json.loads(raw)


def functions(node, prefix=''):
    result = {}
    for child in node.body:
        if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            name = prefix + child.name
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                result[name] = child
            result.update(functions(child, name + '.'))
    return result


def dump(node):
    return ast.dump(node, include_attributes=False)


try:
    cp = load(C / 'CHECKPOINT.json', '16e4fbbcd20f63c532821d1a03cd06eb5cecdcfe82bb1b996f3653a9195613a1')
    commit = load(C / 'SOURCE_COMMIT.json', '18d12f47454979437899919853e5d9f92b6a8fa8816f098f68ba409aace76c01')
    assert commit['head'] == H and commit['tree'] == T and commit['tracked_count'] == 2546 and commit['source29'] == cp['sources29']
    assert git('rev-parse', H + '^{tree}').decode().strip() == T
    inventory_before = git('ls-tree', '-r', '-z', H)
    names = [r.split(b'\t', 1)[1].decode() for r in inventory_before.split(b'\0') if r]
    assert len(names) == 2546 and PROTECTED not in names
    frozen = {name: (C / 'SOURCE' / name).read_bytes() for name in cp['sources29']}
    pins_before = {name: SHA(raw) for name, raw in frozen.items()}
    assert pins_before == cp['sources29'] == {name: SHA(blob(name)) for name in cp['sources29']}
    proof = load(C / 'SOURCE_PROOF.json', cp['source_proof_sha256'])
    proof_rows = {row['path']: row for row in proof['scope29']}
    assert len(frozen) == 29 and len(cp['changed28']) == 28 and proof['query_bytefixed'] is True
    query = 'src/trader/sys/service/brain_status_query.py'
    assert blob(query, BASE) == frozen[query]
    parsed = {name: ast.parse(raw.decode('utf-8'), filename=name) for name, raw in frozen.items() if name.endswith('.py')}
    old_preservation = {}
    for name in ['src/trader/sys/service/brain.py', 'src/trader/agent/brain/runtime.py', 'src/trader/sys/service/server.py']:
        oldraw = blob(name, BASE)
        assert SHA(oldraw) == proof_rows[name]['before']
        old = functions(ast.parse(oldraw.decode('utf-8')))
        new = functions(parsed[name])
        removed = sorted(set(old) - set(new))
        changed = sorted(key for key in old.keys() & new.keys() if dump(old[key]) != dump(new[key]))
        assert not removed and changed == sorted(proof_rows[name]['only_changed_old_function_AST']), (name, removed, changed)
        assert len(old) == proof_rows[name]['old_functions']
        old_preservation[name] = {'old_function_count': len(old), 'unchanged': len(old) - len(changed), 'changed_exact_declared': changed,
                                  'removed': removed, 'base_sha256': SHA(oldraw), 'frozen_sha256': SHA(frozen[name])}
    old_tests_name = 'tests/unit/service/test_brain_current_status.py'
    old_tests = functions(ast.parse(blob(old_tests_name, BASE).decode('utf-8')))
    new_tests = functions(parsed[old_tests_name])
    original_test_names = [n for n in old_tests if n.startswith('test_')]
    assert len(original_test_names) == 32 and all(dump(old_tests[n]) == dump(new_tests[n]) for n in original_test_names)
    # Independent exact MF322 semantic, row-order and byte inverse checks.
    mf_name = 'src/trader_safebox/data/MANIFEST.toml'
    mf_before_raw, mf_after_raw = blob(mf_name, BASE), frozen[mf_name]
    mf_before, mf_after = (tomllib.loads(raw.decode('utf-8')) for raw in [mf_before_raw, mf_after_raw])
    assert len(mf_before['file']) == 321 and len(mf_after['file']) == 322
    assert {k: v for k, v in mf_before.items() if k != 'file'} == {k: v for k, v in mf_after.items() if k != 'file'}
    old_rows = {r['path']: r for r in mf_before['file']}
    new_rows = {r['path']: r for r in mf_after['file']}
    new_test = 'tests/safebox/attestd/test_current_status_version.py'
    assert set(new_rows) - set(old_rows) == {new_test} and not set(old_rows) - set(new_rows)
    assert [r['path'] for r in mf_after['file'] if r['path'] != new_test] == [r['path'] for r in mf_before['file']]
    hash_paths = {'src/trader_safebox/attestd/accounts.py', 'src/trader_safebox/attestd/status_protocol.py'}
    for path, row in old_rows.items():
        adjusted = dict(new_rows[path])
        if path in hash_paths:
            assert row['kind'] == adjusted['kind'] == 'FILE'
            adjusted['sha256'] = row['sha256']
        assert adjusted == row, path
    assert new_rows[new_test]['kind'] == 'FILE'
    parts = mf_after_raw.split(b'[[file]]')
    needle = ('path = "' + new_test + '"').encode()
    matching_parts = [part for part in parts[1:] if needle in part]
    assert len(matching_parts) == 1
    appended_row = b'\n[[file]]' + matching_parts[0]
    assert mf_after_raw.endswith(appended_row)  # Actual new row is the final append, including its one separator LF.
    inverse_mf = mf_after_raw[:-len(appended_row)]
    for path in hash_paths:
        old, new = old_rows[path]['sha256'].encode(), new_rows[path]['sha256'].encode()
        assert inverse_mf.count(new) == 1
        inverse_mf = inverse_mf.replace(new, old)
    assert inverse_mf == mf_before_raw
    mf_observed = {}
    for row in mf_after['file']:
        assert row['path'] != PROTECTED
        observed = SHA(frozen[row['path']]) if row['path'] in frozen else SHA(blob(row['path']))
        assert observed == row['sha256'], row['path']
        mf_observed[row['path']] = observed
    old_home = SHA(blob('deploy/router/brain_account_homes.py', BASE))
    new_home = pins_before['deploy/router/brain_account_homes.py']
    old_policy = SHA(blob('deploy/router/brain_root_policy.py', BASE))
    new_policy = pins_before['deploy/router/brain_root_policy.py']
    pin_inverse = {}
    for name in ['deploy/router/brain_root_policy.py', 'tests/unit/deploy/test_brain_clock_daemon_relay.py',
                 'tests/unit/deploy/test_brain_status_cancel_native.py', 'tests/unit/deploy/test_image_context.py', 'src/trader/sys/service/server.py']:
        oldraw, newraw = blob(name, BASE), frozen[name]
        inverse = newraw.replace(new_home.encode(), old_home.encode()).replace(new_policy.encode(), old_policy.encode())
        assert inverse == oldraw, name
        pin_inverse[name] = {'before_sha256': SHA(oldraw), 'after_sha256': SHA(newraw), 'only_exact_home_policy_identity_literals': True}
    old_inputs = proof['old_package_grant_config_inputs']
    assert all(SHA(blob(name)) == pin == SHA(blob(name, BASE)) for name, pin in old_inputs.items())
    effective = {name: SHA((R / name).read_bytes()) if name.startswith('.cache/') else SHA(blob(name)) for name in proof['effective_plan']}
    assert effective == proof['effective_plan']
    brain = functions(parsed['src/trader/sys/service/brain.py'])
    runtime = functions(parsed['src/trader/agent/brain/runtime.py'])
    history = functions(parsed['src/trader/sys/service/brain_installation_history.py'])
    server = functions(parsed['src/trader/sys/service/server.py'])
    clock = brain['_InstallationOwner.clock']
    assert len(clock.decorator_list) == 1 and isinstance(clock.decorator_list[0], ast.Name) and clock.decorator_list[0].id == 'property'
    declarations = next(n for n in parsed['src/trader/sys/service/brain.py'].body if isinstance(n, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == '_INSTALLATION_DEFINITIONS' for t in n.targets))
    gen = declarations.value.args[0]
    assert isinstance(gen, ast.GeneratorExp)
    declared_groups = {ast.unparse(pair.elts[0]): ast.literal_eval(pair.elts[1]) for pair in gen.generators[0].iter.elts}
    assert 'clock' not in declared_groups['_InstallationOwner']
    bind = brain['_bind_installation_owner']
    last_guard = max(n.end_lineno for n in bind.body if isinstance(n, ast.For))
    runtime_clock = [n for n in ast.walk(runtime['BrainRuntime._bind_installation']) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'owner' and n.attr == 'clock']
    sampled_clock = [n for n in ast.walk(brain['_InstallationOwner._sample']) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'self' and n.attr == 'clock']
    assert len(runtime_clock) == len(sampled_clock) == 1
    # New eager import edges are acyclic; deferred private owner imports remain function-local.
    graph_names = ['src/trader/sys/service/brain.py', 'src/trader/agent/brain/runtime.py', 'src/trader/sys/service/server.py',
                   'src/trader/sys/service/brain_installation_history.py', 'src/trader/sys/service/brain_current_status.py',
                   'src/trader/sys/service/brain_status_current.py', 'src/trader/sys/service/brain_account_context.py']
    modules = {name[4:-3].replace('/', '.'): name for name in graph_names}
    graph = {}
    for module, name in modules.items():
        graph[module] = sorted({n.module for n in parsed[name].body if isinstance(n, ast.ImportFrom) and n.module in modules})
    def visit(module, path):
        assert module not in path, [*path, module]
        for target in graph[module]:
            visit(target, [*path, module])
    for module in graph:
        visit(module, [])
    local_brain_imports = [n.lineno for n in ast.walk(history['NativeHistory.__init__']) if isinstance(n, ast.ImportFrom) and n.module == 'trader.sys.service.brain']
    assert local_brain_imports
    # Pin the meaningful genuine controls without executing any callback, collection or import.
    controls = {}
    for name in ['tests/unit/service/test_brain_installation_history.py', 'tests/unit/service/test_brain_current_status_version.py']:
        controls[name] = {key: {'line': node.lineno, 'AST_sha256': SHA(dump(node).encode())}
                          for key, node in functions(parsed[name]).items() if key.startswith('test_')}
    finding = {'id': 'VERSION_FACTORY_01_CLOCK_DECLARING_ORIGIN', 'severity': 'HIGH', 'status': 'OPEN_SOURCE_ONLY',
        'path': 'src/trader/sys/service/brain.py', 'line': clock.lineno,
        'cause': 'The actual _InstallationOwner.clock property descriptor/fget/code has no declaring-origin retention/check before its first consumed getter. Retaining the same owner class and the returned original Clock does not authenticate that getter.',
        'exact_source_pins': {name: pins_before[name] for name in ['src/trader/sys/service/brain.py', 'src/trader/agent/brain/runtime.py', 'src/trader/sys/service/brain_installation_history.py']},
        'last_declaring_guards_before_bind': {'path': 'src/trader/sys/service/brain.py', 'binder_start': bind.lineno, 'last_guard_end': last_guard,
                                             'retained_owner_method_names': list(declared_groups['_InstallationOwner']), 'clock_property_absent': True},
        'first_consumption': {'path': 'src/trader/agent/brain/runtime.py', 'line': runtime_clock[0].lineno,
                              'order': '_bind_installation_owner checks existing tuples, constructs owner, invokes runtime._bind_installation; owner.clock executes before the owner is installed and before NativeHistory construction/check_binding.'},
        'later_consumption': {'path': 'src/trader/sys/service/brain.py', 'line': sampled_clock[0].lineno,
                              'order': '_sample calls _history_owner/check_binding, then installed_snapshot(self.clock). History merges the same method tuples and still has no descriptor/fget/code guard.'},
        'causal_source_counterexample': 'Replace the clock property on the SAME _InstallationOwner class, or only replace that existing fget.__code__, with a getter that records a foreign effect and returns self.runtime.clock unchanged. No listed class/function/method pointer or returned Clock identity need change, so the foreign getter executes before binding/snapshot despite all current retained-origin checks passing.',
        'control_requirements': ['Genuine original factory/native history succeeds with unchanged original Clock and ordinary cleanup.',
            'Before binding, replace the property descriptor with a getter returning the same original Clock: require typed refusal and zero foreign-getter calls before binding/probe/snapshot effects.',
            'Retain descriptor/fget identity but replace fget code: require the same zero-call refusal before binding, then exact restoration/genuine success.',
            'After genuine binding, repeat descriptor and same-fget-code donors before native sample: refuse before foreign getter/native snapshot and retain original debt/accounting.',
            'Keep the existing equal-but-distinct-runtime-Clock control and all original history/HELLO/payload/budget assertions intact.'],
        'runtime_evidence': 'NONE: independent direct source/control-flow inspection only; no donor/helper/test/product execution.',
        'bounded_disposition': 'Root claims a finite declaring property origin guard and genuine causal controls within existing scope; no new owner/Clock authority, arbitrary getter adoption, scanner/gate waiver or all-heap claim.'}
    result = {'utc': datetime.now(timezone.utc).isoformat(), 'reviewer': '/root/p6_gate_orchestrator independent nonauthor',
        'status': 'OPEN1_SOURCE_ONLY_FACTORY_NATIVE_SUBSET_NO_RUNTIME_ACCEPTANCE', 'head': H, 'tree': T, 'tracked_count': 2546,
        'checkpoint_sha256': SHA((C / 'CHECKPOINT.json').read_bytes()), 'source_commit_sha256': SHA((C / 'SOURCE_COMMIT.json').read_bytes()),
        'all_source29_before': pins_before, 'source28_changed_query_held': True,
        'findings': [finding], 'open_source_findings': 1,
        'reviewed_scope': ['factory installation/current-status order', 'Runtime native hold/commit/resume and original hooks',
                          'BrainServer physical retirement/owned task and registry cleanup', 'original HELLO notification-to-VERSION service integration',
                          'related genuine service controls', 'new import-cycle edges', 'MF322/pin companions/effective scope'],
        'not_duplicated_parent_subset': 'Records/History semantic parser and three-ref extraction, source capsules except the shared factory clock edge, consumer/publisher/producer and native six purpose semantics remain Root review.',
        'confirmed_lifecycle_order': {
            'factory': 'Original recover_logins then recover_statuses; retain same runtime/publisher/invocation owners; bind NativeHistory before CurrentStatusOwner; recover/bind native AccountOperationOwner before installation.initialize; all precede task/session start.',
            'accepted': 'Runtime _installation_commit retains the hold and waiting state; NativeHistory.accept requires original native owner, same candidate/current specs and real held/quiescent/retired registries, appends through original BrainJournal and rechecks before active acceptance; only then original sample/resume proceeds.',
            'retired': 'Original runtime pending/status/outbox/send/sign-in delivery and AccountOperationOwner debt must be idle. Server verifies actual channels, writer/task ownership and native peer before retirement, joins original close/cleanup and removes original peer/session/connection registries; History retirement never adopts replayed orphan active state.',
            'unknown_close': 'Refresh exceptions keep admission held and expose no synthetic empty proof. Close retains and joins task/operation, handles cancellation through the same close task, attempts original component cleanup and preserves original primary/secondary errors; unknown/busy retirement leaves no fabricated RETIRED.',
            'HELLO_VERSION': 'Unchanged real listener obtains/rechecks native peer, awaits original installation refresh, attaches exact owned session and echoes HELLO, then calls the original current-status notification. New genuine service control covers one VERSION operation only after actual durable consumption plus ordinary real FD/task cleanup; remains UNRUN.'},
        'independent_original_functions_preservation': old_preservation, 'all32_original_Core_test_AST_exact': True,
        'import_cycle_static_proof': {'eager_changed_module_graph': graph, 'acyclic': True, 'private_brain_owner_import_local_lines': local_brain_imports,
                                     'limit': 'AST import graph only; no product import/native runtime proof. Existing package/config inputs unchanged.'},
        'manifest_proof': {'before_rows': 321, 'after_rows': 322, 'only_existing_FILE_hash_updates': sorted(hash_paths), 'one_new_FILE': new_test,
                           'old_row_order_all_other_fields_tables_locks_exact': True, 'whole_byte_inverse_exact': True, 'all322_Git_source_hashes_exact': mf_observed},
        'identity_pin_companions': pin_inverse, 'old_package_grant_config_inputs_held': old_inputs, 'effective_plan_before': effective,
        'genuine_control_AST_pins': controls, 'source_declared_new_tests': {'functions': 44, 'literal_cases': 150, 'runtime': 'ALL_UNRUN'},
        'runtime_tests_product_imports_gates_router_source_Git_HF_mutation': 'NONE',
        'protected_bootstrap': 'Git name/mode/OID inventory only; protected path absent. Never stat/read/hash.',
        'phase_native_cohort_installed_reader8_release_deploy_acceptance': 'OPEN/UNQUALIFIED; real accounts BLOCKED P7P8'}
    result['all_source29_after'] = {name: SHA((C / 'SOURCE' / name).read_bytes()) for name in pins_before}
    assert result['all_source29_after'] == pins_before
    result['effective_plan_after'] = {name: SHA((R / name).read_bytes()) if name.startswith('.cache/') else SHA(blob(name)) for name in effective}
    assert result['effective_plan_after'] == effective
    assert git('ls-tree', '-r', '-z', H) == inventory_before
    result['git_read_process_results'] = READS
    OUT.write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + '\n').encode())
    print(json.dumps({'review_sha256': SHA(OUT.read_bytes()), 'status': result['status'], 'head': H, 'tree': T, 'count': 2546,
                      'findings': [finding['id']], 'clock_property_line': clock.lineno, 'first_getter_line': runtime_clock[0].lineno,
                      'MF_rows': 322, 'source29_before_after_held': True}))
except BaseException as exc:
    failure = OUT.with_name('FACTORY_NATIVE_SOURCE28_REVIEW_PREPARATION_REFUSAL.json')
    assert not failure.exists()
    failure.write_bytes((json.dumps({'type': type(exc).__name__, 'message': str(exc), 'status': 'READ_ONLY_REVIEW_STOPPED_NO_SOURCE_OR_RUNTIME_ACTION', 'git_read_process_results': READS}, indent=2) + '\n').encode())
    raise
