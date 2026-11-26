"""One original x86 Gate diagnostic of the changed CACHE Prefix lifecycle."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path
from typing import Any
C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).resolve().parent
CONSUMER = Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p6-critical-executor-01a20b61\\v1\\bbf8-partial-public-resource-r2')
SOURCE = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61')
HEAD = '942cbbdfbf89c096afd2d7f4c6aba212b04dce2f'
LABEL = 'DIAG-P6-PARTIAL-PUBLIC-R2-942C-X86-20261126'
PRODUCTION_PEER = '942cbbdfbf89c096afd2d7f4c6aba212b04dce2f'
CONTROL_PINS: dict[str, str] = {'partial_resource_selfcheck.py': '7e99b42fc67f754a8a1bd162f5441f0bf44bcfe40b6fd002290ae9afb3c268d8', 'native_current_resources.py': '091f873b04db47be02f0ba252a4f4bc3bb6f674f6ac777f3d3a5d255fce4de73', 'control_core.py': '807bfd4754a18777ac3412d2af2acb456d00608c46a4f94fe9ccb2ba5d8d7d84', 'control_probe.py': '7782f75ceafb77632589a27882af8923a6ebec6076888c13b49d23518fd82926', 'current_public_facts.json': '7505e1c3aa69342c8fd05d89dbcf68e8be7b193e10c929a1a4204f403727380d'}
FILES = tuple(CONTROL_PINS)
CONTROL_SOURCE = Path('C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\p6-critical-executor-01a20b61\\v1\\bbf8-partial-public-resource-r2')

def require(ok: object, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)

def execute() -> int:
    if set(CONTROL_PINS) != set(FILES):
        raise RuntimeError('Actual consumer control pins remain UNBOUND')
    spec = importlib.util.spec_from_file_location('p6_witness_control_original_qualify', C / '_wf/claude-85437152/qualify.py')
    if spec is None or spec.loader is None:
        raise RuntimeError('Original qualifying workflow unavailable')
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    original = q.receipt.ident(SOURCE)
    if original['head'] != HEAD or original['status_porcelain']:
        raise RuntimeError('Exact clean incident source required')
    content = {name: ((CONTROL_SOURCE if name == 'partial_resource_selfcheck.py' else CONSUMER) / name).read_bytes() for name in FILES}
    if any((hashlib.sha256(raw).hexdigest() != CONTROL_PINS[name] for name, raw in content.items())):
        raise RuntimeError('Actual final control source changed')
    parent = C / '.cache/integration/frozen'
    frozen = parent / LABEL
    output = A / 'bbf8-partial-public-controls-r2'
    archive_path = C / '.cache/integration/run-logs' / f'{LABEL}.zip'
    if q.receipt.present(frozen) or output.exists() or archive_path.exists():
        raise RuntimeError('Fresh owned control label required; no replay')
    output.mkdir()
    data: dict[str, Any] = {'label': LABEL, 'incident_head': HEAD, 'production_peer_for_shared_helpers_only': PRODUCTION_PEER, 'tested_files': CONTROL_PINS, 'scope': 'WORKFLOW_MECHANICS_DIAGNOSTIC_NOT_QUALIFYING_NO_TARGET_OR_EFFECT', 'created': False, 'owned_frozen_removed': False}
    primary: BaseException | None = None
    secondary: list[BaseException] = []
    before: dict[str, Any] | None = None
    can_remove = False
    code = 3
    try:
        q.receipt.git(C, 'worktree', 'add', '--detach', str(frozen), HEAD)
        data['created'] = True
        fixture = frozen / '.cache/p6-partial-public-r2'
        fixture.mkdir(parents=True)
        for name, raw in content.items():
            (fixture / name).write_bytes(raw)
        before = q.receipt.ident(frozen)
        require(before['head'] == HEAD and before['detached'] and (not before['status_porcelain']), 'Actual detached clean source boundary refused')
        args = ['run', '--label', LABEL, '--', '/opt/venv/bin/python', '-I', '-B', '/src/.cache/p6-partial-public-r2/partial_resource_selfcheck.py']
        q.receipt.write_json(output / 'COMMAND.json', {**data, 'argv': args, 'before': before})
        code, receipt = q.receipt.run_receipted(frozen, LABEL, args, diagnostic=True, expected=before)
        data.update(exit=code, receipt=receipt)
        after = q.receipt.ident(frozen)
        can_remove = receipt['state'] == 'TERMINAL' and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and q.receipt.unchanged(before, after) and (not after['status_porcelain'])
        data['after'] = after
        require(can_remove, 'Actual terminal identity unproven; retain freeze')
    except BaseException as error:
        primary = error
        data['error_type'] = type(error).__name__
    finally:
        try:
            q.receipt.write_json(output / 'RESULT.json', data)
            archive, digest = q.archive_logs(output, frozen, LABEL)
            with zipfile.ZipFile(archive) as saved:
                names = saved.namelist()
                require(saved.testzip() is None and len(names) == len(set(names)), 'Actual archive CRC or unique members refused')
                require(not can_remove or any((name.endswith('/summary.json') for name in names)), 'Original Gate summary absent from archive; preserve freeze')
            data.update(archive=str(archive), archive_sha256=digest, archive_members=len(names))
            if can_remove and before is not None:
                q.cleanup(frozen, parent, SOURCE, before)
                data['owned_frozen_removed'] = not q.receipt.present(frozen)
        except BaseException as error:
            secondary.append(error)
        try:
            q.receipt.write_json(output / 'FINAL.json', data)
        except BaseException as error:
            secondary.append(error)
    if primary is not None:
        if secondary:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup('cache Prefix control preservation', ([prior] if prior else []) + secondary)
        raise primary
    if secondary:
        raise BaseExceptionGroup('cache Prefix control preservation', secondary)
    print(json.dumps(data))
    return code

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    if not parser.parse_args().execute:
        print(json.dumps({'state': 'HOLD_UNBOUND', 'target_operations': 0, 'runtime': 0}))
        return 0
    return execute()
if __name__ == '__main__':
    raise SystemExit(main())
