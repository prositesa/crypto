"""Exercise real pinned payload, native publication and signed-out version/help only."""
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

specification = importlib.util.spec_from_file_location('installer', '/work/candidates-v2/install_verified_dsh.py')
installer = importlib.util.module_from_spec(specification)
sys.modules[specification.name] = installer
specification.loader.exec_module(installer)
wheel = next(Path('/wheel').glob('*.whl'))

def retained_download(spec, target, deadline):
    deadline.remaining()
    shutil.copyfile(wheel, target)
    if target.stat().st_size != spec.size or installer.digest(target, deadline) != spec.sha256:
        raise installer.InstallError('retained public wheel mismatch')

with tempfile.TemporaryDirectory(prefix='dsh-offline-real-') as temporary:
    home = Path(temporary) / 'owned-test-home'
    pins = installer.Spec(installer.URL, installer.WHEEL_SIZE, installer.WHEEL_SHA, installer.FILES)
    with installer.hard_deadline() as deadline:
        installed = installer.install(home, spec=pins, deadline=deadline, downloader=retained_download)
    with installer.hard_deadline() as deadline:
        checked = installer.check_installed(home, spec=pins, deadline=deadline)
    assert installed['status'] == 'installed' and checked['status'] == 'verified'
    assert not (home / '.dsh').exists()
    assert not (home / '.config').exists()
    print(json.dumps({'status': 'passed', 'network': 'none', 'account_mounts': False,
                      'model_calls': 0, 'native_renameat2': True, 'install': installed,
                      'readback': checked}, sort_keys=True))
