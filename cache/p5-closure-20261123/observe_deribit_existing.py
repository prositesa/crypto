"""Read existing compressed Deribit observations; no provider requests or product edits."""
from pathlib import Path
import json
import subprocess

area = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/public-market-20261124')
remote = r'''
from datetime import datetime, timezone
from pathlib import Path
import gzip, heapq, json, os
now = datetime.now(timezone.utc)
folder = Path('/data/tape/public-market/options/deribit') / now.strftime('%Y-%m-%d')
count = 0
def candidates():
    global count
    with os.scandir(folder) as entries:
        for item in entries:
            if item.is_file(follow_symlinks=False) and item.name.endswith('.jsonl.gz'):
                count += 1
                stat = item.stat(follow_symlinks=False)
                yield (stat.st_mtime_ns, item.name, stat.st_size)
latest = heapq.nlargest(4, candidates())
rows = []
for mtime, name, size in latest:
    path = folder / name
    with gzip.open(path, 'rb') as stream:
        line = stream.readline(65537)
    row = dict(path=str(path), mtime_ns=mtime, compressed_bytes=size)
    if len(line) <= 65536:
        data = json.loads(line)
        row['record'] = {k:data[k] for k in ('ts','kind','currency','observed_gap','source_trade_count') if k in data}
    else:
        row['record'] = 'first row exceeds bounded observation; metadata only'
    rows.append(row)
print(json.dumps(dict(utc=now.isoformat(), folder=str(folder), file_count=count, latest=rows)))
'''
compile(remote, '<read-only-deribit-observer>', 'exec')
argv = ['C:/Windows/System32/OpenSSH/ssh.exe', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8',
        'trader@172.31.0.2', '/usr/local/bin/python3.14', '-I', '-']
run = subprocess.run(argv, input=remote.encode('utf-8'), capture_output=True)
(area / 'production-deribit-existing.stdout.txt').write_bytes(run.stdout)
(area / 'production-deribit-existing.stderr.txt').write_bytes(run.stderr)
(area / 'production-deribit-existing-process.json').write_text(json.dumps(dict(argv=argv, exit=run.returncode,
    provider_request=False, product_modified=False), indent=2) + '\n', encoding='utf-8')
run.check_returncode()
result = json.loads(run.stdout)
(area / 'production-deribit-existing.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result))
