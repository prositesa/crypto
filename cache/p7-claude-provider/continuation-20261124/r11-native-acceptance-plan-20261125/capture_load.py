"""Proposed Root-only public load observation through the unchanged official RouterLink.

This file is CACHE preparation. It has not contacted any target. It starts no
test/controller and reads no environment, credential, private bootstrap or process memory.
"""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

SOURCE = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p7-account-properties-01a20b62')
EXPECTED_HEAD = '545a809099f421c4051b9385b1c6bdb32b3a41ab'
EXPECTED_GATE_SHA256 = '0b4e6e3cf1d7bada4f80ab2c1e6b256580a2eb7ec18e1d0eef8910802ddff35e'
OUT = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p7-account-545a8-native-load-20261125')
REMOTE_SOURCE = r'''
import errno, json, os, socket, time

def measured(read):
    before = {'utc_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}
    try:
        value = {'state': 'OBSERVED', 'value': read()}
    except (OSError, ValueError, RuntimeError) as error:
        value = {'state': 'UNSAMPLED', 'error': type(error).__name__,
                 'errno': getattr(error, 'errno', None)}
    after = {'utc_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}
    return {'before': before, 'after': after, **value}

def meminfo():
    with open('/proc/meminfo', 'rb') as stream:
        body = stream.read(65537)
    if len(body) > 65536:
        raise ValueError('bounded aggregate meminfo exceeded')
    rows = {}
    for line in body.splitlines():
        key, _, value = line.partition(b':')
        if key in (b'MemTotal', b'MemAvailable'):
            fields = value.split()
            if len(fields) != 2 or fields[1] != b'kB':
                raise ValueError('aggregate meminfo unit')
            rows[key.decode('ascii') + '_KiB'] = int(fields[0])
    if len(rows) != 2:
        raise ValueError('aggregate memory fields missing')
    return rows

def cgroup(name):
    with open('/sys/fs/cgroup/' + name, 'rb') as stream:
        value = stream.read(129)
    if len(value) > 128:
        raise ValueError('bounded aggregate cgroup value exceeded')
    return value.decode('ascii').strip()

report = {'format': 'p7.native-public-load-observation.v1',
          'hostname': socket.gethostname(), 'euid': os.geteuid(),
          'loadavg': measured(lambda: list(os.getloadavg())),
          'cpu_count': measured(os.cpu_count),
          'meminfo': measured(meminfo),
          'cgroup_memory_current': measured(lambda: cgroup('memory.current')),
          'cgroup_memory_max': measured(lambda: cgroup('memory.max')),
          'scope': 'point samples; loadavg and meminfo may describe the shared host; no peak claim'}
print(json.dumps(report, sort_keys=True, separators=(',', ':')))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('before', 'during', 'after'))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / (args.phase + '.json')
    if path.exists():
        raise RuntimeError('sample name already exists; preserve it')
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=SOURCE, text=True).strip()
    status = subprocess.check_output(['git', 'status', '--porcelain=v1'], cwd=SOURCE, text=True)
    tool = SOURCE / 'scripts/linux_gate.py'
    pin = hashlib.sha256(tool.read_bytes()).hexdigest()
    if head != EXPECTED_HEAD or status or pin != EXPECTED_GATE_SHA256:
        raise RuntimeError('planned source changed; stop and repin the plan through its owner')
    spec = importlib.util.spec_from_file_location('p7_original_load_transport', tool)
    if spec is None or spec.loader is None:
        raise RuntimeError('original official gate unavailable')
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    link = gate.RouterLink.default('test2')
    record = {'phase': args.phase, 'source_head': head, 'gate_sha256': pin,
              'target': 'test2', 'host': link.target.host,
              'automatic_qualifier_sample': False, 'test_started': False}
    record['host_before'] = {'utc_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}
    try:
        gate.check_target(link, OUT)
        code, output = link.remote(shlex.join([gate.ROUTER_PYTHON, '-I', '-c', REMOTE_SOURCE]), cwd=OUT)
        record['transport_exit'] = code
        if code != 0:
            raise RuntimeError('official load transport failed; no zero substituted')
        sample = json.loads(output)
        if sample.get('hostname') != 'trader-test2' or sample.get('euid') != 0:
            raise RuntimeError('load observation target identity differed')
        record['sample'] = sample
        record['state'] = 'OBSERVED_PUBLIC_POINT_SAMPLE'
    except (OSError, RuntimeError, ValueError) as error:
        record['state'] = 'UNSAMPLED_OR_REFUSED'
        record['error_class'] = type(error).__name__
        record['error'] = str(error)
        raise
    finally:
        record['host_after'] = {'utc_ns': time.time_ns(), 'monotonic_ns': time.monotonic_ns()}
        with path.open('xb') as stream:
            stream.write((json.dumps(record, indent=2) + '\n').encode('utf-8'))
    print(path)


if __name__ == '__main__':
    main()
