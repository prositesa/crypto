"""Prepared model-free VERSION Root2 bounded control. ROOT alone executes it.

No source freeze, Git, router, extra capability, native substitute or provider
operation is performed. The supplied frozen directory must already be qualified.
"""
from __future__ import annotations
import argparse
import base64
import zlib
import ast
import hashlib
import importlib.util
import json
import re
import stat
import subprocess
import sys
import time
from pathlib import Path
PROJECT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = PROJECT / '.cache/p6-full-closure'
HERE = Path(__file__).resolve().parent
TAG = 'trader-linux-test:c4c2f8cdce5c'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
PINS = {'deploy/router/brain_clock_probe.py': '2d6ea58a91e03fb6a45d9b0b7eefd9885876b53f640680d5c32cb3200bd829cc', 'deploy/router/brain_root_policy.py': '529876db8b24548e957274ad4b2cf1de73110e0ad2c7cbcd06b9713b75f07ca3', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f', 'deploy/router/brain_startup.py': '7e031c05610546e5cdf60039a04887d46a4248d0bf8aace80aa4fc1d633abe68', 'deploy/router/brain_startup_coordinator.py': '92857db2ffa058a6bb980681b6aaeab7baa8f68f3c86b53b2943459d5a3ad210', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '568090c3641cca80238d87661238363fd82358c3580187655e48b3e9ca877396', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'src/trader_safebox/attestd/data/deciders.toml': '6a217613c8f3e212a9d10ab005da95a42b156436f14e6946bc025c35f1ff7cea', 'tests/unit/deploy/test_brain_version_startup.py': 'fd362bc61dab4cd38a0881eec18543f3083d4e36d593d22cc8c3066318f2c68c'}
SOURCE6_BINDING = {'frozen': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\installed-projection-v1\\native-source6-b10', 'head': 'b10deb0702f7766ee5ad0aade8db52366cd76f1d', 'archive_sha256': 'f882aa6083c7079fc0cc666687a37b65b8e97b6dab3cd30f717e7306d40925fc', 'manifest_sha256': 'e7c171bfcd467028db117fcc231a0eefcdd7d41456d7d053e7e5d7dfd3a35570', 'file_count': 2022, 'source6_claim': {'path': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-full-closure\\installed-projection-v1\\observed-install-coupled-ownership-v1.json', 'sha256': '201d74fb11d088ef17200efc4fb755e1dc423ae44a1a317fa0f1cd8d943f9ed0'}}
CASES = ('observed', 'mismatch-held')
MANIFEST_TARGET = '/root-version-frozen-manifest.json'
CONTAINER_DRIVER = "from pathlib import Path\nimport errno, hashlib, json, os, runpy, shutil, stat, sys, tempfile\nsys.dont_write_bytecode = True\n\ndef closed_hook(_kind, error, _tb):\n    import ast\n    known_classes = {('builtins', name): name for name in ('AssertionError', 'RuntimeError', 'OSError', 'PermissionError', 'FileNotFoundError', 'ValueError', 'TypeError', 'KeyError', 'ImportError', 'ModuleNotFoundError', 'AttributeError', 'KeyboardInterrupt', 'TimeoutError', 'ChildProcessError', 'ProcessLookupError', 'BrokenPipeError', 'ConnectionResetError', 'EOFError')}\n    known_classes.update({('json.decoder', 'JSONDecodeError'): 'JSONDecodeError', ('_pytest.outcomes', 'Failed'): 'PytestFailed', ('_pytest.outcomes', 'Skipped'): 'PytestSkipped', ('subprocess', 'CalledProcessError'): 'CalledProcessError', ('subprocess', 'TimeoutExpired'): 'TimeoutExpired', ('struct', 'error'): 'StructError', ('tomllib', 'TOMLDecodeError'): 'TOMLDecodeError', ('tomllib._parser', 'TOMLDecodeError'): 'TOMLDecodeError', ('deploy.router.brain_startup', 'StartupHeldError'): 'StartupHeldError', ('deploy.router.supervisor_image', 'ImageError'): 'ImageError'})\n    for name in ('HelperError', 'HeldError', 'NotSignedInError', 'AccountMetadataRefusedError', 'CleanupFailedError', 'WorkerShutdownError', 'RemoteRefusalError', 'RemoteFailureError'):\n        known_classes['deploy.router.brain_spawn_helper', name] = name\n    known_pins = {'deploy/router/brain_clock_probe.py': '2d6ea58a91e03fb6a45d9b0b7eefd9885876b53f640680d5c32cb3200bd829cc', 'deploy/router/brain_root_policy.py': '529876db8b24548e957274ad4b2cf1de73110e0ad2c7cbcd06b9713b75f07ca3', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f', 'deploy/router/brain_startup.py': '7e031c05610546e5cdf60039a04887d46a4248d0bf8aace80aa4fc1d633abe68', 'deploy/router/brain_startup_coordinator.py': '92857db2ffa058a6bb980681b6aaeab7baa8f68f3c86b53b2943459d5a3ad210', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '568090c3641cca80238d87661238363fd82358c3580187655e48b3e9ca877396', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'src/trader_safebox/attestd/data/deciders.toml': '6a217613c8f3e212a9d10ab005da95a42b156436f14e6946bc025c35f1ff7cea', 'tests/unit/deploy/test_brain_version_startup.py': 'fd362bc61dab4cd38a0881eec18543f3083d4e36d593d22cc8c3066318f2c68c'}\n    catalog = {}\n\n    def known_frame(frame, line):\n        filename = frame.f_code.co_filename\n        if filename == '<string>' and frame.f_globals is globals():\n            pin = globals().get('expected_inner_sha256')\n            limit = globals().get('expected_inner_line_count')\n            allowed = {'<module>', 'closed_hook', 'known_frame', 'digest', 'identity', 'root_identity', 'children', 'no_owned_waitable_children', 'descriptor_identity', 'protected_identity', '_entry_identity', '_ancestry', '_safe_root_directory', '_write_stage_file', '_stage_snapshot', '_stage_modules', 'directory_security_identity', 'ancestry_security_contract', '_private_rootfs_view', '_remove_owned_stage'}\n            name = frame.f_code.co_name\n            if type(pin) is str and len(pin) == 64 and (set(pin) <= set('0123456789abcdef')) and (type(limit) is int) and (1 <= line <= limit <= 2000) and (name in allowed):\n                return {'file': 'OWNED_CONTAINER_DRIVER', 'function': name, 'line': line, 'source_sha256': pin, 'owned_wrapper': True}\n        relative = None\n        for candidate in known_pins:\n            if filename in ('/work/' + candidate, '/src/' + candidate) or (globals().get('STAGE') is not None and filename == str(STAGE / candidate)):\n                relative = candidate\n                break\n        if relative is None:\n            return None\n        if relative not in catalog:\n            raw = (Path('/src') / relative).read_bytes()\n            if hashlib.sha256(raw).hexdigest() != known_pins[relative]:\n                return None\n            tree = ast.parse(raw.decode('utf-8'))\n            definitions = [(node.name, node.lineno, node.end_lineno) for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]\n            catalog[relative] = (definitions, len(raw.splitlines()))\n        definitions, total = catalog[relative]\n        name = frame.f_code.co_name\n        if name == '<module>' and 1 <= line <= total:\n            return {'file': relative, 'function': '<module>', 'line': line, 'source_sha256': known_pins[relative]}\n        matches = [entry for entry in definitions if entry[0] == name and entry[1] <= line <= entry[2]]\n        if not matches:\n            return None\n        match = min(matches, key=lambda entry: entry[2] - entry[1])\n        return {'file': relative, 'function': match[0], 'line': line, 'source_sha256': known_pins[relative]}\n    queue = [error]\n    seen = {id(error): 0}\n    nodes = []\n    index = 0\n    while index < len(queue) and index < 8:\n        current = queue[index]\n        cls = type(current)\n        row = {'index': index, 'exception_class': known_classes.get((cls.__module__, cls.__name__), 'UNLISTED_EXCEPTION'), 'frames': [], 'unknown_frames': 0, 'trace_truncated': False, 'context_suppressed': current.__suppress_context__ is True}\n        for label, linked in (('cause', current.__cause__), ('context', current.__context__)):\n            if linked is None:\n                row[label] = None\n            elif id(linked) in seen:\n                row[label] = seen[id(linked)]\n            elif len(queue) < 8:\n                seen[id(linked)] = len(queue)\n                row[label] = len(queue)\n                queue.append(linked)\n            else:\n                row[label] = 'CHAIN_LIMIT'\n        trace = current.__traceback__\n        count = 0\n        while trace is not None and count < 32:\n            try:\n                metadata = known_frame(trace.tb_frame, trace.tb_lineno)\n            except BaseException:\n                metadata = None\n            if metadata is None:\n                row['unknown_frames'] += 1\n            else:\n                row['frames'].append(metadata)\n            trace = trace.tb_next\n            count += 1\n        row['trace_truncated'] = trace is not None\n        nodes.append(row)\n        index += 1\n    print(json.dumps({'status': 'ROOT_VERSION_DRIVER_EXCEPTION_DIAGNOSTIC', 'exception_chain': nodes, 'chain_limit': 8, 'frame_limit_per_exception': 32, 'diagnostic_only': True, 'qualified': False, 'provider_calls': 0, 'phase_ready': False, 'target_or_P0_acceptance': False}), flush=True)\nsys.excepthook = closed_hook\nexpected_manifest, expected_head, expected_archive, expected_count, expected_inner_sha256, _expected_line_count = sys.argv[1:]\nassert _expected_line_count.isascii() and _expected_line_count.isdecimal()\nexpected_inner_line_count = int(_expected_line_count)\nassert len(expected_inner_sha256) == 64 and set(expected_inner_sha256) <= set('0123456789abcdef') and (1 <= expected_inner_line_count <= 2000)\nmanifest_path = Path('/root-version-frozen-manifest.json')\nmanifest_raw = manifest_path.read_bytes()\nassert hashlib.sha256(manifest_raw).hexdigest() == expected_manifest\nmanifest = json.loads(manifest_raw.decode('utf-8'))\nassert manifest['head'] == expected_head and manifest['archive_sha256'] == expected_archive and (manifest['file_count'] == int(expected_count))\nassert sys.version.split()[0] == '3.14.8' and os.uname().machine == 'x86_64'\nwork = Path('/work')\nPINS = {'deploy/router/brain_clock_probe.py': '2d6ea58a91e03fb6a45d9b0b7eefd9885876b53f640680d5c32cb3200bd829cc', 'deploy/router/brain_root_policy.py': '529876db8b24548e957274ad4b2cf1de73110e0ad2c7cbcd06b9713b75f07ca3', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f', 'deploy/router/brain_startup.py': '7e031c05610546e5cdf60039a04887d46a4248d0bf8aace80aa4fc1d633abe68', 'deploy/router/brain_startup_coordinator.py': '92857db2ffa058a6bb980681b6aaeab7baa8f68f3c86b53b2943459d5a3ad210', 'deploy/router/supervisor.py': '6c020c566b8fa86180d57890946a192f63883936999f05e5b8c37058e9191688', 'deploy/router/supervisor_image.py': '568090c3641cca80238d87661238363fd82358c3580187655e48b3e9ca877396', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'src/trader_safebox/attestd/data/deciders.toml': '6a217613c8f3e212a9d10ab005da95a42b156436f14e6946bc025c35f1ff7cea', 'tests/unit/deploy/test_brain_version_startup.py': 'fd362bc61dab4cd38a0881eec18543f3083d4e36d593d22cc8c3066318f2c68c'}\n\ndef digest(path):\n    return hashlib.sha256(path.read_bytes()).hexdigest()\n\ndef identity():\n    changed = [name for name, pin in manifest['files'].items() if digest(work / name) != pin]\n    assert not changed\n    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == expected_manifest\n    for name, pin in PINS.items():\n        assert digest(work / name) == pin and digest(Path('/src') / name) == pin\n\ndef root_identity():\n    fields = {line.split(':', 1)[0]: line.split(':', 1)[1].strip() for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in line}\n    assert os.getresuid() == (0, 0, 0) and os.getresgid() == (0, 0, 0)\n    assert fields.get('CapEff') == fields.get('CapBnd') == '00000000a80425fb'\n    return {'pid': os.getpid(), 'uid': list(os.getresuid()), 'gid': list(os.getresgid()), 'cap_eff': fields['CapEff'], 'cap_bnd': fields['CapBnd']}\n\ndef children():\n    raw = Path(f'/proc/self/task/{os.getpid()}/children').read_text(encoding='ascii')\n    return tuple((int(value) for value in raw.split()))\n\ndef no_owned_waitable_children():\n    try:\n        observed = os.waitpid(-1, os.WNOHANG)\n    except ChildProcessError:\n        return\n    raise AssertionError('owned waitable child remains')\n\ndef descriptor_identity():\n    result = {}\n    vanished = []\n    for name in os.listdir('/proc/self/fd'):\n        assert name.isascii() and name.isdecimal()\n        fd = int(name)\n        try:\n            info = os.fstat(fd)\n        except OSError as error:\n            assert error.errno == errno.EBADF\n            vanished.append(fd)\n        else:\n            result[str(fd)] = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_rdev]\n    assert len(vanished) <= 1\n    return result\n\ndef protected_identity():\n    assert os.statvfs('/src').f_flag & os.ST_RDONLY\n    result = {}\n    for top in (Path('/src'), work):\n        for name, pin in PINS.items():\n            path = top / name\n            assert path.resolve(strict=True) == path\n            before = path.lstat()\n            assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and (0 < before.st_size <= 1024 * 1024)\n            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n            try:\n                held = os.fstat(fd)\n                key = lambda info: [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]\n                assert key(held) == key(before)\n                chunks = []\n                remaining = before.st_size\n                while remaining:\n                    part = os.read(fd, min(8192, remaining))\n                    assert part\n                    chunks.append(part)\n                    remaining -= len(part)\n                assert not os.read(fd, 1)\n                assert hashlib.sha256(b''.join(chunks)).hexdigest() == pin\n                assert key(os.fstat(fd)) == key(before) == key(path.lstat())\n                result[str(path)] = key(before)\n            finally:\n                os.close(fd)\n    return result\nSTAGE = None\nSTAGE_ID = None\nSTAGE_BEFORE = None\nSTAGE_MODULES_BEFORE = None\nSTAGE_READY = False\nSTAGE_WORK_BEFORE = None\nSTAGE_MOUNT_BEFORE = None\nCWD_BEFORE = os.getcwd()\nSYSPATH_BEFORE = tuple(sys.path)\n_STAGE_PREFIX = 'p6-root-version-stage-'\n\ndef _entry_identity(info):\n    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_rdev]\n\ndef _ancestry(path):\n    return [{'path': str(parent), 'identity': _entry_identity(parent.lstat())} for parent in (*reversed(path.parents), path)]\n\ndef directory_security_identity(identity):\n    assert type(identity) is list and len(identity) == 10 and all((type(value) is int for value in identity))\n    assert stat.S_ISDIR(identity[2])\n    return tuple((identity[index] for index in (0, 1, 2, 3, 4, 9)))\n\ndef ancestry_security_contract(before, after):\n    if type(before) is not list or type(after) is not list or len(before) != len(after):\n        return (False, [])\n    deltas = []\n    for old, new in zip(before, after, strict=True):\n        if type(old) is not dict or type(new) is not dict or set(old) != {'path', 'identity'} or (set(new) != {'path', 'identity'}):\n            return (False, [])\n        if old['path'] != new['path']:\n            return (False, [])\n        left, right = (old['identity'], new['identity'])\n        if not (type(left) is list and type(right) is list and (len(left) == len(right) == 10)):\n            return (False, [])\n        if not all((type(value) is int for value in left + right)):\n            return (False, [])\n        if stat.S_ISDIR(left[2]) and stat.S_ISDIR(right[2]):\n            if directory_security_identity(left) != directory_security_identity(right):\n                return (False, [])\n            changed = [name for index, name in ((5, 'st_nlink'), (6, 'st_size'), (7, 'st_mtime_ns'), (8, 'st_ctime_ns')) if left[index] != right[index]]\n            if changed:\n                deltas.append({'path': old['path'], 'allowed_directory_metadata_fields': changed})\n        elif stat.S_ISREG(left[2]) and stat.S_ISREG(right[2]):\n            if left != right:\n                return (False, [])\n        else:\n            return (False, [])\n    return (True, deltas)\n\ndef _private_rootfs_view(path):\n    descriptor = os.open('/proc/self/mountinfo', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    chunks = []\n    total = 0\n    try:\n        while True:\n            data = os.read(descriptor, 16384)\n            if not data:\n                break\n            total += len(data)\n            assert total <= 524288\n            chunks.append(data)\n    finally:\n        os.close(descriptor)\n    raw = b''.join(chunks)\n    lines = raw.decode('utf-8').splitlines()\n    assert len(lines) <= 4096\n    wanted = str(path)\n    candidates = []\n    roots = []\n    for line in lines:\n        fields = line.split()\n        assert len(fields) >= 10 and '-' in fields\n        separator = fields.index('-')\n        assert separator >= 6 and len(fields) >= separator + 4\n        point = fields[4]\n        if not (point == '/' or wanted == point or wanted.startswith(point.rstrip('/') + '/')):\n            continue\n        assert fields[0].isascii() and fields[0].isdecimal() and fields[1].isascii() and fields[1].isdecimal()\n        assert len(fields[0]) <= 12 and len(fields[1]) <= 12 and (len(fields[2]) <= 32)\n        assert point == '/'\n        filesystem = fields[separator + 1]\n        assert 0 < len(filesystem) <= 64 and filesystem.isascii() and all((value.isalnum() or value in '._-' for value in filesystem))\n        assert fields[3].startswith('/')\n        options = fields[5].split(',')\n        assert 'rw' in options and 'ro' not in options\n        record = {'mount_id': int(fields[0]), 'parent_id': int(fields[1]), 'device': fields[2], 'root_path_sha256': hashlib.sha256(fields[3].encode('utf-8')).hexdigest(), 'mountpoint': '/', 'filesystem': filesystem, 'writable': True}\n        candidates.append(record)\n        if point == '/':\n            roots.append(record)\n    assert len(roots) == len(candidates) == 1 and roots[0] == candidates[0]\n    root_stat = Path('/').lstat()\n    path_stat = path.lstat()\n    root_device = str(os.major(root_stat.st_dev)) + ':' + str(os.minor(root_stat.st_dev))\n    assert roots[0]['device'] == root_device and path_stat.st_dev == root_stat.st_dev\n    return {'root_mount': roots[0], 'cover_mount': candidates[0], 'root_st_dev': root_stat.st_dev, 'path_st_dev': path_stat.st_dev, 'same_root_mount': True, 'raw_mountinfo_sha256': hashlib.sha256(raw).hexdigest()}\n\ndef _remove_owned_stage():\n    if STAGE is None:\n        return False\n    assert STAGE.parent == Path('/run') and STAGE.name.startswith(_STAGE_PREFIX)\n    root = STAGE.lstat()\n    assert (root.st_dev, root.st_ino) == STAGE_ID\n    assert stat.S_ISDIR(root.st_mode) and root.st_uid == root.st_gid == 0 and (stat.S_IMODE(root.st_mode) == 493)\n    assert children() == ()\n    no_owned_waitable_children()\n    for item in STAGE.rglob('*'):\n        info = item.lstat()\n        assert info.st_uid == info.st_gid == 0\n        assert item.resolve(strict=True) == item and STAGE in item.parents\n        if stat.S_ISDIR(info.st_mode):\n            assert stat.S_IMODE(info.st_mode) == 493\n        else:\n            assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420 and (info.st_nlink == 1)\n    shutil.rmtree(STAGE)\n    return not STAGE.exists() and (not tuple(Path('/run').glob(_STAGE_PREFIX + '*')))\n\ndef _safe_root_directory(path):\n    entry = path.lstat()\n    assert stat.S_ISDIR(entry.st_mode) and entry.st_uid == entry.st_gid == 0\n    assert stat.S_IMODE(entry.st_mode) in (457, 493)\n    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    try:\n        assert _entry_identity(os.fstat(descriptor)) == _entry_identity(entry) == _entry_identity(path.lstat())\n    finally:\n        os.close(descriptor)\n    return entry\n\ndef _write_stage_file(relative):\n    parts = relative.split('/')\n    assert parts and all((part not in ('', '.', '..') and '\\x00' not in part for part in parts))\n    destination = STAGE\n    for part in parts[:-1]:\n        destination = destination / part\n        try:\n            destination.mkdir(mode=493)\n        except FileExistsError:\n            pass\n        else:\n            destination.chmod(493)\n        _safe_root_directory(destination)\n    source = Path('/src') / relative\n    assert source.resolve(strict=True) == source\n    before = source.lstat()\n    assert stat.S_ISREG(before.st_mode) and before.st_nlink == 1\n    read_fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    write_fd = None\n    try:\n        assert _entry_identity(os.fstat(read_fd)) == _entry_identity(before)\n        write_fd = os.open(STAGE / relative, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 420)\n        os.fchmod(write_fd, 420)\n        copied = hashlib.sha256()\n        while True:\n            chunk = os.read(read_fd, 65536)\n            if not chunk:\n                break\n            copied.update(chunk)\n            view = memoryview(chunk)\n            while view:\n                count = os.write(write_fd, view)\n                assert count > 0\n                view = view[count:]\n        assert copied.hexdigest() == manifest['files'][relative]\n        os.fsync(write_fd)\n        info = os.fstat(write_fd)\n        assert stat.S_ISREG(info.st_mode) and info.st_uid == info.st_gid == 0\n        assert stat.S_IMODE(info.st_mode) == 420 and info.st_nlink == 1 and (info.st_size == before.st_size)\n        assert _entry_identity(os.fstat(read_fd)) == _entry_identity(before) == _entry_identity(source.lstat())\n    finally:\n        os.close(read_fd)\n        if write_fd is not None:\n            os.close(write_fd)\n\ndef _stage_snapshot():\n    assert STAGE is not None and STAGE.parent == Path('/run') and STAGE.name.startswith(_STAGE_PREFIX)\n    assert (STAGE.lstat().st_dev, STAGE.lstat().st_ino) == STAGE_ID\n    assert stat.S_IMODE(STAGE.lstat().st_mode) == 493\n    for parent in (*reversed(STAGE.parents), STAGE):\n        _safe_root_directory(parent)\n    actual_files = set()\n    actual_directories = {'.'}\n    inventory = {'.': _entry_identity(STAGE.lstat())}\n    for path in sorted(STAGE.rglob('*')):\n        relative = path.relative_to(STAGE).as_posix()\n        info = path.lstat()\n        assert info.st_uid == info.st_gid == 0\n        if stat.S_ISDIR(info.st_mode):\n            assert stat.S_IMODE(info.st_mode) == 493\n            actual_directories.add(relative)\n            inventory[relative] = _entry_identity(info)\n        else:\n            assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420 and (info.st_nlink == 1)\n            assert relative in manifest['files'] and path.resolve(strict=True) == path\n            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n            try:\n                assert _entry_identity(os.fstat(descriptor)) == _entry_identity(info)\n                digest = hashlib.sha256()\n                while True:\n                    chunk = os.read(descriptor, 65536)\n                    if not chunk:\n                        break\n                    digest.update(chunk)\n                assert digest.hexdigest() == manifest['files'][relative]\n                assert _entry_identity(os.fstat(descriptor)) == _entry_identity(info) == _entry_identity(path.lstat())\n            finally:\n                os.close(descriptor)\n            actual_files.add(relative)\n            inventory[relative] = _entry_identity(info)\n    expected_directories = {'.'}\n    for relative in manifest['files']:\n        expected_directories.update((parent.as_posix() for parent in Path(relative).parents if parent.as_posix() != '.'))\n    assert actual_files == set(manifest['files']) and len(actual_files) == int(expected_count)\n    assert actual_directories == expected_directories\n    encoded = json.dumps(inventory, sort_keys=True, separators=(',', ':')).encode('ascii')\n    return {'files': len(actual_files), 'directories': len(actual_directories), 'inventory_sha256': hashlib.sha256(encoded).hexdigest(), 'all_file_hashes_exact': True, 'all_files_root0644_nlink1': True, 'all_directories_root0755': True, 'stage_identity': _entry_identity(STAGE.lstat())}\n\ndef _stage_modules():\n    measured = {}\n    for module in tuple(sys.modules.values()):\n        filename = getattr(module, '__file__', None)\n        if type(filename) is not str:\n            continue\n        assert not filename.startswith(('/work/', '/src/'))\n        if filename.startswith(str(STAGE) + '/'):\n            path = Path(filename)\n            assert path.resolve(strict=True) == path\n            relative = path.relative_to(STAGE).as_posix()\n            assert relative in manifest['files'] and digest(path) == manifest['files'][relative]\n            measured[relative] = manifest['files'][relative]\n    encoded = json.dumps(measured, sort_keys=True, separators=(',', ':')).encode('ascii')\n    return {'count': len(measured), 'module_source_sha256': hashlib.sha256(encoded).hexdigest()}\nidentity()\nroot_before = root_identity()\nprotected_before = protected_identity()\nassert children() == ()\nno_owned_waitable_children()\n\ndef fixture_paths():\n    return tuple(sorted((str(path) for path in Path('/run').glob('brain-version-fixture-*'))))\nassert fixture_paths() == ()\nfd_before = descriptor_identity()\nprint(json.dumps({'status': 'ROOT_VERSION_PRECONDITIONS', 'root': root_before, 'python': sys.version.split()[0], 'machine': os.uname().machine, 'source_head': expected_head, 'source_archive': expected_archive, 'test_sha256': PINS['tests/unit/deploy/test_brain_version_startup.py'], 'helper_sha256': PINS['deploy/router/brain_spawn_helper.py'], 'source_readonly': bool(os.statvfs('/src').f_flag & os.ST_RDONLY), 'protected_source_identity': protected_before, 'fixture_paths_before': [], 'fixture_preexisting': False, 'official_provider_calls': 0, 'synthetic_cli_cases_requested': 2}), flush=True)\nauthored_returned = False\nhad_failure = False\nmodule = 'tests.unit.deploy.test_brain_version_startup'\ntry:\n    try:\n        assert not tuple(Path('/run').glob(_STAGE_PREFIX + '*'))\n        original_bridge = work / 'deploy/router/brain_spawn_helper.py'\n        STAGE_WORK_BEFORE = _ancestry(original_bridge)\n        print(json.dumps({'status': 'ROOT_VERSION_WORK_CUSTODY_OBSERVATION', 'actual_root': root_identity(), 'original_work_ancestry': STAGE_WORK_BEFORE, 'helper_source_sha256': PINS['deploy/router/brain_spawn_helper.py'], 'guard_called_yet': False, 'native_measurement_only': True, 'phase_ready': False}), flush=True)\n        original_work = work.lstat()\n        assert stat.S_ISDIR(original_work.st_mode) and original_work.st_uid == 1000\n        assert stat.S_IMODE(original_work.st_mode) == 493\n        for entry in STAGE_WORK_BEFORE[:-1]:\n            mode, uid = entry['identity'][2:4]\n            assert stat.S_ISDIR(mode) and stat.S_IMODE(mode) in (457, 493)\n            assert uid == (1000 if entry['path'] == '/work' else 0)\n        bridge_info = original_bridge.lstat()\n        assert stat.S_ISREG(bridge_info.st_mode) and bridge_info.st_uid == 0\n        assert stat.S_IMODE(bridge_info.st_mode) == 420 and bridge_info.st_nlink == 1\n        root_identity()\n        _safe_root_directory(Path('/'))\n        _safe_root_directory(Path('/run'))\n        _private_rootfs_view(Path('/run'))\n        STAGE = Path(tempfile.mkdtemp(prefix=_STAGE_PREFIX, dir='/run'))\n        STAGE.chmod(493)\n        STAGE_ID = (STAGE.lstat().st_dev, STAGE.lstat().st_ino)\n        _safe_root_directory(STAGE)\n        for relative in sorted(manifest['files']):\n            _write_stage_file(relative)\n        STAGE_BEFORE = _stage_snapshot()\n        STAGE_MOUNT_BEFORE = _private_rootfs_view(STAGE)\n        print(json.dumps({'status': 'ROOT_VERSION_STAGE_MOUNT_PROOF', 'point': 'before', 'stage': str(STAGE), 'proof': STAGE_MOUNT_BEFORE, 'actual_root': root_identity(), 'no_foreign_mount_sources_or_superoptions_logged': True, 'phase_ready': False}), flush=True)\n        os.chdir(STAGE)\n        sys.path[:] = [str(STAGE), str(STAGE / 'src'), *(path for path in SYSPATH_BEFORE if path not in ('/work', '/work/src', '/src', '/src/src'))]\n        namespace = runpy.run_module(module, run_name='p6_frozen_model_free_version_control')\n        control = namespace['_native_model_free_version_control']\n        assert callable(control) and control.__code__.co_filename == str(STAGE / 'tests/unit/deploy/test_brain_version_startup.py')\n        assert Path(namespace['startup'].__file__).resolve() == STAGE / 'deploy/router/brain_startup.py'\n        assert Path(namespace['helper'].__file__).resolve() == STAGE / 'deploy/router/brain_spawn_helper.py'\n        assert Path(namespace['policy'].__file__).resolve() == STAGE / 'deploy/router/brain_root_policy.py'\n        actual_helper = namespace['helper']\n        work_refused = False\n        try:\n            actual_helper._root_file(original_bridge)\n        except actual_helper.HelperError:\n            work_refused = True\n        assert work_refused\n        actual_helper._root_file(STAGE / 'deploy/router/brain_spawn_helper.py')\n        STAGE_MODULES_BEFORE = _stage_modules()\n        identity()\n        STAGE_READY = True\n        print(json.dumps({'status': 'ROOT_VERSION_STAGING_PRECONDITIONS', 'actual_root': root_identity(), 'original_work_ancestry': STAGE_WORK_BEFORE, 'original_work_actual_uid': original_work.st_uid, 'actual_unchanged_work_bridge_guard_refused': work_refused, 'actual_unchanged_staged_bridge_guard_admitted': True, 'stage': str(STAGE), 'snapshot': STAGE_BEFORE, 'modules': STAGE_MODULES_BEFORE, 'cwd_is_stage': Path.cwd() == STAGE, 'syspath_stage_first': sys.path[:2] == [str(STAGE), str(STAGE / 'src')], 'no_work_or_input_metadata_mutation': True, 'synthetic_cli_only': True, 'phase_ready': False}), flush=True)\n        control()\n        authored_returned = True\n    except BaseException:\n        had_failure = True\n        raise\nfinally:\n    stage_after = None\n    stage_modules_after = None\n    stage_work_after = None\n    stage_metadata_deltas = []\n    stage_mount_after = None\n    stage_removed = False\n    stage_work_security_held = False\n    stage_checks_held = False\n    stage_held = False\n    try:\n        if STAGE_READY:\n            assert children() == ()\n            no_owned_waitable_children()\n            stage_after = _stage_snapshot()\n            stage_modules_after = _stage_modules()\n            assert stage_after == STAGE_BEFORE\n            actual_helper._root_file(STAGE / 'deploy/router/brain_spawn_helper.py')\n            stage_work_after = _ancestry(work / 'deploy/router/brain_spawn_helper.py')\n            stage_work_security_held, stage_metadata_deltas = ancestry_security_contract(STAGE_WORK_BEFORE, stage_work_after)\n            stage_mount_after = _private_rootfs_view(STAGE)\n            print(json.dumps({'status': 'ROOT_VERSION_STAGE_MOUNT_PROOF', 'point': 'after', 'stage': str(STAGE), 'proof': stage_mount_after, 'actual_root': root_identity(), 'no_foreign_mount_sources_or_superoptions_logged': True, 'phase_ready': False}), flush=True)\n            assert stage_mount_after['root_mount'] == STAGE_MOUNT_BEFORE['root_mount']\n            assert stage_mount_after['cover_mount'] == STAGE_MOUNT_BEFORE['cover_mount']\n            assert stage_mount_after['root_st_dev'] == STAGE_MOUNT_BEFORE['root_st_dev']\n            assert stage_mount_after['path_st_dev'] == STAGE_MOUNT_BEFORE['path_st_dev']\n            assert stage_work_security_held\n            stage_checks_held = True\n    except BaseException as stage_error:\n        closed_hook(type(stage_error), stage_error, None)\n    finally:\n        restored = False\n        try:\n            os.chdir(CWD_BEFORE)\n            sys.path[:] = SYSPATH_BEFORE\n            restored = True\n        except BaseException as restore_error:\n            closed_hook(type(restore_error), restore_error, None)\n        try:\n            stage_removed = _remove_owned_stage()\n        except BaseException as stage_cleanup_error:\n            closed_hook(type(stage_cleanup_error), stage_cleanup_error, None)\n    stage_held = stage_checks_held and stage_removed and restored\n    print(json.dumps({'status': 'ROOT_VERSION_STAGING_FINAL', 'stage_ready': STAGE_READY, 'snapshot_before': STAGE_BEFORE, 'snapshot_after': stage_after, 'snapshot_identity_held': stage_after == STAGE_BEFORE and STAGE_BEFORE is not None, 'modules_before': STAGE_MODULES_BEFORE, 'modules_after': stage_modules_after, 'original_work_ancestry_before': STAGE_WORK_BEFORE, 'original_work_ancestry_after': stage_work_after, 'directory_metadata_deltas': stage_metadata_deltas, 'original_work_security_identity_held': stage_work_security_held, 'original_work_full_metadata_equal': stage_work_after == STAGE_WORK_BEFORE and STAGE_WORK_BEFORE is not None, 'mount_proof_before': STAGE_MOUNT_BEFORE, 'mount_proof_after': stage_mount_after, 'stage_checks_held': stage_checks_held, 'cwd_syspath_restored': restored, 'stage_removed': stage_removed, 'stage_cleanup_complete': stage_held, 'source_readonly_unchanged': True, 'phase_ready': False}), flush=True)\n    complete = False\n    after_children = None\n    fd_after = None\n    root_after = None\n    protected_after = None\n    source_held = False\n    fixture_absent = False\n    try:\n        after_children = children()\n        no_owned_waitable_children()\n        fixture_absent = fixture_paths() == ()\n        identity()\n        source_held = True\n        protected_after = protected_identity()\n        root_after = root_identity()\n        fd_after = descriptor_identity()\n        complete = after_children == () and fixture_absent and source_held and (protected_after == protected_before) and (root_after == root_before) and (fd_after == fd_before) and stage_held\n    except BaseException as cleanup_error:\n        closed_hook(type(cleanup_error), cleanup_error, None)\n    print(json.dumps({'status': 'ROOT_VERSION_DRIVER_FINAL', 'authored_returned': authored_returned, 'original_failure_reraised': had_failure, 'controls_requested': 2, 'root_before': root_before, 'root_after': root_after, 'children_before': [], 'children_after': None if after_children is None else list(after_children), 'actual_child_wait_complete': complete, 'fd_before': fd_before, 'fd_after': fd_after, 'fd_identity_held': fd_before == fd_after, 'source_identity_held': source_held, 'protected_source_identity_before': protected_before, 'protected_source_identity_after': protected_after, 'protected_source_identity_held': protected_after == protected_before, 'fixture_removed': fixture_absent, 'native_cleanup_complete': complete, 'official_provider_calls': 0, 'synthetic_cli_only': True, 'phase_ready': False, 'target_or_P0_acceptance': False}), flush=True)\n    if not had_failure and (not complete):\n        raise RuntimeError('ROOT_VERSION_CLEANUP_UNCONFIRMED')\n"

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def image_id() -> str:
    return subprocess.check_output(['docker', 'image', 'inspect', TAG, '--format', '{{.Id}}'], encoding='utf-8').strip()

