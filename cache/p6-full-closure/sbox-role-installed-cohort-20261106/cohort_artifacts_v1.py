"""CACHE-ONLY native x86 component preparation; never product image approval.

No container, native command, installation or production file is changed here.
The release Target and official Docker context remain ARM-only. This component
uses the exact retained native wheel bytes and the real pure SafeBox distribution.
"""
from pathlib import Path, PurePosixPath
import csv
import hashlib
import io
import json
import re
import stat
import subprocess
import sys
from types import ModuleType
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


def load(name, data, label):
    """Execute only the captured, Git-verified producer bytes, without reopening."""
    module = ModuleType(name)
    module.__file__ = label
    sys.modules[name] = module
    exec(compile(data, label, 'exec'), module.__dict__)
    return module


def safe_name(name):
    assert type(name) is str and name and '\\' not in name and '\x00' not in name
    p = PurePosixPath(name)
    assert not p.is_absolute() and p.as_posix() == name
    assert not {'', '.', '..', '.git', '.cache', '.env', '__pycache__'} & set(name.split('/'))
    return name


def regular(path, root):
    """Refuse links/junctions before reading and retain physical metadata identity."""
    assert path.is_relative_to(root)
    for item in (root, *reversed(path.relative_to(root).parents),):
        candidate = item if item == root else root / item
        info = candidate.lstat()
        assert not info.st_file_attributes & 1024 if hasattr(info, 'st_file_attributes') else True
        assert stat.S_ISDIR(info.st_mode) and not candidate.is_symlink()
    before = path.lstat()
    assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and not path.is_symlink()
    assert not before.st_file_attributes & 1024 if hasattr(before, 'st_file_attributes') else True
    data = path.read_bytes()
    after = path.lstat()
    fields = ('st_dev', 'st_ino', 'st_mode', 'st_nlink', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    assert tuple(getattr(before, k) for k in fields) == tuple(getattr(after, k) for k in fields)
    return data


def prepare(archive, output, *, archive_format, expected_head, expected_zip_sha256, expected_inventory_sha256):
    """Create a new bounded artifact packet only after all frozen inputs qualify.

    The caller must separately pin this preparer's bytes and obtain independent
    source review before consuming this packet in a new native Root driver.
    """
    archive, output = Path(archive).resolve(), Path(output).resolve()
    assert any(archive.is_relative_to(root) for root in (
        ROOT / '.cache/p6-full-closure',
        ROOT / '.cache/continuation-20261024/linux-archives',
    ))
    assert output.is_relative_to(ROOT / '.cache/p6-full-closure/sbox-role-installed-cohort-20261106')
    assert not output.exists()
    assert not output.is_relative_to(archive) and not archive.is_relative_to(output)
    assert re.fullmatch('[0-9a-f]{40}', expected_head)
    assert all(re.fullmatch('[0-9a-f]{64}', v) for v in (expected_zip_sha256, expected_inventory_sha256))
    manifest_bytes = regular(archive / 'manifest.json', archive)
    assert digest(manifest_bytes) == expected_inventory_sha256
    manifest = json.loads(manifest_bytes.decode('utf-8'))
    assert manifest['head'] == expected_head and manifest['archive_sha256'] == expected_zip_sha256
    if archive_format == 'git-source-v1':
        assert set(manifest) == {'head', 'archive_sha256', 'files'}
        zip_name = 'source.zip'
    else:
        assert archive_format == 'git-frozen-v1'
        assert manifest['all_git_blobs_match'] is True and not manifest.get('overlays')
        zip_name = 'frozen.zip'
    zipped_bytes = regular(archive / zip_name, archive)
    assert digest(zipped_bytes) == expected_zip_sha256
    assert type(manifest['files']) is dict and 0 < len(manifest['files']) <= 10000
    names = {safe_name(name) for name in manifest['files']}
    assert all(type(v) is str and re.fullmatch('[0-9a-f]{64}', v) for v in manifest['files'].values())
    # Git object identity is real local shared-repository state, not a manifest flag.
    rows = subprocess.check_output(['git', 'ls-tree', '-rz', expected_head], cwd=ROOT).split(b'\0')
    blobs = {}
    for row in rows:
        if row:
            fields, name = row.split(b'\t', 1)
            mode, kind, oid = fields.decode('ascii').split()
            assert kind == 'blob' and mode in {'100644', '100755'}
            blobs[safe_name(name.decode('utf-8'))] = oid
    assert set(blobs) == names
    source = archive / 'source'
    with zipfile.ZipFile(io.BytesIO(zipped_bytes)) as zipped:
        assert zipped.comment.decode('ascii') == expected_head
        assert all(safe_name(i.filename.rstrip('/')) for i in zipped.infolist())
        files = [item for item in zipped.infolist() if not item.is_dir()]
        assert len(files) == len(names) and {safe_name(i.filename) for i in files} == names
        assert all(not stat.S_ISLNK(i.external_attr >> 16) for i in files)
        contents = {i.filename: zipped.read(i) for i in files}
    assert all(digest(data) == manifest['files'][name] for name, data in contents.items())
    assert all(hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest() == blobs[name] for name, data in contents.items())
    # The immutable verified Git ZIP is the SOLE producer/exec input. The original
    # native runner may have added its own ignored receipts in source/.cache;
    # those remain untouched and are never scanned, copied, imported or inputs.
    assert all(regular(source / name, source) == data for name, data in contents.items())
    assert digest(contents['deps/locks/safebox.lock']) == LOCK_SHA
    # Distribution is the actual tracked production packager, not an imitation.
    builder = load('root_component_bootstrap_builder', contents['scripts/deploy/build_sbox_bootstrap.py'], 'verified:scripts/deploy/build_sbox_bootstrap.py')
    wheel, census_bytes = builder.distribution(contents)
    assert builder.WHEEL_NAME == BOOTSTRAP
    inventory = json.loads(census_bytes)
    expected = {
        name.removeprefix('src/'): {'sha256': digest(data), 'size': len(data)}
        for name, data in contents.items() if name.startswith('src/trader_safebox/')
    }
    assert inventory['files'] == expected
    assert inventory['source_files'] == len(expected)
    assert inventory['source_bytes'] == sum(row['size'] for row in expected.values())
    # Native x86 is explicitly outside release_manifest.Target. Do not relabel it
    # as ARM or alter Target/_compatible_wheel/official context enforcement.
    rm = load('root_component_release_manifest', contents['deploy/router/release_manifest.py'], 'verified:deploy/router/release_manifest.py')
    locked = rm.parse_lock(contents['deps/locks/safebox.lock'])
    pins = {row.name: row for row in locked}
    assert {name: row.version for name, row in pins.items()} == {
        'cffi': '2.1.1', 'cryptography': '50.0.2', 'pycparser': '3.0', 'websockets': '17.2'
    }
    retained = ROOT / '.cache/p6-full-closure/offline-wheels/x86_64/wheels'
    assert retained.resolve(strict=True) == retained
    assert {p.name for p in retained.iterdir() if p.is_file()} == set(WHEELS)
    artifact = {'safebox.lock': contents['deps/locks/safebox.lock'], BOOTSTRAP: wheel, 'source.json': census_bytes}
    distributions = set()
    for name, (sha, size) in WHEELS.items():
        path = retained / name
        assert not path.is_symlink()
        data = regular(path, retained)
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
    rm._wheel_record(rm.wheel_contents(wheel), 'trader_safebox_bootstrap-0.dist-info')
    output.mkdir()
    for name, data in artifact.items():
        (output / name).write_bytes(data)
    packet = {
        'status': 'COMPONENT_ARTIFACTS_ONLY_NATIVE_UNRUN',
        'head': manifest['head'], 'source_zip_sha256': manifest['archive_sha256'],
        'files': {name: {'sha256': digest(data), 'size': len(data)} for name, data in artifact.items()},
        'source_inventory_sha256': expected_inventory_sha256,
        'archive_format': archive_format,
        'producer_input': 'captured Git ZIP bytes only',
        'filesystem_extras_used_as_inputs': False,
        'script_sha256': digest(Path(__file__).read_bytes()),
        'target': 'native-x86-component-only; native pip compatibility still required',
        'product_target_changed': False, 'image_or_role_accepted': False,
    }
    assert all(digest((output / name).read_bytes()) == row['sha256'] for name, row in packet['files'].items())
    assert all(digest(regular(source / name, source)) == sha for name, sha in manifest['files'].items())
    assert regular(archive / 'manifest.json', archive) == manifest_bytes
    assert digest(regular(archive / zip_name, archive)) == manifest['archive_sha256']
    (output / 'ARTIFACT_PACKET.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
    return packet


if __name__ == '__main__':
    raise SystemExit('SOURCE REVIEW REQUIRED; use prepare only from a separately reviewed closed driver')
