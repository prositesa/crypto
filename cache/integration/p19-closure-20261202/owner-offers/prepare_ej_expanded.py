"""Build an UNAPPLIED owner-scoped EJ durability/lifetime offer from Git objects."""

import ast
import difflib
import hashlib
import json
import subprocess
import textwrap
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-closure/CRYPTO")
OUT = Path(__file__).parent
BASE = "bf74d299d3ad36836e6fad513682b7a1bf81fe65"
FILES = ("src/trader/execution/ejournal.py", "tests/unit/execution/test_ejournal.py")
OLD_PATCH = OUT / "ejournal-no-fsync-retry.patch"
OLD_JSON = OUT / "ejournal-no-fsync-retry.json"


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


before = {name: git("show", f"{BASE}:{name}").decode("utf-8") for name in FILES}
after = before.copy()


def replace(name: str, old: str, new: str) -> None:
    if after[name].count(old) != 1:
        raise RuntimeError(f"expected one exact span in {name}: {old[:70]!r}")
    after[name] = after[name].replace(old, new, 1)


source, tests = FILES
replace(source, '''        except (OSError, ValueError, SinkFailureError):
            self.close()
            raise SinkFailureError("EMERGENCY_JOURNAL_UNAVAILABLE") from None
''', '''        except BaseException as error:
            try:
                self.close()
            except BaseException as cleanup:  # noqa: BLE001 - Preserve every cleanup failure with the original.
                raise BaseExceptionGroup(
                    "emergency journal construction and cleanup failed", [error, cleanup]
                ) from None
            if isinstance(error, OSError | ValueError | SinkFailureError):
                raise SinkFailureError("EMERGENCY_JOURNAL_UNAVAILABLE") from error
            raise
''')
start = after[source].index("    def _open_active(self) -> int:\n")
end = after[source].index("    def _check_spare(self, data: bytes) -> None:\n", start)
after[source] = after[source][:start] + '''    @staticmethod
    def _close_after_error(descriptor: int, error: BaseException) -> None:
        """Retire a local FD once while keeping its original failure visible."""
        try:
            os.close(descriptor)
        except BaseException as cleanup:  # noqa: BLE001 - Preserve every cleanup failure with the original.
            raise BaseExceptionGroup(
                "emergency journal operation and descriptor cleanup failed", [error, cleanup]
            ) from None

    def _open_active(self) -> int:
        try:
            descriptor = self._directory.file(self.file_name, os.O_RDWR | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            return self._directory.file(self.file_name, os.O_RDWR)
        try:
            try:
                os.posix_fallocate(descriptor, 0, self.capacity)
            except OSError as error:
                if error.errno not in {errno.ENOSPC, errno.EDQUOT}:
                    raise
                info = os.fstat(descriptor)
                self._directory.file_check(self.file_name, descriptor)
                retiring, descriptor = descriptor, -1
                self._close_after_error(retiring, error)
                # Allocation failed before any sync; remove only this fresh owned file.
                current = os.stat(self.file_name, dir_fd=self._directory.fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                    raise SinkFailureError("JOURNAL_IDENTITY_CHANGED") from None
                os.unlink(self.file_name, dir_fd=self._directory.fd)
                return self._take_spare()
            os.fsync(descriptor)
            os.fsync(self._directory.fd)
        except BaseException as error:
            if descriptor >= 0:
                # Failed sync/cancellation is terminal: retain the named file, close only.
                self._close_after_error(descriptor, error)
            raise
        return descriptor

''' + after[source][end:]
replace(source, '''            except (OSError, SinkFailureError):
                os.close(descriptor)
                raise
            else:
                return descriptor
        raise SinkFailureError("JOURNAL_NO_PREALLOCATED_SPARE")
''', '''            except BaseException as error:
                self._close_after_error(descriptor, error)
                raise
            else:
                return descriptor
        raise SinkFailureError("JOURNAL_NO_PREALLOCATED_SPARE")
''')
start = after[source].index("    def _prepare_spares(self) -> None:\n")
end = after[source].index("    def _reload(self) -> None:\n", start)
after[source] = after[source][:start] + '''    def _prepare_spares(self) -> None:
        for index in range(self.spare_files):
            name = f".spare-{index}.ejl"
            try:
                descriptor = self._directory.file(name, os.O_RDWR | os.O_CREAT | os.O_EXCL)
            except FileExistsError:
                descriptor = self._directory.file(name, os.O_RDWR)
            allocated = True
            try:
                info = os.fstat(descriptor)
                if info.st_size == 0:
                    try:
                        os.posix_fallocate(descriptor, 0, self.capacity)
                    except OSError as error:
                        if error.errno not in {errno.ENOSPC, errno.EDQUOT}:
                            raise
                        allocated = False
                    if allocated:
                        # A sync failure is never the depleted-spare allocation outcome.
                        os.fsync(descriptor)
                if allocated:
                    data = _read_file(self._directory, name, descriptor, self.capacity)
                    self._check_spare(data)
            except BaseException as error:
                self._close_after_error(descriptor, error)
                raise
            os.close(descriptor)
            if not allocated:
                # The active journal is already durable; an allocation-only shortage is explicit.
                self.spares_ready = False
                return
        os.fsync(self._directory.fd)
        self.spares_ready = True

''' + after[source][end:]
replace(source, '''    def close(self) -> None:
        with self._mutex:
            self._closed = True
            for name in ("_file", "_lock"):
                descriptor = getattr(self, name, -1)
                if descriptor >= 0:
                    os.close(descriptor)
                    setattr(self, name, -1)
            self._directory.close()
''', '''    def close(self) -> None:
        with self._mutex:
            self._closed = True
            descriptors: list[int] = []
            for name in ("_file", "_lock"):
                descriptor = getattr(self, name, -1)
                setattr(self, name, -1)
                if descriptor >= 0:
                    descriptors.append(descriptor)
            directory_fd, self._directory.fd = self._directory.fd, -1
            if directory_fd >= 0:
                descriptors.append(directory_fd)
        errors: list[BaseException] = []
        for descriptor in descriptors:
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 - Retire every descriptor, then raise all failures.
                errors.append(error)
        if errors:
            if len(errors) == 1:
                raise errors[0]
            raise BaseExceptionGroup("emergency journal descriptor cleanup failed", errors)
''')