def validate_source(frozen: Path, manifest: dict[str, object], expected_head: str) -> None:
    source = frozen / 'source'
    assert not source.is_symlink() and source.resolve().parent == frozen
    for name in ('manifest.json', 'frozen.zip'):
        item = frozen / name
        assert stat.S_ISREG(item.lstat().st_mode) and (not item.is_symlink())
    assert manifest['head'] == expected_head and re.fullmatch('[0-9a-f]{40}', expected_head)
    assert manifest['all_git_blobs_match'] is True
    files = manifest['files']
    assert type(files) is dict and len(files) == manifest['file_count']
    actual = set()
    for entry in source.rglob('*'):
        assert not entry.is_symlink() and (not entry.is_junction())
        details = entry.lstat()
        assert stat.S_ISDIR(details.st_mode) or stat.S_ISREG(details.st_mode)
        if stat.S_ISREG(details.st_mode):
            actual.add(entry.relative_to(source).as_posix())
    assert actual == set(files), (sorted(actual - set(files)), sorted(set(files) - actual))
    for name, pin in files.items():
        assert type(name) is str and (not name.startswith('/')) and ('\\' not in name)
        assert all((part not in {'', '.', '..'} for part in name.split('/')))
        path = source / name
        assert source.resolve() in path.resolve().parents
        for parent in path.parents:
            if parent == source:
                break
            assert stat.S_ISDIR(parent.lstat().st_mode) and (not parent.is_symlink())
        assert stat.S_ISREG(path.lstat().st_mode) and (not path.is_symlink())
        assert sha(path) == pin, name
    assert sha(frozen / 'frozen.zip') == manifest['archive_sha256']
    for name, pin in PINS.items():
        assert files.get(name) == pin and sha(source / name) == pin, name
    test = ast.parse((source / 'tests/unit/deploy/test_brain_version_startup.py').read_text(encoding='utf-8'))
    names = {n.name for n in test.body if isinstance(n, ast.FunctionDef)}
    assert {'_native_model_free_version_control', '_native_case', '_native_fixture', '_native_serve', '_native_observe', '_native_proof'} <= names
    held = json.loads((HERE / 'native-control-AST.json').read_text(encoding='utf-8'))['functions']
    functions = {node.name: node for node in test.body if isinstance(node, ast.FunctionDef)}
    for name, row in held.items():
        raw = ast.dump(functions[name], include_attributes=False).encode('utf-8')
        assert hashlib.sha256(raw).hexdigest() == row['ast_sha256'], name

