from pathlib import Path
import ast

HERE=Path(__file__).resolve().parent
path=HERE/'files/deploy/router/supervisor_image.py'
original=path.read_text(encoding='utf-8')
start=original.index('def _publish_account_operation_bytes(')
end=original.index('def _runner_program_ready(',start)
assert original[start:end].count('def ')==1
replacement='''def _publish_account_operation_bytes(parent: int, data: bytes) -> None:
    """Fixed leaf, using only the actual coordinator-owned locked parent FD."""
    require_root()
    if type(data) is not bytes or not 0 < len(data) <= MAX_ENV:
        raise ImageError("IMAGE account operation policy size refused")
    path = Path("/run/trader-brain-installed/account-operation-policy.json")
    held = _installation_directory(parent, path.parent)
    if stat.S_IMODE(os.fstat(parent).st_mode) != _ACCOUNT_OPERATION_DIRECTORY_MODE:
        raise ImageError("IMAGE account operation parent refused")
    old = _account_operation_current(parent, path.name)
    with _account_operation_temporary(parent, data) as (temporary, fresh):
        if _installation_directory(parent, path.parent) != held:
            raise ImageError("IMAGE account operation parent changed")
        if _account_operation_current(parent, path.name) != old:
            raise ImageError("IMAGE account operation target changed")
        os.replace(temporary, path.name, src_dir_fd=parent, dst_dir_fd=parent)
        os.fsync(parent)
        descriptor = os.open(
            path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
        )
        try:
            committed = _installation_file(os.fstat(descriptor), 0o444)
            if (
                # Only ctime can change through rename. Every other native field
                # plus the complete committed bytes must match our fsynced file.
                committed[:-1] != fresh[:-1]
                or _installation_file_bytes(descriptor, path, committed) != data
            ):
                raise ImageError("IMAGE account operation committed bytes changed")
        finally:
            os.close(descriptor)
        if _installation_directory(parent, path.parent) != held:
            raise ImageError("IMAGE account operation committed parent changed")


def _account_operation_unlinked(
    descriptor: int, before: tuple[int, ...], expected: bytes
) -> None:
    unlinked = _installation_stamp(os.fstat(descriptor))
    if before[:5] != unlinked[:5] or unlinked[5] != 0 or before[6:8] != unlinked[6:8]:
        raise ImageError("IMAGE account operation unlinked inode changed")
    os.lseek(descriptor, 0, os.SEEK_SET)
    data = bytearray()
    while len(data) <= MAX_ENV:
        part = os.read(descriptor, min(8192, MAX_ENV + 1 - len(data)))
        if not part:
            break
        data.extend(part)
    if bytes(data) != expected or _installation_stamp(os.fstat(descriptor)) != unlinked:
        raise ImageError("IMAGE account operation unlinked bytes changed")


def _withdraw_account_operation_bytes(parent: int, expected: bytes | None) -> bool:
    """Retire this exact companion, preserving any different newer Root publication.

    The caller must hold the same actual coordinator parent flock through this
    entire operation. A false return means different bytes were preserved; it
    never claims retirement, approval or success for the failed installation.
    """
    require_root()
    path = Path("/run/trader-brain-installed/account-operation-policy.json")
    held = _installation_directory(parent, path.parent)
    before = _account_operation_current(parent, path.name)
    if before is None:
        os.fsync(parent)
        if _account_operation_current(parent, path.name) is not None:
            raise ImageError("IMAGE account operation retirement target appeared")
        return True
    descriptor = os.open(
        path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
    )
    try:
        data = _installation_file_bytes(descriptor, path, before)
        if expected is not None and data != expected:
            return False
        if (
            _installation_directory(parent, path.parent) != held
            or _installation_stamp(os.fstat(descriptor)) != before
            or _account_operation_current(parent, path.name) != before
        ):
            raise ImageError("IMAGE account operation retirement changed")
        os.unlink(path.name, dir_fd=parent)
        _account_operation_unlinked(descriptor, before, data)
        os.fsync(parent)
        if (
            _installation_directory(parent, path.parent) != held
            or _account_operation_current(parent, path.name) is not None
        ):
            raise ImageError("IMAGE account operation retirement unconfirmed")
        return True
    finally:
        os.close(descriptor)


'''
result=original[:start]+replacement+original[end:]
ast.parse(result)
backup=HERE/'publisher-before-io-retirement-refactor.py';assert not backup.exists()
backup.write_text(original,encoding='utf-8')
path.write_text(result,encoding='utf-8')
print('Repaired only new publisher leaf block; old methods outside declared integration untouched')
