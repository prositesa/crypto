"""Exactly one original cold command, observed; no acceptance from this run."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

SOURCE = Path('/work')
OUTPUT = Path('/cold-risk-output')
PLAN = Path('/cold-risk-probe/plan.json')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(name, value):
    path = OUTPUT / name
    with path.open('x', encoding='utf-8') as handle:
        handle.write(json.dumps(value, sort_keys=True, indent=2) + '\n')


def inventory():
    result = {}
    for path in sorted(SOURCE.rglob('*')):
        if path.is_symlink():
            raise RuntimeError('private source symlink unsupported')
        if path.is_file():
            result[path.relative_to(SOURCE).as_posix()] = digest(path)
    return result


def original_script(source):
    tree = ast.parse(source.read_text(encoding='utf-8'))
    found = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == 'test_actual_public_risk_check_loads_no_credentials_in_a_cold_interpreter':
            for child in ast.walk(node):
                if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == '_runtime_probe':
                    found.append(ast.literal_eval(child.args[0]))
    assert len(found) == 1
    return found[0]


def main():
    sys.dont_write_bytecode = True
    assert os.geteuid() == os.getegid() == 1000
    plan = json.loads(PLAN.read_text(encoding='utf-8'))
    assert plan['schema'] == 'p6-cold-risk-observer-one-v1'
    assert digest(__file__) == plan['probe_sha256']
    assert digest('/cold-risk-probe/observer.py') == plan['observer_sha256']
    before = inventory()
    save('private-before.json', before)
    assert all(before.get(p) == h for p, h in plan['source_files'].items())
    primary = SOURCE / 'tests/architecture/test_ctl_risk_scope.py'
    script = original_script(primary)
    assert script == plan['original_script']
    assert hashlib.sha256(script.encode()).hexdigest() == plan['original_script_sha256']
    lines = script.splitlines(keepends=True)
    imports = [i for i, line in enumerate(lines) if line.startswith('from tests.unit.ctl.risk_support import ')]
    assert len(imports) == 1
    split = imports[0] + 1
    # This is the same -I script wrapper and original command/assertions. The
    # bytecode flag affects generated files only; no product value is replaced.
    prefix = (
        'import json, sys\n'
        'sys.dont_write_bytecode = True\n'
        "sys.path[:0] = ['/work/src', '/work']\n"
        'result_code = 0\n'
        + ''.join(lines[:split])
        + "from runpy import run_path as _diag_run_path\n"
        + "_diag_hook = _diag_run_path('/cold-risk-probe/observer.py')\n"
        + "_diag_plan = json.loads(open('/cold-risk-probe/plan.json',encoding='utf-8').read())\n"
        + "_diag_restore = _diag_hook['install']('/cold-risk-output', _diag_plan)\n"
        + 'try:\n'
    )
    child = prefix + textwrap.indent(''.join(lines[split:]), '    ')
    child += "finally:\n    _diag_restore()\n"
    child += "print('CTL_RISK_CLOSURE=' + json.dumps([result_code, sorted(sys.modules)]))\n"
    child_path = OUTPUT / 'executed-child.py'
    with child_path.open('x', encoding='utf-8') as handle:
        handle.write(child)
    # Reproduce the original architecture preflight's LEG A environment. The
    # official gate run mode itself prepares/installs with its original B profile.
    environment = dict(plan['cold_environment'])
    command = [sys.executable, '-I', '-c', child]
    save('cold-selection.json', {
        'command': command, 'timeout_s': 60, 'stdin': 'DEVNULL',
        'environment': environment, 'original_script_sha256': plan['original_script_sha256'],
        'original_script': script, 'executed_child_sha256': digest(child_path),
        'uid': os.geteuid(), 'gid': os.getegid(), 'groups': os.getgroups(),
        'diagnostic_only': True, 'official_gate_accepted': False,
        'observer_loaded_after_original_risk_support_import': True,
        'bytecode_output_disabled_only_to_preserve_private_inventory': True,
    })
    timed_out = False
    native_code = None
    try:
        with (OUTPUT / 'child.stdout').open('xb') as out, (OUTPUT / 'child.stderr').open('xb') as err:
            try:
                done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                      env=environment, timeout=60, check=False)
                native_code = done.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
    finally:
        after = inventory()
        save('private-after.json', after)
        unchanged = before == after
        save('private-inventory-result.json', {
            'all_post_install_files_before': len(before), 'all_post_install_files_after': len(after),
            'private_inventory_unchanged': unchanged,
            'original_archive_tracked_subset_unchanged': all(after.get(p) == h for p,h in plan['source_files'].items()),
        })
    hook = OUTPUT / 'hook.jsonl'
    events = [json.loads(line) for line in hook.read_text(encoding='utf-8').splitlines()] if hook.exists() else []
    save('hook-events.json', events)
    terminal = [row for row in events if row.get('event') == 'restore']
    originals = [row for row in events if row.get('event') in {'original_exception','original_return'}]
    intact_hook = len(terminal) == 1 and terminal[0]['calls'] >= 1 and all(
        terminal[0].get(k) is True for k in (
            'hook_held_until_restore','original_alias_restored','original_public_method_identity',
            'original_private_producer_identity','source_file_unchanged'
        )
    ) and not terminal[0]['logging_error_classes'] and len(originals) == terminal[0]['calls']
    result = {
        'status': 'DIAGNOSTIC_OBSERVED_ONLY', 'diagnostic_only': True,
        'original_cold_child_returncode': native_code, 'cold_timeout': timed_out,
        'original_failures_remain_immutable': plan['original_failure_raw_sha256'],
        'source_head': plan['head'], 'observer_sha256': plan['observer_sha256'],
        'probe_sha256': plan['probe_sha256'], 'plan_sha256': digest(PLAN),
        'original_script_sha256': plan['original_script_sha256'],
        'hook_trace_intact': bool(intact_hook), 'original_calls_observed': len(originals),
        'private_inventory_unchanged': unchanged,
        'raw': {name: {'sha256':digest(OUTPUT/name), 'bytes':(OUTPUT/name).stat().st_size}
                for name in ('child.stdout','child.stderr')},
        'official_gate_accepted': False, 'runtime_probe_accepted': False,
        'full_PR13_SF1_B6_or_phase_accepted': False, 'autoretry': False,
    }
    save('native-witness.json', result)
    print('COLD-RISK-DIAGNOSTIC ' + json.dumps(result), flush=True)
    if timed_out or not unchanged or not intact_hook:
        return 3
    # Preserve the actual cold command's nonzero status. A zero code remains a
    # diagnostic observation only, and never substitutes for the failed gate.
    return native_code


if __name__ == '__main__':
    raise SystemExit(main())