after[tests] += '''


class _SyncCancelled(BaseException):
    """An interruption outside the ordinary Exception hierarchy."""


def _leaf_errors(error: BaseException) -> tuple[BaseException, ...]:
    if isinstance(error, BaseExceptionGroup):
        return tuple(leaf for child in error.exceptions for leaf in _leaf_errors(child))
    return (error,)


@pytest.mark.parametrize(
    "stage", ["active_file", "active_directory", "new_spare", "spares_directory", "promoted_spare"]
)
@pytest.mark.parametrize("error_code", [errno.ENOSPC, errno.EDQUOT, errno.EIO])
def test_constructor_sync_failure_is_terminal_and_retires_every_owned_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str, error_code: int
) -> None:
    _constructor_sync_failure(tmp_path, monkeypatch, stage, OSError(error_code, "sync failed"))


@pytest.mark.parametrize(
    "stage", ["active_file", "active_directory", "new_spare", "spares_directory", "promoted_spare"]
)
def test_constructor_sync_cancellation_retires_every_owned_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    _constructor_sync_failure(tmp_path, monkeypatch, stage, _SyncCancelled("cancelled"))


def test_constructor_preserves_cancellation_and_every_cleanup_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _constructor_sync_failure(
        tmp_path, monkeypatch, "active_file", _SyncCancelled("cancelled"), close_errors=True
    )


def _constructor_sync_failure(  # noqa: C901, PLR0915 -- One real syscall fault and owned-FD ledger.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    failure: BaseException,
    *,
    close_errors: bool = False,
) -> None:
    directory = private_directory(tmp_path)
    if stage == "promoted_spare":
        prepared = physical(directory, "older-boot", spares=1)
        prepared.close()
    native_open, native_close = os.open, os.close
    native_sync, native_allocate = os.fsync, os.posix_fallocate
    native_unlink, native_link = os.unlink, os.link
    native_write, native_pwrite = os.write, os.pwrite
    owned: set[int] = set()
    mutations_after_failure: list[str] = []
    cleanup_failures: list[OSError] = []
    sync_failed = False
    directory_syncs = 0

    def mutation(operation: str) -> None:
        if sync_failed:
            mutations_after_failure.append(operation)

    def opened(path: str | bytes | os.PathLike[str], flags: int, mode: int = 0o777,
               *, dir_fd: int | None = None) -> int:
        if flags & (os.O_CREAT | os.O_TRUNC):
            mutation("create/truncate")
        descriptor = native_open(path, flags, mode, dir_fd=dir_fd)
        owned.add(descriptor)
        return descriptor

    def closed(descriptor: int) -> None:
        native_close(descriptor)
        owned.discard(descriptor)
        if sync_failed and close_errors:
            error = OSError(errno.EIO, "close completed but cleanup reported failure")
            cleanup_failures.append(error)
            raise error

    def allocated(descriptor: int, offset: int, length: int) -> None:
        mutation("fallocate")
        if stage == "promoted_spare":
            raise OSError(errno.ENOSPC, "allocation full before any sync")
        native_allocate(descriptor, offset, length)

    def synced(descriptor: int) -> None:
        nonlocal sync_failed, directory_syncs
        mutation("fsync")
        info = os.fstat(descriptor)
        is_directory = stat.S_ISDIR(info.st_mode)
        if is_directory:
            directory_syncs += 1
        target = (
            (stage == "active_file" and not is_directory)
            or (stage == "active_directory" and is_directory)
            or (stage == "spares_directory" and is_directory and directory_syncs == 2)
            or (stage == "promoted_spare" and is_directory)
            or (
                stage == "new_spare"
                and not is_directory
                and info.st_ino != (directory / "failed-boot.ejl").stat().st_ino
            )
        )
        if target and not sync_failed:
            sync_failed = True
            raise failure
        native_sync(descriptor)

    def unlinked(path: str, *, dir_fd: int | None = None) -> None:
        mutation("unlink")
        native_unlink(path, dir_fd=dir_fd)

    def linked(source: str, destination: str, *, src_dir_fd: int | None = None,
               dst_dir_fd: int | None = None, follow_symlinks: bool = True) -> None:
        mutation("link")
        native_link(source, destination, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd,
                    follow_symlinks=follow_symlinks)

    def written(descriptor: int, data: bytes) -> int:
        mutation("write")
        return native_write(descriptor, data)

    def pwritten(descriptor: int, data: bytes, offset: int) -> int:
        mutation("pwrite")
        return native_pwrite(descriptor, data, offset)

    expected_error: type[BaseException] = (
        BaseExceptionGroup if close_errors else SinkFailureError if isinstance(failure, OSError) else _SyncCancelled
    )
    opened_journal: EmergencyJournal | None = None
    with monkeypatch.context() as patcher:
        patcher.setattr(os, "open", opened)
        patcher.setattr(os, "close", closed)
        patcher.setattr(os, "posix_fallocate", allocated)
        patcher.setattr(os, "fsync", synced)
        patcher.setattr(os, "unlink", unlinked)
        patcher.setattr(os, "link", linked)
        patcher.setattr(os, "write", written)
        patcher.setattr(os, "pwrite", pwritten)
        try:
            with pytest.raises(expected_error) as raised:
                opened_journal = physical(directory, "failed-boot", spares=1)
        finally:
            if opened_journal is not None:
                opened_journal.close()
        assert sync_failed
        assert owned == set()
        assert mutations_after_failure == []
        if cleanup_failures:
            assert _leaf_errors(raised.value) == (failure, *cleanup_failures)
        elif isinstance(failure, OSError):
            assert type(raised.value) is SinkFailureError
            assert raised.value.args == ("EMERGENCY_JOURNAL_UNAVAILABLE",)
            assert raised.value.__cause__ is failure
        else:
            assert raised.value is failure
    # A successful real second construction proves the actual flock was retired.
    reopened = physical(directory, "later-boot", spares=1)
    reopened.close()
'''

