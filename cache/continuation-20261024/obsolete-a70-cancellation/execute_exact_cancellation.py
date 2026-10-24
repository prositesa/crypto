"""Execute only root-released obsolete A70 parent+two full-ID cancellation with raw logs.

No process tree, slot name, source, Git or other container is a mutation target.
"""
import ctypes
import hashlib
import json
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
PROPOSAL = HERE / 'proposal-v1/proposal.json'
PROPOSAL_SHA = '7f0ffc5116d610780e315b9c3cf4230af9106c55695d97637ae40f9401e37ccb'
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70'
SOURCE = ARCHIVE / 'source'
PS = 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
EXPECTED_IDS = ('d9989f85ef3cdd4c01cfaee80d34b1016550aefad9891465bec539a94c2e74c9', '8287bed94a52a131c46c0f99b7ae16b4448f86c304537a3250e7d6461a84944c')
OUT = HERE / 'execution-v1'
OUT.mkdir(exist_ok=False)
collectors = []
parent_handle = None
acted = False

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def save(name, value):
    target = OUT / name
    target.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='ascii')
    return {'path': str(target), 'sha256': sha(target.read_bytes())}

def command(argv, timeout=90):
    done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=False)
    return {'argv': argv, 'exit': done.returncode, 'stdout': done.stdout.decode('utf-8', errors='replace'), 'stderr': done.stderr.decode('utf-8', errors='replace')}

def successful(argv):
    result = command(argv)
    assert result['exit'] == 0, result
    return result

def normalized_mount(value):
    text = value.replace('\\', '/').rstrip('/')
    for prefix in ('/run/desktop/mnt/host/', '/host_mnt/'):
        if text.startswith(prefix) and len(text) > len(prefix) + 1:
            text = text[len(prefix)].upper() + ':' + text[len(prefix) + 1:]
            break
    return text.casefold()

def current_parent():
    query = ('Get-CimInstance Win32_Process -Filter "ProcessId=28908" | Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine,'
             '@{Name="CreationTimeUtc";Expression={$_.CreationDate.ToUniversalTime().ToString("o")}} | ConvertTo-Json -Depth 3 -Compress')
    result = successful([PS, '-NoProfile', '-NonInteractive', '-Command', query])
    parent = json.loads(result['stdout'])
    assert parent['ProcessId'] == 28908
    prior = json.loads((HERE / 'proposal-v1/windows-processes.json').read_bytes())['current_parent']
    assert parent == prior, 'parent identity/creation/argv changed'
    return parent

FMT = '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},"labels":{{json .Config.Labels}},"mounts":{{json .Mounts}},"state":{{json .State}},"command":{{json .Config.Cmd}},"user":{{json .Config.User}},"created":{{json .Created}},"auto_remove":{{json .HostConfig.AutoRemove}}}'

def current_targets():
    result = successful(['docker', 'inspect', '--format', FMT, *EXPECTED_IDS])
    rows = [json.loads(line) for line in result['stdout'].splitlines() if line.strip()]
    assert {row['id'] for row in rows} == set(EXPECTED_IDS)
    for row in rows:
        labels = row['labels']
        assert labels['trader.linux-gate'] == '1' and labels['trader.linux-gate.label'] == 'P4-H4-V1'
        assert labels['trader.linux-gate.step'] in ('pytest-A', 'pytest-B')
        assert labels['trader.linux-gate.key'] == 'c4c2f8cdce5c'
        assert row['state']['Running'] is True and row['auto_remove'] is True
        assert row['user'] == '1000:1000'
        binding = [mount for mount in row['mounts'] if mount['Destination'] == '/src']
        assert len(binding) == 1 and binding[0]['RW'] is False
        assert normalized_mount(binding[0]['Source']) == normalized_mount(str(SOURCE))
        assert row['command'] == ['/opt/venv/bin/python', '-I', '/src/scripts/linux_gate.py', 'inner', '--leg=' + labels['trader.linux-gate.step'][-1], 'pytest', '--']
    return rows

def verify_source():
    manifest = json.loads((ARCHIVE / 'manifest.json').read_bytes())
    assert manifest['head'] == 'a70bb5ec662869300df12c7ccb26ac5d44cfc024'
    assert len(manifest['files']) == 1278
    observed = {name: sha((SOURCE / name).read_bytes()) for name in manifest['files']}
    assert observed == manifest['files']
    return {'head': manifest['head'], 'manifest_sha256': sha((ARCHIVE / 'manifest.json').read_bytes()), 'files': observed, 'all_1278_match': True}

