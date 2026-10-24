from pathlib import Path
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
archive = root / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70'
for name in ['gate-P4-H4-V1-result.json', 'arm64-P4-V-ARM-result.json', 'P4-V-THOROUGH/result.json']:
    path = archive / name
    print(json.dumps({'file': name, 'result': json.loads(path.read_bytes()) if path.is_file() else 'PENDING'}), flush=True)
result = subprocess.run(['docker', 'ps', '--format', '{{.Names}}: {{.Status}}'], capture_output=True, text=True, encoding='utf-8', timeout=30)
print(json.dumps({'docker_ps_exit': result.returncode, 'running': result.stdout[-3000:], 'error': result.stderr[-400:]}), flush=True)
for name in ['trader-linux-slot-4', 'trader-linux-slot-1', 'trader-linux-slot-0']:
    top = subprocess.run(['docker', 'top', name, '-eo', 'pid,etime,pcpu,comm'], capture_output=True, text=True, encoding='utf-8', timeout=30)
    print(json.dumps({'container': name, 'top_exit': top.returncode, 'processes': top.stdout[-1600:]}), flush=True)
