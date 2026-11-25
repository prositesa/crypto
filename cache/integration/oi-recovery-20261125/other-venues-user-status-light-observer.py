"""Readonly exact-path metadata and published summaries only, no provider calls."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path

ROOT = Path('/data/archive')
LIMIT = 65536
DATASETS = {
    'bybit': ('klines_1m', 'funding', 'open_interest_1h'),
    'okx': ('candles_1m', 'funding', 'open_interest_1d', 'open_interest_1h'),
    'kraken': ('funding_1h', 'klines_1m', 'oi_5m', 'liqvol_1h', 'liqvol_1m'),
}

def emit(record):
    print(json.dumps(record), flush=True)

def observe(path, limit=LIMIT):
    emit({'reading_exact_path': str(path)})
    try:
        before = path.stat()
        row = {'path': str(path), 'exists': True, 'bytes': before.st_size,
               'mtime_utc': dt.datetime.fromtimestamp(before.st_mtime, dt.UTC).isoformat()}
        if before.st_size > limit:
            return {**row, 'content': 'UNKNOWN: exceeds bounded read limit', 'read_limit': limit}
        with path.open('rb') as stream:
            raw = stream.read(limit+1)
            after = os.fstat(stream.fileno())
        if len(raw) > limit:
            return {**row, 'content': 'UNKNOWN: grew beyond read bound'}
        try:
            value = json.loads(raw)
        except (ValueError, UnicodeError):
            value = raw.decode('utf-8', 'replace')
        return {**row, 'value': value, 'sha256': hashlib.sha256(raw).hexdigest(),
                'stable_at_read': (before.st_ino, before.st_size, before.st_mtime_ns) == (after.st_ino, after.st_size, after.st_mtime_ns)}
    except FileNotFoundError:
        return {'path': str(path), 'exists': False}
    except OSError as exc:
        return {'path': str(path), 'error': type(exc).__name__, 'detail': str(exc)}

emit({'observation_started_utc': dt.datetime.now(dt.UTC).isoformat(),
      'scope': 'exact published files only; no glob, directory inventory, ledger read, compressed files, API requests or mutation'})
emit({'record': observe(ROOT/'venues.enabled',4096)})
for venue, names in DATASETS.items():
    emit({'venue': venue, 'role': 'original_successful_pass_marker', 'record': observe(ROOT/'manifests'/(venue+'.complete'))})
    for name in names:
        emit({'venue': venue, 'dataset': name, 'role': 'published_plan_summary_not_download_count', 'record': observe(ROOT/'manifests'/(venue+'-'+name+'.summary.json'))})
emit({'observation_finished_utc': dt.datetime.now(dt.UTC).isoformat(),
      'interpretation': 'A complete marker only proves its recorded successful pass, not current-plan/all-history completion. Summary rows count planned files, not downloaded files. No percentage inferred.'})
