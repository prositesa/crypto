"""Sealed native R12 development provisioning. Execute only after explicit root release."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-INDEP-BASELINE'
SOURCE = ARCHIVE / 'source'
PREP = HERE / 'preparation'
BOOT = PREP / 'bootstrap.public.toml'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
HEAD = '59ac6ae2515365fbd17cb19191cd3c356742e8d4'
MANIFEST_SHA = '734ca39ea3440ba233c93efc56ed031593c0514b081596baf92f2dd8f8660d86'
BOOT_SHA = '646dfc6711285bf281581481cbd54f0bc961ed75ebd03bdc771f5561a4c6ae19'
CLI = {
    'limits': ('python', '-m', 'trader.admin.ctl', 'risk', 'limits'),
    'check': ('python', '-m', 'trader.admin.ctl', 'risk', 'check', '--intent', 'tests/integration/risk/data/intent_btc_long.json'),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path):
    return {'path': str(path), 'sha256': sha(path.read_bytes())}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open('xb') as stream:
        stream.write((json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))


def load_gate():
    path = SOURCE / 'scripts/linux_gate.py'
    spec = importlib.util.spec_from_file_location('r12_immutable_normal_gate', path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def manifest():
    assert pin(ARCHIVE / 'manifest.json')['sha256'] == MANIFEST_SHA
    document = read(ARCHIVE / 'manifest.json')
    assert document['head'] == HEAD and len(document['files']) == 1275
    assert sha((ARCHIVE / 'source.zip').read_bytes()) == document['archive_sha256']
    assert pin(BOOT)['sha256'] == BOOT_SHA
    return document


def inventory(gate):
    found = {}
    for directory, folders, files in SOURCE.walk():
        folders[:] = sorted(set(folders) - gate.PRUNED_DIRECTORIES)
        for name in sorted(files):
            path = directory / name
            assert path.is_file() and not path.is_symlink()
            found[path.relative_to(SOURCE).as_posix()] = sha(path.read_bytes())
    return found


def spec_for(gate, which):
    mounts = [gate.source_mount(SOURCE), gate.Mount(target=gate.SCRATCH)]
    if which == 'check':
        mounts.append(gate.Mount(target='/etc/trader/bootstrap.toml', source=str(BOOT), kind='bind', readonly=True))
    return gate.ContainerSpec(
        image=IMAGE,
        command=gate.inner_command('run', rest=CLI[which]),
        network=which == 'check',
        mounts=tuple(mounts),
        labels=gate._labels('P4-R12-PUBLIC-' + which.upper() + '-59AC', 'run'),
    )


def describe(gate, which):
    selected = spec_for(gate, which)
    description = {
        'actual_cli_argv': CLI[which], 'native_inner_command': selected.command,
        'image': selected.image, 'platform': selected.platform, 'network': selected.network,
        'user': selected.user, 'memory': gate.MEMORY_LIMIT, 'slots': gate.SLOT_COUNT,
        'timeout_s': gate.PYTEST_TIMEOUT_S,
        'mounts': [{'target': item.target, 'source': item.source, 'kind': item.kind, 'readonly': item.readonly} for item in selected.mounts],
        'create_argv_template': gate.create_args(selected, 'trader-linux-slot-PREPARE-ONLY'),
        'child_context': {'cwd': gate.WORK, 'environment': gate.child_environment(gate.TOOLS_ENVIRONMENT), 'install': gate.INSTALL_COMMAND},
    }
    return json.loads(json.dumps(description))


def prepare():
    document = manifest()
    gate = load_gate()
    actual = inventory(gate)
    assert actual == document['files']
    assert gate.CONTAINER_USER == '1000:1000' and gate.MEMORY_LIMIT == '4g' and gate.SLOT_COUNT == 6
    validation = read(PREP / 'bootstrap-validation.json')
    assert validation['bootstrap_sha256'] == BOOT_SHA
    rels = [
        'scripts/linux_gate.py', 'bootstrap.example.toml', 'tests/unit/config/support.py',
        'src/trader/config/bootstrap.py', 'src/trader/config/settings.py',
        'src/trader/admin/ctl/__main__.py', 'src/trader/admin/ctl/risk.py',
        'src/trader/admin/ctl/risk_wiring.py', 'src/trader/admin/ctl/risk_render.py',
        'src/trader/admin/ctl/virtual_account.py', 'src/trader/admin/ctl/clock_service.py',
        'src/trader/admin/ctl/public_settings.py', 'src/trader/risk/memory_store.py',
        'src/trader/adapters/binance/budget.py', 'tests/integration/risk/data/intent_btc_long.json',
    ]
    plan = {
        'status': 'R12_NATIVE_PUBLIC_ENVIRONMENT_SEALED_NOT_EXECUTED',
        'source_head': HEAD, 'source_manifest': pin(ARCHIVE / 'manifest.json'),
        'archive_sha256': document['archive_sha256'], 'source_files': len(actual),
        'bootstrap': pin(BOOT), 'actual_parser_default_settings_validation': pin(PREP / 'bootstrap-validation.json'),
        'source_module_file_pins': {rel: document['files'][rel] for rel in rels},
        'commands': {which: describe(gate, which) for which in CLI},
        'bootstrap_authority': 'Tracked example is an explicitly INVALID skeleton. The complete public file uses the exact nonpath defaults of tracked tests/unit/config/support.py::bootstrap_text and only moves its four sibling directories into disposable /scratch. It has no limit, secret, credential or trading setting.',
        'persistence': 'public_resources loads bootstrap; build_settings validates text/registry/paths only. Native virtual-account/clock composition uses MemoryRiskRepository and MarketHub memory stores, not SQLite/database files. No configured directories need to be populated for this route. The four configured paths stay in the existing anonymous scratch volume if native code later needs them.',
        'outer_gate_provisioning_delta': 'CLI/rest and native inner command/source snapshot/offline install/platform/image/user/memory/slots/timeout are normal existing gate APIs. Check adds exactly one read-only bootstrap file bind unavailable in the outer linux_gate run parser. Limits uses original two mounts with network disabled (it is a purely local route). Do not claim byte-equivalence to the unprovisioned outer CLI.',
        'module_origin_limit': 'The exact unwrapped python -m command exports no child sys.modules. Actual source/module FILE pins and normal editable snapshot/install context are recorded before/after; in-process loaded-module origins are NOT fabricated. No runpy/sitecustomize/monkeypatch/observability wrapper is used.',
        'measurement': 'Native report prints FUTURES pool own_in_window, a rolling60s metric. Record exact printed value and native command/host-monotonic durations; cumulative whole-run <40 is only supported when a fresh budget run is definitely shorter than60s. Otherwise leave cumulative obligation unknown/open.',
        'exit_semantics': 'Keep actual steps.run.exit. A legitimate unverifiable3 remains3, and native gate wrapper/container may be RED/nonzero for it by design. Never rewrite the gate or declare the financial phase green on an allowed smoke refusal.',
        'root_release': 'Root authorized actual keyless commands after this seal; no additional user permission needed. Agent-run command is not user-personal phase acceptance.',
        'native_or_network_runs_during_prepare': 0, 'tracked_source_gate_router_or_credential_changes': 0,
        'runner': pin(Path(__file__)),
    }
    target = PREP / 'launch-plan-v2.json'
    save(target, plan)
    print(json.dumps({'status': plan['status'], 'plan': pin(target), 'runner': plan['runner'], 'bootstrap': plan['bootstrap']}))


def execute(which):
    plan_path = PREP / 'launch-plan-v2.json'
    plan = read(plan_path)
    assert plan['runner']['sha256'] == sha(Path(__file__).read_bytes())
    document = manifest()
    gate = load_gate()
    assert describe(gate, which) == plan['commands'][which]
    run = HERE / 'runs' / which
    run.mkdir(parents=True, exist_ok=False)
    before = inventory(gate)
    assert before == document['files']
    save(run / 'source-before.json', {'manifest': MANIFEST_SHA, 'files': before})
    inspected = subprocess.run(['docker', 'image', 'inspect', IMAGE], capture_output=True, text=True, encoding='utf-8', check=False, timeout=30)
    images = json.loads(inspected.stdout) if inspected.returncode == 0 else []
    assert len(images) == 1 and images[0]['Id'] == IMAGE and images[0]['Os'] == 'linux' and images[0]['Architecture'] == 'amd64'
    save(run / 'launch.json', {'sealed_plan': pin(plan_path), 'selected': describe(gate, which), 'actual_image': {key: images[0].get(key) for key in ('Id', 'Os', 'Architecture', 'RepoDigests')}, 'actual_source_files': len(before), 'runner': pin(Path(__file__))})
    start = time.monotonic_ns()
    outcome, error = None, None
    try:
        outcome = gate.run_container(spec_for(gate, which), run / 'raw.log', gate.PYTEST_TIMEOUT_S, echo=True)
    except BaseException as failure:
        error = type(failure).__name__ + ': ' + str(failure)
    elapsed = time.monotonic_ns() - start
    after = inventory(gate)
    save(run / 'source-after.json', {'manifest': MANIFEST_SHA, 'files': after})
    assert before == after == document['files']
    inner = None if outcome is None else outcome.result
    step = {} if inner is None else inner.get('steps', {}).get('run', {})
    raw = (run / 'raw.log').read_bytes() if (run / 'raw.log').is_file() else b''
    weights = re.findall(r'^request weight used: ([0-9]+)\s*$', raw.decode('utf-8', errors='replace'), re.MULTILINE)
    own = int(weights[0]) if len(weights) == 1 else None
    total_supported = own is not None and elapsed < 60_000_000_000
    receipt = {
        'status': 'ACTUAL_NATIVE_CLI_TERMINAL' if outcome is not None else 'NATIVE_LAUNCH_INFRA', 'command': CLI[which],
        'source_head': HEAD, 'source_manifest_sha256': MANIFEST_SHA, 'source_files_unchanged': before == after,
        'source_before': pin(run / 'source-before.json'), 'source_after': pin(run / 'source-after.json'),
        'bootstrap_unchanged_sha256': pin(BOOT)['sha256'], 'sealed_plan': pin(plan_path),
        'source_module_file_pin_provenance': 'Full immutable source files before/after + native gate snapshot/install. Exact CLI is unwrapped; actual child sys.modules was not exported.',
        'container': None if outcome is None else outcome.name, 'container_exit': None if outcome is None else outcome.exit_code,
        'timed_out': None if outcome is None else outcome.timed_out, 'error': error,
        'native_gate_result': inner, 'actual_cli_exit': step.get('exit'), 'native_cli_seconds_rounded': step.get('seconds'),
        'host_unrounded_monotonic_elapsed_ns_including_slot_wait_setup_install': elapsed,
        'raw_log': pin(run / 'raw.log') if (run / 'raw.log').is_file() else None,
        'entire_raw_log_is_ASCII': all(value < 128 for value in raw),
        'printed_own_in_window': own, 'printed_weight_matches': weights,
        'metric_scope': 'Actual native FUTURES WeightBudget own_in_window rolling60s, no donated weight or native instrumentation.',
        'whole_run_cumulative_own_weight_supported_by_host_elapsed_upper_bound': total_supported,
        'whole_run_below40_supported': (own < 40) if total_supported else None,
        'no_weight_printed_is_unknown_not_zero': own is None,
        'limits_route_is_local_no_budget_instantiated': which == 'limits',
        'agent_ran_actual_command': True, 'user_personally_ran_or_accepted_phase': False,
        'source_gate_defaults_limits_router_or_resource_monkeypatches': 0, 'phase4_acceptance': False,
    }
    target = run / 'result.json'
    save(target, receipt)
    print(json.dumps({'status': receipt['status'], 'result': pin(target), 'actual_cli_exit': receipt['actual_cli_exit'], 'container_exit': receipt['container_exit'], 'own_in_window': own, 'whole_run_below40_supported': receipt['whole_run_below40_supported'], 'source_files_unchanged': True}))
    return step.get('exit') if type(step.get('exit')) is int else 4


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare', action='store_true')
    group.add_argument('--execute', choices=tuple(CLI))
    args = parser.parse_args()
    if args.prepare:
        prepare()
    else:
        raise SystemExit(execute(args.execute))