begin = after[tests].rindex("    with monkeypatch.context() as patcher:\n")
end = after[tests].index("    # A successful real second construction", begin)
guarded = after[tests][begin:end]
after[tests] = after[tests][:begin] + '''    outcome_error: BaseException | None = None
    try:
''' + textwrap.indent(guarded, "    ") + '''    except BaseException as error:
        outcome_error = error
        raise
    finally:
        # An old-negative/mutant may leak a retained FD; retire only those owned here.
        cleanup_errors: list[BaseException] = []
        for descriptor in tuple(owned):
            try:
                native_close(descriptor)
            except BaseException as error:  # noqa: BLE001 - Keep original test failure and all cleanup errors.
                cleanup_errors.append(error)
            finally:
                owned.discard(descriptor)
        if cleanup_errors:
            errors = [*cleanup_errors] if outcome_error is None else [outcome_error, *cleanup_errors]
            raise BaseExceptionGroup("sync regression descriptor cleanup failed", errors) from None
''' + after[tests][end:]

ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
checks = []
parts = []
rows = []
for name in FILES:
    formatted = subprocess.run(
        [ruff, "format", "--no-cache", "--config", str(ROOT / "pyproject.toml"),
         "--stdin-filename", name, "-"], cwd=ROOT, input=after[name].encode("utf-8"),
        capture_output=True, check=True,
    )
    after[name] = formatted.stdout.decode("utf-8")
    ast.parse(after[name], filename=name)
    compile(after[name], name, "exec")
    lint = subprocess.run(
        [ruff, "check", "--no-cache", "--config", str(ROOT / "pyproject.toml"),
         "--stdin-filename", name, "-"], cwd=ROOT, input=after[name].encode("utf-8"),
        capture_output=True,
    )
    checks.append({"path": name, "exit": lint.returncode,
                   "stdout": lint.stdout.decode("utf-8", errors="replace"),
                   "stderr": lint.stderr.decode("utf-8", errors="replace")})
    draft = OUT / "ej-expanded-draft" / name
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text(after[name], encoding="utf-8", newline="\n")
    parts.extend(difflib.unified_diff(before[name].splitlines(keepends=True),
                                    after[name].splitlines(keepends=True),
                                    fromfile=f"a/{name}", tofile=f"b/{name}"))
    rows.append({"path": name, "base_sha256": hashlib.sha256(before[name].encode()).hexdigest(),
                 "proposed_sha256": hashlib.sha256(after[name].encode()).hexdigest()})
