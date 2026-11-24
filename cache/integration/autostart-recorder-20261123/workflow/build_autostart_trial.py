"""Use the already-qualified TEST overlay on the actual verified autostart image."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

repo = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/autostart-recorder-20261123')
canonical = Path('C:/Users/NSDAA/CRYPTO')
source = canonical / '.cache/router/trader-vps-0.1.2-autostart.1-arm64.tar'
output = canonical / '.cache/router/trader-test-autostart-0.1.3-arm64.tar'
evidence = canonical / '.cache/integration/autostart-recorder-20261123'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args):
    return subprocess.run(['git', *args], cwd=repo, env=env, check=True,
        capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert git('rev-parse', 'HEAD') == 'd5152cc8e253a1315009710d2ed313d1ffc1cb5a'
assert not git('status', '--porcelain')
assert not os.path.lexists(output) and not os.path.lexists(output.with_suffix('.tar.partial'))
assert hashlib.sha256(source.read_bytes()).hexdigest() == '4b6e2420f1999f1cdecbeaed0dcf747f4de521d6f62776fddd28e3e279976e0d'
sys.path.insert(0, str(repo))
from scripts import router_autostart_image as autostart
from scripts import router_test_image as image

base_digest = 'sha256:148a7e5f2eb0ed85d373c6f220089dbd0f7934f86c82b96eba0a634c5c97b949'
built = image.build(source, output, manifest_digest=base_digest)
with tarfile.open(source, 'r:') as old, tarfile.open(output, 'r:') as new:
    base = image.read_base(old, base_digest)
    trial = image.read_base(new, built.manifest)
    assert trial.layers[:-1] == base.layers and len(trial.layers) == 10
    original_entry = autostart.entrypoint_from_base(old, base)
    trial_entry = autostart.entrypoint_from_base(new, trial)
    assert original_entry.data == trial_entry.data
    assert hashlib.sha256(trial_entry.data).hexdigest() == '6a3bc564e2879b21aa21da71f37187d8627be6568a3522a60af400b8a1d3cd44'
    assert trial.entries[image.SSHD_CONFIG].data == image.TEST_SSHD_CONFIG.read_bytes()
    assert trial.entries[image.SHADOW].data == image.unlock_root(base.entries[image.SHADOW].data)
    old_runtime, new_runtime = dict(base.config['config']), dict(trial.config['config'])
    old_runtime.pop('Labels', None)
    new_runtime.pop('Labels', None)
    assert old_runtime == new_runtime
    assert trial.config['history'][:-1] == base.config['history']
    assert trial.config['rootfs']['diff_ids'][:-1] == base.config['rootfs']['diff_ids']
checksum = output.with_name(output.name + '.sha256')
with checksum.open('x', encoding='utf-8', newline='\n') as saved:
    saved.write(f'{built.sha256} *{output.name}\n')
proof = {'decision': 'AUTOSTART-TRIAL-EXACT-PRODUCTION-IMAGE-20261124',
    'source_head': git('rev-parse', 'HEAD'), 'grade': 'ARTIFACT_BYTE_VERIFICATION_NOT_NATIVE_BOOT_ACCEPTANCE',
    'official_builder': 'scripts/router_test_image.py::build',
    'base': str(source), 'base_manifest': base_digest,
    'path': str(output), 'size': built.size, 'sha256': built.sha256, 'manifest': built.manifest,
    'entrypoint_sha256': hashlib.sha256(trial_entry.data).hexdigest(),
    'nine_parent_layers_byte_verified': True, 'entrypoint_byte_identical_to_actual_production_candidate': True,
    'runtime_configuration_unchanged_except_test_labels': True,
    'only_added_layer': ['etc/shadow', 'etc/ssh/sshd_config', 'scratch/'],
    'arm_code_executed': False, 'native_boot_trial': 'UNRUN', 'router_changes': False,
    'existing_source_qualification_reused': 'd515 x86B1443/A35 +nativeB1443/A35; source unchanged'}
with (evidence / 'trial-artifact-proof.json').open('x', encoding='utf-8') as saved:
    json.dump(proof, saved, indent=2)
print(json.dumps({name: proof[name] for name in ['path', 'size', 'sha256', 'manifest', 'native_boot_trial']}))
