"""Bounded read-only production public recorder evidence; no network requests."""
import ast
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import time

NOW = time.time_ns() // 1_000_000
ROOT = Path('/data/tape')

def iso(stamp):
    return dt.datetime.fromtimestamp(stamp / 1000, dt.UTC).isoformat() if isinstance(stamp, (int, float)) else None

def tail(path, limit):
    try:
        with path.open('rb') as handle:
            handle.seek(0, 2)
            total = handle.tell()
            handle.seek(max(0, total - limit))
            raw = handle.read(limit)
        if total > limit:
            raw = raw.partition(b'\n')[2]
        return raw, {'size': total, 'mtime_ms': path.stat().st_mtime_ns // 1_000_000, 'read_bound': limit}
    except OSError as exc:
        return b'', {'error': type(exc).__name__}

def rows(path, limit):
    raw, meta = tail(path, limit)
    result = []
    for line in raw.splitlines():
        try:
            result.append(json.loads(line))
        except (ValueError, UnicodeError):
            continue
    return result, meta

source = Path('/data/recorder/tape_recorder.py').read_bytes()
tree = ast.parse(source)
source_functions = {}
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in {'poll_symbol', 'poll_statistics', 'perpetual_symbols', 'http_get', 'fetch'}:
        text = ast.get_source_segment(source.decode('utf-8'), node)
        source_functions[node.name] = {'line': node.lineno, 'sha256': hashlib.sha256(text.encode()).hexdigest()}

day = dt.datetime.now(dt.UTC).strftime('%Y-%m-%d')
bookrows, bookmeta = rows(ROOT / 'books/um' / (day + '.jsonl'), 2 * 1024 * 1024)
book = bookrows[-1] if bookrows else {}
book_symbols = {row.get('symbol') for row in book.get('rows', []) if isinstance(row, dict)}
depthrows, depthmeta = rows(ROOT / 'depth/um' / (day + '.jsonl'), 4 * 1024 * 1024)
recent_depth = {row.get('s'): row.get('rt') for row in depthrows if isinstance(row, dict) and NOW - row.get('rt', 0) <= 3600000}
metrics = {}
oi_all = []
for path in sorted((ROOT / 'futures_data/open_interest').glob('*.jsonl')):
    saved, meta = rows(path, 4096)
    latest = max((row.get('timestamp', 0) for row in saved if isinstance(row, dict)), default=0)
    item = {'symbol': path.stem, 'latest_ms': latest, 'latest_utc': iso(latest), 'age_days': round((NOW - latest) / 86400000, 4) if latest else None, 'mtime_utc': iso(meta.get('mtime_ms')), 'present_latest_book': path.stem in book_symbols, 'recent_depth_receive_ms': recent_depth.get(path.stem)}
    oi_all.append(item)
for symbol in ('BTCUSDT', 'ETHUSDT', 'HYPEUSDC', 'PREDICTUSDT', 'TRXUSDC'):
    metrics[symbol] = {}
    for metric in ('open_interest', 'taker_ratio', 'basis'):
        saved, meta = rows(ROOT / 'futures_data' / metric / (symbol + '.jsonl'), 4096)
        latest = max((row.get('timestamp', 0) for row in saved if isinstance(row, dict)), default=0)
        metrics[symbol][metric] = {'latest_ms': latest, 'latest_utc': iso(latest), 'mtime_utc': iso(meta.get('mtime_ms')), 'last_keys': sorted(saved[-1]) if saved and isinstance(saved[-1], dict) else []}

lograw, logmeta = tail(ROOT / 'recorder.log', 2 * 1024 * 1024)
loglines = lograw.decode('utf-8', errors='replace').splitlines()
selected = []
last_passes = [line for line in loglines if 'statistics pass:' in line][-6:]
status_counts = collections.Counter()
per_symbol = collections.defaultdict(list)
for line in loglines:
    if '/futures/data/' in line:
        hit = re.search(r'HTTP (\d+) on (/futures/data/\w+)', line)
        if hit:
            status_counts[hit.group(1) + ' ' + hit.group(2)] += 1
        for symbol in ('BTCUSDT', 'ETHUSDT', 'HYPEUSDC', 'PREDICTUSDT', 'TRXUSDC'):
            if "'" + symbol + "'" in line:
                per_symbol[symbol].append(line)
    elif ('statistics ' in line or 'rate limited ' in line) and ('BTCUSDT' in line or 'ETHUSDT' in line):
        selected.append(line)

result = {
    'observed_utc': iso(NOW), 'remote_uid': os.getuid(), 'loadavg': Path('/proc/loadavg').read_text().strip(),
    'source_sha256': hashlib.sha256(source).hexdigest(), 'source_functions': source_functions,
    'prior_snapshot': 'public-market-20261124/readonly-oi-history-20261124-2321.json',
    'metric_samples': metrics,
    'oi_existing_file_count': len(oi_all),
    'oi_fresh_le_1h': [row['symbol'] for row in oi_all if row['latest_ms'] and NOW - row['latest_ms'] <= 3600000],
    'oi_existing_with_recent_depth_count': sum(bool(row['recent_depth_receive_ms']) for row in oi_all),
    'oi_existing_in_latest_book_count': sum(row['present_latest_book'] for row in oi_all),
    'oi_stale_gt_24h_with_recent_depth_count': sum(bool(row['recent_depth_receive_ms']) and NOW - row['latest_ms'] > 86400000 for row in oi_all),
    'oi_absent_latest_book_count': sum(not row['present_latest_book'] for row in oi_all),
    'oi_stale_active_examples': [row for row in oi_all if row['recent_depth_receive_ms'] and NOW - row['latest_ms'] > 86400000][:8],
    'oi_missing_book_examples': [row for row in oi_all if not row['present_latest_book']][:8],
    'focus_activity': {symbol: {'present_latest_book': symbol in book_symbols, 'recent_depth_receive_utc': iso(recent_depth.get(symbol))} for symbol in metrics},
    'book': {'meta': bookmeta, 'received_utc': iso(book.get('rt')), 'symbol_count': len(book_symbols)},
    'depth': {'meta': depthmeta, 'recent_symbols_in_bounded_tail': len(recent_depth)},
    'log': {'meta': logmeta, 'statistics_passes': last_passes, 'futures_data_http_counts_in_bounded_tail': dict(status_counts), 'focused_http_lines': {symbol: lines[-6:] for symbol, lines in per_symbol.items()}, 'focused_other_warning_lines': selected[-8:]},
    'limitations': ['No provider requests; error response body was discarded by recorder source.', 'Depth evidence establishes actively polled TRADING symbols at source lookup; latest book absence alone does not prove delisting.', 'Existing OI filenames are historical inventory, not current active-symbol denominator.', 'Only bounded file tails read; no full-day payload or log scan.'],
    'no_production_mutation_or_test': True,
}
print(json.dumps(result, ensure_ascii=True))
