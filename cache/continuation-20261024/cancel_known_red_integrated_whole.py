from pathlib import Path
import ctypes
import hashlib
import json
import subprocess
from datetime import datetime, timezone

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED'
source = out / 'source'
manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
probe = json.loads((out / 'INTEGRATION-DETERMINISM-BASELINE/result.json').read_text(encoding='utf-8'))
arm = json.loads((out / 'arm64-P4-INTEGRATED-ARM-result.json').read_text(encoding='utf-8'))
assert manifest['head'] == probe['head'] == arm['head'] == '1f9706a7666978f5f98541f7e7b81dfb96670860'
assert probe['exit'] == arm['exit'] == 1 and probe['source_unchanged'] and arm['source_unchanged']
assert all(hashlib.sha256((source / name).read_bytes()).hexdigest() == pin for name, pin in manifest['files'].items())
assert not (out / 'whole-cancellation-request.json').exists()
ids = ['c8147c139a0dd1d16e8e0701a78ec9c28dbfa485eb8ff4ee979950fbb33ea244',
       '3fbc2fb8f78be69abc05fd7da8bd804cae2028412ffc710525e00c39211bc9e7']
pid = 34204
ps = 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
query = 'Get-CimInstance Win32_Process -Filter "ProcessId=34204" | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress'
proc = json.loads(subprocess.check_output([ps, '-NoProfile', '-NonInteractive', '-Command', query], text=True, encoding='utf-8'))
assert proc['ProcessId'] == pid
argc = ctypes.c_int()
shell32 = ctypes.WinDLL('shell32', use_last_error=True)
shell32.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
argv_ptr = shell32.CommandLineToArgvW(proc['CommandLine'], ctypes.byref(argc))
assert argv_ptr
argv = [argv_ptr[index] for index in range(argc.value)]
ctypes.WinDLL('kernel32').LocalFree(argv_ptr)
script = source / 'scripts/linux_gate.py'
assert any(Path(arg).resolve() == script.resolve() for arg in argv if 'linux_gate.py' in arg)
assert argv[-3:] == ['gate', '--label', 'P4-INTEGRATED']
rows = json.loads(subprocess.check_output(['docker', 'inspect', *ids], text=True))
assert {row['Id'] for row in rows} == set(ids)
steps = set()
for row in rows:
    labels = row['Config']['Labels']
    assert labels['trader.linux-gate.label'] == 'P4-INTEGRATED'
    assert labels['trader.linux-gate.key'] == 'c4c2f8cdce5c'
    assert labels['trader.linux-gate.step'] in {'pytest-A', 'pytest-B'}
    assert row['State']['Running']
    mounted = next(item['Source'] for item in row['Mounts'] if item['Destination'] == '/src')
    assert Path(mounted).resolve() == source.resolve()
    steps.add(labels['trader.linux-gate.step'])
assert steps == {'pytest-A', 'pytest-B'}
receipt = {'status': 'EXPLICIT_CANCELLATION_AFTER_SHARED_NATIVE_FAILURE_PROOF',
           'utc': datetime.now(timezone.utc).isoformat(), 'head': manifest['head'],
           'pid_verified': pid, 'source_verified': str(source), 'containers_verified': ids,
           'reason': 'ARM has 75 determinism pinned-byte failures; one identical first failure confirmed on native x64 (same actual hashes). Diagnose semantic leaves and repair only affected pins/code before a new authoritative source gate.',
           'acceptance_credit': 0, 'unaffected': ['original R14 thorough', 'completed current ARM raw RED', 'completed current P5 10000 raw GREEN', 'KR6 offline preparation']}
(out / 'whole-cancellation-request.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
subprocess.run([ps, '-NoProfile', '-NonInteractive', '-Command', 'Stop-Process -Id 34204 -ErrorAction Stop'], check=True)
stopped = subprocess.run(['docker', 'stop', '--time', '5', *ids], capture_output=True, text=True)
receipt.update(docker_stop_exit=stopped.returncode, docker_stop_output=stopped.stdout + stopped.stderr)
receipt['source_unchanged_after_stop'] = all(hashlib.sha256((source / name).read_bytes()).hexdigest() == pin for name, pin in manifest['files'].items())
(out / 'whole-cancellation-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
raise SystemExit(stopped.returncode)
