"""Bounded readonly exact-path venues observation; no provider calls or effects."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

BINDINGS = {'known_workers': [{'name': 'public:live', 'lock_path': '/data/tape/public-market/.live.lock', 'before': {'pid': 4774, 'uid': 1000, 'ppid': 4710, 'pgrp': 4710, 'sid': 4710, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_recorder.py', 'live', '--root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/.live.lock', 'fd': '3', 'dev': 66304, 'ino': 46401811, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:ratios', 'lock_path': '/data/tape/public-market/.ratios.lock', 'before': {'pid': 4775, 'uid': 1000, 'ppid': 4711, 'pgrp': 4711, 'sid': 4711, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_recorder.py', 'ratios', '--root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/.ratios.lock', 'fd': '3', 'dev': 66304, 'ino': 46401809, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:history', 'lock_path': '/data/tape/public-market/.history.lock', 'before': {'pid': 4771, 'uid': 1000, 'ppid': 4712, 'pgrp': 4712, 'sid': 4712, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_recorder.py', 'history', '--root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/.history.lock', 'fd': '3', 'dev': 66304, 'ino': 46401810, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:archive', 'lock_path': '/data/archive/manifests/public-history/history.lock', 'before': {'pid': 10789, 'uid': 1000, 'ppid': 4713, 'pgrp': 4713, 'sid': 4713, 'birth_ticks': 30596899, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_history.py', 'loop', '--root', '/data/archive', '--inventory', '/data/recorder/market-symbols.json', '--initial-plan', '/data/recorder/aggTrades-seed-plan.json'], 'locks': [{'path': '/data/archive/manifests/public-history/history.lock', 'fd': '3', 'dev': 66304, 'ino': 58339683, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:reconcile', 'lock_path': '/data/tape/public-market/reconciliation/scheduler.lock', 'before': {'pid': 4772, 'uid': 1000, 'ppid': 4714, 'pgrp': 4714, 'sid': 4714, 'birth_ticks': 26154024, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_market_reconcile.py', 'loop', '--live-root', '/data/tape/public-market', '--archive-root', '/data/archive', '--output-root', '/data/tape/public-market', '--inventory', '/data/recorder/market-symbols.json'], 'locks': [{'path': '/data/tape/public-market/reconciliation/scheduler.lock', 'fd': '3', 'dev': 66304, 'ino': 46401804, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:deribit', 'lock_path': '/data/tape/public-market/.deribit-options.lock', 'before': {'pid': 4766, 'uid': 1000, 'ppid': 4715, 'pgrp': 4715, 'sid': 4715, 'birth_ticks': 26154023, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_deribit_recorder.py', '--root', '/data/tape/public-market'], 'locks': [{'path': '/data/tape/public-market/.deribit-options.lock', 'fd': '3', 'dev': 66304, 'ino': 46401808, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'public:liquidations', 'lock_path': '/data/tape/public-market/.liquidations.lock', 'before': {'pid': 11505, 'uid': 1000, 'ppid': 10697, 'pgrp': 10697, 'sid': 10697, 'birth_ticks': 31059432, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/public_liquidation_recorder.py', '--root', '/data/tape/public-market'], 'locks': [{'path': '/data/tape/public-market/.liquidations.lock', 'fd': '3', 'dev': 66304, 'ino': 46402037, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:binance', 'lock_path': '/data/tape/.xv-binance.lock', 'before': {'pid': 103, 'uid': 1000, 'ppid': 1, 'pgrp': 103, 'sid': 103, 'birth_ticks': 22064877, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--venue', 'binance'], 'locks': [{'path': '/data/tape/.xv-binance.lock', 'fd': '7', 'dev': 66304, 'ino': 46401532, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:bybit', 'lock_path': '/data/tape/.xv-bybit.lock', 'before': {'pid': 120, 'uid': 1000, 'ppid': 1, 'pgrp': 120, 'sid': 120, 'birth_ticks': 22065086, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--venue', 'bybit'], 'locks': [{'path': '/data/tape/.xv-bybit.lock', 'fd': '7', 'dev': 66304, 'ino': 46401536, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:okx', 'lock_path': '/data/tape/.xv-okx.lock', 'before': {'pid': 127, 'uid': 1000, 'ppid': 1, 'pgrp': 127, 'sid': 127, 'birth_ticks': 22065296, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--venue', 'okx'], 'locks': [{'path': '/data/tape/.xv-okx.lock', 'fd': '7', 'dev': 66304, 'ino': 46401539, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:kraken-btc-eth', 'lock_path': '/data/tape/.xv-kraken-btc-eth.lock', 'before': {'pid': 134, 'uid': 1000, 'ppid': 1, 'pgrp': 134, 'sid': 134, 'birth_ticks': 22065506, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--worker', 'kraken-btc-eth'], 'locks': [{'path': '/data/tape/.xv-kraken-btc-eth.lock', 'fd': '6', 'dev': 66304, 'ino': 46401498, 'flock_write': True}], 'same_birth_at_recheck': True}}, {'name': 'xv:kraken-other', 'lock_path': '/data/tape/.xv-kraken-other.lock', 'before': {'pid': 142, 'uid': 1000, 'ppid': 1, 'pgrp': 142, 'sid': 142, 'birth_ticks': 22065716, 'argv': ['/data/recorder/venv/bin/python', '-I', '/data/recorder/xv_tops.py', '--worker', 'kraken-other'], 'locks': [{'path': '/data/tape/.xv-kraken-other.lock', 'fd': '6', 'dev': 66304, 'ino': 46401560, 'flock_write': True}], 'same_birth_at_recheck': True}}], 'source_paths': [['public_market_recorder.py', '/data/recorder/public_market_recorder.py', 4194304], ['public_market_history.py', '/data/recorder/public_market_history.py', 4194304], ['public_market_reconcile.py', '/data/recorder/public_market_reconcile.py', 4194304], ['public_deribit_recorder.py', '/data/recorder/public_deribit_recorder.py', 4194304], ['public_liquidation_recorder.py', '/data/recorder/public_liquidation_recorder.py', 4194304], ['start-public-market.sh', '/data/recorder/start-public-market.sh', 4194304], ['start-recorder.sh', '/data/recorder/start-recorder.sh', 4194304], ['market-symbols.json', '/data/recorder/market-symbols.json', 4194304], ['aggTrades-seed-plan.json', '/data/recorder/aggTrades-seed-plan.json', 4194304], ['tape_recorder.py', '/data/recorder/tape_recorder.py', 4194304], ['restart_tape_recorder.py', '/data/recorder/restart_tape_recorder.py', 4194304], ['venues.py', '/data/archive/venues.py', 4194304], ['start-venues.sh', '/data/archive/start-venues.sh', 65536], ['restart-venues.sh', '/data/archive/restart-venues.sh', 65536]], 'evidence': {'known_runtime': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\oi-recovery-20261125\\official-deploy-r8-post1.json', 'bytes': 60962, 'sha256': 'fbe445a7d4d5b2a72e02ed4d66f3653ae084aea232e4ae54081918d5727b77e2'}, 'known_status': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\integration\\oi-recovery-20261125\\official-deploy-r8-post1-ssh-status.json', 'bytes': 478, 'sha256': '24751cbbd596b130aacc7c2b2d89a918ab03059f9a23392d3cbeee51ccf7382b'}}, 'venues_before': {}}  # replaced only with host-derived actual successful OI post-read inputs
APP = '/data/archive/venues.py'
PY = '/data/recorder/venv/bin/python'
ROOT = Path('/data/archive')
STATE = ROOT / 'manifests'
VENUES = ('bybit', 'okx', 'kraken')
FUNDING_KEY = re.compile(r'okx/funding/(?:ALLSWAP/allswap-fundingrates-\d{4}-\d{2}-\d{2}|[A-Z0-9]{1,30}-USDT-SWAP/[A-Z0-9]{1,30}-USDT-SWAP-fundingrates-\d{4}-\d{2})\.zip\Z')
MONTH = re.compile(r'\d{4}-(?:0[1-9]|1[0-2])\Z')
READ_BUDGET = 8 * 1024 * 1024


def process(pid, lock_path=None):
    folder = Path("/proc") / str(pid)
    try:
        before = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
        argv = (folder / "cmdline").read_bytes().rstrip(b"\0").decode().split("\0")
        result = {"pid": pid, "uid": folder.stat().st_uid, "ppid": int(before[1]),
                  "pgrp": int(before[2]), "sid": int(before[3]),
                  "birth_ticks": int(before[19]), "argv": argv, "locks": []}
        if lock_path is not None:
            resource = lock_path.stat()
            descriptors = list((folder / "fd").iterdir())
            if len(descriptors) > 128:
                raise OSError("readonly descriptor bound exceeded")
            for descriptor in descriptors:
                try:
                    state = descriptor.stat()
                except FileNotFoundError:
                    continue
                if (state.st_dev, state.st_ino) == (resource.st_dev, resource.st_ino):
                    info = (folder / "fdinfo" / descriptor.name).read_text()
                    held = bool(re.search(r"^lock:\s+\d+: FLOCK\s+ADVISORY\s+WRITE\s+" + str(pid) + r"\s", info, re.M))
                    result["locks"].append({"path": str(lock_path), "fd": descriptor.name,
                                            "dev": state.st_dev, "ino": state.st_ino,
                                            "flock_write": held})
        after = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
        result["same_birth_at_recheck"] = before[19] == after[19]
        return result
    except (OSError, ValueError, IndexError, UnicodeError) as exc:
        return {"pid": pid, "error": type(exc).__name__, "detail": str(exc)[:160]}


def error(exc):
    return {'error': type(exc).__name__, 'detail': str(exc)[:200]}


def snapshot(path, limit):
    global READ_BUDGET
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > min(limit, READ_BUDGET):
            raise ValueError('regular-file bounded read unavailable; size=' + str(before.st_size))
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    READ_BUDGET -= len(raw)
    if len(raw) > limit:
        raise ValueError('file grew beyond read limit')
    current = path.stat()
    keys = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)
    return raw, {'path': str(path), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
                 'dev': before.st_dev, 'ino': before.st_ino, 'mtime_ns': before.st_mtime_ns,
                 'stable_at_read': keys(before) == keys(after) == keys(current)}


def small(path, limit=65536):
    try:
        raw, meta = snapshot(path, limit)
        return {**meta, 'value': json.loads(raw)}
    except FileNotFoundError:
        return {'path': str(path), 'missing_at_read': True}
    except (OSError, ValueError, UnicodeError) as exc:
        return {'path': str(path), **error(exc)}


def jsonlines(path):
    try:
        raw, meta = snapshot(path, 2 * 1024 * 1024)
        rows = []
        malformed = 0
        for line in raw.splitlines():
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError('row is not an object')
                rows.append(row)
            except (ValueError, UnicodeError):
                malformed += 1
        return rows, {**meta, 'rows': len(rows), 'malformed_rows': malformed}
    except (OSError, ValueError, UnicodeError) as exc:
        return [], {'path': str(path), **error(exc)}


def positive(worker):
    return (not worker.get('error') and worker.get('uid') == 1000
            and worker.get('same_birth_at_recheck') is True
            and any(row.get('flock_write') is True for row in worker.get('locks', [])))


def actual_locks(worker):
    return sorted((row['path'], row['dev'], row['ino']) for row in worker.get('locks', [])
                  if row.get('flock_write') is True)


def venues_owner(name):
    path = ROOT / name
    try:
        raw, meta = snapshot(path, 4096)
        text = raw.decode('ascii').strip()
        row = {**meta, 'lock_text': text, 'status': 'UNVERIFIED_NOT_ABSENCE'}
        if not text.isascii() or not text.isdecimal() or not 1 < int(text) < 2**31:
            return {**row, 'reason': 'empty/non-PID lock text does not establish free ownership'}
        worker = process(int(text), path)
        argv = worker.get('argv', [])
        command = argv[3:] if argv[:3] == [PY, '-I', APP] else []
        accepted = command == ['loop'] if name == '.venues-loop.lock' else (
            command in (['loop'], ['sync'])
            or (len(command) >= 2 and command[0] == 'fetch'
                and all(value in VENUES for value in command[1:]) and len(command[1:]) <= 3)
            or (len(command) == 2 and command[0] == 'list' and command[1] in VENUES))
        ready = positive(worker) and accepted
        return {**row, 'process': worker, 'known_full_argv': accepted,
                'standalone_session': worker.get('sid') == worker.get('pgrp') == int(text),
                'status': 'POSITIVE_CURRENT_OWNER' if ready else 'UNVERIFIED_STALE_OR_IDLE_NO_FREE_CLAIM',
                'meaning': 'A work lock may retain an idle loop or departed old-writer PID; no global holder scan or lock acquisition was performed.'}
    except (OSError, ValueError, UnicodeError) as exc:
        return {'path': str(path), 'status': 'UNVERIFIED_NOT_ABSENCE', **error(exc)}


def funding_path(key):
    if not isinstance(key, str) or not FUNDING_KEY.fullmatch(key):
        raise ValueError('not a closed OKX funding archive key')
    path = ROOT / key
    if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('funding key would leave archive root or names a symlink')
    return path


def funding_sample(key, records, old=None):
    try:
        path = funding_path(key)
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError('not a regular funding file')
            prefix_n = old['prefix_bytes'] if old is not None else min(4096, before.st_size)
            if type(prefix_n) is not int or not 0 <= prefix_n <= 4096:
                raise ValueError('sample prefix bound differs')
            raw = stream.read(65536 if before.st_size <= 65536 else prefix_n)
            after = os.fstat(stream.fileno())
        current = path.stat()
        stable = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) == (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) == (
            current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
        prefix_sha = hashlib.sha256(raw[:prefix_n]).hexdigest()
        full = len(raw) == before.st_size
        md5 = hashlib.md5(raw, usedforsecurity=False).hexdigest() if full else None
        record = records.get(key, {})
        row = {'key': key, 'bytes': before.st_size, 'mtime_ns': before.st_mtime_ns,
               'dev': before.st_dev, 'ino': before.st_ino, 'stable_at_read': stable,
               'prefix_bytes': prefix_n, 'prefix_sha256': prefix_sha,
               'full_bytes_hashed': full, 'full_sha256': hashlib.sha256(raw).hexdigest() if full else None,
               'full_md5': md5, 'ledger': {field: record.get(field) for field in ('bytes', 'md5', 'checksum', 'at', 'url')},
               'ledger_bytes_match': record.get('bytes') == before.st_size,
               'full_md5_matches_ledger': stable and full and md5 == record.get('md5')}
        row['matches_recorded_external_checksum_policy'] = (
            row['full_md5_matches_ledger'] and row['ledger_bytes_match']
            and record.get('checksum') in ('content-md5', 'etag'))
        if old is not None:
            row['prior_prefix_preserved_and_nonshrink'] = (
                stable and before.st_size >= old['bytes'] and prefix_sha == old['prefix_sha256'])
        return row
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {'key': key, **error(exc)}


def funding_data(prior):
    checkpoints = small(STATE / 'okx-funding-patch.json')
    summary = small(STATE / 'okx-funding.summary.json')
    candle_rows, candle_meta = jsonlines(STATE / 'okx-candles_1m.jsonl')
    rows, manifest_meta = jsonlines(STATE / 'okx-funding.jsonl')
    ledger_rows, ledger_meta = jsonlines(STATE / 'okx-funding.done.jsonl')
    records = {row['key']: row for row in ledger_rows if isinstance(row.get('key'), str)}
    settled = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=8, days=-3)).strftime('%Y-%m')
    funded = {row.get('period') for row in rows if '/ALLSWAP/' in str(row.get('key', ''))}
    affected = sorted({row['period'][:7] for row in candle_rows if isinstance(row.get('period'), str)
                       and MONTH.fullmatch(row['period'][:7]) and row['period'] not in funded
                       and row['period'][:7] < settled})
    monthly = {row['key']: row for row in rows if isinstance(row.get('key'), str)
               and '/ALLSWAP/' not in row['key'] and FUNDING_KEY.fullmatch(row['key'])}
    keys = sorted(monthly)
    prior_keys = set(prior.get('monthly_manifest_keys', []))
    new_keys = [key for key in keys if key not in prior_keys] if prior else []
    month_counts = {}
    checked_keys = keys[:1024]
    for key in checked_keys:
        month = monthly[key].get('period')
        if not isinstance(month, str) or not MONTH.fullmatch(month):
            continue
        count = month_counts.setdefault(month, {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0,
                                                 'missing_or_unverified_observed': 0})
        count['manifest_keys_observed'] += 1
        try:
            size = funding_path(key).stat().st_size
            matched = records.get(key, {}).get('bytes') == size
        except (OSError, ValueError):
            matched = False
        count['ledger_size_matches_observed' if matched else 'missing_or_unverified_observed'] += 1
    state = checkpoints.get('value', {})
    for month in sorted(set(affected) | set(month_counts))[:24]:
        row = month_counts.setdefault(month, {'manifest_keys_observed': 0, 'ledger_size_matches_observed': 0,
                                              'missing_or_unverified_observed': 0})
        row['listing_checkpoint'] = state.get(month) if isinstance(state, dict) else None
    old_samples = {row['key']: row for row in prior.get('samples', [])
                   if isinstance(row, dict) and 'prefix_sha256' in row and isinstance(row.get('key'), str)}
    selected = list(old_samples)[:12]
    for month in affected[:8]:
        candidates = [key for key in new_keys if monthly[key].get('period') == month]
        selected.extend(candidates[:2])
    selected.extend(keys[:2])
    daily_keys = [row['key'] for row in rows if isinstance(row.get('key'), str)
                  and '/ALLSWAP/' in row['key'] and FUNDING_KEY.fullmatch(row['key'])]
    if daily_keys:
        selected.extend((min(daily_keys), max(daily_keys)))
    selected = list(dict.fromkeys(selected))[:24]
    return {'checkpoint': checkpoints, 'summary': summary, 'candle_manifest': candle_meta,
            'funding_manifest': manifest_meta, 'funding_ledger': ledger_meta,
            'manifest_summary_hash_matches': summary.get('value', {}).get('sha256') == manifest_meta.get('sha256')
                if isinstance(summary.get('value'), dict) else False,
            'affected_months_from_published_plan': affected[:24], 'affected_months_truncated': len(affected) > 24,
            'monthly_manifest_keys': keys[:2048], 'monthly_keys_truncated': len(keys) > 2048,
            'month_coverage': month_counts, 'monthly_presence_checked': len(checked_keys),
            'monthly_presence_scan_truncated': len(keys) > 1024, 'new_monthly_manifest_keys': new_keys[:2048],
            'new_key_comparison_complete': bool(prior and not prior.get('monthly_keys_truncated')
                                                and prior.get('funding_manifest', {}).get('stable_at_read')
                                                and prior.get('funding_manifest', {}).get('malformed_rows') == 0
                                                and len(keys) <= 2048 and not manifest_meta.get('error')
                                                and manifest_meta.get('stable_at_read')
                                                and manifest_meta.get('malformed_rows') == 0),
            'prior_sample_slots': len(old_samples),
            'prior_sample_slots_observed': sum(key in old_samples for key in selected),
            'prior_samples_truncated': len(old_samples) > 12,
            'samples': [funding_sample(key, records, old_samples.get(key)) for key in selected],
            'limits': 'Checkpoint means listing committed after manifest, not download completion. Ledger counts plus sizes are metadata only; full small-file MD5 samples are stated separately. Up to12prior samples/24total samples/1024known monthly file stats/2048monthly keys. No archive-wide checksum/census or all-history claim.'}


def known_log(prior):
    path = ROOT / 'venues.log'
    try:
        with path.open('rb') as stream:
            state = os.fstat(stream.fileno())
            start = max(0, state.st_size - 65536)
            same_file = prior and (prior.get('dev'), prior.get('ino')) == (state.st_dev, state.st_ino)
            if same_file and 0 <= prior.get('bytes', -1) <= state.st_size:
                start = max(start, prior['bytes'])
            stream.seek(start)
            raw = stream.read(65536)
        return {'path': str(path), 'bytes': state.st_size, 'dev': state.st_dev, 'ino': state.st_ino,
                'sample_start_offset': start, 'sample_bytes': len(raw),
                'baseline_append_fully_observed': bool(same_file and start == prior.get('bytes')),
                'tail_lines': raw.decode('utf-8', 'replace').splitlines()[-80:]}
    except (OSError, ValueError) as exc:
        return {'path': str(path), **error(exc)}


if not isinstance(BINDINGS, dict):
    raise RuntimeError('Host caller must bind actual successful OI post-read; template is prepare-only')
started = dt.datetime.now(dt.UTC).isoformat()
source_hashes = {}
for name, source_path, limit in BINDINGS['source_paths']:
    try:
        _, source_hashes[name] = snapshot(Path(source_path), limit)
    except (OSError, ValueError) as exc:
        source_hashes[name] = error(exc)
tape_lock = Path('/data/tape/.lock')
try:
    tape_raw, tape_lock_meta = snapshot(tape_lock, 4096)
    tape_text = tape_raw.decode('ascii').strip()
    if not tape_text.isascii() or not tape_text.isdecimal() or not 1 < int(tape_text) < 2**31:
        raise ValueError('current tape lifetime lock does not contain a valid PID')
    tape_worker = process(int(tape_text), tape_lock)
except (OSError, ValueError, UnicodeError) as exc:
    tape_worker = error(exc)
    tape_lock_meta = error(exc)
preservation = []
for item in BINDINGS['known_workers']:
    old = item['before']
    current = process(old['pid'], Path(item['lock_path']))
    held = positive(current) and all(current.get(key) == old.get(key) for key in (
        'pid', 'uid', 'ppid', 'pgrp', 'sid', 'birth_ticks', 'argv'))
    held = held and set(actual_locks(old)).issubset(actual_locks(current))
    preservation.append({'name': item['name'], 'before_pid': old['pid'], 'current': current,
                         'status': 'PRESERVED' if held else 'CHANGED_OR_UNVERIFIED_NOT_ABSENCE'})
try:
    enabled_raw, enabled_meta = snapshot(ROOT / 'venues.enabled', 4096)
    text = enabled_raw.decode('ascii')
    enabled = {**enabled_meta, 'text': text, 'known_enabled': [name for name in VENUES if name in text.replace(',', ' ').split()],
               'unknown_tokens': [name for name in text.replace(',', ' ').split() if name not in VENUES]}
except (OSError, ValueError, UnicodeError) as exc:
    enabled = error(exc)
before = BINDINGS.get('venues_before', {})
funding = {'status': 'NOT_OBSERVED_IN_OWNER_PREFLIGHT'}
packet = {'format': 1, 'kind': 'CONTINUITY_OWNER_READONLY', 'observed_started_utc': started,
          'observed_ms': time.time_ns() // 1000000, 'uid': os.getuid(),
          'loadavg': Path('/proc/loadavg').read_text().strip(), 'source': source_hashes,
          'tape_worker': tape_worker, 'tape_lock': tape_lock_meta, 'known_role_slots': 14, 'venues_enabled': enabled, 'venues_owners': [venues_owner(name) for name in ('.venues-loop.lock', '.venues.lock')],
          'known_worker_preservation': preservation, 'known_worker_slots': len(preservation),
          'funding': funding, 'venues_log': {'status': 'NOT_OBSERVED_IN_OWNER_PREFLIGHT'},
          'observation_scope': 'OWNER_PREFLIGHT_ONLY: exact source/scripts, enabled venues, two venues resources, current tape owner and12public/XV preservation; no funding/log coverage claimed',
          'input_bindings': BINDINGS['evidence'], 'read_finished_utc': dt.datetime.now(dt.UTC).isoformat(),
          'qualification': 'Readonly bounded known paths/PIDs only; no signals, FLOCK acquisitions, environment, credentials, provider requests or product imports/tests. Unknown is not absence/free. Samples are not full historical coverage.'}
print(json.dumps(packet))
