
def _native_namespace_view():
    """Fixed native self view. Metadata only; outer Root/birth/boot checks remain mandatory."""
    import ctypes
    import errno
    import os
    import re
    import stat

    held = []
    directories = []
    proc_magic, ns_magic = 0x9FA0, 0x6E736673

    def refuse():
        raise ValueError("NATIVE_NAMESPACE_VIEW_REFUSED")

    def identity(meta):
        return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid)

    def filesystem(fd, expected):
        library = ctypes.CDLL(None, use_errno=True)
        storage = ctypes.create_string_buffer(256)
        if (ctypes.sizeof(ctypes.c_long) != 8
                or library.fstatfs(fd, ctypes.byref(storage)) != 0
                or ctypes.c_long.from_buffer(storage).value != expected):
            refuse()

    def directory(name, parent=None):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(name, flags) if parent is None else os.open(name, flags, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
            name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISDIR(before.st_mode) or identity(before) != identity(named):
            refuse()
        directories.append((fd, name, parent, identity(before)))
        return fd

    def check_directories():
        for fd, name, parent, expected in directories:
            named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
                name, dir_fd=parent, follow_symlinks=False)
            if identity(os.fstat(fd)) != expected or identity(named) != expected:
                refuse()

    def link_identity(parent, name):
        before = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISLNK(before.st_mode):
            refuse()
        fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=parent)
        held.append(fd)
        filesystem(fd, ns_magic)
        native = os.fstat(fd)
        if not stat.S_ISREG(native.st_mode) or native.st_dev < 0 or native.st_ino <= 0:
            refuse()
        named = os.stat(name, dir_fd=parent)
        if ((native.st_dev, native.st_ino) != (named.st_dev, named.st_ino)
                or identity(before) != identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
                or identity(native) != identity(os.fstat(fd))):
            refuse()
        return {"dev": native.st_dev, "ino": native.st_ino}

    def missing(parent, name):
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError as error:
            if error.errno != errno.ENOENT:
                raise
            return True
        return False

    def offsets(parent):
        fd = os.open("timens_offsets", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC |
                     os.O_NONBLOCK, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            refuse()
        raw = bytearray()
        while len(raw) <= 4096:
            piece = os.read(fd, min(4097 - len(raw), 4096))
            if not piece:
                break
            raw.extend(piece)
        if (len(raw) > 4096 or identity(before) != identity(os.fstat(fd))
                or identity(before) != identity(os.stat("timens_offsets", dir_fd=parent,
                                                        follow_symlinks=False))):
            refuse()
        result = {}
        for line in raw.decode("ascii").splitlines():
            parts = line.split()
            if (len(parts) != 3 or parts[0] not in {"monotonic", "boottime"}
                    or parts[0] in result or re.fullmatch(r"-?(?:0|[1-9][0-9]*)", parts[1]) is None
                    or re.fullmatch(r"(?:0|[1-9][0-9]*)", parts[2]) is None):
                refuse()
            seconds, nanoseconds = int(parts[1]), int(parts[2])
            if not 0 <= nanoseconds < 1000000000:
                refuse()
            result[parts[0]] = {"seconds": seconds, "nanoseconds": nanoseconds}
        if set(result) != {"monotonic", "boottime"}:
            refuse()
        return result

    try:
        proc = directory("/proc")
        process = directory(str(os.getpid()), proc)
        ns = directory("ns", process)
        mandatory = {name: link_identity(ns, name) for name in ("pid", "user", "mnt")}
        absent = (missing(ns, "time"), missing(ns, "time_for_children"),
                  missing(process, "timens_offsets"))
        if all(absent):
            time_view = {"state": "LSTAT_ABSENT", "paths": ["ns/time", "ns/time_for_children",
                                                            "timens_offsets"]}
        elif any(absent):
            refuse()
        else:
            current, children = link_identity(ns, "time"), link_identity(ns, "time_for_children")
            if current != children:
                refuse()
            time_view = {"state": "OBSERVED", "time": current, "time_for_children": children,
                         "offsets": offsets(process)}
        check_directories()
        if mandatory != {name: link_identity(ns, name) for name in ("pid", "user", "mnt")}:
            refuse()
        final_absent = (missing(ns, "time"), missing(ns, "time_for_children"),
                        missing(process, "timens_offsets"))
        if final_absent != absent:
            refuse()
        if not any(absent):
            if (time_view["time"] != link_identity(ns, "time")
                    or time_view["time_for_children"] != link_identity(ns, "time_for_children")
                    or time_view["offsets"] != offsets(process)):
                refuse()
        check_directories()
        result = {"format": "linux-gate.native-namespace-view.v1", "mandatory": mandatory,
                  "time_interface": time_view}
    finally:
        failure = None
        for fd in reversed(held):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise ValueError("NATIVE_NAMESPACE_FD_RETIREMENT_UNCONFIRMED") from failure
    return result

import hashlib, io, json, os, re, select, stat, sys, tarfile, time
arguments = sys.argv[1:]
if len(arguments) not in (4, 5):
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
run, binding_sha, expected_dev, expected_ino = arguments[:4]
ttl_case = len(arguments) == 5
if ttl_case and arguments[4] != "brain-b6-signin-ttl":
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
role_seconds = 1200 if ttl_case else 180
if not expected_dev.isdecimal() or not expected_ino.isdecimal():
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
expected_identity = (int(expected_dev), int(expected_ino))
if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
if sys.version_info[:3] != (3, 14, 8):
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", run) is None:
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
if re.fullmatch(r"[0-9a-f]{64}", binding_sha) is None:
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
# Own native process/session identity, never a caller-supplied process group.
if os.getpgrp() != os.getpid():
    os.setsid()
if os.getpgrp() != os.getpid() or os.getsid(0) != os.getpid():
    raise SystemExit("ROOT_ROLE_PROCESS_OWNER_REFUSED")
try:
    os.fstat(3)
except OSError as error:
    if error.errno != 9:
        raise
else:
    raise SystemExit("ROOT_ROLE_TIMER_DESCRIPTOR_REFUSED")
owned = []
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC

def refuse():
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")

def check_timer():
    if select.select([3], [], [], 0)[0]:
        refuse()

def close_owned(fd):
    owned.remove(fd)
    os.close(fd)

def pairs(items):
    result = {}
    for name, value in items:
        if name in result:
            refuse()
        result[name] = value
    return result

def identity(meta):
    return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid,
            meta.st_nlink, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)

