"""Fixed read-only native metadata observer. No arguments, writes or retirement authority."""

import ctypes
import hashlib
import json
import os
import re
import stat
import sys
import zlib

RUN = "P6-ROLE-INSTALLED-ADBD-ARM--role-26532eba109abae0c5ce4349aeca7a19"
EXPECTED = {
    "binding.json": (330084, "a19b4f5f7137f26b6d7b4c787318fac47bc7cb4c134dbb8e6829a99584f0ce70"),
    "payload.tar.gz": (5745173, "bac74e4ed80c5ebbedb82d6bb5f68761f8ef8af25b22ad2111596a8b9c8842b7"),
    "role-payload.json": (
        262522,
        "b859bc1298748876327c494e5a1eb26f7338c6556858439c367c57f75f77d293",
    ),
    "snapshot.tar.gz": (
        10859156,
        "c20074444a157270ba68d9bc1c19c976982333c38490f8f638286002a7833809",
    ),
    "staging.json": (137, "a4a4482f7872abac5ac8e060739a3832621e6e35205f3079c3272a938f9f72f9"),
}
FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
DIRECTORY = FLAGS | os.O_DIRECTORY
IDENTITY_FIELDS = (
    "st_dev",
    "st_ino",
    "st_mode",
    "st_uid",
    "st_gid",
    "st_nlink",
    "st_size",
    "st_mtime_ns",
    "st_ctime_ns",
)
STAGES = (
    "ADMISSION",
    "NATIVE_BINDING",
    "ROOT_DIRECTORY",
    "PROC_DIRECTORY",
    "SELF_PID",
    "SELF_PROC_DIRECTORY",
    "SELF_NS_DIRECTORY",
    "PROC_SYS_DIRECTORY",
    "PROC_KERNEL_DIRECTORY",
    "PROC_RANDOM_DIRECTORY",
    "BOOT_READ",
    "START_READ",
    "NAMESPACES_BEFORE",
    "OFFSETS_BEFORE",
    "CONFIG_BEFORE",
    "SCRATCH_DIRECTORY",
    "ROLE_PARENT_DIRECTORY",
    "RUN_DIRECTORY",
    "RUN_IDENTITY",
    "RUN_NAMES_BEFORE",
    "RUN_MEMBER_OPEN",
    "RUN_MEMBER_HASH",
    "RUN_NAMES_AFTER",
    "NAMESPACES_AFTER",
    "OFFSETS_AFTER",
    "CONFIG_AFTER",
    "SELF_RECHECK",
    "ANCESTRY_RECHECK",
    "MEMBERS_RECHECK",
    "ROOT_RECHECK",
    "OUTPUT_BUILD",
    "FD_RETIREMENT",
    "UNCLASSIFIED",
)


def refuse():
    raise RuntimeError("FIXED_METADATA_OBSERVATION_REFUSED")


def identity(meta):
    return tuple((getattr(meta, name) for name in IDENTITY_FIELDS))


def config_enum(data):
    """Only a closed configuration enum escapes; never configuration contents."""
    rows = [
        row
        for row in data.splitlines()
        if row.startswith(b"CONFIG_TIME_NS=") or row == b"# CONFIG_TIME_NS is not set"
    ]
    if rows == [b"CONFIG_TIME_NS=y"]:
        return "ENABLED_CONFIG_REPORTED"
    if rows == [b"# CONFIG_TIME_NS is not set"]:
        return "DISABLED_CONFIG_REPORTED"
    return "UNKNOWN"


def stat_fields(data, pid):
    """Strict actual /proc/<ownPID>/stat parsing, no process enumeration."""
    end = data.rfind(b") ")
    if end < 0 or not data.startswith(str(pid).encode("ascii") + b" ("):
        refuse()
    values = data[end + 2 :].split()
    if len(values) < 20:
        refuse()
    result = tuple((int(values[i]) for i in (1, 2, 3, 19)))
    if result[0] < 0 or any((value <= 0 for value in result[1:])):
        refuse()
    return result


def decompress_config(data):
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    plain = decoder.decompress(data, 8 * 1024 * 1024 + 1)
    if (
        len(plain) > 8 * 1024 * 1024
        or decoder.unconsumed_tail
        or (not decoder.eof)
        or decoder.unused_data
    ):
        refuse()
    return plain


