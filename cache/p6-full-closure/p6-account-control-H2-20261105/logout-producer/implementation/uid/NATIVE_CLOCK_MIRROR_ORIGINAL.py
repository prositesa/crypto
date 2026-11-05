_CLOCK_PROC: Final = Path("/proc")
_CLOCK_GLOBAL: Final = "kernel-global"
_CLOCK_PROC_MAGIC: Final = 0x9FA0
_CLOCK_DATA_CAP: Final = 1024 * 1024
_CLOCK_OFFSET_CAP: Final = 4096
_CLOCK_READ_CHUNK: Final = 8192
_CLOCK_OPENAT2: Final = 437  # Linux5.6 x86_64 and asm-generic/aarch64 syscall tables.
_CLOCK_RESOLVE: Final = 0x01 | 0x04 | 0x08  # NO_XDEV | NO_SYMLINKS | BENEATH.
_CLOCK_STATFS_SIZE: Final = 120  # Supported LP64 Linux statfs ABI only.
_CLOCK_HOW_SIZE: Final = 24
_CLOCK_WORD_BYTES: Final = 8
_CLOCK_MOUNT_PREFIX: Final = 6
_CLOCK_MOUNT_TAIL: Final = 4
_CLOCK_OFFSET_LINES: Final = 2
_CLOCK_OFFSET_FIELDS: Final = 3
_CLOCK_NS_PER_SECOND: Final = 1_000_000_000
_CLOCK_INODE: Final = r"[1-9][0-9]{0,19}"
_CLOCK_ESCAPES: Final = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}


class _ClockDomainError(ValueError):
    """A fixed refusal; no foreign path, kernel text or errno is exposed."""


class _ClockNativeCall(Protocol):
    argtypes: list[object]
    restype: object

    def __call__(self, *args: object) -> int: ...


def _clock_native() -> tuple[Callable[[int], int], Callable[[int, str, int], int]]:
    """Load libc only at the checked Linux operation boundary; never at import.

    Sources: Linuxv5.6 asm-generic/statfs.h, openat2.h, syscall_64.tbl and
    asm-generic/unistd.h. Unknown ABI or unavailable/denied calls stay HELD.
    """
    import ctypes  # noqa: PLC0415 -- No ctypes/libc operation at application import.

    if (
        sys.platform != "linux"
        or os.uname().machine not in {"x86_64", "aarch64"}
        or ctypes.sizeof(ctypes.c_void_p) != _CLOCK_WORD_BYTES
        or ctypes.sizeof(ctypes.c_long) != _CLOCK_WORD_BYTES
    ):
        raise _ClockDomainError

    class StatFS(ctypes.Structure):
        f_type: int
        _fields_ = [
            ("f_type", ctypes.c_long),
            ("f_bsize", ctypes.c_long),
            ("f_blocks", ctypes.c_ulong),
            ("f_bfree", ctypes.c_ulong),
            ("f_bavail", ctypes.c_ulong),
            ("f_files", ctypes.c_ulong),
            ("f_ffree", ctypes.c_ulong),
            ("f_fsid", ctypes.c_int * 2),
            ("f_namelen", ctypes.c_long),
            ("f_frsize", ctypes.c_long),
            ("f_flags", ctypes.c_long),
            ("f_spare", ctypes.c_long * 4),
        ]

    class OpenHow(ctypes.Structure):
        _fields_ = [
            ("flags", ctypes.c_uint64),
            ("mode", ctypes.c_uint64),
            ("resolve", ctypes.c_uint64),
        ]

    if ctypes.sizeof(StatFS) != _CLOCK_STATFS_SIZE or ctypes.sizeof(OpenHow) != _CLOCK_HOW_SIZE:
        raise _ClockDomainError
    library = ctypes.CDLL(None, use_errno=True)
    fstatfs = cast("_ClockNativeCall", library.fstatfs)
    fstatfs.argtypes = [ctypes.c_int, ctypes.POINTER(StatFS)]
    fstatfs.restype = ctypes.c_int
    syscall = cast("_ClockNativeCall", library.syscall)
    syscall.argtypes = [
        ctypes.c_long,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.POINTER(OpenHow),
        ctypes.c_size_t,
    ]
    syscall.restype = ctypes.c_long

    def fs_type(descriptor: int) -> int:
        value = StatFS()
        if fstatfs(descriptor, ctypes.byref(value)) != 0:
            raise OSError(ctypes.get_errno(), "native proc filesystem unavailable")
        return value.f_type

    def open_at(directory: int, name: str, flags: int) -> int:
        how = OpenHow(flags, 0, _CLOCK_RESOLVE)
        result = syscall(
            _CLOCK_OPENAT2, directory, name.encode("ascii"), ctypes.byref(how), ctypes.sizeof(how)
        )
        if result < 0:
            raise OSError(ctypes.get_errno(), "native proc path unavailable")
        return result

    return fs_type, open_at


def _clock_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink


def _clock_proc_fd(descriptor: int, fs_type: Callable[[int], int]) -> os.stat_result:
    info = os.fstat(descriptor)
    if fs_type(descriptor) != _CLOCK_PROC_MAGIC:
        raise _ClockDomainError
    return info


