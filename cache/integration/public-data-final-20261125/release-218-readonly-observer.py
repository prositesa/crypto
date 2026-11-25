"""Bounded same-UID public deployment observation, no requests or mutations."""
import collections
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

recorder = Path('/data/recorder')
root = Path('/data/tape/public-market')
names = ('public_market_recorder.py', 'public_market_history.py', 'public_market_reconcile.py', 'public_deribit_recorder.py', 'public_liquidation_recorder.py', 'start-public-market.sh', 'start-recorder.sh', 'market-symbols.json', 'aggTrades-seed-plan.json')
now = time.time_ns() // 1_000_000
hashes = {name: hashlib.sha256((recorder / name).read_bytes()).hexdigest() for name in names}
errors = []

def process(path):
    raw = (path / 'stat').read_text()
    suffix = raw[raw.rfind(')') + 2:].split()
    return {'pid': int(path.name), 'ppid': int(suffix[1]), 'pgrp': int(suffix[2]), 'sid': int(suffix[3])}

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

day = dt.datetime.now(dt.UTC).strftime('%Y-%m-%d')
areas = {}
for area in ('bybit/linear', 'bybit/inverse', 'okx/all'):
    folder = root / 'liquidations' / area / day
    paths = sorted(folder.glob('*.jsonl.gz'), key=lambda path: path.stat().st_mtime_ns)[-80:]
    kinds = collections.Counter()
    latest = {}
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
            key = kind + (':' + product if isinstance(product, str) else '')
            if row.get('ts', 0) >= latest.get(key, {}).get('receive_ms', 0):
                latest[key] = {'receive_ms': row.get('ts'), 'source_timestamps_ms': row.get('source_timestamps_ms'), 'complete_market_coverage': row.get('complete_market_coverage'), 'published_scope': row.get('published_scope'), 'chunk_path': str(path), 'chunk_sha256': hashlib.sha256(packed).hexdigest(), 'row_sha256': hashlib.sha256(raw).hexdigest()}
    areas[area] = {'inspected_last_files': len(paths), 'compressed_bytes_read': total_bytes, 'kinds': dict(kinds), 'latest': latest}

print(json.dumps({'observed_utc': dt.datetime.fromtimestamp(now / 1000, dt.UTC).isoformat(), 'loadavg': Path('/proc/loadavg').read_text().strip(), 'uid': os.getuid(), 'payload_sha256': hashes, 'modes': modes, 'liquidation_areas': areas, 'read_errors': errors, 'scope': 'Readonly fixed payload hashes, exact7launcher/workerFLOCKs, last80chunks per public area; no provider calls/tests/restarts/deploy.'}, ensure_ascii=True))
