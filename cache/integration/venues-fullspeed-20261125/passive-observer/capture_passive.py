"""Prepare or explicitly capture one bounded DATA ONLY packet, preserving real failures."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
AREA = HERE / 'captures'
SOURCE = HERE / 'passive_observation.py'
DRIVER = HERE / 'passive_driver.py'
KIND = 'CONTINUITY_PASSIVE_DATA_ONLY_NOT_ADMISSION'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def put(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)


def read_object(path):
    with path.open('rb') as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('local packet exceeds1MiB')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('local packet is not an object')
    return value, sha(raw)


def compare_rx(before, after):
    first, last = before.get('rx', {}), after.get('rx', {})
    if any(key not in first or key not in last for key in ('rx_bytes', 'interface', 'boot_id', 'counter_read_begin', 'counter_read_end')):
        return {'status': 'COUNTER_NOT_OBSERVED_NO_RATE'}
    for row in (first, last):
        if (type(row['rx_bytes']) is not int or row['rx_bytes'] < 0
                or not isinstance(row['interface'], str) or not isinstance(row['boot_id'], str)
                or any(not isinstance(row[key], dict) or any(type(row[key].get(field)) is not int
                           for field in ('wall_ns', 'monotonic_ns'))
                       for key in ('counter_read_begin', 'counter_read_end'))):
            return {'status': 'MALFORMED_COUNTER_CLOCK_NO_RATE'}
    if first['boot_id'] != last['boot_id'] or first['interface'] != last['interface']:
        return {'status': 'DIFFERENT_BOOT_OR_INTERFACE_NO_RATE'}
    minimum = last['counter_read_begin']['monotonic_ns'] - first['counter_read_end']['monotonic_ns']
    maximum = last['counter_read_end']['monotonic_ns'] - first['counter_read_begin']['monotonic_ns']
    if minimum < 20_000_000_000 or maximum < minimum:
        return {'status': 'LESS_THAN20S_COUNTER_SEPARATION_NO_RATE', 'minimum_monotonic_ns': minimum}
    delta = last['rx_bytes'] - first['rx_bytes']
    if delta < 0:
        return {'status': 'COUNTER_RESET_OR_WRAP_NO_RATE'}
    midpoint = (minimum + maximum) / 2
    return {'status': 'AGGREGATE_NAMESPACE_RX_RATE_OBSERVED', 'interface': last['interface'],
            'delta_rx_bytes': delta, 'minimum_seconds': minimum / 1e9, 'maximum_seconds': maximum / 1e9,
            'aggregate_mbit_per_second_midpoint': delta * 8 * 1e9 / midpoint / 1e6,
            'aggregate_mbit_per_second_lower': delta * 8 * 1e9 / maximum / 1e6,
            'aggregate_mbit_per_second_upper': delta * 8 * 1e9 / minimum / 1e6,
            'wall_delta_seconds': (last['counter_read_end']['wall_ns'] - first['counter_read_end']['wall_ns']) / 1e9,
            'scope': 'Natural aggregate production namespace interface RX, including unrelated traffic and SSH; not download-only speed or achieved line capacity.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--capture', action='store_true', help='Only the sole authorized executor after review; default does not execute SSH.')
    parser.add_argument('--previous', type=Path)
    parser.add_argument('--previous-status', type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,79}', args.label):
        parser.error('label must be1–80ASCII letters/digits/hyphens')
    if bool(args.previous) != bool(args.previous_status):
        parser.error('previous packet and actual SSH status must be provided together')
    source, driver = SOURCE.read_bytes(), DRIVER.read_bytes()
    ast.parse(source)
    constants = {node.targets[0].id: ast.literal_eval(node.value) for node in ast.parse(driver).body
                 if isinstance(node, ast.Assign) and len(node.targets) == 1
                 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ('N', 'EXPECTED_SHA256')}
    if constants != {'N': len(source), 'EXPECTED_SHA256': sha(source)}:
        raise ValueError('prepared fixedN/observerSHA differ from actual source bytes')
    previous = None
    previous_binding = None
    if args.previous:
        previous, packet_sha = read_object(args.previous)
        prior_status, status_sha = read_object(args.previous_status)
        if (previous.get('kind') != KIND or previous.get('scope') != 'DATA_ONLY_NOT_ADMISSION'
                or prior_status.get('branch') != 'SSH_RETURNED' or prior_status.get('ssh_return_code') != 0
                or not prior_status.get('valid_packet') or prior_status.get('output_sha256') != packet_sha):
            raise ValueError('previous packet lacks exact actual SSH0/data-kind/hash binding')
        previous_binding = {'path': str(args.previous), 'sha256': packet_sha,
                            'status_path': str(args.previous_status), 'status_sha256': status_sha}
    driver_text = driver.decode('utf-8')
    remote = 'timeout -k 2 35 /data/recorder/venv/bin/python -I -c ' + shlex.quote(driver_text)
    if shlex.split(remote) != ['timeout', '-k', '2', '35', '/data/recorder/venv/bin/python', '-I', '-c', driver_text]:
        raise ValueError('POSIX quoting did not preserve exact original driver argument')
    command = ['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20',
               'trader@172.31.0.2', remote]
    AREA.mkdir(parents=True, exist_ok=True)
    paths = {name: AREA / (args.label + suffix) for name, suffix in
             [('status', '-ssh-status.json'), ('output', '.json'), ('stdout', '.stdout.txt'),
              ('stderr', '.stderr.txt'), ('observer', '-observer.py')]}
    if any(path.exists() for path in paths.values()):
        raise FileExistsError('existing evidence preserved; use a new label')
    put(paths['observer'], source)
    record = {'kind': KIND, 'scope': 'DATA_ONLY_NOT_ADMISSION', 'label': args.label,
              'admission_kind_eligible': False, 'observed_owner_slots': 0,
              'branch': 'PREPARED_NO_SSH', 'capture_attempted': False, 'ssh_return_code': None,
              'effective_exit': 0, 'valid_packet': False, 'elapsed_seconds': None,
              'observer_sha256': sha(source), 'stdin_exact_bytes_N': len(source),
              'driver_sha256': sha(driver), 'caller_sha256': sha(Path(__file__).read_bytes()),
              'bounds_seconds': {'connect': 20, 'remote': 35, 'host': 60}, 'command': command,
              'provider_requests': False, 'remote_mutation_or_product_test': False,
              'previous_binding': previous_binding}
    if args.capture:
        record['capture_attempted'] = True
        began = time.monotonic()
        try:
            result = subprocess.run(command, input=source, capture_output=True, timeout=60)
            record.update({'branch': 'SSH_RETURNED', 'ssh_return_code': result.returncode,
                           'effective_exit': result.returncode})
            stdout, stderr = result.stdout, result.stderr
        except subprocess.TimeoutExpired as exc:
            record.update({'branch': 'HOST_TIMEOUT', 'ssh_return_code': None, 'effective_exit': 124})
            stdout, stderr = exc.stdout or b'', exc.stderr or b''
        except OSError as exc:
            record.update({'branch': 'LOCAL_EXEC_ERROR', 'ssh_return_code': None, 'effective_exit': 2,
                           'error': type(exc).__name__ + ': ' + str(exc)})
            stdout, stderr = b'', b''
        record['elapsed_seconds'] = time.monotonic() - began
        record.update({'stdout_bytes': len(stdout), 'stdout_sha256': sha(stdout),
                       'stderr_bytes': len(stderr), 'stderr_sha256': sha(stderr)})
        try:
            put(paths['stdout'], stdout)
            put(paths['stderr'], stderr)
        except OSError as exc:
            record.update({'artifact_write_error': type(exc).__name__ + ': ' + str(exc),
                           'effective_exit': record['effective_exit'] or 2})
        frames = []
        for line in stderr.splitlines():
            try:
                frame = json.loads(line)
                if isinstance(frame, dict) and 'passive_frame' in frame:
                    frames.append(frame)
            except (ValueError, UnicodeError):
                pass
        record['framing'] = frames
        good_frames = frames == [{'passive_frame': 'PYTHON_BEGIN'},
                                  {'passive_frame': 'STDIN_N', 'N': len(source), 'sha256': sha(source)},
                                  {'passive_frame': 'STDIN_EOF', 'eof': True}]
        if record['branch'] == 'SSH_RETURNED' and record['ssh_return_code'] == 0 and 'artifact_write_error' not in record:
            try:
                if len(stdout) > 1024 * 1024 or not good_frames:
                    raise ValueError('bounded stdout or exactN/SHA/EOF framing not satisfied')
                value = json.loads(stdout)
                if (not isinstance(value, dict) or value.get('kind') != KIND
                        or value.get('scope') != 'DATA_ONLY_NOT_ADMISSION'
                        or value.get('admission_kind_eligible') is not False
                        or value.get('observed_owner_slots') != 0):
                    raise ValueError('wrong passive scope/kind')
                output = (json.dumps(value, indent=2, ensure_ascii=True) + '\n').encode('utf-8')
                put(paths['output'], output)
                record.update({'valid_packet': True, 'output_sha256': sha(output)})
                if previous is not None:
                    record['rx_comparison'] = compare_rx(previous, value)
            except (OSError, ValueError, TypeError, KeyError, UnicodeError) as exc:
                record.update({'packet_error': type(exc).__name__ + ': ' + str(exc), 'effective_exit': 2})
    record['status'] = 'VALID_DATA_PACKET_NOT_ADMISSION' if record['valid_packet'] else record['branch']
    put(paths['status'], (json.dumps(record, indent=2, ensure_ascii=True) + '\n').encode('utf-8'))
    print(json.dumps({'status_path': str(paths['status']), 'sha256': sha(paths['status'].read_bytes()),
                      'branch': record['branch'], 'ssh_return_code': record['ssh_return_code'],
                      'effective_exit': record['effective_exit'], 'valid_packet': record['valid_packet']}))
    return record['effective_exit']


if __name__ == '__main__':
    sys.exit(main())
