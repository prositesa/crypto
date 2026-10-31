"""UNBOUND new native Root clock runner; ROOT alone may execute bound copy."""

from __future__ import annotations
import re
import secrets
import errno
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

assert sys.flags.isolated == 1 and sys.dont_write_bytecode, (
    "HOST_MUST_INVOKE_I_B_BEFORE_SOURCE_IMPORT"
)
BINDING = {'format': 'p6.ir26.root-cancel.bound.v1', 'frozen': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p6-root-cancel-client-current1', 'head': '0cbcae69363adec935059ffee046919a432e2cda', 'archive_sha256': '0832cbb1e585a0b515d3952f8ea60db04724cfbca04915a3bdb36815e71c17d3', 'manifest_sha256': '2a0bb85cd27a586310ac0666676dd2f5d15a4278f3e324a9357c30360232b508', 'file_count': 2185, 'native_ast': {'tests/unit/deploy/test_brain_status_cancel_native.py::_native_status_cancel_retention_control': 'd527ee4b17952ea9a7b35e754524454a123d733a03ffbce61c2caf2fd6ac9ff8'}, 'critical_pins': {'deploy/router/brain_account_homes.py': 'b938d579fb98217e09aac7b5eaa248defdd23a5264540d3313a940333717d959', 'deploy/router/brain_clock_probe.py': '259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3', 'deploy/router/brain_root_policy.py': '0dd54309e51bdfd27ede5d20f600a01b2742cadfce9c01db414b67780905bc31', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'deploy/router/brain_spawn_helper.py': 'cd242f9f440fe1fe2b8180d9e747e22d15d9c49df0dbf30271a1fc8c662621fc', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', 'deploy/router/supervisor.py': 'e9aa036273214a4932883cea8b8300589e45e9ab1b922c58ef611241e8b65594', 'deploy/router/supervisor_image.py': '76f81778225865f1ac3a1333518af6e2f06d957e8ea1de70f54c949ba07a551b', 'scripts/linux-runner.Dockerfile': '23fd6428b283d635ec0d2557a2231a0419b03d392de72be14613f2bec2161edf', 'scripts/linux_gate.py': '178b6c94c525a5b996c9fa0c0a6440eafa49ffa9ffb518865175609aed5e8107', 'src/trader/agent/brain/runtime.py': '02cd62747742cb395bc1722f162ff2147e0f9f10017c035d2d260a594e2e9a15', 'src/trader_safebox/attestd/helper_client.py': '8a515c868fc809962c1f5bf83ec0f8d798e01bb6487b55a25b3586cd639f7f8e', 'src/trader_safebox/attestd/status_execution.py': 'ed88e89dad890f3dae78ef31ca3321ed9e5c095c3a7174f79624bb0f883ac5ed', 'src/trader_safebox/attestd/transport_policy.py': '6569689054621ee8e5e4731a2253fb6b287de89645b69295f2763c17338a8d15', 'tests/unit/deploy/test_brain_clock_daemon_relay.py': 'aca9af0d5eda204bb87674dc92bfa11e11df75628e121ddccb0fb471897d3d1f', 'tests/unit/deploy/test_brain_clock_observer.py': '6dbc0da70b827a0c01b5f424805212c41f979636e96fa56899aac52429b27519', 'tests/unit/deploy/test_brain_clock_observer_lifecycle.py': '03f419044b2f2327a91a1507bfc4f97b4b07cda840ef3c3bfc6dc02da0e46ebf', 'tests/unit/deploy/test_brain_clock_proc_identity.py': 'a0947eae603b3101ef3cff8250281eb9efd21a10c57b888cf7814ea339cc4972', 'tests/unit/deploy/test_brain_spawn_helper.py': '062e00ef50638895e3b5eabb614a2efdd88ab9ce48c059af73f9dfcd355eb4d3', 'tests/unit/deploy/test_brain_status_cancel_native.py': '4ce2f43ac7946d68fd7b62b518bb86b783687be1c004ceebc29803ea163647f9', 'tests/unit/deploy/test_image_context.py': 'a31d644bbfb920dae27b34682b6215cff9158a0181c1f41efce2f129e2e17602', 'tests/unit/deploy/test_brain_terminal_control.py': 'b6da71b6f93e764af0ff9eac8b1d3bbd46d77f91ad0c70a80c2b724941e889e0'}, 'stage_hashes': {'/usr/local/lib/trader-vps/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f', '/usr/local/lib/trader-vps/brain_clock_probe.py': '259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3', '/usr/local/lib/trader-vps/brain_account_homes.py': 'b938d579fb98217e09aac7b5eaa248defdd23a5264540d3313a940333717d959', '/usr/local/lib/trader-vps/brain_root_policy.py': '0dd54309e51bdfd27ede5d20f600a01b2742cadfce9c01db414b67780905bc31', '/usr/local/lib/trader-vps/brain_spawn_helper.py': 'cd242f9f440fe1fe2b8180d9e747e22d15d9c49df0dbf30271a1fc8c662621fc', '/run/brain/runtime-policy.json': '4af79eceb5b1912a04237821a4eac9004d5d3eae5f73b8ca3cafaafa306cf739'}, 'control_kind': 'paired-ir26'}
CONTAINER_DRIVER = '"""UNBOUND CLOCK primitive Root driver. ROOT only, no daemon/P0 acceptance."""\n\nfrom __future__ import annotations\nimport stat\nimport errno\nimport hashlib\nimport json\nimport os\nimport runpy\nimport select\nimport signal\nimport sys\nimport time\nfrom pathlib import Path\n\nBINDING = {\'format\': \'p6.ir26.root-cancel.bound.v1\', \'frozen\': \'C:\\\\Users\\\\NSDAA\\\\CRYPTO\\\\.cache\\\\p6-root-cancel-client-current1\', \'head\': \'0cbcae69363adec935059ffee046919a432e2cda\', \'archive_sha256\': \'0832cbb1e585a0b515d3952f8ea60db04724cfbca04915a3bdb36815e71c17d3\', \'manifest_sha256\': \'2a0bb85cd27a586310ac0666676dd2f5d15a4278f3e324a9357c30360232b508\', \'file_count\': 2185, \'native_ast\': {\'tests/unit/deploy/test_brain_status_cancel_native.py::_native_status_cancel_retention_control\': \'d527ee4b17952ea9a7b35e754524454a123d733a03ffbce61c2caf2fd6ac9ff8\'}, \'critical_pins\': {\'deploy/router/brain_account_homes.py\': \'b938d579fb98217e09aac7b5eaa248defdd23a5264540d3313a940333717d959\', \'deploy/router/brain_clock_probe.py\': \'259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3\', \'deploy/router/brain_root_policy.py\': \'0dd54309e51bdfd27ede5d20f600a01b2742cadfce9c01db414b67780905bc31\', \'deploy/router/brain_runtime_policy.py\': \'965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59\', \'deploy/router/brain_spawn_helper.py\': \'cd242f9f440fe1fe2b8180d9e747e22d15d9c49df0dbf30271a1fc8c662621fc\', \'deploy/router/brain_startup_coordinator.py\': \'1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f\', \'deploy/router/supervisor.py\': \'e9aa036273214a4932883cea8b8300589e45e9ab1b922c58ef611241e8b65594\', \'deploy/router/supervisor_image.py\': \'76f81778225865f1ac3a1333518af6e2f06d957e8ea1de70f54c949ba07a551b\', \'scripts/linux-runner.Dockerfile\': \'23fd6428b283d635ec0d2557a2231a0419b03d392de72be14613f2bec2161edf\', \'scripts/linux_gate.py\': \'178b6c94c525a5b996c9fa0c0a6440eafa49ffa9ffb518865175609aed5e8107\', \'src/trader/agent/brain/runtime.py\': \'02cd62747742cb395bc1722f162ff2147e0f9f10017c035d2d260a594e2e9a15\', \'src/trader_safebox/attestd/helper_client.py\': \'8a515c868fc809962c1f5bf83ec0f8d798e01bb6487b55a25b3586cd639f7f8e\', \'src/trader_safebox/attestd/status_execution.py\': \'ed88e89dad890f3dae78ef31ca3321ed9e5c095c3a7174f79624bb0f883ac5ed\', \'src/trader_safebox/attestd/transport_policy.py\': \'6569689054621ee8e5e4731a2253fb6b287de89645b69295f2763c17338a8d15\', \'tests/unit/deploy/test_brain_clock_daemon_relay.py\': \'aca9af0d5eda204bb87674dc92bfa11e11df75628e121ddccb0fb471897d3d1f\', \'tests/unit/deploy/test_brain_clock_observer.py\': \'6dbc0da70b827a0c01b5f424805212c41f979636e96fa56899aac52429b27519\', \'tests/unit/deploy/test_brain_clock_observer_lifecycle.py\': \'03f419044b2f2327a91a1507bfc4f97b4b07cda840ef3c3bfc6dc02da0e46ebf\', \'tests/unit/deploy/test_brain_clock_proc_identity.py\': \'a0947eae603b3101ef3cff8250281eb9efd21a10c57b888cf7814ea339cc4972\', \'tests/unit/deploy/test_brain_spawn_helper.py\': \'062e00ef50638895e3b5eabb614a2efdd88ab9ce48c059af73f9dfcd355eb4d3\', \'tests/unit/deploy/test_brain_status_cancel_native.py\': \'4ce2f43ac7946d68fd7b62b518bb86b783687be1c004ceebc29803ea163647f9\', \'tests/unit/deploy/test_image_context.py\': \'a31d644bbfb920dae27b34682b6215cff9158a0181c1f41efce2f129e2e17602\', \'tests/unit/deploy/test_brain_terminal_control.py\': \'b6da71b6f93e764af0ff9eac8b1d3bbd46d77f91ad0c70a80c2b724941e889e0\'}, \'stage_hashes\': {\'/usr/local/lib/trader-vps/brain_startup_coordinator.py\': \'1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f\', \'/usr/local/lib/trader-vps/brain_clock_probe.py\': \'259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3\', \'/usr/local/lib/trader-vps/brain_account_homes.py\': \'b938d579fb98217e09aac7b5eaa248defdd23a5264540d3313a940333717d959\', \'/usr/local/lib/trader-vps/brain_root_policy.py\': \'0dd54309e51bdfd27ede5d20f600a01b2742cadfce9c01db414b67780905bc31\', \'/usr/local/lib/trader-vps/brain_spawn_helper.py\': \'cd242f9f440fe1fe2b8180d9e747e22d15d9c49df0dbf30271a1fc8c662621fc\', \'/run/brain/runtime-policy.json\': \'4af79eceb5b1912a04237821a4eac9004d5d3eae5f73b8ca3cafaafa306cf739\'}, \'control_kind\': \'paired-ir26\'}\nWORK = Path("/work")\nMANIFEST = Path("/root-clock-frozen-manifest.json")\nSTAGED = Path("/usr/local/lib/trader-vps/brain_startup_coordinator.py")\nFILES = None\nCONTROLS = [\n    (\n        "tests/unit/deploy/test_brain_status_cancel_native.py",\n        "_native_status_cancel_retention_control",\n    )\n]\n\n\ndef digest(path):\n    return hashlib.sha256(path.read_bytes()).hexdigest()\n\n\ndef root_identity():\n    raw = Path("/proc/self/status").read_bytes()\n    assert len(raw) <= 65536\n    fields = {\n        line.split(":", 1)[0]: line.split(":", 1)[1].strip()\n        for line in raw.decode("ascii").splitlines()\n        if ":" in line\n    }\n    assert os.getresuid() == os.getresgid() == (0, 0, 0)\n    assert fields["CapEff"] == fields["CapBnd"] == "00000000a80425fb"\n    return {\n        "pid": os.getpid(),\n        "uid": list(os.getresuid()),\n        "gid": list(os.getresgid()),\n        "cap_eff": fields["CapEff"],\n        "cap_bnd": fields["CapBnd"],\n    }\n\n\ndef children():\n    raw = Path(f"/proc/self/task/{os.getpid()}/children").read_bytes()\n    assert len(raw) <= 4096\n    return [int(value) for value in raw.split()]\n\n\ndef no_waitable_children():\n    try:\n        os.waitpid(-1, os.WNOHANG)\n    except ChildProcessError:\n        return\n    raise AssertionError("OWNED_CHILD_REMAINS")\n\n\ndef descriptors():\n    result = {}\n    vanished = []\n    names = os.listdir("/proc/self/fd")\n    assert len(names) <= 1024\n    for name in names:\n        assert name.isascii() and name.isdecimal()\n        descriptor = int(name)\n        try:\n            info = os.fstat(descriptor)\n        except OSError as error:\n            assert error.errno == errno.EBADF\n            vanished.append(descriptor)\n        else:\n            result[name] = [\n                info.st_dev,\n                info.st_ino,\n                info.st_mode,\n                info.st_uid,\n                info.st_gid,\n                info.st_nlink,\n                info.st_rdev,\n            ]\n    assert len(vanished) <= 1\n    return result\n\n\ndef file_stamp(info):\n    return [\n        info.st_dev,\n        info.st_ino,\n        info.st_mode,\n        info.st_uid,\n        info.st_gid,\n        info.st_nlink,\n        info.st_size,\n        info.st_mtime_ns,\n        info.st_ctime_ns,\n    ]\n\n\ndef _private_rootfs_view(path):\n    descriptor = os.open("/proc/self/mountinfo", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    chunks = []\n    total = 0\n    try:\n        while True:\n            data = os.read(descriptor, 16384)\n            if not data:\n                break\n            total += len(data)\n            assert total <= 524288\n            chunks.append(data)\n    finally:\n        os.close(descriptor)\n    raw = b"".join(chunks)\n    lines = raw.decode("utf-8").splitlines()\n    assert len(lines) <= 4096\n    wanted = str(path)\n    candidates = []\n    roots = []\n    for line in lines:\n        fields = line.split()\n        assert len(fields) >= 10 and "-" in fields\n        separator = fields.index("-")\n        assert separator >= 6 and len(fields) >= separator + 4\n        point = fields[4]\n        if not (point == "/" or wanted == point or wanted.startswith(point.rstrip("/") + "/")):\n            continue\n        assert (\n            fields[0].isascii()\n            and fields[0].isdecimal()\n            and fields[1].isascii()\n            and fields[1].isdecimal()\n        )\n        assert len(fields[0]) <= 12 and len(fields[1]) <= 12 and (len(fields[2]) <= 32)\n        assert point == "/"\n        filesystem = fields[separator + 1]\n        assert (\n            0 < len(filesystem) <= 64\n            and filesystem.isascii()\n            and all((value.isalnum() or value in "._-" for value in filesystem))\n        )\n        assert fields[3].startswith("/")\n        options = fields[5].split(",")\n        assert "rw" in options and "ro" not in options\n        record = {\n            "mount_id": int(fields[0]),\n            "parent_id": int(fields[1]),\n            "device": fields[2],\n            "root_path_sha256": hashlib.sha256(fields[3].encode("utf-8")).hexdigest(),\n            "mountpoint": "/",\n            "filesystem": filesystem,\n            "writable": True,\n        }\n        candidates.append(record)\n        if point == "/":\n            roots.append(record)\n    assert len(roots) == len(candidates) == 1 and roots[0] == candidates[0]\n    root_stat = Path("/").lstat()\n    path_stat = path.lstat()\n    root_device = str(os.major(root_stat.st_dev)) + ":" + str(os.minor(root_stat.st_dev))\n    assert roots[0]["device"] == root_device and path_stat.st_dev == root_stat.st_dev\n    return {\n        "root_mount": roots[0],\n        "cover_mount": candidates[0],\n        "root_st_dev": root_stat.st_dev,\n        "path_st_dev": path_stat.st_dev,\n        "same_root_mount": True,\n        "raw_mountinfo_sha256": hashlib.sha256(raw).hexdigest(),\n    }\n\n\ndef inventory(base):\n    values = {}\n    for path in base.rglob("*"):\n        info = path.lstat()\n        assert not path.is_symlink()\n        assert stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)\n        if stat.S_ISREG(info.st_mode):\n            relative = path.relative_to(base).as_posix()\n            values[relative] = digest(path)\n        assert len(values) <= 10000\n    return values\n\n\ndef processes():\n    found = {}\n    for path in Path("/proc").iterdir():\n        if not path.name.isdecimal():\n            continue\n        try:\n            raw = (path / "stat").read_bytes()\n        except FileNotFoundError:\n            continue\n        assert len(raw) <= 65536\n        found[path.name] = int(raw.rsplit(b") ", 1)[1].split()[19])\n        assert len(found) <= 4096\n    return found\n\n\ndef directory_stamp(info):\n    return [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]\n\n\ndef stage_coordinator():\n    assert not STAGED.exists() and (not STAGED.is_symlink())\n    made = []\n    parent = Path("/")\n    for name in STAGED.parent.parts[1:]:\n        parent = parent / name\n        try:\n            before = parent.lstat()\n        except FileNotFoundError:\n            parent.mkdir(mode=493)\n            before = parent.lstat()\n            made.append((parent, directory_stamp(before)))\n        assert stat.S_ISDIR(before.st_mode) and before.st_uid == before.st_gid == 0\n        assert not before.st_mode & 18\n    source = WORK / "deploy/router/brain_startup_coordinator.py"\n    raw = source.read_bytes()\n    assert (\n        hashlib.sha256(raw).hexdigest()\n        == BINDING["critical_pins"]["deploy/router/brain_startup_coordinator.py"]\n    )\n    writer = os.open(\n        STAGED, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 384\n    )\n    try:\n        os.fchmod(writer, 420)\n        offset = 0\n        while offset < len(raw):\n            offset += os.write(writer, raw[offset:])\n        os.fsync(writer)\n        info = os.fstat(writer)\n        assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 420\n        assert info.st_uid == info.st_gid == 0 and info.st_nlink == 1\n        assert info.st_dev == Path("/").lstat().st_dev\n    finally:\n        os.close(writer)\n    descriptor = os.open(STAGED, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    expected = file_stamp(os.fstat(descriptor))\n    assert file_stamp(STAGED.lstat()) == expected\n    assert digest(STAGED) == hashlib.sha256(raw).hexdigest()\n    directory = os.open(STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    try:\n        os.fsync(directory)\n    finally:\n        os.close(directory)\n    return (descriptor, expected, made)\n\n\ndef stage_check(held):\n    descriptor, expected, made = held\n    assert file_stamp(os.fstat(descriptor)) == file_stamp(STAGED.lstat()) == expected\n    assert digest(STAGED) == BINDING["critical_pins"]["deploy/router/brain_startup_coordinator.py"]\n    for parent in [Path("/"), *reversed(STAGED.parent.parents), STAGED.parent]:\n        info = parent.lstat()\n        assert stat.S_ISDIR(info.st_mode) and info.st_uid == info.st_gid == 0\n        assert not info.st_mode & 18\n    for path, stamp in made:\n        assert directory_stamp(path.lstat()) == stamp\n    return {\n        "path": str(STAGED),\n        "stamp": expected,\n        "sha256": digest(STAGED),\n        "linux_native_rootfs": True,\n        "read_only_held_descriptor": True,\n        "filesystem_readonly": False,\n    }\n\n\ndef stage_remove(held):\n    descriptor, expected, made = held\n    try:\n        stage_check(held)\n        STAGED.unlink()\n        after = os.fstat(descriptor)\n        assert after.st_nlink == 0\n        assert file_stamp(after)[:5] == expected[:5]\n        assert after.st_size == expected[6] and after.st_mtime_ns == expected[7]\n        post_identity = file_stamp(after)\n        data = os.pread(descriptor, expected[6] + 1, 0)\n        assert len(data) == expected[6]\n        assert (\n            hashlib.sha256(data).hexdigest()\n            == BINDING["critical_pins"]["deploy/router/brain_startup_coordinator.py"]\n        )\n        assert file_stamp(os.fstat(descriptor)) == post_identity\n        assert not STAGED.exists() and (not STAGED.is_symlink())\n        directory = os.open(\n            STAGED.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC\n        )\n        try:\n            os.fsync(directory)\n        finally:\n            os.close(directory)\n    finally:\n        os.close(descriptor)\n    for path, stamp in reversed(made):\n        assert directory_stamp(path.lstat()) == stamp\n        path.rmdir()\n        assert not path.exists()\n    return True\n\n\ndef loaded_sources():\n    found = {}\n    for module in tuple(sys.modules.values()):\n        name = getattr(module, "__file__", None)\n        if type(name) is not str:\n            continue\n        if name.startswith("/src/"):\n            raise AssertionError("SOURCE_BIND_IMPORT_REFUSED")\n        if name.startswith("/work/"):\n            relative = Path(name).relative_to(WORK).as_posix()\n            assert relative in FILES and digest(Path(name)) == FILES[relative]\n            found[relative] = digest(Path(name))\n        if name == str(STAGED):\n            assert not STAGED.exists() and (not STAGED.is_symlink())\n            found["FIXED_ROOT_COORDINATOR_REMOVED"] = True\n    return found\n\n\ndef worker(path, function, close_fd):\n    os.setsid()\n    if close_fd >= 0:\n        os.close(close_fd)\n    assert sys.dont_write_bytecode and os.getpid() == os.getpgrp() == os.getsid(0)\n    assert sys.gettrace() is None and sys.getprofile() is None\n    namespace = runpy.run_path(str(WORK / path), run_name="clock_root_relay")\n    control = namespace[function]\n    assert control.__code__.co_filename == str(WORK / path)\n    before = descriptors()\n    root = root_identity()\n    assert children() == []\n    failure = None\n    cleanup_error = None\n    complete = False\n    modules = {}\n    try:\n        control()\n    except BaseException as error:\n        failure = error\n    try:\n        assert children() == []\n        no_waitable_children()\n        after = descriptors()\n        assert after == before\n        assert root_identity() == root\n        assert sys.gettrace() is None and sys.getprofile() is None\n        modules = loaded_sources()\n        assert path not in modules or modules[path] == FILES[path]\n        complete = True\n    except BaseException as error:\n        cleanup_error = error\n        after = descriptors()\n    print(\n        json.dumps(\n            {\n                "status": "CLOCK_PRIMITIVE_WORKER_FINAL",\n                "function": function,\n                "pid": os.getpid(),\n                "session": os.getsid(0),\n                "raw_function_returned": failure is None,\n                "error_class": None if failure is None else type(failure).__name__,\n                "cleanup_error_class": None\n                if cleanup_error is None\n                else type(cleanup_error).__name__,\n                "fd_before": before,\n                "fd_after": after,\n                "children_after": children(),\n                "root": root,\n                "loaded_sources": modules,\n                "cleanup_complete": complete,\n                "wrapper_untraced": sys.gettrace() is None and sys.getprofile() is None,\n            }\n        ),\n        flush=True,\n    )\n    if failure is not None:\n        raise failure\n    if cleanup_error is not None:\n        raise cleanup_error\n\n\ndef run_control(path, function, stage_fd):\n    read_fd, write_fd = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)\n    pid = os.fork()\n    if pid == 0:\n        try:\n            os.close(read_fd)\n            os.set_blocking(write_fd, True)\n            os.dup2(write_fd, 1)\n            os.dup2(write_fd, 2)\n            os.close(write_fd)\n            worker(path, function, stage_fd)\n        except BaseException as error:\n            print(\n                json.dumps(\n                    {\n                        "status": "CLOCK_PRIMITIVE_WORKER_ERROR",\n                        "function": function,\n                        "error_class": type(error).__name__,\n                    }\n                ),\n                flush=True,\n            )\n            os._exit(1)\n        os._exit(0)\n    os.close(write_fd)\n    pidfd = os.pidfd_open(pid)\n    raw = bytearray()\n    eof = False\n    status = None\n    deadline = time.monotonic() + 45\n    try:\n        while not eof or os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:\n            if time.monotonic() >= deadline:\n                signal.pidfd_send_signal(pidfd, signal.SIGKILL)\n                raise RuntimeError("CLOCK_PRIMITIVE_WORKER_TIMEOUT")\n            if not eof and select.select([read_fd], [], [], 0.01)[0]:\n                part = os.read(read_fd, 8192)\n                if not part:\n                    eof = True\n                raw.extend(part)\n                assert len(raw) <= 131072\n            elif eof:\n                select.select([], [], [], 0.001)\n        actual, status = os.waitpid(pid, 0)\n        assert actual == pid\n    finally:\n        if status is None:\n            try:\n                signal.pidfd_send_signal(pidfd, signal.SIGKILL)\n            except ProcessLookupError:\n                pass\n            limit = time.monotonic() + 5\n            while os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:\n                assert time.monotonic() < limit\n                select.select([], [], [], 0.001)\n            os.waitpid(pid, 0)\n        os.close(pidfd)\n        os.close(read_fd)\n    text = raw.decode("utf-8", errors="strict")\n    rows = [json.loads(line) for line in text.splitlines()]\n    assert all((type(row) is dict for row in rows))\n    finals = [row for row in rows if row.get("status") == "CLOCK_PRIMITIVE_WORKER_FINAL"]\n    for row in rows:\n        print(json.dumps(row), flush=True)\n    assert status in (0, 256) and eof and (len(finals) == 1)\n    assert finals[0]["pid"] == finals[0]["session"] == pid\n    assert finals[0]["function"] == function and finals[0]["cleanup_complete"]\n    assert finals[0]["raw_function_returned"] is (status == 0)\n    assert finals[0]["wrapper_untraced"] is True\n    assert finals[0]["cleanup_error_class"] is None\n    return {\n        "function": function,\n        "worker_pid": pid,\n        "native_wait_status": status,\n        "eof": eof,\n        "pidfd_owned_and_closed": True,\n        "reaped": True,\n    }\n\n\ndef closed_hook(_kind, error, _traceback):\n    print(\n        json.dumps(\n            {\n                "status": "CLOCK_DRIVER_EXCEPTION",\n                "exception_class": type(error).__name__,\n                "qualified": False,\n                "phase_ready": False,\n            }\n        ),\n        flush=True,\n    )\n\n\ndef main():\n    global FILES\n    sys.excepthook = closed_hook\n    assert sys.dont_write_bytecode\n    assert type(BINDING) is dict and BINDING["format"] == "p6.ir26.root-cancel.bound.v1"\n    assert sys.argv[1:] == [\n        BINDING["manifest_sha256"],\n        BINDING["head"],\n        BINDING["archive_sha256"],\n        str(BINDING["file_count"]),\n    ]\n    assert sys.version.split()[0] == "3.14.8" and os.uname().machine == "x86_64"\n    assert Path.cwd() == WORK\n    sys.path[:0] = [str(WORK), str(WORK / "src")]\n    assert digest(MANIFEST) == BINDING["manifest_sha256"]\n    FILES = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]\n    assert len(FILES) == BINDING["file_count"]\n    assert inventory(Path("/src")) == FILES\n    assert os.statvfs("/src").f_flag & os.ST_RDONLY\n    initial_work = inventory(WORK)\n    assert all((initial_work[name] == pin for name, pin in FILES.items()))\n    root = root_identity()\n    process_before = processes()\n    assert children() == []\n    no_waitable_children()\n    fds = descriptors()\n    root_mount = _private_rootfs_view(Path("/run"))\n    fixed_parent_mount = _private_rootfs_view(Path("/usr/local/lib"))\n    assert fixture_absence()\n    context_mount = context_mount_view()\n    failed = False\n    returned = []\n    checks = {}\n    print(\n        json.dumps(\n            {\n                "status": "CLOCK_DRIVER_PRECONDITIONS",\n                "root": root,\n                "source_readonly": True,\n                "cwd": "/work",\n                "requested_controls": 1,\n                "run_mount": root_mount,\n                "fixed_parent_mount": fixed_parent_mount,\n                "fixture_paths_absent": True,\n                "context_mount": context_mount,\n                "phase_ready": False,\n            }\n        ),\n        flush=True,\n    )\n    try:\n        volume_preparation = prepare_owned_volume()\n        print(json.dumps(volume_preparation), flush=True)\n        assert len(CONTROLS) == 1\n        for path, function in CONTROLS:\n            returned.append(run_control(path, function, -1))\n            assert processes() == process_before and children() == []\n            no_waitable_children()\n            if returned[-1]["native_wait_status"] != 0:\n                raise AssertionError("AUTHORED_CONTROL_RED")\n    except BaseException:\n        failed = True\n        raise\n    finally:\n        complete = False\n        try:\n            checks["root_staged_source_removed"] = fixture_absence()\n            checks["source_identity_held"] = inventory(Path("/src")) == FILES\n            checks["work_identity_held"] = inventory(WORK) == initial_work\n            checks["root_identity_held"] = root_identity() == root\n            checks["fd_identity_held"] = descriptors() == fds\n            checks["process_identity_held"] = processes() == process_before\n            checks["owned_context_volume_empty"] = list(Path("/scratch").iterdir()) == []\n            checks["context_mount_identity_held"] = context_mount_view() == context_mount\n            checks["children_after"] = children()\n            no_waitable_children()\n            checks["run_mount_identity_held"] = _private_rootfs_view(Path("/run")) == root_mount\n            checks["fixed_parent_mount_identity_held"] = (\n                _private_rootfs_view(Path("/usr/local/lib")) == fixed_parent_mount\n            )\n            complete = (\n                all((value for key, value in checks.items() if key != "children_after"))\n                and checks["children_after"] == []\n            )\n        finally:\n            print(\n                json.dumps(\n                    {\n                        "status": "CLOCK_DRIVER_FINAL",\n                        "original_failure_reraised": failed,\n                        "controls_requested": 1,\n                        "returned": returned,\n                        "native_cleanup_complete": bool(complete),\n                        "checks": checks,\n                        "fixture_owns_staging": True,\n                        "full_installed_factory_or_P0": False,\n                        "phase_ready": False,\n                    }\n                ),\n                flush=True,\n            )\n        if not failed and (not complete):\n            raise RuntimeError("CLOCK_NATIVE_CLEANUP_UNCONFIRMED")\n\n\ndef fixture_absence():\n    for path in (\n        Path("/usr/local/lib/trader-vps"),\n        Path("/run/brain"),\n        Path("/home/ai"),\n        Path("/data/brain"),\n    ):\n        try:\n            path.lstat()\n        except FileNotFoundError:\n            continue\n        return False\n    return True\n\n\ndef context_mount_view():\n    raw = Path("/proc/self/mountinfo").read_bytes()\n    assert len(raw) <= 524288\n    lines = [line.split() for line in raw.decode("utf-8").splitlines()]\n    result = {}\n    for path, readonly in (("/scratch", False), ("/run/trader-brain-context", True)):\n        rows = [row for row in lines if len(row) >= 10 and row[4] == path]\n        assert len(rows) == 1 and "-" in rows[0]\n        row = rows[0]\n        assert ("ro" in row[5].split(",")) is readonly\n        info = Path(path).stat()\n        result[path] = {\n            "mount_id": int(row[0]),\n            "parent_id": int(row[1]),\n            "device": info.st_dev,\n            "inode": info.st_ino,\n            "readonly": readonly,\n        }\n    a, b = result["/scratch"], result["/run/trader-brain-context"]\n    assert a["mount_id"] != b["mount_id"] and (a["device"], a["inode"]) == (b["device"], b["inode"])\n    return result\n\n\n# Inserted only into the closed native driver; uses its unchanged fixed helpers.\ndef prepare_owned_volume():\n    """Initialize only the empty same-volume RW root; no recursive/path chown."""\n    assert os.getresuid() == os.getresgid() == (0, 0, 0)\n    before_view = context_mount_view()\n    descriptors = []\n    result = None\n    try:\n        for path in ("/scratch", "/run/trader-brain-context"):\n            descriptors.append(\n                os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)\n            )\n        rw, ro = descriptors\n        before = file_stamp(os.fstat(rw))\n        assert before == file_stamp(os.fstat(ro))\n        assert (\n            before\n            == file_stamp(os.lstat("/scratch"))\n            == file_stamp(os.lstat("/run/trader-brain-context"))\n        )\n        assert stat.S_ISDIR(before[2]) and not before[2] & 0o022 and before[5] >= 2\n        assert (before[0], before[1]) == (\n            before_view["/scratch"]["device"],\n            before_view["/scratch"]["inode"],\n        )\n        assert os.listdir(rw) == os.listdir(ro) == []\n        assert not os.fstatvfs(rw).f_flag & os.ST_RDONLY\n        assert os.fstatvfs(ro).f_flag & os.ST_RDONLY\n        # The immutable host wrapper created/inspected this one fresh named volume,\n        # and bound only its two exact views. Native identity/emptiness fence first.\n        os.fchown(rw, 0, 0)\n        os.fchmod(rw, 0o755)\n        os.fsync(rw)\n        after = file_stamp(os.fstat(rw))\n        assert after == file_stamp(os.fstat(ro))\n        assert (\n            after\n            == file_stamp(os.lstat("/scratch"))\n            == file_stamp(os.lstat("/run/trader-brain-context"))\n        )\n        assert after[:2] == before[:2] and after[5:8] == before[5:8]\n        assert after[2:5] == [stat.S_IFDIR | 0o755, 0, 0]\n        assert os.listdir(rw) == os.listdir(ro) == []\n        assert context_mount_view() == before_view\n        result = {\n            "status": "IR26_OWNED_VOLUME_PREP",\n            "rw_path": "/scratch",\n            "ro_path": "/run/trader-brain-context",\n            "before_full_stamp": before,\n            "after_full_stamp": after,\n            "mount_before": before_view,\n            "mount_after": context_mount_view(),\n            "empty_before": True,\n            "empty_after": True,\n            "aliases_path_fd_full_identity_held": True,\n            "rw_native_writable": True,\n            "ro_native_readonly": True,\n        }\n    finally:\n        closed = []\n        for descriptor in descriptors:\n            os.close(descriptor)\n            try:\n                os.fstat(descriptor)\n            except OSError as error:\n                assert error.errno == errno.EBADF\n                closed.append(True)\n            else:\n                raise AssertionError("OWNED_VOLUME_PREP_FD_NOT_CLOSED")\n        if result is not None:\n            result["fds_closed"] = closed\n    assert result is not None\n    return result\n\n\nif __name__ == "__main__":\n    main()\n'
HERE = Path(__file__).resolve().parent
STEP = "native-root-status-cancel-retention"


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
    result = subprocess.run(
        ["docker", "image", "inspect", requirements["image_tag"], "--format", "{{.Id}}"],
        capture_output=True,
        check=False,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError("CLOCK_IMAGE_UNAVAILABLE")
    value = result.stdout.decode("ascii").strip()
    assert value == requirements["image"]
    return value


def envelope():
    data = CONTAINER_DRIVER.encode("utf-8")
    packed = base64.b64encode(zlib.compress(data, 9)).decode("ascii")
    digest = hashlib.sha256(data).hexdigest()
    return f"import base64,zlib,hashlib;d=zlib.decompress(base64.b64decode({packed!r}));assert hashlib.sha256(d).hexdigest()=={digest!r};exec(compile(d,'<owned-clock-driver>','exec'),{{'__name__':'__main__'}})"


def strict_mounts(row, resource, volume):
    assert (
        volume["created"] is True
        and volume["removed"] is True
        and volume["cleanup_completed"] is True
    )
    assert volume["foreign_touches"] == 0 and volume["remove_exit"] == volume["create_exit"] == 0
    assert volume["inspect_before"] == volume["inspect_after"]
    info = volume["inspect_before"]
    assert info["name"] == volume["name"] and info["labels"] == volume["labels"]
    return resource.context_mounts(row, volume["name"], info["mountpoint"])


def instrumentation_inventory(output):
    expected = {
        "runner.py",
        "container_driver.py",
        "frozen_inputs.py",
        "requirements.json",
        "frozen-proof.json",
        "module-AST-proof.json",
        "PREPARED.json",
        "owned_context_resource.py",
        "judge_ir26.py",
    }
    result = {}
    for path in HERE.rglob("*"):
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
    assert type(BINDING) is dict and BINDING["format"] == "p6.ir26.root-cancel.bound.v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    assert re.fullmatch("P6-IR26-ROOT-[A-Za-z0-9_.-]{1,48}", args.label)
    proof = json.loads((HERE / "frozen-proof.json").read_text(encoding="utf-8"))
    assert proof["binding"] == BINDING and proof["runner_sha256"] == sha(Path(__file__))
    assert proof["inner_sha256"] == hashlib.sha256(CONTAINER_DRIVER.encode("utf-8")).hexdigest()
    assert sha(HERE / "module-AST-proof.json") == proof["module_AST_proof_sha256"]
    common = load(HERE / "frozen_inputs.py", "p6_clock_inputs", proof["inputs_sha256"])
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    assert sha(HERE / "requirements.json") == proof["requirements_sha256"]
    frozen = Path(BINDING["frozen"])
    manifest, critical, native_ast = common.validate(frozen, BINDING, requirements)
    assert critical == BINDING["critical_pins"] and native_ast == BINDING["native_ast"]
    manifest_raw = (frozen / "manifest.json").read_bytes()
    inspector_path = Path(requirements["inspector_path"])
    resource = load(inspector_path, "p6_clock_owned_resource", requirements["inspector_sha256"])
    assert resource.IMAGE == requirements["image"]
    instrumentation = {
        "runner.py": sha(Path(__file__)),
        "container_driver.py": sha(HERE / "container_driver.py"),
        "frozen_inputs.py": sha(HERE / "frozen_inputs.py"),
        "requirements.json": sha(HERE / "requirements.json"),
        "frozen-proof.json": sha(HERE / "frozen-proof.json"),
        "module-AST-proof.json": sha(HERE / "module-AST-proof.json"),
    }
    assert instrumentation["container_driver.py"] == proof["inner_sha256"]
    image_before = image_id(requirements)
    gate = load(
        frozen / "source/scripts/linux_gate.py", "p6_clock_frozen_gate", requirements["gate_sha256"]
    )
    assert (gate.SLOT_COUNT, gate.SLOT_PREFIX, gate.SLOT_WAIT_S, gate.SLOT_POLL_S) == (
        6,
        "trader-linux-slot-",
        7200,
        10,
    )
    assert gate.MEMORY_LIMIT == "4g"
    output = HERE / args.label
    instrumentation_tree = instrumentation_inventory(output)
    output.mkdir()
    owned_volume = "trader-p6-ir26-" + secrets.token_hex(12)
    bootstrap = envelope()
    assert len(subprocess.list2cmdline([bootstrap])) + 8000 < 30000
    command = gate.inner_command(
        "run",
        rest=(
            gate.VENV_PYTHON,
            "-I",
            "-B",
            "-c",
            bootstrap,
            BINDING["manifest_sha256"],
            BINDING["head"],
            BINDING["archive_sha256"],
            str(BINDING["file_count"]),
        ),
    )
    command = (command[0], "-B", *command[1:])
    spec = gate.ContainerSpec(
        image=requirements["image_tag"],
        command=command,
        user="0:0",
        network=False,
        mounts=(
            gate.source_mount(frozen / "source"),
            gate.Mount(target=gate.SCRATCH, source=owned_volume),
            gate.Mount(target="/run/trader-brain-context", source=owned_volume, readonly=True),
            gate.Mount(
                target=requirements["manifest_target"],
                source=str(frozen / "manifest.json"),
                kind="bind",
                readonly=True,
            ),
        ),
        labels=(
            (gate.LABEL_KEY, "1"),
            (gate.LABEL_KEY + ".label", args.label),
            (gate.LABEL_KEY + ".step", STEP),
            ("trader.root-audit.owner", args.label),
        ),
    )
    argv = gate.create_args(spec, "trader-linux-slot-0")
    assert (
        spec.platform == "linux/amd64"
        and spec.user == "0:0"
        and (not spec.env)
        and (not spec.network)
    )
    assert all((flag not in argv for flag in ("--privileged", "--cap-add", "--security-opt")))
    assert argv[argv.index("--memory") + 1] == "4g" and argv[argv.index("--network") + 1] == "none"
    receipt = {
        "state": "RUNNING",
        "qualified": False,
        "phase_ready": False,
        "binding": BINDING,
        "label": args.label,
        "image_before": image_before,
        "resource_inspector_sha256": requirements["inspector_sha256"],
        "native_controls": 1,
        "old_root12_or_root2_replayed": False,
    }
    result_path = output / "result.json"
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    completed = ownership = None
    try:
        completed, ownership = resource.run_owned_slot(
            spec,
            output / "raw.log",
            requirements["native_timeout_s"],
            gate,
            args.label,
            expected_step=STEP,
            owned_volume=owned_volume,
        )
    finally:
        volume_path = output / "owned-volume.json"
        if volume_path.exists():
            receipt["owned_volume"] = json.loads(volume_path.read_text(encoding="utf-8"))
        owned = output / "owned-container.json"
        if owned.exists():
            receipt["owned_container"] = json.loads(owned.read_text(encoding="utf-8"))
        try:
            common.validate(frozen, BINDING, requirements)
            assert {name: sha(HERE / name) for name in instrumentation} == instrumentation
            assert sha(inspector_path) == requirements["inspector_sha256"]
            assert instrumentation_inventory(output) == instrumentation_tree
            receipt["instrumentation_before_after_held"] = True
            assert (frozen / "manifest.json").read_bytes() == manifest_raw
            receipt["source_zip_manifest_before_after_held"] = True
        except BaseException:
            receipt["source_zip_manifest_before_after_held"] = False
            receipt["instrumentation_before_after_held"] = False
        try:
            receipt["image_after"] = image_id(requirements)
        except BaseException:
            receipt["image_after"] = None
        if completed is None:
            receipt["state"] = "INTERRUPTED_OR_INFRA_UNQUALIFIED"
        result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    receipt["state"] = "NATIVE_ROOT_IR26_RED_OR_UNQUALIFIED"
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    raw_path = output / "raw.log"
    assert raw_path.stat().st_size <= 2 * 1024 * 1024
    raw = raw_path.read_text(encoding="utf-8", errors="strict")
    objects = []
    for line in raw.splitlines():
        if line.startswith("{"):
            objects.append(json.loads(line))
    pre = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "CLOCK_DRIVER_PRECONDITIONS"
    ]
    final = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "CLOCK_DRIVER_FINAL"
    ]
    workers = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "CLOCK_PRIMITIVE_WORKER_FINAL"
    ]
    native = completed.result or {}
    snapshot = native.get("steps", {}).get("snapshot", {})
    volume = receipt.get("owned_volume", {})
    resources = bool(
        ownership
        and ownership.get("qualification_inspect_held") is True
        and volume.get("created") is True
        and volume.get("removed") is True
        and volume.get("cleanup_completed") is True
        and volume.get("foreign_touches") == 0
        and volume.get("remove_exit") == volume.get("create_exit") == 0
        and volume.get("inspect_before") == volume.get("inspect_after")
        and not completed.timed_out
        and ownership
        and ownership["cleanup_completed"]
        and ownership["removed"]
        and ownership["created"]
        and ownership["started_immediately"]
        and (ownership["foreign_touches"] == 0)
        and (ownership["immediate_inspect"]["state"] == "exited")
        and (not ownership["immediate_inspect"]["oom"])
        and (ownership["immediate_inspect"]["exit_code"] == completed.exit_code)
        and ("after_owned_kill_inspect" not in ownership)
        and ("timeout_observation" not in ownership)
        and receipt["source_zip_manifest_before_after_held"]
        and receipt["instrumentation_before_after_held"]
        and (receipt["image_after"] == image_before)
        and (snapshot.get("files") == BINDING["file_count"])
        and (snapshot.get("skipped") == 0)
        and (native.get("python") == "3.14.8")
        and (native.get("machine") == "x86_64")
    )
    if resources:
        strict_mounts(ownership["immediate_inspect"], resource, receipt["owned_volume"])
    receipt["owned_volume_preparation"] = judge_volume_prep(objects)
    driver = bool(
        receipt["owned_volume_preparation"]["held"]
        and len(pre) == len(final) == 1
        and pre[0]["root"]["uid"] == pre[0]["root"]["gid"] == [0, 0, 0]
        and (pre[0]["root"]["cap_eff"] == pre[0]["root"]["cap_bnd"] == "00000000a80425fb")
        and pre[0]["source_readonly"]
        and (pre[0]["requested_controls"] == final[0]["controls_requested"] == 1)
        and (final[0]["original_failure_reraised"] is (completed.exit_code != 0))
        and final[0]["native_cleanup_complete"]
        and (final[0]["checks"]["children_after"] == [])
        and final[0]["checks"]["root_staged_source_removed"]
        and final[0]["checks"]["source_identity_held"]
        and final[0]["checks"]["work_identity_held"]
        and final[0]["checks"]["root_identity_held"]
        and final[0]["checks"]["fd_identity_held"]
        and final[0]["checks"]["process_identity_held"]
        and final[0]["checks"]["run_mount_identity_held"]
        and final[0]["checks"]["fixed_parent_mount_identity_held"]
        and final[0]["checks"]["context_mount_identity_held"]
        and final[0]["checks"]["owned_context_volume_empty"]
        and final[0]["fixture_owns_staging"]
        and (final[0]["full_installed_factory_or_P0"] is False)
        and (final[0]["phase_ready"] is False)
    )
    names = set(requirements["native_functions"].values())
    receipt["code_diagnosis"] = judge_cases_diagnosis(
        objects,
        requirements["expected_critical_pins"][
            "tests/unit/deploy/test_brain_status_cancel_native.py"
        ],
        requirements["diagnostic_sites"],
    )
    authored = judge_authored(objects, requirements["stage_hashes"])
    proof_ok = outer_authored_proof(
        objects, workers, final, requirements, names, completed.exit_code
    )
    passed = bool(
        resources
        and driver
        and proof_ok
        and (completed.exit_code == 0)
        and (native.get("steps", {}).get("run", {}).get("exit") == 0)
    )
    receipt.update(
        state="BOUNDED_IR26_ROOT_CANCEL_WITNESS_PASS_ONLY"
        if passed
        else "NATIVE_ROOT_IR26_RED_OR_UNQUALIFIED",
        qualified=passed,
        bounded_only=True,
        exit=completed.exit_code,
        timed_out=completed.timed_out,
        resources_held=resources,
        driver_held=driver,
        authored_proof_held=proof_ok,
        native=native,
        preconditions=pre,
        final_reports=final,
        root_proofs=[row for row in objects if type(row) is dict and "event" in row],
        log_sha256=sha(raw_path),
        provider_or_signature_acceptance=False,
        target_or_P0_acceptance=False,
        full_installed_factory_acceptance=False,
        relay_or_causal_control_executed=True,
        causal_evidence_held=bool(
            resources
            and driver
            and proof_ok
            and authored["causal_violation"]
            and (completed.exit_code != 0)
        ),
    )
    result_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        json.dumps({name: receipt[name] for name in ("state", "qualified", "exit", "log_sha256")}),
        flush=True,
    )
    return 0 if passed else 1


