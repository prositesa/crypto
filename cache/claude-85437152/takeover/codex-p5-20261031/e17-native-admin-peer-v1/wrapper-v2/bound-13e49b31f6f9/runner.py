"""UNBOUND native E17 Admin peer runner; ROOT alone may execute bound copy."""

from __future__ import annotations


import re


import secrets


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


BINDING = {'format': 'p5.admin-native.bound.v1', 'frozen': 'C:\\Users\\NSDAA\\CRYPTO\\.cache\\p5-admin-native-pure1', 'head': '13e49b31f6f924e5dbc49cad9b832d013f8e7691', 'archive_sha256': '6da13e1b5de81de2a4b6bdf9a9ff3dc74174fdb39929be57cc078dc1a0066809', 'manifest_sha256': '12c0ee54e4096068915008cb066e380534cf3924d52236523f6d4cbb5267bb04', 'file_count': 2030, 'native_ast': {'tests/unit/service/test_admin_native.py::_native_admin_control': 'f0f3da40925f7386485af1366858b2fa7037972d693b95ab04ae40e541845424'}, 'critical_pins': {'src/trader/sys/service/admin_composition.py': 'fc173832dcc1ed2296ce6e32b91648ece375338c6d84cb287122abfe8990c4bd', 'src/trader/sys/service/admin_reads.py': 'e0986ecac5587c5b09bd25c286232ffeaf39a0355a02a1d5d5b10c9a932e7fa7', 'src/trader/sys/service/admin_wiring.py': '02e1aaeacf03a8e52915e248ba738301289d6f9335b0d3df88f34d87f89f9929', 'src/trader/sys/service/server.py': '49ed902e4b18ec348c049d227f8f5dcdc26bc1be5a7b9161c0e71006723792b4', 'src/trader/sys/service/app.py': '8fe1f88ca0f8a75fb6ecd04004c416f04a3c8fa26a2d431936bcf5b6718d458e', 'src/trader/store/runtime.py': 'f1723706fdeaae1bfff32002ce7102182ac9414ae41bc9d22a913cb43de94609', 'src/trader/admin/api/api.py': '0c92603e0f16465c9ecc78d9adba8de59435c7179faa51e23cfd0c2feb59d17b', 'scripts/linux_gate.py': '178b6c94c525a5b996c9fa0c0a6440eafa49ffa9ffb518865175609aed5e8107', 'scripts/linux_uid_peer_fixture.py': '0e768e005e9005d82fb34b6a9ec40dbca6dd49310d00bfdcd42e492ccb4cd373', 'tests/unit/service/test_admin_native.py': 'fdfd589f89ab4ce0c833af4dfd9263352d241e9c8ceef7e596750e70b63572cd'}, 'control_kind': 'native-Core-admin-peer'}


