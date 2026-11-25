"""Prepare or explicitly run ONE reviewed readonly funding trace; never activation evidence."""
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

WF = Path(__file__).parent
AREA = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/okx-funding-batch-20261125/triage')
SOURCE = WF / 'trace-funding-observer.py'
DRIVER = WF / 'trace-funding-driver.py'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--capture', action='store_true', help='Only the sole authorized health executor uses this after SAME review; default is preparation only.')
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,79}', args.label):
        parser.error('use1–80ASCII letters/digits/hyphens')
    source, driver = SOURCE.read_bytes(), DRIVER.read_bytes()
    tree = ast.parse(driver)
    constants = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
                 if isinstance(node, ast.Assign) and len(node.targets) == 1
                 and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id in ('N', 'EXPECTED_SHA256')}
    if len(source) != constants['N'] or sha(source) != constants['EXPECTED_SHA256']:
        raise ValueError('exact diagnostic stdin bytes/N differ from prepared driver')
    ast.parse(source)
    driver_text = driver.decode('utf-8')
    remote = 'timeout -k 2 35 /data/recorder/venv/bin/python -I -c ' + shlex.quote(driver_text)
    expected_tokens = ['timeout', '-k', '2', '35', '/data/recorder/venv/bin/python', '-I', '-c', driver_text]
    if shlex.split(remote) != expected_tokens:
        raise ValueError('POSIX shlex quoting did not preserve exact driver argument')
    command = ['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes', '-o',
               'ConnectTimeout=20', 'trader@172.31.0.2', remote]
    AREA.mkdir(parents=True, exist_ok=True)
    paths = {suffix: AREA / ('trace-funding-' + args.label + '.' + suffix)
             for suffix in ('result.json', 'stdout.txt', 'stderr.txt')}
    if any(path.exists() for path in paths.values()):
        raise FileExistsError('existing diagnostic evidence preserved; choose a new label')
    record = {'format': 1, 'kind': 'VENUES_FUNDING_SUBSTAGE_TRACE_DIAGNOSTIC_ONLY',
              'activation_or_final_proof_eligible': False, 'label': args.label,
              'branch': 'PREPARED_NO_SSH', 'capture_attempted': False,
              'ssh_return_code': None, 'effective_exit': 0, 'elapsed_seconds': None,
              'observer_path': str(SOURCE), 'observer_sha256': sha(source),
              'stdin_exact_bytes_N': len(source), 'driver_path': str(DRIVER),
              'driver_sha256': sha(driver), 'caller_sha256': sha(Path(__file__).read_bytes()),
              'command': command, 'shell_quoting': 'shlex.quote, exact shlex.split roundtrip',
              'bounds_seconds': {'connect': 20, 'remote': 35, 'host': 60},
              'remote_mutation_or_product_test': False, 'provider_requests': False}
    if args.capture:
        record['capture_attempted'] = True
        start = time.monotonic()
        try:
            result = subprocess.run(command, input=source, capture_output=True, timeout=60)
            record.update({'branch': 'SSH_RETURNED', 'ssh_return_code': result.returncode,
                           'effective_exit': result.returncode})
            stdout, stderr = result.stdout, result.stderr
        except subprocess.TimeoutExpired as exc:
            record.update({'branch': 'HOST_TIMEOUT', 'ssh_return_code': None, 'effective_exit': 124})
            stdout, stderr = exc.stdout or b'', exc.stderr or b''
        except OSError as exc:
            record.update({'branch': 'LOCAL_EXEC_ERROR', 'ssh_return_code': None,
                           'effective_exit': 2, 'local_error': type(exc).__name__ + ': ' + str(exc)})
            stdout, stderr = b'', b''
        record['elapsed_seconds'] = time.monotonic() - start
        for suffix, raw in (('stdout.txt', stdout), ('stderr.txt', stderr)):
            with paths[suffix].open('xb') as stream:
                stream.write(raw)
        record.update({'stdout_bytes': len(stdout), 'stderr_bytes': len(stderr),
                       'stdout_sha256': sha(stdout), 'stderr_sha256': sha(stderr)})
        events = []
        for line in stderr.splitlines():
            try:
                value = json.loads(line)
                if isinstance(value, dict) and ('trace_stage' in value or 'trace_frame' in value):
                    events.append(value)
            except (ValueError, UnicodeError):
                pass
        record['observed_stderr_events'] = events
        record['last_observed_event'] = events[-1] if events else None
        record['reader_stdout_json_observed'] = False
        if record['branch'] == 'SSH_RETURNED' and record['ssh_return_code'] == 0:
            try:
                value = json.loads(stdout)
                record['reader_stdout_json_observed'] = isinstance(value, dict)
                record['observed_reader_kind'] = value.get('kind') if isinstance(value, dict) else None
            except (ValueError, UnicodeError):
                pass
        # Never emit an ordinary observer packet or output_sha256 activation binding.
    with paths['result.json'].open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'result': str(paths['result.json']), 'branch': record['branch'],
                      'ssh_return_code': record['ssh_return_code'], 'effective_exit': record['effective_exit'],
                      'elapsed_seconds': record['elapsed_seconds'], 'activation_or_final_proof_eligible': False,
                      'sha256': sha(paths['result.json'].read_bytes())}))
    return record['effective_exit']


if __name__ == '__main__':
    sys.exit(main())