def outer_authored_proof(objects, workers, final, requirements, names, exit_code):
    judged = judge_authored(objects, requirements["stage_hashes"])
    if not judged["held"] or len(workers) != 1 or len(final) != 1:
        return False
    worker = workers[0]
    if set(worker) != {
        "status",
        "function",
        "pid",
        "session",
        "raw_function_returned",
        "error_class",
        "cleanup_error_class",
        "fd_before",
        "fd_after",
        "children_after",
        "root",
        "loaded_sources",
        "cleanup_complete",
        "wrapper_untraced",
    }:
        return False
    if (
        {worker["function"]} != names
        or type(worker["pid"]) is not int
        or worker["pid"] <= 0
        or (worker["pid"] != worker["session"])
    ):
        return False
    if type(worker["session"]) is not int:
        return False
    if set(worker["root"]) != {"pid", "uid", "gid", "cap_eff", "cap_bnd"}:
        return False
    if worker["root"]["pid"] != worker["pid"] or type(worker["root"]["pid"]) is not int:
        return False
    if any((type(n) is not int for key in ("uid", "gid") for n in worker["root"][key])):
        return False
    if worker["root"]["uid"] != [0, 0, 0] or worker["root"]["gid"] != [0, 0, 0]:
        return False
    if not worker["root"]["cap_eff"] == worker["root"]["cap_bnd"] == "00000000a80425fb":
        return False
    if (
        worker["cleanup_complete"] is not True
        or worker["wrapper_untraced"] is not True
        or worker["children_after"] != []
        or (worker["fd_before"] != worker["fd_after"])
        or (worker["cleanup_error_class"] is not None)
    ):
        return False
    failed = judged["causal_violation"]
    if worker["raw_function_returned"] is not (not failed):
        return False
    if worker["error_class"] != ("AssertionError" if failed else None):
        return False
    returned = final[0]["returned"]
    if len(returned) != 1 or {returned[0]["function"]} != names:
        return False
    row = returned[0]
    if set(row) != {
        "function",
        "worker_pid",
        "native_wait_status",
        "eof",
        "pidfd_owned_and_closed",
        "reaped",
    }:
        return False
    if type(row["native_wait_status"]) is not int or row["native_wait_status"] != (
        256 if failed else 0
    ):
        return False
    if (
        type(row["worker_pid"]) is not int
        or row["worker_pid"] != worker["pid"]
        or any((row[key] is not True for key in ("eof", "pidfd_owned_and_closed", "reaped")))
    ):
        return False
    if set(final[0]) != {
        "status",
        "original_failure_reraised",
        "controls_requested",
        "returned",
        "native_cleanup_complete",
        "checks",
        "fixture_owns_staging",
        "full_installed_factory_or_P0",
        "phase_ready",
    }:
        return False
    if type(final[0]["controls_requested"]) is not int or final[0]["controls_requested"] != 1:
        return False
    return exit_code != 0 if failed else exit_code == 0