def run_owned_slot(spec, log: Path, timeout_s: int, gate, label: str):
    """Same six semaphore names; create/start/cleanup ONLY our returned full ID."""
    assert gate.SLOT_COUNT == 6 and gate.SLOT_PREFIX == 'trader-linux-slot-'
    assert gate.SLOT_WAIT_S == 7200 and gate.SLOT_POLL_S == 10
    expected_owner = label
    inspect_format = '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},"state":{{json .State.Status}},"running":{{json .State.Running}},"exit_code":{{json .State.ExitCode}},"oom":{{json .State.OOMKilled}},"user":{{json .Config.User}},"owner":{{json (index .Config.Labels "trader.root-audit.owner")}},"label":{{json (index .Config.Labels "trader.linux-gate.label")}},"step":{{json (index .Config.Labels "trader.linux-gate.step")}},"network":{{json .HostConfig.NetworkMode}},"memory":{{json .HostConfig.Memory}},"privileged":{{json .HostConfig.Privileged}},"cap_add":{{json .HostConfig.CapAdd}},"security_opt":{{json .HostConfig.SecurityOpt}},"auto_remove":{{json .HostConfig.AutoRemove}},"mounts":[{{range $i,$m := .Mounts}}{{if $i}},{{end}}{"destination":{{json $m.Destination}},"type":{{json $m.Type}},"rw":{{json $m.RW}}}{{end}}],"tmpfs":{{json .HostConfig.Tmpfs}},"configured_volumes":{{json .Config.Volumes}},"readonly_rootfs":{{json .HostConfig.ReadonlyRootfs}}}'
    ownership = {'owner': expected_owner, 'owned_id': None, 'slot': None, 'created': False, 'started_immediately': False, 'removed': False, 'cleanup_completed': False, 'foreign_touches': 0, 'same_official_slots': 6, 'native_timeout_s': timeout_s, 'slot_wait_bound_s': gate.SLOT_WAIT_S, 'auto_remove': False}
    report = log.parent / 'owned-container.json'
    started = time.monotonic()
    deadline = started + gate.SLOT_WAIT_S
    owned_id = None
    slot = None
    process = None
    exit_code = None
    timed_out = False
    stdout_handle = None

    def docker(argv, timeout=30):
        return subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace', check=False, timeout=timeout)

    def inspect_owned():
        assert owned_id is not None and re.fullmatch('[0-9a-f]{64}', owned_id)
        done = docker(['docker', 'inspect', '--format', inspect_format, owned_id])
        if done.returncode != 0:
            raise RuntimeError('OWNED_CONTAINER_INSPECT_UNAVAILABLE')
        row = json.loads(done.stdout)
        assert row['id'] == owned_id and row['name'] == '/' + slot
        assert row['owner'] == expected_owner and row['label'] == label
        assert row['step'] == 'native-root2-version-control'
        assert row['image'] == IMAGE and row['user'] == '0:0'
        assert row['network'] == 'none' and row['memory'] == 4 * 1024 ** 3
        assert row['privileged'] is False and row['auto_remove'] is False
        assert row['cap_add'] in (None, []) and row['security_opt'] in (None, [])
        assert type(row['mounts']) is list and len(row['mounts']) <= 64
        for mount in row['mounts']:
            assert type(mount) is dict and set(mount) == {'destination', 'type', 'rw'}
            assert type(mount['destination']) is str and mount['destination'].startswith('/') and (len(mount['destination']) <= 1024)
            assert type(mount['type']) is str and mount['type'] in {'bind', 'volume', 'tmpfs'} and (type(mount['rw']) is bool)
        assert row['tmpfs'] is None or (type(row['tmpfs']) is dict and len(row['tmpfs']) <= 64)
        assert row['configured_volumes'] is None or (type(row['configured_volumes']) is dict and len(row['configured_volumes']) <= 64)
        assert type(row['readonly_rootfs']) is bool
        return row
    try:
        stdout_handle = log.open('wb')
        while owned_id is None:
            for index in range(6):
                if time.monotonic() >= deadline:
                    raise RuntimeError('ROOT_AUDIT_ALL_SLOTS_BUSY_WINDOW_EXHAUSTED')
                candidate = 'trader-linux-slot-' + str(index)
                argv = gate.create_args(spec, candidate)
                assert argv.count('--rm') == 1
                argv.remove('--rm')
                created = docker(argv)
                if created.returncode == 0:
                    value = created.stdout.strip()
                    if re.fullmatch('[0-9a-f]{64}', value) is None:
                        raise RuntimeError('ROOT_AUDIT_CREATE_ID_UNAVAILABLE')
                    owned_id, slot = (value, candidate)
                    process = subprocess.Popen(['docker', 'start', '--attach', owned_id], stdout=stdout_handle, stderr=subprocess.STDOUT)
                    ownership.update(owned_id=owned_id, slot=slot, created=True, started_immediately=True, create_argv=argv)
                    report.write_text(json.dumps(ownership, indent=2) + '\n', encoding='utf-8', newline='\n')
                    break
                if 'already in use' not in created.stderr:
                    raise RuntimeError('ROOT_AUDIT_CREATE_REFUSED')
            if owned_id is None:
                elapsed = int((time.monotonic() - started) * 1000)
                (log.parent / 'slot-progress.json').write_text(json.dumps({'status': 'WAITING_SAME_SIX_OFFICIAL_SLOTS', 'elapsed_ms': elapsed, 'wait_bound_s': 7200, 'foreign_touches': 0}) + '\n', encoding='utf-8', newline='\n')
                time.sleep(min(10, max(0, deadline - time.monotonic())))
        try:
            exit_code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            row = inspect_owned()
            ownership['timeout_observation'] = row
            if row['running']:
                docker(['docker', 'kill', owned_id])
            try:
                exit_code = process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                raise RuntimeError('OWNED_ATTACH_DID_NOT_FINISH') from None
    finally:
        if owned_id is not None:
            try:
                observed = inspect_owned()
                ownership['immediate_inspect'] = observed
                if observed['running']:
                    docker(['docker', 'kill', owned_id])
                    if process is not None:
                        try:
                            process.wait(timeout=30)
                        except subprocess.TimeoutExpired:
                            process.terminate()
                            try:
                                process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                process.kill()
                                process.wait(timeout=5)
                    observed = inspect_owned()
                    ownership['after_owned_kill_inspect'] = observed
                assert observed['state'] in {'created', 'exited', 'dead'} and (not observed['running'])
                removed = docker(['docker', 'rm', '--volumes', owned_id])
                ownership['remove_exit'] = removed.returncode
                assert removed.returncode == 0
                absent = docker(['docker', 'inspect', owned_id])
                ownership['removed'] = absent.returncode == 1 and absent.stdout.strip() == '[]' and absent.stderr.strip().endswith(owned_id) and (absent.stderr.strip().casefold() == ('error: no such object: ' + owned_id).casefold())
                ownership['cleanup_completed'] = ownership['removed']
            except BaseException as cleanup_error:
                ownership['cleanup_error_type'] = type(cleanup_error).__name__
                ownership['cleanup_completed'] = False
        if stdout_handle is not None:
            stdout_handle.close()
        ownership['attach_exit'] = exit_code
        ownership['timed_out'] = timed_out
        ownership['slot_wait_elapsed_ms'] = int((time.monotonic() - started) * 1000)
        report.write_text(json.dumps(ownership, indent=2) + '\n', encoding='utf-8', newline='\n')
    if not ownership['cleanup_completed']:
        raise RuntimeError('OWNED_ROOT_AUDIT_CLEANUP_UNCONFIRMED')
    text = log.read_text(encoding='utf-8', errors='replace')
    try:
        result = gate.find_result(text)
    except ValueError:
        result = None
    return (gate.ContainerOutcome(slot, exit_code, log, result, timed_out), ownership)

