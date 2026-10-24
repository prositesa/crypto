"""Cache-only refinement of explicit ciphertext export publication."""

import ast
from pathlib import Path

path = Path(__file__).resolve().parent / "src/trader/admin/vault/filevault.py"
source = path.read_text(encoding="utf-8")
node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "_export_current")
replacement = '''def _export_current(ctx: _OwnerContext, operation: _Operation) -> BackupRef:
    # This component needs no chown/capability or cross-user filesystem grant.
    # ROOT command composition owns any separately approved transfer policy.
    if operation.destination_uid != ctx.config.uid:
        raise _OwnerRefusalError("PERMISSIONS")
    parts = _components(operation.destination, operation.destination_uid)
    if parts is None:
        raise _OwnerRefusalError("PERMISSIONS")
    destination = _owner_parent(parts, operation.destination_uid, ctx.fds)
    if ctx.old is None or ctx.opened is None:
        raise _OwnerRefusalError("ABSENT")
    before = os.fstat(ctx.old)
    if not _file_ok(before, ctx.config.uid) or not 0 <= before.st_size <= MAX_FILE_BYTES:
        raise _OwnerRefusalError("PERMISSIONS")
    chunks: list[bytes] = []
    offset = 0
    while offset < before.st_size:
        chunk = os.pread(ctx.old, before.st_size - offset, offset)
        if not chunk:
            raise _OwnerRefusalError("STORAGE")
        chunks.append(chunk)
        offset += len(chunk)
    if _snapshot(before) != _snapshot(os.fstat(ctx.old)):
        raise _OwnerRefusalError("CORRUPT")
    name = _backup_name(ctx.opened[0].generation)
    outcome = _export_complete_at(destination, name, b"".join(chunks), ctx.config.uid)
    _apply_outcome(ctx.result, outcome)
    if ctx.result.reason != "OK":
        raise _OwnerRefusalError(ctx.result.reason)
    return BackupRef(ctx.opened[0].generation, name)


def _export_complete_at(parent: int, target: str, data: bytes, uid: int) -> _ReplaceOutcome:
    """Publish a ciphertext export once; partial bytes never occupy its final name."""
    attempt = _WriteAttempt()
    unwinding = False
    try:
        try:
            token = _owner_token(8)
            if type(token) is not str or len(token) != _TEMP_TOKEN_HEX_CHARS or any(c not in "0123456789abcdef" for c in token):
                raise _OwnerRefusalError("STORAGE")
            name = f".vault.tv1.{token}.tmp"
            fd = _create_write_tmp(parent, name, uid, attempt)
            if fd is not None and _write_all(fd, data):
                _w_fsync(fd)
                _close_write_tmp(fd, attempt)
                if not _write_named_file(parent, name, attempt.names[name], uid):
                    attempt.reason = "PERMISSIONS"
                else:
                    attempt.primary = "ATTEMPTED_UNKNOWN"
                    _w_link(name, target, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                    attempt.primary = "REPLACE_RETURNED"
                    _w_fsync(parent)
                    attempt.barrier = "PRIMARY_FSYNC_RETURNED"
                    attempt.reason = "OK"
        except OSError as error:
            attempt.reason = _write_os_reason(error)
        except Exception:  # noqa: BLE001 -- Closed stage facts; never raw target/bytes/error.
            attempt.reason = "STORAGE"
    except BaseException:
        unwinding = True
        raise
    finally:
        _cleanup_write_at(parent, attempt, unwinding=unwinding)
        del parent, target, data, uid
    return _ReplaceOutcome(attempt.primary, attempt.previous, attempt.barrier, attempt.cleanup_failed, attempt.reason, attempt.possible_orphan)
'''
lines = source.splitlines(keepends=True)
source = "".join(lines[:node.lineno-1]) + replacement + "\n\n" + "".join(lines[node.end_lineno:])
ast.parse(source)
path.write_text(source, encoding="utf-8", newline="\n")
