from pathlib import Path
import subprocess

lock = Path('C:/Users/NSDAA/CRYPTO/.git/sync-state/lock')
metadata = {}
if lock.exists():
    import json
    metadata = json.loads(lock.read_text(encoding='utf-8'))
pid = int(metadata.get('pid', 0))
result = subprocess.run(['tasklist.exe', '/FI', f'PID eq {pid}', '/FO', 'CSV', '/NH'], capture_output=True, text=True)
print({'pid': pid, 'returncode': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
source = Path('C:/Users/NSDAA/CRYPTO/scripts/sync_state.py').read_text(encoding='utf-8').splitlines()
for index, line in enumerate(source):
    if line.startswith('def pid_alive'):
        print('\n'.join(f'{i + 1}: {source[i]}' for i in range(index, min(len(source), index + 42))))
