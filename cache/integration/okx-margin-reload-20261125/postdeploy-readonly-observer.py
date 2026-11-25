"""Bounded same-UID public deployment observation, no requests or mutations."""
import collections
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time

recorder = Path('/data/recorder')
root = Path('/data/tape/public-market')
names = ('public_market_recorder.py', 'public_market_history.py', 'public_market_reconcile.py', 'public_deribit_recorder.py', 'public_liquidation_recorder.py', 'start-public-market.sh', 'start-recorder.sh', 'market-symbols.json', 'aggTrades-seed-plan.json')
now = time.time_ns() // 1_000_000
boot_epoch = next(int(line.split()[1]) for line in Path('/proc/stat').read_text().splitlines() if line.startswith('btime '))
clock_ticks = os.sysconf('SC_CLK_TCK')
hashes = {name: hashlib.sha256((recorder / name).read_bytes()).hexdigest() for name in names}
print('readonly observer:9hashes read', file=sys.stderr, flush=True)
errors = []

def process(path):
    raw = (path / 'stat').read_text()
    suffix = raw[raw.rfind(')') + 2:].split()
    return {'pid': int(path.name), 'ppid': int(suffix[1]), 'pgrp': int(suffix[2]), 'sid': int(suffix[3]), 'start_epoch_ms': int((boot_epoch + int(suffix[19]) / clock_ticks) * 1000)}

def locks(path):
    result = []
    for fd in (path / 'fd').iterdir():
        try:
            target = os.readlink(fd)
            if target.startswith(('/data/recorder/public-market-run/', '/data/tape/public-market/', '/data/archive/')) and target.endswith('.lock'):
                info = (path / 'fdinfo' / fd.name).read_text()
                if any('FLOCK' in line and 'WRITE' in line for line in info.splitlines()):
                    st = fd.stat()
                    result.append({'path': target, 'fd': fd.name, 'dev': st.st_dev, 'ino': st.st_ino, 'flock_write': True})
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass
    return result

stats = {}
launchers = {}
for path in Path('/proc').iterdir():
    if not path.name.isdecimal():
        continue
    try:
        if path.stat().st_uid != os.getuid():
            continue
        facts = process(path)
        stats[facts['pid']] = facts
        try:
            owner = os.readlink(path / 'fd/9')
        except (FileNotFoundError, PermissionError):
            continue
        if owner.startswith('/data/recorder/public-market-run/') and owner.endswith('.launcher.lock'):
            mode = Path(owner).name.removesuffix('.launcher.lock')
            argv = (path / 'cmdline').read_bytes().decode('utf-8').strip('\0').split('\0')
            launchers[mode] = {**facts, 'argv': argv, 'locks': locks(path)}
    except (OSError, ValueError) as exc:
        errors.append(type(exc).__name__)

modes = {}
for mode in ('live', 'ratios', 'history', 'archive', 'reconcile', 'deribit', 'liquidations'):
    launcher = launchers.get(mode)
    children = []
    if launcher:
        for pid, facts in stats.items():
            if facts['ppid'] != launcher['pid']:
                continue
            path = Path('/proc') / str(pid)
            try:
                argv = (path / 'cmdline').read_bytes().decode('utf-8').strip('\0').split('\0')
                expected = {'live': 'public_market_recorder.py', 'ratios': 'public_market_recorder.py', 'history': 'public_market_recorder.py', 'archive': 'public_market_history.py', 'reconcile': 'public_market_reconcile.py', 'deribit': 'public_deribit_recorder.py', 'liquidations': 'public_liquidation_recorder.py'}[mode]
                if '/data/recorder/' + expected in argv:
                    children.append({**facts, 'argv': argv, 'locks': locks(path)})
            except (OSError, ValueError) as exc:
                errors.append(type(exc).__name__)
    modes[mode] = {'launcher': launcher, 'workers': children}