def need(value: object) -> None:
    if not value:
        raise ValueError("IR26_RECEIPT_REFUSED")


def mapping(value: object, keys: set[str]) -> dict[str, object]:
    need(type(value) is dict and set(cast("dict[str, object]", value)) == keys)
    return cast("dict[str, object]", value)


def integer(value: object, *, positive: bool = False) -> int:
    need(type(value) is int and (value > 0 if positive else value >= 0))
    return cast("int", value)


def sequence(value: object, length: int | None = None) -> list[object]:
    need(type(value) is list)
    result = cast("list[object]", value)
    need(length is None or len(result) == length)
    return result


def stamp(value: object) -> list[int]:
    result = [integer(n) for n in sequence(value, 9)]
    need(result[0] > 0 and result[1] > 0)
    return result


def digest(value: object) -> str:
    need(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))
    return cast("str", value)


def peer(value: object, uid: int) -> dict[str, object]:
    row = mapping(value, {"pid", "uids", "gids", "start_ticks", "caps", "groups", "nnp"})
    integer(row["pid"], positive=True)
    integer(row["start_ticks"], positive=True)
    for key in ("uids", "gids"):
        need(sequence(row[key], 4) == [uid] * 4)
        for n in sequence(row[key]):
            need(type(n) is int)
    caps = mapping(row["caps"], {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"})
    for cap in caps.values():
        integer(cap)
    groups = [integer(n) for n in sequence(row["groups"])]
    integer(row["nnp"])
    if uid:
        need(all(n == 0 for n in caps.values()) and row["nnp"] == 1)
        need(groups == ([1110] if uid == 1120 else []))
    else:
        need(caps["CapEff"] == caps["CapBnd"] == int("a80425fb", 16))
    return row


def product(value: object, case: str) -> dict[str, object]:
    row = mapping(
        value,
        {
            "event",
            "case",
            "terminal",
            "public_eof",
            "actual_peer",
            "actual_core",
            "home_identity",
            "actual_cli",
            "actual_worker",
            "actual_daemon",
            "root_peer",
            "native_mount",
            "actual_exit_before_C_events",
            "permit_sha256",
            "durable_claim_sha256",
            "run_removed",
            "permit_retired",
            "DATA_Core_report_approval_CLI",
            "full_factory_provider_P0",
        },
    )
    need(row["event"] == "IR26_ROOT_CANCEL_PRODUCT" and row["case"] == case)
    for key in ("public_eof", "run_removed", "permit_retired", "DATA_Core_report_approval_CLI"):
        need(row[key] is True)
    need(row["full_factory_provider_P0"] is False)
    early = case == "early-unlink"
    terminal = mapping(
        row["terminal"], {"type", "code" if early else "reason", "cleanup", "wait_status"}
    )
    need(
        terminal
        == (
            {
                "type": "helper.failure",
                "code": "EXECUTION_FAILED",
                "cleanup": "COMPLETE",
                "wait_status": 0,
            }
            if early
            else {
                "type": "helper.exit",
                "reason": "EXITED",
                "cleanup": "COMPLETE",
                "wait_status": 0,
            }
        )
    )
    integer(terminal["wait_status"])
    identities = {
        key: peer(row[key], uid)
        for key, uid in (
            ("actual_peer", 1120),
            ("actual_core", 1001),
            ("actual_cli", 1101),
            ("actual_worker", 0),
            ("actual_daemon", 0),
        )
    }
    pids = [integer(v["pid"], positive=True) for v in identities.values()]
    need(len(set(pids)) == 5)
    root_peer = [integer(n) for n in sequence(row["root_peer"], 3)]
    # SO_PEERCRED belongs to the accepting daemon, not its forked worker.
    need(root_peer == [identities["actual_daemon"]["pid"], 0, 0])
    home = [integer(n) for n in sequence(row["home_identity"], 5)]
    need(home[0] > 0 and home[1] > 0 and home[2:] == [1101, 1101, stat.S_IFDIR | 0o700])
    mount = mapping(
        row["native_mount"],
        {
            "rw_mount_id",
            "ro_mount_id",
            "device",
            "inode",
            "root_uid",
            "root_gid",
            "root_mode",
            "root_write_errno",
        },
    )
    for n in mount.values():
        integer(n)
    need(
        mount["rw_mount_id"] != mount["ro_mount_id"]
        and mount["rw_mount_id"] != 0
        and mount["ro_mount_id"] != 0
    )
    need(
        mount["device"] != 0 and mount["inode"] != 0 and mount["root_uid"] == mount["root_gid"] == 0
    )
    need(mount["root_mode"] == stat.S_IFDIR | 0o755 and mount["root_write_errno"] == errno.EROFS)
    events = sequence(row["actual_exit_before_C_events"], 3)
    custody = mapping(events[0], {"event", "worker_pid", "lease_identity", "home_identity"})
    need(
        custody["event"] == "CUSTODY_READY"
        and custody["worker_pid"] == identities["actual_worker"]["pid"]
    )
    integer(custody["worker_pid"], positive=True)
    lease = [integer(n) for n in sequence(custody["lease_identity"], 6)]
    need(
        lease[0] > 0
        and lease[1] > 0
        and lease[2:4] == [0, 0]
        and lease[4] == stat.S_IFREG | 0o600
        and lease[5] == 1
    )
    need([integer(n) for n in sequence(custody["home_identity"], 5)] == home)
    fence = mapping(events[1], {"event", "worker_pid", "root_uid"})
    queued = mapping(events[2], {"event", "peer_pid", "peer_uid", "peer_gid"})
    integer(fence["worker_pid"], positive=True)
    integer(fence["root_uid"])
    for key in ("peer_pid", "peer_uid", "peer_gid"):
        integer(queued[key], positive=True)
    need(
        fence
        == {"event": "POST_FENCE", "worker_pid": identities["actual_worker"]["pid"], "root_uid": 0}
    )
    need(
        queued
        == {
            "event": "C_QUEUED",
            "peer_pid": identities["actual_peer"]["pid"],
            "peer_uid": 1120,
            "peer_gid": 1120,
        }
    )
    digest(row["permit_sha256"])
    digest(row["durable_claim_sha256"])
    return row


def cleanup(value: object, expected: dict[str, str]) -> None:
    row = mapping(value, {"event", "files", "directories", "complete", "native_authority"})
    need(
        row["event"] == "IR26_ROOT_CANCEL_FIXTURE_CLEANUP"
        and row["complete"] is True
        and row["native_authority"] is False
    )
    files = sequence(row["files"], 6)
    seen: set[str] = set()
    root_device = None
    for item in files:
        f = mapping(
            item,
            {
                "path",
                "sha256",
                "mode",
                "uid",
                "gid",
                "nlink",
                "before_full_stamp",
                "path_before_unlink_full_stamp",
                "fd_after_unlink_full_stamp",
                "post_unlink_sha256",
                "removed",
                "fd_closed",
            },
        )
        path = f["path"]
        need(type(path) is str and path in expected and path not in seen)
        path = cast("str", path)
        seen.add(path)
        need(digest(f["sha256"]) == digest(f["post_unlink_sha256"]) == expected[path])
        mode = (
            0o444
            if path.endswith("runtime-policy.json")
            else 0o644
            if path.endswith("brain_startup_coordinator.py")
            else 0o555
        )
        before, named, after = (
            stamp(f[k])
            for k in (
                "before_full_stamp",
                "path_before_unlink_full_stamp",
                "fd_after_unlink_full_stamp",
            )
        )
        need(
            before == named
            and before[2:6] == [stat.S_IFREG | mode, 0, 0, 1]
            and 0 < before[6] <= 1024 * 1024
        )
        need(after[:5] == before[:5] and after[5] == 0 and after[6:8] == before[6:8])
        need(f["mode"] == mode and f["uid"] == f["gid"] == 0 and f["nlink"] == 1)
        for key in ("mode", "uid", "gid", "nlink"):
            integer(f[key])
        need(f["removed"] is True and f["fd_closed"] is True)
        root_device = before[0] if root_device is None else root_device
        need(before[0] == root_device)
    need(seen == set(expected))
    dirs = sequence(row["directories"])
    need(len(dirs) in (5, 6))
    names: set[str] = set()
    modes = {
        "/usr/local/lib/trader-vps": 0o755,
        "/run/brain": 0o711,
        "/run/brain/calls": 0o711,
        "/home/ai": 0o755,
        "/data/brain": 0o700,
        "/data": 0o755,
    }
    for item in dirs:
        d = mapping(
            item, {"path", "before_full_stamp", "fd_after_rmdir_full_stamp", "removed", "fd_closed"}
        )
        path = d["path"]
        need(type(path) is str and path in modes and path not in names)
        path = cast("str", path)
        names.add(path)
        before, after = stamp(d["before_full_stamp"]), stamp(d["fd_after_rmdir_full_stamp"])
        need(before[0] == root_device and before[2:5] == [stat.S_IFDIR | modes[path], 0, 0])
        need(after[:5] == before[:5] and after[5] == 0)
        need(d["removed"] is True and d["fd_closed"] is True)
    need(names - {"/data"} == set(modes) - {"/data"})


def judge_authored(objects: object, stage_hashes: dict[str, str]) -> dict[str, object]:
    try:
        rows = sequence(objects)
        authored = [
            mapping(v, set(cast("dict[str, object]", v)))
            for v in rows
            if type(v) is dict and "event" in v
        ]
        need(len(authored) == 6)
        products: list[dict[str, object]] = []
        for offset, case in ((0, "early-unlink"), (3, "retained")):
            products.append(product(authored[offset], case))
            cleanup(authored[offset + 1], stage_hashes)
            reaped = mapping(
                authored[offset + 2],
                {"event", "case", "pid", "native_wait_status", "eof", "pidfd_closed", "reaped"},
            )
            need(reaped["event"] == "IR26_CASE_PROCESS_REAP" and reaped["case"] == case)
            integer(reaped["pid"], positive=True)
            need(integer(reaped["native_wait_status"]) == 0)
            need(all(reaped[k] is True for k in ("eof", "pidfd_closed", "reaped")))
        need(products[0]["permit_sha256"] == products[1]["permit_sha256"])
        need(products[0]["durable_claim_sha256"] == products[1]["durable_claim_sha256"])
        return {
            "held": True,
            "causal_violation": False,
            "cases": 2,
            "early_unlink_refused": True,
            "retained_clean_exit": True,
            "native_acceptance": False,
            "DATA_Core_report_approval_CLI": True,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {
            "held": False,
            "causal_violation": False,
            "cases": 0,
            "early_unlink_refused": False,
            "retained_clean_exit": False,
            "native_acceptance": False,
            "DATA_Core_report_approval_CLI": True,
        }


def judge_diagnosis(
    objects: object, source_sha256: str, sites: dict[str, object]
) -> dict[str, object]:
    """Code metadata only; never upgrades an actual failed witness to a pass."""
    try:
        errors = [
            row
            for row in sequence(objects)
            if type(row) is dict and row.get("event") == "IR26_CASE_ERROR"
        ]
        need(len(errors) == 1)
        row = mapping(errors[0], {"event", "error_class", "diagnosis"})
        need(row["error_class"] in {"AssertionError", "ExceptionGroup", "BaseExceptionGroup"})
        raw = row["diagnosis"]
        if raw == {"available": False}:
            return {"held": False, "available": False, "chain": []}
        diagnosis = mapping(raw, {"available", "source_sha256", "chain", "truncated"})
        need(diagnosis["available"] is True)
        need(digest(diagnosis["source_sha256"]) == source_sha256)
        need(type(diagnosis["truncated"]) is bool)
        chain = sequence(diagnosis["chain"])
        need(1 <= len(chain) <= 4)
        for value in chain:
            item = mapping(value, {"frames"})
            frames = sequence(item["frames"])
            need(len(frames) <= 8)
            for value_frame in frames:
                frame = mapping(value_frame, {"source", "function", "line", "literal_reason"})
                need(frame["source"] == "tests/unit/deploy/test_brain_status_cancel_native.py")
                line = integer(frame["line"], positive=True)
                ranges = sequence(sites["functions"])
                need(
                    any(
                        type(r) is list
                        and len(r) == 3
                        and r[0] == frame["function"]
                        and type(r[1]) is int
                        and type(r[2]) is int
                        and r[1] <= line <= r[2]
                        for r in ranges
                    )
                )
                wanted = [
                    r[2]
                    for r in sequence(sites["reasons"])
                    if type(r) is list
                    and len(r) == 3
                    and type(r[0]) is int
                    and type(r[1]) is int
                    and r[0] <= line <= r[1]
                ]
                need(frame["literal_reason"] == (wanted[0] if len(wanted) == 1 else None))
        return {
            "held": True,
            "available": True,
            "chain": chain,
            "truncated": diagnosis["truncated"],
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False, "available": False, "chain": []}


def judge_volume_prep(objects: object) -> dict[str, object]:
    """Validate one native setup receipt; DATA-only calls prove no native fact."""
    try:
        rows = [
            row
            for row in sequence(objects)
            if type(row) is dict and row.get("status") == "IR26_OWNED_VOLUME_PREP"
        ]
        need(len(rows) == 1)
        row = mapping(
            rows[0],
            {
                "status",
                "rw_path",
                "ro_path",
                "before_full_stamp",
                "after_full_stamp",
                "mount_before",
                "mount_after",
                "empty_before",
                "empty_after",
                "aliases_path_fd_full_identity_held",
                "rw_native_writable",
                "ro_native_readonly",
                "fds_closed",
            },
        )
        need(row["rw_path"] == "/scratch" and row["ro_path"] == "/run/trader-brain-context")
        before, after = stamp(row["before_full_stamp"]), stamp(row["after_full_stamp"])
        need(stat.S_ISDIR(before[2]) and not before[2] & 0o022 and before[5] >= 2)
        need(before[3] <= 2**32 - 2 and before[4] <= 2**32 - 2)
        need(after[:2] == before[:2] and after[5:8] == before[5:8])
        need(after[2:5] == [stat.S_IFDIR | 0o755, 0, 0])
        for key in (
            "empty_before",
            "empty_after",
            "aliases_path_fd_full_identity_held",
            "rw_native_writable",
            "ro_native_readonly",
        ):
            need(row[key] is True)
        need(sequence(row["fds_closed"], 2) == [True, True])
        need(all(n is True for n in sequence(row["fds_closed"])))
        need(row["mount_before"] == row["mount_after"])
        view = mapping(row["mount_before"], {"/scratch", "/run/trader-brain-context"})
        rw, ro = (
            mapping(view[path], {"mount_id", "parent_id", "device", "inode", "readonly"})
            for path in ("/scratch", "/run/trader-brain-context")
        )
        for item in (rw, ro):
            for key in ("mount_id", "parent_id", "device", "inode"):
                integer(item[key], positive=True)
        need(rw["readonly"] is False and ro["readonly"] is True)
        need(rw["mount_id"] != ro["mount_id"])
        need(rw["device"] == ro["device"] == before[0])
        need(rw["inode"] == ro["inode"] == before[1])
        return {"held": True, "receipt": row}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False}


def _code_metadata(value: object, source_sha256: str, sites: dict[str, object]) -> None:
    if value == {"available": False}:
        return
    row = mapping(value, {"available", "source_sha256", "chain", "truncated"})
    need(row["available"] is True and digest(row["source_sha256"]) == source_sha256)
    need(type(row["truncated"]) is bool)
    chain = sequence(row["chain"])
    need(1 <= len(chain) <= 4)
    for value_item in chain:
        item = mapping(value_item, {"frames"})
        frames = sequence(item["frames"])
        need(len(frames) <= 8)
        for value_frame in frames:
            frame = mapping(value_frame, {"source", "function", "line", "literal_reason"})
            need(frame["source"] == "tests/unit/deploy/test_brain_status_cancel_native.py")
            line = integer(frame["line"], positive=True)
            need(
                any(
                    type(r) is list
                    and len(r) == 3
                    and r[0] == frame["function"]
                    and type(r[1]) is int
                    and type(r[2]) is int
                    and r[1] <= line <= r[2]
                    for r in sequence(sites["functions"])
                )
            )
            reasons = [
                r[2]
                for r in sequence(sites["reasons"])
                if type(r) is list
                and len(r) == 3
                and type(r[0]) is int
                and type(r[1]) is int
                and r[0] <= line <= r[1]
            ]
            need(frame["literal_reason"] == (reasons[0] if len(reasons) == 1 else None))


def judge_cases_diagnosis(
    objects: object, source_sha256: str, sites: dict[str, object]
) -> dict[str, object]:
    """Independent actual case/peer metadata; any error keeps whole witness RED."""
    try:
        rows = [row for row in sequence(objects) if type(row) is dict]
        errors = [row for row in rows if row.get("event") == "IR26_CASE_ERROR"]
        need(1 <= len(errors) <= 2)
        cases: set[str] = set()
        for value in errors:
            row = mapping(value, {"event", "case", "error_class", "diagnosis"})
            need(row["case"] in {"early-unlink", "retained"} and row["case"] not in cases)
            cases.add(cast("str", row["case"]))
            need(
                type(row["error_class"]) is str
                and re.fullmatch("[A-Za-z_]{1,64}", row["error_class"])
            )
            _code_metadata(row["diagnosis"], source_sha256, sites)
        peers = [row for row in rows if row.get("event") == "IR26_PEER_FAILURE"]
        need(len(peers) <= 2)
        allowed = {
            "AssertionError",
            "HelperFailureError",
            "HelperHeldError",
            "HelperError",
            "ConnectionResetError",
            "ConnectionAbortedError",
            "BrokenPipeError",
            "BlockingIOError",
            "TimeoutError",
            "OSError",
            "ValueError",
            "TypeError",
            "CancelledError",
            "ExceptionGroup",
            "BaseExceptionGroup",
            "UNKNOWN",
        }
        seen_peers: set[str] = set()
        for value in peers:
            row = mapping(
                value,
                {
                    "event",
                    "case",
                    "error_classes",
                    "diagnosis",
                    "observed_session_complete",
                    "observed_cancel_sent",
                },
            )
            need(row["case"] in cases and row["case"] not in seen_peers)
            seen_peers.add(cast("str", row["case"]))
            classes = sequence(row["error_classes"])
            need(1 <= len(classes) <= 4 and all(type(c) is str and c in allowed for c in classes))
            need(
                type(row["observed_session_complete"]) is bool
                and type(row["observed_cancel_sent"]) is bool
            )
            _code_metadata(row["diagnosis"], source_sha256, sites)
        framing = [row for row in rows if row.get("event") == "IR26_PRIVATE_FRAME_FAILURE"]
        need(len(framing) <= 2)
        for value in framing:
            row = mapping(value, {"event", "raw_length", "flags", "ancillary_count", "eof"})
            size, flags, ancillary = (
                integer(row[k]) for k in ("raw_length", "flags", "ancillary_count")
            )
            need(
                size <= 8193 and flags <= 2**32 - 1 and ancillary <= 64 and type(row["eof"]) is bool
            )
            # Linux CMSG_CLOEXEC is fixed by the frozen native Linux source.
            unknown = flags & ~(1 << 30)
            need(not (ancillary == 0 and unknown == 0 and 0 < size <= 8192))
            need(row["eof"] is (size == 0 and ancillary == 0 and unknown == 0))
        reaps = [row for row in rows if row.get("event") == "IR26_CASE_ERROR_REAP"]
        need(len(reaps) == len(errors))
        seen_reaps: set[str] = set()
        for value in reaps:
            row = mapping(
                value,
                {"event", "case", "pid", "native_wait_status", "eof", "pidfd_closed", "reaped"},
            )
            need(row["case"] in cases and row["case"] not in seen_reaps)
            seen_reaps.add(cast("str", row["case"]))
            integer(row["pid"], positive=True)
            need(integer(row["native_wait_status"]) == 256)
            need(all(row[k] is True for k in ("eof", "pidfd_closed", "reaped")))
        continuation = [
            row for row in rows if row.get("event") == "IR26_SAFE_RETAINED_CONTINUATION"
        ]
        need(len(continuation) <= 1)
        for value in continuation:
            row = mapping(
                value,
                {
                    "event",
                    "shared_sha256",
                    "shared_full_stamp",
                    "descriptor_identity_held",
                    "no_owned_children",
                    "fixture_paths_clear",
                    "helper_receipt_or_cleanup_claim",
                },
            )
            need("early-unlink" in cases)
            digest(row["shared_sha256"])
            before = stamp(row["shared_full_stamp"])
            need(before[2:6] == [stat.S_IFREG | 0o444, 0, 0, 1] and 0 < before[6] <= 8192)
            need(
                all(
                    row[k] is True
                    for k in (
                        "descriptor_identity_held",
                        "no_owned_children",
                        "fixture_paths_clear",
                    )
                )
            )
            need(row["helper_receipt_or_cleanup_claim"] is False)
        products = [row for row in rows if row.get("event") == "IR26_ROOT_CANCEL_PRODUCT"]
        case_results: dict[str, object] = {name: {"case_error": True} for name in cases}
        for value in products:
            case = value.get("case")
            need(case in {"early-unlink", "retained"} and case not in case_results)
            case_results[cast("str", case)] = {
                "case_error": False,
                "actual_product": product(value, cast("str", case)),
            }
        return {
            "held": True,
            "cases": case_results,
            "peer_failures": peers,
            "private_framing": framing,
            "continuation": continuation,
            "phase_ready": False,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False, "phase_ready": False}


if __name__ == "__main__":
    raise SystemExit(main())