def read(parent, name, limit, immutable=False):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                 dir_fd=parent)
    owned.append(fd)
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_gid != 0:
        refuse()
    if before.st_nlink != 1 or before.st_mode & 0o022 or not 0 < before.st_size <= limit:
        refuse()
    if immutable:
        os.fchmod(fd, 0o444)
        before = os.fstat(fd)
    chunks = []
    size = 0
    while chunk := os.read(fd, 65536):
        check_timer()
        size += len(chunk)
        if size > before.st_size:
            refuse()
        chunks.append(chunk)
    if size != before.st_size or identity(os.fstat(fd)) != identity(before):
        refuse()
    if identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity(before):
        refuse()
    close_owned(fd)
    return b"".join(chunks)

def path_ok(name):
    return (type(name) is str and name.isascii() and name and "\\" not in name
            and all(part not in ("", ".", "..") for part in name.split("/"))
            and all(ord(char) >= 32 and ord(char) < 127 for char in name))

def approved_payload_rows(binding, body):
    if type(body) is not dict or body.get("case") != "brain-cli-approved-installed":
        return False
    leaf = "claude-cli-2.1.292-approved.tar.gz"
    expected = {"size": 110318926,
                "sha256": "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"}
    if (binding["format"] != "linux-gate.release-native-bootstrap-binding.v1"
            or body.get("format") != "linux-gate.release-native-payload.v1"
            or body.get("artifacts") != binding["payload"]
            or type(binding["payload"]) is not dict
            or set(binding["payload"]) != {"release-inputs.json", leaf}
            or binding["payload"].get(leaf) != expected):
        refuse()
    return True

