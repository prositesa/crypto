"""Prepare, or explicitly capture, a readonly packet bound to an actual SSH0 OI post-read."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/okx-funding-batch-20261125/runtime-observations'
TEMPLATE = Path(__file__).with_name('venues_owner_observation.py')
PUBLIC_LOCKS = {
    'live': '/data/tape/public-market/.live.lock',
    'ratios': '/data/tape/public-market/.ratios.lock',
    'history': '/data/tape/public-market/.history.lock',
    'archive': '/data/archive/manifests/public-history/history.lock',
    'reconcile': '/data/tape/public-market/reconciliation/scheduler.lock',
    'deribit': '/data/tape/public-market/.deribit-options.lock',
    'liquidations': '/data/tape/public-market/.liquidations.lock',
}
XV_NAMES = ('binance', 'bybit', 'okx', 'kraken-btc-eth', 'kraken-other')
VERIFIED_STATUSES = (
    'VERIFIED_STORED_OI_RECOVERY_WITH_EXPLICIT_LIMITS',
    'VERIFIED_STORED_OI_RECOVERY_USING_DOCUMENTED_INTERVAL_ENDS',
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(path):
    raw = path.read_bytes()
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError('local evidence exceeds4MiB bound: ' + str(path))
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('evidence is not an object: ' + str(path))
    return value, {'path': str(path.resolve()), 'sha256': digest(raw)}


def bound_packet(path, status_path):
    packet, packet_binding = load(path)
    status, status_binding = load(status_path)
    if type(status.get('code')) is not int or status['code'] != 0 or status.get('output_sha256') != packet_binding['sha256']:
        raise ValueError('actual SSH success/hash binding missing: ' + str(status_path))
    return packet, packet_binding, status_binding


def known_worker(name, row, lock_path):
    if not isinstance(row, dict) or row.get('error'):
        raise ValueError('successful OI packet lacks known worker ' + name)
    locks = [item for item in row.get('locks', []) if isinstance(item, dict)
             and item.get('path') == lock_path and item.get('flock_write') is True
             and type(item.get('dev')) is int and type(item.get('ino')) is int]
    if (type(row.get('pid')) is not int or not 1 < row['pid'] < 2**31
            or type(row.get('birth_ticks')) is not int or row['birth_ticks'] <= 0
            or row.get('uid') != 1000 or row.get('same_birth_at_recheck') is not True
            or not isinstance(row.get('argv'), list) or not row['argv']
            or not all(isinstance(value, str) for value in row['argv']) or not locks):
        raise ValueError('known worker has no positive lifetime identity/FLOCK: ' + name)
    before = {key: row[key] for key in ('pid', 'uid', 'ppid', 'pgrp', 'sid', 'birth_ticks', 'argv')}
    before.update({'locks': locks, 'same_birth_at_recheck': True})
    return {'name': name, 'lock_path': lock_path, 'before': before}


def derive_workers(packet):
    if packet.get('uid') != 1000:
        raise ValueError('actual OI post packet is not UID1000 observation')
    rows = [known_worker('tape', packet.get('tape_worker'), '/data/tape/.lock')]
    public = packet.get('known_public_workers')
    if not isinstance(public, list) or len(public) != 7:
        raise ValueError('actual successful OI post packet must supply7known public workers')
    modes = {}
    for worker in public:
        found = [mode for mode, lock_path in PUBLIC_LOCKS.items()
                 if any(isinstance(lock, dict) and lock.get('path') == lock_path
                        and lock.get('flock_write') is True for lock in worker.get('locks', []))]
        if len(found) != 1 or found[0] in modes:
            raise ValueError('known public lifetime resource is missing or ambiguous')
        mode = found[0]
        modes[mode] = known_worker('public:' + mode, worker, PUBLIC_LOCKS[mode])
    if set(modes) != set(PUBLIC_LOCKS):
        raise ValueError('actual successful OI post packet lacks a public lifetime slot')
    rows.extend(modes[mode] for mode in PUBLIC_LOCKS)
    xv = packet.get('xv_workers')
    if not isinstance(xv, dict):
        raise ValueError('actual successful OI post packet lacks XV workers')
    rows.extend(known_worker('xv:' + name, xv.get(name), '/data/tape/.xv-' + name + '.lock')
                for name in XV_NAMES)
    if len({item['before']['pid'] for item in rows}) != 13:
        raise ValueError('actual known worker PID slots are not13distinct owners')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--oi-postpacket', type=Path, required=True)
    parser.add_argument('--oi-ssh-status', type=Path, required=True)
    parser.add_argument('--oi-verification', type=Path,
                        help='Optional exact verification report; raw SSH0 positive process facts remain the required baseline.')
    parser.add_argument('--venues-before', type=Path)
    parser.add_argument('--venues-before-ssh-status', type=Path)
    parser.add_argument('--capture', action='store_true', help='Explicitly execute the reviewed readonly SSH; default only prepares metadata.')
    args = parser.parse_args()
    if args.venues_before is not None or args.venues_before_ssh_status is not None:
        parser.error('Owner-only preflight does not read funding/log baselines; use the original data observer separately')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,79}', args.label):
        parser.error('label must be1–80ASCII letters/digits/hyphens')
    AREA.mkdir(parents=True, exist_ok=True)
    status_path = AREA / (args.label + '-ssh-status.json')
    script_path = AREA / (args.label + '-observer.py')
    output_path = AREA / (args.label + '.json')
    stdout_path = AREA / (args.label + '.stdout.txt')
    stderr_path = AREA / (args.label + '.stderr.txt')
    for path in (status_path, script_path, output_path, stdout_path, stderr_path):
        if path.exists():
            raise FileExistsError('preserve existing observation; choose a new label: ' + str(path))
    record = {'capture_attempted': False, 'capture_executed': False, 'code': None, 'remote_mutation_or_product_test': False,
              'provider_requests': False, 'label': args.label}
    try:
        packet, post_binding, status_binding = bound_packet(args.oi_postpacket, args.oi_ssh_status)
        evidence = {'oi_postpacket': post_binding, 'oi_ssh_status': status_binding}
        if args.oi_verification is not None:
            verified, verification_binding = load(args.oi_verification)
            if (verified.get('status') not in VERIFIED_STATUSES
                    or type(verified.get('exit_code')) is not int or verified['exit_code'] != 0
                    or verified.get('input_bindings', {}).get('after', {}).get('sha256') != post_binding['sha256']):
                raise ValueError('optional OI verifier report has no exact accepted status/exit0/afterSHA binding')
            evidence['oi_verification'] = {**verification_binding, 'actual_status': verified['status']}
        before = {}
        if args.venues_before is not None or args.venues_before_ssh_status is not None:
            if args.venues_before is None or args.venues_before_ssh_status is None:
                raise ValueError('both venues-before packet and its actual SSH status are required')
            before, before_binding, before_status_binding = bound_packet(
                args.venues_before, args.venues_before_ssh_status)
            if before.get('kind') != 'VENUES_BOUNDED_READONLY_RUNTIME':
                raise ValueError('venues-before is not this bounded runtime packet')
            evidence.update({'venues_before': before_binding, 'venues_before_ssh_status': before_status_binding})
        bindings = {'known_workers': derive_workers(packet), 'evidence': evidence,
                    'venues_before': {key: before.get(key, {}) for key in ('funding', 'venues_log')}}
        template = TEMPLATE.read_bytes()
        source = template.decode('utf-8')
        needle = 'BINDINGS = None'
        if source.count(needle) != 1:
            raise ValueError('observer has no single data-binding insertion point')
        source = source.replace(needle, 'BINDINGS = ' + repr(bindings), 1).encode('utf-8')
        ast.parse(source)
        with script_path.open('xb') as stream:
            stream.write(source)
        record.update({'observer_sha256': digest(source), 'template_sha256': digest(template),
                       'input_bindings': evidence, 'known_worker_slots': len(bindings['known_workers'])})
        if not args.capture:
            record['status'] = 'PREPARED_ONLY_NO_SSH'
            with status_path.open('x', encoding='utf-8') as stream:
                json.dump(record, stream, indent=2)
                stream.write('\n')
            print(json.dumps(record))
            return 0
        command = ['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes', '-o',
                   'ConnectTimeout=20', 'trader@172.31.0.2',
                   'timeout -k 2 35 /data/recorder/venv/bin/python -I -']
        record['capture_attempted'] = True
        try:
            result = subprocess.run(command, input=source, capture_output=True, timeout=60)
            code, stdout, stderr = result.returncode, result.stdout, result.stderr
            record['capture_executed'] = True
        except subprocess.TimeoutExpired as exc:
            code, stdout, stderr = 124, exc.stdout or b'', exc.stderr or b''
            record['capture_executed'] = True
        record.update({'code': code, 'command': command, 'valid_packet': False})
        with stdout_path.open('xb') as stream:
            stream.write(stdout)
        with stderr_path.open('xb') as stream:
            stream.write(stderr)
        if code == 0:
            value = json.loads(stdout)
            if not isinstance(value, dict) or value.get('kind') != 'VENUES_BOUNDED_READONLY_RUNTIME':
                raise ValueError('SSH0 did not return a valid venues observation object')
            with output_path.open('xb') as stream:
                stream.write((json.dumps(value, indent=2) + '\n').encode('utf-8'))
            record.update({'valid_packet': True, 'output_sha256': digest(output_path.read_bytes()),
                           'observed_ms': value.get('observed_ms')})
        record['status'] = 'CAPTURED' if record['valid_packet'] else 'SSH_FAILED_NO_VALID_PACKET'
        exit_code = code
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        record.update({'status': 'PREPARATION_OR_CAPTURE_REFUSED_NO_VALID_PACKET',
                       'valid_packet': False, 'error': type(exc).__name__ + ': ' + str(exc)})
        exit_code = record['code'] if record['code'] not in (None, 0) else 2
    with status_path.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(json.dumps(record))
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
