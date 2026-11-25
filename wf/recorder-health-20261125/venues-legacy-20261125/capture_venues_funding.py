"""Prepare or capture normal bounded funding/log data; cannot serve owner admission."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/okx-funding-batch-20261125/funding-observations'
TEMPLATE = Path(__file__).with_name('venues_funding_observation.py')
EXPECTED_ORIGINAL_FULL_BEFORE = '514ec8a50024caa8e18da64824e6d9ea4222e0997f34ad4c88da85e63f6e76a6'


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--venues-before', type=Path, required=True)
    parser.add_argument('--venues-before-ssh-status', type=Path, required=True)
    parser.add_argument('--capture', action='store_true', help='Only after review and qualified officialsuccess; default prepares metadata withoutSSH.')
    args = parser.parse_args()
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
            raise FileExistsError('preserve existing observation; choose a newlabel: ' + str(path))
    record = {'capture_attempted': False, 'capture_executed': False, 'code': None,
              'remote_mutation_or_product_test': False, 'provider_requests': False,
              'label': args.label, 'admission_kind_eligible': False,
              'observed_owner_slots': 0}
    try:
        before, before_binding, before_status_binding = bound_packet(
            args.venues_before, args.venues_before_ssh_status)
        if before_binding['sha256'] != EXPECTED_ORIGINAL_FULL_BEFORE:
            raise ValueError('this comparison is bound to actual original fullr16 before packet514ec8a5')
        if before.get('kind') != 'VENUES_BOUNDED_READONLY_RUNTIME':
            raise ValueError('before must be originalfullpacket, not owner-onlyNOTOBSERVED')
        funding, log = before.get('funding'), before.get('venues_log')
        required = ('checkpoint', 'summary', 'candle_manifest', 'funding_manifest',
                    'funding_ledger', 'monthly_manifest_keys', 'samples')
        if not isinstance(funding, dict) or not all(name in funding for name in required) or not isinstance(log, dict):
            raise ValueError('originalfull funding/log baseline missing; no syntheticemptybaseline')
        evidence = {'venues_before': before_binding, 'venues_before_ssh_status': before_status_binding}
        bindings = {'venues_before': {'funding': funding, 'venues_log': log}, 'evidence': evidence}
        template = TEMPLATE.read_bytes()
        source = template.decode('utf-8')
        needle = 'BINDINGS = None'
        if source.count(needle) != 1:
            raise ValueError('observer has no singledata-binding insertionpoint')
        source = source.replace(needle, 'BINDINGS = ' + repr(bindings), 1).encode('utf-8')
        ast.parse(source)
        with script_path.open('xb') as stream:
            stream.write(source)
        record.update({'observer_sha256': digest(source), 'template_sha256': digest(template),
                       'input_bindings': evidence, 'observed_owner_slots': 0})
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
            if not isinstance(value, dict) or value.get('kind') != 'VENUES_FUNDING_BOUNDED_READONLY':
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
