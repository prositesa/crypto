"""READ-ONLY gate/container/process inspection and cache-only cancellation proposal.

This helper has no process/container stop, kill, remove or cleanup operation.
"""
import ctypes
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70'
SOURCE = ARCHIVE / 'source'
SAVED = ARCHIVE / 'gate-P4-H4-V1-process.json'
HEAD = 'a70bb5ec662869300df12c7ccb26ac5d44cfc024'
LABEL = 'P4-H4-V1'
PS = 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
OUT = HERE / 'proposal-v1'
OUT.mkdir(exist_ok=False)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def save(name, value):
    target = OUT / name
    target.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='ascii')
    return {'path': str(target), 'sha256': sha(target.read_bytes())}

def safe_run(argv):
    done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=90)
    if done.returncode:
        raise RuntimeError(f'read-only command failed: {argv[0]} exit{done.returncode}: {done.stderr.decode(errors="replace")}')
    return done.stdout

def normalized_mount(value):
    text = value.replace('\\', '/').rstrip('/')
    for prefix in ('/run/desktop/mnt/host/', '/host_mnt/'):
        if text.startswith(prefix) and len(text) > len(prefix) + 1:
            text = text[len(prefix)].upper() + ':' + text[len(prefix) + 1:]
            break
    return text.casefold()

