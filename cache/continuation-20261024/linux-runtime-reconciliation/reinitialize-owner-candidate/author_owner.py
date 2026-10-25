from pathlib import Path
import ast, hashlib, json
BASE=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate')
p='src/trader/admin/vault/filevault.py'
s=(BASE/'preimages'/p).read_text(encoding='utf-8')
new=r'''
@dataclass(frozen=True, slots=True)
class _ArchiveMember:
    parent: int
    name: str
    fd: int
    signature: tuple[int, ...]


def _archive_signature(info: os.stat_result) -> tuple[int, ...]:
    # Our hard links change ctime/nlink, not ciphertext, mode or held identity.
    return (
        info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
        info.st_uid, info.st_gid, info.st_mode,
    )


def _capture_archive_member(
    ctx: _OwnerContext, parent: int, name: str
) -> _ArchiveMember | None:
    try:
        fd = _acquire(name, _FILE_FLAGS, ctx.fds, dir_fd=parent)
    except FileNotFoundError:
        return None
    info = os.fstat(fd)
    if not _file_ok(info, ctx.config.uid) or not 0 <= info.st_size <= MAX_FILE_BYTES:
        raise _OwnerRefusalError("PERMISSIONS")
    if not _write_named_file(parent, name, _write_identity(info), ctx.config.uid):
        raise _OwnerRefusalError("PERMISSIONS")
    return _ArchiveMember(parent, name, fd, _archive_signature(info))


def _capture_reinitialization(ctx: _OwnerContext) -> tuple[_ArchiveMember, ...]:
    """Capture safe opaque ciphertext; a lost key cannot authenticate old data."""
    members = []
    for name in ("vault.tv1", "vault.tv1.prev"):
        member = _capture_archive_member(ctx, ctx.parent, name)
        if member is not None:
            members.append(member)
            if name == "vault.tv1":
                ctx.old = member.fd
    _open_backup_directory(ctx)
    with os.scandir(ctx.backup) as entries:
        names = []
        for entry in entries:
            match = _BACKUP_NAME.fullmatch(entry.name)
            if match is None or len(names) >= _BACKUP_RECOVERY_COUNT:
                raise _OwnerRefusalError("PERMISSIONS")
            generation = int(match[1])
            if generation > _UINT64_MAX or entry.name != _backup_name(generation):
                raise _OwnerRefusalError("CORRUPT")
            names.append(entry.name)
    for name in sorted(names):
        member = _capture_archive_member(ctx, ctx.backup, name)
        if member is None:
            raise _OwnerRefusalError("PERMISSIONS")
        members.append(member)
    if not members:
        raise _OwnerRefusalError("ABSENT")
    return tuple(members)


def _recovery_directory(
    ctx: _OwnerContext, parent: int, name: str, *, exclusive: bool = False
) -> int:
    created = False
    try:
        os.mkdir(name, _DIRECTORY_MODE, dir_fd=parent)
        created = True
    except FileExistsError:
        if exclusive:
            raise
    fd = _acquire(name, _DIR_FLAGS, ctx.fds, dir_fd=parent)
    if created:
        os.fchmod(fd, _DIRECTORY_MODE)
    info = os.fstat(fd)
    named = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if (
        not _directory_ok(info, ctx.config.uid, final=True)
        or not _directory_ok(named, ctx.config.uid, final=True)
        or _write_identity(named) != _write_identity(info)
    ):
        raise _OwnerRefusalError("PERMISSIONS")
    return fd


def _link_archive_member(
    ctx: _OwnerContext, member: _ArchiveMember, destination: int
) -> None:
    before = os.fstat(member.fd)
    if (
        _archive_signature(before) != member.signature
        or not _write_named_file(
            member.parent, member.name, _write_identity(before), ctx.config.uid
        )
    ):
        raise _OwnerRefusalError("PERMISSIONS")
    # A performed-then-raised link remains in its exclusive archive, never swept.
    _w_fsync(member.fd)
    _w_link(
        member.name, member.name, src_dir_fd=member.parent,
        dst_dir_fd=destination, follow_symlinks=False,
    )
    linked = os.stat(member.name, dir_fd=destination, follow_symlinks=False)
    if (
        not _file_ok(linked, ctx.config.uid)
        or _archive_signature(linked) != member.signature
        or _archive_signature(os.fstat(member.fd)) != member.signature
    ):
        raise _OwnerRefusalError("PERMISSIONS")


def _archive_reinitialization(ctx: _OwnerContext, members: tuple[_ArchiveMember, ...]) -> None:
    """Durably retain every old ciphertext name before any primary replacement.

    All archive batches, including partial failures, are retained. No unlink or
    archive pruning is owned by this path. This is cooperative writer isolation,
    not protection against malicious same-UID in-place writes or power loss.
    """
    lost = _recovery_directory(ctx, ctx.parent, "lost")
    archive = _recovery_directory(ctx, lost, f"reinit.{_checked_token()}", exclusive=True)
    backup = _recovery_directory(ctx, archive, "backup", exclusive=True)
    for member in members:
        _link_archive_member(ctx, member, backup if member.parent == ctx.backup else archive)
    _w_fsync(backup)
    _w_fsync(archive)
    _w_fsync(lost)
    _w_fsync(ctx.parent)


def _clear_reinitialized_history(
    ctx: _OwnerContext, members: tuple[_ArchiveMember, ...]
) -> None:
    previous = ctx.old
    for member in members:
        if member.parent == ctx.backup:
            _checked_unlink(ctx, ctx.backup, member.name, member.fd)
        elif member.name == "vault.tv1.prev" and previous is None:
            previous = member.fd
    if previous is not None:
        _checked_unlink(ctx, ctx.parent, "vault.tv1.prev", previous)
    _w_fsync(ctx.backup)
    _w_fsync(ctx.parent)


def _perform_reinitialization(ctx: _OwnerContext) -> None:
    target = ctx.config.keys.current
    if target is None:
        raise _OwnerRefusalError(_intake_reason(ctx.config.keys))
    data = seal_index_file(
        target, make_index(ctx.config.namespace, ()), 1,
        _written_time(ctx.config), _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    _validate_rotation_candidate(data, target, ctx.config.namespace, 1)
    parts = _components(ctx.config.directory, ctx.config.uid)
    if parts is None:
        raise _OwnerRefusalError("PERMISSIONS")
    ctx.parent = _owner_parent(parts, ctx.config.uid, ctx.fds)
    _lock_owner(ctx)
    members = _capture_reinitialization(ctx)
    _archive_reinitialization(ctx, members)
    _publish(ctx, data, 1)
    if ctx.result.reason != "OK":
        return
    _clear_reinitialized_history(ctx, members)
    ctx.result.backup = _link_current_backup(ctx, 1)

'''
anchor='def _perform_owner(ctx: _OwnerContext, operation: _Operation) -> None:\n'
assert s.count(anchor)==1
s=s.replace(anchor,new+'\n'+anchor+'    if operation.kind == "reinitialize":\n        _perform_reinitialization(ctx)\n        return\n')
start=s.index('    @classmethod\n    def create(')
end=s.index('    @classmethod\n    def open(',start)
create=s[start:end]
reinit=create.replace('def create(', 'def reinitialize(',1).replace('_Operation("create")','_Operation("reinitialize")',1)
reinit=reinit.replace('        reason, vault = "PERMISSIONS", None\n','        """Explicit lost-key recovery; archive old ciphertext before empty g1."""\n        reason, vault = "PERMISSIONS", None\n',1)
s=s[:end]+reinit+s[end:]
ast.parse(s)
(BASE/'source'/p).write_text(s,encoding='utf-8',newline='\n')
print(json.dumps({'path':p,'sha256':hashlib.sha256(s.encode()).hexdigest(),'new_api':'FileVault.reinitialize -> Self','product_imports':False,'tests_executed':0}))
