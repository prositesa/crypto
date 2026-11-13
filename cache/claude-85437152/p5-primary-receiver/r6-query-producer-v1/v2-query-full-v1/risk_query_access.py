@dataclass(frozen=True, slots=True)
class _PrimaryQueryFullData:
    """Actual original producer records; DATA alone cannot issue its opaque delivery."""

    current: PaperRiskPublication
    query: VerifiedPrimaryQuery
    served: PaperSaved
    planned: tuple[PaperPrimaryEffectDebt, ...]


def _make_primary_query_completion_access() -> tuple[
    Callable[[object], None],
    Callable[["PaperRiskRepository", WriterConnection, object | None], _PrimaryQueryFullData | None],
]:
    """One defining Store completion; the retained operation is read-only thereafter."""
    modules, system = sys.modules, sys
    kind_of, fields_of, any_true, paired = type, vars, any, zip
    function_kind, module_kind = FunctionType, ModuleType
    error_kind, data_kind = RepositoryConflictError, _PrimaryQueryFullData
    binding: list[tuple[Any, ...]] = []

    def declare(reader: object) -> None:
        module = modules.get("trader.store.repos.paper")
        if kind_of(module) is not module_kind or binding or kind_of(reader) is not function_kind:
            raise error_kind("PAPER_PRIMARY_QUERY_DEFINING_COMPLETION_REQUIRED_ONCE")
        scope = fields_of(module)
        if (
            system.modules is not modules
            or scope.get("_native_query_completion_inputs") is not reader
            or reader.__globals__ is not scope
            or reader.__name__ != "_native_query_completion_inputs"
            or scope.get("_NATIVE_PAPER_ISSUER") is not None
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_READER_REQUIRED")
        binding.append((
            module, scope, reader, reader.__code__, reader.__closure__,
            tuple(cell.cell_contents for cell in reader.__closure__ or ()),
            reader.__defaults__, reader.__kwdefaults__,
        ))

    def full_data(
        self: "PaperRiskRepository", writer: WriterConnection, delivery: object | None = None
    ) -> _PrimaryQueryFullData | None:
        if not binding:
            if delivery is None:
                return None
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_READER_REQUIRED")
        module, scope, reader, code, closure, cells, defaults, keywords = binding[0]
        if (
            system.modules is not modules
            or modules.get("trader.store.repos.paper") is not module
            or kind_of(module) is not module_kind
            or fields_of(module) is not scope
            or scope.get("_native_query_completion_inputs") is not reader
            or kind_of(reader) is not function_kind
            or reader.__code__ is not code
            or reader.__globals__ is not scope
            or reader.__closure__ is not closure
            or reader.__defaults__ is not defaults
            or reader.__kwdefaults__ is not keywords
            or any_true(cell.cell_contents is not value for cell, value in paired(closure or (), cells, strict=True))
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_READER_REQUIRED")
        value = reader(writer, self, delivery)
        if value is not None and kind_of(value) is not data_kind:
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_FULL_RECORDS_REQUIRED")
        return value

    return declare, full_data


_DECLARE_NATIVE_PRIMARY_QUERY_COMPLETION, _native_primary_query_full_data = (
    _make_primary_query_completion_access()
)
del _make_primary_query_completion_access

