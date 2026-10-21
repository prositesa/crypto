"""Use the unchanged runner with the accepted image ID and network disabled."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
FREEZE = HERE / 'prototype-before-f3470df1.json'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze = json.loads(FREEZE.read_text())
assert sha(FREEZE) == '6f1e1ca109c28af560babcecfdd7d5fd486711fffc6f62adac77d1e816a26afd'
assert len(freeze['pins']) == 967


def unchanged():
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert git('status', '--porcelain') == ''


unchanged()
sys.path.insert(0, str(ROOT))  # Tool namespace only; no product import on the host.
from scripts import linux_gate as gate

assert sha(ROOT / 'scripts/linux_gate.py') == freeze['pins']['scripts/linux_gate.py']
assert gate._image_id(IMAGE) == IMAGE
command = ('/opt/venv/bin/python', '-I', '/src/.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/run_overlay_linux_repaired148_v3.py')
spec = gate.ContainerSpec(image=IMAGE, command=gate.inner_command('run', rest=command), network=False, mounts=(gate.source_mount(ROOT), gate.Mount(target=gate.SCRATCH)), labels=gate._labels('R11-CONFIGURED-BINDING-REPAIRED148', 'run'))
start = HERE / 'overlay-host-repaired148-v3-start.json'
assert not start.exists()
start.write_text(json.dumps({'schema': 'configured-native-overlay-host-diagnostic-start-v2', 'actual_freeze_sha256': sha(FREEZE), 'inner_helper_sha256': sha(HERE / 'run_overlay_linux_repaired148_v3.py'), 'host_helper_sha256': sha(Path(__file__)), 'image': IMAGE, 'network': False, 'docker_argv_shape': gate.create_args(spec, 'RUNNER_ASSIGNS_OWN_SLOT_NAME'), 'ordinary_inner_snapshot_and_offline_editable_install': True, 'actual967_same2_exact_before': True}, indent=2) + '\n')
result = gate._single('run', spec, 'R11-CONFIGURED-BINDING-REPAIRED148', gate.PYTEST_TIMEOUT_S)
unchanged()
out = HERE / 'overlay-host-repaired148-v3-result.json'
assert not out.exists()
out.write_text(json.dumps({'schema': 'configured-native-overlay-host-diagnostic-result-v2', 'exit': result, 'actual967_same2_exact_after': True, 'actual_head_origin_status_exact_after': True, 'start_receipt_sha256': sha(start), 'actual_source_edits': False, 'authoritative_gate_or_adoption_claim': False}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'exit': result, 'actual967_same2_exact_after': True}))
raise SystemExit(result)






