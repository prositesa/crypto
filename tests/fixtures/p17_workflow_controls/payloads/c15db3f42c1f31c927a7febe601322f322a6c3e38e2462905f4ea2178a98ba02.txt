# CANDIDATE: separate offline Linux x86 Node BUILD/TEST layer; never production/P7/browser.
ARG BASE=trader-linux-test:fdb408989ec3
FROM ${BASE}
USER 0:0
RUN --network=none --mount=type=bind,source=.,target=/portal-node-inputs,ro <<'INSTALL_PORTAL_NODE'
set -eu
/usr/local/bin/python -I - <<'PYTHON'
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import struct
import tarfile

inputs = Path('/portal-node-inputs')
profile_body = (inputs / 'portal-v2-node-amd64.json').read_bytes()
profile = json.loads(profile_body)
if profile['schema'] != 'trader.linux-gate.portal-v2-node-amd64.v1' or profile['platform'] != 'linux/amd64':
    raise RuntimeError('closed Node profile refused')
output = Path('/opt/portal-node-inputs')
output.mkdir()
(output / 'profile.json').write_bytes(profile_body)

def verify(body, row):
    if len(body) != row['bytes'] or hashlib.sha256(body).hexdigest() != row['sha256']:
        raise RuntimeError('public archive/license/binary differs')

def elf(body):
    if len(body) < 64 or body[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', body, 18)[0] != 62:
        raise RuntimeError('Linux x86 ELF64 little-endian required')

node = profile['node']
archive = inputs / 'node' / node['archive']
verify(archive.read_bytes(), node)
license_body = (inputs / 'node' / 'node-v26.5.1.LICENSE').read_bytes()
if len(license_body) != node['license_bytes'] or hashlib.sha256(license_body).hexdigest() != node['license_sha256']:
    raise RuntimeError('Node LICENSE differs')
destination = Path('/opt/portal-node')
destination.mkdir()
with tarfile.open(archive, 'r:xz') as saved:
    for member in saved.getmembers():
        path = PurePosixPath(member.name)
        if path.is_absolute() or '..' in path.parts or path.parts[0] != 'node-v26.5.1-linux-x64' or not (member.isfile() or member.isdir() or member.issym() or member.islnk()):
            raise RuntimeError('Node archive member refused')
    if saved.extractfile(node['license_member']).read() != license_body:
        raise RuntimeError('Node archive/LICENSE association differs')
    saved.extractall(destination, filter='data')
node_body = (destination / node['node_member']).read_bytes()
if len(node_body) != node['node_bytes'] or hashlib.sha256(node_body).hexdigest() != node['node_sha256']:
    raise RuntimeError('Node binary differs')
elf(node_body)
if (destination / node['node_member']).stat().st_mode & 0o777 != node['node_mode']:
    raise RuntimeError('Node binary mode differs')
metadata = json.loads((destination / node['npm_package_member']).read_bytes())
if metadata['name'] != 'npm' or metadata['version'] != node['npm_version']:
    raise RuntimeError('bundled npm differs')
(output / 'npm').mkdir()
(output / 'licenses').mkdir()
for row in profile['npm']:
    source = inputs / 'npm' / row['filename']
    body = source.read_bytes()
    verify(body, row)
    if hashlib.sha512(body).digest() != base64.b64decode(row['integrity'].removeprefix('sha512-'), validate=True):
        raise RuntimeError('npm lock SRI differs')
    with tarfile.open(source, 'r:gz') as saved:
        metadata = json.loads(saved.extractfile(row['package_json_member']).read())
        if metadata['name'] != row['package'] or metadata['version'] != row['version']:
            raise RuntimeError('npm archive identity differs')
        for notice in row['archive_licenses']:
            notice_body = saved.extractfile(notice['member']).read()
            verify(notice_body, notice)
            name = row['package'].replace('@', '').replace('/', '--') + '--' + notice['member'].replace('/', '--')
            (output / 'licenses' / name).write_bytes(notice_body)
        for binary in row.get('native_binaries', []):
            native = saved.extractfile(binary['member']).read()
            verify(native, binary)
            elf(native)
    shutil.copyfile(source, output / 'npm' / row['filename'])
for row in profile['source_license_inputs']:
    body = (inputs / 'licenses' / row['filename']).read_bytes()
    verify(body, row)
    (output / 'licenses' / row['filename']).write_bytes(body)
PYTHON
INSTALL_PORTAL_NODE
USER 1000:1000