try:
    assert sha(PROPOSAL.read_bytes()) == PROPOSAL_SHA
    proposal = json.loads(PROPOSAL.read_bytes())
    assert tuple(proposal['target_full_ids']) == EXPECTED_IDS and proposal['parent_pid'] == 28908
    source_before = save('source-before.json', verify_source())
    parent_before = current_parent()
    targets_before = current_targets()
    save('fresh-identity-before.json', {'parent': parent_before, 'containers': targets_before})
    all_ids_before = successful(['docker', 'ps', '-a', '--filter', 'name=trader-linux-slot-', '--no-trunc', '--format', '{{.ID}}'])['stdout'].splitlines()
    other_ids = [value for value in all_ids_before if value not in EXPECTED_IDS]
    others_before = successful(['docker', 'inspect', '--format', FMT, *other_ids]) if other_ids else None
    save('excluded-containers-before.json', {'full_ids': other_ids, 'selected_metadata': others_before, 'never_mutation_targets': True})

    log_rows = []
    for row in sorted(targets_before, key=lambda item: item['labels']['trader.linux-gate.step']):
        ident = row['id']
        step = row['labels']['trader.linux-gate.step']
        snapshot_out = OUT / f'{step}-docker-before.stdout.log'
        snapshot_err = OUT / f'{step}-docker-before.stderr.log'
        argv = ['docker', 'logs', '--timestamps', ident]
        with snapshot_out.open('xb') as stdout, snapshot_err.open('xb') as stderr:
            snapshot = subprocess.run(argv, stdout=stdout, stderr=stderr, timeout=90, check=False)
        assert snapshot.returncode == 0
        assert snapshot_out.stat().st_size + snapshot_err.stat().st_size > 0, 'cannot prove follower attachment from empty history'
        follow_out = OUT / f'{step}-docker-follow.stdout.log'
        follow_err = OUT / f'{step}-docker-follow.stderr.log'
        stdout, stderr = follow_out.open('xb'), follow_err.open('xb')
        follow_argv = ['docker', 'logs', '--follow', '--timestamps', ident]
        follow = subprocess.Popen(follow_argv, stdout=stdout, stderr=stderr)
        entry = {'full_id': ident, 'step': step, 'process': follow, 'handles': (stdout, stderr), 'snapshot_paths': (snapshot_out, snapshot_err), 'follow_paths': (follow_out, follow_err), 'follow_argv': follow_argv}
        collectors.append(entry)
        deadline = time.monotonic() + 30
        while True:
            assert follow.poll() is None, 'follower exited before cancellation'
            caught_up = all(current.exists() and current.stat().st_size >= original.stat().st_size and current.read_bytes().startswith(original.read_bytes()) for original, current in zip((snapshot_out, snapshot_err), (follow_out, follow_err), strict=True))
            if caught_up:
                break
            assert time.monotonic() < deadline, 'follower history not confirmed before deadline'
            time.sleep(0.1)
        entry['attached_utc'] = datetime.now(timezone.utc).isoformat()
        log_rows.append({'full_id': ident, 'step': step, 'snapshot_stdout': {'path': str(snapshot_out), 'sha256': sha(snapshot_out.read_bytes()), 'bytes': snapshot_out.stat().st_size}, 'snapshot_stderr': {'path': str(snapshot_err), 'sha256': sha(snapshot_err.read_bytes()), 'bytes': snapshot_err.stat().st_size}, 'follower_pid': follow.pid, 'follower_argv': follow_argv, 'attached_utc': entry['attached_utc'], 'pre_stop_full_history_prefix_verified': True})
    save('docker-log-collectors-attached.json', {'rows': log_rows, 'all_attached_before_stop': True})

    # A second exact check is mandatory after attaching both log collectors.
    parent_final = current_parent()
    targets_final = current_targets()
    save('identity-immediately-before-action.json', {'parent': parent_final, 'containers': targets_final, 'utc': datetime.now(timezone.utc).isoformat()})
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.GetProcessTimes.argtypes = [ctypes.c_void_p, *([ctypes.POINTER(ctypes.c_ulonglong)] * 4)]
    kernel32.GetProcessTimes.restype = ctypes.c_int
    kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    kernel32.TerminateProcess.restype = ctypes.c_int
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel32.WaitForSingleObject.restype = ctypes.c_ulong
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel32.GetExitCodeProcess.restype = ctypes.c_int
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    parent_handle = kernel32.OpenProcess(0x00100000 | 0x00001000 | 0x00000001, False, 28908)
    assert parent_handle, ctypes.get_last_error()
    creation, exit_time, kernel, user = (ctypes.c_ulonglong() for _ in range(4))
    assert kernel32.GetProcessTimes(parent_handle, ctypes.byref(creation), ctypes.byref(exit_time), ctypes.byref(kernel), ctypes.byref(user))
    actual_created = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=creation.value // 10)
    expected_created = datetime.fromisoformat(parent_final['CreationTimeUtc'].replace('Z', '+00:00'))
    assert abs((actual_created - expected_created).total_seconds()) < 0.001, 'opened handle belongs to different PID generation'
    save('native-parent-handle-identity.json', {'pid': 28908, 'creation_filetime': creation.value, 'creation_utc': actual_created.isoformat(), 'matches_fresh_CIM': True})
    assert kernel32.TerminateProcess(parent_handle, 0xC000013A), ctypes.get_last_error()
    acted = True
    parent_wait = kernel32.WaitForSingleObject(parent_handle, 10000)
    parent_exit = ctypes.c_ulong()
    assert kernel32.GetExitCodeProcess(parent_handle, ctypes.byref(parent_exit))
    parent_action = {'pid': 28908, 'intentional_cancel_exit_code': 0xC000013A, 'actual_exit_code': parent_exit.value, 'wait_result': parent_wait, 'exit_confirmed': parent_wait == 0, 'parent_only_no_tree_action': True}
    save('parent-cancellation.json', parent_action)
    stopped = command(['docker', 'stop', '--time', '5', *EXPECTED_IDS], timeout=45)
    save('docker-stop-result.json', stopped)

    final_collectors = []
    for entry in collectors:
        proc = entry['process']
        eof = True
        try:
            code = proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            eof = False
            proc.terminate()  # This helper's own docker-log follower only; never a gate process.
            code = proc.wait(timeout=5)
        for handle in entry['handles']:
            handle.close()
        final_collectors.append({'full_id': entry['full_id'], 'step': entry['step'], 'follower_pid': proc.pid, 'natural_EOF': eof, 'exit': code, 'argv': entry['follow_argv'], 'streams': [{'path': str(file), 'sha256': sha(file.read_bytes()), 'bytes': file.stat().st_size} for file in entry['follow_paths']]})
    save('docker-log-collectors-final.json', {'rows': final_collectors})
    presence = [command(['docker', 'inspect', '--format', '{{.Id}} {{.State.Status}}', ident]) for ident in EXPECTED_IDS]
    save('target-presence-after.json', {'rows': presence})
    assert all(row['exit'] != 0 and 'No such' in row['stderr'] for row in presence), 'one verified target still exists'
    assert stopped['exit'] == 0
    assert parent_action['exit_confirmed']
    assert all(row['natural_EOF'] for row in final_collectors), 'log collector did not reach natural EOF'
    source_after = save('source-after.json', verify_source())
    all_ids_after = successful(['docker', 'ps', '-a', '--filter', 'name=trader-linux-slot-', '--no-trunc', '--format', '{{.ID}}'])['stdout'].splitlines()
    current_others = successful(['docker', 'inspect', '--format', FMT, *all_ids_after]) if all_ids_after else None
    save('excluded-containers-after.json', {'full_ids': all_ids_after, 'selected_metadata': current_others, 'never_mutation_targets': True})
    receipt = {'status': 'INTENTIONALLY_CANCELLED_OBSOLETE_A70_ZERO_ACCEPTANCE', 'source_head': proposal['source_head'], 'source_before': source_before, 'source_after': source_after, 'all_1278_source_files_unchanged': True, 'root_release_proposal_sha256': PROPOSAL_SHA, 'parent': parent_action, 'target_full_ids': list(EXPECTED_IDS), 'docker_stop': stopped, 'docker_logs': final_collectors, 'all_followers_attached_before_stop_and_reached_EOF': True, 'final_pair_thorough_ARM_or_other_assistant_actions': 0, 'partial_native_gate_acceptance_credit': 0, 'old_raw_evidence_preserved': True, 'tracked_source_Git_docs_network_or_tests_changes': 0}
    proof = save('result.json', receipt)
    print(json.dumps({'status': receipt['status'], 'receipt': proof, 'parent_exit': parent_exit.value, 'docker_stop_exit': stopped['exit'], 'log_collectors_natural_EOF': True, 'source_unchanged': True}))
except BaseException as error:
    # Own attached collectors are bounded even if identities change before any action.
    bounded = []
    for entry in collectors:
        proc = entry['process']
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        for handle in entry['handles']:
            if not handle.closed:
                handle.close()
        bounded.append({'pid': proc.pid, 'full_id': entry['full_id'], 'exit': proc.poll(), 'argv': entry['follow_argv']})
    proof = save('STOP-or-action-error.json', {'status': 'ACTION_REQUIRES_REVIEW' if acted else 'STOP_FRESH_BOUNDARIES_NOT_PROVEN_NO_CANCELLATION', 'exception_class': type(error).__name__, 'message': str(error), 'parent_action_started': acted, 'own_collector_cleanup_only': bounded, 'acceptance_credit': 0})
    print(json.dumps(proof))
    raise
finally:
    if parent_handle:
        kernel32.CloseHandle(parent_handle)
