"""Read-only metadata for a new explicit human decision; no stop/follow/kill executor."""
import ctypes
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OUT = HERE / 'proposal-v1'
OUT.mkdir(exist_ok=False)
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-FINAL'
SOURCE = ARCHIVE / 'source'
HEAD = 'dddaf3b50576d68acd9c160b73c90c92e42835b2'
LABELS = ('P4-V1-FINAL', 'P4-V2-FINAL')
PS = 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def save(name, value):
    target = OUT / name
    target.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='ascii')
    return {'path': str(target), 'sha256': sha(target.read_bytes())}

def run(argv):
    done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90, check=False)
    assert done.returncode == 0, {'argv': argv, 'exit': done.returncode, 'stderr': done.stderr.decode(errors='replace')}
    return done.stdout

def mount_path(value):
    path = value.replace('\\', '/').rstrip('/')
    for prefix in ('/run/desktop/mnt/host/', '/host_mnt/'):
        if path.startswith(prefix):
            path = path[len(prefix)].upper() + ':' + path[len(prefix) + 1:]
            break
    return path.casefold()

try:
    manifest_raw = (ARCHIVE / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_raw)
    assert sha(manifest_raw) == '3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783'
    assert manifest['head'] == HEAD and len(manifest['files']) == 1278
    source_pins = {name: sha((SOURCE / name).read_bytes()) for name in manifest['files']}
    assert source_pins == manifest['files']
    source_proof = save('source-before.json', {'head': HEAD, 'manifest_sha256': sha(manifest_raw), 'all_1278_match': True, 'files': source_pins})
    saved = {label: json.loads((ARCHIVE / f'gate-{label}-process.json').read_bytes()) for label in LABELS}
    assert [saved[label]['pid'] for label in LABELS] == [29428, 43288]
    query = ('Get-CimInstance Win32_Process -Filter "ProcessId=29428 OR ProcessId=43288 OR ParentProcessId=29428 OR ParentProcessId=43288" | Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine,'
             '@{Name="CreationTimeUtc";Expression={$_.CreationDate.ToUniversalTime().ToString("o")}} | ConvertTo-Json -Depth 4 -Compress')
    processes = json.loads(run([PS, '-NoProfile', '-NonInteractive', '-Command', query]))
    if isinstance(processes, dict):
        processes = [processes]
    parent_rows = []
    shell32 = ctypes.WinDLL('shell32', use_last_error=True)
    shell32.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    for label in LABELS:
        authority = saved[label]
        assert authority['head'] == HEAD
        parent = next(row for row in processes if row['ProcessId'] == authority['pid'])
        argc = ctypes.c_int()
        argv_ptr = shell32.CommandLineToArgvW(parent['CommandLine'], ctypes.byref(argc))
        assert argv_ptr
        argv = [argv_ptr[index] for index in range(argc.value)]
        kernel32.LocalFree(ctypes.cast(argv_ptr, ctypes.c_void_p))
        assert argv == authority['command']
        assert argv[-3:] == ['gate', '--label', label]
        assert Path(argv[2]).resolve() == (SOURCE / 'scripts/linux_gate.py').resolve()
        assert Path(parent['ExecutablePath']).resolve() == Path(argv[0]).resolve()
        created = datetime.fromisoformat(parent['CreationTimeUtc'].replace('Z', '+00:00'))
        saved_path = ARCHIVE / f'gate-{label}-process.json'
        assert created.timestamp() <= saved_path.stat().st_mtime + 2
        parent_rows.append({'label': label, 'saved_process_file': {'path': str(saved_path), 'sha256': sha(saved_path.read_bytes())}, 'pid': authority['pid'], 'current': parent, 'exact_argv': argv})
    process_proof = save('fresh-windows-processes.json', {'parents': parent_rows, 'direct_children_read_only_context': [row for row in processes if row['ProcessId'] not in (29428, 43288)]})

    ids = run(['docker', 'ps', '-a', '--filter', 'name=trader-linux-slot-', '--no-trunc', '--format', '{{.ID}}']).decode('ascii').splitlines()
    assert ids and all(len(ident) == 64 for ident in ids)
    fmt = '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},"labels":{{json .Config.Labels}},"mounts":{{json .Mounts}},"state":{{json .State}},"command":{{json .Config.Cmd}},"user":{{json .Config.User}},"created":{{json .Created}},"auto_remove":{{json .HostConfig.AutoRemove}},"network_mode":{{json .HostConfig.NetworkMode}},"restart_policy":{{json .HostConfig.RestartPolicy}},"published_ports":{{json .NetworkSettings.Ports}}}'
    containers = [json.loads(line) for line in run(['docker', 'inspect', '--format', fmt, *ids]).decode('utf-8').splitlines() if line.strip()]
    targets, excluded = [], []
    for row in containers:
        labels = row['labels'] or {}
        if labels.get('trader.linux-gate.label') not in LABELS:
            excluded.append(row)
            continue
        assert labels['trader.linux-gate'] == '1' and labels['trader.linux-gate.key'] == 'c4c2f8cdce5c'
        assert labels['trader.linux-gate.step'] in ('tools', 'pytest-A', 'pytest-B')
        assert row['state']['Running'] is True
        assert row['auto_remove'] is True and row['user'] == '1000:1000'
        assert row['network_mode'] == 'none'
        assert row['restart_policy']['Name'] == 'no'
        assert not any(row['published_ports'].values())
        bind = [mount for mount in row['mounts'] if mount['Destination'] == '/src']
        assert len(bind) == 1 and bind[0]['RW'] is False
        assert mount_path(bind[0]['Source']) == mount_path(str(SOURCE))
        assert row['command'][:4] == ['/opt/venv/bin/python', '-I', '/src/scripts/linux_gate.py', 'inner']
        targets.append(row)
    assert {row['labels']['trader.linux-gate.label'] for row in targets} == set(LABELS)
    assert not set(row['id'] for row in targets) & set(row['id'] for row in excluded)
    docker_proof = save('fresh-docker-selected-metadata.json', {'targets': targets, 'all_other_slot_containers_excluded': excluded, 'inspected_full_ids': ids, 'no_Env_or_secret_configuration_read': True})
    logs = []
    for label in LABELS:
        paths = [Path(saved[label]['log'])]
        run_dir = SOURCE / '.cache/linux-gate' / label / 'run-0001'
        if run_dir.is_dir():
            paths += sorted(file for file in run_dir.iterdir() if file.is_file() and file.suffix in ('.log', '.json'))
        for index, file in enumerate(paths):
            raw = file.read_bytes()
            dest = OUT / 'partial-host-logs' / f'{label}-{index:02}-{file.name}'
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(raw)
            logs.append({'label': label, 'original': str(file), 'saved_copy': str(dest), 'bytes': len(raw), 'sha256': sha(raw), 'partial_live_only': True, 'zero_acceptance_credit': True})
    target_list = [{'label': row['labels']['trader.linux-gate.label'], 'step': row['labels']['trader.linux-gate.step'], 'full_id': row['id'], 'RO_source': next(item['Source'] for item in row['mounts'] if item['Destination'] == '/src'), 'network_none': True, 'creation': row['created']} for row in sorted(targets, key=lambda item: (item['labels']['trader.linux-gate.label'], item['labels']['trader.linux-gate.step']))]
    document = {
        'status': 'READ_ONLY_CONCRETE_HUMAN_APPROVAL_PROPOSAL_NO_AUTHORIZATION_TO_EXECUTE',
        'captured_utc': datetime.now(timezone.utc).isoformat(),
        'source_head': HEAD, 'source_proof': source_proof, 'windows_proof': process_proof, 'docker_proof': docker_proof,
        'parents': [{'label': row['label'], 'pid': row['pid'], 'creation_utc': row['current']['CreationTimeUtc'], 'argv': row['exact_argv']} for row in parent_rows],
        'container_targets': target_list,
        'explicit_exclusions': ['P4-V-THOROUGH and every other THOROUGH label', 'ARM checks', 'router and external services', 'other assistants/processes/containers', 'completed A70 P4-H4-V1'],
        'other_observed_container_labels_excluded': [row['labels'] for row in excluded],
        'partial_host_logs_preserved': logs,
        'before_any_future_cancellation': 'Require DIRECT HUMAN approval for this exact target list, then freshly recheck all PID generations/argv/full IDs/labels/ROsource. Preserve actual Docker fullstdout/stderr and attach bounded --follow collectors before exact parent/container stop. No collector/executor or action created in this preparation.',
        'why_new_scope': 'These are different DDD known-failing final gates. This is not a retry of rejected A70 cancellation; A70 already finished naturally. No previous approval or root message is treated as human cancellation authorization.',
        'product_effect': 'These are isolated local test containers with readonly source, no network, no published ports and no restart. Cancelling loses remaining partial test completion, not product data; preserve current evidence and assign0acceptance.',
        'possible_later_reviewable_action': {'Windows_parent_pids_only': [29428, 43288], 'Docker_full_ids_only': [row['full_id'] for row in target_list], 'never_slot_names_or_process_tree': True},
        'windows_stop_Docker_stop_kill_remove_collectors_tests_or_Git_operations': 0,
        'source_files_changed': 0, 'partial_gate_acceptance_credit': 0,
    }
    proof = save('proposal.json', document)
    print(json.dumps({'status': document['status'], 'proposal': proof, 'parents': document['parents'], 'targets': target_list, 'excluded_labels': document['other_observed_container_labels_excluded']}))
except BaseException as error:
    proof = save('STOP.json', {'status': 'STOP_CURRENT_TARGET_BOUNDARIES_NOT_PROVEN_NO_ACTION', 'exception_class': type(error).__name__, 'message': str(error), 'actions_executed': 0})
    print(json.dumps(proof))
    raise
