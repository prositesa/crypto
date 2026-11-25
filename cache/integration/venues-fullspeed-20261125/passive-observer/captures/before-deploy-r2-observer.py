"""Bounded passive DATA ONLY; no product imports, providers, owners or mutations."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

KIND = 'CONTINUITY_PASSIVE_DATA_ONLY_NOT_ADMISSION'
TAPE = Path('/data/tape')
ARCHIVE = Path('/data/archive')
EXPECTED = {
    '/data/archive/venues.py': 'e18120cbbd70f4496358d869434ef21599e038164e8dd7920261f0dcb59a42db',
    '/data/recorder/tape_recorder.py': 'adf41be3bb3fe04dd5ef62be016dac3b02af225d5746eb0ee5ef563c6de95e19',
    '/data/recorder/restart_tape_recorder.py': '6e6cd76abae781222dbb9e011f61652b1bd0f9a916573bbff8ab9044dbd85434',
}


def read_tail(path, limit=8192):
    try:
        with path.open("rb") as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - limit))
            raw = stream.read(limit)
        if size > limit:
            raw = raw.partition(b"\n")[2]
        return raw, {"size": size, "mtime_ms": path.stat().st_mtime_ns // 1_000_000}
    except OSError as exc:
        return b"", {"error": type(exc).__name__}


def clock():
    return {'wall_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def metadata(path):
    value = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(value.st_mode):
        raise ValueError('known path is not a regular file')
    return {'path': str(path), 'dev': value.st_dev, 'inode': value.st_ino,
            'size': value.st_size, 'mtime_ns': value.st_mtime_ns,
            'mtime_ms': value.st_mtime_ns // 1_000_000}


def same_file(before, after):
    return all(before[key] == after[key] for key in ('dev', 'inode'))


def regular_tail(path, limit=8192):
    began = clock()
    try:
        before = metadata(path)
        raw, sampled = read_tail(path, limit)
        after = metadata(path)
        if 'error' in sampled:
            return b'', {'path': str(path), **sampled, 'read_begin': began, 'read_end': clock()}
        return raw, {**sampled, 'path': str(path), 'before': before, 'after': after,
                     'same_inode_at_recheck': same_file(before, after),
                     'stable_size_mtime_at_recheck': before == after,
                     'read_begin': began, 'read_end': clock(), 'tail_limit': limit,
                     'tail_bytes': len(raw), 'tail_sha256': digest(raw),
                     'tail_offset': sampled['size'] - len(raw) if len(raw) <= sampled['size'] else None,
                     'tail_ends_in_newline': raw.endswith(b'\n')}
    except (OSError, ValueError) as exc:
        return b'', {'path': str(path), 'error': type(exc).__name__,
                     'read_begin': began, 'read_end': clock()}


def regular_prefix(path, limit):
    began = clock()
    try:
        before = metadata(path)
        with path.open('rb') as stream:
            raw = stream.read(limit)
        after = metadata(path)
        return raw, {'before': before, 'after': after, 'read_begin': began,
                     'read_end': clock(), 'bytes_read': len(raw), 'limit': limit,
                     'same_inode_at_recheck': same_file(before, after),
                     'stable_size_mtime_at_recheck': before == after,
                     'sha256': digest(raw),
                     'whole_file_read': before == after and len(raw) == before['size']}
    except (OSError, ValueError) as exc:
        return b'', {'path': str(path), 'error': type(exc).__name__,
                     'read_begin': began, 'read_end': clock()}


def metric(path):
    raw, meta = regular_tail(path)
    rows = []
    for line in raw.splitlines():
        try:
            row = json.loads(line)
            if isinstance(row, dict) and isinstance(row.get('timestamp'), int):
                rows.append(row)
        except (ValueError, UnicodeError):
            pass
    latest = max((row['timestamp'] for row in rows), default=0)
    prefix, prefix_meta = regular_prefix(path, 4096)
    return {**meta, 'latest_ms': latest,
            'latest_utc': dt.datetime.fromtimestamp(latest / 1000, dt.UTC).isoformat() if latest else None,
            'tail_rows': rows[-2:], 'latest_json_row': max(rows, key=lambda row: row['timestamp']) if rows else None,
            'prefix4096_sha256': digest(prefix) if 'error' not in prefix_meta else None,
            'prefix': prefix_meta}


def recovery_gap(path):
    raw, meta = regular_prefix(path, 65536)
    rows = []
    for line in raw.splitlines()[-3:]:
        try:
            rows.append(json.loads(line))
        except (ValueError, UnicodeError):
            pass
    return {**meta, 'full_sha256': meta.get('sha256') if meta.get('whole_file_read') else None,
            'latest_bounded_rows': rows, 'complete_small_file_hash': bool(meta.get('whole_file_read'))}


def source(path, expected):
    raw, meta = regular_prefix(path, 262144)
    full = meta.get('sha256') if meta.get('whole_file_read') else None
    return {**meta, 'expected_sha256': expected, 'full_sha256': full,
            'matches_expected': full == expected,
            'meaning': 'Disk bytes only; no loaded-code or owner admission claim.'}


def log_tail(path):
    raw, meta = regular_tail(path, 32768)
    return {**meta, 'text': raw.decode('utf-8', 'replace'),
            'scope': 'Last32KiB only; offset/hash is a point sample, not a whole log or ledger.'}


def reserve(path):
    began = clock()
    try:
        value = os.statvfs(path)
        total, free = value.f_frsize * value.f_blocks, value.f_frsize * value.f_bavail
        return {'path': str(path), 'read_begin': began, 'read_end': clock(),
                'total_bytes': total, 'available_unprivileged_bytes': free,
                'pause_below_bytes': total * 0.10 + 20 * 10**9,
                'resume_above_bytes': total * 0.10 + 30 * 10**9,
                'meaning': 'Observed free space; guard state is not observed or changed.'}
    except OSError as exc:
        return {'path': str(path), 'error': type(exc).__name__, 'read_begin': began, 'read_end': clock()}


def small_kernel(path, limit):
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('fixed kernel input exceeds bound')
    return raw


def rx_sample():
    try:
        route = small_kernel(Path('/proc/net/route'), 8192)
        choices = []
        for line in route.decode('ascii').splitlines()[1:]:
            fields = line.split()
            if len(fields) < 11 or fields[1] != '00000000' or fields[7] != '00000000':
                continue
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}', fields[0]):
                raise ValueError('unsafe default interface name')
            if int(fields[3], 16) & 1:
                choices.append((int(fields[6]), fields[0], fields[3]))
        if not choices:
            raise ValueError('no bounded IPv4 default interface')
        cost, interface, flags = min(choices)
        path = Path('/sys/class/net') / interface / 'statistics/rx_bytes'
        boot = small_kernel(Path('/proc/sys/kernel/random/boot_id'), 64).decode('ascii').strip()
        if not re.fullmatch(r'[0-9a-f-]{36}', boot):
            raise ValueError('invalid bounded boot identity')
        began = clock()
        raw = small_kernel(path, 32)
        ended = clock()
        text = raw.decode('ascii').strip()
        if not re.fullmatch(r'[0-9]{1,20}', text) or int(text) >= 2**64:
            raise ValueError('invalid rx byte counter')
        return {'interface': interface, 'path': str(path), 'rx_bytes': int(text),
                'counter_read_begin': began, 'counter_read_end': ended,
                'boot_id': boot, 'route_sha256': digest(route), 'route_bytes': len(route),
                'default_route_metric': cost, 'default_route_flags': flags,
                'scope': 'Aggregate production network namespace interface RX, including unrelated traffic and this SSH; not download-only throughput.'}
    except (OSError, ValueError, UnicodeError, IndexError) as exc:
        return {'error': type(exc).__name__, 'scope': 'No valid counter or rate inferred.'}


def main():
    began = clock()
    rx = rx_sample()
    metrics = {}
    gaps = {}
    for symbol in ('BTCUSDT', 'ETHUSDT'):
        metrics[symbol] = {name: metric(TAPE / 'futures_data' / name / (symbol + '.jsonl'))
                           for name in ('open_interest', 'taker_ratio', 'basis')}
        gaps[symbol] = {name: recovery_gap(TAPE / 'futures_data/recovery_gaps' / (name + '-' + symbol + '.jsonl'))
                        for name in ('open_interest', 'taker_ratio')}
    result = {'kind': KIND, 'scope': 'DATA_ONLY_NOT_ADMISSION', 'admission_kind_eligible': False,
              'observed_owner_slots': 0, 'read_begin': began,
              'metrics': metrics, 'recovery_gaps': gaps,
              'sources': {path: source(Path(path), expected) for path, expected in EXPECTED.items()},
              'venues_logs': {name: log_tail(ARCHIVE / name) for name in ('venues.log', 'venues.out')},
              'reserve': [reserve(path) for path in (TAPE, ARCHIVE)], 'rx': rx,
              'not_observed': ['processes/locks/owners', 'private positions', 'whole history or ledgers',
                               'provider availability', 'all-file preservation', 'loaded runtime source'],
              'limits': ['Only six exact metric tails/prefixes and four bounded gap files; no directory or process census.',
                         'Metric timestamp semantics retained raw; no current-time freshness/instantaneous-position/whole-history verdict.',
                         'RX requires a separate same-boot/interface sample at least20s later; no traffic generated by this reader.',
                         'Source mismatch is observable disk metadata, not owner admission or a deployment success verdict.'],
              'read_end': clock()}
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()
