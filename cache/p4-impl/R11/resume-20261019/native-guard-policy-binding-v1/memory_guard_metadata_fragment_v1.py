type _GuardAssociation = tuple[_GuardActive, _GuardCommitCutset, _GuardCommitSlots]
type _GuardMatch = Callable[
    [PaperGuardOwner, _Root, CeilingView | None, GuardFacts | None, GuardOrigin | None],
    _GuardAssociation,
]
type _GuardCurrent = Callable[[PaperGuardOwner, _Root, _GuardActive, _GuardCommitCutset, _GuardCommitSlots], bool]
type _GuardOperations = tuple[type[PaperGuardOwner], _GuardMatch, _GuardCurrent]


def _make_guard_operation_binding() -> tuple[
    Callable[[type[PaperGuardOwner], _GuardMatch, _GuardCurrent], None],
    Callable[[], _GuardOperations],
]:
    """Resolve the existing import cycle once, before any repository/source callback.

    This holds original function metadata, never guard data or source authority.
    Early pre-seeding makes the real guard module's one installation fail before
    any repository exists; it cannot turn donor operations into a native source.
    """
    operations: _GuardOperations | None = None

    def bind(kind: type[PaperGuardOwner], check: _GuardMatch, current: _GuardCurrent) -> None:
        nonlocal operations
        if operations is not None:
            raise TypeError("original guard operation metadata is already installed")
        if type(check) is not FunctionType or type(current) is not FunctionType:
            raise TypeError("guard operation metadata needs original functions")
        operations = kind, check, current

    def read() -> _GuardOperations:
        if operations is None:
            raise InvalidCommit("original guard operation metadata is not installed")
        return operations

    return bind, read


_BIND_GUARD_COMMIT_OPERATIONS, _READ_GUARD_COMMIT_OPERATIONS = _make_guard_operation_binding()