CONTAINER_DRIVER = '"""UNBOUND P5 native Admin peer driver. ROOT only; no full service/vault/ARM proof."""\n\nfrom __future__ import annotations\nimport stat\nimport errno\nimport hashlib\nimport json\nimport os\nimport runpy\nimport select\nimport signal\nimport sys\nimport time\nfrom pathlib import Path\n\nBINDING = {\'format\': \'p5.admin-native.bound.v1\', \'frozen\': \'C:\\\\Users\\\\NSDAA\\\\CRYPTO\\\\.cache\\\\p5-admin-native-pure1\', \'head\': \'13e49b31f6f924e5dbc49cad9b832d013f8e7691\', \'archive_sha256\': \'6da13e1b5de81de2a4b6bdf9a9ff3dc74174fdb39929be57cc078dc1a0066809\', \'manifest_sha256\': \'12c0ee54e4096068915008cb066e380534cf3924d52236523f6d4cbb5267bb04\', \'file_count\': 2030, \'native_ast\': {\'tests/unit/service/test_admin_native.py::_native_admin_control\': \'f0f3da40925f7386485af1366858b2fa7037972d693b95ab04ae40e541845424\'}, \'critical_pins\': {\'src/trader/sys/service/admin_composition.py\': \'fc173832dcc1ed2296ce6e32b91648ece375338c6d84cb287122abfe8990c4bd\', \'src/trader/sys/service/admin_reads.py\': \'e0986ecac5587c5b09bd25c286232ffeaf39a0355a02a1d5d5b10c9a932e7fa7\', \'src/trader/sys/service/admin_wiring.py\': \'02e1aaeacf03a8e52915e248ba738301289d6f9335b0d3df88f34d87f89f9929\', \'src/trader/sys/service/server.py\': \'49ed902e4b18ec348c049d227f8f5dcdc26bc1be5a7b9161c0e71006723792b4\', \'src/trader/sys/service/app.py\': \'8fe1f88ca0f8a75fb6ecd04004c416f04a3c8fa26a2d431936bcf5b6718d458e\', \'src/trader/store/runtime.py\': \'f1723706fdeaae1bfff32002ce7102182ac9414ae41bc9d22a913cb43de94609\', \'src/trader/admin/api/api.py\': \'0c92603e0f16465c9ecc78d9adba8de59435c7179faa51e23cfd0c2feb59d17b\', \'scripts/linux_gate.py\': \'178b6c94c525a5b996c9fa0c0a6440eafa49ffa9ffb518865175609aed5e8107\', \'scripts/linux_uid_peer_fixture.py\': \'0e768e005e9005d82fb34b6a9ec40dbca6dd49310d00bfdcd42e492ccb4cd373\', \'tests/unit/service/test_admin_native.py\': \'fdfd589f89ab4ce0c833af4dfd9263352d241e9c8ceef7e596750e70b63572cd\'}, \'control_kind\': \'native-Core-admin-peer\'}\nWORK = Path("/work")\nMANIFEST = Path("/root-clock-frozen-manifest.json")\nFILES = None\nCONTROLS = [\n    (\n        "tests/unit/service/test_admin_native.py",\n        "_native_admin_control",\n    )\n]\n\n\ndef digest(path):\n    return hashlib.sha256(path.read_bytes()).hexdigest()\n\n\ndef root_identity():\n    raw = Path("/proc/self/status").read_bytes()\n    assert len(raw) <= 65536\n    fields = {\n        line.split(":", 1)[0]: line.split(":", 1)[1].strip()\n        for line in raw.decode("ascii").splitlines()\n        if ":" in line\n    }\n    assert os.getresuid() == os.getresgid() == (0, 0, 0)\n    assert fields["CapEff"] == fields["CapBnd"] == "00000000a80425fb"\n    return {\n        "pid": os.getpid(),\n        "uid": list(os.getresuid()),\n        "gid": list(os.getresgid()),\n        "cap_eff": fields["CapEff"],\n        "cap_bnd": fields["CapBnd"],\n    }\n\n\ndef children():\n    raw = Path(f"/proc/self/task/{os.getpid()}/children").read_bytes()\n    assert len(raw) <= 4096\n    return [int(value) for value in raw.split()]\n\n\ndef no_waitable_children():\n    try:\n        os.waitpid(-1, os.WNOHANG)\n    except ChildProcessError:\n        return\n    raise AssertionError("OWNED_CHILD_REMAINS")\n\n\ndef descriptors():\n    result = {}\n    vanished = []\n    names = os.listdir("/proc/self/fd")\n    assert len(names) <= 1024\n    for name in names:\n        assert name.isascii() and name.isdecimal()\n        descriptor = int(name)\n        try:\n            info = os.fstat(descriptor)\n        except OSError as error:\n            assert error.errno == errno.EBADF\n            vanished.append(descriptor)\n        else:\n            result[name] = [\n                info.st_dev,\n                info.st_ino,\n                info.st_mode,\n                info.st_uid,\n                info.st_gid,\n                info.st_nlink,\n                info.st_rdev,\n            ]\n    assert len(vanished) <= 1\n    return result\n\n\ndef file_stamp(info):\n    return [\n        info.st_dev,\n        info.st_ino,\n        info.st_mode,\n        info.st_uid,\n        info.st_gid,\n        info.st_nlink,\n        info.st_size,\n        info.st_mtime_ns,\n        info.st_ctime_ns,\n    ]\n\n\ndef _private_rootfs_view(path):\n    descriptor = os.open("/proc/self/mountinfo", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)\n    chunks = []\n    total = 0\n    try:\n        while True:\n            data = os.read(descriptor, 16384)\n            if not data:\n                break\n            total += len(data)\n            assert total <= 524288\n            chunks.append(data)\n    finally:\n        os.close(descriptor)\n    raw = b"".join(chunks)\n    lines = raw.decode("utf-8").splitlines()\n    assert len(lines) <= 4096\n    wanted = str(path)\n    candidates = []\n    roots = []\n    for line in lines:\n        fields = line.split()\n        assert len(fields) >= 10 and "-" in fields\n        separator = fields.index("-")\n        assert separator >= 6 and len(fields) >= separator + 4\n        point = fields[4]\n        if not (point == "/" or wanted == point or wanted.startswith(point.rstrip("/") + "/")):\n            continue\n        assert (\n            fields[0].isascii()\n            and fields[0].isdecimal()\n            and fields[1].isascii()\n            and fields[1].isdecimal()\n        )\n        assert len(fields[0]) <= 12 and len(fields[1]) <= 12 and (len(fields[2]) <= 32)\n        assert point == "/"\n        filesystem = fields[separator + 1]\n        assert (\n            0 < len(filesystem) <= 64\n            and filesystem.isascii()\n            and all((value.isalnum() or value in "._-" for value in filesystem))\n        )\n        assert fields[3].startswith("/")\n        options = fields[5].split(",")\n        assert "rw" in options and "ro" not in options\n        record = {\n            "mount_id": int(fields[0]),\n            "parent_id": int(fields[1]),\n            "device": fields[2],\n            "root_path_sha256": hashlib.sha256(fields[3].encode("utf-8")).hexdigest(),\n            "mountpoint": "/",\n            "filesystem": filesystem,\n            "writable": True,\n        }\n        candidates.append(record)\n        if point == "/":\n            roots.append(record)\n    assert len(roots) == len(candidates) == 1 and roots[0] == candidates[0]\n    root_stat = Path("/").lstat()\n    path_stat = path.lstat()\n    root_device = str(os.major(root_stat.st_dev)) + ":" + str(os.minor(root_stat.st_dev))\n    assert roots[0]["device"] == root_device and path_stat.st_dev == root_stat.st_dev\n    return {\n        "root_mount": roots[0],\n        "cover_mount": candidates[0],\n        "root_st_dev": root_stat.st_dev,\n        "path_st_dev": path_stat.st_dev,\n        "same_root_mount": True,\n        "raw_mountinfo_sha256": hashlib.sha256(raw).hexdigest(),\n    }\n\n\ndef inventory(base):\n    values = {}\n    for path in base.rglob("*"):\n        info = path.lstat()\n        assert not path.is_symlink()\n        assert stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)\n        if stat.S_ISREG(info.st_mode):\n            relative = path.relative_to(base).as_posix()\n            values[relative] = digest(path)\n        assert len(values) <= 10000\n    return values\n\n\ndef processes():\n    found = {}\n    for path in Path("/proc").iterdir():\n        if not path.name.isdecimal():\n            continue\n        try:\n            raw = (path / "stat").read_bytes()\n        except FileNotFoundError:\n            continue\n        assert len(raw) <= 65536\n        found[path.name] = int(raw.rsplit(b") ", 1)[1].split()[19])\n        assert len(found) <= 4096\n    return found\n\n\ndef loaded_sources():\n    found = {}\n    for module in tuple(sys.modules.values()):\n        name = getattr(module, "__file__", None)\n        if type(name) is not str:\n            continue\n        if name.startswith("/src/"):\n            raise AssertionError("SOURCE_BIND_IMPORT_REFUSED")\n        if name.startswith("/work/"):\n            relative = Path(name).relative_to(WORK).as_posix()\n            assert relative in FILES and digest(Path(name)) == FILES[relative]\n            found[relative] = digest(Path(name))\n    return found\n\n\ndef worker(path, function, close_fd):\n    os.setsid()\n    if close_fd >= 0:\n        os.close(close_fd)\n    assert sys.dont_write_bytecode and os.getpid() == os.getpgrp() == os.getsid(0)\n    assert sys.gettrace() is None and sys.getprofile() is None\n    namespace = runpy.run_path(str(WORK / path), run_name="admin_native_root")\n    control = namespace[function]\n    assert control.__code__.co_filename == str(WORK / path)\n    before = descriptors()\n    root = root_identity()\n    assert children() == []\n    failure = None\n    cleanup_error = None\n    complete = False\n    modules = {}\n    try:\n        control()\n    except BaseException as error:\n        failure = error\n    try:\n        assert children() == []\n        no_waitable_children()\n        after = descriptors()\n        assert after == before\n        assert root_identity() == root\n        assert sys.gettrace() is None and sys.getprofile() is None\n        modules = loaded_sources()\n        assert path not in modules or modules[path] == FILES[path]\n        complete = True\n    except BaseException as error:\n        cleanup_error = error\n        after = descriptors()\n    print(\n        json.dumps(\n            {\n                "status": "ADMIN_PRIMITIVE_WORKER_FINAL",\n                "function": function,\n                "pid": os.getpid(),\n                "session": os.getsid(0),\n                "raw_function_returned": failure is None,\n                "error_class": None if failure is None else type(failure).__name__,\n                "cleanup_error_class": None\n                if cleanup_error is None\n                else type(cleanup_error).__name__,\n                "fd_before": before,\n                "fd_after": after,\n                "children_after": children(),\n                "root": root,\n                "loaded_sources": modules,\n                "cleanup_complete": complete,\n                "wrapper_untraced": sys.gettrace() is None and sys.getprofile() is None,\n            }\n        ),\n        flush=True,\n    )\n    if failure is not None:\n        raise failure\n    if cleanup_error is not None:\n        raise cleanup_error\n\n\ndef run_control(path, function, stage_fd):\n    read_fd, write_fd = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)\n    pid = os.fork()\n    if pid == 0:\n        try:\n            os.close(read_fd)\n            os.set_blocking(write_fd, True)\n            os.dup2(write_fd, 1)\n            os.dup2(write_fd, 2)\n            os.close(write_fd)\n            worker(path, function, stage_fd)\n        except BaseException as error:\n            print(\n                json.dumps(\n                    {\n                        "status": "ADMIN_PRIMITIVE_WORKER_ERROR",\n                        "function": function,\n                        "error_class": type(error).__name__,\n                    }\n                ),\n                flush=True,\n            )\n            os._exit(1)\n        os._exit(0)\n    os.close(write_fd)\n    pidfd = os.pidfd_open(pid)\n    raw = bytearray()\n    eof = False\n    status = None\n    deadline = time.monotonic() + 45\n    try:\n        while not eof or os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:\n            if time.monotonic() >= deadline:\n                signal.pidfd_send_signal(pidfd, signal.SIGKILL)\n                raise RuntimeError("ADMIN_PRIMITIVE_WORKER_TIMEOUT")\n            if not eof and select.select([read_fd], [], [], 0.01)[0]:\n                part = os.read(read_fd, 8192)\n                if not part:\n                    eof = True\n                raw.extend(part)\n                assert len(raw) <= 131072\n            elif eof:\n                select.select([], [], [], 0.001)\n        actual, status = os.waitpid(pid, 0)\n        assert actual == pid\n    finally:\n        if status is None:\n            try:\n                signal.pidfd_send_signal(pidfd, signal.SIGKILL)\n            except ProcessLookupError:\n                pass\n            limit = time.monotonic() + 5\n            while os.waitid(os.P_PIDFD, pidfd, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:\n                assert time.monotonic() < limit\n                select.select([], [], [], 0.001)\n            os.waitpid(pid, 0)\n        os.close(pidfd)\n        os.close(read_fd)\n    text = raw.decode("utf-8", errors="strict")\n    rows = [json.loads(line) for line in text.splitlines()]\n    assert all((type(row) is dict for row in rows))\n    finals = [row for row in rows if row.get("status") == "ADMIN_PRIMITIVE_WORKER_FINAL"]\n    for row in rows:\n        print(json.dumps(row), flush=True)\n    assert status in (0, 256) and eof and (len(finals) == 1)\n    assert finals[0]["pid"] == finals[0]["session"] == pid\n    assert finals[0]["function"] == function and finals[0]["cleanup_complete"]\n    assert finals[0]["raw_function_returned"] is (status == 0)\n    assert finals[0]["wrapper_untraced"] is True\n    assert finals[0]["cleanup_error_class"] is None\n    return {\n        "function": function,\n        "worker_pid": pid,\n        "native_wait_status": status,\n        "eof": eof,\n        "pidfd_owned_and_closed": True,\n        "reaped": True,\n    }\n\n\ndef closed_hook(_kind, error, _traceback):\n    print(\n        json.dumps(\n            {\n                "status": "ADMIN_DRIVER_EXCEPTION",\n                "exception_class": type(error).__name__,\n                "qualified": False,\n                "phase_ready": False,\n            }\n        ),\n        flush=True,\n    )\n\n\ndef main():\n    global FILES\n    sys.excepthook = closed_hook\n    assert sys.dont_write_bytecode\n    assert type(BINDING) is dict and BINDING["format"] == "p5.admin-native.bound.v1"\n    assert sys.argv[1:] == [\n        BINDING["manifest_sha256"],\n        BINDING["head"],\n        BINDING["archive_sha256"],\n        str(BINDING["file_count"]),\n    ]\n    assert sys.version.split()[0] == "3.14.8" and os.uname().machine == "x86_64"\n    assert Path.cwd() == WORK\n    sys.path[:0] = [str(WORK), str(WORK / "src")]\n    assert digest(MANIFEST) == BINDING["manifest_sha256"]\n    FILES = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]\n    assert len(FILES) == BINDING["file_count"]\n    assert inventory(Path("/src")) == FILES\n    assert os.statvfs("/src").f_flag & os.ST_RDONLY\n    initial_work = inventory(WORK)\n    assert all((initial_work[name] == pin for name, pin in FILES.items()))\n    root = root_identity()\n    process_before = processes()\n    assert children() == []\n    no_waitable_children()\n    fds = descriptors()\n    root_mount = _private_rootfs_view(Path("/run"))\n    fixed_parent_mount = _private_rootfs_view(Path("/usr/local/lib"))\n    assert fixture_absence()\n    context_mount = context_mount_view()\n    failed = False\n    returned = []\n    checks = {}\n    print(\n        json.dumps(\n            {\n                "status": "ADMIN_DRIVER_PRECONDITIONS",\n                "root": root,\n                "source_readonly": True,\n                "cwd": "/work",\n                "requested_controls": 1,\n                "run_mount": root_mount,\n                "fixed_parent_mount": fixed_parent_mount,\n                "fixture_paths_absent": True,\n                "context_mount": context_mount,\n                "phase_ready": False,\n            }\n        ),\n        flush=True,\n    )\n    try:\n        volume_preparation = prepare_owned_volume()\n        print(json.dumps(volume_preparation), flush=True)\n        assert len(CONTROLS) == 1\n        for path, function in CONTROLS:\n            returned.append(run_control(path, function, -1))\n            assert processes() == process_before and children() == []\n            no_waitable_children()\n            if returned[-1]["native_wait_status"] != 0:\n                raise AssertionError("AUTHORED_CONTROL_RED")\n    except BaseException:\n        failed = True\n        raise\n    finally:\n        complete = False\n        try:\n            checks["root_staged_source_removed"] = fixture_absence()\n            checks["source_identity_held"] = inventory(Path("/src")) == FILES\n            checks["work_identity_held"] = inventory(WORK) == initial_work\n            checks["root_identity_held"] = root_identity() == root\n            checks["fd_identity_held"] = descriptors() == fds\n            checks["process_identity_held"] = processes() == process_before\n            checks["owned_context_volume_empty"] = list(Path("/scratch").iterdir()) == []\n            checks["context_mount_identity_held"] = context_mount_view() == context_mount\n            checks["children_after"] = children()\n            no_waitable_children()\n            checks["run_mount_identity_held"] = _private_rootfs_view(Path("/run")) == root_mount\n            checks["fixed_parent_mount_identity_held"] = (\n                _private_rootfs_view(Path("/usr/local/lib")) == fixed_parent_mount\n            )\n            complete = (\n                all((value for key, value in checks.items() if key != "children_after"))\n                and checks["children_after"] == []\n            )\n        finally:\n            print(\n                json.dumps(\n                    {\n                        "status": "ADMIN_DRIVER_FINAL",\n                        "original_failure_reraised": failed,\n                        "controls_requested": 1,\n                        "returned": returned,\n                        "native_cleanup_complete": bool(complete),\n                        "checks": checks,\n                        "fixture_owns_staging": True,\n                        "full_installed_factory_or_P0": False,\n                        "phase_ready": False,\n                    }\n                ),\n                flush=True,\n            )\n        if not failed and (not complete):\n            raise RuntimeError("ADMIN_NATIVE_CLEANUP_UNCONFIRMED")\n\n\ndef fixture_absence():\n    # No source/profile staging is required. Preserve every unrelated /run entry.\n    assert len(list(Path("/run").iterdir())) <= 1024\n    return not any(path.name.startswith("admin-native-") for path in Path("/run").iterdir())\n\n\ndef context_mount_view():\n    raw = Path("/proc/self/mountinfo").read_bytes()\n    assert len(raw) <= 524288\n    lines = [line.split() for line in raw.decode("utf-8").splitlines()]\n    result = {}\n    for path, readonly in (("/scratch", False), ("/run/trader-brain-context", True)):\n        rows = [row for row in lines if len(row) >= 10 and row[4] == path]\n        assert len(rows) == 1 and "-" in rows[0]\n        row = rows[0]\n        assert ("ro" in row[5].split(",")) is readonly\n        info = Path(path).stat()\n        result[path] = {\n            "mount_id": int(row[0]),\n            "parent_id": int(row[1]),\n            "device": info.st_dev,\n            "inode": info.st_ino,\n            "readonly": readonly,\n        }\n    a, b = result["/scratch"], result["/run/trader-brain-context"]\n    assert a["mount_id"] != b["mount_id"] and (a["device"], a["inode"]) == (b["device"], b["inode"])\n    return result\n\n\ndef prepare_owned_volume():\n    """Initialize only the empty same-volume RW root; no recursive/path chown."""\n    assert os.getresuid() == os.getresgid() == (0, 0, 0)\n    before_view = context_mount_view()\n    descriptors = []\n    result = None\n    try:\n        for path in ("/scratch", "/run/trader-brain-context"):\n            descriptors.append(\n                os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)\n            )\n        rw, ro = descriptors\n        before = file_stamp(os.fstat(rw))\n        assert before == file_stamp(os.fstat(ro))\n        assert (\n            before\n            == file_stamp(os.lstat("/scratch"))\n            == file_stamp(os.lstat("/run/trader-brain-context"))\n        )\n        assert stat.S_ISDIR(before[2]) and not before[2] & 0o022 and before[5] >= 2\n        assert (before[0], before[1]) == (\n            before_view["/scratch"]["device"],\n            before_view["/scratch"]["inode"],\n        )\n        assert os.listdir(rw) == os.listdir(ro) == []\n        assert not os.fstatvfs(rw).f_flag & os.ST_RDONLY\n        assert os.fstatvfs(ro).f_flag & os.ST_RDONLY\n        # The immutable host wrapper created/inspected this one fresh named volume,\n        # and bound only its two exact views. Native identity/emptiness fence first.\n        os.fchown(rw, 0, 0)\n        os.fchmod(rw, 0o755)\n        os.fsync(rw)\n        after = file_stamp(os.fstat(rw))\n        assert after == file_stamp(os.fstat(ro))\n        assert (\n            after\n            == file_stamp(os.lstat("/scratch"))\n            == file_stamp(os.lstat("/run/trader-brain-context"))\n        )\n        assert after[:2] == before[:2] and after[5:8] == before[5:8]\n        assert after[2:5] == [stat.S_IFDIR | 0o755, 0, 0]\n        assert os.listdir(rw) == os.listdir(ro) == []\n        assert context_mount_view() == before_view\n        result = {\n            "status": "IR26_OWNED_VOLUME_PREP",\n            "rw_path": "/scratch",\n            "ro_path": "/run/trader-brain-context",\n            "before_full_stamp": before,\n            "after_full_stamp": after,\n            "mount_before": before_view,\n            "mount_after": context_mount_view(),\n            "empty_before": True,\n            "empty_after": True,\n            "aliases_path_fd_full_identity_held": True,\n            "rw_native_writable": True,\n            "ro_native_readonly": True,\n        }\n    finally:\n        closed = []\n        for descriptor in descriptors:\n            os.close(descriptor)\n            try:\n                os.fstat(descriptor)\n            except OSError as error:\n                assert error.errno == errno.EBADF\n                closed.append(True)\n            else:\n                raise AssertionError("OWNED_VOLUME_PREP_FD_NOT_CLOSED")\n        if result is not None:\n            result["fds_closed"] = closed\n    assert result is not None\n    return result\n\n\nif __name__ == "__main__":\n    main()\n'
HERE = Path(__file__).resolve().parent