collector_workers = modes['liquidations']['workers']
print('readonly observer:7modes discovered', file=sys.stderr, flush=True)
collector_start = collector_workers[0]['start_epoch_ms'] if len(collector_workers) == 1 else now
day = dt.datetime.now(dt.UTC).strftime('%Y-%m-%d')
areas = {}
for area in ('bybit/linear', 'bybit/inverse', 'okx/all'):
    folder = root / 'liquidations' / area / day
    ordered = sorted(folder.glob('*.jsonl.gz'), key=lambda path: path.stat().st_mtime_ns)
    post_paths = [path for path in ordered if path.stat().st_mtime_ns // 1_000_000 >= collector_start]
    paths = sorted(set(post_paths[:8] + ordered[-12:]), key=lambda path: path.stat().st_mtime_ns)
    kinds = collections.Counter()
    latest = {}
    post_new_worker_kinds = collections.Counter()
    post_new_worker_ack_products = set()
    empty_margin_liquidations = []
    total_bytes = 0
    for path in paths:
        if path.stat().st_size > 4 * 1024 * 1024:
            errors.append('oversize_chunk_skipped')
            continue
        packed = path.read_bytes()
        total_bytes += len(packed)
        with gzip.GzipFile(fileobj=__import__('io').BytesIO(packed)) as handle:
            body = handle.read(8 * 1024 * 1024 + 1)
        if len(body) > 8 * 1024 * 1024:
            errors.append('oversize_unpacked_chunk_skipped')
            continue
        for raw in body.splitlines():
            row = json.loads(raw)
            kind = row.get('kind')
            kinds[kind] += 1
            data = row.get('data')
            product = data.get('arg', {}).get('instType') if isinstance(data, dict) else None
            post_new_worker = row.get('ts', 0) >= collector_start
            if post_new_worker:
                post_new_worker_kinds[kind] += 1
                if kind == 'subscribed' and product:
                    post_new_worker_ack_products.add(product)
                if kind == 'liquidations' and product == 'MARGIN' and isinstance(data, dict):
                    for item in data.get('data', []):
                        if not isinstance(item, dict):
                            continue
                        for detail in item.get('details', []):
                            if isinstance(detail, dict) and detail.get('ccy') == '':
                                empty_margin_liquidations.append({'receive_ms': row.get('ts'), 'source_timestamp_ms': detail.get('ts'), 'instType': item.get('instType'), 'instId': item.get('instId'), 'ccy': detail.get('ccy'), 'size': detail.get('sz'), 'kind': kind, 'chunk_path': str(path), 'chunk_sha256': hashlib.sha256(packed).hexdigest(), 'row_sha256': hashlib.sha256(raw).hexdigest()})
            key = kind + (':' + product if isinstance(product, str) else '')
            if row.get('ts', 0) >= latest.get(key, {}).get('receive_ms', 0):
                latest[key] = {'receive_ms': row.get('ts'), 'source_timestamps_ms': row.get('source_timestamps_ms'), 'complete_market_coverage': row.get('complete_market_coverage'), 'published_scope': row.get('published_scope'), 'chunk_path': str(path), 'chunk_sha256': hashlib.sha256(packed).hexdigest(), 'row_sha256': hashlib.sha256(raw).hexdigest()}
    areas[area] = {'inspected_last_files': len(paths), 'compressed_bytes_read': total_bytes, 'kinds': dict(kinds), 'latest': latest, 'post_new_worker_kinds': dict(post_new_worker_kinds), 'post_new_worker_ack_products': sorted(post_new_worker_ack_products), 'post_new_worker_empty_ccy_MARGIN_liquidations': empty_margin_liquidations[-4:]}
    print('readonly observer:area '+area+' read', file=sys.stderr, flush=True)

def public_tape_tail(area):
    path = Path('/data/tape') / area / (day + '.jsonl')
    try:
        with path.open('rb') as handle:
            handle.seek(0, 2)
            size = handle.tell()
            handle.seek(max(0, size - 512 * 1024))
            body = handle.read(512 * 1024)
        if size > 512 * 1024:
            body = body.partition(b'\n')[2]
        parsed = []
        for line in body.splitlines():
            try:
                parsed.append(json.loads(line))
            except (ValueError, UnicodeError):
                pass
        types = collections.Counter()
        for row in parsed:
            frame = row.get('m', {})
            if isinstance(frame, dict):
                trades = frame.get('trades', [])
                if isinstance(trades, list):
                    types.update(item.get('type', 'unknown') for item in trades if isinstance(item, dict))
                if frame.get('type'):
                    types[frame['type']] += 1
        return {'path': str(path), 'bytes': size, 'mtime_epoch_ms': path.stat().st_mtime_ns // 1_000_000, 'latest_receive_ms_in_bounded_tail': max((row.get('rt', 0) for row in parsed if isinstance(row, dict)), default=0), 'tail_rows': len(parsed), 'trade_types': dict(types)}
    except OSError as exc:
        return {'error': type(exc).__name__}

existing_tape = {area: public_tape_tail(area) for area in ('liquidations/um', 'liquidations/cm', 'kraken/trades')}

print(json.dumps({'observed_utc': dt.datetime.fromtimestamp(now / 1000, dt.UTC).isoformat(), 'loadavg': Path('/proc/loadavg').read_text().strip(), 'uid': os.getuid(), 'payload_sha256': hashes, 'modes': modes, 'liquidation_areas': areas, 'old_collector10755_proc_exists': Path('/proc/10755').exists(), 'new_collector_start_epoch_ms_from_proc': collector_start, 'binance_kraken_tape': existing_tape, 'read_errors': errors, 'scope': 'Readonly fixed9payload hashes, exact7launcher/workerFLOCKs, first8new+last12chunks per public area, bounded512KiB Binance/Kraken tape tails; no provider calls/tests/restarts/deploy.'}, ensure_ascii=True))