patch = "".join(parts).encode("utf-8")
path = OUT / "ejournal-no-fsync-retry-expanded.patch"
path.write_bytes(patch)
check = subprocess.run(["git", "-C", str(ROOT), "apply", "--check", str(path)], capture_output=True)
record = {
    "status": "UNAPPLIED_UNTESTED_OWNER_OFFER_REQUIRES_LEASE_EXTENSION",
    "source_head": BASE, "current_head_at_check": git("rev-parse", "HEAD").decode().strip(),
    "paths": rows, "patch": str(path), "patch_sha256": hashlib.sha256(patch).hexdigest(),
    "supersedes_original_offer_only": {"patch": str(OLD_PATCH),
        "patch_sha256": hashlib.sha256(OLD_PATCH.read_bytes()).hexdigest(),
        "json": str(OLD_JSON), "json_sha256": hashlib.sha256(OLD_JSON.read_bytes()).hexdigest(),
        "originals_unchanged": True},
    "scope": ["EmergencyJournal.__init__", "EmergencyJournal._close_after_error (new cleanup helper)",
              "EmergencyJournal._open_active", "EmergencyJournal._take_spare (BaseException cleanup only)",
              "EmergencyJournal._prepare_spares", "EmergencyJournal.close", "direct test_ejournal.py controls"],
    "required_owner_extension": "Existing release covers _open_active only. All extra method/test spans need P6 adoption or named extension before application.",
    "apply_check_exit": check.returncode,
    "apply_check_stderr": check.stderr.decode("utf-8", errors="replace"),
    "static": "AST_AND_COMPILE_PASS", "ruff_original_logical_path_checks": checks,
    "pytest": "UNRUN", "linux_native": "UNRUN", "source_modified": False,
    "preserved_positive": "Original test_preallocated_spare_is_adopted_when_new_active_allocation_is_full reused unchanged; superseded duplicate positive omitted",
    "control_scope": "Active file, active directory, new-spare file, final spare-directory and promoted-spare directory sync faults for ENOSPC/EDQUOT/EIO and BaseException; no later writes/sync; owned FD ledger empty and actual flock reopen; cancellation plus all cleanup failures retained",
    "required_next": "Independent integrated reviewer, lease extension, full pre-gate/type checking and derived affected x86/native qualifications; service exit75 mapping remains owner's runtime scope",
}
(OUT / "ejournal-no-fsync-retry-expanded.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: record[key] for key in ("status", "patch_sha256", "apply_check_exit", "static")}, indent=2))
for item in checks:
    if item["exit"]:
        print(json.dumps(item, indent=2))
if check.returncode:
    print(record["apply_check_stderr"])
    raise SystemExit(check.returncode)
