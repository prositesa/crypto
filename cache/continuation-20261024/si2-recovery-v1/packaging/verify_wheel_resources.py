"""Offline native wheel evidence only; no product imports or release authority."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import zipfile

control = Path('/si2-control')
source = Path('/src')
out = Path('/si2-proof')
data = json.loads((control / 'input.json').read_text(encoding='utf-8'))
assert not (out / 'resource-result.json').exists()
assert sys.version_info[:3] == (3, 14, 8), sys.version
assert platform.machine() == 'x86_64', platform.machine()
stage = Path('/scratch/si2-wheel-source')
stage.mkdir()
for name, digest in data['source_files'].items():
    rel = PurePosixPath(name)
    assert not rel.is_absolute() and '..' not in rel.parts and str(rel) == name
    original = source / name
    assert stat.S_ISREG(original.lstat().st_mode)
    raw = original.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest, name
    target = stage / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    os.utime(target, (data['source_date_epoch'], data['source_date_epoch']))
wheel_dir = Path('/scratch/si2-wheel')
wheel_dir.mkdir()
env = {
    'PATH': os.environ['PATH'],
    'PIP_CONFIG_FILE': '/dev/null',
    'PIP_NO_INDEX': '1',
    'PIP_DISABLE_PIP_VERSION_CHECK': '1',
    'PYTHONHASHSEED': '0',
    'SOURCE_DATE_EPOCH': str(data['source_date_epoch']),
}
command = [sys.executable, '-I', '-m', 'pip', 'wheel', '--no-index', '--no-deps',
           '--no-build-isolation', '--no-cache-dir', '--wheel-dir', str(wheel_dir), str(stage)]
built = subprocess.run(command, cwd=stage, env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding='utf-8', timeout=180)
(out / 'pip-wheel.log').write_text(built.stdout, encoding='utf-8')
built.check_returncode()
wheels = list(wheel_dir.glob('*.whl'))
assert len(wheels) == 1, wheels
wheel = wheels[0]
assert wheel.stat().st_size <= 128 * 1024 * 1024
observed = {}
with zipfile.ZipFile(wheel) as archive:
    infos = archive.infolist()
    names = [item.filename for item in infos]
    assert len(infos) <= 10000 and len(names) == len(set(names))
    found = sorted(name[len('trader_safebox/'):] for name in names
                   if name.startswith('trader_safebox/') and name.endswith(('.json', '.toml')))
    assert found == sorted(data['resources']), found
    for name, digest in data['resources'].items():
        raw = archive.read('trader_safebox/' + name)
        assert hashlib.sha256(raw).hexdigest() == digest, name
        observed[name] = {'sha256': digest, 'bytes': len(raw)}
    for name in data['source_files']:
        if name.startswith('src/trader_safebox/venues/') and name.endswith('.py'):
            member = name.removeprefix('src/')
            assert hashlib.sha256(archive.read(member)).hexdigest() == data['source_files'][name]
shutil.copyfile(wheel, out / wheel.name)
result = {'status': 'PASS', 'head': data['head'], 'python': sys.version,
          'architecture': platform.machine(), 'network': 'none', 'pip_exit': built.returncode,
          'wheel': wheel.name, 'wheel_sha256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
          'resource_count': len(observed), 'resources': observed,
          'canonical_builder_module_bytes_exact': True,
          'qualification': 'Actual offline source wheel contents only; no release, admission or phase acceptance.'}
(out / 'resource-result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('SI2-RESOURCE-RESULT ' + json.dumps(result, sort_keys=True), flush=True)
