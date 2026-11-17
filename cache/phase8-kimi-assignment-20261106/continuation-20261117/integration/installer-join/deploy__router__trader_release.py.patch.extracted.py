The one named exception is the B10 CLI intake: a provider word from the closed
CLI_PROVIDERS table, whose bundle is stored as DATA for the root installer and is
never unpacked, installed or executed here.
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, fields, replace
from typing import TYPE_CHECKING, BinaryIO, Final, NoReturn, Protocol
# B10 deploy-side CLI bundle intake (brain PLAN B10 "CLI bundles"). Deploy only receives and
# records bytes; the root installer verifies, unpacks and owns the installed truth.
# The intake child of RELEASES is neither a stage nor a release version, so _records skips it.
CLI_INTAKE: Final = "cli-intake"
# Closed provider table; Phase 8 extends exactly this set in the same hunk.
CLI_PROVIDERS: Final = frozenset({"claude_cli"})
# The builder's fixed gzip envelope, scripts/deploy/verify_claude_bundle.py GZIP_HEADER.
CLI_GZIP_HEADER: Final = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"
CLI_PENDING: Final = "ROOT_INSTALL_PENDING"
CLI_BUNDLE: Final = "bundle.tar.gz"
CLI_RECORD: Final = "record.json"
_CLI_FIELDS: Final = frozenset(
    {"v", "provider", "version", "bundle_sha256", "bundle_bytes", "state"}
)
def _cli_provider(value: object) -> str:
    if type(value) is not str or value not in CLI_PROVIDERS:
        raise ReleaseError("CLI_PROVIDER_REFUSED")
    return value


        ("cli-list",),
    if len(words) == TRIPLE and words[0] == "cli-install":
        _cli_provider(words[1])
        _version(words[2])
        return words
def _cli_child(parent: _CliDirectory, name: str) -> _CliDirectory | None:
    """Open an existing fixed intake child; a link, file or foreign owner is refused."""
    return parent.child(name) if name in parent.names() else None


def _cli_make(parent: _CliDirectory, name: str) -> _CliDirectory:
    found = _cli_child(parent, name)
    if found is not None:
        return found
    created = parent.create(name)
    try:
        os.fsync(parent.fd)
    except BaseException as error:
        parent.resources.remember(error)
        created.close()
        raise
    return created


def _cli_record(candidate: Directory, provider: str, version: str) -> dict[str, object]:
    """One published intake directory: the closed record and its bundle's owned size."""
    if candidate.names() != sorted((CLI_BUNDLE, CLI_RECORD)):
        raise ReleaseError("CLI_INTAKE_CHANGED")
    row = rm.json_object(candidate.read(CLI_RECORD, rm.MAX_MANIFEST), rm.MAX_MANIFEST)
    if (
        set(row) != _CLI_FIELDS
        or type(row["v"]) is not int
        or row["v"] != 1
        or row["provider"] != provider
        or row["version"] != version
        or row["state"] != CLI_PENDING
    ):
        raise ReleaseError("CLI_RECORD_REFUSED")
    _hash(row["bundle_sha256"])
    size = rm.integer(row["bundle_bytes"], len(CLI_GZIP_HEADER) + 1, rm.MAX_BUNDLE)
    info = os.stat(CLI_BUNDLE, dir_fd=candidate.fd, follow_symlinks=False)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != candidate.owner
        or info.st_nlink != 1
        or info.st_mode & 0o022
        or info.st_size != size
    ):
        raise ReleaseError("CLI_INTAKE_CHANGED")
    return row


