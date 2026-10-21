"""Use the normal existing isolated runner; no tracked edits or alternate imports."""
from pathlib import Path
import hashlib
import json
import runpy
import sys

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BINDING = HERE.parent / 'native-configured-binding-v1'
FREEZE = HERE / 'actual211-before-v17-v1.json'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
ADOPTION = HERE / 'actual7-adoption-v17-v1.json'
assert sha(FREEZE) == json.loads(ADOPTION.read_text())['actual_freeze_sha256']
freeze = json.loads(FREEZE.read_text())
meta = runpy.run_path(str(BINDING / 'observe_whole_freeze_v1.py'), run_name='source_metadata_only')


def unchanged():
    assert len(freeze['pins']) == 969
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    assert meta['inventory']() == set(freeze['pins']) | set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
    assert all(sha(ROOT / p) == value for p, value in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
    assert meta['git']('rev-parse', 'HEAD') == meta['git']('rev-parse', 'origin/main') == freeze['head']
    assert meta['git']('status', '--porcelain') == freeze['git_status_before_actual_runtime']


unchanged()
sys.path.insert(0, str(ROOT))  # Existing tool module only; no product import.
from scripts import linux_gate as gate

assert sha(ROOT / 'scripts/linux_gate.py') == freeze['pins']['scripts/linux_gate.py']
assert gate._image_id(IMAGE) == IMAGE
command = ('/opt/venv/bin/python', '-I', '/src/.cache/p4-impl/R11/resume-20261019/native-guard-policy-binding-v1/run_actual211_linux_v17.py')
label = 'R11-GUARD-BINDING-ACTUAL211'
spec = gate.ContainerSpec(image=IMAGE, command=gate.inner_command('run', rest=command), network=False, mounts=(gate.source_mount(ROOT), gate.Mount(target=gate.SCRATCH)), labels=gate._labels(label, 'run'))
start = HERE / 'actual211-host-start-v1.json'
assert not start.exists()
start.write_text(json.dumps({'schema': 'native-guard-association-cache-host-actual211-start-v1', 'freeze_sha256': sha(FREEZE), 'bundle_sha256': sha(HERE / 'candidate-bundle-v17-pinned.json'), 'inner_helper_sha256': sha(HERE / 'run_actual211_linux_v17.py'), 'host_helper_sha256': sha(Path(__file__)), 'image': IMAGE, 'network': False, 'normal_docker_argv': gate.create_args(spec, 'RUNNER_ASSIGNS_SLOT'), 'actual969_same2_inventory970_exact_before': True, 'no_product_import_on_host': True}, indent=2) + '\n')
result = gate._single('run', spec, label, gate.PYTEST_TIMEOUT_S)
unchanged()
out = HERE / 'actual211-host-result-v1.json'
assert not out.exists()
out.write_text(json.dumps({'schema': 'native-guard-association-cache-host-actual211-result-v1', 'exit': result, 'actual969_same2_inventory970_exact_after': True, 'start_receipt_sha256': sha(start), 'fullgate_acceptance': False}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'exit': result, 'actual_freeze_exact': True}))
raise SystemExit(result)

