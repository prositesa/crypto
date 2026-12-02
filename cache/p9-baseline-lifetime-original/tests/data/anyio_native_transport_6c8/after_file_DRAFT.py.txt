from __future__ import annotations
import base64
import hashlib
import json
import os
import platform
import select
import signal
import socket
import stat
import subprocess
import sys
import time
HEAD = '6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
TASK = 'anyio-416-6c8fe9bc8-20261112'
BASE = '/data/' + TASK
DATA_ID = [66304, 22549396, 1000, 1000, 488]
DIRS = ('', 'inputs', 'inputs/scripts', 'inputs/deps', 'inputs/deps/locks', 'tmp')
ASSETS = {'scripts/lock.py': {'sha256': '816ef17c33648bc88a07bda1223a1870e405262b004850881fda7b04e62d67df', 'bytes': 55848}, 'pyproject.toml': {'sha256': 'ce02eb06e15eae0fc13ccdeddf2e5b074dcd758a3b50f54a63b60c698d5673fe', 'bytes': 41197}, 'requirements.lock': {'sha256': 'ec4bc709a410eb7d62fd3779f85a9c3cbaae0246374cb531a15d6f5f1bc7fbb9', 'bytes': 8721}, 'requirements-dev.lock': {'sha256': '33182bebdb2df06c289e6d806a95e1340d0b76b96901b54ff1b6f7ae449cfa46', 'bytes': 13986}, 'deps/locks/core.lock': {'sha256': '430a88488e50f694aed8a89d4af9793e9d4769261858aea30cce881dfeb15e88', 'bytes': 5152}, 'deps/locks/dash.lock': {'sha256': '03386c64f1d1a0dba5457fecdc5cc31ddc6e678d0a0148afe5c48c84bd6520c6', 'bytes': 3573}, 'deps/locks/shim.lock': {'sha256': 'c71e688eadb318d5af765a1fbe2959b6272bdc344083b27288e20b9a2dfd04d4', 'bytes': 6040}, 'deps/locks/harness.lock': {'sha256': '7b0dc7623a37dc8633b08251e55f275f03554aab57476f541157c2501ef0dd7e', 'bytes': 2681}, 'deps/locks/ctl.lock': {'sha256': '4ebf432edc4694a65aba205f9bfb0745d0337d6de9aae501e83a5226a69da07e', 'bytes': 1717}, 'deps/locks/lab.lock': {'sha256': 'd5e8a435ce5e07436d08ae56fe8847ed583ebefe224763d4ecfafc08d36e75bd', 'bytes': 2097}}

def require(ok, word):
    if not ok:
        raise ValueError(word)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def identity(value):
    return [value.st_dev, value.st_ino, value.st_uid, value.st_gid, stat.S_IMODE(value.st_mode)]

def file_identity(value):
    return [value.st_dev, value.st_ino, value.st_mode, value.st_uid, value.st_gid, value.st_nlink, value.st_size, value.st_mtime_ns, value.st_ctime_ns]

def header():
    require(sys.platform == 'linux' and platform.machine() == 'aarch64' and (sys.version_info[:3] == (3, 14, 8)) and (socket.gethostname() == 'trader-test') and (os.getresuid() == (1000, 1000, 1000)) and (os.getresgid() == (1000, 1000, 1000)) and (platform.libc_ver() == ('glibc', '2.41')), 'EXACT_NATIVE_CARRIER_REQUIRED')
    return {'system': sys.platform, 'machine': platform.machine(), 'python': platform.python_version(), 'hostname': socket.gethostname(), 'uid': list(os.getresuid()), 'gid': list(os.getresgid()), 'glibc': list(platform.libc_ver()), 'python_executable': sys.executable}

def directory_flags():
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC

def row5(value):
    return type(value) is list and len(value) == 5 and all((type(v) is int for v in value))

def row9(value):
    return type(value) is list and len(value) == 9 and all((type(v) is int for v in value))