def rows_ok(rows, approved=False):
    if type(rows) is not dict or not rows or len(rows) > 20000:
        refuse()
    for name, row in rows.items():
        if not path_ok(name) or type(row) is not dict or set(row) != {"size", "sha256"}:
            refuse()
        large = (approved and name == "claude-cli-2.1.292-approved.tar.gz"
                 and row == {"size": 110318926,
                             "sha256": ("aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e7"
                                        "85a3944f5a69568")})
        if (type(row["size"]) is not int or row["size"] < 0
                or (row["size"] > 33554432 and not large)):
            refuse()
        if type(row["sha256"]) is not str or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None:
            refuse()

def unpack(parent, target, packed, rows, mode, approved=False):
    # No extract/extractall: every path, type, length and byte digest is closed.
    rows_ok(rows, approved)
    expected_dirs = {"/".join(name.split("/")[:i]) for name in rows
                     for i in range(1, len(name.split("/")))}
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if len(names) != len(set(names)) or set(names) != set(rows) | expected_dirs:
            refuse()
        for member in members:
            if member.name in expected_dirs:
                if not member.isdir():
                    refuse()
            elif not member.isfile() or member.size != rows[member.name]["size"]:
                refuse()
            if member.linkname or member.issparse():
                refuse()
        check_timer()
        os.mkdir(target, 0o700, dir_fd=parent)
        root = os.open(target, flags, dir_fd=parent)
        owned.append(root)
        for name in sorted(expected_dirs, key=lambda value: (value.count("/"), value)):
            current = root
            for part in name.split("/"):
                try:
                    os.mkdir(part, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
                previous = current
                current = os.open(part, flags, dir_fd=current)
                owned.append(current)
                if previous != root:
                    close_owned(previous)
            close_owned(current)
        for member in members:
            if member.name in expected_dirs:
                continue
            check_timer()
            current = root
            parts = member.name.split("/")
            for part in parts[:-1]:
                previous = current
                current = os.open(part, flags, dir_fd=current)
                owned.append(current)
                if previous != root:
                    close_owned(previous)
            source = archive.extractfile(member)
            if source is None:
                refuse()
            with source:
                data = source.read(member.size + 1)
            if (len(data) != member.size
                    or hashlib.sha256(data).hexdigest() != rows[member.name]["sha256"]):
                refuse()
            fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                         os.O_CLOEXEC, mode, dir_fd=current)
            owned.append(fd)
            left = memoryview(data)
            while left:
                written = os.write(fd, left)
                if written <= 0:
                    refuse()
                left = left[written:]
            os.fchmod(fd, mode)
            os.fsync(fd)
            close_owned(fd)
            if current != root:
                close_owned(current)
        os.fsync(root)
        close_owned(root)
try:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    owned.append(timer)
    if timer != 3:
        refuse()
    os.timerfd_settime_ns(timer, initial=role_seconds * 1000000000, interval=0)
    parent = os.open("/", flags)
    owned.append(parent)
    for name in (None, "scratch", "linux-gate-installed-role", run):
        if name is not None:
            child = os.open(name, flags, dir_fd=parent)
            owned.append(child)
            before = os.fstat(child)
            after = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                refuse()
            parent = child
        meta = os.fstat(parent)
        if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != 0 or meta.st_gid != 0
                or meta.st_mode & 0o022):
            refuse()
        if name in ("linux-gate-installed-role", run) and stat.S_IMODE(meta.st_mode) != 0o700:
            refuse()
    actual = os.fstat(parent)
    if (actual.st_dev, actual.st_ino) != expected_identity:
        refuse()
    stage = json.loads(read(parent, "staging.json", 4096), object_pairs_hook=pairs)
    if type(stage) is not dict or set(stage) != {"format", "run", "dev", "ino"}:
        refuse()
    if stage["format"] != "linux-gate.role-staging.v1" or stage["run"] != run:
        refuse()
    if type(stage["dev"]) is not int or type(stage["ino"]) is not int:
        refuse()
    if (stage["dev"], stage["ino"]) != expected_identity:
        refuse()
    # This is the actual initial process, and exec preserves this native identity.
    with open("/proc/self/stat", encoding="ascii") as proc:
        fields = proc.read(4096).rpartition(") ")[2].split()
    if len(fields) <= 19 or not fields[19].isdecimal() or int(fields[19]) <= 0:
        refuse()
    with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as proc:
        boot_id = proc.read(128).strip()
    if re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot_id) is None:
        refuse()
    native_owner = {
        "format": "linux-gate.role-bootstrap-owner.v1", "run": run,
        "dev": actual.st_dev, "ino": actual.st_ino,
        "pid": os.getpid(), "pgid": os.getpgrp(), "session": os.getsid(0),
        "start_ticks": int(fields[19]), "boot_id": boot_id,
        "namespaces": _native_namespace_view(),
    }
    encoded_owner = json.dumps(native_owner, sort_keys=True, separators=(",", ":")).encode("ascii")
    owner_fd = os.open("bootstrap-owner.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                       os.O_NOFOLLOW | os.O_CLOEXEC, 0o444, dir_fd=parent)
    owned.append(owner_fd)
    left = memoryview(encoded_owner)
    while left:
        check_timer()
        written = os.write(owner_fd, left)
        if written <= 0:
            refuse()
        left = left[written:]
    os.fchmod(owner_fd, 0o444)
    os.fsync(owner_fd)
    os.fsync(parent)
    close_owned(owner_fd)
    raw = read(parent, "binding.json", 4194304)
    if hashlib.sha256(raw).hexdigest() != binding_sha:
        refuse()
    binding = json.loads(raw, object_pairs_hook=pairs)
    fields = {"format", "source", "payload", "pack_sha256", "payload_sha256",
              "role_manifest_sha256"}
    if type(binding) is not dict or set(binding) != fields:
        refuse()
    if binding["format"] not in ("linux-gate.role-bootstrap-binding.v1",
                                  "linux-gate.release-native-bootstrap-binding.v1"):
        refuse()
    role_manifest = read(parent, "role-payload.json", 2097152, immutable=True)
    if hashlib.sha256(role_manifest).hexdigest() != binding["role_manifest_sha256"]:
        refuse()
    manifest_body = json.loads(role_manifest, object_pairs_hook=pairs)
    if (type(manifest_body) is not dict
            or ttl_case != (manifest_body.get("case") == "brain-b6-signin-ttl")):
        refuse()
    source_pack = read(parent, "snapshot.tar.gz", 268435456)
    payload_pack = read(parent, "payload.tar.gz", 134217728)
    if hashlib.sha256(source_pack).hexdigest() != binding["pack_sha256"]:
        refuse()
    if hashlib.sha256(payload_pack).hexdigest() != binding["payload_sha256"]:
        refuse()
    unpack(parent, "source", source_pack, binding["source"], 0o644)
    unpack(parent, "payload", payload_pack, binding["payload"], 0o444,
           approved=approved_payload_rows(binding, manifest_body))
    # The fixed invocation cannot run a caller-supplied command, module or descriptor.
    os.chdir("/scratch/linux-gate-installed-role/" + run + "/source")
    remaining = []
    for fd in reversed(owned):
        if fd != timer:
            try:
                os.close(fd)
            except OSError:
                remaining.append(fd)
    owned = [timer]
    if remaining:
        refuse()
    check_timer()
    os.set_inheritable(timer, True)
    os.execve(sys.executable, (sys.executable, "-I", "-B", "work/scripts/linux_gate.py",
                              "router-role-inner", "--run", run),
              {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/"})
finally:
    failed = False
    for fd in reversed(owned):
        try:
            os.close(fd)
        except OSError:
            failed = True
    if failed:
        raise SystemExit("ROOT_ROLE_SOURCE_FD_RETIREMENT_UNCONFIRMED")
