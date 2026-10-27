"""Use the unchanged official offline ContainerSpec and normal slot governor."""
from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess
import sys

base = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
archive = base / 'linux-archives/P6-SI2-RESTORED-FIRST-SOURCE'
source = archive / 'source'
control = base / 'si2-recovery-v1/packaging'
out = control / 'native-artifacts'
assert not out.exists()
manifest = json.loads((archive / 'manifest.json').read_text(encoding='utf-8'))

def matches():
    return all((source / name).is_file() and hashlib.sha256((source / name).read_bytes()).hexdigest() == digest
               for name, digest in manifest['files'].items())

assert matches(), 'SOURCE_IDENTITY_BEFORE'
expected = json.loads((control / 'control-pins.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256((control / name).read_bytes()).hexdigest() == digest
           for name, digest in expected.items()), 'CONTROL_IDENTITY_BEFORE'
assert json.loads((control / 'input.json').read_text(encoding='utf-8'))['head'] == manifest['head']
spec = importlib.util.spec_from_file_location('si2_official_gate', source / 'scripts/linux_gate.py')
assert spec is not None and spec.loader is not None
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
tag = gate.ensure_image('amd64')
def image_id():
    return subprocess.run(['docker', 'image', 'inspect', '--format={{.Id}}', tag], check=True,
                          capture_output=True, text=True).stdout.strip()
image_before = image_id()
out.mkdir()
container = gate.ContainerSpec(image=tag, network=False,
    command=gate.inner_command('run', rest=(gate.VENV_PYTHON, '-I', '/si2-control/verify_wheel_resources.py')),
    mounts=(gate.source_mount(source), gate.Mount(target=gate.SCRATCH),
            gate.Mount(target='/si2-control', source=str(control), kind='bind', readonly=True),
            gate.Mount(target='/si2-proof', source=str(out), kind='bind')),
    labels=gate._labels('P6-SI2-ACTUAL-WHEEL-RESOURCES', 'run'))
(out / 'container-spec.json').write_text(json.dumps({'image': tag, 'network': container.network,
    'command': container.command, 'source_head': manifest['head'], 'image_before': image_before}, indent=2), encoding='utf-8')
verdict = gate.run_container(container, out / 'container.log', timeout_s=600, echo=False)
image_after = image_id()
unchanged = matches()
controls_held = all(hashlib.sha256((control / name).read_bytes()).hexdigest() == digest for name, digest in expected.items())
resource_file = out / 'resource-result.json'
resource = json.loads(resource_file.read_text(encoding='utf-8')) if resource_file.exists() else None
official_ok = bool(verdict.result is not None and verdict.result.get('python') == '3.14.8'
                   and verdict.result.get('machine') == 'x86_64'
                   and set(verdict.result.get('steps', {})) == {'snapshot', 'install', 'run'}
                   and all(step['exit'] == 0 for step in verdict.result['steps'].values()))
strict = bool(official_ok and verdict.exit_code == 0 and not verdict.timed_out and unchanged and controls_held
              and image_before == image_after and resource is not None and resource['status'] == 'PASS'
              and resource['resource_count'] == 11 and resource['head'] == manifest['head'])
result = {'head': manifest['head'], 'source_pins': len(manifest['files']), 'exit': verdict.exit_code,
          'timed_out': verdict.timed_out, 'source_unchanged': unchanged, 'controls_unchanged': controls_held,
          'image_before': image_before, 'image_after': image_after,
          'resource_sha256': hashlib.sha256(resource_file.read_bytes()).hexdigest() if resource else None,
          'log_sha256': hashlib.sha256((out / 'container.log').read_bytes()).hexdigest(),
          'official_outcome': verdict.result, 'acceptance_exit': 0 if strict else 1}
(out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result), flush=True)
raise SystemExit(result['acceptance_exit'])