def _cli_existing(
    versions: _CliDirectory, provider: str, version: str, bundle_hash: str
) -> dict[str, object]:
    """The same bytes are idempotent; other bytes for this provider and version are refused."""
    candidate = versions.child(version)
    try:
        row = _cli_record(candidate, provider, version)
        if row["bundle_sha256"] != bundle_hash:
            raise ReleaseError("CLI_VERSION_COLLISION")  # noqa: TRY301 - guard participates in original-error custody.
        if rm.digest(candidate.read(CLI_BUNDLE, rm.MAX_BUNDLE)) != bundle_hash:
            raise ReleaseError("CLI_INTAKE_CHANGED")  # noqa: TRY301 - same boundary.
    except BaseException as error:
        versions.resources.remember(error)
        raise
    else:
        return row
    finally:
        candidate.close()


@dataclass(frozen=True, slots=True)
class _CliIntakeFailure:
    """Closed nonsecret evidence; unknown inode identity never permits deletion."""

    phase: str
    stage: str | None
    version: str | None
    identity: tuple[int, int] | None
    cleanup_failed: bool
    resources: tuple[str, ...]

    def result(self) -> dict[str, object]:
        return {
            "state": "HOLD",
            "reason": "CLI_INTAKE_UNCONFIRMED",
            "installed": "UNKNOWN",
            "intake": self.phase,
            "stage": self.stage,
            "version": self.version,
            "identity": list(self.identity) if self.identity is not None else None,
            "cleanup_failed": self.cleanup_failed,
            "descriptor": "CLOSE_UNKNOWN" if self.resources else "CLOSE_ATTEMPTED",
            "resources": list(self.resources),
        }


@dataclass(slots=True)
class _CliResources:
    """One CLI operation owns every fd before its first dependent syscall."""

    version: str | None
    annotate_primary: bool = True
    held: dict[int, tuple[str, Directory | None]] = field(default_factory=dict)
    primary: BaseException | None = None
    later: list[BaseException] = field(default_factory=list)
    uncertain: list[str] = field(default_factory=list)
    phase: str = "RETIREMENT_UNKNOWN"
    stage: str | None = None
    identity: tuple[int, int] | None = None

    def remember(self, error: BaseException) -> None:
        if self.primary is None:
            self.primary = error
        elif error is not self.primary and all(error is not item for item in self.later):
            self.later.append(error)

    def hold(self, fd: int, label: str, directory: Directory | None = None) -> None:
        if fd in self.held:
            raise ReleaseError("CLI_DESCRIPTOR_ALREADY_HELD")
        self.held[fd] = label, directory

    def close(self, fd: int) -> None:
        label, directory = self.held.pop(fd)
        if directory is not None:
            directory.fd = -1
        try:
            os.close(fd)
        except BaseException as error:
            prior = self.primary
            self.uncertain.append(label)
            self.remember(error)
            if prior is None:
                raise

    def finish(self) -> None:
        for fd in reversed(tuple(self.held)):
            with suppress(BaseException):  # close() records every exception before re-raising.
                self.close(fd)
        if self.primary is None:
            return
        primary = self.primary
        inherited = getattr(primary, "_cli_intake_failure", None)
        if (
            not self.annotate_primary
            and type(inherited) is not _CliIntakeFailure
            and not self.later
            and not self.uncertain
        ):
            raise primary
        if type(inherited) is _CliIntakeFailure:
            evidence = replace(
                inherited,
                cleanup_failed=inherited.cleanup_failed or bool(self.later) or bool(self.uncertain),
                resources=tuple(dict.fromkeys((*inherited.resources, *self.uncertain))),
            )
        else:
            evidence = _CliIntakeFailure(
                self.phase,
                self.stage,
                self.version,
                self.identity,
                bool(self.later) or bool(self.uncertain),
                tuple(self.uncertain),
            )
        primary.__dict__["_cli_intake_failure"] = evidence
        notes = [
            note
            for note in getattr(primary, "__notes__", ())
            if not note.startswith("CLI_INTAKE_FAILURE ")
        ]
        primary.__dict__["__notes__"] = notes
        primary.add_note(
            "CLI_INTAKE_FAILURE "
            + json.dumps(evidence.result(), sort_keys=True, separators=(",", ":"))
        )
        if self.later:
            causes = ([primary.__cause__] if primary.__cause__ is not None else []) + self.later
            raise primary from BaseExceptionGroup("CLI_INTAKE_CLEANUP_FAILED", causes)
        raise primary