def load_frozen_proof():
    path = HERE / 'frozen-proof.json'
    if not path.is_file():
        raise RuntimeError('SOURCE6_FINAL_FROZEN_BINDING_REQUIRED_BEFORE_DOCKER')
    value = json.loads(path.read_text(encoding='utf-8'))
    assert value['format'] == 'p6.root-version2-source6-frozen.v1'
    assert value['source_generation'] == 'SOURCE6_NEW_INPUTS_ONLY'
    assert value['head'] == SOURCE6_BINDING['head'] and value['archive_sha256'] == SOURCE6_BINDING['archive_sha256']
    assert value['manifest_sha256'] == SOURCE6_BINDING['manifest_sha256'] and value['file_count'] == SOURCE6_BINDING['file_count']
    assert value['source6_claim'] == SOURCE6_BINDING['source6_claim']
    assert value['head'] not in {'ec703afe64684eb46c75d17a8b65500e5002cde7', '72010256aef5d9f3f2f0e8cdbf851e1fed4c3708'}
    assert value['archive_sha256'] not in {'c07263bbadf4f45d460916f4b1ddf639a5de30eaf5dbcb58a2381f4d09dfdfa2', '29930087108883cf2c65074bb2eb114edc6d99c97422ee0244af13a520d48019'}
    assert value['critical_pins'] == PINS and value['frozen'] == SOURCE6_BINDING['frozen']
    assert sha(Path(__file__)) == value['runner_sha256']
    assert hashlib.sha256(CONTAINER_DRIVER.encode('utf-8')).hexdigest() == value['inner_sha256']
    assert sha(HERE / 'native-control-AST.json') == value['native_control_ast_proof_sha256']
    assert sha(Path(value['source6_claim']['path'])) == value['source6_claim']['sha256']
    return value