def _clock_read_fd(descriptor: int, cap: int) -> bytes:
    data = bytearray()
    while len(data) <= cap:
        part = os.read(descriptor, min(_CLOCK_READ_CHUNK, cap + 1 - len(data)))
        if not part:
            return bytes(data)
        data.extend(part)
    raise _ClockDomainError


def _clock_data_fd(descriptor: int, cap: int, fs_type: Callable[[int], int]) -> bytes:
    before = _clock_proc_fd(descriptor, fs_type)
    if not stat.S_ISREG(before.st_mode):
        raise _ClockDomainError
    value = _clock_read_fd(descriptor, cap)
    if _clock_identity(os.fstat(descriptor)) != _clock_identity(before):
        raise _ClockDomainError
    return value


def _clock_data(
    directory: int,
    name: str,
    cap: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> bytes:
    fs_type, open_at = native
    descriptor = open_at(
        directory, name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    )
    try:
        return _clock_data_fd(descriptor, cap, fs_type)
    finally:
        os.close(descriptor)


def _clock_link_fd(descriptor: int, fs_type: Callable[[int], int]) -> str:
    before = _clock_proc_fd(descriptor, fs_type)
    if not stat.S_ISLNK(before.st_mode):
        raise _ClockDomainError
    # Empty-path readlinkat reads this held proc symlink, not a new pathname.
    value = os.readlink("", dir_fd=descriptor)
    if _clock_identity(os.fstat(descriptor)) != _clock_identity(before):
        raise _ClockDomainError
    return value


def _clock_link(
    directory: int,
    name: str,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> str:
    fs_type, open_at = native
    descriptor = open_at(directory, name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        return _clock_link_fd(descriptor, fs_type)
    finally:
        os.close(descriptor)


def _clock_open_feature(
    directory: int, name: str, flags: int, open_at: Callable[[int, str, int], int]
) -> int | None:
    # Only failed native LOOKUP may establish absence; readlink/read failures
    # after a successful open (including ENOENT) must remain refusals.
    try:
        return open_at(directory, name, flags)
    except OSError as error:
        if error.errno != errno.ENOENT:
            raise
        return None


def _clock_ns_value(value: str, kind: str) -> str:
    if re.fullmatch(re.escape(kind) + r":\[" + _CLOCK_INODE + r"\]", value) is None:
        raise _ClockDomainError
    return value


def _clock_path(value: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        if value[index] == "\\":
            code = value[index + 1 : index + 4]
            if code not in _CLOCK_ESCAPES:
                raise _ClockDomainError
            output.append(_CLOCK_ESCAPES[code])
            index += 4
        else:
            output.append(value[index])
            index += 1
    result = "".join(output)
    if (
        not result.startswith("/")
        or "\x00" in result
        or (result != "/" and any(part in {"", ".", ".."} for part in result.split("/")[1:]))
    ):
        raise _ClockDomainError
    return result


def _clock_mount_row(line: str) -> tuple[int, int, tuple[int, int], str, str, str]:
    fields = line.split()
    if len(fields) < _MOUNT_FIELDS or fields.count("-") != 1:
        raise _ClockDomainError
    separator = fields.index("-")
    if separator < _CLOCK_MOUNT_PREFIX or len(fields) != separator + _CLOCK_MOUNT_TAIL:
        raise _ClockDomainError
    if (
        re.fullmatch(r"[1-9][0-9]*", fields[0]) is None
        or re.fullmatch(r"[0-9]+", fields[1]) is None
    ):
        raise _ClockDomainError
    if re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None:
        raise _ClockDomainError
    major, minor = fields[2].split(":")
    return (
        int(fields[0]),
        int(fields[1]),
        (int(major), int(minor)),
        _clock_path(fields[3]),
        _clock_path(fields[4]),
        fields[separator + 1],
    )


def _clock_under(path: str, ancestor: str) -> bool:
    return path == ancestor or path.startswith(ancestor.rstrip("/") + "/")


def _clock_mounts(
    data: bytes, pid: int, device: int
) -> tuple[int, int, tuple[int, int], str, str, str]:
    """Pure mount DATA; only the descriptor-guarded caller establishes authority."""
    text = data.decode("utf-8")
    if not text or not text.endswith("\n"):
        raise _ClockDomainError
    rows = [_clock_mount_row(line) for line in text.splitlines()]
    if len({row[0] for row in rows}) != len(rows):
        raise _ClockDomainError
    proc = [row for row in rows if row[4] == "/proc"]
    if len(proc) != 1 or proc[0][3] != "/" or proc[0][5] != "proc":
        raise _ClockDomainError
    if proc[0][2] != (os.major(device), os.minor(device)):
        raise _ClockDomainError
    targets = (f"/proc/{pid}", "/proc/self")
    for row in rows:
        if any(_clock_under(row[4], target) for target in targets):
            raise _ClockDomainError
        if any(_clock_under(target, row[4]) for target in targets) and row[4] not in {"/", "/proc"}:
            raise _ClockDomainError
    return proc[0]


def _clock_status(data: bytes, pid: int) -> None:
    found: dict[bytes, bytes] = {}
    for line in data.splitlines():
        name, separator, value = line.partition(b":")
        if name in {b"Pid", b"Tgid"}:
            if not separator or name in found:
                raise _ClockDomainError
            found[name] = value.strip()
    if found != {b"Pid": str(pid).encode("ascii"), b"Tgid": str(pid).encode("ascii")}:
        raise _ClockDomainError


def _clock_offsets(data: bytes) -> bytes:
    lines = [line.split() for line in data.splitlines()]
    if len(lines) != _CLOCK_OFFSET_LINES or {line[0] for line in lines if line} != {
        b"monotonic",
        b"boottime",
    }:
        raise _ClockDomainError
    for line in lines:
        if (
            len(line) != _CLOCK_OFFSET_FIELDS
            or re.fullmatch(rb"-?[0-9]+", line[1]) is None
            or (
                re.fullmatch(rb"[0-9]+", line[2]) is None
                or not 0 <= int(line[2]) < _CLOCK_NS_PER_SECOND
            )
        ):
            raise _ClockDomainError
    return data


def _clock_features(
    process: int,
    namespaces: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> tuple[str | None, str | None, bytes | None]:
    fs_type, open_at = native
    links: list[str | None] = []
    for name in ("time", "time_for_children"):
        descriptor = _clock_open_feature(
            namespaces, name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, open_at
        )
        if descriptor is None:
            links.append(None)
        else:
            try:
                links.append(_clock_ns_value(_clock_link_fd(descriptor, fs_type), "time"))
            finally:
                os.close(descriptor)
    descriptor = _clock_open_feature(
        process,
        "timens_offsets",
        os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
        open_at,
    )
    offsets = None
    if descriptor is not None:
        try:
            offsets = _clock_offsets(_clock_data_fd(descriptor, _CLOCK_OFFSET_CAP, fs_type))
        finally:
            os.close(descriptor)
    return links[0], links[1], offsets


def _clock_feature_domain(
    before: tuple[str | None, str | None, bytes | None],
    after: tuple[str | None, str | None, bytes | None],
) -> str:
    """Pure snapshot DATA; not a way to skip native proc or mint a domain token."""
    if before != after:
        raise _ClockDomainError
    if before == (None, None, None):
        return _CLOCK_GLOBAL
    current, child, offsets = before
    if current is None or child is None or offsets is None:
        raise _ClockDomainError
    _clock_ns_value(child, "time")  # A legitimate child namespace may differ.
    _clock_offsets(offsets)
    return _clock_ns_value(current, "time")


def _clock_context(
    descriptors: tuple[int, int, int],
    pid: int,
    native: tuple[Callable[[int], int], Callable[[int, str, int], int]],
) -> tuple[object, ...]:
    root, process, namespaces = descriptors
    fs_type, _open_at = native
    identities = tuple(_clock_identity(_clock_proc_fd(fd, fs_type)) for fd in descriptors)
    if any(not stat.S_ISDIR(os.fstat(fd).st_mode) for fd in descriptors):
        raise _ClockDomainError
    paths = (
        _CLOCK_PROC.lstat(),
        os.stat(str(pid), dir_fd=root, follow_symlinks=False),
        os.stat("ns", dir_fd=process, follow_symlinks=False),
    )
    if tuple(_clock_identity(info) for info in paths) != identities:
        raise _ClockDomainError
    if _clock_link(root, "self", native) != str(pid) or os.getpid() != pid:
        raise _ClockDomainError
    _clock_status(_clock_data(process, "status", _CLOCK_DATA_CAP, native), pid)
    return (
        *identities,
        str(pid),
        _clock_ns_value(_clock_link(namespaces, "mnt", native), "mnt"),
        _clock_ns_value(_clock_link(namespaces, "user", native), "user"),
    )


def _clock_domain() -> str:
    """Actual native context or HELD; no uname/version-based unsupported fallback."""
    if sys.platform != "linux":
        raise _ClockDomainError
    native = _clock_native()
    fs_type, open_at = native
    descriptors: list[int] = []
    try:
        root = os.open(_CLOCK_PROC, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        descriptors.append(root)
        _clock_proc_fd(root, fs_type)
        pid = os.getpid()
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        process = open_at(root, str(pid), flags)
        descriptors.append(process)
        namespaces = open_at(process, "ns", flags | os.O_PATH)
        descriptors.append(namespaces)
        held = root, process, namespaces
        before = _clock_context(held, pid, native)
        mounts_before = _clock_data(process, "mountinfo", _CLOCK_DATA_CAP, native)
        _clock_mounts(mounts_before, pid, os.fstat(root).st_dev)
        features_before = _clock_features(process, namespaces, native)
        features_after = _clock_features(process, namespaces, native)
        mounts_after = _clock_data(process, "mountinfo", _CLOCK_DATA_CAP, native)
        _clock_mounts(mounts_after, pid, os.fstat(root).st_dev)
        if mounts_before != mounts_after or _clock_context(held, pid, native) != before:
            raise _ClockDomainError
        return _clock_feature_domain(features_before, features_after)
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)

