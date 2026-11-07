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