STEP = "native-real-Core-admin-peer"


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
        raise RuntimeError("ADMIN_IMAGE_UNAVAILABLE")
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
        "judge_admin.py",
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
    assert type(BINDING) is dict and BINDING["format"] == "p5.admin-native.bound.v1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    assert re.fullmatch("P5-ADMIN-ROOT-[A-Za-z0-9_.-]{1,48}", args.label)
    proof = json.loads((HERE / "frozen-proof.json").read_text(encoding="utf-8"))
    assert proof["binding"] == BINDING and proof["runner_sha256"] == sha(Path(__file__))
    assert proof["inner_sha256"] == hashlib.sha256(CONTAINER_DRIVER.encode("utf-8")).hexdigest()
    assert sha(HERE / "module-AST-proof.json") == proof["module_AST_proof_sha256"]
    common = load(HERE / "frozen_inputs.py", "p5_admin_inputs", proof["inputs_sha256"])
    requirements = json.loads((HERE / "requirements.json").read_text(encoding="utf-8"))
    assert sha(HERE / "requirements.json") == proof["requirements_sha256"]
    frozen = Path(BINDING["frozen"])
    manifest, critical, native_ast = common.validate(frozen, BINDING, requirements)
    assert critical == BINDING["critical_pins"] and native_ast == BINDING["native_ast"]
    manifest_raw = (frozen / "manifest.json").read_bytes()
    inspector_path = Path(requirements["inspector_path"])
    resource = load(inspector_path, "p5_admin_owned_resource", requirements["inspector_sha256"])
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
        frozen / "source/scripts/linux_gate.py", "p5_admin_frozen_gate", requirements["gate_sha256"]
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
        "full_service_vault_target_acceptance": False,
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
    receipt["state"] = "NATIVE_ADMIN_RED_OR_UNQUALIFIED"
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
        if type(value) is dict and value.get("status") == "ADMIN_DRIVER_PRECONDITIONS"
    ]
    final = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "ADMIN_DRIVER_FINAL"
    ]
    workers = [
        value
        for value in objects
        if type(value) is dict and value.get("status") == "ADMIN_PRIMITIVE_WORKER_FINAL"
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
    authored = judge_authored(objects, manifest["files"])
    proof_ok = outer_authored_proof(
        objects, workers, final, manifest["files"], names, completed.exit_code
    )
    passed = bool(
        resources
        and driver
        and proof_ok
        and (completed.exit_code == 0)
        and (native.get("steps", {}).get("run", {}).get("exit") == 0)
    )
    receipt.update(
        state="BOUNDED_CORE_ADMIN_NATIVE_PASS_ONLY"
        if passed
        else "NATIVE_ADMIN_RED_OR_UNQUALIFIED",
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
        bounded_AdminServerFactory_roundtrip=passed,
        new_native_admin_control_executed=True,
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


def outer_authored_proof(objects, workers, final, files, names, exit_code):
    judged = judge_authored(objects, files)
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


"""Strict DATA parsing of the new native Admin receipt; DATA tests grant no native proof."""


READ_FIELDS = {
    "client_id",
    "book",
    "venue_id",
    "venue",
    "symbol",
    "order_id",
    "kind",
    "side",
    "state",
    "qty",
    "price",
    "cum_qty",
    "reduce_only",
    "revision",
    "ts_utc_ns",
}

JOURNAL_FIELDS = {"sequence", "book", "ts_utc_ns", "component", "action", "row_hash"}


def need(value: object) -> None:
    if not value:
        raise ValueError("ADMIN_NATIVE_RECEIPT_REFUSED")


def mapping(value: object, keys: set[str]) -> dict[str, object]:
    need(type(value) is dict and set(cast("dict[str, object]", value)) == keys)
    return cast("dict[str, object]", value)


def sequence(value: object, length: int | None = None) -> list[object]:
    need(type(value) is list)
    result = cast("list[object]", value)
    need(length is None or len(result) == length)
    return result


def integer(value: object, *, positive: bool = False) -> int:
    need(type(value) is int and (value > 0 if positive else value >= 0))
    return cast("int", value)


def digest(value: object) -> str:
    need(type(value) is str and re.fullmatch("[0-9a-f]{64}", value))
    return cast("str", value)


def peer(value: object, uid: int, groups: list[int]) -> dict[str, object]:
    row = mapping(value, {"pid", "start_ticks", "uids", "gids", "groups", "caps", "nnp"})
    integer(row["pid"], positive=True)
    integer(row["start_ticks"], positive=True)
    for key in ("uids", "gids"):
        need([integer(n) for n in sequence(row[key], 4)] == [uid] * 4)
    need([integer(n) for n in sequence(row["groups"])] == groups)
    need(integer(row["nnp"]) == 1)
    caps = mapping(row["caps"], {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"})
    need(all(integer(n) == 0 for n in caps.values()))
    return row


def fields(value: object, names: set[str]) -> dict[str, object]:
    pairs = sequence(value, len(names))
    result: dict[str, object] = {}
    for item in pairs:
        pair = sequence(item, 2)
        name = pair[0]
        need(type(name) is str and name not in result)
        result[cast("str", name)] = pair[1]
    need(set(result) == names)
    return result


def product(value: object, files: dict[str, str]) -> dict[str, object]:
    row = mapping(
        value,
        {
            "event",
            "core",
            "clients",
            "completion",
            "wait_statuses",
            "cleanup_complete",
            "DATA_unused_market_health",
            "negative1000_group1004_is_DATA",
            "full_service_vault_target_phase",
        },
    )
    need(row["event"] == "ADMIN_NATIVE_PRODUCT")
    need(
        row["cleanup_complete"]
        is row["DATA_unused_market_health"]
        is row["negative1000_group1004_is_DATA"]
        is True
    )
    need(row["full_service_vault_target_phase"] is False)
    need([integer(n) for n in sequence(row["wait_statuses"], 4)] == [0, 0, 0, 0])
    core = mapping(row["core"], {"event", "identity", "socket", "before", "database", "client_id"})
    need(core["event"] == "core.ready")
    owner = peer(core["identity"], 1001, [1004])
    endpoint = [integer(n) for n in sequence(core["socket"], 5)]
    need(
        endpoint[0] > 0 and endpoint[1] > 0 and endpoint[2:] == [stat.S_IFSOCK | 0o660, 1001, 1004]
    )
    database = [integer(n) for n in sequence(core["database"], 6)]
    need(
        database[0] > 0
        and database[1] > 0
        and database[2:] == [stat.S_IFREG | 0o600, 1001, 1001, 1]
    )
    snapshot = [integer(n) for n in sequence(core["before"], 4)]
    need(snapshot[:3] == [3, 1, 1] and snapshot[3] > 0)
    need(
        type(core["client_id"]) is str
        and re.fullmatch("entL00[0-9A-HJKMNP-TV-Z]{26}", core["client_id"])
    )
    completion = mapping(
        row["completion"],
        {"event", "before", "after", "seen", "endpoint_removed", "store_closed", "source_pins"},
    )
    need(
        completion["event"] == "core.done"
        and completion["before"] == completion["after"] == core["before"]
    )
    need(completion["endpoint_removed"] is completion["store_closed"] is True)
    source = mapping(
        completion["source_pins"], set(cast("dict[str, object]", completion["source_pins"]))
    )
    need(0 < len(source) <= 1024)
    for path, pin in source.items():
        need(path.startswith("src/trader") and path in files and digest(pin) == files[path])
    need(
        {
            "src/trader/sys/service/admin_composition.py",
            "src/trader/sys/service/admin_reads.py",
            "src/trader/sys/service/admin_wiring.py",
            "src/trader/sys/service/server.py",
            "src/trader/store/runtime.py",
            "src/trader/admin/api/api.py",
        }
        <= set(source)
    )
    need(
        completion["seen"]
        == [
            [1002, "orders.list"],
            [1002, "journal.tail"],
            [1002, "live.stop"],
            [1003, "orders.list"],
            [1003, "live.stop"],
        ]
    )
    identities = [integer(owner["pid"], positive=True)]
    for item, role, uid, groups, kinds in zip(
        sequence(row["clients"], 3),
        ("portal", "deploy", "forbidden"),
        (1002, 1003, 1000),
        ([1004], [1004, 1005], [1004]),
        (("read", "read", "UNAVAILABLE"), ("PEER_REFUSED", "UNAVAILABLE"), ("native-refused",)),
        strict=True,
    ):
        client = mapping(item, {"event", "role", "identity", "responses"})
        need(client["event"] == "client.done" and client["role"] == role)
        identity = peer(client["identity"], uid, groups)
        identities.append(integer(identity["pid"], positive=True))
        for response, kind in zip(sequence(client["responses"], len(kinds)), kinds, strict=True):
            r = mapping(
                response,
                {"verb", "kind", "peer"}
                if role == "forbidden"
                else {"verb", "kind", "peer", "reply_sha256", "rows"},
            )
            need(r["kind"] == kind)
            p = mapping(r["peer"], {"pid", "uid", "gid"})
            need(
                integer(p["pid"], positive=True) == owner["pid"]
                and integer(p["uid"]) == integer(p["gid"]) == 1001
            )
            if kind == "native-refused":
                need(r["verb"] == "orders.list")
                continue
            digest(r["reply_sha256"])
            if kind != "read":
                need(
                    r["rows"] is None
                    and r["verb"] == ("orders.list" if kind == "PEER_REFUSED" else "live.stop")
                )
                continue
            if r["verb"] == "orders.list":
                order = fields(sequence(r["rows"], 1)[0], READ_FIELDS)
                need(
                    order["client_id"] == core["client_id"]
                    and order["book"] == "LIVE"
                    and order["symbol"] == "BTCUSDT"
                )
                need(order["qty"] == "1" and order["side"] == "BUY")
            else:
                need(r["verb"] == "journal.tail")
                for raw_journal, seq, action in zip(
                    sequence(r["rows"], 3),
                    (3, 2, 1),
                    ("ORDER_CREATED", "DISPATCH_RESERVE", "SQLITE_STARTUP_GRADE"),
                    strict=True,
                ):
                    journal = fields(raw_journal, JOURNAL_FIELDS)
                    need(
                        integer(journal["sequence"], positive=True) == seq
                        and journal["action"] == action
                    )
                    integer(journal["ts_utc_ns"], positive=True)
                    digest(journal["row_hash"])
    need(len(set(identities)) == 4)
    return row


def judge_authored(objects: object, files: dict[str, str]) -> dict[str, object]:
    try:
        rows = sequence(objects)
        authored = [value for value in rows if type(value) is dict and "event" in value]
        need(len(authored) == 1)
        result = product(authored[0], files)
        return {
            "held": True,
            "causal_violation": False,
            "cases": 1,
            "native_acceptance": False,
            "core_pid": cast(
                "dict[str, object]", cast("dict[str, object]", result["core"])["identity"]
            )["pid"],
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"held": False, "causal_violation": False, "cases": 0, "native_acceptance": False}


def stamp(value: object) -> list[int]:
    result = [integer(n) for n in sequence(value, 9)]
    need(result[0] > 0 and result[1] > 0)
    return result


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


if __name__ == "__main__":
    raise SystemExit(main())
