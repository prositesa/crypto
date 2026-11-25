"""One bounded readonly router metadata snapshot; no provider requests."""
import collections
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

ROOT = Path('/data/archive')
STATE = ROOT / 'manifests'
NOW = time.time()
DAY = dt.datetime.now(dt.UTC).strftime('%Y-%m-%d')
BUDGET = 64 * 1024 * 1024
result = {'observed_utc': dt.datetime.now(dt.UTC).isoformat(), 'loadavg': Path('/proc/loadavg').read_text().strip(), 'venues': {}, 'live': {}, 'liquidations': {}, 'sources': {}}

def body(path, limit=16*1024*1024):
    global BUDGET
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if before.st_size > limit or before.st_size > BUDGET:
            raise ValueError('bounded file read refused: ' + str(before.st_size))
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    BUDGET -= len(raw)
    if len(raw) > limit:
        raise ValueError('file grew beyond read bound')
    return raw, {'bytes': len(raw), 'mtime_utc': dt.datetime.fromtimestamp(after.st_mtime, dt.UTC).isoformat(), 'stable_at_read': (before.st_ino, before.st_size, before.st_mtime_ns) == (after.st_ino, after.st_size, after.st_mtime_ns), 'sha256': hashlib.sha256(raw).hexdigest()}

def small(path):
    try:
        raw, meta = body(path, 256*1024)
        try:
            value = json.loads(raw)
        except ValueError:
            value = raw.decode('utf-8', 'replace')
        return {'value': value, **meta}
    except (OSError, ValueError) as exc:
        return {'error': type(exc).__name__, 'detail': str(exc)}

def tail(path, limit=32768):
    try:
        with path.open('rb') as stream:
            state = os.fstat(stream.fileno())
            stream.seek(max(0, state.st_size-limit))
            raw = stream.read(limit)
        if state.st_size > limit:
            raw = raw.partition(b'\n')[2]
        return raw, {'bytes': state.st_size, 'mtime_utc': dt.datetime.fromtimestamp(state.st_mtime, dt.UTC).isoformat(), 'age_s': round(time.time()-state.st_mtime, 3)}
    except OSError as exc:
        return b'', {'error': type(exc).__name__, 'detail': str(exc)}

for venue in ('bybit','okx','kraken'):
    item = {'complete_marker': small(STATE / (venue+'.complete')), 'datasets': {}}
    summaries = sorted(STATE.glob(venue+'-*.summary.json'))
    if len(summaries) > 32:
        item['error'] = 'summary name count exceeds32 bound'
        summaries = []
    for summary in summaries:
        name = summary.name.removesuffix('.summary.json')
        dataset = {'summary': small(summary)}
        try:
            manifest, manifest_meta = body(summary.with_name(name+'.jsonl'))
            rows = [json.loads(line) for line in manifest.splitlines() if line]
            keys = {row['key'] for row in rows}
            dataset['plan_snapshot'] = manifest_meta
            published = dataset['summary']['value']
            dataset['plan_matches_summary'] = published.get('rows') == len(rows) and published.get('sha256') == manifest_meta['sha256']
            dataset['plan_distinct_keys'] = len(keys)
            ledger, ledger_meta = body(summary.with_name(name+'.done.jsonl'))
            done = {}
            malformed = 0
            for line in ledger.splitlines():
                try:
                    record = json.loads(line)
                    done[record['key']] = record
                except (ValueError, KeyError, TypeError):
                    malformed += 1
            matched = keys.intersection(done)
            dataset.update({'ledger_snapshot': ledger_meta, 'ledger_distinct_keys': len(done), 'current_plan_keys_in_ledger': len(matched), 'current_plan_keys_not_in_ledger': len(keys-matched), 'malformed_ledger_lines': malformed, 'ledger_last_records': list(done.values())[-2:]})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            dataset['count_error'] = {'type': type(exc).__name__, 'detail': str(exc)}
        item['datasets'][name] = dataset
    result['venues'][venue] = item

result['venues_log'] = dict(zip(('tail_bytes', 'metadata'), tail(ROOT/'venues.log', 48000)))
result['venues_log']['tail_bytes'] = result['venues_log']['tail_bytes'].decode('utf-8','replace').splitlines()[-50:]
result['enabled'] = small(ROOT/'venues.enabled')
for name in ('venues.py','mirror.py'):
    result['sources'][str(ROOT/name)] = small(ROOT/name)
    value = result['sources'][str(ROOT/name)]
    value.pop('value', None)
for name in ('bybit','okx','kraken-btc-eth','kraken-other'):
    raw, meta = tail(Path('/data/tape/xv')/name/(DAY+'.jsonl'))
    rows = []
    for line in raw.splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    result['live'][name] = {**meta, 'last_two_rows': rows[-2:]}

for area in ('bybit/linear','bybit/inverse','okx/all'):
    folder = Path('/data/tape/public-market/liquidations')/area/DAY
    files = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if len(files) >= 20000:
                    raise ValueError('bounded daily directory count exceeded')
                if entry.name.endswith('.jsonl.gz'):
                    files.append((entry.stat().st_mtime_ns, Path(entry.path)))
        latest = {}
        kinds = collections.Counter()
        for _, path in sorted(files)[-20:]:
            with gzip.open(path,'rb') as stream:
                raw = stream.read(256*1024+1)
            if len(raw)>256*1024:
                raise ValueError('bounded gzip chunk exceeded')
            for line in raw.splitlines():
                row = json.loads(line)
                kind = row['kind']
                kinds[kind] += 1
                stamp = row.get('ts')
                record = {key: row[key] for key in ('ts','source_timestamps_ms','error','ready','published_scope','complete_market_coverage') if key in row}
                if kind not in latest or (isinstance(stamp, int) and stamp > latest[kind].get('ts',0)):
                    latest[kind] = record
        result['liquidations'][area] = {'today_chunk_count': len(files), 'inspected_latest_chunks': min(20,len(files)), 'kinds_in_sample': dict(kinds), 'latest_in_sample': latest}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result['liquidations'][area] = {'error': type(exc).__name__, 'detail': str(exc)}

raw, meta = tail(Path('/data/tape/kraken/trades')/(DAY+'.jsonl'), 128*1024)
kinds = collections.Counter()
latest_rt = None
for line in raw.splitlines():
    try:
        row = json.loads(line)
        latest_rt = row.get('rt', latest_rt)
        for trade in row.get('m',{}).get('trades',[]):
            kinds[str(trade.get('type'))] += 1
    except (ValueError, TypeError, AttributeError):
        pass
result['liquidations']['kraken/trades'] = {**meta, 'latest_receive_in_tail': latest_rt, 'trade_types_in_tail': dict(kinds)}
result['deribit_history'] = {path.name: small(path) for path in sorted((STATE/'public-history').glob('dvol-*.json'))[:16]}
result['public_progress'] = {str(path.relative_to('/data/tape/public-market')): small(path) for path in sorted(Path('/data/tape/public-market/progress/streams').glob('*.json'))[:8]}
result['scope'] = 'READONLY; bounded known metadata/files only, no network/provider requests, no signals/tests/restart. Ledger counts are recorded completion against the published plan, not a physical-file checksum census or complete-source-history proof. Marker proves only its original completed pass.'
result['read_finished_utc'] = dt.datetime.now(dt.UTC).isoformat()
print(json.dumps(result))