try:
    saved = json.loads(SAVED.read_bytes())
    assert saved['pid'] == 28908 and saved['head'] == HEAD
    assert saved['command'][-3:] == ['gate', '--label', LABEL]
    assert Path(saved['command'][2]).resolve() == (SOURCE / 'scripts/linux_gate.py').resolve()
    manifest_raw = (ARCHIVE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_raw)
    assert manifest['head'] == HEAD and len(manifest['files']) == 1278
    assert sha(manifest_raw) == 'ed41db422a5a99fd292e275d59a6a11b4f5529dfa026e2277ca574fdff1837ba'
    observed = {name: sha((SOURCE / name).read_bytes()) for name in manifest['files']}
    assert observed == manifest['files'], 'A70 immutable source differs'
    source_proof = save('source-before.json', {'head': HEAD, 'manifest_sha256': sha(manifest_raw), 'files': observed, 'all_1278_match': True})

    query = (
        'Get-CimInstance Win32_Process -Filter "ProcessId=28908 OR ParentProcessId=28908" | '
        'Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine,'
        '@{Name="CreationTimeUtc";Expression={$_.CreationDate.ToUniversalTime().ToString("o")}} | '
        'ConvertTo-Json -Depth 4 -Compress'
    )
    proc_raw = safe_run([PS, '-NoProfile', '-NonInteractive', '-Command', query])
    procs = json.loads(proc_raw)
    if isinstance(procs, dict):
        procs = [procs]
    parent = next(row for row in procs if row['ProcessId'] == saved['pid'])
    argc = ctypes.c_int()
    shell32 = ctypes.WinDLL('shell32', use_last_error=True)
    shell32.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    argv_ptr = shell32.CommandLineToArgvW(parent['CommandLine'], ctypes.byref(argc))
    assert argv_ptr
    argv = [argv_ptr[index] for index in range(argc.value)]
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree(ctypes.cast(argv_ptr, ctypes.c_void_p))
    assert argv == saved['command'], (argv, saved['command'])
    assert Path(parent['ExecutablePath']).resolve() == Path(saved['command'][0]).resolve()
    assert parent['CreationTimeUtc']
    created = datetime.fromisoformat(parent['CreationTimeUtc'].replace('Z', '+00:00'))
    assert created.timestamp() <= SAVED.stat().st_mtime + 2, 'saved process proof predates current PID creation'
    process_proof = save('windows-processes.json', {'saved_process_proof': {'path': str(SAVED), 'sha256': sha(SAVED.read_bytes()), 'mtime_utc': datetime.fromtimestamp(SAVED.stat().st_mtime, timezone.utc).isoformat()}, 'current_parent': parent, 'parsed_argv': argv, 'direct_children': [row for row in procs if row['ProcessId'] != parent['ProcessId']]})

    ids = safe_run(['docker', 'ps', '-a', '--filter', 'name=trader-linux-slot-', '--no-trunc', '--format', '{{.ID}}']).decode('ascii').splitlines()
    assert ids and all(len(item) == 64 for item in ids)
    # Deliberately inspect selected metadata only: no environment, secrets or raw full config.
    fmt = '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},"labels":{{json .Config.Labels}},"mounts":{{json .Mounts}},"state":{{json .State}},"command":{{json .Config.Cmd}},"user":{{json .Config.User}},"created":{{json .Created}},"auto_remove":{{json .HostConfig.AutoRemove}}}'
    inspected = safe_run(['docker', 'inspect', '--format', fmt, *ids]).decode('utf-8')
    containers = [json.loads(line) for line in inspected.splitlines() if line.strip()]
    assert {row['id'] for row in containers} == set(ids)
    targets, excluded = [], []
    for row in containers:
        labels = row['labels'] or {}
        if labels.get('trader.linux-gate.label') != LABEL:
            excluded.append(row)
            continue
        assert labels.get('trader.linux-gate') == '1'
        assert labels.get('trader.linux-gate.step') in ('pytest-A', 'pytest-B')
        assert row['state']['Running'] is True
        assert row['auto_remove'] is True
        assert row['user'] == '1000:1000'
        binding = [mount for mount in row['mounts'] if mount['Destination'] == '/src']
        assert len(binding) == 1 and binding[0]['RW'] is False
        assert normalized_mount(binding[0]['Source']) == normalized_mount(str(SOURCE))
        assert '/src/scripts/linux_gate.py' in row['command']
        assert '--leg=' + labels['trader.linux-gate.step'][-1] in row['command']
        targets.append(row)
    assert len(targets) == 2
    assert {row['labels']['trader.linux-gate.step'] for row in targets} == {'pytest-A', 'pytest-B'}
    assert not set(row['id'] for row in targets) & set(row['id'] for row in excluded)
    container_proof = save('docker-selected-metadata.json', {'targets': targets, 'all_other_slot_containers_excluded': excluded, 'inspected_full_ids': ids, 'inspection_has_no_Env_or_credentials': True})

    live_logs = [Path(saved['log'])]
    run_dir = SOURCE / '.cache/linux-gate' / LABEL / 'run-0001'
    if run_dir.is_dir():
        live_logs += sorted(file for file in run_dir.iterdir() if file.is_file() and file.suffix in ('.log', '.json'))
    raw_preserved = []
    for index, file in enumerate(live_logs):
        content = file.read_bytes()
        destination = OUT / 'partial-live-logs' / f'{index:02}-{file.name}'
        destination.parent.mkdir(exist_ok=True)
        destination.write_bytes(content)
        raw_preserved.append({'original': str(file), 'copy': str(destination), 'bytes_at_read': len(content), 'sha256': sha(content), 'captured_utc': datetime.now(timezone.utc).isoformat(), 'live_prefix_only_not_terminal_acceptance': True, 'has_terminal_native_result_marker': b'LINUX-GATE-RESULT ' in content})
    assert source_proof and process_proof and container_proof
    proposal = {
        'status': 'PREPARED_ONLY_EXACT_OBSOLETE_A70_CANCELLATION_ROOT_DECISION_REQUIRED',
        'captured_utc': datetime.now(timezone.utc).isoformat(),
        'source_head': HEAD, 'source_proof': source_proof, 'process_proof': process_proof, 'docker_proof': container_proof,
        'parent_pid': saved['pid'], 'parent_creation_utc': parent['CreationTimeUtc'], 'parent_command': argv,
        'target_full_ids': [row['id'] for row in sorted(targets, key=lambda row: row['labels']['trader.linux-gate.step'])],
        'target_steps': sorted(row['labels']['trader.linux-gate.step'] for row in targets),
        'preserved_partial_logs': raw_preserved,
        'scope': 'ONLY obsolete A70 P4-H4-V1 own parent and its exact pytest A/B full IDs; every other label/source/container excluded',
        'no_final_thorough_ARM_or_other_assistant_target': True,
        'partial_gate_acceptance_credit': 0,
        'behavior_if_only_containers_stopped': 'docker start --attach finishes; native --rm auto-removes stopped containers; parent run_container cancels timer and returns no-result outcome when interrupted before final marker; after all workers join gate_main records INFRA/EXIT3, not GREEN; pending own tools worker could acquire freed slot until parent exits',
        'suggested_execution_order_only_if_root_releases': ['re-inspect same exact PID creation/argv, full IDs/labels/source immediately before action', 'preserve another exact live-log prefix and source manifest before action', 'stop exact verified Windows parent first to prevent queued obsolete workers starting', 'docker stop --time 5 ONLY both verified 64-character full IDs', 'record stopped/missing target IDs, parent exit, final source hashes, retained live log prefixes; never relabel partial as completed'],
        'native_cleanup_source': {'path': 'scripts/linux_gate.py', 'sha256': manifest['files']['scripts/linux_gate.py'], 'create_args': '--rm --init at345', 'run_container': '1602-1638: only timer cancellation in finally; waits attached docker client', 'parallel_gate': '1707-1729 worker threads join; gate_main1780-1803 maps absent final result to INFRA'},
        'operations_executed': ['read exact saved process evidence', 'read-only CIM parent/direct-child metadata', 'docker ps metadata', 'docker inspect selected metadata', 'read/copy only original A70 live logs', 'verify all 1278 immutable source hashes'],
        'stop_kill_remove_or_test_operations_executed': 0,
    }
    proof = save('proposal.json', proposal)
    print(json.dumps({'status': proposal['status'], 'proposal': proof, 'target_ids': proposal['target_full_ids'], 'parent_pid': saved['pid'], 'excluded_labels': [row['labels'] for row in excluded]}))
except BaseException as error:
    receipt = save('STOP.json', {'status': 'STOP_BOUNDARIES_NOT_PROVEN_NO_ACTION', 'exception_class': type(error).__name__, 'message': str(error), 'stop_kill_remove_or_test_operations_executed': 0})
    print(json.dumps(receipt))
    raise