class _CliDirectory(Directory):
    """CLI-only counterpart to Directory with one retained-resource error boundary."""

    def __init__(
        self,
        parent: Directory,
        name: str,
        descriptor: int,
        resources: _CliResources,
        *,
        borrowed: bool = False,
        group: int | None = None,
    ) -> None:
        self.path = parent.path if borrowed else parent.path / name
        self.owner = parent.owner
        self.group = parent.group if group is None else group
        self.fd = descriptor
        self.resources = resources
        if not borrowed:
            resources.hold(descriptor, "directory:" + name, self)
        self.identity = _identity(os.fstat(descriptor))
        self.check()

    def close(self) -> None:
        if self.fd >= 0 and self.fd in self.resources.held:
            self.resources.close(self.fd)

    def child(self, name: str, *, group: int | None = None) -> _CliDirectory:
        try:
            rm.flat_name(name)
            self.check()
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self.fd)
            child = _CliDirectory(self, name, fd, self.resources, group=group)
        except BaseException as error:
            self.resources.remember(error)
            raise
        else:
            return child

    def create(self, name: str) -> _CliDirectory:
        try:
            rm.flat_name(name)
            self.check()
            # Pending obligation BEFORE mkdir. A failed first stat leaves identity unknown.
            self.resources.stage, self.resources.identity = name, None
            self.resources.phase = "CREATION_UNKNOWN"
            os.mkdir(name, 0o750, dir_fd=self.fd)
            created = os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            self.resources.identity = _identity(created)
            os.chown(name, self.owner, self.group, dir_fd=self.fd, follow_symlinks=False)
            child = self.child(name)
            if child.identity != self.resources.identity:
                raise ReleaseError("CLEANUP_IDENTITY_REFUSED")  # noqa: TRY301 - capture first error.
        except BaseException as error:
            self.resources.remember(error)
            raise
        else:
            return child

    def write(self, name: str, data: bytes, *, mode: int = 0o640) -> None:
        fd = None
        try:
            rm.flat_name(name)
            self.check()
            fd = os.open(
                name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=self.fd
            )
            self.resources.hold(fd, "file:" + name)
            os.fchown(fd, self.owner, self.group)
            view = memoryview(data)
            offset = 0
            while offset < len(view):
                written = os.write(fd, view[offset:])
                if written <= 0:
                    raise ReleaseError("CLI_WRITE_REFUSED")  # noqa: TRY301 - guard inside first-error capture.
                offset += written
            os.fsync(fd)
        except BaseException as error:
            self.resources.remember(error)
            raise
        finally:
            if fd is not None and fd in self.resources.held:
                self.resources.close(fd)

    def read(self, name: str, maximum: int) -> bytes:
        fd = None
        try:
            rm.flat_name(name)
            self.check()
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
            self.resources.hold(fd, "file:" + name)
            before = os.fstat(fd)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != self.owner
                or before.st_nlink != 1
                or before.st_mode & 0o022
                or before.st_size > maximum
            ):
                raise ReleaseError("FILE_REFUSED")  # noqa: TRY301 - guard inside first-error capture.
            parts: list[bytes] = []
            count = 0
            while count <= maximum:
                chunk = os.read(fd, min(64 * 1024, maximum + 1 - count))
                if not chunk:
                    break
                parts.append(chunk)
                count += len(chunk)
            after = os.fstat(fd)
            keys = (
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
            if count > maximum or any(getattr(before, key) != getattr(after, key) for key in keys):
                raise ReleaseError("FILE_CHANGED")  # noqa: TRY301 - guard inside first-error capture.
            return b"".join(parts)
        except BaseException as error:
            self.resources.remember(error)
            raise
        finally:
            if fd is not None and fd in self.resources.held:
                self.resources.close(fd)

    @contextmanager
    def lock(self) -> Iterator[None]:
        fd = None
        try:
            self.check()
            fd = os.open(
                ".transaction",
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                0o600,
                dir_fd=self.fd,
            )
            self.resources.hold(fd, "transaction")
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != self.owner
                or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != LOCK_MODE
            ):
                raise ReleaseError("LOCK_REFUSED")  # noqa: TRY301 - guard inside first-error capture.
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ReleaseError("BUSY") from None
            yield
        except BaseException as error:
            self.resources.remember(error)
            raise
        finally:
            if fd is not None and fd in self.resources.held:
                self.resources.close(fd)


