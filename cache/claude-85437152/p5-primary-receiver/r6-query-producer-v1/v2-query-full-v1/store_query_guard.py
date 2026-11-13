def _make_primary_query_completion_guard() -> Callable[[], None]:
    """Freeze new bookkeeping operands at the defining Store declaration."""
    module = sys.modules["trader.store.repos.paper_risk"]
    namespace = vars(module)
    source_namespace = globals()
    source_bindings = tuple((name, value) for name, value in source_namespace.items()
                            if not name.startswith(("_build_primary_query_", "_make_primary_query_completion_")))
    kind = PaperRiskRepository
    bindings = tuple(namespace.items())
    functions = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__,
         tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
        for _name, fn in bindings if type(fn) is FunctionType
    )
    source_functions = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__,
         tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
        for name, fn in source_bindings if type(fn) is FunctionType
        and name not in {"_native_query_completion_inputs", "_primary_query_completion_originals"}
    )
    layout = tuple(vars(kind).items())
    methods = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__,
         tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
        for _name, fn in layout if type(fn) is FunctionType
    )
    source_kind = PaperRepository
    source_layout = tuple((name, value) for name, value in vars(source_kind).items()
                          if name not in {"__init__", "native_binding", "_publish_native_primary_query", "_complete_primary_effects_with_query"})
    source_methods = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__,
         tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
        for name, value in vars(source_kind).items()
        if name not in {"__init__", "native_binding", "_publish_native_primary_query", "_complete_primary_effects_with_query"}
        for fn in ((value,) if type(value) is FunctionType else (value.__func__,) if type(value) in (staticmethod, classmethod) else ())
    )
    schemas = tuple(
        (value, value.__mro__, tuple(vars(value).items()), tuple(
            (base, key, vars(base).get(key)) for base in value.__mro__
            for key in ("__getattribute__", "__getattr__", "__dict__")
        ))
        for label, value in bindings if label in {
            "PaperPrimaryEffectCompletion", "PaperPrimaryEffectCompletionV2",
            "VerifiedPrimaryQuery", "_CompletionQueryData", "_PrimaryQueryFullData",
            "EffectKind", "OrderEffect", "OrderRecord", "OrderEvidence", "DispatchKey",
            "DispatchRecord", "OutboxEvent", "PaperRiskEvent", "PaperRiskPublication",
            "TypeAdapter", "BaseModel", "Fraction",
            "WriterConnection", "WriterThread", "AuditLog", "PaperFinancialCut",
            "PaperPrimaryEffectDebt", "PaperRiskGraph", "_PaperMachineState",
            "PaperRiskRepository",
        } and isinstance(value, type)
    )
    adapters = tuple((value, tuple(vars(value).items())) for label, value in bindings
                     if label in {"_EFFECTS", "_ORDER", "_EVIDENCE"})
    schema_functions = tuple(
        (fn, fn.__code__, fn.__globals__, fn.__closure__,
         tuple(cell.cell_contents for cell in fn.__closure__ or ()), fn.__defaults__, fn.__kwdefaults__)
        for schema, _mro, _fields, _lookups in schemas
        for base in schema.__mro__ for value in vars(base).values()
        for fn in ((value,) if type(value) is FunctionType else
                   (value.__func__,) if type(value) in (classmethod, staticmethod) else
                   (value.fget, value.fset, value.fdel) if type(value) is property else ())
        if type(fn) is FunctionType
    )
    missing = object()
    primitives = tuple((name, namespace.get(name, missing)) for name in (
        "type", "vars", "any", "all", "len", "tuple", "dict", "list", "set",
        "zip", "enumerate", "next", "str", "int", "bool", "bytes", "isinstance",
        "getattr", "hasattr", "range", "min", "max", "sum",
    ))
    kind_of, fields_of, paired, any_true = type, vars, zip, any
    tuple_of, dict_of, list_kind, set_of = tuple, dict, list, set
    own_fields = object.__getattribute__
    error_kind, modules, system = RepositoryError, sys.modules, sys

    def current() -> None:
        if (
            system.modules is not modules
            or modules.get("trader.store.repos.paper_risk") is not module
            or fields_of(module) is not namespace
            or any_true(source_namespace.get(name) is not value for name, value in source_bindings)
            or any_true(fields_of(source_kind).get(name) is not value for name, value in source_layout)
            or any_true(namespace.get(name) is not value for name, value in bindings)
            or any_true(namespace.get(name, missing) is not value for name, value in primitives)
            or any_true(fields_of(kind).get(name) is not value for name, value in layout)
            or any_true(
                name not in dict_of(layout)
                and not (name == "__slotnames__" and kind_of(value) is list_kind and not value)
                for name, value in fields_of(kind).items()
            )
            or any_true(
                fn.__code__ is not code or fn.__globals__ is not scope
                or fn.__closure__ is not closure or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not keywords
                or any_true(cell.cell_contents is not value for cell, value in paired(closure or (), cells, strict=True))
                for fn, code, scope, closure, cells, defaults, keywords in (*functions, *source_functions, *source_methods, *methods, *schema_functions)
            )
            or any_true(
                schema.__mro__ != mro
                or any_true(fields_of(base).get(key) is not value for base, key, value in lookups)
                or any_true(fields_of(schema).get(key) is not value for key, value in fields)
                or any_true(
                    key not in dict_of(fields)
                    and not (key == "__slotnames__" and kind_of(value) is list_kind
                             and tuple_of(value) == tuple_of(fields_of(schema).get("__slots__", ())))
                    for key, value in fields_of(schema).items()
                )
                for schema, mro, fields, lookups in schemas
            )
            or any_true(
                set_of(own_fields(adapter, "__dict__")) != set_of(dict_of(fields))
                or any_true(own_fields(adapter, "__dict__").get(key) is not value for key, value in fields)
                for adapter, fields in adapters
            )
        ):
            raise error_kind("PAPER_PRIMARY_QUERY_ORIGINAL_COMPLETION_OPERANDS_REQUIRED")

    return current