def observe(diagnostic):
    diagnostic["stage"] = "ADMISSION"
    if len(sys.argv) != 1 or sys.version_info[:3] != (3, 14, 8):
        refuse()
    if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        refuse()
    diagnostic["stage"] = "NATIVE_BINDING"
    libc = ctypes.CDLL(None, use_errno=True)
    fstatfs = libc.fstatfs
    fstatfs.argtypes = (ctypes.c_int, ctypes.c_void_p)
    fstatfs.restype = ctypes.c_int
    owned = []
    links = []
    held_files = []
    kernel_metadata = {}

    def own(fd):
        owned.append(fd)
        return fd

    def filesystem(fd, magic):
        buffer = ctypes.create_string_buffer(256)
        if fstatfs(fd, buffer) != 0 or ctypes.c_long.from_buffer(buffer).value != magic:
            refuse()

    def directory(parent, name, private=False, proc=False):
        fd = own(os.open(name, DIRECTORY, dir_fd=parent))
        before = os.fstat(fd)
        path = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if identity(before) != identity(path) or not stat.S_ISDIR(before.st_mode):
            refuse()
        if (before.st_uid, before.st_gid) != (0, 0) or before.st_mode & 18:
            refuse()
        if private and stat.S_IMODE(before.st_mode) != 448:
            refuse()
        if proc:
            filesystem(fd, 40864)
        links.append((parent, name, fd, identity(before)))
        return fd

    def kernel_directory(parent, name):
        fd = own(os.open(name, DIRECTORY, dir_fd=parent))
        before = os.fstat(fd)
        path = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if identity(before) != identity(path) or not stat.S_ISDIR(before.st_mode):
            refuse()
        if before.st_mode & 18:
            refuse()
        filesystem(fd, 40864)
        links.append((parent, name, fd, identity(before)))
        kernel_metadata[name] = {"identity": list(identity(before)), "fstatfs_type": 40864}
        return fd

    def run_names(parent):
        names = set()
        with os.scandir(parent) as entries:
            for entry in entries:
                if entry.name not in EXPECTED or entry.name in names or len(names) >= 5:
                    refuse()
                names.add(entry.name)
        return names

    def bounded_proc(parent, name, cap):
        fd = own(os.open(name, FLAGS, dir_fd=parent))
        before = os.fstat(fd)
        filesystem(fd, 40864)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_gid != 0
            or before.st_mode & 18
        ):
            refuse()
        data = bytearray()
        while True:
            chunk = os.read(fd, min(65536, cap + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > cap:
                refuse()
        if identity(os.fstat(fd)) != identity(before) or identity(
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        ) != identity(before):
            refuse()
        return bytes(data)

    def bounded_kernel_proc(parent, name, cap):
        fd = own(os.open(name, FLAGS, dir_fd=parent))
        before = os.fstat(fd)
        filesystem(fd, 40864)
        if not stat.S_ISREG(before.st_mode) or before.st_mode & 18:
            refuse()
        data = bytearray()
        while True:
            chunk = os.read(fd, min(65536, cap + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > cap:
                refuse()
        if identity(os.fstat(fd)) != identity(before) or identity(
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        ) != identity(before):
            refuse()
        row = {"identity": list(identity(before)), "fstatfs_type": 40864}
        if name in kernel_metadata and kernel_metadata[name] != row:
            refuse()
        kernel_metadata[name] = row
        return bytes(data)

    def namespace(parent, name, mandatory):
        try:
            link = os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            if mandatory:
                refuse()
            return {"availability": "ABSENT_OBSERVED"}
        if not stat.S_ISLNK(link.st_mode) or (link.st_uid, link.st_gid) != (0, 0):
            refuse()
        label = "time" if name == "time_for_children" else name
        text = os.readlink(name, dir_fd=parent)
        if re.fullmatch(re.escape(label) + ":\\[[1-9][0-9]*\\]", text) is None:
            refuse()
        fd = own(os.open(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=parent))
        filesystem(fd, 1853056627)
        target = os.fstat(fd)
        if (
            target.st_ino <= 0
            or identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity(link)
            or os.readlink(name, dir_fd=parent) != text
        ):
            refuse()
        if (target.st_dev, target.st_ino) != (
            os.stat(name, dir_fd=parent).st_dev,
            os.stat(name, dir_fd=parent).st_ino,
        ):
            refuse()
        return {"availability": "PRESENT_OBSERVED", "dev": target.st_dev, "ino": target.st_ino}

    result = None
    failure = None
    try:
        diagnostic["stage"] = "ROOT_DIRECTORY"
        root = own(os.open("/", DIRECTORY))
        meta = os.fstat(root)
        if (
            not stat.S_ISDIR(meta.st_mode)
            or (meta.st_uid, meta.st_gid) != (0, 0)
            or meta.st_mode & 18
        ):
            refuse()
        root_identity = identity(meta)
        diagnostic["stage"] = "PROC_DIRECTORY"
        proc = kernel_directory(root, "proc")
        diagnostic["stage"] = "SELF_PID"
        pid = os.getpid()
        if pid <= 0 or os.readlink("self", dir_fd=proc) != str(pid):
            refuse()
        diagnostic["stage"] = "SELF_PROC_DIRECTORY"
        process = directory(proc, str(pid), proc=True)
        diagnostic["stage"] = "SELF_NS_DIRECTORY"
        namespaces = directory(process, "ns", proc=True)
        diagnostic["stage"] = "PROC_SYS_DIRECTORY"
        sysdir = kernel_directory(proc, "sys")
        diagnostic["stage"] = "PROC_KERNEL_DIRECTORY"
        kernel = kernel_directory(sysdir, "kernel")
        diagnostic["stage"] = "PROC_RANDOM_DIRECTORY"
        random = kernel_directory(kernel, "random")
        diagnostic["stage"] = "BOOT_READ"
        boot = bounded_kernel_proc(random, "boot_id", 128).strip().decode("ascii")
        if re.fullmatch("[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot) is None:
            refuse()
        diagnostic["stage"] = "START_READ"
        birth = stat_fields(bounded_proc(process, "stat", 8192), pid)
        diagnostic["stage"] = "NAMESPACES_BEFORE"
        first_ns = {
            name: namespace(namespaces, name, name in ("pid", "user", "mnt"))
            for name in ("pid", "user", "mnt", "time", "time_for_children")
        }
        diagnostic["stage"] = "OFFSETS_BEFORE"
        try:
            offsets = bounded_proc(process, "timens_offsets", 4096)
        except FileNotFoundError:
            offsets_observation = {"availability": "ABSENT_OBSERVED"}
        else:
            offsets_observation = {
                "availability": "PRESENT_OBSERVED",
                "sha256": hashlib.sha256(offsets).hexdigest(),
            }
        diagnostic["stage"] = "CONFIG_BEFORE"
        try:
            compressed = bounded_kernel_proc(proc, "config.gz", 1024 * 1024)
        except FileNotFoundError:
            config = {"availability": "ABSENT_OBSERVED", "time_ns": "UNKNOWN"}
        else:
            plain = decompress_config(compressed)
            config = {
                "availability": "PRESENT_OBSERVED",
                "time_ns": config_enum(plain),
                "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
                "content_sha256": hashlib.sha256(plain).hexdigest(),
            }
        diagnostic["stage"] = "SCRATCH_DIRECTORY"
        scratch = directory(root, "scratch")
        diagnostic["stage"] = "ROLE_PARENT_DIRECTORY"
        base = directory(scratch, "linux-gate-installed-role", private=True)
        diagnostic["stage"] = "RUN_DIRECTORY"
        run = directory(base, RUN, private=True)
        diagnostic["stage"] = "RUN_IDENTITY"
        if (os.fstat(run).st_dev, os.fstat(run).st_ino) != (27, 23073093):
            refuse()
        diagnostic["stage"] = "RUN_NAMES_BEFORE"
        if run_names(run) != set(EXPECTED):
            refuse()
        used = set()
        diagnostic["stage"] = "RUN_MEMBER_OPEN"
        for name, (size, digest) in sorted(EXPECTED.items()):
            path_before = os.stat(name, dir_fd=run, follow_symlinks=False)
            if not stat.S_ISREG(path_before.st_mode):
                refuse()
            fd = own(os.open(name, FLAGS, dir_fd=run))
            before = os.fstat(fd)
            if identity(before) != identity(path_before):
                refuse()
            if (
                not stat.S_ISREG(before.st_mode)
                or (before.st_uid, before.st_gid) != (0, 0)
                or before.st_nlink != 1
                or before.st_mode & 18
                or (before.st_size != size)
            ):
                refuse()
            if name == "staging.json" and stat.S_IMODE(before.st_mode) != 292:
                refuse()
            if (before.st_dev, before.st_ino) in used or identity(
                os.stat(name, dir_fd=run, follow_symlinks=False)
            ) != identity(before):
                refuse()
            used.add((before.st_dev, before.st_ino))
            held_files.append((name, fd, identity(before), size, digest))
        census = {}
        diagnostic["stage"] = "RUN_MEMBER_HASH"
        for name, fd, before, size, digest in held_files:
            hasher = hashlib.sha256()
            count = 0
            while True:
                chunk = os.read(fd, min(65536, size + 1 - count))
                if not chunk:
                    break
                count += len(chunk)
                if count > size:
                    refuse()
                hasher.update(chunk)
            if (
                count != size
                or hasher.hexdigest() != digest
                or identity(os.fstat(fd)) != before
                or (identity(os.stat(name, dir_fd=run, follow_symlinks=False)) != before)
            ):
                refuse()
            census[name] = {"identity": list(before), "size": count, "sha256": digest}
        diagnostic["stage"] = "RUN_NAMES_AFTER"
        if run_names(run) != set(EXPECTED):
            refuse()
        diagnostic["stage"] = "NAMESPACES_AFTER"
        second_ns = {
            name: namespace(namespaces, name, name in ("pid", "user", "mnt"))
            for name in ("pid", "user", "mnt", "time", "time_for_children")
        }
        diagnostic["stage"] = "OFFSETS_AFTER"
        try:
            offsets_after = bounded_proc(process, "timens_offsets", 4096)
        except FileNotFoundError:
            final_offsets = {"availability": "ABSENT_OBSERVED"}
        else:
            final_offsets = {
                "availability": "PRESENT_OBSERVED",
                "sha256": hashlib.sha256(offsets_after).hexdigest(),
            }
        if final_offsets != offsets_observation:
            refuse()
        diagnostic["stage"] = "CONFIG_AFTER"
        try:
            config_after = bounded_kernel_proc(proc, "config.gz", 1024 * 1024)
        except FileNotFoundError:
            if config["availability"] != "ABSENT_OBSERVED":
                refuse()
        else:
            if (
                config["availability"] != "PRESENT_OBSERVED"
                or hashlib.sha256(config_after).hexdigest() != config["compressed_sha256"]
            ):
                refuse()
        diagnostic["stage"] = "SELF_RECHECK"
        if (
            first_ns != second_ns
            or stat_fields(bounded_proc(process, "stat", 8192), pid) != birth
            or bounded_kernel_proc(random, "boot_id", 128).strip().decode("ascii") != boot
        ):
            refuse()
        diagnostic["stage"] = "ANCESTRY_RECHECK"
        for parent, name, fd, before in links:
            if (
                identity(os.fstat(fd)) != before
                or identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != before
            ):
                refuse()
        diagnostic["stage"] = "MEMBERS_RECHECK"
        for name, fd, before, _size, _digest in held_files:
            if (
                identity(os.fstat(fd)) != before
                or identity(os.stat(name, dir_fd=run, follow_symlinks=False)) != before
            ):
                refuse()
        diagnostic["stage"] = "ROOT_RECHECK"
        if (
            identity(os.fstat(root)) != root_identity
            or os.getpid() != pid
            or os.getresuid() != (0, 0, 0)
            or (os.getresgid() != (0, 0, 0))
        ):
            refuse()
        diagnostic["stage"] = "OUTPUT_BUILD"
        partial = first_ns["time"]["availability"] != first_ns["time_for_children"]["availability"]
        result = {
            "format": "fixed-role-metadata-observation.v1",
            "status": "PARTIAL_TIME_AVAILABILITY_UNKNOWN"
            if partial
            else "BOUNDED_METADATA_OBSERVED",
            "run": RUN,
            "dev": 27,
            "ino": 23073093,
            "self": {
                "pid": pid,
                "parent_pid": birth[0],
                "pgid": birth[1],
                "session": birth[2],
                "start_ticks": birth[3],
                "boot_id": boot,
            },
            "namespaces": first_ns,
            "timens_offsets": offsets_observation,
            "config": config,
            "census": census,
            "time_capability_approved": False,
            "namespace_retirement": "UNCONFIRMED",
            "process_retirement": "UNCONFIRMED",
            "cleanup_authorized": False,
            "phase_accepted": False,
            "kernel_metadata": kernel_metadata,
        }
    except BaseException as error:
        failure = error
        failure_stage = diagnostic["stage"]
    diagnostic["stage"] = "FD_RETIREMENT"
    cleanup_failed = False
    for fd in reversed(owned):
        try:
            os.close(fd)
        except BaseException:
            cleanup_failed = True
    if cleanup_failed:
        refuse()
    if failure is not None:
        diagnostic["stage"] = failure_stage
        raise failure
    return result


def failure_report(diagnostic, error):
    stage = diagnostic.get("stage")
    if stage not in STAGES:
        stage = "UNCLASSIFIED"
    name = type(error).__name__
    if type(name) is not str or re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,63}", name) is None:
        name = "OTHER_EXCEPTION_CLASS"
    return {
        "format": "fixed-role-metadata-observation.v1",
        "status": "REFUSED_OR_UNKNOWN",
        "process_retirement": "UNCONFIRMED",
        "namespace_retirement": "UNCONFIRMED",
        "cleanup_authorized": False,
        "phase_accepted": False,
        "stage": stage,
        "exception_class": name,
    }


def main():
    diagnostic = {"stage": "ADMISSION"}
    try:
        result = observe(diagnostic)
    except BaseException as error:
        print(json.dumps(failure_report(diagnostic, error), sort_keys=True, separators=(",", ":")))
        return 1
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
