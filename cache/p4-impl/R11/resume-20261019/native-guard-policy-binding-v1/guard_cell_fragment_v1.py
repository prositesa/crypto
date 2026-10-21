type _GuardCommitCell = tuple[
    Callable[[_GuardCommitCutset], None], Callable[[], _GuardCommitCutset | None]
]


def _make_guard_commit_cell() -> _GuardCommitCell:
    """One owner-local original tuple; no caller or repeated binding is accepted."""
    original: _GuardCommitCutset | None = None

    def bind(cutset: _GuardCommitCutset) -> None:
        nonlocal original
        if original is not None:
            raise PaperGuardUnavailable("initial guard commit source is already retained")
        original = cutset

    def read() -> _GuardCommitCutset | None:
        return original

    return bind, read


def _make_guard_commit_cell_reader(owner_kind: type[PaperGuardOwner]) -> Callable[[PaperGuardOwner, _NativeBinding], _GuardCommitCell]:
    """Hold the actual cell function code before any native source callback."""
    sample = _make_guard_commit_cell()
    bind_code, read_code = sample[0].__code__, sample[1].__code__
    function_kind = FunctionType
    absent, proxy = _NATIVE_ABSENT, MappingProxyType

    def read(owner: PaperGuardOwner, binding: _NativeBinding) -> _GuardCommitCell:
        kind = owner_kind
        descriptor = vars(kind).get("__dict__")
        if type(owner) is not kind or type(descriptor) is not GetSetDescriptorType:
            raise PaperGuardUnavailable("guard commit owner storage is not original")
        raw: object = descriptor.__get__(owner, kind)
        if type(raw) is not dict or any(type(name) is not str for name in raw):
            raise PaperGuardUnavailable("guard commit owner storage keys changed")
        storage = cast("dict[str, object]", raw)
        found: object = absent
        count = 0
        for row, source, name, expected in binding.links:
            if type(source) not in (dict, proxy) or any(type(key) is not str for key in source):
                raise PaperGuardUnavailable("guard commit original link storage keys changed")
            if row.storage is not source or row.name is not name or row.expected is not expected:
                raise PaperGuardUnavailable("guard commit original link row changed")
            if source is storage and name == "_commit_source":
                found, count = expected, count + 1
        if count != 1 or storage.get("_commit_source", absent) is not found or type(found) is not tuple or len(found) != 2:
            raise PaperGuardUnavailable("guard commit original cell was replaced")
        cell = cast("_GuardCommitCell", found)
        if (
            type(cell[0]) is not function_kind or type(cell[1]) is not function_kind
            or cell[0].__code__ is not bind_code or cell[1].__code__ is not read_code
        ):
            raise PaperGuardUnavailable("guard commit cell function was replaced")
        return cell

    return read


_GUARD_COMMIT_READ_CELL = _make_guard_commit_cell_reader(PaperGuardOwner)
