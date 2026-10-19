"""Laptop collector; sends read-only script via stdin and stores public frames locally."""
import collections
import hashlib
import json
import subprocess
from pathlib import Path

folder = Path(__file__).resolve().parent
remote = folder / 'capture_remote.py'
stream = folder / 'capture-stream.jsonl'
stderr = folder / 'capture-ssh.stderr.txt'
argv = ['ssh', '-T', '-i', 'C:/Users/NSDAA/.ssh/trader_vps_ed25519', '-o', 'BatchMode=yes',
        '-o', 'ConnectTimeout=10', 'trader@172.31.0.2', '/data/recorder/venv/bin/python', '-I', '-B', '-u', '-']
with stream.open('wb') as out, stderr.open('wb') as err:
    result = subprocess.run(argv, input=remote.read_bytes(), stdout=out, stderr=err, timeout=70)
if result.returncode:
    raise SystemExit(f'SSH capture failed: {result.returncode}; see {stderr.name}')

meta = None
out_files = {}
counts = collections.Counter()
coverage = {}
snapshots = {}
seq_last = {}
seq_gaps = []
try:
    with stream.open(encoding='utf-8') as src:
        for line in src:
            row = json.loads(line)
            if row['kind'] == 'capture_meta':
                meta = row
                continue
            venue = row.pop('venue')
            row.pop('kind')
            if venue not in out_files:
                out_files[venue] = (folder / f'{venue}.jsonl').open('w', encoding='utf-8', newline='\n')
                coverage[venue] = collections.Counter()
                snapshots[venue] = collections.Counter()
            out_files[venue].write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
            counts[venue] += 1
            try:
                message = json.loads(row['raw'])
            except ValueError:
                continue
            symbol = None
            snapshot = False
            if venue == 'binance':
                data = message.get('data') or {}
                if data.get('e') == 'bookTicker':
                    symbol = data.get('s')
            elif venue == 'bybit':
                if str(message.get('topic', '')).startswith('orderbook.1.'):
                    symbol = (message.get('data') or {}).get('s')
                    snapshot = message.get('type') == 'snapshot'
            elif venue == 'okx':
                if (message.get('arg') or {}).get('channel') == 'bbo-tbt' and message.get('data'):
                    symbol = message['arg'].get('instId')
                    snapshot = message.get('action') == 'snapshot'
            elif venue == 'kraken' and message.get('feed') in ('book', 'book_snapshot'):
                symbol = message.get('product_id')
                snapshot = message.get('feed') == 'book_snapshot'
                seq = message.get('seq')
                if isinstance(seq, int) and symbol:
                    previous = seq_last.get(symbol)
                    if not snapshot and (previous is None or seq != previous + 1):
                        seq_gaps.append({'source_index': row['source_index'], 'symbol': symbol,
                                         'previous': previous, 'actual': seq})
                    seq_last[symbol] = seq
            if symbol:
                coverage[venue][symbol] += 1
                if snapshot:
                    snapshots[venue][symbol] += 1
finally:
    for f in out_files.values():
        f.close()

receipt = {'remote_script_sha256': hashlib.sha256(remote.read_bytes()).hexdigest(),
           'ssh_argv': argv, 'ssh_exit_code': result.returncode, 'meta': meta,
           'frame_counts': dict(counts), 'data_coverage': {k: dict(v) for k, v in coverage.items()},
           'snapshots': {k: dict(v) for k, v in snapshots.items()}, 'kraken_seq_gaps': seq_gaps,
           'capture_files': {name: {'path': str(folder / f'{name}.jsonl'),
                                  'sha256': hashlib.sha256((folder / f'{name}.jsonl').read_bytes()).hexdigest(),
                                  'bytes': (folder / f'{name}.jsonl').stat().st_size}
                             for name in counts},
           'stream_sha256': hashlib.sha256(stream.read_bytes()).hexdigest(),
           'stream_bytes': stream.stat().st_size}
(folder / 'capture-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'frame_counts': dict(counts), 'coverage_counts': {k: len(v) for k, v in coverage.items()},
                  'kraken_snapshot_products': len(snapshots.get('kraken', {})),
                  'kraken_seq_gap_count': len(seq_gaps),
                  'venue_errors': {m['venue']: m['errors'] for m in meta['venues']},
                  'stream_bytes': stream.stat().st_size, 'receipt': str(folder / 'capture-receipt.json')}, indent=2))
