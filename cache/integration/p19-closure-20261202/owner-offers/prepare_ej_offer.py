"""Build an unapplied, two-path owner offer from explicit public source only."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-closure/CRYPTO")
output = Path(__file__).parent
source_path = "src/trader/execution/ejournal.py"
test_path = "tests/unit/execution/test_ejournal.py"
source = (root / source_path).read_text(encoding="utf-8")
tests = (root / test_path).read_text(encoding="utf-8")
old = '''        try:
            os.posix_fallocate(descriptor, 0, self.capacity)
            os.fsync(descriptor)
            os.fsync(self._directory.fd)
        except OSError as error:
            info = os.fstat(descriptor)
            self._directory.file_check(self.file_name, descriptor)
            os.close(descriptor)
            # Only our freshly created, identity-checked active file, never an older journal.
            current = os.stat(self.file_name, dir_fd=self._directory.fd, follow_symlinks=False)
            if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                raise SinkFailureError("JOURNAL_IDENTITY_CHANGED") from None
            os.unlink(self.file_name, dir_fd=self._directory.fd)
            if error.errno not in {errno.ENOSPC, errno.EDQUOT}:
                raise
            return self._take_spare()
        else:
            return descriptor
'''
new = '''        try:
            os.posix_fallocate(descriptor, 0, self.capacity)
        except OSError as error:
            try:
                info = os.fstat(descriptor)
                self._directory.file_check(self.file_name, descriptor)
            finally:
                os.close(descriptor)
            # Allocation failed before any fsync: only this fresh owned file may be removed.
            current = os.stat(self.file_name, dir_fd=self._directory.fd, follow_symlinks=False)
            if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                raise SinkFailureError("JOURNAL_IDENTITY_CHANGED") from None
            os.unlink(self.file_name, dir_fd=self._directory.fd)
            if error.errno not in {errno.ENOSPC, errno.EDQUOT}:
                raise
            return self._take_spare()
        try:
            os.fsync(descriptor)
            os.fsync(self._directory.fd)
        except BaseException:
            # A failed sync is terminal. Retain the named file; retire descriptors only.
            os.close(descriptor)
            raise
        return descriptor
'''
if source.count(old) != 1:
    raise SystemExit("Exact owner source hunk changed; offer not generated")
changed = source.replace(old, new)
extra = '''

def test_active_allocation_enospc_still_promotes_real_preallocated_spare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = private_directory(tmp_path)
    prepared = physical(directory, "older-boot", spares=1)
    prepared.close()
    spare_inode = (directory / ".spare-0.ejl").stat().st_ino

    def no_space(_fd: int, _offset: int, _length: int) -> None:
        raise OSError(errno.ENOSPC, "injected allocation full")

    monkeypatch.setattr(os, "posix_fallocate", no_space)
    journal = physical(directory, "next-boot", spares=1)
    try:
        assert (directory / "next-boot.ejl").stat().st_ino == spare_inode
        record = safety_record()
        journal.reserve(record)
        assert tuple(journal.load_keys()) == (record.key,)
        assert ej_chain_verify(journal.read_bytes()).verified
    finally:
        journal.close()


@pytest.mark.parametrize("failed_kind", ["file", "directory"])
@pytest.mark.parametrize("error_code", [errno.ENOSPC, errno.EDQUOT, errno.EIO])
def test_active_sync_failure_never_promotes_spare_or_mutates_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failed_kind: str, error_code: int
) -> None:
    directory = private_directory(tmp_path)
    prepared = physical(directory, "older-boot", spares=1)
    prepared.close()
    native_sync, native_unlink = os.fsync, os.unlink
    after_failure: list[str] = []
    failed_descriptors: list[int] = []

    def sync(descriptor: int) -> None:
        if failed_descriptors:
            after_failure.append("fsync")
            native_sync(descriptor)
            return
        is_directory = stat.S_ISDIR(os.fstat(descriptor).st_mode)
        if is_directory == (failed_kind == "directory"):
            failed_descriptors.append(descriptor)
            raise OSError(error_code, "injected sync failure")
        native_sync(descriptor)

    def unlink(path: str, *, dir_fd: int | None = None) -> None:
        if failed_descriptors:
            after_failure.append("unlink")
        native_unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "fsync", sync)
    monkeypatch.setattr(os, "unlink", unlink)
    opened: EmergencyJournal | None = None
    try:
        with pytest.raises(SinkFailureError) as refused:
            opened = physical(directory, "failed-boot", spares=1)
        assert refused.value.args == ("EMERGENCY_JOURNAL_UNAVAILABLE",)
    finally:
        if opened is not None:
            opened.close()
    assert len(failed_descriptors) == 1
    assert after_failure == []
    assert (directory / "failed-boot.ejl").is_file()
    assert (directory / ".spare-0.ejl").is_file()
    with pytest.raises(OSError) as retired:
        os.fstat(failed_descriptors[0])
    assert retired.value.errno == errno.EBADF
    # Constructor cleanup released the actual OS writer lock too.
    reopened = physical(directory, "later-boot", spares=1)
    reopened.close()
'''
# The final real reopen needs native fsync rather than the still-injected failing observer.
extra = extra.replace(
    '    # Constructor cleanup released the actual OS writer lock too.\n',
    '    monkeypatch.setattr(os, "fsync", native_sync)\n'
    '    # Constructor cleanup released the actual OS writer lock too.\n',
)
proposed_tests = tests + extra
for name, text in ((source_path, changed), (test_path, proposed_tests)):
    ast.parse(text, filename=name)
    compile(text, name, "exec")
patch = "".join(
    "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                               fromfile="a/" + name, tofile="b/" + name))
    for name, before, after in ((source_path, source, changed), (test_path, tests, proposed_tests))
)
destination = output / "ejournal-no-fsync-retry.patch"
destination.write_text(patch, encoding="utf-8", newline="\n")
checked = subprocess.run(["git", "-C", str(root), "apply", "--check", str(destination)],
                         capture_output=True, text=True, encoding="utf-8", check=False)
head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True,
                      capture_output=True, text=True, encoding="utf-8").stdout.strip()
record = {
    "status": "UNAPPLIED_UNTESTED_OWNER_OFFER", "source_head": head,
    "paths": [source_path, test_path], "patch_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    "apply_check_exit": checked.returncode, "apply_check_stderr": checked.stderr,
    "static": "AST_AND_COMPILE_PASS", "pytest": "UNRUN",
    "preserved_positive": "Existing allocation-ENOSPC spare controls in test_ejournal.py remain unchanged",
    "required_next": "Owner review/adoption, full pre-gate and actual x86/native affected qualification; service exit75 remains owner's runtime mapping",
}
(output / "ejournal-no-fsync-retry.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record))
raise SystemExit(checked.returncode)
