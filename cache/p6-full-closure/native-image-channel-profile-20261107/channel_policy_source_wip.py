
# Expected-peer transport DATA only. Neither this record nor its hash approves a slot.
_CHANNEL_DIRECTORY: Final = Path("/run/trader-sbox-channel")
_CHANNEL_BYTES: Final = (
    json.dumps(
        {
            "format": "trader.sbox-channel.policy.v1",
            "peer_mode": "uid",
            "peer_uid": 1010,
            "socket_path": "/run/trader-sbox/sbox.sock",
            "frame_deadline_ms": 1000,
            "max_frame_bytes": 65536,
            "core_connections": 6,
            "purposes": ["gate.read", "stream.attach"],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("ascii")
    + b"\n"
)


def _channel_native(k: Kernel) -> tuple[tuple[str, int, int, int, str], bytes]:
    """Use the actual own IMAGE Role; no body field can supply this provenance."""
    require_root()
    if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
        raise ImageError("IMAGE channel native Root refused")
    own = k.image_role_identity(os.getpid())
    with _role_transaction() as directory:
        record, raw, _identity = _role_read(directory)
        if (
            record["stage"] != "LIVE"
            or record["role"] != "vps"
            or (record["boot_id"], record["pid"], record["start_ticks"],
                record["parent_pid"], record["namespace"]) != own
            or own[1] != os.getpid()
            or not _role_owner_live(k, record)
        ):
            raise ImageError("IMAGE channel own Role refused")
    return own, raw


class _ImageChannelPolicy:
    """One nonblocking Root publication transaction held for the supervisor lifetime.

    All process facts come from the native IMAGE kernel. The closed file body
    describes only transport. A stale file is never a health/slot/consent proof.
    """

    def __init__(self, k: Kernel) -> None:
        self.kernel = k
        self.native, self.role = _channel_native(k)
        self.fds: list[int] = []
        self.directories: list[tuple[int, str, int | None, tuple[int, ...]]] = []
        self.directory = -1
        self.lock = -1
        self.lock_identity: tuple[int, ...] | None = None
        self.publication: tuple[int, ...] | None = None
        self.closed = False
        try:
            root = self._directory("/")
            run = self._directory("run", root)
            created = False
            try:
                os.mkdir("trader-sbox-channel", 0o750, dir_fd=run)
                created = True  # The actual successful mkdir, never caller input.
            except FileExistsError:
                pass
            fd = os.open("trader-sbox-channel", os.O_RDONLY | os.O_DIRECTORY
                         | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=run)
            self.fds.append(fd)
            before = os.fstat(fd)
            named = os.stat("trader-sbox-channel", dir_fd=run, follow_symlinks=False)
            if not stat.S_ISDIR(before.st_mode) or _role_stat(before) != _role_stat(named):
                raise ImageError("IMAGE channel directory identity refused")
            if created:
                if before.st_uid != 0 or before.st_gid != 0 or before.st_mode & 0o027:
                    raise ImageError("IMAGE channel new directory refused")
                os.fchown(fd, 0, CORE_UID)
                os.fchmod(fd, 0o750)
                os.fsync(fd)
                os.fsync(run)
            info = os.fstat(fd)
            if (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) != (0, CORE_UID, 0o750):
                raise ImageError("IMAGE channel protected directory refused")
            self.directories.append((fd, "trader-sbox-channel", run, _role_stat(info)))
            self.directory = fd
            self.lock = os.open("policy.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW
                                | os.O_CLOEXEC, 0o600, dir_fd=fd)
            self.fds.append(self.lock)
            lock = os.fstat(self.lock)
            self.lock_identity = _role_stat(lock)
            if (not stat.S_ISREG(lock.st_mode)
                    or (lock.st_uid, lock.st_gid, lock.st_nlink, stat.S_IMODE(lock.st_mode))
                    != (0, 0, 1, 0o600)
                    or _role_stat(os.stat("policy.lock", dir_fd=fd, follow_symlinks=False))
                    != self.lock_identity):
                raise ImageError("IMAGE channel lock refused")
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._check()
        except BaseException as original:
            try:
                self.close()
            except BaseException as cleanup:
                raise ImageError("IMAGE channel setup retirement unconfirmed") from BaseExceptionGroup(
                    "channel setup and retirement failures", [original, cleanup]
                )
            raise

    def _directory(self, name: str, parent: int | None = None) -> int:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(name, flags) if parent is None else os.open(name, flags, dir_fd=parent)
        self.fds.append(fd)
        info = os.fstat(fd)
        named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
            name, dir_fd=parent, follow_symlinks=False
        )
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
                or _role_stat(info) != _role_stat(named)):
            raise ImageError("IMAGE channel ancestor refused")
        self.directories.append((fd, name, parent, _role_stat(info)))
        return fd

    def _check(self) -> None:
        if self.closed or _channel_native(self.kernel) != (self.native, self.role):
            raise ImageError("IMAGE channel native lifetime changed")
        for fd, name, parent, expected in self.directories:
            named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
                name, dir_fd=parent, follow_symlinks=False
            )
            if _role_stat(os.fstat(fd)) != expected or _role_stat(named) != expected:
                raise ImageError("IMAGE channel directory changed")
        if self.lock_identity is not None and (
            _role_stat(os.fstat(self.lock)) != self.lock_identity
            or _role_stat(os.stat("policy.lock", dir_fd=self.directory, follow_symlinks=False))
            != self.lock_identity
        ):
            raise ImageError("IMAGE channel lock changed")

    def _read(self) -> tuple[bytes, tuple[int, ...]] | None:
        try:
            fd = os.open("policy.json", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
                         | os.O_CLOEXEC, dir_fd=self.directory)
        except FileNotFoundError:
            return None
        try:
            before = os.fstat(fd)
            identity = _role_stat(before)
            if (not stat.S_ISREG(before.st_mode)
                    or (before.st_uid, before.st_gid, before.st_nlink, stat.S_IMODE(before.st_mode))
                    != (0, CORE_UID, 1, 0o440)):
                raise ImageError("IMAGE channel policy custody refused")
            raw = os.read(fd, MAX_META + 1)
            if (len(raw) > MAX_META or raw != _CHANNEL_BYTES
                    or identity != _role_stat(os.fstat(fd))
                    or identity != _role_stat(os.stat("policy.json", dir_fd=self.directory,
                                                     follow_symlinks=False))):
                raise ImageError("IMAGE channel policy bytes or identity refused")
            return raw, identity
        finally:
            os.close(fd)

    def publish(self) -> None:
        self._check()
        previous = self._read()
        name = ".policy-" + secrets.token_hex(16)
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                     | os.O_CLOEXEC, 0o440, dir_fd=self.directory)
        identity: tuple[int, ...] | None = None
        try:
            os.fchown(fd, 0, CORE_UID)
            os.fchmod(fd, 0o440)
            identity = _role_stat(os.fstat(fd))
            data = memoryview(_CHANNEL_BYTES)
            while data:
                count = os.write(fd, data)
                if count <= 0:
                    raise ImageError("IMAGE channel write refused")
                data = data[count:]
            os.fsync(fd)
            self._check()
            if self._read() != previous:
                raise ImageError("IMAGE channel previous publication changed")
            os.replace(name, "policy.json", src_dir_fd=self.directory, dst_dir_fd=self.directory)
            self.publication = identity
            os.fsync(self.directory)
            if self._read() != (_CHANNEL_BYTES, identity):
                raise ImageError("IMAGE channel publication unconfirmed")
            self._check()
        except BaseException as original:
            try:
                self._withdraw()
            except BaseException as cleanup:
                raise ImageError("IMAGE channel publication retirement unconfirmed") from BaseExceptionGroup(
                    "channel publication and retirement failures", [original, cleanup]
                )
            raise
        finally:
            try:
                os.close(fd)
            finally:
                try:
                    remaining = os.stat(name, dir_fd=self.directory, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    if identity is None or _role_stat(remaining) != identity:
                        raise ImageError("IMAGE channel temporary identity changed")
                    os.unlink(name, dir_fd=self.directory)
                    os.fsync(self.directory)

    def _withdraw(self) -> None:
        if self.publication is None:
            return
        self._check()
        observed = self._read()
        if observed is not None and observed != (_CHANNEL_BYTES, self.publication):
            raise ImageError("IMAGE channel foreign publication preserved")
        if observed is not None:
            os.unlink("policy.json", dir_fd=self.directory)
        os.fsync(self.directory)
        try:
            os.stat("policy.json", dir_fd=self.directory, follow_symlinks=False)
        except FileNotFoundError:
            self.publication = None
        else:
            raise ImageError("IMAGE channel retirement unconfirmed")

    def close(self) -> None:
        if self.closed:
            return
        errors: list[BaseException] = []
        try:
            self._withdraw()
        except BaseException as error:
            errors.append(error)
        self.closed = True
        # Each actual descriptor is attempted once, even after another failure.
        while self.fds:
            fd = self.fds.pop()
            try:
                os.close(fd)
            except OSError as error:
                errors.append(error)
        if errors:
            raise ImageError("IMAGE channel retirement unconfirmed") from BaseExceptionGroup(
                "channel retirement failures", errors
            )

