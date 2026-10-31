"""UNBOUND new native Root clock runner; ROOT alone may execute bound copy."""
from __future__ import annotations
from types import FunctionType, TracebackType
import socket
import re
import stat
from typing import cast
import argparse
import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
import zlib
from pathlib import Path
assert sys.flags.isolated == 1 and sys.dont_write_bytecode, 'HOST_MUST_INVOKE_I_B_BEFORE_SOURCE_IMPORT'
BINDING = {'format': 'p6.clock.root-daemon-relay.bound.v1', 'frozen': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\clock-ir23-d2', 'head': 'c0758016577324c92c0ec52c7227e5e2f858bf7f', 'archive_sha256': 'c7e6759943ae6a4f9d5a8b7e8147a84a0afac1c0619c2e6a6d65fe8e875abd01', 'manifest_sha256': '98fbc9d220e2e322e4f7f0f50acdb8edaf240dd9c9d844196a72d48d95ad1ff8', 'file_count': 2031, 'native_ast': {'tests/unit/deploy/test_brain_clock_daemon_relay.py::_native_clock_daemon_relay_control': '7b5f390a3cfa38b6f3a6c7bed15a11a1d136f6c10d09590d0101864da7417fa8'}, 'critical_pins': {'scripts/linux_gate.py': 'fc59c869f6c96145c30a36d1e9fcdc9d307f4bcf7d3db4110dd417bc6b563ab5', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/brain_clock_probe.py': '259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3', 'deploy/router/brain_account_homes.py': '323081ace9a36ba09bc18154df349da798460662fa446168d086543c7f42de07', 'deploy/router/brain_root_policy.py': 'ae972b63524ddceb100efa19e74b6bbfd038f2e3cdbced30d04aa3893846989d', 'deploy/router/brain_spawn_helper.py': '4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096', 'deploy/router/supervisor.py': 'e9aa036273214a4932883cea8b8300589e45e9ab1b922c58ef611241e8b65594', 'deploy/router/supervisor_image.py': '76f81778225865f1ac3a1333518af6e2f06d957e8ea1de70f54c949ba07a551b', 'tests/unit/deploy/test_brain_clock_observer.py': '6dbc0da70b827a0c01b5f424805212c41f979636e96fa56899aac52429b27519', 'tests/unit/deploy/test_brain_clock_observer_lifecycle.py': '03f419044b2f2327a91a1507bfc4f97b4b07cda840ef3c3bfc6dc02da0e46ebf', 'tests/unit/deploy/test_brain_clock_proc_identity.py': 'a0947eae603b3101ef3cff8250281eb9efd21a10c57b888cf7814ea339cc4972', 'tests/unit/deploy/test_image_context.py': 'dd5ce9e293505bed0387a0a28c0c83080040e2ec34a2283eb838637457c7db73', 'tests/unit/deploy/test_brain_clock_daemon_relay.py': 'e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'src/trader_safebox/attestd/helper_client.py': '16bd6784d414e2e73e4bbced45cb9282a2581671c3632fa0c4320dc557508d43'}, 'stage_hashes': {'/usr/local/lib/trader-vps/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', '/usr/local/lib/trader-vps/brain_clock_probe.py': '259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3', '/usr/local/lib/trader-vps/brain_account_homes.py': '323081ace9a36ba09bc18154df349da798460662fa446168d086543c7f42de07', '/usr/local/lib/trader-vps/brain_root_policy.py': 'ae972b63524ddceb100efa19e74b6bbfd038f2e3cdbced30d04aa3893846989d', '/usr/local/lib/trader-vps/brain_spawn_helper.py': '4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096', '/run/brain/runtime-policy.json': '4af79eceb5b1912a04237821a4eac9004d5d3eae5f73b8ca3cafaafa306cf739'}, 'control_kind': 'positive'}
CONTAINER_DRIVER = '"""UNBOUND CLOCK primitive Root driver. ROOT only, no daemon/P0 acceptance."""\nfrom __future__ import annotations\nfrom types import FunctionType, TracebackType\nimport socket\nimport re\nimport stat\nfrom typing import cast\nimport errno\nimport hashlib\nimport json\nimport os\nimport runpy\nimport select\nimport signal\nimport sys\nimport time\nfrom pathlib import Path\nBINDING = {\'format\': \'p6.clock.root-daemon-relay.bound.v1\', \'frozen\': \'C:\\\\Users\\\\NSDAA\\\\CRYPTO\\\\.cache\\\\clock-ir23-d2\', \'head\': \'c0758016577324c92c0ec52c7227e5e2f858bf7f\', \'archive_sha256\': \'c7e6759943ae6a4f9d5a8b7e8147a84a0afac1c0619c2e6a6d65fe8e875abd01\', \'manifest_sha256\': \'98fbc9d220e2e322e4f7f0f50acdb8edaf240dd9c9d844196a72d48d95ad1ff8\', \'file_count\': 2031, \'native_ast\': {\'tests/unit/deploy/test_brain_clock_daemon_relay.py::_native_clock_daemon_relay_control\': \'7b5f390a3cfa38b6f3a6c7bed15a11a1d136f6c10d09590d0101864da7417fa8\'}, \'critical_pins\': {\'scripts/linux_gate.py\': \'fc59c869f6c96145c30a36d1e9fcdc9d307f4bcf7d3db4110dd417bc6b563ab5\', \'deploy/router/brain_startup_coordinator.py\': \'1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f\', \'deploy/router/brain_clock_probe.py\': \'259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3\', \'deploy/router/brain_account_homes.py\': \'323081ace9a36ba09bc18154df349da798460662fa446168d086543c7f42de07\', \'deploy/router/brain_root_policy.py\': \'ae972b63524ddceb100efa19e74b6bbfd038f2e3cdbced30d04aa3893846989d\', \'deploy/router/brain_spawn_helper.py\': \'4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096\', \'deploy/router/supervisor.py\': \'e9aa036273214a4932883cea8b8300589e45e9ab1b922c58ef611241e8b65594\', \'deploy/router/supervisor_image.py\': \'76f81778225865f1ac3a1333518af6e2f06d957e8ea1de70f54c949ba07a551b\', \'tests/unit/deploy/test_brain_clock_observer.py\': \'6dbc0da70b827a0c01b5f424805212c41f979636e96fa56899aac52429b27519\', \'tests/unit/deploy/test_brain_clock_observer_lifecycle.py\': \'03f419044b2f2327a91a1507bfc4f97b4b07cda840ef3c3bfc6dc02da0e46ebf\', \'tests/unit/deploy/test_brain_clock_proc_identity.py\': \'a0947eae603b3101ef3cff8250281eb9efd21a10c57b888cf7814ea339cc4972\', \'tests/unit/deploy/test_image_context.py\': \'dd5ce9e293505bed0387a0a28c0c83080040e2ec34a2283eb838637457c7db73\', \'tests/unit/deploy/test_brain_clock_daemon_relay.py\': \'e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e\', \'deploy/router/brain_runtime_policy.py\': \'965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59\', \'src/trader_safebox/attestd/helper_client.py\': \'16bd6784d414e2e73e4bbced45cb9282a2581671c3632fa0c4320dc557508d43\'}, \'stage_hashes\': {\'/usr/local/lib/trader-vps/brain_startup_coordinator.py\': \'1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f\', \'/usr/local/lib/trader-vps/brain_clock_probe.py\': \'259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3\', \'/usr/local/lib/trader-vps/brain_account_homes.py\': \'323081ace9a36ba09bc18154df349da798460662fa446168d086543c7f42de07\', \'/usr/local/lib/trader-vps/brain_root_policy.py\': \'ae972b63524ddceb100efa19e74b6bbfd038f2e3cdbced30d04aa3893846989d\', \'/usr/local/lib/trader-vps/brain_spawn_helper.py\': \'4b0d031e77bae4399aeb0e5a95604f4833f43e9d61e32a7eae64412eca4dd096\', \'/run/brain/runtime-policy.json\': \'4af79eceb5b1912a04237821a4eac9004d5d3eae5f73b8ca3cafaafa306cf739\'}, \'control_kind\': \'positive\'}\nWORK = Path(\'/work\')\nMANIFEST = Path(\'/root-clock-frozen-manifest.json\')\nSTAGED = Path(\'/usr/local/lib/trader-vps/brain_startup_coordinator.py\')\nFILES = None\nCONTROLS = [(\'tests/unit/deploy/test_brain_clock_daemon_relay.py\', \'_native_clock_daemon_relay_control\')]\n\ndef digest(path):\n    return hashlib.sha256(path.read_bytes()).hexdigest()\n\ndef root_identity():\n    raw = Path(\'/proc/self/status\').read_bytes()\n    assert len(raw) <= 65536\n    fields = {line.split(\':\', 1)[0]: line.split(\':\', 1)[1].strip() for line in raw.decode(\'ascii\').splitlines() if \':\' in line}\n    assert os.getresuid() == os.getresgid() == (0, 0, 0)\n    assert fields[\'CapEff\'] == fields[\'CapBnd\'] == \'00000000a80425fb\'\n    return {\'pid\': os.getpid(), \'uid\': list(os.getresuid()), \'gid\': list(os.getresgid()), \'cap_eff\': fields[\'CapEff\'], \'cap_bnd\': fields[\'CapBnd\']}\n\ndef children():\n    raw = Path(f\'/proc/self/task/{os.getpid()}/children\').read_bytes()\n    assert len(raw) <= 4096\n    return [int(value) for value in raw.split()]\n\ndef no_waitable_children():\n    try:\n        os.waitpid(-1, os.WNOHANG)\n    except ChildProcessError:\n        return\n    raise AssertionError(\'OWNED_CHILD_REMAINS\')\n\ndef descriptors():\n    result = {}\n    vanished = []\n    names = os.listdir(\'/proc/self/fd\')\n    assert len(names) <= 1024\n    for name in names:\n        assert name.isascii() and name.isdecimal()\n        descriptor = int(name)\n        try:\n            info = os.fstat(descriptor)\n        except OSError as error:\n            assert error.errno == errno.EBADF\n            vanished.append(descriptor)\n        else:\n            result[name] = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_rdev]\n    assert len(vanished) <= 1\n    return result\n\ndef file_stamp(info):\n    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]\n\ndef _private_rootfs_view(path):\n    descriptor = os.open(\'/proc/self/mountinfo\', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    chunks = []\n    total = 0\n    try:\n        while True:\n            data = os.read(descriptor, 16384)\n            if not data:\n                break\n            total += len(data)\n            assert total <= 524288\n            chunks.append(data)\n    finally:\n        os.close(descriptor)\n    raw = b\'\'.join(chunks)\n    lines = raw.decode(\'utf-8\').splitlines()\n    assert len(lines) <= 4096\n    wanted = str(path)\n    candidates = []\n    roots = []\n    for line in lines:\n        fields = line.split()\n        assert len(fields) >= 10 and \'-\' in fields\n        separator = fields.index(\'-\')\n        assert separator >= 6 and len(fields) >= separator + 4\n        point = fields[4]\n        if not (point == \'/\' or wanted == point or wanted.startswith(point.rstrip(\'/\') + \'/\')):\n            continue\n        assert fields[0].isascii() and fields[0].isdecimal() and fields[1].isascii() and fields[1].isdecimal()\n        assert len(fields[0]) <= 12 and len(fields[1]) <= 12 and (len(fields[2]) <= 32)\n        assert point == \'/\'\n        filesystem = fields[separator + 1]\n        assert 0 < len(filesystem) <= 64 and filesystem.isascii() and all((value.isalnum() or value in \'._-\' for value in filesystem))\n        assert fields[3].startswith(\'/\')\n        options = fields[5].split(\',\')\n        assert \'rw\' in options and \'ro\' not in options\n        record = {\'mount_id\': int(fields[0]), \'parent_id\': int(fields[1]), \'device\': fields[2], \'root_path_sha256\': hashlib.sha256(fields[3].encode(\'utf-8\')).hexdigest(), \'mountpoint\': \'/\', \'filesystem\': filesystem, \'writable\': True}\n        candidates.append(record)\n        if point == \'/\':\n            roots.append(record)\n    assert len(roots) == len(candidates) == 1 and roots[0] == candidates[0]\n    root_stat = Path(\'/\').lstat()\n    path_stat = path.lstat()\n    root_device = str(os.major(root_stat.st_dev)) + \':\' + str(os.minor(root_stat.st_dev))\n    assert roots[0][\'device\'] == root_device and path_stat.st_dev == root_stat.st_dev\n    return {\'root_mount\': roots[0], \'cover_mount\': candidates[0], \'root_st_dev\': root_stat.st_dev, \'path_st_dev\': path_stat.st_dev, \'same_root_mount\': True, \'raw_mountinfo_sha256\': hashlib.sha256(raw).hexdigest()}\n\ndef inventory(base):\n    values = {}\n    for path in base.rglob(\'*\'):\n        info = path.lstat()\n        assert not path.is_symlink()\n        assert stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)\n        if stat.S_ISREG(info.st_mode):\n            relative = path.relative_to(base).as_posix()\n            values[relative] = digest(path)\n        assert len(values) <= 10000\n    return values\n\ndef processes():\n    found = {}\n    for path in Path(\'/proc\').iterdir():\n        if not path.name.isdecimal():\n            continue\n        try:\n            raw = (path / \'stat\').read_bytes()\n        except FileNotFoundError:\n            continue\n        assert len(raw) <= 65536\n        found[path.name] = int(raw.rsplit(b\') \', 1)[1].split()[19])\n        assert len(found) <= 4096\n    return found\n\ndef directory_stamp(info):\n    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]\n\ndef stage_coordinator():\n    assert not STAGED.exists() and (not STAGED.is_symlink())\n    made = []\n    parent = Path(\'/\')\n    for name in STAGED.parent.parts[1:]:\n        parent = parent / name\n        try:\n            before = parent.lstat()\n        except FileNotFoundError:\n            parent.mkdir(mode=493)\n            before = parent.lstat()\n            made.append((parent, directory_stamp(before)))\n        assert stat.S_ISDIR(before.st_mode) and before.st_uid == before.st_gid == 0\n        assert not before.st_mode & 18\n    source = WORK / \'deploy/router/brain_startup_coordinator.py\'\n    raw = source.read_bytes()\n    assert hashlib.sha256(raw).hexdigest() == BINDING[\'critical_pins\'][\'deploy/router/brain_startup_coordinator.py\']\n    writer = os.open(STAGED, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 384)\n    try:\n        os.fchmod(writer, 420)\n        offset = 0\n        while offset < len(raw):\n            offset += os.write(writer, raw[offset:])\n        os.fsync(writer)\n        info = os.fstat(writer)\n        assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420\n        assert info.st_uid == info.st_gid == 0 and info.st_nlink == 1\n        assert info.st_dev == Path(\'/\').lstat().st_dev\n    finally:\n        os.close(writer)\n    descriptor = os.open(STAGED, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    expected = file_stamp(os.fstat(descriptor))\n    assert file_stamp(STAGED.lstat()) == expected\n    assert digest(STAGED) == hashlib.sha256(raw).hexdigest()\n    directory = os.open(STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    try:\n        os.fsync(directory)\n    finally:\n        os.close(directory)\n    return (descriptor, expected, made)\n\ndef stage_check(held):\n    descriptor, expected, made = held\n    assert file_stamp(os.fstat(descriptor)) == file_stamp(STAGED.lstat()) == expected\n    assert digest(STAGED) == BINDING[\'critical_pins\'][\'deploy/router/brain_startup_coordinator.py\']\n    for parent in [Path(\'/\'), *reversed(STAGED.parent.parents), STAGED.parent]:\n        info = parent.lstat()\n        assert stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0\n        assert not info.st_mode & 18\n    for path, stamp in made:\n        assert directory_stamp(path.lstat()) == stamp\n    return {\'path\': str(STAGED), \'stamp\': expected, \'sha256\': digest(STAGED), \'linux_native_rootfs\': True, \'read_only_held_descriptor\': True, \'filesystem_readonly\': False}\n\ndef stage_remove(held):\n    descriptor, expected, made = held\n    try:\n        stage_check(held)\n        STAGED.unlink()\n        after = os.fstat(descriptor)\n        assert after.st_nlink == 0\n        assert file_stamp(after)[:5] == expected[:5]\n        assert after.st_size == expected[6] and after.st_mtime_ns == expected[7]\n        post_identity = file_stamp(after)\n        data = os.pread(descriptor, expected[6] + 1, 0)\n        assert len(data) == expected[6]\n        assert hashlib.sha256(data).hexdigest() == BINDING[\'critical_pins\'][\'deploy/router/brain_startup_coordinator.py\']\n        assert file_stamp(os.fstat(descriptor)) == post_identity\n        assert not STAGED.exists() and (not STAGED.is_symlink())\n        directory = os.open(STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)\n        try:\n            os.fsync(directory)\n        finally:\n            os.close(directory)\n    finally:\n        os.close(descriptor)\n    for path, stamp in reversed(made):\n        assert directory_stamp(path.lstat()) == stamp\n        path.rmdir()\n        assert not path.exists()\n    return True\n\ndef loaded_sources():\n    found = {}\n    for module in tuple(sys.modules.values()):\n        name = getattr(module, \'__file__\', None)\n        if type(name) is not str:\n            continue\n        if name.startswith(\'/src/\'):\n            raise AssertionError(\'SOURCE_BIND_IMPORT_REFUSED\')\n        if name.startswith(\'/work/\'):\n            relative = Path(name).relative_to(WORK).as_posix()\n            assert relative in FILES and digest(Path(name)) == FILES[relative]\n            found[relative] = digest(Path(name))\n        if name == str(STAGED):\n            assert not STAGED.exists() and (not STAGED.is_symlink())\n            found[\'FIXED_ROOT_COORDINATOR_REMOVED\'] = True\n    return found\n\ndef worker(path, function, close_fd):\n    os.setsid()\n    if close_fd >= 0:\n        os.close(close_fd)\n    assert sys.dont_write_bytecode and os.getpid() == os.getpgrp() == os.getsid(0)\n    assert sys.gettrace() is None and sys.getprofile() is None\n    namespace = runpy.run_path(str(WORK / path), run_name=\'clock_root_relay\')\n    control = namespace[function]\n    assert control.__code__.co_filename == str(WORK / path)\n    before = descriptors()\n    root = root_identity()\n    assert children() == []\n    directory_before = diagnostic_paths()\n    failure = None\n    cleanup_error = None\n    complete = False\n    modules = {}\n    try:\n        control()\n    except BaseException as error:\n        failure = error\n        print(json.dumps({\'status\': \'CLOCK_EARLY_FAILURE_DIAGNOSTIC\', \'function\': function, \'failure\': diagnostic_chain(error), \'paths_before\': directory_before, \'paths_after\': diagnostic_paths(), \'source_unchanged\': digest(WORK / path) == FILES[path], \'diagnostic_only\': True, \'qualified\': False, \'packet_predicates\': packet_predicates(error, namespace)}), flush=True)\n    try:\n        assert children() == []\n        no_waitable_children()\n        after = descriptors()\n        assert after == before\n        assert root_identity() == root\n        assert sys.gettrace() is None and sys.getprofile() is None\n        modules = loaded_sources()\n        assert path not in modules or modules[path] == FILES[path]\n        complete = True\n    except BaseException as error:\n        cleanup_error = error\n        after = descriptors()\n    print(json.dumps({\'status\': \'CLOCK_PRIMITIVE_WORKER_FINAL\', \'function\': function, \'pid\': os.getpid(), \'session\': os.getsid(0), \'raw_function_returned\': failure is None, \'error_class\': None if failure is None else type(failure).__name__, \'cleanup_error_class\': None if cleanup_error is None else type(cleanup_error).__name__, \'fd_before\': before, \'fd_after\': after, \'children_after\': children(), \'root\': root, \'loaded_sources\': modules, \'cleanup_complete\': complete, \'wrapper_untraced\': sys.gettrace() is None and sys.getprofile() is None}), flush=True)\n    if failure is not None:\n        raise failure\n    if cleanup_error is not None:\n        raise cleanup_error\n\ndef run_control(path, function, stage_fd):\n    read_fd, write_fd = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)\n    pid = os.fork()\n    if pid == 0:\n        try:\n            os.close(read_fd)\n            os.set_blocking(write_fd, True)\n            os.dup2(write_fd, 1)\n            os.dup2(write_fd, 2)\n            os.close(write_fd)\n            worker(path, function, stage_fd)\n        except BaseException as error:\n            print(json.dumps({\'status\': \'CLOCK_PRIMITIVE_WORKER_ERROR\', \'function\': function, \'error_class\': type(error).__name__}), flush=True)\n            os._exit(1)\n        os._exit(0)\n    os.close(write_fd)\n    pidfd = os.pidfd_open(pid)\n    raw = bytearray()\n    eof = False\n    status = None\n    deadline = time.monotonic() + 45\n    try:\n        while not eof or os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:\n            if time.monotonic() >= deadline:\n                signal.pidfd_send_signal(pidfd, signal.SIGKILL)\n                raise RuntimeError(\'CLOCK_PRIMITIVE_WORKER_TIMEOUT\')\n            if not eof and select.select([read_fd], [], [], 0.01)[0]:\n                part = os.read(read_fd, 8192)\n                if not part:\n                    eof = True\n                raw.extend(part)\n                assert len(raw) <= 131072\n            elif eof:\n                select.select([], [], [], 0.001)\n        actual, status = os.waitpid(pid, 0)\n        assert actual == pid\n    finally:\n        if status is None:\n            try:\n                signal.pidfd_send_signal(pidfd, signal.SIGKILL)\n            except ProcessLookupError:\n                pass\n            limit = time.monotonic() + 5\n            while os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:\n                assert time.monotonic() < limit\n                select.select([], [], [], 0.001)\n            os.waitpid(pid, 0)\n        os.close(pidfd)\n        os.close(read_fd)\n    text = raw.decode(\'utf-8\', errors=\'strict\')\n    rows = [json.loads(line) for line in text.splitlines()]\n    assert all((type(row) is dict for row in rows))\n    finals = [row for row in rows if row.get(\'status\') == \'CLOCK_PRIMITIVE_WORKER_FINAL\']\n    for row in rows:\n        print(json.dumps(row), flush=True)\n    assert status in (0, 256) and eof and (len(finals) == 1)\n    assert finals[0][\'pid\'] == finals[0][\'session\'] == pid\n    assert finals[0][\'function\'] == function and finals[0][\'cleanup_complete\']\n    assert finals[0][\'raw_function_returned\'] is (status == 0)\n    assert finals[0][\'wrapper_untraced\'] is True\n    assert finals[0][\'cleanup_error_class\'] is None\n    return {\'function\': function, \'worker_pid\': pid, \'native_wait_status\': status, \'eof\': eof, \'pidfd_owned_and_closed\': True, \'reaped\': True}\n\ndef closed_hook(_kind, error, _traceback):\n    print(json.dumps({\'status\': \'CLOCK_DRIVER_EXCEPTION\', \'exception_class\': type(error).__name__, \'qualified\': False, \'phase_ready\': False}), flush=True)\n\ndef main():\n    global FILES\n    sys.excepthook = closed_hook\n    assert sys.dont_write_bytecode\n    assert BINDING[\'format\'] == \'p6.clock.root-daemon-relay.bound.v1\'\n    assert sys.argv[1:] == [BINDING[\'manifest_sha256\'], BINDING[\'head\'], BINDING[\'archive_sha256\'], str(BINDING[\'file_count\'])]\n    assert sys.version.split()[0] == \'3.14.8\' and os.uname().machine == \'x86_64\'\n    assert Path.cwd() == WORK\n    sys.path[:0] = [str(WORK), str(WORK / \'src\')]\n    assert digest(MANIFEST) == BINDING[\'manifest_sha256\']\n    FILES = json.loads(MANIFEST.read_text(encoding=\'utf-8\'))[\'files\']\n    assert len(FILES) == BINDING[\'file_count\']\n    assert inventory(Path(\'/src\')) == FILES\n    assert os.statvfs(\'/src\').f_flag & os.ST_RDONLY\n    initial_work = inventory(WORK)\n    assert all((initial_work[name] == pin for name, pin in FILES.items()))\n    root = root_identity()\n    process_before = processes()\n    assert children() == []\n    no_waitable_children()\n    fds = descriptors()\n    root_mount = _private_rootfs_view(Path(\'/run\'))\n    fixed_parent_mount = _private_rootfs_view(Path(\'/usr/local/lib\'))\n    assert fixture_absence()\n    failed = False\n    returned = []\n    checks = {}\n    print(json.dumps({\'status\': \'CLOCK_DRIVER_PRECONDITIONS\', \'root\': root, \'source_readonly\': True, \'cwd\': \'/work\', \'requested_controls\': 1, \'run_mount\': root_mount, \'fixed_parent_mount\': fixed_parent_mount, \'fixture_paths_absent\': True, \'phase_ready\': False}), flush=True)\n    try:\n        assert len(CONTROLS) == 1\n        for path, function in CONTROLS:\n            returned.append(run_control(path, function, -1))\n            assert processes() == process_before and children() == []\n            no_waitable_children()\n            if returned[-1][\'native_wait_status\'] != 0:\n                raise AssertionError(\'AUTHORED_CONTROL_RED\')\n    except BaseException:\n        failed = True\n        raise\n    finally:\n        complete = False\n        try:\n            checks[\'root_staged_source_removed\'] = fixture_absence()\n            checks[\'source_identity_held\'] = inventory(Path(\'/src\')) == FILES\n            checks[\'work_identity_held\'] = inventory(WORK) == initial_work\n            checks[\'root_identity_held\'] = root_identity() == root\n            checks[\'fd_identity_held\'] = descriptors() == fds\n            checks[\'process_identity_held\'] = processes() == process_before\n            checks[\'children_after\'] = children()\n            no_waitable_children()\n            checks[\'run_mount_identity_held\'] = _private_rootfs_view(Path(\'/run\')) == root_mount\n            checks[\'fixed_parent_mount_identity_held\'] = _private_rootfs_view(Path(\'/usr/local/lib\')) == fixed_parent_mount\n            complete = all((value for key, value in checks.items() if key != \'children_after\')) and checks[\'children_after\'] == []\n        finally:\n            print(json.dumps({\'status\': \'CLOCK_DRIVER_FINAL\', \'original_failure_reraised\': failed, \'controls_requested\': 1, \'returned\': returned, \'native_cleanup_complete\': bool(complete), \'checks\': checks, \'fixture_owns_staging\': True, \'full_installed_factory_or_P0\': False, \'phase_ready\': False}), flush=True)\n        if not failed and (not complete):\n            raise RuntimeError(\'CLOCK_NATIVE_CLEANUP_UNCONFIRMED\')\n\ndef _j_need(condition: bool) -> None:\n    if not condition:\n        raise ValueError(\'NATIVE_RECEIPT_REFUSED\')\n\ndef _j_dict(value: object, keys: set[str]) -> dict[str, object]:\n    _j_need(type(value) is dict and set(cast(\'dict[str, object]\', value)) == keys)\n    return cast(\'dict[str, object]\', value)\n\ndef _j_int(value: object, *, positive: bool=False) -> int:\n    _j_need(type(value) is int and value >= (1 if positive else 0))\n    return cast(\'int\', value)\n\ndef _j_bool(value: object, expected: bool) -> None:\n    _j_need(type(value) is bool and value is expected)\n\ndef _j_stamp(value: object) -> list[int]:\n    _j_need(type(value) is list and len(cast(\'list[object]\', value)) == 9)\n    row = cast(\'list[int]\', value)\n    for item in row:\n        _j_int(item)\n    _j_need(row[1] > 0)\n    return row\n\ndef _j_peer(value: object, uid: int) -> dict[str, object]:\n    row = _j_dict(value, {\'pid\', \'uids\', \'gids\', \'start_ticks\', \'caps\', \'groups\', \'nnp\'})\n    _j_int(row[\'pid\'], positive=True)\n    _j_int(row[\'start_ticks\'], positive=True)\n    for key in (\'uids\', \'gids\'):\n        _j_need(type(row[key]) is list and len(cast(\'list[object]\', row[key])) == 4)\n        _j_need(all((type(n) is int and n == uid for n in cast(\'list[object]\', row[key]))))\n    caps = _j_dict(row[\'caps\'], {\'CapInh\', \'CapPrm\', \'CapEff\', \'CapBnd\', \'CapAmb\'})\n    for cap in caps.values():\n        _j_int(cap)\n    _j_need(type(row[\'groups\']) is list)\n    for group in cast(\'list[object]\', row[\'groups\']):\n        _j_int(group)\n    _j_need(type(row[\'nnp\']) is int and row[\'nnp\'] in (0, 1))\n    if uid == 1120:\n        _j_need(row[\'groups\'] == [1110] and row[\'nnp\'] == 1)\n        _j_need(all((cap == 0 for cap in caps.values())))\n    else:\n        _j_need(caps[\'CapEff\'] == caps[\'CapBnd\'] == int(\'a80425fb\', 16))\n    return row\n\ndef _j_stage(value: object, expected: dict[str, str], root_device: int) -> None:\n    row = _j_dict(value, {\'event\', \'files\', \'directories\', \'fixed_paths_absent\', \'complete\', \'fixture_evidence_only\'})\n    _j_need(row[\'event\'] == \'OWNED_FIXTURE_STAGE_AUDIT\')\n    _j_bool(row[\'complete\'], True)\n    _j_bool(row[\'fixture_evidence_only\'], True)\n    absent = _j_dict(row[\'fixed_paths_absent\'], {\'/usr/local/lib/trader-vps\', \'/run/brain\'})\n    for answer in absent.values():\n        _j_bool(answer, True)\n    _j_need(type(row[\'files\']) is list and len(cast(\'list[object]\', row[\'files\'])) == 6)\n    seen: set[str] = set()\n    for value_file in cast(\'list[object]\', row[\'files\']):\n        file = _j_dict(value_file, {\'path\', \'sha256\', \'mode\', \'uid\', \'gid\', \'nlink\', \'before_full_stamp\', \'path_before_unlink_full_stamp\', \'fd_after_unlink_full_stamp\', \'post_unlink_sha256\', \'removed\', \'fd_closed\'})\n        path = file[\'path\']\n        _j_need(type(path) is str and path in expected and (path not in seen))\n        path = cast(\'str\', path)\n        seen.add(path)\n        _j_need(file[\'sha256\'] == file[\'post_unlink_sha256\'] == expected[path])\n        mode = 292 if path == \'/run/brain/runtime-policy.json\' else 420 if path.endswith(\'/brain_startup_coordinator.py\') else 365\n        before = _j_stamp(file[\'before_full_stamp\'])\n        named = _j_stamp(file[\'path_before_unlink_full_stamp\'])\n        after = _j_stamp(file[\'fd_after_unlink_full_stamp\'])\n        _j_need(before == named and before[2] == stat.S_IFREG | mode and (before[0] == root_device))\n        _j_need(before[3:6] == [0, 0, 1] and 0 < before[6] <= 1024 * 1024)\n        _j_need(after[:5] == before[:5] and after[5] == 0 and (after[6:8] == before[6:8]))\n        for key, expected_value in ((\'mode\', mode), (\'uid\', 0), (\'gid\', 0), (\'nlink\', 1)):\n            _j_need(type(file[key]) is int and file[key] == expected_value)\n        _j_bool(file[\'removed\'], True)\n        _j_bool(file[\'fd_closed\'], True)\n    _j_need(seen == set(expected))\n    _j_need(type(row[\'directories\']) is list and len(cast(\'list[object]\', row[\'directories\'])) == 7)\n    dirs: dict[str, int] = {}\n    private: set[str] = set()\n    for value_dir in cast(\'list[object]\', row[\'directories\']):\n        directory = _j_dict(value_dir, {\'path\', \'before_full_stamp\', \'fd_after_rmdir_full_stamp\', \'removed\', \'fd_closed\'})\n        path = directory[\'path\']\n        _j_need(type(path) is str and path not in dirs)\n        path = cast(\'str\', path)\n        if re.fullmatch(\'/run/p6-clock-relay-[0-9a-f]{24}(?:/(?:run|logs|state))?\', path):\n            private.add(path.split(\'/\')[2])\n            mode = 448\n        else:\n            _j_need(path in {\'/usr/local/lib/trader-vps\', \'/run/brain\', \'/run/brain/calls\'})\n            mode = 493 if path == \'/usr/local/lib/trader-vps\' else 457\n        dirs[path] = mode\n        before = _j_stamp(directory[\'before_full_stamp\'])\n        after = _j_stamp(directory[\'fd_after_rmdir_full_stamp\'])\n        _j_need(before[2] == stat.S_IFDIR | mode and before[3:5] == [0, 0] and (before[0] == root_device))\n        _j_need(before[:5] == after[:5] and after[5] == 0)\n        _j_bool(directory[\'removed\'], True)\n        _j_bool(directory[\'fd_closed\'], True)\n    _j_need(len(private) == 1)\n    root = \'/run/\' + next(iter(private))\n    _j_need(set(dirs) == {\'/usr/local/lib/trader-vps\', \'/run/brain\', \'/run/brain/calls\', root, root + \'/run\', root + \'/logs\', root + \'/state\'})\n\ndef _j_positive(value: object) -> None:\n    row = _j_dict(value, {\'event\', \'actual_peer\', \'actual_public_reply\', \'observer_audit\', \'original_peer_alive\', \'engine_factory_DATA\', \'production_from_paths_qualified\', \'P0_or_phase_acceptance\'})\n    _j_need(row[\'event\'] == \'NATIVE_CLOCK_DAEMON_RELAY_RESULT\')\n    peer = _j_peer(row[\'actual_peer\'], 1120)\n    for key in (\'original_peer_alive\', \'engine_factory_DATA\'):\n        _j_bool(row[key], True)\n    for key in (\'production_from_paths_qualified\', \'P0_or_phase_acceptance\'):\n        _j_bool(row[key], False)\n    public = _j_dict(row[\'actual_public_reply\'], {\'helper_reply\', \'helper_version\', \'nonce\', \'peer_pid\', \'peer_uid\', \'peer_start_ticks\', \'boot_id\', \'time_namespace\', \'measured_mono_ns\', \'peer_proc_dev\', \'peer_proc_ino\', \'peer_ns_dev\', \'peer_ns_ino\'})\n    _j_need(public[\'helper_reply\'] == \'CLOCK\')\n    _j_need(type(public[\'helper_version\']) is int and public[\'helper_version\'] == 2)\n    _j_need(public[\'peer_pid\'] == peer[\'pid\'] and public[\'peer_start_ticks\'] == peer[\'start_ticks\'])\n    _j_need(type(public[\'peer_uid\']) is int and public[\'peer_uid\'] == 1120)\n    for key in (\'peer_pid\', \'peer_start_ticks\', \'measured_mono_ns\', \'peer_proc_ino\', \'peer_ns_ino\'):\n        _j_int(public[key], positive=True)\n    for key in (\'peer_proc_dev\', \'peer_ns_dev\'):\n        _j_need(_j_int(public[key]) <= 2 ** 64 - 1)\n    _j_need(cast(\'int\', public[\'peer_pid\']) <= 2 ** 31 - 1)\n    _j_need(cast(\'int\', public[\'measured_mono_ns\']) <= 2 ** 63 - 1)\n    for key in (\'peer_proc_ino\', \'peer_ns_ino\'):\n        _j_need(cast(\'int\', public[key]) <= 2 ** 64 - 1)\n    for key, pattern in ((\'nonce\', \'[0-9a-f]{64}\'), (\'boot_id\', \'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\'), (\'time_namespace\', \'time:\\\\[[1-9][0-9]{0,19}\\\\]|kernel-global\')):\n        _j_need(type(public[key]) is str and re.fullmatch(pattern, cast(\'str\', public[key])) is not None)\n    audit = _j_dict(row[\'observer_audit\'], {\'event\', \'observer\', \'daemon\', \'raw_wait_status\', \'actual_EOF\', \'native_ECHILD\', \'product_closed\', \'duplicate_only_audit\'})\n    _j_need(audit[\'event\'] == \'DATA_OBSERVER_TERMINAL\')\n    _j_int(audit[\'observer\'], positive=True)\n    _j_int(audit[\'daemon\'], positive=True)\n    _j_need(len({audit[\'observer\'], audit[\'daemon\'], peer[\'pid\']}) == 3)\n    _j_need(type(audit[\'raw_wait_status\']) is int and audit[\'raw_wait_status\'] == 0)\n    for key in (\'actual_EOF\', \'native_ECHILD\', \'product_closed\', \'duplicate_only_audit\'):\n        _j_bool(audit[key], True)\n\ndef _j_negative(value: object) -> bool:\n    row = _j_dict(value, {\'event\', \'actual_worker\', \'actual_peer\', \'traced_after_real_setpgid_before_prctl\', \'worker_alive\', \'actual_adoption\', \'helper_group_released\', \'new_helper_admission\', \'original_peer_alive\', \'violation\', \'observed_before_outer_cleanup\', \'P0_or_phase_acceptance\'})\n    _j_need(row[\'event\'] == \'NATIVE_CLOCK_WORKER_BIRTH_RESULT\')\n    worker, peer = (_j_peer(row[\'actual_worker\'], 0), _j_peer(row[\'actual_peer\'], 1120))\n    _j_need(worker[\'pid\'] != peer[\'pid\'])\n    for key in (\'traced_after_real_setpgid_before_prctl\', \'original_peer_alive\', \'observed_before_outer_cleanup\'):\n        _j_bool(row[key], True)\n    _j_bool(row[\'P0_or_phase_acceptance\'], False)\n    for key in (\'worker_alive\', \'actual_adoption\', \'helper_group_released\', \'new_helper_admission\', \'violation\'):\n        _j_need(type(row[key]) is bool)\n    _j_need(row[\'violation\'] == (row[\'worker_alive\'] and row[\'helper_group_released\']))\n    if row[\'worker_alive\']:\n        _j_bool(row[\'actual_adoption\'], True)\n    if not row[\'helper_group_released\']:\n        _j_bool(row[\'new_helper_admission\'], False)\n    return cast(\'bool\', row[\'violation\'])\n\ndef judge_authored(objects: list[object], kind: str, expected_files: dict[str, str]) -> dict[str, bool]:\n    """Every missing, malformed, duplicate or contradictory fact is refused."""\n    try:\n        _j_need(kind in {\'positive\', \'negative\'})\n        rows = [cast(\'dict[str, object]\', row) for row in objects if type(row) is dict and \'event\' in cast(\'dict[str, object]\', row)]\n        event = \'NATIVE_CLOCK_DAEMON_RELAY_RESULT\' if kind == \'positive\' else \'NATIVE_CLOCK_WORKER_BIRTH_RESULT\'\n        _j_need([row[\'event\'] for row in rows] == [event, \'OWNED_FIXTURE_STAGE_AUDIT\', \'OWNED_OUTER_FIXTURE_CLEANUP\'])\n        if kind == \'positive\':\n            _j_positive(rows[0])\n            violation = False\n        else:\n            violation = _j_negative(rows[0])\n        pres = [cast(\'dict[str, object]\', value) for value in objects if type(value) is dict and cast(\'dict[str, object]\', value).get(\'status\') == \'CLOCK_DRIVER_PRECONDITIONS\']\n        _j_need(len(pres) == 1)\n        run_mount = cast(\'dict[str, object]\', pres[0][\'run_mount\'])\n        parent_mount = cast(\'dict[str, object]\', pres[0][\'fixed_parent_mount\'])\n        device = _j_int(run_mount[\'root_st_dev\'])\n        _j_need(type(parent_mount[\'root_st_dev\']) is int and parent_mount[\'root_st_dev\'] == device)\n        _j_stage(rows[1], expected_files, device)\n        cleanup = _j_dict(rows[2], {\'event\', \'complete\', \'product_cleanup_authority\'})\n        _j_bool(cleanup[\'complete\'], True)\n        _j_bool(cleanup[\'product_cleanup_authority\'], False)\n    except (ValueError, TypeError, KeyError, IndexError, AttributeError):\n        return {\'held\': False, \'causal_violation\': False}\n    else:\n        return {\'held\': True, \'causal_violation\': violation}\n\ndef fixture_absence():\n    for path in (Path(\'/usr/local/lib/trader-vps\'), Path(\'/run/brain\')):\n        try:\n            path.lstat()\n        except FileNotFoundError:\n            continue\n        return False\n    return True\nDIAG_PATHS = (\'/usr/local/lib\', \'/run\', \'/usr/local/lib/trader-vps\', \'/run/brain\', \'/run/brain/calls\')\nDIAG_CLASSES = {\'AssertionError\', \'RuntimeError\', \'ValueError\', \'TypeError\', \'AttributeError\', \'OSError\', \'FileNotFoundError\', \'PermissionError\', \'ChildProcessError\', \'ProcessLookupError\', \'SupervisorError\', \'HeldError\', \'HelperError\', \'ClockProbeHeldError\', \'AccountHeldError\'}\nDIAG_CODES = {\'ACTUAL_HELPER_READY_TIMEOUT\', \'ACTUAL_PEER_EXEC_POLICY_DIFFERS\', \'PUBLIC_PEER_DIFFERS\', \'PROCESS_PATH_CHANGED\', \'ACTUAL_STOPPED_WORKER_LINEAGE_DIFFERS\', \'FIXTURE_HELPER_LOG_BOUND\', \'FIXTURE_HELPER_EVENT_LIMIT\', \'ADVISORY_PEER_ACK_DIFFERS_FROM_NATIVE\', \'FIXTURE_HELPER_PATH_CHANGED\', \'FIXTURE_MEMBER_REAP_TIMEOUT\', \'PRIVATE_FIXTURE_PACKET_REFUSED\', \'STAGE_FILE_READ_INCOMPLETE\', \'FIXED_LOADER_MISSING\', \'ACTUAL_CLOCK_ENGINE_HELD\', \'AUDIT_HANDLES_MISSING\', \'FIXTURE_CALLS_DIRECTORY_CHANGED\', \'FROZEN_KERNEL_CHANGED\', \'ACTUAL_PUBLIC_CLOCK_SCHEMA\', \'INDEPENDENT_NATIVE_PEER_CREDENTIALS_DIFFER\', \'AUDIT_OBSERVER_NOT_TERMINAL\', \'PRODUCT_REAP_NOT_ZERO\', \'PRIVATE_FIXTURE_PACKET_LIMIT\', \'STAGE_DIRECTORY_REMOVAL_UNCONFIRMED\', \'FIXTURE_LOG_CUSTODY_CHANGED\', \'PROCESS_START_CHANGED\', \'PUBLIC_PEER_START_DIFFERS\', \'ORIGINAL_PEER_NOT_OWNED_ALIVE\', \'ORIGINAL_PEER_DIED_AT_CAUSAL_RESULT\', \'UNACKNOWLEDGED_PEER_REAP\', \'STAGED_FILE_NATIVE_CUSTODY_REFUSED\', \'ACTUAL_SUPERVISOR_GROUP_REAP_TIMEOUT\', \'LIVE_ADOPTED_ROOT_WORKER_WITH_RELEASED_GENERATION\', \'ACTUAL_WORKER_STOP_TIMEOUT\', \'BYTECODE_MUST_BE_DISABLED\', \'FIXTURE_PEER_REAP_IDENTITY\', \'PEER_NATIVE_IDENTITY_REQUIRED\', \'ACTUAL_GROUP_NOT_BOUND\', \'ACTUAL_STAGE_CUSTODY_RECEIPT_INCOMPLETE\', \'STAGE_FD_NOT_CLOSED\', \'ACTUAL_CLIENT_PROOF_MISSING\', \'PEER_COMMAND_REFUSED\', \'STAGED_ACTUAL_HASH_DIFFERS\', \'FROZEN_IMAGE_SOURCE_CHANGED\', \'STAGE_FD_CLOSURE_UNKNOWN\', \'PROCESS_FD_CHANGED\', \'FIXTURE_LOG_SCHEMA\', \'ACTUAL_OBSERVER_TERMINAL_AUDIT_MISSING\', \'FIXTURE_DIRECTORY_CUSTODY\', \'NATIVE_LINUX_REQUIRED\', \'AUDIT_EOF_NOT_READY\', \'STAGE_DIRECTORY_CHANGED\', \'STAGE_FILE_READ_CHANGED\', \'FIXTURE_ADOPTED_WORKER_REAP_TIMEOUT\', \'AUDIT_CREDENTIAL_FRAMING_CHANGED\', \'STAGE_HASH_INPUT_STAMP_CHANGED\', \'PEER_EXIT_COMMAND_REFUSED\', \'STAGE_POSTUNLINK_IDENTITY_CHANGED\', \'STAGE_FILE_SIZE_REFUSED\', \'STAGE_POSTUNLINK_READ_REFUSED\', \'ACTUAL_PUBLIC_BYTES_MISSING\', \'NATIVE_FIXTURE_DEADLINE\', \'STAGE_PREUNLINK_CHANGED\', \'PIDFD_GENERATION_CHANGED\', \'AUDIT_PRODUCT_DID_NOT_REAP\', \'AUDIT_NATIVE_BIRTH_MISSING\', \'AUDIT_UNKNOWN_WAIT_ERROR\', \'AUDIT_EXTRA_RECORD_NOT_EOF\', \'ACTUAL_HELPER_EXITED_BEFORE_READY\', \'TRACE_SOURCE_CHANGED\', \'PRIVATE_FIXTURE_PACKET_SCHEMA\', \'ORIGINAL_PEER_DIED_BEFORE_PRODUCT_RESULT\', \'ACTUAL_WORKER_FENCE_TIMEOUT\', \'REAL_HELPER_BIRTH_MISSING\', \'PRIVATE_FIXTURE_PACKET_SHORT\', \'NATIVE_FIXTURE_TIMEOUT\', \'ACTUAL_ROOT_REQUIRED\', \'STAGED_DIRECTORY_NATIVE_CUSTODY_REFUSED\'}\nDIAG_FRAMES = {\'/work/tests/unit/deploy/test_brain_clock_daemon_relay.py\': [(\'_require\', 76, 78), (\'_now\', 81, 82), (\'_wait\', 85, 88), (\'_emit\', 91, 93), (\'_sources\', 96, 108), (\'_root\', 111, 114), (\'_load\', 117, 125), (\'_dispose_rights\', 128, 135), (\'_worker_fence\', 308, 334), (\'_helper_entry\', 337, 347), (\'_send\', 350, 353), (\'_receive\', 356, 365), (\'_peer_entry\', 368, 413), (\'_credentials\', 483, 510), (\'_full_stamp\', 513, 524), (\'_absent\', 527, 532), (\'_closed_descriptor\', 535, 542), (\'_held_hash\', 545, 551), (\'_native_clock_daemon_relay_control\', 1038, 1076), (\'_native_worker_birth_gap_control\', 1079, 1130), (\'closed\', 154, 155), (\'descriptors\', 156, 157), (\'poll\', 158, 158), (\'abort\', 159, 159), (\'__init__\', 165, 170), (\'closed\', 172, 174), (\'descriptors\', 176, 178), (\'_close_duplicates\', 180, 186), (\'abort\', 188, 192), (\'_eof\', 194, 206), (\'poll\', 208, 264), (\'__init__\', 275, 281), (\'begin_clock_observation\', 283, 289), (\'resolve\', 291, 292), (\'verify_tree\', 294, 295), (\'render\', 297, 298), (\'prepare_account\', 300, 301), (\'__call__\', 305, 305), (\'fence\', 327, 332), (\'__init__\', 417, 418), (\'wall_ns\', 420, 421), (\'mono_ns\', 423, 424), (\'capture\', 435, 453), (\'check\', 455, 469), (\'alive\', 471, 472), (\'kill\', 474, 476), (\'close\', 478, 480), (\'capture\', 561, 581), (\'close\', 583, 585), (\'remove\', 587, 619), (\'capture\', 628, 645), (\'close\', 647, 649), (\'before\', 651, 657), (\'removed\', 659, 675), (\'remove\', 677, 680), (\'__init__\', 684, 705), (\'_directory\', 707, 719), (\'_file\', 721, 733), (\'start\', 735, 804), (\'peer_start\', 806, 835), (\'read_logs\', 837, 858), (\'begin_helper_death\', 860, 879), (\'reap_helper\', 881, 889), (\'_close_processes\', 891, 908), (\'_close_peer\', 910, 927), (\'_close_handles\', 929, 944), (\'_remove_runtime\', 946, 972), (\'_remove_owned\', 974, 989), (\'close\', 991, 1035)], \'/work/deploy/router/supervisor.py\': [(\'core_service\', 314, 331), (\'_json_object\', 552, 558), (\'_object\', 561, 568), (\'heartbeat_fresh\', 571, 580), (\'_child_exec\', 740, 770), (\'_owned_pidfd\', 773, 778), (\'_proc_group_read\', 788, 887), (\'_proc_decode_record\', 890, 905), (\'_proc_group_record\', 908, 909), (\'_proc_identity\', 921, 923), (\'_proc_native_fs\', 926, 934), (\'_proc_open_beneath\', 937, 958), (\'_proc_parent\', 961, 972), (\'_proc_namespace\', 975, 986), (\'_proc_mount_id\', 989, 1000), (\'_proc_mount_path\', 1003, 1011), (\'_proc_mount_options\', 1014, 1043), (\'_proc_complete_mount\', 1046, 1091), (\'_proc_not_owned\', 1094, 1104), (\'_proc_fixed_limit\', 1107, 1127), (\'_native_children\', 1267, 1278), (\'_require_helper_waiter\', 1389, 1391), (\'_record_helper_birth\', 1394, 1396), (\'_rollback_spawn\', 1399, 1409), (\'_fork_exec\', 1412, 1466), (\'_signal_group\', 1469, 1471), (\'harden_root\', 1474, 1481), (\'_descendants\', 1484, 1502), (\'_signal_descendants\', 1505, 1516), (\'peer_allowed\', 1519, 1524), (\'_helper_file_identity\', 1527, 1538), (\'_helper_endpoint\', 1541, 1569), (\'_helper_match\', 1572, 1576), (\'_helper_live\', 1579, 1584), (\'_close_child_channels\', 1637, 1642), (\'_brain_ssh_shape\', 1645, 1654), (\'_brain_helper_shape\', 1657, 1676), (\'_brain_attestd_shape\', 1679, 1702), (\'_brain_listener_shape\', 1705, 1731), (\'_brain_runner_shape\', 1734, 1768), (\'_brain_role_shape\', 1771, 1786), (\'take_root_key\', 2858, 2861), (\'wall_ns\', 149, 149), (\'mono_ns\', 150, 150), (\'wall_ns\', 156, 158), (\'mono_ns\', 160, 162), (\'exited\', 182, 197), (\'ready\', 212, 236), (\'__post_init__\', 250, 274), (\'environment\', 276, 283), (\'command\', 285, 311), (\'__init__\', 337, 342), (\'take_fifo\', 344, 361), (\'pipe\', 363, 381), (\'patterns\', 383, 412), (\'byte_patterns\', 414, 425), (\'close\', 427, 430), (\'__repr__\', 432, 433), (\'__init__\', 439, 452), (\'check\', 454, 464), (\'target\', 466, 480), (\'read\', 482, 510), (\'write\', 512, 546), (\'close\', 548, 549), (\'__init__\', 586, 596), (\'clean\', 598, 603), (\'mask_chunk\', 605, 617), (\'_rotate\', 619, 629), (\'emit\', 631, 667), (\'close\', 669, 671), (\'__post_init__\', 699, 714), (\'start\', 724, 726), (\'accept\', 728, 735), (\'check\', 737, 737), (\'__init__\', 1133, 1151), (\'close\', 1153, 1156), (\'_root\', 1158, 1165), (\'_read\', 1167, 1208), (\'_self\', 1210, 1217), (\'check\', 1219, 1228), (\'children\', 1230, 1264), (\'birth\', 1293, 1298), (\'bind\', 1300, 1308), (\'observe_terminal\', 1310, 1330), (\'kill\', 1332, 1343), (\'capture\', 1345, 1368), (\'consumed\', 1370, 1378), (\'close\', 1380, 1386), (\'poll\', 1596, 1627), (\'close\', 1629, 1634), (\'__init__\', 1821, 1909), (\'_start_helper\', 1911, 1924), (\'start\', 1926, 1961), (\'_helper_consumers\', 1963, 1966), (\'_generation\', 1968, 1981), (\'_installation_retry\', 1983, 1987), (\'_installation_invalidate\', 1989, 1996), (\'_installation_cancel\', 1998, 2018), (\'_installation_capture\', 2020, 2044), (\'_installation_begin\', 2046, 2077), (\'_installation_check\', 2079, 2089), (\'_installation_finish\', 2091, 2135), (\'_installation_drain\', 2137, 2153), (\'_installation_poll\', 2155, 2177), (\'_installation_due\', 2179, 2198), (\'_installation_tick\', 2200, 2227), (\'_require_installation\', 2229, 2250), (\'_helper_deadline\', 2252, 2255), (\'_invalidate_helper\', 2257, 2273), (\'_helper_tick\', 2275, 2301), (\'_helper_allows\', 2303, 2341), (\'_require_helper_generation\', 2343, 2345), (\'_start_tick\', 2347, 2363), (\'listen\', 2365, 2392), (\'status\', 2394, 2408), (\'_terminate\', 2410, 2414), (\'request_restart\', 2416, 2426), (\'stop\', 2428, 2438), (\'_stop_tick\', 2440, 2455), (\'_consume_child\', 2457, 2482), (\'_reap_known_children\', 2484, 2501), (\'_reap_helper_group\', 2503, 2538), (\'_reap\', 2540, 2568), (\'_exited\', 2570, 2588), (\'_close_log\', 2590, 2596), (\'_feed_log\', 2598, 2614), (\'_drain\', 2616, 2626), (\'_control_request\', 2628, 2654), (\'_watchdog\', 2656, 2670), (\'tick\', 2672, 2699), (\'_owns_helper_group\', 2701, 2702), (\'_abort_helper_group\', 2704, 2725), (\'_abort\', 2727, 2758), (\'_state_owner\', 2760, 2771), (\'_require_directory_custody\', 2773, 2778), (\'serve\', 2780, 2822), (\'_close_finished_resources\', 2824, 2827), (\'_on_signal\', 2829, 2831), (\'close\', 2833, 2855)]}\n\ndef diagnostic_paths() -> list[dict[str, object]]:\n    result: list[dict[str, object]] = []\n    for name in DIAG_PATHS:\n        path = Path(name)\n        try:\n            info = path.lstat()\n        except FileNotFoundError:\n            row: dict[str, object] = {\'path\': name, \'state\': \'ABSENT\', \'stamp\': None}\n        except OSError:\n            row = {\'path\': name, \'state\': \'UNKNOWN\', \'stamp\': None}\n        else:\n            stamp = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]\n            row = {\'path\': name, \'state\': \'DIRECTORY\' if stat.S_ISDIR(info.st_mode) else \'OTHER\', \'stamp\': stamp}\n        result.append(row)\n    return result\n\ndef diagnostic_chain(error: BaseException) -> dict[str, object]:\n    chain: list[dict[str, object]] = []\n    seen: set[int] = set()\n    relation = \'RAISED\'\n    current: BaseException | None = error\n    while current is not None and len(chain) < 4 and (id(current) not in seen):\n        seen.add(id(current))\n        name = type(current).__name__\n        reason = \'UNKNOWN\'\n        if isinstance(current, AssertionError) and len(current.args) == 1:\n            value = current.args[0]\n            if type(value) is str and value in DIAG_CODES:\n                reason = value\n        frames: list[dict[str, object]] = []\n        omitted = 0\n        scanned = 0\n        traceback = current.__traceback__\n        while traceback is not None and scanned < 64:\n            code = traceback.tb_frame.f_code\n            filename, function, line = (code.co_filename, code.co_name, traceback.tb_lineno)\n            allowed = any((function == known and first <= line <= last for known, first, last in DIAG_FRAMES.get(filename, [])))\n            if allowed and len(frames) < 8:\n                frames.append({\'path\': filename, \'function\': function, \'line\': line})\n            else:\n                omitted += 1\n            traceback = traceback.tb_next\n            scanned += 1\n        chain.append({\'relation\': relation, \'class\': name if name in DIAG_CLASSES else \'UNKNOWN\', \'reason_code\': reason, \'frames\': frames, \'omitted_frames\': omitted, \'frames_truncated\': traceback is not None})\n        if current.__cause__ is not None:\n            relation, current = (\'CAUSE\', current.__cause__)\n        else:\n            relation, current = (\'CONTEXT\', current.__context__)\n    return {\'chain\': chain, \'chain_truncated\': current is not None}\n\ndef diagnostic_judge(value: object) -> bool:\n    """Pure DATA validation; never upgrades native RED or failed cleanup."""\n    try:\n        if type(value) is not dict:\n            return False\n        row = cast(\'dict[str, object]\', value)\n        if set(row) != {\'status\', \'function\', \'failure\', \'paths_before\', \'paths_after\', \'source_unchanged\', \'diagnostic_only\', \'qualified\', \'packet_predicates\'}:\n            return False\n        if row[\'status\'] != \'CLOCK_EARLY_FAILURE_DIAGNOSTIC\' or row[\'function\'] != \'_native_clock_daemon_relay_control\':\n            return False\n        if row[\'source_unchanged\'] is not True or row[\'diagnostic_only\'] is not True or row[\'qualified\'] is not False:\n            return False\n        for key in (\'paths_before\', \'paths_after\'):\n            paths = row[key]\n            if type(paths) is not list or len(paths) != len(DIAG_PATHS):\n                return False\n            for path, expected in zip(cast(\'list[dict[str, object]]\', paths), DIAG_PATHS, strict=True):\n                if type(path) is not dict or set(path) != {\'path\', \'state\', \'stamp\'} or path[\'path\'] != expected:\n                    return False\n                if path[\'state\'] not in {\'ABSENT\', \'DIRECTORY\', \'OTHER\', \'UNKNOWN\'}:\n                    return False\n                if path[\'state\'] in {\'ABSENT\', \'UNKNOWN\'}:\n                    if path[\'stamp\'] is not None:\n                        return False\n                else:\n                    stamp = path[\'stamp\']\n                    if type(stamp) is not list or len(stamp) != 9 or any((type(n) is not int for n in stamp)):\n                        return False\n                    if path[\'state\'] == \'DIRECTORY\' and (not stat.S_ISDIR(stamp[2])):\n                        return False\n        failure = row[\'failure\']\n        if type(failure) is not dict or set(failure) != {\'chain\', \'chain_truncated\'}:\n            return False\n        if type(failure[\'chain_truncated\']) is not bool or type(failure[\'chain\']) is not list or (not 1 <= len(failure[\'chain\']) <= 4):\n            return False\n        for index, entry in enumerate(failure[\'chain\']):\n            if type(entry) is not dict or set(entry) != {\'relation\', \'class\', \'reason_code\', \'frames\', \'omitted_frames\', \'frames_truncated\'}:\n                return False\n            if entry[\'relation\'] not in ({\'RAISED\'} if index == 0 else {\'CAUSE\', \'CONTEXT\'}):\n                return False\n            if entry[\'class\'] not in DIAG_CLASSES | {\'UNKNOWN\'} or entry[\'reason_code\'] not in DIAG_CODES | {\'UNKNOWN\'}:\n                return False\n            if type(entry[\'omitted_frames\']) is not int or entry[\'omitted_frames\'] < 0 or type(entry[\'frames_truncated\']) is not bool:\n                return False\n            if type(entry[\'frames\']) is not list or len(entry[\'frames\']) > 8:\n                return False\n            for frame in entry[\'frames\']:\n                if type(frame) is not dict or set(frame) != {\'path\', \'function\', \'line\'} or type(frame[\'line\']) is not int:\n                    return False\n                if not any((frame[\'function\'] == name and first <= frame[\'line\'] <= last for name, first, last in DIAG_FRAMES.get(frame[\'path\'], []))):\n                    return False\n        if not packet_predicate_judge(row[\'packet_predicates\']):\n            return False\n        return True\n    except (ValueError, TypeError, KeyError, AttributeError):\n        return False\n_PACKET_SOURCE = \'/work/tests/unit/deploy/test_brain_clock_daemon_relay.py\'\n_PACKET_SOURCE_SHA = \'e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e\'\n_PACKET_CAP = 8192\n_PACKET_FIELDS = {\'ancillary_empty\', \'payload_empty\', \'payload_within_cap\', \'flags_zero\', \'flags_only_cmsg_cloexec\', \'msg_trunc\', \'msg_ctrunc\', \'unknown_flag_bits\'}\n\ndef packet_predicates(error: BaseException, namespace: dict[str, object]) -> dict[str, object]:\n    """Read only raw/rights/flags from one source-pinned failing receive frame."""\n    unavailable: dict[str, object] = {\'state\': \'UNAVAILABLE\', \'predicates\': None}\n    try:\n        target = namespace.get(\'_receive\')\n        if type(error) is not AssertionError or type(target) is not FunctionType:\n            return unavailable\n        receive = target\n        code = receive.__code__\n        if code.co_filename != _PACKET_SOURCE or code.co_firstlineno != 356 or type(namespace.get(\'_CAP\')) is not int or (namespace[\'_CAP\'] != _PACKET_CAP) or (hashlib.sha256(Path(_PACKET_SOURCE).read_bytes()).hexdigest() != _PACKET_SOURCE_SHA):\n            return unavailable\n        matching: TracebackType | None = None\n        matches = 0\n        scanned = 0\n        traceback = error.__traceback__\n        while traceback is not None and scanned < 64:\n            if traceback.tb_frame.f_code is code:\n                matches += 1\n                if traceback.tb_lineno != 362:\n                    return unavailable\n                matching = traceback\n            traceback = traceback.tb_next\n            scanned += 1\n        if traceback is not None or matches != 1 or matching is None:\n            return unavailable\n        local = matching.tb_frame.f_locals\n        raw = local.get(\'raw\')\n        rights = local.get(\'rights\')\n        flags = local.get(\'flags\')\n        if type(raw) is not bytes or type(rights) is not list or type(flags) is not int:\n            return unavailable\n        raw_value = raw\n        rights_value = cast(\'list[object]\', rights)\n        flags_value = flags\n        if not 0 <= flags_value <= 4294967295:\n            return unavailable\n        cmsg = int(socket.MSG_CMSG_CLOEXEC)\n        trunc = int(socket.MSG_TRUNC)\n        ctrunc = int(socket.MSG_CTRUNC)\n        return {\'state\': \'OBSERVED\', \'predicates\': {\'ancillary_empty\': not rights_value, \'payload_empty\': not raw_value, \'payload_within_cap\': len(raw_value) <= _PACKET_CAP, \'flags_zero\': flags_value == 0, \'flags_only_cmsg_cloexec\': flags_value == cmsg, \'msg_trunc\': bool(flags_value & trunc), \'msg_ctrunc\': bool(flags_value & ctrunc), \'unknown_flag_bits\': bool(flags_value & ~(cmsg | trunc | ctrunc))}}\n    except (OSError, ValueError, TypeError, KeyError, AttributeError):\n        return unavailable\n\ndef packet_predicate_judge(value: object) -> bool:\n    """Closed DATA schema only; no peer identity, success or native acceptance."""\n    if type(value) is not dict:\n        return False\n    row = cast(\'dict[str, object]\', value)\n    if set(row) != {\'state\', \'predicates\'}:\n        return False\n    if row[\'state\'] == \'UNAVAILABLE\':\n        return row[\'predicates\'] is None\n    if row[\'state\'] != \'OBSERVED\' or type(row[\'predicates\']) is not dict:\n        return False\n    predicates = cast(\'dict[str, object]\', row[\'predicates\'])\n    return set(predicates) == _PACKET_FIELDS and all((type(value) is bool for value in predicates.values()))\nif __name__ == \'__main__\':\n    main()\n'
HERE = Path(__file__).resolve().parent
STEP = 'native-root-clock-ir23-packet-predicate-diagnostic'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(path, name, pin):
    assert sha(path) == pin
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def image_id(requirements):
    result = subprocess.run(['docker', 'image', 'inspect', requirements['image_tag'], '--format', '{{.Id}}'], capture_output=True, check=False, timeout=30)
    if result.returncode != 0:
        raise RuntimeError('CLOCK_IMAGE_UNAVAILABLE')
    value = result.stdout.decode('ascii').strip()
    assert value == requirements['image']
    return value

def envelope():
    data = CONTAINER_DRIVER.encode('utf-8')
    packed = base64.b64encode(zlib.compress(data, 9)).decode('ascii')
    digest = hashlib.sha256(data).hexdigest()
    return f"import base64,zlib,hashlib;d=zlib.decompress(base64.b64decode({packed!r}));assert hashlib.sha256(d).hexdigest()=={digest!r};exec(compile(d,'<owned-clock-driver>','exec'),{{'__name__':'__main__'}})"

def strict_mounts(row):
    assert row['readonly_rootfs'] is False and row['tmpfs'] == {}
    assert set(row['configured_volumes']) <= {'/scratch'}
    expected = {'/src': ('bind', False), '/scratch': ('volume', True), '/root-clock-frozen-manifest.json': ('bind', False)}
    assert len(row['mounts']) == len(expected)
    assert {mount['destination'] for mount in row['mounts']} == set(expected)
    assert all(((mount['type'], mount['rw']) == expected[mount['destination']] for mount in row['mounts']))
    return True

def instrumentation_inventory(output):
    expected = {'runner.py', 'container_driver.py', 'frozen_inputs.py', 'requirements.json', 'frozen-proof.json', 'module-AST-proof.json', 'PREPARED.json'}
    result = {}
    for path in HERE.rglob('*'):
        if path.is_relative_to(output):
            continue
        assert not path.is_symlink() and (not path.is_junction())
        if path.is_file():
            relative = path.relative_to(HERE).as_posix()
            assert relative in expected
            result[relative] = sha(path)
        else:
            assert path.is_dir()
    assert set(result) == expected
    return result

def main():
    assert type(BINDING) is dict and BINDING['format'] == 'p6.clock.root-daemon-relay.bound.v1'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    assert re.fullmatch('P6-CLOCK-ROOT-[A-Za-z0-9_.-]{1,48}', args.label)
    proof = json.loads((HERE / 'frozen-proof.json').read_text(encoding='utf-8'))
    assert proof['binding'] == BINDING and proof['runner_sha256'] == sha(Path(__file__))
    assert proof['inner_sha256'] == hashlib.sha256(CONTAINER_DRIVER.encode('utf-8')).hexdigest()
    assert sha(HERE / 'module-AST-proof.json') == proof['module_AST_proof_sha256']
    common = load(HERE / 'frozen_inputs.py', 'p6_clock_inputs', proof['inputs_sha256'])
    requirements = json.loads((HERE / 'requirements.json').read_text(encoding='utf-8'))
    assert sha(HERE / 'requirements.json') == proof['requirements_sha256']
    frozen = Path(BINDING['frozen'])
    manifest, critical, native_ast = common.validate(frozen, BINDING, requirements)
    assert critical == BINDING['critical_pins'] and native_ast == BINDING['native_ast']
    manifest_raw = (frozen / 'manifest.json').read_bytes()
    inspector_path = Path(requirements['inspector_path'])
    resource = load(inspector_path, 'p6_clock_owned_resource', requirements['inspector_sha256'])
    assert resource.IMAGE == requirements['image']
    instrumentation = {'runner.py': sha(Path(__file__)), 'container_driver.py': sha(HERE / 'container_driver.py'), 'frozen_inputs.py': sha(HERE / 'frozen_inputs.py'), 'requirements.json': sha(HERE / 'requirements.json'), 'frozen-proof.json': sha(HERE / 'frozen-proof.json'), 'module-AST-proof.json': sha(HERE / 'module-AST-proof.json')}
    assert instrumentation['container_driver.py'] == proof['inner_sha256']
    image_before = image_id(requirements)
    gate = load(frozen / 'source/scripts/linux_gate.py', 'p6_clock_frozen_gate', requirements['gate_sha256'])
    assert (gate.SLOT_COUNT, gate.SLOT_PREFIX, gate.SLOT_WAIT_S, gate.SLOT_POLL_S) == (6, 'trader-linux-slot-', 7200, 10)
    assert gate.MEMORY_LIMIT == '4g'
    output = HERE / args.label
    instrumentation_tree = instrumentation_inventory(output)
    output.mkdir()
    bootstrap = envelope()
    assert len(subprocess.list2cmdline([bootstrap])) + 8000 < 30000
    command = gate.inner_command('run', rest=(gate.VENV_PYTHON, '-I', '-B', '-c', bootstrap, BINDING['manifest_sha256'], BINDING['head'], BINDING['archive_sha256'], str(BINDING['file_count'])))
    command = (command[0], '-B', *command[1:])
    spec = gate.ContainerSpec(image=requirements['image_tag'], command=command, user='0:0', network=False, mounts=(gate.source_mount(frozen / 'source'), gate.Mount(target=gate.SCRATCH), gate.Mount(target=requirements['manifest_target'], source=str(frozen / 'manifest.json'), kind='bind', readonly=True)), labels=((gate.LABEL_KEY, '1'), (gate.LABEL_KEY + '.label', args.label), (gate.LABEL_KEY + '.step', STEP), ('trader.root-audit.owner', args.label)))
    argv = gate.create_args(spec, 'trader-linux-slot-0')
    assert spec.platform == 'linux/amd64' and spec.user == '0:0' and (not spec.env) and (not spec.network)
    assert all((flag not in argv for flag in ('--privileged', '--cap-add', '--security-opt')))
    assert argv[argv.index('--memory') + 1] == '4g' and argv[argv.index('--network') + 1] == 'none'
    receipt = {'state': 'RUNNING', 'qualified': False, 'phase_ready': False, 'binding': BINDING, 'label': args.label, 'image_before': image_before, 'resource_inspector_sha256': requirements['inspector_sha256'], 'native_controls': 1, 'old_root12_or_root2_replayed': False}
    result_path = output / 'result.json'
    result_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    completed = ownership = None
    try:
        completed, ownership = resource.run_owned_slot(spec, output / 'raw.log', requirements['native_timeout_s'], gate, args.label, expected_step=STEP)
    finally:
        owned = output / 'owned-container.json'
        if owned.exists():
            receipt['owned_container'] = json.loads(owned.read_text(encoding='utf-8'))
        try:
            common.validate(frozen, BINDING, requirements)
            assert {name: sha(HERE / name) for name in instrumentation} == instrumentation
            assert sha(inspector_path) == requirements['inspector_sha256']
            assert instrumentation_inventory(output) == instrumentation_tree
            receipt['instrumentation_before_after_held'] = True
            assert (frozen / 'manifest.json').read_bytes() == manifest_raw
            receipt['source_zip_manifest_before_after_held'] = True
        except BaseException:
            receipt['source_zip_manifest_before_after_held'] = False
            receipt['instrumentation_before_after_held'] = False
        try:
            receipt['image_after'] = image_id(requirements)
        except BaseException:
            receipt['image_after'] = None
        if completed is None:
            receipt['state'] = 'INTERRUPTED_OR_INFRA_UNQUALIFIED'
        result_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    receipt['state'] = 'NATIVE_ROOT_CLOCK_RED_OR_UNQUALIFIED'
    result_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    raw_path = output / 'raw.log'
    assert raw_path.stat().st_size <= 2 * 1024 * 1024
    raw = raw_path.read_text(encoding='utf-8', errors='strict')
    objects = []
    for line in raw.splitlines():
        if line.startswith('{'):
            objects.append(json.loads(line))
    pre = [value for value in objects if type(value) is dict and value.get('status') == 'CLOCK_DRIVER_PRECONDITIONS']
    final = [value for value in objects if type(value) is dict and value.get('status') == 'CLOCK_DRIVER_FINAL']
    workers = [value for value in objects if type(value) is dict and value.get('status') == 'CLOCK_PRIMITIVE_WORKER_FINAL']
    native = completed.result or {}
    snapshot = native.get('steps', {}).get('snapshot', {})
    resources = bool(not completed.timed_out and ownership and ownership['cleanup_completed'] and ownership['removed'] and ownership['created'] and ownership['started_immediately'] and (ownership['foreign_touches'] == 0) and (ownership['immediate_inspect']['state'] == 'exited') and (not ownership['immediate_inspect']['oom']) and (ownership['immediate_inspect']['exit_code'] == completed.exit_code) and ('after_owned_kill_inspect' not in ownership) and ('timeout_observation' not in ownership) and receipt['source_zip_manifest_before_after_held'] and receipt['instrumentation_before_after_held'] and (receipt['image_after'] == image_before) and (snapshot.get('files') == BINDING['file_count']) and (snapshot.get('skipped') == 0) and (native.get('python') == '3.14.8') and (native.get('machine') == 'x86_64'))
    if resources:
        strict_mounts(ownership['immediate_inspect'])
    driver = bool(len(pre) == len(final) == 1 and pre[0]['root']['uid'] == pre[0]['root']['gid'] == [0, 0, 0] and (pre[0]['root']['cap_eff'] == pre[0]['root']['cap_bnd'] == '00000000a80425fb') and pre[0]['source_readonly'] and (pre[0]['requested_controls'] == final[0]['controls_requested'] == 1) and (final[0]['original_failure_reraised'] is (completed.exit_code != 0)) and final[0]['native_cleanup_complete'] and (final[0]['checks']['children_after'] == []) and final[0]['checks']['root_staged_source_removed'] and final[0]['checks']['source_identity_held'] and final[0]['checks']['work_identity_held'] and final[0]['checks']['root_identity_held'] and final[0]['checks']['fd_identity_held'] and final[0]['checks']['process_identity_held'] and final[0]['checks']['run_mount_identity_held'] and final[0]['checks']['fixed_parent_mount_identity_held'] and final[0]['fixture_owns_staging'] and (final[0]['full_installed_factory_or_P0'] is False) and (final[0]['phase_ready'] is False))
    names = set(requirements['native_functions'].values())
    authored = judge_authored(objects, requirements['control_kind'], requirements['stage_hashes'])
    proof_ok = outer_authored_proof(objects, workers, final, requirements, names, completed.exit_code)
    passed = bool(resources and driver and proof_ok and (completed.exit_code == 0) and (native.get('steps', {}).get('run', {}).get('exit') == 0))
    receipt.update(state='DIAGNOSTIC_CAPTURE_ONLY_NO_ACCEPTANCE', qualified=False, bounded_only=True, exit=completed.exit_code, timed_out=completed.timed_out, resources_held=resources, driver_held=driver, authored_proof_held=proof_ok, native=native, preconditions=pre, final_reports=final, root_proofs=[row for row in objects if type(row) is dict and 'event' in row], log_sha256=sha(raw_path), provider_or_signature_acceptance=False, target_or_P0_acceptance=False, full_installed_factory_acceptance=False, relay_or_causal_control_executed=True, causal_evidence_held=bool(resources and driver and proof_ok and authored['causal_violation'] and (completed.exit_code != 0)), diagnostic_reports=[row for row in objects if type(row) is dict and row.get('status') == 'CLOCK_EARLY_FAILURE_DIAGNOSTIC'], diagnostic_only=True, diagnostic_captured=bool(resources and len([row for row in objects if type(row) is dict and diagnostic_judge(row)]) == 1))
    result_path.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(json.dumps({name: receipt[name] for name in ('state', 'qualified', 'exit', 'log_sha256')}), flush=True)
    return 0 if passed else 1

def _j_need(condition: bool) -> None:
    if not condition:
        raise ValueError('NATIVE_RECEIPT_REFUSED')

def _j_dict(value: object, keys: set[str]) -> dict[str, object]:
    _j_need(type(value) is dict and set(cast('dict[str, object]', value)) == keys)
    return cast('dict[str, object]', value)

def _j_int(value: object, *, positive: bool=False) -> int:
    _j_need(type(value) is int and value >= (1 if positive else 0))
    return cast('int', value)

def _j_bool(value: object, expected: bool) -> None:
    _j_need(type(value) is bool and value is expected)

def _j_stamp(value: object) -> list[int]:
    _j_need(type(value) is list and len(cast('list[object]', value)) == 9)
    row = cast('list[int]', value)
    for item in row:
        _j_int(item)
    _j_need(row[1] > 0)
    return row

def _j_peer(value: object, uid: int) -> dict[str, object]:
    row = _j_dict(value, {'pid', 'uids', 'gids', 'start_ticks', 'caps', 'groups', 'nnp'})
    _j_int(row['pid'], positive=True)
    _j_int(row['start_ticks'], positive=True)
    for key in ('uids', 'gids'):
        _j_need(type(row[key]) is list and len(cast('list[object]', row[key])) == 4)
        _j_need(all((type(n) is int and n == uid for n in cast('list[object]', row[key]))))
    caps = _j_dict(row['caps'], {'CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb'})
    for cap in caps.values():
        _j_int(cap)
    _j_need(type(row['groups']) is list)
    for group in cast('list[object]', row['groups']):
        _j_int(group)
    _j_need(type(row['nnp']) is int and row['nnp'] in (0, 1))
    if uid == 1120:
        _j_need(row['groups'] == [1110] and row['nnp'] == 1)
        _j_need(all((cap == 0 for cap in caps.values())))
    else:
        _j_need(caps['CapEff'] == caps['CapBnd'] == int('a80425fb', 16))
    return row

def _j_stage(value: object, expected: dict[str, str], root_device: int) -> None:
    row = _j_dict(value, {'event', 'files', 'directories', 'fixed_paths_absent', 'complete', 'fixture_evidence_only'})
    _j_need(row['event'] == 'OWNED_FIXTURE_STAGE_AUDIT')
    _j_bool(row['complete'], True)
    _j_bool(row['fixture_evidence_only'], True)
    absent = _j_dict(row['fixed_paths_absent'], {'/usr/local/lib/trader-vps', '/run/brain'})
    for answer in absent.values():
        _j_bool(answer, True)
    _j_need(type(row['files']) is list and len(cast('list[object]', row['files'])) == 6)
    seen: set[str] = set()
    for value_file in cast('list[object]', row['files']):
        file = _j_dict(value_file, {'path', 'sha256', 'mode', 'uid', 'gid', 'nlink', 'before_full_stamp', 'path_before_unlink_full_stamp', 'fd_after_unlink_full_stamp', 'post_unlink_sha256', 'removed', 'fd_closed'})
        path = file['path']
        _j_need(type(path) is str and path in expected and (path not in seen))
        path = cast('str', path)
        seen.add(path)
        _j_need(file['sha256'] == file['post_unlink_sha256'] == expected[path])
        mode = 292 if path == '/run/brain/runtime-policy.json' else 420 if path.endswith('/brain_startup_coordinator.py') else 365
        before = _j_stamp(file['before_full_stamp'])
        named = _j_stamp(file['path_before_unlink_full_stamp'])
        after = _j_stamp(file['fd_after_unlink_full_stamp'])
        _j_need(before == named and before[2] == stat.S_IFREG | mode and (before[0] == root_device))
        _j_need(before[3:6] == [0, 0, 1] and 0 < before[6] <= 1024 * 1024)
        _j_need(after[:5] == before[:5] and after[5] == 0 and (after[6:8] == before[6:8]))
        for key, expected_value in (('mode', mode), ('uid', 0), ('gid', 0), ('nlink', 1)):
            _j_need(type(file[key]) is int and file[key] == expected_value)
        _j_bool(file['removed'], True)
        _j_bool(file['fd_closed'], True)
    _j_need(seen == set(expected))
    _j_need(type(row['directories']) is list and len(cast('list[object]', row['directories'])) == 7)
    dirs: dict[str, int] = {}
    private: set[str] = set()
    for value_dir in cast('list[object]', row['directories']):
        directory = _j_dict(value_dir, {'path', 'before_full_stamp', 'fd_after_rmdir_full_stamp', 'removed', 'fd_closed'})
        path = directory['path']
        _j_need(type(path) is str and path not in dirs)
        path = cast('str', path)
        if re.fullmatch('/run/p6-clock-relay-[0-9a-f]{24}(?:/(?:run|logs|state))?', path):
            private.add(path.split('/')[2])
            mode = 448
        else:
            _j_need(path in {'/usr/local/lib/trader-vps', '/run/brain', '/run/brain/calls'})
            mode = 493 if path == '/usr/local/lib/trader-vps' else 457
        dirs[path] = mode
        before = _j_stamp(directory['before_full_stamp'])
        after = _j_stamp(directory['fd_after_rmdir_full_stamp'])
        _j_need(before[2] == stat.S_IFDIR | mode and before[3:5] == [0, 0] and (before[0] == root_device))
        _j_need(before[:5] == after[:5] and after[5] == 0)
        _j_bool(directory['removed'], True)
        _j_bool(directory['fd_closed'], True)
    _j_need(len(private) == 1)
    root = '/run/' + next(iter(private))
    _j_need(set(dirs) == {'/usr/local/lib/trader-vps', '/run/brain', '/run/brain/calls', root, root + '/run', root + '/logs', root + '/state'})

def _j_positive(value: object) -> None:
    row = _j_dict(value, {'event', 'actual_peer', 'actual_public_reply', 'observer_audit', 'original_peer_alive', 'engine_factory_DATA', 'production_from_paths_qualified', 'P0_or_phase_acceptance'})
    _j_need(row['event'] == 'NATIVE_CLOCK_DAEMON_RELAY_RESULT')
    peer = _j_peer(row['actual_peer'], 1120)
    for key in ('original_peer_alive', 'engine_factory_DATA'):
        _j_bool(row[key], True)
    for key in ('production_from_paths_qualified', 'P0_or_phase_acceptance'):
        _j_bool(row[key], False)
    public = _j_dict(row['actual_public_reply'], {'helper_reply', 'helper_version', 'nonce', 'peer_pid', 'peer_uid', 'peer_start_ticks', 'boot_id', 'time_namespace', 'measured_mono_ns', 'peer_proc_dev', 'peer_proc_ino', 'peer_ns_dev', 'peer_ns_ino'})
    _j_need(public['helper_reply'] == 'CLOCK')
    _j_need(type(public['helper_version']) is int and public['helper_version'] == 2)
    _j_need(public['peer_pid'] == peer['pid'] and public['peer_start_ticks'] == peer['start_ticks'])
    _j_need(type(public['peer_uid']) is int and public['peer_uid'] == 1120)
    for key in ('peer_pid', 'peer_start_ticks', 'measured_mono_ns', 'peer_proc_ino', 'peer_ns_ino'):
        _j_int(public[key], positive=True)
    for key in ('peer_proc_dev', 'peer_ns_dev'):
        _j_need(_j_int(public[key]) <= 2 ** 64 - 1)
    _j_need(cast('int', public['peer_pid']) <= 2 ** 31 - 1)
    _j_need(cast('int', public['measured_mono_ns']) <= 2 ** 63 - 1)
    for key in ('peer_proc_ino', 'peer_ns_ino'):
        _j_need(cast('int', public[key]) <= 2 ** 64 - 1)
    for key, pattern in (('nonce', '[0-9a-f]{64}'), ('boot_id', '[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'), ('time_namespace', 'time:\\[[1-9][0-9]{0,19}\\]|kernel-global')):
        _j_need(type(public[key]) is str and re.fullmatch(pattern, cast('str', public[key])) is not None)
    audit = _j_dict(row['observer_audit'], {'event', 'observer', 'daemon', 'raw_wait_status', 'actual_EOF', 'native_ECHILD', 'product_closed', 'duplicate_only_audit'})
    _j_need(audit['event'] == 'DATA_OBSERVER_TERMINAL')
    _j_int(audit['observer'], positive=True)
    _j_int(audit['daemon'], positive=True)
    _j_need(len({audit['observer'], audit['daemon'], peer['pid']}) == 3)
    _j_need(type(audit['raw_wait_status']) is int and audit['raw_wait_status'] == 0)
    for key in ('actual_EOF', 'native_ECHILD', 'product_closed', 'duplicate_only_audit'):
        _j_bool(audit[key], True)

def _j_negative(value: object) -> bool:
    row = _j_dict(value, {'event', 'actual_worker', 'actual_peer', 'traced_after_real_setpgid_before_prctl', 'worker_alive', 'actual_adoption', 'helper_group_released', 'new_helper_admission', 'original_peer_alive', 'violation', 'observed_before_outer_cleanup', 'P0_or_phase_acceptance'})
    _j_need(row['event'] == 'NATIVE_CLOCK_WORKER_BIRTH_RESULT')
    worker, peer = (_j_peer(row['actual_worker'], 0), _j_peer(row['actual_peer'], 1120))
    _j_need(worker['pid'] != peer['pid'])
    for key in ('traced_after_real_setpgid_before_prctl', 'original_peer_alive', 'observed_before_outer_cleanup'):
        _j_bool(row[key], True)
    _j_bool(row['P0_or_phase_acceptance'], False)
    for key in ('worker_alive', 'actual_adoption', 'helper_group_released', 'new_helper_admission', 'violation'):
        _j_need(type(row[key]) is bool)
    _j_need(row['violation'] == (row['worker_alive'] and row['helper_group_released']))
    if row['worker_alive']:
        _j_bool(row['actual_adoption'], True)
    if not row['helper_group_released']:
        _j_bool(row['new_helper_admission'], False)
    return cast('bool', row['violation'])

def judge_authored(objects: list[object], kind: str, expected_files: dict[str, str]) -> dict[str, bool]:
    """Every missing, malformed, duplicate or contradictory fact is refused."""
    try:
        _j_need(kind in {'positive', 'negative'})
        rows = [cast('dict[str, object]', row) for row in objects if type(row) is dict and 'event' in cast('dict[str, object]', row)]
        event = 'NATIVE_CLOCK_DAEMON_RELAY_RESULT' if kind == 'positive' else 'NATIVE_CLOCK_WORKER_BIRTH_RESULT'
        _j_need([row['event'] for row in rows] == [event, 'OWNED_FIXTURE_STAGE_AUDIT', 'OWNED_OUTER_FIXTURE_CLEANUP'])
        if kind == 'positive':
            _j_positive(rows[0])
            violation = False
        else:
            violation = _j_negative(rows[0])
        pres = [cast('dict[str, object]', value) for value in objects if type(value) is dict and cast('dict[str, object]', value).get('status') == 'CLOCK_DRIVER_PRECONDITIONS']
        _j_need(len(pres) == 1)
        run_mount = cast('dict[str, object]', pres[0]['run_mount'])
        parent_mount = cast('dict[str, object]', pres[0]['fixed_parent_mount'])
        device = _j_int(run_mount['root_st_dev'])
        _j_need(type(parent_mount['root_st_dev']) is int and parent_mount['root_st_dev'] == device)
        _j_stage(rows[1], expected_files, device)
        cleanup = _j_dict(rows[2], {'event', 'complete', 'product_cleanup_authority'})
        _j_bool(cleanup['complete'], True)
        _j_bool(cleanup['product_cleanup_authority'], False)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return {'held': False, 'causal_violation': False}
    else:
        return {'held': True, 'causal_violation': violation}

def outer_authored_proof(objects, workers, final, requirements, names, exit_code):
    judged = judge_authored(objects, requirements['control_kind'], requirements['stage_hashes'])
    if not judged['held'] or len(workers) != 1 or len(final) != 1:
        return False
    worker = workers[0]
    if set(worker) != {'status', 'function', 'pid', 'session', 'raw_function_returned', 'error_class', 'cleanup_error_class', 'fd_before', 'fd_after', 'children_after', 'root', 'loaded_sources', 'cleanup_complete', 'wrapper_untraced'}:
        return False
    if {worker['function']} != names or type(worker['pid']) is not int or worker['pid'] <= 0 or (worker['pid'] != worker['session']):
        return False
    if type(worker['session']) is not int:
        return False
    if set(worker['root']) != {'pid', 'uid', 'gid', 'cap_eff', 'cap_bnd'}:
        return False
    if worker['root']['pid'] != worker['pid'] or type(worker['root']['pid']) is not int:
        return False
    if any((type(n) is not int for key in ('uid', 'gid') for n in worker['root'][key])):
        return False
    if worker['root']['uid'] != [0, 0, 0] or worker['root']['gid'] != [0, 0, 0]:
        return False
    if not worker['root']['cap_eff'] == worker['root']['cap_bnd'] == '00000000a80425fb':
        return False
    if worker['cleanup_complete'] is not True or worker['wrapper_untraced'] is not True or worker['children_after'] != [] or (worker['fd_before'] != worker['fd_after']) or (worker['cleanup_error_class'] is not None):
        return False
    failed = judged['causal_violation']
    if worker['raw_function_returned'] is not (not failed):
        return False
    if worker['error_class'] != ('AssertionError' if failed else None):
        return False
    returned = final[0]['returned']
    if len(returned) != 1 or {returned[0]['function']} != names:
        return False
    row = returned[0]
    if set(row) != {'function', 'worker_pid', 'native_wait_status', 'eof', 'pidfd_owned_and_closed', 'reaped'}:
        return False
    if type(row['native_wait_status']) is not int or row['native_wait_status'] != (256 if failed else 0):
        return False
    if type(row['worker_pid']) is not int or row['worker_pid'] != worker['pid'] or any((row[key] is not True for key in ('eof', 'pidfd_owned_and_closed', 'reaped'))):
        return False
    if set(final[0]) != {'status', 'original_failure_reraised', 'controls_requested', 'returned', 'native_cleanup_complete', 'checks', 'fixture_owns_staging', 'full_installed_factory_or_P0', 'phase_ready'}:
        return False
    if type(final[0]['controls_requested']) is not int or final[0]['controls_requested'] != 1:
        return False
    return exit_code != 0 if failed else exit_code == 0
DIAG_PATHS = ('/usr/local/lib', '/run', '/usr/local/lib/trader-vps', '/run/brain', '/run/brain/calls')
DIAG_CLASSES = {'AssertionError', 'RuntimeError', 'ValueError', 'TypeError', 'AttributeError', 'OSError', 'FileNotFoundError', 'PermissionError', 'ChildProcessError', 'ProcessLookupError', 'SupervisorError', 'HeldError', 'HelperError', 'ClockProbeHeldError', 'AccountHeldError'}
DIAG_CODES = {'ACTUAL_HELPER_READY_TIMEOUT', 'ACTUAL_PEER_EXEC_POLICY_DIFFERS', 'PUBLIC_PEER_DIFFERS', 'PROCESS_PATH_CHANGED', 'ACTUAL_STOPPED_WORKER_LINEAGE_DIFFERS', 'FIXTURE_HELPER_LOG_BOUND', 'FIXTURE_HELPER_EVENT_LIMIT', 'ADVISORY_PEER_ACK_DIFFERS_FROM_NATIVE', 'FIXTURE_HELPER_PATH_CHANGED', 'FIXTURE_MEMBER_REAP_TIMEOUT', 'PRIVATE_FIXTURE_PACKET_REFUSED', 'STAGE_FILE_READ_INCOMPLETE', 'FIXED_LOADER_MISSING', 'ACTUAL_CLOCK_ENGINE_HELD', 'AUDIT_HANDLES_MISSING', 'FIXTURE_CALLS_DIRECTORY_CHANGED', 'FROZEN_KERNEL_CHANGED', 'ACTUAL_PUBLIC_CLOCK_SCHEMA', 'INDEPENDENT_NATIVE_PEER_CREDENTIALS_DIFFER', 'AUDIT_OBSERVER_NOT_TERMINAL', 'PRODUCT_REAP_NOT_ZERO', 'PRIVATE_FIXTURE_PACKET_LIMIT', 'STAGE_DIRECTORY_REMOVAL_UNCONFIRMED', 'FIXTURE_LOG_CUSTODY_CHANGED', 'PROCESS_START_CHANGED', 'PUBLIC_PEER_START_DIFFERS', 'ORIGINAL_PEER_NOT_OWNED_ALIVE', 'ORIGINAL_PEER_DIED_AT_CAUSAL_RESULT', 'UNACKNOWLEDGED_PEER_REAP', 'STAGED_FILE_NATIVE_CUSTODY_REFUSED', 'ACTUAL_SUPERVISOR_GROUP_REAP_TIMEOUT', 'LIVE_ADOPTED_ROOT_WORKER_WITH_RELEASED_GENERATION', 'ACTUAL_WORKER_STOP_TIMEOUT', 'BYTECODE_MUST_BE_DISABLED', 'FIXTURE_PEER_REAP_IDENTITY', 'PEER_NATIVE_IDENTITY_REQUIRED', 'ACTUAL_GROUP_NOT_BOUND', 'ACTUAL_STAGE_CUSTODY_RECEIPT_INCOMPLETE', 'STAGE_FD_NOT_CLOSED', 'ACTUAL_CLIENT_PROOF_MISSING', 'PEER_COMMAND_REFUSED', 'STAGED_ACTUAL_HASH_DIFFERS', 'FROZEN_IMAGE_SOURCE_CHANGED', 'STAGE_FD_CLOSURE_UNKNOWN', 'PROCESS_FD_CHANGED', 'FIXTURE_LOG_SCHEMA', 'ACTUAL_OBSERVER_TERMINAL_AUDIT_MISSING', 'FIXTURE_DIRECTORY_CUSTODY', 'NATIVE_LINUX_REQUIRED', 'AUDIT_EOF_NOT_READY', 'STAGE_DIRECTORY_CHANGED', 'STAGE_FILE_READ_CHANGED', 'FIXTURE_ADOPTED_WORKER_REAP_TIMEOUT', 'AUDIT_CREDENTIAL_FRAMING_CHANGED', 'STAGE_HASH_INPUT_STAMP_CHANGED', 'PEER_EXIT_COMMAND_REFUSED', 'STAGE_POSTUNLINK_IDENTITY_CHANGED', 'STAGE_FILE_SIZE_REFUSED', 'STAGE_POSTUNLINK_READ_REFUSED', 'ACTUAL_PUBLIC_BYTES_MISSING', 'NATIVE_FIXTURE_DEADLINE', 'STAGE_PREUNLINK_CHANGED', 'PIDFD_GENERATION_CHANGED', 'AUDIT_PRODUCT_DID_NOT_REAP', 'AUDIT_NATIVE_BIRTH_MISSING', 'AUDIT_UNKNOWN_WAIT_ERROR', 'AUDIT_EXTRA_RECORD_NOT_EOF', 'ACTUAL_HELPER_EXITED_BEFORE_READY', 'TRACE_SOURCE_CHANGED', 'PRIVATE_FIXTURE_PACKET_SCHEMA', 'ORIGINAL_PEER_DIED_BEFORE_PRODUCT_RESULT', 'ACTUAL_WORKER_FENCE_TIMEOUT', 'REAL_HELPER_BIRTH_MISSING', 'PRIVATE_FIXTURE_PACKET_SHORT', 'NATIVE_FIXTURE_TIMEOUT', 'ACTUAL_ROOT_REQUIRED', 'STAGED_DIRECTORY_NATIVE_CUSTODY_REFUSED'}
DIAG_FRAMES = {'/work/tests/unit/deploy/test_brain_clock_daemon_relay.py': [('_require', 76, 78), ('_now', 81, 82), ('_wait', 85, 88), ('_emit', 91, 93), ('_sources', 96, 108), ('_root', 111, 114), ('_load', 117, 125), ('_dispose_rights', 128, 135), ('_worker_fence', 308, 334), ('_helper_entry', 337, 347), ('_send', 350, 353), ('_receive', 356, 365), ('_peer_entry', 368, 413), ('_credentials', 483, 510), ('_full_stamp', 513, 524), ('_absent', 527, 532), ('_closed_descriptor', 535, 542), ('_held_hash', 545, 551), ('_native_clock_daemon_relay_control', 1038, 1076), ('_native_worker_birth_gap_control', 1079, 1130), ('closed', 154, 155), ('descriptors', 156, 157), ('poll', 158, 158), ('abort', 159, 159), ('__init__', 165, 170), ('closed', 172, 174), ('descriptors', 176, 178), ('_close_duplicates', 180, 186), ('abort', 188, 192), ('_eof', 194, 206), ('poll', 208, 264), ('__init__', 275, 281), ('begin_clock_observation', 283, 289), ('resolve', 291, 292), ('verify_tree', 294, 295), ('render', 297, 298), ('prepare_account', 300, 301), ('__call__', 305, 305), ('fence', 327, 332), ('__init__', 417, 418), ('wall_ns', 420, 421), ('mono_ns', 423, 424), ('capture', 435, 453), ('check', 455, 469), ('alive', 471, 472), ('kill', 474, 476), ('close', 478, 480), ('capture', 561, 581), ('close', 583, 585), ('remove', 587, 619), ('capture', 628, 645), ('close', 647, 649), ('before', 651, 657), ('removed', 659, 675), ('remove', 677, 680), ('__init__', 684, 705), ('_directory', 707, 719), ('_file', 721, 733), ('start', 735, 804), ('peer_start', 806, 835), ('read_logs', 837, 858), ('begin_helper_death', 860, 879), ('reap_helper', 881, 889), ('_close_processes', 891, 908), ('_close_peer', 910, 927), ('_close_handles', 929, 944), ('_remove_runtime', 946, 972), ('_remove_owned', 974, 989), ('close', 991, 1035)], '/work/deploy/router/supervisor.py': [('core_service', 314, 331), ('_json_object', 552, 558), ('_object', 561, 568), ('heartbeat_fresh', 571, 580), ('_child_exec', 740, 770), ('_owned_pidfd', 773, 778), ('_proc_group_read', 788, 887), ('_proc_decode_record', 890, 905), ('_proc_group_record', 908, 909), ('_proc_identity', 921, 923), ('_proc_native_fs', 926, 934), ('_proc_open_beneath', 937, 958), ('_proc_parent', 961, 972), ('_proc_namespace', 975, 986), ('_proc_mount_id', 989, 1000), ('_proc_mount_path', 1003, 1011), ('_proc_mount_options', 1014, 1043), ('_proc_complete_mount', 1046, 1091), ('_proc_not_owned', 1094, 1104), ('_proc_fixed_limit', 1107, 1127), ('_native_children', 1267, 1278), ('_require_helper_waiter', 1389, 1391), ('_record_helper_birth', 1394, 1396), ('_rollback_spawn', 1399, 1409), ('_fork_exec', 1412, 1466), ('_signal_group', 1469, 1471), ('harden_root', 1474, 1481), ('_descendants', 1484, 1502), ('_signal_descendants', 1505, 1516), ('peer_allowed', 1519, 1524), ('_helper_file_identity', 1527, 1538), ('_helper_endpoint', 1541, 1569), ('_helper_match', 1572, 1576), ('_helper_live', 1579, 1584), ('_close_child_channels', 1637, 1642), ('_brain_ssh_shape', 1645, 1654), ('_brain_helper_shape', 1657, 1676), ('_brain_attestd_shape', 1679, 1702), ('_brain_listener_shape', 1705, 1731), ('_brain_runner_shape', 1734, 1768), ('_brain_role_shape', 1771, 1786), ('take_root_key', 2858, 2861), ('wall_ns', 149, 149), ('mono_ns', 150, 150), ('wall_ns', 156, 158), ('mono_ns', 160, 162), ('exited', 182, 197), ('ready', 212, 236), ('__post_init__', 250, 274), ('environment', 276, 283), ('command', 285, 311), ('__init__', 337, 342), ('take_fifo', 344, 361), ('pipe', 363, 381), ('patterns', 383, 412), ('byte_patterns', 414, 425), ('close', 427, 430), ('__repr__', 432, 433), ('__init__', 439, 452), ('check', 454, 464), ('target', 466, 480), ('read', 482, 510), ('write', 512, 546), ('close', 548, 549), ('__init__', 586, 596), ('clean', 598, 603), ('mask_chunk', 605, 617), ('_rotate', 619, 629), ('emit', 631, 667), ('close', 669, 671), ('__post_init__', 699, 714), ('start', 724, 726), ('accept', 728, 735), ('check', 737, 737), ('__init__', 1133, 1151), ('close', 1153, 1156), ('_root', 1158, 1165), ('_read', 1167, 1208), ('_self', 1210, 1217), ('check', 1219, 1228), ('children', 1230, 1264), ('birth', 1293, 1298), ('bind', 1300, 1308), ('observe_terminal', 1310, 1330), ('kill', 1332, 1343), ('capture', 1345, 1368), ('consumed', 1370, 1378), ('close', 1380, 1386), ('poll', 1596, 1627), ('close', 1629, 1634), ('__init__', 1821, 1909), ('_start_helper', 1911, 1924), ('start', 1926, 1961), ('_helper_consumers', 1963, 1966), ('_generation', 1968, 1981), ('_installation_retry', 1983, 1987), ('_installation_invalidate', 1989, 1996), ('_installation_cancel', 1998, 2018), ('_installation_capture', 2020, 2044), ('_installation_begin', 2046, 2077), ('_installation_check', 2079, 2089), ('_installation_finish', 2091, 2135), ('_installation_drain', 2137, 2153), ('_installation_poll', 2155, 2177), ('_installation_due', 2179, 2198), ('_installation_tick', 2200, 2227), ('_require_installation', 2229, 2250), ('_helper_deadline', 2252, 2255), ('_invalidate_helper', 2257, 2273), ('_helper_tick', 2275, 2301), ('_helper_allows', 2303, 2341), ('_require_helper_generation', 2343, 2345), ('_start_tick', 2347, 2363), ('listen', 2365, 2392), ('status', 2394, 2408), ('_terminate', 2410, 2414), ('request_restart', 2416, 2426), ('stop', 2428, 2438), ('_stop_tick', 2440, 2455), ('_consume_child', 2457, 2482), ('_reap_known_children', 2484, 2501), ('_reap_helper_group', 2503, 2538), ('_reap', 2540, 2568), ('_exited', 2570, 2588), ('_close_log', 2590, 2596), ('_feed_log', 2598, 2614), ('_drain', 2616, 2626), ('_control_request', 2628, 2654), ('_watchdog', 2656, 2670), ('tick', 2672, 2699), ('_owns_helper_group', 2701, 2702), ('_abort_helper_group', 2704, 2725), ('_abort', 2727, 2758), ('_state_owner', 2760, 2771), ('_require_directory_custody', 2773, 2778), ('serve', 2780, 2822), ('_close_finished_resources', 2824, 2827), ('_on_signal', 2829, 2831), ('close', 2833, 2855)]}

def diagnostic_paths() -> list[dict[str, object]]:
    result: list[dict[str, object]] = []
    for name in DIAG_PATHS:
        path = Path(name)
        try:
            info = path.lstat()
        except FileNotFoundError:
            row: dict[str, object] = {'path': name, 'state': 'ABSENT', 'stamp': None}
        except OSError:
            row = {'path': name, 'state': 'UNKNOWN', 'stamp': None}
        else:
            stamp = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
            row = {'path': name, 'state': 'DIRECTORY' if stat.S_ISDIR(info.st_mode) else 'OTHER', 'stamp': stamp}
        result.append(row)
    return result

def diagnostic_chain(error: BaseException) -> dict[str, object]:
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    relation = 'RAISED'
    current: BaseException | None = error
    while current is not None and len(chain) < 4 and (id(current) not in seen):
        seen.add(id(current))
        name = type(current).__name__
        reason = 'UNKNOWN'
        if isinstance(current, AssertionError) and len(current.args) == 1:
            value = current.args[0]
            if type(value) is str and value in DIAG_CODES:
                reason = value
        frames: list[dict[str, object]] = []
        omitted = 0
        scanned = 0
        traceback = current.__traceback__
        while traceback is not None and scanned < 64:
            code = traceback.tb_frame.f_code
            filename, function, line = (code.co_filename, code.co_name, traceback.tb_lineno)
            allowed = any((function == known and first <= line <= last for known, first, last in DIAG_FRAMES.get(filename, [])))
            if allowed and len(frames) < 8:
                frames.append({'path': filename, 'function': function, 'line': line})
            else:
                omitted += 1
            traceback = traceback.tb_next
            scanned += 1
        chain.append({'relation': relation, 'class': name if name in DIAG_CLASSES else 'UNKNOWN', 'reason_code': reason, 'frames': frames, 'omitted_frames': omitted, 'frames_truncated': traceback is not None})
        if current.__cause__ is not None:
            relation, current = ('CAUSE', current.__cause__)
        else:
            relation, current = ('CONTEXT', current.__context__)
    return {'chain': chain, 'chain_truncated': current is not None}

def diagnostic_judge(value: object) -> bool:
    """Pure DATA validation; never upgrades native RED or failed cleanup."""
    try:
        if type(value) is not dict:
            return False
        row = cast('dict[str, object]', value)
        if set(row) != {'status', 'function', 'failure', 'paths_before', 'paths_after', 'source_unchanged', 'diagnostic_only', 'qualified', 'packet_predicates'}:
            return False
        if row['status'] != 'CLOCK_EARLY_FAILURE_DIAGNOSTIC' or row['function'] != '_native_clock_daemon_relay_control':
            return False
        if row['source_unchanged'] is not True or row['diagnostic_only'] is not True or row['qualified'] is not False:
            return False
        for key in ('paths_before', 'paths_after'):
            paths = row[key]
            if type(paths) is not list or len(paths) != len(DIAG_PATHS):
                return False
            for path, expected in zip(cast('list[dict[str, object]]', paths), DIAG_PATHS, strict=True):
                if type(path) is not dict or set(path) != {'path', 'state', 'stamp'} or path['path'] != expected:
                    return False
                if path['state'] not in {'ABSENT', 'DIRECTORY', 'OTHER', 'UNKNOWN'}:
                    return False
                if path['state'] in {'ABSENT', 'UNKNOWN'}:
                    if path['stamp'] is not None:
                        return False
                else:
                    stamp = path['stamp']
                    if type(stamp) is not list or len(stamp) != 9 or any((type(n) is not int for n in stamp)):
                        return False
                    if path['state'] == 'DIRECTORY' and (not stat.S_ISDIR(stamp[2])):
                        return False
        failure = row['failure']
        if type(failure) is not dict or set(failure) != {'chain', 'chain_truncated'}:
            return False
        if type(failure['chain_truncated']) is not bool or type(failure['chain']) is not list or (not 1 <= len(failure['chain']) <= 4):
            return False
        for index, entry in enumerate(failure['chain']):
            if type(entry) is not dict or set(entry) != {'relation', 'class', 'reason_code', 'frames', 'omitted_frames', 'frames_truncated'}:
                return False
            if entry['relation'] not in ({'RAISED'} if index == 0 else {'CAUSE', 'CONTEXT'}):
                return False
            if entry['class'] not in DIAG_CLASSES | {'UNKNOWN'} or entry['reason_code'] not in DIAG_CODES | {'UNKNOWN'}:
                return False
            if type(entry['omitted_frames']) is not int or entry['omitted_frames'] < 0 or type(entry['frames_truncated']) is not bool:
                return False
            if type(entry['frames']) is not list or len(entry['frames']) > 8:
                return False
            for frame in entry['frames']:
                if type(frame) is not dict or set(frame) != {'path', 'function', 'line'} or type(frame['line']) is not int:
                    return False
                if not any((frame['function'] == name and first <= frame['line'] <= last for name, first, last in DIAG_FRAMES.get(frame['path'], []))):
                    return False
        if not packet_predicate_judge(row['packet_predicates']):
            return False
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
_PACKET_SOURCE = '/work/tests/unit/deploy/test_brain_clock_daemon_relay.py'
_PACKET_SOURCE_SHA = 'e58587f04642c587658b7df518b1476846d7a3559a463f62fd185a117b6e681e'
_PACKET_CAP = 8192
_PACKET_FIELDS = {'ancillary_empty', 'payload_empty', 'payload_within_cap', 'flags_zero', 'flags_only_cmsg_cloexec', 'msg_trunc', 'msg_ctrunc', 'unknown_flag_bits'}

def packet_predicates(error: BaseException, namespace: dict[str, object]) -> dict[str, object]:
    """Read only raw/rights/flags from one source-pinned failing receive frame."""
    unavailable: dict[str, object] = {'state': 'UNAVAILABLE', 'predicates': None}
    try:
        target = namespace.get('_receive')
        if type(error) is not AssertionError or type(target) is not FunctionType:
            return unavailable
        receive = target
        code = receive.__code__
        if code.co_filename != _PACKET_SOURCE or code.co_firstlineno != 356 or type(namespace.get('_CAP')) is not int or (namespace['_CAP'] != _PACKET_CAP) or (hashlib.sha256(Path(_PACKET_SOURCE).read_bytes()).hexdigest() != _PACKET_SOURCE_SHA):
            return unavailable
        matching: TracebackType | None = None
        matches = 0
        scanned = 0
        traceback = error.__traceback__
        while traceback is not None and scanned < 64:
            if traceback.tb_frame.f_code is code:
                matches += 1
                if traceback.tb_lineno != 362:
                    return unavailable
                matching = traceback
            traceback = traceback.tb_next
            scanned += 1
        if traceback is not None or matches != 1 or matching is None:
            return unavailable
        local = matching.tb_frame.f_locals
        raw = local.get('raw')
        rights = local.get('rights')
        flags = local.get('flags')
        if type(raw) is not bytes or type(rights) is not list or type(flags) is not int:
            return unavailable
        raw_value = raw
        rights_value = cast('list[object]', rights)
        flags_value = flags
        if not 0 <= flags_value <= 4294967295:
            return unavailable
        cmsg = int(socket.MSG_CMSG_CLOEXEC)
        trunc = int(socket.MSG_TRUNC)
        ctrunc = int(socket.MSG_CTRUNC)
        return {'state': 'OBSERVED', 'predicates': {'ancillary_empty': not rights_value, 'payload_empty': not raw_value, 'payload_within_cap': len(raw_value) <= _PACKET_CAP, 'flags_zero': flags_value == 0, 'flags_only_cmsg_cloexec': flags_value == cmsg, 'msg_trunc': bool(flags_value & trunc), 'msg_ctrunc': bool(flags_value & ctrunc), 'unknown_flag_bits': bool(flags_value & ~(cmsg | trunc | ctrunc))}}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return unavailable

def packet_predicate_judge(value: object) -> bool:
    """Closed DATA schema only; no peer identity, success or native acceptance."""
    if type(value) is not dict:
        return False
    row = cast('dict[str, object]', value)
    if set(row) != {'state', 'predicates'}:
        return False
    if row['state'] == 'UNAVAILABLE':
        return row['predicates'] is None
    if row['state'] != 'OBSERVED' or type(row['predicates']) is not dict:
        return False
    predicates = cast('dict[str, object]', row['predicates'])
    return set(predicates) == _PACKET_FIELDS and all((type(value) is bool for value in predicates.values()))
if __name__ == '__main__':
    raise SystemExit(main())