def envelope(raw, need_directories):
    require(type(raw) is str and len(raw.encode('utf-8')) <= 32768, 'BOUNDED_ENVELOPE_REQUIRED')
    value = json.loads(raw)
    required = {'format', 'source_head', 'data_id', 'image_id', 'image_receipt_sha256', 'runs_id', 'runner_lock_id', 'directories', 'files'}
    require(type(value) is dict and set(value) == required, 'EXACT_ENVELOPE_SCHEMA_REQUIRED')
    require(value['format'] == 'anyio.native-envelope.v1' and value['source_head'] == HEAD and (value['data_id'] == DATA_ID), 'EXACT_ORIGINAL_SOURCE_DATA_REQUIRED')
    for key in ('image_id', 'image_receipt_sha256'):
        require(type(value[key]) is str and len(value[key]) == 64 and all((c in '0123456789abcdef' for c in value[key])) and (int(value[key], 16) != 0), 'MEASURED_IMAGE_JOIN_REQUIRED')
    require(row5(value['runs_id']) and row9(value['runner_lock_id']), 'ORIGINAL_RUNNER_IDS_REQUIRED')
    runs, lock = (value['runs_id'], value['runner_lock_id'])
    require(runs[0] == DATA_ID[0] and runs[2:4] == [1000, 1000] and (not runs[4] & 18) and (lock[0] == DATA_ID[0]) and stat.S_ISREG(lock[2]) and (stat.S_IMODE(lock[2]) == 384) and (lock[3:7] == [1000, 1000, 1, 0]), 'ORIGINAL_RUNNER_CUSTODY_REQUIRED')
    dirs = value['directories']
    require(type(dirs) is dict and (set(dirs) == set(DIRS) if need_directories else dirs == {}), 'ORIGINAL_DIRECTORY_IDS_REQUIRED')
    require(all((row5(r) and r[0] == DATA_ID[0] and (r[1] > 0) and (r[2:] == [1000, 1000, 448]) for r in dirs.values())) and len({tuple(r[:2]) for r in dirs.values()}) == len(dirs), 'ORIGINAL_DIRECTORY_CUSTODY_REQUIRED')
    files = value['files']
    require(type(files) is dict and set(files) <= set(ASSETS), 'FINITE_FILE_IDS_REQUIRED')
    require(all((row9(r) and r[0] == DATA_ID[0] and (r[1] > 0) and stat.S_ISREG(r[2]) and (stat.S_IMODE(r[2]) == 420) and (r[3:6] == [1000, 1000, 1]) and (r[6] == ASSETS[n]['bytes']) for n, r in files.items())) and len({tuple(r[:2]) for r in files.values()}) == len(files), 'ORIGINAL_FILE_IDS_REQUIRED')
    return value

def asset_name(name):
    require(type(name) is str and name in ASSETS, 'FINITE_ASSET_REQUIRED')
    return name

def absent(fd, name):
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise ValueError('FRESH_ABSENCE_REQUIRED')

def data_current(fd):
    require(identity(os.fstat(fd)) == DATA_ID and identity(os.stat('/data', follow_symlinks=False)) == DATA_ID, 'ORIGINAL_DATA_CHANGED')

def open_dirs(value, fds):
    data = os.open('/data', directory_flags())
    fds.append(data)
    data_current(data)
    opened = {}
    for relative in DIRS:
        parent_name, _, leaf = relative.rpartition('/')
        parent = data if relative == '' else opened[parent_name]
        leaf = TASK if relative == '' else leaf
        fd = os.open(leaf, directory_flags(), dir_fd=parent)
        fds.append(fd)
        require(identity(os.fstat(fd)) == value['directories'][relative] and identity(os.stat(leaf, dir_fd=parent, follow_symlinks=False)) == value['directories'][relative], 'ORIGINAL_DIRECTORY_CHANGED')
        opened[relative] = fd
    return (data, opened)

def dirs_current(value, data, opened, remaining=DIRS):
    data_current(data)
    for relative in remaining:
        parent_name, _, leaf = relative.rpartition('/')
        parent = data if relative == '' else opened[parent_name]
        leaf = TASK if relative == '' else leaf
        require(identity(os.fstat(opened[relative])) == value['directories'][relative] and identity(os.stat(leaf, dir_fd=parent, follow_symlinks=False)) == value['directories'][relative], 'ORIGINAL_DIRECTORY_CHANGED')

def file_check(value, opened, name):
    asset_name(name)
    parent, _, leaf = ('inputs/' + name).rpartition('/')
    fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=opened[parent])
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and ((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (1000, 1000, 420)) and (info.st_size == ASSETS[name]['bytes']), 'EXACT_INSTALLED_FILE_REQUIRED')
        before = file_identity(info)
        if name in value['files']:
            require(before == value['files'][name], 'ORIGINAL_INSTALLED_FILE_CHANGED')
        chunks = []
        remaining = info.st_size + 1
        while remaining:
            raw = os.read(fd, min(65536, remaining))
            if not raw:
                break
            chunks.append(raw)
            remaining -= len(raw)
        raw = b''.join(chunks)
        require(len(raw) == ASSETS[name]['bytes'] and digest(raw) == ASSETS[name]['sha256'], 'EXACT_INSTALLED_HASH_REQUIRED')
        require(file_identity(os.fstat(fd)) == before and file_identity(os.stat(leaf, dir_fd=opened[parent], follow_symlinks=False)) == before, 'INSTALLED_FILE_CHANGED_DURING_READ')
        absent(opened[parent], leaf + '.sync-new')
        absent(opened[parent], leaf + '.sync-prev')
        return before
    finally:
        os.close(fd)

def main():
    require(len(sys.argv) == 3, 'EXACT_AFTER_ARGV_REQUIRED')
    value = envelope(sys.argv[1], True)
    name = asset_name(sys.argv[2])
    require(value['files'] == {}, 'FIRST_AFTER_ORIGINAL_OBSERVATION_REQUIRED')
    header()
    fds = []
    try:
        data, opened = open_dirs(value, fds)
        row = file_check(value, opened, name)
        dirs_current(value, data, opened)
    finally:
        for fd in reversed(fds):
            os.close(fd)
    print(json.dumps({'format': 'anyio.after-file.v1', 'source_head': HEAD, 'name': name, 'id': row, 'sha256': ASSETS[name]['sha256'], 'data_after': DATA_ID}, sort_keys=True, separators=(',', ':')))
if __name__ == '__main__':
    main()