@contextmanager
def _cli_session(root: Directory, version: str | None) -> Iterator[_CliDirectory]:
    resources = _CliResources(version)
    try:
        yield _CliDirectory(root, "", root.fd, resources, borrowed=True)
    except BaseException as error:  # noqa: BLE001 - retire every held fd and preserve first failure.
        resources.remember(error)
    finally:
        resources.finish()


def _cli_failed(
    versions: _CliDirectory,
    stage: _CliDirectory | None,
    name: str,
    version: str,
    primary: BaseException,
) -> NoReturn:
    resources = versions.resources
    resources.remember(primary)
    identity = resources.identity
    if stage is not None:
        try:
            stage.close()
        except BaseException as error:  # noqa: BLE001 - collect while preserving first failure.
            resources.remember(error)
    resources.phase = "IDENTITY_UNKNOWN"
    try:
        versions.check()
        published = None
        with suppress(FileNotFoundError):
            published = os.stat(version, dir_fd=versions.fd, follow_symlinks=False)
        if identity is not None and published is not None and _identity(published) == identity:
            resources.phase = "PUBLISHED_DURABILITY_UNKNOWN"
        elif identity is not None:
            try:
                current = os.stat(name, dir_fd=versions.fd, follow_symlinks=False)
            except FileNotFoundError:
                current = None
            if current is not None and _identity(current) == identity:
                resources.phase = "CLEANUP_PENDING"
                _remove(versions, name, identity)
                resources.phase = "REMOVED"
    except BaseException as error:  # noqa: BLE001 - cleanup failure cannot replace original.
        resources.remember(error)
    raise primary