def _mount_destination_covers(destination, path):
    assert type(destination) is str and destination.startswith('/') and ('\\' not in destination)
    assert destination == '/' or all((part not in ('', '.', '..') for part in destination[1:].split('/')))
    return destination == '/' or path == destination or path.startswith(destination.rstrip('/') + '/')

def _owned_mounts_allow_private_stage(row, stage):
    if type(row) is not dict or not {'mounts', 'tmpfs', 'configured_volumes', 'readonly_rootfs'} <= set(row):
        return False
    if type(row['mounts']) is not list:
        return False
    if row.get('readonly_rootfs') is not False:
        return False
    for mount in row.get('mounts', []):
        if _mount_destination_covers(mount['destination'], stage) or _mount_destination_covers(stage, mount['destination']):
            return False
    for mapping in (row.get('tmpfs') or {}, row.get('configured_volumes') or {}):
        for destination in mapping:
            if _mount_destination_covers(destination, stage) or _mount_destination_covers(stage, destination):
                return False
    return True

def inner_bootstrap() -> str:
    raw = CONTAINER_DRIVER.encode('utf-8')
    assert 0 < len(raw) <= 65536
    encoded = base64.b85encode(zlib.compress(raw, 9)).decode('ascii')
    expected = hashlib.sha256(raw).hexdigest()
    return 'import base64,hashlib,zlib\n_decoder=zlib.decompressobj()\n_source=_decoder.decompress(base64.b85decode(' + repr(encoded) + '),65537)\nassert 0<len(_source)<=65536 and _decoder.eof and not _decoder.unused_data and not _decoder.unconsumed_tail\nassert hashlib.sha256(_source).hexdigest()==' + repr(expected) + "\nexec(compile(_source.decode('utf-8'),'<string>','exec'),{'__name__':'__main__','__builtins__':__builtins__})\n"

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen', type=Path, required=True)
    parser.add_argument('--expected-head', required=True)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    metadata = load_frozen_proof()
    frozen = args.frozen.resolve(strict=True)
    assert CACHE.resolve() in frozen.parents and (frozen / 'source').is_dir()
    assert str(frozen) == metadata['frozen'] and args.expected_head == metadata['head']
    assert re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', args.label)
    manifest_raw = (frozen / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_raw.decode('utf-8'))
    validate_source(frozen, manifest, args.expected_head)
    assert manifest['file_count'] == metadata['file_count']
    assert manifest['archive_sha256'] == metadata['archive_sha256']
    assert hashlib.sha256(manifest_raw).hexdigest() == metadata['manifest_sha256']
    manifest_sha = hashlib.sha256(manifest_raw).hexdigest()
    image_before = image_id()
    assert image_before == IMAGE
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('p6_version_frozen_gate', frozen / 'source/scripts/linux_gate.py')
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    gate.validate_label(args.label)
    out = HERE / args.label
    out.mkdir()
    container = gate.ContainerSpec(image=TAG, command=gate.inner_command('run', rest=(gate.VENV_PYTHON, '-I', '-B', '-c', inner_bootstrap(), manifest_sha, args.expected_head, manifest['archive_sha256'], str(manifest['file_count']), metadata['inner_sha256'], str(CONTAINER_DRIVER.count('\n') + 1))), user='0:0', network=False, mounts=(gate.source_mount(frozen / 'source'), gate.Mount(target=gate.SCRATCH), gate.Mount(target=MANIFEST_TARGET, source=str(frozen / 'manifest.json'), kind='bind', readonly=True)), labels=((gate.LABEL_KEY, '1'), (gate.LABEL_KEY + '.label', args.label), (gate.LABEL_KEY + '.step', 'native-root2-version-control'), ('trader.root-audit.owner', args.label)))
    argv = gate.create_args(container, 'trader-linux-slot-0')
    assert argv.count('--rm') == 1
    argv.remove('--rm')
    assert container.platform == 'linux/amd64' and container.user == '0:0' and (not container.network)
    assert '--privileged' not in argv and '--cap-add' not in argv and ('--security-opt' not in argv)
    assert argv[argv.index('--network') + 1] == 'none'
    receipt = {'state': 'RUNNING', 'qualified': False, 'head': args.expected_head, 'archive_sha256': manifest['archive_sha256'], 'file_count': manifest['file_count'], 'manifest_sha256': manifest_sha, 'image_before': image_before, 'runner_sha256': sha(Path(__file__)), 'label': args.label, 'cases': list(CASES), 'docker_create_argv_template': argv, 'extra_capabilities': [], 'scope': 'Actual Root2 model-free VERSION controls only. Synthetic local CLI/table/receipt DATA, exact --version oracle and mismatch refusal; no official provider/model/CLOCK/login/service/P0/phase acceptance.'}
    result_path = out / 'result.json'
    result_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    completed = None
    ownership = None
    try:
        completed, ownership = run_owned_slot(container, out / 'raw.log', 300, gate, args.label)
    finally:
        owned_path = out / 'owned-container.json'
        if owned_path.exists():
            receipt['owned_container'] = json.loads(owned_path.read_text(encoding='utf-8'))
            receipt['docker_create_argv'] = receipt['owned_container'].get('create_argv')
        try:
            validate_source(frozen, manifest, args.expected_head)
            assert (frozen / 'manifest.json').read_bytes() == manifest_raw
            receipt['source_zip_manifest_before_after_held'] = True
        except BaseException:
            receipt['source_zip_manifest_before_after_held'] = False
        try:
            receipt['image_after'] = image_id()
        except BaseException:
            receipt['image_after'] = None
        if completed is None:
            receipt['state'] = 'INTERRUPTED_OR_INFRA_PRESERVED'
        result_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    raw = (out / 'raw.log').read_text(encoding='utf-8', errors='replace')
    objects = []
    for line in raw.splitlines():
        if line.startswith('{'):
            try:
                objects.append(json.loads(line))
            except ValueError:
                pass
    proofs = []
    marker = 'BRAIN_MODEL_FREE_VERSION_PROOF '
    marker_count = sum((line.startswith(marker) for line in raw.splitlines()))
    for line in raw.splitlines():
        if line.startswith(marker):
            try:
                proofs.append(json.loads(line[len(marker):]))
            except ValueError:
                pass
    finals = [v for v in objects if type(v) is dict and v.get('status') == 'ROOT_VERSION_DRIVER_FINAL']
    preconditions = [v for v in objects if type(v) is dict and v.get('status') == 'ROOT_VERSION_PRECONDITIONS']
    staging_preconditions = [v for v in objects if type(v) is dict and v.get('status') == 'ROOT_VERSION_STAGING_PRECONDITIONS']
    staging_finals = [v for v in objects if type(v) is dict and v.get('status') == 'ROOT_VERSION_STAGING_FINAL']
    work_observations = [v for v in objects if type(v) is dict and v.get('status') == 'ROOT_VERSION_WORK_CUSTODY_OBSERVATION']
    staging_ok = bool(len(preconditions) == len(staging_preconditions) == len(staging_finals) == len(work_observations) == 1 and work_observations[0]['actual_root'] == preconditions[0]['root'] and (work_observations[0]['original_work_ancestry'] == staging_preconditions[0]['original_work_ancestry']) and (work_observations[0]['helper_source_sha256'] == PINS['deploy/router/brain_spawn_helper.py']) and (work_observations[0]['guard_called_yet'] is False) and (work_observations[0]['native_measurement_only'] is True) and (staging_preconditions[0]['actual_root'] == preconditions[0]['root']) and (staging_preconditions[0]['original_work_actual_uid'] == 1000) and (staging_preconditions[0]['actual_unchanged_work_bridge_guard_refused'] is True) and (staging_preconditions[0]['actual_unchanged_staged_bridge_guard_admitted'] is True) and (staging_preconditions[0]['snapshot']['files'] == metadata['file_count']) and (staging_preconditions[0]['snapshot']['all_file_hashes_exact'] is True) and (staging_preconditions[0]['snapshot']['all_files_root0644_nlink1'] is True) and (staging_preconditions[0]['snapshot']['all_directories_root0755'] is True) and (staging_preconditions[0]['cwd_is_stage'] is True) and (staging_preconditions[0]['syspath_stage_first'] is True) and (staging_preconditions[0]['no_work_or_input_metadata_mutation'] is True) and (staging_finals[0]['snapshot_before'] == staging_finals[0]['snapshot_after'] == staging_preconditions[0]['snapshot']) and (staging_finals[0]['snapshot_identity_held'] is True) and (staging_finals[0]['original_work_security_identity_held'] is True) and (staging_finals[0]['stage_ready'] is True) and (staging_finals[0]['stage_removed'] is True) and (staging_finals[0]['stage_cleanup_complete'] is True) and (staging_finals[0]['cwd_syspath_restored'] is True))
    native_mounts = [v for v in objects if type(v) is dict and v.get('status') == 'ROOT_VERSION_STAGE_MOUNT_PROOF']
    native_mounts_ok = bool(staging_ok and len(native_mounts) == 2 and ([v.get('point') for v in native_mounts] == ['before', 'after']) and (native_mounts[0]['stage'] == native_mounts[1]['stage'] == staging_preconditions[0]['stage']) and all((v['proof']['same_root_mount'] is True and v['proof']['root_mount'] == v['proof']['cover_mount'] and (v['proof']['root_mount']['mountpoint'] == '/') and (v['proof']['root_mount']['writable'] is True) and (v['proof']['root_st_dev'] == v['proof']['path_st_dev']) for v in native_mounts)) and (native_mounts[0]['proof']['root_mount'] == native_mounts[1]['proof']['root_mount']))
    actual_mounts_ok = bool(ownership is not None and staging_ok and native_mounts_ok and _owned_mounts_allow_private_stage(ownership['immediate_inspect'], staging_preconditions[0]['stage']))
    native = completed.result or {}
    snapshot = native.get('steps', {}).get('snapshot', {})
    resources_held = bool(not completed.timed_out and ownership is not None and ownership['cleanup_completed'] and ownership['removed'] and ownership['created'] and ownership['started_immediately'] and (ownership['foreign_touches'] == 0) and (ownership['immediate_inspect']['exit_code'] == completed.exit_code) and (not ownership['immediate_inspect']['oom']) and (ownership['immediate_inspect']['state'] == 'exited') and ('after_owned_kill_inspect' not in ownership) and ('timeout_observation' not in ownership) and receipt['source_zip_manifest_before_after_held'] and (receipt['image_after'] == image_before) and (native.get('python') == '3.14.8') and (native.get('machine') == 'x86_64') and (snapshot.get('files') == metadata['file_count']) and (snapshot.get('skipped') == 0) and (len(preconditions) == 1) and (preconditions[0]['root']['uid'] == preconditions[0]['root']['gid'] == [0, 0, 0]) and (preconditions[0]['root']['cap_eff'] == preconditions[0]['root']['cap_bnd'] == '00000000a80425fb') and preconditions[0]['source_readonly'] and (not preconditions[0]['fixture_preexisting']) and (len(finals) == 1) and (finals[0]['controls_requested'] == 2) and finals[0]['native_cleanup_complete'] and finals[0]['authored_returned'] and (not finals[0]['original_failure_reraised']) and (finals[0]['root_before'] == finals[0]['root_after'] == preconditions[0]['root']) and (finals[0]['children_before'] == finals[0]['children_after'] == []) and finals[0]['actual_child_wait_complete'] and finals[0]['fd_identity_held'] and finals[0]['source_identity_held'] and finals[0]['protected_source_identity_held'] and finals[0]['fixture_removed'] and (finals[0]['synthetic_cli_only'] is True) and (finals[0]['official_provider_calls'] == 0) and (not finals[0]['target_or_P0_acceptance']) and staging_ok and actual_mounts_ok)
    proof = proofs[0] if len(proofs) == 1 and type(proofs[0]) is dict else {}
    rows = proof.get('cases', [])
    root2 = bool(resources_held and marker_count == 1 and (len(proofs) == 1) and (set(proof) == {'status', 'root_uid', 'cases', 'fixture_removed', 'provider_acceptance'}) and (proof['status'] == 'NATIVE_ROOT_VERSION_PASS') and (type(proof['root_uid']) is int) and (proof['root_uid'] == 0) and (proof['fixture_removed'] is True) and (proof['provider_acceptance'] is False) and (type(rows) is list) and (len(rows) == 2) and all((type(row) is dict for row in rows)) and ([row.get('case') for row in rows] == list(CASES)) and all((set(row) == {'case', 'peer_pid', 'peer_uid', 'peer_gid', 'helper_pid', 'helper_uid', 'reason', 'wait_status', 'cleanup'} for row in rows)) and all((type(row[k]) is int and row[k] > 0 for row in rows for k in ('peer_pid', 'helper_pid'))) and (len({row[k] for row in rows for k in ('peer_pid', 'helper_pid')}) == 4) and all((row['peer_pid'] != preconditions[0]['root']['pid'] and row['helper_pid'] != preconditions[0]['root']['pid'] for row in rows)) and all((type(row[k]) is int for row in rows for k in ('peer_uid', 'peer_gid', 'helper_uid', 'wait_status'))) and all((row['peer_uid'] == row['peer_gid'] == 1120 and row['helper_uid'] == 0 and (row['reason'] == 'EXITED') and (row['wait_status'] == 0) and (row['cleanup'] == 'COMPLETE') for row in rows)))
    bounded_pass = bool(root2 and completed.exit_code == 0 and (native.get('steps', {}).get('run', {}).get('exit') == 0))
    try:
        left = subprocess.check_output(['docker', 'ps', '--all', '--quiet', '--filter', f'label={gate.LABEL_KEY}.label={args.label}'], encoding='utf-8').strip()
        container_check = True
    except (OSError, subprocess.CalledProcessError) as error:
        left = ''
        container_check = False
        receipt['container_postcheck_error_type'] = type(error).__name__
    bounded_pass = bool(bounded_pass and container_check and (not left))
    receipt.update(state='BOUNDED_X86_SOURCE6_ROOT_VERSION2_PROTECTED_STAGE_PASS_ONLY' if bounded_pass else 'SOURCE6_ROOT_VERSION2_PROTECTED_STAGE_RED_OR_UNQUALIFIED', qualified=bounded_pass, bounded_only=True, root2_pass=root2, exit=completed.exit_code, timed_out=completed.timed_out, native=native, root_version_proofs=proofs, driver_final_reports=finals, preconditions=preconditions, resources_held=resources_held, staging_preconditions=staging_preconditions, staging_finals=staging_finals, staging_ok=staging_ok, work_custody_observations=work_observations, native_stage_mounts=native_mounts, actual_mounts_ok=actual_mounts_ok, container_auto_remove_requested=False, owned_container_removed_immediately_before_host_hashes=ownership['cleanup_completed'], matching_container_ids_after=left.splitlines(), container_postcheck_completed=container_check, log_sha256=sha(out / 'raw.log'), phase_ready=False, target_or_P0_acceptance=False, official_provider_acceptance=False)
    result_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps({k: receipt[k] for k in ('state', 'qualified', 'exit', 'log_sha256')}), flush=True)
    return 0 if bounded_pass else 1
if __name__ == '__main__':
    raise SystemExit(main())
