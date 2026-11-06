"""CACHE-ONLY native x86 component preparation; never product image approval.

No container, native command, installation or production file is changed here.
The release Target and official Docker context remain ARM-only. This component
uses the exact retained native wheel bytes and the real pure SafeBox distribution.
"""
from pathlib import Path
import csv
import hashlib
import importlib.util
import io
import json
import sys
import zipfile

ROOT = Path('C:/Users/NSDAA/CRYPTO')
LOCK_SHA = '3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d'
WHEELS = {
    'cffi-2.1.1-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl': ('b0431303acaea1089ad4b3e9ce4e6518193def1118d4073ca848635ee4ea2e96', 221525),
    'cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl': ('9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079', 4752576),
    'pycparser-3.0-py3-none-any.whl': ('b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992', 48172),
    'websockets-17.2-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl': ('42cbca10f82a8b2fb1536e8a0830ca6ceeb6bb3d8d64b766e0795369135654a8', 225430),
}
BOOTSTRAP = 'trader_safebox_bootstrap-0-py3-none-any.whl'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def prepare(archive, output):
    """Create a new bounded artifact packet only after all frozen inputs qualify.

    The caller must separately pin this preparer's bytes and obtain independent
    source review before consuming this packet in a new native Root driver.
    """
    archive, output = Path(archive).resolve(), Path(output).resolve()
    assert archive.is_relative_to(ROOT / '.cache/p6-full-closure')
    assert output.is_relative_to(ROOT / '.cache/p6-full-closure/sbox-role-installed-cohort-20261106')
    assert not output.exists()
    manifest = json.loads((archive / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['all_git_blobs_match'] is True and not manifest.get('overlays')
    assert digest((archive / 'frozen.zip').read_bytes()) == manifest['archive_sha256']
    source = archive / 'source'
    contents = {name: (source / name).read_bytes() for name in manifest['files']}
    assert all(digest(data) == manifest['files'][name] for name, data in contents.items())
    assert all(not (source / name).is_symlink() for name in contents)
    assert digest(contents['deps/locks/safebox.lock']) == LOCK_SHA
    # Distribution is the actual tracked production packager, not an imitation.
    builder = load('root_component_bootstrap_builder', source / 'scripts/deploy/build_sbox_bootstrap.py')
    wheel, census = builder.distribution(contents)
    assert builder.WHEEL_NAME == BOOTSTRAP
    inventory = json.loads(census)
    expected = {
        name.removeprefix('src/'): {'sha256': digest(data), 'size': len(data)}
        for name, data in contents.items() if name.startswith('src/trader_safebox/')
    }
    assert inventory['files'] == expected
    assert inventory['source_files'] == len(expected)
    assert inventory['source_bytes'] == sum(row['size'] for row in expected.values())
    # Native x86 is explicitly outside release_manifest.Target. Do not relabel it
    # as ARM or alter Target/_compatible_wheel/official context enforcement.
    rm = load('root_component_release_manifest', source / 'deploy/router/release_manifest.py')
    locked = rm.parse_lock(contents['deps/locks/safebox.lock'])
    pins = {row.name: row for row in locked}
    assert {name: row.version for name, row in pins.items()} == {
        'cffi': '2.1.1', 'cryptography': '50.0.2', 'pycparser': '3.0', 'websockets': '17.2'
    }
    retained = ROOT / '.cache/p6-full-closure/offline-wheels/x86_64/wheels'
    assert {p.name for p in retained.iterdir() if p.is_file()} == set(WHEELS)
    artifact = {'safebox.lock': contents['deps/locks/safebox.lock'], BOOTSTRAP: wheel, 'source.json': census}
    distributions = set()
    for name, (sha, size) in WHEELS.items():
        path = retained / name
        assert not path.is_symlink()
        data = path.read_bytes()
        assert len(data) == size and digest(data) == sha
        info = rm.wheel_name(name)
        assert info.distribution not in distributions
        pin = pins[info.distribution]
        assert info.version == pin.version and digest(data) in pin.hashes
        members = rm.wheel_contents(data)
        rm._wheel_record(members, info.dist_info)
        assert any(tag == 'any' or tag.endswith('_x86_64') for tag in info.platform_tags)
        distributions.add(info.distribution)
        artifact[name] = data
    assert distributions == set(pins)
    with zipfile.ZipFile(io.BytesIO(wheel)) as bundle:
        assert {name for name in bundle.namelist() if name.startswith('trader_safebox/')} == set(expected)
        for name, row in expected.items():
            data = bundle.read(name)
            assert len(data) == row['size'] and digest(data) == row['sha256']
        record_name = 'trader_safebox_bootstrap-0.dist-info/RECORD'
        record = list(csv.reader(io.StringIO(bundle.read(record_name).decode('utf-8'))))
        assert len({row[0] for row in record}) == len(record) == len(bundle.namelist())
    output.mkdir()
    for name, data in artifact.items():
        (output / name).write_bytes(data)
    packet = {
        'status': 'COMPONENT_ARTIFACTS_ONLY_NATIVE_UNRUN',
        'head': manifest['head'], 'source_zip_sha256': manifest['archive_sha256'],
        'files': {name: {'sha256': digest(data), 'size': len(data)} for name, data in artifact.items()},
        'source_inventory_sha256': digest((archive / 'manifest.json').read_bytes()),
        'script_sha256': digest(Path(__file__).read_bytes()),
        'target': 'native-x86-component-only; native pip compatibility still required',
        'product_target_changed': False, 'image_or_role_accepted': False,
    }
    assert all(digest((output / name).read_bytes()) == row['sha256'] for name, row in packet['files'].items())
    assert all(digest((source / name).read_bytes()) == sha for name, sha in manifest['files'].items())
    assert digest((archive / 'frozen.zip').read_bytes()) == manifest['archive_sha256']
    (output / 'ARTIFACT_PACKET.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
    return packet


if __name__ == '__main__':
    raise SystemExit('SOURCE REVIEW REQUIRED; use prepare only from a separately reviewed closed driver')
