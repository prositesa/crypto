from pathlib import Path
import ctypes
import json
import subprocess
from datetime import datetime, timezone

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/continuation-20261024/linux-archives/P4-R14'
target_source = out / 'source'
ids = ['74652d3adec7c6ab8fa56106b74a473d9d270573f1466b2e2978ce278fc3b94f',
       '79093a08cd3c42cd97fbedc49a619ce393bdb1409c6090df1aa904dd52f2e1f3']
pid = 24696
ps = 'C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'
query = 'Get-CimInstance Win32_Process -Filter "ProcessId=24696" | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress'
proc = json.loads(subprocess.check_output([ps, '-NoProfile', '-NonInteractive', '-Command', query], text=True, encoding='utf-8'))
assert proc['ProcessId'] == pid
argc = ctypes.c_int()
shell32 = ctypes.WinDLL('shell32', use_last_error=True)
shell32.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
shell32.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
argv_ptr = shell32.CommandLineToArgvW(proc['CommandLine'], ctypes.byref(argc))
assert argv_ptr
argv = [argv_ptr[i] for i in range(argc.value)]
ctypes.WinDLL('kernel32').LocalFree(argv_ptr)
script = target_source / 'scripts/linux_gate.py'
assert any(Path(arg).resolve() == script.resolve() for arg in argv if 'linux_gate.py' in arg)
assert argv[-3:] == ['gate', '--label', 'P4-R14'], argv[-3:]
rows = json.loads(subprocess.check_output(['docker', 'inspect', *ids], text=True))
assert {row['Id'] for row in rows} == set(ids)
steps = set()
for row in rows:
    labels = row['Config']['Labels']
    assert labels['trader.linux-gate.label'] == 'P4-R14'
    assert labels['trader.linux-gate.key'] == 'c4c2f8cdce5c'
    assert labels['trader.linux-gate.step'] in {'pytest-A', 'pytest-B'}
    assert row['State']['Running']
    source = next(m['Source'] for m in row['Mounts'] if m['Destination'] == '/src')
    assert Path(source).resolve() == target_source.resolve()
    steps.add(labels['trader.linux-gate.step'])
assert steps == {'pytest-A', 'pytest-B'}
receipt = {'status': 'EXPLICIT_CANCELLATION_OF_KNOWN_FAILING_WHOLE_SOURCE',
           'utc': datetime.now(timezone.utc).isoformat(), 'head': '0525a5d58c96d1daa97ba9b26aceec191d2fb4e8',
           'pid_verified': pid, 'source_verified': str(target_source), 'containers_verified': ids,
           'reason': 'Independent KR1/MV8 full gates already prove unchanged shared UTF8/import/host-scope bytes fail; repair once and validate one coherent integration source.',
           'acceptance_credit': 0, 'unaffected': ['ARM step', 'THOROUGH label', 'KR5', 'H1/H2 focused Linux']}
(out / 'whole-cancellation-request.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
# Docker container names remain the native slot semaphore after parent exit, until these exact
# containers stop; killing the gate parent first prevents its queued tools worker starting.
subprocess.run([ps, '-NoProfile', '-NonInteractive', '-Command', 'Stop-Process -Id 24696 -ErrorAction Stop'], check=True)
stopped = subprocess.run(['docker', 'stop', '--time', '5', *ids], capture_output=True, text=True)
receipt['docker_stop_exit'] = stopped.returncode
receipt['docker_stop_output'] = stopped.stdout + stopped.stderr
(out / 'whole-cancellation-result.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
raise SystemExit(stopped.returncode)
