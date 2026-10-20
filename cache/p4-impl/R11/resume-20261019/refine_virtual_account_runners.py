"""Cache-only finite receipt refinement; never executes a runner or product import."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
HISTORY = HERE / 'virtual-account-runner-preparation' / 'first-candidates'
HISTORY.mkdir(exist_ok=False)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


before = {}
after = {}
for leg in ('windows', 'linux'):
    path = HERE / f'check_virtual_account_{leg}.py'
    raw = path.read_bytes()
    (HISTORY / path.name).write_bytes(raw)
    before[leg] = sha(raw)
    source = raw.decode('utf-8')
    if leg == 'windows':
        source = source.replace(
            'One isolated Windows run of native market component and affected regressions.',
            'One isolated Windows run of flat virtual genesis and affected siblings.',
        )
    else:
        source = source.replace(
            'Focused R11 native market value/control component only; no phase acceptance.',
            'Focused R11 flat virtual genesis and affected siblings; no phase acceptance.',
        ).replace(
            "LABEL = 'crypto.p4.clock-hooks-import-recheck.owner'",
            "LABEL = 'crypto.p4.virtual-account.owner'",
        )
        old = """    if result['exit'] != 0:
        raise RuntimeError('owned container cleanup failed')
    return result
"""
        new = """    if result['exit'] != 0 or str(result['stdout']).strip() != container:
        raise RuntimeError('owned container cleanup failed or returned a different ID')
    # These checks describe completed execution; they never prevent owned cleanup
    # of a still-running timed-out process.
    request = json.loads((folder / 'request.json').read_bytes())
    image = json.loads((folder / 'image.json').read_bytes())[0]
    row = rows[0]
    command = request['command']
    expected_mounts = []
    for index, word in enumerate(command):
        if word != '--mount':
            continue
        parts = dict(part.split('=', 1) if '=' in part else (part, True)
                     for part in command[index + 1].split(','))
        expected_mounts.append((parts['source'].replace('\\\\', '/').casefold(),
                                parts['target'], bool(parts.get('readonly', False))))
    actual_mounts = [(mount['Source'].replace('\\\\', '/').casefold(),
                      mount['Target'], bool(mount.get('ReadOnly', False)))
                     for mount in row['HostConfig']['Mounts'] if mount['Type'] == 'bind']
    expected_command = command[command.index(IMAGE) + 1:]
    state = row['State']
    result['execution_proof'] = {
        'state': state,
        'command_matches': row['Config']['Cmd'] == expected_command,
        'mounts_match': len(row['HostConfig']['Mounts']) == 3
                         and sorted(actual_mounts) == sorted(expected_mounts),
        'network_none': row['HostConfig']['NetworkMode'] == 'none',
        'user_matches_image': row['Config']['User'] == image['Config']['User'],
        'working_directory': row['Config']['WorkingDir'] == '/repo',
        'tmpfs_matches': row['HostConfig']['Tmpfs'] == {
            '/tmp': 'rw,mode=1777', '/repo/.cache': 'rw,mode=1777'},
        'stopped': state['Status'] == 'exited' and state['Running'] is False
                   and state['Pid'] == 0 and state['OOMKilled'] is False,
        'cleanup_exact_id': str(result['stdout']).strip() == container,
    }
    return result
"""
        assert source.count(old) == 1
        source = source.replace(old, new)
        source = source.replace(
            "    write_new(folder / 'request.json', {'command': command,",
            "    command_units = len(subprocess.list2cmdline(command).encode('utf-16-le')) // 2 + 1\n"
            "    if command_units > 32767:\n"
            "        raise RuntimeError('Docker command exceeds CreateProcess limit; nothing created')\n"
            "    write_new(folder / 'request.json', {'command_utf16_units': command_units, 'command': command,",
        )
        old = """    result['identities_complete'] = exact_cases
    result['inputs_unchanged'] = (folder / 'inputs.json').read_bytes() == inputs_bytes
    result['complete'] = result['exit'] == 0 and proof['pytest_exit'] == 0 and result['inputs_unchanged'] and exact_cases and (counts['failures'] == counts['errors'] == counts['skipped'] == 0)
"""
        new = """    collection = json.loads((folder / 'collection.json').read_bytes())
    exact_cases = (exact_cases and proof['collected'] == collection['collected']
                   and proof['deselected'] == collection['deselected'] == list(EXPECTED_DESELECTION)
                   and proof['source_hashes_after'] == expected)
    result['identities_complete'] = exact_cases
    result['inputs_unchanged'] = (folder / 'inputs.json').read_bytes() == inputs_bytes
    execution = result['cleanup']['execution_proof']
    result['container_execution_verified'] = (
        all(execution[key] for key in ('command_matches', 'mounts_match', 'network_none',
            'user_matches_image', 'working_directory', 'tmpfs_matches', 'stopped', 'cleanup_exact_id'))
        and execution['state']['ExitCode'] == result['exit'])
    result['pytest_success'] = result['exit'] == proof['pytest_exit'] == 0
    result['complete'] = result['pytest_success'] and result['container_execution_verified'] and result['inputs_unchanged'] and exact_cases and (counts['failures'] == counts['errors'] == counts['skipped'] == 0)
"""
        assert source.count(old) == 1
        source = source.replace(old, new)
    tree = ast.parse(source)
    compile(tree, str(path), 'exec')
    child_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == 'child' for target in node.targets)]
    assert len(child_nodes) == 1
    child = ast.literal_eval(child_nodes[0].value)
    compile(ast.parse(child), f'{leg}-child.py', 'exec')
    # Native child newline and PTH literals remain one actual LF, not slash+n.
    child_literals = [node.value for node in ast.walk(ast.parse(child)) if isinstance(node, ast.Constant)]
    assert '\n' in child_literals and b'/repo/src\n' in child_literals
    path.write_text(source, encoding='utf-8', newline='\n')
    after[leg] = sha(path.read_bytes())

receipt = {
    'status': 'CACHE_ONLY_AST_PARSE_COMPILE_AND_READ_NO_RUNNER_EXECUTION',
    'first_candidates': before, 'final_candidates': after,
    'changes': ['flat-genesis docstrings', 'unique semantic label',
                'exact rm ID', 'post-cleanup completed-container execution proof',
                'short Docker command length check', 'Linux collection and final-source pin equality'],
    'limits': ['No Docker invocation, pytest, product imports or runtime counts measured.',
               'Owned forced cleanup remains allowed on running timeout; completed proof stays false.'],
}
with (HISTORY.parent / 'refinement.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(receipt, stream, indent=2)
    stream.write('\n')
print(json.dumps(receipt))
