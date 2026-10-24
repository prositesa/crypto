"""Cache-only decomposition of new owner code; no project import/execution."""

import ast
from pathlib import Path

HERE = Path(__file__).resolve().parent
path = HERE / "src/trader/admin/vault/filevault.py"
source = path.read_text(encoding="utf-8")
before = HERE / "static-development/before-owner-decomposition.py"
if not before.exists():
    before.write_text(source, encoding="utf-8")
tree = ast.parse(source)
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_perform_owner")
replacement = '''def _load_owner_current(ctx: _OwnerContext, kind: str) -> _Opened | None:
    parts = _components(ctx.config.directory, ctx.config.uid)
    if parts is None:
        raise _OwnerRefusalError("PERMISSIONS")
    ctx.parent = _owner_parent(parts, ctx.config.uid, ctx.fds)
    _lock_owner(ctx)
    reason, opened, old = _open_authenticated_at(
        ctx.parent, ctx.config.uid, _key_candidates(ctx.config.keys),
        ctx.config.namespace, ctx.fds,
    )
    ctx.old, ctx.opened = old, opened
    if kind == "create":
        if old is not None:
            raise _OwnerRefusalError("EXISTS")
        if reason != "ABSENT":
            raise _OwnerRefusalError(reason)
    elif kind != "restore" and opened is None:
        raise _OwnerRefusalError(_intake_reason(ctx.config.keys) if reason == "MISSING" else reason)
    elif kind == "restore" and opened is None and reason not in (
        "ABSENT", "CORRUPT", "FORMAT", "WRONG", "MISSING"
    ):
        raise _OwnerRefusalError(reason)
    return opened


def _prepare_create(ctx: _OwnerContext, generations: list[int]) -> tuple[bytes, int]:
    target = ctx.config.keys.current
    if target is None:
        raise _OwnerRefusalError(_intake_reason(ctx.config.keys))
    if generations or _previous_generation(ctx) is not None:
        raise _OwnerRefusalError("EXISTS")
    data = seal_index_file(
        target, make_index(ctx.config.namespace, ()), 1, _written_time(ctx.config),
        _owner_nonce, expected_namespace=ctx.config.namespace,
    )
    return data, 1


def _prepare_restore(
    ctx: _OwnerContext, selector: BackupSelector | None, generations: list[int],
    opened: _Opened | None,
) -> tuple[bytes, int]:
    if selector is None:
        raise _OwnerRefusalError("UNAVAILABLE")
    if selector.generation is None:
        source_name, source_parent = "vault.tv1.prev", ctx.parent
    else:
        source_name, source_parent = _backup_name(selector.generation), ctx.backup
        if source_name not in ctx.managed:
            raise _OwnerRefusalError("NOT_FOUND")
    source, source_fd = _read_named(ctx, source_parent, source_name)
    generations.append(source[0].generation)
    previous_generation = _previous_generation(ctx)
    if previous_generation is not None:
        generations.append(previous_generation)
    if opened is not None:
        generations.append(opened[0].generation)
    generation = _next_generation(generations)
    _retain_restore_source(ctx, source, source_fd, source_parent, source_name)
    data = seal_index_file(
        source[2], source[1], generation, _written_time(ctx.config), _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    return data, generation


def _store_index(
    ctx: _OwnerContext, operation: _Operation, opened: _Opened, written: int
) -> _VaultIndex:
    if operation.value is None:
        raise _OwnerRefusalError("UNAVAILABLE")
    records = list(opened[1].entries)
    previous = next((record for record in records if record.name == operation.name), None)
    record = seal_entry_record(
        opened[2], ctx.config.namespace, operation.name, operation.value,
        _owner_nonce, created_utc_ns=written if previous is None else previous.created_utc_ns,
        updated_utc_ns=written,
    )
    records = [item for item in records if item.name != operation.name]
    records.append(record)
    return make_index(ctx.config.namespace, tuple(sorted(records, key=lambda item: item.name)))


def _prepare_update(
    ctx: _OwnerContext, operation: _Operation, opened: _Opened, generations: list[int]
) -> tuple[bytes, int] | None:
    if any(g > opened[0].generation for g in generations):
        raise _OwnerRefusalError("STORAGE")
    generation = _next_generation([opened[0].generation])
    index, target = opened[1], opened[2]
    if operation.kind == "delete":
        records = tuple(record for record in index.entries if record.name != operation.name)
        if len(records) == len(index.entries):
            return None
        index = make_index(ctx.config.namespace, records)
        written = _written_time(ctx.config)
    elif operation.kind == "store":
        written = _written_time(ctx.config)
        index = _store_index(ctx, operation, opened, written)
    elif operation.kind == "rotate":
        written = _written_time(ctx.config)
        index, target = _rotate_index(ctx, opened)
    else:
        raise _OwnerRefusalError("UNAVAILABLE")
    data = seal_index_file(
        target, index, generation, written, _owner_nonce,
        expected_namespace=ctx.config.namespace,
    )
    return data, generation


def _post_commit_history(ctx: _OwnerContext, kind: str, opened: _Opened | None) -> None:
    if kind == "rotate":
        _purge_rotation_history(ctx)
    if kind == "restore" and opened is None and ctx.old is not None:
        # The selected source was retained and authenticated before publication.
        # Never label the known-unopenable old primary a valid previous backup.
        _checked_unlink(ctx, ctx.parent, "vault.tv1.prev", ctx.old)
        os.fsync(ctx.parent)


def _perform_owner(ctx: _OwnerContext, operation: _Operation) -> None:
    opened = _load_owner_current(ctx, operation.kind)
    _open_backup_directory(ctx)
    generations = _scan_managed(ctx)
    if operation.kind == "create":
        prepared = _prepare_create(ctx, generations)
    elif operation.kind == "restore":
        prepared = _prepare_restore(ctx, operation.selector, generations, opened)
    else:
        if opened is None:
            raise _OwnerRefusalError("UNAVAILABLE")
        ctx.result.generation = opened[0].generation
        if operation.kind == "backup":
            ctx.result.backup = _link_current_backup(ctx, opened[0].generation)
            ctx.result.reason = "OK"
            return
        if operation.kind == "export":
            ctx.result.backup = _export_current(ctx, operation)
            ctx.result.reason = "OK"
            return
        prepared = _prepare_update(ctx, operation, opened, generations)
        if prepared is None:
            ctx.result.reason = "OK"
            return
    data, generation = prepared
    _publish(ctx, data, generation)
    if ctx.result.reason != "OK":
        return
    _post_commit_history(ctx, operation.kind, opened)
    ctx.result.backup = _link_current_backup(ctx, generation)
'''
lines = source.splitlines(keepends=True)
source = "".join(lines[:node.lineno-1]) + replacement + "\n\n" + "".join(lines[node.end_lineno:])
source = source.replace('elif record is None:\n                raise _OwnerRefusalError("NOT_FOUND")', 'elif record is None:\n                return _ReadResult("NOT_FOUND", None)')
source = source.replace('else:\n            raise _OwnerRefusalError("UNAVAILABLE")\n        reason = "OK"', 'else:\n            return _ReadResult("UNAVAILABLE", None)\n        reason = "OK"')
ast.parse(source)
path.write_text(source, encoding="utf-8", newline="\n")
