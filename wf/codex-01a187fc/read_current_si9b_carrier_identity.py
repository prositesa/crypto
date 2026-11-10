"""Fixed-target read-only identity projection; no remote file or role operation."""
from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
U = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
output = U / 'ROOT_CURRENT_CARRIER_READONLY_IDENTITY.json'
assert not output.exists()
source = '''import json, os, socket, stat, sys
s = os.stat('/data', follow_symlinks=False)
print(json.dumps({'hostname': socket.gethostname(), 'platform': sys.platform,
'machine': os.uname().machine, 'python': list(sys.version_info[:3]),
'resuid': list(os.getresuid()), 'resgid': list(os.getresgid()),
'data': [s.st_dev,s.st_ino,s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode)],
'data_is_directory': stat.S_ISDIR(s.st_mode)}, sort_keys=True))
'''
argv = ['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes', '-p', '22',
        '-i', 'C:/Users/NSDAA/.ssh/trader_vps_ed25519', 'trader@172.31.0.3', 'python3 -I -']
done = subprocess.run(argv, input=source.encode('utf-8'), capture_output=True, timeout=30)
record = {'scope': 'FIXED_POINT_READ_ONLY_IDENTITY_NOT_TRANSPORT_OR_ROLE_ACCEPTANCE',
          'target': 'trader@172.31.0.3:22', 'exit': done.returncode,
          'source_sha256': hashlib.sha256(source.encode('utf-8')).hexdigest(),
          'stdout_sha256': hashlib.sha256(done.stdout).hexdigest(),
          'stderr_sha256': hashlib.sha256(done.stderr).hexdigest()}
if done.returncode == 0:
    value = json.loads(done.stdout)
    assert set(value) == {'hostname','platform','machine','python','resuid','resgid','data','data_is_directory'}
    record['actual'] = value
else:
    record['status'] = 'HOLD_READ_ONLY_PROBE_FAILED_NO_REMOTE_EFFECTS'
output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record))
raise SystemExit(done.returncode)
