"""Only the three ROOT-approved findings, on a new cache copy of frozen v1."""

import ast
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
path = HERE / "source/src/trader/admin/vault/filevault.py"
source = path.read_text(encoding="utf-8")

helpers = '''def _validate_public_name(value: str, *, prefix: bool = False) -> str:
    answer = None
    try:
        answer = validate_prefix(value) if prefix else validate_entry_name(value)
    except InvalidNameError:
        answer = None
    finally:
        del value
    if answer is None:
        raise _OwnerRefusalError("PREFIX" if prefix else "ENTRY_NAME")
    return answer


def _validated_query(kind: str, name: str, prefix: str) -> tuple[str, str]:
    if kind == "names":
        prefix = _validate_public_name(prefix, prefix=True)
    elif kind in ("exists", "fetch", "target"):
        name = _validate_public_name(name)
    return name, prefix


def _validate_rotation_candidate(data: bytes, target: Subkeys, namespace: str, generation: int) -> None:
    header, index, selected = open_index_file(data, (target,), expected_namespace=namespace)
    if header.generation != generation or selected.index is not target.index or selected.entry is not target.entry:
        raise _OwnerRefusalError("CORRUPT")
    for record in index.entries:
        value = open_entry_record(target, namespace, record)
        value.wipe()


def _closed_construct(
    factory: type[FileVault], directory: str, keys: FileKeys, uid: int,
    namespace: str, clock: Clock,
) -> tuple[str, FileVault | None]:
    vault = None
    reason = "PERMISSIONS"
    try:
        vault = factory(directory, keys, expected_uid=uid, namespace=namespace, clock=clock)
        reason = "OK"
    except Exception as error:  # noqa: BLE001 -- Public error is raised after all constructor refs clear.
        reason = _owner_reason(error)
    finally:
        del factory, directory, keys, uid, namespace, clock
    return reason, vault


'''
source = source.replace("class FileVault:\n", helpers + "class FileVault:\n", 1)
source = source.replace('    if reason == "BUSY":\n', '''    if reason == "ENTRY_NAME":
        raise InvalidNameError(
            "invalid entry name: use 2 to 41 characters, a-z 0-9 and underscore, "
            "starting with a letter"
        )
    if reason == "PREFIX":
        raise InvalidNameError("invalid prefix: use 0 to 41 characters, a-z 0-9 and underscore")
    if reason == "BUSY":
''', 1)
source = source.replace('def _perform_owner(ctx: _OwnerContext, operation: _Operation) -> None:\n', '''def _perform_owner(ctx: _OwnerContext, operation: _Operation) -> None:
    if operation.kind in ("store", "delete"):
        operation.name = _validate_public_name(operation.name)
''', 1)
source = source.replace('    generation = _next_generation([opened[0].generation])\n    index, target = opened[1], opened[2]\n', '''    if operation.kind == "delete" and not any(
        record.name == operation.name for record in opened[1].entries
    ):
        return None
    generation = _next_generation([opened[0].generation])
    index, target = opened[1], opened[2]
''', 1)
source = source.replace('        if len(records) == len(index.entries):\n            return None\n', '', 1)

tree = ast.parse(source)
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_prepare_update")
lines = source.splitlines(keepends=True)
assert lines[node.end_lineno - 1].strip() == "return data, generation"
lines[node.end_lineno - 1:node.end_lineno - 1] = ['    if operation.kind == "rotate":\n', '        _validate_rotation_candidate(data, target, ctx.config.namespace, generation)\n']
source = "".join(lines)
source = source.replace('''    try:
        opened = _checked_read(config.directory, config.keys, config.uid, config.namespace)
        if kind == "generation":''', '''    try:
        name, prefix = _validated_query(kind, name, prefix)
        if kind == "target":
            return _ReadResult("OK", target_name(config.namespace, name))
        opened = _checked_read(config.directory, config.keys, config.uid, config.namespace)
        if kind == "generation":''', 1)
source = source.replace('        if config is None:\n            raise VaultPermissionError\n', '        if config is None:\n            del self\n            raise VaultPermissionError\n', 1)

replacements = {
    "create": '''@classmethod
def create(
    cls, directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock
) -> Self:
    reason, vault = _closed_construct(cls, directory, keys, expected_uid, namespace, clock)
    del cls, directory, keys, expected_uid, namespace, clock
    if vault is None:
        _raise_owner(reason)
    result = _run_owner(vault._config, _Operation("create"))
    if result.reason != "OK":
        del vault
    _finish_owner(result)
    return cast("Self", vault)
''',
    "open": '''@classmethod
def open(
    cls, directory: str, keys: FileKeys, *, expected_uid: int, namespace: str, clock: Clock
) -> Self:
    reason, vault = _closed_construct(cls, directory, keys, expected_uid, namespace, clock)
    del cls, directory, keys, expected_uid, namespace, clock
    if vault is None:
        _raise_owner(reason)
    result = _closed_read(vault._config, "generation")
    if result.reason != "OK":
        del vault
    _finish_read(result)
    return cast("Self", vault)
''',
    "target_name": '''def target_name(self, name: str) -> str:
    result = _closed_read(self._config, "target", name=name)
    del self, name
    return cast("str", _finish_read(result))
''',
    "store": '''def store(self, name: str, secret: Secret) -> None:
    operation = _Operation("store", name=name, value=secret)
    result = _run_owner(self._config, operation)
    del self, name, secret, operation
    _finish_owner(result)
''',
    "fetch": '''def fetch(self, name: str) -> Secret:
    result = _closed_read(self._config, "fetch", name=name)
    del self, name
    return cast("Secret", _finish_read(result))
''',
    "exists": '''def exists(self, name: str) -> bool:
    result = _closed_read(self._config, "exists", name=name)
    del self, name
    return cast("bool", _finish_read(result))
''',
    "names": '''def names(self, prefix: str = "") -> tuple[str, ...]:
    result = _closed_read(self._config, "names", prefix=prefix)
    del self, prefix
    return cast("tuple[str, ...]", _finish_read(result))
''',
    "delete": '''def delete(self, name: str) -> bool:
    result = _run_owner(self._config, _Operation("delete", name=name))
    del self, name
    return _finish_owner(result).changed
''',
}
tree = ast.parse(source)
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "FileVault")
changes = []
for node in cls.body:
    if isinstance(node, ast.FunctionDef) and node.name in replacements:
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)]) - 1
        changes.append((start, node.end_lineno, textwrap.indent(replacements[node.name], "    ")))
lines = source.splitlines(keepends=True)
for start, end, replacement in sorted(changes, reverse=True):
    lines[start:end] = [replacement]
source = "".join(lines)
compile(ast.parse(source), str(path), "exec")
path.write_text(source, encoding="utf-8", newline="\n")