def _cli_write(
    versions: _CliDirectory, provider: str, version: str, data: bytes
) -> dict[str, object]:
    """Cover the first mkdir through publication, preserving every cleanup obligation."""
    row: dict[str, object] = {
        "v": 1,
        "provider": provider,
        "version": version,
        "bundle_sha256": rm.digest(data),
        "bundle_bytes": len(data),
        "state": CLI_PENDING,
    }
    name = "stage-" + secrets.token_hex(16)
    stage = None
    versions.resources.stage, versions.resources.identity = name, None
    try:
        stage = versions.create(name)
        stage.write(CLI_BUNDLE, data)
        content = (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
        stage.write(CLI_RECORD, content)
        os.fsync(stage.fd)
        stage.close()
        _rename_new(versions, name, version)
        versions.resources.phase = "PUBLISHED_RETIREMENT_UNKNOWN"
    except BaseException as error:  # noqa: BLE001 - cleanup then preserve exact first failure.
        _cli_failed(versions, stage, name, version, error)
    return row


def _cli_rows(
    intake: _CliDirectory,
    provider: str,
    bundles: list[dict[str, object]],
    incomplete: list[dict[str, object]],
) -> None:
    versions = intake.child(provider)
    try:
        for name in versions.names():
            if _STAGE.fullmatch(name) is not None:
                incomplete.append(
                    {
                        "provider": provider,
                        "name": name,
                        "state": "HOLD",
                        "reason": "UNPUBLISHED_INTAKE",
                    }
                )
                continue
            candidate = versions.child(_version(name))
            try:
                bundles.append({**_cli_record(candidate, provider, name), "installed": "UNKNOWN"})
            except BaseException as error:
                intake.resources.remember(error)
                raise
            finally:
                candidate.close()
    except BaseException as error:
        intake.resources.remember(error)
        raise
    finally:
        versions.close()


    def cli_install(self, provider: str, version: str, data: bytes) -> dict[str, object]:
        """Record one CLI bundle for the root installer; never unpack, install or run it."""
        provider, version = _cli_provider(provider), _version(version)
        if type(data) is not bytes or len(data) > rm.MAX_BUNDLE:
            raise ReleaseError("INPUT_LIMIT")
        if len(data) <= len(CLI_GZIP_HEADER) or not data.startswith(CLI_GZIP_HEADER):
            raise ReleaseError("CLI_BUNDLE_REFUSED")
        bundle_hash = rm.digest(data)
        with _cli_session(self.root, version) as owned, owned.lock():
            intake = _cli_make(owned, CLI_INTAKE)
            try:
                versions = _cli_make(intake, provider)
                try:
                    if version in versions.names():
                        row = _cli_existing(versions, provider, version, bundle_hash)
                        return {**row, "installed": "UNKNOWN", "intake": "ALREADY_RECEIVED"}
                    row = _cli_write(versions, provider, version, data)
                except BaseException as error:
                    owned.resources.remember(error)
                    raise
                else:
                    return {**row, "installed": "UNKNOWN", "intake": "RECEIVED"}
                finally:
                    versions.close()
            except BaseException as error:
                owned.resources.remember(error)
                raise
            finally:
                intake.close()

    def cli_listing(self) -> dict[str, object]:
        """Intake records only; the root side owns installed truth, so it stays UNKNOWN."""
        bundles: list[dict[str, object]] = []
        incomplete: list[dict[str, object]] = []
        with _cli_session(self.root, None) as owned, owned.lock():
            intake = _cli_child(owned, CLI_INTAKE)
            if intake is not None:
                try:
                    for provider in intake.names():
                        _cli_rows(intake, _cli_provider(provider), bundles, incomplete)
                except BaseException as error:
                    owned.resources.remember(error)
                    raise
                finally:
                    intake.close()
        return {"cli_bundles": bundles, "installed": "UNKNOWN", "incomplete_intake": incomplete}

def _cli_native_result(root: Directory, words: tuple[str, ...]) -> dict[str, object]:
    """Resolve every CLI-owned close before main emits a terminal result."""
    resources = _CliResources(
        words[2] if words[0] == "cli-install" else None, annotate_primary=False
    )
    resources.hold(root.fd, "root", root)
    result: dict[str, object] = {}
    try:
        receiver = Receiver(root, NativeCommands(), None, None)
        if words[0] == "cli-install":
            result = receiver.cli_install(words[1], words[2], read_bundle(sys.stdin.buffer))
        else:
            result = receiver.cli_listing()
        resources.phase = (
            "PUBLISHED_RETIREMENT_UNKNOWN" if words[0] == "cli-install" else "RETIREMENT_UNKNOWN"
        )
    except BaseException as error:  # noqa: BLE001 - preserve first failure through final root close.
        resources.remember(error)
    finally:
        resources.finish()
    return result


def _command_failure(words: tuple[str, ...], error: BaseException) -> str:
    evidence = getattr(error, "_cli_intake_failure", None)
    if words and words[0] == "cli-install" and type(evidence) is _CliIntakeFailure:
        return json.dumps(evidence.result(), sort_keys=True, separators=(",", ":")) + "\n"
    return '{"state":"REFUSED","reason":"RELEASE_COMMAND_REFUSED"}\n'


    words: tuple[str, ...] = ()
        if words[0] in {"cli-install", "cli-list"}:
            result = _cli_native_result(root, words)
        elif words == ("install",):
        if result.get("state") == CLI_PENDING:
            return 78
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.stdout.write(_command_failure(words, error))
        if root is not None and root.fd >= 0:
